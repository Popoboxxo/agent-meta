"""Consistency-check tests for the merge policy (issue #783, IC-6).

One probe per finding id of ``merge-policy.*``, plus missing-config and
exit-code behaviour (WARNING -> rc 0, ERROR -> rc 1).

Run: python3 -m pytest tests/test_merge_policy_consistency.py -q
"""
from __future__ import annotations

from pathlib import Path

from scripts.lib.consistency.merge_policy import check_merge_policy
from scripts.lib.consistency.report import Severity, print_report

_REPO_ROOT = Path(__file__).resolve().parent.parent

_GOOD_TEMPLATE = """\
{{#if MERGE_GATE_ENABLED}}
{{MERGE_POLICY_BLOCK}}
Merge gate: {{MERGE_GATE_CLAIM}}.

{{MERGE_POLICY_NOTICE}}
{{/if}}
"""


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _project_config(tmp_path: Path, body: str) -> Path:
    path = tmp_path / ".meta-config" / "project.yaml"
    _write(path, body)
    return path


def _checks(findings) -> list[str]:
    return [f.check for f in findings]


def _report_rc(findings, root: Path) -> int:
    return print_report(findings, root, changed_only=False)


# ── 1. WARNING: deny without capability -> exactly one no-hook-support, rc 0 ──


def test_deny_without_capability_yields_one_warning_and_rc0(tmp_path):
    config_path = _project_config(
        tmp_path,
        'ai-providers:\n  - Opencode\ngit:\n  merge-enforcement: deny\n',
    )
    findings = check_merge_policy(_REPO_ROOT, config_path)

    assert len(findings) == 1
    assert findings[0].check == "merge-policy.no-hook-support"
    assert findings[0].severity == Severity.WARNING
    assert _report_rc(findings, tmp_path) == 0


# ── 2. ERROR: invalid enum value ────────────────────────────────────────────


def test_invalid_enum_yields_invalid_error_and_rc1(tmp_path):
    config_path = _project_config(
        tmp_path,
        "git:\n  merge-enforcement: denny\n",
    )
    findings = check_merge_policy(_REPO_ROOT, config_path)

    invalid = [f for f in findings if f.check == "merge-policy.invalid"]
    assert len(invalid) == 1
    assert invalid[0].severity == Severity.ERROR
    assert _report_rc(findings, tmp_path) == 1


# ── 3. ERROR: unknown nested key ────────────────────────────────────────────


def test_unknown_git_key_yields_unknown_key_error(tmp_path):
    config_path = _project_config(
        tmp_path,
        "git:\n  merge-polcy: manual\n",
    )
    findings = check_merge_policy(_REPO_ROOT, config_path)

    unknown = [f for f in findings if f.check == "merge-policy.unknown-key"]
    assert len(unknown) == 1
    assert unknown[0].severity == Severity.ERROR
    assert "merge-polcy" in unknown[0].message
    assert _report_rc(findings, tmp_path) == 1


# ── 4. ERROR: forbidden combination agent-allowed + deny ────────────────────


def test_incompatible_combination_yields_incompatible_error(tmp_path):
    config_path = _project_config(
        tmp_path,
        "git:\n  merge-policy: agent-allowed\n  merge-enforcement: deny\n",
    )
    findings = check_merge_policy(_REPO_ROOT, config_path)

    incompatible = [
        f for f in findings if f.check == "merge-policy.incompatible"
    ]
    assert len(incompatible) == 1
    assert incompatible[0].severity == Severity.ERROR
    assert _report_rc(findings, tmp_path) == 1


# ── 5. ERROR: unparseable project.yaml -> unreadable, no crash ──────────────


def test_unparseable_config_yields_unreadable_error_without_crash(tmp_path):
    config_path = _project_config(tmp_path, "git: [unclosed\n  merge-policy: manual\n")
    findings = check_merge_policy(_REPO_ROOT, config_path)

    unreadable = [f for f in findings if f.check == "merge-policy.unreadable"]
    assert len(unreadable) == 1
    assert unreadable[0].severity == Severity.ERROR
    assert _report_rc(findings, tmp_path) == 1


# ── 6. ERROR: capability declared without verified hook support ─────────────


def _registry_fixture(
    root: Path,
    *,
    capabilities: str,
    hook_fields: str,
    git_template: str = _GOOD_TEMPLATE,
) -> Path:
    _write(
        root / "config" / "ai-providers.yaml",
        "providers:\n"
        "  Alpha:\n"
        "    agents_dir: .alpha/agents\n"
        "    agent_ext: .md\n"
        f"    capabilities:\n{capabilities}"
        f"{hook_fields}",
    )
    _write(root / "agents" / "1-generic" / "git.md", git_template)
    _write(
        root / "agents" / "1-generic" / "orchestrator.md", _GOOD_TEMPLATE
    )
    return _project_config(
        root,
        "ai-providers:\n  - Alpha\n"
        "git:\n  merge-policy: manual\n  merge-enforcement: off\n",
    )


def test_capability_without_hook_support_yields_capability_mismatch(tmp_path):
    config_path = _registry_fixture(
        tmp_path,
        capabilities="    - merge-gate-hook\n",
        hook_fields="    has_hooks: true\n",
    )
    findings = check_merge_policy(tmp_path, config_path)

    mismatch = [
        f for f in findings if f.check == "merge-policy.capability-mismatch"
    ]
    assert len(mismatch) == 1
    assert mismatch[0].severity == Severity.ERROR
    assert _report_rc(findings, tmp_path) == 1


# ── 7. ERROR: rendered policy block contradicts the resolved policy ─────────


def test_rendered_block_contradiction_yields_render_drift(tmp_path):
    drifted_template = (
        _GOOD_TEMPLATE
        + "Merge policy (SPEC-merge-policy-783): "
        "merge-policy='agent-allowed' (source: project), "
        "merge-enforcement='off' (source: project).\n"
    )
    config_path = _registry_fixture(
        tmp_path,
        capabilities="    - agents\n",
        hook_fields="    has_hooks: true\n    hook_protocol: claude-code-json\n",
        git_template=drifted_template,
    )
    findings = check_merge_policy(tmp_path, config_path)

    drift = [f for f in findings if f.check == "merge-policy.render-drift"]
    assert len(drift) == 1
    assert drift[0].severity == Severity.ERROR
    assert _report_rc(findings, tmp_path) == 1


# ── 8. missing config yields no findings ────────────────────────────────────


def test_missing_config_yields_empty_findings(tmp_path):
    assert check_merge_policy(tmp_path) == []
    assert check_merge_policy(tmp_path, tmp_path / "does-not-exist.yaml") == []
