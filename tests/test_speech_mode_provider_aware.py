"""Regression tests: ``speech-mode`` must reach every provider channel.

The bug: sync_speech_mode() was hardcoded to the Claude rules dir and only
called for providers with ``has_rules: true``. Embed-only providers (OpenCode,
mammouth, ...) load rules from the managed block of their ``context_file``
(AGENTS.md) and silently ignored the configured communication style.

Contracts covered here:
  (a) native-rules provider (Claude) -> <rules_dir>/speech-mode.md
  (b) native-rules provider (Gemini) -> <rules_dir>/speech-mode.md
  (c) embed-only provider (Opencode) -> speech content inside the AGENTS.md
      managed block, and NO stray native rules file
  (d) 'full' removes the rule file AND the embedded variant
  (e) repeated syncs are idempotent (no duplication, identical managed block)
"""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def env():
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from lib.config import build_variables, load_config
    from lib.context import _build_managed_block, sync_context_for_provider
    from lib.log import SyncLog
    from lib.providers import load_providers_config
    from lib.rules import sync_speech_mode

    config = load_config(REPO_ROOT / ".meta-config" / "project.yaml")
    variables, _ = build_variables(config, REPO_ROOT)
    variables.setdefault("PIPELINE_DETAILS_DIR", ".opencode/pipeline-details")
    return {
        "config": config,
        "variables": variables,
        "provider_config": load_providers_config(REPO_ROOT),
        "build_block": _build_managed_block,
        "sync_context": sync_context_for_provider,
        "sync_speech": sync_speech_mode,
        "log": SyncLog(),
    }


def _cfg(env, mode: str) -> dict:
    cfg = dict(env["config"])
    cfg["speech-mode"] = mode
    return cfg


def _block(env, mode: str, tmp_path: Path, provider: str = "Opencode") -> str:
    return env["build_block"](
        REPO_ROOT, _cfg(env, mode), env["variables"], env["log"],
        provider=provider, provider_config=env["provider_config"],
        project_root=tmp_path,
    )


# ---------------------------------------------------------------------------
# (a) + (b): native-rules providers keep the historic file channel.
# NOTE: in beta.1 Gemini had has_rules: true and carried the rule file; since
# beta.8 Gemini is embed-only (has_rules: false, context_file: AGENTS.md), so
# the second native-channel case uses Continue. Both behaviors are asserted.
# ---------------------------------------------------------------------------
def test_caveman_claude_writes_claude_rules_file(env, tmp_path):
    env["sync_speech"](
        REPO_ROOT, tmp_path, _cfg(env, "caveman"), env["log"], False,
        rules_dir=".claude/rules", provider="Claude",
        provider_config=env["provider_config"],
    )
    rule = tmp_path / ".claude" / "rules" / "speech-mode.md"
    assert rule.exists(), "Claude: speech-mode.md missing from .claude/rules"
    assert "Kommunikationsstil: Caveman" in rule.read_text(encoding="utf-8")


def test_caveman_continue_writes_its_rules_file(env, tmp_path):
    env["sync_speech"](
        REPO_ROOT, tmp_path, _cfg(env, "caveman"), env["log"], False,
        rules_dir=".continue/rules", provider="Continue",
        provider_config=env["provider_config"],
    )
    rule = tmp_path / ".continue" / "rules" / "speech-mode.md"
    assert rule.exists(), "Continue: speech-mode.md missing from .continue/rules"
    assert "Kommunikationsstil: Caveman" in rule.read_text(encoding="utf-8")


def test_caveman_gemini_embeds_in_shared_agents_md(env, tmp_path):
    # beta.8: Gemini has_rules: false and shares AGENTS.md with Opencode —
    # the rule belongs in the managed block, not in a native rules file.
    assert "Kommunikationsstil: Caveman" in _block(env, "caveman", tmp_path, "Gemini")
    env["sync_speech"](
        REPO_ROOT, tmp_path, _cfg(env, "caveman"), env["log"], False,
        rules_dir=".gemini/rules", provider="Gemini",
        provider_config=env["provider_config"],
    )
    assert not (tmp_path / ".gemini" / "rules" / "speech-mode.md").exists()


