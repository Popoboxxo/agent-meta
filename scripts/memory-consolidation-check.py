#!/usr/bin/env python3
"""memory-consolidation-check.py -- read-only guard for one memory dir (#1569).

Checks the ``MEMORY.md`` line/size limits and orphan topic files of one
explicitly passed ``agent-memory`` directory. The script knows no provider,
scope or role name: the directory comes only from ``--memory-dir``.

Usage:
  python3 scripts/memory-consolidation-check.py --memory-dir PATH [--json]
                                               [--line-warn N] [--line-error N]

Exit codes:
  0 = no ERROR findings (warnings allowed)
  1 = at least one ERROR finding
  2 = usage/CLI error or unreadable memory directory
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# -- path setup ---------------------------------------------------------------
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.consistency.report import Finding, Severity  # noqa: E402
from lib.memory_consolidation import (  # noqa: E402
    DEFAULT_LINE_ERROR,
    DEFAULT_LINE_WARN,
    check_memory_dir,
)


def _finding_dict(finding: Finding) -> dict:
    return {
        "severity": finding.severity.value,
        "check": finding.check,
        "file": finding.file,
        "message": finding.message,
        "suggestion": finding.suggestion,
    }


def _summary(findings: list[Finding]) -> dict:
    return {
        "total": len(findings),
        "errors": sum(1 for f in findings if f.severity is Severity.ERROR),
        "warnings": sum(1 for f in findings if f.severity is Severity.WARNING),
    }


def _print_human(findings: list[Finding]) -> None:
    for finding in findings:
        print(f"[{finding.severity.value}] {finding.check} {finding.file}")
        print(f"        {finding.message}")
        if finding.suggestion:
            print(f"        -> {finding.suggestion}")
    summary = _summary(findings)
    print(
        f"memory-consolidation: {summary['errors']} error(s), "
        f"{summary['warnings']} warning(s)"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="memory-consolidation",
        description="Read-only MEMORY.md consolidation guard for one directory.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--memory-dir", metavar="PATH", required=True,
        help="One agent-memory directory (its MEMORY.md is checked).",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="Machine-readable output.",
    )
    parser.add_argument(
        "--line-warn", metavar="N", type=int, default=DEFAULT_LINE_WARN,
        help=f"Warn above N lines (default: {DEFAULT_LINE_WARN}).",
    )
    parser.add_argument(
        "--line-error", metavar="N", type=int, default=DEFAULT_LINE_ERROR,
        help=f"Error above N lines (default: {DEFAULT_LINE_ERROR}).",
    )
    args = parser.parse_args(argv)

    memory_dir = Path(args.memory_dir)
    try:
        findings = check_memory_dir(
            memory_dir,
            line_warn=args.line_warn,
            line_error=args.line_error,
        )
    except (FileNotFoundError, NotADirectoryError, OSError, UnicodeDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps({
            "memory_dir": str(memory_dir),
            "index": str(memory_dir / "MEMORY.md"),
            "findings": [_finding_dict(f) for f in findings],
            "summary": _summary(findings),
        }, indent=2, ensure_ascii=False))
    else:
        _print_human(findings)

    errors = sum(1 for f in findings if f.severity is Severity.ERROR)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
