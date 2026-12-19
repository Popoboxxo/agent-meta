"""Red-first regression tests for the #1593/#1594 ``scripts/lib`` batch 2.

One test (or pair) per finding, all non-security, low-risk correctness items:

1. io.write_atomic           — cache invalidation after a successful
                               ``os.replace`` was reported as a write error.
2. skill_channel.yaml_quote  — line breaks/tabs were not escaped, so the value
                               changed (or the YAML broke) on re-read.
3. rebaseline_ceilings       — unchecked ``int()`` of pin/measured values.
4. managed_block             — a second begin/end pair was not detected.
5. knowledge.generate_schema — missing framework template surfaced as a raw
                               ``FileNotFoundError`` traceback.
6. plugins.probe_plugin_availability — ``shutil.which`` got a whole command
                               line instead of the binary name.
7. bootstrap                 — begin marker without end marker silently
                               reported "unchanged" instead of an error.
8. context_profile           — mutable ``sources`` dict inside a frozen
                               dataclass.
9. frontmatter.role_from_platform_file — first prefix match instead of the
                               longest one ("open" vs "opencode").

Every test fails on the pre-fix code and passes afterwards; the adjacent
"still works" assertion pins that the fix did not narrow legitimate behaviour.

Run: python3 -m pytest tests/test_error_handling_1593_1594_lib_batch_2.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import (  # noqa: E402
    context_profile,
    frontmatter,
    knowledge,
    managed_block,
    plugins,
    rebaseline_ceilings,
    skill_channel,
)
from lib import io as io_mod  # noqa: E402
from lib.bootstrap import BootstrapEngine  # noqa: E402
from lib.errors import SyncError  # noqa: E402
from lib.log import SyncLog  # noqa: E402


# ---------------------------------------------------------------------------
# 1. io.write_atomic — cache invalidation must not masquerade as a write error
# ---------------------------------------------------------------------------

def test_write_atomic_cache_failure_does_not_raise(tmp_path, monkeypatch):
    """#1594 (io.py:527): the file is written before the cache call fails."""
    target = tmp_path / "context.yaml"

    def _boom(path):  # noqa: ANN001 - mirrors the replaced signature
        raise RuntimeError("cache invalidation exploded")

    monkeypatch.setattr(io_mod, "invalidate_yaml_cache", _boom)

    io_mod.write_atomic(target, "key: value\n")

    assert target.read_text(encoding="utf-8") == "key: value\n"
    # No temp file left behind, and no bogus "write failed" for a written file.
    assert sorted(p.name for p in tmp_path.iterdir()) == ["context.yaml"]


def test_write_atomic_still_invalidates_cache_on_success(tmp_path, monkeypatch):
    """The patch order (swap first, cache second) must not skip the invalidation."""
    target = tmp_path / "context.yaml"
    seen: list = []

    monkeypatch.setattr(io_mod, "invalidate_yaml_cache", lambda path: seen.append(Path(path)))

    io_mod.write_atomic(target, "key: value\n")

    assert seen == [target]


# ---------------------------------------------------------------------------
# 2. skill_channel.yaml_quote — line breaks and tabs must round-trip
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "raw",
    [
        "line1\nline2",
        "line1\r\nline2",
        'he said "hi"\nand left',
        "tab\tseparated",
        "back\\slash\nnext",
        "- looks like a list item\n- and another",
    ],
)
def test_yaml_quote_roundtrips_special_characters(raw):
    """#1594 (skill_channel.py:53): a raw newline folded away on re-parse."""
    quoted = skill_channel.yaml_quote(raw)

    assert "\n" not in quoted and "\r" not in quoted and "\t" not in quoted
    assert yaml.safe_load(f"description: {quoted}")["description"] == raw


# ---------------------------------------------------------------------------
# 3. rebaseline_ceilings — non-numeric pin/measurement must not abort
# ---------------------------------------------------------------------------

def test_ceiling_block_skips_non_numeric_measurement_with_warning():
    """#1593 (rebaseline_ceilings.py:47): ``int('n/a')`` raised ValueError."""
    with pytest.warns(RuntimeWarning, match="non-numeric"):
        block = rebaseline_ceilings.ceiling_repin_block(
            {"alpha": {"entry-file": {"bytes": "n/a"}}},
            {"alpha": {"entry-file": 400}},
            {},
        )

    assert block == ""


