"""Issue #1760 — compact Gemini bootstrap follows ``context-profile: compact``.

Acceptance criteria:

1. With ``context-profile: compact`` the Gemini bootstrap block no longer
   dominates ``AGENTS.md`` (measurable size reduction), even when the explicit
   ``context_file.mode: full`` keeps the entry file itself dense.
2. Registration behavior (which roles exist and how they are registered)
   remains complete and unambiguous.
3. The full profile render stays byte-identical unless opted in.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.agent_sync import (  # noqa: E402
    _bootstrap_compact_enabled,
    _run_provider_bootstrap,
)
from lib.bootstrap import BootstrapEngine  # noqa: E402
from lib.log import SyncLog  # noqa: E402


def _write_agents(project: Path, count: int = 58) -> Path:
    agents_dir = project / ".gemini" / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    names = ["orchestrator", "developer"] + [f"role-{i:02d}" for i in range(count - 2)]
    for name in sorted(names):
        (agents_dir / f"{name}.md").write_text(
            f"---\ndescription: {name}\n---\nbody\n", encoding="utf-8"
        )
    return agents_dir


def _project(tmp_path: Path, name: str) -> Path:
    project = tmp_path / name
    project.mkdir()
    (project / "AGENTS.md").write_text("# Project\n", encoding="utf-8")
    return project


def _inject(project: Path, config: dict | None, provider: str = "Gemini") -> str:
    agents_dir = _write_agents(project)
    _run_provider_bootstrap(
        provider,
        {"context_file": "AGENTS.md", "agents_dir": ".gemini/agents"},
        agents_dir,
        project,
        {},
        REPO_ROOT,
        dry_run=False,
        log=SyncLog(),
        config=config,
    )
    return (project / "AGENTS.md").read_text(encoding="utf-8")


def _block(text: str, provider: str = "Gemini") -> str:
    begin = f"<!-- agent-meta:bootstrap-begin:{provider} -->"
    end = f"<!-- agent-meta:bootstrap-end:{provider} -->"
    start = text.index(begin)
    stop = text.index(end) + len(end)
    return text[start:stop]


# --- AC1: compact profile reduces the block (also with explicit mode full) --


def test_compact_profile_shrinks_bootstrap_block_with_explicit_mode_full(tmp_path):
    full = _inject(_project(tmp_path, "full"), {"ai-providers": ["Gemini"]})
    compact_config = {
        "ai-providers": ["Gemini"],
        "context-profile": "compact",
        "context_file": {"mode": "full"},
    }
    compact = _inject(_project(tmp_path, "compact"), compact_config)

    full_block = _block(full)
    compact_block = _block(compact)

    # Measurable reduction: ~58-role enumeration (2 lines per role) collapses
    # to the 9-line discovery instruction.
    assert len(compact_block) < len(full_block) * 0.25
    assert len(compact_block.splitlines()) <= 12
    assert "define_subagent(name=" not in compact_block
    assert "→ registriere als" not in compact_block


# --- AC2: registration stays complete and unambiguous ----------------------


def test_compact_block_keeps_complete_unambiguous_registration(tmp_path):
    compact_config = {
        "ai-providers": ["Gemini"],
        "context-profile": "compact",
        "context_file": {"mode": "full"},
    }
    block = _block(_inject(_project(tmp_path, "compact"), compact_config))

    # Which roles exist: every .md file in the provider agents directory.
    assert "Lies alle `.md`-Dateien in `.gemini/agents`" in block
    # How they are registered: filename without .md, via define_subagent.
    assert "unter seinem Dateinamen (ohne `.md`) via `define_subagent`" in block
    assert "Erst danach: Bearbeite User-Anfragen" in block
    assert "NICHT in der Runtime" in block


# --- AC3: full profile stays byte-identical unless opted in ----------------


def test_full_profile_default_and_explicit_render_byte_identical(tmp_path):
    default = _inject(_project(tmp_path, "default"), {"ai-providers": ["Gemini"]})
    explicit_full = _inject(
        _project(tmp_path, "explicit"),
        {"ai-providers": ["Gemini"], "context-profile": "full"},
    )
    assert default == explicit_full

    project = _project(tmp_path, "engine")
    agents_dir = _write_agents(project)
    engine_text = BootstrapEngine(config_dir=REPO_ROOT / "config") \
        .generate_gemini_bootstrap_instructions(
            agents_dir, compact=False, agents_label=".gemini/agents"
        )
    engine_block = (
        "<!-- agent-meta:bootstrap-begin:Gemini -->\n"
        + engine_text
        + "\n<!-- agent-meta:bootstrap-end:Gemini -->"
    )
    assert _block(default) == engine_block
    # Full form keeps the explicit per-role enumeration.
    assert "- `orchestrator.md` → registriere als `orchestrator`" in engine_block
    assert 'define_subagent(name="orchestrator", ...)' in engine_block


# --- resolver / provider-agnostic gating -----------------------------------


_PROVIDER_CONFIG = {
    "Gemini": {"context_file": "AGENTS.md"},
    "Opencode": {"context_file": "AGENTS.md"},
}


def test_compact_enabled_by_profile_even_with_mode_full():
    config = {
        "ai-providers": ["Gemini", "Opencode"],
        "context-profile": "compact",
        "context_file": {"mode": "full"},
    }
    assert _bootstrap_compact_enabled("Gemini", {}, config, _PROVIDER_CONFIG)


def test_compact_disabled_for_full_profile():
    config = {"ai-providers": ["Gemini"], "context-profile": "full"}
    assert not _bootstrap_compact_enabled("Gemini", {}, config, _PROVIDER_CONFIG)


def test_compact_enabled_by_explicit_mode_compact_legacy():
    config = {
        "ai-providers": ["Gemini"],
        "context-profile": "full",
        "context_file": {"mode": "compact"},
    }
    assert _bootstrap_compact_enabled("Gemini", {}, config, _PROVIDER_CONFIG)


def test_compact_respects_shared_file_downgrade():
    config = {
        "ai-providers": ["Gemini", "Opencode"],
        "context-profile": "compact",
        "provider-overrides": {"Opencode": {"context-profile": "full"}},
    }
    assert not _bootstrap_compact_enabled("Gemini", {}, config, _PROVIDER_CONFIG)


def test_compact_fallback_without_config_reads_provider_variables():
    variables = {
        "_PROVIDER_CONTEXT_PROFILE_VARS": {
            "Gemini": {"CONTEXT_PROFILE_COMPACT": "true"},
        },
        "COMPACT_MODE": "false",
    }
    assert _bootstrap_compact_enabled("Gemini", variables, None, None)
    assert not _bootstrap_compact_enabled(
        "Gemini", {"COMPACT_MODE": "false"}, None, None
    )
