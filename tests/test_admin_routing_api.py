"""Roadmap PR 5.4 / P27 — Block C (Tasks 13-15) tests.

Task 13: routing API (``GET /api/routing/model``, ``GET``/``POST``
``/api/routing/preview``) plus the fail-closed write check for
``routing-overrides`` on both project writers: the resolver
(``lib.routing_manifest``) and then the IC-9 collision check.
Task 14: static wiring/a11y assertions for the ``/project/routing`` Admin UI
view (AC-R9).
Task 15: eval generator data source (``routing.triggers``), collision report,
idempotence, >= 55 cases and the ``list_cases.py`` listing (AC-R8).

No LLM call and no network access happens in this module.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml


_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ADMIN_SERVER_PATH = _PROJECT_ROOT / "scripts" / "admin-server.py"
sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
sys.path.insert(0, str(_PROJECT_ROOT))

from tests.active_set_render import _prepare, default_config  # noqa: E402


def _load_admin_server():
    spec = importlib.util.spec_from_file_location(
        "admin_server_routing_api", _ADMIN_SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_routing_api"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()


def _make_handler(root: Path):
    (root / ".meta-config").mkdir(parents=True, exist_ok=True)
    handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
    # Framework assets (role-defaults.yaml, schema) live in the repo root;
    # only project.yaml is redirected to the throw-away root (self-hosting).
    admin_server.AdminRequestHandler.root = _PROJECT_ROOT
    admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
        root, mode="project_admin")
    captured: dict = {}
    handler._send_json = lambda payload, status=200: captured.update(
        payload=payload, status=status)
    return handler, captured


def _put_routing(handler, data) -> None:
    handler._read_body = lambda: {"section": "routing-overrides", "data": data}
    handler._write_project_section()


def _project_file(root: Path) -> Path:
    return root / ".meta-config" / "project.yaml"


# --------------------------------------------------------------------------- #
# Task 13 — API routes, model, preview, fail-closed guard                    #
# --------------------------------------------------------------------------- #

def test_routing_overrides_is_writable_section():
    assert "routing-overrides" in admin_server.PROJECT_WRITABLE_SECTIONS


def test_get_routes_registered_without_post_alias():
    """Writes use the existing PUT route; POST exists only for the draft preview."""
    routes = admin_server.AdminRequestHandler._GET_EXACT_ROUTES
    assert routes.get("/api/routing/model") == "_route_get_routing_model"
    assert routes.get("/api/routing/preview") == "_route_get_routing_preview"
    posts = admin_server.AdminRequestHandler._POST_EXACT_ROUTES
    assert "/api/config/project/section" not in posts
    assert "/api/routing/model" not in posts
    assert posts.get("/api/routing/preview") == "_route_post_routing_preview"
    assert posts.get("/api/routing/select") == "_route_post_routing_select"
    put = admin_server.AdminRequestHandler._PUT_EXACT_ROUTES
    assert put.get("/api/config/project/section") == "_write_project_section"


def test_get_routing_model_reports_effective_fields_and_source(tmp_path: Path):
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {
        "routing-overrides": {
            "format": "compact",
            "roles": {"developer": {"triggers": ["Feature bauen"]}},
        },
    })
    handler._route_get_routing_model()
    payload = captured["payload"]
    assert isinstance(payload["roles"], dict) and "developer" in payload["roles"]
    dev = payload["roles"]["developer"]
    assert "Feature bauen" in dev["triggers"]
    source = payload["source"]
    assert source["roles.developer.triggers"] == "override"
    assert source["format"] == "override"
    assert source["roles.tester.triggers"] == "default"
    assert payload["overrides"]["format"] == "compact"
    # Effective top-level fields mirror the server-resolved override values.
    assert payload["format"] == "compact"
    assert payload["detail-file"] is True
    assert "table-in-orchestrator" not in payload
    assert source["detail-file"] == "default"
    assert payload["sources"]["developer.triggers"] == "override"
    assert payload["violations"] == []
    assert isinstance(payload["warnings"], list) and isinstance(payload["notes"], list)
    assert isinstance(dev["direct_dispatch_available"], bool)
    assert any(r["direct_dispatch_available"] for r in payload["roles"].values())
    assert not all(r["direct_dispatch_available"] for r in payload["roles"].values())


def test_get_routing_model_returns_effective_default_top_fields(tmp_path: Path):
    """The UI derives defaults from the model, not from JS fallback guesses."""
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {})
    handler._route_get_routing_model()
    payload = captured["payload"]
    assert payload["format"] == "auto"
    assert payload["detail-file"] is True
    assert "table-in-orchestrator" not in payload
    for field in ("format", "detail-file"):
        assert payload["source"][field] == "default"
    dev = payload["roles"]["developer"]
    assert isinstance(dev["addressability"], str) and dev["addressability"]
    assert isinstance(dev["size_class"], str) and dev["size_class"]
    assert payload["source"]["roles.developer.addressability"] == "default"
    assert payload["source"]["roles.developer.size_class"] == "default"


def test_get_routing_model_exposes_selections_path_groups_and_users(tmp_path: Path):
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {"quality-pipelines": {
        "overrides": {"bugfix": {"stages": {"review": {"select": "review"}}}},
        "custom-pipelines": {"own": {"stages": [
            {"id": "s", "agent": "developer", "task": "t", "mode": "sequential",
             "select": "review"}]}}}})
    handler._route_get_routing_model()
    payload = captured["payload"]
    review = payload["selections"]["review"]
    assert review["pick"] == "all"
    assert {rule["id"] for rule in review["rules"]} >= {"ui", "security"}
    assert all(rule["source"] == "framework" for rule in review["rules"])
    assert "sensitive" in payload["path_groups"]
    assert isinstance(payload["path_groups"]["sensitive"], list)
    users = payload["selection_users"]["review"]
    assert "quality-pipelines.overrides.bugfix.stages.review" in users
    assert "quality-pipelines.custom-pipelines.own.stages.s" in users
    assert any(user.startswith("quality_pipelines.") and user.endswith(".stages.review")
               for user in users)
    assert isinstance(payload["active_roles"], list)


def test_selection_helpers_name_every_user():
    from scripts.lib.routing_selection import path_group_users, selection_users

    framework = {"p": {"stages": [
        {"id": "a", "mode": "sequential", "select": "review"},
        {"id": "b", "mode": "sequential"}]}}
    project = {"quality-pipelines": {
        "overrides": {"bugfix": {"stages": {"review": {"select": "review"}}}},
        "custom-pipelines": {"own": {"stages": [
            {"id": "s", "select": "review"}, {"id": "t", "select": "other"}]}}}}
    assert selection_users("review", framework, project) == [
        "quality-pipelines.custom-pipelines.own.stages.s",
        "quality-pipelines.overrides.bugfix.stages.review",
        "quality_pipelines.p.stages.a"]
    assert selection_users("other", framework, project) == [
        "quality-pipelines.custom-pipelines.own.stages.t"]
    assert selection_users("nope", framework, project) == []
    assert selection_users("review", framework, {}) == ["quality_pipelines.p.stages.a"]
    selections = {
        "review": {"pick": "all", "rules": [
            {"id": "security", "path-groups": ["sensitive", "delivery"],
             "roles": ["security-auditor"]},
            {"id": "ui", "paths": ["**/*.tsx"], "roles": ["ui-reviewer"]}]},
        "other": {"pick": "all", "rules": [{"id": "x", "path-groups": ["delivery"]}]},
    }
    assert path_group_users("sensitive", selections) == [
        "selections.review.rules.security"]
    assert path_group_users("delivery", selections) == [
        "selections.other.rules.x", "selections.review.rules.security"]
    assert path_group_users("nope", selections) == []


def test_select_service_is_read_only_and_validates_input(tmp_path: Path):
    handler, _captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {})
    service = handler._routing_service()
    result = service.select({"selection": "review", "files": ["src/auth/login.ts"]})
    assert set(result) == {"roles", "inactive", "undecided", "reasons", "complexity"}
    assert "security-auditor" in result["roles"] + result["inactive"]
    for body in ({"task": "Prüfe das"}, {"selection": "review", "files": "x"},
                 {"selection": "review", "files": [], "size": 1}, [], "x"):
        with pytest.raises(ValueError):
            service.select(body)
    before = _project_file(tmp_path).read_bytes()
    service.select({"selection": "review", "files": ["src/ui/Form.tsx"],
                    "size": "M", "complexity": "C2"})
    assert _project_file(tmp_path).read_bytes() == before


def test_get_routing_model_reports_non_mapping_pipeline_entries(tmp_path: Path):
    """A bad entry is named; the valid ones after it stay effective."""
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {"quality-pipelines": {
        "overrides": {"bugfix": None, "refactor": "x",
                      "quick-fix": {"signal_keywords": ["Blitzreparatur"]}},
        "custom-pipelines": {"mine": ["x"]}}})
    handler._route_get_routing_model()
    payload = captured["payload"]
    assert [v for v in payload["violations"] if v.endswith(": not a mapping, ignored")] == [
        "quality-pipelines.overrides.bugfix: not a mapping, ignored",
        "quality-pipelines.overrides.refactor: not a mapping, ignored",
        "quality-pipelines.custom-pipelines.mine: not a mapping, ignored"]
    assert not any("showing framework pipelines" in v for v in payload["violations"])
    assert payload["pipelines"]["quick-fix"]["signal_keywords"] == ["Blitzreparatur"]
    assert payload["source"]["pipelines.quick-fix.signal_keywords"] == "override"


def test_get_routing_model_reports_framework_patterns_despite_name_only(tmp_path: Path):
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {
        "routing-overrides": {"roles": {"developer": {"addressability": "name_only"}}},
    })
    handler._route_get_routing_model()
    roles = captured["payload"]["roles"]
    assert roles["developer"]["triggers"] == []
    assert roles["developer"]["framework_patterns"] is True
    assert any(role["framework_patterns"] is False for role in roles.values())


def test_get_routing_preview_has_bytes_token_proxy_and_lint(tmp_path: Path):
    handler, captured = _make_handler(tmp_path)
    handler.path = "/api/routing/preview?provider=Claude"
    handler._route_get_routing_preview()
    payload = captured["payload"]
    assert payload["provider"] == "Claude"
    assert isinstance(payload["block"], str) and payload["block"]
    assert payload["bytes"] == len(payload["block"].encode("utf-8"))
    assert payload["tokens_est"] == payload["bytes"] // 4
    assert payload["token_basis"] == "bytes/4 (proxy)"
    assert isinstance(payload["lint"], list)
    assert payload["format"] in {"compact", "json", "off"}


def test_preview_unknown_provider_is_fail_soft(tmp_path: Path):
    """No provider literal/branch: an unknown provider yields an empty block."""
    handler, captured = _make_handler(tmp_path)
    handler.path = "/api/routing/preview?provider=NotAProvider"
    handler._route_get_routing_preview()
    payload = captured["payload"]
    assert payload["block"] == ""
    assert payload["bytes"] == 0


def test_put_routing_overrides_unknown_key_rejected_without_write(tmp_path: Path):
    """Unknown keys -> HTTP 400, project.yaml unchanged."""
    handler, _ = _make_handler(tmp_path)
    handler.config_manager.write("project", {"version": "1.2.3"})
    before = _project_file(tmp_path).read_bytes()
    with pytest.raises(ValueError, match=r"routing\.field-not-allowed.*bogus"):
        _put_routing(handler, {"bogus": True})
    assert _project_file(tmp_path).read_bytes() == before


def test_put_routing_overrides_unknown_nested_key_rejected_without_write(tmp_path: Path):
    """``roles.<role>.additionalProperties: false`` -> HTTP 400, no write."""
    handler, _ = _make_handler(tmp_path)
    handler.config_manager.write("project", {"version": "1.2.3"})
    before = _project_file(tmp_path).read_bytes()
    with pytest.raises(ValueError, match=r"routing\.field-not-allowed.*typo"):
        _put_routing(handler, {"roles": {"developer": {"typo": 1}}})
    assert _project_file(tmp_path).read_bytes() == before


def test_put_routing_overrides_unknown_role_rejected_without_write(tmp_path: Path):
    handler, _ = _make_handler(tmp_path)
    handler.config_manager.write("project", {"version": "1.2.3"})
    before = _project_file(tmp_path).read_bytes()
    with pytest.raises(ValueError, match=r"unknown role"):
        _put_routing(handler, {"roles": {"no-such-role": {"triggers": ["x"]}}})
    assert _project_file(tmp_path).read_bytes() == before


def test_put_routing_overrides_new_overlap_rejected_without_write(tmp_path: Path):
    """New exact routing collisions are rejected on save (IC-9, AC-26, AC-R5)."""
    handler, _ = _make_handler(tmp_path)
    handler.config_manager.write("project", {"version": "1.2.3"})
    before = _project_file(tmp_path).read_bytes()
    data = {"roles": {
        "developer": {"triggers": ["shared-routing-token"]},
        "tester": {"triggers": ["shared-routing-token"]},
    }}
    with pytest.raises(ValueError, match=r"shared-routing-token"):
        _put_routing(handler, data)
    assert _project_file(tmp_path).read_bytes() == before


def test_put_routing_overrides_valid_section_persists(tmp_path: Path):
    handler, _ = _make_handler(tmp_path)
    data = {"format": "compact", "roles": {"developer": {"priority": 2}}}
    _put_routing(handler, data)
    assert handler.config_manager.read("project")["routing-overrides"] == data


# --------------------------------------------------------------------------- #
# Intent routing stage 4, Task 4 — project collision entries and save check   #
# --------------------------------------------------------------------------- #

_BUGFIX_PAIR = {"pair": "developer:Bugfix ~ tester:Bugfix", "resolved_by": "accepted",
                "reason": "bewusst"}


def test_new_exact_collision_is_rejected_until_it_is_accepted(tmp_path):
    handler, _captured = _make_handler(tmp_path)
    data = {"roles": {"tester": {"triggers": ["Bugfix"]}}}
    with pytest.raises(ValueError, match="developer:Bugfix ~ tester:Bugfix"):
        _put_routing(handler, data)
    assert not _project_file(tmp_path).exists()
    _put_routing(handler, {**data, "resolved-collisions": [_BUGFIX_PAIR]})
    assert _project_file(tmp_path).exists()


def test_token_collision_is_saved_and_reported(tmp_path):
    handler, captured = _make_handler(tmp_path)
    _put_routing(handler, {"roles": {"tester": {"triggers": ["Bugfix melden"]}}})
    assert captured["status"] == 200
    hints = handler._routing_service().get_model()["collisions"]
    assert {"pair": "developer:Bugfix ~ tester:Bugfix melden", "rule": "token"}.items() <= hints[0].items()


@pytest.mark.parametrize("entries", [
    "x", [{}], [{"pair": "a:b ~ c:d"}], [{"pair": "a:b ~ c:d", "resolved_by": "maybe"}],
    [{"pair": "a:b ~ c:d", "resolved_by": "accepted"}],
])
def test_malformed_project_entries_are_rejected(tmp_path, entries):
    handler, _captured = _make_handler(tmp_path)
    with pytest.raises(ValueError, match="resolved-collisions"):
        _put_routing(handler, {"resolved-collisions": entries})

def test_duplicate_project_triggers_yield_one_hint_and_one_error(tmp_path):
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {"routing-overrides": {"roles": {
        "tester": {"triggers": ["Bugfix", "Bugfix"]}}}})
    hints = [hint for hint in handler._routing_service().get_model()["collisions"]
             if hint["pair"] == "developer:Bugfix ~ tester:Bugfix"]
    assert len(hints) == 1
    lint = _post_preview(handler, captured, {})["lint"]
    collisions = [entry for entry in lint
                  if entry["check"] == "routing.collision"
                  and "'developer':'Bugfix' ~ 'tester':'Bugfix'" in entry["message"]]
    assert len(collisions) == 1


def test_stored_collision_error_does_not_block_an_unrelated_save(tmp_path):
    """Only NEW ERRORs reject a save: a stored ERROR stays and the save passes."""
    handler, _captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {"routing-overrides": {
        "roles": {"tester": {"triggers": ["Bugfix"]}}}})
    _put_routing(handler, {"format": "compact",
                           "roles": {"tester": {"triggers": ["Bugfix"]}}})
    stored = handler.config_manager.read("project")["routing-overrides"]
    assert stored["format"] == "compact"


def test_routing_extensions_triggers_run_through_the_collision_guard(tmp_path):
    handler, _captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {})
    data = {"schema": 1, "roles": {"tester": {"triggers": ["Bugfix"]}}}
    with pytest.raises(ValueError, match="developer:Bugfix ~ tester:Bugfix"):
        _put(handler, "routing-extensions", data)
    assert "routing-extensions" not in handler.config_manager.read("project")


def test_project_role_triggers_run_through_the_collision_guard(tmp_path):
    handler, _captured = _make_handler(tmp_path)
    (tmp_path / ".agent-meta").symlink_to(_PROJECT_ROOT, target_is_directory=True)
    template = tmp_path / ".meta-config" / "agents" / "billing.md"
    template.parent.mkdir(parents=True, exist_ok=True)
    template.write_text(
        "---\nname: billing\nversion: 1.0.0\ndescription: fixture\ntools: Read\n---\n\n"
        "# billing\n", encoding="utf-8")
    handler.config_manager.write("project", {"project-roles": {
        "billing": {"short_desc": "Fachwissen Abrechnung"}}})
    existing = {"project-roles": {"billing": {"short_desc": "Fachwissen Abrechnung"}}}
    candidate = {"project-roles": {"billing": {
        "short_desc": "Fachwissen Abrechnung",
        "routing": {"schema": 1, "addressability": "keyword",
                    "triggers": ["Bugfix"]}}}}
    old_root = admin_server.AdminRequestHandler.root
    old_manager = admin_server.AdminRequestHandler.config_manager
    admin_server.AdminRequestHandler.root = tmp_path
    try:
        with pytest.raises(ValueError, match="Bugfix"):
            handler._guard_routing_overrides_write(existing, candidate)
    finally:
        admin_server.AdminRequestHandler.root = old_root
        admin_server.AdminRequestHandler.config_manager = old_manager


# --------------------------------------------------------------------------- #
# Intent routing 1a, Task 5 — draft preview and write check                   #
# --------------------------------------------------------------------------- #

def _post_preview(handler, captured, sections, provider="Claude") -> dict:
    handler._read_body = lambda: {"provider": provider, "sections": sections}
    handler._route_post_routing_preview()
    return captured["payload"]


def _write(writer, handler, data) -> None:
    if writer == "section":
        _put_routing(handler, data)
    else:
        handler._read_body = lambda: {"routing-overrides": data}
        handler._route_put_config("project")


def _do_put(handler, captured, writer, data) -> int:
    """Send one PUT through ``do_PUT`` and return the HTTP status it produced."""
    handler._check_token = lambda: None
    handler._check_origin = lambda: None
    if writer == "section":
        handler.path = "/api/config/project/section"
        handler._read_body = lambda: {"section": "routing-overrides", "data": data}
    else:
        handler.path = "/api/config/project"
        handler._read_body = lambda: {"routing-overrides": data}
    handler.do_PUT()
    return captured["status"]


def _tree(root: Path) -> dict:
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file() and ".git" not in p.parts}


def _role(**fields) -> dict:
    return {"roles": {"developer": fields}}


def test_preview_post_matches_block_after_save_and_sync(tmp_path: Path, monkeypatch):
    """AC-29: draft preview == block in the generated orchestrator, incl. pipelines."""
    config = default_config()
    argv = _prepare(tmp_path, config, None)
    (tmp_path / ".meta-config" / "project.yaml.local").write_text(
        "dod-preset: full\n", encoding="utf-8")
    handler, captured = _make_handler(tmp_path)
    monkeypatch.setattr(admin_server.ServiceContext, "root", property(lambda _s: tmp_path))
    monkeypatch.setattr(
        admin_server.ServiceContext, "agent_meta_root", lambda _s: _PROJECT_ROOT)
    routing = _role(triggers=["Feature zusammenschrauben"], priority=70)
    pipelines = {"overrides": {"quick-fix": {"signal_keywords": ["Blitzreparatur"]}}}
    before = _tree(tmp_path)

    preview = _post_preview(handler, captured, {
        "routing-overrides": routing, "quality-pipelines": pipelines})

    assert _tree(tmp_path) == before
    assert preview["violations"] == []
    assert "Feature zusammenschrauben" in preview["block"]
    assert "Blitzreparatur" in preview["block"]

    _put_routing(handler, routing)
    stored = handler.config_manager.read("project")
    stored["quality-pipelines"] = pipelines
    handler.config_manager.write("project", stored)
    result = subprocess.run(argv, cwd=tmp_path, capture_output=True, text=True, timeout=900)
    assert result.returncode == 0, result.stdout[-1500:] + result.stderr[-1500:]
    generated = (tmp_path / ".claude" / "agents" / "orchestrator.md").read_text(encoding="utf-8")
    assert preview["block"] in generated


def test_preview_reflects_local_overlay(tmp_path: Path, monkeypatch):
    """The overlay is part of what sync renders, so the preview must merge it."""
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", default_config())
    seen = []
    import lib.config
    real = lib.config.build_variables
    monkeypatch.setattr(lib.config, "build_variables", lambda config, *a, **kw: (
        seen.append(config.get("dod-preset")), real(config, *a, **kw))[1])
    (tmp_path / ".meta-config" / "project.yaml.local").write_text(
        "dod-preset: full\n", encoding="utf-8")
    _post_preview(handler, captured, {})
    assert seen == ["full"]


def test_preview_with_rejected_overlay_reports_violation(tmp_path: Path):
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {})
    (tmp_path / ".meta-config" / "project.yaml.local").write_text(
        "hooks: {}\nrepo_containment: false\n", encoding="utf-8")
    payload = _post_preview(handler, captured, {})
    assert payload["block"] == "" and payload["violations"]


def test_preview_with_violations_returns_empty_block_and_writes_nothing(tmp_path: Path):
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {})
    before = _tree(tmp_path)
    body = _post_preview(handler, captured, {"routing-overrides": {"roles": {"tseter": {}}}})
    assert body["block"] == "" and body["violations"]
    assert _tree(tmp_path) == before


def test_preview_rejects_foreign_section_and_bad_pipelines(tmp_path: Path):
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {})
    with pytest.raises(ValueError, match="hooks"):
        _post_preview(handler, captured, {"hooks": {}})
    with pytest.raises(ValueError, match="quality-pipelines"):
        _post_preview(handler, captured, {"quality-pipelines": {"overrides": {"quick-fix": 1}}})


def test_unquoted_format_off_in_preview_and_write(tmp_path: Path):
    handler, captured = _make_handler(tmp_path)
    _project_file(tmp_path).write_text(
        "routing-overrides:\n  format: off\n", encoding="utf-8")
    payload = _post_preview(handler, captured, {})
    assert (payload["format"], payload["block"], payload["violations"]) == ("off", "", [])
    _put_routing(handler, {"format": "off", "detail-file": False})
    assert handler.config_manager.read("project")["routing-overrides"]["format"] == "off"


@pytest.mark.parametrize("writer", ["section", "document"])
@pytest.mark.parametrize("fields", [{"priority": 200}, {"examples": {"fr": ["Salut"]}},
                                    {"priority": True}])
def test_invalid_override_is_400_and_leaves_file_identical(tmp_path: Path, writer, fields):
    """AC-31: each writer answers HTTP 400 through do_PUT and writes nothing."""
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {"version": "1.2.3"})
    before = _project_file(tmp_path).read_bytes()
    assert _do_put(handler, captured, writer, _role(**fields)) == 400
    assert captured["payload"]["error"] == "bad_request"
    assert "routing.invalid-entry" in captured["payload"]["detail"]
    assert _project_file(tmp_path).read_bytes() == before


@pytest.mark.parametrize("writer", ["section", "document"])
def test_exact_overlap_is_still_rejected(tmp_path: Path, writer):
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {})
    before = _project_file(tmp_path).read_bytes()
    data = {"roles": {role: {"triggers": ["shared-routing-token"]}
                      for role in ("developer", "tester")}}
    with pytest.raises(ValueError, match="shared-routing-token"):
        _write(writer, handler, data)
    assert _project_file(tmp_path).read_bytes() == before
    assert _do_put(handler, captured, writer, data) == 400
    assert _project_file(tmp_path).read_bytes() == before


def test_get_routing_model_sync_error_is_400(tmp_path: Path):
    """A hand-edited invalid orchestrator mode is a client-side 400, not a 500."""
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {"orchestrator": {"mode": "bogus"}})
    handler._route_get_routing_model()
    assert captured["status"] == 400
    assert captured["payload"]["error"] == "bad_request"


def test_routing_write_with_sync_error_is_400_and_leaves_file_identical(tmp_path: Path):
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {"orchestrator": {"mode": "bogus"}})
    before = _project_file(tmp_path).read_bytes()
    assert _do_put(handler, captured, "section", _role(priority=5)) == 400
    assert captured["payload"]["error"] == "bad_request"
    assert _project_file(tmp_path).read_bytes() == before


@pytest.mark.parametrize("draft", [[], 5])
def test_preview_rejects_non_mapping_routing_overrides(tmp_path: Path, draft):
    """A draft the save path would reject must not preview as 200."""
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {})
    with pytest.raises(ValueError, match="routing-overrides"):
        _post_preview(handler, captured, {"routing-overrides": draft})


@pytest.mark.parametrize("writer", ["section", "document"])
def test_old_grace_value_stays_saveable_until_it_changes(tmp_path: Path, writer):
    handler, _ = _make_handler(tmp_path)
    old = {"priority": 200}
    handler.config_manager.write("project", {"routing-overrides": _role(**old)})
    # Unrelated section, and an unrelated routing field.
    handler._read_body = lambda: {"section": "speech-mode", "data": "short"}
    handler._write_project_section()
    _write(writer, handler, {**_role(**old), "detail-file": False})
    before = _project_file(tmp_path).read_bytes()
    with pytest.raises(ValueError, match=r"routing\.invalid-entry"):
        _write(writer, handler, _role(priority=201))
    assert _project_file(tmp_path).read_bytes() == before


def test_true_is_not_mistaken_for_the_stored_one(tmp_path: Path):
    handler, _ = _make_handler(tmp_path)
    handler.config_manager.write("project", {"routing-overrides": _role(priority=1)})
    with pytest.raises(ValueError, match=r"routing\.invalid-entry"):
        _put_routing(handler, _role(priority=True))


def test_stored_unknown_role_and_non_list_triggers_do_not_crash_a_save(tmp_path: Path):
    handler, _ = _make_handler(tmp_path)
    old = {"roles": {"developer": {"triggers": "oops"}, "tester": {"triggers": [1]}}}
    handler.config_manager.write("project", {"routing-overrides": old})
    _put_routing(handler, {**old, "detail-file": False})


# --------------------------------------------------------------------------- #
# Intent routing 1a, Task 6 — sync state                                      #
# --------------------------------------------------------------------------- #

def _executor(root: Path):
    """Executor on *root* that runs (and reads assets from) this checkout."""
    executor = admin_server.SyncExecutor(root)
    executor.sync_script = _PROJECT_ROOT / "scripts" / "sync.py"
    return executor


@pytest.fixture
def generated(tmp_path: Path):
    """A project that looks synced to the pre-check: orchestrator file present."""
    _prepare(tmp_path, default_config(), None)
    orchestrator = tmp_path / ".claude" / "agents" / "orchestrator.md"
    orchestrator.parent.mkdir(parents=True)
    orchestrator.write_text("x", encoding="utf-8")
    return tmp_path


def _fake_run(monkeypatch, code=0, out="", error=None):
    calls = []

    def run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        if error is not None:
            raise error
        return subprocess.CompletedProcess(cmd, code, stdout="", stderr=out)

    monkeypatch.setattr(admin_server.subprocess, "run", run)
    return calls


@pytest.mark.parametrize("code,out,expected,reason", [
    (0, "", True, None),
    (1, "  X  3 file(s) out of sync — run it", False, None),
    (1, "SyncError: boom", None, "check_failed"),
    (2, "", None, "check_failed"),
])
def test_check_maps_exit_code(generated, monkeypatch, code, out, expected, reason):
    calls = _fake_run(monkeypatch, code, out)
    result = _executor(generated).check()
    assert (result["in_sync"], result["reason"]) == (expected, reason)
    assert out in result["output"]
    (cmd, kwargs), = calls
    assert cmd[-1] == "--check"
    assert kwargs["timeout"] == admin_server.SyncExecutor.CHECK_TIMEOUT_SECONDS


def test_check_timeout_is_null_with_reason_and_releases_lock(generated, monkeypatch):
    _fake_run(monkeypatch, error=subprocess.TimeoutExpired("sync.py", 1))
    executor = _executor(generated)
    result = executor.check()
    assert (result["in_sync"], result["reason"]) == (None, "timeout")
    assert not executor.sync_in_progress


def test_check_releases_lock_on_unexpected_failure(generated, monkeypatch):
    executor = _executor(generated)

    def boom(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(executor, "_run_locked", boom)
    with pytest.raises(RuntimeError):
        executor.check()
    assert not executor.sync_in_progress


def test_missing_orchestrator_file_is_null_not_generated(tmp_path: Path, monkeypatch):
    _prepare(tmp_path, default_config(), None)
    calls = _fake_run(monkeypatch, 1, "3 file(s) out of sync")
    before = _tree(tmp_path)
    result = _executor(tmp_path).check()
    assert (result["in_sync"], result["reason"]) == (None, "not_generated")
    assert calls == [] and _tree(tmp_path) == before


def test_main_chat_project_needs_no_orchestrator_file(tmp_path: Path, monkeypatch):
    _prepare(tmp_path, {**default_config(), "orchestrator": {"mode": "main-chat"}}, None)
    _fake_run(monkeypatch)
    assert _executor(tmp_path).check()["in_sync"] is True


def test_check_without_project_config_is_null(tmp_path: Path):
    result = _executor(tmp_path).check()
    assert (result["in_sync"], result["reason"]) == (None, "config_missing")


def test_check_keeps_last_real_sync_status(generated, monkeypatch):   # Review Focus 3
    _fake_run(monkeypatch, 1, "3 file(s) out of sync")
    executor = _executor(generated)
    executor._record_run({"returncode": 0, "output": "1 action(s) | 0 skipped"})
    status_file = generated / executor.STATUS_FILE
    before = status_file.read_bytes()
    executor.check()
    assert status_file.read_bytes() == before


def test_check_returns_409_while_sync_runs(generated):                # Review Focus 3
    handler, captured = _make_handler(generated)
    executor = _executor(generated)
    admin_server.AdminRequestHandler.sync_executor = executor
    handler._check_token = lambda: None
    handler.path = "/api/sync/state"
    assert executor._acquire_sync_lock()
    handler.do_GET()
    assert captured["status"] == 409
    assert captured["payload"]["error"] == "sync_in_progress"


def test_sync_state_route_is_token_gated_get(generated):
    handler, captured = _make_handler(generated)
    assert "/api/sync/state" not in admin_server.AdminRequestHandler._POST_EXACT_ROUTES

    def deny():
        raise admin_server.AuthError("no token")

    handler._check_token = deny
    handler._send_json = lambda payload, status=200, **_kw: captured.update(status=status)
    handler.path = "/api/sync/state"
    handler.do_GET()
    assert captured["status"] == 401


def test_check_against_real_sync(tmp_path: Path):
    """AC-30 flavour: true after a sync, false after a change, null before."""
    executor = _executor(tmp_path)
    argv = _prepare(tmp_path, default_config(), None)
    assert executor.check()["reason"] == "not_generated"
    assert subprocess.run(argv, cwd=tmp_path, capture_output=True, timeout=900).returncode == 0
    result = executor.check()
    assert result["in_sync"] is True, result["output"][-1500:]
    detail = tmp_path / ".claude" / "routing-details.md"
    detail.write_text("stale\n", encoding="utf-8")
    result = executor.check()
    assert result["in_sync"] is False, result["output"][-1500:]
    assert detail.read_text(encoding="utf-8") == "stale\n"


# --------------------------------------------------------------------------- #
# Intent routing 1a, Task 8 — AC-30: in_sync through save and sync           #
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="module")
def synced_baseline(tmp_path_factory):
    """One real sync of the default project; every AC-30 case clones it."""
    root = tmp_path_factory.mktemp("ac30") / "baseline"
    root.mkdir()
    result = subprocess.run(_prepare(root, default_config(), None), cwd=root,
                            capture_output=True, text=True, timeout=900)
    assert result.returncode == 0, result.stdout[-1500:] + result.stderr[-1500:]
    return root


def _resync(root: Path) -> subprocess.CompletedProcess:
    # Plain sync against the clone's own project.yaml (argv from _prepare points at the baseline).
    return subprocess.run(
        [sys.executable, str(_PROJECT_ROOT / "scripts" / "sync.py"),
         "--config", str(root / ".meta-config" / "project.yaml")],
        cwd=root, capture_output=True, text=True, timeout=900)


def _provider_with_roster(roster_in_harness: bool) -> str:
    """First provider (sorted) whose capability flag ``roster_in_harness`` equals *roster_in_harness*."""
    capabilities = yaml.safe_load(
        (_PROJECT_ROOT / "config" / "provider-capabilities.yaml")
        .read_text(encoding="utf-8"))["capabilities"]
    return next(name for name in sorted(capabilities)
                if bool((capabilities[name] or {}).get("roster_in_harness")) is roster_in_harness)


# name_only_reason is only rendered for providers without the in-harness roster (the roster
# drops the "name-only" lines), so the reason case runs on such a provider; the roster
# provider case proves the same save is a no-op there.
_NAME_ONLY_PRE = {"routing-overrides": {"roles": {"tester": {"addressability": "name_only"}}}}
_NAME_ONLY_REASON_DATA = {"roles": {"tester": {
    "addressability": "name_only", "name_only_reason": "Nur ueber das Team"}}}

# (id, pre-config merged before the first sync, routing-section data, in_sync after save)
# False after save: the value changes the generated output (sync needed); True: no effect.
_AC30_CASES = [
    ("priority", {}, {"roles": {"developer": {"priority": 70}}}, False),
    ("addressability", {}, {"roles": {"tester": {"addressability": "name_only"}}}, False),
    ("name_only_reason", {**_NAME_ONLY_PRE, "ai-providers": [_provider_with_roster(False)]},
     _NAME_ONLY_REASON_DATA, False),
    ("orchestrator_only", {}, {"roles": {"tester": {"orchestrator_only": True}}}, False),
    ("intents", {}, {"roles": {"developer": {"intents": ["test", "docs"]}}}, False),
    ("size_class", {}, {"roles": {"tester": {"size_class": "XL"}}}, False),
    ("triggers", {}, {"roles": {"developer": {"triggers": ["Feature zusammenschrauben"]}}}, False),
    ("examples", {}, {"roles": {"developer": {"examples": ["Teste das Feature."]}}}, False),
    ("direct_dispatch", {}, {"roles": {"git": {"direct_dispatch": False}}}, False),
    ("not_for", {}, {"roles": {"developer": {
        "not_for": [{"when": "Bug nur melden", "delegate_to": "feedback"}]}}}, False),
    ("format-json", {}, {"format": "json"}, False),
    ("detail-file", {}, {"detail-file": False}, False),
    ("name_only_reason-roster-provider",
     {**_NAME_ONLY_PRE, "ai-providers": [_provider_with_roster(True)]},
     _NAME_ONLY_REASON_DATA, True),
    ("format-auto-to-compact", {}, {"format": "compact"}, True),
    ("direct_dispatch-while-disabled", {"orchestrator": {"direct-dispatch-enabled": False}},
     {"roles": {"git": {"direct_dispatch": False}}}, True),
]


@pytest.mark.parametrize("case_id,pre,data,expected_after_save", _AC30_CASES,
                         ids=[case[0] for case in _AC30_CASES])
def test_in_sync_follows_each_editable_field(
        synced_baseline, tmp_path: Path, case_id, pre, data, expected_after_save):
    root = tmp_path / "project"
    shutil.copytree(synced_baseline, root, symlinks=True)
    executor = _executor(root)
    if pre:
        path = root / ".meta-config" / "project.yaml"
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        config.update(pre)
        path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True),
                        encoding="utf-8")
        assert _resync(root).returncode == 0
    assert executor.check()["in_sync"] is True, case_id

    handler, _ = _make_handler(root)
    _put_routing(handler, data)
    after_save = executor.check()
    assert after_save["in_sync"] is expected_after_save, (case_id, after_save["output"][-800:])

    assert _resync(root).returncode == 0, case_id
    assert executor.check()["in_sync"] is True, case_id


def test_ac30_cases_cover_every_role_override_key():
    schema = json.loads((_PROJECT_ROOT / "config" / "project-config.schema.json")
                        .read_text(encoding="utf-8"))
    role_keys = schema["properties"]["routing-overrides"]["properties"]["roles"][
        "additionalProperties"]["properties"]
    covered = set()
    for _, _, data, _ in _AC30_CASES:
        for fields in data.get("roles", {}).values():
            covered |= set(fields)
    assert covered == set(role_keys)


# --------------------------------------------------------------------------- #
# Task 14 — UI wiring + WCAG 2.1 AA static assertions                        #
# --------------------------------------------------------------------------- #

HTML = (_PROJECT_ROOT / "docs" / "ui" / "admin-ui.html").read_text(encoding="utf-8")
HELP_REF = (_PROJECT_ROOT / "docs" / "api" / "admin-ui-reference.md").read_text(encoding="utf-8")


def _routing_view() -> str:
    start = HTML.index("async function viewProjectRouting()")
    end = HTML.index("/* --------------------------- Release Checklist", start)
    return HTML[start:end]


def test_ui_nav_router_and_help_wired():
    assert 'route: "/project/routing"' in HTML
    assert 'router.register("/project/routing",         viewProjectRouting)' in HTML
    assert '"project/routing": "project_instance-routing"' in HTML
    assert "<!-- help-id: project_instance-routing -->" in HELP_REF


def test_ui_view_has_role_table_badges_reset_and_server_preview():
    view = _routing_view()
    assert 'el("table"' in view and 'scope: "col"' in view
    assert "Default" in view and "Override" in view
    assert "Reset to default" in view
    assert 'api.get("/api/routing/model")' in view
    assert 'api.post("/api/routing/preview"' in view
    assert "saveProjectSection(\"routing-overrides\"" in view


def test_ui_view_shows_source_per_field():                       # Task 7, IC-11, AC-32
    """Each field badge names its sources from model.sources, never HTML."""
    view = _routing_view()
    assert "sourceLabel(" in view
    assert "(model.sources || {})" in view
    assert "innerHTML" not in view
    assert "const sourceLabel = (name, key) => {" in view
    assert 'if (!raw) return "Default";' in view
    assert 'raw.split(", ").map(' in view
    assert '.join(" + ")' in view
    # The badge carries role + field and keeps the plain "Override" text.
    assert "const sourceBadge = (name, key) => {" in view
    assert "sourceLabel(name, key)" in view
    assert 'kind === "override" ? "Override"' in view


def test_ui_preview_is_debounced_and_accessible():
    view = _routing_view()
    assert "setTimeout" in view and "400" in view
    assert 'role: "status"' in view and '"aria-live": "polite"' in view
    assert 'a11yField(' in view
    assert "Bytes/4" in view or "bytes/4" in view
    assert "tagEditorField(" in view


def test_ui_routing_derives_effective_values_from_server_model():
    """#1593/270: no JS default guesses; source map only labels known kinds."""
    view = _routing_view()
    assert 'if (model.format === v)' in view
    assert 'detailCb.checked = !!model["detail-file"]' in view
    assert "(roles[name] || {})[field]" in view
    for guessed in (
        'overrides.format || "auto"',
        'overrides["detail-file"] !== false',
        'info.addressability || "keyword"',
        'info.size_class || "M"',
    ):
        assert guessed not in view, f"guessed default remains: {guessed}"

    # Source badges distinguish override/default and do not silently default.
    assert 'kind === "override" ? "Override"' in view
    assert ': kind === "default" ? "Default" : "Unknown"' in view
    assert 'source[key] === "override" ? "Override" : "Default"' not in view

    # Reset/save semantics remain: reset deletes override keys, save persists.
    assert "delete overrides.format" in view
    assert 'delete overrides["detail-file"]' in view
    assert "delete overrides.roles[name]" in view
    assert 'saveProjectSection("routing-overrides", overrides, status)' in view


