"""Coverage invariant for the check-only measurement of #1475.

The measurement of the two hash sinks is only as good as its **coverage**: the
overlay records what the sync's writers said they would write or remove, and
the would-be payload records what the drift baseline would store. A writer that
writes a generated file without telling either side is invisible, and a silent
under-report is indistinguishable from "nothing changed" -- the failure mode
that made #1475 survive a green test suite.

Per-writer recording is a structurally unbounded tail: every ``dry_run``
branch ``return``\\ s before any write funnel, so each new writer must remember
to record. This module closes that tail with an invariant instead:

* the sync's own :class:`lib.log.SyncLog` knows every action it would perform
  (dry runs log the same ``WRITE``/``COPY``/``DELETE`` lines a real run does);
* the overlay knows what it captured;
* the would-be payload knows which paths the baseline would hash.

:func:`coverage` collects those three facts on the producer side (inside the
``--hash-report`` run, where the overlay and the log are live). The consumer
(:mod:`lib.rebaseline_sync_measure`) compares them and turns any mismatch into
``gate="failed"``, i.e. ``cannot measure: <paths>`` -- a loud failure instead of
a quiet zero.

**What the invariant covers** (both directions, per measured path):

``logged-but-not-captured``
    The sync logged a would-write/would-remove action for a path inside a
    managed output tree (or one of the explicitly registered single files) but
    the overlay holds neither a pending write nor a pending removal for it.
    The path would change on disk and the measurement cannot see it.
``captured-but-not-stored``
    The overlay holds a pending write for such a path, but the would-be
    baseline has no key for it. The file would be written and then silently
    omitted from the stored baseline -- the "created file is invisible" class
    (#1475/B2/C2).

**What it cannot cover** (deliberately narrow, so the claim is checkable):

* a writer that writes a generated file *without* a ``SyncLog.action`` line of
  a write/remove kind **and** bypasses the overlay. Such a write leaves no
  trace on either side, so no set comparison can see it. Every writer that
  *does* log an action is covered even when it bypasses ``write_checked`` --
  which is exactly the class (``hooks/lib/*``, ``issue-labels.md``) that used
  to slip through;
* ``context-hashes.json``: that baseline is derived from content the context
  writer computes (``_record_static_hash``), not from the files it writes, so
  the file-action comparison does not apply to it. Its own chokepoint is
  covered by the ``B1`` tests instead;
* a *deactivated* provider: its output trees are not managed trees of an
  active provider any more, so writes/removals below them are out of scope
  here. The consumer handles that case with the provider-activity rule in
  :func:`lib.rebaseline_sync_measure.delta` (#1475/C7).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

#: Action tags that mean "this path would be written" (content writes).
WRITE_TAGS = frozenset(
    {"WRITE", "COPY", "CREATE", "UPDATE", "INIT", "GENERATE", "schema", "CLEANUP"}
)

#: Action tags that mean "this path would be removed".
REMOVE_TAGS = frozenset({"DELETE"})

#: A managed-index file is bookkeeping, never baseline content.
_INDEX_BASENAME_PREFIX = ".agent-meta-managed"

#: A pre-overwrite safety copy is not a generated artifact.
_BACKUP_MARK = ".sync-backup-"


def managed_dir_specs(provider: str, pc: dict) -> List[Tuple[str, Tuple[str, ...]]]:
    """``(dir_rel, extra_index_suffixes)`` per managed output tree of a provider.

    The single source of truth for *which* directories a provider's writers
    register in a ``.agent-meta-managed`` index. Consumed by
    :func:`lib.generated_file_drift._iter_managed_files` (the baseline
    enumeration) and by :func:`coverage` (the invariant), so the measurement
    and the check can never disagree about the population.

    Default literal fallbacks (".claude/hooks" etc.) mirror the established
    pattern in ``scan_injection_drift()`` -- correct today because only Claude
    omits these keys from ai-providers.yaml while having the capability.
    """
    from .pipelines import resolve_pipeline_details_dir

    specs: List[Tuple[str, Tuple[str, ...]]] = [
        (pc.get("skills_dir", ".claude/skills"), ()),
        (pc.get("agents_dir", ".claude/agents"), ()),
    ]
    if pc.get("has_hooks", False):
        specs.append((pc.get("hooks_dir", ".claude/hooks"), ()))
    if pc.get("has_rules", False):
        specs.append((pc.get("rules_dir", ".claude/rules"), ("mcp", "tools")))
    if pc.get("has_commands", False):
        specs.append((pc.get("commands_dir", ".claude/commands"), ()))
    if pc.get("has_plugins", False) and pc.get("plugin_dir"):
        # Runtime-gate plugin artifact (SPEC-OPENCODE-RUNTIME-GATE-2026-09-13,
        # IC-14): a managed tree only when the capability is declared.
        specs.append((pc["plugin_dir"], ()))
    specs.append((resolve_pipeline_details_dir(pc, provider), ()))
    return specs


def registered_single_files(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    provider_config: dict,
    active_providers: Iterable[str],
) -> Set[str]:
    """Project-relative generated files the baseline registers outside a tree.

    Mirrors exactly what :func:`lib.generated_file_drift.capture_generated_file_hashes`
    adds on top of the managed-tree walk: the resolved platform defaults, the
    issue-label doc, the optional tracker templates, every active provider's
    routing detail file and its context adapter file (``per-provider``
    topology only). Fail-soft: an unresolvable piece contributes nothing, same
    contract as the drift stages themselves.
    """
    from .intent_routing import resolve_routing_detail_path
    from .generated_file_drift import (
        ISSUE_LABELS_DOC_REL,
        PLATFORM_DEFAULTS_RESOLVED_REL,
        _adapter_file_for_provider,
        issue_template_rel_paths,
    )

    rels: Set[str] = {PLATFORM_DEFAULTS_RESOLVED_REL, ISSUE_LABELS_DOC_REL}
    rels.update(issue_template_rel_paths(agent_meta_root, config or {}))
    for provider in active_providers:
        pc = provider_config.get(provider) or {}
        # ``resolve_routing_detail_path`` returns a *string* (its two return
        # statements are ``str(...)``), so the ``Path`` wrapper is mandatory --
        # ``str.as_posix()`` raises ``AttributeError`` on every provider, which
        # used to drop the routing detail file *and* the adapter below from the
        # population on every run (#1475 review round 5).
        try:
            detail_rel = Path(resolve_routing_detail_path(pc, provider)).as_posix()
        except (TypeError, ValueError):  # pragma: no cover - defensive
            detail_rel = ""
        if detail_rel:
            rels.add(detail_rel)
        # Deliberately outside the try above: a routing-path failure may never
        # suppress the adapter registration (an unmeasured context file is a
        # silent under-report -- exactly what this module exists to prevent).
        adapter = _adapter_file_for_provider(config or {}, provider, pc)
        if adapter:
            rels.add(Path(adapter).as_posix())
    return rels


def rel_posix(root: Path, target: Any) -> Optional[str]:
    """Project-relative POSIX form of *target* (``None`` when outside the root)."""
    path = Path(str(target))
    if not path.is_absolute():
        posix = path.as_posix()
        while posix.startswith("./"):
            posix = posix[2:]
        return posix or None
    try:
        return path.resolve().relative_to(Path(root).resolve()).as_posix()
    except (OSError, ValueError):
        return None


def is_bookkeeping(rel: str) -> bool:
    """True for managed-index files and pre-overwrite safety copies."""
    name = Path(rel).name
    return name.startswith(_INDEX_BASENAME_PREFIX) or _BACKUP_MARK in name


def is_measured_path(rel: str, dirs: Iterable[str], singles: Iterable[str]) -> bool:
    """True when *rel* belongs to the population the baseline hashes.

    ``singles`` is normally already a ``set`` (the producer's fact list); the
    membership test then avoids rebuilding it per call, which matters because
    :func:`coverage` asks once per log action (#1475 review round 5, N-4).
    """
    if is_bookkeeping(rel):
        return False
    if not isinstance(singles, (set, frozenset)):
        singles = set(singles)
    if rel in singles:
        return True
    for directory in dirs:
        base = directory.rstrip("/")
        if rel == base or rel.startswith(base + "/"):
            return True
    return False


def coverage(
    pending: Any,
    log: Any,
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    provider_config: dict,
    active_providers: Iterable[str],
) -> Dict[str, List[str]]:
    """Collect the three fact sets the consumer compares (producer side).

    Returns ``dirs`` / ``singles`` (the measured population), ``actions``
    (``{"tag", "path"}`` for every would-write/would-remove log line inside
    that population) and ``captured_writes`` / ``captured_removals`` (the
    overlay's paths). No judgement happens here -- the consumer decides, so the
    failure also surfaces when a future producer forgets a rule.
    """
    from .io import overlay_snapshot  # noqa: PLC0415 - leaf

    active = list(active_providers)
    dirs: Set[str] = set()
    for provider in active:
        for dir_rel, _extra in managed_dir_specs(provider, provider_config.get(provider) or {}):
            dirs.add(Path(dir_rel).as_posix().rstrip("/"))
    singles = registered_single_files(
        agent_meta_root, project_root, config, provider_config, active)

    actions: List[Dict[str, str]] = []
    for tag, target in getattr(log, "action_targets", ()) or ():
        if tag not in WRITE_TAGS and tag not in REMOVE_TAGS:
            continue
        rel = rel_posix(project_root, target)
        if rel is None or not is_measured_path(rel, dirs, singles):
            continue
        actions.append({"tag": str(tag), "path": rel})

    def _rels(paths: Iterable[Any]) -> List[str]:
        out = set()
        for path in paths:
            rel = rel_posix(project_root, path)
            if rel is not None:
                out.add(rel)
        return sorted(out)

    writes, removals = overlay_snapshot(pending)
    return {
        "dirs": sorted(dirs),
        "singles": sorted(singles),
        "actions": actions,
        "captured_writes": _rels(writes),
        "captured_removals": _rels(removals),
    }
