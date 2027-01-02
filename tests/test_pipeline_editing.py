"""Pipeline write API (spec IC-16, plan task 18): validation, base hash, dry run,
comment protection and protection of used pipelines and reflection pairs.

Every test works on a throw-away copy of ``config/role-defaults.yaml`` and
``.meta-config/project.yaml``; the repository files are never written.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import importlib.util
import io
import json
import re
import shutil
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "tests"))

from lib.pipelines import (  # noqa: E402
    PIPELINE_MODES, _PIPELINE_SHAPE, _REQUIRED_STAGE_FIELDS, _STAGE_SHAPE, apply_overrides,
    is_valid_pipeline_name)
from test_ui_batch_4_1593_1594 import (  # noqa: E402
    _JS_ROUTING_DOM, _ROUTING_STUBS, _html, _routing_js, _run_editor, _run_node, _slice,
)


def _load_admin_server():
    spec = importlib.util.spec_from_file_location(
        "admin_server_pipeline_editing", REPO_ROOT / "scripts" / "admin-server.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_pipeline_editing"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()

SECTION_URL = "/api/config/project/section"
STAGE = {"id": "s", "agent": "developer", "task": "t"}


class Api:
    """Drives do_GET/do_PUT/do_POST/do_DELETE without sockets."""

    def __init__(self, root: Path) -> None:
        self.framework = root / "config" / "role-defaults.yaml"
        self.project = root / ".meta-config" / "project.yaml"

    def __call__(self, method: str, path: str, body=None) -> tuple:
        cls = admin_server.AdminRequestHandler
        handler, reply = cls.__new__(cls), {}
        handler.path = path
        handler._check_token = handler._check_origin = lambda: None
        handler._send_json = lambda payload, status=200, **_kw: reply.update(
            payload=payload, status=status)
        raw = b"" if body is None else json.dumps(body).encode("utf-8")
        handler.headers = {"Content-Length": str(len(raw))}
        handler.rfile = io.BytesIO(raw)
        getattr(handler, f"do_{method}")()
        return reply["status"], reply["payload"]

    def snapshot(self) -> dict:
        """Name and bytes of every file next to both configs (also backups)."""
        return {str(p): p.read_bytes() for parent in (self.framework.parent, self.project.parent)
                for p in parent.rglob("*") if p.is_file()}

    def write_project(self, text: str) -> None:
        self.project.write_text(text, encoding="utf-8")

    def set_section(self, section) -> None:
        self.write_project(yaml.safe_dump(
            {"project": {"name": "demo"}, "quality-pipelines": section}, sort_keys=False))

    def save_section(self, data, query: str = "", section: str = "quality-pipelines") -> tuple:
        return self("PUT", SECTION_URL + query, {"section": section, "data": data})

    def pipelines(self) -> dict:
        return self("GET", "/api/pipelines")[1]["pipelines"]

    def pairs(self) -> list:
        return self("GET", "/api/reflection-pairs")[1]["reflection_pairs"]


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Api:
    (tmp_path / "config").mkdir()
    (tmp_path / ".meta-config").mkdir()
    for name in ("role-defaults.yaml", "project-config.schema.json"):
        shutil.copyfile(REPO_ROOT / "config" / name, tmp_path / "config" / name)
    (tmp_path / "config" / "routing").mkdir()
    shutil.copyfile(REPO_ROOT / "config" / "routing" / "manifest.yaml",
                    tmp_path / "config" / "routing" / "manifest.yaml")
    _set_mode(monkeypatch, tmp_path, "super_admin")
    client = Api(tmp_path)
    client.write_project("project:\n  name: demo\n")
    return client


def _set_mode(monkeypatch, root: Path, mode: str) -> None:
    cls = admin_server.AdminRequestHandler
    monkeypatch.setattr(cls, "root", root, raising=False)
    monkeypatch.setattr(cls, "mode", mode, raising=False)
    monkeypatch.setattr(cls, "config_manager", admin_server.ConfigManager(root, mode=mode),
                        raising=False)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------- #
# GET                                                                         #
# --------------------------------------------------------------------------- #

def test_get_returns_effective_state_origins_and_hashes(api: Api):
    section = {
        "overrides": {"quick-fix": {"stages": {"fix": {"task": "changed"}}},
                      "se-cascade": {"enabled": False}},
        "custom-pipelines": {"mine": {"stages": [STAGE]}}}
    api.set_section(section)
    status, reply = api("GET", "/api/pipelines")
    assert status == 200
    framework = yaml.safe_load(api.framework.read_text(encoding="utf-8"))["quality_pipelines"]
    assert reply["pipelines"] == framework
    assert reply["project"] == section
    assert reply["effective"]["quick-fix"]["stages"][1]["task"] == "changed"
    assert "mine" in reply["effective"] and "se-cascade" not in reply["effective"]
    assert {name: reply["origins"][name] for name in ("quick-fix", "se-cascade", "mine", "bugfix")} \
        == {"quick-fix": "override", "se-cascade": "override", "mine": "custom",
            "bugfix": "framework"}
    assert reply["base_hash"] == {"framework": _sha(api.framework), "project": _sha(api.project)}


# --------------------------------------------------------------------------- #
# Used entries                                                                #
# --------------------------------------------------------------------------- #

def test_bulk_put_missing_used_pipeline_is_409_with_users(api: Api):         # AC-61
    """Review focus 4: an incomplete bulk PUT must not drop a used pipeline."""
    api.set_section({
        "overrides": {"quick-fix": {"description": "d"}},
        "custom-pipelines": {"mine": {"stages": [
            {"id": "sub", "mode": "run_pipeline", "run_pipeline": "quick-fix"}]}}})
    pipelines = api.pipelines()
    pipelines["caller"] = {"stages": [
        {"id": "sub", "mode": "run_pipeline", "run_pipeline": "quick-fix"}]}
    assert api("PUT", "/api/pipelines", {"pipelines": pipelines})[0] == 200
    before = api.snapshot()
    users = ["quality-pipelines.custom-pipelines.mine.stages.sub",
             "quality-pipelines.overrides.quick-fix",
             "quality_pipelines.caller.stages.sub"]

    del pipelines["quick-fix"]
    status, reply = api("PUT", "/api/pipelines", {"pipelines": pipelines})
    assert (status, reply["error"], reply["used_by"]) == (409, "in_use", users)
    # Same protection for DELETE, for a dry run and with a current hash.
    for query in ("", "?dry_run=1", f"?base_hash={_sha(api.framework)}"):
        status, reply = api("DELETE", f"/api/pipelines/quick-fix{query}")
        assert (status, reply["error"], reply["used_by"]) == (409, "in_use", users)
    assert api.snapshot() == before


def test_bulk_put_missing_used_reflection_pair_is_409_with_users(api: Api):  # AC-61
    api.write_project(
        "quality-pipelines:\n  overrides:\n    refactor:\n      stages:\n"
        "        review: {loop_ref: concept-specify-loop}\n"
        "reflection-pairs:\n  overrides:\n    concept-specify-loop: {max_iterations: 2}\n")
    before = api.snapshot()
    users = ["quality-pipelines.overrides.refactor.stages.review",
             "quality_pipelines.concept-driven-dev.stages.review",
             "reflection-pairs.overrides.concept-specify-loop"]
    remaining = [pair for pair in api.pairs() if pair["id"] != "concept-specify-loop"]
    status, reply = api("PUT", "/api/reflection-pairs", {"reflection_pairs": remaining})
    assert (status, reply["error"], reply["used_by"]) == (409, "in_use", users)
    status, reply = api("DELETE", "/api/reflection-pairs/concept-specify-loop")
    assert (status, reply["error"], reply["used_by"]) == (409, "in_use", users)
    assert api.snapshot() == before


def test_renaming_used_pair_is_409(api: Api):                                # AC-61
    before, pairs = api.snapshot(), api.pairs()
    next(p for p in pairs if p["id"] == "task-req-review-loop")["id"] = "renamed"
    status, reply = api("PUT", "/api/reflection-pairs", {"reflection_pairs": pairs})
    assert (status, reply["error"]) == (409, "in_use")
    assert reply["used_by"] == ["quality_pipelines.concept-driven-dev.stages.review-req"]
    assert api.snapshot() == before


def test_deleting_unused_pipeline_works(api: Api):
    status, reply = api("DELETE", "/api/pipelines/docs-update")
    assert (status, reply["deleted"]) == (200, "docs-update")
    assert reply["base_hash"] == _sha(api.framework)
    assert "docs-update" not in api.pipelines()
    assert api("DELETE", "/api/reflection-pairs/dev-review-loop")[0] == 200
    assert api("DELETE", "/api/pipelines/docs-update")[0] == 404


def test_removing_used_custom_pipeline_from_project_is_409(api: Api):        # AC-61
    section = {"custom-pipelines": {
        "mine": {"stages": [STAGE]},
        "caller": {"stages": [{"id": "sub", "mode": "run_pipeline", "run_pipeline": "mine"}]}}}
    api.set_section(section)
    before = api.snapshot()
    del section["custom-pipelines"]["mine"]
    status, reply = api.save_section(section)
    assert (status, reply["error"]) == (409, "in_use")
    assert reply["used_by"] == ["quality-pipelines.custom-pipelines.caller.stages.sub"]
    assert api.snapshot() == before
    assert api.save_section({"custom-pipelines": {}})[0] == 200  # both at once is fine


def test_delegate_users_names_every_entry():
    roles = {"planner": {"not_for": [{"when": "Bug beheben", "delegate_to": "pipeline:bugfix"}]},
             "broken": {"not_for": "x"}, "other": None}
    assert admin_server.delegate_users(roles, "routing-overrides.roles", "bugfix") == [
        "routing-overrides.roles.planner.not_for"]
    assert admin_server.delegate_users(None, "x", "bugfix") == []


def test_removing_a_used_project_selection_is_409_with_users(api: Api):
    """AC-61; names stages of overrides and own pipelines too (AC-62)."""
    rule = {"id": "x-docs", "paths": ["docs/**"], "roles": ["documenter"]}
    api.write_project(yaml.safe_dump({
        "project": {"name": "demo"},
        "routing-extensions": {"schema": 1, "selections": {
            "papers": {"pick": "all", "rules": [rule]}}},
        "quality-pipelines": {
            "overrides": {"bugfix": {"stages": {"review": {"select": "papers"}}}},
            "custom-pipelines": {"own": {"stages": [
                {**STAGE, "mode": "sequential", "select": "papers"}]}}}}, sort_keys=False))
    before = api.project.read_bytes()
    status, reply = api.save_section(
        {"schema": 1, "roles": {"tester": {"triggers": ["X1"]}}},
        section="routing-extensions")
    assert (status, reply["error"]) == (409, "in_use")
    assert reply["used_by"] == [
        "quality-pipelines.custom-pipelines.own.stages.s",
        "quality-pipelines.overrides.bugfix.stages.review"]
    assert api.project.read_bytes() == before


def test_dropping_a_framework_selection_extension_is_not_a_removal(api: Api):
    api.write_project(yaml.safe_dump({
        "project": {"name": "demo"},
        "routing-extensions": {"schema": 1, "selections": {
            "review": {"rules": [
                {"id": "x-docs", "paths": ["docs/**"], "roles": ["documenter"]}]}}}},
        sort_keys=False))
    status, reply = api.save_section(
        {"schema": 1, "roles": {"tester": {"triggers": ["X1"]}}},
        section="routing-extensions")
    assert status == 200, reply


def test_select_endpoint_answers_like_the_function(api: Api):
    status, body = api("POST", "/api/routing/select",
                       {"selection": "review", "files": ["src/auth/login.ts"]})
    assert status == 200 and "security-auditor" in body["roles"] + body["inactive"]
    assert api("POST", "/api/routing/select", {"task": "Prüfe das"})[0] == 400


def test_select_endpoint_rejects_bad_input_and_accepts_optional_fields(api: Api):
    for body in ({"selection": "review", "files": "x"},
                 {"selection": "review", "files": [1]},
                 {"selection": "", "files": []},
                 {"selection": "nope", "files": []},
                 {"selection": "review", "files": [], "size": 1}):
        assert api("POST", "/api/routing/select", body)[0] == 400, body
    status, body = api("POST", "/api/routing/select",
                       {"selection": "review", "files": [], "size": "S", "complexity": "C2"})
    assert status == 200 and set(body) == {
        "roles", "inactive", "undecided", "reasons", "complexity"}


def test_pipeline_uses_a_project_selection_and_rejects_a_missing_one(api: Api):
    rule = {"id": "x-docs", "paths": ["docs/**"], "roles": ["documenter"]}
    api.write_project(yaml.safe_dump({
        "project": {"name": "demo"},
        "routing-extensions": {"schema": 1, "selections": {
            "papers": {"pick": "all", "rules": [rule]}}}}, sort_keys=False))
    status, reply = api.save_section({"custom-pipelines": {"own": {"stages": [
        {**STAGE, "mode": "sequential", "select": "papers"}]}}})
    assert status == 200, reply
    status, reply = api.save_section({"custom-pipelines": {"own": {"stages": [
        {**STAGE, "mode": "sequential", "select": "gone"}]}}})
    assert (status, reply["error"]) == (400, "bad_request")
    assert any("unknown selection" in error and "gone" in error
               for error in reply["errors"]), reply


def test_delegated_custom_pipeline_cannot_be_removed(api: Api):
    """Project: removing a custom pipeline that not_for points at answers 409."""
    api.write_project(yaml.safe_dump({
        "project": {"name": "demo"},
        "quality-pipelines": {"custom-pipelines": {"mine": {"stages": [STAGE]}}},
        "routing-overrides": {"roles": {"planner": {"not_for": [
            {"when": "Eigener Ablauf", "delegate_to": "pipeline:mine"}]}}}}, sort_keys=False))
    before = api.snapshot()
    status, reply = api.save_section({})
    assert status == 409
    assert reply["used_by"] == ["routing-overrides.roles.planner.not_for"]
    assert api.snapshot() == before


# --------------------------------------------------------------------------- #
# base_hash                                                                   #
# --------------------------------------------------------------------------- #

def test_stale_base_hash_is_409_and_file_identical(api: Api):
    before, pipeline = api.snapshot(), {"stages": [STAGE]}
    requests = [
        ("PUT", "/api/pipelines", {"pipelines": api.pipelines()}),
        ("PUT", "/api/pipelines/new", pipeline),
        ("DELETE", "/api/pipelines/docs-update", None),
        ("PUT", "/api/reflection-pairs", {"reflection_pairs": api.pairs()}),
        ("PUT", "/api/reflection-pairs/dev-review-loop", api.pairs()[0]),
        ("DELETE", "/api/reflection-pairs/dev-review-loop", None),
        ("PUT", SECTION_URL, {"section": "quality-pipelines", "data": {}}),
    ]
    for method, path, body in requests:
        for query in (f"base_hash={'0' * 64}", "base_hash="):
            status, reply = api(method, f"{path}?{query}", body)
            assert (status, reply["error"]) == (409, "stale"), (method, path, query)
    assert api.snapshot() == before

    first = _sha(api.framework)
    status, reply = api("PUT", f"/api/pipelines/new?base_hash={first}", pipeline)
    assert (status, reply["base_hash"]) == (200, _sha(api.framework))
    assert api("PUT", f"/api/pipelines/other?base_hash={first}", pipeline)[0] == 409
    assert api("PUT", f"/api/pipelines/other?base_hash={reply['base_hash']}", pipeline)[0] == 200


def test_check_and_write_run_under_both_locks(api: Api, monkeypatch):
    """A framework save also reads project.yaml, so it holds both locks."""
    seen, real = [], admin_server.ConfigManager._backup

    def _backup(path):
        seen.append((admin_server._ROLE_DEFAULTS_WRITE_LOCK.locked(),
                     admin_server._PROJECT_CONFIG_WRITE_LOCK.locked()))
        return real(path)

    monkeypatch.setattr(admin_server.ConfigManager, "_backup", staticmethod(_backup))
    assert api("PUT", "/api/pipelines/new", {"stages": [STAGE]})[0] == 200
    assert api.save_section({"custom-pipelines": {"mine": {"stages": [STAGE]}}})[0] == 200
    assert seen == [(True, True), (False, True)]
    assert api("PUT", "/api/pipelines/bad", {"stages": [{**STAGE, "mode": "x"}]})[0] == 400
    assert not admin_server._ROLE_DEFAULTS_WRITE_LOCK.locked()
    assert not admin_server._PROJECT_CONFIG_WRITE_LOCK.locked()


# --------------------------------------------------------------------------- #
# IC-16 table                                                                 #
# --------------------------------------------------------------------------- #

def _custom(**stage) -> dict:
    return {"custom-pipelines": {"c": {"stages": [{**STAGE, **stage}]}}}


def _fix(**stage) -> dict:
    return {"overrides": {"quick-fix": {"stages": {"fix": stage}}}}


SAVE_REJECT_CASES = [
    pytest.param(_custom(mode="agent_decision"), "pipeline.unknown-mode", id="unknown-mode"),
    pytest.param(_custom(optional="yes"), "pipeline.invalid-type", id="wrong-type"),
    pytest.param(_custom(agent=""), "pipeline.missing-field", id="missing-field"),
    pytest.param(_custom(agent="nobody"), "pipeline.invalid", id="unknown-role"),
    pytest.param(_fix(mode="loop", loop={"max_iterations": 5}), "pipeline.missing-field",
                 id="partial-loop"),
    pytest.param(_custom(mode="loop", loop_ref="dev-review-loop",
                         loop={"generator": "developer", "critic": "code-reviewer"}),
                 "pipeline.invalid", id="loop-and-loop-ref"),
    pytest.param(_custom(mode="loop", loop_ref="gone"), "pipeline.invalid", id="unknown-pair"),
    pytest.param(_custom(mode="loop", loop={"generator": "developer", "critic": "code-reviewer",
                                            "max_iterations": 0}),
                 "pipeline.out-of-range", id="out-of-range"),
    pytest.param({"overrides": {"gone": {"description": "d"}}}, "pipeline.stale-override",
                 id="unknown-override-pipeline"),
    pytest.param({"overrides": {"quick-fix": {"stages": {"typo": {"task": "t"}}}}},
                 "pipeline.incomplete-stage", id="unknown-stage-id"),
    pytest.param({"overrides": {"quick-fix": 1}}, "pipeline.invalid-type", id="no-mapping"),
    pytest.param(["x"], "pipeline.invalid-type", id="section-no-mapping"),
    pytest.param(_fix(id="commit"), "pipeline.id-mismatch", id="id-differs-from-key"),
    pytest.param(_fix(id="commit"), "pipeline.duplicate-id", id="id-duplicated-by-body"),
    pytest.param({"overrides": {"quick-fix": {"stages": {"new": {**STAGE, "id": "fix"}}}}},
                 "pipeline.duplicate-id", id="new-key-duplicates-id"),
    pytest.param({"custom-pipelines": {"c": {"stages": [STAGE, STAGE]}}},
                 "pipeline.duplicate-id", id="list-form-duplicate-id"),
]


@pytest.mark.parametrize("data,code", SAVE_REJECT_CASES)
def test_rejected_save_is_400_and_file_identical(api: Api, data, code):
    """Every 1c row that blocks a save; a custom pipeline also as framework pipeline."""
    before = api.snapshot()
    replies = [api.save_section(data)]
    custom = data.get("custom-pipelines") if isinstance(data, dict) else None
    if custom:
        replies += [api("PUT", "/api/pipelines/c", custom["c"]),
                    api("PUT", "/api/pipelines", {"pipelines": {**api.pipelines(), **custom}})]
    for status, reply in replies:
        assert (status, reply["error"]) == (400, "bad_request")
        assert [e for e in reply["errors"] if e.startswith(f"{code}: ")], reply
        assert reply["errors"][0] in reply["detail"]
    assert api.snapshot() == before


def test_malformed_ids_are_400_not_500(api: Api):
    """The user search must survive ids that cannot be a dict key."""
    before, bad = api.snapshot(), {"stages": [{**STAGE, "id": ["x"]}]}
    pipelines = {**api.pipelines(), "c": bad}
    del pipelines["docs-update"]
    assert api("PUT", "/api/pipelines", {"pipelines": pipelines})[0] == 400
    assert api.save_section({"custom-pipelines": {"c": bad}})[0] == 400
    status, reply = api("PUT", "/api/reflection-pairs", {"reflection_pairs": [{"id": ["x"]}]})
    assert (status, reply["error"]) == (409, "in_use")
    assert api.snapshot() == before


def test_project_section_write_uses_same_check(api: Api):
    """Project roles and project reflection-pair overrides are part of the check."""
    api.write_project(
        "project-roles:\n  my-role: {short_desc: x}\n"
        "reflection-pairs:\n  overrides:\n    dev-review-loop: {enabled: false}\n")
    status, _reply = api.save_section(_custom(agent="my-role"))
    assert status == 200
    assert yaml.safe_load(api.project.read_text(encoding="utf-8"))["quality-pipelines"] \
        == _custom(agent="my-role")
    status, reply = api.save_section(_custom(mode="loop", loop_ref="dev-review-loop"))
    assert status == 400 and "dev-review-loop" in reply["errors"][0]


def test_full_document_save_uses_same_check(api: Api):
    before = api.snapshot()
    status, reply = api("PUT", "/api/config/project",
                        {"quality-pipelines": _custom(mode="agent_decision")})
    assert status == 400
    assert reply["errors"][0].startswith("pipeline.unknown-mode: custom: ")
    assert api.snapshot() == before
    assert api("PUT", "/api/config/project", {"quality-pipelines": _custom()})[0] == 200


def test_full_role_defaults_save_uses_same_check(api: Api):
    """The raw editor of role-defaults.yaml is a second writer of both sections."""
    document = yaml.safe_load(api.framework.read_text(encoding="utf-8"))
    before = api.snapshot()
    bad = copy.deepcopy(document)
    bad["quality_pipelines"]["quick-fix"]["stages"][1]["mode"] = "agent_decision"
    status, reply = api("PUT", "/api/config/role-defaults", bad)
    assert status == 400 and reply["errors"][0].startswith("pipeline.unknown-mode: framework: ")
    del document["reflection_pairs"]
    status, reply = api("PUT", "/api/config/role-defaults", document)
    assert (status, reply["error"]) == (409, "in_use")
    assert api.snapshot() == before


def test_stored_invalid_value_blocks_only_its_own_pipeline(api: Api):
    """A grace-period value must not block other sections or other pipelines."""
    stored = {"overrides": {"gone": {"description": "d"}},
              "custom-pipelines": {"old": {"stages": [{**STAGE, "mode": "agent_decision"}]}}}
    api.set_section(stored)
    assert api.save_section("full", section="dod-preset")[0] == 200
    document = yaml.safe_load(api.project.read_text(encoding="utf-8"))
    document["dod-preset"] = "standard"
    assert api("PUT", "/api/config/project", document)[0] == 200

    edited = copy.deepcopy(stored)
    edited["custom-pipelines"]["mine"] = {"stages": [STAGE]}
    assert api.save_section(edited)[0] == 200
    edited["custom-pipelines"]["old"]["description"] = "touched"
    status, reply = api.save_section(edited)
    assert status == 400
    assert [e.split(":")[0] for e in reply["errors"]] == ["pipeline.unknown-mode"]


def test_reflection_pair_change_that_breaks_a_pipeline_is_400(api: Api):
    before = api.snapshot()
    pair = next(p for p in api.pairs() if p["id"] == "task-req-review-loop")
    status, reply = api("PUT", "/api/reflection-pairs/task-req-review-loop",
                        {**pair, "max_iterations": 99})
    assert status == 400 and "concept-driven-dev" in reply["errors"][0]
    assert api.snapshot() == before


def test_custom_pipeline_with_framework_name_is_notice_not_error(api: Api):
    data = {"overrides": {"gone": {"enabled": False}},
            "custom-pipelines": {"quick-fix": {"stages": [STAGE]}}}
    status, reply = api.save_section(data, "?dry_run=1")
    assert (status, reply["errors"]) == (200, [])
    assert [n.split(":")[0] for n in reply["notices"]] == [
        "pipeline.disabled-unknown", "pipeline.replaces-framework"]
    assert api.save_section(data)[0] == 200


# --------------------------------------------------------------------------- #
# dry_run and allow_lossy                                                     #
# --------------------------------------------------------------------------- #

def test_dry_run_returns_diff_and_writes_nothing(api: Api):
    before, pairs = api.snapshot(), api.pairs()
    changed = {**api.pipelines()["quick-fix"], "description": "changed"}
    requests = [
        (api.framework, "+    description: changed", "PUT", "/api/pipelines/quick-fix", changed),
        (api.framework, "+    description: changed", "PUT", "/api/pipelines",
         {"pipelines": {**api.pipelines(), "quick-fix": changed}}),
        (api.framework, "-  docs-update:", "DELETE", "/api/pipelines/docs-update", None),
        (api.framework, "-- id: dev-review-loop", "PUT", "/api/reflection-pairs",
         {"reflection_pairs": pairs[1:]}),
        (api.framework, "+  max_iterations: 9", "PUT", "/api/reflection-pairs/dev-review-loop",
         {**pairs[0], "max_iterations": 9}),
        (api.framework, "-- id: dev-review-loop", "DELETE",
         "/api/reflection-pairs/dev-review-loop", None),
        (api.project, "+quality-pipelines:", "PUT", SECTION_URL,
         {"section": "quality-pipelines", "data": _custom()}),
    ]
    for target, line, method, path, body in requests:
        status, reply = api(method, f"{path}?dry_run=1", body)
        assert status == 200, reply
        assert set(reply) == {"diff", "lost_comments", "errors", "notices", "base_hash"}
        assert line in reply["diff"].splitlines(), (path, reply["diff"])
        assert (reply["lost_comments"], reply["errors"]) == (False, [])
        assert reply["base_hash"] == _sha(target)
    # Findings are part of a dry run, not an HTTP error.
    status, reply = api.save_section(_custom(mode="agent_decision"), "?dry_run=1")
    assert status == 200 and reply["errors"][0].startswith("pipeline.unknown-mode: ")
    # A flag the server does not understand must not turn into a write.
    for query in ("?dry_run=yes", "?dry_run=", "?allow_lossy=maybe"):
        assert api("DELETE", f"/api/pipelines/docs-update{query}")[0] == 400
    assert api.snapshot() == before


def test_lost_comment_needs_allow_lossy(api: Api):
    api.write_project(
        "project:\n  name: demo\nquality-pipelines:\n  overrides:\n"
        "    quick-fix:  # why\n      description: d\n")
    pipeline = {**api.pipelines()["feature-lifecycle"], "description": "changed"}  # has comments
    section = {"overrides": {"quick-fix": {"description": "e"}}}
    before = api.snapshot()
    requests = [
        ("/api/pipelines/feature-lifecycle", pipeline),
        (SECTION_URL, {"section": "quality-pipelines", "data": section})]
    for path, body in requests:
        assert api("PUT", f"{path}?dry_run=1", body)[1]["lost_comments"] is True
        status, reply = api("PUT", path, body)
        assert (status, reply["error"]) == (409, "lossy")
    assert api.snapshot() == before
    for path, body in requests:
        assert api("PUT", f"{path}?allow_lossy=1", body)[0] == 200
    assert api.pipelines()["feature-lifecycle"] == pipeline
    assert "# why" not in api.project.read_text(encoding="utf-8")


# --------------------------------------------------------------------------- #
# Reordered and awkwardly named entries (issue #1852)                         #
# --------------------------------------------------------------------------- #

def _framework_doc(api: Api) -> dict:
    return yaml.safe_load(api.framework.read_text(encoding="utf-8"))


def _assert_stored(api: Api, key: str, value, before: dict) -> None:
    """The file holds exactly ``value`` in ``key``, once, and nothing else changed."""
    text = api.framework.read_text(encoding="utf-8")
    assert sum(line.startswith(f"{key}:") for line in text.splitlines()) == 1
    assert _framework_doc(api) == {**before, key: value}


def _put_pairs(api: Api, pairs: list) -> None:
    status, reply = api("PUT", "/api/reflection-pairs?allow_lossy=1", {"reflection_pairs": pairs})
    assert status == 200, reply


@pytest.mark.parametrize("reorder", [
    lambda pairs: [pairs[1], pairs[0], *pairs[2:]],
    lambda pairs: pairs[::-1],
], ids=["swap", "reverse"])
def test_reordered_reflection_pairs_are_stored_as_requested(api: Api, reorder):
    before, pairs = _framework_doc(api), reorder(api.pairs())
    _put_pairs(api, pairs)
    _assert_stored(api, "reflection_pairs", pairs, before)


def test_renaming_unused_pair_twice_does_not_duplicate_entries(api: Api):
    before, pairs = _framework_doc(api), api.pairs()
    pair = next(p for p in pairs if not admin_server.pair_users(before, {}, p["id"]))
    for new_id in ("renamed", "renamed-again"):
        pair["id"] = new_id
        _put_pairs(api, pairs)
        _assert_stored(api, "reflection_pairs", pairs, before)


def test_pipeline_name_that_yaml_reads_as_null_is_quoted(api: Api):
    before = _framework_doc(api)
    pipelines = {**api.pipelines(), "null": {"stages": [STAGE]}}
    for _ in range(2):
        status, reply = api("PUT", "/api/pipelines?allow_lossy=1", {"pipelines": pipelines})
        assert status == 200, reply
        _assert_stored(api, "quality_pipelines", pipelines, before)


def test_reordered_pipelines_do_not_duplicate_keys(api: Api):
    before = _framework_doc(api)
    pipelines = dict(reversed(list(api.pipelines().items())))
    pipelines["docs-update"] = {**pipelines["docs-update"], "description": "changed"}
    status, reply = api("PUT", "/api/pipelines?allow_lossy=1", {"pipelines": pipelines})
    assert status == 200, reply
    _assert_stored(api, "quality_pipelines", pipelines, before)
    names = [line for line in api.framework.read_text(encoding="utf-8").splitlines()
             if line == "  docs-update:"]
    assert len(names) == 1


def test_saving_into_an_inline_empty_section_does_not_append_a_second_one(api: Api):
    api.framework.write_text(
        "version: 1\nquality_pipelines: {}\nreflection_pairs: []\nroles: {}\n", encoding="utf-8")
    pair = {"id": "p", "generator": "developer", "critic": "code-reviewer"}
    status, reply = api("POST", "/api/reflection-pairs", pair)
    assert status == 200, reply
    _assert_stored(api, "reflection_pairs", [pair],
                   {"version": 1, "quality_pipelines": {}, "roles": {}})


# --------------------------------------------------------------------------- #
# dry_run and save options on the other write routes (issue #1853)            #
# --------------------------------------------------------------------------- #

NEW_PAIR = {"id": "new-pair", "generator": "developer", "critic": "code-reviewer"}


@pytest.mark.parametrize("method, path, body", [
    ("PUT", SECTION_URL, {"section": "environments", "data": {"A": "b"}}),
    ("PUT", "/api/config/project", {"project": {"name": "other"}}),
    ("PUT", "/api/config/role-defaults", {"roles": {}}),
    ("PUT", "/api/submodule-protection", {"enabled": False}),
    ("DELETE", "/api/environments/A", None),
    ("POST", "/api/backups/create", {}),
    ("POST", "/api/config-audit/apply", {}),
])
def test_unsupported_dry_run_is_400_and_writes_nothing(api: Api, method, path, body):
    api.write_project("project:\n  name: demo\nenvironments:\n  A: b\n")
    before = api.snapshot()
    for query in ("?dry_run=1", "?dry_run=true", "?dry_run="):
        status, reply = api(method, path + query, body)
        assert status == 400 and "dry_run" in reply["detail"], reply
    assert api.snapshot() == before


def test_post_reflection_pair_honours_save_options(api: Api):
    before = api.snapshot()
    status, reply = api("POST", "/api/reflection-pairs?dry_run=1", NEW_PAIR)
    assert status == 200 and "+- id: new-pair" in reply["diff"].splitlines(), reply
    status, reply = api("POST", f"/api/reflection-pairs?base_hash={'0' * 64}", NEW_PAIR)
    assert (status, reply["error"]) == (409, "stale")
    assert api.snapshot() == before
    status, reply = api(
        "POST", f"/api/reflection-pairs?base_hash={_sha(api.framework)}", NEW_PAIR)
    assert status == 200 and NEW_PAIR in api.pairs(), reply


def test_post_reflection_pair_accepts_allow_lossy(api: Api):
    text = api.framework.read_text(encoding="utf-8")
    api.framework.write_text(
        text.replace("- id: dev-review-loop\n", "- id: dev-review-loop\n  # why\n"),
        encoding="utf-8")
    changed = {**api.pairs()[0], "max_iterations": 9}
    status, reply = api("POST", "/api/reflection-pairs", changed)
    assert (status, reply["error"]) == (409, "lossy")
    assert api("POST", "/api/reflection-pairs?allow_lossy=1", changed)[0] == 200
    assert api.pairs()[0] == changed


# --------------------------------------------------------------------------- #
# Write boundary                                                              #
# --------------------------------------------------------------------------- #

def test_project_admin_still_cannot_write_role_defaults(api: Api, tmp_path, monkeypatch):
    """Issue #1685: HTTP 403, also for a dry run; the project section stays writable."""
    pipelines, pairs, before = api.pipelines(), api.pairs(), api.snapshot()
    _set_mode(monkeypatch, tmp_path, "project_admin")
    for query in ("", "?dry_run=1", "?allow_lossy=1"):
        for method, path, body in (
            ("PUT", "/api/pipelines", {"pipelines": pipelines}),
            ("PUT", "/api/pipelines/new", {"stages": [STAGE]}),
            ("DELETE", "/api/pipelines/docs-update", None),
            ("PUT", "/api/reflection-pairs", {"reflection_pairs": pairs}),
            ("PUT", "/api/reflection-pairs/dev-review-loop", pairs[0]),
            ("DELETE", "/api/reflection-pairs/dev-review-loop", None),
            ("PUT", "/api/config/role-defaults", {}),
        ):
            assert api(method, path + query, body)[0] == 403, (method, path, query)
    assert api.snapshot() == before
    framework = api.framework.read_bytes()
    assert api.save_section(_custom())[0] == 200
    assert api.framework.read_bytes() == framework


