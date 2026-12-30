"""Tests for ``surface-version`` → ``mcp-config.format`` selection.

SPEC-PROVIDER-AUDIT-OPENCODE-V2-2026-09-30, Task-4 addendum (design §3.1,
§3.4, DECISION-7; acceptance AC-5 / scenario 69):

``surface-version`` is *config data* that SELECTS the declared
``mcp-config.format`` through a generic ``mcp-config.surface-formats`` map
(``v1`` → ``opencode-json``, ``v2`` → ``opencode-json-v2``). The selection is
applied once, generically, in ``load_providers_config``:

  - a provider that declares ``mcp-config.surface-formats`` AND whose
    ``surface-version`` is a key of that map gets the mapped format;
  - a provider without the map, or with an unknown ``surface-version``, keeps
    its statically declared ``mcp-config.format`` byte-for-byte;
  - no branch reads a provider name.

The writer (``mcp_provider_config._write_provider_config``) keeps dispatching
on the resolved ``mcp-config.format`` value ONLY and never reads
``surface-version``.

Run: python3 -m pytest tests/test_surface_version_selection.py -q
"""

from __future__ import annotations

import ast
import inspect
import sys
from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.providers import (
    _SURFACE_OVERRIDE_KEYS,
    _apply_project_surface_overrides,
    _apply_surface_aux_selection,
    _surface_version_warnings,
    load_providers_config,
    resolve_frontmatter_strip_fields,
)  # noqa: E402

_SURFACE_FORMATS = {"v1": "opencode-json", "v2": "opencode-json-v2"}
_SURFACE_MECHANISMS = {"v1": "opencode-native", "v2": "opencode-native-v2"}

#: #1464: the agent-meta bookkeeping keys that leave the OpenCode v2 provider
#: frontmatter and move into the single `agent-meta-provenance` comment.
_PROVENANCE_STRIP_KEYS = [
    "version",
    "hint",
    "prompt_mode",
    "generated-from",
    "based-on",
]


def _write_config(root: Path, providers: dict) -> None:
    """Write a minimal ``config/ai-providers.yaml`` fixture under ``root``."""
    cfg_dir = root / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "ai-providers.yaml").write_text(
        yaml.safe_dump({"providers": providers}, sort_keys=False),
        encoding="utf-8",
    )


def _opencode_like(surface: str, formats: dict | None = _SURFACE_FORMATS) -> dict:
    mcp: dict = {"committed-file": "opencode.json", "format": "opencode-json"}
    if formats is not None:
        mcp["surface-formats"] = dict(formats)
    return {"surface-version": surface, "mcp-config": mcp}


# --- real registry: v2 default selects the nested format -------------------


def test_real_registry_opencode_v2_default_selects_nested_format():
    """#1727: the committed default resolves to the v2 ``opencode-json-v2``."""
    cfg = load_providers_config(_REPO_ROOT)["Opencode"]
    assert cfg["surface-version"] == "v2"
    assert cfg["mcp-config"]["format"] == "opencode-json-v2"


def test_real_registry_opencode_explicit_v1_keeps_flat_format():
    """AC2 (#1727): an explicit v1 project override still selects v1."""
    cfg = load_providers_config(
        _REPO_ROOT,
        {"provider-options": {"Opencode": {"surface-version": "v1"}}},
    )["Opencode"]
    assert cfg["surface-version"] == "v1"
    assert cfg["mcp-config"]["format"] == "opencode-json"


def test_absent_surface_version_resolves_v2_selection(tmp_path):
    """AC1 (#1727): a provider entry without surface-version resolves to v2."""
    entry = {"mcp-config": {"format": "placeholder", "surface-formats": _SURFACE_FORMATS}}
    _write_config(tmp_path, {"FutureProvider": entry})
    cfg = load_providers_config(tmp_path)["FutureProvider"]
    assert cfg["mcp-config"]["format"] == "opencode-json-v2"


