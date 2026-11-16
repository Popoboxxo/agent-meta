"""Pin registry (data) and impact detectors for the rebaseline helper."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable, Dict, List, NamedTuple, Optional, Tuple

from lib import rebaseline as rb

_GOLD = "tests/fixtures/"


class PinSpec(NamedTuple):
    klass: str
    artifact: str
    paths: Tuple[str, ...]
    detector: Tuple[str, Tuple[str, ...]]  # (kind, args)
    action: str  # auto | report-only


class PinStatus(NamedTuple):
    klass: str
    artifact: str
    state: str  # ok | betroffen | n/a
    action: str
    count: int = 0
    detail: str = ""


# A new pin class is one entry here, no new control flow.
PINS: Tuple[PinSpec, ...] = (
    PinSpec("AC", "ac01-baseline", (_GOLD + "ac01-baseline/hashes.json",), ("ac01", ()), "auto"),
    PinSpec("AC-T4", "_FIXTURE_TREES", (rb.DIGEST_TEST,), ("fixture_digest", ()), "auto"),
    PinSpec("SG", "slimming-golden", (_GOLD + "slimming-golden",),
            ("pytest", ("tests/test_template_slimming_equivalence.py",)), "report-only"),
    PinSpec("CG", "compact-golden",
            (_GOLD + "compact-golden/orchestrator.md", _GOLD + "compact-golden/agents-managed.md"),
            ("pytest", ("tests/test_gate_card_compact.py", "tests/test_orchestrator_compact_sections.py")),
            "report-only"),
    PinSpec("TG", "topology-golden a2a",
            (_GOLD + "topology-golden/a2a-delegation-gates.role-active.md",
             _GOLD + "topology-golden/a2a-delegation-gates.role-inactive.md"),
            ("pytest", ("tests/test_ac01_render_identity.py", "-k", "topology_golden")), "auto"),
    PinSpec("TG", "topology-golden schema-property-paths",
            (_GOLD + "topology-golden/schema-property-paths.json",),
            ("pytest", ("tests/test_orchestrator_topology_docs.py",)), "report-only"),
    PinSpec("H1", "generated-file-hashes.json", (rb.HASHES_GENERATED,), ("sync_check", ()), "auto"),
    PinSpec("H2", "context-hashes.json", (rb.HASHES_CONTEXT,), ("sync_check", ()), "auto"),
    PinSpec("SA", "standalone", ("standalone/README.md",), ("standalone_check", ()), "auto"),
    PinSpec("CE", "_IST_FULL/_IST_COMPACT", ("tests/test_context_budgets.py",),
            ("pytest", ("tests/test_context_budgets.py",)), "report-only"),
)

Handler = Callable[..., Tuple[int, str]]  # (root, args, runner, ctx, basetemp) -> (affected count, detail)


def run_pytest(root: Path, args, runner, basetemp: Optional[str]):
    cmd = [sys.executable, "-m", "pytest", "-q", "-x", *args]
    if basetemp:
        cmd.append("--basetemp=" + basetemp)
    return rb.run_step(cmd, root, runner)


def _tail(res) -> str:
    lines = (res.stdout or "").strip().splitlines()
    return lines[-1] if lines else ""


def _h_pytest(root, args, runner, ctx, basetemp):
    res = run_pytest(root, args, runner, basetemp)
    return (0, "") if res.returncode == 0 else (1, _tail(res))


def _h_cmd(extra: Tuple[str, ...]) -> Handler:
    def handler(root, args, runner, ctx, basetemp):
        if extra not in ctx:  # H1/H2 share one sync --check
            ctx[extra] = rb.run_step(rb.build_sync_cmd(root, *extra), root, runner)
        res = ctx[extra]
        return (0, "") if res.returncode == 0 else (1, _tail(res))
    return handler


def _h_ac01(root, args, runner, ctx, basetemp):
    drift = rb.render_drift(root, ctx)
    return len(drift), "; ".join(drift[:3])


def _h_digest(root, args, runner, ctx, basetemp):
    mod = rb.load_test_module(root, "test_opencode_v2_surface")
    bad = [n for n, want in mod._FIXTURE_TREES.items()
           if mod._fixture_tree_sha256(Path(root) / "tests" / "fixtures" / n) != want]
    return len(bad), ", ".join(bad)


DEFAULT_HANDLERS: Dict[str, Handler] = {
    "pytest": _h_pytest, "sync_check": _h_cmd(("--check",)),
    "standalone_check": _h_cmd(("--render-standalone", "--check")),
    "ac01": _h_ac01, "fixture_digest": _h_digest,
}


def impact_report(root, runner, handlers=None, basetemp: Optional[str] = None, ctx=None,
                  kinds: Optional[Tuple[str, ...]] = None) -> List[PinStatus]:
    """Per pin class: ok | betroffen (detector red) | n/a (no artifact present)."""
    root = Path(root)
    hs = dict(DEFAULT_HANDLERS, **(handlers or {}))
    ctx = {} if ctx is None else ctx
    out: List[PinStatus] = []
    for pin in PINS:
        if kinds is not None and pin.detector[0] not in kinds:
            continue
        if not any((root / p).exists() for p in pin.paths):
            out.append(PinStatus(pin.klass, pin.artifact, "n/a", pin.action))
            continue
        kind, args = pin.detector
        count, detail = hs[kind](root, args, runner, ctx, basetemp)
        out.append(PinStatus(pin.klass, pin.artifact, "betroffen" if count else "ok",
                             pin.action, count, detail))
    return out
