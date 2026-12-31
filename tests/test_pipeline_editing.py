"""Pipeline write API (spec IC-16, plan task 18): validation, base hash, dry run,
comment protection and protection of used pipelines and reflection pairs.

Every test works on a throw-away copy of ``config/role-defaults.yaml`` and
``.meta-config/project.yaml``; the repository files are never written.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import io
import json
import shutil
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))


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
                for p in parent.iterdir()}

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

def test_bulk_put_missing_used_pipeline_is_409_with_users(api: Api):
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


def test_bulk_put_missing_used_reflection_pair_is_409_with_users(api: Api):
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


def test_renaming_used_pair_is_409(api: Api):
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


def test_removing_used_custom_pipeline_from_project_is_409(api: Api):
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


def test_pipeline_name_with_colon_is_quoted(api: Api):
    before = _framework_doc(api)
    pipelines = {**api.pipelines(), "a: b": {"stages": [STAGE]}}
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