def test_ui_drops_removed_controls():
    view = _routing_view()
    assert "Table in orchestrator" not in view
    assert "table-in-orchestrator" not in view
    assert '"excluded"' not in view
    assert "Auto-sync on save" not in HTML
    assert 'v => admin["auto-sync-on-save"]' not in HTML


def test_ui_priority_is_bounded_and_server_text_is_never_html():
    view = _routing_view()
    assert 'min: "1", max: "100"' in view
    assert "innerHTML" not in view
    assert "async function renderSyncHint(container)" in HTML


# --------------------------------------------------------------------------- #
# Intent routing stage 4, Task 5 — UI: show and accept collisions             #
# --------------------------------------------------------------------------- #

def test_ui_collision_box_shows_both_owners_and_accepts_with_reason():
    view = _routing_view()
    assert "collisionBox(" in view
    assert "Accept overlap" in view and "Withdraw" in view
    assert 'overrides["resolved-collisions"]' in view
    assert 'delete overrides["resolved-collisions"]' in view
    # The reason dialog reuses promptDialog (the "Add pipeline" helper): its
    # input is labelled via aria-label and validation keeps the dialog open.
    assert "promptDialog(" in view and '"Reason"' in view
    assert "A reason is required." in view
    dialog = HTML[HTML.index("function promptDialog("):HTML.index("function hideModal(")]
    assert '"aria-label": label' in dialog
    assert "validate && validate(input.value)" in dialog
    # Focus returns to the triggering button after the dialog closes.
    assert "focusControl(collisionControlId(pair, owner))" in view
    assert "innerHTML" not in view


