"""Issue #1593/#1594 audit — UI batch 4.

Remaining non-security UI findings of ``docs/ui/admin-ui.html`` (audit base
``main@f3645973``; the line numbers in the task therefore refer to that
revision):

* U45 provider options: a plain Save wrote ``provider-options`` entries for
      every provider, even when no option was set
* U46 provider options: the collapsible section had no keyboard support and
      no ``aria-expanded``
* U47 repo containment: visually disabled tmp-sink fields stayed
      keyboard-editable — already fixed before this batch (``inert``), kept as
      a regression pin
* u1  routing: clearing the priority left an empty role override behind
* u2  repeated "×" buttons had no contextual accessible name
* u3  backups: unguarded string access and a blocking ``alert()``
* u4  script tabs: no tab semantics, active state derived from ``textContent``
* u6  dashboard: missing health data rendered as "—"/"null" placeholders
* u7  provider view: the project tier-override summary had no loading/error
      state
* u8  skills registry: "Reset to Default" re-created an empty override, so the
      key was never removed

Tests are structural *and* behavioural where the shipped code can be executed
against small stubs with ``node`` (same pattern as
``tests/test_ui_batch_3_1593_1594.py``). No browser is available in this
session, so no visual check was performed.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
ADMIN_UI = REPO_ROOT / "docs" / "ui" / "admin-ui.html"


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


_JS_EL = _slice(_html(), "function el(tag, attrs = {}, children = [])", "function clone(obj)")

_JS_FAKE_DOM = """
function _node(tag) {
  return {
    tag, attrs: {}, children: [], style: {}, dataset: {},
    className: "", id: "", textContent: "", innerHTML: "",
    appendChild(c) { this.children.push(c); return c; },
    prepend(c) { this.children.unshift(c); return c; },
    setAttribute(k, v) { this.attrs[k] = v; },
    getAttribute(k) { return this.attrs[k]; },
    addEventListener() {},
    replaceChildren(...c) { this.children = c; },
    remove() {},
  };
}
const document = {
  createElement: (t) => _node(t),
  createTextNode: (t) => ({ text: t }),
};
"""


# ---------------------------------------------------------------------------
# U45 — only non-empty provider-options entries are persisted
# ---------------------------------------------------------------------------

_PROVIDER_OPTIONS_HELPER = _slice(
    _html(),
    "  // Every provider gets an in-memory editor object",
    "  if (providerNames.size === 0) {",
)


def test_provider_options_save_uses_the_pruned_projection():
    block = _slice(_html(), "async function viewProjectProviders() {", "/* ----------------------------------- Roles")
    assert "provider-options\", persistableProviderOptions()]" in block
    # The raw editor object (one empty `{}` per provider) must not be saved.
    assert '["provider-options", providerOptions]' not in block
    assert "persistableProviderOptions" in _PROVIDER_OPTIONS_HELPER


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ("{Claude: {}, Continue: {}}", {}),
        ("{Claude: {}, Continue: {'agent-discovery': true}}",
         {"Continue": {"agent-discovery": True}}),
        ("{Claude: {'surface-version': 'v2'}}",
         {"Claude": {"surface-version": "v2"}}),
    ],
    ids=["all-empty", "one-filled", "filled"],
)
def test_provider_options_projection_drops_empty_entries(options, expected):
    script = "\n".join([
        f"const providerOptions = {options};",
        _PROVIDER_OPTIONS_HELPER,
        "console.log(JSON.stringify(persistableProviderOptions()));",
    ])
    assert json.loads(_run_node(script)) == expected


# ---------------------------------------------------------------------------
# U46 — collapsible provider section is a real disclosure button
# ---------------------------------------------------------------------------

_PROVIDER_SECTION = _slice(
    _html(),
    "    // The disclosure control is a real button (audit U46)",
    "    // Dedicated surface-version <select>",
)


def test_provider_section_header_has_button_semantics_and_aria_state():
    block = _PROVIDER_SECTION
    assert 'role: "button",' in block
    assert 'tabindex: "0",' in block
    assert '"aria-expanded": "true",' in block
    assert '"aria-controls": bodyId,' in block
    # The toggled body is referenced and labelled by the header.
    assert 'const body = el("div", { id: bodyId, role: "group", "aria-labelledby": headerId,' in block

    toggle = _slice(
        _html(),
        "    // Toggle collapse (mouse + keyboard on the disclosure button)",
        "    section.appendChild(header);",
    )
    # Keyboard support: Enter and Space toggle, not only click.
    assert 'header.addEventListener("keydown", (ev) => {' in toggle
    assert 'ev.key === "Enter"' in toggle
    assert 'ev.key === " "' in toggle
    # The state is kept in sync on every toggle.
    assert 'header.setAttribute("aria-expanded", String(expanded));' in toggle


# ---------------------------------------------------------------------------
# U47 — disabled tmp-sink fields are inert (already fixed: regression pin)
# ---------------------------------------------------------------------------

_CONTAINMENT = _slice(
    _html(),
    "async function viewProjectRepoContainment() {",
    "/* -------------------------------- Artifacts",
)


def test_disabled_tmp_sink_fields_are_removed_from_the_tab_order():
    assert "sinkFields.inert = !sink.enabled;" in _CONTAINMENT
    # pointer-events alone only blocks the mouse.
    assert 'sinkFields.style.pointerEvents = sink.enabled ? "" : "none";' in _CONTAINMENT


# ---------------------------------------------------------------------------
# u1 — clearing the priority removes the empty role override
# ---------------------------------------------------------------------------

_PRUNE_ROLE_OVERRIDE = _slice(
    _html(),
    "  // Clearing the last role-level setting must remove the role override itself",
    "  const source = model.source || {};",
)


@pytest.mark.parametrize(
    ("overrides", "name", "expected"),
    [
        # Only setting cleared -> the role entry disappears.
        ({"roles": {"developer": {"priority": 3}}}, "developer", {}),
        # Other settings survive.
        ({"roles": {"developer": {"priority": 3, "size_class": "L"}}}, "developer",
         {"roles": {"developer": {"size_class": "L"}}}),
        # An already-empty roles map is dropped entirely.
        ({"roles": {}}, "developer", {}),
        # Unrelated roles are untouched.
        ({"roles": {"developer": {"priority": 3}, "tester": {"priority": 1}}}, "developer",
         {"roles": {"tester": {"priority": 1}}}),
    ],
    ids=["last-key", "other-keys", "empty-roles", "other-roles"],
)
def test_prune_role_override_removes_only_empty_entries(overrides, name, expected):
    script = "\n".join([
        f"const overrides = {json.dumps(overrides)};",
        _PRUNE_ROLE_OVERRIDE,
        f"delete (overrides.roles[{json.dumps(name)}] || {{}}).priority;",
        f"pruneRoleOverride({json.dumps(name)});",
        "console.log(JSON.stringify(overrides));",
    ])
    assert json.loads(_run_node(script)) == expected


def test_priority_handler_prunes_after_clearing():
    out = _run_view("""
    await fire(byLabel(view, "Remove ship"), "click");
    const prio = byId(view, "routing-developer-priority");
    prio.value = ""; await fire(prio, "change");
    out.draft = await draft();
    """)
    assert "roles" not in out["draft"]


# ---------------------------------------------------------------------------
# Intent routing 1a, Task 7 — routing view round trip and sync hint
# ---------------------------------------------------------------------------

_JS_ROUTING_DOM = """
class N {
  constructor(tag) {
    Object.assign(this, { tag, attrs: {}, children: [], listeners: {}, style: {},
      className: "", disabled: false, checked: false, indeterminate: false, _value: null,
      validity: { badInput: false }, parent: null });
  }
  get id() { return this.attrs.id || ""; }
  get value() {
    if (this._value !== null) return this._value;
    if (this.tag === "select") {
      const o = this.children.find(c => "selected" in c.attrs) || this.children[0];
      return o ? o.attrs.value : "";
    }
    return this.attrs.value || "";
  }
  set value(v) { this._value = String(v); }
  get textContent() { return this.text !== undefined ? this.text : this.children.map(c => c.textContent).join(""); }
  set textContent(t) { this.children = [{ text: String(t), textContent: String(t), children: [], attrs: {} }]; }
  appendChild(c) { c.parent = this; this.children.push(c); return c; }
  replaceChildren(...c) {
    this.children.forEach(x => { x.parent = null; });
    this.children = [];
    c.forEach(x => this.appendChild(typeof x === "string" ? document.createTextNode(x) : x));
  }
  hasAttribute(k) { return k in this.attrs; }
  querySelector(tag) { return all(this, n => n !== this && n.tag === tag)[0] || null; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k]; }
  removeAttribute(k) { delete this.attrs[k]; }
  addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); }
  // Like a browser: detached, disabled or inert nodes cannot take focus.
  focus() {
    let n = this;
    for (; n && n !== document.root; n = n.parent) {
      if (n.disabled || "inert" in n.attrs) return;
    }
    if (n && !this.disabled) document.activeElement = this;
  }
}
const document = {
  root: null,
  activeElement: null,
  createElement: (t) => new N(t),
  createTextNode: (t) => ({ text: t, textContent: t, children: [], attrs: {} }),
  getElementById: (id) => (document.root && byId(document.root, id)) || null,
};
const all = (node, pred, out = []) => {
  if (pred(node)) out.push(node);
  (node.children || []).forEach(c => all(c, pred, out));
  return out;
};
const byId = (root, id) => all(root, n => n.attrs && n.attrs.id === id)[0];
const byLabel = (root, label) => all(root, n => n.attrs && n.attrs["aria-label"] === label)[0];
const button = (root, text) => all(root, n => n.tag === "button" && n.textContent === text)[0];
const fire = async (node, type, ev = {}) => {
  for (const fn of node.listeners[type] || []) await fn({ preventDefault() {}, ...ev });
};
const tick = () => new Promise(r => setImmediate(r));
let timer = null;
const setTimeout = (fn) => { timer = fn; return 1; };
const clearTimeout = () => { timer = null; };
const flush = async () => { const fn = timer; timer = null; if (fn) await fn(); await tick(); };
"""


def _routing_js() -> str:
    html = _html()
    return "\n".join([
        _JS_EL,
        _slice(html, "function clone(obj)", "/* ====="),
        _slice(html, "function a11yField(", "/** Shared JSON editor"),
        _slice(html, "function tagEditorField(", "/* ----------------------------------- General"),
        _slice(html, "const SYNC_STATE_REASONS", "/* --------------------------- Release Checklist"),
    ])


_ROUTING_STUBS = """
const calls = { post: [], saved: [], dirty: [] };
let postHook = null;
let saveGate = null;
const role = (extra) => Object.assign({ addressability: "keyword", intents: [],
  triggers: ["build"], size_class: "M", priority: 5, direct_dispatch: false,
  examples: [], direct_dispatch_available: false }, extra);
