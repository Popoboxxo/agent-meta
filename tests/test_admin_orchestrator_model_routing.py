"""OMR-14: Admin-UI and server guard for orchestrator model routing.

Covers AC-17 (SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07, IC-10):

* the Admin-UI provider-override editor preserves every other key when a
  provider *mode* is reset to "(inherit default)" and deletes the entry only
  when it became empty (hazard fix, R7),
* the server guard ``_guard_orchestrator_model_routing_write`` rejects the
  IC-5 hard conflicts with ``ValueError`` (HTTP 400) before any disk write,
* the new orchestrator fields (pin, routing mode, ignore flags,
  ``allow-free-for-security``, collectors, ``model-literal-overrides``)
  survive a save/read round trip.

No network access; the JS helper tests run under ``node`` and skip when it is
not installed.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ADMIN_SERVER_PATH = _PROJECT_ROOT / "scripts" / "admin-server.py"
_HTML_PATH = _PROJECT_ROOT / "docs" / "ui" / "admin-ui.html"
sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))

NODE = shutil.which("node")


def _load_admin_server():
    spec = importlib.util.spec_from_file_location(
        "admin_server_orchestrator_model_routing", _ADMIN_SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_orchestrator_model_routing"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()


def _make_handler(root: Path):
    (root / ".meta-config").mkdir(parents=True, exist_ok=True)
    handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
    # Framework assets (ai-providers.yaml, role-defaults.yaml) live in the repo
    # root; only project.yaml is redirected to the throw-away root.
    admin_server.AdminRequestHandler.root = _PROJECT_ROOT
    admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
        root, mode="project_admin")
    captured: dict = {}
    handler._send_json = lambda payload, status=200: captured.update(
        payload=payload, status=status)
    return handler, captured


def _put_section(handler, section, data) -> None:
    handler._read_body = lambda: {"section": section, "data": data}
    handler._write_project_section()


# --------------------------------------------------------------------------- #
# Admin-UI hazard fix (R7): mode reset keeps the other provider keys          #
# --------------------------------------------------------------------------- #

def _helper_source(name: str) -> str:
    html = _HTML_PATH.read_text(encoding="utf-8")
    start = html.index(f"function {name}(")
    end = html.index("\n}\n", start) + len("\n}\n")
    return html[start:end]


def _orchestrator_view() -> str:
    html = _HTML_PATH.read_text(encoding="utf-8")
    start = html.index("async function viewProjectOrchestrator()")
    end = html.index("/* --------------------------- Repo Containment", start)
    return html[start:end]


def _run_helper(source: str, script: str) -> str:
    proc = subprocess.run(
        [NODE, "-e", source + "\n" + script],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_mode_reset_preserves_other_provider_keys():
    out = _run_helper(_helper_source("setProviderKey"), """
const provOverrides = { Claude: { mode: "strict", model: "balanced", "ignore-free": true } };
setProviderKey(provOverrides, "Claude", "mode", "");
process.stdout.write(JSON.stringify(provOverrides));
""")
    assert json.loads(out)["Claude"] == {"model": "balanced", "ignore-free": True}


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_empty_provider_entry_deleted():
    out = _run_helper(_helper_source("setProviderKey"), """
