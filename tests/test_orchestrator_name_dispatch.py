"""Orchestrator name-dispatch contract in the routing fallback (AC A9).

Spec ``docs/specs/2026-09-19-dynamic-routing-template-slimming.md`` AC A9:
when no callable ``route_intent`` tool is registered, §3 of the generated
orchestrator prompt must instruct the orchestrator to resolve the target from
the routing block (line form, ``name-only: <role>`` lines). ``name-only`` roles
are reached only when the user names them explicitly; no ``name_index`` is
referenced. The rendered ``INTENT_ROUTING_TOOLS`` payload must still carry the
``name_only`` entries (prompt-text + payload assertion).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

_AGENT_META_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_AGENT_META_ROOT / "scripts"))

from lib.agent_sync import _build_provider_vars  # noqa: E402
from lib.config import build_variables, load_config  # noqa: E402
from lib.delegation_syntax import DelegationSyntaxEngine  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.providers import load_providers_config, resolve_providers  # noqa: E402
from lib.variables import strip_inactive_conditional_blocks, substitute  # noqa: E402


def _active_provider() -> str:
    """First active provider of this repo's own config (never hardcoded)."""
    config = load_config(_AGENT_META_ROOT / ".meta-config" / "project.yaml")
    provider_config = load_providers_config(_AGENT_META_ROOT)
    active_providers = resolve_providers(config, provider_config)
    assert active_providers, "no active providers resolved from this repo's config"
    return active_providers[0]


def _build_variables() -> dict:
    config = load_config(_AGENT_META_ROOT / ".meta-config" / "project.yaml")
    # PR 4.1 renders compact routing lines by default; pin the legacy tool
    # envelope so the structured payload assertions below remain parseable.
    config["routing-overrides"] = {"format": "json"}
    variables, _ = build_variables(config, _AGENT_META_ROOT, _AGENT_META_ROOT)
    return variables


def _provider_with_name_index() -> str:
    """Active provider whose roster is not in the harness (name_index survives)."""
    config = load_config(_AGENT_META_ROOT / ".meta-config" / "project.yaml")
    provider_config = load_providers_config(_AGENT_META_ROOT)
    active = resolve_providers(config, provider_config)
    capabilities = yaml.safe_load(
        (_AGENT_META_ROOT / "config" / "provider-capabilities.yaml").read_text(
            encoding="utf-8"
        )
    )["capabilities"]
    for provider in active:
        if not capabilities[provider].get("roster_in_harness"):
            return provider
    pytest.fail("no active provider without roster_in_harness")


def _render_section3(provider: str, route_intent_callable: bool = False) -> str:
    """Render the template's §3 exactly like the sync pipeline (substitute,
    then strip inactive conditionals) so the capability branch is observable."""
    template = (
        _AGENT_META_ROOT / "agents" / "1-generic" / "orchestrator.md"
    ).read_text(encoding="utf-8")
    section = template[
        template.index("## 3. Intent routing"):
        template.index("## 4.")
    ]
    merged = _build_provider_vars({}, provider, _build_variables(), _AGENT_META_ROOT,
                                   active_set=frozenset())
    merged["ROUTE_INTENT_CALLABLE"] = "true" if route_intent_callable else "false"
    rendered = substitute(section, merged, "test", SyncLog())
    return strip_inactive_conditional_blocks(rendered, merged)


def _rendered_routing_payload(provider: str) -> dict:
    """Parse the rendered ``INTENT_ROUTING_TOOLS`` payload in the provider's
    own handoff format (json vs yaml_text_block)."""
    merged = _build_provider_vars({}, provider, _build_variables(), _AGENT_META_ROOT,
                                   active_set=frozenset())
    rendered = substitute(
        "before\n\n{{INTENT_ROUTING_TOOLS}}\n\nafter", merged, "test", SyncLog()
    )
    body = rendered.strip().removeprefix("before").removesuffix("after").strip()
    engine = DelegationSyntaxEngine(config_dir=_AGENT_META_ROOT / "config")
    tool_format = str(engine.get_capabilities(provider).get("handoff_format") or "")
    if tool_format == "json":
        return json.loads(body)
    if tool_format == "yaml_text_block":
        return yaml.safe_load(body)
    pytest.fail(f"{provider}: unexpected handoff_format '{tool_format}'")