def test_artifact_validator_defaults_missing_surface_version_to_v2():
    """AC1 (#1727): the artifact validator fallback is v2, explicit v1 stays v1."""
    from lib.artifact_validate import artifact_v2_surface

    assert artifact_v2_surface({}) is True
    assert artifact_v2_surface({"surface-version": ""}) is True
    assert artifact_v2_surface({"surface-version": "v2"}) is True
    assert artifact_v2_surface({"surface-version": "v1"}) is False


def test_real_registry_declares_surface_formats_map():
    """The selection data exists on the Opencode entry (v1 fallback kept)."""
    cfg = load_providers_config(_REPO_ROOT)["Opencode"]
    assert cfg["mcp-config"]["surface-formats"] == _SURFACE_FORMATS


# --- selection semantics ---------------------------------------------------


def test_v1_selects_opencode_json(tmp_path):
    _write_config(tmp_path, {"Opencode": _opencode_like("v1")})
    cfg = load_providers_config(tmp_path)["Opencode"]
    assert cfg["mcp-config"]["format"] == "opencode-json"


def test_v2_selects_opencode_json_v2(tmp_path):
    _write_config(tmp_path, {"Opencode": _opencode_like("v2")})
    cfg = load_providers_config(tmp_path)["Opencode"]
    assert cfg["mcp-config"]["format"] == "opencode-json-v2"


def test_absent_map_leaves_declared_format_unchanged(tmp_path):
    """A provider without ``surface-formats`` is untouched — even on v2."""
    _write_config(
        tmp_path,
        {"Other": {"surface-version": "v2", "mcp-config": {"format": "kimi-json"}}},
    )
    cfg = load_providers_config(tmp_path)["Other"]
    assert cfg["mcp-config"]["format"] == "kimi-json"


def test_unknown_surface_version_keeps_declared_fallback(tmp_path):
    """An unknown ``surface-version`` is not a key of the map → unchanged."""
    _write_config(tmp_path, {"Opencode": _opencode_like("v3")})
    cfg = load_providers_config(tmp_path)["Opencode"]
    assert cfg["mcp-config"]["format"] == "opencode-json"


def test_selection_is_provider_name_agnostic(tmp_path):
    """A provider name that is not a registered provider still selects.

    Proves the normalizer keys off the declared data (map + version value),
    never off the literal ``"Opencode"`` name.
    """
    _write_config(
        tmp_path,
        {
            "FutureProvider": {
                "surface-version": "v2",
                "mcp-config": {"format": "placeholder", "surface-formats": _SURFACE_FORMATS},
            }
        },
    )
    cfg = load_providers_config(tmp_path)["FutureProvider"]
    assert cfg["mcp-config"]["format"] == "opencode-json-v2"


def test_other_providers_in_same_registry_are_untouched(tmp_path):
    """Normalization is per entry: a mapped provider never affects neighbours."""
    _write_config(
        tmp_path,
        {
            "Mapped": _opencode_like("v2"),
            "Plain": {"surface-version": "v2", "mcp-config": {"format": "codex-toml-mcp"}},
        },
    )
    cfg = load_providers_config(tmp_path)
    assert cfg["Mapped"]["mcp-config"]["format"] == "opencode-json-v2"
    assert cfg["Plain"]["mcp-config"]["format"] == "codex-toml-mcp"


# --- no provider-name branch ----------------------------------------------


def test_normalizer_source_has_no_provider_name_literal():
    """The normalizer must not mention any registered provider name."""
    registered = set(load_providers_config(_REPO_ROOT).keys())
    source = inspect.getsource(load_providers_config)
    # The loader delegates, so include the module-level helper it calls too.
    helper = _find_called_helper(source)
    assert helper is not None, "load_providers_config must delegate the selection"
    offenders = [
        name
        for name in registered
        if f'"{name}"' in helper or f"'{name}'" in helper
    ]
    assert not offenders, (
        f"surface-version selection references provider name(s) {offenders}; "
        "dispatch must stay data-driven"
    )


