"""Task-14: Admin-UI editors for local model routing (D1-D11, IC-7).

Covers AC 38, AC 60, AC 76 and AC 92:

* general panel editors for ``ignore-local``, ``allow-local-for-security``,
  ``local-delegation`` (``on-zero-write`` and D10 ``runtime-instructions``),
  ``delegation.task-sizes`` / ``max-files-per-dispatch`` / ``local-max-files``
  (placeholder ``1``),
* provider panel collector editor for ``local-models``, checkboxes
  ``ignore-local`` / ``allow-local-for-security`` / ``local-workers`` and
  per-provider ``local-delegation`` with inherit semantics,
* D10 ``runtime-instructions`` select ``""/true/false`` with unset/inherit
  semantics and real JSON boolean writes,
* D11 global "Spawn limits" section (9 classes, three-state
  omitted/integer/explicit-null controls, distinct labels/help, default
  matrix placeholders) and empty-block deletion,
* unknown-key preservation and save/load round-trip.

No network access; JS helper tests run under ``node`` and skip when it is
not installed.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_HTML_PATH = _PROJECT_ROOT / "docs" / "ui" / "admin-ui.html"
NODE = shutil.which("node")

_SPAWN_CLASSES = (
    "local", "free", "preferred",
    "nano", "fast", "balanced", "powerful", "max", "ultra",
)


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


def _local_routing_helpers_source() -> str:
    """All orchestrator model-routing JS helpers (setProviderKey + task-14)."""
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
# Structural + helper parity for task-14 general/provider editors             #
# --------------------------------------------------------------------------- #

def test_task_14_admin_ui_editors():
    html = _HTML_PATH.read_text(encoding="utf-8")
    view = _orchestrator_view()
    provider_view = _provider_view()

    # General panel exposes the new local editors and delegation fields.
    for token in (
        '"ignore-local"',
        '"allow-local-for-security"',
        '"local-delegation"',
        '"task-sizes"',
        '"max-files-per-dispatch"',
        '"local-max-files"',
    ):
        assert token in view, f"general editor token missing: {token}"
    assert '"on-zero-write"' in html
    assert '["", "block", "escalate"]' in html

    # Provider panel: local-models collector, checkboxes, local-delegation.
    for token in (
        '"local-models"',
        '"Local models"',
        '"local-workers"',
        '"local-delegation"',
    ):
        assert token in provider_view, f"provider editor token missing: {token}"
    assert '["", "block", "escalate"]' in html
    assert "collectorEditorField(" in provider_view
    assert 'provEntry["local-models"]' in provider_view
    assert 'set("local-models"' in provider_view
    assert "entries.length ? entries : \"\"" in provider_view
    assert '["local-workers", "Local workers"]' in provider_view
    assert '["ignore-local", "Ignore local models"]' in provider_view
    assert '"allow-local-for-security"' in provider_view

    # local-max-files placeholder is 1 (D9 default) next to its input.
    lmf_start = view.index('"local-max-files"')
    lmf_snippet = view[lmf_start - 400:lmf_start + 400]
    assert 'placeholder: "1"' in lmf_snippet
    # Default matrix placeholders for task sizes (2/8/20, XL unlimited).
    for ph in ('["S", "2"]', '["M", "8"]', '["L", "20"]', '["XL", "unlimited"]'):
        assert ph in view, ph
    assert "placeholder: ph" in view

    # All-unset deletion of empty spawn-limits, local-delegation and delegation.
    assert 'delete del["spawn-limits"]' in view
    assert 'delete orch["local-delegation"]' in view
    assert "delete orch.delegation" in view

    # No provider-overrides spawn-limits editor; global only.
    assert "spawn-limits" not in provider_view
    assert "Spawn limits" not in provider_view

    # Top-level max-parallel-agents keeps no admin editor.
    assert 'orch["max-parallel-agents"]' not in view
    assert 'orch.delegation["max-parallel-agents"]' not in view

    if NODE is None:
        pytest.skip("node is not installed")

    # Unknown/provider key preservation + inherit semantics via node helpers.
    out = _run_helper(_local_routing_helpers_source(), """