def test_fleet_still_cannot_write_quality_pipelines(api: Api):
    before = api.snapshot()
    result = admin_server._fleet_put_config_handler({
        "base_sha256": _sha(api.project),
        "ops": [{"op": "set", "path": "quality-pipelines", "value": {}}]})
    assert result["status"] == "error" and result["error"]["code"] == "invalid_args"
    assert api.snapshot() == before


def test_deleting_an_anchor_that_a_later_section_uses_is_400_and_file_identical(api: Api):
    """Dropping ``&iters`` leaves ``*iters`` undefined; the fresh dump must not be written."""
    text = api.framework.read_text(encoding="utf-8")
    anchored = text.replace(
        "  generator: se-test-engineer\n  critic: se-testreviewer\n  max_iterations: 3\n",
        "  generator: se-test-engineer\n  critic: se-testreviewer\n  max_iterations: &iters 3\n", 1)
    assert anchored != text
    api.framework.write_text(anchored + "spare: *iters\n", encoding="utf-8")
    pairs = [p for p in api.pairs() if p["id"] != "se-test-loop"]
    before = api.snapshot()
    status, reply = api("PUT", "/api/reflection-pairs?allow_lossy=1",
                        {"reflection_pairs": pairs})
    assert (status, reply["error"]) == (400, "bad_request"), reply
    assert api.snapshot() == before