const MODEL = {
  format: "auto", "detail-file": true,
  overrides: { "table-in-orchestrator": "always",
    roles: { developer: { triggers: ["ship"], priority: 3 } } },
  source: { "roles.developer.triggers": "override", "roles.developer.priority": "override" },
  roles: { developer: role({ triggers: ["ship"], priority: 3 }),
           git: role({ direct_dispatch_available: true }), orchestrator: role({}) },
  violations: [], notes: [],
  warnings: ["routing.deprecated-key: override: routing-overrides.table-in-orchestrator: <b>gone</b>",
             "config.deprecated-key: project: admin-ui.auto-sync-on-save: has no effect"],
};
let preview = { block: "B", bytes: 1, tokens_est: 1, token_basis: "x", format: "auto",
  lint: [], violations: [], warnings: MODEL.warnings };
let syncState = { in_sync: true };
let saveError = null;
const api = {
  get: async (p) => p === "/api/routing/model" ? clone(MODEL)
    : p === "/api/sync/state" ? syncState : ["Claude"],
  post: async (p, body) => { calls.post.push([p, clone(body)]); return postHook ? postHook() : preview; },
};
const saveProjectSection = async (key, value) => {
  if (saveGate) await saveGate;
  if (saveError) throw new Error(saveError);
  calls.saved.push([key, clone(value)]);
};
const loadProject = async () => ({ "admin-ui": { port: 1, "auto-sync-on-save": true } });
const renderError = (e) => { throw e; };
const router = { navigate: () => {}, setDirty: (v) => { calls.dirty.push(v); } };
"""


def _run_view(body: str, setup: str = "") -> dict:
    script = "\n".join([
        _JS_ROUTING_DOM, _routing_js(), _ROUTING_STUBS, setup,
        "(async () => {",
        "const view = await viewProjectRouting(); document.root = view; await flush();",
        "const out = {};",
        "const draft = async () => { await flush(); return calls.post.at(-1)[1].sections['routing-overrides']; };",
        body,
        "console.log(JSON.stringify(out));",
        "})();",
    ])
    return json.loads(_run_node(script))


def test_routing_view_previews_the_unsaved_draft_and_drops_cleared_triggers():
    out = _run_view("""
    out.url = calls.post[0][0];
    const size = byId(view, "routing-developer-size_class");
    size.value = "L"; await fire(size, "change");
    out.edited = await draft();
    await fire(byLabel(view, "Remove ship"), "click");
    out.cleared = await draft();
    out.saved = calls.saved.length;
    """)
    assert out["url"] == "/api/routing/preview"
    assert out["edited"]["roles"]["developer"]["size_class"] == "L"
    assert out["cleared"]["roles"]["developer"] == {"priority": 3, "size_class": "L"}
    assert out["saved"] == 0


def test_routing_view_controls_cannot_produce_rejected_values():
    out = _run_view("""
    const prio = byId(view, "routing-developer-priority");
    out.bounds = [prio.attrs.min, prio.attrs.max];
    prio.value = "101"; await fire(prio, "change");
    out.afterPrio = prio.value;
    out.prioNote = byId(view, "routing-developer-priority-finding").textContent;
    const add = byLabel(byId(view, "routing-developer-triggers"), "Add entry");
    add.value = "a|b"; await fire(add, "keydown", { key: "Enter" });
    out.draft = await draft();
    out.trigNote = byId(view, "routing-developer-triggers-finding").textContent;
    const off = byId(view, "routing-developer-direct_dispatch");
    out.dd = [off.disabled, byId(view, off.attrs["aria-describedby"].split(" ")[0]).textContent,
              byId(view, "routing-git-direct_dispatch").disabled];
    out.orch = ["priority", "addressability", "direct_dispatch", "size_class"].map(
      f => byId(view, `routing-orchestrator-${f}`).disabled);
    """)
    assert out["bounds"] == ["1", "100"]
    assert out["afterPrio"] == "3" and "1-100" in out["prioNote"]
    assert out["draft"]["roles"]["developer"] == {"triggers": ["ship"], "priority": 3}
    assert "character" in out["trigNote"]
    assert out["dd"][0] is True and "no operation and condition" in out["dd"][1]
    assert out["dd"][2] is False
    assert out["orch"] == [True, True, True, False]


def test_routing_view_findings_sit_next_to_fields_and_offer_remove_and_reset():
    out = _run_view("""
    preview = Object.assign({}, preview, { violations: [
      "routing.invalid-entry: override: routing-overrides.roles.developer.priority: bad: value"],
      warnings: MODEL.warnings });
    await fire(byId(view, "routing-preview-provider"), "change"); await flush();
    const box = byId(view, "routing-developer-priority-finding");
    out.box = box.textContent;
    out.role = box.attrs.role || null;
    out.described = byId(view, "routing-developer-priority").attrs["aria-describedby"];
    out.general = byId(view, "routing-general-finding").textContent;
    await fire(button(box, "Remove"), "click");
    out.removed = await draft();
    const general = byId(view, "routing-general-finding");
    await fire(all(general, n => n.tag === "button")[0], "click");
    out.table = await draft();
    await fire(all(byId(view, "routing-general-finding"), n => n.tag === "button")[0], "click");
    out.admin = calls.saved.at(-1);
    await fire(byLabel(view, "Reset Triggers — developer"), "click");
    out.reset = await draft();
    const fmt = byId(view, "routing-format");
    fmt.value = "off"; await fire(fmt, "change");
    await fire(byLabel(view, "Reset Format"), "click");
    out.fmt = [byId(view, "routing-format").value, (await draft()).format || null];
    """)
    assert "bad: value" in out["box"] and out["role"] is None
    assert "routing-developer-priority-finding" in out["described"]
    # Server text stays text, markup and all.
    assert "<b>gone</b>" in out["general"]
    assert "priority" not in out["removed"]["roles"]["developer"]
    assert "table-in-orchestrator" not in out["table"]
    assert out["admin"] == ["admin-ui", {"port": 1}]
    assert "roles" not in out["reset"]
    assert out["fmt"] == ["auto", None]


def test_routing_view_save_shows_alert_on_error_and_sync_hint_on_success():
    out = _run_view("""
    saveError = "invalid 'routing-overrides': routing.invalid-value: override: "
      + "routing-overrides.roles.developer.priority: first; known: x; routing.invalid-value: "
      + "override: routing-overrides.format: second";
    await fire(button(view, "Save"), "click"); await tick();
    const box = byId(view, "routing-developer-priority-finding");
    out.alert = [box.attrs.role, box.textContent, byId(view, "routing-format-finding").textContent];
    saveError = null; syncState = { in_sync: false };
    await fire(button(view, "Save"), "click"); await tick();
    out.saved = calls.saved.map(c => c[0]);
    out.hint = byId(view, "routing-sync-hint").textContent;
    """)
    assert out["alert"][0] == "alert"
    assert "first; known: x" in out["alert"][1] and "second" in out["alert"][2]
    assert out["saved"] == ["routing-overrides"]
    assert "Sync required" in out["hint"]


_DEFERRED_PREVIEWS = """
const gates = [];
postHook = () => new Promise((resolve, reject) => gates.push({ resolve, reject }));
const sel = byId(view, "routing-preview-provider");
// Fire the debounce timer without waiting for the (deferred) response.
const start = async () => {
  await fire(sel, "change"); const fn = timer; timer = null; return { done: fn() };
};
const block = () => all(view, n => n.tag === "pre")[0].textContent;
"""


@pytest.mark.parametrize("late", ['gates[0].resolve({ ...preview, block: "OLD" })',
                                  'gates[0].reject(new Error("late boom"))'],
                         ids=["response", "error"])
def test_routing_view_ignores_a_stale_preview_arriving_out_of_order(late):
    out = _run_view(_DEFERRED_PREVIEWS + f"""
    const a = await start(); const b = await start();
    gates[1].resolve({{ ...preview, block: "NEW" }}); await b.done;
    {late}; await a.done;
    out.block = block();
    """)
    assert out["block"] == "NEW"


def test_routing_view_ignores_a_preview_superseded_by_a_pending_edit():
    out = _run_view(_DEFERRED_PREVIEWS + """
    const a = await start();
    await fire(sel, "change");
    gates[0].resolve({ ...preview, block: "OLD" }); await a.done;
    out.block = block();
    """)
    assert out["block"] == "B"


def test_routing_view_late_preview_does_not_erase_save_errors():
    out = _run_view(_DEFERRED_PREVIEWS + """
    const a = await start();
    saveError = "invalid 'routing-overrides': routing.invalid-entry: override: "
      + "routing-overrides.roles.developer.priority: nope";
    await fire(button(view, "Save"), "click");
    gates[0].resolve(preview); await a.done;
    out.box = byId(view, "routing-developer-priority-finding").textContent;
    """)
    assert "nope" in out["box"]


def test_routing_view_save_failure_refreshes_the_preview_and_keeps_the_errors():
    out = _run_view("""
    const before = calls.post.length;
    saveError = "invalid 'routing-overrides': routing.invalid-entry: override: "
      + "routing-overrides.roles.developer.priority: nope";
    await fire(button(view, "Save"), "click"); await tick();
    preview = { ...preview, block: "AFTER" };
    await flush();
    out.posted = calls.post.length - before;
    out.block = all(view, n => n.tag === "pre")[0].textContent;
    const box = byId(view, "routing-developer-priority-finding");
    out.alert = [box.attrs.role, box.textContent];
    """)
    assert out["posted"] == 1
    assert out["block"] == "AFTER"
    assert out["alert"][0] == "alert" and "nope" in out["alert"][1]


def test_routing_view_reset_buttons_remove_their_draft_keys():
    out = _run_view("""
    const git = byId(view, "routing-git-direct_dispatch");
    git.checked = true; await fire(git, "change");
    out.gitOn = (await draft()).roles.git.direct_dispatch;
    await fire(byLabel(view, "Reset Direct dispatch — git"), "click");
    out.gitReset = (await draft()).roles?.git?.direct_dispatch ?? null;
    const addr = byId(view, "routing-developer-addressability");
    addr.value = "name_only"; await fire(addr, "change");
    out.addr = (await draft()).roles.developer.addressability;
    await fire(byLabel(view, "Reset Addressability — developer"), "click");
    out.addrReset = (await draft()).roles.developer.addressability ?? null;
    const det = byId(view, "routing-detail-file");
    det.checked = false; await fire(det, "change");
    out.det = (await draft())["detail-file"] ?? null;
    await fire(byLabel(view, "Reset Lazy detail file"), "click");
    out.detReset = (await draft())["detail-file"] ?? "absent";
    const size = byId(view, "routing-developer-size_class");
    size.value = "L"; await fire(size, "change");
    out.size = (await draft()).roles.developer.size_class;
    await fire(byLabel(view, "Reset Size class — developer"), "click");
    const afterSize = await draft();
    out.sizeReset = afterSize.roles.developer.size_class ?? null;
    out.devTriggers = afterSize.roles.developer.triggers;
    await fire(byLabel(view, "Reset developer to default"), "click");
    out.devReset = (await draft()).roles ?? null;
    """)
    assert out["gitOn"] is True and out["gitReset"] is None
    assert out["addr"] == "name_only" and out["addrReset"] is None
    assert out["det"] is False and out["detReset"] == "absent"
    assert out["size"] == "L" and out["sizeReset"] is None
    assert out["devTriggers"] == ["ship"]
    assert out["devReset"] is None


def test_routing_view_remove_is_only_offered_for_removable_keys():
    out = _run_view("""
    const at = (code, path) => `${code}: override: routing-overrides.${path}: text`;
    preview = { ...preview, warnings: [], violations: [
      at("routing.protected-trigger", "roles.developer.triggers"),
      at("routing.protected-trigger", "roles.developer"),
      at("routing.no-surface", "roles"),
      at("routing.invalid-entry", "roles.developer"),
      at("routing.no-effect", "roles.developer.priority")] };
    await fire(byId(view, "routing-preview-provider"), "change"); await flush();
    out.buttons = all(view, n => n.tag === "button" && n.textContent === "Remove")
      .map(n => n.attrs["aria-label"]);
    """)
    assert out["buttons"] == ["Remove routing-overrides.roles.developer.priority"]


def test_routing_view_bad_number_input_keeps_the_stored_priority():
    out = _run_view("""
    const prio = byId(view, "routing-developer-priority");
    prio.value = ""; prio.validity.badInput = true; await fire(prio, "change");
    out.value = prio.value;
    out.note = byId(view, "routing-developer-priority-finding").textContent;
    await fire(byId(view, "routing-preview-provider"), "change");
    out.priority = (await draft()).roles.developer.priority;
    """)
    assert out["priority"] == 3 and out["value"] == "3"
    assert "Not applied" in out["note"]


def test_routing_view_keeps_keyboard_focus_after_rerender():
    out = _run_view("""
    const entry = (name) => byLabel(byId(view, `routing-${name}-triggers`), "Add entry");
    const onEntry = () => document.activeElement === entry("developer");
    const at = () => document.activeElement && document.activeElement.attrs.id;
    const press = async (node) => { document.activeElement = null; await fire(node, "click"); };
    const add = entry("developer");
    add.value = "a|b"; await fire(add, "keydown", { key: "Enter" });
    out.rejected = onEntry();
    out.status = all(view, n => n.attrs && n.attrs.role === "status")[0].textContent;
    document.activeElement = null;
    await fire(byLabel(view, "Remove ship"), "click");
    out.emptied = onEntry();
    await press(byLabel(view, "Reset Triggers — developer"));
    out.resetTriggers = onEntry();
    await press(byLabel(view, "Reset Triggers — orchestrator"));
    out.resetOrchTriggers = at();
    await press(byLabel(view, "Reset Priority — developer"));
    out.resetPriority = at();
    await press(byLabel(view, "Reset developer to default"));
    out.resetRole = onEntry();
    await press(byLabel(view, "Reset orchestrator to default"));
    out.resetOrch = at();
    await press(byLabel(view, "Remove routing-overrides.table-in-orchestrator"));
    out.removedGlobal = at();
    """)
    assert out["rejected"] and out["emptied"] and out["resetTriggers"] and out["resetRole"]
    assert "character" in out["status"]
    assert out["resetOrchTriggers"] == "routing-orchestrator-triggers-reset"
    assert out["resetPriority"] == "routing-developer-priority"
    assert out["resetOrch"] == "routing-orchestrator-size_class"
    assert out["removedGlobal"] == "routing-format"


def test_routing_view_remove_focuses_the_related_control():
    out = _run_view("""
    preview = { ...preview, violations: [
      "routing.invalid-entry: override: routing-overrides.roles.developer.priority: bad"] };
    await fire(byId(view, "routing-preview-provider"), "change"); await flush();
    await fire(button(byId(view, "routing-developer-priority-finding"), "Remove"), "click");
    out.id = document.activeElement && document.activeElement.attrs.id;
    """)
    assert out["id"] == "routing-developer-priority"


def test_routing_view_marks_the_router_dirty_until_the_draft_is_saved():
    out = _run_view("""
    const add = byLabel(byId(view, "routing-developer-triggers"), "Add entry");
    add.value = "a|b"; await fire(add, "keydown", { key: "Enter" });
    out.clean = calls.dirty.slice();
    const size = () => byId(view, "routing-developer-size_class");
    size().value = "L"; await fire(size(), "change");
    out.edited = calls.dirty.at(-1);
    saveError = "boom"; await fire(button(view, "Save"), "click");
    out.failed = calls.dirty.at(-1);
    saveError = null; await fire(button(view, "Save"), "click"); await tick();
    out.saved = calls.dirty.at(-1);
    let release; saveGate = new Promise(r => { release = r; });
    size().value = "S"; await fire(size(), "change");
    const saving = fire(button(view, "Save"), "click");
    size().value = "XL"; await fire(size(), "change");
    release(); await saving; await tick();
    out.editedMeanwhile = calls.dirty.at(-1);
    """)
    assert out["clean"] == []
    assert out["edited"] is True and out["failed"] is True
    assert out["saved"] is False
    assert out["editedMeanwhile"] is True


@pytest.mark.parametrize(("patterns", "disabled"), [("true", False), ("false", True)])
def test_routing_view_name_only_role_can_return_to_keyword(patterns, disabled):
    out = _run_view("""
    const sel = byId(view, "routing-developer-addressability");
    out.disabled = !!sel.children.find(o => o.attrs.value === "keyword").disabled;
    """, setup=f"""
    Object.assign(MODEL.roles.developer, {{ addressability: "name_only", triggers: [],
      examples: [], framework_patterns: {patterns} }});
    MODEL.overrides = {{ roles: {{ developer: {{ addressability: "name_only" }} }} }};
    MODEL.source = {{ "roles.developer.addressability": "override" }};
    """)
    assert out["disabled"] is disabled


def test_routing_view_adds_a_trigger_over_a_stored_scalar():
    out = _run_view("""
    const add = byLabel(byId(view, "routing-developer-triggers"), "Add entry");
    add.value = "new one"; await fire(add, "keydown", { key: "Enter" });
    out.draft = await draft();
    """, setup="MODEL.overrides.roles.developer.triggers = 5;")
    assert out["draft"]["roles"]["developer"]["triggers"] == ["new one"]


def test_routing_view_explains_the_inert_orchestrator_trigger_editor():
    out = _run_view("""
    const ids = byId(view, "routing-orchestrator-triggers").attrs["aria-describedby"].split(" ");
    out.text = ids.map(id => byId(view, id).textContent).join(" ");
    """)
    assert "never a dispatch target" in out["text"]


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ('{ in_sync: true }', ""),
        ('{ in_sync: false }', "Sync required"),
        ('{ in_sync: null, reason: "not_generated" }', "State unknown: no sync has run yet"),
        ('{ in_sync: null, reason: "config_missing" }', "State unknown: project.yaml is missing"),
        ('{ in_sync: null, reason: "timeout" }', "State unknown: the check timed out"),
        ('{ in_sync: null, reason: "check_failed" }', "State unknown: the check failed"),
        ('Object.assign(new Error("sync_in_progress"), { status: 409 })', "A sync or check is running; try again shortly."),
        ('new Error("boom")', "State unknown: boom"),
    ],
    ids=["in-sync", "stale", "not-generated", "config-missing", "timeout",
         "check-failed", "busy-409", "error"],
)
def test_render_sync_hint_states_and_button_is_reenabled(state, expected):
    script = "\n".join([
        _JS_ROUTING_DOM, _routing_js(),
        "const router = { navigate: (p) => { out.went = p; } };",
        "const out = {};",
        "let release; const gate = new Promise(r => { release = r; });",
        f"const api = {{ get: async () => {{ await gate; const s = {state};",
        "  if (s instanceof Error) throw s; return s; } };",
        "(async () => {",
        "const box = new N('div'); const done = renderSyncHint(box);",
        "const btn = all(box, n => n.tag === 'button')[0]; out.during = btn.disabled;",
        "release(); await done;",
        "out.after = btn.disabled; out.text = box.textContent;",
        "if (all(box, n => n.tag === 'button').length) await fire(btn, 'click');",
        "console.log(JSON.stringify(out));",
        "})();",
    ])
    out = json.loads(_run_node(script))
    assert out["during"] is True and out["after"] is False
    if expected:
        assert expected in out["text"]
        assert out["went"] == "/sync"
    else:
        assert out["text"] == ""


# ---------------------------------------------------------------------------
# u2 — repeated "×" buttons carry a contextual accessible name
# ---------------------------------------------------------------------------


def test_every_dismiss_button_has_a_contextual_aria_label():
    lines = _html().splitlines()
    missing = []
    for index, line in enumerate(lines):
        if '["×"]' not in line and '["✕"]' not in line:
            continue
        # Walk back to the opening `el("button"` of this call.
        chunk = [line]
        cursor = index
        while cursor > 0 and 'el("button"' not in lines[cursor]:
            cursor -= 1
            chunk.append(lines[cursor])
        if "aria-label" not in "\n".join(chunk):
            missing.append(index + 1)
    assert missing == [], f"dismiss buttons without aria-label at lines: {missing}"


def test_repeated_dismiss_labels_name_the_affected_row():
    html = _html()
    assert "`Remove model entry ${i + 1}`" in html
    assert "`Remove role entry ${i + 1}`" in html
    assert "`Remove override ${row.provider} → ${row.role}`" in html
    assert "`Remove override ${row.provider} ${row.tier}`" in html
    assert "`Remove mapping ${name}`" in html
    assert "`Remove bump rule ${i + 1}`" in html
    assert "`Remove rule ${rule} from this preset`" in html


# ---------------------------------------------------------------------------
# u3 — backups: guarded fields, no blocking alert()
# ---------------------------------------------------------------------------

_BACKUPS = _slice(
    _html(),
    "const BACKUP_CREATE_TIMEOUT_MS = 180000;",
    "/* ----------------------- Provider Deactivation",
)


def test_backups_view_has_no_blocking_alert():
    assert "alert(" not in _BACKUPS
    assert "status.style.color = \"var(--accent-red)\"" in _BACKUPS
    assert 'toast(msg, "error")' in _BACKUPS


def test_backups_view_guards_server_metadata():
    block = _BACKUPS
    assert "Array.isArray(data.archives)" in block
    assert 'typeof a.created === "string"' in block
    assert 'typeof a.size_mb === "number"' in block
    assert "encodeURIComponent(name)" in block


def test_backups_render_survives_malformed_archive_metadata():
    """A malformed archive entry must render placeholders, not blank the view."""
    script = "\n".join([
        _JS_FAKE_DOM,
        _JS_EL,
        _BACKUPS,
        "const api = {",
        "  get: async () => ({ archives: [null, { created: 42, size_mb: 'x' }] }),",
        "  post: async () => ({}), delete: async () => ({}),",
        "};",
        "const toast = () => {};",
        "const confirmDestructive = () => {};",
        "const showModal = () => {};",
        "const hideModal = () => {};",
        "const prompt = () => null;",
        "(async () => {",
        "  const wrap = await viewBackups();",
        "  await new Promise(r => setTimeout(r, 0));",
        "  const texts = [];",
        "  const walk = (n) => {",
        "    if (!n) return;",
        "    if (n.text !== undefined) { texts.push(n.text); return; }",
        "    (n.children || []).forEach(walk);",
        "  };",
        "  walk(wrap);",
        "  console.log(JSON.stringify(texts));",
        "})();",
    ])
    texts = json.loads(_run_node(script))
    assert texts.count("—") >= 2
    assert "No backups found." not in texts
    assert not any("created" in t or "size_mb" in t for t in texts if isinstance(t, str))


# ---------------------------------------------------------------------------
# u4 — environment script tabs follow the WAI-ARIA tabs pattern
# ---------------------------------------------------------------------------

_SCRIPT_TABS = _slice(
    _html(),
    "  async function showEnvScripts() {",
    "  render();\n  return wrap;",
)


def test_script_tabs_use_tab_roles_and_aria_selected():
    block = _SCRIPT_TABS
    assert 'role: "tablist",' in block
    assert '"aria-label": "Generated environment scripts",' in block
    assert 'role: "tab",' in block
    assert 'role: "tabpanel",' in block
    assert 'btn.setAttribute("aria-selected", String(isActive));' in block
    assert 'content.setAttribute("aria-labelledby"' in block
    # Roving tabindex: only the active tab is in the tab order.
    assert 'btn.setAttribute("tabindex", isActive ? "0" : "-1");' in block


def test_script_tabs_support_arrow_home_end_keys():
    block = _SCRIPT_TABS
    assert 'ev.key === "ArrowRight"' in block
    assert 'ev.key === "ArrowLeft"' in block
    assert 'ev.key === "Home"' in block
    assert 'ev.key === "End"' in block
    assert "selectTab(tabFiles[next], true);" in block


def test_script_tabs_do_not_derive_the_active_state_from_text():
    block = _SCRIPT_TABS
    assert "b.textContent ===" not in block
    assert 'aria-selected: "false"' in block or '"aria-selected": "false"' in block


# ---------------------------------------------------------------------------
# u6 — dashboard metrics render an explicit empty state
# ---------------------------------------------------------------------------


def test_dashboard_does_not_fake_health_values():
    block = _slice(_html(), "async function viewDashboard() {", "function metric(label")
    assert 'api.get("/api/health").catch(() => null)' in block
    assert 'health ? health.status : null' in block
    assert 'health.version || "—"' not in block
    assert 'Array.isArray(state.state.allowedKeys)' in block


@pytest.mark.parametrize(
    ("value_js", "expected_text", "empty"),
    [
        ("null", "not available", True),
        ("undefined", "not available", True),
        ('""', "not available", True),
        ("0", "0", False),
        ('"super_admin"', "super_admin", False),
    ],
    ids=["null", "undefined", "empty-string", "zero", "value"],
)
def test_metric_renders_missing_values_as_empty_state(value_js, expected_text, empty):
    metric_fn = _slice(
        _html(),
        'function metric(label, value, mod = "") {',
        "/* =========================================================================\n * Views — Generic config editor",
    )
    script = "\n".join([
        _JS_FAKE_DOM,
        _JS_EL,
        metric_fn,
        f"const value = {value_js};",
        "const node = metric('Server status', value);",
        "const valueNode = node.children[1];",
        "console.log(JSON.stringify({",
        "  cls: node.className,",
        "  text: valueNode.children[0].text,",
        "  valueCls: valueNode.className,",
        "  title: valueNode.attrs.title || '',",
        "}));",
    ])
    result = json.loads(_run_node(script))
    assert result["text"] == expected_text
    assert ("metric-empty" in result["cls"]) is empty
    assert ("muted" in result["valueCls"]) is empty
    assert bool(result["title"]) is empty


# ---------------------------------------------------------------------------
# u7 — project tier-override summary has loading and error state
# ---------------------------------------------------------------------------


def test_provider_view_summary_has_loading_and_error_state():
    block = _slice(
        _html(),
        "  const overrideStatus = el(\"p\", { class: \"muted\", role: \"status\"",
        "  wrap.appendChild(overridePanel);",
    )
    assert '["Loading project tier overrides…"]' in block
    assert 'overrideStatus.textContent = "Loaded from project.yaml.";' in block
    assert "Could not load project.yaml:" in block
    assert 'overrideStatus.style.color = "var(--accent-red)";' in block
    # The failure must not be disguised as the "nothing configured" state.
    assert 'overridePanel.appendChild(el("p", { class: "muted" }, ["Could not load project.yaml."]));' not in block


# ---------------------------------------------------------------------------
# u8 — "Reset to Default" really removes the override
# ---------------------------------------------------------------------------

_SKILLS_SAVE = _slice(
    _html(),
    "  const saveProj = async () => {",
    "  wrap.appendChild(el(\"div\", { class: \"btn-row\" }, [\n    el(\"button\", { class: \"btn btn-primary\", onclick: saveProj }",
)

_SKILLS_ROWS = _slice(
    _html(),
    "  [...allSkills].sort().forEach(name => {",
    "  projTable.appendChild(projBody);",
)


def test_skills_reset_deletes_the_override_without_recreating_it():
    reset = _slice(
        _SKILLS_ROWS,
        '    resetBtn.addEventListener("click", () => {',
        "    tr.appendChild(el(\"td\", {}, [resetBtn]));",
    )
    assert "delete projSkills[name];" in reset
    assert "projSkills[name] = {};" not in reset


def test_skills_rows_do_not_create_empty_overrides_on_render():
    assert "Ensure proj config exists for active interaction" not in _SKILLS_ROWS
    # The only assignment lives inside the lazy creator used by mutators.
    ensure = _slice(
        _SKILLS_ROWS,
        "    const ensureOverride = () => {",
        "    const tr = el(\"tr\");",
    )
    assert 'projSkills[name] = {};' in ensure
    assert _SKILLS_ROWS.count("projSkills[name] = {};") == 1
    # A pruned section must be re-attached on the next write.
    assert 'projData["external-skills"] = projSkills;' in ensure
    # Every mutator goes through the lazy creator.
    assert "ensureOverride().enabled = pEnCb.checked;" in _SKILLS_ROWS
    assert "const cfg = ensureOverride();" in _SKILLS_ROWS


@pytest.mark.parametrize(
    ("external_skills", "expected"),
    [
        ({"a": {}, "b": {"enabled": False}}, {"b": {"enabled": False}}),
        ({"a": {}}, None),
        ({"a": {"pinned_commit": "v1"}}, {"a": {"pinned_commit": "v1"}}),
    ],
    ids=["prune-empty", "drop-empty-section", "keep-filled"],
)
def test_skills_save_prunes_empty_override_entries(external_skills, expected):
    script = "\n".join([
        f"const projSkills = {json.dumps(external_skills)};",
        f"const projData = {{ 'external-skills': projSkills }};",
        "const projStatus = { textContent: '', style: {} };",
        "const toast = () => {};",
        "const api = { put: async () => ({}) };",
        _SKILLS_SAVE,
        "(async () => {",
        "  await saveProj();",
        "  console.log(JSON.stringify(projData));",
        "})();",
    ])
    result = json.loads(_run_node(script))
    assert result.get("external-skills") == expected
    if expected is None:
        assert "external-skills" not in result


# ---------------------------------------------------------------------------
# L349 — the inert SE-depth slider is removed
# ---------------------------------------------------------------------------
#
# The "SE Depth" min/max sliders in the ``se-cascade`` pipeline block only
# updated their own value labels: no handler stored the value on the pipeline
# object, ``/api/pipelines`` never received the field and
# ``role-defaults.yaml`` has no ``se_depth`` key. The sliders were dead UI and
# are removed; the surrounding SE pipeline editor (stage swimlane, level
# labels, save) must keep working.

_PIPELINES_VIEW = _slice(
    _html(), "async function viewPipelines() {", "async function viewAgentTemplates() {"
)

_SE_CASCADE = {
    "se-cascade": {
        "description": "Systems Engineering Recursive Decomposition (Zig-Zag L0→Ln)",
        "stages": [
            {
                "id": "l0-stakeholder",
                "agent": "se-requirements",
                "task": "Stakeholder Needs",
                "mode": "loop",
                "loop": {
                    "generator": "se-requirements",
                    "critic": "se-critic",
                    "max_iterations": 3,
                },
            },
            {
                "id": "l1-requirements",
                "agent": "se-requirements",
                "task": "L1 System Requirements",
                "mode": "loop",
                "loop": {
                    "generator": "se-requirements",
                    "critic": "se-critic",
                    "max_iterations": 3,
                },
            },
            {
                "id": "l1-architecture",
                "agent": "se-architect",
                "task": "L1 System White-Box Decomposition",
                "mode": "loop",
                "loop": {
                    "generator": "se-architect",
                    "critic": "se-critic",
                    "max_iterations": 3,
                },
            },
        ],
    }
}


def test_se_depth_slider_markup_css_and_state_are_gone():
    html = _html()
    css = html[html.index("<style>"):html.index("</style>")]
    assert "se-depth-config" not in html
    assert "se-depth-config" not in css          # no orphaned responsive rules
    assert "depth-value" not in html
    assert "SE Depth" not in html
    assert 'type: "range"' not in html           # no range inputs at all
    assert 'type="range"' not in html
    assert "se_depth" not in html


def test_se_cascade_editor_still_renders_stages_and_saves_without_depth():
    pipelines = json.dumps(_SE_CASCADE)
    script = "\n".join([
        _JS_EL,
        """