def test_ui_collision_controls_keep_focus_on_their_own_owner():
    """Browser review F1/F2: one id per owner, focus after accept and withdraw."""
    view = _routing_view()
    # F1: the same pair is rendered in both owner boxes, so the pair alone must
    # not be the DOM id — the owner belongs into the id (WCAG 4.1.1).
    assert "const collisionControlId = (pair, owner) =>" in view
    assert "`routing-collision-${encodeURIComponent(pair)}--${owner}`" in view
    assert "`routing-collision-${encodeURIComponent(pair)}`" not in view
    assert "id: collisionControlId(c.pair, name)" in view
    assert "askReason(c.pair, name, reason => setResolved(" in view
    # F2: withdraw re-renders the table, so the focus target is looked up again
    # after the re-render — otherwise the active element is the page root.
    box = view[view.index("const collisionBox = (name)"):view.index("// ── Findings:")]
    assert "focusControl(collisionControlId(c.pair, name))" in box


def test_ui_collision_withdraw_is_disabled_for_exact_pairs():
    """Review F3: withdrawing an exact pair would only reopen an admin ERROR."""
    box = _routing_view()
    start = box.index("const collisionBox = (name)")
    box = box[start:box.index("// ── Findings:")]
    assert 'const withdrawBlocked = entry && c.rule === "exact";' in box
    # aria-disabled keeps the button focusable (the disabled attribute does
    # not), the click handler still refuses the withdrawal.
    assert '"aria-disabled": withdrawBlocked ? "true" : null' in box
    assert "disabled: withdrawBlocked" not in box
    assert "'disabled'" not in box and ' "disabled"' not in box
    assert "if (withdrawBlocked) return;" in box
    assert '"aria-describedby": withdrawBlocked ?' in box
    assert "Change a trigger first" in box
    assert "innerHTML" not in box