def test_ceiling_block_skips_non_numeric_pin_with_warning():
    """The Ist pin side is hand-edited too — ``None``/unit strings occur."""
    with pytest.warns(RuntimeWarning, match="non-numeric"):
        block = rebaseline_ceilings.ceiling_repin_block(
            {"alpha": {"entry-file": {"bytes": 900}}},
            {"alpha": {"entry-file": "400 B"}},
            {},
        )

    assert block == ""


def test_ceiling_block_still_reports_numeric_drift():
    """Numeric input keeps its exact output (no behaviour narrowing)."""
    block = rebaseline_ceilings.ceiling_repin_block(
        {"alpha": {"entry-file": {"bytes": 900}}},
        {"alpha": {"entry-file": 400}},
        {},
    )

    assert block == "CE full alpha entry-file old=400 new=900"


# ---------------------------------------------------------------------------
# 4. managed_block.replace_block — a second begin/end pair is an error
# ---------------------------------------------------------------------------

def _pair(body: str) -> str:
    return (
        "<!-- agent-meta:managed-begin -->\n"
        f"{body}\n"
        "<!-- agent-meta:managed-end -->"
    )


def test_replace_block_rejects_duplicate_marker_pairs():
    """#1593 (managed_block.py:103): two pairs left a stale duplicate behind."""
    text = _pair("first") + "\n\n" + _pair("second") + "\n"
    new_block = _pair("new")

    with pytest.raises(managed_block.ManagedBlockError, match="duplicate agent-meta:managed-begin"):
        managed_block.replace_block(text, new_block)


def test_replace_block_single_pair_still_replaced():
    """Single-pair and zero-pair inputs keep their documented behaviour."""
    text = "intro\n\n" + _pair("old") + "\n\noutro\n"

    replaced = managed_block.replace_block(text, _pair("new"))

    assert replaced == "intro\n\n" + _pair("new") + "\n\noutro\n"
    assert managed_block.replace_block("no block\n", _pair("new")).startswith(_pair("new"))


# ---------------------------------------------------------------------------
# 5. knowledge.generate_schema — missing template is a SyncError, not a traceback
# ---------------------------------------------------------------------------

def test_generate_schema_missing_template_raises_sync_error(tmp_path):
    """#1593 (knowledge.py:40): raw ``FileNotFoundError`` escaped the sync."""
    with pytest.raises(SyncError, match="knowledge schema template"):
        knowledge.generate_schema("internal-docs", "knowledge", tmp_path)

    assert not (tmp_path / "knowledge").exists()


def test_generate_schema_renders_from_real_template():
    """Legitimate path unchanged: real template still renders."""
    rendered = knowledge.generate_schema("internal-docs", "knowledge", _REPO_ROOT)

    assert "{{KNOWLEDGE_DOMAIN}}" not in rendered
    assert "internal-docs" in rendered


# ---------------------------------------------------------------------------
# 6. plugins.probe_plugin_availability — resolve the binary, not the command line
# ---------------------------------------------------------------------------

def test_probe_command_v_accepts_full_command_line():
    """#1593 (plugins.py:84): ``which('python3 -c pass')`` is always None."""
    probe = {
        "availability-probe": "command-v",
        "connection": {"command": f"{sys.executable} -c pass", "args": []},
    }

    assert plugins.probe_plugin_availability(probe) is True


def test_probe_command_v_rejects_missing_binary():
    probe = {
        "availability-probe": "command-v",
        "binary": "definitely-not-installed-xyz --yes",
    }

    assert plugins.probe_plugin_availability(probe) is False


def test_probe_command_v_bare_binary_name_unchanged():
    probe = {"availability-probe": "command-v", "binary": "python3"}

    assert plugins.probe_plugin_availability(probe) is True


# ---------------------------------------------------------------------------
# 7. bootstrap — incomplete marker pair is an error, not a silent no-op
# ---------------------------------------------------------------------------

_BOOTSTRAP_REGISTRY = """\
bootstrap:
  Fake:
    mechanism: "api-based"
    action: "inject-bootstrap-instructions"
    marker_id: "Fake"
    context_file: "AGENTS.md"
    instructions_mode: "generated"
"""


def _bootstrap_engine(tmp_path: Path) -> tuple[BootstrapEngine, Path, Path]:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "provider-bootstrap.yaml").write_text(_BOOTSTRAP_REGISTRY, encoding="utf-8")
    agents_dir = tmp_path / ".fake" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "developer.md").write_text("---\nname: developer\n---\nbody\n", encoding="utf-8")
    project_root = tmp_path / "project"
    project_root.mkdir()
    return BootstrapEngine(config_dir=config_dir), agents_dir, project_root


