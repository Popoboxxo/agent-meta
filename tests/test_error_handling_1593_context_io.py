"""Regression tests for the error-handling cluster #1593 (WP-A).

One test per finding in ``scripts/lib/context.py``, ``scripts/lib/io.py`` and
``scripts/lib/cli_commands.py``. Each test failed before its fix (red) and
passes after it (green); the finding number is in the test docstring.

Run: python3 -m pytest tests/test_error_handling_1593_context_io.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import cli_commands, context as context_mod, io as io_mod  # noqa: E402
from lib import rule_channels, rules  # noqa: E402
from lib.log import SyncLog  # noqa: E402

SyncError = io_mod.SyncError


# ---------------------------------------------------------------------------
# scripts/lib/context.py
# ---------------------------------------------------------------------------

def test_opencode_context_missing_context_file_raises_sync_error(tmp_path):
    """Finding 1 (context.py:1036): missing ``context_file`` -> SyncError.

    A provider config without ``context_file`` and no ``target_name`` must not
    surface as an opaque ``KeyError``.
    """
    with pytest.raises(SyncError, match="context_file"):
        context_mod._sync_opencode_context(
            tmp_path, tmp_path, {}, {}, SyncLog(), True, "P", {"P": {}},
            active_set=None,
        )


def test_continue_context_broken_managed_block_is_not_logged_unchanged(monkeypatch, tmp_path):
    """Finding 2 (context.py:1343): swallowed ManagedBlockError -> no "unchanged".

    The broken marker pair is a real failure: it must stay visible as a
    warning/skip, never as a success-looking ``note_unchanged`` entry.
    """
    monkeypatch.setattr(
        context_mod, "_position_aware_agent_hints",
        lambda *args, **kwargs: {"AGENT_HINTS": "", "AGENT_HINTS_CLAUDE": ""},
    )
    ctx_path = tmp_path / "project-context.md"
    ctx_path.write_text(
        "# context\n\n<!-- agent-meta:managed-begin -->\nno end marker\n",
        encoding="utf-8",
    )
    log = SyncLog()
    context_mod._sync_continue_context(
        _REPO_ROOT, tmp_path, {}, {}, log, True, "Continue",
        {
            "Continue": {
                "context_file": "project-context.md",
                "context_template": "missing-template.md",
            }
        },
        active_set=None,
    )
    assert log.unchanged == []
    assert any("managed-begin without managed-end" in entry for entry in log.warnings)


def test_warn_compacted_away_rules_updates_gate_card_safely(monkeypatch):
    """Finding 3 (context.py:2451): ``variables["GATE_CARD"] +=`` KeyError.

    The pointer line is appended to a missing key without raising, and a second
    call does not duplicate it (the dict is shared across the render pass).
    """
    monkeypatch.setattr(rule_channels, "lazy_skill_channel", lambda caps: True)
    monkeypatch.setattr(rules, "lazy_skill_stems", lambda *args, **kwargs: set())
    monkeypatch.setattr(
        context_mod, "compact_reference_skill_rules",
        lambda *args, **kwargs: [("skill-a", "reference", {}, "source")],
    )
    monkeypatch.setattr(context_mod, "_load_gate_card_sections", lambda root: [])
    monkeypatch.setattr(
        context_mod, "rule_reachable_in_compact", lambda *args, **kwargs: False,
    )
    variables: dict = {}
    kwargs = dict(
        agent_meta_root=_REPO_ROOT,
        project_root=_REPO_ROOT,
        config={},
        variables=variables,
        log=SyncLog(),
        provider="P",
        shared_users=["P"],
        sharer_caps={"P": {}},
        native_rules=False,
        rule_stems=["skill-a"],
    )
    context_mod._warn_compacted_away_rules(**kwargs)
    assert "skill-a" in variables["GATE_CARD"]
    context_mod._warn_compacted_away_rules(**kwargs)
    assert variables["GATE_CARD"].count("Weitere Regeln als Skills") == 1


def test_compact_hard_cap_reports_unresolvable_target(tmp_path):
    """Finding 4 (context.py:2478): path error must not vanish in the guard.

    ``safe_path`` raises ``ValueError`` for an escaping target; the hard-cap
    guard turns that into a reported ``SyncError`` instead of a silent no-op
    (the ``except SyncError`` alone never matched).
    """
    with pytest.raises(SyncError, match="hard-cap"):
        context_mod._enforce_compact_hard_cap(
            _REPO_ROOT, {}, {"P": {}}, tmp_path,
            {"context_file": "../escape.md"}, None, "block",
        )


def test_compact_reference_skills_tolerates_missing_sharer_caps(monkeypatch, tmp_path):
    """Finding 5 (context.py:2626): ``sharer_caps[provider]`` KeyError.

    The caps mapping comes from a helper; a missing provider entry must degrade
    to empty caps instead of aborting the compact reference writer.
    """
    from lib import context_profile, skill_channel

    monkeypatch.setattr(
        skill_channel, "skill_discovery_fields", lambda *args, **kwargs: ({}, False),
    )
    monkeypatch.setattr(
        context_profile, "context_profile_variables",
        lambda *args, **kwargs: {"CONTEXT_PROFILE_COMPACT": "true"},
    )
    monkeypatch.setattr(rule_channels, "provider_channel_caps", lambda *args, **kwargs: {})
    monkeypatch.setattr(rules, "lazy_skill_stems", lambda *args, **kwargs: frozenset())
    monkeypatch.setattr(
        context_mod, "compact_reference_skill_rules", lambda *args, **kwargs: [],
    )
    context_mod.sync_compact_reference_skills(
        _REPO_ROOT, tmp_path, {}, {}, SyncLog(), True, "P",
        provider_config={"P": {"skills_dir": "skills"}},
    )


def test_init_settings_json_warns_on_unsafe_settings_path(tmp_path):
    """Finding 6 (context.py:3359): uncaught path error in the init pre-check.

    An unsafe ``settings_file`` is reported as a warning and the provider is
    skipped; it must not abort ``--init`` with an exception.
    """
    log = SyncLog()
    context_mod.init_settings_json(
        _REPO_ROOT, tmp_path, log, True,
        providers=["P"],
        provider_config={
            "P": {"settings_file": "../escape.json", "primary-role": "orchestrator"},
        },
    )
    assert any("settings init" in entry for entry in log.warnings)


def test_init_settings_json_skips_unknown_provider(tmp_path):
    """Finding 7 (context.py:3377): ``pc[provider]`` KeyError for unknown id.

    An explicit provider list may name a provider the catalog does not
    configure; that entry is warned about and skipped, not indexed blindly.
    """
    log = SyncLog()
    context_mod.init_settings_json(
        _REPO_ROOT, tmp_path, log, True,
        providers=["Unknown"], provider_config={},
    )
    assert any("Unknown" in entry for entry in log.warnings)


# ---------------------------------------------------------------------------
# scripts/lib/io.py
# ---------------------------------------------------------------------------

def test_load_json_file_honours_on_error_for_undecodable_file(tmp_path):
    """Finding 8 (io.py:381): UnicodeDecodeError must follow the on_error contract."""
    path = tmp_path / "bad.json"
    path.write_bytes(b'{"a": 1}\xff')
    with pytest.raises(SyncError):
        io_mod.load_json_file(path)
    assert io_mod.load_json_file(path, on_error="default", default={"d": 1}) == {"d": 1}


def test_read_json_lenient_returns_none_for_unreadable_file(tmp_path):
    """Finding 9 (io.py:436): unreadable input -> documented ``None``."""
    bad = tmp_path / "bad.json"
    bad.write_bytes(b'{"a": 1}\xff')
    assert io_mod.read_json_lenient(bad) is None
    assert io_mod.read_json_lenient(tmp_path / "missing.json") is None


# ---------------------------------------------------------------------------
# scripts/lib/cli_commands.py
# ---------------------------------------------------------------------------

def test_consistency_checks_missing_runner_is_an_error(tmp_path):
    """Finding 10 (cli_commands.py:185): missing runner must not report 0 errors."""
    assert cli_commands._run_consistency_checks(tmp_path) != 0


@pytest.mark.parametrize(
    "viz_config",
    [{"viz": "broken"}, {"viz": {"report": ["broken"]}}, {"viz": None}],
)
def test_viz_cleanup_tolerates_non_mapping_config(monkeypatch, tmp_path, viz_config):
    """Finding 11 (cli_commands.py:1296): nested ``.get`` on a non-mapping."""
    captured = {}

    def _fake_cleanup(project_root, *, retention_days, log, dry_run):
        captured["retention"] = retention_days

    monkeypatch.setattr(cli_commands, "cleanup_old_sessions", _fake_cleanup)
    ctx = SimpleNamespace(
        args=SimpleNamespace(dry_run=True),
        log=SyncLog(),
        project_root=tmp_path,
        config=viz_config,
        viz_cfg={},
    )
    cli_commands._handle_viz_cleanup(ctx)
    assert captured["retention"] == 7