# --------------------------------------------------------------------------- #
# Task 15 — eval generator: routing.triggers, collisions, idempotence        #
# --------------------------------------------------------------------------- #

def _generator():
    spec = importlib.util.spec_from_file_location(
        "gen_role_routing_eval_catalog_test",
        _PROJECT_ROOT / "scripts" / "gen_role_routing_eval_catalog.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_generator_prefers_routing_triggers(monkeypatch):
    """The generator reads ``routing.triggers``/``routing.examples`` (manifest form)."""
    from scripts.lib import routing_source

    gen = _generator()
    roles = {
        "developer": {
            "routing": {"triggers": ["Feature bauen"], "examples": ["Baue Feature X."]},
        },
        "tester": {
            "routing": {"triggers": ["Tests schreiben"], "examples": []},
        },
    }
    monkeypatch.setattr(routing_source, "load_routed_roles", lambda _root: roles)
    cases = gen.generate_catalog(_PROJECT_ROOT)["cases"]
    tasks = [c["task"] for c in cases]
    assert any("Feature bauen" in t for t in tasks)
    assert any("Baue Feature X." in t for t in tasks)
    assert any("Tests schreiben" in t for t in tasks)


def test_generator_collision_report_and_idempotence():
    gen = _generator()
    catalog = gen.generate_catalog(_PROJECT_ROOT)
    assert len(catalog["cases"]) >= 55
    again = gen.generate_catalog(_PROJECT_ROOT)
    assert gen.render_catalog(catalog) == gen.render_catalog(again)
    report = gen.collision_report(catalog)
    assert report  # the framework has known overlap tokens (IC-29)
    assert all(len(item["owners"]) >= 2 for item in report)
    assert all(item["token"] for item in report)
    # Every reported collision has explicit ASK + per-owner disambiguation cases.
    ids = {c["id"] for c in catalog["cases"]}
    for item in report:
        slug = item["token"].replace(" ", "-")
        assert f"rc-{slug}-ask" in ids
        for owner in item["owners"]:
            assert any(cid.startswith(f"rc-{slug}-{owner}-") for cid in ids)


def test_committed_catalog_matches_generator():
    gen = _generator()
    committed = (_PROJECT_ROOT / "tests" / "routing-llm-eval" / "roles"
                 / gen.GENERATED_NAME).read_bytes()
    assert committed == gen.render_catalog(gen.generate_catalog(_PROJECT_ROOT)).encode("utf-8")


def test_list_cases_lists_role_cases_without_llm(tmp_path: Path):
    """AC-R8 (decision 5): `list_cases.py` is the dry listing, no run_eval.sh."""
    catalog = (_PROJECT_ROOT / "tests" / "routing-llm-eval" / "roles"
               / "catalog.generated.yaml")
    result = subprocess.run(
        [sys.executable, str(_PROJECT_ROOT / "tests" / "routing-llm-eval" / "list_cases.py"),
         str(catalog)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    expected = len((__import__("yaml").safe_load(catalog.read_text()) or {}).get("cases", []))
    assert len(lines) == expected
    assert all(line.split("\x1f")[0].startswith(("rk-", "rx-", "rn-", "rc-", "kp-")) for line in lines)


# --------------------------------------------------------------------------- #
# Intent routing stage 3, Task 6 — schema and admin API                       #
# --------------------------------------------------------------------------- #

def _put(handler, section, data):
    handler._read_body = lambda: {"section": section, "data": data}
    handler._write_project_section()


def test_routing_extensions_is_writable_section():
    assert "routing-extensions" in admin_server.PROJECT_WRITABLE_SECTIONS
    assert "routing-extensions" in admin_server.RoutingService.DRAFT_SECTIONS


def test_valid_extension_is_saved_and_shown_with_its_source(tmp_path):
    handler, captured = _make_handler(tmp_path)
    data = {"schema": 1, "roles": {"tester": {"triggers": ["Regressionslauf"]}}}
    _put(handler, "routing-extensions", data)
    assert handler.config_manager.read("project")["routing-extensions"] == data
    model = handler._routing_service().get_model()
    assert "Regressionslauf" in model["roles"]["tester"]["triggers"]
    assert model["sources"]["tester.triggers"] == "framework, extension"
    # ``source`` keeps the coarse default/override classification.
    assert model["source"]["roles.tester.triggers"] == "default"


@pytest.mark.parametrize("data", [
    {"roles": {"tester": {"triggers": ["X1"]}}},
    {"schema": 1, "roles": {"tester": {"priority": 70}}},
    {"schema": 1, "roles": {"tseter": {"triggers": ["X1"]}}},
])
def test_invalid_extension_is_rejected_and_nothing_is_written(tmp_path, data):
    handler, _captured = _make_handler(tmp_path)
    _put(handler, "routing-overrides", {"roles": {"tester": {"priority": 60}}})
    before = _project_file(tmp_path).read_bytes()
    with pytest.raises(ValueError, match="routing\\."):
        _put(handler, "routing-extensions", data)
    assert _project_file(tmp_path).read_bytes() == before


def test_preview_accepts_routing_extensions_and_shows_the_trigger(tmp_path):
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {})
    payload = _post_preview(handler, captured, {
        "routing-extensions": {"schema": 1, "roles": {"tester": {
            "triggers": ["Regressionslauf"]}}}})
    assert payload["violations"] == []
    assert "Regressionslauf" in payload["block"]


@pytest.mark.parametrize("draft", [[], 5])
def test_preview_rejects_non_mapping_routing_extensions(tmp_path, draft):
    handler, captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {})
    with pytest.raises(ValueError, match="routing-extensions"):
        _post_preview(handler, captured, {"routing-extensions": draft})


def test_get_model_shows_project_role_routing_with_its_source(tmp_path):
    handler, _captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {"project-roles": {
        "billing": {"short_desc": "Fachwissen Abrechnung", "routing": {
            "schema": 1, "addressability": "keyword", "triggers": ["SEPA"]}}}})
    model = handler._routing_service().get_model()
    assert "SEPA" in model["roles"]["billing"]["triggers"]
    assert model["sources"]["billing.triggers"] == "project"
    assert model["source"]["roles.billing.triggers"] == "default"