const provOverrides = { Claude: { mode: "strict" } };
setProviderKey(provOverrides, "Claude", "mode", "");
process.stdout.write(JSON.stringify(provOverrides));
""")
    assert json.loads(out) == {}


def _view_between(start_marker: str, end_marker: str) -> str:
    html = _HTML_PATH.read_text(encoding="utf-8")
    start = html.index(start_marker)
    return html[start:html.index(end_marker, start)]


def test_orchestrator_mode_reset_routes_through_set_provider_key():
    """R7 wiring (finding #1, #1501): the mode select never drops the entry.

    Guarding only the helper would not catch a re-introduced inline
    ``delete provOverrides[prov]`` in the view.
    """
    view = _orchestrator_view()
    assert "setProviderKey(provOverrides, prov, key, value)" in view
    assert "delete provOverrides[prov]" not in view


def test_other_provider_override_views_reuse_set_provider_key():
    """Same hazard class as finding #1 (#1501) in the remaining editors.

    Repo containment and subagent permissions reset through the shared helper,
    so a provider entry is dropped only once it became empty.
    """
    views = {
        "repo containment": _view_between(
            "async function viewProjectRepoContainment()",
            "/* -------------------------------- Artifacts"),
        "subagent permissions": _view_between(
            "async function viewProjectSubagentPermissions()",
            "/* --------------------------------- Git"),
    }
    for name, view in views.items():
        assert "setProviderKey(provOverrides, prov," in view, name
        assert "delete provOverrides[prov]" not in view, name
    # The wholesale delete lives in exactly one place: the shared helper.
    assert _HTML_PATH.read_text(encoding="utf-8").count(
        "delete provOverrides[prov]") == 1


# --------------------------------------------------------------------------- #
# Server guard: same hard conflicts as IC-5, before any write                 #
# --------------------------------------------------------------------------- #

def test_guard_rejects_decides_with_inherit(tmp_path: Path):
    handler, _ = _make_handler(tmp_path)
    handler.config_manager.write("project", {
        "model-inherit-main-chat": {"Claude": True},
    })
    existing = handler.config_manager.read("project")
    with pytest.raises(ValueError, match="inherit-conflict"):
        handler._guard_orchestrator_model_routing_write(
            "orchestrator", {"model-routing": "orchestrator-decides"}, existing)
    # The orchestrator-scoped provider-overrides write is guarded too.
    with pytest.raises(ValueError, match="inherit-conflict"):
        handler._guard_orchestrator_model_routing_write(
            "provider-overrides",
            {"Claude": {"model-routing": "orchestrator-decides"}}, existing)
    # Full-document saves run through the same guard.
    with pytest.raises(ValueError, match="inherit-conflict"):
        handler._validate_project_document(
            {"orchestrator": {"model-routing": "orchestrator-decides"}}, existing)


def test_guard_rejects_empty_pool(tmp_path: Path):
    handler, _ = _make_handler(tmp_path)
    handler.config_manager.write("project", {})
    existing = handler.config_manager.read("project")
    bad = {
        "model-routing": "orchestrator-decides",
        "ignore-tiers": True,
        "ignore-free": True,
        "ignore-preferred": True,
    }
    with pytest.raises(ValueError, match="empty-pool"):
        handler._guard_orchestrator_model_routing_write("orchestrator", bad, existing)
    with pytest.raises(ValueError, match="empty-pool"):
        handler._guard_orchestrator_model_routing_write(
            "provider-overrides",
            {"Claude": {
                "model-routing": "orchestrator-decides",
                "ignore-tiers": True,
                "ignore-free": True,
                "ignore-preferred": True,
            }},
            existing)
    with pytest.raises(ValueError, match="empty-pool"):
        handler._validate_project_document({"orchestrator": bad}, existing)


# --------------------------------------------------------------------------- #
# New fields are savable through the partial-section route                     #
# --------------------------------------------------------------------------- #

def test_orchestrator_fields_roundtrip(tmp_path: Path):
    handler, _ = _make_handler(tmp_path)
    handler.config_manager.write("project", {})
    data = {
        "model": "balanced",
        "model-routing": "static",
        "ignore-tiers": False,
        "ignore-free": True,
        "ignore-preferred": True,
        "allow-free-for-security": True,
        "provider-overrides": {
            "Claude": {
                "model-routing": "static",
                "free-models": [
                    {"model": "claude-haiku-5-5", "best_for": "Routine tasks"},
                ],
                "preferred-models": ["claude-opus-5-5"],
                "model-literal-overrides": {"developer": "pro"},
            },
        },
    }
    _put_section(handler, "orchestrator", data)
    assert handler.config_manager.read("project")["orchestrator"] == data

    # The Admin UI exposes the same fields (IC-10) so they can be edited.
    view = _orchestrator_view()
    for token in (
        '"model"', '"model-routing"', '"ignore-tiers"', '"ignore-free"',
        '"ignore-preferred"', '"allow-free-for-security"',
        '"free-models"', '"preferred-models"', '"model-literal-overrides"',
    ):
        assert token in view, token