def test_bootstrap_begin_without_end_reports_error(tmp_path):
    """#1594 (bootstrap.py:208): regex never matched, status was "unchanged"."""
    engine, agents_dir, project_root = _bootstrap_engine(tmp_path)
    target = project_root / "AGENTS.md"
    target.write_text(
        "intro\n<!-- agent-meta:bootstrap-begin:Fake -->\nold\n", encoding="utf-8"
    )
    log = SyncLog()

    result = engine.run_bootstrap("Fake", agents_dir, project_root, log=log)

    assert result["status"] == "error"
    assert "bootstrap-begin without bootstrap-end" in result["reason"]
    assert target.read_text(encoding="utf-8").endswith("old\n")
    assert any("bootstrap-begin without bootstrap-end" in w for w in log.warnings)


def test_bootstrap_end_without_begin_reports_error(tmp_path):
    """The mirrored half: an end marker alone is just as unusable."""
    engine, agents_dir, project_root = _bootstrap_engine(tmp_path)
    target = project_root / "AGENTS.md"
    target.write_text(
        "intro\n<!-- agent-meta:bootstrap-end:Fake -->\n", encoding="utf-8"
    )

    result = engine.run_bootstrap("Fake", agents_dir, project_root)

    assert result["status"] == "error"
    assert "bootstrap-end without bootstrap-begin" in result["reason"]


def test_bootstrap_complete_markers_still_replaced(tmp_path):
    """Legitimate path unchanged: one complete pair is replaced in place."""
    engine, agents_dir, project_root = _bootstrap_engine(tmp_path)
    target = project_root / "AGENTS.md"
    target.write_text(
        "intro\n<!-- agent-meta:bootstrap-begin:Fake -->\nold\n"
        "<!-- agent-meta:bootstrap-end:Fake -->\noutro\n",
        encoding="utf-8",
    )

    result = engine.run_bootstrap("Fake", agents_dir, project_root)

    assert result["status"] == "success"
    text = target.read_text(encoding="utf-8")
    assert text.startswith("intro\n<!-- agent-meta:bootstrap-begin:Fake -->\n")
    assert "developer.md" in text
    assert text.endswith("outro\n")
    assert text.count("bootstrap-begin:Fake") == 1


# ---------------------------------------------------------------------------
# 8. context_profile — frozen dataclass must freeze its mapping field too
# ---------------------------------------------------------------------------

def test_resolved_context_profile_sources_are_read_only():
    """#1594 (context_profile.py:54): ``frozen=True`` did not protect the dict."""
    resolved = context_profile.resolve_context_profile({}, "claude")

    with pytest.raises(TypeError):
        resolved.sources["profile"] = "compact"  # type: ignore[index]

    assert resolved.sources["profile"] == "default"
    assert isinstance(resolved.sources, dict) is False


def test_resolved_context_profile_sources_equal_and_convertible():
    """Read-side compatibility: compare/dict()/lookup keep working."""
    first = context_profile.resolve_context_profile({"context-profile": "compact"}, "gemini")
    second = context_profile.resolve_context_profile({"context-profile": "compact"}, "gemini")

    assert first == second
    assert dict(first.sources) == {
        "profile": "profile",
        "context_file_mode": "profile",
        "rules_preset": "default",
    }


# ---------------------------------------------------------------------------
# 9. frontmatter.role_from_platform_file — longest platform prefix wins
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("platforms", [["hacs", "hacs-ext"], ["hacs-ext", "hacs"]])
def test_role_from_platform_file_uses_longest_prefix(platforms):
    """#1594 (frontmatter.py:501): first list match, not the longest one.

    ``hacs-ext-developer.md`` resolved to ``ext-developer`` when the shorter
    platform ``hacs`` came first. (``opencode-developer.md`` is unaffected:
    ``"open-"`` is not a prefix of it — only dash-prefix-nested platforms such
    as ``hacs``/``hacs-ext`` can collide.)
    """
    assert frontmatter.role_from_platform_file("hacs-ext-developer.md", platforms) == "developer"


def test_role_from_platform_file_keeps_single_prefix_behaviour():
    assert frontmatter.role_from_platform_file("hacs-developer.md", ["hacs"]) == "developer"
    assert frontmatter.role_from_platform_file("developer.md", ["hacs"]) is None
    assert frontmatter.role_from_platform_file("opencode-developer.md", ["opencode"]) == "developer"