@pytest.mark.parametrize("routing", [
    {"schema": 2, "triggers": ["SEPA"]},
    {"schema": 1, "roles": {"tester": {"triggers": ["X1"]}}},
    {"schema": 1, "priority": 200, "triggers": ["SEPA"]},
])
def test_guard_rejects_invalid_project_role_routing(tmp_path, routing):
    handler, _captured = _make_handler(tmp_path)
    existing = {"project-roles": {"billing": {"short_desc": "Fachwissen Abrechnung"}}}
    candidate = {"project-roles": {"billing": {
        "short_desc": "Fachwissen Abrechnung", "routing": routing}}}
    with pytest.raises(ValueError, match=r"routing\."):
        handler._guard_routing_overrides_write(existing, candidate)


def test_guard_accepts_valid_project_role_routing(tmp_path):
    handler, _captured = _make_handler(tmp_path)
    existing = {"project-roles": {"billing": {"short_desc": "Fachwissen Abrechnung"}}}
    candidate = {"project-roles": {"billing": {
        "short_desc": "Fachwissen Abrechnung",
        "routing": {"schema": 1, "addressability": "keyword", "triggers": ["SEPA"]}}}}
    handler._guard_routing_overrides_write(existing, candidate)


def test_routing_extensions_schema_and_validator_agree():
    from scripts.lib import routing_fragments as rf
    from scripts.lib import routing_manifest as rm

    schema = json.loads((_PROJECT_ROOT / "config/project-config.schema.json")
                        .read_text(encoding="utf-8"))
    extension = schema["properties"]["routing-extensions"]
    assert extension["additionalProperties"] is False
    assert set(extension["properties"]) == set(rf._ENVELOPE)
    assert set(extension.get("required", [])) == {"schema"}
    assert {item["required"][0] for item in extension.get("anyOf", [])} == {
        "roles", "selections", "path-groups", "complexity"}
    assert extension["properties"]["schema"]["enum"] == [rm.SCHEMA_VERSION]
    contribution = extension["properties"]["roles"]["additionalProperties"]
    assert contribution["additionalProperties"] is False
    assert set(contribution["properties"]) == set(rm._FIELDS["contribution"])
    assert contribution.get("required") == ["triggers"]


