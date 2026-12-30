"""render_auto_commit_block (issue #694, authority model #767): mode x
authority matrix, never instructs a role to push/tag/branch (git role's
exclusive job), correctly reflects the approved non-blocking suggest tier."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from lib.auto_commit import INVALID_CONFIG_MARKER, render_auto_commit_block

_AUTHORITIES = ("direct", "delegate", "notify")
_AUTO = {
    "mode": "auto",
    "triggers": ["task-boundary", "context-pressure"],
    "file_count_threshold": 5,
    "secret_scan": True,
}


def test_off_mode_renders_empty_string_for_every_authority():
    for authority in (*_AUTHORITIES, "none"):
        assert render_auto_commit_block({"mode": "off"}, authority) == ""


def test_none_authority_renders_empty_string_in_every_mode():
    for mode_cfg in (
        {"mode": "suggest", "secret_scan": True},
        {"mode": "auto", "triggers": ["per-edit"], "secret_scan": True},
        {"mode": "custom", "custom_script": "x.sh", "secret_scan": True},
    ):
        assert render_auto_commit_block(mode_cfg, "none") == ""


def test_suggest_mode_says_propose_not_pause():
    block = render_auto_commit_block({"mode": "suggest", "triggers": [], "secret_scan": True})
    assert "propose" in block.lower() or "vorschlag" in block.lower() or "suggest" in block.lower()
    assert "pause" not in block.lower()
    assert "wait" not in block.lower() or "do not" in block.lower()


def test_suggest_block_is_authority_agnostic():
    cfg = {"mode": "suggest", "triggers": [], "secret_scan": True}
    blocks = [render_auto_commit_block(cfg, a) for a in _AUTHORITIES]
    assert blocks[0] == blocks[1] == blocks[2]
    for block in blocks:
        assert "Commit directly" not in block
        assert "delegate" not in block.lower()


def test_auto_mode_lists_active_triggers():
    block = render_auto_commit_block({
        "mode": "auto",
        "triggers": ["task-boundary", "context-pressure"],
        "secret_scan": True,
    })
    assert "task-boundary" in block
    assert "context-pressure" in block
    assert "per-edit" not in block


def test_custom_mode_mentions_custom_script():
    block = render_auto_commit_block({
        "mode": "custom", "custom_script": "scripts/should-commit.sh", "secret_scan": True,
    })
    assert "scripts/should-commit.sh" in block


def test_custom_mode_without_script_renders_config_error_not_none():
    for authority in _AUTHORITIES:
        block = render_auto_commit_block({"mode": "custom", "secret_scan": True}, authority)
        assert "None" not in block
        assert "misconfigured" in block.lower()
        assert "Commit directly" not in block


# --- auto mode: direct / delegate / notify (AC4, AC5, AC6) --------------

def test_auto_direct_commits_directly():
    block = render_auto_commit_block(_AUTO, "direct")
    assert "Commit directly as soon as ANY" in block
    assert "secret scan" in block.lower()


def test_auto_delegate_delegates_to_git_at_trigger_boundary():
    block = render_auto_commit_block(_AUTO, "delegate")
    assert "delegate the commit to the `git` agent" in block
    assert "trigger boundary" in block
    assert "task-boundary" in block and "context-pressure" in block
    assert "Commit directly" not in block
    # push/tag/branch stay the git agent's job
    assert "pushing, tagging, or branch" in block


def test_auto_notify_reports_files_and_message():
    block = render_auto_commit_block(_AUTO, "notify")
    assert "changed files" in block
    assert "ready-to-use Conventional-Commits message" in block
    assert "result/report" in block
    assert "Commit directly" not in block
    assert "delegate" not in block.lower()


# --- custom mode: direct / delegate / notify (AC9) ----------------------

_CUSTOM = {"mode": "custom", "custom_script": "scripts/should-commit.sh", "secret_scan": True}


def test_custom_direct_commits_whenever_script_exits_zero():
    block = render_auto_commit_block(_CUSTOM, "direct")
    assert "Commit directly whenever" in block
    assert "scripts/should-commit.sh" in block


def test_custom_delegate_gated_on_script():
    block = render_auto_commit_block(_CUSTOM, "delegate")
    assert "scripts/should-commit.sh" in block
    assert "delegate the commit to the `git` agent" in block
    assert "Commit directly" not in block


def test_custom_notify_gated_on_script():
    block = render_auto_commit_block(_CUSTOM, "notify")
    assert "scripts/should-commit.sh" in block
    assert "changed files" in block
    assert "ready-to-use Conventional-Commits message" in block
    assert "Commit directly" not in block
    assert "delegate" not in block.lower()


def test_no_mode_ever_mentions_push_tag_or_branch():
    for authority in _AUTHORITIES:
        for mode_cfg in (
            {"mode": "suggest", "triggers": [], "secret_scan": True},
            {"mode": "auto", "triggers": ["per-edit"], "secret_scan": True},
            {"mode": "custom", "custom_script": "x.sh", "secret_scan": True},
        ):
            block = render_auto_commit_block(mode_cfg, authority).lower()
            assert "git push" not in block
            assert "git tag" not in block


# --- F1 (issue #767): the secret_scan requirement reaches every authority ---
# Direct already carried it; delegate and notify used to drop it silently.


def test_auto_delegate_forwards_secret_scan_requirement():
    block = render_auto_commit_block(_AUTO, "delegate")
    assert "secret scan" in block.lower()
    assert "enforced on the commit path" in block
    assert "a finding aborts the commit" in block


def test_auto_notify_forwards_secret_scan_requirement_to_caller():
    block = render_auto_commit_block(_AUTO, "notify")
    assert "secret scan" in block.lower()
    assert "caller/orchestrator" in block
    assert "aborts the commit" in block


def test_custom_delegate_and_notify_forward_secret_scan_requirement():
    for authority in ("delegate", "notify"):
        block = render_auto_commit_block(_CUSTOM, authority)
        assert "secret scan" in block.lower(), authority


def test_delegate_and_notify_omit_scan_when_disabled():
    cfg = {**_AUTO, "secret_scan": False}
    for authority in ("delegate", "notify"):
        block = render_auto_commit_block(cfg, authority)
        assert "secret scan" not in block.lower(), authority
        assert "secret scanning" not in block.lower(), authority
    custom_off = {**_CUSTOM, "secret_scan": False}
    for authority in ("delegate", "notify"):
        block = render_auto_commit_block(custom_off, authority)
        assert "secret scan" not in block.lower(), authority


# --- F4 (issue #767): unknown authority must fail CLOSED, not open ----------


def test_unknown_or_none_authority_fails_closed_to_none():
    for bad in (None, "bogus", "Direct", ""):
        assert render_auto_commit_block(_AUTO, bad) == "", repr(bad)


def test_default_authority_parameter_stays_direct():
    assert "Commit directly as soon as ANY" in render_auto_commit_block(_AUTO)


# --- commit.trailers contract (git-trailer-contract) ---------------------
_TRAILERS = ["Co-Authored-By: Dev <dev@example.com>", "Reviewed-by: Ann <ann@example.com>"]
_NOTRAILER_REFERENCE = {
    'direct': (
        '**Commit authority (issue #694):** this project has `auto_commit.mode: auto` enabled for your role.\n'
        'Commit directly as soon as ANY of the following is true: task-boundary (a subtask is complete AND its tests are green).\n'
        "Secret scanning is enforced on the commit path: a generated `pre-commit` hook runs `python3 scripts/sync.py --scan-staged` against your staged changes and aborts on a finding -- do not use `git commit --no-verify`.\n"
        'Prefix the Bash command with `#agent-meta:agent=<your-role-name>` as its first line before `git add`/`git commit` -- required for the guard hook to authorize the commit on hook-capable providers, harmless elsewhere.\n'
        'If a guard, harness, or classifier refuses the sentinel-prefixed `git add`/`git commit`, do not retry and do not ask the user to commit manually: return `STATUS: partial` with the reason and the staged file list; the caller/orchestrator delegates the commit to the `git` role immediately with those files and a ready-to-use commit message.\n'
        'Ensure the commit message has no leading UTF-8 BOM — the subject must start at byte 0 with the Conventional-Commit type (issue #842); the guard hook rejects a BOM-prefixed commit.\n'
        "This commit authority never extends to pushing, tagging, or branch management -- those remain exclusively the `git` role's job."
    ),
    'delegate': (
        '**Commit authority (issue #694):** this project has `auto_commit.mode: auto` enabled for your role.\n'
        'At each configured trigger boundary -- as soon as ANY of the following is true: task-boundary (a subtask is complete AND its tests are green) -- do NOT run `git` yourself. Instead delegate the commit to the `git` agent, handing it the changed files and a ready-to-use Conventional-Commits message.\n'
        "Secret scanning is enforced on the commit path: a generated `pre-commit` hook runs `python3 scripts/sync.py --scan-staged` against the staged changes; a finding aborts the commit -- do not advise `git commit --no-verify`.\n"
        'Ensure the commit message has no leading UTF-8 BOM — the subject must start at byte 0 with the Conventional-Commit type (issue #842); the guard hook rejects a BOM-prefixed commit.\n'
        "This commit authority never extends to pushing, tagging, or branch management -- those remain exclusively the `git` role's job."
    ),
    'notify': (
        '**Commit authority (issue #694):** this project has `auto_commit.mode: auto` enabled for your role.\n'
        'Include the changed files and a ready-to-use Conventional-Commits message in your result/report at each configured trigger boundary -- as soon as ANY of the following is true: task-boundary (a subtask is complete AND its tests are green). Do NOT run `git` yourself; the caller/orchestrator applies the commit.\n'
        "Secret scanning is enforced on the caller/orchestrator's commit path through the project's `pre-commit` hook (`python3 scripts/sync.py --scan-staged`); a finding aborts the commit.\n"
        'Ensure the commit message has no leading UTF-8 BOM — the subject must start at byte 0 with the Conventional-Commit type (issue #842); the guard hook rejects a BOM-prefixed commit.\n'
        "This commit authority never extends to pushing, tagging, or branch management -- those remain exclusively the `git` role's job."
    ),
    'suggest': (
        '**Commit authority (issue #694):** this project has `auto_commit.mode: suggest` enabled for your role.\n'
        'When a configured trigger condition is met, propose a ready-to-use commit message in your own final report -- do NOT run `git commit` yourself, and do not stop and wait for confirmation before continuing your work. The user or orchestrator decides when to act on your suggestion.\n'
        'Ensure the commit message has no leading UTF-8 BOM — the subject must start at byte 0 with the Conventional-Commit type (issue #842); the guard hook rejects a BOM-prefixed commit.\n'
        "This commit authority never extends to pushing, tagging, or branch management -- those remain exclusively the `git` role's job."
    ),
}
_REF_AUTO = {"mode": "auto", "triggers": ["task-boundary"], "file_count_threshold": 5, "secret_scan": True}
_BOM_START = "Ensure the commit message has no leading UTF-8 BOM"


def _with_trailers(resolved):
    return {**resolved, "commit_trailers": list(_TRAILERS)}


def test_default_block_byte_identical_without_trailers():
    for a in _AUTHORITIES:
        assert render_auto_commit_block(_REF_AUTO, a) == _NOTRAILER_REFERENCE[a]
        assert render_auto_commit_block({**_REF_AUTO, "commit_trailers": []}, a) == _NOTRAILER_REFERENCE[a]
        assert render_auto_commit_block({**_REF_AUTO, "commit_trailers": "x"}, a) == _NOTRAILER_REFERENCE[a]
    assert render_auto_commit_block({"mode": "suggest"}, "direct") == _NOTRAILER_REFERENCE["suggest"]


def test_trailers_rendered_once_before_bom_for_each_authority():
    expect = {"direct": "End your own commit message", "delegate": "brief you hand to the `git` agent",
              "notify": "end of the ready-to-use commit message in your report"}
    for a, phrase in expect.items():
        text = render_auto_commit_block(_with_trailers(_AUTO), a)
        assert phrase in text
        for t in _TRAILERS:
            assert text.count(t) == 1
        assert text.index(_TRAILERS[-1]) < text.index(_BOM_START)
    assert "do NOT run `git`" in render_auto_commit_block(_with_trailers(_AUTO), "delegate")
    assert "End your own" not in render_auto_commit_block(_with_trailers(_AUTO), "delegate")


def test_suggest_and_custom_with_trailers():
    for a in ("direct", "delegate", "notify"):
        text = render_auto_commit_block(_with_trailers({"mode": "suggest"}), a)
        assert "message you propose" in text and text.count(_TRAILERS[0]) == 1
    custom = _with_trailers({"mode": "custom", "custom_script": "s.sh"})
    assert render_auto_commit_block(custom, "direct").count(_TRAILERS[0]) == 1


def test_no_trailer_line_when_disabled_or_misconfigured():
    for resolved, a in (({"mode": "off"}, "direct"), (_AUTO, "none"),
                        ({"mode": "custom", "custom_script": None}, "direct")):
        resolved = _with_trailers(resolved)
        assert _TRAILERS[0] not in render_auto_commit_block(resolved, a)
    assert render_auto_commit_block(_with_trailers({"mode": "off"}), "direct") == ""


# --- Issue #1181 (T5): grant line in the rendered block -------------------

_GRANT_LINE_DOCUMENTER = (
    "Granted by project config `auto_commit.authority_overrides.documenter` "
    "(issue #1181). This is a full `Bash` grant, not a `git`-only grant: the "
    "guard hook blocks git mutations outside `git add` and a non-amending "
    "`git commit`, and rejects your sentinel on any non-git command."
)


def test_granted_role_gets_grant_line():
    resolved = {**_AUTO, "authority_overrides": {"documenter": "direct"}}
    block = render_auto_commit_block(resolved, "direct", role="documenter")
    assert _GRANT_LINE_DOCUMENTER in block
    # AC-2: the wording names the EXPANSION, not just the boundary.
    assert "full `Bash` grant, not a `git`-only grant" in block
    assert "outside `git add` and a non-amending `git commit`" in block
    # grant line sits after the sentinel and before the BOM boundary
    assert block.index("#agent-meta:agent=") < block.index(_GRANT_LINE_DOCUMENTER)
    assert block.index(_GRANT_LINE_DOCUMENTER) < block.index(_BOM_START)


def test_non_granted_role_has_no_grant_line():
    resolved = {**_AUTO, "authority_overrides": {"documenter": "direct"}}
    block = render_auto_commit_block(resolved, "direct", role="planner")
    assert "#1181" not in block
    assert "Granted by project config" not in block


def test_role_none_is_byte_identical():
    _CUSTOM_DIRECT_REFERENCE = (
        '**Commit authority (issue #694):** this project has `auto_commit.mode: custom` enabled for your role.\n'
        'Commit directly whenever `scripts/should-commit.sh` exits 0 (the project\'s own commit-decision script has full control; no other trigger applies).\n'
        "Secret scanning is enforced on the commit path: a generated `pre-commit` hook runs `python3 scripts/sync.py --scan-staged` against your staged changes and aborts on a finding -- do not use `git commit --no-verify`.\n"
        'Prefix the Bash command with `#agent-meta:agent=<your-role-name>` as its first line before `git add`/`git commit` -- required for the guard hook to authorize the commit on hook-capable providers, harmless elsewhere.\n'
        'If a guard, harness, or classifier refuses the sentinel-prefixed `git add`/`git commit`, do not retry and do not ask the user to commit manually: return `STATUS: partial` with the reason and the staged file list; the caller/orchestrator delegates the commit to the `git` role immediately with those files and a ready-to-use commit message.\n'
        'Ensure the commit message has no leading UTF-8 BOM — the subject must start at byte 0 with the Conventional-Commit type (issue #842); the guard hook rejects a BOM-prefixed commit.\n'
        "This commit authority never extends to pushing, tagging, or branch management -- those remain exclusively the `git` role's job."
    )
    combos = [
        ({"mode": "off"}, "direct", ""),
        ({"mode": "suggest"}, "direct", _NOTRAILER_REFERENCE["suggest"]),
        (_REF_AUTO, "direct", _NOTRAILER_REFERENCE["direct"]),
        (_REF_AUTO, "delegate", _NOTRAILER_REFERENCE["delegate"]),
        (_REF_AUTO, "notify", _NOTRAILER_REFERENCE["notify"]),
        (_CUSTOM, "direct", _CUSTOM_DIRECT_REFERENCE),
    ]
    for resolved, authority, expected in combos:
        assert render_auto_commit_block(resolved, authority) == expected, (resolved, authority)
        assert render_auto_commit_block(resolved, authority, role=None) == expected, (resolved, authority)
    # A grant in `resolved` must not leak into the render when no role is given.
    with_grant = {**_REF_AUTO, "authority_overrides": {"documenter": "direct"}}
    assert render_auto_commit_block(with_grant, "direct", role=None) == _NOTRAILER_REFERENCE["direct"]


def test_grant_line_only_in_direct_authority():
    resolved = {**_AUTO, "authority_overrides": {"documenter": "direct"}}
    for authority in ("delegate", "notify"):
        block = render_auto_commit_block(resolved, authority, role="documenter")
        assert "#1181" not in block, authority
        assert "Granted by project config" not in block, authority
    # suggest is propose-only (D20); off renders nothing at all.
    suggest = render_auto_commit_block(
        {"mode": "suggest", "authority_overrides": {"documenter": "direct"}},
        "direct", role="documenter")
    assert "Granted by project config" not in suggest
    assert render_auto_commit_block(
        {"mode": "off", "authority_overrides": {"documenter": "direct"}},
        "direct", role="documenter") == ""


def test_grant_line_does_not_mention_push_tag_branch():
    resolved = {**_AUTO, "authority_overrides": {"documenter": "direct"}}
    block = render_auto_commit_block(resolved, "direct", role="documenter")
    grant = next(line for line in block.splitlines()
                 if line.startswith("Granted by project config"))
    low = grant.lower()
    assert "push" not in low
    assert "tag" not in low
    assert "branch" not in low
    assert "git push" not in block.lower()
    assert "git tag" not in block.lower()


# --- Issue #1181 (T7): _AUTO_COMMIT_RESOLVED carries authority_overrides ------

_REPO_ROOT = Path(__file__).resolve().parent.parent


def _core_variables(config):
    """T7 via build_variables; lazy import keeps the red phase to 4 failures."""
    from lib.config import build_variables  # noqa: E402

    variables, _warnings = build_variables(config, _REPO_ROOT, _REPO_ROOT)
    return variables


def _grant(acknowledge=True):
    entry = {"authority": "direct"}
    if acknowledge:
        entry["acknowledge_full_shell"] = True
    return {"documenter": entry}


def test_core_variables_carry_authority_overrides():
    config = {
        "auto_commit": {
            "mode": "auto",
            "triggers": ["task-boundary"],
            "authority_overrides": _grant(),
        }
    }
    resolved = _core_variables(config)["_AUTO_COMMIT_RESOLVED"]
    assert resolved["authority_overrides"] == {"documenter": "direct"}
    assert INVALID_CONFIG_MARKER not in resolved


def test_core_variables_grant_without_ack_triggers_fail_safe():
    config = {
        "auto_commit": {
            "mode": "auto",
            "triggers": ["task-boundary"],
            "authority_overrides": _grant(acknowledge=False),
        }
    }
    resolved = _core_variables(config)["_AUTO_COMMIT_RESOLVED"]
    assert resolved["mode"] == "off"
    assert resolved["authority_overrides"] == {}
    assert resolved.get(INVALID_CONFIG_MARKER) is True


def test_core_variables_invalid_block_has_empty_grant_map():
    config = {
        "auto_commit": {
            "mode": "off",
            "triggers": ["task-boundary"],  # only valid with mode: auto
            "authority_overrides": _grant(),
        }
    }
    resolved = _core_variables(config)["_AUTO_COMMIT_RESOLVED"]
    assert resolved[INVALID_CONFIG_MARKER] is True
    assert resolved["authority_overrides"] == {}


def test_core_variables_without_block_have_empty_grant_map():
    variables = _core_variables({})
    assert variables["_AUTO_COMMIT_RESOLVED"]["authority_overrides"] == {}
    assert variables["AUTO_COMMIT_ENABLED"] == "false"