def _find_called_helper(loader_source: str) -> str | None:
    """Return the source of the first module-level helper called by the loader.

    The helper that performs the selection is the one that reads the
    ``surface-formats`` key, so pick by that marker instead of by name.
    """
    module = sys.modules[load_providers_config.__module__]
    for name, fn in vars(module).items():
        if not inspect.isfunction(fn) or fn.__module__ != module.__name__:
            continue
        if fn is load_providers_config or not name.startswith("_"):
            continue
        if "surface-formats" in inspect.getsource(fn):
            return inspect.getsource(fn)
    return None


def test_helper_is_a_single_generic_pass():
    """Guard: the selection helper iterates values, not provider names."""
    module = sys.modules[load_providers_config.__module__]
    helper = None
    for name, fn in vars(module).items():
        if inspect.isfunction(fn) and "surface-formats" in inspect.getsource(fn):
            if fn is load_providers_config:
                continue
            helper = fn
            break
    assert helper is not None, "no surface-format selection helper found"
    tree = ast.parse(inspect.getsource(helper))
    # No string constant may be compared with ==/!= to select behaviour.
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for op in node.ops:
                assert not isinstance(op, (ast.Eq, ast.NotEq)), (
                    "selection must be a mapping lookup, not an equality branch"
                )


# ---------------------------------------------------------------------------
# Project-level override channel (D1/D2, AC-A1/AC-A3)
# ---------------------------------------------------------------------------


def _surface_provider(
    formats: dict | None,
    mechanisms: dict | None,
    version: str = "v1",
) -> dict:
    """A provider entry declaring a surface format + mechanism selection pair."""
    entry: dict = {
        "surface-version": version,
        "agent-discovery": False,
        "mcp-config": {"format": "opencode-json"},
        "agent-transform": {"frontmatter-mechanism": "opencode-native"},
    }
    if formats is not None:
        entry["mcp-config"]["surface-formats"] = dict(formats)
    if mechanisms is not None:
        entry["agent-transform"]["surface-mechanisms"] = dict(mechanisms)
    return entry


def test_override_keys_allow_list():
    """The copied project keys are exactly the documented allow-list."""
    assert _SURFACE_OVERRIDE_KEYS == ("surface-version", "agent-discovery")


def test_project_override_v2_resolves_format_and_mechanism(tmp_path):
    """AC-A1: a project ``surface-version: v2`` selects format AND mechanism."""
    _write_config(tmp_path, {"Opencode": _surface_provider(
        _SURFACE_FORMATS, _SURFACE_MECHANISMS)})
    project = {"provider-options": {"Opencode": {"surface-version": "v2"}}}
    cfg = load_providers_config(tmp_path, project)["Opencode"]
    assert cfg["mcp-config"]["format"] == "opencode-json-v2"
    assert cfg["agent-transform"]["frontmatter-mechanism"] == "opencode-native-v2"


def test_project_override_copies_agent_discovery(tmp_path):
    """The sibling provider-neutral opt-in flag is copied through (D1)."""
    _write_config(tmp_path, {"Opencode": _surface_provider(
        _SURFACE_FORMATS, _SURFACE_MECHANISMS)})
    project = {"provider-options": {"Opencode": {"agent-discovery": True}}}
    cfg = load_providers_config(tmp_path, project)["Opencode"]
    assert cfg["agent-discovery"] is True
    # A non-bool discovery flag must be ignored (fail-safe).
    bad = {"provider-options": {"Opencode": {"agent-discovery": "yes"}}}
    assert load_providers_config(tmp_path, bad)["Opencode"].get("agent-discovery") is False


def test_absent_override_key_leaves_registry_byte_identical(tmp_path):
    """AC-A1/D5: an empty project override leaves the v1 defaults untouched."""
    _write_config(tmp_path, {"Opencode": _surface_provider(
        _SURFACE_FORMATS, _SURFACE_MECHANISMS)})
    baseline = load_providers_config(tmp_path)
    with_project = load_providers_config(
        tmp_path, {"provider-options": {"Opencode": {}}}
    )
    assert with_project == baseline
    assert with_project["Opencode"]["mcp-config"]["format"] == "opencode-json"


