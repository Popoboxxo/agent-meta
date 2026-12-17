"""Memory consolidation checks for ``agent-memory`` (#1569).

Spec: ``SPEC-memory-consolidation-1569``
(``docs/specs/2026-12-15-memory-consolidation-1569-spec.md``), AC-1…AC-6.
Covers ``scripts/lib/memory_consolidation.py`` and
``scripts/memory-consolidation-check.py``.

Run: python3 -m pytest tests/test_memory_consolidation.py -q
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.consistency.report import Severity  # noqa: E402
from lib.memory_consolidation import (  # noqa: E402
    CHECK_LINE_LIMIT,
    DEFAULT_LINE_ERROR,
    DEFAULT_LINE_WARN,
    DEFAULT_SIZE_ERROR_BYTES,
    check_memory_dir,
)

CLI = REPO_ROOT / "scripts" / "memory-consolidation-check.py"
LIB = REPO_ROOT / "scripts" / "lib" / "memory_consolidation.py"
GUIDE = REPO_ROOT / "docs" / "guides" / "features" / "agent-memory.md"


def _memory_dir(
    tmp_path: Path,
    index_text: str,
    topics: dict[str, str] | None = None,
) -> Path:
    mem = tmp_path / "mem"
    mem.mkdir(parents=True, exist_ok=True)
    (mem / "MEMORY.md").write_text(index_text, encoding="utf-8")
    for name, body in (topics or {}).items():
        path = mem / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return mem


def _lines(n: int, width: int = 1) -> str:
    """Exactly ``n`` lines of ``width`` characters each."""
    return "\n".join("x" * width for _ in range(n))


def _checks(findings) -> list[str]:
    return [f.check for f in findings]


# ---------------------------------------------------------------------------
# AC-2 -- line and size limits of MEMORY.md
# ---------------------------------------------------------------------------

def test_defaults_match_spec():
    assert DEFAULT_LINE_WARN == 150
    assert DEFAULT_LINE_ERROR == 200
    assert DEFAULT_SIZE_ERROR_BYTES == 25 * 1024 == 25600


def test_clean_dir_yields_no_findings(tmp_path):
    mem = _memory_dir(tmp_path, _lines(10, width=30))
    assert check_memory_dir(mem) == []


def test_151_lines_is_one_warning(tmp_path):
    mem = _memory_dir(tmp_path, _lines(151))
    findings = check_memory_dir(mem)
    assert len(findings) == 1
    finding = findings[0]
    assert finding.severity is Severity.WARNING
    assert finding.check == CHECK_LINE_LIMIT == "memory-consolidation.line-limit"
    assert finding.file == "MEMORY.md"


def test_exactly_150_lines_is_clean(tmp_path):
    assert check_memory_dir(_memory_dir(tmp_path, _lines(150))) == []


def test_200_lines_is_warning_not_error(tmp_path):
    findings = check_memory_dir(_memory_dir(tmp_path, _lines(200)))
    line_findings = [f for f in findings if f.check == CHECK_LINE_LIMIT]
    assert len(line_findings) == 1
    assert line_findings[0].severity is Severity.WARNING


def test_201_lines_is_error(tmp_path):
    findings = check_memory_dir(_memory_dir(tmp_path, _lines(201)))
    line_findings = [f for f in findings if f.check == CHECK_LINE_LIMIT]
    assert len(line_findings) == 1
    assert line_findings[0].severity is Severity.ERROR


def test_over_25_kib_is_size_error(tmp_path):
    mem = _memory_dir(tmp_path, "x" * (25 * 1024 + 1))
    findings = check_memory_dir(mem)
    size_findings = [f for f in findings if f.check == "memory-consolidation.size-limit"]
    assert len(size_findings) == 1
    assert size_findings[0].severity is Severity.ERROR
    assert size_findings[0].file == "MEMORY.md"


def test_exactly_25_kib_is_clean(tmp_path):
    findings = check_memory_dir(_memory_dir(tmp_path, "x" * (25 * 1024)))
    assert not [f for f in findings if f.check == "memory-consolidation.size-limit"]
