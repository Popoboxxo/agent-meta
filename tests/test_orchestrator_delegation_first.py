"""SPEC-delegation-first-orchestrator (IC-0..IC-6): delegation-first render contract.

Red tests pinning the delegation-first orchestrator feature before the
implementation lands:

* IC-0 / AC-12: config option ``orchestrator.delegation-first`` (boolean,
  default ``true``) rendered as ``DELEGATION_FIRST_ENABLED``; standalone default
  is ``"true"``.
* IC-1 / IC-2 / AC-2 / AC-4: the orchestrator template gains the
  ``### 1a. Delegation-first — Direct-Read Policy`` section and the new
  ``Research Brief`` dispatch format, gated on ``DELEGATION_FIRST_ENABLED``.
* IC-3 / AC-3: the explorer template gains ``## 1. Briefing intake`` and keeps
  ``explorer-output-v1`` unchanged.
* IC-4 / AC-9: ``roles.explorer.handoff.target_roles`` includes ``orchestrator``.
* AC-1 / AC-7 / AC-13: tools stay intact in both branches and the opt-out branch
  is the legacy render without delegation-first markers or new brief fields.

Renders go through the real template pipeline (config variables + provider
variables + conditional stripping) with no network and no LLM.

Run: python3 -m pytest tests/test_orchestrator_delegation_first.py -q
"""
from __future__ import annotations

import copy
import json
import re
from functools import lru_cache
from pathlib import Path

import yaml

from scripts.lib.agent_sync import _build_provider_vars
from scripts.lib.config import build_variables, load_config
from scripts.lib.log import SyncLog
from scripts.lib.standalone import (
    _standalone_variables,
    render_standalone_agent,
)
from scripts.lib.variables import strip_inactive_conditional_blocks, substitute

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCHEMA_PATH = _REPO_ROOT / "config" / "project-config.schema.json"
_ROLE_DEFAULTS_PATH = _REPO_ROOT / "config" / "role-defaults.yaml"
_PROVIDER = "Claude"
_UNSET = "unset"

_ORCHESTRATOR_ENABLED_MARKERS = (
    "### 1a. Delegation-first — Direct-Read Policy",
    "Delegation-first",
    "Direct-Read Policy",
    "When in doubt, delegate.",
    "coordination metadata",
    "delegate to explorer",
)
_EXPLORER_BRIEFING_MARKERS = (
    "## 1. Briefing intake",
    "Research Brief",
    "SCOPE",
    "STOP_CONDITIONS",
)
_BRIEF_ONLY_MARKERS = (
    "Research Brief",
    "direct-read-fallback",
)
_BRIEF_FIELDS = (
    "TASK",
    "CONTEXT",
    "SCOPE",
    "QUESTIONS",
    "EXPECTED_OUTPUT",
    "STOP_CONDITIONS",
    "FOLLOW_UP",
)
#: Fields that do not exist anywhere in the legacy orchestrator render; the
#: legacy context format only knows TASK/CONTEXT/EXPECTED_OUTPUT.
_BRIEF_NEW_ONLY_FIELDS = ("SCOPE:", "QUESTIONS:", "STOP_CONDITIONS:", "FOLLOW_UP:")
_LEGACY_CONTEXT_FIELDS = ("TASK:", "CONTEXT:", "EXPECTED_OUTPUT:")
_ROLE_MAPPING_TARGETS = (
    "explorer",
    "log-analyzer",
    "test-executor",
    "git",
    "documenter",
    "concept-",
    "planner",
    "code-reviewer",
    "validator",
)
_DELEGATION_HEURISTIC_PATTERNS = (
    r"multi[- ]?file|multiple files|more than one file",
    r"\bglob\b",
    r"\bgrep\b",
    r"symbol",
    r"dependenc",
    r"impact",
)
_EXPLORER_OUTPUT_FIELDS = (
    "STATUS",
    "RESULT",
    "AFFECTED_FILES",
    "PATTERNS",
    "RISK_ZONES",
    "COVERAGE",
    "RECOMMENDED_APPROACH",
    "ARTIFACTS",
    "ERRORS",
)
_SCOPE_FIDELITY_PATTERN = (
    r"(stay|remain|keep)[^\n]{0,60}\bSCOPE\b"
    r"|\bSCOPE\b[^\n]{0,60}(stay|remain|bound|fidelity|within|inside|only)"
)


def _config_for(delegation_first) -> dict:
    """Repo project config with the ``delegation-first`` key set or removed."""
    config = copy.deepcopy(
        load_config(_REPO_ROOT / ".meta-config" / "project.yaml")
    )
    orchestrator = config.setdefault("orchestrator", {})
    if delegation_first == _UNSET:
        orchestrator.pop("delegation-first", None)
    else:
        orchestrator["delegation-first"] = bool(delegation_first)
    return config