def test_none_and_empty_project_config_are_strict_noops(tmp_path):
    """D5: ``project_config=None``/no-block is byte-identical (v1 freeze)."""
    _write_config(tmp_path, {"Opencode": _surface_provider(
        _SURFACE_FORMATS, _SURFACE_MECHANISMS)})
    baseline = load_providers_config(tmp_path)
    assert load_providers_config(tmp_path, None) == baseline
    assert load_providers_config(tmp_path, {}) == baseline


def test_malformed_project_config_is_a_noop(tmp_path):
    """Non-dict project_config / provider-options / options never raise."""
    _write_config(tmp_path, {"Opencode": _surface_provider(
        _SURFACE_FORMATS, _SURFACE_MECHANISMS)})
    baseline = load_providers_config(tmp_path)
    for bad in (
        "not-a-dict",
        {"provider-options": ["not-a-dict"]},
        {"provider-options": {"Opencode": "v2"}},
        {"provider-options": {"Opencode": None}},
    ):
        assert load_providers_config(tmp_path, bad) == baseline


def test_unknown_override_value_keeps_declared_fallback(tmp_path):
    """An unknown project value is ignored (fail-safe, no raise)."""
    _write_config(tmp_path, {"Opencode": _surface_provider(
        _SURFACE_FORMATS, _SURFACE_MECHANISMS)})
    project = {"provider-options": {"Opencode": {"surface-version": "v3"}}}
    cfg = load_providers_config(tmp_path, project)["Opencode"]
    assert cfg["mcp-config"]["format"] == "opencode-json"
    assert cfg["agent-transform"]["frontmatter-mechanism"] == "opencode-native"


def test_project_override_is_provider_name_agnostic(tmp_path):
    """A never-registered provider name proves no ``if provider ==`` branch."""
    _write_config(tmp_path, {"FutureProvider": _surface_provider(
        _SURFACE_FORMATS, _SURFACE_MECHANISMS)})
    project = {"provider-options": {"FutureProvider": {"surface-version": "v2"}}}
    cfg = load_providers_config(tmp_path, project)["FutureProvider"]
    assert cfg["mcp-config"]["format"] == "opencode-json-v2"
    assert cfg["agent-transform"]["frontmatter-mechanism"] == "opencode-native-v2"


def test_override_helper_has_no_provider_name_literal():
    """The override helper names no registered provider (data-driven only)."""
    registered = set(load_providers_config(_REPO_ROOT).keys())
    source = inspect.getsource(_apply_project_surface_overrides)
    offenders = [
        name for name in registered
        if f'"{name}"' in source or f"'{name}'" in source
    ]
    assert not offenders, (
        f"project override references provider name(s) {offenders}; "
        "override must stay data-driven"
    )


# ---------------------------------------------------------------------------
# #1464 — surface-scoped provenance strip map
# ---------------------------------------------------------------------------
#
# The map is the SAME channel the spec calls IC-1/IC-2a: `surface-version` value
# -> frontmatter keys that must move into the `agent-meta-provenance` comment on
# that surface. It resolves INTO `frontmatter_strip_fields` (both consumers see
# it: `build_frontmatter` and the v2 builder) and is never a render-policy key.


def _provenance_provider(version: str = "v1", keys: list[str] | None = None) -> dict:
    """An OpenCode-like entry declaring the surface provenance strip map."""
    entry = _surface_provider(_SURFACE_FORMATS, _SURFACE_MECHANISMS, version=version)
    if keys is not None:
        entry["agent-transform"]["surface-provenance-strip-fields"] = {
            "v2": list(keys),
        }
    return entry


