"""Ask-user capability strip and native mappings on the transform layer.

Covers SPEC-ask-user-tool-2026-12-11 IC-1 on ``provider_transform``:
a provider without ``ask_user_tool`` never receives the canonical
``AskUserQuestion`` token in its final frontmatter tools -- in every tools
mode (keep/skip/filter/map/remove) -- and the drop is silent (no WARNING:
the token is capability-gated, not unknown). A capable provider keeps the
token, the Gemini CLI surface renders its native tool name through the
``tool-name-map`` and the Opencode permission maps the token to ``question``.
"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from scripts.lib.log import SyncLog
from scripts.lib.provider_transform import transform_agent_content_for_provider
from scripts.lib.providers import (
    load_provider_capabilities,
    load_providers_config,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

_AGENT_CONTENT = (
    "---\n"
    "name: template-orchestrator\n"
    'version: "0.101.0"\n'
    "description: old description\n"
    "tools:\n"
    "  - Read\n"
    "  - AskUserQuestion\n"
    "---\n"
    "\n"
    "Koordiniert alle Entwicklungsaufgaben.\n"
    "Body-Ende.\n"
)

_CAPABLE = ("Claude", "Opencode", "Gemini")
_PROVIDERS = (
    "Claude", "Opencode", "Gemini", "Continue", "Copilot",
    "Mammouth", "Codex", "ZCode", "KimiCode",
)
_INCAPABLE = tuple(p for p in _PROVIDERS if p not in _CAPABLE)
_MODES = ("keep", "skip", "filter", "map", "remove")
_CAPABILITIES = load_provider_capabilities(REPO_ROOT)


def _render(provider: str, *, mode: str | None = None,
            project_config: dict | None = None):
    """Render the synthetic orchestrator for one provider; return (text, log)."""
    provider_config = load_providers_config(REPO_ROOT, project_config or {})
    if mode is not None:
        provider_config[provider]["agent-transform"]["tools-format"] = mode
    log = SyncLog()
    target_path = (
        REPO_ROOT
        / provider_config[provider].get("agents_dir", ".agents")
        / "orchestrator.md"
    )
    text = transform_agent_content_for_provider(
        _AGENT_CONTENT,
        provider,
        "orchestrator",
        "orchestrator",
        "desc",
        "1-generic/orchestrator.md@0.101.0",
        project_config or {},
        REPO_ROOT,
        REPO_ROOT,
        target_path,
        provider_config,
        log,
        provider_capabilities=_CAPABILITIES,
    )
    return text, log


def _frontmatter(text: str) -> dict:
    parsed = yaml.safe_load(text.split("---", 2)[1])
    assert isinstance(parsed, dict)
    return parsed


def _tool_names(text: str) -> list:
    """Frontmatter tool names, for both the list and the mapped object form."""
    tools = _frontmatter(text).get("tools")
    if isinstance(tools, dict):
        return list(tools)
    return list(tools or [])


def _ask_user_warnings(log: SyncLog) -> list:
    return [w for w in log.warnings if "AskUserQuestion" in w]


# --- AU-08: silent capability strip ------------------------------------------

@pytest.mark.parametrize("provider", _INCAPABLE)
@pytest.mark.parametrize("mode", _MODES)
def test_ask_user_strip_matrix(provider, mode):
    """A false-capability provider loses the token in every tools mode, silently."""
    text, log = _render(provider, mode=mode)

    # Text-level: Codex renders TOML without a frontmatter tools field, so the
    # token must be gone from the whole render, not only from a tools list.
    assert "AskUserQuestion" not in text, (
        f"{provider}: tools mode {mode!r} leaked the ask-user token to a "
        "provider without the ask_user_tool capability"
    )
    assert not _ask_user_warnings(log), (
        "the capability strip must be silent (no WARNING for a "
        f"capability-gated token): {log.warnings!r}"
    )


@pytest.mark.parametrize("provider", _CAPABLE)
@pytest.mark.parametrize("mode", _MODES)
def test_ask_user_token_kept_for_capable_provider(provider, mode):
    """A true-capability provider keeps the token on its native surface."""
    text, log = _render(provider, mode=mode)

    assert not _ask_user_warnings(log), log.warnings
    if provider == "Opencode":
        # Opencode renders a permission map, not a tools list; the native
        # mapping is asserted by
        # test_opencode_permission_maps_ask_user_question_to_question.
        assert _frontmatter(text).get("permission", {}).get("question") == "allow"
    elif mode == "remove":
        # remove drops the whole tools field, capability or not.
        assert _tool_names(text) == []
    else:
        assert "AskUserQuestion" in _tool_names(text)


# --- AU-09: native surfaces (Opencode permission, Gemini name map) ----------

def _gemini(profile: str) -> str:
    text, _log = _render(
        "Gemini",
        project_config={"provider-options": {"Gemini": {"surface-profile": profile}}},
    )
    return text


def test_opencode_permission_maps_ask_user_question_to_question():
    """The Opencode permission comes from the mapping, not the default allow."""
    text, _log = _render("Opencode")
    permission = _frontmatter(text).get("permission") or {}

    assert permission.get("question") == "allow", (
        "AskUserQuestion must map to the opencode `question` permission "
        "(the harness default allow is not a contract)"
    )


def test_gemini_cli_renders_native_ask_user_name():
    """The Gemini CLI surface renders the native name via tool-name-map."""
    names = _tool_names(_gemini("gemini-cli"))

    assert "ask_user" in names
    assert "AskUserQuestion" not in names


def test_antigravity_surface_stays_live_open():
    """Antigravity has no verified ask-user name: relay stays the default (OQ-4)."""
    names = _tool_names(_gemini("antigravity"))

    assert "ask_user" not in names
    # Pins the current behavior: the canonical token survives untranslated on
    # the unverified surface (no tool-name-map entry). The guide degrades to
    # the relay at runtime; stripping the token would need surface-aware
    # capability resolution, which contradicts the provider-wide OQ-3a
    # default. Revisit with the #860 probe.
    assert "AskUserQuestion" in names
    # The capability is provider-wide (OQ-3 default a); only the unverified
    # surface degrades to the relay at runtime.
    assert _CAPABILITIES["Gemini"]["ask_user_tool"] is True
