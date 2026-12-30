"""Issue #1773: forbid micro-subagent spawns for trivial read-only work.

Pins the four mandatory acceptance criteria in the rendered orchestrator prompt
plus the optional AC5 guard: the prompt carries the no-micro-spawn, reuse-known-
facts, batching/in-session-dedup and delegation-boundary rules, and identical
already-answered subagent task payloads are detected as duplicates instead of
being re-spawned.

Run: python3 -m pytest tests/test_orchestrator_no_micro_spawns_1773.py -q
"""
from __future__ import annotations

import copy
import re
from functools import lru_cache
from pathlib import Path

from scripts.lib.agent_sync import _build_provider_vars
from scripts.lib.config import build_variables, load_config
from scripts.lib.log import SyncLog
from scripts.lib.standalone import render_standalone_agent
from scripts.lib.variables import (
    strip_inactive_conditional_blocks,
    substitute,
)

_REPO_ROOT = Path(__file__).resolve().parents[1]
_PROVIDER = "Claude"

_AC1_MARKERS = (
    "No micro-spawns",
    "trivial read-only work",
    "direct read-only path exists",
    "`git log`/`git status`/`git diff`",
    "`ls`",
    "`grep`",
)
_AC2_MARKERS = (
    "Reuse known facts (handoff/progress)",
    "commit list",
    "finding mapping",
    "change signal",
    "not re-queried",
)
_AC3_MARKERS = (
    "Batching & in-session dedup",
    "one `explorer`/`git` call",
    "already-answered task payloads",
    "deduplicated",
    "in-session",
)
_AC4_MARKERS = (
    "Boundary:",
    "role/write delegation",
    "genuine parallelism",
    "single-command delegation",
)


def _config_for(delegation_first):
    config = copy.deepcopy(
        load_config(_REPO_ROOT / ".meta-config" / "project.yaml")
    )
    orchestrator = config.setdefault("orchestrator", {})
    if delegation_first is None:
        orchestrator.pop("delegation-first", None)
    else:
        orchestrator["delegation-first"] = bool(delegation_first)
    return config


@lru_cache(maxsize=None)
def _render(delegation_first=None) -> str:
    config = _config_for(delegation_first)
    variables, _warnings = build_variables(config, _REPO_ROOT, _REPO_ROOT)
    merged = _build_provider_vars(
        {}, _PROVIDER, dict(variables), _REPO_ROOT,
        config=config, active_set=frozenset(),
    )
    template = (
        _REPO_ROOT / "agents" / "1-generic" / "orchestrator.md"
    ).read_text(encoding="utf-8")
    rendered = substitute(template, merged, "no-micro-spawns:orchestrator", SyncLog())
    return strip_inactive_conditional_blocks(rendered, merged)


def _policy_section(text: str) -> str:
    start = text.index("### 1a. Delegation-first — Direct-Read Policy")
    rest = text[start:]
    match = re.search(r"\n\n## 2\. Pipeline match check", rest)
    assert match is not None, "policy section has no end marker"
    return rest[:match.start()]


def test_ac1_forbids_micro_spawns_for_trivial_read_only_work():
    policy = _policy_section(_render())
    assert "Never spawn a subagent for trivial read-only work" in policy
    for marker in _AC1_MARKERS:
        assert marker in policy, marker
    assert "run it yourself" in policy
    assert "do not wrap one command as a role task" in policy


def test_ac1_heuristic_carves_out_single_command_lookups():
    policy = _policy_section(_render())
    assert "A single-command lookup is not research (see No micro-spawns)." in policy
    assert "When in doubt, delegate." in policy
    assert "a broad `Glob`/`Grep` search" in policy


def test_ac2_requires_reusing_already_known_facts():
    policy = _policy_section(_render())
    for marker in _AC2_MARKERS:
        assert marker in policy, marker
    assert "worktree status" in policy
    assert "test results" in policy
    assert "new commit" in policy
    assert "observed diff" in policy
    assert "changed HEAD" in policy


