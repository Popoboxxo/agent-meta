"""Provider-agnostic dispatch guard (issue #735).

Enforces the repo invariant that provider differences are expressed through
capability flags / config keys, never through literal ``provider == "Name"``
branches in ``scripts/lib/``:

1. A directory sweep over ``scripts/lib/**/*.py`` (replaces the former static
   ``_TOUCHED_MODULES`` tuple, AC-14) AST-scans every module — a newly added
   lib module is covered automatically. ``scripts/admin-server.py`` is swept
   explicitly alongside it (issue #751): three real provider-literal
   violations lived there undetected because the original sweep was scoped
   to ``scripts/lib/**`` only. Flagged are provider-name dispatch branches:
     * ``provider == "Name"`` / ``!=`` against a registered provider name,
     * ``provider in ("Name", ...)`` / ``not in`` against an enumerated literal
       container of registered provider names, and
     * ``NAME = {"Provider", ...}`` / ``frozenset({"Provider", ...})`` constant
       assignments (issue #751) — the shape that evaded the Compare-node scan
       because the provider name never appears directly in a comparison, only
       inside a named constant checked later via ``provider in CONSTANT``.
   Comments/docstrings are ignored by design (the scan is AST-based).
2. No ``surface-version`` comparison drives dispatch in ``scripts/lib/``
   (AC-23). The one documented exception is the config-reading validator
   ``artifact_validate.artifact_v2_surface`` (spec §2.5 / AC-13), which resolves
   a provider's artifact contract from declared config values; it is keyed
   explicitly below so a writer branching on ``surface-version`` is still
   caught.
3. Every registered provider carries an explicit ``commands`` boolean in
   ``config/provider-capabilities.yaml`` — no silent else-fallback.
4. ``ai-providers.yaml has_commands`` agrees with the capability flag, and every
   commands-capable provider names a target dir + format.
5. An unsupported provider produces one explicit INFO line (not silence).
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

_LIB_DIR = _REPO_ROOT / "scripts" / "lib"

#: Documented exception (AC-23, spec §2.5 / AC-13): ``artifact_v2_surface`` is
#: the validator that resolves a provider's artifact contract from the declared
#: config values (``surface-version`` + ``frontmatter-mechanism``). Keyed by
#: (module path, enclosing function) so it stays explicit and minimal — any
#: other ``surface-version`` comparison, in this module or elsewhere, is still
#: a violation.
_SURFACE_VERSION_EXCEPTIONS = {
    ("artifact_validate.py", "artifact_v2_surface"),
}

#: Value domain of the ``surface-version`` config key.
_SURFACE_VERSION_VALUES = frozenset({"v1", "v2"})


def _lib_modules() -> list[Path]:
    """Every module under ``scripts/lib/`` (recursive), sorted by path.

    The directory sweep is deliberate: a newly added lib module is covered
    without editing this test (AC-14).
    """
    return sorted(_LIB_DIR.rglob("*.py"))


def _module_name(path: Path) -> str:
    """The module's path relative to ``scripts/lib/`` (POSIX separators)."""
    return path.relative_to(_LIB_DIR).as_posix()