const block = { mode: "allowlist", "allowed-roles": ["developer"], "custom-key": 7, "on-zero-write": "block" };
const next = updatedLocalDelegation(block, "on-zero-write", "escalate");
const cleared = updatedLocalDelegation(next, "on-zero-write", "");
const provOverrides = { Claude: { "ignore-free": true, "local-delegation": { mode: "off", keep: "yes" } } };
setProviderKey(provOverrides, "Claude", "local-delegation", cleared);
setProviderKey(provOverrides, "Claude", "local-models", [{ model: "qwen", best_for: "fast" }]);
const emptyOverrides = { Claude: { "local-delegation": { mode: "off" } } };
setProviderKey(emptyOverrides, "Claude", "local-delegation", "");
process.stdout.write(JSON.stringify({ next, cleared, provOverrides, emptyOverrides }));
""")
    data = __import__("json").loads(out)
    assert data["next"] == {
        "mode": "allowlist",
        "allowed-roles": ["developer"],
        "custom-key": 7,
        "on-zero-write": "escalate",
    }
    assert data["cleared"] == {
        "mode": "allowlist",
        "allowed-roles": ["developer"],
        "custom-key": 7,
    }
    assert data["provOverrides"]["Claude"]["ignore-free"] is True
    assert data["provOverrides"]["Claude"]["local-delegation"] == {
        "mode": "allowlist",
        "allowed-roles": ["developer"],
        "custom-key": 7,
    }
    assert data["provOverrides"]["Claude"]["local-models"] == [
        {"model": "qwen", "best_for": "fast"}
    ]
    assert "Claude" not in data["emptyOverrides"]


# --------------------------------------------------------------------------- #
# D10 runtime-instructions select and D11 spawn-limits editor                #
# --------------------------------------------------------------------------- #

def test_task_14_d10_d11_editors():
    html = _HTML_PATH.read_text(encoding="utf-8")
    view = _orchestrator_view()

    # D10: select ""/true/false available in both general and provider scopes.
    assert '["", "true", "false"]' in html
    assert "runtime-instructions" in html
    assert "runtimeInstructionsSelectValue" in html
    assert "runtimeInstructionsWriteValue" in html
    assert "resolver default true" in html
    assert "inherit global per key" in html
    assert "localDelegationField(" in view
    assert '{ scope: "general" }' in view
    assert '{ scope: "provider" }' in _provider_view()

    # D11: global Spawn limits section with classes and distinct null labels.
    assert "Spawn limits" in html
    assert "SPAWN_LIMIT_CLASSES" in html
    for class_name in _SPAWN_CLASSES:
        assert f'"{class_name}"' in html[html.index("const SPAWN_LIMIT_CLASSES"):html.index("const SPAWN_LIMIT_CLASSES") + 400], class_name
    assert "unlimited" in html
    assert "no class cap (use global ceiling)" in html
    assert "spawnLimitPlaceholder" in html
    assert "setSpawnLimit" in html
    # Global only: spawn-limits editor not constructed inside provider loop.
    assert "spawnLimitsField(" in view
    assert "spawnLimitsField(" not in _provider_view()

    if NODE is None:
        pytest.skip("node is not installed")

    out = _run_helper(_local_routing_helpers_source(), """
const loadedTrue = runtimeInstructionsSelectValue({ "runtime-instructions": true });
const loadedFalse = runtimeInstructionsSelectValue({ "runtime-instructions": false });
const loadedAbsent = runtimeInstructionsSelectValue({});
const writeTrue = runtimeInstructionsWriteValue("true");
const writeFalse = runtimeInstructionsWriteValue("false");
const writeEmpty = runtimeInstructionsWriteValue("");
const withTrue = updatedLocalDelegation({ mode: "all-workers", unknown: "keep" }, "runtime-instructions", writeTrue);
const withFalse = updatedLocalDelegation(withTrue, "runtime-instructions", writeFalse);
const inherited = updatedLocalDelegation(withFalse, "runtime-instructions", writeEmpty);
const providerRoundtrip = { Claude: { "local-delegation": { mode: "allowlist" } } };
setProviderKey(providerRoundtrip, "Claude", "local-delegation",
  updatedLocalDelegation(providerRoundtrip.Claude["local-delegation"], "runtime-instructions", writeFalse));
const providerEmpty = {};
const clearedProviderBlock = updatedLocalDelegation({}, "runtime-instructions", writeEmpty);
setProviderKey(providerEmpty, "Claude", "local-delegation",
  Object.keys(clearedProviderBlock).length > 0 ? clearedProviderBlock : "");

