"""Doc-index freshness guard (#1314, AC-1314.2-.11/.16/.17).

Covers the policy guard in ``scripts/lib/consistency/doc_index.py`` and the
``scripts/doc-index-check.py`` CLI (config self-skip, exit codes).

Run: python3 -m pytest tests/test_doc_index_freshness.py -q
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.consistency.doc_index import (  # noqa: E402
    GENERATED_PAGE_PREFIX,
    CHECK_DANGLING_ENTRY,
    CHECK_MISSING_ENTRY,
    CHECK_MISSING_INDEX,
    CHECK_STALE_COUNT,
    CHECK_UNLISTED_DIR,
    CHECK_UNREADABLE_INDEX,
    INDEX_POLICY,
    check_doc_index,
    check_doc_index_for_project,
    resolve_index_target,
)
from lib.consistency.report import Severity  # noqa: E402

CLI = REPO_ROOT / "scripts" / "doc-index-check.py"


def _write(path: Path, text: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _index(root: Path, body: str) -> Path:
    return _write(root / "docs" / "INDEX.md", body)


def _checks(findings) -> list[str]:
    return [f.check for f in findings]


def _run_cli(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI), "--root", str(root), *args],
        capture_output=True, text=True, encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# AC-1314.2 / .10 -- missing entry, no substring match
# ---------------------------------------------------------------------------

def test_unlinked_page_is_one_missing_entry(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "concepts" / "a.md", "# A\n")
    _index(root, "# Index\n")
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md", policy={"concepts": "indexed"},
    )
    assert _checks(findings) == [CHECK_MISSING_ENTRY]
    assert findings[0].severity is Severity.ERROR
    assert findings[0].file == "docs/concepts/a.md"


def test_prose_mention_does_not_satisfy_the_index(tmp_path):
    """AC-1314.10: no substring match -- only real markdown links count."""
    root = tmp_path / "p"
    _write(root / "docs" / "concepts" / "a.md", "# A\n")
    _index(root, "# Index\n\nSee concepts/a.md for details.\n")
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md", policy={"concepts": "indexed"},
    )
    assert _checks(findings) == [CHECK_MISSING_ENTRY]


@pytest.mark.parametrize("link", [
    "concepts/a.md",          # relative to the index directory
    "./concepts/a.md",        # dot-prefixed
    "/docs/concepts/a.md",    # project-root style
    "concepts/a.md#section",   # anchor stripped
])
def test_link_styles_are_normalised(tmp_path, link):
    root = tmp_path / "p"
    _write(root / "docs" / "concepts" / "a.md", "# A\n")
    _index(root, f"# Index\n\n[x]({link})\n")
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md", policy={"concepts": "indexed"},
    )
    assert findings == []


# ---------------------------------------------------------------------------
# AC-1314.3 -- unlisted directory
# ---------------------------------------------------------------------------

def test_unlisted_directory(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "brandneu" / "x.md", "# X\n")
    findings = check_doc_index(root, policy={})
    assert _checks(findings) == [CHECK_UNLISTED_DIR]
    assert findings[0].severity is Severity.ERROR
    assert findings[0].file == "docs/brandneu"


# ---------------------------------------------------------------------------
# AC-1314.4 / .17 -- aggregate rows (table + heading forms)
# ---------------------------------------------------------------------------

def _spikes(root: Path, n: int) -> None:
    for i in range(n):
        _write(root / "docs" / "spikes" / f"s{i}.md", f"# S{i}\n")


def test_aggregate_table_row_matches_count(tmp_path):
    root = tmp_path / "p"
    _spikes(root, 3)
    _index(root, "# Index\n\n| Verzeichnis | Anzahl |\n|---|---|\n| [spikes/](spikes/) | 3 |\n")
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md",
        policy={"spikes": "aggregate:test"},
    )
    assert findings == []


def test_aggregate_table_row_wrong_count_is_stale(tmp_path):
    root = tmp_path / "p"
    _spikes(root, 3)
    _index(root, "# Index\n\n| [spikes/](spikes/) | 2 |\n")
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md",
        policy={"spikes": "aggregate:test"},
    )
    assert _checks(findings) == [CHECK_STALE_COUNT]
    assert findings[0].severity is Severity.WARNING


def test_aggregate_heading_form(tmp_path):
    root = tmp_path / "p"
    _spikes(root, 4)
    _index(root, "# Index\n\n## spikes (4)\n")
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md",
        policy={"spikes": "aggregate:test"},
    )
    assert findings == []


def test_aggregate_heading_wrong_count_is_stale(tmp_path):
    root = tmp_path / "p"
    _spikes(root, 4)
    _index(root, "# Index\n\n## spikes (2)\n")
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md",
        policy={"spikes": "aggregate:test"},
    )
    assert _checks(findings) == [CHECK_STALE_COUNT]


def test_aggregate_missing_row_is_missing_entry(tmp_path):
    root = tmp_path / "p"
    _spikes(root, 2)
    _index(root, "# Index\n")
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md",
        policy={"spikes": "aggregate:test"},
    )
    assert _checks(findings) == [CHECK_MISSING_ENTRY]


# ---------------------------------------------------------------------------
# AC-1314.5 -- dangling entry
# ---------------------------------------------------------------------------

def test_dangling_index_link(tmp_path):
    root = tmp_path / "p"
    _index(root, "# Index\n\n[x](plans/entfernt.md)\n")
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md", policy={},
    )
    assert _checks(findings) == [CHECK_DANGLING_ENTRY]
    assert findings[0].severity is Severity.WARNING


# ---------------------------------------------------------------------------
# AC-1314.6 -- empty directory
# ---------------------------------------------------------------------------

def test_empty_directory_yields_nothing(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "runbooks" / ".gitkeep")
    assert check_doc_index(root, policy={}) == []


# ---------------------------------------------------------------------------
# AC-1314.7 -- legacy patterns are skipped
# ---------------------------------------------------------------------------

def test_legacy_pattern_skips_page(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "plans" / "audit-1.md", "# Audit\n")
    _write(root / "docs" / "plans" / "keep.md", "# Keep\n")
    _index(root, "# Index\n\n[keep](plans/keep.md)\n")
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md",
        policy={"plans": "indexed"},
        legacy_patterns=("docs/plans/audit-*.md",),
    )
    assert findings == []
    assert not any("audit-1" in f.file for f in findings)


# ---------------------------------------------------------------------------
# AC-1314.9 -- per-directory index wins locally, index.md is not a page
# ---------------------------------------------------------------------------

def test_local_index_wins_and_index_itself_is_not_a_page(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "plans" / "plan-a.md", "# Plan\n")
    _write(root / "docs" / "plans" / "index.md", "# Plans\n\n[a](plan-a.md)\n")
    _index(root, "# Central index\n")
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md", policy={"plans": "indexed"},
    )
    assert findings == []


# ---------------------------------------------------------------------------
# AC-1314.16 -- root pages need a link in the root section
# ---------------------------------------------------------------------------

def test_root_page_missing_from_root_section(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "hook-latency-baseline.md", "# Baseline\n")
    _index(root, "# Index\n\n## Root-Dateien\n\n| Datei |\n|---|\n")
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md", policy={},
    )
    assert _checks(findings) == [CHECK_MISSING_ENTRY]
    assert findings[0].file == "docs/hook-latency-baseline.md"


def test_root_page_linked_in_root_section(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "hook-latency-baseline.md", "# Baseline\n")
    _index(root, "# Index\n\n## Root-Dateien\n\n| [hook-latency-baseline.md](hook-latency-baseline.md) |\n")
    assert check_doc_index(
        root, index_path=root / "docs" / "INDEX.md", policy={},
    ) == []


def test_generated_root_page_is_exempt(tmp_path):
    """Sync-owned root pages (docs/issue-labels.md) need no manual index row."""
    root = tmp_path / "p"
    _write(
        root / "docs" / "issue-labels.md",
        GENERATED_PAGE_PREFIX + " issue-labels; do not edit -->\n\n# Issue labels\n",
    )
    _index(root, "# Index\n\n## Root-Dateien\n")
    assert check_doc_index(
        root, index_path=root / "docs" / "INDEX.md", policy={},
    ) == []


# ---------------------------------------------------------------------------
# Missing / unreadable index, missing docs
# ---------------------------------------------------------------------------

def test_missing_docs_returns_empty(tmp_path):
    assert check_doc_index(tmp_path) == []


def test_unreadable_index_is_one_error(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "concepts" / "a.md", "# A\n")
    (root / "docs" / "INDEX.md").mkdir(parents=True)
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md", policy={"concepts": "indexed"},
    )
    assert _checks(findings) == [CHECK_UNREADABLE_INDEX]
    assert findings[0].severity is Severity.ERROR


def test_missing_index(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "concepts" / "a.md", "# A\n")
    findings = check_doc_index(root, policy={"concepts": "indexed"})
    assert _checks(findings) == [CHECK_MISSING_INDEX]


# ---------------------------------------------------------------------------
# AC-1314.8 -- config self-skip + CLI exit codes
# ---------------------------------------------------------------------------

def _config(root: Path, text: str) -> None:
    _write(root / ".meta-config" / "project.yaml", text)


def test_resolve_index_target_variants(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    # missing config -> fail open to checking the default index
    assert resolve_index_target(root) == (root / "docs" / "INDEX.md", None)
    _config(root, "spec-plan-workflow:\n  index:\n    mode: off\n")
    assert resolve_index_target(root) == (None, "index mode off")
    _config(root, (
        "spec-plan-workflow:\n  index:\n    mode: knowledge-engine\n"
        "knowledge-engine:\n  okf:\n    auto-index: true\n"
    ))
    assert resolve_index_target(root) == (None, "knowledge engine owns indexing")
    _config(root, (
        "spec-plan-workflow:\n  index:\n    mode: knowledge-engine\n"
        "    fallback-index: docs/MY_INDEX.md\n"
        "knowledge-engine:\n  okf:\n    auto-index: false\n"
    ))
    assert resolve_index_target(root) == (root / "docs" / "MY_INDEX.md", None)
    _config(root, "spec-plan-workflow:\n  index:\n    mode: file-index\n")
    assert resolve_index_target(root) == (root / "docs" / "INDEX.md", None)
    # explicit index always wins, even over mode: off
    _config(root, "spec-plan-workflow:\n  index:\n    mode: off\n")
    assert resolve_index_target(root, explicit_index=root / "X.md") == (root / "X.md", None)


def test_cli_skips_on_mode_off(tmp_path):
    root = tmp_path / "p"
    _config(root, "spec-plan-workflow:\n  index:\n    mode: off\n")
    result = _run_cli(root)
    assert result.returncode == 0, result.stderr
    assert "doc-index: skipped (index mode off)" in result.stdout


def test_cli_skips_when_knowledge_engine_owns_index(tmp_path):
    root = tmp_path / "p"
    _config(root, (
        "spec-plan-workflow:\n  index:\n    mode: knowledge-engine\n"
        "knowledge-engine:\n  okf:\n    auto-index: true\n"
    ))
    result = _run_cli(root)
    assert result.returncode == 0, result.stderr
    assert "doc-index: skipped (knowledge engine owns indexing)" in result.stdout


def test_cli_file_index_checks_fallback(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "concepts" / "a.md", "# A\n")
    _index(root, "# Index\n")
    _config(root, "spec-plan-workflow:\n  index:\n    mode: file-index\n")
    result = _run_cli(root)
    assert result.returncode == 1
    assert "doc-index.missing-entry" in result.stdout


def test_cli_missing_config_checks_default(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "concepts" / "a.md", "# A\n")
    _index(root, "# Index\n")
    result = _run_cli(root)
    assert result.returncode == 1
    assert "doc-index.missing-entry" in result.stdout


def test_cli_explicit_index_overrides_skip(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "concepts" / "a.md", "# A\n")
    _index(root, "# Index\n")
    _config(root, "spec-plan-workflow:\n  index:\n    mode: off\n")
    result = _run_cli(root, "--index", "docs/INDEX.md")
    assert result.returncode == 1
    assert "doc-index.missing-entry" in result.stdout


def test_cli_json_output(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "concepts" / "a.md", "# A\n")
    _index(root, "# Index\n")
    result = _run_cli(root, "--json")
    assert result.returncode == 1
    assert '"check": "doc-index.missing-entry"' in result.stdout
    assert '"errors": 1' in result.stdout


def test_cli_unreadable_index_argument_exits_2(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    result = _run_cli(root, "--index", "docs/NOPE.md")
    assert result.returncode == 2


def test_cli_missing_root_exits_2(tmp_path):
    result = _run_cli(tmp_path / "does-not-exist")
    assert result.returncode == 2


# ---------------------------------------------------------------------------
# Report-only parameter (consumer API, Spec IC-1314-5)
# ---------------------------------------------------------------------------

def test_report_only_downgrades_errors(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "concepts" / "a.md", "# A\n")
    _index(root, "# Index\n")
    findings = check_doc_index_for_project(
        root, index_path=root / "docs" / "INDEX.md",
        policy={"concepts": "indexed"}, report_only=True,
    )
    assert _checks(findings) == [CHECK_MISSING_ENTRY]
    assert findings[0].severity is Severity.WARNING
    assert findings[0].message.startswith("[report-only]")


# ---------------------------------------------------------------------------
# ERROR-mode wiring (Slice 2): default is ERROR, consistency-check.py does not
# pass report_only
# ---------------------------------------------------------------------------

def test_project_wrapper_defaults_to_error(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "concepts" / "a.md", "# A\n")
    _index(root, "# Index\n")
    findings = check_doc_index_for_project(
        root, index_path=root / "docs" / "INDEX.md", policy={"concepts": "indexed"},
    )
    assert _checks(findings) == [CHECK_MISSING_ENTRY]
    assert findings[0].severity is Severity.ERROR
    assert not findings[0].message.startswith("[report-only]")


def test_consistency_check_wiring_uses_error_mode():
    """scripts/consistency-check.py calls the check without report_only=True."""
    import ast

    source = (REPO_ROOT / "scripts" / "consistency-check.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "check_doc_index_for_project"
    ]
    assert calls, "check_doc_index_for_project is not called in consistency-check.py"
    for call in calls:
        assert not any(kw.arg == "report_only" for kw in call.keywords), (
            "consistency-check.py must call the check in ERROR mode "
            "(no report_only=True)"
        )


def test_shipped_index_is_clean():
    """The repository's own docs/INDEX.md passes the guard (backfill complete)."""
    findings = check_doc_index(
        REPO_ROOT, index_path=REPO_ROOT / "docs" / "INDEX.md",
    )
    assert findings == []