def _parent_map(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    return parents


def _enclosing_function(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> str:
    current = parents.get(node)
    while current is not None:
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return current.name
        current = parents.get(current)
    return "<module>"


def _provider_name(value: object, names: set[str]) -> bool:
    return isinstance(value, str) and value in names


def _provider_equality_operands(node: ast.Compare, names: set[str]) -> list[str]:
    """Registered provider-name literals compared with ``==``/``!=``."""
    operands = [node.left, *node.comparators]
    return sorted({
        o.value
        for o in operands
        if isinstance(o, ast.Constant) and _provider_name(o.value, names)
    })


def _provider_membership_operands(node: ast.Compare, names: set[str]) -> list[str]:
    """Registered provider names inside an enumerated literal container.

    Only the ``provider in ("Name", ...)`` shape is flagged — the literal must
    sit inside a tuple/list/set operand. A bare ``"Name" in some_dynamic_list``
    (e.g. ``"Claude" not in active_providers``) is an active-set membership
    check, not the dispatch anti-pattern this guard targets.
    """
    found: set[str] = set()
    for operand in [node.left, *node.comparators]:
        if not isinstance(operand, (ast.Tuple, ast.List, ast.Set)):
            continue
        for element in operand.elts:
            if isinstance(element, ast.Constant) and _provider_name(element.value, names):
                found.add(element.value)
    return sorted(found)


def _provider_dispatch_offenders(
    tree: ast.AST, module: str, names: set[str], *, prefix: str = "scripts/lib/"
) -> list[str]:
    offenders: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare):
            continue
        if any(isinstance(op, (ast.Eq, ast.NotEq)) for op in node.ops):
            consts = _provider_equality_operands(node, names)
            if consts:
                offenders.append(f"{prefix}{module}:{node.lineno}: {consts}")
                continue
        if any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
            consts = _provider_membership_operands(node, names)
            if consts:
                offenders.append(f"{prefix}{module}:{node.lineno}: {consts}")
    offenders.extend(_provider_set_constant_offenders(tree, module, names, prefix=prefix))
    return offenders


def _provider_set_literal_elements(node: ast.AST, names: set[str]) -> list[str] | None:
    """Elements of a ``set``/``frozenset`` literal, if ALL elements are
    registered provider-name string constants — else ``None``.

    Deliberately restricted to the *set* shape (``{"Claude"}`` /
    ``frozenset({"Claude"})``/``set(["Claude"])``) — NOT bare tuple/list
    literals. A tuple/list of provider names is routinely a legitimate
    default-value or fallback-registry literal (e.g. ``pipelines.py``'s
    documented ``KNOWN_PROVIDERS`` fallback tuple, ``setup.py``'s
    ``["Claude"]`` interactive-prompt default) — not the dispatch
    anti-pattern this check targets, which is always consumed via
    ``provider in CONSTANT`` / ``not in CONSTANT``.
    """
    if isinstance(node, ast.Call):
        func = node.func
        if not (isinstance(func, ast.Name) and func.id in {"set", "frozenset"}):
            return None
        if len(node.args) != 1 or node.keywords:
            return None
        node = node.args[0]
        if not isinstance(node, (ast.Set, ast.List, ast.Tuple)) or not node.elts:
            return None
    elif isinstance(node, ast.Set) and node.elts:
        pass
    else:
        return None
    values: list[str] = []
    for elt in node.elts:
        if not (isinstance(elt, ast.Constant) and _provider_name(elt.value, names)):
            return None
        values.append(elt.value)
    return sorted(values)


def _provider_set_constant_offenders(
    tree: ast.AST, module: str, names: set[str], *, prefix: str = "scripts/lib/"
) -> list[str]:
    """``NAME = {"Provider", ...}`` / ``frozenset({"Provider", ...})`` constant
    assignments (issue #751) — this shape evades the Compare-node scan above
    because the provider-name literal never appears directly in a
    comparison, only inside a named constant consulted later via
    ``provider in CONSTANT``. Flags any ``Name = <literal>`` assignment
    (module-, class- or function-scope) whose literal elements are entirely
    registered provider names.
    """
    offenders: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            if not any(isinstance(t, ast.Name) for t in node.targets):
                continue
            value_node = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            value_node = node.value
        else:
            continue
        values = _provider_set_literal_elements(value_node, names)
        if values:
            offenders.append(f"{prefix}{module}:{node.lineno}: {values}")
    return offenders


def _surface_version_dispatch_reason(node: ast.Compare) -> str | None:
    """Why ``node`` is a ``surface-version`` dispatch comparison, if it is.

    Two shapes are caught: a direct read of the ``"surface-version"`` config key
    inside the comparison (e.g. ``cfg.get("surface-version") == "v2"``), and a
    comparison against a surface-version-domain literal (``v1``/``v2``) under
    any variable name (e.g. ``surface == "v2"`` or ``sv == "v2"``). The version
    literals are otherwise unused in dispatch under ``scripts/lib/``, so this
    catches a writer that branches on the surface regardless of naming.
    """
    if any(
        isinstance(sub, ast.Constant) and sub.value == "surface-version"
        for sub in ast.walk(node)
    ):
        return "reads 'surface-version'"
    operands = [node.left, *node.comparators]
    consts = {
        o.value
        for o in operands
        if isinstance(o, ast.Constant) and isinstance(o.value, str)
    }
    if consts & _SURFACE_VERSION_VALUES:
        return "compares a surface-version value (v1/v2)"
    return None


def _surface_version_dispatch_offenders(
    tree: ast.AST,
    module: str,
    parents: dict[ast.AST, ast.AST],
    *,
    prefix: str = "scripts/lib/",
) -> list[str]:
    offenders: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare):
            continue
        if not any(
            isinstance(op, (ast.Eq, ast.NotEq, ast.In, ast.NotIn)) for op in node.ops
        ):
            continue
        reason = _surface_version_dispatch_reason(node)
        if reason is None:
            continue
        if (module, _enclosing_function(node, parents)) in _SURFACE_VERSION_EXCEPTIONS:
            continue
        offenders.append(f"{prefix}{module}:{node.lineno} ({reason})")
    return offenders


#: Display path of the explicitly-swept admin-server entrypoint (issue #751).
_ADMIN_SERVER_PATH = _REPO_ROOT / "scripts" / "admin-server.py"
_ADMIN_SERVER_LABEL = "admin-server.py"
_ADMIN_SERVER_PREFIX = "scripts/"


def _registered_providers() -> list[str]:
    data = yaml.safe_load((_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))
    return sorted((data.get("providers") or {}).keys())


def _provider_capabilities() -> dict:
    data = yaml.safe_load((_REPO_ROOT / "config" / "provider-capabilities.yaml").read_text(encoding="utf-8"))
    return data.get("capabilities") or {}


def _provider_configs() -> dict:
    data = yaml.safe_load((_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))
    return data.get("providers") or {}


def test_no_provider_name_dispatch_branches_in_lib():
    """AC-14: no ``provider == "Name"`` / ``provider in ("Name", ...)`` branch
    (nor a ``NAME = {"Provider", ...}`` constant, issue #751) may remain
    anywhere under ``scripts/lib/`` or in ``scripts/admin-server.py``.
    AST-based so comments and docstrings that *mention* the anti-pattern do
    not false-positive."""
    names = set(_registered_providers())
    modules = _lib_modules()
    assert len(modules) > 1, f"scripts/lib sweep found only {len(modules)} modules"
    offenders: list[str] = []
    for module_path in modules:
        try:
            tree = ast.parse(module_path.read_text(encoding="utf-8"))
        except SyntaxError as exc:  # a module the guard cannot inspect
            offenders.append(f"scripts/lib/{_module_name(module_path)}: unparseable: {exc}")
            continue
        offenders.extend(_provider_dispatch_offenders(tree, _module_name(module_path), names))
    try:
        admin_tree = ast.parse(_ADMIN_SERVER_PATH.read_text(encoding="utf-8"))
    except SyntaxError as exc:
        offenders.append(f"{_ADMIN_SERVER_PREFIX}{_ADMIN_SERVER_LABEL}: unparseable: {exc}")
    else:
        offenders.extend(
            _provider_dispatch_offenders(
                admin_tree, _ADMIN_SERVER_LABEL, names, prefix=_ADMIN_SERVER_PREFIX
            )
        )
    assert not offenders, (
        "Provider-name dispatch branch(es) reintroduced — dispatch via "
        "config/ai-providers.yaml capabilities (provider_has_capability) or the "
        "provider-capabilities.yaml registry instead:\n" + "\n".join(offenders)
    )


