"""Task-7: Admin server pre-write guard for the model source allowlist (IC-6, AC 20).

The guard ``_guard_orchestrator_model_routing_write`` must reuse the exact CLI
load-time validator (``_validate_model_routing``) so the Admin API rejects
invalid allowlist candidates with HTTP 400 and the identical ``allowed-sources.*``
code/message before any backup or disk write, leaving ``project.yaml``
byte-unchanged. A valid provider allowlist write succeeds and persists.
"""
from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import json
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ADMIN_SERVER_PATH = _PROJECT_ROOT / "scripts" / "admin-server.py"
_SCRIPTS_DIR = str(_PROJECT_ROOT / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)


def _load_admin_server():
    spec = importlib.util.spec_from_file_location(
        "admin_server_model_source_allowlist_guard", _ADMIN_SERVER_PATH
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_model_source_allowlist_guard"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()

from lib.config import _validate_config  # noqa: E402
from lib.errors import SyncError  # noqa: E402


# --------------------------------------------------------------------------- #
# Helpers                                                                     #
# --------------------------------------------------------------------------- #


def _make_handler(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    existing: dict | None = None,
    *,
    name: str = "case",
):
    """Bare handler with project.yaml seeded in a fresh temp root."""
    root = tmp_path / name
    cfg_dir = root / ".meta-config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    cfg = cfg_dir / "project.yaml"
    cfg.write_text(
        yaml.safe_dump(existing if existing is not None else {}, sort_keys=False),
        encoding="utf-8",
    )
    cls = admin_server.AdminRequestHandler
    monkeypatch.setattr(cls, "root", _PROJECT_ROOT, raising=False)
    monkeypatch.setattr(
        cls,
        "config_manager",
        admin_server.ConfigManager(root, mode="project_admin"),
        raising=False,
    )
    monkeypatch.setattr(cls, "mode", "project_admin", raising=False)
    handler = cls.__new__(cls)
    handler._send_json = lambda payload, status=200, **kwargs: None
    return handler, cfg


def _http_request(handler: Any, method: str, path: str, body: Any = None) -> dict:
    """Drive do_PUT/do_POST without sockets; returns the captured reply."""
    captured: dict = {}
    handler.path = path
    handler._check_token = lambda: None
    handler._check_origin = lambda: None
    handler._send_json = lambda payload, status=200, **kwargs: captured.update(
        payload=payload, status=status
    )
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    handler.headers = {"Content-Length": str(len(raw))}
    handler.rfile = io.BytesIO(raw)
    getattr(handler, method)()
    return captured


def _section_put(handler: Any, section: str, data: Any) -> dict:
    return _http_request(
        handler,
        "do_PUT",
        "/api/config/project/section",
        {"section": section, "data": data},
    )


def _candidate_for_section(existing: dict, section: str, data: Any) -> dict:
    base = copy.deepcopy(existing) if isinstance(existing, dict) else {}
    if section == "orchestrator":
        base["orchestrator"] = copy.deepcopy(data)
    else:
        orch = base.get("orchestrator")
        orch = copy.deepcopy(orch) if isinstance(orch, dict) else {}
        orch["provider-overrides"] = copy.deepcopy(data)
        base["orchestrator"] = orch
    return base


def _cli_error_detail(candidate: dict) -> str:
    """Run the CLI load-time validator and return its detail (IC-3 parity)."""
    captured = io.StringIO()
    try:
        with contextlib.redirect_stderr(captured):
            _validate_config(copy.deepcopy(candidate), Path("project.yaml"))
    except SystemExit as exc:
        assert exc.code == 1
        detail = captured.getvalue().strip().replace("ERROR: project.yaml: ", "")
    except SyncError as exc:
        detail = str(exc).strip()
    else:
        pytest.fail("expected load-time validation to reject the candidate")
    assert detail
    return detail


def _assert_rejected_via_http(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    name: str,
    existing: dict,
    section: str,
    data: Any,
    expected_code: str,
) -> None:
    handler, cfg = _make_handler(tmp_path, monkeypatch, existing, name=name)
    before = cfg.read_bytes()
    candidate = _candidate_for_section(existing, section, data)
    expected = _cli_error_detail(candidate)
    assert expected.startswith(expected_code + ":")

    reply = _section_put(handler, section, data)

    assert reply["status"] == 400, reply
    assert reply["payload"]["error"] == "bad_request"
    assert reply["payload"]["detail"] == "invalid 'orchestrator': " + expected
    assert cfg.read_bytes() == before
    assert list(cfg.parent.glob("*.bak*")) == []


# --------------------------------------------------------------------------- #
# AC 20 — invalid allowlist writes yield HTTP 400, valid provider write passes #
# --------------------------------------------------------------------------- #


def test_allowed_sources_rejected_writes_keep_project_yaml_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Invalid allowlist shapes/flags/conflicts yield HTTP 400 with CLI parity."""
    cases = [
        (
            "empty-list",
            {},
            "orchestrator",
            {"allowed-sources": []},
            "allowed-sources.empty",
        ),
        (
            "unknown-token",
            {},
            "orchestrator",
            {"allowed-sources": ["paid"]},
            "allowed-sources.unknown-source",
        ),
        (
            "non-list",
            {},
            "orchestrator",
            {"allowed-sources": "local"},
            "allowed-sources.invalid",
        ),
        (
            "duplicate-entry",
            {},
            "orchestrator",
            {"allowed-sources": ["local", "local"]},
            "allowed-sources.invalid",
        ),
        (
            "non-bool-flag-global",
            {},
            "orchestrator",
            {"allowed-sources": ["local"], "apply-to-orchestrator": "true"},
            "allowed-sources.flag-type",
        ),
        (
            "provider-empty-list",
            {},
            "orchestrator",
            {"provider-overrides": {"Claude": {"allowed-sources": []}}},
            "allowed-sources.empty",
        ),
        (
            "provider-unknown-token",
            {},
            "orchestrator",
            {"provider-overrides": {"Claude": {"allowed-sources": ["cloud"]}}},
            "allowed-sources.unknown-source",
        ),
        (
            "provider-non-list",
            {},
            "orchestrator",
            {"provider-overrides": {"Claude": {"allowed-sources": ["local", 7]}}},
            "allowed-sources.invalid",
        ),
        (
            "provider-non-bool-flag",
            {},
            "orchestrator",
            {"provider-overrides": {"Claude": {"apply-to-orchestrator": 1}}},
            "allowed-sources.flag-type",
        ),
        (
            "global-ignore-conflict",
            {},
            "orchestrator",
            {"allowed-sources": ["local"], "ignore-free": True},
            "allowed-sources.ignore-conflict",
        ),
        (
            "provider-ignore-conflict",
            {},
            "orchestrator",
            {
                "provider-overrides": {
                    "Claude": {
                        "allowed-sources": ["local"],
                        "ignore-free": True,
                    }
                }
            },
            "allowed-sources.ignore-conflict",
        ),
    ]
    for name, existing, section, data, code in cases:
        _assert_rejected_via_http(
            tmp_path,
            monkeypatch,
            name=name,
            existing=existing,
            section=section,
            data=data,
            expected_code=code,
        )


def test_provider_overrides_guard_rejects_with_value_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The provider-overrides guard path yields ValueError with CLI parity."""
    existing: dict = {}
    handler, _ = _make_handler(
        tmp_path, monkeypatch, existing, name="provider-overrides-guard"
    )
    data = {"Claude": {"allowed-sources": ["paid"]}}
    candidate = _candidate_for_section(existing, "provider-overrides", data)
    expected = _cli_error_detail(candidate)
    assert expected.startswith("allowed-sources.unknown-source:")

    with pytest.raises(ValueError) as excinfo:
        handler._guard_orchestrator_model_routing_write(
            "provider-overrides", data, existing
        )
    assert str(excinfo.value) == "invalid 'orchestrator': " + expected


def test_valid_provider_allowlist_write_succeeds_and_persists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A valid provider allowed-sources write is accepted and persists."""
    handler, _cfg = _make_handler(
        tmp_path, monkeypatch, {}, name="valid-provider-allowlist"
    )
    # A non-empty local pool keeps local-only resolvable (no empty-pool error).
    data = {
        "provider-overrides": {
            "Claude": {
                "allowed-sources": ["local"],
                "local-models": ["claude-local-1"],
                "allow-local-for-security": True,
            }
        }
    }
    reply = _section_put(handler, "orchestrator", data)
    assert reply["status"] == 200, reply
    persisted = handler.config_manager.read("project")
    assert persisted["orchestrator"] == data


def test_valid_global_allowlist_and_flag_write_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A valid global allowlist plus apply-to-orchestrator write persists."""
    handler, _cfg = _make_handler(tmp_path, monkeypatch, {}, name="valid-global-allowlist")
    data = {"allowed-sources": ["tiers"], "apply-to-orchestrator": True}
    reply = _section_put(handler, "orchestrator", data)
    assert reply["status"] == 200, reply
    persisted = handler.config_manager.read("project")
    assert persisted["orchestrator"] == data