function _node(tag) {
  return {
    tag, attrs: {}, children: [], _listeners: {}, style: {}, dataset: {},
    className: "", id: "", textContent: "", innerHTML: "",
    appendChild(c) { this.children.push(c); return c; },
    prepend(c) { this.children.unshift(c); return c; },
    setAttribute(k, v) { this.attrs[k] = v; },
    getAttribute(k) { return this.attrs[k]; },
    addEventListener(k, fn) { (this._listeners[k] = this._listeners[k] || []).push(fn); },
    replaceChildren(...c) { this.children = c; },
    remove() {},
  };
}
const document = {
  createElement: (t) => _node(t),
  createTextNode: (t) => ({ text: t }),
};
""",
        f"const PIPELINES = {pipelines};",
        """
const SENT = {};
const api = {
  get: async (path) => path === "/api/pipelines"
    ? { pipelines: JSON.parse(JSON.stringify(PIPELINES)) }
    : { roles: ["se-requirements", "se-architect", "se-critic"].map((n) => ({ name: n })) },
  put: async (path, body) => { SENT[path] = JSON.parse(JSON.stringify(body)); return {}; },
};
const toast = () => {};
const renderError = (err) => ({ tag: "error", children: [] });
const prompt = () => null;
const confirmDestructive = () => {};
const runDryRun = () => {};
const showPipelineHelp = () => {};
const STAGE_MODES = [
  "sequential", "parallel_group", "fanout", "loop", "conditional", "agent_decision",
];
function walk(node, out) {
  if (!node || typeof node !== "object" || node.text != null) return out;
  const entry = { tag: node.tag, className: String(node.className || ""), attrs: node.attrs || {},
                  texts: (node.children || []).filter((c) => c && c.text != null).map((c) => c.text),
                  listeners: node._listeners || {}, children: [] };
  out.push(entry);
  for (const child of node.children || []) walk(child, out);
  return out;
}
""",
        _PIPELINES_VIEW,
        """
(async () => {
  const view = await viewPipelines();
  const nodes = walk(view, []);
  const saveButton = nodes.find(
    (n) => n.tag === "button" && n.texts.includes("Save pipelines")
  );
  await saveButton.listeners.click[0]();
  const stages = nodes.filter((n) => n.className.split(" ").includes("stage"));
  console.log(JSON.stringify({
    rangeInputs: nodes.filter(
      (n) => n.tag === "input" && (n.attrs.type === "range")
    ).length,
    depthTexts: nodes.filter((n) => n.texts.some((t) => /depth/i.test(String(t)))).length,
    stageCards: stages.length,
    levelLabels: nodes.filter((n) => n.className.includes("level-label")).map((n) => n.texts[0]),
    sent: SENT,
  }));
})();
""",
    ])
    result = json.loads(_run_node(script))

    assert result["rangeInputs"] == 0
    assert result["depthTexts"] == 0
    # The SE swimlane is untouched: one card plus one level badge per stage.
    assert result["stageCards"] == 3
    assert result["levelLabels"] == ["L0", "L1", "L1"]
    # Saving round-trips the pipeline unchanged — no phantom depth keys appear.
    assert result["sent"]["/api/pipelines"] == {"pipelines": _SE_CASCADE}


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
