"""Issue #1593/#1594 audit — UI + server batch 2.

Findings covered here (audit base ``main@f3645973``):

* U8  admin-ui   onchange used the non-standard global ``event`` object
* U9  admin-ui   provider-deactivation save errors were swallowed
* U12 admin-ui   form labels were not linked to their inputs
* U17 admin-ui   filter comparison mixed lowercased cells with a raw filter
* U18 admin-ui   provider filter silently ignored when the provider is gone
* U19 admin-ui   API errors rendered as empty data (misleading empty state)
* U20 admin-ui   async click handlers without catch / without failure feedback
* S4  admin      ``backups_to_prune`` accepted without type check
* S19 admin      comment claimed atomic write, code wrote directly (already fixed)
* S20 admin      pricing reset reported success without a change (already fixed)
* s6  admin      ``_apply_pricing_overlay`` violated its "returns a new dict" doc
* s7  admin      operator precedence obscured intent in ``_provider_model_tiers``

U8, U17, S19 and S20 were already fixed on ``main`` when this batch started;
their tests are regression pins, the rest are the fix evidence. HTML findings
are pinned structurally *and* behaviourally where the shipped function can be
executed against a small stub (``node``), following the pattern of
``tests/test_ui_server_batch_1593_1594.py``.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
ADMIN_UI = REPO_ROOT / "docs" / "ui" / "admin-ui.html"
ADMIN_SERVER_PATH = REPO_ROOT / "scripts" / "admin-server.py"


def _html() -> str:
    return ADMIN_UI.read_text(encoding="utf-8")


def _slice(text: str, start: str, end: str) -> str:
    assert start in text, f"missing start marker: {start}"
    i = text.index(start)
    j = text.index(end, i)
    assert j > i
    return text[i:j]


def _run_node(script: str) -> str:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available for JS behaviour check")
    proc = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


# ---------------------------------------------------------------------------
# Shared JS stubs: the module-level ``el()`` helper plus a fake DOM node
# ---------------------------------------------------------------------------

_JS_EL = _slice(_html(), "function el(tag, attrs = {}, children = [])", "function clone(obj)")

_JS_FAKE_DOM = """
function _node(tag) {
  return {
    tag, attrs: {}, children: [], style: {}, dataset: {},
    className: "", id: "",
    appendChild(c) { this.children.push(c); return c; },
    prepend(c) { this.children.unshift(c); return c; },
    setAttribute(k, v) { this.attrs[k] = v; },
    addEventListener() {},
  };
}
const document = {
  createElement: (t) => _node(t),
  createTextNode: (t) => ({ text: t }),
};
"""


def _load_admin_server():
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("admin_server_batch2", ADMIN_SERVER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# U8 — no usage of the non-standard global ``event`` object (already fixed)
# ---------------------------------------------------------------------------


def test_admin_ui_has_no_global_event_object_left():
    html = _html()
    assert "event.target" not in html
    assert "window.event" not in html
    # The deactivation toggle takes its own event parameter.
    assert "onchange: (ev) => { enabled = ev.target.checked;" in html


# ---------------------------------------------------------------------------
# U9 — provider-deactivation save failure is surfaced and state is consistent
# ---------------------------------------------------------------------------

_RESTORE_BLOCK_START = "const restorePersistedControls = () => {"
# End of the whole save block (the handler is an argument of the preceding
# ``saveRow.appendChild(...)`` call, so the slice must run to the next button).
_RESTORE_BLOCK_END = (
    'saveRow.appendChild(el("button", { class: "btn", onclick: () => router.resolve() }, ["Refresh"]));'
)
_RESTORE_ARROW_END = (
    'saveRow.appendChild(el("button", { class: "btn btn-primary", onclick: async () => {'
)


def test_provider_deactivation_save_no_longer_swallows_errors():
    html = _html()
    block = _slice(html, _RESTORE_BLOCK_START, _RESTORE_BLOCK_END)
    # The dead ``try { await saveConfig(...) } catch { /* ignore */ }`` wrapper
    # is gone; the result is branched on instead.
    assert 'try { await saveConfig("project", data, status); }' not in block
    assert "} catch { /* ignore */ }" not in block
    assert 'if (!(await saveConfig("project", data, status))) {' in block


def test_provider_deactivation_save_rolls_controls_back_on_failure():
    html = _html()
    block = _slice(html, _RESTORE_BLOCK_START, _RESTORE_BLOCK_END)
    # Both failure paths (saveConfig() == false and a thrown loadProject())
    # restore the persisted state instead of leaving an unsaved toggle active.
    assert block.count("restorePersistedControls();") == 2
    assert "controls restored, nothing was written." in block


def test_restore_persisted_controls_reverts_unsaved_toggle():
    block = _slice(_html(), _RESTORE_BLOCK_START, _RESTORE_ARROW_END)
    script = "\n".join([
        "let enabled = true;",
        "const enabledToggle = { checked: true };",
        "const modeSel = { disabled: false, value: 'selective' };",
        "const deactStatus = { enabled: false, mode: 'all' };",
        block,
        "restorePersistedControls();",
        "console.log(JSON.stringify([enabled, enabledToggle.checked, modeSel.value, modeSel.disabled]));",
    ])
    assert json.loads(_run_node(script)) == [False, False, "all", True]


@pytest.mark.parametrize(
    ("put_body", "expected"),
    [
        ("async () => ({ backup: 'b' })", "true"),
        ("async () => { throw new Error('boom'); }", "false"),
    ],
    ids=["success", "failure"],
)
def test_save_config_reports_its_result(put_body, expected):
    """``saveConfig`` must return a boolean instead of throwing or returning undefined."""
    block = _slice(_html(), "async function saveConfig(key, statusEl) {",
                   "function undoConfig(key, statusEl) {")
    script = "\n".join([
        "const toasts = [];",
        "const toast = (m, kind) => toasts.push([kind, m]);",
        "const state = { state: { configs: { project: { a: 1 } } }, setConfig() {} };",
        f"const api = {{ put: {put_body} }};",
        block,
        "(async () => {",
        "  const ok = await saveConfig('project', { textContent: '', style: {} });",
        "  console.log(String(ok));",
        "})();",
    ])
    assert _run_node(script) == expected


# ---------------------------------------------------------------------------
# U12 — labels are programmatically linked to their controls
# ---------------------------------------------------------------------------

_FIELD_BLOCK = _slice(
    _html(), "const field = (labelText, control, hint) => {",
    '    body.appendChild(field("Name"',
)


def test_test_env_field_gives_control_an_id_and_label_for():
    script = "\n".join([
        _JS_FAKE_DOM,
        _JS_EL,
        "let fieldSeq = 0;",
        _FIELD_BLOCK,
        "const input = _node('input');",
        "const box = field('Name', input, 'hint');",
        "const label = box.children[0];",
        "console.log(JSON.stringify({",
        "  tag: label.tag, forAttr: label.attrs.for, controlId: input.id,",
        "  text: label.children[0].text, sameId: label.attrs.for === input.id,",
        "}));",
    ])
    result = json.loads(_run_node(script))
    assert result["tag"] == "label"
    assert result["text"] == "Name"
    assert result["controlId"].startswith("env-field-")
    assert result["sameId"] is True


def test_env_field_links_text_inputs():
    """Environment-variables modal (``envField``) links its text controls.

    The checkbox branch is intentionally not exercised: it carries a separate,
    pre-existing defect (the ``<label>`` holding the checkbox is never appended
    to the field, so ``Required``/``Secret`` do not render at all). That is a
    visible-behaviour change and out of scope for this batch.
    """
    block = _slice(_html(), "function envField(label, inputEl, help) {", "function dropdownField(")
    script = "\n".join([
        _JS_FAKE_DOM,
        _JS_EL,
        "let envFieldSeq = 0;",
        block,
        "const text = _node('input');",
        "const box = envField('Name', text, 'hint');",
        "const label = box.children[0];",
        "console.log(JSON.stringify({",
        "  forAttr: label.attrs.for, controlId: text.id, text: label.children[0].text,",
        "  sameId: label.attrs.for === text.id,",
        "}));",
    ])
    result = json.loads(_run_node(script))
    assert result["text"] == "Name"
    assert result["controlId"].startswith("env-var-field-")
    assert result["sameId"] is True


# ---------------------------------------------------------------------------
# U17 — filter comparison normalizes both sides (already fixed)
# ---------------------------------------------------------------------------


def test_registry_filters_normalize_both_sides():
    block = _slice(
        _html(),
        'const applyFilters = () => {\n      tableWrap.querySelectorAll("tbody tr")',
        "const mkSelect = (key, opts) =>",
    )
    assert "p.includes(filterState.provider.toLowerCase())" in block
    assert "m.includes(filterState.model.toLowerCase())" in block
    assert "c === filterState.category.toLowerCase()" in block
    # No comparison left with a raw (non-lowercased) filter value.
    assert "m.includes(filterState.model)" not in block
    assert "c === filterState.category)" not in block


# ---------------------------------------------------------------------------
# U18 — an unknown provider filter is handled explicitly
# ---------------------------------------------------------------------------


def test_unknown_provider_filter_stops_the_table_instead_of_showing_all():
    html = _html()
    block = _slice(html, "const isUnknownProviderFilter = () =>",
                   "const collectFilteredModels = () => {")
    assert "allProviderIds.includes(state.filterProvider)" in block
    # collectFilteredModels must not fall back to every provider for a stale id.
    collector = _slice(html, "const collectFilteredModels = () => {",
                       "// Header inline filters")
    assert "isUnknownProviderFilter()" in collector
    assert "? []" in collector
    assert "state.filterProvider ? [state.filterProvider] : allProviderIds" in collector


def test_unknown_provider_filter_is_reported_with_a_reset_action():
    html = _html()
    note = _slice(html, "if (isUnknownProviderFilter()) {", "} else if (d.source === \"error\") {")
    assert 'Provider filter "${state.filterProvider}" is not in the current catalog.' in note
    assert '["Reset filter"]' in note
    assert 'setProviderFilter("")' in note


def test_unknown_provider_filter_predicate_is_behavioural():
    block = _slice(_html(), "const isUnknownProviderFilter = () =>",
                   "const collectFilteredModels = () => {")
    script = "\n".join([
        "const allProviderIds = ['anthropic'];",
        "const state = { filterProvider: 'removed-provider' };",
        block,
        "const stale = isUnknownProviderFilter();",
        "state.filterProvider = '';",
        "const none = isUnknownProviderFilter();",
        "state.filterProvider = 'anthropic';",
        "const known = isUnknownProviderFilter();",
        "console.log(JSON.stringify([stale, none, known]));",
    ])
    assert json.loads(_run_node(script)) == [True, False, False]


# ---------------------------------------------------------------------------
# U19 — a failed load renders an error state, not an empty one
# ---------------------------------------------------------------------------


def test_loaders_keep_the_error_apart_from_the_data():
    html = _html()
    assert "registryError: null," in html
    assert "modelsDevError: null," in html
    loaders = _slice(html, "async function loadRegistry() {", "async function loadProviders() {")
    assert "state.registryError = (err && err.message) || String(err);" in loaders
    assert "state.modelsDevError = (err && err.message) || String(err);" in loaders
    # Both tables show the failure and a retry affordance.
    assert '`model-registry.json could not be loaded: ${state.registryError}`' in html
    assert '`models.dev catalog could not be loaded: ${state.modelsDevError}`' in html
    assert '["Retry"]' in html


def test_registry_load_failure_keeps_rows_and_sets_error():
    block = _slice(_html(), "async function loadRegistry() {", "async function loadModelsDev() {")
    script = "\n".join([
        "const api = { get: async () => { throw new Error('registry down'); } };",
        "const state = { registry: [{ id: 'kept' }], registryError: null };",
        block,
        "(async () => {",
        "  await loadRegistry();",
        "  console.log(JSON.stringify(state));",
        "})();",
    ])
    result = json.loads(_run_node(script))
    assert result["registryError"] == "registry down"
    # The previous rows survive: an unreachable API is not "nothing imported".
    assert result["registry"] == [{"id": "kept"}]


def test_models_dev_load_failure_sets_error():
    block = _slice(_html(), "async function loadModelsDev() {", "async function loadProviders() {")
    script = "\n".join([
        "const api = { get: async () => { throw new Error('catalog down'); } };",
        "const state = { modelsDev: { providers: {} }, modelsDevError: null };",
        block,
        "(async () => {",
        "  await loadModelsDev();",
        "  console.log(JSON.stringify(state));",
        "})();",
    ])
    result = json.loads(_run_node(script))
    assert result["modelsDev"] is None
    assert result["modelsDevError"] == "catalog down"


# ---------------------------------------------------------------------------
# U20 — async click handlers report failures
# ---------------------------------------------------------------------------


def test_pricing_reset_handler_reports_failures_and_no_change():
    block = _slice(_html(), 'const resetBtn = el("button", { class: "btn-icon"',
                   "actionTd.appendChild(resetBtn);")
    assert "try {" in block and "catch (err) {" in block
    assert 'toast(`Reset failed: ${err.message || err}`, "error");' in block
    assert 'toast((r && r.error) || "Reset failed", "error");' in block
    # success:false / removed:false must not be reported as a successful reset.
    assert "r.removed !== false" in block
    assert "No pricing overlay entry to reset for" in block


def test_models_dev_refresh_button_is_guarded():
    html = _html()
    block = _slice(html, "const refreshModelsDevCatalog = async (ev) => {",
                   '"aria-label": "Refresh models.dev catalog"')
    assert "try {" in block
    assert "catch (err) {" in block
    assert "toast(`models.dev refresh failed: ${err.message || err}`, \"error\");" in block
    assert "finally {" in block
    assert "btn.disabled = false;" in block
    # The button is wired to the guarded handler (icon-only label preserved).
    line = next(l for l in html.splitlines()
                if '"aria-label": "Refresh models.dev catalog"' in l)
    assert "onclick: refreshModelsDevCatalog" in line
    assert '["↻"]' in line


# ---------------------------------------------------------------------------
# S4 — backups_to_prune is type/range-checked before it is merged
# ---------------------------------------------------------------------------


def _preview(monkeypatch, providers_payload):
    admin_server = _load_admin_server()
    instance = admin_server.SyncExecutor(REPO_ROOT)
    payload = {"providers": providers_payload, "fingerprint": "sha256:x"}
    monkeypatch.setattr(
        instance,
        "_run",
        lambda args: {"success": True, "output": json.dumps(payload), "returncode": 0},
    )
    return admin_server, instance.cleanup_preview()


@pytest.mark.parametrize(
    ("entry", "detail"),
    [
        ({"backups_to_prune": ".claude/agents/x.md.sync-backup-1"},
         "backups_to_prune must be a list"),
        ({"backups_to_prune": [{"path": "x"}]},
         "backups_to_prune entries must be non-empty path strings"),
        ({"backups_to_prune": [3]},
         "backups_to_prune entries must be non-empty path strings"),
        ({"backups_to_prune": [""]},
         "backups_to_prune entries must be non-empty path strings"),
    ],
    ids=["scalar", "dict-entry", "int-entry", "empty-entry"],
)
def test_cleanup_preview_rejects_malformed_backups(monkeypatch, entry, detail):
    _admin_server, result = _preview(
        monkeypatch, [{"provider": "Claude", "stale": [], "foreign": [], **entry}])
    assert result["success"] is False
    assert result["error"] == "sync_preview_failed"
    assert result["detail"] == detail
    assert "backups_to_prune" not in result


def test_cleanup_preview_rejects_oversized_backup_list(monkeypatch):
    admin_server = _load_admin_server()
    too_many = [
        f".claude/agents/x{i}.md.sync-backup-1"
        for i in range(admin_server.MAX_PREVIEW_BACKUP_ENTRIES + 1)
    ]
    _admin_server, result = _preview(
        monkeypatch,
        [{"provider": "Claude", "stale": [], "foreign": [], "backups_to_prune": too_many}],
    )
    assert result["success"] is False
    assert result["error"] == "sync_preview_failed"
    assert "exceeds" in result["detail"]


def test_cleanup_preview_accepts_a_valid_backup_list(monkeypatch):
    _admin_server, result = _preview(
        monkeypatch,
        [{
            "provider": "Claude",
            "stale": [],
            "foreign": [],
            "backups_to_prune": [".claude/agents/x.md.sync-backup-1"],
        }],
    )
    assert result["success"] is True
    assert result["backups_to_prune"] == [".claude/agents/x.md.sync-backup-1"]


# ---------------------------------------------------------------------------
# S19 / S20 — already fixed on main, regression pins
# ---------------------------------------------------------------------------


def test_models_dev_import_write_is_atomic():
    source = ADMIN_SERVER_PATH.read_text(encoding="utf-8")
    block = _slice(source, "# Atomic write with backup.", "def _handle_post_models_update")
    assert "_tmp_sibling(pricing_path)" in block
    assert "os.replace(tmp_path, pricing_path)" in block
    # The comment is no longer a lie: no direct write_text() on the target.
    assert "pricing_path.write_text(" not in block


def test_pricing_reset_reports_whether_something_was_removed():
    source = ADMIN_SERVER_PATH.read_text(encoding="utf-8")
    block = _slice(source, "def _handle_post_pricing_reset(self) -> None:",
                   "except PayloadTooLargeError as exc:")
    assert "removed = False" in block
    assert "removed = True" in block
    assert '{"success": True, "removed": removed}' in block


# ---------------------------------------------------------------------------
# s6 — _apply_pricing_overlay returns a new dict on every path
# ---------------------------------------------------------------------------


def _overlay_handler(monkeypatch, tmp_path, pricing_text=None):
    admin_server = _load_admin_server()
    config = tmp_path / "config"
    config.mkdir()
    if pricing_text is not None:
        (config / "pricing-overlay.yaml").write_text(pricing_text, encoding="utf-8")
    monkeypatch.setattr(admin_server.AdminRequestHandler, "root", tmp_path, raising=False)
    handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
    return handler


@pytest.mark.parametrize(
    "pricing_text",
    [None, "prices: 3\n"],
    ids=["no-overlay-file", "prices-not-a-dict"],
)
def test_apply_pricing_overlay_returns_a_copy_on_early_exit(monkeypatch, tmp_path, pricing_text):
    handler = _overlay_handler(monkeypatch, tmp_path, pricing_text)
    providers = {"anthropic": {"name": "Anthropic", "models": {"m": {"id": "m"}}}}
    out = handler._models_service()._apply_pricing_overlay(providers)
    assert out == providers
    assert out is not providers, "documented contract: always return a new dict"


def test_apply_pricing_overlay_does_not_mutate_the_caller_dict(monkeypatch, tmp_path):
    handler = _overlay_handler(
        monkeypatch, tmp_path,
        "prices:\n  anthropic:\n    m:\n      input: 1.0\n      output: 2.0\n",
    )
    providers = {"anthropic": {"name": "Anthropic",
                               "models": {"m": {"id": "m", "cost": {"input": 9.0, "output": 9.0}}}}}
    before = copy.deepcopy(providers)
    out = handler._models_service()._apply_pricing_overlay(providers)
    assert providers == before, "caller's dict must stay untouched"
    assert out["anthropic"]["models"]["m"]["cost"] == {"input": 1.0, "output": 2.0}
    assert out["anthropic"]["models"]["m"]["_costSource"] == "overlay"


# ---------------------------------------------------------------------------
# s7 — _provider_model_tiers precedence is explicit, behaviour unchanged
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("yaml_text", "expected"),
    [
        ("providers:\n  Claude:\n    model-tiers:\n      fast: haiku\n",
         {"fast": "haiku"}),
        ("providers:\n  Claude: {}\n", {}),
        ("providers:\n  Other:\n    model-tiers:\n      fast: x\n", {}),
        ("providers: not-a-mapping\n", {}),
        ("other: 1\n", {}),
    ],
    ids=["tiers", "empty-provider", "missing-provider", "providers-not-dict", "no-providers"],
)
def test_provider_model_tiers_reads_the_documented_shape(monkeypatch, tmp_path, yaml_text, expected):
    admin_server = _load_admin_server()
    path = tmp_path / "ai-providers.yaml"
    path.write_text(yaml_text, encoding="utf-8")
    handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
    service = handler._models_service()
    service._ai_providers_path = lambda: path
    assert service._provider_model_tiers("Claude") == expected


def test_provider_model_tiers_precedence_is_parenthesized():
    source = ADMIN_SERVER_PATH.read_text(encoding="utf-8")
    assert 'conf = (providers.get(provider_name) or {}) if isinstance(providers, dict) else {}' in source
    assert 'tiers = (conf.get("model-tiers") or {}) if isinstance(conf, dict) else {}' in source


# ---------------------------------------------------------------------------
# The embedded admin-ui script still parses
# ---------------------------------------------------------------------------


def test_admin_ui_embedded_scripts_parse(tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available for JS syntax check")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", _html(), re.S)
    assert scripts
    for i, source in enumerate(scripts):
        script_file = tmp_path / f"admin_ui_script_{i}.js"
        script_file.write_text(source, encoding="utf-8")
        proc = subprocess.run([node, "--check", str(script_file)],
                              capture_output=True, text=True, timeout=30)
        assert proc.returncode == 0, f"script {i} failed node --check:\n{proc.stderr}"
