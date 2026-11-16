#!/usr/bin/env python3
"""Rebaseline helper entrypoint (#1237, #1115): one command for all pin/golden rebaselines.

Only argparse + main(); logic lives in scripts/lib/rebaseline*.py. See docs/howto/rebaseline.md.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPTS))
sys.path.insert(0, str(_SCRIPTS.parent))  # tests.* imports of the pin modules

from lib import rebaseline as rb  # noqa: E402
from lib import rebaseline_pipeline as rpl  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="rebaseline.py",
        description="Rebaseline all pins in fixed order with diff gate, rollback and reason log.")
    p.add_argument("--reason", default="", help="why the rebaseline is needed (required in write mode)")
    p.add_argument("--expect", action="append", default=[], metavar="GLOB", help="additionally allowed repo-relative path")
    p.add_argument("--expect-key", action="append", default=[], metavar="GLOB", help="additionally allowed hash key")
    p.add_argument("--base", default="origin/main", help="base ref for the derived expectation")
    p.add_argument("--check-only", "--dry-run", dest="check_only", action="store_true",
                   help="measure and report only; exit 1 on drift")
    p.add_argument("--root", default=None, help="repo root override (default: location of this script)")
    p.add_argument("--steps", default=",".join(rb.STEP_ORDER), help="comma list from: " + ",".join(rb.STEP_ORDER))
    p.add_argument("--skip-verify", action="store_true", help="skip the targeted pin tests (diagnosis only)")
    p.add_argument("--json", action="store_true", help="also print the report as JSON")
    return p


def main(argv=None, runner=subprocess.run) -> int:
    args = build_parser().parse_args(argv)
    root = rb.resolve_root(__file__, args.root)
    opts = rpl.Options(
        reason=args.reason, expect=args.expect, expect_key=args.expect_key, base=args.base,
        check_only=args.check_only, skip_verify=args.skip_verify,
        steps=tuple(s.strip() for s in args.steps.split(",") if s.strip()))
    try:
        res = rpl.run_pipeline(root, opts, runner)
    except rb.RebaselineError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        return exc.exit_code
    print(rpl.render_report(res, root))
    if args.json:
        print(rb.result_to_json(res))
    return res.exit_code


if __name__ == "__main__":
    sys.exit(main())