#: Legacy ``provider: str = "Name"`` default parameters that predate this guard
#: (SR-A-21). Every entry is a function whose callers all pass the provider
#: explicitly today; the allowlist only ratchets DOWN -- never add to it, make
#: the parameter required instead.
_LEGACY_PROVIDER_DEFAULT_SITES = frozenset({
    ("agent_sync.py", "_extract_and_append_critical_footer"),
    ("context.py", "_update_managed_html_block"),
    ("context.py", "_extract_rule_compact_from_content"),
    ("hook_plugins.py", "sync_release_gates"),
    ("hook_plugins.py", "sync_hook_lib"),
    ("hooks.py", "sync_hooks"),
    ("model_resolution.py", "resolve_model"),
    ("model_resolution.py", "_resolve_model_raw"),
    ("rules.py", "sync_rules"),
})


def _is_provider_literal(node: ast.AST, names: set[str]) -> bool:
    return isinstance(node, ast.Constant) and _provider_name(node.value, names)


def _provider_literal_usage_offenders(
    tree: ast.AST, module: str, names: set[str], *, prefix: str = "scripts/lib/"
) -> list[str]:
    """Provider-name literals used as data-path selectors (SR-A-21 / SR-A-06).

    Complements the ``==``/``in (..)`` guard with the shapes that slipped
    through it: ``cfg.get("Name")`` / ``cfg["Name"]``, ``"Name" in providers``,
    a literal passed as a call argument or keyword, and a literal default of a
    function parameter (allowlisted legacy sites only).
    """
    offenders: list[str] = []
    for node in ast.walk(tree):
        where = f"{prefix}{module}:{getattr(node, 'lineno', 0)}"
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defaults = [*node.args.defaults, *[d for d in node.args.kw_defaults if d]]
            if any(_is_provider_literal(d, names) for d in defaults) and (
                (Path(module).name, node.name) not in _LEGACY_PROVIDER_DEFAULT_SITES
            ):
                offenders.append(f"{where}: literal default parameter in {node.name}()")
        elif isinstance(node, ast.Subscript) and _is_provider_literal(node.slice, names):
            offenders.append(f"{where}: subscript with provider literal")
        elif isinstance(node, ast.Compare):
            if any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops) and _is_provider_literal(node.left, names):
                offenders.append(f"{where}: provider literal membership test")
        elif isinstance(node, ast.Call):
            if any(_is_provider_literal(a, names) for a in node.args):
                offenders.append(f"{where}: provider literal passed as call argument")
            if any(_is_provider_literal(k.value, names) for k in node.keywords):
                offenders.append(f"{where}: provider literal passed as keyword argument")
    return offenders


def test_no_provider_literal_usage_in_lib():
    names = set(_registered_providers())
    offenders: list[str] = []
    for module_path in _lib_modules():
        if _module_name(module_path) == "providers.py":
            # The registry module owns the framework default provider
            # (`default-provider`, embedded fallback registry) by design.
            continue
        tree = ast.parse(module_path.read_text(encoding="utf-8"))
        offenders.extend(_provider_literal_usage_offenders(tree, _module_name(module_path), names))
    admin = ast.parse(_ADMIN_SERVER_PATH.read_text(encoding="utf-8"))
    offenders.extend(
        _provider_literal_usage_offenders(admin, _ADMIN_SERVER_LABEL, names, prefix=_ADMIN_SERVER_PREFIX)
    )
    assert not offenders, (
        "Provider-name literal used as a data selector -- read the registry key "
        "(config/ai-providers.yaml) or take `provider` as a parameter:\n" + "\n".join(offenders)
    )


def test_literal_usage_guard_detects_synthetic_shapes():
    names = {"Claude", "Continue"}
    src = (
        "def f(provider='Claude'): pass\n"
        "x = cfg.get('Continue')\n"
        "y = cfg['Claude']\n"
        "ok = 'Claude' not in providers\n"
        "g('Continue')\n"
        "h(provider='Claude')\n"
    )
    found = _provider_literal_usage_offenders(ast.parse(src), "synthetic.py", names)
    assert len(found) == 6, found


def test_lib_sweep_covers_task_modules():
    """AC-14: the sweep must cover the modules added by Tasks 1–11, proving the
    glob is live (not vacuous) and no future module can bypass the guard."""
    swept = {_module_name(path) for path in _lib_modules()}
    expected = {
        "artifact_validate.py",
        "bootstrap.py",
        "mcp_provider_config.py",
        "opencode_v2_config.py",
        "pipelines.py",
        "context.py",
        "consistency/artifact_contracts.py",
        "consistency/model_contracts.py",
    }
    assert expected <= swept, sorted(expected - swept)


