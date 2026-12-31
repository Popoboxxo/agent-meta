"""Task-7: Admin-UI editors for the model source allowlist (IC-6, AC 19).

Covers:

* the ``allowedSourcesField`` helper (canonical token order ``tiers``, ``free``,
  ``preferred``, ``local``; absent/non-array = none checked; no checked box
  emits ``null``, never an empty array),
* the General panel editors (``orchestrator.allowed-sources`` and
  ``orchestrator.apply-to-orchestrator``, unset removes the key),
* the Provider Overrides panel editors (inherit semantics: unchecked removes
  the key, never writes an empty array), and
* save/load round-trip semantics via source snippets and the ``node`` helper
  tests (skipped when ``node`` is not installed).
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_HTML_PATH = _PROJECT_ROOT / "docs" / "ui" / "admin-ui.html"
NODE = shutil.which("node")


def _view_between(start_marker: str, end_marker: str) -> str:
    html = _HTML_PATH.read_text(encoding="utf-8")
    start = html.index(start_marker)
    return html[start:html.index(end_marker, start)]


def _orchestrator_view() -> str:
    return _view_between(
        "async function viewProjectOrchestrator()",
        "/* --------------------------- Repo Containment",
    )


def _provider_view() -> str:
    return _view_between(
        "// ── Provider Overrides",
        "// ── Save",
    )


def _model_routing_helpers_source() -> str:
    """All orchestrator model-routing JS helpers between setProviderKey and the view."""
    html = _HTML_PATH.read_text(encoding="utf-8")
    start = html.index("function setProviderKey(")
    end = html.index("async function viewProjectOrchestrator()", start)
    return html[start:end]


def _run_helper(source: str, script: str) -> str:
    proc = subprocess.run(
        [NODE, "-e", source + "\n" + script],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


# --------------------------------------------------------------------------- #
# Structural + snippet assertions                                             #
# --------------------------------------------------------------------------- #

def test_allowed_sources_editor_present_in_general_and_provider_views():
    helpers = _model_routing_helpers_source()
    view = _orchestrator_view()
    provider_view = _provider_view()

    # Helper lives in the orchestrator helper span with canonical token order.
    assert "function allowedSourcesField(label, currentValue, onChange, help)" in helpers
    assert '["tiers", "free", "preferred", "local"]' in helpers
    assert "next.length ? next : null" in helpers

    # General panel: allowlist + apply-to-orchestrator editors after the ignore loop.
    assert 'allowedSourcesField(\n    "Allowed sources",\n    orch["allowed-sources"]' in view
    assert 'if (next) orch["allowed-sources"] = next; else delete orch["allowed-sources"];' in view
    assert 'checkboxField(\n    "Apply allowlist to orchestrator",\n    orch["apply-to-orchestrator"]' in view
    assert (
        'if (v) orch["apply-to-orchestrator"] = true; '
        'else delete orch["apply-to-orchestrator"];'
    ) in view
    # Help text states tokens, modes, unrestricted, provider replacement, default off.
    assert "tiers, free, preferred, local" in view
    assert "None checked = unrestricted (key omitted)" in view
    assert "Provider overrides replace the global list wholly" in view
    assert "Default off (workers/pools only)" in view

    # Provider Overrides panel: inherit semantics, unchecked removes the key.
    assert "allowedSourcesField(" in provider_view
    assert "`${prov} Allowed sources`" in provider_view
    assert 'provEntry["allowed-sources"]' in provider_view
    assert 'set("allowed-sources", next || "")' in provider_view
    assert "`${prov} Apply allowlist to orchestrator`" in provider_view
    assert 'provEntry["apply-to-orchestrator"]' in provider_view
    assert 'set("apply-to-orchestrator", v ? true : "")' in provider_view
    assert "None checked = key omitted = inherit the global list" in provider_view
    assert "never writes an empty array" in provider_view
    assert "inherit per key" in provider_view

    # Never writes an empty array for allowed-sources in either panel.
    assert 'set("allowed-sources", [])' not in provider_view
    assert 'orch["allowed-sources"] = []' not in view

    # Clone-on-load unknown-key preservation stays intact.
    assert 'clone(orch["provider-overrides"])' in view
    assert 'clone(data.orchestrator)' in view


def test_general_onchange_deletes_and_provider_write_uses_empty_string():
    """Source-level round-trip semantics for the two onChange handlers."""
    view = _orchestrator_view()
    provider_view = _provider_view()

    # General: null result deletes the key (unrestricted); truthy list is stored.
    gen_start = view.index('allowedSourcesField(\n    "Allowed sources"')
    gen_snippet = view[gen_start:gen_start + 450]
    assert 'orch["allowed-sources"]' in gen_snippet
    assert 'if (next) orch["allowed-sources"] = next; else delete orch["allowed-sources"];' in gen_snippet

    # Provider: null result maps to "" so setProviderKey removes the key.
    prov_start = provider_view.index('allowedSourcesField(')
    prov_snippet = provider_view[prov_start:prov_start + 500]
    assert 'set("allowed-sources", next || "")' in prov_snippet
    assert "[]" not in prov_snippet


# --------------------------------------------------------------------------- #
# Node helper behaviour                                                       #
# --------------------------------------------------------------------------- #

def test_allowed_sources_helper_behaviour_under_node():
    if NODE is None:
        pytest.skip("node is not installed")

    out = _run_helper(_model_routing_helpers_source(), r"""