@lru_cache(maxsize=None)
def _render(role: str, delegation_first) -> str:
    """Render a 1-generic template through config + provider variables."""
    config = _config_for(delegation_first)
    variables, _warnings = build_variables(config, _REPO_ROOT, _REPO_ROOT)
    merged = _build_provider_vars(
        {}, _PROVIDER, dict(variables), _REPO_ROOT,
        config=config, active_set=frozenset(),
    )
    template = (
        _REPO_ROOT / "agents" / "1-generic" / f"{role}.md"
    ).read_text(encoding="utf-8")
    rendered = substitute(
        template, merged, f"delegation-first:{role}", SyncLog()
    )
    return strip_inactive_conditional_blocks(rendered, merged)


def _section_after(text: str, marker: str, stop_pattern: str = r"^#{1,3} ") -> str:
    """Slice from ``marker`` up to the next heading matching ``stop_pattern``."""
    start = text.index(marker)
    rest = text[start + len(marker):]
    next_heading = re.search(stop_pattern, rest, re.MULTILINE)
    end = (
        len(text)
        if next_heading is None
        else start + len(marker) + next_heading.start()
    )
    return text[start:end]


def _brief_block(text: str) -> str:
    """The region around the new ``Research Brief`` block (from the brief to
    the end of the enclosing section, anchored on the ``FOLLOW_UP`` field)."""
    follow = text.index("FOLLOW_UP:")
    start = text.rfind("Research Brief", 0, follow)
    assert start != -1, "Research Brief block has no FOLLOW_UP field"
    rest = text[follow:]
    next_heading = re.search(r"^#{1,3} ", rest, re.MULTILINE)
    end = len(text) if next_heading is None else follow + next_heading.start()
    return text[start:end]


def _frontmatter_tools(rendered: str) -> list[str]:
    match = re.match(r"^---\n(.*?)\n---\n", rendered, re.DOTALL)
    assert match is not None, "rendered agent is missing its YAML frontmatter"
    data = yaml.safe_load(match.group(1))
    tools = data.get("tools")
    assert isinstance(tools, list), "frontmatter carries no tools list"
    return [str(tool) for tool in tools]


def _output_contract_fields(rendered: str) -> set[str]:
    match = re.search(r"<output_contract>(.*?)</output_contract>", rendered, re.DOTALL)
    assert match is not None, "explorer render has no <output_contract> block"
    return set(re.findall(r"^([A-Z][A-Z0-9_]+):", match.group(1), re.MULTILINE))


# ---------------------------------------------------------------------------
# IC-0 / IC-6: config option and render defaults
# ---------------------------------------------------------------------------

def test_delegation_first_default_on():
    """AC-1/AC-2/AC-3: key unset and ``true`` both render delegation-first."""
    for delegation_first in (_UNSET, True):
        orchestrator = _render("orchestrator", delegation_first)
        for marker in _ORCHESTRATOR_ENABLED_MARKERS:
            assert marker in orchestrator, (delegation_first, marker)
        explorer = _render("explorer", delegation_first)
        for marker in _EXPLORER_BRIEFING_MARKERS:
            assert marker in explorer, (delegation_first, marker)


def test_delegation_first_opt_out():
    """AC-13: ``false`` renders the legacy branch, tools unchanged."""
    # Precondition: the feature must exist on the default branch, otherwise the
    # opt-out assertions below would be vacuously true.
    assert "### 1a. Delegation-first — Direct-Read Policy" in _render(
        "orchestrator", _UNSET
    )
    assert "## 1. Briefing intake" in _render("explorer", _UNSET)
    orchestrator = _render("orchestrator", False)
    for marker in _ORCHESTRATOR_ENABLED_MARKERS + _BRIEF_ONLY_MARKERS:
        assert marker not in orchestrator, marker
    for field in _BRIEF_NEW_ONLY_FIELDS:
        assert field not in orchestrator, field
    # The legacy context format survives: TASK/CONTEXT/EXPECTED_OUTPUT exactly once.
    for field in _LEGACY_CONTEXT_FIELDS:
        assert orchestrator.count(field) == 1, (field, orchestrator.count(field))
    assert "**Context format (mandatory):**" in orchestrator

    explorer = _render("explorer", False)
    for marker in _EXPLORER_BRIEFING_MARKERS:
        assert marker not in explorer, marker

    tools = _frontmatter_tools(orchestrator)
    for tool in ("Read", "Write", "Agent", "TodoWrite", "AskUserQuestion"):
        assert tool in tools, tool


def test_delegation_first_schema_default_true():
    """AC-12: ``orchestrator.delegation-first`` is a boolean defaulting to true."""
    schema = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    prop = schema["properties"]["orchestrator"]["properties"]["delegation-first"]
    assert prop["type"] == "boolean"
    assert prop["default"] is True
    description = prop.get("description")
    assert isinstance(description, str) and description.strip(), (
        "delegation-first property needs a description"
    )