# --------------------------------------------------------------------------- #
# Project overrides built by the UI (plan task 20)                            #
# Each case runs the shipped JS in node and merges the result in Python.      #
# --------------------------------------------------------------------------- #

_FRAMEWORK = {
    "description": "d", "signal_keywords": ["ship"], "stages": [
        {"id": "a", "agent": "developer", "task": "t", "mode": "sequential"},
        {"id": "b", "agent": "developer", "task": "u", "mode": "loop",
         "loop": {"generator": "developer", "critic": "validator", "max_iterations": 3}},
        {"id": "c", "agent": "developer", "task": "v", "mode": "loop", "loop_ref": "pair-a"},
    ],
}


def _override_js(call: str):
    start = "const isMapping"
    functions = _slice(_html(), start, "/** A select that shows")
    return json.loads(_run_node(f"{functions}\nconsole.log(JSON.stringify({call}));"))


def _build(edited: dict, existing: dict | None = None, framework: dict = _FRAMEWORK):
    args = [json.dumps(framework), json.dumps(edited),
            "undefined" if existing is None else json.dumps(existing)]
    result, unchanged = _override_js(
        f"(() => {{ const args = [{', '.join(args)}]; const before = JSON.stringify(args);"
        " const result = buildPipelineOverride(...args);"
        " return [result, JSON.stringify(args) === before]; })()")
    assert unchanged, "inputs were mutated"
    return result


def _effective(override: dict | None, framework: dict = _FRAMEWORK) -> dict:
    overrides = {} if override is None else {"overrides": {"p": override}}
    return apply_overrides({"p": copy.deepcopy(framework)}, overrides).get("p")


def _edit(**changes) -> dict:
    edited = copy.deepcopy(_FRAMEWORK)
    edited.update(changes)
    return edited


_LOOP = {"generator": "developer", "critic": "code-reviewer", "max_iterations": 2}
_MERGE_BASE = {"stages": [
    {"id": "fix", "agent": "developer", "task": "t", "mode": "sequential",
     "select": "review"},
    {"id": "review", "agent": "developer", "task": "t", "mode": "loop",
     "select": "review", "rework_from": "fix", "loop": _LOOP}]}
_MERGE_PAIRS = [{"id": "own", "generator": "my-dev", "critic": "code-reviewer"}]


def _js_effective(framework: dict, override: dict, pairs: list) -> dict:
    call = (f"applyPipelineOverride({json.dumps(framework)}, {json.dumps(override)}, "
            f"{json.dumps(pairs)})")
    return _override_js(call)


@pytest.mark.parametrize("stage,override,select,rework", [
    ("fix", {"agent": "my-dev"}, None, None),
    ("fix", {"agent": "developer"}, "review", None),
    ("fix", {"agent": "my-dev", "select": "review"}, "review", None),
    ("review", {"agent": "code-reviewer"}, "review", "fix"),               # only the critic counts
    ("review", {"loop": {**_LOOP, "max_iterations": 5}}, "review", "fix"),
    ("review", {"loop": {**_LOOP, "critic": "validator"}}, None, "fix"),
    ("review", {"loop": {**_LOOP, "generator": "my-dev"}}, "review", None),
    ("review", {"loop_ref": "own"}, "review", None),
    ("review", {"select": None}, None, "fix"),
])
def test_js_merge_matches_python_for_select_and_rework_from(
        stage, override, select, rework):
    """The nine Task 6 merge cases hold in the shipped JS and in Python (IC-13)."""
    js = _js_effective(_MERGE_BASE, {"stages": {stage: override}}, _MERGE_PAIRS)
    py = apply_overrides(
        {"p": copy.deepcopy(_MERGE_BASE)},
        {"overrides": {"p": {"stages": {stage: override}}}},
        reflection_pairs=_MERGE_PAIRS)["p"]
    merged_js = next(s for s in js["stages"] if s["id"] == stage)
    merged_py = next(s for s in py["stages"] if s["id"] == stage)
    assert (merged_js.get("select"), merged_js.get("rework_from")) == (select, rework)
    assert merged_js == merged_py


def test_only_changed_stage_field_lands_in_override():
    edited = _edit()
    edited["stages"][0]["task"] = "new"
    override = _build(edited)
    assert override == {"stages": {"a": {"task": "new"}}}
    assert _effective(override) == edited


def test_changed_round_count_writes_whole_loop():
    edited = _edit()
    edited["stages"][1]["loop"]["max_iterations"] = 5
    override = _build(edited)
    assert override == {"stages": {"b": {"loop": edited["stages"][1]["loop"]}}}
    assert _effective(override) == edited


def test_switch_from_loop_ref_to_loop_keeps_other_fields():
    edited = _edit()
    stage = edited["stages"][2]
    del stage["loop_ref"]
    stage["loop"] = {"generator": "developer", "critic": "validator", "max_iterations": 2}
    override = _build(edited)
    assert override == {"stages": {"c": {"loop": stage["loop"]}}}
    assert _effective(override) == edited
    # And back again: nothing is left over.
    assert _build(_edit(), override) is None


def test_removed_field_is_written_as_null_and_gone_in_effective():
    edited = _edit()
    del edited["stages"][0]["task"]
    override = _build(edited)
    assert override == {"stages": {"a": {"task": None}}}
    assert _effective(override) == edited


def test_removed_keyword_list_is_written_as_empty_list():
    edited = _edit()
    del edited["signal_keywords"]
    override = _build(edited)
    assert override == {"signal_keywords": []}
    assert _effective(override)["signal_keywords"] == []


