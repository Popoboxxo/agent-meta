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
    CHECK_ORPHAN_TOPIC,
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


def _run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True,
        text=True,
    )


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


# ---------------------------------------------------------------------------
# AC-3 -- orphan topic files (direct children only, literal basename match)
# ---------------------------------------------------------------------------

def test_orphan_topic_is_warning(tmp_path):
    mem = _memory_dir(
        tmp_path,
        "# Memory\n\n- Details: bar.md\n",
        {"foo.md": "unreferenced", "bar.md": "referenced"},
    )
    orphans = [f for f in check_memory_dir(mem) if f.check == CHECK_ORPHAN_TOPIC]
    assert len(orphans) == 1
    assert orphans[0].severity is Severity.WARNING
    assert orphans[0].file == "foo.md"
    assert orphans[0].message == "topic file is not referenced in MEMORY.md"
    assert orphans[0].suggestion == (
        "Reference the file by name in MEMORY.md or remove it."
    )


def test_referenced_topic_is_clean(tmp_path):
    mem = _memory_dir(
        tmp_path,
        "# Memory\n\n- Details: bar.md\n",
        {"bar.md": "referenced"},
    )
    assert not [f for f in check_memory_dir(mem) if f.check == CHECK_ORPHAN_TOPIC]


def test_referenced_in_backticks_is_clean(tmp_path):
    mem = _memory_dir(
        tmp_path,
        "# Memory\n\n- `known-issues.md` holds open points\n",
        {"known-issues.md": "referenced in backticks"},
    )
    assert not [f for f in check_memory_dir(mem) if f.check == CHECK_ORPHAN_TOPIC]


def test_memory_md_itself_is_never_orphan(tmp_path):
    mem = _memory_dir(tmp_path, "# Memory\n")
    assert not [
        f for f in check_memory_dir(mem)
        if f.check == CHECK_ORPHAN_TOPIC and f.file == "MEMORY.md"
    ]


def test_subdirectory_topics_are_not_scanned(tmp_path):
    mem = _memory_dir(
        tmp_path,
        "# Memory\n",
        {"themen/tief.md": "nested, not a direct child"},
    )
    assert not [f for f in check_memory_dir(mem) if f.check == CHECK_ORPHAN_TOPIC]


def test_non_markdown_topic_ignored(tmp_path):
    mem = _memory_dir(tmp_path, "# Memory\n", {"notizen.txt": "not markdown"})
    assert not [f for f in check_memory_dir(mem) if f.check == CHECK_ORPHAN_TOPIC]


def test_findings_are_sorted(tmp_path):
    mem = _memory_dir(
        tmp_path,
        _lines(151),
        {"zzz.md": "orphan", "aaa.md": "orphan"},
    )
    findings = check_memory_dir(mem)
    assert [(f.severity, f.check, f.file) for f in findings] == [
        (Severity.WARNING, CHECK_LINE_LIMIT, "MEMORY.md"),
        (Severity.WARNING, CHECK_ORPHAN_TOPIC, "aaa.md"),
        (Severity.WARNING, CHECK_ORPHAN_TOPIC, "zzz.md"),
    ]


def test_two_runs_are_identical(tmp_path):
    mem = _memory_dir(
        tmp_path,
        _lines(151),
        {"zzz.md": "orphan", "aaa.md": "orphan"},
    )
    first = [(f.severity, f.check, f.file) for f in check_memory_dir(mem)]
    second = [(f.severity, f.check, f.file) for f in check_memory_dir(mem)]
    assert first == second


def test_error_sorts_before_warning(tmp_path):
    mem = _memory_dir(tmp_path, _lines(201), {"aaa.md": "orphan"})
    severities = [f.severity for f in check_memory_dir(mem)]
    assert severities == [Severity.ERROR, Severity.WARNING]


# ---------------------------------------------------------------------------
# AC-4 / AC-5 -- own directory only, read-only, error paths
# ---------------------------------------------------------------------------

def test_missing_dir_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        check_memory_dir(tmp_path / "nicht-da")


