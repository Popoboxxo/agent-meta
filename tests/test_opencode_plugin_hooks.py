"""Opt-in OpenCode plugin hooks (issue #1534).

The generated OpenCode v2 runtime-gate plugin can register the documented
plugin hooks ``execute.after``, shell ``create.before`` and the session
``compaction``/``context``/``prompt`` hooks. Each registration is its own
capability flag, defaults to off, and is OBSERVE-ONLY: it never mutates the
event, never blocks and never changes MODE/STRICT.

Contract under test: default render byte-identical, one flag renders exactly
one hook, non-bool values never enable, and the writer deploys the opt-in
artifact through the capability data only.

Run: python3 -m pytest tests/test_opencode_plugin_hooks.py -v
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import runtime_gate  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_TEMPLATE = (
    _REPO_ROOT / "templates/plugins/runtime-gate.opencode-v2-plugin.js.tmpl"
).read_text(encoding="utf-8")

#: capability flag -> the JS registration it must produce.
_HOOKS = {
    "opencode-plugin-hook-execute-after": 'ctx.tool.hook("execute.after"',
    "opencode-plugin-hook-shell-create-before": 'ctx.shell.hook("create.before"',
    "opencode-plugin-hook-session-compaction": 'ctx.session.hook("compaction"',
    "opencode-plugin-hook-session-context": 'ctx.session.hook("context"',
    "opencode-plugin-hook-session-prompt": 'ctx.session.hook("prompt"',
}

_PC = {
    "Opencode": {
        "has_plugins": True,
        "plugin_dir": ".opencode/plugins",
        "plugin_ext": ".js",
        "plugin_protocol": "opencode-plugin-v2-js",
    },
}


def _render(**caps) -> str:
    return runtime_gate._render_plugin_template(
        _TEMPLATE, "observe", ["developer"], optional_hooks=caps,
    )


def _code_only(text: str) -> str:
    """Drop ``//`` comment lines so prose about a construct cannot match."""
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("//")
    )


def test_default_render_has_only_the_legacy_registrations():
    """No opt-in -> no extra hook and no leftover placeholder."""
    rendered = _render()
    assert "{{" not in rendered
    assert _code_only(rendered).count(".hook(") == 2  # execute.before + evaluate
    for hook in _HOOKS.values():
        assert hook not in rendered


@pytest.mark.parametrize("flag,hook", sorted(_HOOKS.items()))
def test_one_flag_renders_exactly_one_hook(flag, hook):
    rendered = _render(**{flag: True})
    assert hook in rendered
    for other_flag, other_hook in _HOOKS.items():
        if other_flag == flag:
            continue
        assert other_hook not in rendered


def test_all_flags_render_all_hooks():
    rendered = _render(**dict.fromkeys(_HOOKS, True))
    for hook in _HOOKS.values():
        assert hook in rendered
    assert _code_only(rendered).count(".hook(") == 2 + len(_HOOKS)


@pytest.mark.parametrize("value", [None, "true", 1, [], {}])
def test_non_bool_flag_never_enables(value):
    assert _render(**{flag: value for flag in _HOOKS}) == _render()


def test_optional_hooks_never_mutate_the_event():
    """Observe-only: no assignment to an event field in the opt-in snippets."""
    for snippet in runtime_gate._OPTIONAL_HOOK_SNIPPETS.values():
        assert re.search(
            r"event(\.\w+|\[\s*['\"][^'\"]+['\"]\s*\])\s*=(?!=)", snippet,
        ) is None


def test_writer_deploys_the_opt_in_artifact(tmp_path):
    """The writer renders the same template; caps come from the registry data."""
    runtime_gate.sync_runtime_gate_plugins(
        _REPO_ROOT, tmp_path, {}, SyncLog(), dry_run=False, provider="Opencode",
        provider_config=_PC,
        provider_capabilities={"Opencode": {"opencode-plugin-hook-session-prompt": True}},
    )
    artifact = tmp_path / ".opencode" / "plugins" / "agent-meta-runtime-gate.js"
    text = artifact.read_text(encoding="utf-8")
    assert 'ctx.session.hook("prompt"' in text
    assert 'ctx.session.hook("context"' not in text


def test_writer_default_artifact_is_byte_identical(tmp_path):
    from lib.active_set import compute_active_set

    runtime_gate.sync_runtime_gate_plugins(
        _REPO_ROOT, tmp_path, {}, SyncLog(), dry_run=False, provider="Opencode",
        provider_config=_PC,
    )
    artifact = tmp_path / ".opencode" / "plugins" / "agent-meta-runtime-gate.js"
    active = compute_active_set({}, _REPO_ROOT, tmp_path, warn_sink=[])
    expected = runtime_gate._render_plugin_template(
        _TEMPLATE,
        runtime_gate._baked_plugin_mode(),
        runtime_gate._plugin_agent_allowlist(_REPO_ROOT, active.roles),
        dispatcher_roles=runtime_gate._plugin_dispatcher_roles(_REPO_ROOT),
        enforce_orchestrator_routing=runtime_gate._plugin_enforce_orchestrator_routing(
            {}, "Opencode"
        ),
        direct_dispatch_targets=list(runtime_gate.MAIN_CHAT_DIRECT_DISPATCH_TARGETS),
    )
    assert artifact.read_text(encoding="utf-8") == expected


# ---------------------------------------------------------------------------
# executed behaviour (node-gated): the hooks really register
# ---------------------------------------------------------------------------

NODE = shutil.which("node")

_DRIVER = """
import plugin from "./artifact.mjs";
const calls = [];
const ctx = {
  tool: { hook: async (name) => { calls.push(`tool:${name}`); } },
  shell: { hook: async (name) => { calls.push(`shell:${name}`); } },
  session: { hook: async (name) => { calls.push(`session:${name}`); } },
  permission: { hook: async (name) => { calls.push(`permission:${name}`); } },
};
await plugin.setup(ctx);
console.log(JSON.stringify(calls));
"""


def _registered_hooks(tmp_path: Path, **caps) -> list[str]:
    (tmp_path / "artifact.mjs").write_text(_render(**caps), encoding="utf-8")
    (tmp_path / "driver.mjs").write_text(_DRIVER, encoding="utf-8")
    completed = subprocess.run(
        [NODE, "driver.mjs"], cwd=tmp_path, capture_output=True, text=True,
        check=True,
    )
    return json.loads(completed.stdout.strip().splitlines()[-1])


@pytest.mark.skipif(NODE is None, reason="node not available")
def test_executed_default_registers_only_execute_before(tmp_path):
    assert _registered_hooks(tmp_path) == ["tool:execute.before"]


@pytest.mark.skipif(NODE is None, reason="node not available")
def test_executed_opt_in_registers_every_hook(tmp_path):
    assert _registered_hooks(tmp_path, **dict.fromkeys(_HOOKS, True)) == [
        "tool:execute.before",
        "tool:execute.after",
        "shell:create.before",
        "session:compaction",
        "session:context",
        "session:prompt",
    ]