def test_fallback_branch_reaches_name_only_roles_by_name_only():
    """``ROUTE_INTENT_CALLABLE=false`` (all providers today): the fallback must
    say that ``name-only`` roles are reached only when the user names them,
    while the unregistered-tool mandate stays suppressed and the
    no-tool-invention sentence stays verbatim."""
    provider = _active_provider()
    engine = DelegationSyntaxEngine(config_dir=_AGENT_META_ROOT / "config")
    assert engine.has_route_intent_tool(provider) is False

    rendered = _render_section3(provider)
    assert "kein** natives `route_intent`-Tool registriert" in rendered
    assert "**Erfinde keinen Tool-Aufruf.**" in rendered
    assert "`name-only`" in rendered
    assert "nur bei ausdrücklicher Nennung" in rendered
    assert "Rufe `route_intent` auf, BEVOR du delegierst" not in rendered
    assert "{{else}}" not in rendered
    assert "ROUTE_INTENT_CALLABLE" not in rendered


def test_callable_branch_keeps_route_intent_sentence():
    """``ROUTE_INTENT_CALLABLE=true``: the native-tool sentence is unchanged and
    the fallback sentence is absent (pinned for the callable runtime)."""
    provider = _active_provider()
    rendered = _render_section3(provider, route_intent_callable=True)
    assert "Rufe `route_intent` auf, BEVOR du delegierst" in rendered
    assert "kein** natives `route_intent`-Tool registriert" not in rendered
    assert "nie parallel zum Dispatch, nie als Selbstauskunft" in rendered


@pytest.mark.parametrize("estimator_active", [False, True])
@pytest.mark.parametrize("developer_tiers", [False, True])
def test_step4_names_estimator_only_when_both_flags_on(estimator_active, developer_tiers):
    """Step 4 (tie / unclear target) names ``effort-estimator`` only when the
    estimator AND developer tiers are on; the single question per §11 stays."""
    provider = _active_provider()
    template = (
        _AGENT_META_ROOT / "agents" / "1-generic" / "orchestrator.md"
    ).read_text(encoding="utf-8")
    section = template[
        template.index("## 3. Intent routing"):
        template.index("## 4.")
    ]
    merged = _build_provider_vars({}, provider, _build_variables(), _AGENT_META_ROOT,
                                   active_set=frozenset())
    merged["ROLE_EFFORT_ESTIMATOR_ACTIVE"] = "true" if estimator_active else "false"
    merged["DEVELOPER_TIERS_ENABLED"] = "true" if developer_tiers else "false"
    merged["ROUTE_INTENT_CALLABLE"] = "false"
    rendered = strip_inactive_conditional_blocks(
        substitute(section, merged, "test", SyncLog()), merged
    )
    step4 = next(
        line for line in rendered.splitlines() if line.startswith("4. **Gleichstand**")
    )
    assert ("effort-estimator" in step4) == (estimator_active and developer_tiers)
    assert step4.count("genau eine Rückfrage nach §11") == 1


def test_intent_routing_payload_carries_name_only_entries():
    """The generated routing payload contains the ``name_only`` entries that the
    fallback contract routes through — sorted by ``agent`` and with a reason."""
    provider = _provider_with_name_index()
    parsed = _rendered_routing_payload(provider)

    name_index = parsed["routing"]["name_index"]
    assert name_index, "name_index is empty"
    assert name_index == sorted(name_index, key=lambda entry: entry["agent"])

    name_only = [entry for entry in name_index if entry["addressability"] == "name_only"]
    assert name_only, "no name_only entry in the routing payload"
    intern = next((entry for entry in name_only if entry["agent"] == "intern-developer"), None)
    assert intern is not None, "intern-developer missing from the name_only entries"
    assert intern["name_only_reason"], "name_only entry carries no name_only_reason"
