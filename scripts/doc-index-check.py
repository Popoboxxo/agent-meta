#!/usr/bin/env python3
"""doc-index-check.py -- reusable docs-index freshness guard (Issue #1314).

Checks that every markdown page under ``docs/`` is reachable from an index,
following the per-directory policy in
``scripts/lib/consistency/doc_index.py`` (mirrored in
``rules/1-generic/doc-index-freshness.md``).

Usage:
  python3 scripts/doc-index-check.py [--root PATH] [--index PATH] [--json]

Config self-skip (existing surface, no new keys): reads
``.meta-config/project.yaml`` under ``--root`` --
``spec-plan-workflow.index.mode: off`` and ``knowledge-engine`` with
``knowledge-engine.okf.auto-index: true`` skip the check; ``--index`` always
wins.

Exit codes:
  0 = no errors (warnings allowed), or the check self-skipped
  1 = at least one ERROR finding (including doc-index.unreadable-index)
  2 = usage/CLI error (bad arguments, unreadable --index, missing --root path)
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

from lib.consistency.doc_index import check_doc_index, resolve_index_target  # noqa: E402
from lib.consistency.report import Finding, Severity  # noqa: E402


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
        f"doc-index: {summary['errors']} error(s), "
        f"{summary['warnings']} warning(s)"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check docs-index freshness (per-directory policy guard).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--root", metavar="PATH", default=None,
        help="Project root containing docs/ (default: current directory).",
    )
    parser.add_argument(
        "--index", metavar="PATH", default=None,
        help=(
            "Central index file; overrides the project config and any "
            "self-skip (relative paths resolve against --root)."
        ),
    )
    parser.add_argument(
        "--json", action="store_true",
        help="Machine-readable output.",
    )
    args = parser.parse_args(argv)

    root = Path(args.root).resolve() if args.root else Path.cwd().resolve()
    if not root.is_dir():
        print(f"error: --root is not a directory: {root}", file=sys.stderr)
        return 2

    explicit = Path(args.index) if args.index else None
    if explicit is not None and not explicit.is_absolute():
        explicit = root / explicit
    if explicit is not None and not explicit.is_file():
        print(f"error: --index is not a readable file: {explicit}", file=sys.stderr)
        return 2

    index, skip_reason = resolve_index_target(root, explicit_index=explicit)
    if skip_reason is not None:
        if args.json:
            print(json.dumps({
                "root": str(root),
                "index": None,
                "skipped": skip_reason,
                "findings": [],
                "summary": {"total": 0, "errors": 0, "warnings": 0},
            }, indent=2, ensure_ascii=False))
        else:
            print(f"doc-index: skipped ({skip_reason})")
        return 0

    try:
        findings = check_doc_index(root, index_path=index)
    except Exception as exc:  # noqa: BLE001 -- CLI boundary: one error line, no traceback
        print(f"error: doc-index check failed: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps({
            "root": str(root),
            "index": str(index) if index is not None else None,
            "findings": [_finding_dict(f) for f in findings],
            "summary": _summary(findings),
        }, indent=2, ensure_ascii=False))
    else:
        _print_human(findings)

    errors = sum(1 for f in findings if f.severity is Severity.ERROR)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