def test_appended_stage_keeps_the_id_form():
    edited = _edit()
    edited["stages"].append({"id": "d", "agent": "developer", "task": "w"})
    override = _build(edited)
    assert override == {"stages": {"d": {"agent": "developer", "task": "w"}}}
    assert _effective(override) == edited


@pytest.mark.parametrize("change", [
    lambda s: [s[1], s[0], s[2]],
    lambda s: [s[0], s[2]],
    lambda s: [s[0], {"id": "new", "agent": "developer", "task": "w"}, s[1], s[2]],
    lambda s: [{**s[0], "id": "renamed"}, s[1], s[2]],
], ids=["reorder", "delete", "insert", "rename"])
def test_reorder_or_delete_uses_list_form(change):
    edited = _edit()
    edited["stages"] = change(edited["stages"])
    override = _build(edited)
    assert override == {"stages": edited["stages"]}
    assert _effective(override) == edited


def test_existing_list_form_override_stays_a_list():          # Review Focus 5
    existing = {"stages": [_FRAMEWORK["stages"][1], _FRAMEWORK["stages"][0]]}
    edited = _effective(existing)
    assert _build(edited, existing) == existing
    edited["stages"][0]["task"] = "new"
    override = _build(edited, existing)
    assert override == {"stages": edited["stages"]}
    assert _effective(override) == edited


def test_untouched_pipeline_yields_no_override():
    assert _build(_edit()) is None
    # Keys the user did not touch stay, even when they repeat the framework value.
    existing = {"description": "d", "stages": {"a": {"task": "t"}, "b": {"task": "own"}}}
    assert _build(_effective(existing), existing) == existing


def test_disabled_override_is_kept_next_to_a_change():
    existing = {"enabled": False, "stages": {"a": {"task": "own"}}}
    edited = {**_effective({"stages": existing["stages"]}), "enabled": False}
    assert _build(edited, existing) == existing
    edited["description"] = "new"
    assert _build(edited, existing) == {**existing, "description": "new"}
    edited["enabled"] = True
    assert _build(edited, existing) == {"stages": existing["stages"], "description": "new"}


def test_reset_restores_framework_state():
    project = {"overrides": {"p": {"description": "own"}}, "extra": 1}
    out = _run_editor("""
    out.before = $("pl-0-desc").value;
    await fire(byLabel(view, "Reset pipeline p"), "click"); await tick();
    out.after = $("pl-0-desc").value;
    out.origin = $("pl-0-origin").textContent;
    await save(); out.sent = puts.at(-1).body.data;
    """, {"p": _FRAMEWORK}, setup=f"""
    server.project = {json.dumps(project)};
    server.effective = {{ p: {json.dumps(_effective(project["overrides"]["p"]))} }};
    """, target=None)
    assert (out["before"], out["after"], out["origin"]) == ("own", "d", "framework")
    assert out["sent"] == {"extra": 1}
    assert apply_overrides({"p": _FRAMEWORK}, out["sent"]) == {"p": _FRAMEWORK}


_SELECT_MODEL_SETUP = """
const baseGet = api.get;
api.get = async (p) => p === "/api/routing/model"
  ? { selections: { review: { pick: "all", rules: [] } } } : baseGet(p);
"""

_TWO_STAGES = {"p": {"description": "d", "stages": [
    {"id": "fix", "agent": "developer", "task": "t", "mode": "sequential",
     "select": "review"},
    {"id": "review", "agent": "developer", "task": "t", "mode": "loop",
     "select": "review", "rework_from": "fix",
     "loop": {"generator": "developer", "critic": "code-reviewer", "max_iterations": 2}},
]}}


def test_selection_fields_are_offered_only_for_their_modes():
    pipelines = {"p": {"description": "d", "stages": [
        {"id": "s", "agent": "developer", "task": "t", "mode": "sequential"},
        {"id": "f", "agent": "developer", "task": "t", "mode": "fanout",
         "fanout_items": [{"agent": "developer", "task": "t"}], "select": "review"},
    ]}}
    out = _run_editor("""
    out.select0 = !!$("pl-0-0-select");
    out.rework0 = !!$("pl-0-0-rework_from");
    out.select1 = !!$("pl-0-1-select");
    out.hint1 = $("pl-0-1-json-only").textContent;
    out.options = $("pl-0-0-select").children.map(o => o.attrs.value);
    """, pipelines, setup=_SELECT_MODEL_SETUP)
    assert out["select0"] is True and out["rework0"] is False
    assert out["select1"] is False and "select" in out["hint1"]
    assert out["options"] == ["", "review"]


def test_rework_from_offers_earlier_stages_only_for_loops():
    out = _run_editor("""
    out.rework0 = !!$("pl-0-0-rework_from");
    out.options = $("pl-0-1-rework_from").children.map(o => o.attrs.value);
    """, _TWO_STAGES, setup=_SELECT_MODEL_SETUP)
    assert out["rework0"] is False
    assert out["options"] == ["", "fix"]


def test_none_writes_null_in_the_project_override():
    out = _run_editor("""
    await pick($("pl-0-0-select"), "");
    await pick($("pl-0-1-rework_from"), "");
    out.jsonFix = JSON.parse($("pl-0-json").value).stages[0];
    await save(); out.sent = puts.at(-1).body.data;
    """, _TWO_STAGES, setup=_SELECT_MODEL_SETUP, target=None)
    assert "select" not in out["jsonFix"]
    assert out["sent"]["overrides"]["p"]["stages"] == {
        "fix": {"select": None}, "review": {"rework_from": None}}


def test_mode_switch_drops_selection_fields_that_become_invalid():
    out = _run_editor("""
    await pick($("pl-0-0-mode"), "fanout");
    await pick($("pl-0-1-mode"), "sequential");
    out.stages = JSON.parse($("pl-0-json").value).stages;
    """, _TWO_STAGES, setup=_SELECT_MODEL_SETUP)
    assert "select" not in out["stages"][0]
    assert out["stages"][1]["select"] == "review"
    assert "rework_from" not in out["stages"][1]


def test_routing_view_lists_selections_and_checks_files():
    setup = """
    MODEL.roles = { developer: role({}), "ui-reviewer": role({}),
                    "security-auditor": role({}) };
    MODEL.active_roles = ["developer", "ui-reviewer"];
    MODEL.selections = { review: { pick: "all", rules: [
      { id: "ui", source: "framework", paths: ["**/*.tsx"], roles: ["ui-reviewer"] },
      { id: "sec", source: "project", "path-groups": ["sensitive"],
        roles: ["security-auditor"] } ] } };
    MODEL.path_groups = { sensitive: ["**/*secret*"] };
    MODEL.selection_users = { review: ["quality_pipelines.bugfix.stages.review"] };
    const posted = [];
    api.post = async (p, body) => {
      posted.push([p, clone(body)]);
      return { roles: ["ui-reviewer"], inactive: ["security-auditor"], undecided: ["x-law"],
               reasons: { "ui-reviewer": "ui" }, complexity: null };
    };
    """
    script = "\n".join([
        _JS_ROUTING_DOM, _routing_js(), _ROUTING_STUBS, setup,
        "(async () => {",
        "const view = await viewProjectRouting(); document.root = view;",
        "const out = {};",
        "out.text = view.textContent;",
        """const labels = all(view, n => n.tag === "label"
            && n.textContent === "Files, one per line");""",
        "out.fields = labels.map(l => l.attrs.for);",
        "out.linked = labels.every(l => !!byId(view, l.attrs.for));",
        "const ta = byId(view, out.fields[0]);",
        "ta.value = 'src/ui/Form.tsx\\n\\n src/auth/login.ts ';",
        "await fire(button(view, 'Check selection'), 'click'); await tick();",
        "out.posted = posted;",
        "const result = byId(view, out.fields[0] + '-result');",
        "out.role = result.attrs.role; out.resultText = result.textContent;",
        "console.log(JSON.stringify(out));",
        "})();",
    ])
    out = json.loads(_run_node(script))
    assert "ui-reviewer" in out["text"] and "security-auditor (inactive)" in out["text"]
    assert "quality_pipelines.bugfix.stages.review" in out["text"]
    assert "groups: sensitive" in out["text"]
    assert out["fields"] == ["routing-selection-0-files"]
    assert out["linked"] is True
    assert out["posted"] == [["/api/routing/select",
        {"selection": "review", "files": ["src/ui/Form.tsx", "src/auth/login.ts"]}]]
    assert out["role"] == "status"
    assert "ui-reviewer" in out["resultText"] and "security-auditor" in out["resultText"]
    assert "x-law" in out["resultText"]


def test_new_pipeline_goes_to_custom_pipelines():
    out = _run_editor("""
    promptAnswer = "mine";
    await fire(button(view, "Add pipeline"), "click");
    await save(); out.put = puts.at(-1); out.confirms = confirms;
    """, {"p": _FRAMEWORK}, target=None)
    body = out["put"]["body"]
    assert out["put"]["url"] == "/api/config/project/section?base_hash=p1"
    assert body["section"] == "quality-pipelines"
    assert list(body["data"]) == ["custom-pipelines"]
    assert body["data"]["custom-pipelines"]["mine"]["stages"][0]["id"] == "stage-1"
    effective = apply_overrides({"p": _FRAMEWORK}, body["data"])
    assert effective == {"p": _FRAMEWORK, "mine": body["data"]["custom-pipelines"]["mine"]}
    assert out["confirms"] == []


def test_own_pipeline_with_framework_name_needs_confirmation():
    out = _run_editor("""
    promptAnswer = "p";
    await fire(button(view, "Add pipeline"), "click");
    out.confirms = confirms;
    out.origin = $("pl-0-origin").textContent;
    await save(); out.sent = puts.at(-1).body.data;
    """, {"p": _FRAMEWORK}, target=None)
    assert len(out["confirms"]) == 1 and "framework" in out["confirms"][0]
    assert out["origin"] == "custom"
    assert list(out["sent"]) == ["custom-pipelines"]


def test_project_view_sends_the_complete_section_with_the_project_hash():
    project = {
        "overrides": {"off": {"enabled": False, "stages": {"a": {"task": "own"}}}},
        "custom-pipelines": {"mine": {"stages": [dict(STAGE)]}},
        "unknown-key": True,
    }
    out = _run_editor("""
    out.target = $("pipeline-target").value;
    out.origins = [0, 1, 2].map(i => $(`pl-${i}-origin`).textContent);
    out.warning = $("pl-0-list-warning").textContent;
    await type($("pl-0-desc"), "new");
    await fire(byLabel(view, "Move stage 1 right"), "click");
    out.listWarning = $("pl-0-list-warning").textContent;
    await openSave(); out.dialog = modal.box.textContent;
    await press("Save");
    out.puts = puts;
    """, {"p": _FRAMEWORK, "off": _FRAMEWORK}, setup=f"""
    server.project = {json.dumps(project)};
    server.effective = {{ p: {json.dumps(_FRAMEWORK)}, mine: {json.dumps({"stages": [STAGE]})} }};
    """, target=None)
    assert out["target"] == "project"
    assert out["origins"] == ["framework", "custom", "override"]
    warning = "later framework changes to this pipeline no longer arrive"
    assert out["warning"] == "" and warning in out["listWarning"] and warning in out["dialog"]
    dry, real = out["puts"]
    assert dry["url"] == "/api/config/project/section?base_hash=p1&dry_run=1"
    assert real["url"] == "/api/config/project/section?base_hash=p1"
    sent = real["body"]["data"]
    assert sent["unknown-key"] is True
    assert sent["custom-pipelines"] == project["custom-pipelines"]
    assert sent["overrides"]["off"] == project["overrides"]["off"]
    assert sent["overrides"]["p"]["description"] == "new"
    assert [s["id"] for s in sent["overrides"]["p"]["stages"]] == ["b", "a", "c"]


def test_project_admin_has_no_target_choice():
    out = _run_editor("""
    out.choice = !!$("pipeline-target");
    await type($("pl-0-desc"), "new");
    await save(); out.url = puts.at(-1).url;
    """, {"p": _FRAMEWORK}, setup='state.state.mode = "project_admin";', target=None)
    assert out["choice"] is False
    assert out["url"].startswith("/api/config/project/section?")


# --------------------------------------------------------------------------- #
# Review findings F1, F2, F5 (pipeline editor)                                #
# --------------------------------------------------------------------------- #

_OVERRIDDEN_PAIR = {"id": "pair-a", "generator": "validator", "critic": "developer",
                    "max_iterations": 5}


def test_get_returns_effective_pairs_with_project_rounds(api: Api):          # F1
    api.write_project("project:\n  name: demo\nreflection-pairs:\n  overrides:\n"
                      "    concept-specify-loop: {max_iterations: 5}\n"
                      "    se-test-loop: {enabled: false}\n")
    status, reply = api("GET", "/api/pipelines")
    assert status == 200
    effective = {pair["id"]: pair for pair in reply["effective_pairs"]}
    assert effective["concept-specify-loop"]["max_iterations"] == 5
    assert "se-test-loop" not in effective
    assert "enabled" not in effective["concept-specify-loop"]


@pytest.mark.parametrize("text", [
    "reflection-pairs: [a]\n",
    "reflection-pairs:\n  overrides: text\n",
    "reflection-pairs:\n  overrides:\n    concept-specify-loop: text\n",
], ids=["list", "overrides-text", "entry-text"])
def test_get_survives_malformed_pair_overrides(api: Api, text: str):        # F1
    api.write_project("project:\n  name: demo\n" + text)
    status, reply = api("GET", "/api/pipelines")
    assert status == 200
    assert {pair["id"] for pair in reply["effective_pairs"]} == {pair["id"] for pair in api.pairs()}


