#!/usr/bin/env python3
"""CI workflow naming convention + approval-gate table guard (issue #1562).

Usage::

    python3 scripts/ci_workflow_conventions.py --check   # default
    python3 scripts/ci_workflow_conventions.py --write

``--check`` validates every ``.github/workflows/*`` file against
``conventions.ci.workflow_naming`` (a violating workflow must be allowlisted
WITH a reason) and fails when the generated gate table is stale.
``--write`` regenerates the gate table (``docs/CI_GATES.md``).

Exit: 0 = clean (or convention disabled), 1 = violations/drift, 2 = usage.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from lib.ci_workflows import (  # noqa: E402
    collect_workflows,
    config_violations,
    naming_enabled,
    naming_violations,
    render_gate_table,
    resolve_ci_naming,
)
from lib.config import load_config  # noqa: E402

DEFAULT_CONFIG = Path(".meta-config") / "project.yaml"
DEFAULT_TABLE = Path("docs") / "CI_GATES.md"


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check the CI workflow naming convention and gate table.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="validate names and table drift (default)")
    mode.add_argument("--write", action="store_true",
                      help="regenerate the approval-gate table")
    parser.add_argument("--root", type=Path, default=ROOT,
                        help="project root (default: this repository)")
    parser.add_argument("--config", type=Path, default=None,
                        help=f"project config (default: {DEFAULT_CONFIG})")
    parser.add_argument("--table", type=Path, default=None,
                        help=f"generated table (default: {DEFAULT_TABLE})")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    root = args.root.resolve()
    config_path = args.config or DEFAULT_CONFIG
    table_path = args.table or DEFAULT_TABLE
    if not config_path.is_absolute():
        config_path = root / config_path
    if not table_path.is_absolute():
        table_path = root / table_path
    if not config_path.is_file():
        print(f"ci-workflow-conventions: no config at {config_path}", file=sys.stderr)
        return 2

    config = load_config(config_path)
    # Framework default vocabulary ships with agent-meta; the project only
    # overrides it (conventions.ci.workflow_naming).
    naming = resolve_ci_naming(config, ROOT)
    workflows = collect_workflows(root)
    table = render_gate_table(workflows, naming)

    if args.write:
        table_path.parent.mkdir(parents=True, exist_ok=True)
        table_path.write_text(table, encoding="utf-8")
        print(f"ci-workflow-conventions: wrote {table_path.relative_to(root)}")
        return 0

    errors = config_violations(naming)
    if naming_enabled(naming):
        errors += naming_violations(workflows, naming)
    else:
        print("ci-workflow-conventions: convention disabled "
              "(conventions.ci.workflow_naming.enabled) -- names unchecked")
    if table_path.is_file():
        current = table_path.read_text(encoding="utf-8")
        if current != table:
            errors.append(
                f"{table_path.relative_to(root)}: stale approval-gate table -- "
                "run scripts/ci_workflow_conventions.py --write")
    for error in errors:
        print(f"ERROR {error}", file=sys.stderr)
    if errors:
        return 1
    print(f"ci-workflow-conventions: OK ({len(workflows)} workflow(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