def test_policy_covers_known_agent_meta_dirs():
    """The shipped policy stays non-empty and uses only the three forms."""
    assert INDEX_POLICY
    for name, value in INDEX_POLICY.items():
        kind, _, reason = value.partition(":")
        assert kind in {"indexed", "aggregate", "exempt"}, name
        if kind in {"aggregate", "exempt"}:
            assert reason, f"{name}: {kind} needs a reason"


# ---------------------------------------------------------------------------
# #1797 -- archive-candidate, stale Stand/count checks and --fix/--write
# ---------------------------------------------------------------------------

from datetime import date  # noqa: E402

from lib.consistency.doc_index import (  # noqa: E402
    CHECK_ARCHIVE_CANDIDATE,
    CHECK_STALE_STAND,
    fix_doc_index,
    is_terminal_status,
)


@pytest.mark.parametrize("status,expected", [
    ("umgesetzt (PR #1469 offen, Merge ausstehend)", True),
    ("teilweise umgesetzt (PR #1282)", False),
    ("PHASE 0 COMPLETE — PHASE 1 (Tasks 8-9) DECLINED (won't-do)", True),
    ("APPROVED (2026-12-20); ... W0b umgesetzt, W1/W2 ... gesperrt", False),
    ("complete (2026-12-16)", True),
    ("aufgelöst — ...", True),
    ("geplant", False),
    ("not done", False),
])
def test_is_terminal_status_examples(status, expected):
    assert is_terminal_status(status) is expected