def test_stage_selection_fields_in_schema_match_the_validator():
    from scripts.lib.pipelines import _STAGE_SHAPE, check_pipeline_config

    schema = json.loads((_PROJECT_ROOT / "config/project-config.schema.json")
                        .read_text(encoding="utf-8"))
    stage_item = schema["$defs"]["stageItem"]
    stage_override = schema["$defs"]["stageOverride"]
    for field in ("select", "rework_from"):
        assert field in stage_item["properties"]
        assert stage_item["properties"][field] == {"type": "string"}
        assert _STAGE_SHAPE[field] is str
        assert stage_override["properties"][field] == {
            "anyOf": [{"type": "null"},
                      {"$ref": f"#/$defs/stageItem/properties/{field}"}]}
        assert field not in stage_item.get("required", [])
        assert field not in stage_override.get("required", [])
    jsonschema = pytest.importorskip("jsonschema")
    item_validator = jsonschema.Draft7Validator(
        {"$ref": "#/$defs/stageItem", **schema})
    override_validator = jsonschema.Draft7Validator(
        {"$ref": "#/$defs/stageOverride", **schema})
    cases = [
        {"id": "s", "agent": "developer", "task": "t", "mode": "sequential",
         "select": "review"},
        {"id": "u", "agent": "developer", "task": "t", "mode": "loop",
         "loop": {"generator": "developer", "critic": "code-reviewer",
                  "max_iterations": 2},
         "rework_from": "s"},
    ]
    for stage in cases:
        fields = {key: stage[key] for key in ("select", "rework_from") if key in stage}
        valid = item_validator.is_valid(stage)
        findings = check_pipeline_config(
            {"p": {"stages": [stage] if "rework_from" not in stage
                   else [{"id": "s", "agent": "developer", "task": "t"}, stage]}},
            {}, known_roles={"developer", "code-reviewer"}, reflection_pairs=[],
            selections={"review"})
        assert valid and not findings
        bad = {**stage,
               **{key: 1 for key in fields}}
        assert not item_validator.is_valid(bad)
        assert any(".select" in f or ".rework_from" in f for f in check_pipeline_config(
            {"p": {"stages": [bad] if "rework_from" not in bad else [
                {"id": "s", "agent": "developer", "task": "t"}, bad]}},
            {}, known_roles={"developer", "code-reviewer"}, reflection_pairs=[],
            selections={"review"}))
    assert override_validator.is_valid({"select": "review", "rework_from": None})
    assert not override_validator.is_valid({"select": 1})