def test_ac3_batches_related_queries_and_deduplicates_in_session():
    policy = _policy_section(_render())
    for marker in _AC3_MARKERS:
        assert marker in policy, marker
    assert "Bundle related read-only queries" in policy
    assert "same task + scope, inputs unchanged" in policy
    assert "not re-spawned" in policy


def test_ac4_distinguishes_role_write_and_parallel_work_from_single_commands():
    policy = _policy_section(_render())
    for marker in _AC4_MARKERS:
        assert marker in policy, marker
    assert "developer, tester, reviewer, documenter" in policy


def test_rule_lives_in_delegation_first_render_and_not_in_opt_out():
    enabled = _render()
    for marker in _AC1_MARKERS + _AC2_MARKERS + _AC3_MARKERS + _AC4_MARKERS:
        assert marker in enabled, marker
    disabled = _render(False)
    assert "No micro-spawns" not in disabled
    assert "Batching & in-session dedup" not in disabled


def test_standalone_render_carries_the_rule():
    rendered = _render_standalone()
    for marker in (
        "No micro-spawns",
        "Reuse known facts (handoff/progress)",
        "Batching & in-session dedup",
        "Boundary:",
    ):
        assert marker in rendered, marker


@lru_cache(maxsize=None)
def _render_standalone() -> str:
    return render_standalone_agent("orchestrator", _REPO_ROOT)


# ---------------------------------------------------------------------------
# AC5: duplicate identical subagent task payload detection
# ---------------------------------------------------------------------------


def _normalize_text(value: str) -> str:
    return " ".join(str(value).split()).casefold()


def find_duplicate_payloads(dispatches: list[dict]) -> list[int]:
    """Return indices of dispatches duplicating an already-answered payload.

    A payload is ``{task, scope, answered, change_signal}``. Identical means the
    normalized ``task`` and ``scope`` match, the earlier payload was already
    answered and no explicit change signal (new commit, observed diff, changed
    HEAD) invalidates the reused fact. The first occurrence is never flagged.
    """
    seen: dict[tuple[str, str], int] = {}
    duplicates: list[int] = []
    for index, dispatch in enumerate(dispatches):
        key = (
            _normalize_text(dispatch.get("task", "")),
            _normalize_text(dispatch.get("scope", "")),
        )
        if (
            key in seen
            and dispatch.get("answered") is not False
            and not dispatch.get("change_signal")
        ):
            duplicates.append(index)
            continue
        seen[key] = index
    return duplicates


def test_ac5_detects_duplicate_identical_commit_map_payload():
    commit_map = {
        "task": (
            "Read-only map of commits on fix/audit-2522-b2 over main 7a01ecb0a "
            "in worktree .tmp/wt-2522-b2"
        ),
        "scope": "READ-ONLY. No edits/commits/push. git log 7a01ecb0a..HEAD",
        "answered": True,
    }
    re_spawn = {
        "task": "  Read-only map of commits on fix/audit-2522-b2 over main "
                "7a01ecb0a in worktree .tmp/wt-2522-b2  ",
        "scope": "read-only. no edits/commits/push. git log 7a01ecb0a..head",
    }
    assert find_duplicate_payloads([commit_map]) == []
    assert find_duplicate_payloads([commit_map, re_spawn]) == [1]


def test_ac5_change_signal_new_inputs_or_other_scope_are_not_duplicates():
    base = {
        "task": "Map commits for b2",
        "scope": "READ-ONLY",
        "answered": True,
    }
    changed = {
        "task": "Map commits for b2",
        "scope": "READ-ONLY",
        "change_signal": "new commit on branch",
    }
    new_scope = {
        "task": "Map commits for b2",
        "scope": "READ-ONLY + inspect diff 7a01ecb0a..HEAD",
    }
    assert find_duplicate_payloads([base, changed]) == []
    assert find_duplicate_payloads([base, new_scope]) == []
    unanswered = {
        "task": "Map commits for b2",
        "scope": "READ-ONLY",
        "answered": False,
    }
    assert find_duplicate_payloads([base, unanswered]) == []