def test_archive_candidate_warns_only_for_non_archived_terminal_plan(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "plans" / "a.md", "# A\n")
    _write(root / "docs" / "plans" / "b.md", "# B\n")
    _write(root / "docs" / "plans" / "archive" / "c.md", "# C\n")
    _index(root, (
        "# Index\n\n## plans (3)\n\n"
        "| Datei | Titel | Status | Datum |\n|---|---|---|---|\n"
        "| [plans/a.md](plans/a.md) | A | umgesetzt (PR #1 offen) | 2026-12-01 |\n"
        "| [plans/b.md](plans/b.md) | B | teilweise umgesetzt (PR #2) | 2026-12-02 |\n"
        "| [plans/archive/c.md](plans/archive/c.md) | C | complete (2026-12-16) | 2026-12-03 |\n"
    ))
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md", policy={"plans": "indexed"},
    )
    candidates = [f for f in findings if f.check == CHECK_ARCHIVE_CANDIDATE]
    assert [f.file for f in candidates] == ["docs/plans/a.md"]
    assert candidates[0].severity is Severity.WARNING
    assert "umgesetzt" in candidates[0].message
    assert "git mv docs/plans/a.md docs/plans/archive/a.md" in candidates[0].suggestion


def test_stale_stand_detected_and_fixed_by_cli_write(tmp_path):
    root = tmp_path / "p"
    _index(root, (
        "# Index\n\n"
        "- Stand: 2026-01-01 — 5 Dateien unter `docs/`, davon 4 Markdown-Dateien.\n"
    ))
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md", policy={},
    )
    assert [f.check for f in findings] == [CHECK_STALE_STAND]
    assert findings[0].severity is Severity.WARNING

    result = _run_cli(root, "--index", "docs/INDEX.md", "--fix", "--write")
    assert result.returncode == 0, result.stdout + result.stderr
    text = (root / "docs" / "INDEX.md").read_text(encoding="utf-8")
    assert (
        f"- Stand: {date.today().isoformat()} — 1 Dateien unter `docs/`, "
        "davon 1 Markdown-Dateien."
    ) in text
    assert check_doc_index(
        root, index_path=root / "docs" / "INDEX.md", policy={},
    ) == []


