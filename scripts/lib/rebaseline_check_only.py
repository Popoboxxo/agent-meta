"""Rebaseline check-only helpers: write-free would-be delta (issue #1434).

Extracted from :mod:`lib.rebaseline` (finding F6) following the
:mod:`lib.rebaseline_ceilings` precedent, so the primitive layer no longer
reaches into the pipeline layer. The pipeline consumes these helpers directly;
:mod:`lib.rebaseline` re-exports them for backwards compatibility.

No file is written here and there is no console output: ``standalone_dry_run``
only reads the ``would write``/``would remove`` lines that
``sync.py --render-standalone --dry-run`` prints on stdout.
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Iterable, List, Set, Tuple

_STANDALONE_DRIFT_PREFIXES = ("would write: ", "would remove: ")


def parse_standalone_dry_run(stdout: str) -> Tuple[str, ...]:
    """Repo-relative POSIX paths ``--render-standalone --dry-run`` would touch."""
    paths: Set[str] = set()
    for line in str(stdout or "").splitlines():
        text = line.strip()
        for prefix in _STANDALONE_DRIFT_PREFIXES:
            if text.startswith(prefix):
                paths.add(Path(text[len(prefix):].strip()).as_posix())
    return tuple(sorted(paths))


def standalone_dry_run(root: Path, runner: Any = subprocess.run) -> Any:
    """Check-only ``standalone`` step: dry-run render, would-be file list.

    Exit 0 with listed paths is drift (``wrote`` = would-be count); only a
    non-zero exit is a subprocess failure. stderr stays uncaptured so a real
    failure remains visible. Both imports are defensive: the pipeline layer
    imports :mod:`lib.rebaseline`, which re-exports this module.
    """
    from lib import rebaseline as base_mod
    from lib import rebaseline_pipeline as pipeline

    result = base_mod.run_step(
        base_mod.build_sync_cmd(root, "--render-standalone", "--dry-run"), root,
        runner=runner, stdout=subprocess.PIPE, text=True, encoding="utf-8",
        errors="replace",
    )
    if base_mod._is_failure(result):
        return pipeline.StepResult("standalone", 0, "render-standalone failed", "failed")
    files = parse_standalone_dry_run(getattr(result, "stdout", "") or "")
    return pipeline.StepResult(
        "standalone", len(files), "would write {} file(s)".format(len(files)),
        "ok", files=files,
    )


def would_be_delta(steps: Iterable[Any]) -> Tuple[List[str], List[str]]:
    """Union of the files/keys the steps would change, sorted (no writes)."""
    files: Set[str] = set()
    keys: Set[str] = set()
    for step in steps:
        files.update(getattr(step, "files", ()) or ())
        keys.update(getattr(step, "keys", ()) or ())
    return sorted(files), sorted(keys)


def check_only_drift(pre: Iterable[Any], steps: Iterable[Any]) -> bool:
    """Drift = a step would write, or a PRE detector is red (``betroffen``)."""
    if any(getattr(step, "wrote", 0) for step in steps):
        return True
    return any(getattr(status, "status", "") == "betroffen" for status in pre)
