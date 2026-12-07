"""Check-only measurement of the two hash sinks for ``rebaseline.py`` (#1475).

``rebaseline.py --check-only`` reported ``changed_keys: []`` for a hash-affecting
edit while the write mode reported the real keys. The cause: the sync step ran
``sync.py --dry-run`` (whose hash-capture stages are no-ops) and returned no
``keys`` at all. The dry run now reports the payload it *would* have written via
``sync.py --hash-report FILE`` (a tmp-sink-contained side channel), and this
module turns that report into the ``(keys, files)`` delta the step returns.

The report also carries the coverage facts of the measuring run. This module
enforces them: a would-write/would-remove path the overlay did not capture, or a
captured write the would-be baseline did not store, makes the step fail loudly
(``cannot measure: <paths>``) instead of returning a quietly short delta. See
:mod:`lib.measure_coverage` for the invariant and its exact limits.

Kept out of :mod:`lib.rebaseline_pipeline` so that module stays inside its
enforced line ceiling (``tests/test_rebaseline_helper.py``).

Known limitation of the C7 rule (review round 5, N-3): :func:`_provider_prefixes`
derives the owning provider from the **first path segment** of a sidecar key
(``<provider-dir>/...``). A baseline key *without* a provider directory -- e.g.
the root-level context adapter ``CLAUDE.md`` -- is therefore attributed to the
segment ``CLAUDE.md``, i.e. to a "provider" that is never active, so it is
classified as a deactivated provider's removal instead of an unknown. Only a
synthetic probe can provoke that shape today (every real key of the two sidecars
sits below a provider directory or is ``.meta-config/...``, which the
absent-and-gitignored rule handles), so this is documented rather than
special-cased: a fix would need a key-to-provider map, and guessing from a
filename would reintroduce provider-name literals into the measurement.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, List, Tuple

#: Sink subdirectory (below the configured tmp sink) for the hash report.
HASH_REPORT_SUBDIR = "rebaseline"

#: The report file name inside :data:`HASH_REPORT_SUBDIR`.
HASH_REPORT_NAME = "sync-hash-report.json"

#: The two sidecars the report carries and the step may name as ``files``.
HASH_SIDECARS = (
    ".meta-config/generated-file-hashes.json",
    ".meta-config/context-hashes.json",
)

#: Prefix of the loud-failure detail when the measurement is provably incomplete.
CANNOT_MEASURE = "cannot measure"


def report_relpath(sink_relative: str) -> Path:
    """Project-relative report path inside the *configured* tmp sink.

    ``sink_relative`` comes from ``lib.tmp_paths.resolve_tmp_paths().relative``:
    the sync validates ``--hash-report`` against ``repo_containment.tmp-sink``,
    so a hardcoded project-relative default would be rejected by every project
    that reconfigures the sink (``sync.hash-report.out-outside-tmp-sink``).
    """
    return Path(sink_relative) / HASH_REPORT_SUBDIR / HASH_REPORT_NAME


def _sink_relative(root: Path, options: Any) -> str:
    """The configured sink's project-relative form (raises when disabled).

    ``options['config']`` is honoured first (same contract as
    ``rebaseline_pipeline._scratch_dir``); without it the project config is read
    from disk. The raw YAML is enough -- the resolver only reads
    ``repo_containment`` -- and keeps ``load_config``'s validation output out of
    the CLI report. A sink that is explicitly disabled cannot host the report:
    the step fails loudly (exit 2 via ``RebaselineError``) instead of writing
    anywhere else.
    """
    from lib import rebaseline as base_mod
    from lib.io import load_yaml_file
    from lib.repo_containment import TmpSinkError
    from lib.tmp_paths import resolve_tmp_paths

    config = (options or {}).get("config")
    if not isinstance(config, dict):
        config = load_yaml_file(Path(root) / base_mod.CONFIG_REL,
                                on_error="default", default={})
    try:
        paths = resolve_tmp_paths(Path(root), config)
    except TmpSinkError as exc:  # config error -> exit 2, never a traceback
        raise base_mod.RebaselineError("tmp sink unusable: {}".format(exc))
    if not paths.enabled:
        raise base_mod.RebaselineError(
            "tmp sink disabled: the check-only hash report requires an enabled tmp sink"
        )
    return paths.relative


def _discard_report(root: Path, raw: Path) -> None:
    """Unlink a leftover report file BEFORE the run (#1475/B6).

    ``sync.py`` writes no report at all when ``_build_context`` returns
    ``None``, so without this a file from an earlier run would survive and be
    read back verbatim as this run's delta. Best-effort: a missing file (the
    normal case) and an unremovable one are both fine -- the post-read unlink
    in :func:`load_report` and the "no report" failure below still hold.
    """
    path = raw if raw.is_absolute() else (Path(root) / raw)
    try:
        path.unlink()
    except OSError:
        pass


def load_report(root: Path, raw: Path) -> Any:
    """Read and drop the report file; the payload dict, or ``None``.

    Dropping it is part of the contract: the side channel must not survive the
    measurement (the sink is the only place it may live, and leaving it behind
    would make the next run's stale file indistinguishable from a fresh one).
    """
    path = raw if raw.is_absolute() else (Path(root) / raw)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    finally:
        try:
            path.unlink()
        except OSError:
            pass
    return data if isinstance(data, dict) else None


def stored_hashes(root: Path, rel: str) -> dict:
    """The persisted ``hashes`` mapping of one sidecar ({} when absent/broken)."""
    path = Path(root) / rel
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    hashes = data.get("hashes") if isinstance(data, dict) else None
    return hashes if isinstance(hashes, dict) else {}


def _provider_prefixes(rel: str) -> Tuple[str, ...]:
    """Candidate provider ids a sidecar key can belong to.

    The key space is ``<provider-dir>/...``; the provider directory is the
    first path segment (``.claude/agents/x.md`` -> ``.claude``). Used only to
    ask "is that provider still active?" -- a leading-dot name is returned
    verbatim, never guessed from a provider-name literal.
    """
    first = rel.split("/", 1)[0]
    return (first,) if first else ()


def _active_provider_dirs(root: Path, options: Any) -> set:
    """Provider directories of the currently active providers (fail-soft).

    Used by the C7 rule: a key that vanished from the would-be payload because
    its provider was deactivated is CHANGED, not unknown. A resolution problem
    yields the empty set, which degrades to "provider unknown" -- the strict
    unknown rule below then still refuses to call the key removed.
    """
    from lib import rebaseline as base_mod
    from lib.deactivation import get_active_providers
    from lib.io import load_yaml_file
    from lib.providers import load_providers_config

    config = (options or {}).get("config")
    if not isinstance(config, dict):
        config = load_yaml_file(Path(root) / base_mod.CONFIG_REL,
                                on_error="default", default={})
    agent_meta_root = Path(__file__).resolve().parents[2]
    try:
        provider_config = load_providers_config(agent_meta_root, config)
        active = set(get_active_providers(config, provider_config))
    except Exception:  # noqa: BLE001 - optional information, never fatal
        return set()
    dirs = set()
    for provider in active:
        pc = provider_config.get(provider) or {}
        for key in ("agents_dir", "skills_dir", "hooks_dir", "rules_dir",
                    "commands_dir", "plugin_dir"):
            rel = pc.get(key)
            if isinstance(rel, str) and rel.strip():
                dirs.add(Path(rel).as_posix().split("/", 1)[0])
    return dirs


def _coverage_gaps(report: dict) -> List[str]:
    """Paths the coverage facts prove were not measured (#1475).

    Two directions, both from :mod:`lib.measure_coverage`:

    * a would-write/would-remove log line inside the measured population that
      the overlay did not capture (the path would change, we cannot see it);
    * a captured write inside that population the would-be baseline did not
      store (the file would be written, then omitted from the baseline).

    A report without coverage facts (older producer, or a resolution failure)
    yields a gap marker: the step must not claim completeness it cannot prove.
    The check is positive, not negative (#1475 review round 5, N-1): only
    ``complete is True`` **and** a non-empty population (``dirs`` or ``singles``)
    is a completeness claim. ``{}`` -- which ``build_report``'s
    ``facts.setdefault("complete", True)`` would otherwise upgrade to an
    approved empty population -- is treated exactly like a missing block.
    """
    facts = report.get("coverage")
    if not isinstance(facts, dict) or facts.get("complete") is not True:
        return ["<coverage facts unavailable>"]

    from lib.measure_coverage import is_measured_path

    dirs = facts.get("dirs") or ()
    singles = facts.get("singles") or ()
    if not dirs and not singles:
        # An empty population measures nothing; "complete" over nothing is the
        # fail-open corner this check exists to close.
        return ["<coverage facts unavailable>"]

    def measured(rel: str) -> bool:
        return bool(rel) and is_measured_path(rel, dirs, singles)

    writes = {rel for rel in (facts.get("captured_writes") or ()) if measured(rel)}
    removals = {rel for rel in (facts.get("captured_removals") or ()) if measured(rel)}
    captured = writes | removals
    gaps = set()

    for action in facts.get("actions") or ():
        if not isinstance(action, dict):
            continue
        rel = str(action.get("path") or "")
        if not measured(rel) or rel in captured:
            continue
        gaps.add(rel)

    payload = _payload_keys(report)
    for rel in sorted(writes):
        if rel not in payload:
            gaps.add(rel)
    return sorted(gaps)


def _payload_keys(report: dict) -> set:
    """Baseline keys the would-be ``generated-file-hashes.json`` holds."""
    sidecar = (report.get("sidecars") or {}).get(HASH_SIDECARS[0])
    hashes = sidecar.get("hashes") if isinstance(sidecar, dict) else None
    return set(hashes) if isinstance(hashes, dict) else set()


def _captured_removals(report: dict) -> set:
    """Project-relative paths the run recorded as would-be removals.

    The overlay's removal set is proof that a stale key's absence is caused by
    *this run*, not by a tree-less checkout (#1475/B3 vs. B4): such a key must
    be reported, never swallowed by the absent-and-gitignored rule.
    """
    facts = report.get("coverage")
    if not isinstance(facts, dict):
        return set()
    return {str(rel) for rel in (facts.get("captured_removals") or ())}


def delta(
    root: Path,
    sidecars: dict,
    options: Any = None,
    removed: Any = (),
) -> Tuple[List[str], List[str]]:
    """``(changed keys, changed sidecar paths)`` of the report vs. the baseline.

    Both modes must report the same key set for the same edit; comparing the
    would-be payload against the persisted one is what makes check-only agree
    with write mode locally, without the write.

    A key whose target is absent from this checkout *and* gitignored is
    UNKNOWN, not removed (#1475/B3): the baseline recorded it, but this
    checkout has no such file, so its absence says nothing about what the run
    would change. Without that rule a fresh ``git archive`` clone reported every
    stored key as removed.

    Two cases are *not* unknown, because the measurement does know:

    * the run recorded a removal for the key's path (``removed``) -- then the
      absence is exactly what this run would cause (#1475/B4);
    * the key vanished from the payload while its provider is no longer active
      (#1475/C7). That is a real deletion of a real provider's baseline
      entries -- a tree-less checkout would otherwise swallow exactly those
      keys as "absent and gitignored" (a provider's own cleanup stage never
      runs either, so no removal is recorded).
    """
    from lib.io import is_absent_ignored_target

    keys: List[str] = []
    files: List[str] = []
    active_dirs = _active_provider_dirs(root, options)
    removed_keys = {str(rel) for rel in (removed or ())}
    for rel in HASH_SIDECARS:
        would = sidecars.get(rel)
        would_hashes = would.get("hashes") if isinstance(would, dict) else None
        if not isinstance(would_hashes, dict):
            continue
        stored = stored_hashes(root, rel)
        unknown = set()
        for key in stored:
            if key in would_hashes or key in removed_keys:
                continue
            provider_gone = bool(_provider_prefixes(key)) and (
                _provider_prefixes(key)[0] not in active_dirs)
            if provider_gone:
                continue  # a deactivated provider's entries are a real removal
            if is_absent_ignored_target(Path(root) / key):
                unknown.add(key)
        changed = {
            key for key in (set(stored) | set(would_hashes)) - unknown
            if stored.get(key) != would_hashes.get(key)
        }
        if changed:
            files.append(rel)
            keys.extend(sorted(changed))
    return sorted(set(keys)), files


def measure_step(root: Path, options: Any, runner) -> Any:
    """The check-only ``sync`` StepResult (measurement only, no project write).

    ``--dry-run`` (not ``--check``): ``--check`` exits 1 on drift, which the
    step would have to read as a subprocess failure; the dry run is write-free
    either way and its exit code stays 0.

    The report path is unlinked *before* the run (#1475/B6): ``sync.py`` writes
    no report when ``_build_context`` returns ``None``, and a leftover file from
    an earlier run would then be read back verbatim as this run's result. The
    post-read unlink in :func:`load_report` stays as belt-and-braces; a missing
    report after a successful step is a distinct failure, never a stale read.

    A provably incomplete measurement is ``gate="failed"`` with a
    ``cannot measure: <paths>`` detail (#1475 coverage invariant): a short delta
    must never be reported as "nothing changed".
    """
    from lib import rebaseline as base_mod
    from lib.rebaseline_pipeline import StepResult

    raw = report_relpath(_sink_relative(root, options))
    _discard_report(Path(root), raw)
    failed = base_mod._is_failure(base_mod.run_step(base_mod.build_sync_cmd(
        root, "--dry-run", "--hash-report", raw.as_posix()), root, runner=runner))
    if failed:
        return StepResult("sync", 0, "sync", "failed")
    report = load_report(root, raw)
    if report is None:
        return StepResult("sync", 0, "sync report missing", "failed")
    sidecars = report.get("sidecars") if isinstance(report, dict) else None
    if not isinstance(sidecars, dict):
        return StepResult("sync", 0, "sync report invalid", "failed")
    gaps = _coverage_gaps(report)
    if gaps:
        return StepResult("sync", 0, _cannot_measure_detail(gaps), "failed")
    keys, files = delta(root, sidecars, options, removed=_captured_removals(report))
    detail = "measured {} hash key(s)".format(len(keys)) if keys else "sync"
    return StepResult("sync", 0, detail, "ok",
                      files=tuple(files), keys=tuple(keys))


def _cannot_measure_detail(gaps: List[str], limit: int = 5) -> str:
    """The loud-failure detail: ``cannot measure: a, b, ... (+N more)``."""
    shown = ", ".join(gaps[:limit])
    if len(gaps) > limit:
        return "{}: {} (+{} more)".format(CANNOT_MEASURE, shown, len(gaps) - limit)
    return "{}: {}".format(CANNOT_MEASURE, shown)