def test_project_view_shows_project_rounds_and_copies_them_on_inline_switch():  # F1
    setup = f"server.effectivePairs = [{json.dumps(_OVERRIDDEN_PAIR)}];"
    out = _run_editor("""
    out.info = $("pl-0-2-pair-info").textContent;
    await pick($("pl-0-2-loop-source"), "inline");
    out.loop = JSON.parse($("pl-0-json").value).stages[2].loop;
    """, {"p": _FRAMEWORK}, setup=setup, target=None)
    assert "5 rounds" in out["info"] and "validator → developer" in out["info"]
    assert out["loop"] == {"generator": "validator", "critic": "developer", "max_iterations": 5}


def test_disabled_pair_is_not_offered_but_a_referenced_one_is_labelled():    # F1
    out = _run_editor("""
    out.options = $("pl-0-2-pair").children.map(o => o.textContent);
    out.info = $("pl-0-2-pair-info").textContent;
    await pick($("pl-0-1-loop-source"), "ref");
    out.newRef = JSON.parse($("pl-0-json").value).stages[1].loop_ref ?? null;
    """, {"p": _FRAMEWORK}, setup="server.effectivePairs = [];", target=None)
    assert out["options"] == ["pair-a (disabled in project)"]
    assert "disabled" in out["info"]
    assert out["newRef"] in (None, "")


def test_loop_added_next_to_inherited_loop_ref_is_400(api: Api):             # F2
    shipped = yaml.safe_load(
        (REPO_ROOT / "config" / "role-defaults.yaml").read_text(encoding="utf-8"))["quality_pipelines"]
    name, stage = next((name, stage) for name, pipeline in shipped.items()
                       for stage in pipeline.get("stages", []) if isinstance(stage, dict)
                       and stage.get("loop_ref"))
    edited = copy.deepcopy(shipped[name])
    target = next(s for s in edited["stages"] if s.get("id") == stage["id"])
    target["loop"] = {"generator": "developer", "critic": "validator", "max_iterations": 2}
    override = _build(edited, framework=shipped[name])
    assert override["stages"][stage["id"]] == {"loop": target["loop"], "loop_ref": stage["loop_ref"]}
    before = api.snapshot()
    status, reply = api.save_section({"overrides": {name: override}})
    assert status == 400, reply
    assert api.snapshot() == before


@pytest.mark.parametrize("stored", [["a"], "text", {"overrides": {"p": "text"}}],
                         ids=["list", "text", "override-text"])
def test_edit_is_kept_when_stored_project_section_is_malformed(stored):     # F5
    out = _run_editor("""
    await type($("pl-0-desc"), "new");
    await save(); out.sent = puts.at(-1).body.data;
    """, {"p": _FRAMEWORK}, setup=f"""
    server.project = {json.dumps(stored)};
    server.effective = {{ p: {json.dumps(_FRAMEWORK)} }};
    """, target=None)
    assert out["sent"]["overrides"]["p"]["description"] == "new"


@pytest.mark.parametrize("stored", ["text", ["a"]], ids=["text", "list"])
def test_stored_overrides_or_custom_pipelines_that_are_not_mappings_are_not_spread(stored):  # guard
    out = _run_editor("""
    await type($("pl-0-desc"), "new");
    await save(); out.sent = puts.at(-1).body.data;
    """, {"p": _FRAMEWORK}, setup=f"""
    server.project = {{ overrides: {json.dumps(stored)}, "custom-pipelines": {json.dumps(stored)} }};
    server.effective = {{ p: {json.dumps(_FRAMEWORK)} }};
    """, target=None)
    assert set(out["sent"]["overrides"]) == {"p"}
    assert out["sent"]["overrides"]["p"]["description"] == "new"
    assert "custom-pipelines" not in out["sent"]


# --------------------------------------------------------------------------- #
# Review findings F3, F4, F8, F9 (pipeline editor)                            #
# --------------------------------------------------------------------------- #

def _framework_text_removed_script(key: str) -> str:
    return f"""
    const obj = JSON.parse($("pl-0-json").value); delete obj.{key};
    await type($("pl-0-json"), JSON.stringify(obj));
    out.draft = JSON.parse($("pl-0-json").value);
    await save(); out.puts = puts.length; out.toasts = toasts;
    """


def test_removing_framework_description_in_project_is_blocked_before_saving():   # F3
    out = _run_editor(_framework_text_removed_script("description"), {"p": _FRAMEWORK}, target=None)
    assert out["puts"] == 0
    assert out["toasts"] == [
        "Pipeline p: `description` comes from the framework and cannot be removed in a project; "
        "change it or use Reset."]
    assert "description" not in out["draft"]           # the draft is kept, nothing is sent


def test_removing_framework_on_error_names_pipeline_and_key():                  # F3
    pipeline = {**_FRAMEWORK, "on_error": "skip"}
    out = _run_editor(_framework_text_removed_script("on_error"), {"p": pipeline}, target=None)
    assert out["puts"] == 0
    assert out["toasts"] and "`on_error`" in out["toasts"][0] and "Reset" in out["toasts"][0]


def test_removing_keys_the_server_accepts_still_saves():                         # F3
    out = _run_editor("""
    const obj = JSON.parse($("pl-0-json").value); delete obj.signal_keywords;
    await type($("pl-0-json"), JSON.stringify(obj));
    await save(); out.sent = puts.at(-1).body.data;
    """, {"p": {**_FRAMEWORK, "enabled": True}}, target=None)
    assert out["sent"]["overrides"]["p"]["signal_keywords"] == []


def test_key_only_the_project_override_sets_can_be_removed():                   # F3 review
    out = _run_editor("""
    const obj = JSON.parse($("pl-0-json").value); delete obj.max_depth;
    await type($("pl-0-json"), JSON.stringify(obj));
    await save(); out.puts = puts.length; out.sent = puts.at(-1).body.data;
    """, {"p": _FRAMEWORK}, setup=f"""
    server.project = {{ overrides: {{ p: {{ max_depth: 3 }} }} }};
    server.effective = {{ p: {json.dumps({**_FRAMEWORK, "max_depth": 3})} }};
    """, target=None)
    assert out["puts"] == 2                            # dry run, then the save
    assert "p" not in out["sent"].get("overrides", {})


def test_custom_pipeline_with_framework_name_may_drop_a_framework_key():        # F3 review
    custom = {"description": "mine", "stages": _FRAMEWORK["stages"]}
    out = _run_editor("""
    const obj = JSON.parse($("pl-0-json").value); delete obj.description;
    await type($("pl-0-json"), JSON.stringify(obj));
    await save(); out.puts = puts.length; out.sent = puts.at(-1).body.data;
    """, {"p": _FRAMEWORK}, setup=f"""
    server.project = {{ "custom-pipelines": {{ p: {json.dumps(custom)} }} }};
    server.effective = {{ p: {json.dumps(custom)} }};
    """, target=None)
    assert out["puts"] == 2                            # dry run, then the save
    assert out["sent"]["custom-pipelines"]["p"] == {"stages": _FRAMEWORK["stages"]}


def test_dirty_flag_follows_the_draft_and_the_save():                           # F4
    out = _run_editor("""
    out.before = router.dirty;
    await type($("pl-0-desc"), "new");
    out.edited = router.dirty;
    await save(); out.saved = router.dirty;
    """, {"p": _FRAMEWORK}, target=None)
    assert (out["before"], out["edited"], out["saved"]) == (False, True, False)


def test_failed_save_keeps_the_draft_dirty():                                   # F4
    out = _run_editor("""
    await type($("pl-0-desc"), "new");
    await save(); out.dirty = router.dirty;
    """, {"p": _FRAMEWORK}, setup="answer = () => new Error('offline');", target=None)
    assert out["dirty"] is True


def test_adding_a_pipeline_marks_the_draft_dirty():                             # F4
    out = _run_editor("""
    promptAnswer = "mine";
    await fire(button(view, "Add pipeline"), "click");
    out.dirty = router.dirty;
    """, {"p": _FRAMEWORK}, target=None)
    assert out["dirty"] is True


def test_confirmed_target_switch_discards_and_clears_the_dirty_flag():          # F4
    out = _run_editor("""
    await type($("pl-0-desc"), "new");
    out.before = router.dirty;
    await pick(byId(view, "pipeline-target"), "framework");
    out.dirty = router.dirty;
    out.confirms = confirms;
    """, {"p": _FRAMEWORK}, target=None)
    assert out["before"] is True
    assert out["dirty"] is False
    assert len(out["confirms"]) == 1 and "Discard" in out["confirms"][0]


def test_pipeline_help_lists_the_modes_and_fields_the_server_takes(api: Api, monkeypatch):  # F8
    monkeypatch.setattr(admin_server.AdminRequestHandler, "version", "test", raising=False)
    help_doc = api("GET", "/api/pipelines?help")[1]["help"]
    stage_doc = help_doc["pipeline_structure"]["stages"][0]
    assert stage_doc["mode"] == "enum: " + " | ".join(PIPELINE_MODES)
    assert "agent_decision" not in stage_doc["mode"]
    assert set(help_doc["stage_modes_explained"]) == set(PIPELINE_MODES)
    assert "loop_ref" in stage_doc
    assert "agent_decision" in stage_doc["condition"]["type"]
    assert set(help_doc["query_parameters"]) == {"base_hash", "dry_run", "allow_lossy"}
    assert set(help_doc["get_fields"]) == set(api("GET", "/api/pipelines")[1])


def test_pipelines_page_has_no_help_button():                                    # F9
    out = _run_editor("""
    out.buttons = all(view, n => n.tag === "button").map(n => n.textContent);
    """, {"p": _FRAMEWORK}, target=None)
    assert "?" not in out["buttons"]


# --------------------------------------------------------------------------- #
# Review findings M1-M3, m1-m4 (second review of the pipeline editor)         #
# --------------------------------------------------------------------------- #

def test_replacement_equal_to_the_framework_is_saved_as_shown():               # M1
    out = _run_editor(f"""
    promptAnswer = "p";
    await fire(button(view, "Add pipeline"), "click");
    await type($("pl-0-json"), {json.dumps(json.dumps(_FRAMEWORK))});
    await save(); out.sent = puts.at(-1).body.data;
    """, {"p": _FRAMEWORK}, target=None)
    assert out["sent"]["custom-pipelines"]["p"] == _FRAMEWORK


@pytest.mark.parametrize(("stage", "removed", "revived", "override"), [
    (2, "loop", "loop_ref", {"loop": {"generator": "developer", "critic": "validator",
                                      "max_iterations": 2}}),
    (1, "loop_ref", "loop", {"loop_ref": "pair-a"}),
], ids=["override-loop", "override-loop-ref"])
def test_removing_the_override_loop_source_does_not_revive_the_other(      # M2
        stage, removed, revived, override):
    stage_id = _FRAMEWORK["stages"][stage]["id"]
    existing = {"stages": {stage_id: override}}
    edited = _effective(existing)
    del edited["stages"][stage][removed]
    result = _build(edited, existing)
    assert result == {"stages": {stage_id: {revived: None}}}
    assert _effective(result) == edited


@pytest.mark.parametrize("target", [None, "framework"], ids=["project", "framework"])
@pytest.mark.parametrize("phase", ["dry-run", "put"])
def test_edit_made_while_saving_stays_dirty(phase: str, target):                # M3
    out = _run_editor(f"""
    const normal = answer;
    let release;
    answer = (url) => url.includes("dry_run=1") === {json.dumps(phase == "dry-run")}
      ? new Promise(r => {{ release = () => r(normal(url)); }}) : normal(url);
    await type($("pl-0-desc"), "new");
    if ({json.dumps(phase == "dry-run")}) {{
      const opening = openSave();
      await type($("pl-0-desc"), "newer");
      release(); await opening; await tick();
      await press("Save");
    }} else {{
      await openSave();
      const saving = press("Save");
      await type($("pl-0-desc"), "newer");
      release(); await saving; await tick();
    }}
    out.puts = puts.length; out.dirty = router.dirty;
    """, {"p": _FRAMEWORK}, target=target)
    assert out == {"puts": 2, "dirty": True}


_OWN = {"description": "mine", "stages": _FRAMEWORK["stages"]}


def _change_while_saving(change: str, server: str) -> dict:
    """Run ``change`` while the PUT is in flight, then save again; return both bodies."""
    return _run_editor(f"""
    const normal = answer;
    let release;
    answer = (url) => url.includes("dry_run=1") ? normal(url)
      : new Promise(r => {{ release = () => r(normal(url)); }});
    await type($("pl-0-desc"), "new");
    await openSave();
    const saving = press("Save");
    {change}
    release(); await saving; await tick();
    answer = normal;
    await save(); out.sent = puts.at(-1).body.data;
    """, {"p": _FRAMEWORK}, setup=server, target=None)["sent"]


def _own_server(name: str) -> str:
    own = json.dumps(_OWN)
    effective = {"p": _FRAMEWORK, name: _OWN}
    return f"""
    server.project = {{ "custom-pipelines": {{ {name}: {own} }} }};
    server.effective = {json.dumps(effective)};
    """


_DELETE_OWN = 'await fire(button(view, "Delete pipeline"), "click");'


def test_own_pipeline_deleted_while_saving_is_not_sent_again():
    sent = _change_while_saving(_DELETE_OWN, _own_server("mine"))
    assert "mine" not in sent.get("custom-pipelines", {})
    assert sent["overrides"]["p"] == {"description": "new"}


def test_framework_pipeline_replaced_while_saving_stays_an_own_pipeline():
    sent = _change_while_saving(
        'promptAnswer = "p"; await fire(button(view, "Add pipeline"), "click");', "")
    assert sent["custom-pipelines"]["p"]["stages"][0]["task"] == "describe the work"
    assert sent["overrides"]["p"] == {"description": "new"}   # the saved entry, unchanged


def test_shadowing_pipeline_deleted_while_saving_leaves_no_copy():
    sent = _change_while_saving(_DELETE_OWN, _own_server("p"))
    assert sent == {}


