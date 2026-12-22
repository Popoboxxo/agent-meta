#!/usr/bin/env python3
"""issue_hygiene_check.py -- report issue task lists that drifted from reality.

A merged PR closes an issue, but its task list keeps showing open checkboxes --
the issue then reads "not started" while the fix is already on main. This
helper reports exactly that: open checkboxes on a closed issue or on an issue a
PR body references with a closing keyword. With ``--check-citations`` it also
warns (never fails) about stale ``path:line`` citations in issue bodies.

Usage:
  python3 scripts/issue_hygiene_check.py --issue N [--issue N ...] [--repo OWNER/NAME]
         [--check-citations] [--offline-json FILE]
  python3 scripts/issue_hygiene_check.py --pr-body FILE|-

Data sources: ``gh`` (online) or ``--offline-json`` (a list of
``{number,title,state,body,url}`` objects -- deterministic, no network, no gh).

Exit codes: 0 = no drift, 1 = drift, 2 = usage/network/auth error.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


class HygieneError(Exception):
    """A usage, network or auth problem -- reported as exit code 2, never a traceback."""


#: ``gh`` talks to the network: without a ceiling a stalled connection hangs
#: the whole check forever instead of reporting exit 2 (#1593-6).
GH_TIMEOUT_SECONDS = 60


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

# Markdown task-list item: "- [ ]", "* [x]", indented, upper- or lowercase X.
_CHECKBOX_RE = re.compile(r"^\s*[-*] \[( |x|X)\]")


def strip_fenced_blocks(text: str) -> str:
    """Drop fenced code blocks (``` / ~~~), so examples are not counted as content."""
    kept: List[str] = []
    fence: Optional[str] = None
    for line in text.splitlines():
        match = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fence is None:
            if match:
                fence = match.group(1)
                continue
            kept.append(line)
        elif (
            match
            and match.group(1)[0] == fence[0]
            and len(match.group(1)) >= len(fence)
        ):
            fence = None
    return "\n".join(kept)


def strip_blockquotes(text: str) -> str:
    """Drop blockquote lines -- a quoted keyword is not a closing keyword."""
    return "\n".join(
        line for line in text.splitlines() if not re.match(r"^ {0,3}>", line)
    )


def count_checkboxes(body: str) -> Tuple[int, int]:
    """Return ``(open, total)`` task-list checkboxes; fenced examples are ignored."""
    open_count = 0
    total = 0
    for line in strip_fenced_blocks(body).splitlines():
        match = _CHECKBOX_RE.match(line)
        if match:
            total += 1
            if match.group(1) == " ":
                open_count += 1
    return open_count, total


# A closing keyword must be a standalone word: a hyphen is a word boundary, so
# ``\b`` alone would misread compounds like ``fail-closed`` or ``fixed-point``
# as closing keywords. Lookarounds exclude both word characters and ``-``.
_CLOSING_KEYWORD_RE = re.compile(
    r"(?i)(?<![\w-])(close[sd]?|fix(?:e[sd])?|resolve[sd]?)(?![\w-])"
)
_ISSUE_REF_RE = re.compile(r"#(\d+)")


def closing_issue_numbers(pr_body: str) -> List[int]:
    """Issue numbers a PR body closes via keyword, in first-seen order.

    Fenced code blocks and blockquotes are removed first; every ``#N`` on a
    keyword line counts. Documented limits: ``Refs #N`` closes nothing and a
    keyword without a ``#N`` on the same line counts nothing.
    """
    numbers: List[int] = []
    for line in strip_blockquotes(strip_fenced_blocks(pr_body)).splitlines():
        if not _CLOSING_KEYWORD_RE.search(line):
            continue
        for raw in _ISSUE_REF_RE.findall(line):
            number = int(raw)
            if number not in numbers:
                numbers.append(number)
    return numbers


_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
# Greedy path: the last ":<digits>[-<digits>]" wins, so paths with colons survive.
_CITATION_RE = re.compile(r"^(?P<path>\S+):(?P<start>\d+)(?:-(?P<end>\d+))?$")


def _resolve_citation(project_root: Path, path_text: str) -> Tuple[Optional[Path], str]:
    """Resolve a citation path inside *project_root*; ``(path, reason)``.

    Issue #1594: the check read whatever ``project_root / path_text`` produced,
    so an absolute path (``/etc/passwd:1``) or a ``../..`` escape turned this
    WARN-only linter into an arbitrary-file reader that reports the line count of
    files outside the repository. Only paths whose **realpath** stays inside
    ``project_root`` are inspected; absolute paths and symlinks pointing out of
    the tree are refused (fail closed) with a reason instead.
    """
    root = Path(project_root).resolve()
    if Path(path_text).is_absolute():
        return None, "outside"
    try:
        resolved = (root / path_text).resolve()
    except OSError:
        return None, "unresolved"
    if resolved != root and root not in resolved.parents:
        return None, "outside"
    return resolved, ""


def citation_warnings(body: str, project_root: Path) -> List[str]:
    """WARN-only findings for inline-code ``path:line`` tokens in an issue body.

    Per token, first hit wins: shorthand (path without ``/``), then outside the
    repository (absolute or escaping path), then unresolved (file missing), then
    range (line/range outside the file).
    """
    warnings: List[str] = []
    for span in _INLINE_CODE_RE.findall(strip_fenced_blocks(body)):
        match = _CITATION_RE.match(span.strip())
        if not match:
            continue
        path_text = match.group("path")
        start = int(match.group("start"))
        end = int(match.group("end") or start)
        if "/" not in path_text:
            warnings.append(f"shorthand: `{span}` (use a repo-relative path)")
            continue
        target, reason = _resolve_citation(project_root, path_text)
        if target is None:
            warnings.append(
                f"outside: `{span}` (citation path leaves the repository)"
                if reason == "outside"
                else f"unresolved: `{span}` (path cannot be resolved)"
            )
            continue
        if not target.is_file():
            warnings.append(f"unresolved: `{span}` (file not found)")
            continue
        try:
            line_count = len(target.read_text(encoding="utf-8").splitlines())
        except (OSError, UnicodeDecodeError):
            warnings.append(f"unresolved: `{span}` (file not readable)")
            continue
        if not 1 <= start <= end <= line_count:
            warnings.append(f"range: `{span}` (file has {line_count} line(s))")
    return warnings


# ---------------------------------------------------------------------------
# Issue sources
# ---------------------------------------------------------------------------

def _gh_executable() -> str:
    gh = shutil.which("gh")
    if not gh:
        raise HygieneError(
            "'gh' not found on PATH -- add the GitHub CLI to PATH "
            '(e.g. PATH="$HOME/.local/bin:$PATH") and run "gh auth login"; '
            "for offline runs use --offline-json"
        )
    return gh


def fetch_issue(number: int, repo: Optional[str]) -> Dict[str, Any]:
    """Load one issue via ``gh issue view``; every failure becomes a HygieneError."""
    cmd = [
        _gh_executable(), "issue", "view", str(number),
        "--json", "number,title,state,body,url",
    ]
    if repo:
        cmd += ["--repo", repo]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=GH_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise HygieneError(
            f"'gh issue view {number}' did not answer within "
            f"{GH_TIMEOUT_SECONDS}s -- check network access / VPN and "
            '"gh auth status"; for offline runs use --offline-json'
        ) from exc
    except OSError as exc:
        raise HygieneError(f"cannot run 'gh': {exc}") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise HygieneError(
            f"'gh issue view {number}' failed (exit {proc.returncode}): {detail} -- "
            'check PATH (e.g. "$HOME/.local/bin") and authentication ("gh auth login")'
        )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise HygieneError(
            f"'gh issue view {number}' returned invalid JSON: {exc}"
        ) from exc
    if not isinstance(data, dict) or "number" not in data:
        raise HygieneError(f"'gh issue view {number}' returned an unexpected payload")
    return data


def load_offline(path: Path, numbers: Sequence[int]) -> List[Dict[str, Any]]:
    """Select the requested issues from an ``--offline-json`` fixture list."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise HygieneError(f"cannot read --offline-json {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise HygieneError(f"invalid JSON in --offline-json {path}: {exc}") from exc
    if not isinstance(raw, list):
        raise HygieneError("--offline-json must contain a list of issue objects")
    by_number: Dict[int, Dict[str, Any]] = {}
    for entry in raw:
        if not isinstance(entry, dict) or "number" not in entry:
            continue
        try:
            number = int(entry["number"])
        except (TypeError, ValueError) as exc:
            raise HygieneError(
                f"--offline-json entry has a non-numeric 'number': {entry['number']!r}"
            ) from exc
        by_number[number] = entry
    missing = [n for n in numbers if n not in by_number]
    if missing:
        raise HygieneError(
            "--offline-json has no entry for issue(s): "
            + ", ".join(f"#{n}" for n in missing)
        )
    return [by_number[n] for n in numbers]


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def check_issue(
    issue: Dict[str, Any],
    referenced: bool,
    check_citations: bool,
    project_root: Path,
) -> Tuple[bool, List[str]]:
    """Return ``(drifted, output_lines)`` for one issue."""
    lines: List[str] = []
    body = issue.get("body") or ""
    open_count, total = count_checkboxes(body)
    state = str(issue.get("state") or "UNKNOWN").upper()
    drifted = open_count > 0 and (state == "CLOSED" or referenced)
    if drifted:
        lines.append(
            f"issue #{issue.get('number')} [{state}]: {open_count}/{total} open "
            f"checkbox(es) \u2014 {issue.get('url', '')}"
        )
    if check_citations:
        for warning in citation_warnings(body, project_root):
            lines.append(f"issue #{issue.get('number')}: citation {warning}")
    return drifted, lines


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _read_pr_body(source: str) -> str:
    if source == "-":
        return sys.stdin.read()
    try:
        return Path(source).read_text(encoding="utf-8")
    except OSError as exc:
        raise HygieneError(f"cannot read --pr-body {source}: {exc}") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="issue_hygiene_check.py",
        description=(
            "Report issues whose task list drifted: open checkboxes on a closed "
            "issue or on an issue referenced by a PR closing keyword."
        ),
    )
    parser.add_argument(
        "--issue", action="append", type=int, default=[], metavar="N",
        help="issue number to check (repeatable)",
    )
    parser.add_argument(
        "--repo", metavar="OWNER/NAME",
        help="repository for gh (default: gh's current repository)",
    )
    parser.add_argument(
        "--check-citations", action="store_true",
        help="also warn about stale `path:line` citations in issue bodies (WARN-only)",
    )
    parser.add_argument(
        "--offline-json", type=Path, metavar="FILE",
        help="read issues from a JSON fixture list instead of gh",
    )
    parser.add_argument(
        "--pr-body", metavar="FILE|-",
        help="PR body file ('-' = stdin); issues closed by keyword are checked too",
    )
    return parser


def run(args: argparse.Namespace) -> int:
    if args.pr_body is None and not args.issue:
        raise HygieneError("nothing to check: pass --issue N and/or --pr-body FILE|-")

    numbers: List[int] = list(dict.fromkeys(args.issue))
    referenced: Set[int] = set()
    if args.pr_body is not None:
        closing = closing_issue_numbers(_read_pr_body(args.pr_body))
        referenced.update(closing)
        numbers.extend(n for n in closing if n not in numbers)

    if not numbers:
        # A PR without a closing keyword is clean by definition.
        return 0

    if args.offline_json is not None:
        issues = load_offline(args.offline_json, numbers)
    else:
        issues = [fetch_issue(n, args.repo) for n in numbers]

    project_root = Path(__file__).resolve().parent.parent
    drifted = False
    for issue in issues:
        issue_drifted, lines = check_issue(
            issue,
            referenced=bool(issue.get("number") in referenced),
            check_citations=args.check_citations,
            project_root=project_root,
        )
        drifted = drifted or issue_drifted
        for line in lines:
            print(line)
    return 1 if drifted else 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except HygieneError as exc:
        print(f"issue-hygiene: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