def test_delegation_first_standalone_default():
    """IC-0/OQ-8: standalone render defaults ``DELEGATION_FIRST_ENABLED`` to true."""
    variables = _standalone_variables(_REPO_ROOT)
    assert variables["DELEGATION_FIRST_ENABLED"] == "true"
    rendered = render_standalone_agent("orchestrator", _REPO_ROOT)
    for marker in (
        "### 1a. Delegation-first — Direct-Read Policy",
        "When in doubt, delegate.",
    ):
        assert marker in rendered, marker


# ---------------------------------------------------------------------------
# IC-1..IC-4 / IC-6: prompt + role contracts
# ---------------------------------------------------------------------------

def test_orchestrator_tools_keep_read_write():
    """AC-7: Read/Write stay in the tool list in both branches."""
    for delegation_first, expect_policy in ((_UNSET, True), (True, True), (False, False)):
        rendered = _render("orchestrator", delegation_first)
        policy_present = (
            "### 1a. Delegation-first — Direct-Read Policy" in rendered
        )
        assert policy_present is expect_policy, (delegation_first, policy_present)
        tools = _frontmatter_tools(rendered)
        assert "Read" in tools and "Write" in tools, (delegation_first, tools)


def test_orchestrator_prompt_has_delegation_first_policy():
    """IC-1: direct-read exceptions, delegation heuristic, role mapping."""
    orchestrator = _render("orchestrator", _UNSET)
    policy = _section_after(
        orchestrator, "### 1a. Delegation-first — Direct-Read Policy"
    )
    assert "coordination metadata" in policy
    assert "direct-read-fallback" in policy
    for pattern in _DELEGATION_HEURISTIC_PATTERNS:
        assert re.search(pattern, policy, re.IGNORECASE), pattern
    for target in _ROLE_MAPPING_TARGETS:
        assert target in policy, target


def test_orchestrator_dispatch_brief_fields():
    """IC-2: Research Brief fields, task-spec-v1 mapping, follow-up rule."""
    orchestrator = _render("orchestrator", _UNSET)
    brief = _brief_block(orchestrator)
    assert "Research Brief" in brief
    for field in _BRIEF_FIELDS:
        assert f"{field}:" in brief, field
    assert "task-spec-v1" in brief
    for token in ("t", "ctx", "con", "refs"):
        assert re.search(
            rf"(?<![A-Za-z0-9_]){token}(?![A-Za-z0-9_])", brief
        ), token
    assert re.search(
        r"follow[-\s]?up[^\n]{0,200}(completed|finished|ended)"
        r"|(completed|finished|ended)[^\n]{0,200}follow[-\s]?up",
        brief,
        re.IGNORECASE,
    ), "brief block must forbid follow-up to a completed worker"
    assert re.search(r"fresh[-\s]?dispatch|new dispatch", brief, re.IGNORECASE)
    assert "checkpoint_ref" in brief


def test_explorer_briefing_and_output_contract():
    """IC-3: intake behaviour plus unchanged explorer-output-v1 field set."""
    explorer = _render("explorer", _UNSET)
    intake = _section_after(explorer, "## 1. Briefing intake", stop_pattern=r"^## ")
    for marker in (
        "Research Brief",
        "SCOPE",
        "STOP_CONDITIONS",
        "QUESTIONS",
        "explorer-output-v1",
    ):
        assert marker in intake, marker
    assert re.search(
        r"QUESTIONS.{0,120}in\s+(the\s+)?order"
        r"|in\s+(the\s+)?order.{0,120}QUESTIONS",
        intake,
        re.IGNORECASE,
    ), "intake must answer QUESTIONS in order"
    assert re.search(_SCOPE_FIDELITY_PATTERN, intake), (
        "intake must stay inside SCOPE"
    )
    assert "STATUS: partial" in intake
    assert "COVERAGE" in intake
    assert re.search(
        r"COVERAGE[^\n]{0,80}(gap|lücke)"
        r"|(gap|lücke)[^\n]{0,80}COVERAGE",
        intake,
        re.IGNORECASE,
    ), "partial stop must state a COVERAGE gap"
    for field in _EXPLORER_OUTPUT_FIELDS:
        assert field in explorer, field
    assert _output_contract_fields(explorer) == set(_EXPLORER_OUTPUT_FIELDS), (
        "no new explorer output field names"
    )


def test_explorer_handoff_targets_include_orchestrator():
    """IC-4/AC-9: explorer hands off to orchestrator; contract unchanged."""
    defaults = yaml.safe_load(_ROLE_DEFAULTS_PATH.read_text(encoding="utf-8"))
    handoff = defaults["roles"]["explorer"]["handoff"]
    assert "orchestrator" in handoff["target_roles"]
    assert handoff["output_contract"] == "explorer-output-v1"
    assert handoff["input_contracts"] == ["task-spec-v1"]