def test_no_surface_version_dispatch_in_lib():
    """AC-23: no ``surface-version`` comparison drives dispatch in
    ``scripts/lib/``. The writer must dispatch on the resolved
    ``mcp-config.format`` value only (spec §2.5, design DECISION-7)."""
    modules = _lib_modules()
    assert len(modules) > 1, f"scripts/lib sweep found only {len(modules)} modules"
    offenders: list[str] = []
    for module_path in modules:
        try:
            tree = ast.parse(module_path.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            offenders.append(f"scripts/lib/{_module_name(module_path)}: unparseable: {exc}")
            continue
        offenders.extend(
            _surface_version_dispatch_offenders(
                tree, _module_name(module_path), _parent_map(tree)
            )
        )
    assert not offenders, (
        "surface-version dispatch comparison(s) reintroduced — select the "
        "declared mcp-config.format in config data and dispatch on that value "
        "only (AC-23). Documented exception: "
        f"{sorted(_SURFACE_VERSION_EXCEPTIONS)}:\n" + "\n".join(offenders)
    )


# Synthetic snippets proving the guard is live (not vacuous). They live in the
# test module — never in ``scripts/lib/`` — so they cannot trip the sweep.
_SYNTH_PROVIDER_EQ = "def f(provider):\n    if provider == 'Claude':\n        return 1\n"
_SYNTH_PROVIDER_IN = "def f(provider):\n    if provider in ('Claude', 'Gemini'):\n        return 1\n"
_SYNTH_PROVIDER_SET_CONST = "PROVIDERS = {'Claude'}\n"
_SYNTH_PROVIDER_FROZENSET_CONST = "_ALWAYS_APPLY_PROVIDERS = frozenset({'Continue'})\n"
_SYNTH_SURFACE_BRANCH = "def write(sv):\n    if sv == 'v2':\n        return 1\n"
_SYNTH_VALIDATOR = (
    "def artifact_v2_surface(pc):\n"
    "    surface = pc.get('surface-version', 'v1')\n"
    "    return surface == 'v2'\n"
)


def test_guard_detects_synthetic_provider_dispatch():
    """TDD pin: equality and enumerated-membership branches are both caught."""
    names = set(_registered_providers())
    assert _provider_dispatch_offenders(
        ast.parse(_SYNTH_PROVIDER_EQ), "synthetic.py", names
    )
    assert _provider_dispatch_offenders(
        ast.parse(_SYNTH_PROVIDER_IN), "synthetic.py", names
    )


def test_guard_detects_synthetic_provider_set_constant():
    """TDD pin (issue #751): ``NAME = {"Provider", ...}`` and
    ``NAME = frozenset({"Provider", ...})`` constant assignments are caught
    even though no comparison ever mentions the literal directly — this is
    the exact shape ``_ALWAYS_APPLY_PROVIDERS``/``PROVIDERS`` had before the
    fix, and would have evaded the pre-#751 Compare-node-only scan."""
    names = set(_registered_providers())
    assert _provider_dispatch_offenders(
        ast.parse(_SYNTH_PROVIDER_SET_CONST), "synthetic.py", names
    )
    assert _provider_dispatch_offenders(
        ast.parse(_SYNTH_PROVIDER_FROZENSET_CONST), "synthetic.py", names
    )


def test_guard_detects_synthetic_surface_version_dispatch():
    """TDD pin: a writer branching on ``surface-version`` is caught."""
    tree = ast.parse(_SYNTH_SURFACE_BRANCH)
    assert _surface_version_dispatch_offenders(tree, "writer.py", _parent_map(tree))


def test_guard_exempts_only_documented_validator():
    """The validator exception is minimal: identical code in any other module
    (or any other function) is still reported."""
    tree = ast.parse(_SYNTH_VALIDATOR)
    parents = _parent_map(tree)
    assert not _surface_version_dispatch_offenders(tree, "artifact_validate.py", parents)
    assert _surface_version_dispatch_offenders(tree, "mcp_provider_config.py", parents)


def test_the_three_751_sites_resolve_via_capability_flags():
    """Issue #751: the 3 confirmed violations each now resolve through a
    declared ``config/ai-providers.yaml`` capability instead of a provider-
    name literal — pinned so a regression (capability removed from the
    config, or the literal silently reintroduced) is caught here directly,
    not only by the generic sweep above."""
    from lib.providers import provider_has_capability
    from lib.rules import sync_rules  # noqa: F401 (import-only: no _ALWAYS_APPLY_PROVIDERS left)
    from lib.skill_channel import provider_supports_skill_channel

    providers_cfg = _provider_configs()

    # 1. admin-server.py flat model-overrides fallback.
    claude_pc = providers_cfg.get("Claude") or {}
    assert provider_has_capability(claude_pc, "model-overrides-flat")
    admin_server_src = (_REPO_ROOT / "scripts" / "admin-server.py").read_text(encoding="utf-8")
    assert 'provider == "Claude"' not in admin_server_src
    assert "provider_has_capability(pc, \"model-overrides-flat\")" in admin_server_src

    # 2. rules.py alwaysApply dispatch (formerly _ALWAYS_APPLY_PROVIDERS).
    continue_pc = providers_cfg.get("Continue") or {}
    assert provider_has_capability(continue_pc, "rules-always-apply")
    assert not provider_has_capability(claude_pc, "rules-always-apply")
    assert "_ALWAYS_APPLY_PROVIDERS" not in (_LIB_DIR / "rules.py").read_text(encoding="utf-8")

    # 3. skill_channel.py native-skill-channel dispatch (formerly PROVIDERS).
    # IC-15 Nr. 2: Continue declares the native skill channel too (.continue/skills);
    # a provider without the capability (Opencode) never gets it.
    opencode_pc = providers_cfg.get("Opencode") or {}
    assert provider_has_capability(claude_pc, "native-skill-channel")
    assert provider_has_capability(continue_pc, "native-skill-channel")
    assert not provider_has_capability(opencode_pc, "native-skill-channel")
    assert provider_supports_skill_channel("Claude", claude_pc) is True
    assert provider_supports_skill_channel("Continue", continue_pc) is True
    assert provider_supports_skill_channel("Opencode", opencode_pc) is False
    skill_channel_src = (_LIB_DIR / "skill_channel.py").read_text(encoding="utf-8")
    assert "PROVIDERS = " not in skill_channel_src


def test_cleanup_preview_documented():
    """AC-20 (SPEC-STALE-ROLE-CLEANUP-2026-09-13, Task 8): the planning-only
    ``--cleanup-preview`` mode must be documented in the CLI reference together
    with its rc semantics (0 even for a non-empty stale set, 1 only on
    internal failure)."""
    cli_ref = (_REPO_ROOT / "docs" / "api" / "cli-reference.md").read_text(encoding="utf-8")
    assert "--cleanup-preview" in cli_ref, (
        "docs/api/cli-reference.md must document the --cleanup-preview flag"
    )
    lowered = cli_ref.lower()
    assert "exit code 0" in lowered, (
        "docs/api/cli-reference.md must state the rc-0 semantics of "
        "--cleanup-preview (a non-empty stale set still exits 0)"
    )


def test_admin_cleanup_routes_documented():
    """AC-20 (SPEC-STALE-ROLE-CLEANUP-2026-09-13, Task 8): both cleanup POST
    routes and the mandatory confirm/fingerprint handshake must be documented
    in the Admin-UI reference."""
    ref = (_REPO_ROOT / "docs" / "api" / "admin-ui-reference.md").read_text(encoding="utf-8")
    assert "/api/roles/cleanup/preview" in ref, (
        "docs/api/admin-ui-reference.md must document the preview route"
    )
    assert "/api/roles/cleanup/apply" in ref, (
        "docs/api/admin-ui-reference.md must document the apply route"
    )
    lowered = ref.lower()
    assert "confirm" in lowered, (
        "docs/api/admin-ui-reference.md must document the confirm requirement"
    )
    assert "fingerprint" in lowered, (
        "docs/api/admin-ui-reference.md must document the fingerprint check"
    )


@pytest.mark.parametrize("provider", _registered_providers())
def test_every_provider_has_explicit_commands_capability(provider):
    caps = _provider_capabilities().get(provider, {})
    assert "commands" in caps, (
        f"Provider '{provider}' has no explicit 'commands' entry in "
        "config/provider-capabilities.yaml — an absent key means the commands "
        "path silently reports unsupported (issue #735)."
    )
    assert isinstance(caps["commands"], bool), (
        f"Provider '{provider}'.commands must be a boolean, got {caps['commands']!r}"
    )


@pytest.mark.parametrize("provider", _registered_providers())
def test_every_provider_has_explicit_runtime_gate_capability(provider):
    """AC-01 (SPEC-OPENCODE-RUNTIME-GATE-2026-09-13): every registered provider
    must carry an explicit ``runtime_gate`` tier in
    ``config/provider-capabilities.yaml``, and its value must be one of the
    canonical tiers from ``scripts/lib/runtime_gate.py``. An absent key
    resolves fail-safe to ``advisory`` at runtime, but omitting it would
    silently document a weaker gate than intended — this test turns the
    omission into a failure (same obligation as ``commands``)."""
    from lib.runtime_gate import RUNTIME_GATE_TIERS

    caps = _provider_capabilities().get(provider, {})
    assert "runtime_gate" in caps, (
        f"Provider '{provider}' has no explicit 'runtime_gate' entry in "
        "config/provider-capabilities.yaml — an absent key silently resolves "
        "to 'advisory' (fail-safe), which would understate or overstate the "
        "gate. Declare one of: " + ", ".join(RUNTIME_GATE_TIERS)
    )
    assert caps["runtime_gate"] in RUNTIME_GATE_TIERS, (
        f"Provider '{provider}'.runtime_gate={caps['runtime_gate']!r} is not a "
        "canonical tier — expected one of: " + ", ".join(RUNTIME_GATE_TIERS)
    )


@pytest.mark.parametrize("provider", _registered_providers())
def test_every_provider_has_explicit_route_intent_tool_capability(provider):
    """Every registered provider must carry an explicit ``route_intent_tool``
    boolean in ``config/provider-capabilities.yaml`` (same obligation as
    ``commands``/``runtime_gate``). The runtime default is fail-safe ``false``
    — the generated definition is prompt text, not a callable tool — so an
    omission would leave the orchestrator mandate ungated. ``true`` may only be
    set after a live route_intent acceptance proof."""
    caps = _provider_capabilities().get(provider, {})
    assert "route_intent_tool" in caps, (
        f"Provider '{provider}' has no explicit 'route_intent_tool' entry in "
        "config/provider-capabilities.yaml — declare the harness contract "
        "explicitly (false until a live route_intent call is proven)."
    )
    assert isinstance(caps["route_intent_tool"], bool), (
        f"Provider '{provider}'.route_intent_tool must be a boolean, got "
        f"{caps['route_intent_tool']!r}"
    )


#: Base keys every ``runtime_model_override`` declaration must carry (IC-3,
#: SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07).
_RUNTIME_MODEL_OVERRIDE_KEYS = (
    "supported",
    "verified_state",
    "tool_param",
    "value_kind",
    "token_map",
    "probe_ref",
)
_RUNTIME_MODEL_VERIFIED_STATES = frozenset({"VERIFIED-RUNTIME", "DOCUMENTED", "UNVERIFIED"})
_RUNTIME_MODEL_VALUE_KINDS = frozenset({"model-id", "enum-token"})


def _runtime_model_override_errors(declaration: object) -> list[str]:
    """IC-3 invariant errors of one *effective* runtime-model capability.

    ``VERIFIED-RUNTIME`` is only valid with a non-empty ``probe_ref`` and, for
    ``value_kind: enum-token``, a non-empty ``token_map`` -- no guessed runtime
    tokens.
    """
    if not isinstance(declaration, dict):
        return [f"not a mapping: {declaration!r}"]
    errors = [
        f"missing key {key!r}"
        for key in _RUNTIME_MODEL_OVERRIDE_KEYS
        if key not in declaration
    ]
    if not isinstance(declaration.get("supported"), bool):
        errors.append(f"supported must be a boolean, got {declaration.get('supported')!r}")
    if declaration.get("verified_state") not in _RUNTIME_MODEL_VERIFIED_STATES:
        errors.append(
            f"verified_state {declaration.get('verified_state')!r} is not one of "
            f"{sorted(_RUNTIME_MODEL_VERIFIED_STATES)}"
        )
    tool_param = declaration.get("tool_param")
    if tool_param is not None and not isinstance(tool_param, str):
        errors.append(f"tool_param must be a string or null, got {tool_param!r}")
    if declaration.get("value_kind") not in _RUNTIME_MODEL_VALUE_KINDS | {None}:
        errors.append(
            f"value_kind {declaration.get('value_kind')!r} is not one of "
            f"{sorted(_RUNTIME_MODEL_VALUE_KINDS)} or null"
        )
    if not isinstance(declaration.get("token_map"), dict):
        errors.append(f"token_map must be a mapping, got {declaration.get('token_map')!r}")
    probe_ref = declaration.get("probe_ref")
    if probe_ref is not None and (not isinstance(probe_ref, str) or not probe_ref.strip()):
        errors.append(f"probe_ref must be a non-empty string or null, got {probe_ref!r}")
    if declaration.get("verified_state") == "VERIFIED-RUNTIME":
        if not probe_ref:
            errors.append("VERIFIED-RUNTIME requires a non-empty probe_ref")
        if declaration.get("value_kind") == "enum-token" and not declaration.get("token_map"):
            errors.append("VERIFIED-RUNTIME with value_kind 'enum-token' requires a non-empty token_map")
    return errors


@pytest.mark.parametrize("provider", _registered_providers())
def test_runtime_model_override_declared_for_every_provider(provider):
    """AC-19 (IC-3): every registered provider carries the runtime-model base
    keys, and every ``by-surface`` overlay resolves to a valid capability."""
    from lib.surface_view import merge_profile_override

    declaration = _provider_capabilities().get(provider, {}).get("runtime_model_override")
    assert declaration is not None, (
        f"Provider '{provider}' has no 'runtime_model_override' entry in "
        "config/provider-capabilities.yaml (IC-3)."
    )
    errors = _runtime_model_override_errors(declaration)
    assert not errors, f"Provider '{provider}': {errors}"
    by_surface = declaration.get("by-surface") or {}
    assert isinstance(by_surface, dict), f"Provider '{provider}'.by-surface must be a mapping"
    base = {key: value for key, value in declaration.items() if key != "by-surface"}
    for profile, overlay in by_surface.items():
        assert isinstance(overlay, dict), (provider, profile)
        effective = merge_profile_override(dict(base), overlay)
        errors = _runtime_model_override_errors(effective)
        assert not errors, f"Provider '{provider}' surface '{profile}': {errors}"


def test_verified_runtime_requires_probe_evidence():
    """AC-19 (IC-3): synthetic capability dicts pin the invariant -- a
    VERIFIED-RUNTIME state without ``probe_ref`` (or without ``token_map`` for
    an enum-token value kind) is an error, never a silent claim."""
    unverified = {
        "supported": False,
        "verified_state": "UNVERIFIED",
        "tool_param": None,
        "value_kind": None,
        "token_map": {},
        "probe_ref": None,
    }
    assert not _runtime_model_override_errors(unverified)

    verified_without_probe = {**unverified, "supported": True, "verified_state": "VERIFIED-RUNTIME"}
    assert _runtime_model_override_errors(verified_without_probe)

    verified = {**verified_without_probe, "probe_ref": "docs/probes/runtime-model-override.md"}
    assert not _runtime_model_override_errors(verified)

    enum_without_tokens = {**verified, "value_kind": "enum-token"}
    assert _runtime_model_override_errors(enum_without_tokens)
    assert not _runtime_model_override_errors(
        {**enum_without_tokens, "token_map": {"pro": "Pro"}}
    )


@pytest.mark.parametrize("provider", _registered_providers())
def test_has_commands_flag_matches_capability(provider):
    has_commands = bool(_provider_configs().get(provider, {}).get("has_commands", False))
    capability = bool(_provider_capabilities().get(provider, {}).get("commands", False))
    assert has_commands == capability, (
        f"Provider '{provider}': ai-providers.yaml has_commands={has_commands} "
        f"disagrees with provider-capabilities.yaml commands={capability} — "
        "the two registries must stay in sync (issue #735)."
    )


@pytest.mark.parametrize("provider", _registered_providers())
def test_commands_capable_provider_names_dir_and_format(provider):
    caps = _provider_capabilities().get(provider, {})
    if caps.get("commands") is not True:
        return
    pc = _provider_configs().get(provider, {})
    assert pc.get("commands_dir"), (
        f"Provider '{provider}' declares commands: true but has no commands_dir "
        "in config/ai-providers.yaml — sync would fail loudly (issue #735)."
    )
    assert pc.get("commands_format") in {"markdown", "continue", "toml"}, (
        f"Provider '{provider}' needs an explicit commands_format "
        "(markdown|continue|toml) in config/ai-providers.yaml."
    )


def _commands_capable_providers() -> list[str]:
    caps = _provider_capabilities()
    return [p for p in _registered_providers() if caps.get(p, {}).get("commands") is True]


def _commands_disabled_providers() -> list[str]:
    caps = _provider_capabilities()
    return [p for p in _registered_providers() if caps.get(p, {}).get("commands") is not True]


@pytest.mark.parametrize("provider", _commands_capable_providers())
def test_commands_capable_provider_emits_at_least_one_command(provider, tmp_path):
    """Issue #807 (F18) capability contract: every provider that declares
    ``commands: true`` must actually receive commands from a sync — no provider
    may be marked capable while the generator silently emits nothing."""
    from lib.commands import sync_commands_for_provider
    from lib.log import SyncLog

    pc = _provider_configs()[provider]
    sync_commands_for_provider(
        _REPO_ROOT, tmp_path, {}, SyncLog(), dry_run=False,
        provider=provider, provider_config=_provider_configs(), variables={},
    )
    target_dir = tmp_path / pc["commands_dir"]
    ext = pc.get("commands_ext", ".md")
    emitted = [
        f for f in target_dir.glob(f"*{ext}")
        if not f.name.startswith(".agent-meta")
    ]
    assert emitted, (
        f"Provider '{provider}' declares commands: true but sync emitted 0 "
        f"commands into '{pc['commands_dir']}' (issue #807)."
    )


@pytest.mark.parametrize("provider", _commands_disabled_providers())
def test_commands_disabled_provider_emits_nothing(provider, tmp_path):
    """A verified ``commands: false`` decision must stay fail-quiet: sync writes
    no command files anywhere under the project root."""
    from lib.commands import sync_commands_for_provider
    from lib.log import SyncLog

    sync_commands_for_provider(
        _REPO_ROOT, tmp_path, {}, SyncLog(), dry_run=False,
        provider=provider, provider_config=_provider_configs(), variables={},
    )
    written = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert not written, (
        f"Provider '{provider}' has commands: false but sync wrote {written} "
        "— the capability gate leaked."
    )


def test_issue_807_verified_command_surface_decisions():
    """Regression pin for issue #807 (F18). Copilot, Mammouth and ZCode have a
    real project command surface (flipped to true). Codex and KimiCode have no
    project-scoped custom-command surface and stay false as documented
    capability decisions. Both registries must agree."""
    caps = _provider_capabilities()
    pc = _provider_configs()
    for provider in ("Copilot", "Mammouth", "ZCode"):
        assert caps[provider]["commands"] is True, provider
        assert pc[provider]["has_commands"] is True, provider
        assert pc[provider].get("commands_dir"), provider
    for provider in ("Codex", "KimiCode"):
        assert caps[provider]["commands"] is False, provider
        assert pc[provider]["has_commands"] is False, provider
        assert not pc[provider].get("commands_dir"), provider


class _LogRecorder:
    def __init__(self):
        self.events = []

    def note(self, label, detail):
        self.events.append(("note", label, detail))

    def action(self, kind, label, detail):
        self.events.append(("action", kind, label, detail))

    def skip(self, label, reason):
        self.events.append(("skip", label, reason))

    def warning(self, msg):
        self.events.append(("warning", msg))


def test_unsupported_provider_logs_explicit_note_instead_of_silence(tmp_path):
    from lib.commands import sync_commands_for_provider

    log = _LogRecorder()
    sync_commands_for_provider(
        _REPO_ROOT, tmp_path, {}, log, dry_run=True,
        provider="Codex", provider_config=_provider_configs(),
    )
    notes = [e for e in log.events if e[0] == "note" and e[1] == "commands"]
    assert notes, "unsupported provider must emit an explicit commands INFO line"
    assert "not supported" in notes[0][2]


def test_commands_capable_provider_without_dir_fails_loudly(tmp_path):
    from lib.commands import sync_commands_for_provider
    from lib.io import SyncError

    log = _LogRecorder()
    with pytest.raises(SyncError):
        sync_commands_for_provider(
            _REPO_ROOT, tmp_path, {}, log, dry_run=True,
            provider="Opencode", provider_config={"Opencode": {}},
        )


def test_context_adapter_dispatch_is_key_driven_without_provider_literals():
    """AC-12: the adapter filename dispatch is driven purely by the
    ``context_adapter`` keys, never by a provider-name branch."""
    from lib.providers import resolve_context_filename

    adapter_pc = {"context_adapter": True, "context_adapter_file": "ADAPTER.md"}
    assert (
        resolve_context_filename("AGENTS.md", "SomeFutureProvider", adapter_pc)
        == "ADAPTER.md"
    )
    direct_pc = {"context_file": "AGENTS.md"}
    assert (
        resolve_context_filename("AGENTS.md", "SomeFutureProvider", direct_pc)
        == "AGENTS.md"
    )


def test_reference_standards_seams_are_in_lib_sweep():
    """AC-14: the reference_standards production seams are covered by the
    provider-agnostic AST sweep above — no provider-name literal may creep
    into the new strip resolver call site or the consistency module."""
    swept = {_module_name(path) for path in _lib_modules()}
    for module in ("provider_transform.py", "consistency/reference_standards.py"):
        assert module in swept, module
        assert (_LIB_DIR / module).exists(), module


# --- SPEC-WORKER-CONTROL-CAPABILITY-2026-11-19, IC-2 / AC 3, 4, 10 ---------
def _worker_config(providers):
    return {
        "project": {"name": "worker", "prefix": "wk"},
        "ai-providers": providers,
        "roles": ["orchestrator", "developer"],
    }


def _worker_variables(providers):
    from lib.config import build_variables
    return build_variables(_worker_config(providers), _REPO_ROOT)[0]


def test_worker_control_enabled_true_when_provider_declares_tools():
    """AC 1/3: an active provider with worker-control tools enables the gate."""
    variables = _worker_variables(["Claude"])
    assert variables["WORKER_CONTROL_ENABLED"] == "true"


def test_worker_control_enabled_false_without_declared_tools():
    """AC 3: a provider without worker-control tools resolves fail-safe false."""
    variables = _worker_variables(["Opencode"])
    assert variables["WORKER_CONTROL_ENABLED"] == "false"


def test_progress_chat_push_is_messaging_capability_not_hooks():
    """AC 4: Codex declares messaging tools but has no verified hook_protocol;
    the push gate must still be true (no hook / provider-name coupling)."""
    variables = _worker_variables(["Codex"])
    assert variables["PROGRESS_CHAT_PUSH_ENABLED"] == "true"


def test_per_provider_worker_control_override_is_capability_driven():
    """AC 3: per-provider overrides derive from worker_control_tools, so a
    tool-less provider is false and a tool-bearing provider is true — the same
    capability seam for every provider, never a provider-name branch."""
    from lib.agent_sync import _build_provider_vars
    from lib.providers import load_providers_config

    pc = load_providers_config(_REPO_ROOT)
    for provider, expected in (
        ("Claude", "true"),
        ("Opencode", "false"),
        ("Codex", "true"),
        ("Gemini", "true"),
    ):
        merged = _build_provider_vars(
            pc.get(provider) or {}, provider, {}, _REPO_ROOT,
            active_set=frozenset(),
        )
        assert merged["WORKER_CONTROL_ENABLED"] == expected, (
            f"{provider}: per-provider WORKER_CONTROL_ENABLED override"
        )


def test_worker_control_tools_variable_is_provider_scoped():
    """IC-3 / AC 1/2: WORKER_CONTROL_TOOLS carries exactly the active
    provider's declared tool names as a backtick list — empty for a tool-less
    provider. Derived from the capability key, never a provider-name branch."""
    from lib.agent_sync import _build_provider_vars
    from lib.providers import load_provider_capabilities, load_providers_config

    pc = load_providers_config(_REPO_ROOT)
    caps = load_provider_capabilities(_REPO_ROOT)
    for provider in ("Claude", "Codex", "Gemini", "Opencode"):
        merged = _build_provider_vars(
            pc.get(provider) or {}, provider, {}, _REPO_ROOT,
            active_set=frozenset(),
        )
        declared = (caps.get(provider) or {}).get("worker_control_tools") or []
        expected = ", ".join(f"`{t}`" for t in declared)
        assert merged["WORKER_CONTROL_TOOLS"] == expected, (
            f"{provider}: per-provider WORKER_CONTROL_TOOLS override"
        )


def test_worker_control_placeholder_is_registered():
    """IC-2 fail-safe: the new gate must be a known placeholder, otherwise
    B2's {{#if WORKER_CONTROL_ENABLED}} gate raises an unknown-placeholder
    finding during sync."""
    from lib.consistency.placeholders import check_placeholders

    findings = check_placeholders(
        _REPO_ROOT / "agents" / "1-generic" / "orchestrator.md",
        "---\nname: x\n---\nValue: {{WORKER_CONTROL_ENABLED}}\n",
        _REPO_ROOT,
    )
    unknown = [f for f in findings if f.check == "placeholders.unknown"]
    assert not unknown, unknown


def test_worker_control_resolver_sites_are_capability_driven():
    """AC 10: the B1 resolver sites read the capability key, never a literal
    provider-name comparison (the AST sweep above enforces the repo-wide
    invariant; this pins the new sites explicitly)."""
    for rel in (
        "scripts/lib/config.py",
        "scripts/lib/agent_sync.py",
        "scripts/lib/provider_transform.py",
    ):
        source = (_REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "worker_control_tools" in source, rel


# --- Task 22 (F-PA1): provider-neutral gate function names ----------------


def test_isolation_exports_neutral_names():
    """F-PA1: the runtime/surface gate functions must carry provider-neutral
    names in the generic library."""
    from lib import isolation

    for name in (
        "sync_runtime_gate",
        "rollback_runtime_gate",
        "reconcile_surface_gate",
    ):
        assert hasattr(isolation, name), name


def test_no_opencode_named_gate_functions_in_generic_loop():
    """F-PA1: the generic dispatch loop must not name provider-specific gates."""
    for rel in ("scripts/lib/cli_commands.py", "scripts/lib/sync_pipeline.py"):
        source = (_REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "opencode_runtime_gate" not in source, rel
        assert "opencode_surface_gate" not in source, rel