def test_ac1464_1_map_declares_the_five_bookkeeping_keys():
    """AC-1: the shipped registry activates exactly the five bookkeeping keys."""
    transform = load_providers_config(_REPO_ROOT)["Opencode"]["agent-transform"]
    assert "surface-provenance-strip-fields" in transform, (
        "Opencode must declare agent-transform.surface-provenance-strip-fields"
    )
    assert transform["surface-provenance-strip-fields"] == {
        "v2": ["version", "hint", "prompt_mode", "generated-from", "based-on"],
    }, "the v2 list is the approved five-key set, in declaration order"


def test_ac1464_1_map_is_declared_by_opencode_only():
    """AC-1: no other provider declares the channel (scope is one surface)."""
    registry = load_providers_config(_REPO_ROOT)
    declaring = sorted(
        name for name, entry in registry.items()
        if isinstance(entry, dict)
        and isinstance(entry.get("agent-transform"), dict)
        and "surface-provenance-strip-fields" in entry["agent-transform"]
    )
    assert declaring == ["Opencode"], declaring


def test_ac1464_2_v2_unions_the_map_into_frontmatter_strip_fields(tmp_path):
    """AC-2: on v2 the keys reach `frontmatter_strip_fields` (both consumers)."""
    _write_config(tmp_path, {"Opencode": _provenance_provider(
        "v2", _PROVENANCE_STRIP_KEYS)})
    cfg = load_providers_config(tmp_path)["Opencode"]
    strip = cfg["frontmatter_strip_fields"]
    assert strip == _PROVENANCE_STRIP_KEYS, (
        "the map must be unioned into the runtime strip set, in declaration "
        f"order; got {strip!r}"
    )


def test_ac1464_2_union_keeps_declared_keys_first_without_duplicates(tmp_path):
    """AC-2: an existing entry survives; the union appends only new keys."""
    entry = _provenance_provider("v2", _PROVENANCE_STRIP_KEYS)
    entry["frontmatter_strip_fields"] = ["reference_standards", "version"]
    _write_config(tmp_path, {"Opencode": entry})
    strip = load_providers_config(tmp_path)["Opencode"]["frontmatter_strip_fields"]
    assert strip == ["reference_standards", "version", "hint", "prompt_mode",
                     "generated-from", "based-on"], strip


def test_ac1464_3_v1_is_a_noop_for_the_map(tmp_path):
    """AC-3: on v1 the map never resolves — the surface stays byte-frozen."""
    _write_config(tmp_path, {"Opencode": _provenance_provider(
        "v1", _PROVENANCE_STRIP_KEYS)})
    cfg = load_providers_config(tmp_path)["Opencode"]
    assert "frontmatter_strip_fields" not in cfg, (
        "a v1 entry must not receive the v2-scoped strip keys"
    )


def test_ac1464_3_v1_keeps_a_declared_strip_list_untouched(tmp_path):
    """AC-3: the v1 no-op must not disturb an entry-level strip declaration."""
    entry = _provenance_provider("v1", _PROVENANCE_STRIP_KEYS)
    entry["frontmatter_strip_fields"] = ["reference_standards"]
    _write_config(tmp_path, {"Opencode": entry})
    cfg = load_providers_config(tmp_path)["Opencode"]
    assert cfg["frontmatter_strip_fields"] == ["reference_standards"]


def test_ac1464_16_keep_fields_still_win_over_the_map(tmp_path):
    """AC-16: `frontmatter-keep-fields` subtracts after the union (keep wins)."""
    _write_config(tmp_path, {"Opencode": _provenance_provider(
        "v2", _PROVENANCE_STRIP_KEYS)})
    project = {"provider-options": {"Opencode": {
        "frontmatter-keep-fields": ["version"],
    }}}
    resolved = resolve_frontmatter_strip_fields(
        "Opencode", project, load_providers_config(tmp_path),
    )
    assert "version" not in resolved, (
        "keep must still beat the surface map (resolver order: union, then keep)"
    )
    for key in ("hint", "prompt_mode", "generated-from", "based-on"):
        assert key in resolved, key