_RESET = 'await fire(button(view, "Reset"), "click");'


def test_reset_made_while_saving_is_sent_with_the_next_save():                 # #1862
    assert _change_while_saving(_RESET, "") == {}


def test_reset_made_while_saving_stays_dirty():                                # #1862
    out = _run_editor(f"""
    const normal = answer;
    let release;
    answer = (url) => url.includes("dry_run=1") ? normal(url)
      : new Promise(r => {{ release = () => r(normal(url)); }});
    await type($("pl-0-desc"), "new");
    await openSave();
    const saving = press("Save");
    {_RESET}
    release(); await saving; await tick();
    out.dirty = router.dirty; out.desc = $("pl-0-desc").value;
    """, {"p": _FRAMEWORK}, target=None)
    assert out == {"dirty": True, "desc": "d"}


def test_get_survives_framework_pair_with_unhashable_id(api: Api):              # m1
    doc = _framework_doc(api)
    good = [pair["id"] for pair in doc["reflection_pairs"]]
    doc["reflection_pairs"] += [{"id": ["a"]}, {"id": {"b": 1}}]
    api.framework.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    status, reply = api("GET", "/api/pipelines")
    assert status == 200
    assert [pair["id"] for pair in reply["effective_pairs"]] == good


@pytest.mark.parametrize("part", ["custom-pipelines", "overrides"])
def test_null_entry_is_shown_and_saved_as_framework(part: str):                 # m2
    out = _run_editor("""
    out.origin = $("pl-0-origin").textContent;
    out.reset = !!byLabel(view, "Reset pipeline p");
    await type($("pl-0-desc"), "new");
    await save(); out.sent = puts.at(-1).body.data;
    """, {"p": _FRAMEWORK}, setup=f"""
    server.project = {json.dumps({part: {"p": None}})};
    server.effective = {{ p: {json.dumps(_FRAMEWORK)} }};
    """, target=None)
    assert (out["origin"], out["reset"]) == ("framework", True)
    assert out["sent"]["overrides"]["p"] == {"description": "new"}
    assert apply_overrides({"p": _FRAMEWORK}, out["sent"])["p"]["description"] == "new"


@pytest.mark.parametrize("stored", ["ab", ["a"]], ids=["text", "list"])
def test_adding_a_pipeline_does_not_spread_a_malformed_custom_section(stored):  # m3
    out = _run_editor("""
    promptAnswer = "mine";
    await fire(button(view, "Add pipeline"), "click");
    await save(); out.sent = puts.at(-1).body.data;
    """, {"p": _FRAMEWORK}, setup=f"""
    server.project = {{ "custom-pipelines": {json.dumps(stored)} }};
    server.effective = {{ p: {json.dumps(_FRAMEWORK)} }};
    """, target=None)
    assert list(out["sent"]["custom-pipelines"]) == ["mine"]


def test_reflection_pair_option_is_disabled_without_pairs():                    # m4
    out = _run_editor("""
    const off = (id) => "disabled" in $(id).children.find(o => o.attrs.value === "ref").attrs;
    out.inline = off("pl-0-1-loop-source");
    out.ref = off("pl-0-2-loop-source");
    """, {"p": _FRAMEWORK}, setup="server.effectivePairs = [];", target=None)
    assert out == {"inline": True, "ref": False}


# --------------------------------------------------------------------------- #
# Acceptance tests for stage 1c (IC-16: AC-57 to AC-60, AC-53 part, AC-61 part)#
# --------------------------------------------------------------------------- #

_PIPELINES_SOURCE = REPO_ROOT / "scripts" / "lib" / "pipelines.py"
_STAGE_RECEIVERS = {"stage", "s", "st", "_mapping(stage)"}
_PIPELINE_RECEIVERS = {"pipeline", "current", "override", "merged_pipeline", "_mapping(pipeline)"}
_BASE_STAGE = {"id": "s", "agent": "developer", "task": "t", "mode": "sequential"}
_SECOND_STAGE = {"id": "u", "agent": "developer", "task": "u"}

# AC-58: one case per top-level stage field; the value is a complete stage.
STAGE_FIELD_CASES = {
    "id": {**_BASE_STAGE, "id": "renamed"},
    "agent": {**_BASE_STAGE, "agent": "code-reviewer"},
    "task": {**_BASE_STAGE, "task": "changed task"},
    "mode": {**_BASE_STAGE, "mode": "fanout"},
    "optional": {**_BASE_STAGE, "optional": True},
    "requires_approval": {**_BASE_STAGE, "requires_approval": True},
    "allow_orchestrator": {**_BASE_STAGE, "allow_orchestrator": True},
    "condition": {"id": "s", "agent": "developer", "task": "t", "mode": "conditional",
                  "condition": {"payload_flag": "ready"}},
    "fanout_items": {"id": "s", "agent": "developer", "mode": "fanout",
                     "fanout_items": [{"agent": "developer", "task": "t"}]},
    "parallel_group": {"id": "s", "mode": "parallel_group",
                       "parallel_group": [{"agent": "developer", "task": "t"}]},
    "loop": {"id": "s", "agent": "developer", "task": "t", "mode": "loop",
             "loop": {"generator": "developer", "critic": "code-reviewer", "max_iterations": 2}},
    "loop_ref": {"id": "s", "agent": "developer", "task": "t", "mode": "loop",
                 "loop_ref": "dev-review-loop"},
    "plan-driven": {"id": "s", "mode": "plan-driven", "plan-driven": {"fallback_agent": "developer"}},
    "run_pipeline": {"id": "s", "mode": "run_pipeline", "run_pipeline": "quick-fix"},
    "select": {**_BASE_STAGE, "select": "review"},
    "rework_from": {"id": "u", "agent": "developer", "task": "t", "mode": "loop",
                    "loop": {"generator": "developer", "critic": "code-reviewer",
                             "max_iterations": 2},
                    "rework_from": "s"},
}
# AC-58: one case per top-level pipeline field; the value is a complete pipeline.
PIPELINE_FIELD_CASES = {
    "description": {"description": "changed", "stages": [_BASE_STAGE]},
    "enabled": {"enabled": False, "stages": [_BASE_STAGE]},
    "max_depth": {"max_depth": 2, "stages": [_BASE_STAGE]},
    "signal_keywords": {"signal_keywords": ["ship it"], "stages": [_BASE_STAGE]},
    "approval_default": {"approval_default": True, "stages": [_BASE_STAGE]},
    "providers": {"providers": {"include": ["Claude"]}, "stages": [_BASE_STAGE]},
    "task-review": {"task-review": {"max-rounds": 2}, "stages": [_BASE_STAGE]},
    "on_error": {"on_error": "abort", "stages": [_BASE_STAGE]},
    "stages": {"stages": [_BASE_STAGE, _SECOND_STAGE]},
}


def _read_keys(source: str) -> tuple[set[str], set[str]]:
    """Stage and pipeline keys read in ``source`` (AST).

    Seen forms: ``.get("key")``, ``["key"]`` and ``"key" in ...`` on the receivers
    above. Known limit: a read through a new variable name is not noticed.
    """
    stage, pipeline = set(), set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Compare) and isinstance(node.ops[0], (ast.In, ast.NotIn)):
            key, receiver = node.left, node.comparators[0]
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "get" and node.args:
            key, receiver = node.args[0], node.func.value
        elif isinstance(node, ast.Subscript):
            key, receiver = node.slice, node.value
        else:
            continue
        if not (isinstance(key, ast.Constant) and isinstance(key.value, str)):
            continue
        name = ast.unparse(receiver)
        if name in _STAGE_RECEIVERS:
            stage.add(key.value)
        elif name in _PIPELINE_RECEIVERS:
            pipeline.add(key.value)
    return stage, pipeline


def _uncovered(source: str) -> tuple[set[str], set[str]]:
    """Fields read from ``source`` or declared by the check that have no case above."""
    stage, pipeline = _read_keys(source)
    stage |= set(_STAGE_SHAPE).union(*_REQUIRED_STAGE_FIELDS.values())
    pipeline |= set(_PIPELINE_SHAPE)
    return stage - set(STAGE_FIELD_CASES), pipeline - set(PIPELINE_FIELD_CASES)


def test_every_field_pipelines_py_reads_has_an_acceptance_case():           # AC-58 guard
    source = _PIPELINES_SOURCE.read_text(encoding="utf-8")
    stage, pipeline = _read_keys(source)
    assert {"loop_ref", "optional", "requires_approval", "run_pipeline"} <= stage
    assert {"enabled", "stages", "task-review"} <= pipeline
    assert _uncovered(source) == (set(), set()), "new stage or pipeline field without a case"


def test_guard_reports_a_synthetic_field_without_a_case(monkeypatch):       # AC-58 guard
    synthetic = ("def f(stage, pipeline):\n"
                 "    'in_stage_key' in stage, 'in_pipeline_key' not in pipeline\n"
                 "    _mapping(stage).get('wrapped_stage_key')\n"
                 "    _mapping(pipeline)['wrapped_pipeline_key']\n"
                 "    return stage.get('new_stage_key'), pipeline['new_pipeline_key']\n")
    monkeypatch.setitem(_STAGE_SHAPE, "shape_stage_key", str)
    monkeypatch.setitem(_REQUIRED_STAGE_FIELDS, "new-mode", ("required_stage_key",))
    monkeypatch.setitem(_PIPELINE_SHAPE, "shape_pipeline_key", str)
    assert _uncovered(synthetic) == (
        {"new_stage_key", "in_stage_key", "wrapped_stage_key", "shape_stage_key",
         "required_stage_key"},
        {"new_pipeline_key", "in_pipeline_key", "wrapped_pipeline_key", "shape_pipeline_key"})


@pytest.mark.parametrize("field", sorted(STAGE_FIELD_CASES))
def test_stage_field_is_saved_and_read_back_through_the_api(api: Api, field: str):  # AC-58
    case = copy.deepcopy(STAGE_FIELD_CASES[field])
    assert api("PUT", "/api/pipelines/c", {"stages": [_BASE_STAGE]})[0] == 200
    assert case != _BASE_STAGE
    stages = [case, _BASE_STAGE] if "rework_from" in case else [case]
    status, reply = api("PUT", "/api/pipelines/c", {"stages": stages})
    assert status == 200, reply
    stored = api.pipelines()["c"]["stages"][0]  # /api/pipelines/<name> writes the framework
    assert field in stored and stored[field] == case[field]
    assert stored == case


@pytest.mark.parametrize("field", sorted(PIPELINE_FIELD_CASES))
def test_pipeline_field_is_saved_and_read_back_through_the_api(api: Api, field: str):  # AC-58
    case = copy.deepcopy(PIPELINE_FIELD_CASES[field])
    base = {"stages": [_BASE_STAGE]}
    assert api("PUT", "/api/pipelines/c", base)[0] == 200
    assert case != base
    status, reply = api("PUT", "/api/pipelines/c", case)
    assert status == 200, reply
    stored = api.pipelines()["c"]  # /api/pipelines/<name> writes the framework
    assert field in stored and stored[field] == case[field]
    assert stored == case


# AC-59: every IC-16 row without `select`. Save: 400 with a byte-identical file, or
# a notice where the table says "Hinweis"/"Bestätigung". Sync: WARNING (grace period).
_IC16_ROWS = [
    pytest.param(_custom(mode="agent_decision"), 400, "pipeline.unknown-mode", "mode",
                 id="row1-unknown-mode"),
    pytest.param(_custom(optional="yes"), 400, "pipeline.invalid-type", "optional",
                 id="row1-wrong-type"),
    pytest.param(_custom(agent=""), 400, "pipeline.missing-field", "stages.s.agent: required",
                 id="row1-missing-field"),
    pytest.param(_custom(mode="loop", loop_ref="dev-review-loop",
                         loop={"generator": "developer", "critic": "code-reviewer"}),
                 400, "pipeline.invalid", "both 'loop' and 'loop_ref'",
                 id="row2-loop-and-loop-ref"),
    pytest.param(_custom(mode="loop", loop_ref="dev-review-loop", loop={}),
                 400, "pipeline.invalid", "both 'loop' and 'loop_ref'",
                 id="row2-empty-loop-and-loop-ref"),
    pytest.param({"overrides": {"gone": {"description": "d"}}}, 400, "pipeline.stale-override",
                 "custom-pipelines", id="row4-override-of-unknown-pipeline"),
    pytest.param({"overrides": {"quick-fix": {"stages": {"typo": {"task": "t"}}}}}, 400,
                 "pipeline.incomplete-stage", "typo", id="row5-unknown-stage-id-incomplete"),
    pytest.param({"overrides": {"gone": {"enabled": False}}}, 200, "pipeline.disabled-unknown",
                 "gone", id="row6-disabled-unknown-pipeline"),
    pytest.param({"custom-pipelines": {"quick-fix": {"stages": [_BASE_STAGE]}}}, 200,
                 "pipeline.replaces-framework", "quick-fix",
                 id="row7-own-pipeline-with-framework-name"),
    # The sync skips the pipeline. The signal row aborts the sync, so it has its own
    # tests: test_forbidden_signal_is_400_on_every_save_path and
    # test_hand_written_invalid_signal_aborts_the_sync_with_one_message.
    pytest.param({"custom-pipelines": {"a/b": {"stages": [STAGE]}}}, 400,
                 "pipeline.invalid-name", "'a/b'", id="row8-invalid-name"),
    pytest.param(_fix(id="other"), 400, "pipeline.id-mismatch", "differs from the key",
                 id="row10-id-mismatch"),
    pytest.param({"custom-pipelines": {"c": {"stages": [STAGE, STAGE]}}}, 400,
                 "pipeline.duplicate-id", "used more than once", id="row11-duplicate-id"),
]


def _sync_warnings(data: dict) -> list:
    from lib.config import build_variables  # scripts/ is on sys.path

    return build_variables({"quality-pipelines": data}, REPO_ROOT)[1]


