"""IC-04 compact routing line format (Task 2b.1, SPEC-CONTEXT-PROFILES-2026-10-11).

Covers ``agents.render_routing_lines`` and
the ``compact`` branch of
``agents.build_routing_tool_definitions_for_providers``:

- line form ``<agent>|<flags>|<kw1>;<kw2>|<example>`` (first example only),
- flags ``req``/``rec``/``orch-only``/``name-only``/``prio:<N>`` only when
  non-default, in that fixed order; empty flags render as ``||``,
- every keyword is kept (canonical/language-neutral),
- examples are language-selected upstream by ``get_routing_rules`` (via
  ``_select_examples``); the keyword set is identical across languages
  (AC-69 line-format part),
- ``;`` or ``|`` in a keyword raises ``SyncError`` naming role and keyword
  (AC-31),
- pipeline lines ``pipeline:<name>|<signal_keywords>``,
- one ``name-only: <agent> (<reason>); …`` summary line,
- since PR 4.1 the compact block is the DEFAULT (routing-overrides.format=auto),
  independent of ``context-profile``; ``format: json`` restores the legacy tool
  envelope (AC-R1/AC-R2).

Deliberate deviation (C2 precedence, plan Task 2b.1): there is deliberately NO
compact branch for ``PIPELINE_MATCH_TABLE`` — the §2 pipeline table stays
verbatim under ``compact``. The IC-04 "single-source" clause is revisable only
after the 2f eval, so it is intentionally not implemented here (this module only
pins the §3 line form).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.lib.agents import (
    ROUTING_TOOL_NAME,
    build_routing_tool_definition,
    build_routing_tool_definitions_for_providers,
    render_routing_lines,
    render_routing_tool_definition,
)
from scripts.lib.active_set import compute_active_set
from scripts.lib.config import build_variables
from scripts.lib.delegation_table import get_routing_rules
from scripts.lib.io import SyncError

_AGENT_META_ROOT = Path(".")

# Same gate set as tests/test_routing_tool_definitions.py: SE cascade, knowledge
# engine and developer tiers off so the expected keyword lines stay stable.
_BASE_VARIABLES: dict = {
    "SE_ENABLED": "false",
    "VALIDATOR_ENABLED": "true",
    "KNOWLEDGE_ENGINE_ENABLED": "false",
    "DEVELOPER_TIERS_ENABLED": "false",
}


def _write_roles(root: Path, body: str, manifest: str | None = None) -> None:
    (root / "config" / "routing").mkdir(parents=True, exist_ok=True)
    (root / "config" / "role-defaults.yaml").write_text(body, encoding="utf-8")
    if manifest is None:
        manifest = "schema: 1\nintents: {}\nroles: {}\n"
    (root / "config" / "routing" / "manifest.yaml").write_text(manifest, encoding="utf-8")


def _name_only_entries(name_index: list[dict]) -> list[dict]:
    return [
        {"agent": entry["agent"], "reason": entry.get("name_only_reason", "")}
        for entry in name_index
        if entry.get("addressability") == "name_only"
    ]


# ---------------------------------------------------------------------------
# not_for as optional fifth field (Stage 2, IC-8)
# ---------------------------------------------------------------------------

def test_not_for_is_a_fifth_field_only_when_set():
    rule = {"agent": "developer", "tier": "required", "keywords": ["Bugfix"], "examples": ["Baue X."]}
    with_cases = {**rule, "not_for": [
        {"when": "Bug nur melden", "delegate_to": "feedback"}, {"when": "Nur planen"}]}
    assert render_routing_lines([rule], [], []) == "developer|req|Bugfix|Baue X.\n"
    assert render_routing_lines([with_cases], [], []) == (
        "developer|req|Bugfix|Baue X.|not:Bug nur melden>feedback;Nur planen\n")


# ---------------------------------------------------------------------------
# One example per role line — the first example only
# ---------------------------------------------------------------------------

def test_first_example_is_kept_verbatim_even_when_it_echoes_a_keyword():
    rule = {
        "agent": "developer", "tier": "required", "orchestrator_only": False,
        "keywords": ["Bugfix"],
        "examples": ["Fix den Bugfix jetzt", "Etwas anderes", "noch ein bugfix spaeter"],
    }
    assert render_routing_lines([rule], [], []) == (
        "developer|req|Bugfix|Fix den Bugfix jetzt\n"
    )


def test_role_line_has_at_most_one_example():
    rule = {
        "agent": "developer", "tier": "required", "orchestrator_only": False,
        "keywords": ["Bugfix"],
        "examples": ["Erstes Beispiel", "Zweites Beispiel", "Drittes Beispiel"],
    }
    line = render_routing_lines([rule], [], []).splitlines()[0]
    example_field = line.split("|")[3]
    assert example_field == "Erstes Beispiel"
    assert "/" not in example_field
    assert "Zweites Beispiel" not in line


def test_role_without_example_keeps_empty_field():
    rule = {
        "agent": "developer", "tier": "required", "orchestrator_only": False,
        "keywords": ["Bugfix"], "examples": [],
    }
    assert render_routing_lines([rule], [], []) == "developer|req|Bugfix|\n"


# ---------------------------------------------------------------------------
# render_routing_lines — line form, sorting, flags, keywords
# ---------------------------------------------------------------------------

def test_render_routing_lines_sorted_flags_and_keywords():
    rules = [
        {
            "agent": "tester", "tier": "recommended", "orchestrator_only": False,
            "keywords": ["Test", "Verifikation"],
            "examples": ["Schreibe Tests", "Tests gruen"],
        },
        {
            "agent": "developer", "tier": "required", "orchestrator_only": False,
            "keywords": ["Bugfix", "Refactoring"],
            "examples": ["Fix den Bug", "Refactoring bitte"],
        },
    ]
    rendered = render_routing_lines(rules, [], [])
    assert rendered == (
        "developer|req|Bugfix;Refactoring|Fix den Bug\n"
        "tester|rec|Test;Verifikation|Schreibe Tests\n"
    )


def test_render_routing_lines_empty_flags_render_double_pipe():
    rules = [{
        "agent": "optional-role", "tier": "optional", "orchestrator_only": False,
        "keywords": ["Irgendwas"], "examples": [],
    }]
    assert render_routing_lines(rules, [], []) == "optional-role||Irgendwas|\n"


def test_render_routing_lines_blank_first_example_raises():
    rules = [{
        "agent": "developer", "tier": "required", "orchestrator_only": False,
        "keywords": ["Bugfix"], "examples": [""],
    }]
    with pytest.raises(SyncError, match="developer"):
        render_routing_lines(rules, [], [])


def test_render_routing_lines_flag_order_and_name_only_flag():
    rules = [{
        "agent": "escalation-role", "tier": "required", "orchestrator_only": True,
        "keywords": ["Eskalation"], "examples": ["Eskaliere"],
    }]
    name_only = [{"agent": "escalation-role", "reason": "nur per Name"}]
    lines = render_routing_lines(rules, [], name_only).splitlines()
    # Fixed flag order: req, rec, orch-only, name-only.
    assert lines[0] == "escalation-role|req,orch-only,name-only|Eskalation|Eskaliere"
    assert lines[1] == "name-only: escalation-role (nur per Name)"


def test_render_routing_lines_keeps_all_keywords():
    rules = [{
        "agent": "dev", "tier": "optional", "orchestrator_only": False,
        "keywords": ["Bugfix", "Refactoring", "Implementierung", "Code schreiben"],
        "examples": [],
    }]
    assert render_routing_lines(rules, [], "") == (
        "dev||Bugfix;Refactoring;Implementierung;Code schreiben|\n"
    )


@pytest.mark.parametrize("keyword", ["Bug;fix", "Bug|fix"])
def test_render_routing_lines_keyword_separator_raises_sync_error(keyword):
    rules = [{
        "agent": "dev-role", "tier": "optional", "orchestrator_only": False,
        "keywords": [keyword], "examples": [],
    }]
    with pytest.raises(SyncError) as excinfo:
        render_routing_lines(rules, [], [])
    message = str(excinfo.value)
    assert "dev-role" in message, "the SyncError must name the role"
    assert keyword in message, "the SyncError must name the offending keyword"


def test_render_routing_lines_pipeline_and_name_only_lines():
    pipelines = [
        {"route": "pipeline", "pipeline": "quick-fix", "keywords": ["Bug fixen", "Hotfix"]},
    ]
    name_only = [
        {"agent": "principal-developer", "reason": "last resort"},
        {"agent": "intern-developer", "reason": "trivial"},
    ]
    assert render_routing_lines([], pipelines, name_only) == (
        "pipeline:quick-fix|Bug fixen;Hotfix\n"
        "name-only: intern-developer (trivial); principal-developer (last resort)\n"
    )


def test_render_routing_lines_empty_input_is_empty_string():
    assert render_routing_lines([], [], []) == ""


# ---------------------------------------------------------------------------
# Language-selected examples via get_routing_rules (AC-69 line-format part)
# ---------------------------------------------------------------------------

_DE_EN_ROLES = (
    "roles:\n"
    "  dev-role:\n"
    "    model: fast\n"
    "    workflow_tier: required\n"
    "    routing:\n"
    "      addressability: keyword\n"
)

_DE_EN_MANIFEST = (
    "schema: 1\n"
    "intents: {}\n"
    "roles:\n"
    "  dev-role:\n"
    "    triggers:\n"
    "    - Canonical-Keyword\n"
    "    examples:\n"
    "      de:\n"
    "      - Deutsches Beispiel\n"
    "      en:\n"
    "      - English example\n"
)


def test_compact_lines_select_language_but_keep_keywords(tmp_path):
    _write_roles(tmp_path, _DE_EN_ROLES, _DE_EN_MANIFEST)
    variables = {k: "false" for k in _BASE_VARIABLES}
    template_roles = {"dev-role"}

    def rendered(language: str) -> str:
        data = get_routing_rules(
            tmp_path, {}, variables, template_roles=template_roles, language=language
        )
        return render_routing_lines(data["rules"], data["pipelines"], []).splitlines()[0]

    de = rendered("Deutsch")
    en = rendered("English")
    assert de == "dev-role|req|Canonical-Keyword|Deutsches Beispiel"
    assert en == "dev-role|req|Canonical-Keyword|English example"
    # Keywords stay canonical/language-neutral — identical in both renders.
    assert de.split("|")[2] == en.split("|")[2] == "Canonical-Keyword"


# ---------------------------------------------------------------------------
# compact branch of build_routing_tool_definitions_for_providers
# ---------------------------------------------------------------------------

def test_default_renders_compact_lines_and_format_json_restores_tool():
    config = {"roles": ["developer", "tester"]}
    rendered = build_routing_tool_definitions_for_providers(
        _AGENT_META_ROOT, config, dict(_BASE_VARIABLES), providers=["Claude", "Continue"]
    )
    for provider in ("Claude", "Continue"):
        assert not rendered[provider].lstrip().startswith("{"), f"{provider}: default is compact"
    # The rollback path still produces the exact legacy tool definition.
    legacy_config = dict(config, **{"routing-overrides": {"format": "json"}})
    legacy = build_routing_tool_definitions_for_providers(
        _AGENT_META_ROOT, legacy_config, dict(_BASE_VARIABLES), providers=["Claude", "Continue"]
    )
    definition = build_routing_tool_definition(_AGENT_META_ROOT, legacy_config, dict(_BASE_VARIABLES))
    assert legacy["Claude"] == render_routing_tool_definition(
        definition, "json", roster_in_harness=True
    )
    assert legacy["Continue"] == render_routing_tool_definition(definition, "yaml_text_block")


def test_compact_default_renders_lines_instead_of_tool_json():
    config = {"roles": ["developer", "tester"]}
    body = build_routing_tool_definitions_for_providers(
        _AGENT_META_ROOT, config, dict(_BASE_VARIABLES), providers=["Claude"]
    )["Claude"]
    assert not body.lstrip().startswith("{"), "compact must not emit the JSON tool envelope"
    assert '"tool"' not in body, "tool{} is absent while ROUTE_INTENT_CALLABLE=false (AC-31)"
    dev_line = next(line for line in body.splitlines() if line.startswith("developer|"))
    # No COMMUNICATION_LANGUAGE in _BASE_VARIABLES → renderer default ("en").
    assert dev_line == (
        "developer|req|Bugfix;Implementierung;Code schreiben;small refactor"
        "|Implement feature X."
    )


def test_compact_not_active_when_route_intent_is_callable(monkeypatch):
    from scripts.lib.delegation_syntax import DelegationSyntaxEngine

    monkeypatch.setattr(
        DelegationSyntaxEngine, "has_route_intent_tool", lambda self, _provider: True
    )
    config = {"roles": ["developer", "tester"]}
    body = build_routing_tool_definitions_for_providers(
        _AGENT_META_ROOT, config, dict(_BASE_VARIABLES), providers=["Claude"]
    )["Claude"]
    # A callable route_intent tool keeps the tool{} definition (capability gate).
    assert json.loads(body)["tool"]["name"] == ROUTING_TOOL_NAME


def test_compact_format_is_scoped_per_provider_override(tmp_path):
    _write_roles(tmp_path, _DE_EN_ROLES, _DE_EN_MANIFEST)
    config = {
        "routing-overrides": {"format": "json"},
        "provider-overrides": {
            "Claude": {"routing-overrides": {"format": "compact"}},
        },
    }
    rendered = build_routing_tool_definitions_for_providers(
        tmp_path, config, dict(_BASE_VARIABLES), providers=["Claude", "Gemini"],
        template_roles={"dev-role"},
    )
    # Claude overrides to compact → line form; Gemini (json format, no roster
    # override) keeps the legacy tool envelope.
    assert not rendered["Claude"].lstrip().startswith("{")
    assert rendered["Claude"].split("|")[0] == "dev-role"
    assert json.loads(rendered["Gemini"])["tool"]["name"] == ROUTING_TOOL_NAME


def test_compact_lines_include_name_only_summary(tmp_path):
    _write_roles(
        tmp_path,
        "roles:\n"
        "  kw-role:\n"
        "    model: fast\n"
        "    workflow_tier: required\n"
        "    routing:\n"
        "      addressability: keyword\n"
        "  named-role:\n"
        "    model: fast\n"
        "    workflow_tier: optional\n"
        "    routing:\n"
        "      addressability: name_only\n"
        "      name_only_reason: Nur per Name erreichbar.\n",
        "schema: 1\n"
        "intents: {}\n"
        "roles:\n"
        "  kw-role:\n"
        "    triggers:\n"
        "    - Keyword-A\n"
        "    examples:\n"
        "    - Beispiel A\n",
    )
    body = build_routing_tool_definitions_for_providers(
        tmp_path, {}, dict(_BASE_VARIABLES), providers=["Gemini"],
        template_roles={"kw-role", "named-role"},
    )["Gemini"]
    assert "kw-role|req|Keyword-A|Beispiel A" in body
    # Gemini has roster_in_harness=false → reduced one-line name_index (E2).
    assert "name-only: named-role (Nur per Name erreichbar.)" in body


# ---------------------------------------------------------------------------
# routing-overrides reach every rendered surface through the RoutingModel
# ---------------------------------------------------------------------------

def _build(overrides: dict | None = None, **config) -> dict:
    config = {"ai-providers": ["Claude", "Gemini"], **config}
    if overrides is not None:
        config["routing-overrides"] = overrides
    active = compute_active_set(config, _AGENT_META_ROOT, _AGENT_META_ROOT, warn_sink=[])
    return build_variables(config, _AGENT_META_ROOT, _AGENT_META_ROOT, active_set=active)[0]


def _blocks(overrides: dict | None = None) -> dict:
    return _build(overrides)["_INTENT_ROUTING_TOOL_DEFS"]


def _role_line(block: str, role: str) -> str:
    return next(line for line in block.splitlines() if line.startswith(f"{role}|"))


def test_priority_override_renders_prio_flag_last():
    for block in _blocks({"roles": {"developer": {
            "priority": 70, "orchestrator_only": True}}}).values():  # AC-2: every provider
        assert _role_line(block, "developer").split("|")[1] == "req,orch-only,prio:70"


def test_no_prio_flag_without_priority():
    for block in _blocks({"roles": {"developer": {"orchestrator_only": True}}}).values():
        assert "prio:" not in block


def test_format_off_renders_empty_block():
    assert _blocks({"format": "off"}) == {"Claude": "", "Gemini": ""}


def test_overrides_reach_triggers_examples_and_name_only():
    block = _blocks({"roles": {
        "tester": {"triggers": ["Regressionslauf"], "examples": ["Starte den Regressionslauf."]},
        "documenter": {"addressability": "name_only", "name_only_reason": "nur auf Zuruf"},
    }})["Gemini"]
    assert _role_line(block, "tester").split("|")[2:] == [
        "Regressionslauf", "Starte den Regressionslauf."]
    assert not any(line.startswith("documenter|") for line in block.splitlines())
    assert "documenter (nur auf Zuruf)" in block


def test_direct_dispatch_override_removes_the_row():
    assert "| `git` |" in _build()["DIRECT_DISPATCH_SECTION"]
    overridden = _build({"roles": {"git": {"direct_dispatch": False}}})
    assert "| `git` |" not in overridden["DIRECT_DISPATCH_SECTION"]


@pytest.mark.parametrize("value,expected", [(True, "true"), (False, "false"), (0, "true")])
def test_detail_file_switch_uses_the_validated_value(value, expected):
    """A wrong type is ignored during the grace period, so the default applies."""
    assert _build({"detail-file": value})["ROUTING_DETAILS_ENABLED"] == expected


@pytest.mark.parametrize("text", ["a{b}", "a`b", "a<b", "a\u200bb", " a"])
def test_render_routing_lines_uses_the_shared_text_rules(text):
    rule = {"agent": "dev-role", "keywords": [text], "examples": []}
    with pytest.raises(SyncError, match="role 'dev-role' keyword: "):
        render_routing_lines([rule], [], [])


def test_model_is_resolved_once_per_build(monkeypatch):
    from scripts.lib import config as config_module

    calls = []
    resolve = config_module.resolve_routing_model
    monkeypatch.setattr(config_module, "resolve_routing_model",
                        lambda *args: calls.append(1) or resolve(*args))
    _build({"roles": {"tester": {"priority": 70}}})
    assert len(calls) == 1
