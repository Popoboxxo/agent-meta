"""Issue #1695: narrow sanctioned managed-block regeneration + drift gate.

With >=2 providers provider isolation can deny Claude write access to
``**/AGENTS.md``. Generated context files still contain derived values from
``.meta-config/project.yaml`` inside the agent-meta managed block. These tests
pin the narrow path:

* ``--check-managed-blocks`` is a read-only drift gate (exit 1 on stale block);
* ``--regenerate-managed-blocks`` rewrites ONLY the managed block in existing
  generated context files, from current source variables/config/templates;
* bytes outside the markers and unrelated files are preserved byte-for-byte;
* files without a complete marker or missing files are never created/overwritten;
* no arbitrary path/content CLI arguments exist.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.active_set import compute_active_set  # noqa: E402
from lib.config import build_variables, load_effective_config  # noqa: E402
from lib.context import _build_managed_block, render_managed_block_for_provider  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.managed_block import MANAGED_BLOCK_RE  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402

_BEGIN = "<!-- agent-meta:managed-begin -->"
_END = "<!-- agent-meta:managed-end -->"
_OLD_LANG = "OldLang1695"
_NEW_LANG = "NewLang1695"
_SENTINEL_HEADER = "# Hand-written header sentinel\n\nKEEP_HEADER_BYTES_1695\n\n"
_SENTINEL_FOOTER = "\n\nKEEP_FOOTER_BYTES_1695\n## Eigene Notizen\nkeep me\n"


def _write_config(project_root: Path, code_language: str) -> Path:
    source = (REPO_ROOT / ".meta-config" / "project.yaml").read_text(encoding="utf-8")
    updated, count = re.subn(
        r"(?m)^  CODE_LANGUAGE: .*$",
        f"  CODE_LANGUAGE: {code_language}",
        source,
        count=1,
    )
    assert count == 1, "fixture anchor CODE_LANGUAGE not found in repo config"
    config_dir = project_root / ".meta-config"
    config_dir.mkdir(parents=True, exist_ok=True)
    config_path = config_dir / "project.yaml"
    config_path.write_text(updated, encoding="utf-8")
    return config_path


def _render_old_agents_block(project_root: Path, config_path: Path) -> str:
    """Render the AGENTS.md managed block with the existing full-sync renderer."""
    config = load_effective_config(config_path, local=False, log=SyncLog())
    active_set = compute_active_set(config, REPO_ROOT, project_root, warn_sink=[])
    variables, _ = build_variables(
        config, REPO_ROOT, project_root, active_set=active_set
    )
    provider_config = load_providers_config(REPO_ROOT, config)
    block = _build_managed_block(
        REPO_ROOT, config, variables, SyncLog(),
        provider="Opencode", provider_config=provider_config,
        project_root=project_root, target_name="AGENTS.md",
        platform_vars=None, active_set=active_set,
    )
    return block.rstrip("\n")


def _seed_project(project_root: Path, code_language: str) -> Path:
    config_path = _write_config(project_root, code_language)
    old_block = _render_old_agents_block(project_root, config_path)
    assert code_language in old_block, "fixture variable must appear in the managed block"
    (project_root / "AGENTS.md").write_text(
        _SENTINEL_HEADER + old_block + _SENTINEL_FOOTER, encoding="utf-8"
    )
    (project_root / "CLAUDE.md").write_text(
        _SENTINEL_HEADER
        + f"{_BEGIN}\nSTALE_CLAUDE_MANAGED_BLOCK_1695\n{_END}"
        + _SENTINEL_FOOTER,
        encoding="utf-8",
    )
    return config_path


def _run_sync(tmp_path: Path, config_path: Path, *flags: str):
    return subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "sync.py"),
         "--config", str(config_path), *flags],
        cwd=str(tmp_path), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=180,
    )


def _managed_block(text: str) -> str:
    match = MANAGED_BLOCK_RE.search(text)
    assert match is not None, "managed block marker missing"
    return match.group(0)


def test_drift_gate_fails_then_regen_fixes_and_passes(tmp_path):
    """AC3: stale variable value -> check fails -> regen updates -> check passes."""
    config_path = _seed_project(tmp_path, _OLD_LANG)

    before_agents = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    before_claude = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    assert _OLD_LANG in _managed_block(before_agents)

    # Source changes in project.yaml: a derived value in the managed block is stale.
    _write_config(tmp_path, _NEW_LANG)

    check = _run_sync(tmp_path, config_path, "--check-managed-blocks")
    assert check.returncode == 1, check.stdout + check.stderr
    assert "AGENTS.md" in check.stderr
    # Read-only: nothing was changed.
    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == before_agents
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8") == before_claude

    regen = _run_sync(tmp_path, config_path, "--regenerate-managed-blocks")
    assert regen.returncode == 0, regen.stdout + regen.stderr

    after_agents = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    after_claude = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    assert _NEW_LANG in _managed_block(after_agents)
    assert _OLD_LANG not in _managed_block(after_agents)
    # Narrow: bytes outside the managed markers are preserved byte-for-byte.
    assert after_agents.startswith(_SENTINEL_HEADER)
    assert after_agents.endswith(_SENTINEL_FOOTER)
    assert after_claude.startswith(_SENTINEL_HEADER)
    assert after_claude.endswith(_SENTINEL_FOOTER)
    assert "STALE_CLAUDE_MANAGED_BLOCK_1695" not in after_claude

    check_after = _run_sync(tmp_path, config_path, "--check-managed-blocks")
    assert check_after.returncode == 0, check_after.stdout + check_after.stderr

    # Idempotent: second regen changes no bytes.
    regen_again = _run_sync(tmp_path, config_path, "--regenerate-managed-blocks")
    assert regen_again.returncode == 0, regen_again.stdout + regen_again.stderr
    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == after_agents
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8") == after_claude


def test_regen_dry_run_writes_nothing(tmp_path):
    config_path = _seed_project(tmp_path, _OLD_LANG)
    _write_config(tmp_path, _NEW_LANG)
    before = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    result = _run_sync(
        tmp_path, config_path, "--dry-run", "--regenerate-managed-blocks"
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == before
    assert "would update managed block: AGENTS.md" in result.stdout


def test_narrowness_preserves_unrelated_files_and_skips_markers(tmp_path):
    """Only existing provider context files with markers are rewritten."""
    config_path = _seed_project(tmp_path, _OLD_LANG)
    _write_config(tmp_path, _NEW_LANG)

    # A generated context file without markers must stay byte-identical.
    no_marker = "# Hand-written, no markers\nKEEP_ME_1695\n"
    (tmp_path / "CLAUDE.md").write_text(no_marker, encoding="utf-8")

    # An unrelated file with valid-looking markers is not a provider target.
    unrelated = tmp_path / "docs" / "notes.md"
    unrelated.parent.mkdir(parents=True)
    unrelated_text = (
        _SENTINEL_HEADER + f"{_BEGIN}\nSTALE_UNRELATED_1695\n{_END}" + _SENTINEL_FOOTER
    )
    unrelated.write_text(unrelated_text, encoding="utf-8")

    # A marker-less AGENTS.md path is skipped, not overwritten or created.
    (tmp_path / "AGENTS.md").unlink()

    regen = _run_sync(tmp_path, config_path, "--regenerate-managed-blocks")
    assert regen.returncode == 0, regen.stdout + regen.stderr
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8") == no_marker
    assert unrelated.read_text(encoding="utf-8") == unrelated_text
    assert not (tmp_path / "AGENTS.md").exists(), "missing file must never be created"


def test_existing_context_file_without_marker_is_skipped(tmp_path):
    config_path = _seed_project(tmp_path, _OLD_LANG)
    _write_config(tmp_path, _NEW_LANG)
    no_marker = "existing content without any markers\n"
    (tmp_path / "AGENTS.md").write_text(no_marker, encoding="utf-8")

    regen = _run_sync(tmp_path, config_path, "--regenerate-managed-blocks")
    assert regen.returncode == 0, regen.stdout + regen.stderr
    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == no_marker
    assert "no complete agent-meta managed block marker" in regen.stdout


def test_cli_rejects_arbitrary_path_or_content_arguments(tmp_path):
    """No CLI surface exists to target arbitrary paths or inject content."""
    config_path = _seed_project(tmp_path, _OLD_LANG)
    target = tmp_path / "docs" / "notes.md"
    target.parent.mkdir(parents=True)
    target.write_text("UNRELATED_1695\n", encoding="utf-8")

    for extra in (
        ("--target", "docs/notes.md"),
        ("--managed-block-content", "INJECTED_1695"),
        ("docs/notes.md",),
    ):
        result = _run_sync(
            tmp_path, config_path, "--regenerate-managed-blocks", *extra
        )
        assert result.returncode == 2, result.stdout + result.stderr
    assert target.read_text(encoding="utf-8") == "UNRELATED_1695\n"


def test_new_modes_are_mutually_exclusive_and_reject_check(tmp_path):
    config_path = _seed_project(tmp_path, _OLD_LANG)
    for flags in (
        ("--regenerate-managed-blocks", "--check-managed-blocks"),
        ("--regenerate-managed-blocks", "--only-variables"),
        ("--check-managed-blocks", "--check"),
    ):
        result = _run_sync(tmp_path, config_path, *flags)
        assert result.returncode == 2, result.stdout + result.stderr


def test_managed_block_modes_reject_other_mode_flags(tmp_path):
    """All other standalone modes conflict instead of silently winning dispatch."""
    config_path = _write_config(tmp_path, _OLD_LANG)
    for flags in (
        ("--regenerate-managed-blocks", "--backup"),
        ("--regenerate-managed-blocks", "--restore", "backup.zip"),
        ("--regenerate-managed-blocks", "--status-artifacts"),
        ("--check-managed-blocks", "--doctor"),
        ("--regenerate-managed-blocks", "--labels"),
        ("--check-managed-blocks", "--init"),
        ("--regenerate-managed-blocks", "--setup"),
    ):
        result = _run_sync(tmp_path, config_path, *flags)
        assert result.returncode == 2, flags + (result.stdout + result.stderr,)


def test_cli_parser_exposes_no_path_or_content_options():
    import sync

    parser = sync._build_arg_parser()
    options = {
        name
        for action in parser._actions
        for name in action.option_strings
    }
    assert "--regenerate-managed-blocks" in options
    assert "--check-managed-blocks" in options
    for flag in options:
        assert "managed-block-content" not in flag
    for action in parser._actions:
        if "--regenerate-managed-blocks" in action.option_strings:
            assert action.nargs == 0, "mode flag must be boolean (no path/content)"


def _write_continue_per_provider_config(
    project_root: Path, project_name: str, code_language: str
) -> Path:
    """Repo config fixture with Continue active and ``per-provider`` topology."""
    source = (REPO_ROOT / ".meta-config" / "project.yaml").read_text(encoding="utf-8")
    updated, count = re.subn(
        r"(?m)^  PROJECT_NAME: .*$",
        f"  PROJECT_NAME: {project_name}",
        source,
        count=1,
    )
    assert count == 1, "fixture anchor PROJECT_NAME not found"
    updated, count = re.subn(
        r"(?m)^  CODE_LANGUAGE: .*$",
        f"  CODE_LANGUAGE: {code_language}",
        updated,
        count=1,
    )
    assert count == 1, "fixture anchor CODE_LANGUAGE not found"
    updated, count = re.subn(
        r"(?m)^ai-providers:\n- Claude\n- Opencode\n- Gemini\n",
        "ai-providers:\n- Claude\n- Opencode\n- Gemini\n- Continue\n",
        updated,
        count=1,
    )
    assert count == 1, "fixture anchor ai-providers not found"
    updated, count = re.subn(
        r"(?m)^context_file:\n",
        "context_file:\n  topology: per-provider\n",
        updated,
        count=1,
    )
    assert count == 1, "fixture anchor context_file not found"
    config_dir = project_root / ".meta-config"
    config_dir.mkdir(parents=True, exist_ok=True)
    config_path = config_dir / "project.yaml"
    config_path.write_text(updated, encoding="utf-8")
    return config_path


def _render_provider_block(
    project_root: Path,
    config_path: Path,
    provider: str,
    target_name: str,
) -> str:
    config = load_effective_config(config_path, local=False, log=SyncLog())
    active_set = compute_active_set(config, REPO_ROOT, project_root, warn_sink=[])
    variables, _ = build_variables(
        config, REPO_ROOT, project_root, active_set=active_set
    )
    provider_config = load_providers_config(REPO_ROOT, config)
    block = render_managed_block_for_provider(
        REPO_ROOT, project_root, config, variables, SyncLog(),
        provider, provider_config, target_name=target_name,
        platform_vars=None, active_set=active_set,
    )
    assert block is not None, f"provider {provider} has no managed block"
    return block.rstrip("\n")


def test_continue_per_provider_regen_and_drift_gate(tmp_path):
    """F2: Continue keeps its own context_file under ``per-provider`` topology.

    The full-sync Continue strategy ignores ``target_name`` and always writes
    ``pc['context_file']`` (``.continue/rules/project-context.md``). Narrow
    regeneration and the drift gate must resolve the same target instead of
    folding Continue into the shared core ``AGENTS.md``.
    """
    old_name = "agent-meta-old1695"
    new_name = "agent-meta-new1695"
    continue_rel = ".continue/rules/project-context.md"
    config_path = _write_continue_per_provider_config(tmp_path, old_name, _OLD_LANG)

    old_continue_block = _render_provider_block(
        tmp_path, config_path, "Continue", continue_rel
    )
    assert old_name in old_continue_block
    continue_path = tmp_path / continue_rel
    continue_path.parent.mkdir(parents=True, exist_ok=True)
    continue_path.write_text(
        _SENTINEL_HEADER + old_continue_block + _SENTINEL_FOOTER,
        encoding="utf-8",
    )

    # Source changes; AGENTS.md is rendered fresh (up to date), Continue is stale.
    _write_continue_per_provider_config(tmp_path, new_name, _NEW_LANG)
    new_agents_block = _render_provider_block(
        tmp_path, config_path, "Opencode", "AGENTS.md"
    )
    assert _NEW_LANG in new_agents_block
    agents_path = tmp_path / "AGENTS.md"
    agents_path.write_text(
        _SENTINEL_HEADER + new_agents_block + _SENTINEL_FOOTER,
        encoding="utf-8",
    )

    before_continue = continue_path.read_text(encoding="utf-8")
    before_agents = agents_path.read_text(encoding="utf-8")

    check = _run_sync(tmp_path, config_path, "--check-managed-blocks")
    assert check.returncode == 1, check.stdout + check.stderr
    assert continue_rel in check.stderr, check.stdout + check.stderr
    assert continue_path.read_text(encoding="utf-8") == before_continue
    assert agents_path.read_text(encoding="utf-8") == before_agents

    regen = _run_sync(tmp_path, config_path, "--regenerate-managed-blocks")
    assert regen.returncode == 0, regen.stdout + regen.stderr
    assert f"updated managed block: {continue_rel}" in regen.stdout
    after_continue = continue_path.read_text(encoding="utf-8")
    assert new_name in _managed_block(after_continue)
    assert old_name not in _managed_block(after_continue)
    assert after_continue.startswith(_SENTINEL_HEADER)
    assert after_continue.endswith(_SENTINEL_FOOTER)
    # AGENTS.md was already current and must stay byte-identical.
    assert agents_path.read_text(encoding="utf-8") == before_agents

    check_after = _run_sync(tmp_path, config_path, "--check-managed-blocks")
    assert check_after.returncode == 0, check_after.stdout + check_after.stderr


def _write_antigravity_config(project_root: Path, code_language: str) -> Path:
    """Focused single-provider config with the Gemini antigravity profile."""
    config_dir = project_root / ".meta-config"
    config_dir.mkdir(parents=True, exist_ok=True)
    config_path = config_dir / "project.yaml"
    config_path.write_text(
        "agent-meta-version: 0.101.0\n"
        "ai-providers: [Gemini]\n"
        "provider-options:\n"
        "  Gemini:\n"
        "    surface-profile: antigravity\n"
        "dod-preset: rapid-prototyping\n"
        "roles:\n"
        "- orchestrator\n"
        "- developer\n"
        "- git\n"
        "project:\n"
        "  name: discovery-parity-1695\n"
        "  prefix: dp1695\n"
        "  short: discovery-parity-1695\n"
        "variables:\n"
        "  PROJECT_NAME: discovery-parity-1695\n"
        "  PROJECT_DESCRIPTION: Discovery parity fixture.\n"
        "  PROJECT_GOAL: Prove narrow regen matches full sync.\n"
        f"  CODE_LANGUAGE: {code_language}\n"
        "  GIT_PLATFORM: GitHub\n"
        "  GIT_REMOTE_URL: https://github.com/example/discovery-parity-1695\n"
        "  GIT_MAIN_BRANCH: main\n"
        "rules-preset: default\n"
        "speech-mode: full\n"
        "tier-preset: Normal\n"
        "max-parallel-agents: 2\n"
        "conventions-preset: default\n",
        encoding="utf-8",
    )
    return config_path


def test_agent_discovery_profile_regen_matches_full_sync(tmp_path):
    """The narrow path applies the discovery overlay like full-sync Stage 4."""
    config_path = _write_antigravity_config(tmp_path, _OLD_LANG)

    full = _run_sync(tmp_path, config_path)
    assert full.returncode == 0, full.stdout + full.stderr
    block = _managed_block((tmp_path / "AGENTS.md").read_text(encoding="utf-8"))
    assert ".agents/agents" in block
    assert ".gemini/agents" not in block

    check = _run_sync(tmp_path, config_path, "--check-managed-blocks")
    assert check.returncode == 0, check.stdout + check.stderr
    regen = _run_sync(tmp_path, config_path, "--regenerate-managed-blocks")
    assert regen.returncode == 0, regen.stdout + regen.stderr
    assert "managed block up to date: AGENTS.md" in regen.stdout

    _write_antigravity_config(tmp_path, _NEW_LANG)
    drift = _run_sync(tmp_path, config_path, "--check-managed-blocks")
    assert drift.returncode == 1, drift.stdout + drift.stderr

    regen = _run_sync(tmp_path, config_path, "--regenerate-managed-blocks")
    assert regen.returncode == 0, regen.stdout + regen.stderr
    assert "updated managed block: AGENTS.md" in regen.stdout
    narrow_block = _managed_block((tmp_path / "AGENTS.md").read_text(encoding="utf-8"))
    assert _NEW_LANG in narrow_block
    assert _OLD_LANG not in narrow_block
    assert ".agents/agents" in narrow_block
    assert ".gemini/agents" not in narrow_block

    # A subsequent full sync renders the byte-identical block (convergence).
    full_again = _run_sync(tmp_path, config_path)
    assert full_again.returncode == 0, full_again.stdout + full_again.stderr
    assert _managed_block(
        (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    ) == narrow_block
    check_after = _run_sync(tmp_path, config_path, "--check-managed-blocks")
    assert check_after.returncode == 0, check_after.stdout + check_after.stderr