function el(tag, attrs, children) {
  const node = { tag, attrs: attrs || {}, children: [], listeners: {}, checked: false };
  node.appendChild = c => { node.children.push(c); return c; };
  node.addEventListener = (ev, fn) => { node.listeners[ev] = fn; };
  for (const c of (children || [])) node.children.push(c);
  return node;
}
function walk(node, pred, out) {
  out = out || [];
  if (!node || typeof node !== "object") return out;
  if (pred(node)) out.push(node);
  for (const c of (node.children || [])) walk(c, pred, out);
  return out;
}
function makeField(value) {
  const calls = [];
  const field = allowedSourcesField("Allowed sources", value, next => calls.push(next), "help");
  const boxes = walk(field, n => n.tag === "input", []);
  return { field, calls, boxes };
}
function boxTokens(f) {
  return f.boxes.map(b => b.attrs["data-allowed-source"]);
}
function checkedTokens(f) {
  return f.boxes.filter(b => b.checked).map(b => b.attrs["data-allowed-source"]);
}
function toggle(f, token, checked) {
  const box = f.boxes.find(b => b.attrs["data-allowed-source"] === token);
  box.checked = checked;
  box.listeners.change();
}

const absent = makeField(undefined);
const order = boxTokens(absent);
const absentChecked = checkedTokens(absent);
toggle(absent, "local", true);
toggle(absent, "free", true);
toggle(absent, "local", false);
toggle(absent, "free", false);

const invalidValues = [null, "local", 42, { local: true }, ["bogus"]];
const invalidCheckedCounts = invalidValues.map(v => checkedTokens(makeField(v)).length);

const preChecked = checkedTokens(makeField(["local", "tiers"]));

process.stdout.write(JSON.stringify({
  order,
  absentChecked,
  calls: absent.calls,
  invalidCheckedCounts,
  preChecked,
}));
""")
    data = json.loads(out)
    assert data["order"] == ["tiers", "free", "preferred", "local"]
    assert data["absentChecked"] == []
    assert data["calls"] == [["local"], ["free", "local"], ["free"], None]
    assert data["invalidCheckedCounts"] == [0, 0, 0, 0, 0]
    assert data["preChecked"] == ["tiers", "local"]


def test_provider_roundtrip_keeps_unknown_keys_and_removes_on_inherit():
    if NODE is None:
        pytest.skip("node is not installed")

    out = _run_helper(_model_routing_helpers_source(), r"""
const prov = { Claude: { "custom-key": 7, "ignore-free": true } };
setProviderKey(prov, "Claude", "allowed-sources", null || "");
const afterInherit = JSON.parse(JSON.stringify(prov));
setProviderKey(prov, "Claude", "allowed-sources", ["local"]);
const afterSet = JSON.parse(JSON.stringify(prov));
setProviderKey(prov, "Claude", "allowed-sources", null || "");
const afterClear = JSON.parse(JSON.stringify(prov));
setProviderKey(prov, "Claude", "apply-to-orchestrator", true ? true : "");
const afterFlag = JSON.parse(JSON.stringify(prov));
setProviderKey(prov, "Claude", "apply-to-orchestrator", false ? true : "");
const afterFlagClear = JSON.parse(JSON.stringify(prov));
process.stdout.write(JSON.stringify({
  afterInherit, afterSet, afterClear, afterFlag, afterFlagClear,
}));
""")
    data = json.loads(out)
    assert "allowed-sources" not in data["afterInherit"]["Claude"]
    assert data["afterInherit"]["Claude"]["custom-key"] == 7
    assert data["afterSet"]["Claude"]["allowed-sources"] == ["local"]
    assert "allowed-sources" not in data["afterClear"]["Claude"]
    assert data["afterClear"]["Claude"]["custom-key"] == 7
    assert data["afterFlag"]["Claude"]["apply-to-orchestrator"] is True
    assert "apply-to-orchestrator" not in data["afterFlagClear"]["Claude"]
