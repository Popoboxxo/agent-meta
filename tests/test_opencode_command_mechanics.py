"""Opt-in OpenCode command frontmatter mechanics (issue #1534).

The documented command fields ``subagent`` and ``model`` (including the
``#variant`` suffix) are written from
``provider-options.<P>.command-frontmatter.<stem>`` only when the provider sets
the matching capability flag. Default off keeps every command byte-identical.

Run: python3 -m pytest tests/test_opencode_command_mechanics.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.commands import (  # noqa: E402
    _apply_command_capability_fields,
    _set_frontmatter_field,
)
from lib.frontmatter import _fm_inner, split_frontmatter  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_COMMAND = "---\ndescription: Review code\n---\n\nReview $ARGUMENTS.\n"

_BOTH_FLAGS = {
    "opencode-command-subagent": True,
    "opencode-command-model-variant": True,
}


def _apply(content: str, entry: dict, caps: dict, stem: str = "review") -> tuple[str, SyncLog]:
    log = SyncLog()
    config = {"provider-options": {"Opencode": {"command-frontmatter": {stem: entry}}}}
    out = _apply_command_capability_fields(
        content, stem, "Opencode", caps, config, log,
    )
    return out, log


def _frontmatter(content: str) -> dict:
    """Parse the frontmatter block the way production does (fence-aware).

    ``content.split("---", 2)`` would mask a missing newline before the closing
    fence (``model: p/m2---`` still parses); ``split_frontmatter`` requires the
    ``\\n---`` boundary, so a glued fence fails the test instead.
    """
    block, _body = split_frontmatter(content)
    assert block, f"no frontmatter block found in {content!r}"
    return yaml.safe_load(_fm_inner(block)) or {}


# ---------------------------------------------------------------------------
# _set_frontmatter_field
# ---------------------------------------------------------------------------


def test_set_frontmatter_field_adds_and_replaces():
    added = _set_frontmatter_field(_COMMAND, "model", "p/m#high")
    assert added == (
        "---\ndescription: Review code\nmodel: p/m#high\n---\n\nReview $ARGUMENTS.\n"
    )
    assert _frontmatter(added) == {
        "description": "Review code", "model": "p/m#high",
    }
    assert added.endswith("\n\nReview $ARGUMENTS.\n")
    replaced = _set_frontmatter_field(added, "model", "p/m2")
    # Exact block: the closing fence keeps its own line (no ``p/m2---``).
    assert replaced == (
        "---\ndescription: Review code\nmodel: p/m2\n---\n\nReview $ARGUMENTS.\n"
    )
    assert _frontmatter(replaced)["model"] == "p/m2"
    assert replaced.count("model:") == 1


def test_set_frontmatter_field_without_frontmatter_is_a_noop():
    assert _set_frontmatter_field("plain prompt\n", "model", "p/m") == "plain prompt\n"


# ---------------------------------------------------------------------------
# capability gate
# ---------------------------------------------------------------------------


def test_default_is_byte_identical():
    out, log = _apply(_COMMAND, {}, {})
    assert out == _COMMAND
    assert log.warnings == []


def test_subagent_opt_in():
    out, log = _apply(_COMMAND, {"subagent": True}, _BOTH_FLAGS)
    assert _frontmatter(out)["subagent"] is True
    assert log.warnings == []


def test_subagent_false_is_explicit():
    out, _ = _apply(_COMMAND, {"subagent": False}, _BOTH_FLAGS)
    assert _frontmatter(out)["subagent"] is False


def test_model_variant_opt_in():
    out, log = _apply(_COMMAND, {"model": "opencode-go/kimi-k3#high"}, _BOTH_FLAGS)
    assert _frontmatter(out)["model"] == "opencode-go/kimi-k3#high"
    assert log.warnings == []


def test_flag_off_warns_and_leaves_the_command_unchanged():
    out, log = _apply(_COMMAND, {"subagent": True, "model": "p/m#high"}, {})
    assert out == _COMMAND
    assert len(log.warnings) == 2
    assert all("opencode-command-" in warning for warning in log.warnings)


def test_non_bool_flag_value_never_enables():
    out, _ = _apply(
        _COMMAND, {"subagent": True},
        {"opencode-command-subagent": "true"},
    )
    assert out == _COMMAND


def test_invalid_values_warn_and_are_skipped():
    out, log = _apply(
        _COMMAND,
        {"subagent": "yes", "model": "two tokens"},
        _BOTH_FLAGS,
    )
    assert out == _COMMAND
    assert len(log.warnings) == 2


def test_command_without_frontmatter_warns():
    out, log = _apply("plain prompt\n", {"subagent": True}, _BOTH_FLAGS)
    assert out == "plain prompt\n"
    assert len(log.warnings) == 1
    assert "no frontmatter" in log.warnings[0]


# ---------------------------------------------------------------------------
# end-to-end through the commands writer
# ---------------------------------------------------------------------------


class _AllActive:
    def all_active(self, roles):
        return True

    def has(self, role):
        return True


def test_sync_commands_end_to_end(tmp_path):
    """The writer applies the opt-in fields from the capability data."""
    from lib.commands import sync_commands_for_provider

    agent_meta_root = tmp_path / "agent-meta"
    (agent_meta_root / "commands" / "1-generic").mkdir(parents=True)
    (agent_meta_root / "commands" / "1-generic" / "review.md").write_text(
        "---\ndescription: Review\n---\n\nReview $ARGUMENTS.\n", encoding="utf-8",
    )
    (agent_meta_root / "config").mkdir()
    (agent_meta_root / "config" / "provider-capabilities.yaml").write_text(
        yaml.safe_dump({"capabilities": {"Opencode": {**_BOTH_FLAGS, "commands": True}}}),
        encoding="utf-8",
    )
    project_root = tmp_path / "project"
    config = {"platforms": [], "provider-options": {"Opencode": {
        "command-frontmatter": {
            "review": {"subagent": True, "model": "opencode-go/kimi-k3#high"},
        },
    }}}
    provider_config = {"Opencode": {
        "commands_dir": ".opencode/commands",
        "commands_ext": ".md",
        "commands_format": "markdown",
    }}
    sync_commands_for_provider(
        agent_meta_root, project_root, config, SyncLog(), dry_run=False,
        provider="Opencode", provider_config=provider_config, variables={},
        active_set=_AllActive(),
    )
    generated = project_root / ".opencode" / "commands" / "review.md"
    fm = _frontmatter(generated.read_text(encoding="utf-8"))
    assert fm["subagent"] is True
    assert fm["model"] == "opencode-go/kimi-k3#high"