@pytest.mark.parametrize("kind,node_path", [
    ("project-role", ("$defs", "projectRole", "properties", "routing")),
])
def test_project_role_routing_schema_and_validator_agree(kind, node_path):
    from scripts.lib import routing_manifest as rm

    schema = json.loads((_PROJECT_ROOT / "config/project-config.schema.json")
                        .read_text(encoding="utf-8"))
    node = schema
    for key in node_path:
        node = node[key]
    assert node["additionalProperties"] is False
    assert set(node["properties"]) == set(rm._FIELDS[kind]) | {"schema"}
    assert node["properties"]["schema"]["enum"] == [rm.SCHEMA_VERSION]


_ROUTING_AGREEMENT_CASES = {
    "contribution": [
        ("triggers", ["Regressionslauf"]), ("triggers", []), ("triggers", ["x"]),
        ("triggers", [f"T{n}" for n in range(13)]), ("triggers", "ok"), ("triggers", [1]),
        ("priority", 70),
    ],
    "project-role": [
        ("triggers", ["SEPA"]), ("triggers", []), ("triggers", "ok"),
        ("examples", {"de": ["Rechnung prüfen."]}), ("examples", {"de": "x"}),
        ("priority", 1), ("priority", 0), ("priority", 101), ("priority", True),
        ("addressability", "keyword"), ("addressability", "name_only"),
        ("addressability", "excluded"),
        ("size_class", "XL"), ("size_class", "XXL"),
        ("parallel", True), ("parallel", "no"),
        ("direct_dispatch_order", 3), ("direct_dispatch_order", "3"),
        ("direct_dispatch_operation", "run"), ("direct_dispatch_operation", "x" * 251),
        ("orchestrator_only", False), ("orchestrator_only", "no"),
    ],
}


