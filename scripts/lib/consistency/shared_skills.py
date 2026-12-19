"""``--validate`` check ``shared-skills-conflict`` (#1427, IC-7/IC-8, §C1).

Two providers can resolve to one physical ``skills_dir`` (for example a provider
that declares ``.agents/skills`` directly and another whose discovery surface
resolves there). The lazy rule channel then renders two bodies into one file, so
the bodies have to agree byte for byte -- otherwise the directory is last-writer-
wins and, in the asymmetric case, silently read across providers.

This check renders every claimant's bodies with the **same** renderer the
writer uses (:func:`lib.rules.render_skill_channel_bodies`, IC-5) and reports a
``Severity.ERROR`` for every stem whose bytes differ. It renders; it never reads
the consumer's tree (ADR-4), so a stale on-disk tree cannot produce a false
positive.

Scope (§C1.6): **rule-channel stems only** -- the stems produced by
``sync_embedded_rule_files``. ``mcp-<server>`` and ``tool-<name>`` stems are
written to the same directory by both providers but are not compared in this
version; they resolve the shared ``skills_dir`` for target and injected path and
therefore converge by construction today. The finding text says so explicitly.

Fail-closed boundary (§C1.2): the native-rules ``channel: skill`` branch of
``sync_rules`` is **not** routed through the renderer. A provider whose lazy
skill bodies come from that branch cannot be compared here, so a shared path
with such a claimant is reported as one ERROR per ``(path, provider)`` -- never
silently dropped from the intersection. The same holds when a claimant's render
fails **as a whole** (the source set is not enumerable, or the stem-scoped retry
still raises): that provider is reported as unrenderable rather than removed
from its group.

Never raises on **input** defects (§C1.3/IC-8): an unreadable rule source
(``OSError``/``UnicodeDecodeError``) skips that **stem for that provider**. A
failure that disables the whole comparison is fail-closed, not silent: if
resolving the ``skills_dir`` targets raises, the check returns one ERROR
finding (``shared-skills-conflict``) naming the failure and the provider/path
context; a failing capability-registry load is reported the same way. An
unresolved-placeholder ``SyncError`` from the render layer is deliberately
**not** caught: it is inherited from the writer and must fail loud (same
rationale as ``UnknownSurfaceProfile``). Passing the real ``build_variables``
bundle keeps it unreachable in practice.

Provider-agnostic (AC-1427-5): no provider or profile name appears; only path
equality and rendered bytes are compared.
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Mapping

from ..log import SyncLog
from ..providers import load_provider_capabilities
from ..rule_channels import merged_caps, reads_native_rules
from ..rules import render_skill_channel_bodies
from ..shared_skills import resolve_skills_targets, shared_skills_dirs
from ..skill_channel import provider_supports_skill_channel
from .report import Finding, Severity

if TYPE_CHECKING:
    from ..active_set import ActiveSet

#: Stable finding label (spec IC-7); CI greps for it. Renaming needs a
#: deprecation window.
CHECK_SHARED_SKILLS = "shared-skills-conflict"

#: The registry whose resolved paths are under test -- named in every finding so
#: the reader knows which file to edit.
_REGISTRY_LABEL = "config/ai-providers.yaml"

_SCOPE_NOTE = "comparison covers rule-channel stems only"


def check_shared_skills_conflict(
    agent_meta_root: Path,
    provider_config: dict,
    config: dict,
    variables: dict | None,
    active_set: ActiveSet | None,
    *,
    project_root: Path | None = None,
) -> list[Finding]:
    """Report divergent rule-channel bodies on any shared ``skills_dir``.

    ``provider_config`` is the **profile-applied** registry
    (``load_providers_config(agent_meta_root, config)``), not the raw one, and
    it is not reloaded here (the caller owns that load -- §C1.7). ``variables``
    must be the ``build_variables`` bundle the writer receives and ``active_set``
    the ``--validate`` context's set; both are required for the render to be
    comparable (§C1.3).

    ``project_root`` is the real project root the sync writes into; ``--validate``
    passes it so project-owned rules with ``source:``/``path:`` resolve their
    files (M1). Direct callers may omit it: ``agent_meta_root`` is then used as a
    stand-in, which is safe only by the documented invariance for the
    provider-agnostic inputs -- a source-based project rule needs the real root,
    because its path is relative to the project, not to the framework checkout.

    One ``Severity.ERROR`` per ``(path, stem)`` whose bytes differ, one per
    ``(path, provider)`` for a claimant this renderer cannot render, and one
    when target/capability resolution fails as a whole (fail-closed). Never
    raises on input defects.
    """
    try:
        targets = resolve_skills_targets(config, provider_config, agent_meta_root)
        groups = shared_skills_dirs(targets)
    except Exception as exc:  # noqa: BLE001 - fail closed, never disable the check
        # ``resolve_skills_targets``/``shared_skills_dirs`` already swallow
        # their own malformed-input cases; anything escaping here means the
        # comparison cannot run. Returning ``[]`` would silently disable the
        # whole check, so report one ERROR instead.
        providers = (
            ", ".join(sorted(str(p) for p in provider_config))
            if isinstance(provider_config, Mapping) else "<non-mapping registry>"
        )
        return [Finding(
            Severity.ERROR,
            CHECK_SHARED_SKILLS,
            _REGISTRY_LABEL,
            f"{CHECK_SHARED_SKILLS}: skills target resolution failed "
            f"({type(exc).__name__}: {exc}) while resolving skills_dir targets "
            f"for providers [{providers}] against '{agent_meta_root}'; the "
            "shared-directory comparison could not run",
            "Fix config/ai-providers.yaml (skills_dir / discovery entries) and "
            "re-run --validate.",
        )]
    if not groups:
        return []

    findings: list[Finding] = []
    try:
        capabilities = load_provider_capabilities(agent_meta_root)
    except Exception as exc:  # noqa: BLE001 - fail closed, never silently {}
        # A missing/malformed file is already {} inside the loader; an error
        # escaping it means native-rule claimants cannot be classified, which
        # would make the comparison unsound.
        findings.append(Finding(
            Severity.ERROR,
            CHECK_SHARED_SKILLS,
            _REGISTRY_LABEL,
            f"{CHECK_SHARED_SKILLS}: provider capability registry could not be "
            f"loaded ({type(exc).__name__}: {exc}); native-rule claimants "
            "cannot be classified, so the shared-directory comparison would "
            "be unsound",
            "Fix config/provider-capabilities.yaml and re-run --validate.",
        ))
        return findings

    for path, providers in groups.items():
        bodies: dict[str, dict[str, str]] = {}
        for provider in providers:
            caps = merged_caps(provider, provider_config, capabilities)
            if reads_native_rules(caps) and provider_supports_skill_channel(caps):
                # Native-rules ``channel: skill`` claimant: its bodies come from
                # ``sync_rules``, which this renderer does not reproduce. Fail
                # closed instead of excluding it from the comparison (§C1.2).
                findings.append(_unrenderable_finding(path, provider, providers))
                continue
            rendered = _render_or_skip_unreadable(
                agent_meta_root, config, provider, provider_config,
                variables, active_set, project_root=project_root,
            )
            if rendered is None:
                # The render failed as a whole (see the fallback contract in
                # ``_render_or_skip_unreadable``). Dropping the claimant here
                # would recreate the blind spot this check exists for (§C1.3),
                # so report it as unrenderable instead.
                findings.append(_unrenderable_finding(
                    path, provider, providers,
                    reason="its rule sources could not be read "
                           "(OSError/UnicodeDecodeError), so its rule-channel "
                           "bodies are not renderable",
                ))
                continue
            # An empty dict is legitimate: a claimant with a resolved
            # ``skills_dir`` but no lazy rule channel writes no rule bodies
            # there at all, so there is nothing it could collide on.
            bodies[provider] = rendered

        findings.extend(_divergence_findings(path, bodies))

    return findings


def _render_or_skip_unreadable(
    agent_meta_root: Path,
    config: dict,
    provider: str,
    provider_config: dict,
    variables: dict | None,
    active_set: ActiveSet | None,
    *,
    project_root: Path | None = None,
) -> dict[str, str] | None:
    """Render *provider*'s bodies, skipping stems whose rule source is unreadable.

    An unreadable rule source (``OSError``/``UnicodeDecodeError``) skips that
    **stem for that provider** and must not abort ``--validate`` (§C1.3). The
    renderer reads every source in one pass, so the first read error aborts the
    whole dict; the fallback re-renders with exactly the unreadable stems
    skipped for this provider (via the provider-scoped preset key the writer
    already honours, ``provider_opts_skip``).

    ``None`` means the render failed **as a whole** -- the source set could not
    be enumerated, or the stem-scoped retry failed too. The caller must not
    read that as "nothing to compare": a dropped claimant is a silent
    exclusion, which §C1.3 forbids, so it becomes an unrenderable ERROR.

    ``SyncError`` (unresolved placeholder) is deliberately **not** caught: it is
    the render layer's fail-loud contract, inherited from the writer.

    ``project_root`` is the real project root when the caller has it
    (``--validate``). Direct callers may omit it; ``agent_meta_root`` then stands
    in for it. That is safe **by invariance** only for provider-agnostic inputs
    (plugin-catalog merge, active-server list, MCP guardrail list): both
    claimants of a path shift by the same delta, so ``gate_diff ==
    writer_diff``. A source-based project rule breaks that assumption -- its
    ``source:`` path is relative to the project, not the framework checkout --
    which is exactly the false unrenderable ERROR M1 fixes by passing the real
    root.
    """
    effective_root = project_root if project_root is not None else agent_meta_root
    try:
        return render_skill_channel_bodies(
            agent_meta_root,
            effective_root,
            config, provider, provider_config, variables, SyncLog(),
            active_set=active_set,
        )
    except (OSError, UnicodeDecodeError):
        pass

    try:
        from ..rules import collect_rule_sources

        platforms = config.get("platforms", []) if isinstance(config, Mapping) else []
        unreadable: set[str] = set()
        for source in collect_rule_sources(
                agent_meta_root, platforms, config=config,
                project_root=effective_root):
            try:
                source.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                unreadable.add(Path(source.output_name).stem)
        if not unreadable:
            return None
        skip_config = dict(config)
        configured_rules = config.get("rules")
        rules = dict(configured_rules) if isinstance(configured_rules, Mapping) else {}
        for stem in unreadable:
            override = rules.get(stem)
            override = dict(override) if isinstance(override, Mapping) else {}
            override[provider.lower()] = "skip"
            rules[stem] = override
        skip_config["rules"] = rules
        return render_skill_channel_bodies(
            agent_meta_root, effective_root, skip_config, provider,
            provider_config, variables, SyncLog(), active_set=active_set,
        )
    except (OSError, UnicodeDecodeError):
        # Still unreadable after the stem-level retry: signal a whole-provider
        # failure. The caller turns that into an unrenderable ERROR rather than
        # dropping the claimant (§C1.3).
        return None


def _unrenderable_finding(path: str, provider: str, claimants,
                          *, reason: str | None = None) -> Finding:
    """One ERROR for a claimant whose bodies this renderer cannot produce.

    §C1.3 requires the message to name the path, the stem -- here the phrase
    "claimant not renderable" stands in, there is no stem -- and the **sorted**
    provider group, so the reader sees the whole collision, not just the one
    claimant that failed.
    """
    group = ", ".join(sorted(claimants)) if claimants else provider
    detail = reason or (
        "its rule-channel bodies are not renderable by the lazy rule renderer "
        "(native rules channel with a skill channel)"
    )
    return Finding(
        Severity.ERROR,
        CHECK_SHARED_SKILLS,
        _REGISTRY_LABEL,
        f"{CHECK_SHARED_SKILLS}: claimant not renderable -- '{path}' is claimed "
        f"by {group}; {provider} cannot be compared: {detail}; {_SCOPE_NOTE}, "
        f"and an uncomparable claimant is an error, not an equality",
        "Stop sharing this skills directory between the two providers, or "
        "route the claimant's rule bodies through the shared renderer.",
    )


def _divergence_findings(path: str, bodies: Mapping[str, Mapping]) -> list[Finding]:
    """One ERROR per stem whose rendered bytes differ between >= 2 claimants."""
    findings: list[Finding] = []
    stems: set[str] = set()
    for provider_bodies in bodies.values():
        stems.update(provider_bodies)

    for stem in sorted(stems):
        rendered = {
            provider: provider_bodies[stem]
            for provider, provider_bodies in bodies.items()
            if stem in provider_bodies
        }
        if len(rendered) < 2:
            # Different files, no collision (universe-scoped managed index
            # protects them, skills.py:57-87). Not a finding.
            continue
        distinct = set(rendered.values())
        if len(distinct) < 2:
            continue
        providers = ", ".join(sorted(rendered))
        findings.append(Finding(
            Severity.ERROR,
            CHECK_SHARED_SKILLS,
            _REGISTRY_LABEL,
            f"{CHECK_SHARED_SKILLS}: '{path}' receives divergent '{stem}' bodies "
            f"from {providers}; {_SCOPE_NOTE}, so the co-located writers would "
            f"overwrite each other",
            "Neutralise the provider-scoped placeholder values for the shared "
            "target, remove the provider-scoped override, or stop sharing the "
            "skills directory.",
        ))
    return findings