# ---------------------------------------------------------------------------
# (c): embed-only provider gets the rule in the managed block, not a file
# ---------------------------------------------------------------------------
def test_caveman_opencode_embeds_in_managed_block(env, tmp_path):
    assert "Kommunikationsstil: Caveman" in _block(env, "caveman", tmp_path)


def test_caveman_opencode_writes_no_native_rules_file(env, tmp_path):
    # Routed through the same entry point as every other provider (production
    # calls it for ALL providers now) — but must be a no-op on the file channel.
    env["sync_speech"](
        REPO_ROOT, tmp_path, _cfg(env, "caveman"), env["log"], False,
        provider="Opencode", provider_config=env["provider_config"],
    )
    assert not (tmp_path / ".claude" / "rules" / "speech-mode.md").exists()
    assert not (tmp_path / ".opencode" / "rules" / "speech-mode.md").exists()


def test_caveman_opencode_full_pipeline_writes_agents_md(env, tmp_path):
    env["sync_context"](
        REPO_ROOT, tmp_path, _cfg(env, "caveman"), env["variables"], env["log"],
        False, "Opencode", env["provider_config"],
    )
    agents = tmp_path / "AGENTS.md"
    assert agents.exists()
    assert "Kommunikationsstil: Caveman" in agents.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# (d): 'full' clears both channels
# ---------------------------------------------------------------------------
def test_full_removes_native_rule_file_and_index_entry(env, tmp_path):
    rules_dir = tmp_path / ".claude" / "rules"
    rules_dir.mkdir(parents=True)
    rule = rules_dir / "speech-mode.md"
    rule.write_text("stale caveman rule", encoding="utf-8")
    index = rules_dir / ".agent-meta-managed"
    index.write_text("speech-mode.md\nbranch-guard.md\n", encoding="utf-8")

    env["sync_speech"](
        REPO_ROOT, tmp_path, _cfg(env, "full"), env["log"], False,
        rules_dir=".claude/rules", provider="Claude",
        provider_config=env["provider_config"],
    )

    assert not rule.exists(), "'full' must delete the native speech rule file"
    remaining = index.read_text(encoding="utf-8").splitlines()
    assert "speech-mode.md" not in remaining
    assert "branch-guard.md" in remaining, "unrelated managed entries must survive"


def test_full_removes_embedded_rule_from_agents_md(env, tmp_path):
    cfg = _cfg(env, "caveman")
    env["sync_context"](
        REPO_ROOT, tmp_path, cfg, env["variables"], env["log"], False,
        "Opencode", env["provider_config"],
    )
    agents = tmp_path / "AGENTS.md"
    assert "Kommunikationsstil: Caveman" in agents.read_text(encoding="utf-8")

    env["sync_context"](
        REPO_ROOT, tmp_path, _cfg(env, "full"), env["variables"], env["log"], False,
        "Opencode", env["provider_config"],
    )
    assert "Kommunikationsstil: Caveman" not in agents.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# (e): idempotency
# ---------------------------------------------------------------------------
def test_idempotent_native_rule_file(env, tmp_path):
    for _ in range(3):
        env["sync_speech"](
            REPO_ROOT, tmp_path, _cfg(env, "caveman"), env["log"], False,
            rules_dir=".claude/rules", provider="Claude",
            provider_config=env["provider_config"],
        )
    rule = (tmp_path / ".claude" / "rules" / "speech-mode.md").read_text(encoding="utf-8")
    assert rule.count("Kommunikationsstil: Caveman") == 1
    index = (tmp_path / ".claude" / "rules" / ".agent-meta-managed").read_text(
        encoding="utf-8"
    ).splitlines()
    assert index.count("speech-mode.md") == 1


def test_idempotent_embedded_block(env, tmp_path):
    b1 = _block(env, "caveman", tmp_path)
    b2 = _block(env, "caveman", tmp_path)
    assert b1 == b2
    assert b1.count("Kommunikationsstil: Caveman") == 1


def test_full_then_caveman_then_full_is_stable(env, tmp_path):
    assert "Kommunikationsstil: Caveman" not in _block(env, "full", tmp_path)
    assert "Kommunikationsstil: Caveman" in _block(env, "caveman", tmp_path)
    assert "Kommunikationsstil: Caveman" not in _block(env, "full", tmp_path)
