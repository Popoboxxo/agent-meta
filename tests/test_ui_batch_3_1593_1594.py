"""Issue #1593/#1594 audit — UI batch 3.

Remaining non-security UI findings of ``docs/ui/admin-ui.html`` (audit base
``main@f3645973``, line numbers therefore refer to that revision):

* U3  release-checklist: deleting *all* items did not persist
* U4  release-checklist modal: validation errors rendered behind the modal
* U7  model bars: inherit bar stayed stale after an Override-All action
* U23 provider tiers: save handler had no ``catch`` (silent failure)
* U24 tier presets: resolved view hid every preset when no provider declares
      ``model-tiers``
* U36 rules overrides: "Add" re-rendered the view without a ``catch``
* U37 conventions presets: dropdown showed a default that was never persisted
* U38 project load: several views masked a failed load as ``{}`` (and could
      write that back over project.yaml)
* U41 agent template editor: textarea without a label, status without a
      live region
* U44 general page: dropdown showed the first option while ``""`` was saved

U3 and U4 are not reproducible on current ``main`` (the release-checklist
section already omits an emptied ``items`` list, the modal already renders its
own error element) — their tests are regression pins. Every other test is the
fix evidence for this batch.

The HTML findings are pinned structurally *and* behaviourally where the
shipped function can be executed against a small stub (``node``), following
``tests/test_ui_server_batch_2_1593_1594.py``. No browser is available in the
session, so no visual check was performed.
"""
from __future__ import annotations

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
    assert j > i, f"end marker {end!r} does not follow {start!r}"
    return text[i:j]


def _run_node(script: str) -> str:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available for JS behaviour check")
    proc = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


