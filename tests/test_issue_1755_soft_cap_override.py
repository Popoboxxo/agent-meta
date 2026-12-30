"""Issue #1755: project-level soft-cap override/waiver and cap alignment.

Acceptance criteria:

1. A project can acknowledge/override a soft cap declaratively without editing
   framework files; the warning is suppressed and the override is visible in
   ``--validate``/docs.
2. Template recommendation, ``context_file.max_lines`` and the provider cap do
   not contradict each other.
3. ``context.over-soft-cap`` stays a WARNING (never a hard failure) by default.

Run: python3 -m pytest tests/test_issue_1755_soft_cap_override.py -q
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.consistency import context_budget as cb  # noqa: E402
from lib.consistency import context_size  # noqa: E402
from lib.consistency import context_soft_cap as csc  # noqa: E402
from lib.consistency.report import Severity  # noqa: E402

SCHEMA_PATH = REPO_ROOT / "config" / "project-config.schema.json"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _caps(**overrides) -> dict:
    caps = {"context_file": "ENTRY.md"}
    caps.update(overrides)
    return {"P": caps}


def _findings(tmp_path: Path, config: dict, lines: int = 30, **caps):
    _write(tmp_path / "ENTRY.md", "x\n" * lines)
    return cb.check_over_soft_cap(
        tmp_path, ["P"], _caps(**caps), None, config=config,
    )


# --- AC 1: declarative override/waiver, visible in --validate ----------------

def test_schema_accepts_override_and_rejects_invalid_shapes():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    base = {"project": {"name": "t", "prefix": "t", "short": "t"},
            "ai-providers": ["Claude"]}

    jsonschema.validate(
        {**base, "context_file": {"soft_cap_override": {
            "reason": "shared AGENTS.md kept at 250 lines",
            "lines": 250, "chars": 30000, "bytes": 40000,
        }}},
        schema,
    )
    jsonschema.validate(
        {**base, "context_file": {"soft_cap_override": {
            "reason": "acknowledged as-is"}}},
        schema,
    )
    for bad in (
        {"lines": 250},                       # missing reason
        {"reason": ""},                       # empty reason
        {"reason": "x", "lines": 0},          # non-positive cap
        {"reason": "x", "lines": "250"},      # wrong type
        {"reason": "x", "unknown": 1},        # closed object
    ):
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(
                {**base, "context_file": {"soft_cap_override": bad}}, schema,
            )


def test_reason_only_override_suppresses_all_provider_soft_caps(tmp_path):
    findings = _findings(
        tmp_path,
        {"context_file": {"soft_cap_override": {"reason": "accepted shared AGENTS.md"}}},
        lines=50,
        context_soft_cap_bytes=10,
        context_soft_cap_chars=10,
        context_soft_cap_lines=10,
    )
    assert [f for f in findings if f.severity is Severity.WARNING] == []
    infos = [f for f in findings if f.severity is Severity.INFO]
    assert len(infos) == 1
    assert infos[0].check == "context.soft-cap-override"
    assert "accepted shared AGENTS.md" in infos[0].message


def test_override_values_replace_provider_cap_per_dimension(tmp_path):
    # provider lines cap 10; project override raises it to 40
    findings = _findings(
        tmp_path,
        {"context_file": {"soft_cap_override": {"reason": "raised", "lines": 40}}},
        lines=30,
        context_soft_cap_lines=10,
    )
    assert [f for f in findings if f.severity is Severity.WARNING] == []

    # file 30 lines still above an override cap of 20 -> WARNING (never ERROR)
    findings = _findings(
        tmp_path,
        {"context_file": {"soft_cap_override": {"reason": "raised", "lines": 20}}},
        lines=30,
        context_soft_cap_lines=10,
    )
    warnings = [f for f in findings if f.severity is Severity.WARNING]
    assert len(warnings) == 1
    assert warnings[0].check == "context.over-soft-cap"
    assert warnings[0].severity is Severity.WARNING
    assert "soft cap is 20 lines" in warnings[0].message
    assert "context_file.soft_cap_override" in warnings[0].message


def test_invalid_override_is_not_applied_and_is_visible(tmp_path):
    bad = {"context_file": {"soft_cap_override": {"lines": 100}}}
    findings = _findings(tmp_path, bad, lines=30, context_soft_cap_lines=10)
    assert any(f.check == "context.over-soft-cap"
               and f.severity is Severity.WARNING for f in findings)
    invalid = [f for f in findings if f.check == "context.soft-cap-override"]
    assert len(invalid) == 1
    assert invalid[0].severity is Severity.WARNING
    assert "reason" in invalid[0].message


def test_check_soft_cap_override_surfaces_info_and_warning():
    good = {"context_file": {"soft_cap_override": {
        "reason": "justified", "lines": 250}}}
    (finding,) = csc.check_soft_cap_override(good)
    assert finding.severity is Severity.INFO
    assert finding.check == "context.soft-cap-override"
    assert finding.file == ".meta-config/project.yaml"
    assert "justified" in finding.message and "lines=250" in finding.message

    bad = {"context_file": {"soft_cap_override": {"lines": 250}}}
    (finding,) = csc.check_soft_cap_override(bad)
    assert finding.severity is Severity.WARNING
    assert finding.check == "context.soft-cap-override"
    assert "reason" in finding.message

    assert csc.check_soft_cap_override({}) == []


def test_validate_wiring_surfaces_override(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location(
        "_cc_1755", REPO_ROOT / "scripts" / "consistency-check.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    sentinel = csc.check_soft_cap_override(
        {"context_file": {"soft_cap_override": {"reason": "x", "lines": 250}}})[0]
    for name in (
        "check_sync_cli_docs", "check_ui_help_mappings", "check_readme_docs_index",
        "check_requirements_no_plan_sections", "check_context_file_size",
        "check_context_topology_consistency",
    ):
        monkeypatch.setattr(module, name, lambda *_a, **_k: [])
    monkeypatch.setattr(module, "check_doc_index_for_project", lambda *_a, **_k: [])
    monkeypatch.setattr(
        module, "resolve_artifact_locations",
        lambda *_a, **_k: type("M", (), {"legacy": (), "unmanaged": ()})(),
    )
    monkeypatch.setattr(module, "check_soft_cap_override", lambda cfg: [sentinel])

    findings = module._docs_and_ui_checks(
        tmp_path, None, {"context_file": {"soft_cap_override": {
            "reason": "x", "lines": 250}}},
    )
    assert sentinel in findings


# --- AC 2: template recommendation, max_lines, provider cap align ------------

def test_default_max_lines_and_provider_cap_and_template_align():
    caps = yaml.safe_load(
        (REPO_ROOT / "config" / "provider-capabilities.yaml").read_text(encoding="utf-8")
    )["capabilities"]
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    template = (REPO_ROOT / "templates" / "configs" / "CLAUDE.project-template.md").read_text(
        encoding="utf-8")

    assert context_size.DEFAULT_MAX_LINES == 200
    assert caps["Claude"]["context_soft_cap_lines"] == 200
    assert schema["properties"]["context_file"]["properties"]["max_lines"]["default"] == 200
    assert "200–500" not in template and "200-500" not in template
    assert "200 Zeilen" in template or "≤ 200" in template

    # UNVERIFIED per-rule-file cap must not apply to the shared entry file.
    assert caps["Gemini"]["context_soft_cap_chars"] is None
    assert (REPO_ROOT / "docs" / "guides" / "setup" / "instantiate-project.md").read_text(
        encoding="utf-8").find("200–500") == -1


def test_max_lines_is_authoritative_over_provider_line_cap(tmp_path):
    # explicit project max_lines 20 wins over provider cap 10
    under = _findings(
        tmp_path,
        {"context_file": {"max_lines": 20}},
        lines=15,
        context_soft_cap_lines=10,
    )
    assert [f for f in under if f.severity is Severity.WARNING] == []

    over = _findings(
        tmp_path,
        {"context_file": {"max_lines": 20}},
        lines=25,
        context_soft_cap_lines=10,
    )
    warnings = [f for f in over if f.severity is Severity.WARNING]
    assert len(warnings) == 1
    assert "soft cap is 20 lines" in warnings[0].message
    assert "context_file.max_lines" in warnings[0].message

    # size_guard uses the same authoritative threshold -> no contradiction
    _write(tmp_path / "ENTRY.md",
           "<!-- agent-meta:managed-begin -->\n" + "x\n" * 25)
    size_findings = context_size.check_context_file_size(
        tmp_path,
        config={"context_file": {"max_lines": 20}},
        provider_config={"P": {"context_file": "ENTRY.md"}},
    )
    assert len(size_findings) == 1 and "(limit: 20)" in size_findings[0].message


def test_oversize_acknowledged_suppresses_line_soft_cap_not_other_units(tmp_path):
    line_only = _findings(
        tmp_path,
        {"context_file": {"oversize_acknowledged": True}},
        lines=30,
        context_soft_cap_lines=10,
    )
    assert [f for f in line_only if f.severity is Severity.WARNING] == []

    with_chars = _findings(
        tmp_path,
        {"context_file": {"oversize_acknowledged": True}},
        lines=30,
        context_soft_cap_lines=10,
        context_soft_cap_chars=10,
    )
    assert [f.check for f in with_chars if f.severity is Severity.WARNING] == [
        "context.over-soft-cap"
    ]


def test_shared_entry_file_reports_line_soft_cap_once(tmp_path):
    _write(tmp_path / "ENTRY.md", "x\n" * 30)
    caps = {
        "A": {"context_file": "ENTRY.md"},
        "B": {"context_file": "ENTRY.md"},
    }
    findings = cb.check_over_soft_cap(
        tmp_path, ["A", "B"], caps, None,
        config={"context_file": {"max_lines": 20}},
    )
    warnings = [f for f in findings if f.severity is Severity.WARNING]
    assert len(warnings) == 1
    assert "shared with: B" in warnings[0].message


# --- AC 3: warning-only default ---------------------------------------------

def test_over_soft_cap_stays_warning_by_default():
    assert cb.EMITTED_SEVERITY["context.over-soft-cap"] is Severity.WARNING
    assert "context.over-soft-cap" not in cb.PHASE1_PROMOTED
