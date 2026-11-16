"""Unit tests for the rebaseline helper (#1237, #1115). All runners are mocked."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import rebaseline as rb  # noqa: E402


def _fake_root(tmp_path: Path) -> Path:
    (tmp_path / ".meta-config").mkdir(parents=True)
    (tmp_path / ".meta-config" / "project.yaml").write_text("x: 1\n", encoding="utf-8")
    return tmp_path


# --- Task 1: root resolution and runner -------------------------------------


def test_resolve_root_ignores_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    script = REPO_ROOT / "scripts" / "rebaseline.py"
    assert rb.resolve_root(script) == REPO_ROOT
    assert os.getcwd() == str(tmp_path.resolve())


def test_resolve_root_override(tmp_path):
    assert rb.resolve_root(REPO_ROOT / "scripts" / "rebaseline.py", tmp_path) == tmp_path.resolve()


def test_build_sync_cmd_always_has_config(tmp_path):
    root = _fake_root(tmp_path)
    cmd = rb.build_sync_cmd(root, "--check")
    assert cmd[0] == sys.executable
    assert cmd[cmd.index("--config") + 1] == str(root / ".meta-config" / "project.yaml")
    assert cmd[-1] == "--check"


def test_missing_config_raises_exit_2(tmp_path):
    with pytest.raises(rb.RebaselineError) as exc:
        rb.build_sync_cmd(tmp_path)
    assert exc.value.exit_code == rb.EXIT_USAGE == 2


def test_run_step_sets_cwd(tmp_path):
    calls = []

    def runner(cmd, **kw):
        calls.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    rb.run_step(["x"], tmp_path, runner=runner)
    assert calls[0][1]["cwd"] == str(tmp_path)


# --- Task 2: snapshot and rollback ------------------------------------------


def test_snapshot_restores_change_create_delete(tmp_path):
    root = tmp_path / "r"
    (root / "d").mkdir(parents=True)
    (root / "a.txt").write_bytes(b"A\r\n")
    (root / "d" / "b.txt").write_bytes(b"B")
    (root / "out.txt").write_bytes(b"untouched")
    snap = rb.Snapshot.take(root, ["a.txt", "d", "missing.txt"], tmp_path / "store")
    (root / "a.txt").write_bytes(b"changed")
    (root / "d" / "b.txt").unlink()
    (root / "d" / "new.txt").write_bytes(b"new")
    (root / "missing.txt").write_bytes(b"created")
    (root / "out.txt").write_bytes(b"other")
    snap.restore()
    assert (root / "a.txt").read_bytes() == b"A\r\n"
    assert (root / "d" / "b.txt").read_bytes() == b"B"
    assert not (root / "d" / "new.txt").exists()
    assert not (root / "missing.txt").exists()
    assert (root / "out.txt").read_bytes() == b"other"


# --- Task 3: diff gate -------------------------------------------------------

_HK = "tests/fixtures/ac01-baseline/hashes.json"


def test_derive_expected_stems():
    stems = rb.derive_expected_stems([
        "agents/1-generic/git.md", "rules/2-platform/a2a-delegation-gates.md",
        "hooks/1-generic/orchestrator-guard-impl.sh",
        "agents/1-generic/skills/conventions/SKILL.md", "config/x.yaml", "scripts/lib/a.py"])
    assert stems == {"git", "a2a-delegation-gates", "orchestrator-guard-impl", "conventions"}


def test_gate_allowed_stem_passes():
    keys = {_HK: ["Claude/.claude/agents/git.md", "Gemini/.gemini/agents/git.md"]}
    assert rb.check_gate([_HK], keys, [], [], {"git"}) == []


def test_gate_foreign_key_violates():
    keys = {_HK: ["Claude/.claude/agents/git.md", "Claude/.claude/agents/tester.md"]}
    out = rb.check_gate([_HK], keys, [], [], {"git"})
    assert len(out) == 1 and "tester.md" in out[0]


def test_gate_expect_key_glob_allows():
    keys = {_HK: ["Claude/.claude/agents/tester.md"]}
    assert rb.check_gate([_HK], keys, [], ["*/tester.md"], set()) == []


def test_gate_config_source_without_expect_is_fail_closed():
    stems = rb.derive_expected_stems(["config/role-defaults.yaml"])
    assert stems == set()
    assert rb.check_gate([_HK], {_HK: ["Claude/x.md"]}, [], [], stems)


def test_gate_file_allowlist_and_expect():
    assert rb.check_gate(["standalone/agents/a.md", "tests/fixtures/topology-golden/a2a-delegation-gates.role-active.md"], {}, [], [], set()) == []
    bad = rb.check_gate(["agents/1-generic/git.md"], {}, [], [], set())
    assert bad and "agents/1-generic/git.md" in bad[0]
    assert rb.check_gate(["docs/x.md"], {}, ["docs/*.md"], [], set()) == []


def test_gate_sync_side_effects_only_when_requested():
    assert rb.check_gate(["CLAUDE.md"], {}, [], [], set())
    assert rb.check_gate(["CLAUDE.md"], {}, [], [], set(), sync_step=True) == []


# --- Task 4: pin registry and impact report ---------------------------------

from lib import rebaseline_pins as rp  # noqa: E402


def test_registry_has_all_classes_and_fixtures():
    assert {p.klass for p in rp.PINS} == {"AC", "AC-T4", "SG", "CG", "TG", "H1", "H2", "SA", "CE"}
    tg = {p.action for p in rp.PINS if p.klass == "TG"}
    assert tg == {"auto", "report-only"}
    paths = [x for p in rp.PINS for x in p.paths]
    assert "tests/fixtures/compact-golden/agents-managed.md" in paths
    assert "tests/fixtures/topology-golden/schema-property-paths.json" in paths
    assert all(p.action in ("auto", "report-only") for p in rp.PINS)


def _full_root(tmp_path):
    root = _fake_root(tmp_path)
    for pin in rp.PINS:
        for rel in pin.paths:
            f = root / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("{}" if rel.endswith(".json") else "x", encoding="utf-8")
    return root


def test_impact_report_marks_red_detector(tmp_path):
    root = _full_root(tmp_path)
    seen = []

    def runner(cmd, **kw):
        seen.append(cmd)
        red = any("test_gate_card_compact" in c for c in cmd)
        return subprocess.CompletedProcess(cmd, 1 if red else 0, "boom" if red else "", "")

    handlers = {"ac01": lambda *a: (0, ""), "fixture_digest": lambda *a: (0, "")}
    report = rp.impact_report(root, runner, handlers=handlers, basetemp=None)
    by = {(s.klass, s.artifact): s for s in report}
    assert by[("CG", "compact-golden")].state == "betroffen"
    assert by[("SG", "slimming-golden")].state == "ok"
    assert all(s.state in ("ok", "betroffen", "n/a") for s in report)


def test_impact_report_missing_paths_is_na(tmp_path):
    root = _fake_root(tmp_path)
    report = rp.impact_report(root, lambda c, **k: subprocess.CompletedProcess(c, 0, "", ""),
                              handlers={"ac01": lambda *a: (0, ""), "fixture_digest": lambda *a: (0, "")},
                              basetemp=None)
    assert {s.state for s in report} == {"n/a"}


# --- Task 5: write steps, preflight, base --------------------------------------

import hashlib  # noqa: E402
import json  # noqa: E402
from types import SimpleNamespace  # noqa: E402


class FakeRunner:
    """Records every call; answers by substring of the joined command."""

    def __init__(self, answers=None, rc=0):
        self.calls, self.answers, self.rc = [], answers or {}, rc

    def __call__(self, cmd, **kw):
        line = " ".join(str(c) for c in cmd)
        self.calls.append((line, kw))
        for key, (rc, out) in self.answers.items():
            if key in line:
                return subprocess.CompletedProcess(cmd, rc, out() if callable(out) else out, "")
        return subprocess.CompletedProcess(cmd, self.rc, "", "")


def _ctx(tmp_path, runner=None, **kw):
    root = _fake_root(tmp_path / "root")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    return rb.RunCtx(root, runner or FakeRunner(), scratch, base=kw.pop("base", "origin/main"), **kw)


def _use_repo_test_modules(monkeypatch):
    orig = rb.load_test_module
    monkeypatch.setattr(rb, "load_test_module", lambda root, name: orig(REPO_ROOT, name))


def test_step_order_is_fixed():
    assert rb.STEP_ORDER == ("ac01", "standalone", "sync", "topology", "digests", "ceilings")


def test_step_ac01_patches_only_differing_keys_and_is_idempotent(tmp_path, monkeypatch):
    _use_repo_test_modules(monkeypatch)
    ctx = _ctx(tmp_path)
    mf = ctx.root / rb.HASHES_AC01
    mf.parent.mkdir(parents=True)
    base = {"Claude/a.md": "1", "Claude/b.md": "2", "Claude/c.md": "3"}
    mf.write_text(json.dumps(base, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    ctx.cache["matrix"] = (dict(base, **{"Claude/b.md": "9", "Claude/new.md": "4"}), tmp_path)
    res = rb.step_ac01(ctx)
    got = json.loads(mf.read_text(encoding="utf-8"))
    assert got == {"Claude/a.md": "1", "Claude/b.md": "9", "Claude/c.md": "3", "Claude/new.md": "4"}
    assert mf.read_text(encoding="utf-8") == json.dumps(got, indent=1, sort_keys=True) + "\n"
    assert res.wrote == 2
    assert rb.step_ac01(ctx).wrote == 0  # second run: nothing left to write


def test_step_standalone_and_sync_use_config_and_cwd(tmp_path):
    ctx = _ctx(tmp_path)
    rb.step_standalone(ctx)
    rb.step_sync(ctx)
    (c1, k1), (c2, k2) = ctx.runner.calls
    assert "--render-standalone" in c1 and "--render-standalone" not in c2
    cfg = str(ctx.root / ".meta-config" / "project.yaml")
    assert "--config " + cfg in c1 and "--config " + cfg in c2
    assert k1["cwd"] == k2["cwd"] == str(ctx.root)


def test_subprocess_failure_is_exit_4(tmp_path):
    ctx = _ctx(tmp_path, FakeRunner(rc=1))
    with pytest.raises(rb.RebaselineError) as exc:
        rb.step_sync(ctx)
    assert exc.value.exit_code == rb.EXIT_STEP


def test_step_topology_writes_only_changed_fixture(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path)
    d = ctx.root / "tests" / "fixtures" / "topology-golden"
    d.mkdir(parents=True)
    (d / "a2a-delegation-gates.role-active.md").write_bytes(b"same\n")
    (d / "a2a-delegation-gates.role-inactive.md").write_bytes(b"old\n")
    fake = SimpleNamespace(render_topology_rule=lambda active, root: "same\n" if active else "new\n")
    monkeypatch.setattr(rb, "load_test_module", lambda root, name: fake)
    res = rb.step_topology(ctx)
    assert res.wrote == 1
    assert (d / "a2a-delegation-gates.role-inactive.md").read_bytes() == b"new\n"
    assert (d / "a2a-delegation-gates.role-active.md").read_bytes() == b"same\n"


def _digest_ctx(tmp_path, monkeypatch, tree_changed):
    git = {"diff --name-only": (0, "tests/fixtures/slimming-golden/x.md\n" if tree_changed else "")}
    ctx = _ctx(tmp_path, FakeRunner(git))
    for name in ("slimming-golden", "compact-golden"):
        (ctx.root / "tests" / "fixtures" / name).mkdir(parents=True)
        (ctx.root / "tests" / "fixtures" / name / "f.txt").write_text(name, encoding="utf-8")
    old = "a" * 64
    src = ("# log line stays\n_FIXTURE_TREES = {\n"
           '    "slimming-golden": "%s",\n    "compact-golden": "%s",\n}\n' % (old, old))
    (ctx.root / rb.DIGEST_TEST).write_text(src, encoding="utf-8")
    fake = SimpleNamespace(
        _FIXTURE_TREES={"slimming-golden": old, "compact-golden": hashlib.sha256(b"compact-golden").hexdigest()},
        _fixture_tree_sha256=lambda p: hashlib.sha256(p.name.encode()).hexdigest())
    monkeypatch.setattr(rb, "load_test_module", lambda root, name: fake)
    return ctx, src, old


def test_step_digests_patches_only_the_literal(tmp_path, monkeypatch):
    ctx, src, old = _digest_ctx(tmp_path, monkeypatch, tree_changed=True)
    res = rb.step_digests(ctx)
    new = hashlib.sha256(b"slimming-golden").hexdigest()
    out = (ctx.root / rb.DIGEST_TEST).read_text(encoding="utf-8")
    assert out == src.replace('"slimming-golden": "%s"' % old, '"slimming-golden": "%s"' % new)
    assert res.wrote == 1 and not res.violations


def test_step_digests_unchanged_tree_is_a_violation(tmp_path, monkeypatch):
    ctx, src, _ = _digest_ctx(tmp_path, monkeypatch, tree_changed=False)
    res = rb.step_digests(ctx)
    assert res.violations and (ctx.root / rb.DIGEST_TEST).read_text(encoding="utf-8") == src


def test_preflight_blocks_only_changed_artifacts(tmp_path):
    ok = FakeRunner({"status --porcelain": (0, " M agents/1-generic/git.md\n M tests/fixtures/slimming-golden/git.md\n")})
    ctx = _ctx(tmp_path, ok)
    assert "agents/1-generic/git.md" in rb.preflight(ctx)
    bad = FakeRunner({"status --porcelain": (0, " M .meta-config/generated-file-hashes.json\n")})
    with pytest.raises(rb.RebaselineError) as exc:
        rb.preflight(_ctx(tmp_path / "x", bad))
    assert exc.value.exit_code == rb.EXIT_USAGE


def test_preflight_digest_test_is_checked_line_wise(tmp_path):
    status = " M tests/test_opencode_v2_surface.py\n"
    good = '-    "ac01-baseline": "%s",\n+    "ac01-baseline": "%s",\n' % ("a" * 64, "b" * 64)
    r = FakeRunner({"status --porcelain": (0, status), "diff -U0": (0, good)})
    rb.preflight(_ctx(tmp_path / "g", r))
    r = FakeRunner({"status --porcelain": (0, status), "diff -U0": (0, good + "+def other():\n")})
    with pytest.raises(rb.RebaselineError):
        rb.preflight(_ctx(tmp_path / "b", r))


def test_resolve_base_falls_back_to_local_main_with_warning(tmp_path):
    r = FakeRunner({"rev-parse --verify --quiet origin/main": (1, "")})
    ctx = _ctx(tmp_path, r)
    assert rb.resolve_base(ctx, "origin/main") == "main"
    assert ctx.warnings and "origin/main" in ctx.warnings[0]
    assert rb.resolve_base(_ctx(tmp_path / "y", FakeRunner()), "origin/main") == "origin/main"


# --- Task 6: ceiling report, log, result json -------------------------------

_IST = {"Claude": {"orchestrator": 1000, "rules": 500}}


def _stat(n):
    return {"bytes": n}


def test_ceiling_block_names_provider_artifact_old_new():
    ceil = lambda ist: ist + 256  # noqa: E731
    report = {"full": {"Claude": {"orchestrator": _stat(2000), "rules": _stat(500)}}, "compact": {}}
    block = rb.ceiling_repin_block(report, _IST, {}, ceiling=ceil)
    assert "Claude/orchestrator" in block and "1000" in block and "2000" in block
    assert "rules" not in block and "_IST_FULL" in block


def test_ceiling_block_empty_within_tolerance():
    ceil = lambda ist: ist + 256  # noqa: E731
    report = {"full": {"Claude": {"orchestrator": _stat(1100)}}, "compact": {}}
    assert rb.ceiling_repin_block(report, _IST, {}, ceiling=ceil) == ""


def test_step_ceilings_never_touches_the_budget_test(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path)
    f = ctx.root / "tests" / "test_context_budgets.py"
    f.parent.mkdir(parents=True)
    f.write_text("TOLERANCE_MAX_BYTES = 4096\n", encoding="utf-8")
    before = hashlib.sha256(f.read_bytes()).hexdigest()
    fake = SimpleNamespace(_IST_FULL=_IST, _IST_COMPACT={}, _ceiling=lambda ist: ist + 1)
    monkeypatch.setattr(rb, "load_test_module", lambda root, name: fake)
    monkeypatch.setattr(rb, "measure_full", lambda c, m: {"Claude": {"orchestrator": _stat(5000)}})
    monkeypatch.setattr(rb, "measure_compact", lambda c, m: {})
    res = rb.step_ceilings(ctx)
    assert res.wrote == 0 and "Claude/orchestrator" in res.detail
    assert hashlib.sha256(f.read_bytes()).hexdigest() == before


def test_append_log_only_with_changes_and_valid_json(tmp_path):
    root = _fake_root(tmp_path)
    entry = {"ts": "t", "reason": "r" * 12, "base": "main", "head": "h", "steps": ["ac01"],
             "changed_files": [], "changed_keys": {}, "gate": "ok", "verify": "ok", "idempotency": "ok"}
    assert rb.append_log(root, entry) is False
    assert not (root / rb.LOG_REL).exists()
    entry["changed_files"] = ["standalone/a.md"]
    assert rb.append_log(root, entry) is True
    assert rb.append_log(root, entry) is True
    lines = (root / rb.LOG_REL).read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and json.loads(lines[0])["reason"] == "r" * 12


def test_result_json_has_required_fields():
    res = rb.PipelineResult(exit_code=0, mode="write", base="main")
    doc = json.loads(rb.result_to_json(res))
    assert {"pre", "steps", "post", "result"} <= set(doc)
    assert doc["result"]["exit_code"] == 0


# --- Task 7: pipeline, verify, idempotency run ------------------------------

from lib import rebaseline_pipeline as rpl  # noqa: E402

_ALL_KINDS = ("ac01", "fixture_digest", "pytest", "sync_check", "standalone_check")


class Pipe:
    """Mocked pipeline harness: fake steps, fake detectors, dynamic porcelain output."""

    def __init__(self, tmp_path, monkeypatch, touch=None, fail_step=None, bad=(), residual_kinds=(),
                 pytest_rc=0):
        self.root = _full_root(tmp_path / "root")
        self.events, self.touched = [], []
        self.tracked = self.root / "standalone" / "a.md"
        self.tracked.parent.mkdir(parents=True, exist_ok=True)
        self.tracked.write_text("orig", encoding="utf-8")
        self.bad, self.residual_kinds = set(bad), set(residual_kinds)
        self.phase = "pre"

        for name in rb.STEP_ORDER:
            monkeypatch.setitem(rb.STEP_FUNCS, name, self._step(name, (touch or {}).get(name), fail_step))
        self.runner = FakeRunner({
            "status --porcelain": (0, lambda: "".join(("?? " if p.startswith("docs/") else " M ") + p + "\n" for p in sorted(self.touched))),
            "rev-parse HEAD": (0, "abc123\n"),
            "pytest": (0 if not pytest_rc else pytest_rc, ""),
        })
        self.handlers = {k: self._detector(k) for k in _ALL_KINDS}
        self.scratch = tmp_path / "scratch"
        self.scratch.mkdir()

    def _step(self, name, touch, fail):
        def run(ctx):
            self.events.append("step:" + name)
            if fail == name:
                self.tracked.write_text("half-written", encoding="utf-8")
                raise rb.RebaselineError("boom", rb.EXIT_STEP)
            if touch:
                rel = touch if isinstance(touch, str) else "standalone/a.md"
                (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
                (self.root / rel).write_text("new " + name, encoding="utf-8")
                self.touched.append(rel)
            return rb.StepResult(name, 1 if touch else 0, "d")
        return run

    def _detector(self, kind):
        def det(root, args, runner, ctx, basetemp):
            self.events.append("detect:" + kind)
            if kind == "pytest":
                res = rb.run_step(["pytest"], root, runner)
                return (1, "red") if res.returncode else (0, "")
            return (1, "x") if kind in self.bad or (self.phase == "post" and kind in self.residual_kinds) else (0, "")
        return det

    def run(self, **kw):
        opts = rpl.Options(reason=kw.pop("reason", "a valid reason text"), **kw)
        return rpl.run_pipeline(self.root, opts, self.runner, scratch=self.scratch,
                                handlers=self.handlers, basetemp=None)


def test_pipeline_order_preflight_steps_post_verify_log(tmp_path, monkeypatch):
    p = Pipe(tmp_path, monkeypatch, touch={"standalone": "standalone/a.md"})
    res = p.run()
    steps = [e for e in p.events if e.startswith("step:")]
    assert steps == ["step:" + n for n in rb.STEP_ORDER]
    assert res.exit_code == rb.EXIT_OK and res.verify == "ok" and res.idempotent == "ok"
    log = (p.root / rb.LOG_REL).read_text(encoding="utf-8").splitlines()
    assert len(log) == 1 and json.loads(log[0])["changed_files"] == ["standalone/a.md"]
    assert p.events.index("step:ceilings") < max(i for i, e in enumerate(p.events) if e.startswith("detect:"))


def test_pipeline_no_changes_no_log(tmp_path, monkeypatch):
    p = Pipe(tmp_path, monkeypatch)
    res = p.run()
    assert res.exit_code == 0 and not (p.root / rb.LOG_REL).exists()


def test_pipeline_gate_violation_exit_3_and_rollback(tmp_path, monkeypatch):
    p = Pipe(tmp_path, monkeypatch, touch={"ac01": "docs/stray.md"})
    res = p.run()
    assert res.exit_code == rb.EXIT_GATE and res.gate == "violated"
    assert "docs/stray.md" in " ".join(res.violations)
    assert not (p.root / "docs" / "stray.md").exists()
    assert not (p.root / rb.LOG_REL).exists()


def test_pipeline_step_failure_exit_4_and_rollback(tmp_path, monkeypatch):
    p = Pipe(tmp_path, monkeypatch, fail_step="sync")
    res = p.run()
    assert res.exit_code == rb.EXIT_STEP
    assert p.tracked.read_text(encoding="utf-8") == "orig"
    assert "step:digests" not in p.events


def test_pipeline_residual_drift_exit_6_keeps_changes_and_still_verifies(tmp_path, monkeypatch):
    p = Pipe(tmp_path, monkeypatch, touch={"standalone": "standalone/a.md"}, residual_kinds={"sync_check"})
    orig = p._step

    def phase_switch(name, touch, fail):
        inner = orig(name, touch, fail)

        def run(ctx):
            out = inner(ctx)
            p.phase = "post" if name == "ceilings" else p.phase
            return out
        return run
    for n in rb.STEP_ORDER:
        monkeypatch.setitem(rb.STEP_FUNCS, n, phase_switch(n, {"standalone": "standalone/a.md"}.get(n), None))
    res = p.run()
    assert res.exit_code == rb.EXIT_RESIDUAL and res.idempotent == "drift"
    assert res.residual and res.verify == "ok"
    assert p.tracked.read_text(encoding="utf-8") == "new standalone"
    entry = json.loads((p.root / rb.LOG_REL).read_text(encoding="utf-8").splitlines()[0])
    assert entry["idempotency"] == "failed"


def test_pipeline_verify_red_is_exit_5_and_wins_over_6(tmp_path, monkeypatch):
    p = Pipe(tmp_path, monkeypatch, touch={"standalone": "standalone/a.md"}, pytest_rc=1)
    res = p.run()
    assert res.exit_code == rb.EXIT_VERIFY and res.verify == "failed"
    entry = json.loads((p.root / rb.LOG_REL).read_text(encoding="utf-8").splitlines()[0])
    assert entry["verify"] == "failed"


def test_pipeline_skip_verify_runs_no_pytest(tmp_path, monkeypatch):
    p = Pipe(tmp_path, monkeypatch, pytest_rc=1)
    res = p.run(skip_verify=True)
    assert res.verify == "skipped" and res.exit_code == 0


def test_pipeline_check_only_writes_nothing(tmp_path, monkeypatch):
    p = Pipe(tmp_path, monkeypatch, touch={"standalone": "standalone/a.md"}, bad={"sync_check"})
    res = p.run(check_only=True, reason="")
    assert res.exit_code == rb.EXIT_DRIFT and res.mode == "check-only"
    assert not any(e.startswith("step:") for e in p.events)
    clean = Pipe(tmp_path / "c", monkeypatch)
    assert clean.run(check_only=True, reason="").exit_code == rb.EXIT_OK


def test_pipeline_usage_errors(tmp_path, monkeypatch):
    p = Pipe(tmp_path, monkeypatch)
    for kw in ({"reason": ""}, {"reason": "short"}, {"steps": ("nope",)}):
        with pytest.raises(rb.RebaselineError) as exc:
            p.run(**kw)
        assert exc.value.exit_code == rb.EXIT_USAGE


def test_pipeline_dirty_artifact_blocks(tmp_path, monkeypatch):
    p = Pipe(tmp_path, monkeypatch)
    p.touched.append(".meta-config/generated-file-hashes.json")
    with pytest.raises(rb.RebaselineError) as exc:
        p.run()
    assert exc.value.exit_code == rb.EXIT_USAGE


# --- Task 8: entrypoint -----------------------------------------------------

import importlib.util as _ilu  # noqa: E402

_ENTRY = REPO_ROOT / "scripts" / "rebaseline.py"


def _entry_module():
    spec = _ilu.spec_from_file_location("_rb_entry", str(_ENTRY))
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _cli(*args, cwd=None):
    return subprocess.run([sys.executable, str(_ENTRY), *args], capture_output=True, text=True,
                          cwd=str(cwd or REPO_ROOT), timeout=60)


def test_cli_help_lists_flags():
    out = _cli("--help")
    assert out.returncode == 0
    for flag in ("--reason", "--expect-key", "--check-only", "--skip-verify", "--json", "--steps"):
        assert flag in out.stdout


def test_cli_without_reason_exits_2_and_changes_nothing(tmp_path):
    root = _fake_root(tmp_path)
    out = _cli("--root", str(root))
    assert out.returncode == 2 and "reason" in out.stderr
    assert sorted(p.name for p in root.iterdir()) == [".meta-config"]


def test_cli_unknown_step_exits_2(tmp_path):
    out = _cli("--root", str(_fake_root(tmp_path)), "--reason", "some valid reason", "--steps", "nope")
    assert out.returncode == 2 and "unknown step" in out.stderr


def test_cli_missing_config_exits_2(tmp_path):
    assert _cli("--root", str(tmp_path), "--check-only").returncode == 2


def test_main_check_only_maps_exit_codes_and_json(tmp_path, monkeypatch, capsys):
    mod = _entry_module()
    for code in (0, 1):
        monkeypatch.setattr(mod.rpl, "run_pipeline",
                            lambda root, opts, runner, _c=code: rb.PipelineResult(exit_code=_c, mode="check-only", base="main"))
        assert mod.main(["--root", str(tmp_path), "--check-only", "--json"]) == code
    out = capsys.readouterr().out
    assert "REBASELINE" in out and '"result"' in out


# --- Task 9: structure checks (size, print, providers, stdlib) --------------

import ast  # noqa: E402
import re  # noqa: E402

import yaml  # noqa: E402

_MODULES = sorted((REPO_ROOT / "scripts" / "lib").glob("rebaseline*.py"))
_ALL_SOURCES = _MODULES + [_ENTRY]
_STDLIB = {"__future__", "argparse", "dataclasses", "datetime", "fnmatch", "hashlib", "importlib",
           "json", "pathlib", "re", "subprocess", "sys", "tempfile", "typing"}  # lib.* = project


def test_helper_modules_exist_and_stay_below_600_lines():
    assert {m.name for m in _MODULES} >= {"rebaseline.py", "rebaseline_pins.py", "rebaseline_pipeline.py"}
    for m in _MODULES:
        assert len(m.read_text(encoding="utf-8").splitlines()) <= 600, m.name


def test_no_print_in_lib_modules():
    for m in _MODULES:
        calls = [n for n in ast.walk(ast.parse(m.read_text(encoding="utf-8")))
                 if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "print"]
        assert not calls, m.name


def test_no_provider_literals_in_helper_sources():
    providers = yaml.safe_load((REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))["providers"]
    for src in _ALL_SOURCES:
        # context-file names (data, e.g. the sync side-effect allowlist) are not provider dispatch
        text = src.read_text(encoding="utf-8").replace("CLAUDE.md", "").replace("AGENTS.md", "")
        for name in providers:
            assert not re.search(r"\b%s\b" % re.escape(name), text), (src.name, name)
        assert "provider ==" not in text


def test_helper_sources_import_only_stdlib_and_project_lib():
    for src in _ALL_SOURCES:
        for node in ast.walk(ast.parse(src.read_text(encoding="utf-8"))):
            mods = ([a.name for a in node.names] if isinstance(node, ast.Import)
                    else [node.module or ""] if isinstance(node, ast.ImportFrom) and node.level == 0 else [])
            for mod in mods:
                assert mod.split(".")[0] in _STDLIB | {"lib"}, (src.name, mod)


def test_helper_sources_are_py39_syntax():
    for src in _ALL_SOURCES:
        ast.parse(src.read_text(encoding="utf-8"), feature_version=(3, 9))
