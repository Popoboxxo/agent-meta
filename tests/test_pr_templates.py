"""PR template family (Issue #957, SPEC-PR-TEMPLATES-2026-10-11).

Covers the shared contract core (S1): capability-gated target derivation and
the PR ownership marker (AC-14, AC-18, AC-20), the three-layer resolver
(AC-03, AC-04, AC-09, AC-12), the render contract (AC-01, AC-02, AC-11) and
the generic MVP template sources (AC-02, AC-03, AC-13).

Run: python3 -m pytest tests/test_pr_templates.py -q
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import lib.issue_conventions as ic  # noqa: E402
from lib.errors import SyncError  # noqa: E402
from lib.io import yaml_safe_load  # noqa: E402
from lib.log import SyncLog  # noqa: E402


def _config(platform: str = "GitHub", *, pr_section: dict | None = None,
            issue_enabled: bool | None = None,
            pr_release: dict | None = None) -> dict:
    """Minimal config carrying only the tracker platform (and optional blocks)."""
    config: dict = {"git": {"platform": platform}}
    if pr_section is not None:
        config["pr-templates"] = pr_section
    if issue_enabled is not None:
        config["issue-conventions"] = {"enabled": issue_enabled}
    if pr_release is not None:
        config["release"] = pr_release
    return config


# ---------------------------------------------------------------------------
# S1-T1: family data map, capability gate and PR marker
# ---------------------------------------------------------------------------

def test_pr_template_targets_github_default_and_named():
    targets = ic.pr_template_targets(
        REPO_ROOT, _config("GitHub"), names=["default", "bugfix"],
        default_name="default", log=SyncLog())

    rel_paths = [p for p in (t["rel_path"] for t in targets)]
    assert rel_paths == [
        ".github/pull_request_template.md",
        ".github/PULL_REQUEST_TEMPLATE/default.md",
        ".github/PULL_REQUEST_TEMPLATE/bugfix.md",
    ]
    for target in targets:
        assert {"adapter", "rel_path", "format", "name"} <= set(target)
        assert target["adapter"] == "github"
        assert target["format"] == "markdown"


def test_pr_template_targets_gitlab_named():
    targets = ic.pr_template_targets(
        REPO_ROOT, _config("GitLab"), names=["bugfix"],
        default_name="default", log=SyncLog())

    rel_paths = [t["rel_path"] for t in targets]
    assert ".gitlab/merge_request_templates/Default.md" in rel_paths
    assert ".gitlab/merge_request_templates/bugfix.md" in rel_paths
    assert all(t["adapter"] == "gitlab" for t in targets)
    assert all(t["format"] == "markdown" for t in targets)


def test_pr_template_targets_without_capability_is_empty(tmp_path):
    """An adapter lacking the PR capability yields no targets (capability gate)."""
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "issue-adapters.yaml").write_text(
        """
adapters:
  acme:
    kind: http
    auth:
      env: ACME_TOKEN
      header: "Authorization: Bearer {token}"
    base-url: "https://tracker.example/api/v1"
    defaults:
      separator: {single: "/", multi: "-"}
      color-format: "{color}"
    pagination: {param: page, size-param: per_page, size: 50}
    ids: {op: list, key: "id"}
    api:
      list: {method: GET, path: "/labels"}
      create: {method: POST, path: "/labels"}
      update: {method: PATCH, path: "/labels/{id}"}
      delete: {method: DELETE, path: "/labels/{id}"}
    capabilities: [labels, scoped-labels]