def test_ac1464_malformed_map_is_a_noop(tmp_path):
    """Fail-safe: a non-dict map or non-string entries never raise."""
    for bad_map in ("not-a-dict", {"v2": "not-a-list"}, {"v2": [1, None, ""]}, {}):
        entry = _surface_provider(_SURFACE_FORMATS, _SURFACE_MECHANISMS, version="v2")
        entry["agent-transform"]["surface-provenance-strip-fields"] = bad_map
        _write_config(tmp_path, {"Opencode": entry})
        cfg = load_providers_config(tmp_path)["Opencode"]
        assert cfg.get("frontmatter_strip_fields", []) == [], (
            f"malformed map {bad_map!r} must not add keys"
        )


def test_ac1464_map_is_provider_name_agnostic(tmp_path):
    """No `if provider ==` branch: a never-registered name resolves the same."""
    _write_config(tmp_path, {"FutureProvider": _provenance_provider(
        "v2", _PROVENANCE_STRIP_KEYS)})
    cfg = load_providers_config(tmp_path)["FutureProvider"]
    assert cfg["frontmatter_strip_fields"] == _PROVENANCE_STRIP_KEYS


def test_ac1464_resolver_helper_has_no_provider_name_literal():
    """The resolver stays data-driven (no registered provider name in source)."""
    registered = set(load_providers_config(_REPO_ROOT).keys())
    source = inspect.getsource(_apply_surface_aux_selection)
    offenders = [
        name for name in registered
        if f'"{name}"' in source or f"'{name}'" in source
    ]
    assert not offenders, (
        f"surface aux resolver references provider name(s) {offenders}"
    )


def test_ac1464_resolver_helper_has_no_surface_version_comparison():
    """Selection is by VALUE lookup only — never `surface == "v2"`."""
    source = inspect.getsource(_apply_surface_aux_selection)
    tree = ast.parse(source)
    offenders = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Compare)
        and any(
            isinstance(operand, ast.Constant) and operand.value in ("v1", "v2")
            for operand in [node.left, *node.comparators]
        )
    ]
    assert not offenders, (
        "surface selection must look the version up as a dict key, "
        f"not compare it; found {len(offenders)} comparison(s)"
    )


def test_override_helper_ignores_unknown_provider(tmp_path):
    """A provider-options entry absent from the registry is skipped."""
    _write_config(tmp_path, {"Opencode": _surface_provider(
        _SURFACE_FORMATS, _SURFACE_MECHANISMS)})
    baseline = load_providers_config(tmp_path)
    project = {"provider-options": {"GhostProvider": {"surface-version": "v2"}}}
    assert load_providers_config(tmp_path, project) == baseline


# ---------------------------------------------------------------------------
# REV-R5: non-default surface-version without a surface-formats map
# ---------------------------------------------------------------------------


def test_surface_version_warning_without_formats(tmp_path):
    """REV-R5: a non-default v1 value without a map is a fail-loud warning."""
    _write_config(tmp_path, {"Opencode": _surface_provider(None, None)})
    project = {"provider-options": {"Opencode": {"surface-version": "v1"}}}
    cfg = load_providers_config(tmp_path, project)
    warnings = _surface_version_warnings(cfg)
    assert warnings, "a non-default value without surface-formats must warn"
    assert "surface-formats" in warnings[0]


def test_surface_version_no_warning_when_formats_declared(tmp_path):
    """A provider that declares ``surface-formats`` resolves normally — no warning."""
    _write_config(tmp_path, {"Opencode": _surface_provider(
        _SURFACE_FORMATS, _SURFACE_MECHANISMS, version="v2")})
    assert _surface_version_warnings(load_providers_config(tmp_path)) == []


def test_surface_version_no_warning_for_default_v2(tmp_path):
    """The implicit v2 default without a map is valid and silent."""
    _write_config(tmp_path, {"Opencode": _surface_provider(None, None, version="v2")})
    assert _surface_version_warnings(load_providers_config(tmp_path)) == []

