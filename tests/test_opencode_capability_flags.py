"""Opt-in OpenCode mechanics behind capability flags (issue #1534).

Split from #1419 (audit finding 12). The documented OpenCode mechanics are
adopted one capability flag at a time, every flag defaulting to ``false`` so the
default sync output stays byte-identical.

Contract under test:

1. Data invariant: every registered provider declares all 15 flags explicitly
   as booleans and every one defaults to ``false`` (opt-in).
2. Documentation: each flag's capability-header group records its doc URL and
   the retrieval date (2026-11-30).
3. Strict reading: only a real bool ``true`` enables a flag.
4. Provider-agnostic: the modules that consume the flags never compare against
   a registered provider name (the behaviour hangs off capability data).

Run: python3 -m pytest tests/test_opencode_capability_flags.py -v
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.providers import provider_capability_flag_enabled  # noqa: E402
from tests.capability_docs import assert_flag_documented  # noqa: E402

_CAPABILITIES = _REPO_ROOT / "config" / "provider-capabilities.yaml"
_AI_PROVIDERS = _REPO_ROOT / "config" / "ai-providers.yaml"

#: Every flag added for #1534 -> the doc URL of its capability group.
FLAG_DOC_URLS: dict[str, tuple[str, ...]] = {
    "opencode-permission-external-directory": (
        "https://opencode.ai/docs/permissions",
    ),
    "opencode-plugin-hook-execute-after": (
        "https://opencode.ai/docs/build/plugins/server/",
    ),
    "opencode-plugin-hook-shell-create-before": (
        "https://opencode.ai/docs/build/plugins/server/",
    ),
    "opencode-plugin-hook-session-compaction": (
        "https://opencode.ai/docs/build/plugins/server/",
    ),
    "opencode-plugin-hook-session-context": (
        "https://opencode.ai/docs/build/plugins/server/",
    ),
    "opencode-plugin-hook-session-prompt": (
        "https://opencode.ai/docs/build/plugins/server/",
    ),
    "opencode-skill-autoinvoke-metadata": ("https://opencode.ai/docs/skills",),
    "opencode-skill-disable-model-invocation": ("https://opencode.ai/docs/skills",),
    "opencode-agent-hidden": ("https://opencode.ai/docs/agents",),
    "opencode-agent-color": ("https://opencode.ai/docs/agents",),
    "opencode-agent-steps": ("https://opencode.ai/docs/agents",),
    "opencode-command-subagent": ("https://opencode.ai/docs/commands",),
    "opencode-command-model-variant": ("https://opencode.ai/docs/commands",),
    "opencode-config-instructions": ("https://opencode.ai/docs/config",),
    "opencode-mcp-protocol": ("https://opencode.ai/docs/mcp-servers",),
}

ALL_FLAGS = tuple(FLAG_DOC_URLS)

#: Modules that consume the #1534 flags and must stay provider-agnostic.
_CONSUMER_MODULES = (
    "provider_transform.py",
    "runtime_gate.py",
    "skill_channel.py",
    "commands.py",
    "opencode_v2_config.py",
    "mcp_provider_config.py",
    "rules.py",
    "mcp.py",
    "external_tools.py",
    "context.py",
)


def _providers() -> dict:
    with _CAPABILITIES.open(encoding="utf-8") as f:
        return yaml.safe_load(f)["capabilities"]


# --- 1. data invariant ------------------------------------------------------


def test_every_registered_provider_declares_every_flag():
    """Every provider carries all 15 flags explicitly, as a bool, default false."""
    providers = _providers()
    assert providers, "sanity: no providers in provider-capabilities.yaml"
    for name, caps in providers.items():
        for flag in ALL_FLAGS:
            assert flag in caps, f"{name}: missing {flag}"
            assert isinstance(caps[flag], bool), f"{name}.{flag} must be a bool"
            assert caps[flag] is False, (
                f"{name}.{flag} must default to false (opt-in, #1534)"
            )


# --- 2. documentation -----------------------------------------------------


def test_flags_document_their_doc_url_and_retrieval_date():
    """AC-1534-1: every flag records the doc URL and the retrieval date."""
    header = _CAPABILITIES.read_text(encoding="utf-8").split("capabilities:", 1)[0]
    for flag, urls in FLAG_DOC_URLS.items():
        assert_flag_documented(header, flag, urls)


# --- 3. strict reading -----------------------------------------------------


@pytest.mark.parametrize(
    "value", [None, 0, 1, "true", "True", "yes", [], {}, 1.0],
)
def test_non_bool_never_enables(value):
    assert provider_capability_flag_enabled({"flag": value}, "flag") is False


def test_real_bool_true_enables():
    assert provider_capability_flag_enabled({"flag": True}, "flag") is True
    assert provider_capability_flag_enabled({"flag": False}, "flag") is False
    assert provider_capability_flag_enabled({}, "flag") is False
    assert provider_capability_flag_enabled(None, "flag") is False


# --- 4. provider-agnostic --------------------------------------------------


def _docstring_constants(tree: ast.AST) -> set[int]:
    """``id()`` of ``Constant`` nodes that are module/class/function docstrings."""
    found: set[int] = set()
    for parent in ast.walk(tree):
        if not isinstance(
            parent, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            continue
        body = parent.body
        if (
            body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            found.add(id(body[0].value))
    return found


def test_consumer_modules_never_branch_on_a_provider_name():
    """AC-1534-4: the behaviour hangs off a capability flag, not a provider name.

    Static AST scan: a registered provider-name literal as an operand of any
    comparison is a provider branch. Docstrings are ignored (they document the
    rule without executing it).
    """
    names = set(
        (yaml.safe_load(_AI_PROVIDERS.read_text(encoding="utf-8")).get("providers") or {})
    )
    assert names, "config/ai-providers.yaml declares no registered providers"
    offenders: list[str] = []
    for module in _CONSUMER_MODULES:
        tree = ast.parse(
            (_REPO_ROOT / "scripts" / "lib" / module).read_text(encoding="utf-8")
        )
        docstrings = _docstring_constants(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Compare):
                continue
            for operand in (node.left, *node.comparators):
                for sub in ast.walk(operand):
                    if (
                        isinstance(sub, ast.Constant)
                        and isinstance(sub.value, str)
                        and sub.value in names
                        and id(sub) not in docstrings
                    ):
                        offenders.append(
                            f"{module}:{sub.lineno}: compares provider name "
                            f"{sub.value!r}"
                        )
    assert offenders == [], "\n".join(sorted(offenders))
