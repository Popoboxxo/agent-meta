"""Capability ``worker_status_probe_tools`` — matrix, dual-use, M4 invariants.

SPEC-status-command (Rev. 7), IC-8, AC-STATUS-19/23/28/32.

The read-only status probe capability is declared per provider in
``config/provider-capabilities.yaml``:

* every registered provider carries the key explicitly as a list of strings;
* the initial matrix is Claude ``["SendMessage"]``, Gemini ``["send_message"]``
  and ``[]`` for the other eight providers (including Codex despite
  ``commands: false`` / non-empty ``worker_control_tools``);
* every declared name is in that provider's ``config/provider-tools.yaml``
  whitelist;
* dual-use overlap with ``worker_control_tools`` is allowed only for the
  messaging tools ``SendMessage``/``send_message`` — control/non-query tools
  (verified ``TaskStop``, ``send_input``, ``close_agent``, ``wait_agent``;
  generic guard names ``interrupt``/``stop``/``kill``) are forbidden;
* M4: the key is NOT in ``opt_in_capabilities``, cannot be overridden via
  ``provider-options.<P>.capabilities`` (warning, ignored) and is loaded
  unchanged by ``load_provider_capabilities``/``merge_capability_sources``;
* the hook consistency module knows the key via ``_CAPABILITY_TOOL_KEYS``.

Run: python3 -m pytest tests/test_status_probe_capability.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import providers  # noqa: E402
from lib.consistency import hook_known_tool_names  # noqa: E402

_CAPS_PATH = _REPO_ROOT / "config" / "provider-capabilities.yaml"
_TOOLS_PATH = _REPO_ROOT / "config" / "provider-tools.yaml"
_AI_PROVIDERS_PATH = _REPO_ROOT / "config" / "ai-providers.yaml"

_KEY = "worker_status_probe_tools"
_INITIAL_MATRIX = {
    "Claude": ["SendMessage"],
    "Opencode": [],
    "Gemini": ["send_message"],
    "Continue": [],
    "Copilot": [],
    "Mammouth": [],
    "Codex": [],
    "ZCode": [],
    "KimiCode": [],
    "Hermes": [],
}
_DUAL_USE_ALLOWED = frozenset({"SendMessage", "send_message"})
_VERIFIED_CONTROL_TOOLS = (
    ("claude", "TaskStop"),
    ("codex", "send_input"),
    ("codex", "close_agent"),
    ("codex", "wait_agent"),
)
_GENERIC_GUARD_NAMES = ("interrupt", "stop", "kill")


@pytest.fixture(autouse=True)
def _reset_active_project_config():
    providers.clear_active_project_config()
    yield
    providers.clear_active_project_config()


def _load(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _caps_document() -> dict:
    return _load(_CAPS_PATH)


def _capabilities() -> dict:
    return _caps_document().get("capabilities") or {}


def _tools() -> dict:
    return _load(_TOOLS_PATH)


def _registered_providers() -> list[str]:
    data = _load(_AI_PROVIDERS_PATH)
    return sorted((data.get("providers") or {}).keys())


def _declared(provider: str) -> list:
    return (_capabilities().get(provider) or {}).get(_KEY)


def test_yaml_is_valid_and_registry_has_ten_providers():
    caps = _capabilities()
    registered = _registered_providers()
    assert len(registered) == 10, registered
    assert set(registered) == set(caps)


@pytest.mark.parametrize("provider", sorted(_INITIAL_MATRIX))
def test_every_provider_declares_explicit_probe_list(provider):
    entry = _capabilities().get(provider)
    assert isinstance(entry, dict), f"{provider}: missing capability entry"
    assert _KEY in entry, f"{provider}: {_KEY} must be declared explicitly"
    declared = entry[_KEY]
    assert isinstance(declared, list), f"{provider}: expected list, got {declared!r}"
    assert all(isinstance(name, str) and name for name in declared), (
        f"{provider}: {_KEY} entries must be non-empty strings, got {declared!r}"
    )


@pytest.mark.parametrize("provider", sorted(_INITIAL_MATRIX))
def test_initial_matrix_exact(provider):
    assert _declared(provider) == _INITIAL_MATRIX[provider]


def test_initial_matrix_shape_two_nonempty_eight_empty():
    caps = _capabilities()
    non_empty = sorted(p for p in _INITIAL_MATRIX if (caps.get(p) or {}).get(_KEY))
    empty = sorted(p for p in _INITIAL_MATRIX if not (caps.get(p) or {}).get(_KEY))
    assert non_empty == ["Claude", "Gemini"]
    assert len(empty) == 8


@pytest.mark.parametrize("provider", sorted(_INITIAL_MATRIX))
def test_declared_names_are_whitelisted(provider):
    declared = _declared(provider) or []
    whitelist = _tools().get(provider.lower()) or []
    missing = [name for name in declared if name not in whitelist]
    assert not missing, (
        f"{provider}: {missing} not in config/provider-tools.yaml whitelist"
    )


@pytest.mark.parametrize("provider", sorted(_INITIAL_MATRIX))
def test_dual_use_overlap_only_messaging_tools(provider):
    declared = set(_declared(provider) or [])
    control = set((_capabilities().get(provider) or {}).get("worker_control_tools") or [])
    overlap = declared & control
    assert overlap <= _DUAL_USE_ALLOWED, (
        f"{provider}: probe list overlaps worker_control_tools on {sorted(overlap)}"
    )


def test_dual_use_overlap_exact_on_the_two_messaging_providers():
    assert set(_declared("Claude")) & set(
        _capabilities()["Claude"]["worker_control_tools"]
    ) == {"SendMessage"}
    assert set(_declared("Gemini")) & set(
        _capabilities()["Gemini"]["worker_control_tools"]
    ) == {"send_message"}


def test_verified_control_tools_are_documented_in_whitelist():
    tools = _tools()
    for provider_key, tool in _VERIFIED_CONTROL_TOOLS:
        assert tool in (tools.get(provider_key) or []), (provider_key, tool)


@pytest.mark.parametrize("provider", sorted(_INITIAL_MATRIX))
def test_no_control_or_non_query_tools(provider):
    declared = _declared(provider) or []
    forbidden_literal = {"TaskStop", "send_input", "close_agent", "wait_agent"}
    for name in declared:
        assert name not in forbidden_literal, f"{provider}: control tool {name!r}"
        folded = name.casefold()
        leaks = [g for g in _GENERIC_GUARD_NAMES if g in folded]
        assert not leaks, f"{provider}: generic guard name {name!r} matches {leaks}"


def test_hook_known_tool_names_knows_the_key():
    assert _KEY in hook_known_tool_names._CAPABILITY_TOOL_KEYS
    assert isinstance(hook_known_tool_names._CAPABILITY_TOOL_KEYS, tuple)
    source = (
        _REPO_ROOT / "scripts" / "lib" / "consistency" / "hook_known_tool_names.py"
    ).read_text(encoding="utf-8")
    assert source.count(_KEY) == 1, "key must live only in _CAPABILITY_TOOL_KEYS"
    assert "for key in _CAPABILITY_TOOL_KEYS" in source
    assert "SendMessage" not in source and "send_message" not in source


def test_key_is_not_in_opt_in_capabilities():
    opt_in = _caps_document().get("opt_in_capabilities") or []
    assert _KEY not in opt_in
    assert _KEY not in providers.opt_in_capability_flags(_REPO_ROOT)


@pytest.mark.parametrize("provider", sorted(_INITIAL_MATRIX))
def test_provider_options_overlay_cannot_override_and_warns(provider):
    project = {
        "provider-options": {
            provider: {"capabilities": {_KEY: True}},
        }
    }
    effective = providers.load_provider_capabilities(_REPO_ROOT, project)
    assert effective[provider][_KEY] == _INITIAL_MATRIX[provider]
    warnings = providers.provider_option_warnings(_REPO_ROOT, project)
    joined = "\n".join(warnings)
    assert _KEY in joined
    assert "not an opt-in capability flag" in joined
    assert "ignored" in joined


def test_load_provider_capabilities_returns_declared_key_unchanged():
    base = providers.load_provider_capabilities(_REPO_ROOT, {})
    for provider, expected in _INITIAL_MATRIX.items():
        assert base[provider][_KEY] == expected
    assert providers.load_provider_capabilities(_REPO_ROOT, {}) == base


def test_merge_capability_sources_carries_the_key_unchanged():
    caps = providers.load_provider_capabilities(_REPO_ROOT, {})
    registry = providers.load_providers_config(_REPO_ROOT)
    assert providers.provider_source_conflicts(registry, caps) == []
    merged = providers.merge_capability_sources(registry, caps)
    for provider, expected in _INITIAL_MATRIX.items():
        assert merged[provider][_KEY] == expected


# ===========================================================================
# Task 11 — command-rendering infrastructure (IC-8, AC-STATUS-17/23/24/28/30)
# ===========================================================================

import inspect  # noqa: E402
import shutil  # noqa: E402

from lib import commands as commands_mod  # noqa: E402
from lib.commands import sync_commands_for_provider  # noqa: E402
from lib import variables as variables_mod  # noqa: E402
from lib import standalone as standalone_mod  # noqa: E402
from lib.consistency import commands as consistency_commands  # noqa: E402
from lib.consistency import placeholders as placeholders_mod  # noqa: E402
from lib.io import SyncError  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_REPO_COMMANDS_DIR = _REPO_ROOT / "commands" / "1-generic"
_EXISTING_COMMAND_STEMS = sorted(
    p for p in _REPO_COMMANDS_DIR.glob("*.md") if p.name != "status.md"
)


class _AllActive:
    def all_active(self, roles):
        return True

    def has(self, role):
        return True


def _probe_caps(tools):
    return {"worker_status_probe_tools": tools}


def test_status_probe_tools_fallback_is_empty_string():
    assert isinstance(variables_mod.STATUS_PROBE_TOOLS_FALLBACK, str)
    assert variables_mod.STATUS_PROBE_TOOLS_FALLBACK == ""


def test_render_status_probe_tools_backtick_list_and_fail_safe():
    render = variables_mod.render_status_probe_tools
    assert render(["SendMessage"]) == "`SendMessage`"
    assert render(["SendMessage", "OtherTool"]) == "`SendMessage`, `OtherTool`"
    for bad in (None, "", "SendMessage", 42, {"a": "b"}, []):
        assert render(bad) == "", bad
    assert render(["", "   ", None, 3, "Tool"]) == "`Tool`"


@pytest.mark.parametrize(
    "capabilities,enabled,tools_text",
    [
        ({}, "false", ""),
        (None, "false", ""),
        ("SendMessage", "false", ""),
        (["SendMessage"], "false", ""),
        (_probe_caps(None), "false", ""),
        (_probe_caps("SendMessage"), "false", ""),
        (_probe_caps({"SendMessage": True}), "false", ""),
        (_probe_caps([]), "false", ""),
        (_probe_caps(["", "   ", None, 3]), "false", ""),
        (_probe_caps(["SendMessage"]), "true", "`SendMessage`"),
        (_probe_caps(["SendMessage", "OtherTool"]), "true", "`SendMessage`, `OtherTool`"),
    ],
)
def test_resolve_command_probe_vars_exact_and_fail_safe(capabilities, enabled, tools_text):
    resolved = variables_mod.resolve_command_probe_vars(capabilities)
    assert set(resolved) == {"STATUS_PROBE_ENABLED", "STATUS_PROBE_TOOLS"}
    assert resolved == {
        "STATUS_PROBE_ENABLED": enabled,
        "STATUS_PROBE_TOOLS": tools_text,
    }


def test_status_probe_enabled_is_false_default_and_conditional_whitelisted():
    assert "STATUS_PROBE_ENABLED" in variables_mod._FALSE_DEFAULT_CONDITIONALS
    template = "{{#if STATUS_PROBE_ENABLED}}PROBE{{else}}ARTEFACT{{/if}}"
    # Absent flag -> fail-closed: only the else branch survives, no markers.
    out = variables_mod.strip_inactive_conditional_blocks(template, {})
    assert out == "ARTEFACT", out
    assert "{{" not in out
    probe = variables_mod.strip_inactive_conditional_blocks(
        template, {"STATUS_PROBE_ENABLED": "true"}
    )
    assert probe == "PROBE", probe
    off = variables_mod.strip_inactive_conditional_blocks(
        template, {"STATUS_PROBE_ENABLED": "false"}
    )
    assert off == "ARTEFACT", off


def test_builtin_vars_register_both_status_probe_variables():
    assert {"STATUS_PROBE_ENABLED", "STATUS_PROBE_TOOLS"} <= placeholders_mod._BUILTIN_VARS
    findings = placeholders_mod.check_placeholders(
        _REPO_ROOT / "commands" / "1-generic" / "probe-check.md",
        "---\ndescription: X\n---\n{{STATUS_PROBE_ENABLED}} {{STATUS_PROBE_TOOLS}}\n",
        _REPO_ROOT,
    )
    assert [f for f in findings if f.check == "placeholders.unknown"] == []


def test_standalone_fallbacks_prevent_marker_leak():
    flags = standalone_mod._CONDITIONAL_FALSE_FLAGS
    assert flags.get("STATUS_PROBE_ENABLED") == "false"
    assert flags.get("STATUS_PROBE_TOOLS") == ""
    variables = standalone_mod._standalone_variables(_REPO_ROOT)
    template = (
        "{{#if STATUS_PROBE_ENABLED}}PROBE {{STATUS_PROBE_TOOLS}}"
        "{{else}}ARTEFACT-ONLY{{/if}}\n"
    )
    out = variables_mod.substitute(template, variables, "standalone-check", SyncLog())
    out = variables_mod.strip_inactive_conditional_blocks(out, variables)
    assert out == "ARTEFACT-ONLY\n", out
    assert "{{" not in out
    assert "STATUS_PROBE" not in out


# --- directive parsing / stripping -----------------------------------------

_DIRECTIVE_SOURCE = (
    "---\n"
    "description: Demo\n"
    'allowed-tools: ["Bash", "Read", "Glob"]\n'
    "status_probe: true\n"
    "---\n"
    "\n"
    "Run $ARGUMENTS.\n"
)


def test_command_requests_status_probe_true_false_absent():
    assert commands_mod.command_requests_status_probe(_DIRECTIVE_SOURCE) is True
    false_src = _DIRECTIVE_SOURCE.replace("status_probe: true", "status_probe: false")
    assert commands_mod.command_requests_status_probe(false_src) is False
    absent_src = _DIRECTIVE_SOURCE.replace("status_probe: true\n", "")
    assert commands_mod.command_requests_status_probe(absent_src) is False


def test_strip_status_probe_directive_removes_line():
    stripped = commands_mod._strip_status_probe_directive(_DIRECTIVE_SOURCE)
    assert "status_probe" not in stripped
    assert stripped == (
        "---\n"
        "description: Demo\n"
        'allowed-tools: ["Bash", "Read", "Glob"]\n'
        "---\n"
        "\n"
        "Run $ARGUMENTS.\n"
    )


def test_strip_status_probe_directive_absent_and_missing_frontmatter():
    absent = "---\ndescription: Demo\n---\n\nBody\n"
    assert commands_mod._strip_status_probe_directive(absent) == absent
    no_fm = "Just a body\n"
    assert commands_mod._strip_status_probe_directive(no_fm) == no_fm
    assert commands_mod.command_requests_status_probe(no_fm) is False


def test_strip_status_probe_directive_last_line():
    source = "---\ndescription: Demo\nstatus_probe: true\n---\n\nBody\n"
    assert commands_mod._strip_status_probe_directive(source) == (
        "---\ndescription: Demo\n---\n\nBody\n"
    )


def test_external_non_yaml_frontmatter_without_key_does_not_abort():
    content = "---\ndescription: X: y: z\nargument-hint: [pr-number] extra\n---\n\nBody\n"
    assert commands_mod.command_requests_status_probe(content) is False
    assert commands_mod._strip_status_probe_directive(content) == content


@pytest.mark.parametrize(
    "value",
    ['"true"', '"false"', "1", "[true]", "maybe", "", "null", "- true"],
)
def test_malformed_status_probe_directive_raises_sync_error(value):
    content = f"---\ndescription: X\nstatus_probe: {value}\n---\n\nBody\n"
    with pytest.raises(SyncError):
        commands_mod.command_requests_status_probe(content)


# --- _apply_status_probe_allowed_tools --------------------------------------

class _WarnLog:
    def __init__(self):
        self.warnings = []

    def warning(self, msg):
        self.warnings.append(msg)


def test_apply_status_probe_allowed_tools_claude_list_append():
    log = _WarnLog()
    out = commands_mod._apply_status_probe_allowed_tools(
        _DIRECTIVE_SOURCE, _probe_caps(["SendMessage"]), log, "ProviderX"
    )
    assert 'allowed-tools: ["Bash", "Read", "Glob", "SendMessage"]\n' in out
    assert "status_probe: true" in out  # directive stripping is the caller's step
    assert log.warnings == []


def test_apply_status_probe_allowed_tools_dedup_and_order_preserving():
    log = _WarnLog()
    caps = _probe_caps(["SendMessage", "Read", "ExtraProbe", "SendMessage"])
    out = commands_mod._apply_status_probe_allowed_tools(
        _DIRECTIVE_SOURCE, caps, log, "ProviderX"
    )
    assert 'allowed-tools: ["Bash", "Read", "Glob", "SendMessage", "ExtraProbe"]\n' in out
    assert log.warnings == []


def test_apply_status_probe_allowed_tools_noop_without_directive():
    log = _WarnLog()
    absent = _DIRECTIVE_SOURCE.replace("status_probe: true\n", "")
    out = commands_mod._apply_status_probe_allowed_tools(
        absent, _probe_caps(["SendMessage"]), log, "ProviderX"
    )
    assert out == absent
    assert log.warnings == []


def test_apply_status_probe_allowed_tools_noop_with_empty_capability():
    log = _WarnLog()
    for caps in ({}, _probe_caps([]), _probe_caps(None), _probe_caps(["", "  "])):
        out = commands_mod._apply_status_probe_allowed_tools(
            _DIRECTIVE_SOURCE, caps, log, "ProviderX"
        )
        assert out == _DIRECTIVE_SOURCE
    assert log.warnings == []


def test_apply_status_probe_allowed_tools_non_list_warns_and_keeps_content():
    log = _WarnLog()
    source = _DIRECTIVE_SOURCE.replace(
        'allowed-tools: ["Bash", "Read", "Glob"]', 'allowed-tools: "Bash"'
    )
    out = commands_mod._apply_status_probe_allowed_tools(
        source, _probe_caps(["SendMessage"]), log, "ProviderX"
    )
    assert out == source
    assert len(log.warnings) == 1
    assert "allowed-tools" in log.warnings[0]


def test_apply_status_probe_allowed_tools_missing_list_warns_and_keeps_content():
    log = _WarnLog()
    source = _DIRECTIVE_SOURCE.replace('allowed-tools: ["Bash", "Read", "Glob"]\n', "")
    out = commands_mod._apply_status_probe_allowed_tools(
        source, _probe_caps(["SendMessage"]), log, "ProviderX"
    )
    assert out == source
    assert len(log.warnings) == 1
    assert "allowed-tools" in log.warnings[0]


def test_apply_status_probe_allowed_tools_toml_no_frontmatter_is_noop():
    log = _WarnLog()
    toml = 'description = "Demo"\nprompt = """\nRun {{args}}.\n"""\n'
    out = commands_mod._apply_status_probe_allowed_tools(
        toml, _probe_caps(["SendMessage"]), log, "ProviderX"
    )
    assert out == toml
    assert log.warnings == []


# --- check_command_frontmatter bool check -----------------------------------

def _frontmatter_findings(tmp_path: Path, frontmatter: str):
    path = tmp_path / "commands" / "1-generic" / "x.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "---\n" + frontmatter + "---\n\nBody $ARGUMENTS\n"
    path.write_text(content, encoding="utf-8")
    return consistency_commands.check_command_frontmatter(path, content, _REPO_ROOT)


_BASE_COMMAND_FM = (
    'description: X\nallowed-tools: ["Bash"]\nargument-hint: "[x]"\n'
)


def test_check_command_frontmatter_accepts_bool_status_probe(tmp_path):
    for value in ("true", "false"):
        findings = _frontmatter_findings(
            tmp_path / value, _BASE_COMMAND_FM + f"status_probe: {value}\n"
        )
        assert [f for f in findings if "status-probe" in f.check] == []
    findings = _frontmatter_findings(tmp_path / "absent", _BASE_COMMAND_FM)
    assert [f for f in findings if "status-probe" in f.check] == []


@pytest.mark.parametrize("value", ['"true"', "1", "[true]", "maybe", ""])
def test_check_command_frontmatter_flags_non_bool_status_probe(tmp_path, value):
    findings = _frontmatter_findings(
        tmp_path, _BASE_COMMAND_FM + f"status_probe: {value}\n"
    )
    probe_findings = [f for f in findings if f.check == "commands.status-probe-not-bool"]
    assert len(probe_findings) == 1, findings
    assert probe_findings[0].severity.value == "ERROR"


# --- render integration + identity ------------------------------------------

def _fake_probe_root(tmp_path: Path, source: str = _DIRECTIVE_SOURCE) -> Path:
    root = tmp_path / "agent-meta"
    shutil.copytree(_REPO_ROOT / "config", root / "config")
    generic = root / "commands" / "1-generic"
    generic.mkdir(parents=True)
    (generic / "probe-demo.md").write_text(source, encoding="utf-8")
    return root


def _sync_one(tmp_path: Path, provider: str, root: Path, source_name: str = "probe-demo"):
    project = tmp_path / f"project-{provider}"
    project.mkdir(parents=True, exist_ok=True)
    pc = yaml.safe_load((_REPO_ROOT / "config" / "ai-providers.yaml").read_text(
        encoding="utf-8"))["providers"]
    config_pc = pc[provider]
    sync_commands_for_provider(
        root, project, {}, SyncLog(), False, provider,
        provider_config=pc, variables={}, active_set=_AllActive(),
    )
    ext = config_pc.get("commands_ext", ".md")
    return project / config_pc["commands_dir"] / f"{source_name}{ext}"


def test_sync_removes_directive_and_renders_capability_gate_per_provider(tmp_path):
    root = _fake_probe_root(tmp_path)
    caps = _capabilities()

    claude_out = _sync_one(tmp_path / "claude", "Claude", root).read_text(encoding="utf-8")
    assert "status_probe" not in claude_out
    assert 'allowed-tools: ["Bash", "Read", "Glob", "SendMessage"]' in claude_out
    assert "{{" not in claude_out

    gemini_out = _sync_one(tmp_path / "gemini", "Gemini", root).read_text(encoding="utf-8")
    assert "status_probe" not in gemini_out
    assert "allowed-tools" not in gemini_out
    assert "{{args}}" in gemini_out

    opencode_out = _sync_one(tmp_path / "opencode", "Opencode", root).read_text(encoding="utf-8")
    assert "status_probe" not in opencode_out
    assert 'allowed-tools: ["Bash", "Read", "Glob"]' in opencode_out
    assert not caps["Opencode"]["worker_status_probe_tools"]


def test_render_gate_with_real_capability_variables(tmp_path):
    source = (
        "---\n"
        "description: Demo\n"
        'allowed-tools: ["Bash", "Read", "Glob"]\n'
        "status_probe: true\n"
        "---\n\n"
        "{{#if STATUS_PROBE_ENABLED}}PROBE: {{STATUS_PROBE_TOOLS}}"
        "{{else}}ARTEFACT-ONLY{{/if}}\n"
    )
    root = _fake_probe_root(tmp_path, source)
    caps = _capabilities()
    for provider in ("Claude", "Gemini"):
        out = _sync_one(tmp_path / provider, provider, root).read_text(encoding="utf-8")
        tools = caps[provider]["worker_status_probe_tools"]
        expected_tools = ", ".join(f"`{t}`" for t in tools)
        assert "PROBE:" in out, provider
        assert expected_tools in out, provider
        assert "ARTEFACT-ONLY" not in out, provider
    for provider in ("Opencode", "Continue", "Copilot", "Mammouth", "ZCode"):
        out = _sync_one(tmp_path / provider, provider, root).read_text(encoding="utf-8")
        assert "ARTEFACT-ONLY" in out, provider
        assert "PROBE:" not in out, provider


def _legacy_render(source_path: Path, provider: str, pc: dict, stream_log) -> str:
    """The pre-Task-11 render path without the probe overlay/helpers."""
    from lib.config import substitute
    from lib.providers import load_provider_capabilities
    from lib.variables import strip_inactive_conditional_blocks

    source = source_path.read_text(encoding="utf-8")
    content = commands_mod._strip_requires_roles(source)
    content = substitute(content, {}, f"commands/1-generic/{source_path.name}", stream_log)
    content = strip_inactive_conditional_blocks(content, {}, log=stream_log)
    content = commands_mod._command_transform(pc["commands_format"], provider)(
        content, source_path.stem
    )
    capabilities = load_provider_capabilities(_REPO_ROOT).get(provider, {})
    content = commands_mod._apply_command_capability_fields(
        content, source_path.stem, provider, capabilities, {}, stream_log
    )
    return content


def test_existing_26_commands_render_byte_identical_with_and_without_overlay(tmp_path):
    assert len(_EXISTING_COMMAND_STEMS) == 26, len(_EXISTING_COMMAND_STEMS)
    caps = _capabilities()
    providers = sorted(p for p, c in caps.items() if c.get("commands") is True)
    assert len(providers) == 7
    pc_all = yaml.safe_load(
        (_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8")
    )["providers"]
    for provider in providers:
        project = tmp_path / provider / "project"
        project.mkdir(parents=True)
        sync_commands_for_provider(
            _REPO_ROOT, project, {}, SyncLog(), False, provider,
            provider_config=pc_all, variables={}, active_set=_AllActive(),
        )
        pc = pc_all[provider]
        out_dir = project / pc["commands_dir"]
        ext = pc.get("commands_ext", ".md")
        for source_path in _EXISTING_COMMAND_STEMS:
            produced = out_dir / f"{source_path.stem}{ext}"
            assert produced.is_file(), (provider, produced)
            expected = _legacy_render(source_path, provider, pc, SyncLog())
            assert produced.read_bytes() == expected.encode("utf-8"), (
                provider, source_path.name
            )
            text = produced.read_text(encoding="utf-8")
            assert "status_probe" not in text, (provider, source_path.name)


def test_sync_pipeline_and_config_untouched_and_no_global_builder_vars():
    for rel in ("scripts/lib/sync_pipeline.py", "scripts/lib/config.py"):
        source = (_REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "STATUS_PROBE" not in source, rel
        assert "resolve_command_probe_vars" not in source, rel
    from lib.config import build_variables

    variables, _ = build_variables({}, _REPO_ROOT)
    assert "STATUS_PROBE_ENABLED" not in variables
    assert "STATUS_PROBE_TOOLS" not in variables


def test_sync_commands_for_provider_signature_unchanged():
    params = list(inspect.signature(sync_commands_for_provider).parameters)
    assert params == [
        "agent_meta_root", "project_root", "config", "log", "dry_run",
        "provider", "provider_config", "variables", "active_set",
    ]
    helper_params = list(
        inspect.signature(commands_mod._apply_status_probe_allowed_tools).parameters
    )
    assert helper_params == ["content", "capabilities", "log", "provider"]


def test_new_probe_logic_has_no_provider_names_or_provider_equality():
    targets = [
        (variables_mod, "render_status_probe_tools"),
        (variables_mod, "resolve_command_probe_vars"),
        (commands_mod, "command_requests_status_probe"),
        (commands_mod, "_strip_status_probe_directive"),
        (commands_mod, "_apply_status_probe_allowed_tools"),
    ]
    provider_names = set(_INITIAL_MATRIX)
    for module, name in targets:
        source = inspect.getsource(getattr(module, name))
        assert "provider ==" not in source, name
        for provider in provider_names:
            assert provider not in source, (name, provider)