@pytest.mark.parametrize("kind", ["contribution", "project-role"])
def test_schema_and_validator_agree_on_routing_blocks(kind):
    jsonschema = pytest.importorskip("jsonschema")
    from scripts.lib import routing_manifest as rm

    schema = json.loads((_PROJECT_ROOT / "config/project-config.schema.json")
                        .read_text(encoding="utf-8"))
    node = (schema["properties"]["routing-extensions"]["properties"]["roles"][
                "additionalProperties"] if kind == "contribution"
            else schema["$defs"]["projectRole"]["properties"]["routing"])
    validator = jsonschema.Draft7Validator(node)
    for field, value in _ROUTING_AGREEMENT_CASES[kind]:
        findings = rm._entry_findings({field: value}, kind, {})
        by_schema = validator.is_valid({field: value})
        assert by_schema == (not findings), (kind, field, value)


# --------------------------------------------------------------------------- #
# Stage-3 review rework: plugin overlay guards (m-03, m-05)                   #
# --------------------------------------------------------------------------- #

def test_guard_plugin_overlay_write_rejects_framework_plugin_routing(tmp_path):
    """AC-19/m-03: PLUGIN_OVERRIDE_FORBIDDEN is enforced at the write guard."""
    handler, _captured = _make_handler(tmp_path)
    framework_id = sorted(handler._framework_plugin_ids())[0]
    with pytest.raises(ValueError, match="PLUGIN_OVERRIDE_FORBIDDEN"):
        handler._guard_plugin_overlay_write("plugin-catalog", {
            "plugins": {framework_id: {"routing": {"schema": 1, "roles": {
                "developer": {"triggers": ["X1"]}}}}}})


def test_guard_rejects_activation_of_plugin_with_invalid_routing(tmp_path):
    """m-05: activating a stored plugin whose fragment is invalid is rejected."""
    handler, _captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {"plugin-catalog": {"plugins": {
        "my-tool": {"kind": "cli-tool", "routing": {
            "schema": 1, "roles": {"tester": {"triggers": ["OWASP"]}}}}}}})
    before = _project_file(tmp_path).read_bytes()
    with pytest.raises(ValueError, match=r"routing\.protected-trigger"):
        _put(handler, "plugins", {"my-tool": {"enabled": True}})
    assert _project_file(tmp_path).read_bytes() == before


def test_guard_accepts_activation_of_plugin_with_valid_routing(tmp_path):
    """m-05: activating a stored plugin with a valid fragment stays saveable."""
    handler, _captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {"plugin-catalog": {"plugins": {
        "my-tool": {"kind": "cli-tool", "routing": {
            "schema": 1, "roles": {"tester": {"triggers": ["LocalTool"]}}}}}}})
    _put(handler, "plugins", {"my-tool": {"enabled": True}})
    assert handler.config_manager.read("project")["plugins"] == {
        "my-tool": {"enabled": True}}
    handler._validate_plugin_overlay_overrides({
        "my-tool": {"kind": "cli-tool", "routing": {
            "schema": 1, "roles": {"tester": {"triggers": ["LocalTool"]}}}}})


def test_project_plugin_catalog_file_guard_rejects_invalid_routing(tmp_path):
    """m-05: the separate project plugin-catalog file route validates too."""
    handler, _captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {"plugins": {"my-tool": {"enabled": True}}})
    with pytest.raises(ValueError, match=r"routing\.protected-trigger"):
        handler._validate_plugin_overlay_overrides({
            "my-tool": {"kind": "cli-tool", "routing": {
                "schema": 1, "roles": {"tester": {"triggers": ["OWASP"]}}}}})


def test_preview_accepts_a_stored_value_that_saving_tolerates(tmp_path: Path):   # R-08
    handler, captured = _make_handler(tmp_path)
    section = {"overrides": {"quick-fix": {"stages": "x"}}}
    handler.config_manager.write("project", {"quality-pipelines": section})
    result = _post_preview(handler, captured, {"quality-pipelines": section})
    assert result["provider"] == "Claude"


@pytest.mark.parametrize("overrides", [
    {"complexity": {"default": "Gone"}},
    {"selections": {"implement": {"cells": [
        {"size": "S", "level": "Gone", "role": "developer", "replaces": "developer"}]}}},
])
def test_saving_a_drifted_scale_is_rejected(tmp_path: Path, overrides):
    """A sync tolerates a lost class with a warning, a new save does not (IC-17)."""
    handler, _captured = _make_handler(tmp_path)
    handler.config_manager.write("project", {"version": "1.2.3"})
    before = _project_file(tmp_path).read_bytes()
    with pytest.raises(ValueError, match="routing.scale-drift"):
        _put_routing(handler, overrides)
    assert _project_file(tmp_path).read_bytes() == before
