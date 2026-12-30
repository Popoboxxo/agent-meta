"""Provider-scoped ask-user render values and shared directive block (#1767).

Single seam for the native-ask-user default: resolves the four #1113 render
flags from provider capability data and renders the shared directive snippet
``snippets/agents/ask-user-default.md`` against those values. Pure data-driven:
no provider names, fail-safe to the plain-text/relay fallback when the
capability is absent or false.
"""
from __future__ import annotations

from pathlib import Path

from .ask_user import MAX_OPTIONS
from .frontmatter import load_provider_tools_config
from .log import SyncLog
from .variables import strip_inactive_conditional_blocks, substitute

ASK_USER_DEFAULT_SNIPPET = Path("snippets") / "agents" / "ask-user-default.md"
_FALLBACK_MAX_OPTIONS = 4
_ASK_USER_RENDER_KEYS = (
    "ASK_USER_TOOL_ENABLED",
    "ASK_USER_TOOL_NAME",
    "ASK_USER_MAX_OPTIONS",
    "ASK_USER_RELAY_ENABLED",
    "ASK_USER_DEFAULT_BLOCK",
)


def _has_ask_user_tool(agent_meta_root: Path, provider: str) -> bool:
    """Fail-safe capability lookup mirroring ``has_ask_user_tool`` (#1113)."""
    from .delegation_syntax import DelegationSyntaxEngine

    return DelegationSyntaxEngine(
        config_dir=Path(agent_meta_root) / "config"
    ).has_ask_user_tool(provider)


def _load_block_snippet(path: Path) -> str:
    """Load a block snippet with the canonical inlining transform."""
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            text = text[end + 4:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.strip("\n")


def render_ask_user_block(agent_meta_root: Path, variables: dict) -> str:
    """Render the shared ask-user directive block against *variables*."""
    snippet = _load_block_snippet(
        Path(agent_meta_root) / ASK_USER_DEFAULT_SNIPPET
    )
    if not snippet:
        return ""
    log = SyncLog()
    rendered = substitute(snippet, variables, str(ASK_USER_DEFAULT_SNIPPET), log)
    return strip_inactive_conditional_blocks(rendered, variables, log=log)


def ask_user_render_vars(
    agent_meta_root: Path,
    provider: str,
    *,
    relay_enabled: bool = True,
    force_tool_disabled: bool = False,
) -> dict:
    """Return the provider-scoped ask-user variables including the block.

    ``force_tool_disabled`` renders the fallback-only directive; used for
    shared physical files (multi-provider context/skills targets) where one
    provider's native tool name must not leak into a file another provider
    reads.
    """
    capable = False if force_tool_disabled else _has_ask_user_tool(
        agent_meta_root, provider
    )
    mapping = load_provider_tools_config(agent_meta_root).get("ask_user_tool") or {}
    entry = mapping.get(provider) if isinstance(mapping.get(provider), dict) else {}
    raw_max = entry.get("max_options", _FALLBACK_MAX_OPTIONS)
    max_options = (
        raw_max
        if isinstance(raw_max, int)
        and not isinstance(raw_max, bool)
        and raw_max > 0
        else _FALLBACK_MAX_OPTIONS
    )
    variables = {
        "ASK_USER_TOOL_ENABLED": "true" if capable else "false",
        "ASK_USER_TOOL_NAME": (entry.get("name") or "") if capable else "",
        "ASK_USER_MAX_OPTIONS": str(min(MAX_OPTIONS, max_options)),
        "ASK_USER_RELAY_ENABLED": "true" if relay_enabled else "false",
    }
    variables["ASK_USER_DEFAULT_BLOCK"] = render_ask_user_block(
        agent_meta_root, variables
    )
    return variables


def neutral_ask_user_vars(
    agent_meta_root: Path, *, relay_enabled: bool = True
) -> dict:
    """Fallback-only values for shared physical files.

    ``relay_enabled`` defaults to true so a shared rule body still carries the
    plain-text/relay fallback directive; only the native tool name is dropped
    (never leaked into a file another provider reads).
    """
    variables = {
        "ASK_USER_TOOL_ENABLED": "false",
        "ASK_USER_TOOL_NAME": "",
        "ASK_USER_MAX_OPTIONS": str(_FALLBACK_MAX_OPTIONS),
        "ASK_USER_RELAY_ENABLED": "true" if relay_enabled else "false",
    }
    variables["ASK_USER_DEFAULT_BLOCK"] = render_ask_user_block(
        agent_meta_root, variables
    )
    return variables


__all__ = [
    "ASK_USER_DEFAULT_SNIPPET",
    "ask_user_render_vars",
    "neutral_ask_user_vars",
    "render_ask_user_block",
]