let spawn = { local: { "max-parallel": 2, "keep": "x" }, "custom-class": { "max-parallel": 5 } };
spawn = setSpawnLimit(spawn, "free", "max-parallel", "3", false);
spawn = setSpawnLimit(spawn, "free", "max-total", "", true);
spawn = setSpawnLimit(spawn, "local", "max-parallel", "", false);
spawn = setSpawnLimit(spawn, "nano", "max-total", "2", true); // checkbox wins/ignored input
const allUnset = setSpawnLimit(setSpawnLimit({}, "local", "max-total", "", false), "local", "max-parallel", "", false);
const placeholders = {};
for (const c of SPAWN_LIMIT_CLASSES) {
  placeholders[c] = {
    "max-parallel": spawnLimitPlaceholder(c, "max-parallel"),
    "max-total": spawnLimitPlaceholder(c, "max-total"),
  };
}
process.stdout.write(JSON.stringify({
  loadedTrue, loadedFalse, loadedAbsent,
  writeTrue, writeFalse, writeEmptyIsUndefined: writeEmpty === undefined,
  withTrue, withFalse, inherited, providerRoundtrip, providerEmpty,
  spawn, allUnset, placeholders,
  encodeEmptyUndefined: encodeSpawnLimit("", false) === undefined,
  encodeNull: encodeSpawnLimit("9", true),
  encodeInt: encodeSpawnLimit("4", false),
}));
""")
    data = __import__("json").loads(out)

    # D10 load mapping and JSON-boolean writes.
    assert data["loadedTrue"] == "true"
    assert data["loadedFalse"] == "false"
    assert data["loadedAbsent"] == ""
    assert data["writeTrue"] is True
    assert data["writeFalse"] is False
    assert data["writeEmptyIsUndefined"] is True
    assert data["withTrue"] == {
        "mode": "all-workers",
        "unknown": "keep",
        "runtime-instructions": True,
    }
    assert data["withFalse"]["runtime-instructions"] is False
    assert data["inherited"] == {"mode": "all-workers", "unknown": "keep"}
    assert data["providerRoundtrip"]["Claude"]["local-delegation"] == {
        "mode": "allowlist",
        "runtime-instructions": False,
    }
    assert "Claude" not in data["providerEmpty"]

    # D11 three-state encoding: omitted, integer, explicit null.
    assert data["encodeEmptyUndefined"] is True
    assert data["encodeInt"] == 4
    assert data["encodeNull"] is None
    assert data["spawn"] == {
        "local": {"keep": "x"},
        "free": {"max-parallel": 3, "max-total": None},
        "nano": {"max-total": None},
        "custom-class": {"max-parallel": 5},
    }
    assert data["allUnset"] == {}
    assert data["placeholders"]["local"] == {"max-parallel": "1", "max-total": "1"}
    assert data["placeholders"]["preferred"] == {"max-parallel": "3", "max-total": "4"}
    assert data["placeholders"]["free"] == {"max-parallel": "4", "max-total": "unlimited"}
    assert data["placeholders"]["max"] == {"max-parallel": "1", "max-total": "1"}
    assert data["placeholders"]["ultra"] == {"max-parallel": "1", "max-total": "1"}


def test_collector_editor_handles_local_models_entries():
    """Provider local-models reuses collectorEditorField encoding/decoding."""
    provider_view = _provider_view()
    start = provider_view.index('"Local models"')
    snippet = provider_view[start:start + 400]
    assert 'provEntry["local-models"]' in snippet
    assert 'set("local-models", entries.length ? entries : "")' in snippet
    assert "best_for" in snippet
    assert "120" in snippet


def test_provider_local_delegation_uses_inherit_helper_only():
    """Provider scope writes explicit non-empty keys; empty selection inherits."""
    provider_view = _provider_view()
    start = provider_view.index('"local-delegation"')
    snippet = provider_view[max(0, start - 400):start + 500]
    assert "localDelegationField(" in snippet
    assert 'set("local-delegation"' in snippet
    assert '{ scope: "provider" }' in snippet


def test_d11_view_has_no_provider_spawn_limits_and_no_top_level_max_parallel_editor():
    view = _orchestrator_view()
    provider_view = _provider_view()
    assert "spawn-limits" not in provider_view
    assert 'orch["max-parallel-agents"]' not in view
    assert 'data-delegation-key="max-parallel-agents"' not in view
    # Delegation panel contains the global Spawn limits editor.
    del_start = view.index("Delegation")
    del_snippet = view[del_start:]
    assert "spawnLimitsField(" in del_snippet
    assert 'delete del["spawn-limits"]' in del_snippet
