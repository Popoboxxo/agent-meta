"""``orchestrator.checkpointing`` gating (issue #743).

Before #743 the flag was a no-op: ``{{CHECKPOINTING_BLOCK}}`` was orphaned and
§9 hard-coded the checkpoint instructions unconditionally. These tests pin the
consumer-visible behavior end-to-end: ``checkpointing: true`` renders the
checkpoint/live-progress documentation, ``false`` suppresses it.

The render path mirrors the real pipeline: ``substitute`` -> PAL
(``DelegationSyntaxEngine.apply``) -> ``strip_inactive_conditional_blocks``.
The PAL pass must run before the strip, exactly like ``agent_sync``
(issue #277), because the checkpointing snippet nests ``{{#if PAL_*}}``
blocks inside ``{{#if CHECKPOINTING_ENABLED}}`` and the regex-based strip
cannot resolve nested conditionals on its own.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.config import build_variables  # noqa: E402
from lib.delegation_syntax import DelegationSyntaxEngine  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.variables import strip_inactive_conditional_blocks, substitute  # noqa: E402

_PROVIDERS = ("Claude", "Opencode")


def _render_orchestrator(
    checkpointing: bool, provider: str = "Claude"
) -> tuple[dict, str]:
    config = {
        "project": {"name": "t", "prefix": "t"},
        "ai-providers": [provider],
        "roles": ["orchestrator"],
        "orchestrator": {"checkpointing": checkpointing},
    }
    variables, _ = build_variables(config, _REPO_ROOT)
    template = (_REPO_ROOT / "agents" / "1-generic" / "orchestrator.md").read_text(encoding="utf-8")
    log = SyncLog()
    rendered = substitute(template, variables, "orchestrator.md", log)
    pal_engine = DelegationSyntaxEngine(config_dir=_REPO_ROOT / "config")
    rendered = pal_engine.apply(rendered, provider)
    rendered = strip_inactive_conditional_blocks(rendered, variables)
    return variables, rendered


@pytest.mark.parametrize("provider", _PROVIDERS)
def test_checkpointing_true_renders_block(provider: str):
    variables, rendered = _render_orchestrator(True, provider)
    assert variables["CHECKPOINTING_ENABLED"] == "true"
    assert ".meta-viz/checkpoints/" in rendered
    assert ".meta-viz/progress/current.md" in rendered
    # The wrapper itself must be consumed, not left in the output.
    assert "{{#if CHECKPOINTING_ENABLED}}" not in rendered
    assert "{{CHECKPOINTING_BLOCK}}" not in rendered

    # Auto-hook writer (#1743): no manual/prompt write instructions remain.
    assert "subagent-checkpoint" in rendered
    assert "record_checkpoint()" in rendered
    assert "does not write checkpoints manually" in rendered
    assert "Checkpoint after >5 steps" not in rendered
    assert "Exactly two writers" not in rendered
    # Standing production CLI path remains documented.
    assert "sync.py --checkpoint" in rendered

    if provider == "Opencode":
        # The expanded progress-report variant is Opencode-only.
        assert "--progress-report" in rendered
    else:
        assert "--progress-report" not in rendered


@pytest.mark.parametrize("provider", _PROVIDERS)
def test_checkpointing_false_suppresses_block(provider: str):
    variables, rendered = _render_orchestrator(False, provider)
    assert variables["CHECKPOINTING_ENABLED"] == "false"
    assert ".meta-viz/checkpoint-" not in rendered
    assert ".meta-viz/progress/current.md" not in rendered
    assert "{{#if CHECKPOINTING_ENABLED}}" not in rendered
    assert "{{CHECKPOINTING_BLOCK}}" not in rendered


@pytest.mark.parametrize("provider", _PROVIDERS)
def test_checkpointing_block_and_control_differ(provider: str):
    """Consumer-visible difference: true vs false produce different agent text."""
    _, enabled = _render_orchestrator(True, provider)
    _, disabled = _render_orchestrator(False, provider)
    assert enabled != disabled