def test_stale_indexed_heading_count_detected_and_fixed(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "concepts" / "a.md", "# A\n")
    _index(root, (
        "# Index\n\n## concepts (5)\n\n"
        "| Datei | Titel | Status | Datum |\n|---|---|---|---|\n"
        "| [concepts/a.md](concepts/a.md) | A | — | — |\n"
    ))
    findings = check_doc_index(
        root, index_path=root / "docs" / "INDEX.md",
        policy={"concepts": "indexed"},
    )
    assert [f.check for f in findings] == [CHECK_STALE_COUNT]
    assert findings[0].severity is Severity.WARNING

    result = _run_cli(root, "--index", "docs/INDEX.md", "--fix", "--write")
    assert result.returncode == 0, result.stdout + result.stderr
    text = (root / "docs" / "INDEX.md").read_text(encoding="utf-8")
    assert "## concepts (1)" in text
    assert check_doc_index(
        root, index_path=root / "docs" / "INDEX.md",
        policy={"concepts": "indexed"},
    ) == []


def test_cli_fix_dry_run_proposes_and_write_adds_rows_idempotently(tmp_path):
    root = tmp_path / "p"
    _write(
        root / "docs" / "plans" / "2026-12-20-new-plan.md",
        "# New Plan\n\n> Status: open\n",
    )
    _write(root / "docs" / "plans" / "notes.md", "No heading metadata.\n")
    index_body = (
        "# Index\n\n## plans (0)\n\n### 2026-12\n\n"
        "| Datei | Titel | Status | Datum |\n|---|---|---|---|\n"
    )
    index = _index(root, index_body)

    dry = _run_cli(root, "--index", "docs/INDEX.md", "--fix")
    assert dry.returncode == 1
    assert "[FIX] added INDEX row for docs/plans/2026-12-20-new-plan.md" in dry.stdout
    assert (
        "| [plans/2026-12-20-new-plan.md](plans/2026-12-20-new-plan.md) "
        "| New Plan | open | 2026-12-20 |"
    ) in dry.stdout
    assert index.read_text(encoding="utf-8") == index_body

    written = _run_cli(root, "--index", "docs/INDEX.md", "--fix", "--write")
    assert written.returncode == 0, written.stdout + written.stderr
    text = index.read_text(encoding="utf-8")
    assert "## plans (2)" in text
    assert (
        "| [plans/2026-12-20-new-plan.md](plans/2026-12-20-new-plan.md) "
        "| New Plan | open | 2026-12-20 |"
    ) in text
    assert "| [plans/notes.md](plans/notes.md) | — | — | — |" in text
    assert check_doc_index(
        root, index_path=index, policy={"plans": "indexed"},
    ) == []

    again = _run_cli(root, "--index", "docs/INDEX.md", "--fix", "--write")
    assert again.returncode == 0, again.stdout + again.stderr
    assert "[FIX]" not in again.stdout
    assert "0 fix(es)" in again.stdout
    assert index.read_text(encoding="utf-8") == text