@pytest.mark.parametrize("data,save_status,code,text", _IC16_ROWS)
def test_ic16_row_blocks_or_notices_on_save_and_warns_on_sync(
        api: Api, data, save_status, code, text):
    if save_status == 400:
        before = api.snapshot()
        status, reply = api.save_section(data)
        assert (status, reply["error"]) == (400, "bad_request"), reply
        assert any(e.startswith(f"{code}: ") and text in e for e in reply["errors"]), reply
        assert api.snapshot() == before
    else:
        status, reply = api.save_section(data, "?dry_run=1")  # notices come with a dry run
        assert status == 200 and reply["errors"] == [], reply
        assert any(n.startswith(f"{code}: ") and text in n for n in reply["notices"]), reply
        assert api.save_section(data)[0] == 200
    warnings = _sync_warnings(data)
    matching = [w for w in warnings if text in w]
    assert len(matching) == 1 and matching[0].startswith(f"{code}: "), warnings


def test_double_loop_source_still_warns_next_to_a_type_error():             # AC-59
    # A type error skips validate_pipelines() in the shared check.
    warnings = _sync_warnings(_custom(mode="loop", loop_ref="dev-review-loop",
                                      loop={}, optional="yes"))
    matching = [w for w in warnings if "both 'loop' and 'loop_ref'" in w]
    assert len(matching) == 1, warnings
    assert matching[0].startswith(
        "pipeline.invalid: custom: quality-pipelines.custom-pipelines.c: "), warnings


def test_shipped_pipelines_pass_the_save_check_through_the_api(api: Api):   # AC-59
    # Under new names: the save check ignores findings of unchanged entries.
    shipped = api.pipelines()
    copies = {f"{name}-copy": copy.deepcopy(pipeline) for name, pipeline in shipped.items()}
    url, body = "/api/pipelines?dry_run=1", {"pipelines": {**shipped, **copies}}
    status, reply = api("PUT", url, body)
    assert (status, reply["errors"]) == (200, []), reply
    for pipeline in copies.values():
        pipeline["stages"][0]["mode"] = "bogus"
    status, reply = api("PUT", url, body)
    for name in copies:
        assert any(f".{name}." in error for error in reply["errors"]), (name, status, reply)


# AC-57: an unchanged load and save through the API keeps every pipeline's data.
def test_unchanged_save_through_the_api_keeps_every_pipeline(api: Api):    # AC-57
    before = api("GET", "/api/pipelines")[1]
    pipelines = {**before["pipelines"], "x-unknown-key": {
        "description": "d", "mystery": {"a": [1, None]},
        "stages": [{"id": "s", "agent": "developer", "task": "t", "extra": True}]}}
    status, reply = api("PUT", "/api/pipelines?allow_lossy=1", {"pipelines": pipelines})
    assert status == 200, reply
    after = api("GET", "/api/pipelines")[1]
    assert after["pipelines"] == pipelines
    assert after["effective"] == {**before["effective"], "x-unknown-key": pipelines["x-unknown-key"]}


# AC-60: end to end in the project. The override is built by the shipped JS
# (buildPipelineOverride), saved, read as effective state, reset.

def _shipped() -> dict:
    return yaml.safe_load(
        (REPO_ROOT / "config" / "role-defaults.yaml").read_text(encoding="utf-8"))["quality_pipelines"]


def _stage_of(pipeline: dict, stage_id: str) -> dict:
    return next(stage for stage in pipeline["stages"] if stage.get("id") == stage_id)


def _first_stage(shipped: dict, predicate):
    return next((name, stage) for name, pipeline in shipped.items()
                for stage in pipeline.get("stages", [])
                if isinstance(stage, dict) and predicate(stage))


def _effective_of(api: Api, name: str) -> dict:
    return api("GET", "/api/pipelines")[1]["effective"][name]


def _save_reset_cycle(api: Api, name: str, shipped: dict, edited: dict, override: dict) -> None:
    framework = api.framework.read_bytes()
    assert api.save_section({"overrides": {name: override}})[0] == 200
    assert yaml.safe_load(api.project.read_text(encoding="utf-8"))["quality-pipelines"] \
        == {"overrides": {name: override}}
    assert api.framework.read_bytes() == framework
    assert _effective_of(api, name) == edited and edited != shipped[name]
    assert api.save_section({})[0] == 200                       # reset
    assert _effective_of(api, name) == shipped[name]
    assert api.framework.read_bytes() == framework


def test_round_count_change_saves_the_whole_loop_and_reset_restores(api: Api):  # AC-60
    shipped = _shipped()
    name, stage = _first_stage(shipped, lambda s: isinstance(s.get("loop"), dict))
    edited = copy.deepcopy(shipped[name])
    _stage_of(edited, stage["id"])["loop"]["max_iterations"] = stage["loop"]["max_iterations"] + 1
    override = _build(edited, framework=shipped[name])
    assert override == {"stages": {stage["id"]: {"loop": _stage_of(edited, stage["id"])["loop"]}}}
    _save_reset_cycle(api, name, shipped, edited, override)


def test_loop_ref_switched_to_inline_loop_saves_and_reset_restores(api: Api):  # AC-60
    shipped = _shipped()
    name, stage = _first_stage(shipped, lambda s: "loop_ref" in s)
    edited = copy.deepcopy(shipped[name])
    target = _stage_of(edited, stage["id"])
    del target["loop_ref"]
    target["loop"] = {"generator": "developer", "critic": "code-reviewer", "max_iterations": 2}
    override = _build(edited, framework=shipped[name])
    assert override == {"stages": {stage["id"]: {"loop": target["loop"]}}}
    assert "loop_ref" not in _stage_of(_effective(override, framework=shipped[name]), stage["id"])
    _save_reset_cycle(api, name, shipped, edited, override)


def test_removed_stage_field_is_saved_as_null_and_gone_in_effective(api: Api):  # AC-60
    shipped = _shipped()
    edited = copy.deepcopy(shipped["feature-lifecycle"])
    del _stage_of(edited, "approve")["requires_approval"]
    override = _build(edited, framework=shipped["feature-lifecycle"])
    assert override == {"stages": {"approve": {"requires_approval": None}}}
    _save_reset_cycle(api, "feature-lifecycle", shipped, edited, override)


# F7: write target switch with unsaved edits, and deleting an own project pipeline.

def test_target_switch_with_unsaved_edits_cancel_keeps_target_and_draft():     # F7
    out = _run_editor("""
    out.gets = gets.length;
    await type($("pl-0-desc"), "draft");
    await pick(byId(view, "pipeline-target"), "framework");
    out.target = $("pipeline-target").value;
    out.desc = $("pl-0-desc").value;
    out.dirty = router.dirty;
    out.confirms = confirms.slice();
    out.fetched = gets.length - out.gets;
    out.puts = puts.length;
    """, {"p": _FRAMEWORK}, setup="confirmAnswer = false;", target=None)
    assert out["target"] == "project" and out["desc"] == "draft"
    assert out["dirty"] is True and out["puts"] == 0 and out["fetched"] == 0
    assert len(out["confirms"]) == 1 and "Discard" in out["confirms"][0]


def test_target_switch_with_unsaved_edits_confirm_switches_and_discards():     # F7
    out = _run_editor("""
    await type($("pl-0-desc"), "draft");
    await pick(byId(view, "pipeline-target"), "framework");
    out.target = $("pipeline-target").value;
    out.desc = $("pl-0-desc").value;
    out.dirty = router.dirty;
    out.confirms = confirms.length;
    """, {"p": _FRAMEWORK}, target=None)
    assert (out["target"], out["desc"], out["dirty"], out["confirms"]) == ("framework", "d", False, 1)


def test_deleting_own_project_pipeline_removes_it_from_the_saved_payload():    # F7
    project = {"custom-pipelines": {"mine": {"stages": [dict(STAGE)]}}, "unknown-key": True}
    out = _run_editor("""
    const deletes = all(view, n => n.tag === "button" && n.textContent === "Delete pipeline");
    out.deleteButtons = deletes.length;
    await fire(deletes[0], "click");
    out.confirms = confirms.slice();
    await save(); out.sent = puts.at(-1).body.data;
    """, {"p": _FRAMEWORK}, setup=f"""
    server.project = {json.dumps(project)};
    server.effective = {{ p: {json.dumps(_FRAMEWORK)}, mine: {json.dumps({"stages": [STAGE]})} }};
    """, target=None)
    assert out["deleteButtons"] == 1
    assert out["confirms"] == ['Delete pipeline "mine"?']
    assert "mine" not in out["sent"].get("custom-pipelines", {})
    assert "mine" not in out["sent"].get("overrides", {})
    assert out["sent"]["unknown-key"] is True


# --------------------------------------------------------------------------- #
# Signal characters (#1866) and pipeline names (#1867)                        #
# --------------------------------------------------------------------------- #

BAD_SIGNALS = ["a|b", "a;b", "{{FOO}}", "<b>", "a\nb", "", " Hotfix"]
BAD_NAMES = ["a/b", "../../x", "../agents/developer", "a\n## text", "it's", "name\n"]


def _assert_rejected(api: Api, replies: list, code: str, before: dict) -> None:
    for status, reply in replies:
        assert (status, reply.get("error")) == (400, "bad_request"), reply
        assert any(e.startswith(f"{code}: ") for e in reply["errors"]), reply
    assert api.snapshot() == before


def _save_on_every_path(api: Api, name: str, pipeline: dict) -> list:
    """Section and document save of the project, pipeline API and framework document."""
    section = {"custom-pipelines": {name: pipeline}}
    document = yaml.safe_load(api.framework.read_text(encoding="utf-8"))
    document["quality_pipelines"][name] = pipeline
    return [api.save_section(section),
            api("PUT", "/api/config/project", {"quality-pipelines": section}),
            api("PUT", "/api/pipelines", {"pipelines": {**api.pipelines(), name: pipeline}}),
            api("PUT", "/api/config/role-defaults", document)]


@pytest.mark.parametrize("signal", BAD_SIGNALS)
def test_forbidden_signal_is_400_on_every_save_path(api: Api, signal):
    before = api.snapshot()
    pipeline = {"signal_keywords": ["ok", signal], "stages": [STAGE]}
    replies = _save_on_every_path(api, "c", pipeline)
    replies += [api("PUT", "/api/pipelines/c", pipeline),
                api.save_section(
                    {"overrides": {"quick-fix": {"signal_keywords": [signal]}}}),
                # The sync judges a disabled override too.
                api.save_section({"overrides": {"quick-fix": {
                    "enabled": False, "signal_keywords": [signal]}}})]
    _assert_rejected(api, replies, "pipeline.invalid-signal", before)


def test_valid_signal_saves(api: Api):
    status, reply = api.save_section(
        {"overrides": {"quick-fix": {"signal_keywords": ["Hot fix", "C++/CI: rot"]}}})
    assert status == 200, reply


def test_hand_written_invalid_signal_aborts_the_sync_with_one_message():
    from lib.io import SyncError

    # build_variables() runs before the first write of a sync.
    with pytest.raises(SyncError) as error:
        _sync_warnings({"overrides": {"quick-fix": {"signal_keywords": ["a|b"]}}})
    assert str(error.value).splitlines() == [
        "routing.invalid-entry: project: quality-pipelines.overrides.quick-fix."
        "signal_keywords: 'a|b' contains the forbidden character '|'"]


def test_shipped_pipeline_names_match_the_rule():
    assert all(is_valid_pipeline_name(name) for name in _shipped())


@pytest.mark.parametrize("name", BAD_NAMES)
def test_invalid_pipeline_name_is_400_on_every_save_path(api: Api, name):
    before = api.snapshot()
    _assert_rejected(api, _save_on_every_path(api, name, {"stages": [STAGE]}),
                     "pipeline.invalid-name", before)


def test_badly_named_project_pipeline_can_be_deleted(api: Api):
    good = {"stages": [STAGE]}
    api.set_section({"custom-pipelines": {"a/b": good, "ok": good}})
    # Stored value: saving an untouched entry stays possible, deleting it too.
    assert api.save_section({"custom-pipelines": {"a/b": good, "ok": good, "c": good}})[0] == 200
    status, reply = api.save_section({"custom-pipelines": {"ok": good}})
    assert status == 200, reply


@pytest.mark.parametrize("name", ["a/b", "it's"])
def test_badly_named_framework_pipeline_can_be_deleted(api: Api, name):
    document = yaml.safe_load(api.framework.read_text(encoding="utf-8"))
    document["quality_pipelines"][name] = {"stages": [STAGE]}
    api.framework.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    status, reply = api("DELETE", f"/api/pipelines/{name}?allow_lossy=1")
    assert status == 200 and name not in api.pipelines(), reply


def test_sync_warns_and_skips_only_the_badly_named_pipeline():
    from lib.config import build_variables
    from lib.pipelines import PIPELINES_EFFECTIVE_KEY

    good = {"signal_keywords": ["zzz"], "stages": [STAGE]}
    variables, warnings = build_variables(
        {"quality-pipelines": {"custom-pipelines": {"a/b": good, "fine": good}}}, REPO_ROOT)
    effective = variables[PIPELINES_EFFECTIVE_KEY]
    assert "fine" in effective and "quick-fix" in effective and "a/b" not in effective
    assert "a/b" not in variables["PIPELINE_MATCH_TABLE"]
    assert [w.split(":")[0] for w in warnings if "a/b" in w] == ["pipeline.invalid-name"]


