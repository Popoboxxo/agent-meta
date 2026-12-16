"""``--hash-report FILE``: the dry-run measurement channel of #1475.

``rebaseline.py --check-only`` runs ``sync.py --dry-run`` as a subprocess and
must report the hash keys a *write* would change. The dry-run's own hash
capture stages are no-ops, so the computed payload used to be discarded. This
module opens :func:`lib.io.dry_run_overlay` for the run and, at the very end,
writes the recorded would-be payloads of the two hash sidecars to a JSON file.

The report also carries the **coverage facts** (``coverage``): the managed
output trees, the registered single files, every would-write/would-remove log
line inside that population and the overlay's captured paths. The consumer
(:func:`lib.rebaseline_sync_measure.delta`) compares them and fails loudly when
a logged change is not captured or a captured write is not stored -- see
:mod:`lib.measure_coverage` for the invariant and its exact limits.

The file is the only thing this mode writes. It must lie inside the project's
tmp sink (``<tmp-sink>/``), mirroring the ``--out`` containment rule of
``--doctor``: an unresolvable/escaping path is a usage error (exit 2), never a
silent write into the project tree.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

#: The two sidecars whose would-be payload the report carries.
REPORTED_SIDECARS = (
    ".meta-config/generated-file-hashes.json",
    ".meta-config/context-hashes.json",
)

SCHEMA_VERSION = 2

#: Fact keys of a full producer payload (``lib.measure_coverage.coverage``).
#: ``build_report`` only infers completeness when the producer did not state it.
_COVERAGE_FACT_KEYS = (
    "dirs", "singles", "actions", "captured_writes", "captured_removals",
)

CHECK_ID_OUTSIDE_SINK = "sync.hash-report.out-outside-tmp-sink"
CHECK_ID_SINK_DISABLED = "sync.tmp-sink.disabled"
CHECK_ID_WRITE_FAILED = "sync.hash-report.write-failed"


class HashReportError(Exception):
    """A ``--hash-report`` failure carrying its stable check id."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def resolve_report_path(project_root: Path, config: Optional[dict], out: str) -> Path:
    """Validate *out* against ``<tmp-sink>/`` (same rule as ``--doctor --out``).

    Relative paths are taken relative to *project_root*; anything resolving
    outside the sink (``..``, symlinks, absolute paths) is rejected. Raises
    :class:`HashReportError` with ``sync.tmp-sink.disabled`` (precedence) or
    ``sync.hash-report.out-outside-tmp-sink``.
    """
    from .repo_containment import TmpSinkError, resolve_out_path

    try:
        return resolve_out_path(project_root, config, out, tool="sync")
    except TmpSinkError as exc:
        code = exc.code if getattr(exc, "code", None) else CHECK_ID_OUTSIDE_SINK
        if code.endswith("tmp-sink.disabled"):
            raise HashReportError(CHECK_ID_SINK_DISABLED, exc.message) from exc
        raise HashReportError(CHECK_ID_OUTSIDE_SINK, exc.message) from exc


def build_report(
    project_root: Path,
    pending: dict,
    coverage: Optional[dict] = None,
) -> dict:
    """The report payload for *pending* (the would-be state of the dry run).

    A sidecar the run would *not* write is reported as ``None``; a payload that
    is not valid JSON is reported as ``None`` too instead of raising (#1475/N4).
    An unparseable payload means the sidecar writer produced something no restart
    could read, so it is a measurement gap, not a crash for the whole report.

    *coverage* is the producer-side fact set from
    :func:`lib.measure_coverage.coverage`. ``None`` (e.g. a caller without the
    pipeline context) is reported as an empty coverage block: the consumer then
    refuses to claim completeness rather than assuming it.
    """
    from lib.io import pending_json

    sidecars = {}
    for rel in REPORTED_SIDECARS:
        sidecars[rel] = pending_json(pending, project_root / rel)
    facts = dict(coverage) if isinstance(coverage, dict) else {}
    # A coverage block that does not state its completeness is only trusted
    # when it is a FULL producer payload (every documented fact key present).
    # A partial dict must never be upgraded to a completeness claim -- the
    # consumer refuses to trust an empty population anyway (#1593).
    facts.setdefault("complete", all(key in facts for key in _COVERAGE_FACT_KEYS))
    return {
        "schema_version": SCHEMA_VERSION,
        "sidecars": sidecars,
        "coverage": facts,
    }


def write_report(target: Path, payload: dict) -> None:
    """Write *payload* as one JSON object (owner-agnostic, LF, atomic-ish)."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(target, flags, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
