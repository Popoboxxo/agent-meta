"""AST runner parity guard for consistency check modules (issue #885, IC-4).

Every module under ``scripts/lib/consistency`` that defines at least one
top-level ``check_*`` function must be statically imported by one of the three
runners (``consistency-check.py``, ``sync_pipeline.py``, ``cli_commands.py``)
or be listed in :data:`RUNTIME_EXEMPT` with a reason. The guard works on the
AST only: it neither imports nor executes the modules.
"""
from __future__ import annotations

import ast
from collections.abc import Iterable, Mapping
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONSISTENCY_DIR = ROOT / "scripts" / "lib" / "consistency"
RUNNER_PATHS = (
    ROOT / "scripts" / "consistency-check.py",
    ROOT / "scripts" / "lib" / "sync_pipeline.py",
    ROOT / "scripts" / "lib" / "cli_commands.py",
)

#: Modules with check functions that run outside the file consistency runner.
#: Measured 2026-12-16: 47 check-defining modules, 4 of them runner-exempt.
RUNTIME_EXEMPT: dict[str, str] = {
    "context_caps": (
        "Re-exported through context_budget, which sync_pipeline.py invokes."
    ),
    "ledger_drift": (
        "Called by spec_plan.check_spec_plan_workflow, which consistency-check.py registers."
    ),
    "mcp_tool_domains": (
        "Called by artifact_contracts.check_artifact_contracts, which consistency-check.py registers."
    ),
    "se_cascade": (
        "Runs in the standalone --validate-se path via lib.se_validate, not the consistency runner."
    ),
}

_EXCLUDED_FILES = frozenset({"__init__.py", "report.py"})


def _parse_python(path: Path) -> ast.Module:
    """Parse a Python file, failing loudly instead of skipping on errors."""
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise AssertionError(f"cannot parse {path}: {exc}") from exc


def collect_check_modules(
    consistency_dir: Path = CONSISTENCY_DIR,
) -> dict[str, tuple[str, ...]]:
    """Return ``{module_name: (check_function_names...)}`` for check modules."""
    if not consistency_dir.is_dir():
        raise AssertionError(f"consistency directory not found: {consistency_dir}")
    modules: dict[str, tuple[str, ...]] = {}
    for path in sorted(consistency_dir.glob("*.py")):
        if path.name in _EXCLUDED_FILES:
            continue
        tree = _parse_python(path)
        functions = tuple(
            node.name
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith("check_")
        )
        if functions:
            modules[path.stem] = functions
    return modules


def _referenced_consistency_modules(tree: ast.Module) -> set[str]:
    """Extract module stems imported from ``(lib.)?consistency.<stem>``."""
    module_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            module_names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            module_names.add(node.module)
            for alias in node.names:
                if alias.name != "*":
                    module_names.add(f"{node.module}.{alias.name}")
    refs: set[str] = set()
    for name in module_names:
        parts = name.split(".")
        for index, part in enumerate(parts):
            if part == "consistency" and index + 1 < len(parts):
                refs.add(parts[index + 1])
    return refs


def collect_registered_modules(
    runner_paths: Iterable[Path] = RUNNER_PATHS,
) -> set[str]:
    """Return consistency module stems statically imported by the runners."""
    registered: set[str] = set()
    for path in runner_paths:
        registered |= _referenced_consistency_modules(_parse_python(path))
    return registered


def parity_gaps(
    modules: Mapping[str, tuple[str, ...]],
    registered: set[str],
    exempt: Mapping[str, str],
) -> tuple[list[str], list[str]]:
    """Validate the exempt table and return ``(unregistered, missing)``."""
    empty_reasons = sorted(
        name for name, reason in exempt.items() if not str(reason).strip()
    )
    if empty_reasons:
        raise AssertionError(
            f"RUNTIME_EXEMPT entries without reason: {empty_reasons}"
        )
    missing = sorted(name for name in exempt if name not in modules)
    if missing:
        raise AssertionError(
            f"RUNTIME_EXEMPT entries for unknown modules: {missing}"
        )
    unregistered = sorted(set(modules) - set(registered) - set(exempt))
    return unregistered, missing


def test_all_check_modules_are_registered_or_exempt():
    modules = collect_check_modules()
    registered = collect_registered_modules()
    unregistered, missing = parity_gaps(modules, registered, RUNTIME_EXEMPT)
    assert not unregistered and not missing, (
        f"unregistered check modules: {unregistered}; "
        f"missing exempt modules: {missing}"
    )


def test_runtime_exempt_count_is_pinned():
    assert len(RUNTIME_EXEMPT) == 4


def test_exempt_entry_without_reason_is_rejected():
    modules = collect_check_modules()
    with pytest.raises(AssertionError, match="context_caps"):
        parity_gaps(
            modules,
            collect_registered_modules(),
            {**RUNTIME_EXEMPT, "context_caps": "   "},
        )


def test_exempt_entry_for_unknown_module_is_rejected():
    modules = collect_check_modules()
    with pytest.raises(AssertionError, match="ghost_check"):
        parity_gaps(
            modules,
            collect_registered_modules(),
            {**RUNTIME_EXEMPT, "ghost_check": "does not exist."},
        )


def test_unparseable_runner_raises_with_filename(tmp_path):
    broken = tmp_path / "broken_runner.py"
    broken.write_text("def broken(:\n", encoding="utf-8")
    with pytest.raises(AssertionError) as exc:
        collect_registered_modules([broken])
    assert str(broken) in str(exc.value)
