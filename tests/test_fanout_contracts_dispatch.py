"""#1395 (IC-1395, AC-1395-4): rule ``fanout.dispatch-tool-missing``.

The rule fires ONLY for providers / resolved surface profiles whose
``agent-transform`` sets ``native-dispatch-tool: inject``. A fixture provider
(synthetic registry/capabilities/whitelist, not Gemini) proves each negative
condition; the real config proves that no other provider gains a finding.

Run: python -m pytest tests/test_fanout_contracts_dispatch.py -q
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from scripts.lib.consistency.dispatch_tool_contract import (  # noqa: E402
    CHECK_DISPATCH_TOOL_MISSING,
    check_dispatch_tool_contract,
)
from scripts.lib.consistency.fanout_contracts import check_fanout_backend_contract  # noqa: E402

_FX = "FixtureProvider"


@pytest.fixture
def fresh_provider_tools_cache(monkeypatch):
    """Reset the process-wide provider-tools cache for tests reading the real config.

    ``load_provider_tools_config`` ignores its root argument after the first call,
    so another test may leave an empty cache behind. The package can be imported
    as ``scripts.lib`` or ``lib`` -- reset every loaded module object.
    """
    for name in ("scripts.lib.frontmatter", "lib.frontmatter"):
        module = sys.modules.get(name)
        if module is not None:
            monkeypatch.setattr(module, "_provider_tools_cache", None)


def _registry(*, inject: bool = True, profile_inject: bool = False) -> dict:
    entry: dict = {"agents_dir": ".fx/agents"}
    if inject:
        entry["agent-transform"] = {"native-dispatch-tool": "inject"}
    if profile_inject:
        entry["surface-profiles"] = {"special": {
            "dispatch_tool": "fx_dispatch",
            "agent-transform": {"native-dispatch-tool": "inject"},
        }}
    return {_FX: entry}


def _caps(dispatch="fx_dispatch", native=("fx_dispatch",)) -> dict:
    entry: dict = {"native_agent_tools": list(native)}
    if dispatch is not None:
        entry["dispatch_tool"] = dispatch
    return {_FX: entry}


_TOOLS = {_FX.lower(): ["Read", "fx_dispatch"]}


def _findings(registry, caps, tools=_TOOLS):
    return check_dispatch_tool_contract(registry, caps, tools)


def _checks(findings):
    return [(f.check, f.severity.value) for f in findings]


def test_complete_inject_provider_has_no_finding():
    assert _findings(_registry(), _caps()) == []


def test_missing_dispatch_tool_is_an_error():
    findings = _findings(_registry(), _caps(dispatch=None))
    assert _checks(findings) == [(CHECK_DISPATCH_TOOL_MISSING, "ERROR")]
    assert _FX in findings[0].message and "dispatch_tool" in findings[0].message


def test_dispatch_tool_not_in_native_agent_tools_is_an_error():
    findings = _findings(_registry(), _caps(native=("other",)))
    assert _checks(findings) == [(CHECK_DISPATCH_TOOL_MISSING, "ERROR")]
    assert "native_agent_tools" in findings[0].message


def test_dispatch_tool_not_in_whitelist_is_an_error():
    findings = _findings(_registry(), _caps(), {_FX.lower(): ["Read"]})
    assert _checks(findings) == [(CHECK_DISPATCH_TOOL_MISSING, "ERROR")]
    assert "provider-tools.yaml" in findings[0].message


def test_mixed_case_whitelist_key_matches_the_provider():
    """B22: the whitelist key is matched case-insensitively, not by lowercasing."""
    # Registry spells the provider in mixed case; the whitelist key does too.
    assert _findings(_registry(), _caps(), {_FX: ["Read", "fx_dispatch"]}) == []
    # ... and a lowercase registry provider matches a mixed-case document key.
    assert _findings(_registry(), _caps(), {_FX.upper(): ["Read", "fx_dispatch"]}) == []


def test_missing_whitelist_still_names_the_provider():
    findings = _findings(_registry(), _caps(), {"unrelated": ["Read"]})
    assert _checks(findings) == [(CHECK_DISPATCH_TOOL_MISSING, "ERROR")]
    assert f"'{_FX.lower()}'" in findings[0].message


def test_provider_without_inject_gets_no_finding():
    assert _findings(_registry(inject=False), _caps(dispatch=None, native=())) == []


def test_profile_that_sets_inject_is_checked_but_other_profiles_are_not():
    registry = _registry(inject=False, profile_inject=True)
    findings = _findings(registry, _caps(native=("other",)))
    assert _checks(findings) == [(CHECK_DISPATCH_TOOL_MISSING, "ERROR")]
    assert "special" in findings[0].message
    assert _findings(registry, _caps()) == []


def test_profile_dispatch_tool_overrides_capability_value():
    registry = _registry(inject=False, profile_inject=True)
    # The profile value (fx_dispatch) wins over the capability value.
    assert _findings(registry, _caps(dispatch="elsewhere", native=("fx_dispatch",))) == []
    findings = _findings(registry, _caps(dispatch="elsewhere", native=("elsewhere",)))
    assert _checks(findings) == [(CHECK_DISPATCH_TOOL_MISSING, "ERROR")]


def test_malformed_inputs_never_raise():
    assert check_dispatch_tool_contract(None, None, None) == []
    assert check_dispatch_tool_contract({_FX: "x"}, {_FX: 1}, []) == []


def test_real_config_has_no_dispatch_tool_finding(fresh_provider_tools_cache):
    findings = check_fanout_backend_contract(_REPO_ROOT)
    assert [f for f in findings if f.check == CHECK_DISPATCH_TOOL_MISSING] == []


def test_real_config_only_antigravity_profile_injects():
    doc = yaml.safe_load((_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))
    injecting = []
    for provider, entry in doc["providers"].items():
        if (entry.get("agent-transform") or {}).get("native-dispatch-tool") == "inject":
            injecting.append((provider, None))
        for name, body in (entry.get("surface-profiles") or {}).items():
            if ((body or {}).get("agent-transform") or {}).get("native-dispatch-tool") == "inject":
                injecting.append((provider, name))
    assert injecting == [("Gemini", "antigravity")]


def test_fixture_root_without_registry_skips_the_rule(tmp_path):
    # A root with only capabilities/syntax (no ai-providers.yaml) stays clean.
    root = tmp_path / "root"
    (root / "config").mkdir(parents=True)
    for name in ("provider-capabilities.yaml", "delegation-syntax.yaml"):
        (root / "config" / name).write_text(
            (_REPO_ROOT / "config" / name).read_text(encoding="utf-8"), encoding="utf-8")
    findings = check_fanout_backend_contract(root)
    assert [f for f in findings if f.check == CHECK_DISPATCH_TOOL_MISSING] == []


def test_no_provider_name_branch_in_the_rule_module():
    path = _REPO_ROOT / "scripts" / "lib" / "consistency" / "dispatch_tool_contract.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    banned = {"gemini", "antigravity", "gemini-cli", "claude", "kimi", "codex", "opencode"}
    literals = {
        node.value.lower() for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    assert not any(any(b in lit for b in banned) for lit in literals if len(lit) < 40), literals
    assert len(path.read_text(encoding="utf-8").splitlines()) < 600


@pytest.mark.parametrize("module", ["provider_transform.py", "surface_view.py"])
def test_no_provider_name_branch_in_injection(module):
    source = (_REPO_ROOT / "scripts" / "lib" / module).read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            names = [c.value for c in [node.left, *node.comparators] if isinstance(c, ast.Constant)]
            assert not any(isinstance(n, str) and n in {"Gemini", "gemini-cli", "antigravity"} for n in names)


# ---------------------------------------------------------------------------
# #1594 B15: the engine is bound deterministically, before the registry branch
# ---------------------------------------------------------------------------

def test_engine_is_bound_before_the_registry_conditional(tmp_path, monkeypatch):
    """The per-provider loop resolves through ``engine``; binding it inside an
    ``if`` made the name available only conditionally. A registry-less root must
    still construct the engine (cheap, lazy) instead of leaving it unbound.
    """
    from scripts.lib.consistency import fanout_contracts

    created: list = []

    class _SpyEngine:
        def __init__(self, config_dir=None):
            created.append(config_dir)

        @property
        def capabilities_registry(self):
            raise AssertionError(
                "a missing registry file must not be read")

    monkeypatch.setattr(fanout_contracts, "DelegationSyntaxEngine", _SpyEngine)

    findings = fanout_contracts.check_fanout_backend_contract(tmp_path)

    assert created, "engine must be bound unconditionally"
    assert [f.check for f in findings] == ["fanout.capabilities-missing"]
    assert findings[0].severity.name == "ERROR"


def test_missing_registry_still_fails_closed_without_raising(tmp_path):
    """The branch where the conditional is false: ERROR finding, no crash."""
    findings = check_fanout_backend_contract(tmp_path)

    assert [f.check for f in findings] == ["fanout.capabilities-missing"]
    assert findings[0].severity.name == "ERROR"
    assert "does not exist" in findings[0].message