def test_path_is_file_raises(tmp_path):
    path = tmp_path / "datei"
    path.write_text("not a directory", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        check_memory_dir(path)


def test_missing_memory_md_raises(tmp_path):
    empty = tmp_path / "leer"
    empty.mkdir()
    with pytest.raises(FileNotFoundError):
        check_memory_dir(empty)


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file permissions")
def test_unreadable_memory_md_raises(tmp_path):
    mem = _memory_dir(tmp_path, "# Memory\n")
    index = mem / "MEMORY.md"
    index.chmod(0o000)
    try:
        with pytest.raises(OSError):
            check_memory_dir(mem)
    finally:
        index.chmod(0o644)


def test_non_utf8_memory_md_raises(tmp_path):
    mem = tmp_path / "mem"
    mem.mkdir()
    (mem / "MEMORY.md").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(UnicodeDecodeError):
        check_memory_dir(mem)


def _product_sources() -> list[Path]:
    """Existing production sources; CLI joins the guard once T4 creates it."""
    return [path for path in (LIB, CLI) if path.is_file()]  # noqa: E501


def test_no_write_calls_in_sources():
    # Negative probe: a source containing ``path.write_text(...)`` or
    # ``open(p, "w")`` fails this test -- the guard is sharp, not vacuous.
    assert LIB in _product_sources()
    for source in _product_sources():
        text = source.read_text(encoding="utf-8")
        for pattern in ("write_text(", "mkdir(", "unlink(", "rename(", "tempfile"):
            assert pattern not in text, f"{pattern!r} in {source}"
        for line in text.splitlines():
            if "open(" in line and not line.lstrip().startswith("#"):
                assert '"w"' not in line and "'w'" not in line, line
                assert '"a"' not in line and "'a'" not in line, line


def test_no_provider_literals_in_sources():
    forbidden = (
        "agent-memory-local",
        ".claude/agent-memory",
        "~/.claude",
        "agent-" + "memory/",
    )
    for source in _product_sources():
        text = source.read_text(encoding="utf-8")
        for literal in forbidden:
            assert literal not in text, f"{literal!r} in {source}"


def test_run_leaves_tree_unchanged(tmp_path):
    mem = _memory_dir(
        tmp_path,
        _lines(151) + "\n- Details: bar.md\n",
        {"bar.md": "referenced", "foo.md": "orphan"},
    )

    def snapshot() -> dict[str, tuple[bytes, int]]:
        return {
            str(p.relative_to(mem)): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in sorted(mem.rglob("*")) if p.is_file()
        }

    before = snapshot()
    first = check_memory_dir(mem)
    check_memory_dir(mem)
    assert snapshot() == before

    sister = tmp_path / "fremde-rolle"
    sister.mkdir()
    sister_index = sister / "MEMORY.md"
    sister_index.write_bytes(b"MARKER fremde rolle")
    sister_index.chmod(0o000)
    try:
        with_sister = check_memory_dir(mem)
    finally:
        sister_index.chmod(0o644)
    assert with_sister == first


# ---------------------------------------------------------------------------
# AC-5 / AC-6 -- CLI contract: exit codes, JSON shape, overrides, no extras
# ---------------------------------------------------------------------------

def test_cli_clean_dir_exits_0(tmp_path):
    mem = _memory_dir(tmp_path, _lines(10))
    completed = _run_cli("--memory-dir", str(mem))
    assert completed.returncode == 0
    assert "memory-consolidation: 0 error(s), 0 warning(s)" in completed.stdout


def test_cli_warning_only_exits_0(tmp_path):
    mem = _memory_dir(tmp_path, _lines(151))
    completed = _run_cli("--memory-dir", str(mem))
    assert completed.returncode == 0
    assert "[WARNING] memory-consolidation.line-limit MEMORY.md" in completed.stdout
    assert "memory-consolidation: 0 error(s), 1 warning(s)" in completed.stdout


def test_cli_error_exits_1(tmp_path):
    mem = _memory_dir(tmp_path, _lines(201))
    completed = _run_cli("--memory-dir", str(mem))
    assert completed.returncode == 1


def test_cli_json_shape(tmp_path):
    mem = _memory_dir(tmp_path, _lines(151), {"foo.md": "orphan"})
    completed = _run_cli("--memory-dir", str(mem), "--json")
    assert completed.returncode == 0
    payload = json.loads(completed.stdout)
    assert payload["memory_dir"] == str(mem)
    assert payload["index"].endswith("MEMORY.md")
    assert isinstance(payload["findings"], list)
    assert payload["findings"]
    for finding in payload["findings"]:
        assert set(finding) == {"severity", "check", "file", "message", "suggestion"}
    assert payload["summary"] == {
        "total": len(payload["findings"]),
        "errors": 0,
        "warnings": len(payload["findings"]),
    }
    assert "\n  " in completed.stdout  # indent=2


def test_cli_missing_memory_dir_exits_2():
    completed = _run_cli()
    assert completed.returncode == 2
    assert "error:" in completed.stderr


def test_cli_missing_dir_exits_2(tmp_path):
    completed = _run_cli("--memory-dir", str(tmp_path / "nicht-da"))
    assert completed.returncode == 2
    assert "error:" in completed.stderr


def test_cli_path_is_file_exits_2(tmp_path):
    path = tmp_path / "datei"
    path.write_text("x", encoding="utf-8")
    completed = _run_cli("--memory-dir", str(path))
    assert completed.returncode == 2
    assert "error:" in completed.stderr


def test_cli_missing_memory_md_exits_2(tmp_path):
    empty = tmp_path / "leer"
    empty.mkdir()
    completed = _run_cli("--memory-dir", str(empty))
    assert completed.returncode == 2
    assert "error:" in completed.stderr


def test_cli_stderr_has_no_traceback(tmp_path):
    path = tmp_path / "datei"
    path.write_text("x", encoding="utf-8")
    empty = tmp_path / "leer"
    empty.mkdir()
    cases = [
        (),
        ("--memory-dir", str(tmp_path / "nicht-da")),
        ("--memory-dir", str(path)),
        ("--memory-dir", str(empty)),
    ]
    for args in cases:
        completed = _run_cli(*args)
        assert completed.returncode == 2
        assert "Traceback" not in completed.stderr


def test_cli_help_exits_0():
    completed = _run_cli("--help")
    assert completed.returncode == 0
    assert "--memory-dir" in completed.stdout


def test_cli_line_warn_override(tmp_path):
    mem = _memory_dir(tmp_path, _lines(6))
    completed = _run_cli("--memory-dir", str(mem), "--line-warn", "5")
    assert completed.returncode == 0
    assert "memory-consolidation: 0 error(s), 1 warning(s)" in completed.stdout


def test_cli_line_error_override(tmp_path):
    mem = _memory_dir(tmp_path, _lines(6))
    completed = _run_cli("--memory-dir", str(mem), "--line-error", "5")
    assert completed.returncode == 1


@pytest.mark.parametrize("flag", ["--role", "--scope", "--root"])
def test_cli_accepts_no_scope_or_role_flags(tmp_path, flag):
    mem = _memory_dir(tmp_path, _lines(10))
    completed = _run_cli("--memory-dir", str(mem), flag, "x")
    assert completed.returncode == 2


# ---------------------------------------------------------------------------
# AC-1 -- the guide documents the consolidation routine and the check
# ---------------------------------------------------------------------------

def test_guide_section_exists_and_names_the_check():
    text = GUIDE.read_text(encoding="utf-8")
    assert "## Konsolidierungsroutine" in text
    assert "python3 scripts/memory-consolidation-check.py --memory-dir" in text
    assert "read-only" in text
    for unchanged in (
        "200 Zeilen oder 25 KB",
        "unter 150 Zeilen",
        "Index-Datei unter 150 Zeilen halten",
        "Nach größeren Refactorings: Memory auf veraltete Einträge prüfen",
    ):
        assert unchanged in text
    section = text.index("## Konsolidierungsroutine")
    assert text.index(
        "Nach größeren Refactorings: Memory auf veraltete Einträge prüfen"
    ) < section
    assert section < text.index("## .gitignore-Einträge")
