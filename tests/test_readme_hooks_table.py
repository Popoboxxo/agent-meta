"""Regression tests for issue #1684 -- README hook table must match the shipped
hook headers.

The README used to list hooks as if all of them were active. Only hooks whose
script declares ``# enabled_by_default: true`` are registered by default; every
other runtime hook needs an explicit ``hooks.<name>.enabled: true`` opt-in in
``.meta-config/project.yaml``. This test parses the README "## Hooks" table and
diffs it against the ``# hook:`` / ``# enabled_by_default:`` headers of the
shipped hook sources so the two can never silently diverge again.

Run: python3 -m pytest tests/test_readme_hooks_table.py -q \
    --basetemp=/var/tmp/pytest-1684
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.hooks import (  # noqa: E402
    NON_RUNTIME_HOOK_EVENTS,
    collect_hook_sources,
    parse_hook_metadata,
)

README = REPO_ROOT / "README.md"
ACTIVATION_GUIDE_LINK = "docs/guides/features/hooks.md#hook-aktivieren-projekt-opt-in"


def _hook_sources() -> dict[str, dict]:
    """Map deployed hook filename -> parsed metadata for every shipped hook."""
    hooks: dict[str, dict] = {}
    for source_path, output_name in collect_hook_sources(REPO_ROOT, []):
        meta = parse_hook_metadata(source_path.read_text(encoding="utf-8"))
        if not meta.get("hook"):
            continue  # helper script, not a hook
        hooks[Path(output_name).name] = meta
    return hooks


def _readme_hook_rows() -> list[tuple[str, str, str, str]]:
    """Parse data rows of the README "## Hooks" table."""
    lines = README.read_text(encoding="utf-8").splitlines()
    try:
        start = lines.index("## Hooks")
    except ValueError:  # pragma: no cover - explicit failure message below
        raise AssertionError("README is missing the '## Hooks' section")
    rows: list[tuple[str, str, str, str]] = []
    saw_table = False
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells[0] == "Hook" or set(cells[0]) <= {"-", ":", " "}:
            saw_table = saw_table or cells[0] == "Hook"
            continue
        if len(cells) != 4:
            raise AssertionError(
                f"README hook table row must have 4 columns (Hook | Default | "
                f"Activation key | Purpose), got {len(cells)}: {line!r}"
            )
        hook_match = re.search(r"`([^`]+\.sh)`", cells[0])
        if not hook_match:
            raise AssertionError(f"README hook row has no `*.sh` hook name: {line!r}")
        rows.append((hook_match.group(1), cells[1], cells[2], cells[3]))
    assert saw_table, "README '## Hooks' section has no '| Hook |' table"
    return rows


def _default_is_on(cell: str) -> bool:
    normalized = cell.replace("*", "").replace("`", "").strip().lower()
    assert normalized in ("on", "off"), f"unexpected Default cell value: {cell!r}"
    return normalized == "on"


def test_readme_hook_table_covers_every_shipped_hook_once():
    hooks = _hook_sources()
    rows = _readme_hook_rows()
    listed = [row[0] for row in rows]

    duplicates = sorted({name for name in listed if listed.count(name) > 1})
    assert not duplicates, f"README hook table lists hooks more than once: {duplicates}"

    missing = sorted(set(hooks) - set(listed))
    assert not missing, f"README hook table is missing shipped hooks: {missing}"

    unknown = sorted(set(listed) - set(hooks))
    assert not unknown, f"README hook table lists non-existent hooks: {unknown}"


def test_readme_hook_default_column_matches_enabled_by_default_header():
    hooks = _hook_sources()
    mismatches = []
    for filename, default_cell, _activation, _purpose in _readme_hook_rows():
        meta = hooks.get(filename)
        if meta is None:
            continue  # covered by the coverage test
        header_on = meta.get("enabled_by_default", "false").lower() == "true"
        table_on = _default_is_on(default_cell)
        if table_on != header_on:
            mismatches.append(
                f"{filename}: README says {'on' if table_on else 'off'} but "
                f"header says enabled_by_default={str(header_on).lower()}"
            )
    assert not mismatches, "README hook Default column diverges from headers:\n" + "\n".join(mismatches)


def test_opt_in_hooks_list_their_activation_key():
    hooks = _hook_sources()
    problems = []
    for filename, default_cell, activation_cell, _purpose in _readme_hook_rows():
        meta = hooks.get(filename)
        if meta is None:
            continue
        header_on = meta.get("enabled_by_default", "false").lower() == "true"
        stem = meta["hook"]
        if header_on:
            continue
        if meta.get("event") in NON_RUNTIME_HOOK_EVENTS:
            if "manual" not in activation_cell.lower():
                problems.append(f"{filename}: Manual hook must be marked manual, got {activation_cell!r}")
            continue
        expected_key = f"hooks.{stem}.enabled: true"
        if expected_key not in activation_cell:
            problems.append(f"{filename}: opt-in hook must list `{expected_key}`, got {activation_cell!r}")
    assert not problems, "README opt-in activation keys are wrong:\n" + "\n".join(problems)


def test_readme_links_to_hook_activation_guide():
    content = README.read_text(encoding="utf-8")
    assert ACTIVATION_GUIDE_LINK in content, (
        "README must link to the hook activation guide section "
        f"({ACTIVATION_GUIDE_LINK})"
    )
