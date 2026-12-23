"""Regression tests for issues #1681 and #1685.

#1681 — admin config write API validates candidate project sections against
``config/project-config.schema.json`` before any backup/write; provider-options
non-dict rejected; ``resolve_dod_preset_name`` rejects non-string presets.

#1685 — ``project_admin`` mode refuses pipeline/role-defaults writes (HTTP 403)
and ``RoleDefaultsEditor`` enforces the framework-config/root guard; UI and
admin-ui skill describe the actual write target.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
_ADMIN_SERVER_PATH = REPO_ROOT / "scripts" / "admin-server.py"
_SCRIPTS_DIR = str(REPO_ROOT / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)


def _load_admin_server():
    spec = importlib.util.spec_from_file_location(
        "admin_server_issue_1681_1685", _ADMIN_SERVER_PATH
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_issue_1681_1685"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()


# --------------------------------------------------------------------------- #
# Helpers                                                                     #
# --------------------------------------------------------------------------- #


def _make_handler(
    monkeypatch: pytest.MonkeyPatch,
    project_root: Path,
    *,
    framework_root: Path | None = None,
    mode: str = "project_admin",
):
    """Bare handler with framework assets at ``framework_root`` and project
    config redirected to ``project_root`` (same seam as routing tests)."""
    cls = admin_server.AdminRequestHandler
    monkeypatch.setattr(cls, "root", framework_root or REPO_ROOT, raising=False)
    monkeypatch.setattr(
        cls, "config_manager", admin_server.ConfigManager(project_root, mode=mode),
        raising=False,
    )
    monkeypatch.setattr(cls, "mode", mode, raising=False)
    handler = cls.__new__(cls)
    handler._send_json = lambda payload, status=200, **kwargs: None
    return handler


def _http_request(handler: Any, method: str, path: str, body: Any = None) -> dict:
    """Drive do_GET/do_PUT/do_DELETE without sockets; returns captured reply."""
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


def _seed_project(project_root: Path) -> Path:
    cfg_dir = project_root / ".meta-config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    cfg = cfg_dir / "project.yaml"
    cfg.write_text(
        "project:\n  name: demo\n  prefix: dm\n  short: demo\n", encoding="utf-8"
    )
    return cfg


# --------------------------------------------------------------------------- #
# Issue #1681 — schema validation of project section writes                  #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("bad_value", [{"x": 1}, ["x"], 3])
def test_put_dod_preset_wrong_type_returns_400_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad_value: Any
) -> None:
    cfg = _seed_project(tmp_path)
    before = cfg.read_bytes()
    handler = _make_handler(monkeypatch, tmp_path)
    reply = _http_request(
        handler,
        "do_PUT",
        "/api/config/project/section",
        {"section": "dod-preset", "data": bad_value},
    )
    assert reply["status"] == 400
    assert cfg.read_bytes() == before
    assert list((tmp_path / ".meta-config").glob("*.bak*")) == []


def test_put_provider_options_string_returns_400_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = _seed_project(tmp_path)
    before = cfg.read_bytes()
    handler = _make_handler(monkeypatch, tmp_path)
    reply = _http_request(
        handler,
        "do_PUT",
        "/api/config/project/section",
        {"section": "provider-options", "data": "bad"},
    )
    assert reply["status"] == 400
    assert cfg.read_bytes() == before
    assert list((tmp_path / ".meta-config").glob("*.bak*")) == []


def test_validate_project_provider_options_non_dict_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    handler = _make_handler(monkeypatch, tmp_path)
    with pytest.raises(ValueError, match="provider-options"):
        handler._validate_project_provider_options("bad")
    with pytest.raises(ValueError, match="provider-options"):
        handler._validate_project_provider_options(None)


def _wrong_typed_payload(section: str, schema: dict) -> Any:
    sub = (schema.get("properties") or {}).get(section)
    if isinstance(sub, dict):
        expected = sub.get("type")
        if expected is None:
            # oneOf-only sections (e.g. plugins: array | object)
            return "wrong-type"
        names = [expected] if isinstance(expected, str) else list(expected)
        for name in names:
            if name == "string":
                return 123
            if name in ("object", "array", "boolean", "integer", "number"):
                return "wrong-type"
    # runtime-only sections without a schema property
    runtime_wrong = {
        "agent-prompts": "wrong-type",
        "backup": "wrong-type",
        "environments": "wrong-type",
        "rules-preset": 123,
        "skills-registry": "wrong-type",
        "steps-overrides": "wrong-type",
        "submodule-protection": 123,
    }
    return runtime_wrong.get(section, "wrong-type")


@pytest.mark.parametrize("section", sorted(admin_server.PROJECT_WRITABLE_SECTIONS))
def test_all_writable_sections_reject_wrong_type_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, section: str
) -> None:
    schema = json.loads(
        (REPO_ROOT / "config" / "project-config.schema.json").read_text(
            encoding="utf-8"
        )
    )
    cfg = _seed_project(tmp_path)
    before = cfg.read_bytes()
    handler = _make_handler(monkeypatch, tmp_path)
    handler._read_body = lambda: {
        "section": section,
        "data": _wrong_typed_payload(section, schema),
    }
    with pytest.raises(ValueError):
        handler._write_project_section()
    assert cfg.read_bytes() == before
    assert list((tmp_path / ".meta-config").glob("*.bak*")) == []


def test_valid_writes_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = _seed_project(tmp_path)
    handler = _make_handler(monkeypatch, tmp_path)
    handler._read_body = lambda: {"section": "dod-preset", "data": "standard"}
    handler._write_project_section()
    assert "dod-preset: standard" in cfg.read_text(encoding="utf-8")
    handler._read_body = lambda: {
        "section": "provider-options",
        "data": {"Claude": {"frontmatter-keep-fields": ["name"]}},
    }
    handler._write_project_section()
    persisted = handler.config_manager.read("project")
    assert persisted["provider-options"] == {
        "Claude": {"frontmatter-keep-fields": ["name"]}
    }


def test_full_document_put_rejects_wrong_typed_section(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = _seed_project(tmp_path)
    before = cfg.read_bytes()
    handler = _make_handler(monkeypatch, tmp_path)
    handler._read_body = lambda: {"dod-preset": {"x": 1}}
    with pytest.raises(ValueError):
        handler._route_put_config("project")
    assert cfg.read_bytes() == before


@pytest.mark.parametrize("bad_value", [{"x": 1}, ["x"], 3])
def test_resolve_dod_preset_name_rejects_non_string(
    bad_value: Any,
) -> None:
    from lib.dod import resolve_dod_preset_name
    from lib.io import SyncConfigError

    with pytest.raises(SyncConfigError, match="dod-preset"):
        resolve_dod_preset_name({"dod-preset": bad_value}, REPO_ROOT)


def test_sync_validate_with_bad_dod_preset_prints_config_error_no_traceback(
    tmp_path: Path,
) -> None:
    config_dir = tmp_path / ".meta-config"
    config_dir.mkdir(parents=True)
    scenario = (
        REPO_ROOT / "tests" / "scenarios" / "configs" / "01-minimal-claude.project.yaml"
    )
    text = scenario.read_text(encoding="utf-8").replace(
        "dod-preset: rapid-prototyping", "dod-preset:\n  x: 1"
    )
    (config_dir / "project.yaml").write_text(text, encoding="utf-8")
    env = os.environ.copy()
    (tmp_path / "tmp").mkdir()
    env["TMPDIR"] = str(tmp_path / "tmp")
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "sync.py"), "--validate"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert "Invalid dod-preset" in output
    assert "Traceback" not in output


def test_validate_schema_node_resolves_nested_refs() -> None:
    schema = json.loads(
        (REPO_ROOT / "config" / "project-config.schema.json").read_text(
            encoding="utf-8"
        )
    )
    issue_errors = admin_server._validate_schema_node(
        {"taxonomy": {"type": 123}},
        schema["properties"]["issue-conventions"],
        schema,
        "issue-conventions",
    )
    assert issue_errors
    artifact_errors = admin_server._validate_schema_node(
        {"classes": {"specs": {"path": 123}}},
        schema["properties"]["artifact-locations"],
        schema,
        "artifact-locations",
    )
    assert artifact_errors
    enum_errors = admin_server._validate_schema_node(
        {"classes": {"specs": {"mode": "bogus"}}},
        schema["properties"]["artifact-locations"],
        schema,
        "artifact-locations",
    )
    assert enum_errors


def test_put_nested_invalid_issue_conventions_returns_400_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = _seed_project(tmp_path)
    before = cfg.read_bytes()
    handler = _make_handler(monkeypatch, tmp_path)
    handler._read_body = lambda: {
        "section": "issue-conventions",
        "data": {"taxonomy": {"type": 123}},
    }
    with pytest.raises(ValueError):
        handler._write_project_section()
    assert cfg.read_bytes() == before
    assert list((tmp_path / ".meta-config").glob("*.bak*")) == []


def test_validate_project_section_schema_fails_closed_when_schema_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    handler = _make_handler(
        monkeypatch, tmp_path, framework_root=tmp_path
    )
    with pytest.raises(ValueError, match="schema"):
        handler._validate_project_section_schema("dod-preset", "standard")


def test_validate_project_section_schema_fails_closed_when_schema_corrupt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    schema_path = tmp_path / "config" / "project-config.schema.json"
    schema_path.parent.mkdir(parents=True)
    schema_path.write_text("{not-json", encoding="utf-8")
    handler = _make_handler(monkeypatch, tmp_path, framework_root=tmp_path)
    with pytest.raises(ValueError, match="schema"):
        handler._validate_project_section_schema("dod-preset", "standard")


def test_full_document_put_validates_merged_partial_section(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = _seed_project(tmp_path)
    cfg.write_text(
        "project:\n  name: demo\n  prefix: dm\n  short: demo\n"
        "hooks:\n  stop:\n    enabled: true\n",
        encoding="utf-8",
    )
    handler = _make_handler(monkeypatch, tmp_path)
    handler._read_body = lambda: {"hooks": {"stop": {}}}
    handler._route_put_config("project")
    persisted = handler.config_manager.read("project")
    assert persisted["hooks"]["stop"]["enabled"] is True


def test_full_document_put_rejects_invalid_merged_section(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = _seed_project(tmp_path)
    cfg.write_text(
        "project:\n  name: demo\n  prefix: dm\n  short: demo\n"
        "hooks:\n  stop: {}\n",
        encoding="utf-8",
    )
    before = cfg.read_bytes()
    handler = _make_handler(monkeypatch, tmp_path)
    handler._read_body = lambda: {"hooks": {"other": {"enabled": True}}}
    with pytest.raises(ValueError):
        handler._route_put_config("project")
    assert cfg.read_bytes() == before


def test_full_document_put_allows_unchanged_readonly_section(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = _seed_project(tmp_path)
    cfg.write_text(
        "project:\n  name: demo\n  prefix: dm\n  short: demo\n"
        "fleet:\n  enabled: false\n",
        encoding="utf-8",
    )
    handler = _make_handler(monkeypatch, tmp_path)
    handler._read_body = lambda: {
        "fleet": {"enabled": False},
        "dod-preset": "standard",
    }
    handler._route_put_config("project")
    persisted = handler.config_manager.read("project")
    assert persisted["dod-preset"] == "standard"
    assert persisted["fleet"] == {"enabled": False}


# --------------------------------------------------------------------------- #
# Issue #1681 review F-02 — remaining JSON-schema keywords                    #
# --------------------------------------------------------------------------- #


def _write_synthetic_schema(framework_root: Path, section_schema: dict) -> None:
    schema_path = framework_root / "config" / "project-config.schema.json"
    schema_path.parent.mkdir(parents=True, exist_ok=True)
    schema = {
        "type": "object",
        "properties": {"dod-preset": section_schema},
    }
    schema_path.write_text(json.dumps(schema), encoding="utf-8")


_SYNTHETIC_SECTION_SCHEMA: dict = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "pattern": {"type": "string", "pattern": "^ok-[a-z]+$"},
        "range": {"type": "integer", "minimum": 10, "maximum": 20},
        "exclusive": {
            "type": "integer",
            "exclusiveMinimum": 0,
            "exclusiveMaximum": 5,
        },
        "multiple": {"type": "number", "multipleOf": 0.5},
        "text": {"type": "string", "minLength": 2, "maxLength": 4},
        "list": {
            "type": "array",
            "minItems": 1,
            "maxItems": 2,
            "items": {"type": "string"},
        },
        "unique": {
            "type": "array",
            "uniqueItems": True,
            "items": {"type": "string"},
        },
        "const": {"const": "fixed"},
        "not": {"not": {"const": "forbidden"}},
        "conditional": {
            "type": "object",
            "required": ["mode"],
            "properties": {
                "mode": {"type": "string", "enum": ["a", "b"]},
                "value": {"type": "string"},
            },
            "if": {
                "properties": {"mode": {"const": "a"}},
                "required": ["mode"],
            },
            "then": {
                "required": ["value"],
                "properties": {"value": {"minLength": 1}},
            },
            "else": {"properties": {"value": {"maxLength": 2}}},
        },
        "nested": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "label": {"type": "string", "pattern": "^[a-z]+$"},
                        },
                        "additionalProperties": False,
                    },
                },
            },
            "patternProperties": {
                "^x-": {"type": "string", "minLength": 2},
            },
            "additionalProperties": {"type": "integer", "minimum": 0},
        },
    },
}


def test_validate_schema_node_enforces_pattern_ranges_and_lengths() -> None:
    schema = json.loads(
        (REPO_ROOT / "config" / "project-config.schema.json").read_text(
            encoding="utf-8"
        )
    )
    fleet = schema["properties"]["fleet"]
    assert admin_server._validate_schema_node(
        {"url": "ftp://bad"}, fleet, schema, "fleet"
    )
    assert not admin_server._validate_schema_node(
        {"url": "https://fleet.example"}, fleet, schema, "fleet"
    )
    assert admin_server._validate_schema_node(
        {"heartbeat-interval": 5}, fleet, schema, "fleet"
    )
    assert admin_server._validate_schema_node(
        {"heartbeat-interval": 301}, fleet, schema, "fleet"
    )
    assert not admin_server._validate_schema_node(
        {"heartbeat-interval": 30}, fleet, schema, "fleet"
    )
    assert admin_server._validate_schema_node(
        {"cert-fingerprint": []}, fleet, schema, "fleet"
    )
    assert admin_server._validate_schema_node(
        {"cert-fingerprint": ["a", "b", "c"]}, fleet, schema, "fleet"
    )
    assert admin_server._validate_schema_node(
        {"model": ""},
        schema["properties"]["orchestrator"],
        schema,
        "orchestrator",
    )
    assert admin_server._validate_schema_node(
        {"port": 80}, schema["properties"]["admin-ui"], schema, "admin-ui"
    )
    assert admin_server._validate_schema_node(
        {"items": [{"id": "a", "task": "t", "verification": "v",
                    "check": "script"}]},
        schema["properties"]["release-checklist"],
        schema,
        "release-checklist",
    )
    assert admin_server._validate_schema_node(
        {"my-rule": {"text": "x", "paths": []}},
        schema["properties"]["rules"],
        schema,
        "rules",
    )
    assert admin_server._validate_schema_node(
        {"my-rule": {"text": "x", "source": "a.md"}},
        schema["properties"]["rules"],
        schema,
        "rules",
    )


@pytest.mark.parametrize(
    "bad_value",
    [
        {"pattern": "bad"},
        {"range": 9},
        {"range": 21},
        {"exclusive": 0},
        {"exclusive": 5},
        {"multiple": 0.3},
        {"text": "a"},
        {"text": "abcde"},
        {"list": []},
        {"list": ["a", "b", "c"]},
        {"unique": ["a", "a"]},
        {"const": "other"},
        {"not": "forbidden"},
        {"conditional": {"mode": "a"}},
        {"conditional": {"mode": "b", "value": "abc"}},
        {"nested": {"x-ok": "a"}},
        {"nested": {"other": -1}},
        {"nested": {"x-ok": 3}},
        {"nested": {"items": [{"label": "BAD"}]}},
    ],
)
def test_put_section_rejects_schema_keyword_violations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad_value: dict
) -> None:
    framework_root = tmp_path / "framework"
    _write_synthetic_schema(framework_root, _SYNTHETIC_SECTION_SCHEMA)
    project_root = tmp_path / "project"
    cfg = _seed_project(project_root)
    before = cfg.read_bytes()
    handler = _make_handler(
        monkeypatch, project_root, framework_root=framework_root
    )
    reply = _http_request(
        handler,
        "do_PUT",
        "/api/config/project/section",
        {"section": "dod-preset", "data": bad_value},
    )
    assert reply["status"] == 400
    assert cfg.read_bytes() == before
    assert list((project_root / ".meta-config").glob("*.bak*")) == []


@pytest.mark.parametrize(
    "good_value",
    [
        {
            "pattern": "ok-abc",
            "range": 10,
            "exclusive": 1,
            "multiple": 1.5,
            "text": "ab",
            "list": ["x"],
            "unique": ["a", "b"],
            "const": "fixed",
            "not": "allowed",
            "conditional": {"mode": "a", "value": "x"},
            "nested": {"x-ok": "ab", "other": 0},
        },
        {
            "pattern": "ok-z",
            "range": 20,
            "exclusive": 4,
            "multiple": 2,
            "text": "abcd",
            "list": ["x", "y"],
            "unique": [],
            "const": "fixed",
            "conditional": {"mode": "b"},
            "nested": {"x-ok": "zz", "items": [{"label": "ok"}]},
        },
    ],
)
def test_put_section_accepts_valid_schema_keyword_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, good_value: dict
) -> None:
    framework_root = tmp_path / "framework"
    _write_synthetic_schema(framework_root, _SYNTHETIC_SECTION_SCHEMA)
    project_root = tmp_path / "project"
    cfg = _seed_project(project_root)
    handler = _make_handler(
        monkeypatch, project_root, framework_root=framework_root
    )
    reply = _http_request(
        handler,
        "do_PUT",
        "/api/config/project/section",
        {"section": "dod-preset", "data": good_value},
    )
    assert reply["status"] == 200
    persisted = handler.config_manager.read("project")
    assert persisted["dod-preset"] == good_value


def test_validate_schema_node_invalid_regex_or_keyword_type_fails_closed() -> None:
    with pytest.raises(ValueError, match="pattern"):
        admin_server._validate_schema_node(
            "x", {"type": "string", "pattern": "("}, {}, "x"
        )
    with pytest.raises(ValueError, match="patternProperties"):
        admin_server._validate_schema_node(
            {"a": 1},
            {"type": "object", "patternProperties": {"(": {}}},
            {},
            "x",
        )
    with pytest.raises(ValueError, match="minLength"):
        admin_server._validate_schema_node(
            "x", {"type": "string", "minLength": "bad"}, {}, "x"
        )
    with pytest.raises(ValueError, match="subschema"):
        admin_server._validate_schema_node(
            "x", {"type": "string", "not": "bad"}, {}, "x"
        )


@pytest.mark.parametrize(
    "section,data",
    [
        ("admin-ui", {"port": 80}),
        ("admin-ui", {"port": 70000}),
        ("orchestrator", {"model": ""}),
        ("auto_commit", {"triggers": ["task-boundary"], "mode": "off"}),
        (
            "auto_commit",
            {
                "authority_overrides": {
                    "developer": {
                        "authority": "direct",
                        "acknowledge_full_shell": False,
                    }
                }
            },
        ),
        ("rules", {"my-rule": {"text": "x", "paths": []}}),
        ("commit", {"trailers": ["bad trailer"]}),
        ("commit", {"trailers": ["Token: a", "Token: a"]}),
    ],
)
def test_put_real_section_rejects_keyword_violations_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, section: str, data: Any
) -> None:
    cfg = _seed_project(tmp_path)
    before = cfg.read_bytes()
    handler = _make_handler(monkeypatch, tmp_path)
    reply = _http_request(
        handler,
        "do_PUT",
        "/api/config/project/section",
        {"section": section, "data": data},
    )
    assert reply["status"] == 400
    assert cfg.read_bytes() == before
    assert list((tmp_path / ".meta-config").glob("*.bak*")) == []


# --------------------------------------------------------------------------- #
# Issue #1685 — project_admin pipeline write boundary                         #
# --------------------------------------------------------------------------- #


def _seed_framework_role_defaults(project_root: Path) -> Path:
    path = project_root / ".agent-meta" / "config" / "role-defaults.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REPO_ROOT / "config" / "role-defaults.yaml", path)
    return path


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def test_project_admin_pipeline_writes_return_403_and_framework_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    role_defaults = _seed_framework_role_defaults(tmp_path)
    before_md5 = _md5(role_defaults)
    before_baks = list(role_defaults.parent.glob("*.bak*"))
    handler = _make_handler(monkeypatch, tmp_path, mode="project_admin")

    put_all = _http_request(
        handler, "do_PUT", "/api/pipelines",
        {"pipelines": {"zz-test": {"description": "x", "stages": []}}},
    )
    assert put_all["status"] == 403

    put_one = _http_request(
        handler, "do_PUT", "/api/pipelines/zz-test",
        {"description": "x", "stages": []},
    )
    assert put_one["status"] == 403

    delete_one = _http_request(handler, "do_DELETE", "/api/pipelines/standard-feature")
    assert delete_one["status"] == 403

    assert _md5(role_defaults) == before_md5
    assert list(role_defaults.parent.glob("*.bak*")) == before_baks


def test_project_admin_pipeline_read_still_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_framework_role_defaults(tmp_path)
    handler = _make_handler(monkeypatch, tmp_path, mode="project_admin")
    reply = _http_request(handler, "do_GET", "/api/pipelines")
    assert reply["status"] == 200
    assert "pipelines" in reply["payload"]
    assert reply["payload"]["pipelines"]


def test_super_admin_pipeline_write_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fw_role_defaults = tmp_path / "config" / "role-defaults.yaml"
    fw_role_defaults.parent.mkdir(parents=True)
    shutil.copyfile(REPO_ROOT / "config" / "role-defaults.yaml", fw_role_defaults)
    handler = _make_handler(
        monkeypatch, tmp_path, framework_root=tmp_path, mode="super_admin"
    )
    reply = _http_request(
        handler, "do_PUT", "/api/pipelines/zz-test",
        {"description": "x", "stages": []},
    )
    assert reply["status"] == 200
    persisted = handler.config_manager.read("role-defaults")
    assert persisted["quality_pipelines"]["zz-test"] == {
        "description": "x", "stages": []
    }


def test_role_defaults_editor_refuses_project_admin_even_with_primary_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    primary = tmp_path / "config" / "role-defaults.yaml"
    primary.parent.mkdir(parents=True)
    shutil.copyfile(REPO_ROOT / "config" / "role-defaults.yaml", primary)
    before = primary.read_bytes()
    handler = _make_handler(
        monkeypatch, tmp_path, framework_root=tmp_path, mode="project_admin"
    )
    with pytest.raises(admin_server.SecurityError):
        handler._pipeline_service().write_pipelines({})
    assert primary.read_bytes() == before


def test_role_defaults_editor_refuses_framework_fallback_even_in_super_admin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fallback = _seed_framework_role_defaults(tmp_path)
    before = fallback.read_bytes()
    handler = _make_handler(
        monkeypatch, tmp_path, framework_root=tmp_path, mode="super_admin"
    )
    with pytest.raises(admin_server.SecurityError):
        handler._pipeline_service().write_pipelines({})
    assert fallback.read_bytes() == before


def test_role_defaults_editor_refuses_path_outside_project_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outside = tmp_path / "outside"
    (outside / "config").mkdir(parents=True)
    outside_file = outside / "config" / "role-defaults.yaml"
    outside_file.write_text("quality_pipelines: {}\n", encoding="utf-8")
    before = outside_file.read_bytes()

    project = tmp_path / "project"
    project.mkdir()
    (project / ".agent-meta").symlink_to(outside, target_is_directory=True)
    handler = _make_handler(
        monkeypatch, project, framework_root=project, mode="super_admin"
    )
    with pytest.raises(admin_server.SecurityError):
        handler._pipeline_service().write_pipelines({"x": {"stages": []}})
    assert outside_file.read_bytes() == before


# --------------------------------------------------------------------------- #
# UI + skill documentation                                                    #
# --------------------------------------------------------------------------- #


def test_admin_ui_pipelines_text_describes_write_target() -> None:
    html = (REPO_ROOT / "docs" / "ui" / "admin-ui.html").read_text(encoding="utf-8")
    assert "Write target: framework config config/role-defaults.yaml" in html
    assert "read-only in project_admin mode" in html
    assert "Pipelines saved to config/role-defaults.yaml" in html
    assert "Pipelines saved to role-defaults.yaml" not in html


def test_admin_ui_reflection_pairs_are_readonly_in_project_admin() -> None:
    html = (REPO_ROOT / "docs" / "ui" / "admin-ui.html").read_text(encoding="utf-8")
    start = html.index("async function viewReflectionPairs()")
    end = html.index("async function buildConsistencyCheck()", start)
    view = html[start:end]
    assert "Write target: framework config config/role-defaults.yaml" in view
    assert "read-only in project_admin mode" in view
    assert "Reflection pairs are read-only in project_admin mode" in view
    assert "disabled: !isSuperAdmin" in view
    assert "if (!isSuperAdmin) return;" in view


def test_admin_ui_skill_describes_write_target() -> None:
    skill = (REPO_ROOT / "rules" / "2-platform" / "agent-meta-admin-ui.md").read_text(
        encoding="utf-8"
    )
    assert "project_admin" in skill
    assert "config/role-defaults.yaml" in skill
    assert "read-only" in skill
    assert "403" in skill
