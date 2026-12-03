"""Tests for the automatic agent-memory keep entry (issue #1420 13b).

With ``memory: project`` agents, ``.claude/agent-memory/`` must stay
versionable even under ``gitignore.ignore-provider-dirs`` — it is added to
``gitignore.keep`` automatically. Projects without ``memory: project`` keep an
unchanged managed block.

Run: python3 -m pytest tests/test_gitignore_agent_memory.py -q
"""

import subprocess
import sys
from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.context import ensure_gitignore_entries  # noqa: E402
from lib.gitignore import (  # noqa: E402
    AGENT_MEMORY_KEEP_PATH,
    compute_base_gitignore_entries,
    project_memory_in_use,
    with_agent_memory_keep,
)
from lib.log import SyncLog  # noqa: E402

_PROVIDERS = yaml.safe_load(
    (_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8")
)["providers"]


def _cfg(**extra) -> dict:
    return {"ignore-provider-dirs": True, **extra}


def _entries(gitignore_cfg: dict) -> list[str]:
    return compute_base_gitignore_entries(["Claude"], _PROVIDERS, gitignore_cfg)


def test_helper_adds_agent_memory_to_keep_when_project_memory_used():
    cfg = with_agent_memory_keep(_cfg(keep=[".claude/3-project/"]), True)
    assert cfg["keep"] == [".claude/3-project/", AGENT_MEMORY_KEEP_PATH]


def test_helper_is_idempotent_and_does_not_mutate_input():
    original = _cfg(keep=[AGENT_MEMORY_KEEP_PATH])
    cfg = with_agent_memory_keep(original, True)
    assert cfg["keep"] == [AGENT_MEMORY_KEEP_PATH]
    src = _cfg()
    with_agent_memory_keep(src, True)
    assert "keep" not in src


def test_helper_without_project_memory_returns_config_unchanged():
    """AC-1420-4: no `memory: project` -> block input byte-identical."""
    src = _cfg(keep=[".claude/3-project/"])
    assert with_agent_memory_keep(src, False) == src
    assert _entries(with_agent_memory_keep(_cfg(), False)) == _entries(_cfg())


def test_agent_memory_reincluded_in_managed_block():
    entries = _entries(with_agent_memory_keep(_cfg(), True))
    assert "/.claude/*" in entries
    assert "!/.claude/agent-memory/" in entries


def test_project_memory_in_use_follows_resolved_scope():
    on = {"roles": ["developer"], "memory-overrides": {"developer": "project"}}
    off = {"roles": ["developer"], "memory-overrides": {"developer": "user"}}
    killed = {"roles": ["developer"], "memory": {"enabled": False},
              "memory-overrides": {"developer": "project"}}
    assert project_memory_in_use(_REPO_ROOT, on) is True
    assert project_memory_in_use(_REPO_ROOT, off) is False
    assert project_memory_in_use(_REPO_ROOT, killed) is False


def _check_ignore_rc(repo: Path, rel: str) -> int:
    return subprocess.run(
        ["git", "check-ignore", "-q", rel], cwd=repo, capture_output=True, check=False
    ).returncode


def test_end_to_end_git_check_ignore_with_project_memory(tmp_path):
    """AC-1420-3: memory file tracked (rc=1), generated/local paths ignored (rc=0)."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    entries = _entries(with_agent_memory_keep(_cfg(), True))
    ensure_gitignore_entries(tmp_path, SyncLog(), dry_run=False, exact_entries=entries)
    for sub in (".claude/agent-memory/developer", ".claude/agents",
                ".claude/agent-memory-local/developer"):
        (tmp_path / sub).mkdir(parents=True, exist_ok=True)
    for rel in (".claude/agent-memory/developer/MEMORY.md", ".claude/agents/x.md",
                ".claude/settings.json", ".claude/agent-memory-local/developer/MEMORY.md"):
        (tmp_path / rel).write_text("x", encoding="utf-8")

    assert _check_ignore_rc(tmp_path, ".claude/agent-memory/developer/MEMORY.md") == 1
    assert _check_ignore_rc(tmp_path, ".claude/agents/x.md") == 0
    assert _check_ignore_rc(tmp_path, ".claude/settings.json") == 0
    assert _check_ignore_rc(tmp_path, ".claude/agent-memory-local/developer/MEMORY.md") == 0


def _run_claude_base_stage(project_root: Path, config: dict):
    """Run the real sync_pipeline stage 3 against a tmp project (dry-run)."""
    import argparse

    from lib.sync_pipeline import _sync_stage_claude_base

    return _sync_stage_claude_base(
        _REPO_ROOT, project_root, config, _PROVIDERS, ["Claude"], {},
        argparse.Namespace(dry_run=True), SyncLog(),
    )


def test_pipeline_stage_reincludes_agent_memory_with_project_memory(tmp_path):
    """Wiring guard: reverting the sync_pipeline call turns this red."""
    config = {
        "platforms": [], "roles": ["developer"],
        "memory-overrides": {"developer": "project"},
        "gitignore": {"ignore-provider-dirs": True},
    }
    _, gitignore_cfg, entries, _ = _run_claude_base_stage(tmp_path, config)
    assert AGENT_MEMORY_KEEP_PATH in gitignore_cfg["keep"]
    assert "!/.claude/agent-memory/" in entries
    assert "gitignore" in config and "keep" not in config["gitignore"]


def test_pipeline_stage_unchanged_without_project_memory(tmp_path):
    config = {
        "platforms": [], "roles": ["developer"],
        "memory-overrides": {"developer": "user"},
        "gitignore": {"ignore-provider-dirs": True},
    }
    _, gitignore_cfg, entries, _ = _run_claude_base_stage(tmp_path, config)
    assert "keep" not in gitignore_cfg
    assert "!/.claude/agent-memory/" not in entries


def test_repo_gitignore_does_not_shadow_agent_memory_keep_path():
    """Self-host pin (CI P0 `gitignore-keep`): no legacy rule in the repo's own
    .gitignore may shadow the managed `!/.claude/agent-memory/` re-include.

    Read-only: `git check-ignore --no-index` evaluates the tracked .gitignore
    without touching the index or the working tree.
    """
    probe = f"{AGENT_MEMORY_KEEP_PATH}__agent_meta_keep_probe__.md"
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", "-v", probe],
        cwd=_REPO_ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 1, (
        f"{probe} is ignored by {result.stdout.strip()!r} -- a legacy rule "
        "outside the agent-meta managed block shadows the keep path"
    )