def test_detail_files_recover_from_a_badly_named_index_entry(tmp_path: Path):
    from lib.log import SyncLog
    from lib.pipelines import sync_pipeline_detail_files

    target = tmp_path / ".claude" / "pipeline-details"
    (target / "a").mkdir(parents=True)
    (target / "a" / "b.md").write_text("old", encoding="utf-8")
    (target / ".agent-meta-managed").write_text("a/b.md\n", encoding="utf-8")
    stages = {"stages": [{**STAGE, "mode": "sequential"}]}
    sync_pipeline_detail_files({"a/b": stages, "../x": stages, "fine": stages}, "Claude",
                               target, tmp_path, {}, SyncLog(), dry_run=False)
    assert not (target / "a" / "b.md").exists()
    assert (target / "fine.md").is_file()
    assert (target / ".agent-meta-managed").read_text(encoding="utf-8").split() == ["fine.md"]


def test_backup_of_a_nested_stale_file_is_a_sibling(tmp_path: Path):
    from lib.log import SyncLog
    from lib.rule_index import cleanup_stale_managed_files

    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "b.md").write_text("old", encoding="utf-8")
    backups = cleanup_stale_managed_files(
        tmp_path, tmp_path, {"a/b.md"}, set(), SyncLog(), False, "gone", backup=True)
    assert len(backups) == 1 and backups[0].startswith("a/b.md.sync-backup-")
    assert (tmp_path / backups[0]).read_text(encoding="utf-8") == "old"


def test_add_pipeline_reports_an_invalid_name_at_the_field():
    out = _run_editor("""
    fire(button(view, "Add pipeline"), "click");  // settles when the dialog closes
    await tick();
    const input = all(modal.box, n => n.tag === "input")[0];
    for (const name of ["a/b", "it's", ""]) {
      await type(input, name); await press("OK");
      if (!modal || input.attrs["aria-invalid"] !== "true") out.accepted = name;
    }
    out.message = modal.box.textContent;
    await type(input, "ok-name_2"); await press("OK");
    out.open = !!modal;
    await save(); out.sent = puts.at(-1).body.data;
    """, {"p": _FRAMEWORK}, target=None)
    assert "accepted" not in out and "a-z" in out["message"] and out["open"] is False
    assert list(out["sent"]["custom-pipelines"]) == ["ok-name_2"]


def test_add_pipeline_dialog_links_and_clears_the_error_and_swallows_enter():
    out = _run_editor("""
    fire(button(view, "Add pipeline"), "click");
    await tick();
    const input = all(modal.box, n => n.tag === "input")[0];
    const error = all(modal.box, n => n.attrs.role === "alert")[0];
    await type(input, "a/b"); await press("OK");
    out.linked = !!error.attrs.id && input.attrs["aria-describedby"] === error.attrs.id;
    await type(input, "ok");
    out.cleared = [error.textContent, "aria-invalid" in input.attrs];
    // Without preventDefault, Enter also clicks the button that gets the focus back.
    out.prevented = false;
    await fire(input, "keydown", { key: "Enter", preventDefault() { out.prevented = true; } });
    await tick();
    out.open = !!modal;
    """, {"p": _FRAMEWORK}, target=None)
    assert out == {"linked": True, "cleared": ["", False], "prevented": True, "open": False}


# --------------------------------------------------------------------------- #
# Review findings: non-string names, legacy names, log escaping, overrides     #
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("se_focus", [False, True])
@pytest.mark.parametrize("name", [123, None, True])
def test_sync_skips_only_a_non_string_pipeline_name(tmp_path: Path, name, se_focus):
    from lib.config import build_variables
    from lib.log import SyncLog
    from lib.pipelines import PIPELINES_EFFECTIVE_KEY, sync_pipeline_detail_files

    good = {"signal_keywords": ["zzz"], "stages": [{**STAGE, "mode": "sequential"}]}
    variables, warnings = build_variables(
        {"se-focus": se_focus,
         "quality-pipelines": {"custom-pipelines": {name: good, "fine": good}}}, REPO_ROOT)
    effective = variables[PIPELINES_EFFECTIVE_KEY]
    assert {"fine", "quick-fix"} <= set(effective) and name not in effective
    invalid = [w for w in warnings if w.startswith("pipeline.invalid-name: ")]
    assert len(invalid) == 1 and f"the name {name!r} must match" in invalid[0], warnings
    sync_pipeline_detail_files(effective, "Claude", tmp_path, tmp_path, {}, SyncLog(),
                               dry_run=False)
    assert (tmp_path / "fine.md").is_file() and (tmp_path / "quick-fix.md").is_file()


@pytest.mark.parametrize("section", ["custom-pipelines", "overrides"])
@pytest.mark.parametrize("name", [123, None, True])
def test_non_string_project_pipeline_can_be_deleted(api: Api, name, section):
    good = {"stages": [STAGE]}
    api.set_section({section: {name: good}, "custom-pipelines": {
        **({name: good} if section == "custom-pipelines" else {}), "ok": good}})
    # JSON has no such key: every section save through the API drops the entry.
    status, reply = api.save_section({"custom-pipelines": {"ok": good, "c": good}})
    assert status == 200, reply


def test_null_framework_pipeline_can_be_deleted(api: Api):
    document = yaml.safe_load(api.framework.read_text(encoding="utf-8"))
    pipelines = dict(document["quality_pipelines"])
    document["quality_pipelines"][None] = {"stages": [STAGE]}
    api.framework.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    status, reply = api("PUT", "/api/pipelines?allow_lossy=1", {"pipelines": pipelines})
    assert status == 200, reply


def test_edited_legacy_name_with_a_colon_is_checked(api: Api):
    good = {"stages": [STAGE]}
    api.set_section({"custom-pipelines": {"a: b": good, "ok": good}})
    assert api.save_section(
        {"custom-pipelines": {"a: b": good, "ok": {**good, "description": "n"}}})[0] == 200
    before = api.snapshot()
    reply = api.save_section(
        {"custom-pipelines": {"a: b": {**good, "description": "n"}, "ok": good}})
    _assert_rejected(api, [reply], "pipeline.invalid-name", before)


def test_findings_and_notices_escape_control_characters():
    stages = {"stages": [STAGE]}
    warnings = _sync_warnings({
        "overrides": {"x\n## y": {"enabled": False}},
        "custom-pipelines": {"x\r## y": stages, "x\x1b[31m": stages}})
    own = [w for w in warnings if w.startswith("pipeline.")]
    assert len(own) >= 3 and not [w for w in own if re.search(r"[\x00-\x1f\x7f-\x9f]", w)], own


@pytest.mark.parametrize("data", [
    pytest.param({"overrides": {"quick-fix": {
        "enabled": False, "stages": {"fix": {"id": "other"}}}}}, id="disabled-override"),
    pytest.param({**_fix(id="other"), "custom-pipelines": {"quick-fix": {"stages": [STAGE]}}},
                 id="replaced-by-custom"),
])
def test_id_mismatch_ignores_an_override_without_effect(api: Api, data):
    assert not [w for w in _sync_warnings(data) if w.startswith("pipeline.id-mismatch")]
    status, reply = api.save_section(data)
    assert status == 200, reply


def test_finding_belongs_to_the_longest_matching_pipeline_name(api: Api):      # #1875
    document = _framework_doc(api)
    good = {"stages": [STAGE]}
    for name in ("a", "a: b", "a:b", "a.b"):
        document["quality_pipelines"][name] = copy.deepcopy(good)
    api.framework.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    status, reply = api("PUT", "/api/pipelines/a", {**good, "description": "changed"})
    assert status == 200, reply
    before = api.snapshot()
    status, reply = api("PUT", "/api/pipelines/a.b", {**good, "description": "changed"})
    assert status == 400, reply
    assert reply["errors"] and all(".a.b: " in error for error in reply["errors"]), reply
    assert api.snapshot() == before


@pytest.mark.parametrize("key", [None, 123, True, 1.5])
def test_saving_next_to_a_non_string_pipeline_key(api: Api, key):              # #1876
    document = _framework_doc(api)
    document["quality_pipelines"][key] = {"stages": [STAGE]}
    api.framework.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    for method, path, body in (("PUT", "/api/pipelines/c", {"stages": [STAGE]}),
                               ("DELETE", "/api/pipelines/docs-update", None)):
        status, reply = api(method, path, body)
        assert status == 200, reply
        assert key in _framework_doc(api)["quality_pipelines"]


def test_reversed_pipeline_order_is_stored(api: Api):                          # #1857
    reordered = dict(reversed(list(api.pipelines().items())))
    status, reply = api("PUT", "/api/pipelines?allow_lossy=1", {"pipelines": reordered})
    assert status == 200, reply
    assert list(_framework_doc(api)["quality_pipelines"]) == list(reordered)


def test_type_change_from_one_to_true_is_stored(api: Api):                     # #1857
    for value in (1, True):
        pipeline = {**api.pipelines()["docs-update"], "x-flag": value}
        status, reply = api("PUT", "/api/pipelines/docs-update?allow_lossy=1", pipeline)
        assert status == 200, reply
    assert _framework_doc(api)["quality_pipelines"]["docs-update"]["x-flag"] is True


def test_missing_route_and_forbidden_write_win_over_dry_run(                   # #1857
        api: Api, tmp_path, monkeypatch):
    assert api("POST", "/api/nope?dry_run=1", {})[0] == 404
    _set_mode(monkeypatch, tmp_path, "project_admin")
    before = api.snapshot()
    assert api("PUT", "/api/config/export?dry_run=1", {})[0] == 403
    assert api.snapshot() == before


def test_deleting_a_pipeline_takes_its_comment_along(api: Api):                # #1857
    text = api.framework.read_text(encoding="utf-8")
    marked = text.replace("\n  docs-update:\n", "\n  # about docs-update\n  docs-update:\n", 1)
    assert marked != text
    api.framework.write_text(marked, encoding="utf-8")
    status, reply = api("DELETE", "/api/pipelines/docs-update")
    assert (status, reply["error"]) == (409, "lossy"), reply
    assert api.framework.read_text(encoding="utf-8") == marked
    status, reply = api("DELETE", "/api/pipelines/docs-update?allow_lossy=1")
    assert status == 200, reply
    assert "about docs-update" not in api.framework.read_text(encoding="utf-8")


@pytest.mark.parametrize("change,code", [
    (lambda pairs: [{**pairs[0], "max_iterations": 0}, *pairs[1:]], "reflection.out-of-range"),
    (lambda pairs: [{**pairs[0], "max_iterations": -3}, *pairs[1:]], "reflection.out-of-range"),
    (lambda pairs: [{**pairs[0], "max_iterations": "x"}, *pairs[1:]], "reflection.invalid-type"),
    (lambda pairs: [{**pairs[0], "max_iterations": True}, *pairs[1:]], "reflection.invalid-type"),
    (lambda pairs: [*pairs, dict(pairs[0])], "reflection.duplicate-id"),
    (lambda pairs: [*pairs, "x"], "reflection.invalid-type"),
], ids=["zero", "negative", "text", "bool", "duplicate", "no-mapping"])
def test_invalid_reflection_pair_is_400_and_file_identical(api: Api, change, code):  # R-06
    pairs, before = change(copy.deepcopy(api.pairs())), api.snapshot()
    status, reply = api("PUT", "/api/reflection-pairs?allow_lossy=1",
                        {"reflection_pairs": pairs})
    assert status == 400, reply
    assert any(e.startswith(f"{code}: framework: ") for e in reply["errors"]), reply
    assert api.snapshot() == before


def test_stored_invalid_pair_blocks_only_its_own_change(api: Api):             # R-06
    text = api.framework.read_text(encoding="utf-8")
    broken = text.replace(
        "  generator: se-test-engineer\n  critic: se-testreviewer\n  max_iterations: 3\n",
        "  generator: se-test-engineer\n  critic: se-testreviewer\n  max_iterations: 0\n", 1)
    assert broken != text
    api.framework.write_text(broken, encoding="utf-8")
    status, reply = api("POST", "/api/reflection-pairs?allow_lossy=1",
                        {**api.pairs()[0], "max_iterations": 9})
    assert status == 200, reply


def test_deleting_a_pipeline_keeps_adjoining_block_scalar_comment_line(api: Api):
    text = api.framework.read_text(encoding="utf-8")
    description = (
        "    description: 'Codebase refactoring: blast-radius analysis → implement → review\n"
        "      → commit. Use for cross-cutting refactorings, not trivial renames.'\n")
    assert description in text
    text = text.replace(description, "", 1)
    anchor = "\n    on_error: escalate_to_orchestrator\n  docs-update:\n"
    assert anchor in text
    text = text.replace(
        anchor,
        "\n    on_error: escalate_to_orchestrator\n"
        "    description: |\n"
        "      refactor code\n"
        "      # keep this block-scalar line\n"
        "  docs-update:\n", 1)
    api.framework.write_text(text, encoding="utf-8")
    status, reply = api("DELETE", "/api/pipelines/docs-update?dry_run=1")
    assert (status, reply["lost_comments"]) == (200, False), reply
    status, reply = api("DELETE", "/api/pipelines/docs-update")
    assert status == 200, reply
    after = api.framework.read_text(encoding="utf-8")
    assert "      # keep this block-scalar line\n" in after
    assert "docs-update" not in _framework_doc(api)["quality_pipelines"]


def test_changed_non_list_reflection_pairs_is_400_and_file_identical(api: Api):
    text = api.framework.read_text(encoding="utf-8")
    head, rest = text.split("\nreflection_pairs:\n", 1)
    _, tail = rest.split("\nquality_pipelines:\n", 1)
    api.framework.write_text(
        head + "\nreflection_pairs: x\nquality_pipelines:\n" + tail, encoding="utf-8")
    document = yaml.safe_load(api.framework.read_text(encoding="utf-8"))
    assert document["reflection_pairs"] == "x"
    document["reflection_pairs"] = "y"
    before = api.snapshot()
    status, reply = api("PUT", "/api/config/role-defaults", document)
    assert status == 400, reply
    assert "reflection.invalid-type: framework: reflection_pairs: expected a list" in reply["errors"]
    assert api.snapshot() == before
