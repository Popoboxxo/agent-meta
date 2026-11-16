"""Rebaseline pipeline: preflight -> steps (gate/rollback) -> post/idempotency -> verify -> log."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from lib import rebaseline as rb
from lib import rebaseline_pins as rp

MIN_REASON_LEN = 10
_SNAPSHOT_PATHS = list(rb.KEY_FILES) + [
    "standalone", rb.DIGEST_TEST, rb.LOG_REL,
    rb.TOPOLOGY_DIR + rb._TOPOLOGY[False], rb.TOPOLOGY_DIR + rb._TOPOLOGY[True],
    "CLAUDE.md", "AGENTS.md", "schemas",
]
# Detectors that need no pytest run; they decide pre/post and the idempotency pass.
_FAST_KINDS = ("ac01", "fixture_digest", "sync_check", "standalone_check")


@dataclass
class Options:
    reason: str = ""
    expect: List[str] = field(default_factory=list)
    expect_key: List[str] = field(default_factory=list)
    base: str = "origin/main"
    check_only: bool = False
    steps: Tuple[str, ...] = rb.STEP_ORDER
    skip_verify: bool = False


def validate_options(opts: Options) -> None:
    unknown = [s for s in opts.steps if s not in rb.STEP_ORDER]
    if unknown:
        raise rb.RebaselineError("unknown step(s): " + ", ".join(unknown), rb.EXIT_USAGE)
    if not opts.check_only and len((opts.reason or "").strip()) < MIN_REASON_LEN:
        raise rb.RebaselineError("--reason is required (min {} chars) in write mode".format(MIN_REASON_LEN),
                                 rb.EXIT_USAGE)


def default_basetemp(root: Path) -> Optional[str]:
    """pytest basetemp per the tmp-sink resolver (never inside the work tree)."""
    from lib.config import load_config
    from lib.tmp_paths import resolve_pytest_basetemp, resolve_tmp_paths
    paths = resolve_tmp_paths(Path(root), load_config(rb.config_path(root)))
    return resolve_pytest_basetemp(Path(root), paths)


def verify(root, runner, handlers=None, basetemp=None) -> List[rp.PinStatus]:
    """Targeted pin tests from the registry (no full test run); a red one is ``betroffen``."""
    return rp.impact_report(root, runner, handlers=handlers, basetemp=basetemp, kinds=("pytest",))


def _source_paths(ctx: rb.RunCtx, baseline) -> List[str]:
    out = rb.vcs_read(ctx, "diff", "--name-only", ctx.base).stdout.split()
    return sorted(set(out) | set(baseline))


def _rollback(ctx: rb.RunCtx, snap: rb.Snapshot, baseline) -> List[str]:
    snap.restore()
    notes = []
    for rel in rb.untracked_new(ctx, baseline):  # new stray files only, never pre-existing ones
        f = ctx.root / rel
        if f.is_file():
            f.unlink()
            notes.append("removed new file " + rel)
    return notes


def run_pipeline(root, options: Options, runner=subprocess.run, scratch=None,
                 handlers=None, basetemp="auto") -> rb.PipelineResult:
    """Run the whole rebaseline. Usage errors raise (exit 2); gate/step failures are results."""
    root = Path(root)
    validate_options(options)
    rb.config_path(root)
    scratch = Path(scratch) if scratch else rb.make_scratch(root)
    ctx = rb.RunCtx(root, runner, scratch)
    ctx.base = rb.resolve_base(ctx, options.base)
    if basetemp == "auto":
        basetemp = default_basetemp(root)
    res = rb.PipelineResult(mode="check-only" if options.check_only else "write", base=ctx.base)
    detect = {"scratch": scratch}

    if options.check_only:
        res.pre = rp.impact_report(root, runner, handlers, basetemp, detect)
        res.post = res.pre
        res.exit_code = rb.EXIT_DRIFT if any(s.state == "betroffen" for s in res.pre) else rb.EXIT_OK
        res.warnings = ctx.warnings
        return res

    baseline = rb.preflight(ctx)
    res.pre = rp.impact_report(root, runner, handlers, basetemp, detect)
    snap = rb.Snapshot.take(root, _SNAPSHOT_PATHS, scratch / "snapshot")
    keys0 = rb.read_keys(root)
    stems = rb.derive_expected_stems(_source_paths(ctx, baseline))
    ran: List[str] = []
    for name in rb.STEP_ORDER:
        if name not in options.steps:
            continue
        ran.append(name)
        try:
            step = rb.STEP_FUNCS[name](ctx)
        except rb.RebaselineError as exc:
            res.exit_code, res.violations = exc.exit_code, [str(exc)] + _rollback(ctx, snap, baseline)
            break
        res.steps.append(step)
        state = rb.dirty_state(ctx)
        res.changed_files = sorted(p for p, h in state.items() if baseline.get(p) != h)
        res.changed_keys = rb.changed_keys(keys0, rb.read_keys(root))
        bad = list(step.violations) + rb.check_gate(
            res.changed_files, res.changed_keys, options.expect, options.expect_key, stems,
            sync_step="sync" in ran)
        if bad:
            res.gate, res.exit_code = "violated", rb.EXIT_GATE
            res.violations = bad + _rollback(ctx, snap, baseline)
            break
    if res.exit_code != rb.EXIT_OK:
        res.changed_files, res.changed_keys = [], {}
        res.warnings = ctx.warnings
        return res

    ctx.cache.clear()  # second pass must re-render: this is the idempotency proof
    res.post = rp.impact_report(root, runner, handlers, basetemp, {"scratch": scratch}, kinds=_FAST_KINDS)
    res.residual = ["{} {}".format(s.klass, s.artifact) for s in res.post
                    if s.state == "betroffen" and s.action == "auto"]
    res.idempotent = "drift" if res.residual else "ok"
    if options.skip_verify:
        res.verify = "skipped"
    else:
        checked = verify(root, runner, handlers, basetemp)
        res.post = list(res.post) + checked
        res.verify = "failed" if any(s.state == "betroffen" for s in checked) else "ok"
    res.exit_code = (rb.EXIT_VERIFY if res.verify == "failed"
                     else rb.EXIT_RESIDUAL if res.residual else rb.EXIT_OK)
    head = rb.vcs_read(ctx, "rev-parse", "HEAD").stdout.strip()
    entry = {"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "reason": options.reason.strip(),
             "base": ctx.base, "head": head, "steps": ran, "changed_files": res.changed_files,
             "changed_keys": res.changed_keys, "gate": res.gate, "verify": res.verify,
             "idempotency": "failed" if res.residual else "ok"}
    if rb.append_log(root, entry):
        res.log = str(root / rb.LOG_REL)
    res.warnings = ctx.warnings
    return res


def render_report(res: rb.PipelineResult, root) -> str:
    """Text report (spec C4): ASCII, one line per pin/step."""
    lines = ["REBASELINE  root={}  base={}  mode={}".format(root, res.base, res.mode)]
    lines += ["WARN  " + w for w in res.warnings]

    def pin_line(tag, s):
        return "{}  {}  {}  {}{}".format(tag, s.klass, s.artifact, s.state if tag == "PRE" else
                                         ("OFFEN" if s.state == "betroffen" else s.state),
                                         "  ({}, {})".format(s.count, s.action) if s.state == "betroffen" else "")
    lines += [pin_line("PRE", s) for s in res.pre]
    for i, step in enumerate(res.steps, 1):
        lines.append("STEP  {} {:<11} {}".format(i, step.name, step.detail.replace("\n", " | ")))
    lines += ["VIOLATION  " + v for v in res.violations]
    if res.mode == "write":
        lines += [pin_line("POST", s) for s in res.post]
    lines += ["RESIDUAL  " + r for r in res.residual]
    lines.append("RESULT  changed={} files  gate={}  verify={}  idempotent={}  log={}  exit={}".format(
        len(res.changed_files), res.gate, res.verify, res.idempotent, res.log or "-", res.exit_code))
    return "\n".join(lines)