""",
        encoding="utf-8",
    )
    log = SyncLog()
    targets = ic.pr_template_targets(
        tmp_path, _config("acme"), names=["default"],
        default_name="default", log=log)

    assert targets == []
    assert len(log.warnings) == 1
    assert "pr-templates.unknown-host" in log.warnings[0]


def test_pr_template_targets_unknown_host_warns_once():
    log = SyncLog()
    targets = ic.pr_template_targets(
        REPO_ROOT, _config("NoSuchTracker"), names=["default"],
        default_name="default", log=log)

    assert targets == []
    assert len(log.warnings) == 1
    assert "pr-templates.unknown-host" in log.warnings[0]


def test_pr_template_targets_empty_platform_warns_once():
    log = SyncLog()
    targets = ic.pr_template_targets(
        REPO_ROOT, _config(""), names=["default"],
        default_name="default", log=log)

    assert targets == []
    assert len(log.warnings) == 1
    assert "pr-templates.unknown-host" in log.warnings[0]


def test_pr_template_targets_are_independent_of_issue_conventions_enabled():
    """PR target derivation is not gated on ``issue-conventions.enabled``."""
    log = SyncLog()
    targets = ic.pr_template_targets(
        REPO_ROOT, _config("GitHub", issue_enabled=False),
        names=["default"], default_name="default", log=log)

    assert [t["rel_path"] for t in targets][0] == ".github/pull_request_template.md"
    assert log.warnings == []


def test_pr_and_issue_families_derive_from_the_same_adapter_entry():
    for platform, adapter_id in (("GitHub", "github"), ("GitLab", "gitlab")):
        config = {
            "git": {"platform": platform},
            "issue-conventions": {
                "enabled": True,
                "preset": "default",
                "repository": {"owner": "owner", "repo": "repo"},
            },
        }
        issue_targets = ic.issue_template_targets(REPO_ROOT, config)
        pr_targets = ic.pr_template_targets(
            REPO_ROOT, config, names=["default"],
            default_name="default", log=SyncLog())

        assert issue_targets, platform
        assert pr_targets, platform
        assert {t["adapter"] for t in issue_targets} == {adapter_id}
        assert {t["adapter"] for t in pr_targets} == {adapter_id}


def test_registry_declares_pr_template_capabilities():
    from lib.issue_adapters import load_issue_adapters

    adapters = load_issue_adapters(REPO_ROOT, {})
    assert "pull-request-templates" in adapters["github"].capabilities
    assert "merge-request-templates" in adapters["gitlab"].capabilities


def test_no_adapter_name_literal_in_if_condition():
    """AC-18: no host/adapter literal controls a branch in issue_conventions.py."""
    source = (REPO_ROOT / "scripts" / "lib" / "issue_conventions.py").read_text(
        encoding="utf-8")
    literal = re.compile(r"['\"](github|gitlab|gitea|codeberg)['\"]", re.IGNORECASE)
    offenders = []
    for lineno, line in enumerate(source.splitlines(), start=1):
        code = line.split("#", 1)[0]
        if re.search(r"\b(if|elif)\b", code) and literal.search(code):
            offenders.append(f"{lineno}: {line.strip()}")
    assert not offenders, "adapter literal in control flow:\n" + "\n".join(offenders)


def test_single_pr_path_map_and_no_host_config():
    """AC-20: exactly one PR path data map, no config/pr-template-hosts.yaml."""
    assert not (REPO_ROOT / "config" / "pr-template-hosts.yaml").exists()
    families = ic._PR_TEMPLATE_FAMILIES
    assert "github" in families and "gitlab" in families
    assert all(len(entry) == 5 for entries in families.values() for entry in entries)

    map_files = [
        path.name
        for path in (REPO_ROOT / "scripts" / "lib").rglob("*.py")
        if "pull_request_template" in path.read_text(encoding="utf-8")
    ]
    assert map_files == ["issue_conventions.py"]


def test_pr_template_marker_round_trip():
    assert ic.PR_TEMPLATE_MARKER_CORE == (
        "generated by agent-meta: pr-template; do not edit")
    assert ic.PR_TEMPLATE_MARKER == f"<!-- {ic.PR_TEMPLATE_MARKER_CORE} -->"
    assert ic.pr_template_marker() == ic.PR_TEMPLATE_MARKER
    assert ic.pr_template_marker("markdown") == ic.PR_TEMPLATE_MARKER
    assert ic.carries_pr_template_marker(ic.PR_TEMPLATE_MARKER + "\nbody\n")
    assert not ic.carries_pr_template_marker("# handwritten\n")
    # The issue marker and the PR marker stay distinct.
    assert not ic.carries_pr_template_marker(ic.GENERATED_MARKER)
    assert ic.carries_generated_marker(ic.GENERATED_MARKER)
    assert not ic.carries_generated_marker(ic.PR_TEMPLATE_MARKER)


# ---------------------------------------------------------------------------
# S1-T2: three-layer resolver resolve_pr_templates
# ---------------------------------------------------------------------------

def _write_template(path: Path, name: str, *, sections=("Summary",),
                    distribution: str | None = None,
                    body: str = "## Summary\n\nBody.\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "---",
        f"name: {name}",
        'version: "1.0.0"',
        f"description: Template {name}.",
        "required-sections:",
    ]
    lines += [f"  - {section}" for section in sections]
    if distribution is not None:
        lines.append(f"distribution: {distribution}")
    lines += ["---", "", body]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


@pytest.fixture
def meta_root(tmp_path):
    root = tmp_path / "meta"
    (root / "pr-templates" / "1-generic").mkdir(parents=True)
    (root / "pr-templates" / "2-platform").mkdir(parents=True)
    _write_template(root / "pr-templates" / "1-generic" / "default.md", "default")
    _write_template(root / "pr-templates" / "1-generic" / "bugfix.md", "bugfix",
                    sections=("Reproduction",))
    _write_template(root / "pr-templates" / "1-generic" / "release.hacs.md",
                    "release", sections=("Version",), distribution="hacs")
    return root


def _project(tmp_path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    return root


def _resolve(meta_root: Path, project: Path, config: dict, *,
             platforms=(), log=None):
    return ic.resolve_pr_templates(
        meta_root, project, config, platforms=list(platforms), log=log)


def test_resolve_three_generic_names(meta_root, tmp_path):
    project = _project(tmp_path)
    config = _config("GitHub", pr_section={
        "enabled": True, "default": "default",
        "templates": ["default", "bugfix", "release"],
    }, pr_release={"distribution": "hacs"})
    log = SyncLog()

    resolved = _resolve(meta_root, project, config, log=log)

    assert set(resolved) == {"default", "bugfix", "release"}
    assert resolved["default"].layer == "generic"
    assert resolved["default"].source.is_absolute()
    assert resolved["default"].required_sections == ("Summary",)
    assert resolved["bugfix"].required_sections == ("Reproduction",)
    assert resolved["release"].distribution == "hacs"
    assert resolved["release"].source.name == "release.hacs.md"
    assert log.warnings == []


def test_resolve_project_override_wins(meta_root, tmp_path):
    project = _project(tmp_path)
    override = _write_template(
        project / ".meta-config" / "pr-templates" / "default.md", "default",
        sections=("Summary", "ProjectExtra"))
    config = _config("GitHub", pr_section={
        "enabled": True, "default": "default", "templates": ["default"],
    })

    resolved = _resolve(meta_root, project, config)["default"]

    assert resolved.layer == "project"
    assert resolved.source == override.resolve()
    assert resolved.required_sections == ("Summary", "ProjectExtra")


def test_resolve_platform_layer_order(meta_root, tmp_path):
    project = _project(tmp_path)
    platform_file = _write_template(
        meta_root / "pr-templates" / "2-platform" / "hacs-default.md",
        "default", sections=("Summary", "Platform"))
    config = _config("GitHub", pr_section={
        "enabled": True, "default": "default", "templates": [],
    })

    resolved = _resolve(
        meta_root, project, config, platforms=["hacs"])["default"]
    assert resolved.layer == "platform"
    assert resolved.source == platform_file.resolve()
    assert resolved.required_sections == ("Summary", "Platform")

    # Project override still beats the platform layer.
    _write_template(
        project / ".meta-config" / "pr-templates" / "default.md", "default",
        sections=("Project",))
    resolved_override = _resolve(
        meta_root, project, config, platforms=["hacs"])["default"]
    assert resolved_override.layer == "project"


def test_resolve_two_platforms_first_wins_and_warns_once(meta_root, tmp_path):
    project = _project(tmp_path)
    first = _write_template(
        meta_root / "pr-templates" / "2-platform" / "hacs-default.md",
        "default", sections=("First",))
    _write_template(
        meta_root / "pr-templates" / "2-platform" / "claude-default.md",
        "default", sections=("Second",))
    config = _config("GitHub", pr_section={
        "enabled": True, "default": "default", "templates": [],
    })
    log = SyncLog()

    resolved = _resolve(
        meta_root, project, config, platforms=["hacs", "claude"], log=log)

    assert resolved["default"].layer == "platform"
    assert resolved["default"].source == first.resolve()
    assert len(log.warnings) == 1
    assert "default" in log.warnings[0]
    assert "hacs" in log.warnings[0] and "claude" in log.warnings[0]


@pytest.mark.parametrize("section", [
    {"enabled": True, "default": "nosuch", "templates": []},
    {"enabled": True, "default": "default", "templates": ["nosuch"]},
])
def test_resolve_unknown_name_raises_with_available_names(meta_root, tmp_path, section):
    project = _project(tmp_path)
    config = _config("GitHub", pr_section=section)

    with pytest.raises(SyncError) as excinfo:
        _resolve(meta_root, project, config)

    message = str(excinfo.value)
    for available in ("default", "bugfix", "release"):
        assert available in message


def test_resolve_release_without_distribution_skips(meta_root, tmp_path):
    project = _project(tmp_path)
    config = _config("GitHub", pr_section={
        "enabled": True, "default": "default", "templates": ["release"],
    })
    log = SyncLog()

    resolved = _resolve(meta_root, project, config, log=log)

    assert "release" not in resolved
    assert len(log.skipped) == 1
    assert log.warnings == []


def test_resolve_release_with_missing_variant_warns_with_path(meta_root, tmp_path):
    project = _project(tmp_path)
    config = _config("GitHub", pr_section={
        "enabled": True, "default": "default", "templates": ["release"],
    }, pr_release={"distribution": "npm"})
    log = SyncLog()

    resolved = _resolve(meta_root, project, config, log=log)

    assert "release" not in resolved
    assert len(log.skipped) == 1
    assert len(log.warnings) == 1
    expected_path = (
        meta_root / "pr-templates" / "1-generic" / "release.npm.md").resolve()
    assert str(expected_path) in log.warnings[0]


def test_resolve_missing_required_sections_raises(meta_root, tmp_path):
    project = _project(tmp_path)
    path = meta_root / "pr-templates" / "1-generic" / "broken.md"
    path.write_text(
        "---\nname: broken\nversion: \"1.0.0\"\ndescription: Broken.\n---\n\nBody.\n",
        encoding="utf-8")
    config = _config("GitHub", pr_section={
        "enabled": True, "default": "broken", "templates": [],
    })

    with pytest.raises(SyncError):
        _resolve(meta_root, project, config)


# ---------------------------------------------------------------------------
# S1-T3: render contract render_pr_template
# ---------------------------------------------------------------------------

_RENDER_BODY = (
    "<!-- fill: write the PR body in the language configured in {{DOCS_LANGUAGE}} -->\n"
    "\n"
    "# {{PROJECT_NAME}} ({{PR_TEMPLATE_NAME}})\n"
    "\n"
    "Branch: {{GIT_MAIN_BRANCH}}\n"
    "Platform: {{platform.x.key}}\n"
    "\n"
    "{{#if DOD_REQ_TRACEABILITY}}\n"
    "Tracing requirements.\n"
    "{{/if}}\n"
    "\n"
    "{{#if DOD_TESTS_REQUIRED}}\n"
    "Tests required.\n"
    "{{/if}}\n"
)


def _render_fixture(tmp_path, body: str = _RENDER_BODY, *, name: str = "default"):
    path = _write_template(tmp_path / f"{name}.md", name, body=body)
    return ic.ResolvedPrTemplate(
        name=name, layer="generic", source=path,
        required_sections=("Summary",))


def _render_variables() -> dict:
    return {
        "PROJECT_NAME": "Demo",
        "GIT_MAIN_BRANCH": "main",
        "DOCS_LANGUAGE": "English",
        "platform.x.key": "X1",
        "DOD_REQ_TRACEABILITY": "true",
        "DOD_TESTS_REQUIRED": "false",
    }


def test_render_pr_template_contract(tmp_path):
    resolved = _render_fixture(tmp_path)
    variables = _render_variables()
    log = SyncLog()

    out = ic.render_pr_template(resolved, variables, log)
    lines = out.splitlines()

    # 1. no frontmatter leak
    assert "required-sections:" not in out
    assert "description: Template default." not in out
    assert not out.startswith("---")
    # 2. marker first, 3. fill-hint second
    assert lines[0] == ic.PR_TEMPLATE_MARKER
    assert lines[1] == (
        "<!-- fill: write the PR body in the language configured in English -->")
    # 4./5. substitutions incl. PR_TEMPLATE_NAME and platform var
    assert "# Demo (default)" in out
    assert "Branch: main" in out
    assert "Platform: X1" in out
    # conditionals: true kept, false removed
    assert "Tracing requirements." in out
    assert "Tests required." not in out
    assert "{{#if" not in out
    # 6. exactly one trailing newline
    assert out.endswith("\n") and not out.endswith("\n\n")
    # caller variable map is not mutated
    assert "PR_TEMPLATE_NAME" not in variables
    # determinism / idempotence
    assert ic.render_pr_template(resolved, _render_variables(), SyncLog()) == out
    assert log.warnings == []


def test_render_pr_template_conditional_toggle(tmp_path):
    resolved = _render_fixture(tmp_path)
    variables = _render_variables()
    variables["DOD_REQ_TRACEABILITY"] = "false"
    variables["DOD_TESTS_REQUIRED"] = "true"

    out = ic.render_pr_template(resolved, variables, SyncLog())

    assert "Tracing requirements." not in out
    assert "Tests required." in out


def test_render_unknown_placeholder_grace_warns_on_active_branch(tmp_path):
    resolved = _render_fixture(tmp_path, body="## Summary\n\n{{NOPE}}\n")
    log = SyncLog()

    out = ic.render_pr_template(resolved, _render_variables(), log)

    assert "{{NOPE}}" in out
    assert len(log.warnings) == 1
    warning = log.warnings[0]
    assert "NOPE" in warning
    assert "2.1.0" in warning
    assert "SyncError" in warning


def test_render_unknown_placeholder_in_inactive_branch_is_silent(tmp_path):
    resolved = _render_fixture(
        tmp_path,
        body=("## Summary\n\n"
              "{{#if DOD_REQ_TRACEABILITY}}\n{{NOPE}}\n{{/if}}\n"),
    )
    variables = _render_variables()
    variables["DOD_REQ_TRACEABILITY"] = "false"
    log = SyncLog()

    out = ic.render_pr_template(resolved, variables, log)

    assert "{{NOPE}}" not in out
    assert log.warnings == []


def test_render_unknown_placeholder_strict_raises_immediately(tmp_path):
    resolved = _render_fixture(tmp_path, body="## Summary\n\n{{NOPE}}\n")

    with pytest.raises(SyncError):
        ic.render_pr_template(
            resolved, _render_variables(), SyncLog(), strict=True)


# ---------------------------------------------------------------------------
# S1-T4: MVP template sources default, bugfix, release.hacs
# ---------------------------------------------------------------------------

PR_TEMPLATE_DIR = REPO_ROOT / "pr-templates" / "1-generic"
_GERMAN_WORD = re.compile(
    r"\b(und|der|die|das|nicht|mit|fuer|für|wird|bitte|ist|ein|eine)\b")


@pytest.mark.parametrize("filename, expected_name", [
    ("default.md", "default"),
    ("bugfix.md", "bugfix"),
    ("release.hacs.md", "release"),
])
def test_generic_template_source_contract(filename, expected_name):
    from lib.frontmatter import split_frontmatter

    path = PR_TEMPLATE_DIR / filename
    assert path.is_file(), f"missing template source {path}"

    text = path.read_text(encoding="utf-8")
    frontmatter = ic._load_pr_template_frontmatter(path)
    _fm, body = split_frontmatter(text)

    assert frontmatter["name"] == expected_name
    assert str(frontmatter["version"]) == "1.0.0"
    assert str(frontmatter["description"]).strip()
    sections = frontmatter["required-sections"]
    assert isinstance(sections, list) and sections

    headings = [
        line[3:].strip() for line in body.splitlines()
        if line.startswith("## ")
    ]
    for section in sections:
        assert section in headings, f"{filename}: missing heading ## {section}"

    assert body.isascii(), f"{filename}: body must be ASCII English"
    assert not _GERMAN_WORD.search(body.lower()), f"{filename}: German words"
    assert "<!-- fill: write the PR body in the language configured in {{DOCS_LANGUAGE}} -->" in body


def test_default_template_content_contract():
    text = (PR_TEMPLATE_DIR / "default.md").read_text(encoding="utf-8")
    frontmatter = ic._load_pr_template_frontmatter(PR_TEMPLATE_DIR / "default.md")
    headings = [
        line[3:].strip() for line in text.splitlines()
        if line.startswith("## ")
    ]
    for section in ("Summary", "Motivation", "Changes", "Test Plan"):
        assert section in headings
        assert section in frontmatter["required-sections"]
    assert "{{#if DOD_REQ_TRACEABILITY}}" in text
    assert "{{#if DOD_TESTS_REQUIRED}}" in text
    assert "{{DOD_CHECKLIST_BLOCK}}" in text
    assert "Closes #" in text


def test_bugfix_template_content_contract():
    text = (PR_TEMPLATE_DIR / "bugfix.md").read_text(encoding="utf-8")
    frontmatter = ic._load_pr_template_frontmatter(PR_TEMPLATE_DIR / "bugfix.md")
    headings = [
        line[3:].strip() for line in text.splitlines()
        if line.startswith("## ")
    ]
    for section in ("Reproduction", "Root Cause", "Fix", "Regression Test",
                    "Rollback"):
        assert section in headings
        assert section in frontmatter["required-sections"]
    assert "{{#if DOD_" in text
    assert "{{DOD_CHECKLIST_BLOCK}}" in text


def test_release_template_content_contract():
    text = (PR_TEMPLATE_DIR / "release.hacs.md").read_text(encoding="utf-8")
    frontmatter = ic._load_pr_template_frontmatter(
        PR_TEMPLATE_DIR / "release.hacs.md")
    headings = [
        line[3:].strip() for line in text.splitlines()
        if line.startswith("## ")
    ]
    for section in ("Version", "Distribution", "Breaking Changes",
                    "Migration", "Release Gates"):
        assert section in headings
        assert section in frontmatter["required-sections"]
    assert frontmatter.get("distribution") == "hacs"
    assert "{{#if DOD_" in text
    assert "{{DOD_CHECKLIST_BLOCK}}" in text


@pytest.mark.parametrize("filename, name", [
    ("default.md", "default"),
    ("bugfix.md", "bugfix"),
    ("release.hacs.md", "release"),
])
def test_generic_templates_render_cleanly(filename, name):
    path = PR_TEMPLATE_DIR / filename
    frontmatter = ic._load_pr_template_frontmatter(path)
    resolved = ic.ResolvedPrTemplate(
        name=name, layer="generic", source=path,
        required_sections=tuple(frontmatter["required-sections"]))
    variables = {
        "PROJECT_NAME": "Demo",
        "GIT_MAIN_BRANCH": "main",
        "DOCS_LANGUAGE": "English",
        "DOD_REQ_TRACEABILITY": "true",
        "DOD_TESTS_REQUIRED": "true",
        "DOD_CHECKLIST_BLOCK": "- [ ] Tests pass",
    }
    log = SyncLog()

    out = ic.render_pr_template(resolved, variables, log)
    lines = out.splitlines()

    assert log.warnings == []
    assert lines[0] == ic.PR_TEMPLATE_MARKER
    assert lines[1].startswith("<!-- fill: write the PR body in the language configured in ")
    assert "{{" not in out
    assert out.endswith("\n") and not out.endswith("\n\n")


# ---------------------------------------------------------------------------
# S2-T1: PR template variables (IC-04): PR_TEMPLATE_NAME, PR_VARS.*,
# DOD_CHECKLIST_BLOCK + placeholder registration
# ---------------------------------------------------------------------------

from lib.config import build_variables  # noqa: E402
from lib.consistency import placeholders as ph  # noqa: E402
from lib.dod import resolve_dod  # noqa: E402


def _build_config(*, pr_section: dict | None = None,
                  dod_preset: str | None = None,
                  dod: dict | None = None) -> dict:
    config = {
        "project": {"name": "Demo", "prefix": "dm", "short": "Demo"},
        "ai-providers": ["Claude"],
        "roles": ["developer"],
    }
    if pr_section is not None:
        config["pr-templates"] = pr_section
    if dod_preset is not None:
        config["dod-preset"] = dod_preset
    if dod is not None:
        config["dod"] = dod
    return config


def test_build_variables_sets_pr_template_name_and_pr_vars():
    config = _build_config(pr_section={
        "enabled": True,
        "variables": {"ticket_prefix": "PROJ", "retries": 3},
    })

    variables, _ = build_variables(config, REPO_ROOT)

    assert variables["PR_TEMPLATE_NAME"] == ""
    assert variables["PR_VARS.ticket_prefix"] == "PROJ"
    assert variables["PR_VARS.retries"] == "3"


def test_build_variables_sets_empty_pr_template_name_without_block():
    variables, _ = build_variables(_build_config(), REPO_ROOT)

    assert variables["PR_TEMPLATE_NAME"] == ""


def test_dod_checklist_block_matches_resolved_dod_in_preset_order():
    config = _build_config()
    variables, _ = build_variables(config, REPO_ROOT)
    resolved = resolve_dod(config, REPO_ROOT)

    expected_lines = [
        f"- [ ] {key.replace('-', ' ').title()}"
        for key, value in resolved.items()
        if isinstance(value, bool) and value
    ]
    assert variables["DOD_CHECKLIST_BLOCK"] == "\n".join(expected_lines)
    block = variables["DOD_CHECKLIST_BLOCK"]
    assert "- [ ] Req Traceability" in block
    assert "- [ ] Security Audit" not in block


def test_dod_checklist_block_follows_dod_override():
    config = _build_config(dod={"req-traceability": False,
                                "security-audit": True})
    variables, _ = build_variables(config, REPO_ROOT)
    resolved = resolve_dod(config, REPO_ROOT)

    expected_lines = [
        f"- [ ] {key.replace('-', ' ').title()}"
        for key, value in resolved.items()
        if isinstance(value, bool) and value
    ]
    assert variables["DOD_CHECKLIST_BLOCK"] == "\n".join(expected_lines)
    block = variables["DOD_CHECKLIST_BLOCK"]
    assert "- [ ] Req Traceability" not in block
    assert "- [ ] Security Audit" in block


def test_dod_checklist_block_rapid_prototyping_is_shorter_than_full():
    full_vars, _ = build_variables(_build_config(dod_preset="full"), REPO_ROOT)
    rapid_vars, _ = build_variables(
        _build_config(dod_preset="rapid-prototyping"), REPO_ROOT)

    full_lines = full_vars["DOD_CHECKLIST_BLOCK"].splitlines()
    rapid_lines = rapid_vars["DOD_CHECKLIST_BLOCK"].splitlines()
    assert full_lines
    assert len(rapid_lines) < len(full_lines)
    assert rapid_lines != full_lines


def test_pr_template_variables_are_registered_for_placeholder_validation(tmp_path):
    content = (
        "{{PR_TEMPLATE_NAME}}\n"
        "{{DOD_CHECKLIST_BLOCK}}\n"
        "{{PR_VARS.ticket_prefix}}\n"
        "{{NOPE}}\n"
    )
    findings = ph.check_placeholders(
        tmp_path / "pr-template.md", content, REPO_ROOT)
    unknown = [f for f in findings if f.check == "placeholders.unknown"]

    assert [f.message for f in unknown if "NOPE" in f.message]
    assert not [f for f in unknown if "PR_TEMPLATE_NAME" in f.message]
    assert not [f for f in unknown if "DOD_CHECKLIST_BLOCK" in f.message]
    assert not [f for f in unknown if "PR_VARS.ticket_prefix" in f.message]
    assert "PR_TEMPLATE_NAME" in ph._BUILTIN_VARS
    assert "DOD_CHECKLIST_BLOCK" in ph._BUILTIN_VARS
    assert any(p.match("PR_VARS.ticket_prefix")
               for p in ph._DYNAMIC_PREFIXES)


def test_pr_template_variables_pass_builder_known_set_check():
    findings = ph.check_builder_known_set(REPO_ROOT)
    new_var_findings = [
        f for f in findings
        if "PR_TEMPLATE_NAME" in f.message
        or "DOD_CHECKLIST_BLOCK" in f.message
    ]
    assert new_var_findings == []


# ---------------------------------------------------------------------------
# S2-T2: placeholder grace/fail-fast contract for PR templates (IC-04, §3.2)
# ---------------------------------------------------------------------------

import lib.variables as variables_mod  # noqa: E402
from lib.variables import (  # noqa: E402
    _UNRESOLVED_PLACEHOLDER_GRACE_UNTIL,
    _version_tuple,
    unknown_placeholder_error_text,
    unresolved_placeholder_grace_active,
    unresolved_placeholder_notice,
)


def _flip_grace_window(monkeypatch) -> None:
    """Move the grace deadline to an already-reached version (VERSION:1)."""
    reached = _version_tuple((REPO_ROOT / "VERSION").read_text(encoding="utf-8"))
    monkeypatch.setattr(
        variables_mod, "_UNRESOLVED_PLACEHOLDER_GRACE_UNTIL", reached)
    assert unresolved_placeholder_grace_active(REPO_ROOT) is False


def test_pr_template_grace_phase_warns_once_and_keeps_token(tmp_path):
    resolved = _render_fixture(tmp_path, body="## Summary\n\n{{NOPE}}\n")
    assert unresolved_placeholder_grace_active(REPO_ROOT) is True
    log = SyncLog()

    out = ic.render_pr_template(resolved, _render_variables(), log)

    assert "{{NOPE}}" in out
    assert len(log.warnings) == 1
    notice = log.warnings[0]
    assert "2.1.0" in notice
    assert "SyncError" in notice
    assert notice.endswith(unresolved_placeholder_notice(
        "NOPE", "pr-templates/default"))


def test_pr_template_flip_phase_raises_sync_error(monkeypatch, tmp_path):
    _flip_grace_window(monkeypatch)
    resolved = _render_fixture(tmp_path, body="## Summary\n\n{{NOPE}}\n")

    with pytest.raises(SyncError) as excinfo:
        ic.render_pr_template(resolved, _render_variables(), SyncLog())

    assert str(excinfo.value) == unknown_placeholder_error_text(
        "NOPE", "pr-templates/default")


def test_pr_template_inactive_branch_is_silent_even_after_grace(
        monkeypatch, tmp_path):
    _flip_grace_window(monkeypatch)
    resolved = _render_fixture(
        tmp_path,
        body=("## Summary\n\n"
              "{{#if DOD_REQ_TRACEABILITY}}\n{{NOPE}}\n{{/if}}\n"
              "{{#unless DOD_TESTS_REQUIRED}}\n{{PR_VARS.missing}}\n{{/unless}}\n"))
    variables = _render_variables()
    variables["DOD_REQ_TRACEABILITY"] = "false"
    variables["DOD_TESTS_REQUIRED"] = "true"
    log = SyncLog()

    out = ic.render_pr_template(resolved, variables, log)

    assert "{{NOPE}}" not in out
    assert "{{PR_VARS.missing}}" not in out
    assert log.warnings == []


def test_pr_template_strict_raises_before_grace(tmp_path):
    resolved = _render_fixture(tmp_path, body="## Summary\n\n{{NOPE}}\n")

    with pytest.raises(SyncError) as excinfo:
        ic.render_pr_template(
            resolved, _render_variables(), SyncLog(), strict=True)

    assert str(excinfo.value) == unknown_placeholder_error_text(
        "NOPE", "pr-templates/default")


def test_pr_vars_key_resolves_through_render(tmp_path):
    resolved = _render_fixture(
        tmp_path, body="## Summary\n\nPrefix: {{PR_VARS.ticket_prefix}}\n")
    variables = _render_variables()
    variables["PR_VARS.ticket_prefix"] = "PROJ"
    log = SyncLog()

    out = ic.render_pr_template(resolved, variables, log)

    assert "Prefix: PROJ" in out
    assert "{{PR_VARS" not in out
    assert log.warnings == []


def test_missing_pr_vars_key_follows_ordinary_placeholder_path(tmp_path):
    """No special case: a missing PR_VARS key warns exactly like {{NOPE}}."""
    missing_key = "PR_VARS.missing_key"
    pr_resolved = _render_fixture(
        tmp_path, name="default",
        body=f"## Summary\n\n{{{{{missing_key}}}}}\n")
    ordinary_resolved = _render_fixture(
        tmp_path, name="ordinary", body="## Summary\n\n{{NOPE}}\n")
    pr_log = SyncLog()
    ordinary_log = SyncLog()

    pr_out = ic.render_pr_template(pr_resolved, _render_variables(), pr_log)
    ordinary_out = ic.render_pr_template(
        ordinary_resolved, _render_variables(), ordinary_log)

    assert f"{{{{{missing_key}}}}}" in pr_out
    assert "{{NOPE}}" in ordinary_out
    assert len(pr_log.warnings) == 1
    assert len(ordinary_log.warnings) == 1
    assert pr_log.warnings[0] == ordinary_log.warnings[0].replace(
        "NOPE", missing_key).replace(
            "pr-templates/ordinary", "pr-templates/default")
    assert pr_log.warnings[0].endswith(unresolved_placeholder_notice(
        missing_key, "pr-templates/default"))


# ---------------------------------------------------------------------------
# S3-T1: writer sync_pr_templates -- mode/force matrix, divergence, cleanup
# ---------------------------------------------------------------------------

import json  # noqa: E402
from lib.io import content_hash  # noqa: E402

GITHUB_DEFAULT_REL = ".github/pull_request_template.md"
GITHUB_NAMED_DIR = ".github/PULL_REQUEST_TEMPLATE"


def _pr_config(mode: str, *, force: bool = False, default: str = "default",
               templates=(), platform: str = "GitHub") -> dict:
    return {
        "git": {"platform": platform},
        "pr-templates": {
            "enabled": True,
            "mode": mode,
            "force": force,
            "default": default,
            "templates": list(templates),
        },
    }


def _sync_pr(meta_root, project, config, *, dry_run=False, log=None):
    log = log or SyncLog()
    written = ic.sync_pr_templates(
        meta_root, project, config, {}, log, dry_run=dry_run)
    return written, log


def test_sync_off_writes_nothing_and_logs_skip(meta_root, tmp_path):
    """Matrix row ``off``: log.skip, no write, no index."""
    project = _project(tmp_path)

    written, log = _sync_pr(meta_root, project, _pr_config("off"))

    assert written == []
    assert not (project / ".github").exists()
    assert not (project / ".meta-config" / "pr-template-index.json").exists()
    assert any("pr-templates" in entry for entry in log.skipped)


def test_sync_scaffold_writes_missing_files_only(meta_root, tmp_path):
    project = _project(tmp_path)

    written, log = _sync_pr(
        meta_root, project, _pr_config("scaffold", templates=("bugfix",)))

    assert written == [
        GITHUB_DEFAULT_REL,
        f"{GITHUB_NAMED_DIR}/bugfix.md",
    ]
    for rel_path in written:
        text = (project / rel_path).read_text(encoding="utf-8")
        assert text.startswith(ic.PR_TEMPLATE_MARKER)
    assert log.warnings == []


def test_sync_scaffold_leaves_existing_files_byte_identical(meta_root, tmp_path):
    """Matrix row ``scaffold``: existing marked and unmarked stay untouched,
    byte-identical, no warning, no backup."""
    project = _project(tmp_path)
    marked = project / GITHUB_DEFAULT_REL
    marked.parent.mkdir(parents=True)
    marked_text = ic.PR_TEMPLATE_MARKER + "\n\n## Summary\n\nold\n"
    marked.write_text(marked_text, encoding="utf-8")
    unmarked = project / GITHUB_NAMED_DIR / "default.md"
    unmarked.parent.mkdir(parents=True)
    unmarked.write_text("# handwritten\n", encoding="utf-8")

    written, log = _sync_pr(
        meta_root, project, _pr_config("scaffold", templates=("default",)))

    assert marked.read_text(encoding="utf-8") == marked_text
    assert unmarked.read_text(encoding="utf-8") == "# handwritten\n"
    assert not list(marked.parent.glob("*.sync-backup-*"))
    assert not list(unmarked.parent.glob("*.sync-backup-*"))
    assert written == []
    assert log.warnings == []


def test_sync_mode_matrix_is_the_same_mechanic_as_write_issue_templates(
        meta_root, tmp_path):
    """AC-05: the ``off|scaffold|manage|force`` matrix of the PR family is the
    SAME mechanic as ``write_issue_templates`` -- not a second one.

    Row ``manage`` + marker is overwritten; row ``manage`` without marker is
    left untouched with exactly one ``pr-templates.foreign-file`` warning; row
    ``manage`` + ``force`` overwrites even an unmarked file.
    """
    project = _project(tmp_path)
    config = _pr_config("manage")
    first, log1 = _sync_pr(meta_root, project, config)
    assert GITHUB_DEFAULT_REL in first
    old = (project / GITHUB_DEFAULT_REL).read_text(encoding="utf-8")
    assert ic.carries_pr_template_marker(old)
    assert log1.warnings == []

    _write_template(meta_root / "pr-templates" / "1-generic" / "default.md",
                    "default", body="## Summary\n\nNew body.\n")
    second, log2 = _sync_pr(meta_root, project, config)
    assert GITHUB_DEFAULT_REL in second
    new = (project / GITHUB_DEFAULT_REL).read_text(encoding="utf-8")
    assert new != old
    assert "New body." in new
    assert ic.carries_pr_template_marker(new)
    assert log2.warnings == []

    (tmp_path / "foreign").mkdir()
    foreign_project = _project(tmp_path / "foreign")
    unmarked = foreign_project / GITHUB_DEFAULT_REL
    unmarked.parent.mkdir(parents=True)
    unmarked.write_text("# handwritten\n", encoding="utf-8")
    written, log3 = _sync_pr(meta_root, foreign_project, config)
    assert GITHUB_DEFAULT_REL not in written
    assert unmarked.read_text(encoding="utf-8") == "# handwritten\n"
    foreign = [w for w in log3.warnings if "pr-templates.foreign-file" in w]
    assert len(foreign) == 1

    forced, log4 = _sync_pr(
        meta_root, foreign_project, _pr_config("manage", force=True))
    assert GITHUB_DEFAULT_REL in forced
    assert ic.carries_pr_template_marker(
        unmarked.read_text(encoding="utf-8"))
    assert log4.warnings == []


def test_sync_diverged_warns_backs_up_and_force_updates_index(
        meta_root, tmp_path):
    project = _project(tmp_path)
    config = _pr_config("manage")
    _sync_pr(meta_root, project, config)
    target = project / GITHUB_DEFAULT_REL
    index_path = project / ".meta-config" / "pr-template-index.json"
    initial_index = json.loads(index_path.read_text(encoding="utf-8"))
    original = target.read_text(encoding="utf-8")
    edited = original + "\nlocal edit\n"
    target.write_text(edited, encoding="utf-8")

    written, log = _sync_pr(meta_root, project, config)

    assert GITHUB_DEFAULT_REL not in written
    assert target.read_text(encoding="utf-8") == edited
    assert any("pr-templates.diverged" in w for w in log.warnings)
    backups = list(target.parent.glob("pull_request_template.md.sync-backup-*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == edited
    assert json.loads(index_path.read_text(encoding="utf-8")) == initial_index

    _write_template(meta_root / "pr-templates" / "1-generic" / "default.md",
                    "default", body="## Summary\n\nForce body.\n")
    forced, _ = _sync_pr(
        meta_root, project, _pr_config("manage", force=True))
    assert GITHUB_DEFAULT_REL in forced
    content = target.read_text(encoding="utf-8")
    assert "Force body." in content
    updated = json.loads(index_path.read_text(encoding="utf-8"))["entries"]
    assert updated[GITHUB_DEFAULT_REL]["hash"] == content_hash(content)
    assert updated[GITHUB_DEFAULT_REL]["hash"] != (
        initial_index["entries"][GITHUB_DEFAULT_REL]["hash"])


def test_sync_stale_cleanup_removes_unchanged_named_file_in_manage_only(
        meta_root, tmp_path):
    project = _project(tmp_path)
    _sync_pr(meta_root, project, _pr_config(
        "manage", templates=("default", "bugfix")))
    stale = project / GITHUB_NAMED_DIR / "bugfix.md"
    assert stale.is_file()

    _sync_pr(meta_root, project, _pr_config("manage", templates=("default",)))
    assert not stale.exists()
    entries = json.loads(
        (project / ".meta-config" / "pr-template-index.json").read_text(
            encoding="utf-8"))["entries"]
    assert f"{GITHUB_NAMED_DIR}/bugfix.md" not in entries

    # scaffold never deletes a stale named file
    (tmp_path / "scaffold").mkdir()
    other = _project(tmp_path / "scaffold")
    _sync_pr(meta_root, other, _pr_config(
        "manage", templates=("default", "bugfix")))
    stale_other = other / GITHUB_NAMED_DIR / "bugfix.md"
    _sync_pr(meta_root, other, _pr_config(
        "scaffold", templates=("default",)))
    assert stale_other.is_file()


def test_sync_stale_cleanup_keeps_and_warns_about_locally_modified_file(
        meta_root, tmp_path):
    project = _project(tmp_path)
    _sync_pr(meta_root, project, _pr_config(
        "manage", templates=("default", "bugfix")))
    stale = project / GITHUB_NAMED_DIR / "bugfix.md"
    stale.write_text(
        stale.read_text(encoding="utf-8") + "\nlocal change\n",
        encoding="utf-8")

    written, log = _sync_pr(
        meta_root, project, _pr_config("manage", templates=("default",)))

    assert stale.is_file()
    assert any("bugfix.md" in w and "stale" in w for w in log.warnings)


def test_sync_fail_soft_on_write_error_writes_remaining_targets(
        meta_root, tmp_path):
    project = _project(tmp_path)
    config = _pr_config("manage", templates=("default", "bugfix"))
    blocked = project / GITHUB_NAMED_DIR
    blocked.mkdir(parents=True)
    blocked.chmod(0o555)
    try:
        written, log = _sync_pr(meta_root, project, config)
    finally:
        blocked.chmod(0o755)

    assert GITHUB_DEFAULT_REL in written
    assert f"{GITHUB_NAMED_DIR}/bugfix.md" not in written
    assert any("cannot write" in w for w in log.warnings)


# ---------------------------------------------------------------------------
# S3-T2: sidecar index and drift boundary (IC-12, AC-21)
# ---------------------------------------------------------------------------

def test_manage_run_writes_sidecar_index_with_all_fields(meta_root, tmp_path):
    project = _project(tmp_path)

    written, _ = _sync_pr(
        meta_root, project, _pr_config("manage", templates=("bugfix",)))

    index_path = project / ".meta-config" / "pr-template-index.json"
    assert index_path.is_file()
    data = json.loads(index_path.read_text(encoding="utf-8"))
    assert data["version"] == 1
    entries = data["entries"]
    assert set(entries) == set(written) == {
        GITHUB_DEFAULT_REL,
        f"{GITHUB_NAMED_DIR}/bugfix.md",
    }
    for rel_path, entry in entries.items():
        assert {"hash", "name", "layer", "source"} <= set(entry)
        content = (project / rel_path).read_text(encoding="utf-8")
        assert entry["hash"] == content_hash(content)
        assert entry["layer"] == "generic"
        assert entry["source"]
    assert entries[GITHUB_DEFAULT_REL]["name"] == "default"
    assert entries[f"{GITHUB_NAMED_DIR}/bugfix.md"]["name"] == "bugfix"


def test_index_api_round_trip_is_deterministic_and_dry_run_safe(
        meta_root, tmp_path):
    project = _project(tmp_path)
    entries = {
        "z.md": {"hash": "h2", "name": "z", "layer": "generic", "source": "s2"},
        "a.md": {"hash": "h1", "name": "a", "layer": "project", "source": "s1"},
    }

    ic.write_pr_template_index(project, entries, dry_run=False)

    index_path = project / ic.PR_TEMPLATE_INDEX_REL
    assert ic.PR_TEMPLATE_INDEX_REL == ".meta-config/pr-template-index.json"
    assert ic.load_pr_template_index(project) == entries
    raw = json.loads(index_path.read_text(encoding="utf-8"))
    assert raw["version"] == 1
    assert list(raw["entries"]) == ["a.md", "z.md"]
    first_text = index_path.read_text(encoding="utf-8")
    ic.write_pr_template_index(project, entries, dry_run=False)
    assert index_path.read_text(encoding="utf-8") == first_text

    (tmp_path / "other").mkdir()
    other = _project(tmp_path / "other")
    ic.write_pr_template_index(other, entries, dry_run=True)
    assert not (other / ic.PR_TEMPLATE_INDEX_REL).exists()


def test_load_pr_template_index_broken_json_warns_and_returns_empty(tmp_path):
    project = _project(tmp_path)
    index_path = project / ic.PR_TEMPLATE_INDEX_REL
    index_path.parent.mkdir(parents=True)
    index_path.write_text("{broken json", encoding="utf-8")
    log = SyncLog()

    assert ic.load_pr_template_index(project, log=log) == {}
    assert len(log.warnings) == 1
    assert "pr-template-index.json" in log.warnings[0]


def test_dry_run_and_check_mode_create_no_sidecar(meta_root, tmp_path):
    project = _project(tmp_path)

    written, _ = _sync_pr(
        meta_root, project, _pr_config("manage"), dry_run=True)

    assert written == []
    assert not (project / ".github").exists()
    assert not (project / ic.PR_TEMPLATE_INDEX_REL).exists()


def test_second_manage_run_leaves_sidecar_byte_and_mtime_identical(
        meta_root, tmp_path):
    project = _project(tmp_path)
    config = _pr_config("manage")
    _sync_pr(meta_root, project, config)
    index_path = project / ic.PR_TEMPLATE_INDEX_REL
    before_bytes = index_path.read_bytes()
    before_mtime = index_path.stat().st_mtime_ns

    written, log = _sync_pr(meta_root, project, config)

    assert written == []
    assert index_path.read_bytes() == before_bytes
    assert index_path.stat().st_mtime_ns == before_mtime
    assert log.unchanged


def test_pr_templates_are_not_registered_in_generated_file_hashes_or_drift(
        meta_root, tmp_path):
    from lib.generated_file_drift import (
        capture_generated_file_hashes,
        issue_template_rel_paths,
    )

    project = _project(tmp_path)
    config = _pr_config("manage", templates=("bugfix",))
    written, _ = _sync_pr(meta_root, project, config)
    assert written

    from lib.providers import load_providers_config

    provider_config = load_providers_config(REPO_ROOT, config)
    hashes = capture_generated_file_hashes(
        REPO_ROOT, project, config, provider_config, False)
    assert not [path for path in hashes if "pull_request_template" in path.lower()]
    hashes_file = project / ".meta-config" / "generated-file-hashes.json"
    if hashes_file.is_file():
        stored = json.loads(hashes_file.read_text(encoding="utf-8"))["hashes"]
        assert not [
            path for path in stored if "pull_request_template" in path.lower()
        ]

    issue_config = {
        "git": {"platform": "GitHub"},
        "issue-conventions": {
            "enabled": True,
            "preset": "default",
            "repository": {"owner": "owner", "repo": "repo"},
        },
    }
    rel_paths = issue_template_rel_paths(REPO_ROOT, issue_config)
    assert rel_paths
    assert not any(
        "pull_request_template" in path.lower()
        or "PULL_REQUEST_TEMPLATE" in path
        for path in rel_paths
    )


def test_target_without_index_entry_counts_as_foreign_until_force(
        meta_root, tmp_path):
    project = _project(tmp_path)
    target = project / GITHUB_DEFAULT_REL
    target.parent.mkdir(parents=True)
    generated_looking = (
        ic.PR_TEMPLATE_MARKER + "\n\n## Summary\n\nBody.\n\nlocal edit\n")
    target.write_text(generated_looking, encoding="utf-8")

    written, log = _sync_pr(meta_root, project, _pr_config("manage"))

    assert GITHUB_DEFAULT_REL not in written
    assert target.read_text(encoding="utf-8") == generated_looking
    assert any("pr-templates.foreign-file" in w for w in log.warnings)

    forced, _ = _sync_pr(
        meta_root, project, _pr_config("manage", force=True))
    assert GITHUB_DEFAULT_REL in forced
    assert GITHUB_DEFAULT_REL in ic.load_pr_template_index(project)


# ---------------------------------------------------------------------------
# S3-T3: stage 12a3 wiring and byte identity (IC-02, §5, AC-01, AC-14)
# ---------------------------------------------------------------------------

import inspect  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402

from lib import cli_commands  # noqa: E402

_P10_FIXTURE = REPO_ROOT / "tests" / "fixtures" / "active-set" / "p10"


def _p10_project(tmp_path, name: str) -> Path:
    project = tmp_path / name
    shutil.copytree(_P10_FIXTURE, project)
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    return project


def _append_project_yaml(project: Path, snippet: str) -> None:
    path = project / ".meta-config" / "project.yaml"
    path.write_text(
        path.read_text(encoding="utf-8") + "\n" + snippet, encoding="utf-8")


def _run_sync_cli(project: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "sync.py"), "--config",
         str(project / ".meta-config" / "project.yaml"), *extra],
        cwd=project, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=300)


def _action_count(stdout: str) -> int:
    match = re.search(r"(\d+) action\(s\)", stdout)
    assert match, stdout[-1000:]
    return int(match.group(1))


def test_disabled_off_or_absent_block_keeps_action_count_identical(tmp_path):
    """AC-01: default off = no file, no index, no warning, same action count."""
    variants = {
        "base": "",
        "disabled": "pr-templates:\n  enabled: false\n",
        "off": 'pr-templates:\n  enabled: true\n  mode: "off"\n',
    }
    counts = {}
    for name, snippet in variants.items():
        project = _p10_project(tmp_path, name)
        if snippet:
            _append_project_yaml(project, snippet)
        result = _run_sync_cli(project, "--init")
        assert result.returncode == 0, (
            result.stdout[-1500:] + result.stderr[-1500:])
        counts[name] = _action_count(result.stdout)
        assert not (project / GITHUB_DEFAULT_REL).exists()
        assert not (project / GITHUB_NAMED_DIR).exists()
        assert not (project / ic.PR_TEMPLATE_INDEX_REL).exists()
        assert "pr-templates." not in result.stderr

    # AC-01: every true-off variant (absent block, enabled: false, mode: off
    # with enabled: true) is byte-identical -- no index, no .github/ file, no
    # rule in context and therefore the same action count.
    assert counts["base"] == counts["disabled"] == counts["off"]


def test_stage_12a3_runs_after_12a2_and_writes_index_in_same_run(tmp_path):
    project = _p10_project(tmp_path, "both")
    _append_project_yaml(project, (
        "issue-conventions:\n"
        "  templates:\n"
        '    mode: "scaffold"\n'
        "pr-templates:\n"
        "  enabled: true\n"
        '  mode: "scaffold"\n'
        "  default: default\n"
    ))

    result = _run_sync_cli(project, "--init")

    assert result.returncode == 0, result.stdout[-1500:] + result.stderr[-1500:]
    issue_files = list((project / ".github" / "ISSUE_TEMPLATE").glob("*.yml"))
    assert issue_files
    assert (project / GITHUB_DEFAULT_REL).is_file()
    assert (project / ic.PR_TEMPLATE_INDEX_REL).is_file()

    log_text = (project / "sync.log").read_text(encoding="utf-8")
    issue_pos = log_text.index(".github/ISSUE_TEMPLATE/")
    pr_pos = log_text.index(GITHUB_DEFAULT_REL)
    assert issue_pos < pr_pos

    source = inspect.getsource(cli_commands._handle_sync)
    assert source.index("_sync_issue_templates(") < source.index(
        "_sync_pr_templates(")


def test_unknown_host_warns_once_writes_nothing_and_sync_exits_zero(tmp_path):
    project = _p10_project(tmp_path, "unknown-host")
    config = {
        "git": {"platform": ""},
        "pr-templates": {
            "enabled": True, "mode": "scaffold",
            "default": "default", "templates": [],
        },
    }
    log = SyncLog()

    cli_commands._sync_pr_templates(
        REPO_ROOT, project, config, {}, False, log)

    unknown = [w for w in log.warnings if "pr-templates.unknown-host" in w]
    assert len(unknown) == 1
    assert not (project / GITHUB_DEFAULT_REL).exists()
    assert not (project / ic.PR_TEMPLATE_INDEX_REL).exists()

    _append_project_yaml(project, (
        'git:\n  platform: ""\n'
        "pr-templates:\n  enabled: true\n"
        '  mode: "scaffold"\n'
    ))
    result = _run_sync_cli(project, "--init")

    assert result.returncode == 0, result.stdout[-1500:] + result.stderr[-1500:]
    assert result.stderr.count("pr-templates.unknown-host") == 1
    assert not (project / GITHUB_DEFAULT_REL).exists()
    assert not (project / ic.PR_TEMPLATE_INDEX_REL).exists()


# ---------------------------------------------------------------------------
# S3-T4: CLI flags --create-pr-template, --pr-template-status, --pr-template-diff
# ---------------------------------------------------------------------------

def test_create_pr_template_writes_override_with_marker_and_never_overwrites(
        meta_root, tmp_path):
    project = _project(tmp_path)
    config = _pr_config("manage")

    cli_commands._run_create_pr_template(
        meta_root, project, config, [], "default", SyncLog(), False)

    override = project / ".meta-config" / "pr-templates" / "default.md"
    assert override.is_file()
    text = override.read_text(encoding="utf-8")
    assert ic.PR_TEMPLATE_OVERRIDE_MARKER in text
    assert "name: default" in text
    # the created override is a valid project-layer source
    resolved = ic.resolve_pr_templates(
        meta_root, project, config, platforms=[], log=SyncLog())
    assert resolved["default"].layer == "project"

    snapshot = text + "\n<!-- project edit -->\n"
    override.write_text(snapshot, encoding="utf-8")
    log = SyncLog()
    cli_commands._run_create_pr_template(
        meta_root, project, config, [], "default", log, False)
    assert override.read_text(encoding="utf-8") == snapshot
    assert log.actions == []
    assert any("default.md" in entry for entry in log.skipped)


def test_create_pr_template_unknown_name_raises_with_available_names(
        meta_root, tmp_path):
    project = _project(tmp_path)

    with pytest.raises(SyncError) as excinfo:
        cli_commands._run_create_pr_template(
            meta_root, project, _pr_config("manage"), [], "nosuchname",
            SyncLog(), False)

    message = str(excinfo.value)
    for available in ("default", "bugfix", "release"):
        assert available in message


def test_create_pr_template_dry_run_and_check_write_nothing(
        meta_root, tmp_path):
    project = _project(tmp_path)

    cli_commands._run_create_pr_template(
        meta_root, project, _pr_config("manage"), [], "default", SyncLog(),
        True)

    assert not (project / ".meta-config" / "pr-templates" / "default.md").exists()
    assert not (project / ic.PR_TEMPLATE_INDEX_REL).exists()


def test_cli_create_pr_template_exit_zero_and_hint_on_second_call(tmp_path):
    project = _p10_project(tmp_path, "create-cli")

    first = _run_sync_cli(project, "--create-pr-template", "default")
    assert first.returncode == 0, first.stdout[-1000:] + first.stderr[-1000:]
    override = project / ".meta-config" / "pr-templates" / "default.md"
    assert override.is_file()
    assert ic.PR_TEMPLATE_OVERRIDE_MARKER in override.read_text(
        encoding="utf-8")

    override.write_text(
        override.read_text(encoding="utf-8") + "\n<!-- keep -->\n",
        encoding="utf-8")
    snapshot = override.read_text(encoding="utf-8")
    second = _run_sync_cli(project, "--create-pr-template", "default")

    assert second.returncode == 0, second.stdout[-1000:] + second.stderr[-1000:]
    assert override.read_text(encoding="utf-8") == snapshot
    assert "already exists" in second.stdout


def test_status_and_diff_flags_are_read_only(tmp_path):
    project = _p10_project(tmp_path, "readonly-flags")

    status = _run_sync_cli(project, "--pr-template-status", "--check")
    assert status.returncode == 0, status.stdout[-1000:] + status.stderr[-1000:]
    assert not (project / ic.PR_TEMPLATE_INDEX_REL).exists()
    assert not (project / ".meta-config" / "pr-templates").exists()

    diff = _run_sync_cli(
        project, "--pr-template-diff", "default", "--check")
    assert diff.returncode == 0, diff.stdout[-1000:] + diff.stderr[-1000:]
    assert not (project / ic.PR_TEMPLATE_INDEX_REL).exists()
    assert not (project / ".meta-config" / "pr-templates").exists()


def test_help_lists_pr_template_flags():
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "sync.py"), "--help"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60)

    assert result.returncode == 0
    for flag in ("--create-pr-template", "--pr-template-status",
                 "--pr-template-diff"):
        assert flag in result.stdout


# ---------------------------------------------------------------------------
# S4-T1: consistency module pr-templates and registration (IC-09)
# ---------------------------------------------------------------------------

def _check_pr(root: Path):
    from lib.consistency.pr_templates import check_pr_templates

    return check_pr_templates(root)


def _consistency_root(tmp_path: Path, *, config_text: str | None = None,
                      body: str = "## Summary\n\nBody.\n",
                      sections=("Summary",), name: str = "default") -> Path:
    root = tmp_path / "root"
    (root / ".meta-config").mkdir(parents=True)
    if config_text is None:
        config_text = (
            "git:\n  platform: GitHub\n"
            "pr-templates:\n  enabled: true\n"
            '  mode: "scaffold"\n'
            "  default: default\n"
            "  templates: []\n"
        )
    (root / ".meta-config" / "project.yaml").write_text(
        config_text, encoding="utf-8")
    _write_template(
        root / "pr-templates" / "1-generic" / f"{name}.md", name,
        sections=sections, body=body)
    return root


def _by_check(findings, check: str):
    return [f for f in findings if f.check == check]


def test_consistency_missing_required_section_is_error_with_name_and_heading(
        tmp_path):
    from lib.consistency.report import Severity

    root = _consistency_root(tmp_path)
    _write_template(
        root / ".meta-config" / "pr-templates" / "default.md", "default",
        sections=("Summary", "Missing Section"),
        body="## Summary\n\nOnly the summary.\n")

    findings = _by_check(
        _check_pr(root), "pr-templates.missing-required-section")

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert "default" in findings[0].message
    assert "Missing Section" in findings[0].message


def test_consistency_unknown_placeholder_is_error_naming_token_and_file(
        tmp_path):
    from lib.consistency.report import Severity

    root = _consistency_root(
        tmp_path, body="## Summary\n\nBroken {{NOPE}} token.\n")

    findings = _by_check(_check_pr(root), "pr-templates.unknown-placeholder")

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert "NOPE" in findings[0].message
    assert "default.md" in findings[0].message


def test_consistency_unknown_host_is_warning(tmp_path):
    from lib.consistency.report import Severity

    root = _consistency_root(
        tmp_path,
        config_text=(
            "git:\n  platform: unknown\n"
            "pr-templates:\n  enabled: true\n"
            '  mode: "scaffold"\n'
            "  default: default\n  templates: []\n"
        ))

    findings = _by_check(_check_pr(root), "pr-templates.unknown-host")

    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING


def test_consistency_foreign_file_is_warning_in_manage_mode(tmp_path):
    from lib.consistency.report import Severity

    root = _consistency_root(
        tmp_path,
        config_text=(
            "git:\n  platform: GitHub\n"
            "pr-templates:\n  enabled: true\n"
            '  mode: "manage"\n'
            "  default: default\n  templates: []\n"
        ))
    target = root / GITHUB_DEFAULT_REL
    target.parent.mkdir(parents=True)
    target.write_text("# handwritten\n", encoding="utf-8")

    findings = _by_check(_check_pr(root), "pr-templates.foreign-file")

    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert GITHUB_DEFAULT_REL in findings[0].message or (
        GITHUB_DEFAULT_REL in findings[0].file)


def test_consistency_diverged_is_warning_on_hash_mismatch(tmp_path):
    from lib.consistency.report import Severity

    root = _consistency_root(
        tmp_path,
        config_text=(
            "git:\n  platform: GitHub\n"
            "pr-templates:\n  enabled: true\n"
            '  mode: "manage"\n'
            "  default: default\n  templates: []\n"
        ))
    target = root / GITHUB_DEFAULT_REL
    target.parent.mkdir(parents=True)
    target.write_text(
        ic.PR_TEMPLATE_MARKER + "\n\n## Summary\n\nLocally edited.\n",
        encoding="utf-8")
    ic.write_pr_template_index(root, {
        GITHUB_DEFAULT_REL: {
            "hash": "0000000000000000",
            "name": "default",
            "layer": "generic",
            "source": "x",
        },
    }, dry_run=False)

    findings = _by_check(_check_pr(root), "pr-templates.diverged")

    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING


def test_consistency_frontmatter_missing_version_is_error(tmp_path):
    from lib.consistency.report import Severity

    root = _consistency_root(tmp_path)
    override = root / ".meta-config" / "pr-templates" / "default.md"
    override.parent.mkdir(parents=True, exist_ok=True)
    override.write_text(
        "---\nname: default\ndescription: missing version\n"
        "required-sections:\n  - Summary\n---\n\n## Summary\n\nBody.\n",
        encoding="utf-8")

    findings = _by_check(_check_pr(root), "pr-templates.frontmatter")

    assert any(
        f.severity == Severity.ERROR and "version" in f.message
        for f in findings)


def test_consistency_index_missing_is_warning_for_generated_file(tmp_path):
    from lib.consistency.report import Severity

    root = _consistency_root(
        tmp_path,
        config_text=(
            "git:\n  platform: GitHub\n"
            "pr-templates:\n  enabled: true\n"
            '  mode: "manage"\n'
            "  default: default\n  templates: []\n"
        ))
    target = root / GITHUB_DEFAULT_REL
    target.parent.mkdir(parents=True)
    target.write_text(
        ic.PR_TEMPLATE_MARKER + "\n\n## Summary\n\nGenerated.\n",
        encoding="utf-8")

    findings = _by_check(_check_pr(root), "pr-templates.index-missing")

    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING


def test_consistency_disabled_or_absent_block_yields_no_findings(tmp_path):
    absent = _consistency_root(
        tmp_path / "absent",
        config_text=("git:\n  platform: GitHub\n"),
        body="## Summary\n\n{{NOPE}}\n")
    disabled = _consistency_root(
        tmp_path / "disabled",
        config_text=(
            "git:\n  platform: unknown\n"
            "pr-templates:\n  enabled: false\n"
            '  mode: "manage"\n'
        ),
        body="## Summary\n\n{{NOPE}}\n")
    (disabled / GITHUB_DEFAULT_REL).parent.mkdir(parents=True)
    (disabled / GITHUB_DEFAULT_REL).write_text(
        "# handwritten\n", encoding="utf-8")

    assert _check_pr(absent) == []
    assert _check_pr(disabled) == []
    assert _check_pr(REPO_ROOT) == []


def test_consistency_module_is_registered_and_only_flag_filters():
    import importlib.util

    runner_path = REPO_ROOT / "scripts" / "consistency-check.py"
    spec = importlib.util.spec_from_file_location(
        "_consistency_check_runner_test", runner_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert callable(getattr(module, "check_pr_templates", None))

    result = subprocess.run(
        [sys.executable, str(runner_path), "--only", "pr-templates"],
        cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=300)
    assert result.returncode == 0, result.stdout[-1500:] + result.stderr[-1500:]


# ---------------------------------------------------------------------------
# S4-T2: pr_template_status and --pr-template-status (IC-02, IC-05, Phase 2)
# ---------------------------------------------------------------------------

def test_pr_template_status_reports_layer_source_version_and_index_status(
        meta_root, tmp_path):
    project = _project(tmp_path)
    config = _pr_config("manage")
    _sync_pr(meta_root, project, config)

    fresh = ic.pr_template_status(meta_root, project, config)
    assert [(row.name, row.layer, row.version, row.index_status)
            for row in fresh] == [
        ("default", "generic", "1.0.0", "fresh"),
    ]
    row = fresh[0]
    assert "default.md" in row.source

    target = project / GITHUB_DEFAULT_REL
    target.write_text(
        target.read_text(encoding="utf-8") + "\nlocal edit\n",
        encoding="utf-8")
    extended = _pr_config("manage", templates=("bugfix",))

    rows = {row.name: row for row in
            ic.pr_template_status(meta_root, project, extended)}

    assert set(rows) == {"default", "bugfix"}
    assert rows["default"].index_status == "diverged"
    assert rows["bugfix"].index_status == "missing"


def test_pr_template_status_missing_block_returns_empty_list(
        meta_root, tmp_path):
    project = _project(tmp_path)

    assert ic.pr_template_status(
        meta_root, project, _config("GitHub")) == []
    assert ic.pr_template_status(
        meta_root, project,
        _config("GitHub", pr_section={"enabled": False})) == []


def test_cli_pr_template_status_table_and_empty_table(tmp_path):
    empty_project = _p10_project(tmp_path, "status-empty")
    empty = _run_sync_cli(empty_project, "--pr-template-status")
    assert empty.returncode == 0, (
        empty.stdout[-1000:] + empty.stderr[-1000:])
    assert "Name" in empty.stdout and "Index" in empty.stdout
    assert not any(line.strip().startswith("default")
                   for line in empty.stdout.splitlines())

    project = _p10_project(tmp_path, "status-table")
    _append_project_yaml(project, (
        "pr-templates:\n  enabled: true\n"
        '  mode: "manage"\n'
        "  default: default\n  templates: []\n"
    ))
    init = _run_sync_cli(project, "--init")
    assert init.returncode == 0, (
        init.stdout[-1500:] + init.stderr[-1500:])

    status = _run_sync_cli(project, "--pr-template-status")

    assert status.returncode == 0, (
        status.stdout[-1500:] + status.stderr[-1500:])
    assert "default" in status.stdout
    assert "generic" in status.stdout
    assert "1.0.0" in status.stdout
    assert "fresh" in status.stdout


def test_cli_pr_template_status_read_only_keeps_target_and_index_untouched(
        tmp_path):
    project = _p10_project(tmp_path, "status-readonly")
    _append_project_yaml(project, (
        "pr-templates:\n  enabled: true\n"
        '  mode: "manage"\n'
        "  default: default\n  templates: []\n"
    ))
    init = _run_sync_cli(project, "--init")
    assert init.returncode == 0, (
        init.stdout[-1500:] + init.stderr[-1500:])
    target = project / GITHUB_DEFAULT_REL
    index = project / ic.PR_TEMPLATE_INDEX_REL
    assert target.is_file() and index.is_file()
    before = {
        "target": (target.read_bytes(), target.stat().st_mtime_ns),
        "index": (index.read_bytes(), index.stat().st_mtime_ns),
    }

    status = _run_sync_cli(project, "--pr-template-status")

    assert status.returncode == 0, (
        status.stdout[-1500:] + status.stderr[-1500:])
    after = {
        "target": (target.read_bytes(), target.stat().st_mtime_ns),
        "index": (index.read_bytes(), index.stat().st_mtime_ns),
    }
    assert after == before


# ---------------------------------------------------------------------------
# S4-T3: --pr-template-diff NAME (IC-05, Phase 2)
# ---------------------------------------------------------------------------

def test_pr_template_diff_shows_deviating_line_and_file_headers(
        meta_root, tmp_path, capsys):
    project = _project(tmp_path)
    _write_template(
        project / ".meta-config" / "pr-templates" / "default.md", "default",
        body="## Summary\n\nBody.\n\nProject only line.\n")
    log = SyncLog()

    rc = cli_commands._run_pr_template_diff(
        "default", meta_root, project, _pr_config("manage"), log,
        platforms=[], variables={})

    out = capsys.readouterr().out
    assert rc == 0
    assert ".meta-config/pr-templates/default.md" in out
    assert "pr-templates/1-generic/default.md" in out
    changed = [line for line in out.splitlines()
               if line.startswith(("+", "-")) and "Project only line." in line]
    assert len(changed) == 1


def test_pr_template_diff_identical_content_is_empty_and_exit_zero(
        meta_root, tmp_path, capsys):
    project = _project(tmp_path)

    rc = cli_commands._run_pr_template_diff(
        "default", meta_root, project, _pr_config("manage"), SyncLog(),
        platforms=[], variables={})

    assert rc == 0
    assert capsys.readouterr().out == ""


def test_pr_template_diff_unknown_name_raises_with_available_names(
        meta_root, tmp_path):
    project = _project(tmp_path)

    with pytest.raises(SyncError) as excinfo:
        cli_commands._run_pr_template_diff(
            "nosuchname", meta_root, project, _pr_config("manage"), SyncLog(),
            platforms=[], variables={})

    message = str(excinfo.value)
    assert "nosuchname" in message
    for available in ("default", "bugfix", "release"):
        assert available in message


def test_pr_template_diff_platform_baseline_and_read_only(
        meta_root, tmp_path, capsys):
    project = _project(tmp_path)
    override = _write_template(
        project / ".meta-config" / "pr-templates" / "default.md", "default",
        body="## Summary\n\nOverride body.\n")
    platform_file = _write_template(
        meta_root / "pr-templates" / "2-platform" / "hacs-default.md",
        "default", body="## Summary\n\nPlatform body.\n")
    config = _pr_config("manage")
    config["platforms"] = ["hacs"]
    before = {
        path.relative_to(tmp_path).as_posix(): (
            path.read_bytes(), path.stat().st_mtime_ns)
        for path in tmp_path.rglob("*") if path.is_file()
    }

    rc = cli_commands._run_pr_template_diff(
        "default", meta_root, project, config, SyncLog(),
        platforms=["hacs"], variables={})

    out = capsys.readouterr().out
    assert rc == 0
    assert "pr-templates/2-platform/hacs-default.md" in out
    assert ".meta-config/pr-templates/default.md" in out
    assert "Override body." in out
    assert "Platform body." in out
    after = {
        path.relative_to(tmp_path).as_posix(): (
            path.read_bytes(), path.stat().st_mtime_ns)
        for path in tmp_path.rglob("*") if path.is_file()
    }
    assert after == before
    assert override.read_text(encoding="utf-8").startswith("---")
    assert platform_file.read_text(encoding="utf-8").startswith("---")
    assert not (project / ic.PR_TEMPLATE_INDEX_REL).exists()


# ---------------------------------------------------------------------------
# S4-T4: --check gate for PR templates (IC-05, IC-12, AC-21)
# ---------------------------------------------------------------------------

_PR_BLOCK = (
    "pr-templates:\n  enabled: true\n"
    '  mode: "manage"\n'
    "  default: default\n  templates: []\n"
)


def test_check_gates_missing_dry_run_current_and_diverged(tmp_path):
    project = _p10_project(tmp_path, "check-gate")
    baseline = _run_sync_cli(project, "--init")
    assert baseline.returncode == 0, (
        baseline.stdout[-1500:] + baseline.stderr[-1500:])
    _append_project_yaml(project, _PR_BLOCK)
    target = project / GITHUB_DEFAULT_REL
    index = project / ic.PR_TEMPLATE_INDEX_REL

    missing_check = _run_sync_cli(project, "--check")
    assert missing_check.returncode == 1, (
        missing_check.stdout[-1500:] + missing_check.stderr[-1500:])
    assert not target.exists()
    assert not index.exists()

    preview = _run_sync_cli(project, "--dry-run")
    assert preview.returncode == 0, (
        preview.stdout[-1500:] + preview.stderr[-1500:])
    assert not target.exists()
    assert not index.exists()
    assert GITHUB_DEFAULT_REL in preview.stdout or (
        GITHUB_DEFAULT_REL in preview.stderr)

    synced = _run_sync_cli(project, "--init")
    assert synced.returncode == 0, (
        synced.stdout[-1500:] + synced.stderr[-1500:])
    assert target.is_file() and index.is_file()

    current_check = _run_sync_cli(project, "--check")
    assert current_check.returncode == 0, (
        current_check.stdout[-1500:] + current_check.stderr[-1500:])

    index_before = index.read_bytes()
    target.write_text(
        target.read_text(encoding="utf-8") + "\nlocal edit\n",
        encoding="utf-8")
    diverged_check = _run_sync_cli(project, "--check")
    assert diverged_check.returncode == 1, (
        diverged_check.stdout[-1500:] + diverged_check.stderr[-1500:])
    assert index.read_bytes() == index_before
    assert "local edit" in target.read_text(encoding="utf-8")


def test_check_without_pr_templates_block_stays_exit_zero(tmp_path):
    project = _p10_project(tmp_path, "check-no-block")
    baseline = _run_sync_cli(project, "--init")
    assert baseline.returncode == 0, (
        baseline.stdout[-1500:] + baseline.stderr[-1500:])

    result = _run_sync_cli(project, "--check")

    assert result.returncode == 0, (
        result.stdout[-1500:] + result.stderr[-1500:])
    assert not (project / GITHUB_DEFAULT_REL).exists()
    assert not (project / ic.PR_TEMPLATE_INDEX_REL).exists()


# ---------------------------------------------------------------------------
# S5-T1: Rule `pr-template` and its fail-closed rule-gate (IC-07, AC-10)
# ---------------------------------------------------------------------------

from lib.rules import collect_rule_sources, load_rule_gates  # noqa: E402


def test_pr_template_rule_gate_is_declared():
    gates = load_rule_gates(REPO_ROOT)
    assert gates["pr-template"]["requires"] == "pr-templates.enabled"


def _rule_names(config):
    return {
        source.output_name
        for source in collect_rule_sources(
            REPO_ROOT, [], config=config, project_root=REPO_ROOT,
        )
    }


def test_pr_template_rule_delivered_only_when_enabled():
    assert "pr-template.md" in _rule_names(
        {"pr-templates": {"enabled": True, "mode": "scaffold"}})
    assert "pr-template.md" in _rule_names(
        {"pr-templates": {"enabled": True, "mode": "manage"}})
    for cfg in (
        {},
        {"pr-templates": {"enabled": False}},
        {"pr-templates": {"enabled": "true"}},
        {"pr-templates": {"enabled": True}},
        {"pr-templates": {"enabled": True, "mode": "off"}},
        {"pr-templates": {"enabled": True, "mode": "unknown"}},
        None,
    ):
        assert "pr-template.md" not in _rule_names(cfg)


def test_pr_template_rule_gate_mode_off_is_closed():
    """AC-01: enabled: true with mode: off emits no rule (byte-identical)."""
    from lib.rules import _rule_gate_satisfied

    assert _rule_gate_satisfied(
        "pr-templates.enabled",
        {"pr-templates": {"enabled": True, "mode": "off"}},
        REPO_ROOT,
    ) is False
    assert _rule_gate_satisfied(
        "pr-templates.enabled",
        {"pr-templates": {"enabled": True, "mode": "scaffold"}},
        REPO_ROOT,
    ) is True
    assert _rule_gate_satisfied(
        "pr-templates.enabled",
        {"pr-templates": {"enabled": True, "mode": "manage"}},
        REPO_ROOT,
    ) is True
    assert _rule_gate_satisfied(
        "pr-templates.enabled",
        {"pr-templates": {"enabled": True}},
        REPO_ROOT,
    ) is False
    assert _rule_gate_satisfied(
        "pr-templates.enabled",
        {"pr-templates": {"enabled": False, "mode": "manage"}},
        REPO_ROOT,
    ) is False


def test_pr_template_rule_body_carries_the_five_mandatory_steps():
    text = (REPO_ROOT / "rules" / "1-generic" / "pr-template.md").read_text(
        encoding="utf-8")
    lowered = text.lower()
    assert "--body-file" in text
    assert "heredoc" in lowered
    assert "closes #" in lowered
    assert "checkbox" in lowered
    for phrase in ("read the effective template", "fill every section",
                   "keep the checkboxes"):
        assert phrase in lowered


# ---------------------------------------------------------------------------
# Review findings (#957): AC-01 gate, write path, portable index, override
# marker, split consistency roots, and small check fixes.
# ---------------------------------------------------------------------------


def test_sync_pr_templates_secret_scan_blocks_and_allow_committed_secrets_warns(
        meta_root, tmp_path):
    secret = "sk-" + "a" * 48
    _write_template(
        meta_root / "pr-templates" / "1-generic" / "default.md", "default",
        body=f"## Summary\n\n{secret}\n")
    project = _project(tmp_path)

    with pytest.raises(SyncError) as excinfo:
        _sync_pr(meta_root, project, _pr_config("scaffold"))

    assert "Secret detected" in str(excinfo.value)
    assert not (project / GITHUB_DEFAULT_REL).exists()
    assert not (project / ic.PR_TEMPLATE_INDEX_REL).exists()

    allowed = _pr_config("scaffold")
    allowed["allow-committed-secrets"] = True
    written, log = _sync_pr(meta_root, project, allowed)

    assert GITHUB_DEFAULT_REL in written
    assert (project / GITHUB_DEFAULT_REL).is_file()
    assert any("potential secret" in warning for warning in log.warnings)


def test_create_pr_template_uses_write_checked_secret_scan(
        meta_root, tmp_path):
    secret = "sk-" + "b" * 48
    _write_template(
        meta_root / "pr-templates" / "1-generic" / "default.md", "default",
        body=f"## Summary\n\n{secret}\n")
    project = _project(tmp_path)
    override = project / ".meta-config" / "pr-templates" / "default.md"

    with pytest.raises(SyncError):
        cli_commands._run_create_pr_template(
            meta_root, project, _pr_config("manage"), [], "default",
            SyncLog(), False)
    assert not override.exists()

    allowed = _pr_config("manage")
    allowed["allow-committed-secrets"] = True
    log = SyncLog()
    cli_commands._run_create_pr_template(
        meta_root, project, allowed, [], "default", log, False)

    assert override.is_file()
    assert any("potential secret" in warning for warning in log.warnings)


def test_sidecar_index_source_is_relative_and_portable(meta_root, tmp_path):
    projects = []
    for label in ("first", "second"):
        root = tmp_path / label / "project"
        root.mkdir(parents=True)
        _write_template(
            root / ".meta-config" / "pr-templates" / "default.md", "default",
            body="## Summary\n\nProject override.\n")
        _sync_pr(meta_root, root, _pr_config(
            "manage", templates=("bugfix",)))
        raw_text = (root / ic.PR_TEMPLATE_INDEX_REL).read_text(encoding="utf-8")
        entries = json.loads(raw_text)["entries"]
        assert entries[GITHUB_DEFAULT_REL]["source"] == (
            ".meta-config/pr-templates/default.md")
        assert entries[f"{GITHUB_NAMED_DIR}/bugfix.md"]["source"] == (
            "pr-templates/1-generic/bugfix.md")
        assert not any(Path(entry["source"]).is_absolute()
                       for entry in entries.values())
        assert str(tmp_path) not in raw_text
        projects.append(entries)

    assert projects[0] == projects[1]


def test_create_pr_template_render_keeps_only_pr_marker_and_fill_line(
        meta_root, tmp_path):
    _write_template(
        meta_root / "pr-templates" / "1-generic" / "default.md", "default",
        body=("<!-- fill: write the PR body in the language configured in "
              "{{DOCS_LANGUAGE}} -->\n\n## Summary\n\nBody.\n"))
    project = _project(tmp_path)
    config = _pr_config("manage")
    cli_commands._run_create_pr_template(
        meta_root, project, config, [], "default", SyncLog(), False)

    override = project / ".meta-config" / "pr-templates" / "default.md"
    assert ic.PR_TEMPLATE_OVERRIDE_MARKER in override.read_text(
        encoding="utf-8")
    resolved = ic.resolve_pr_templates(
        meta_root, project, config, platforms=[], log=SyncLog())["default"]
    out = ic.render_pr_template(resolved, {
        "DOCS_LANGUAGE": "English",
        "DOD_REQ_TRACEABILITY": "false",
        "DOD_TESTS_REQUIRED": "false",
        "DOD_CHECKLIST_BLOCK": "- [ ] Tests pass",
    }, SyncLog())
    lines = out.splitlines()

    assert lines[0] == ic.PR_TEMPLATE_MARKER
    assert lines[1].startswith(
        "<!-- fill: write the PR body in the language configured in ")
    assert ic.PR_TEMPLATE_OVERRIDE_MARKER not in out
    assert ic.carries_pr_template_marker(out)


def test_consistency_split_framework_and_project_roots_resolve_framework_sources(
        tmp_path):
    """Submodule-consumer layout: framework root holds sources, consumer root
    holds config/overrides/targets. Both must be consulted."""
    project = tmp_path / "consumer"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        "git:\n  platform: GitHub\n"
        "pr-templates:\n  enabled: true\n"
        '  mode: "manage"\n'
        "  default: default\n  templates: []\n",
        encoding="utf-8")
    target = project / GITHUB_DEFAULT_REL
    target.parent.mkdir(parents=True)
    target.write_text("# handwritten\n", encoding="utf-8")

    from lib.consistency.pr_templates import check_pr_templates

    findings = check_pr_templates(REPO_ROOT, project_root=project)

    foreign = _by_check(findings, "pr-templates.foreign-file")
    assert len(foreign) == 1
    assert not _by_check(findings, "pr-templates.unknown-host")


def test_consistency_frontmatter_missing_description_is_error(tmp_path):
    from lib.consistency.report import Severity

    root = _consistency_root(tmp_path)
    override = root / ".meta-config" / "pr-templates" / "default.md"
    override.parent.mkdir(parents=True, exist_ok=True)
    override.write_text(
        "---\nname: default\nversion: \"1.0.0\"\n"
        "required-sections:\n  - Summary\n---\n\n## Summary\n\nBody.\n",
        encoding="utf-8")

    findings = _by_check(_check_pr(root), "pr-templates.frontmatter")

    assert any(
        f.severity == Severity.ERROR and "description" in f.message
        for f in findings)


def test_consistency_required_section_in_fenced_codeblock_is_not_a_heading(
        tmp_path):
    root = _consistency_root(tmp_path)
    override = root / ".meta-config" / "pr-templates" / "default.md"
    override.parent.mkdir(parents=True, exist_ok=True)
    override.write_text(
        "---\nname: default\nversion: \"1.0.0\"\ndescription: Fenced.\n"
        "required-sections:\n  - Summary\n  - Hidden\n---\n\n"
        "## Summary\n\n```md\n## Hidden\n```\n",
        encoding="utf-8")

    findings = _by_check(
        _check_pr(root), "pr-templates.missing-required-section")

    assert len(findings) == 1
    assert "Hidden" in findings[0].message


def test_status_markerless_indexed_target_is_foreign(meta_root, tmp_path):
    project = _project(tmp_path)
    target = project / GITHUB_DEFAULT_REL
    target.parent.mkdir(parents=True)
    text = "## Summary\n\nNo marker.\n"
    target.write_text(text, encoding="utf-8")
    ic.write_pr_template_index(project, {
        GITHUB_DEFAULT_REL: {
            "hash": content_hash(text),
            "name": "default",
            "layer": "generic",
            "source": "pr-templates/1-generic/default.md",
        },
    }, dry_run=False)

    rows = ic.pr_template_status(
        meta_root, project, _pr_config("manage"))

    assert len(rows) == 1
    assert rows[0].index_status == "foreign"


def test_manager_and_meta_feedback_declare_pr_template_workflow_and_labels():
    manager = (REPO_ROOT / "agents" / "1-generic" / "agent-meta-manager.md"
               ).read_text(encoding="utf-8")
    assert "## 7b. Propose a PR template upstream" in manager
    for token in ("new-pr-template", "new-platform-pr-template",
                  "--pr-template-status", "--pr-template-diff",
                  "{{PR_VARS.your_key}}", "user confirmation", "#548"):
        assert token in manager

    feedback = (REPO_ROOT / "agents" / "1-generic" / "meta-feedback.md"
                ).read_text(encoding="utf-8")
    assert "new-pr-template" in feedback
    assert "new-platform-pr-template" in feedback
    issue_type_line = next(
        line for line in feedback.splitlines()
        if line.startswith("ISSUE_TYPE:"))
    assert "new-pr-template" in issue_type_line
    assert "new-platform-pr-template" in issue_type_line
