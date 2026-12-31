"""Shared skills-directory conflict tests (#1427).

T2 (task 4): two providers that resolve to the *same* ``skills_dir`` must render
byte-identical lazy-rule bodies, so neither can overwrite the other with a
different payload. The test renders against the **real** framework root (real
``rules/`` sources, real ``config/rules-presets.yaml``) into a throw-away
project root, and passes the real ``build_variables`` bundle plus a real
``active_set`` -- a ``None`` bundle would leave ``{{PLACEHOLDER}}`` literals in
the body and make the byte comparison meaningless (SPEC-shared-skills-1427
§C1.3).

T5 (task 5) adds the ``--validate`` gate matrix around
``lib.consistency.shared_skills.check_shared_skills_conflict``:

* T1  divergent pair on one ``skills_dir`` -> exactly one ERROR finding
* T3  disjoint ``skills_dir``s -> no finding
* T4  single configured provider -> no finding
* T5  a stem rendered by only one claimant of a shared group -> no finding
* T9  ``--validate`` exit code when the gate reports an ERROR
* T11 residual guard: no ``channel: skill`` preset stem uses a caller-bundle
      placeholder (``PIPELINE_DETAILS_DIR`` / ``ROUTING_DETAILS_PATH``)
* T12 seam-targeted: the gate is green *because* the entry is discovery-resolved
* T13 provider-scoped override on a shared dir -> ERROR naming path/stem/group
* T14 parity + placeholder resolution: the GATE's own render == writer files,
      no ``{{`` -- grades the ``variables`` plumbing, plus the root-invariance
      variant that exercises a project-scoped guardrail override
* T15 regression: with the A2.1 overlay disabled the gate reports ``a2a``
* T16 unrenderable (native-rules ``channel: skill``) claimant -> one ERROR
* IC-8 whole-provider render failure -> unrenderable ERROR, never a silent skip

Run: python3 -m pytest -q tests/test_shared_skills_conflict.py \
        --basetemp=/var/tmp/pytest-1427-t5
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
import yaml

_TESTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TESTS_DIR.parent
for _path in (str(_TESTS_DIR), str(_REPO_ROOT / "scripts")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from lib import shared_skills as shared_skills_module  # noqa: E402
from lib.active_set import compute_active_set  # noqa: E402
from lib.config import build_variables  # noqa: E402
from lib.consistency.report import Severity, print_report  # noqa: E402
from lib.consistency.shared_skills import (  # noqa: E402
    CHECK_SHARED_SKILLS,
    check_shared_skills_conflict,
)
from lib.log import SyncLog  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402
from lib.rules import render_skill_channel_bodies, sync_embedded_rule_files  # noqa: E402
from lib.shared_skills import resolve_skills_targets  # noqa: E402

#: The co-located pair from the issue: Codex always writes ``.agents/skills``,
#: Gemini only does so on its ``antigravity`` surface profile.
_PAIR = ("Codex", "Gemini")
_SHARED = ".agents/skills"
_REGISTRY_LABEL = "config/ai-providers.yaml"


# ---------------------------------------------------------------------------
# Real-registry helpers (T2/T12/T13/T14/T15)
# ---------------------------------------------------------------------------

def _shared_config(**overrides) -> dict:
    config = {
        "project": {"name": "shared-skills-scratch", "prefix": "ss"},
        "ai-providers": list(_PAIR),
        "provider-options": {"Gemini": {"surface-profile": "antigravity"}},
        "roles": ["developer"],
        # The lazy preset is what routes the stems to ``channel: skill`` at all.
        "rules-preset": "lazy",
    }
    config.update(overrides)
    return config


def _real_registry(project_root: Path, config: dict | None = None) -> dict:
    """Profile-applied registry, exactly what ``--validate`` hands the gate."""
    return load_providers_config(_REPO_ROOT, config or _shared_config())


def _real_env(project_root: Path, config: dict | None = None):
    """``(provider_config, variables, active_set)`` for a real gate call."""
    config = config or _shared_config()
    variables, _warnings = build_variables(config, _REPO_ROOT, project_root)
    active_set = compute_active_set(config, _REPO_ROOT, project_root, warn_sink=[])
    return _real_registry(project_root, config), variables, active_set


def _gate(provider_config, config, variables, active_set, **gate_kwargs):
    return check_shared_skills_conflict(
        _REPO_ROOT, provider_config, config, variables, active_set,
        **gate_kwargs,
    )


def _spy_gate(monkeypatch, provider_config, config, variables, active_set,
              **gate_kwargs):
    """Run the gate with a spy on its own render seam.

    Returns ``(findings, {provider: bodies})`` where ``bodies`` is exactly what
    ``check_shared_skills_conflict`` rendered -- the spy delegates to the real
    renderer and records the result. Asserting on *this* dict is what makes a
    ``variables=None`` regression at the gate's call site (or in the
    ``--validate`` wiring that feeds it) fail the test; a second, direct
    renderer call in the test body would mask it (review round 1, HIGH-1).
    """
    from lib.consistency import shared_skills as check_module

    seen: list[tuple[str, dict[str, str]]] = []
    real = render_skill_channel_bodies

    def _record(*args, **kwargs):
        bodies = real(*args, **kwargs)
        seen.append((args[3], bodies))
        return bodies

    monkeypatch.setattr(check_module, "render_skill_channel_bodies", _record)
    findings = _gate(provider_config, config, variables, active_set, **gate_kwargs)
    gate_bodies: dict[str, dict[str, str]] = {}
    for provider, bodies in seen:
        gate_bodies.setdefault(provider, bodies)
    return findings, gate_bodies


# ---------------------------------------------------------------------------
# Synthetic helpers (T1/T3/T4/T5/T16)
# ---------------------------------------------------------------------------

def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _synthetic_root(tmp_path: Path, sources: dict[str, str]) -> Path:
    """Minimal framework root: only the rule sources the renderer reads."""
    root = tmp_path / "agent-meta"
    for name, content in sources.items():
        _write(root / "rules" / "1-generic" / name, content)
    return root


def _lazy_entry(skills_dir: str, **extra) -> dict:
    entry = {
        "has_rules": False,
        "skills_dir": skills_dir,
        "rules_read_channels": ["embedded", "skills"],
    }
    entry.update(extra)
    return entry


def _synthetic_gate(root: Path, config: dict, provider_config: dict,
                    project_root: Path):
    return check_shared_skills_conflict(
        root, provider_config, config, {}, frozenset(),
    )


# ===========================================================================
# T2 -- the shipped pair renders identical bodies (task 4, kept verbatim)
# ===========================================================================

def test_shared_pair_renders_identical_rule_bodies(tmp_path):
    """T2: the two co-owners of one skills directory render the same bytes.

    Load-bearing distinctions:

    * the real bundle (``build_variables``) is required -- with ``None`` both
      bodies would carry the same unresolved ``{{...}}`` literals and pass for
      the wrong reason;
    * the real ``active_set`` is required -- ``None`` collapses the topology
      derivation to ``subagent`` for every provider;
    * the bodies must arrive *frontmatter included*, i.e. exactly what lands in
      ``<skills_dir>/<stem>/SKILL.md``.

    Both stems that were actually divergent before task 4 are asserted: the
    runtime-gate tier (``a2a-delegation-gates``) and the provider-scoped
    pending-tasks path (``lifecycle-tasks``).
    """
    config = _shared_config()
    provider_config = load_providers_config(_REPO_ROOT, config)
    targets = resolve_skills_targets(config, provider_config, _REPO_ROOT)
    assert targets, "the pair must resolve to a skills target"
    assert len(set(targets.values())) == 1, targets

    variables, _ = build_variables(config, _REPO_ROOT, tmp_path)
    active_set = compute_active_set(config, _REPO_ROOT, tmp_path, warn_sink=[])

    bodies = {
        provider: render_skill_channel_bodies(
            _REPO_ROOT, tmp_path, config, provider, provider_config,
            variables, SyncLog(), active_set=active_set,
        )
        for provider in _PAIR
    }

    for stem in ("a2a-delegation-gates", "lifecycle-tasks"):
        for provider in _PAIR:
            assert stem in bodies[provider], (provider, stem)
            assert "{{" not in bodies[provider][stem], (provider, stem)
        left, right = (bodies[provider][stem] for provider in _PAIR)
        assert left == right, f"{stem} diverges between the co-located providers"


# ===========================================================================
# T1 -- divergent pair on one skills_dir -> exactly one ERROR
# ===========================================================================

def test_divergent_shared_pair_reports_exactly_one_error(tmp_path):
    """T1: two co-owners with different bytes -> one ``ERROR`` per (path, stem).

    Synthetic registry (the shipped one cannot be made divergent without
    editing data): ``Alpha``/``Beta`` claim ``.shared/skills`` and differ only
    in a provider-scoped placeholder (``PENDING_TASKS_FILE``), which is the
    real bug class (the second historical divergence,
    ``lifecycle-tasks``).
    """
    root = _synthetic_root(tmp_path, {
        "divergent.md": "# Divergent\n\nPending: `{{PENDING_TASKS_FILE}}`.\n",
        "same.md": "# Same\n\nIdentical body.\n",
    })
    config = {
        "ai-providers": ["Alpha", "Beta"],
        "rules": {"divergent": {"embed": False}, "same": {"embed": False}},
    }
    provider_config = {
        "Alpha": _lazy_entry(".shared/skills", pending_tasks_file=".alpha/pending.md"),
        "Beta": _lazy_entry(".shared/skills", pending_tasks_file=".beta/pending.md"),
    }

    findings = _synthetic_gate(root, config, provider_config, tmp_path)

    assert len(findings) == 1, [f.message for f in findings]
    finding = findings[0]
    assert finding.severity == Severity.ERROR
    assert finding.check == CHECK_SHARED_SKILLS == "shared-skills-conflict"
    assert finding.file == _REGISTRY_LABEL
    assert ".shared/skills" in finding.message
    assert "divergent" in finding.message
    assert "Alpha" in finding.message and "Beta" in finding.message
    assert "rule-channel" in finding.message


# ===========================================================================
# T3 / T4 -- no shared target -> no finding
# ===========================================================================

def test_disjoint_skills_dirs_report_nothing(tmp_path):
    """T3: two providers on different directories never collide."""
    root = _synthetic_root(tmp_path, {
        "divergent.md": "# Divergent\n\nPending: `{{PENDING_TASKS_FILE}}`.\n",
    })
    config = {
        "ai-providers": ["Alpha", "Beta"],
        "rules": {"divergent": {"embed": False}},
    }
    provider_config = {
        "Alpha": _lazy_entry(".alpha/skills", pending_tasks_file=".alpha/pending.md"),
        "Beta": _lazy_entry(".beta/skills", pending_tasks_file=".beta/pending.md"),
    }

    assert shared_skills_module.shared_skills_dirs(
        resolve_skills_targets(config, provider_config, root)) == {}
    assert _synthetic_gate(root, config, provider_config, tmp_path) == []


def test_single_provider_reports_nothing(tmp_path):
    """T4: one configured provider is never shared (R4)."""
    root = _synthetic_root(tmp_path, {
        "divergent.md": "# Divergent\n\nPending: `{{PENDING_TASKS_FILE}}`.\n",
    })
    config = {"ai-providers": ["Alpha"], "rules": {"divergent": {"embed": False}}}
    provider_config = {
        "Alpha": _lazy_entry(".shared/skills", pending_tasks_file=".alpha/pending.md"),
        "Beta": _lazy_entry(".shared/skills", pending_tasks_file=".beta/pending.md"),
    }

    targets = resolve_skills_targets(config, provider_config, root)
    assert shared_skills_module.skills_dir_is_shared(targets, "Alpha") is False
    assert _synthetic_gate(root, config, provider_config, tmp_path) == []


# ===========================================================================
# T5 -- a stem only one claimant renders is not a collision
# ===========================================================================

def test_stem_rendered_by_one_provider_only_is_not_a_finding(tmp_path):
    """T5: different *files*, no collision -- ``same`` is equal, ``only-beta``
    is skipped for Alpha via the per-provider preset key, so there is nothing
    to compare for it."""
    root = _synthetic_root(tmp_path, {
        "same.md": "# Same\n\nIdentical body.\n",
        "only-beta.md": "# Only Beta\n\nPending: `{{PENDING_TASKS_FILE}}`.\n",
    })
    config = {
        "ai-providers": ["Alpha", "Beta"],
        "rules": {
            "same": {"embed": False},
            # ``provider_opts_skip`` reads the lowercase provider key.
            "only-beta": {"embed": False, "alpha": "skip"},
        },
    }
    provider_config = {
        "Alpha": _lazy_entry(".shared/skills", pending_tasks_file=".alpha/pending.md"),
        "Beta": _lazy_entry(".shared/skills", pending_tasks_file=".beta/pending.md"),
    }

    assert _synthetic_gate(root, config, provider_config, tmp_path) == []


# ===========================================================================
# T9 -- exit code when the gate reports an ERROR
# ===========================================================================

def test_validate_exit_code_follows_the_gate_findings(tmp_path, capsys):
    """T9: ``--validate`` exits non-zero when the gate reports an ERROR.

    Two halves:

    (a) **CLI end-to-end** with a deterministic divergent fixture that needs no
        registry edit -- the shipped pair plus a provider-scoped
        ``subagent_permissions.provider-overrides`` entry (the unsupported
        configuration §C1.4/R12 names). ``--validate`` must print a
        ``shared-skills-conflict`` line and exit ``1``.
    (b) the rc derivation ``_handle_validate`` uses for the in-process list
        (``print_report`` -> ``1`` iff a finding is ``Severity.ERROR``,
        ``scripts/lib/cli_commands.py:2033``/``:2054``).

    The CLI half is slow (~25 s: it is a full ``--validate``), which is why the
    rest of the matrix stays in-process.
    """
    project = tmp_path / "cli-project"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        'agent-meta-version: "2.0.0-beta.10"\n'
        "ai-providers:\n- Codex\n- Gemini\n"
        "dod-preset: rapid-prototyping\n"
        "rules-preset: lazy\n"
        "provider-options:\n  Gemini:\n    surface-profile: antigravity\n"
        "subagent_permissions:\n  mode: strict\n  provider-overrides:\n"
        '    Codex:\n      mode: "off"\n'
        "variables:\n  PROJECT_NAME: t5cli\n  PROJECT_PREFIX: t5\n"
        "  AGENT_META_REPO: example/agent-meta\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    result = subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py"),
         "--config", str(project / ".meta-config" / "project.yaml"), "--validate"],
        cwd=project, capture_output=True, text=True, timeout=300,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 1, output[-2000:]
    assert CHECK_SHARED_SKILLS in result.stdout
    assert "'a2a-delegation-gates'" in result.stdout
    assert ".agents/skills" in result.stdout

    # (b) in-process rc derivation
    root = _synthetic_root(tmp_path, {
        "divergent.md": "# Divergent\n\nPending: `{{PENDING_TASKS_FILE}}`.\n",
    })
    config = {
        "ai-providers": ["Alpha", "Beta"],
        "rules": {"divergent": {"embed": False}},
    }
    provider_config = {
        "Alpha": _lazy_entry(".shared/skills", pending_tasks_file=".alpha/pending.md"),
        "Beta": _lazy_entry(".shared/skills", pending_tasks_file=".beta/pending.md"),
    }
    findings = _synthetic_gate(root, config, provider_config, tmp_path)
    assert [f.severity for f in findings] == [Severity.ERROR]
    assert print_report(findings, tmp_path, changed_only=False) == 1
    capsys.readouterr()  # swallow the report body

    # A clean finding list keeps the exit code at 0.
    assert print_report([], tmp_path, changed_only=False) == 0
    capsys.readouterr()


# ===========================================================================
# T11 -- residual guard: caller-bundle placeholders stay out of skill stems
# ===========================================================================

def test_no_channel_skill_preset_stem_uses_a_caller_bundle_placeholder():
    """T11 (R14): ``PIPELINE_DETAILS_DIR`` / ``ROUTING_DETAILS_PATH`` are not
    produced by ``_merged_rule_vars``; they only exist in the caller bundle.
    A ``channel: skill`` stem that interpolated one would render a literal
    ``{{...}}`` in the gate (and a project value in the writer) -- so the
    residual must not widen silently.
    """
    presets_doc = yaml.safe_load(
        (_REPO_ROOT / "config" / "rules-presets.yaml").read_text(encoding="utf-8"))
    skill_stems: set[str] = set()
    for preset in (presets_doc.get("presets") or {}).values():
        if not isinstance(preset, dict):
            continue
        for stem, opts in preset.items():
            if isinstance(opts, dict) and opts.get("channel") == "skill":
                skill_stems.add(stem)
    assert skill_stems, "no channel: skill stem found -- the guard would be vacuous"

    sources = {
        path.stem: path
        for path in sorted((_REPO_ROOT / "rules").rglob("*.md"))
    }
    checked = 0
    for stem in sorted(skill_stems):
        source = sources.get(stem)
        if source is None:
            # mcp-<server>/tool-<name> stems come from registries, not rules/.
            continue
        checked += 1
        text = source.read_text(encoding="utf-8")
        assert "PIPELINE_DETAILS_DIR" not in text, stem
        assert "ROUTING_DETAILS_PATH" not in text, stem
    assert checked >= 5, f"only {checked} preset stems resolved to rule sources"


# ===========================================================================
# T12 -- the gate is green *because* the entry is discovery-resolved
# ===========================================================================

def test_gate_is_green_because_the_entry_is_discovery_resolved(tmp_path, monkeypatch):
    """T12 (seam-targeted, both directions).

    Part 1 -- real, unpatched resolution: zero findings for the shipped pair.

    Part 2 -- the *render* seam bypassed: if the renderer saw the raw entry
    (``.gemini/skills``) while the target set stayed ``.agents/skills``, the
    ``artifact-locations`` stem (``rules/1-generic/artifact-locations.md:3``
    interpolates ``{{SKILLS_DIR}}``) must diverge. That is exactly one finding.

    A blanket ``lambda pc: pc`` patch cannot express part 2, and this test
    asserts *why*: ``resolve_skills_targets`` and the renderer share the one
    helper (IC-9, "one seam, one name"), so a blanket identity patch also
    collapses the target set to ``{Codex: .agents/skills, Gemini:
    .gemini/skills}`` -- no shared path, no comparison. That is the same trap
    the spec names for patching ``resolve_discovery_paths``. The stub therefore
    applies identity only on the render call; the target set stays real. This
    deviation from the literal "patch the helper" wording is a spec defect
    (T12 as written is unreachable under §A1 rule 2), reported in the task log.
    """
    config = _shared_config()
    provider_config, variables, active_set = _real_env(tmp_path, config)

    # Part 1: real resolution -> the pair is shared and byte-identical.
    assert resolve_skills_targets(config, provider_config, _REPO_ROOT) == {
        "Codex": _SHARED, "Gemini": _SHARED,
    }
    assert _gate(provider_config, config, variables, active_set) == []

    real_seam = shared_skills_module._effective_entry_for_render

    def _identity_in_the_renderer_only(pc, _real=real_seam):
        # ``lib.rules`` is the renderer side (IC-5/IC-9); ``lib.shared_skills``
        # is the target-resolution side (§A1 rule 2). Only the former is
        # bypassed, so the target set stays real and the comparison stays
        # reachable.
        #
        # Fragility, on purpose: the dispatch key is the *immediate caller's*
        # module (``sys._getframe(1)``). It is fail-closed -- if the renderer's
        # call is ever wrapped or moved into a helper, the frame is no longer
        # ``lib.rules`` and the stub silently goes inert, so part 2 would fail
        # loudly with zero findings rather than pass for the wrong reason.
        # The literal spec patch (a blanket ``lambda pc: pc``) is not
        # expressible instead: the one seam feeds ``resolve_skills_targets``
        # too, collapsing the target set to ``{}`` and making the finding
        # arithmetically unreachable (see the counterfactual at the end).
        if sys._getframe(1).f_globals.get("__name__") == "lib.rules":
            return dict(pc)
        return _real(pc)

    monkeypatch.setattr(
        shared_skills_module, "_effective_entry_for_render", _identity_in_the_renderer_only,
    )
    findings = _gate(provider_config, config, variables, active_set)
    assert [f.check for f in findings] == [CHECK_SHARED_SKILLS], [
        f.message for f in findings]
    assert len(findings) == 1, [f.message for f in findings]
    assert "artifact-locations" in findings[0].message
    assert _SHARED in findings[0].message
    assert "Codex" in findings[0].message and "Gemini" in findings[0].message
    assert findings[0].severity == Severity.ERROR

    # Documented counterfactual of the literal spec patch: the shared target
    # itself disappears, so the finding is unreachable by construction.
    monkeypatch.setattr(shared_skills_module, "_effective_entry_for_render", lambda pc: pc)
    assert resolve_skills_targets(config, provider_config, _REPO_ROOT) == {
        "Codex": _SHARED, "Gemini": ".gemini/skills",
    }
    assert _gate(provider_config, config, variables, active_set) == []


# ===========================================================================
# T13 -- provider-scoped override on a shared dir -> ERROR
# ===========================================================================

def test_provider_scoped_override_on_a_shared_dir_is_reported(tmp_path):
    """T13 (§C1.4, R1/R12): a ``subagent_permissions.provider-overrides``
    entry makes ``a2a-delegation-gates`` diverge on the shared path. That
    configuration is unsupported and fails closed -- naming path, stem and the
    sorted provider group.
    """
    config = _shared_config(
        subagent_permissions={"mode": "strict", "provider-overrides": {"Codex": {"mode": "off"}}},
    )
    provider_config, variables, active_set = _real_env(tmp_path, config)

    findings = _gate(provider_config, config, variables, active_set)

    assert len(findings) == 1, [f.message for f in findings]
    finding = findings[0]
    assert finding.severity == Severity.ERROR
    assert finding.check == CHECK_SHARED_SKILLS
    assert finding.file == _REGISTRY_LABEL
    assert _SHARED in finding.message
    assert "a2a-delegation-gates" in finding.message
    assert "Codex, Gemini" in finding.message
    assert "rule-channel" in finding.message


# ===========================================================================
# T14 -- parity with the writer + the variables bundle was passed
# ===========================================================================

def test_gate_render_matches_written_files_for_every_shared_provider(tmp_path, monkeypatch):
    """T14 (AC-1427-6, §C1.3/IC-8): grades the GATE's own render.

    Every assertion runs on the dict the gate produced (``_spy_gate`` records
    it at the gate's render seam), not on a second direct renderer call: only
    that shape fails when the gate -- or the ``--validate`` wiring feeding it
    -- passes ``variables=None``. A ``None`` bundle leaves
    ``{{A2A_MAX_DEPTH}}``/``{{A2A_T_SIZE_LIMIT}}``/``{{ARTIFACT_*}}`` literal,
    so ``"{{" not in body`` on the gate's dict is the plumbing assertion
    (review round 1, HIGH-1).

    Byte parity has two directions:
    (a) the two claimants of one path render identical bytes through the gate;
    (b) the gate's bytes equal the writer's on-disk files. (b) needs one
        precondition -- the throw-away project carries no
        ``.meta-config/plugin-catalog.yaml``, so the only ``project_root``-
        sensitive input agrees across the two roots. The next test exercises
        the case where it does *not* and pins the invariance rule that makes
        the gate's ``agent_meta_root``-as-project-root substitution safe.
    """
    config = _shared_config()
    provider_config, variables, active_set = _real_env(tmp_path, config)
    project_root = tmp_path / "project"
    writer_variables, _ = build_variables(config, _REPO_ROOT, project_root)
    writer_active_set = compute_active_set(
        config, _REPO_ROOT, project_root, warn_sink=[])

    findings, gate_bodies = _spy_gate(
        monkeypatch, provider_config, config, variables, active_set)

    assert findings == []
    assert sorted(gate_bodies) == sorted(_PAIR), sorted(gate_bodies)
    assert gate_bodies["Codex"], "the gate rendered nothing -- assertion vacuous"

    for provider, bodies in gate_bodies.items():
        for stem, text in bodies.items():
            assert "{{" not in text, (provider, stem)

    # (a) both co-owners land on the same bytes, stem for stem.
    assert gate_bodies["Codex"] == gate_bodies["Gemini"]

    # (b) the gate's bytes are the writer's files.
    for provider, gate in gate_bodies.items():
        sync_embedded_rule_files(
            _REPO_ROOT, project_root, config, SyncLog(), False,
            variables=writer_variables, provider=provider,
            provider_config=provider_config, active_set=writer_active_set,
        )
        for stem, text in gate.items():
            on_disk = project_root / _SHARED / stem / "SKILL.md"
            assert on_disk.read_text(encoding="utf-8") == text, (provider, stem)


def test_gate_ignores_the_project_root_when_it_moves_project_scoped_inputs(
        tmp_path, monkeypatch):
    """T14 variant: a direct caller's ``agent_meta_root``-as-project-root
    residual is safe only by *invariance*, and this test exercises a project
    root where the substitution actually changes bytes.

    ``--validate`` passes the real project root now (M1); this test calls the
    gate directly (no ``project_root``), so the documented fallback applies.
    A consumer ``.meta-config/plugin-catalog.yaml`` overrides the blocked-tool
    list of ``home-assistant``; with ``mcp-guardrails`` routed to the lazy
    channel (``rules: {mcp-guardrails: {channel: skill}}``) that list reaches a
    rendered body. The gate renders with ``agent_meta_root`` as project root,
    the writer with the consumer root -- so the guardrail body legitimately
    differs between the two.

    Invariance is the property that makes that harmless: the input is
    provider-agnostic, so both claimants shift equally and
    ``gate_diff == writer_diff``. The test pins exactly that, and asserts the
    shifted stem, so it cannot go vacuous.
    """
    consumer = tmp_path / "consumer"
    (consumer / ".meta-config").mkdir(parents=True)
    (consumer / ".meta-config" / "plugin-catalog.yaml").write_text(
        "plugins:\n"
        "  home-assistant:\n"
        "    tools:\n"
        "      blocked:\n"
        "      - consumer-only-tool\n",
        encoding="utf-8",
    )
    config = _shared_config(
        rules={"mcp-guardrails": {"channel": "skill"}},
        plugins={"home-assistant": {"enabled": True}},
    )
    provider_config = _real_registry(consumer, config)
    gate_variables, _ = build_variables(config, _REPO_ROOT, consumer)
    gate_active_set = compute_active_set(config, _REPO_ROOT, consumer, warn_sink=[])

    findings, gate_bodies = _spy_gate(
        monkeypatch, provider_config, config, gate_variables, gate_active_set)
    assert findings == []
    assert sorted(gate_bodies) == sorted(_PAIR), sorted(gate_bodies)

    writer_bodies: dict[str, dict[str, str]] = {}
    for provider in _PAIR:
        sync_embedded_rule_files(
            _REPO_ROOT, consumer, config, SyncLog(), False,
            variables=gate_variables, provider=provider,
            provider_config=provider_config, active_set=gate_active_set,
        )
        writer_bodies[provider] = {
            stem: (consumer / _SHARED / stem / "SKILL.md").read_text(encoding="utf-8")
            for stem in gate_bodies[provider]
        }

    for label, rendered in (("gate", gate_bodies), ("writer", writer_bodies)):
        for provider, bodies in rendered.items():
            for stem, text in bodies.items():
                assert "{{" not in text, (label, provider, stem)
        assert rendered["Codex"] == rendered["Gemini"], label

    # The root substitution is load-bearing for this stem -- otherwise the
    # invariance assertion below would be vacuous. The consumer-only tool name
    # comes from the fixture, so the assertion does not depend on catalog data.
    assert "mcp-guardrails" in gate_bodies["Codex"]
    assert "mcp-guardrails" in writer_bodies["Codex"]
    assert "consumer-only-tool" not in gate_bodies["Codex"]["mcp-guardrails"]
    assert "consumer-only-tool" in writer_bodies["Codex"]["mcp-guardrails"]
    assert (gate_bodies["Codex"]["mcp-guardrails"]
            != writer_bodies["Codex"]["mcp-guardrails"])


# ===========================================================================
# M1 -- a source-based project rule resolves against the real project root
# ===========================================================================

def test_source_based_project_rule_uses_the_real_project_root(tmp_path, monkeypatch):
    """M1: ``--validate`` passes the real root, so a source rule renders.

    Without it the gate resolves ``source: docs/team/house-style.md`` against
    the framework checkout, raises ``FileNotFoundError`` and reports a false
    ``shared-skills-conflict`` unrenderable ERROR.
    """
    project = tmp_path / "project"
    _write(project / "docs" / "team" / "house-style.md", "# House\n\nBody.\n")
    config = _shared_config(rules={"house-style": {
        "source": "docs/team/house-style.md", "channel": "skill",
    }})
    provider_config, variables, active_set = _real_env(project, config)

    findings, gate_bodies = _spy_gate(
        monkeypatch, provider_config, config, variables, active_set,
        project_root=project)

    assert findings == [], [finding.message for finding in findings]
    assert sorted(gate_bodies) == sorted(_PAIR), sorted(gate_bodies)
    for provider in _PAIR:
        assert "house-style" in gate_bodies[provider], (
            provider, sorted(gate_bodies[provider]))


# ===========================================================================
# T15 -- regression: the A2.1 overlay is what makes the shipped pair green
# ===========================================================================

def test_gate_reports_a2a_when_the_overlay_is_disabled(tmp_path, monkeypatch):
    """T15: with the A2.1 overlay patched to a no-op the tier bundle leaks
    (``advisory`` vs ``hook``) and the gate must report ``a2a-delegation-gates``
    for the shipped pair -- proving the bundle + overlay are load-bearing, and
    matching the documented rollback behaviour (spec §Rollback 2).
    """
    config = _shared_config()
    provider_config, variables, active_set = _real_env(tmp_path, config)
    assert _gate(provider_config, config, variables, active_set) == []

    monkeypatch.setattr(
        shared_skills_module, "skills_dir_is_shared", lambda *a, **k: False,
    )
    findings = _gate(provider_config, config, variables, active_set)

    messages = [f.message for f in findings]
    assert any("a2a-delegation-gates" in m for m in messages), messages
    assert all(f.severity == Severity.ERROR for f in findings)
    assert all(f.check == CHECK_SHARED_SKILLS for f in findings)


# ===========================================================================
# IC-8 error contract: input defect silent, render-layer SyncError loud
# ===========================================================================

def test_malformed_registry_yields_no_findings(tmp_path):
    """IC-8: an input defect never aborts ``--validate``."""
    for provider_config in (None, [], "nope", {"Alpha": "not-a-mapping"}):
        assert check_shared_skills_conflict(
            _REPO_ROOT, provider_config, {"ai-providers": ["Alpha"]}, {}, frozenset(),
        ) == []
    assert check_shared_skills_conflict(
        _REPO_ROOT, {"Alpha": {"skills_dir": ".s"}}, None, None, None,
    ) == []


def test_unreadable_rule_source_skips_only_that_stem(tmp_path):
    """IC-8: ``UnicodeDecodeError`` on one source skips that stem for that
    provider -- the readable divergent stem is still compared."""
    root = _synthetic_root(tmp_path, {"ok.md": "# Ok\n\nPending: `{{PENDING_TASKS_FILE}}`.\n"})
    (root / "rules" / "1-generic" / "bad.md").write_bytes(b"# Bad\n\xff\xfe\n")
    config = {
        "ai-providers": ["Alpha", "Beta"],
        "rules": {"bad": {"embed": False}, "ok": {"embed": False}},
    }
    provider_config = {
        "Alpha": _lazy_entry(".shared/skills", pending_tasks_file=".alpha/pending.md"),
        "Beta": _lazy_entry(".shared/skills", pending_tasks_file=".beta/pending.md"),
    }

    findings = _synthetic_gate(root, config, provider_config, tmp_path)
    assert [f.message.count("'ok'") for f in findings] == [1], [f.message for f in findings]
    assert not any("'bad'" in f.message for f in findings)


def test_whole_provider_render_failure_is_an_error_not_a_silent_skip(
        tmp_path, monkeypatch):
    """§C1.3 (review round 1, MEDIUM-3): a claimant whose render fails **as a
    whole** must stay in the comparison as an unrenderable ERROR.

    A dropped claimant recreates the blind spot this check exists for, so the
    fail-closed direction is ERROR, never silent exclusion. Both ways
    ``_render_or_skip_unreadable`` can give up are exercised:

    (a) the retry also fails -- an unreadable stem exists, so the skip-config
        retry runs, and raises again;
    (b) the source set is not enumerable at all -- ``collect_rule_sources``
        raises, so there is nothing to skip and the fallback bails.
    """
    from lib import rules as rules_module
    from lib.consistency import shared_skills as check_module

    root = _synthetic_root(tmp_path, {"common.md": "# Common\n\nbody\n"})
    config = {
        "ai-providers": ["Alpha", "Beta"],
        "rules": {"common": {"embed": False}},
    }
    provider_config = {
        "Alpha": _lazy_entry(".shared/skills"),
        "Beta": _lazy_entry(".shared/skills"),
    }

    def _always_unreadable(*_args, **_kwargs):
        raise OSError("simulated read failure")

    def _assert_unrenderable_pair(findings):
        assert len(findings) == 2, [f.message for f in findings]
        for finding in findings:
            assert finding.severity == Severity.ERROR
            assert finding.check == CHECK_SHARED_SKILLS
            assert finding.file == _REGISTRY_LABEL
            assert ".shared/skills" in finding.message
            assert "claimant not renderable" in finding.message
            # §C1.3: the sorted co-claimant group, not just the failing one.
            assert "Alpha, Beta" in finding.message
            assert "could not be read" in finding.message
            assert "rule-channel" in finding.message
        assert any("Beta cannot" in f.message for f in findings), [
            f.message for f in findings]

    # (a) unreadable source detected, retry raises again.
    (root / "rules" / "1-generic" / "bad.md").write_bytes(b"# Bad\n\xff\xfe\n")
    monkeypatch.setattr(
        check_module, "render_skill_channel_bodies", _always_unreadable)
    _assert_unrenderable_pair(
        _synthetic_gate(root, config, provider_config, tmp_path))

    # (b) the source set cannot be enumerated.
    (root / "rules" / "1-generic" / "bad.md").unlink()

    def _no_sources(*_args, **_kwargs):
        raise OSError("simulated enumeration failure")

    monkeypatch.setattr(rules_module, "collect_rule_sources", _no_sources)
    _assert_unrenderable_pair(
        _synthetic_gate(root, config, provider_config, tmp_path))


def test_render_layer_sync_error_propagates(tmp_path, monkeypatch):
    """IC-8: an unresolved-placeholder ``SyncError`` is inherited from the
    writer and must fail loud -- never a silent ``[]``."""
    from lib import consistency  # noqa: F401  (import for clarity)
    from lib.consistency import shared_skills as check_module
    from lib.errors import SyncError

    root = _synthetic_root(tmp_path, {"ok.md": "# Ok\n\nbody\n"})
    config = {"ai-providers": ["Alpha", "Beta"], "rules": {"ok": {"embed": False}}}
    provider_config = {
        "Alpha": _lazy_entry(".shared/skills"),
        "Beta": _lazy_entry(".shared/skills"),
    }

    def _boom(*_args, **_kwargs):
        raise SyncError("unresolved {{PLACEHOLDER}} in rules/1-generic/ok.md")

    monkeypatch.setattr(check_module, "render_skill_channel_bodies", _boom)
    with pytest.raises(SyncError):
        _synthetic_gate(root, config, provider_config, tmp_path)


# ===========================================================================
# T16 -- unrenderable claimant fails closed
# ===========================================================================

def test_native_rules_claimant_on_a_shared_path_is_one_error(tmp_path):
    """T16 (§C1.2/§C1.3): a native-rules provider with the ``channel: skill``
    capability renders through ``sync_rules``, not through
    ``render_skill_channel_bodies``. On a shared path that must be one ERROR for
    ``(path, provider)`` -- never a silent exclusion from the comparison.
    """
    root = _synthetic_root(tmp_path, {
        "common.md": "# Common\n\nIdentical body.\n",
    })
    config = {
        "ai-providers": ["Native", "Lazy"],
        "rules": {"common": {"embed": False}},
    }
    provider_config = {
        "Native": {
            "has_rules": True,
            "skills_dir": ".shared/skills",
            "capabilities": ["native-skill-channel"],
            "rules_read_channels": ["native-rules-dir", "skills"],
        },
        "Lazy": _lazy_entry(".shared/skills"),
    }

    findings = _synthetic_gate(root, config, provider_config, tmp_path)

    assert len(findings) == 1, [f.message for f in findings]
    finding = findings[0]
    assert finding.severity == Severity.ERROR
    assert finding.check == CHECK_SHARED_SKILLS
    assert finding.file == _REGISTRY_LABEL
    assert ".shared/skills" in finding.message
    assert "Native" in finding.message
    # §C1.3: the sorted co-claimant group, not just the failing claimant.
    assert "Lazy, Native" in finding.message
    assert "rule-channel" in finding.message
    assert "render" in finding.message.lower()


# ===========================================================================
# Fail-closed resolution errors (#1593)
# ===========================================================================

def test_target_resolution_failure_is_an_error_finding(monkeypatch):
    """A resolution failure must not silently disable the whole check."""
    from lib.consistency import shared_skills as check_module

    def _boom(*_args, **_kwargs):
        raise RuntimeError("synthetic resolution failure")

    monkeypatch.setattr(check_module, "resolve_skills_targets", _boom)
    findings = check_shared_skills_conflict(
        _REPO_ROOT, {"Codex": {}, "Gemini": {}}, _shared_config(), None, None)

    assert len(findings) == 1
    finding = findings[0]
    assert finding.severity == Severity.ERROR
    assert finding.check == CHECK_SHARED_SKILLS
    assert finding.file == _REGISTRY_LABEL
    assert "RuntimeError" in finding.message
    assert "synthetic resolution failure" in finding.message
    assert "Codex" in finding.message and "Gemini" in finding.message


def test_capability_registry_failure_is_an_error_finding(monkeypatch):
    """A failing capability load must be visible, not a silent ``{}``."""
    from lib.consistency import shared_skills as check_module

    def _boom(_root):
        raise RuntimeError("synthetic capability failure")

    monkeypatch.setattr(
        check_module, "resolve_skills_targets", lambda *_a, **_k: {"A": "shared"})
    monkeypatch.setattr(
        check_module, "shared_skills_dirs", lambda _targets: {"shared": ["A", "B"]})
    monkeypatch.setattr(check_module, "load_provider_capabilities", _boom)

    findings = check_shared_skills_conflict(_REPO_ROOT, {}, {}, None, None)

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert findings[0].check == CHECK_SHARED_SKILLS
    assert "RuntimeError" in findings[0].message