def test_cli_fix_json_fields(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "analysis" / "evidence" / "x.md", "# Evidence X\n")
    _index(root, (
        "# Index\n\n## analysis (0)\n\n"
        "| Datei | Titel | Status | Datum |\n|---|---|---|---|\n"
    ))
    result = _run_cli(root, "--index", "docs/INDEX.md", "--fix", "--json")
    assert result.returncode == 1
    data = json.loads(result.stdout)
    assert data["written"] is False
    assert any("added INDEX row for docs/analysis/evidence/x.md" in f for f in data["fixes"])


def test_cli_write_without_fix_exits_2(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    result = _run_cli(root, "--write")
    assert result.returncode == 2


def test_fix_doc_index_returns_without_writing(tmp_path):
    root = tmp_path / "p"
    _write(root / "docs" / "plans" / "2026-12-20-x.md", "# X\n")
    index = _index(root, (
        "# Index\n\n## plans (0)\n\n### 2026-12\n\n"
        "| Datei | Titel | Status | Datum |\n|---|---|---|---|\n"
    ))
    before = index.read_text(encoding="utf-8")
    text, changes = fix_doc_index(
        root, index_path=index, policy={"plans": "indexed"},
        today=date(2026, 12, 29),
    )
    assert changes
    assert index.read_text(encoding="utf-8") == before
    assert "plans/2026-12-20-x.md" in text
