"""Ask-user capability matrix and provider tool mapping (#1113, AU-01/AU-02).

Data invariants over ``config/provider-capabilities.yaml`` and
``config/provider-tools.yaml``: every registered provider declares
``ask_user_tool``, the initial matrix is Claude/Opencode/Gemini only, and every
``true`` provider has a non-empty native tool mapping that is also present in
its ``provider-tools.yaml`` whitelist. The resolver is fail-safe ``False``.
"""
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

_CAPABILITIES = REPO_ROOT / "config" / "provider-capabilities.yaml"
_TOOLS = REPO_ROOT / "config" / "provider-tools.yaml"

# The ten registered providers (issue #1113 spec §3; Hermes added as the
# opt-in provider target, issue #800 -- it declares ask_user_tool: false).
_PROVIDERS = (
    "Claude", "Opencode", "Gemini", "Continue", "Copilot",
    "Mammouth", "Codex", "ZCode", "KimiCode", "Hermes",
)
# Initial true matrix (D7): documented best-practice evidence only.
_CAPABLE = ("Claude", "Opencode", "Gemini")


def _load(path):
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _caps():
    return _load(_CAPABILITIES).get("capabilities") or {}


def _tools():
    return _load(_TOOLS)


# --- AU-01: capability matrix + mapping -------------------------------------

def test_capability_matrix_declared():
    """Every provider declares the key; only Claude/Opencode/Gemini are true."""
    caps = _caps()

    missing = [p for p in _PROVIDERS if "ask_user_tool" not in (caps.get(p) or {})]
    assert not missing, (
        f"missing ask_user_tool capability for {missing} — every registered "
        "provider must declare the key explicitly (REQ-1113-01)"
    )
    declared = {p: caps[p]["ask_user_tool"] for p in _PROVIDERS}
    assert all(isinstance(v, bool) for v in declared.values()), declared
    assert {p for p, v in declared.items() if v} == set(_CAPABLE), declared


def test_mapping_invariant():
    """A true capability has a name, the 4-option limit and a whitelist token.

    A false capability must not carry the token in its whitelist (AC-2: the
    token is dropped for providers without capability).
    """
    caps = _caps()
    tools = _tools()
    mapping = tools.get("ask_user_tool") or {}

    for provider in _PROVIDERS:
        whitelist = tools.get(provider.lower()) or []
        if caps[provider]["ask_user_tool"]:
            entry = mapping.get(provider) or {}
            assert set(entry) >= {"name", "max_options", "multi_select", "free_text"}, (
                f"{provider}: incomplete ask_user_tool mapping {entry!r}"
            )
            assert entry["name"], f"{provider}: native tool name must not be empty"
            assert entry["max_options"] == 4, (
                f"{provider}: max_options must be the conservative 4 (OQ-2)"
            )
            assert "AskUserQuestion" in whitelist, (
                f"{provider}: AskUserQuestion missing from the provider whitelist"
            )
        else:
            assert "AskUserQuestion" not in whitelist, (
                f"{provider}: AskUserQuestion must not be whitelisted without "
                "the ask_user_tool capability"
            )


def test_mapping_nullable_fields():
    """multi_select/free_text are true|false|null; null = attempt, degrade once."""
    mapping = _tools().get("ask_user_tool") or {}

    for provider, entry in mapping.items():
        for key in ("multi_select", "free_text"):
            assert entry.get(key) in (True, False, None), (
                f"{provider}.{key} must be true|false|null, got {entry.get(key)!r}"
            )

    assert mapping["Claude"]["multi_select"] is None
    assert mapping["Claude"]["free_text"] is None
    assert mapping["Opencode"]["multi_select"] is None
    assert mapping["Opencode"]["free_text"] is None
    assert mapping["Gemini"]["multi_select"] is True
    assert mapping["Gemini"]["free_text"] is True


# --- AU-02: resolver fail-safe ----------------------------------------------

def _engine():
    from lib.delegation_syntax import DelegationSyntaxEngine

    return DelegationSyntaxEngine(config_dir=REPO_ROOT / "config")


def test_has_ask_user_tool_known_providers():
    engine = _engine()

    assert engine.has_ask_user_tool("Claude") is True
    assert engine.has_ask_user_tool("Opencode") is True
    assert engine.has_ask_user_tool("Gemini") is True
    for provider in _PROVIDERS:
        if provider not in _CAPABLE:
            assert engine.has_ask_user_tool(provider) is False, provider


def test_has_ask_user_tool_unknown_provider_is_false():
    assert _engine().has_ask_user_tool("NotAProvider") is False


def test_has_ask_user_tool_missing_key_is_false(tmp_path):
    """A provider dict without the key resolves fail-safe False, no exception."""
    from lib.delegation_syntax import DelegationSyntaxEngine

    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "provider-capabilities.yaml").write_text(
        "capabilities:\n  Claude:\n    route_intent_tool: false\n",
        encoding="utf-8",
    )
    engine = DelegationSyntaxEngine(config_dir=config_dir)

    assert engine.has_ask_user_tool("Claude") is False
