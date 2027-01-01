"""Template integrity checks: stale ``based-on`` pins (AC-65, AC-74, IC-32)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from lib.consistency.frontmatter import check_based_on_stale  # noqa: E402
from lib.frontmatter import split_frontmatter  # noqa: E402
from lib.consistency import placeholders as _ph  # noqa: E402
from lib.consistency.report import Severity  # noqa: E402

_PIN = re.compile(r'^based-on:\s*["\']?([^@"\']+)@([^"\'\s]+)', re.M)


def _version(path: Path) -> str:
    block, _body = split_frontmatter(path.read_text(encoding="utf-8"))
    return str(yaml.safe_load(block.strip().strip("-")).get("version"))


def _expected_stale(root: Path) -> set:
    out = set()
    for f in sorted((root / "agents" / "2-platform").glob("*.md")):
        m = _PIN.search(f.read_text(encoding="utf-8"))
        if not m:
            continue
        base = root / "agents" / m.group(1)
        if base.exists() and _version(base) != m.group(2):
            out.add(f.name)
    return out


def test_based_on_stale_matches_computed_deviations():
    findings = check_based_on_stale(ROOT)
    assert {Path(f.file).name for f in findings} == _expected_stale(ROOT)
    assert all(f.severity is Severity.ERROR for f in findings)
    assert all(f.check == "frontmatter.based-on-stale" for f in findings)


def _mk(tmp_path: Path, pin: str) -> Path:
    (tmp_path / "agents" / "1-generic").mkdir(parents=True)
    (tmp_path / "agents" / "2-platform").mkdir(parents=True)
    (tmp_path / "agents" / "1-generic" / "dev.md").write_text(
        '---\nname: dev\nversion: "2.0.0"\n---\nbody\n', encoding="utf-8")
    (tmp_path / "agents" / "2-platform" / "x-dev.md").write_text(
        f'---\nname: x-dev\nversion: "1.0.0"\nbased-on: "{pin}"\n---\nbody\n',
        encoding="utf-8")
    return tmp_path


def test_based_on_stale_fixture_outdated_pin(tmp_path):
    findings = check_based_on_stale(_mk(tmp_path, "1-generic/dev.md@1.0.0"))
    assert len(findings) == 1
    assert findings[0].check == "frontmatter.based-on-stale"
    assert findings[0].severity is Severity.ERROR


def test_based_on_stale_fixture_current_pin(tmp_path):
    assert check_based_on_stale(_mk(tmp_path, "1-generic/dev.md@2.0.0")) == []


def test_based_on_stale_pin_without_at_is_skipped(tmp_path):
    assert check_based_on_stale(_mk(tmp_path, "1-generic/dev.md")) == []


def test_based_on_stale_missing_base_is_skipped(tmp_path):
    assert check_based_on_stale(_mk(tmp_path, "1-generic/gone.md@1.0.0")) == []


def test_based_on_stale_compares_versions_as_exact_strings(tmp_path):
    """Documented boundary: ``1.0`` vs ``1.0.0`` is reported (no semver normalization)."""
    root = _mk(tmp_path, "1-generic/dev.md@2.0")
    assert len(check_based_on_stale(root)) == 1


def _with_routing_config(root: Path) -> Path:
    """Copy the framework files build_variables needs for its routing model."""
    for name in ("role-defaults.yaml", "routing/manifest.yaml"):
        target = root / "config" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / "config" / name).read_bytes())
    return root


def test_builder_known_set_real_repo_clean():
    assert _ph.check_builder_known_set(ROOT) == []


def test_builder_known_set_unregistered_builder_var_is_error(tmp_path, monkeypatch):
    _with_routing_config(tmp_path)
    monkeypatch.setattr(
        _ph, "BUILDERS",
        list(_ph.BUILDERS) + [lambda cfg, root, proj: {"BRAND_NEW_VAR": "x"}],
        raising=False)
    findings = _ph.check_builder_known_set(tmp_path)
    hits = [f for f in findings if "BRAND_NEW_VAR" in f.message]
    assert len(hits) == 1
    assert hits[0].severity is Severity.ERROR
    assert hits[0].check == "placeholders.builder-known-set"


def test_builder_known_set_unsupplied_template_placeholder_is_error(tmp_path):
    _with_routing_config(tmp_path)
    (tmp_path / "agents" / "1-generic").mkdir(parents=True)
    (tmp_path / "agents" / "1-generic" / "a.md").write_text(
        "---\nname: a\n---\nUse {{NOT_A_BUILDER_VAR}} and {{PREFIX}}.\n",
        encoding="utf-8")
    findings = _ph.check_builder_known_set(tmp_path)
    assert [f.file for f in findings if "NOT_A_BUILDER_VAR" in f.message] == [
        "agents/1-generic/a.md"]
    assert not any("'{{PREFIX}}'" in f.message for f in findings)


def test_tmp_sink_path_is_registered_not_ratcheted():
    assert "TMP_SINK_PATH" in _ph._BUILTIN_VARS
    assert "TMP_SINK_PATH" not in _ph._UNREGISTERED_BUILDER_RATCHET


def test_builder_internals_are_filtered_from_derived_vars():
    derived = _ph.derive_builder_vars(ROOT)
    assert not {v for v in derived if v.startswith("_")}
    assert "active_agents" not in derived
    for internal in ("_AUTO_COMMIT_RESOLVED", "_INTENT_ROUTING_TOOL_DEFS", "active_agents"):
        assert internal not in _ph._UNREGISTERED_BUILDER_RATCHET


def test_skill_wrapper_and_mcp_guardrails_are_families_not_ratchet():
    for var in ("SKILL_NAME", "SKILL_ROLE", "SKILL_ADDITIONAL_FILES_SECTION",
                "MCP_GUARDRAILS_LIST"):
        assert _ph._is_family(var), var
        assert var not in _ph._UNKNOWN_TEMPLATE_RATCHET
    assert not _ph._is_family("TECH_STACK")


def test_builder_known_set_scans_snippets_too(tmp_path):
    _with_routing_config(tmp_path)
    (tmp_path / "snippets" / "x").mkdir(parents=True)
    (tmp_path / "snippets" / "x" / "s.md").write_text(
        "Use {{NOT_A_BUILDER_VAR}} here.\n", encoding="utf-8")
    findings = _ph.check_builder_known_set(tmp_path)
    assert [f.file for f in findings if "NOT_A_BUILDER_VAR" in f.message] == [
        "snippets/x/s.md"]


def test_builder_known_set_skips_unreadable_template_with_warning(tmp_path):
    """#1593/B1: an unreadable template is one WARNING, never a crash.

    Both failure shapes are covered: an ``OSError`` (here: a directory named
    ``*.md``, portable and root-proof, unlike ``chmod``) and a
    ``UnicodeDecodeError`` (invalid UTF-8 bytes).
    """
    _with_routing_config(tmp_path)
    template_dir = tmp_path / "agents" / "1-generic"
    template_dir.mkdir(parents=True)
    (template_dir / "dir.md").mkdir()
    (template_dir / "broken.md").write_bytes(b"\xff\xfe\x00{{PREFIX}}")
    (template_dir / "ok.md").write_text(
        "Use {{NOT_A_BUILDER_VAR}} here.\n", encoding="utf-8")

    findings = _ph.check_builder_known_set(tmp_path)

    unreadable = [f for f in findings if "unreadable template" in f.message]
    assert sorted(f.file for f in unreadable) == [
        "agents/1-generic/broken.md", "agents/1-generic/dir.md"]
    assert all(f.severity is Severity.WARNING for f in unreadable)
    assert all(f.check == "placeholders.builder-known-set" for f in unreadable)
    # The readable template is still checked.
    assert [f.file for f in findings if "NOT_A_BUILDER_VAR" in f.message] == [
        "agents/1-generic/ok.md"]


# --- templates.provider-literal (IC-32) ---

from lib.consistency.provider_literals import (  # noqa: E402
    check_provider_literal,
    check_provider_literal_allow_dead,
)


def _mk_literal_repo(tmp_path: Path, body: str, allow=()) -> Path:
    (tmp_path / "config").mkdir()
    (tmp_path / "agents" / "1-generic").mkdir(parents=True)
    (tmp_path / "config" / "ai-providers.yaml").write_text(
        "providers:\n  Acme:\n    context_file: ACME.md\n"
        "    provider_root_dirs:\n    - .acme/\n", encoding="utf-8")
    allow_yaml = "".join(f"  - '{a}'\n" for a in allow)
    (tmp_path / "config" / "active-set-references.yaml").write_text(
        "provider_literal_allow:\n" + (allow_yaml or "  []\n"), encoding="utf-8")
    (tmp_path / "agents" / "1-generic" / "a.md").write_text(body, encoding="utf-8")
    return tmp_path


def test_provider_literal_outside_example_is_error(tmp_path):
    root = _mk_literal_repo(tmp_path, "Read .acme/rules and ACME.md.\n")
    findings = check_provider_literal(root)
    assert len(findings) == 1
    assert findings[0].check == "templates.provider-literal"
    assert findings[0].severity is Severity.ERROR
    assert ".acme/" in findings[0].message and "ACME.md" in findings[0].message


def test_provider_literal_inside_example_block_is_ignored(tmp_path):
    body = ("> **Example (provider-specific):**\n> Use .acme/ and Acme.\n\n"
            "Plain text.\n")
    assert check_provider_literal(_mk_literal_repo(tmp_path, body)) == []


def test_provider_literal_after_example_block_is_flagged(tmp_path):
    body = "> **Example (provider-specific):**\n> .acme/\n\nBack to Acme.\n"
    findings = check_provider_literal(_mk_literal_repo(tmp_path, body))
    assert len(findings) == 1 and "line 4" in findings[0].message


def test_provider_literal_allowlisted_file_is_ignored(tmp_path):
    root = _mk_literal_repo(tmp_path, "Acme here.\n", allow=["agents/1-generic/a.md"])
    assert check_provider_literal(root) == []


def test_provider_literal_substring_in_longer_word_is_not_flagged(tmp_path):
    root = _mk_literal_repo(tmp_path, "Acmeology and xACME.md and my.acme/ ok.\n")
    assert check_provider_literal(root) == []


def test_provider_literal_blank_line_ends_example_block(tmp_path):
    body = "> **Example (provider-specific):**\n> .acme/\n\n> Acme again\n"
    findings = check_provider_literal(_mk_literal_repo(tmp_path, body))
    assert len(findings) == 1 and "line 4" in findings[0].message


def test_provider_literal_indented_marker_is_not_recognized(tmp_path):
    body = "  > **Example (provider-specific):**\n  > Acme\n"
    findings = check_provider_literal(_mk_literal_repo(tmp_path, body))
    assert len(findings) == 1 and "line 2" in findings[0].message


def test_provider_literal_scope_is_agents_generic_one_domain_level(tmp_path):
    """#820 IC-8 / #1573: flat templates plus one domain level are in scope.

    ``rules/1-generic`` stays out (it has its own check) and depth 2 stays out
    of the contract — but that is reported loudly by
    ``discovery.unknown-domain-folder``, not by a silent skip.
    """
    root = _mk_literal_repo(tmp_path, "clean\n")
    (root / "rules" / "1-generic").mkdir(parents=True)
    (root / "rules" / "1-generic" / "r.md").write_text("Acme\n", encoding="utf-8")
    (root / "agents" / "1-generic" / "sub").mkdir()
    (root / "agents" / "1-generic" / "sub" / "n.md").write_text("Acme\n", encoding="utf-8")
    (root / "agents" / "1-generic" / "sub" / "deeper").mkdir()
    (root / "agents" / "1-generic" / "sub" / "deeper" / "x.md").write_text(
        "Acme\n", encoding="utf-8")

    findings = check_provider_literal(root)

    assert [finding.file for finding in findings] == ["agents/1-generic/sub/n.md"]
    assert findings[0].severity is Severity.ERROR


def test_provider_literal_real_repo_clean():
    """AC-73: the source repo has 0 provider literals outside the allowlist."""
    assert check_provider_literal(ROOT) == []


# --- templates.provider-literal-allow-dead (IC-3, F-06) ---


def test_provider_literal_allow_dead_live_entry_is_clean(tmp_path):
    root = _mk_literal_repo(
        tmp_path, "clean\n", allow=["agents/1-generic/mammouth-expert.md"])
    (root / "agents" / "1-generic" / "mammouth-expert.md").write_text(
        "clean\n", encoding="utf-8")
    assert check_provider_literal_allow_dead(root) == []


def test_provider_literal_allow_dead_entry_is_warning(tmp_path):
    root = _mk_literal_repo(
        tmp_path, "clean\n", allow=["agents/1-generic/not-there.md"])
    findings = check_provider_literal_allow_dead(root)
    assert len(findings) == 1
    assert findings[0].check == "templates.provider-literal-allow-dead"
    assert findings[0].severity is Severity.WARNING
    assert "agents/1-generic/not-there.md" in findings[0].message


def test_provider_literal_allow_dead_missing_allowlist_is_clean(tmp_path):
    root = _mk_literal_repo(tmp_path, "clean\n")
    (root / "config" / "active-set-references.yaml").write_text(
        "dispatch_phrases: {}\n", encoding="utf-8")
    assert check_provider_literal_allow_dead(root) == []


# --- templates.size-lines / templates.size-bytes / templates.size-unreadable (IC-5) ---

from lib.consistency.template_size import (  # noqa: E402
    MAX_TEMPLATE_BYTES,
    MAX_TEMPLATE_LINES,
    check_template_size,
)


def _mk_size_repo(
    tmp_path: Path, content: str, name: str = "a.md"
) -> Path:
    (tmp_path / "agents" / "1-generic").mkdir(parents=True, exist_ok=True)
    (tmp_path / "agents" / "1-generic" / name).write_text(
        content, encoding="utf-8")
    return tmp_path


def test_template_size_thresholds_match_contract():
    assert MAX_TEMPLATE_LINES == 300
    assert MAX_TEMPLATE_BYTES == 20 * 1024


def test_template_size_at_300_lines_is_clean(tmp_path):
    root = _mk_size_repo(tmp_path, "x\n" * 300)
    assert check_template_size(root) == []


def test_template_size_at_301_lines_is_one_line_warning(tmp_path):
    root = _mk_size_repo(tmp_path, "x\n" * 301)
    findings = check_template_size(root)
    assert len(findings) == 1
    assert findings[0].check == "templates.size-lines"
    assert findings[0].severity is Severity.WARNING
    assert "a.md" in findings[0].message and "301" in findings[0].message


def test_template_size_at_20480_bytes_is_clean(tmp_path):
    root = _mk_size_repo(tmp_path, "x" * 20480)
    assert check_template_size(root) == []


def test_template_size_at_20481_bytes_is_one_byte_warning(tmp_path):
    root = _mk_size_repo(tmp_path, "x" * 20481)
    findings = check_template_size(root)
    assert len(findings) == 1
    assert findings[0].check == "templates.size-bytes"
    assert findings[0].severity is Severity.WARNING
    assert "a.md" in findings[0].message and "20481" in findings[0].message


def test_template_size_empty_template_is_clean(tmp_path):
    root = _mk_size_repo(tmp_path, "")
    assert check_template_size(root) == []


def test_template_size_unreadable_is_warning_not_exception(tmp_path, monkeypatch):
    root = _mk_size_repo(tmp_path, "ok\n")
    target = root / "agents" / "1-generic" / "a.md"
    original = Path.read_text

    def _boom(self, *args, **kwargs):
        if self == target:
            raise PermissionError("denied")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _boom)
    findings = check_template_size(root)
    assert len(findings) == 1
    assert findings[0].check == "templates.size-unreadable"
    assert findings[0].severity is Severity.WARNING
    assert "a.md" in findings[0].message


def test_template_size_all_findings_are_warning(tmp_path):
    root = _mk_size_repo(tmp_path, ("x" * 100 + "\n") * 301)
    findings = check_template_size(root)
    assert {f.check for f in findings} == {
        "templates.size-lines", "templates.size-bytes"}
    assert all(f.severity is Severity.WARNING for f in findings)


def test_template_size_includes_reserved_templates(tmp_path):
    root = _mk_size_repo(tmp_path, "x\n" * 301, name="_reserved.md")
    findings = check_template_size(root)
    assert [f.check for f in findings] == ["templates.size-lines"]


def test_template_size_real_repo_count():
    """Ratchet: measured on 2026-12-31 over 101 templates (include_reserved).

    Audit10 #1696: `se-component-requirements` and `se-integration-and-test-manager`
    were slimmed back to <=300 lines; only the documented orchestrator.md cap
    exception remains (was 4 = 3 lines + 1 bytes before the Audit10 fix).
    The pinned count may only shrink; growth is a deliberate diff line.
    """
    findings = check_template_size(ROOT)
    assert len(findings) == 2
    assert sum(1 for f in findings if f.check == "templates.size-lines") == 1
    assert sum(1 for f in findings if f.check == "templates.size-bytes") == 1
