#!/usr/bin/env python3
"""check_plan_scope.py - check that a change stays inside the files a plan declares.

Usage::

    python3 scripts/check_plan_scope.py --plan <file> [--base origin/main]
        [--repo PATH] [--working-tree] [--json]

The plan declarations are the same lines ``check_plan_refs.py`` reads:
``Files:`` / ``Create:`` / ``Modify:`` / ``Delete:`` / ``Test:`` (optionally a
list item or bold, paths usually backticked). A declared entry matches a
changed file exactly, as a directory prefix (entry ends with ``/`` or names a
directory) or as a glob.

Scope creep (a changed file the plan never declares) is the error the
plan-ledger stops on; a declared entry that was not touched is informational
(normal mid-plan).

Exit: 0 = in scope, 1 = scope creep, 2 = usage error (no plan, no declaration,
unreadable git state).
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

_DECL_LINE_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?(?:Files:|Create|Modify|Test|Delete)"
)
_TICK_RE = re.compile(r"`([^`]+)`")
_PATHLIKE_RE = re.compile(r"[\w.-]+(?:/[\w.*?\[\]-]+)+/?")
_LINE_REF_RE = re.compile(r":\d+(?:-\d+)?$")
#: Declared entries that never take part in the comparison.
_IGNORED_PREFIXES = (".tmp/",)
_UNTOUCHED_DISPLAY_LIMIT = 20


def declared_paths(text: str) -> list[str]:
    """Normalised, de-duplicated path entries from a plan body."""
    entries: set[str] = set()
    for line in text.splitlines():
        if not _DECL_LINE_RE.match(line):
            continue
        cleaned = line.replace("**", "")
        tokens = _TICK_RE.findall(cleaned)
        tokens += _PATHLIKE_RE.findall(_TICK_RE.sub(" ", cleaned))
        for token in tokens:
            token = token.strip().strip(",;")
            token = _LINE_REF_RE.sub("", token)
            token = token.removeprefix("./")
            if not token or "{{" in token or token.startswith(_IGNORED_PREFIXES):
                continue
            entries.add(token)
    return sorted(entries)


def entry_matches(entry: str, changed: str) -> bool:
    """Declared entry vs. changed path: exact, directory prefix or glob."""
    if any(char in entry for char in "*?["):
        return fnmatch.fnmatch(changed, entry)
    if entry.endswith("/"):
        return changed.startswith(entry)
    return changed == entry or changed.startswith(entry + "/")


def _git(repo: Path, *args: str) -> list[str]:
    result = subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True,
        encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed: {(result.stderr or result.stdout).strip()}")
    return [line for line in result.stdout.splitlines() if line.strip()]


def changed_files(repo: Path, base: str, working_tree: bool = False) -> list[str]:
    """Repo-relative changed paths against *base* (three-dot by default).

    ``working_tree`` compares base..working tree and also counts untracked,
    non-ignored files -- the mode to use before committing.
    """
    if working_tree:
        changed = set(_git(repo, "diff", "--name-only", base))
        changed.update(_git(repo, "ls-files", "--others", "--exclude-standard"))
    else:
        changed = set(_git(repo, "diff", "--name-only", f"{base}...HEAD"))
    return sorted(changed)


def evaluate(declared: list[str], changed: list[str]) -> dict:
    undeclared = [
        path for path in changed
        if not any(entry_matches(entry, path) for entry in declared)
    ]
    untouched = [
        entry for entry in declared
        if not any(entry_matches(entry, path) for path in changed)
    ]
    return {"undeclared": undeclared, "untouched": untouched}


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check a change against the files a plan declares.")
    parser.add_argument("--plan", type=Path, required=True,
                        help="plan markdown file with Files:/Create:/Modify: lines")
    parser.add_argument("--base", default="origin/main",
                        help="git ref to compare against (default: origin/main)")
    parser.add_argument("--repo", type=Path, default=Path("."),
                        help="repository root (default: .)")
    parser.add_argument("--working-tree", action="store_true",
                        help="compare against the working tree incl. untracked files")
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    try:
        text = args.plan.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"check_plan_scope: cannot read plan: {exc}", file=sys.stderr)
        return 2
    declared = declared_paths(text)
    if not declared:
        print(
            "check_plan_scope: the plan declares no files "
            "(Files:/Create:/Modify:/Delete:/Test: lines) -- refusing to pass "
            "silently", file=sys.stderr)
        return 2
    try:
        changed = changed_files(args.repo, args.base, args.working_tree)
    except RuntimeError as exc:
        print(f"check_plan_scope: {exc}", file=sys.stderr)
        return 2

    result = evaluate(declared, changed)
    report = {
        "plan": str(args.plan),
        "base": args.base,
        "working_tree": args.working_tree,
        "declared": declared,
        "changed": changed,
        **result,
    }
    if args.json:
        print(json.dumps(report, indent=1, sort_keys=True))
    else:
        for entry in result["untouched"][:_UNTOUCHED_DISPLAY_LIMIT]:
            print(f"INFO declared but not touched: {entry}")
        rest = len(result["untouched"]) - _UNTOUCHED_DISPLAY_LIMIT
        if rest > 0:
            print(f"INFO ... {rest} more declared entries not touched")
        for path in result["undeclared"]:
            print(f"ERROR changed outside the plan: {path}", file=sys.stderr)
        print(
            f"check_plan_scope: {len(changed)} changed, "
            f"{len(declared)} declared, {len(result['undeclared'])} undeclared")
    return 1 if result["undeclared"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