# ---------------------------------------------------------------------------
# Shared JS stubs: the shipped ``el()`` helper plus a fake DOM node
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
    replaceChildren(...c) { this.children = c; },
  };
}
const document = {
  createElement: (t) => _node(t),
  createTextNode: (t) => ({ text: t }),
};
"""


def _load_admin_server():
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("admin_server_ui_batch3", ADMIN_SERVER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_ui_batch3"] = module
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# U3 — an emptied items list is persisted (not reproducible: regression pin)
# ---------------------------------------------------------------------------

_RELEASE_BLOCK = _slice(
    _html(),
    "async function viewProjectReleaseChecklist(",
    "/* ------------------------------- Prompt Modes",
)


def test_release_checklist_save_omits_emptied_items_list():
    """Deleting every item must drop the ``items`` key, not keep the old list."""
    assert 'const out = { mode };' in _RELEASE_BLOCK
    assert 'if (items.length > 0) out.items = items;' in _RELEASE_BLOCK
    # An unconditional assignment would re-send an emptied (or stale) list.
    assert not re.search(r"^\s*out\.items = items;", _RELEASE_BLOCK, re.M)
    # Delete is applied to the array the save handler reads (same closure).
    assert 'items.splice(index, 1); renderItems();' in _RELEASE_BLOCK


def test_release_checklist_emptied_items_are_persisted_server_side(tmp_path):
    """The section write replaces (not merges) the block, so ``{mode}`` clears items."""
    admin_server = _load_admin_server()
    (tmp_path / ".meta-config").mkdir(exist_ok=True)
    schema_dst = tmp_path / "config" / "project-config.schema.json"
    if not schema_dst.exists():
        schema_dst.parent.mkdir(parents=True, exist_ok=True)
        schema_dst.write_bytes(
            (Path(__file__).resolve().parent.parent
             / "config" / "project-config.schema.json").read_bytes()
        )
    admin_server.AdminRequestHandler.root = tmp_path
    admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
        tmp_path, mode="project_admin")
    handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
    handler._send_json = lambda result: None

    handler._read_body = lambda: {
        "section": "release-checklist",
        "data": {"mode": "strict",
                 "items": [{"id": "custom-1", "task": "t", "verification": "v"}]},
    }
    handler._write_project_section()
    assert handler.config_manager.read("project")["release-checklist"]["items"]

    # What the UI sends after the last item was deleted.
    handler._read_body = lambda: {"section": "release-checklist", "data": {"mode": "strict"}}
    handler._write_project_section()
    stored = handler.config_manager.read("project")["release-checklist"]
    assert stored == {"mode": "strict"}
    assert "items" not in stored


# ---------------------------------------------------------------------------
# U4 — modal validation feedback lives inside the modal (not reproducible)
# ---------------------------------------------------------------------------

_OPEN_ITEM_MODAL = _slice(_html(), "  const openItemModal = (index) => {", "  itemsPanel.appendChild")


def test_release_checklist_modal_error_is_inside_the_modal_body():
    block = _OPEN_ITEM_MODAL
    assert 'const modalError = el("p", { class: "field-error", role: "alert" }, []);' in block
    # The error node is part of the modal body (after the fields, before the
    # footer), so it renders in front of the overlay instead of on the page.
    body_start = block.index('const body = el("div", {}, [')
    body_end = block.index("    ]);", body_start)
    assert block.index("modalError", body_start) < body_end
    # Validation failures route through showModalError(), and the offending
    # control receives focus.
    assert "const showModalError = (msg, focusEl) => {" in block
    assert block.count("showModalError(") == 2  # missing fields + script check
    assert "if (focusEl) focusEl.focus();" in block


# ---------------------------------------------------------------------------
# U7 — Override-All actions refresh the inherit bar
# ---------------------------------------------------------------------------

_OA_HANDLERS = _slice(
    _html(),
    '  oaBtn.addEventListener("click", async () => {',
    '  oaBar.appendChild(el("strong"',
)


def test_override_all_apply_refreshes_inherit_bar():
    # The unlocked success path (not the locked quick-fix path, which already
    # refreshed) must refresh the inherit bar after a successful override.
    anchor = "if (oaProv.value === prov) oaModel.value = model;"
    start = _OA_HANDLERS.index(anchor)
    end = _OA_HANDLERS.index("} catch { oaStatus", start)
    assert "refreshBoth();" in _OA_HANDLERS[start:end]


def test_override_all_reset_refreshes_inherit_bar():
    clear_idx = _OA_HANDLERS.index("await clearOverrideAll(prov);")
    refresh_idx = _OA_HANDLERS.index("refreshBoth();", clear_idx)
    assert refresh_idx > clear_idx


def test_override_all_handlers_both_refresh():
    # One refresh per handler (apply + reset); the locked path has its own.
    assert _OA_HANDLERS.count("refreshBoth();") >= 2


# ---------------------------------------------------------------------------
# U23 — provider tiers save: catch + visible error, no unhandled rejection
# ---------------------------------------------------------------------------

_PROVIDER_TIERS_VIEW = _slice(
    _html(),
    "async function viewProviderTiers() {",
    "async function viewTierPresets() {",
)


def test_provider_tiers_view_has_a_status_live_region():
    assert 'const saveStatus = el("p", { class: "muted", role: "status", "aria-live": "polite" }, []);' in _PROVIDER_TIERS_VIEW


@pytest.mark.parametrize("outcome", ["failure", "success"])
def test_provider_tiers_save_handler_reports_result(outcome):
    handler = _slice(
        _PROVIDER_TIERS_VIEW,
        "  saveBtn.onclick = async () => {",
        "  loadData();\n  return wrap;",
    )
    post = ("async () => { throw new Error('boom'); }" if outcome == "failure"
            else "async () => ({ ok: true })")
    script = "\n".join([
        "const toasts = [];",
        "const toast = (m, kind) => toasts.push([kind, m]);",
        f"const api = {{ post: {post} }};",
        "const saveBtn = { disabled: false, textContent: '' };",
        "const saveStatus = { textContent: '', style: {} };",
        "const providersWrap = { querySelectorAll: () => [] };",
        "let aiProvidersData = { providers: { p1: { 'model-tiers': {} } } };",
        "let loadDataCalls = 0;",
        "const loadData = async () => { loadDataCalls += 1; };",
        "const handler = " + handler.split("=", 1)[1].strip().rstrip(";"),
        "(async () => {",
        "  await handler();",
        "  console.log(JSON.stringify({",
        "    status: saveStatus.textContent,",
        "    color: saveStatus.style.color || '',",
        "    disabled: saveBtn.disabled,",
        "    label: saveBtn.textContent,",
        "    loads: loadDataCalls,",
        "    toasts,",
        "  }));",
        "})();",
    ])
    result = json.loads(_run_node(script))
    assert result["disabled"] is False
    assert result["label"] == "Save Configs"
    if outcome == "failure":
        assert "Save failed: boom" in result["status"]
        assert result["color"] == "var(--accent-red)"
        assert result["loads"] == 0
        assert ["error", "Save failed: boom"] in result["toasts"]
    else:
        assert result["status"] == "Saved."
        assert result["loads"] == 1


# ---------------------------------------------------------------------------
# U24 — resolved tier-preset view never hides every preset
# ---------------------------------------------------------------------------

_RENDER_RESOLVED = _slice(
    _html(),
    "  const renderResolved = () => {",
    "  const renderEdit = async () => {",
)


@pytest.mark.parametrize(
    ("providers", "expected_rows"),
    [
        # No provider declares model-tiers -> presets must still render.
        ('{ providers: { p1: {}, p2: {} } }', 2),
        # Empty catalog -> one synthetic "all providers" row.
        ('{}', 1),
        # Normal case is unchanged.
        ('{ providers: { p1: { "model-tiers": { nano: "m1" } } } }', 1),
    ],
    ids=["no-model-tiers", "empty-catalog", "with-model-tiers"],
)
def test_resolved_view_keeps_presets_visible(providers, expected_rows):
    script = "\n".join([
        _JS_FAKE_DOM,
        _JS_EL,
        f"const aiProvidersData = {providers};",
        'const tierPresetsData = { Normal: { tiers: { nano: "n-1" } } };',
        'const TIERS = ["nano", "fast", "balanced", "powerful", "max", "ultra"];',
        "const presetsWrap = _node('div');",
        _RENDER_RESOLVED,
        "renderResolved();",
        "const table = presetsWrap.children[0];",
        "const tbody = table.children[1];",
        "const dataRows = tbody.children.filter(tr => tr.children.length > 1);",
        "console.log(JSON.stringify({ rows: dataRows.length,",
        "  first: dataRows.length ? dataRows[0].children[1].children[0].children[0].text : null }));",
    ])
    result = json.loads(_run_node(script))
    assert result["rows"] == expected_rows
    # The preset itself is visible again (provider cell is the second column).
    assert result["first"] in {"p1", "(all providers)"}


def test_resolved_view_falls_back_only_when_model_tiers_are_missing():
    block = _RENDER_RESOLVED
    assert 'let providerNames = allProviderNames.filter(' in block
    assert 'providerNames = allProviderNames.length > 0 ? allProviderNames : ["(all providers)"];' in block


# ---------------------------------------------------------------------------
# U36 — "Add custom rule override" cannot leak an unhandled rejection
# ---------------------------------------------------------------------------

_RULES_ADD = _slice(
    _html(),
    '  const addBtn = el("button", { class: "btn" }, ["Add"]);',
    "  wrap.appendChild(el(\"div\", { class: \"btn-row\" }, [\n    el(\"button\", { class: \"btn btn-primary\", onclick: async () => {\n      try {\n        // Remove empty override objects",
)


def test_rules_override_add_catches_reload_failure():
    block = _RULES_ADD
    assert "viewProjectRulesOverrides().then(" in block
    assert ".catch(err => {" in block
    assert "toast(`Failed to reload rules overrides: ${err.message}`, \"error\")" in block
    assert "wrap.appendChild(renderError(err));" in block


# ---------------------------------------------------------------------------
# U37 — conventions preset editor: shown value == persisted value
# ---------------------------------------------------------------------------


def test_conventions_changelog_dropdowns_show_a_resolver_default_option():
    html = _html()
    fmt = _slice(
        html,
        'relSec.appendChild(dropdownField("changelog.format"',
        'relSec.appendChild(listField("changelog.sections"',
    )
    assert '["", ...CHANGELOG_FORMATS]' in fmt
    assert 'changelog.format || ""' in fmt
    assert "delete changelog.format;" in fmt
    assert "(resolver default — ${CHANGELOG_FORMATS[0]})" in fmt

    cutoff = _slice(
        html,
        'relSec.appendChild(dropdownField("changelog.cutoff_method"',
        "    panel.appendChild(relSec);",
    )
    assert '["", ...CHANGELOG_CUTOFF_METHODS]' in cutoff
    assert "delete changelog.cutoff_method;" in cutoff
    assert "(resolver default — ${CHANGELOG_CUTOFF_METHODS[0]})" in cutoff


# ---------------------------------------------------------------------------
# U38 — one error path for a failed project load
# ---------------------------------------------------------------------------


def test_roles_view_does_not_mask_a_failed_project_load():
    html = _html()
    block = _slice(html, 'el("button", { class: "btn btn-primary", onclick: async () => {',
                   '    }}, ["Save active roles"]),')
    assert 'api.get("/api/config/project").catch(() => ({}))' not in block
    assert "const project = await loadProject();" in block


def test_skills_registry_aborts_on_failed_project_load():
    html = _html()
    block = _slice(html, "async function viewSkillsRegistry() {", "  // Defensive defaults")
    # Same error path as the skills-registry load above, and no masking.
    assert block.count("wrap.appendChild(renderError(err)); return wrap;") == 2
    assert 'api.get("/api/config/project").catch(() => ({}))' not in block
    assert "projData = await loadProject();" in block
    assert "projData = {};" not in block


def test_no_project_load_is_masked_as_empty_object():
    html = _html()
    # The only remaining ``.catch(() => ({}))`` calls belong to other configs.
    masked = re.findall(r'api\.get\("/api/config/project"\)\.catch\(\(\) => \(\{\}\)\)', html)
    assert masked == []


# ---------------------------------------------------------------------------
# U41 — template editor: labelled textarea + live status region
# ---------------------------------------------------------------------------


def test_agent_template_editor_has_label_and_live_status():
    block = _slice(_html(), "async function viewAgentTemplates() {", "/* =========================================================================\n * Views — Sync controls")
    assert 'const textareaId = "agent-template-editor";' in block
    assert 'const textarea = el("textarea", { id: textareaId, placeholder: "Select a template…" });' in block
    assert 'el("label", { class: "field-label", for: textareaId }, ["Template content"])' in block
    assert 'role: "status", "aria-live": "polite"' in block


# ---------------------------------------------------------------------------
# U44 — dropdown shows exactly what the save writes
# ---------------------------------------------------------------------------

_GENERAL_VIEW = _slice(_html(), "async function viewProjectGeneral() {", "/* ------------------------- Providers & Platforms")


def test_general_page_dropdowns_offer_an_explicit_not_set_option():
    block = _GENERAL_VIEW
    assert 'const NOT_SET = {"": "(not set — platform default)"};' in block
    for call in (
        'dropdownField("DoD preset", dropdownOptions(dodOptions, top["dod-preset"]), top["dod-preset"]',
        'dropdownField("Rules preset", dropdownOptions(rulesOptions, top["rules-preset"]), top["rules-preset"]',
        'dropdownField("Speech mode", dropdownOptions(SPEECH_MODES, top["speech-mode"]), top["speech-mode"]',
    ):
        assert call in block, call


def test_general_page_does_not_persist_the_not_set_placeholder():
    block = _GENERAL_VIEW
    assert '.filter(([, value]) => value !== "")' in block


@pytest.mark.parametrize("value", ["", "standard", "legacy-preset"])
def test_dropdown_field_selects_the_stored_value(value):
    """A dropdown must show the value the save would write."""
    block = _slice(_html(), "function dropdownField(", "function checkboxField(")
    helpers = _slice(_html(), "  const withCurrent = (options, current) =>", "  const NOT_SET")
    script = "\n".join([
        _JS_FAKE_DOM,
        _JS_EL,
        block,
        helpers,
        "const opts = ['full', 'standard'];",
        f"const value = {json.dumps(value)};",
        "const field = dropdownField('DoD preset', dropdownOptions(opts, value), value, () => {}, {'': '(not set)'});",
        "const sel = field.children[1];",
        "const selected = sel.children.filter(o => o.selected);",
        "console.log(JSON.stringify({ count: selected.length,",
        "  value: selected.length ? selected[0].attrs.value : null,",
        "  text: selected.length ? selected[0].children[0].text : null }));",
    ])
    result = json.loads(_run_node(script))
    assert result["count"] == 1
    assert result["value"] == value
    if value == "":
        assert result["text"] == "(not set)"


@pytest.mark.parametrize(
    ("options", "current", "expected"),
    [
        (["a", "b"], "", ["", "a", "b"]),           # unset -> explicit "(not set)"
        (["a", "b"], "a", ["a", "b"]),              # known value unchanged
        (["a", "b"], "legacy", ["legacy", "a", "b"]),  # unknown value stays visible
    ],
    ids=["unset", "known", "unknown"],
)
def test_dropdown_options_keep_shown_and_saved_values_in_sync(options, current, expected):
    helpers = _slice(_html(), "  const withCurrent = (options, current) =>", "  const NOT_SET")
    script = "\n".join([
        helpers,
        f"console.log(JSON.stringify(dropdownOptions({json.dumps(options)}, {json.dumps(current)})));",
    ])
    assert json.loads(_run_node(script)) == expected


def test_with_current_keeps_an_unknown_stored_value_visible():
    block = _slice(_html(), "  const withCurrent = (options, current) =>", "  const NOT_SET")
    script = "\n".join([
        block,
        "console.log(JSON.stringify([",
        "  withCurrent(['a', 'b'], 'legacy'),",
        "  withCurrent(['a', 'b'], 'a'),",
        "  withCurrent(['a', 'b'], ''),",
        "  withCurrent([''], 'zzz'),",
        "]));",
    ])
    assert json.loads(_run_node(script)) == [
        ["legacy", "a", "b"], ["a", "b"], ["a", "b"], ["zzz", ""]]


# ---------------------------------------------------------------------------
# Syntax gate for every inline script block (node --check)
# ---------------------------------------------------------------------------


def test_admin_ui_inline_scripts_parse():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available for JS syntax check")
    blocks = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", _html(), re.S)
    assert blocks, "no inline scripts found"
    for index, block in enumerate(blocks):
        proc = subprocess.run([node, "--check", "-"], input=block,
                              capture_output=True, text=True, timeout=30)
        assert proc.returncode == 0, f"script block {index}: {proc.stderr}"
