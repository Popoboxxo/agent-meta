"""Issue #1692 sync-hygiene cluster regressions.

Covers the behavioural fixes for the warning noise, backup-file loading,
deprecated tmp-sink alias, secret-scan hook warning, minimal-config warning
baseline and report-completeness explanation. Environment-only items (pin
match, Claude binary noise) are evidence-documented in the issue report.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from lib import config as config_module  # noqa: E402
from lib.agent_report import _measure_provider_dir, measure_description_index  # noqa: E402
from lib.agent_sync import _iter_agent_candidates  # noqa: E402
from lib.artifact_locations import resolve_artifact_locations  # noqa: E402
from lib.consistency.report import Finding, Severity  # noqa: E402
from lib.consistency.report_content import check_report_completeness  # noqa: E402
from lib.hooks import collect_hook_sources  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.repo_containment import default_repo_containment_block  # noqa: E402
from lib.sync_pipeline import _log_context_finding  # noqa: E402
from tests.timeouts import SYNC_TIMEOUT  # noqa: E402


def test_backup_files_not_loaded_as_agents(tmp_path):
    body = "---\nname: x\ndescription: d\n---\nbody\n"
    (tmp_path / "x.md").write_text(body)
    (tmp_path / "x.md.sync-backup-20260101-000000").write_text(body)
    assert set(_measure_provider_dir(tmp_path)) == {"x"}
    assert set(measure_description_index(tmp_path)) == {"x"}


def test_backup_files_not_loaded_as_agent_candidates(tmp_path):
    body = "---\nname: x\ndescription: d\n---\nbody\n"
    (tmp_path / "x.md").write_text(body)
    (tmp_path / "x.md.sync-backup-20260101-000000").write_text(body)
    names = [p.name for p in _iter_agent_candidates(tmp_path, {"agent_ext": ".md"})]
    assert names == ["x.md"]


def test_backup_files_not_loaded_as_hooks(tmp_path):
    layer = tmp_path / "hooks" / "1-generic"
    layer.mkdir(parents=True)
    (layer / "x.sh").write_text("#!/bin/bash\n", encoding="utf-8")
    (layer / "x.sh.sync-backup-20260101-000000").write_text(
        "#!/bin/bash\n", encoding="utf-8")
    sources = collect_hook_sources(tmp_path, [])
    assert [name for _path, name in sources] == ["x.sh"]


def test_default_block_has_no_deprecated_path_alias():
    assert "path" not in default_repo_containment_block()["tmp-sink"]


def test_example_template_has_no_active_tmp_sink_path():
    text = (ROOT / "templates/configs/project.yaml.example").read_text()
    sink = text.split("  tmp-sink:\n", 1)[1].split("\n\n", 1)[0]
    assert not [l for l in sink.splitlines() if l.startswith("    path:")]


def test_deprecated_tmp_sink_alias_still_accepted_with_warning():
    config = {"repo_containment": {"tmp-sink": {"path": "legacy-sink"}}}
    findings = config_module._artifact_deprecation_warnings(config, ROOT, None)
    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert "repo_containment.tmp-sink.path" in findings[0].message
    assert "deprecated" in findings[0].message
    matrix = resolve_artifact_locations(config, ROOT, None)
    assert matrix.classes["scratch"].path == "legacy-sink"


def test_context_finding_log_includes_suggestion():
    log = SyncLog()
    finding = Finding(
        Severity.WARNING, "context.example", ".claude/x.md", "something happened",
        "do the concrete thing",
    )
    _log_context_finding(log, finding)
    assert log.warnings == [
        "[WARN]   context.example: .claude/x.md: something happened — do the concrete thing"
    ]


def _write_minimal_project(root: Path, providers: tuple[str, ...] = ("Claude",)) -> None:
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    scenario = (
        ROOT / "tests" / "scenarios" / "configs" / "01-minimal-claude.project.yaml"
    ).read_text(encoding="utf-8")
    scenario = scenario.replace(
        "agent-meta-version: 0.101.0", f"agent-meta-version: {version}", 1)
    provider_lines = "".join(f"- {p}\n" for p in providers)
    scenario = scenario.replace(
        "ai-providers:\n- Claude\n", f"ai-providers:\n{provider_lines}", 1)
    (root / ".meta-config").mkdir(parents=True)
    (root / ".meta-config" / "project.yaml").write_text(scenario, encoding="utf-8")


@pytest.mark.parametrize(
    ("providers", "expected_count", "expected_surface_lines"),
    [
        (("Claude",), 9, 1),
        # #1755: Gemini's UNVERIFIED per-rule-file char cap (12000) is gone,
        # so the shared AGENTS.md no longer adds an over-soft-cap warning.
        (("Claude", "Opencode", "Gemini"), 13, 3),
    ],
)
def test_minimal_config_warning_baseline_is_documented_and_actionable(
    tmp_path, providers, expected_count, expected_surface_lines,
):
    """The documented minimal-config baseline is exactly 9 (1 provider) / 13 (3 providers)."""
    _write_minimal_project(tmp_path, providers)
    tmpdir = tmp_path / "tmp"
    tmpdir.mkdir()
    env = os.environ.copy()
    env["TMPDIR"] = str(tmpdir)
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "sync.py"), "--init"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=SYNC_TIMEOUT,
    )
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    log_text = (tmp_path / "sync.log").read_text(encoding="utf-8")
    warnings = re.findall(r"^\[WARN\]\s+(.*)$", log_text, re.M)
    assert len(warnings) == expected_count, "\n".join(warnings)
    dropped = [w for w in warnings if w.startswith("active-set.pipeline-dropped:")]
    assert len(dropped) == 6, dropped
    assert not any("quality-pipelines:" in w for w in warnings), warnings
    assert not any("dangling-mention-frontmatter" in w for w in warnings), warnings
    assert any(w.startswith("orchestrator.strict") for w in warnings), warnings
    surface = [w for w in warnings if w.startswith("surface-unverified:")]
    assert len(surface) == expected_surface_lines, surface
    assert any(w.startswith("context.agent-description-budget:") for w in warnings), warnings
    action_markers = (
        "To enable:", "Set orchestrator.mode:", "verify the surface at runtime",
        "shorten long descriptions", "shrink the entry file",
    )
    assert all(any(m in w for m in action_markers) for w in warnings), warnings


def test_report_completeness_explains_legacy_warning_ratchet(tmp_path):
    project = tmp_path / "project"
    report = project / "docs" / "analysis" / "legacy.md"
    report.parent.mkdir(parents=True)
    report.write_text("# Legacy report\n\nBody.\n", encoding="utf-8")
    findings = check_report_completeness(project, {}, agent_meta_root=ROOT)
    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert "legacy" in findings[0].suggestion.lower()
    assert "WARNING" in findings[0].suggestion
    assert "ERROR" in findings[0].suggestion
