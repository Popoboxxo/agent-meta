"""Task task-15: Admin server pre-write guard for local, delegation, D10/D11.

Covers SPEC-local-model-routing IC-7 / IC-3 and AC 39, 40, 60, 68, 76, 83, 93.

The guard ``_guard_orchestrator_model_routing_write`` must reuse the exact CLI
load-time validators (``_validate_model_routing``, ``_validate_delegation``,
``_validate_max_parallel_agents``) so the Admin API rejects invalid candidate
configs with HTTP 400 and the identical IC-3 code/message, before any backup or
disk write. Explicit ``null`` values (including top-level
``max-parallel-agents: null``) stay valid. The JSON-schema gate remains the
structural gate for new keys.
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
        "admin_server_local_model_routing_guard", _ADMIN_SERVER_PATH
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_local_model_routing_guard"] = module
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
    """Run the CLI load-time validator and return its detail (IC-3 parity).

    Delegation/routing validators still use the collect-and-exit SystemExit
    channel; the max-parallel-agents validator raises a catchable SyncError
    instead of a deep SystemExit (PR #1774 cluster D). Both yield the same
    ``code: message`` detail the admin guard translates to HTTP 400.
    """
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
# AC 39 / AC 40 / AC 60 — local routing and delegation writes                  #
# --------------------------------------------------------------------------- #


def test_task_15_admin_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Invalid local/delegation writes yield HTTP 400 with CLI parity (AC 39/40)."""
    cases = [
        (
            "override-conflict",
            {"model-override-all": {"Claude": True}},
            "orchestrator",
            {"provider-overrides": {"Claude": {"local-workers": True}}},
            "local-workers.override-all-conflict",
        ),
        (
            "local-delegation-unresolved",
            {},
            "orchestrator",
            {
                "provider-overrides": {
                    "Claude": {
                        "local-delegation": {
                            "mode": "allowlist",
                            "allowed-roles": ["developer"],
                        }
                    }
                }
            },
            "local-delegation.unresolved",
        ),
        (
            "task-sizes-non-monotone",
            {},
            "orchestrator",
            {"delegation": {"task-sizes": {"S": 10, "M": 8}}},
            "delegation.task-sizes.non-monotone",
        ),
        (
            "collector-duplicate",
            {},
            "orchestrator",
            {
                "provider-overrides": {
                    "Claude": {
                        "free-models": ["claude-opus-5-5"],
                        "local-models": ["claude-opus-5-5"],
                    }
                }
            },
            "model-collector.duplicate",
        ),
        (
            "on-zero-write-invalid",
            {},
            "orchestrator",
            {
                "provider-overrides": {
                    "Claude": {
                        "local-delegation": {"on-zero-write": "bogus"}
                    }
                }
            },
            "local-delegation.on-zero-write-invalid",
        ),
        (
            "local-delegation-malformed",
            {},
            "orchestrator",
            {"local-delegation": "not-a-mapping"},
            "local-delegation.invalid",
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


def test_task_15_provider_overrides_section_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The provider-overrides guard path yields ValueError with CLI parity."""
    existing = {}
    handler, _ = _make_handler(
        tmp_path, monkeypatch, existing, name="provider-overrides-guard"
    )
    data = {
        "Claude": {
            "local-delegation": {
                "mode": "allowlist",
                "allowed-roles": ["developer"],
            }
        }
    }
    candidate = _candidate_for_section(existing, "provider-overrides", data)
    expected = _cli_error_detail(candidate)
    assert expected.startswith("local-delegation.unresolved:")

    with pytest.raises(ValueError) as excinfo:
        handler._guard_orchestrator_model_routing_write(
            "provider-overrides", data, existing
        )
    assert str(excinfo.value) == "invalid 'orchestrator': " + expected


def test_task_15_full_document_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Full-document saves run the delegation validator before any write."""
    existing = {"orchestrator": {"delegation": {"max_depth": 10}}}
    handler, cfg = _make_handler(
        tmp_path, monkeypatch, existing, name="full-document"
    )
    before = cfg.read_bytes()
    body = {
        "orchestrator": {
            "delegation": {"task-sizes": {"S": 10, "M": 8}},
        }
    }
    merged = copy.deepcopy(existing)
    merged["orchestrator"] = copy.deepcopy(body["orchestrator"])
    expected = _cli_error_detail(merged)
    assert expected.startswith("delegation.task-sizes.non-monotone:")

    reply = _http_request(handler, "do_PUT", "/api/config/project", body)

    assert reply["status"] == 400, reply
    assert reply["payload"]["detail"] == "invalid 'orchestrator': " + expected
    assert cfg.read_bytes() == before
    assert list(cfg.parent.glob("*.bak*")) == []


# --------------------------------------------------------------------------- #
# AC 68 / AC 76 / AC 83 / AC 93 — D10 and D11 guard parity                    #
# --------------------------------------------------------------------------- #


def test_task_15_d10_d11_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D10 runtime-instructions and D11 spawn-limit/max-parallel guard parity."""
    rejected = [
        (
            "d10-global-string",
            {},
            "orchestrator",
            {"local-delegation": {"runtime-instructions": "true"}},
            "local-delegation.runtime-instructions-invalid",
        ),
        (
            "d10-provider-null",
            {},
            "orchestrator",
            {
                "provider-overrides": {
                    "Claude": {
                        "local-delegation": {"runtime-instructions": None}
                    }
                }
            },
            "local-delegation.runtime-instructions-invalid",
        ),
        (
            "d11-spawn-limits-unknown-class",
            {},
            "orchestrator",
            {"delegation": {"spawn-limits": {"bogus": {"max-parallel": 1}}}},
            "delegation.spawn-limits.invalid",
        ),
        (
            "d11-spawn-limits-max-parallel",
            {},
            "orchestrator",
            {"delegation": {"spawn-limits": {"local": {"max-parallel": 0}}}},
            "delegation.spawn-limits.max-parallel-invalid",
        ),
        (
            "d11-spawn-limits-max-total",
            {},
            "orchestrator",
            {
                "delegation": {
                    "spawn-limits": {"local": {"max-total": "unlimited"}}
                }
            },
            "delegation.spawn-limits.max-total-invalid",
        ),
        (
            "d11-max-parallel-agents-range",
            {"max-parallel-agents": 99},
            "orchestrator",
            {"delegation": {"local-max-files": 1}},
            "max-parallel-agents.invalid",
        ),
        (
            "d11-max-parallel-agents-bool",
            {"max-parallel-agents": True},
            "orchestrator",
            {"delegation": {"local-max-files": 1}},
            "max-parallel-agents.invalid",
        ),
    ]
    for name, existing, section, data, code in rejected:
        _assert_rejected_via_http(
            tmp_path,
            monkeypatch,
            name=name,
            existing=existing,
            section=section,
            data=data,
            expected_code=code,
        )

    # Explicit null spawn-limits values (max-parallel/max-total) are accepted.
    handler, cfg = _make_handler(tmp_path, monkeypatch, {}, name="d11-null-accepted")
    data = {
        "delegation": {
            "spawn-limits": {
                "local": {"max-parallel": None, "max-total": 2},
                "nano": {"max-parallel": 4, "max-total": None},
            }
        }
    }
    reply = _section_put(handler, "orchestrator", data)
    assert reply["status"] == 200, reply
    assert handler.config_manager.read("project")["orchestrator"] == data

    # Explicit top-level max-parallel-agents: null is accepted defensively,
    # even on the un-normalized candidate handed to the guard.
    handler, cfg = _make_handler(
        tmp_path,
        monkeypatch,
        {"max-parallel-agents": None},
        name="d11-top-level-null-accepted",
    )
    handler._guard_orchestrator_model_routing_write(
        "orchestrator",
        {"delegation": {"local-max-files": 1}},
        {"max-parallel-agents": None},
    )
    reply = _section_put(
        handler, "orchestrator", {"delegation": {"local-max-files": 1}}
    )
    assert reply["status"] == 200, reply
    persisted = handler.config_manager.read("project")
    assert persisted["max-parallel-agents"] is None
    assert persisted["orchestrator"] == {"delegation": {"local-max-files": 1}}

    # Valid boolean runtime-instructions values are accepted (global + provider).
    handler, cfg = _make_handler(tmp_path, monkeypatch, {}, name="d10-boolean-accepted")
    combined = {
        "local-delegation": {"runtime-instructions": False},
        "provider-overrides": {
            "Claude": {"local-delegation": {"runtime-instructions": True}}
        },
    }
    reply = _section_put(handler, "orchestrator", combined)
    assert reply["status"] == 200, reply
    persisted = handler.config_manager.read("project")
    assert persisted["orchestrator"] == combined


def test_task_15_schema_gate_remains_structural(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The schema remains the structural gate for new keys (AC 40)."""
    handler, cfg = _make_handler(tmp_path, monkeypatch, {}, name="schema-gate")
    before = cfg.read_bytes()
    # Wrong container type for a new key that the hard validators ignore on
    # purpose (wrong collector container types are left to schema validation).
    reply = _section_put(
        handler,
        "orchestrator",
        {"provider-overrides": {"Claude": {"local-models": "not-a-list"}}},
    )
    assert reply["status"] == 400, reply
    assert "invalid 'orchestrator'" in reply["payload"]["detail"]
    assert cfg.read_bytes() == before
    assert list(cfg.parent.glob("*.bak*")) == []
