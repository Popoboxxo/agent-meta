"""Rebaseline helper core (#1237, #1115): root, runner, snapshot, gate, steps, pipeline.

Pure library: no print(), no git writes. Subprocess calls go through an
injectable ``runner`` so everything is testable without a real sync.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from fnmatch import fnmatchcase
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, NamedTuple

EXIT_OK = 0
EXIT_DRIFT = 1
EXIT_USAGE = 2
EXIT_GATE = 3
EXIT_STEP = 4
EXIT_VERIFY = 5
EXIT_RESIDUAL = 6

CONFIG_REL = Path(".meta-config") / "project.yaml"


class RebaselineError(Exception):
    """Aborts the run with a defined exit code."""

    def __init__(self, message: str, exit_code: int = EXIT_USAGE) -> None:
        super().__init__(message)
        self.exit_code = exit_code


def resolve_root(script_file, override=None) -> Path:
    """Repo root from the entrypoint location (``scripts/<x>.py``), never from cwd."""
    if override:
        return Path(override).resolve()
    return Path(script_file).resolve().parents[1]


def config_path(root: Path) -> Path:
    cfg = Path(root) / CONFIG_REL
    if not cfg.is_file():
        raise RebaselineError("config not found: {} (no wizard start)".format(cfg), EXIT_USAGE)
    return cfg


def build_sync_cmd(root: Path, *extra: str) -> List[str]:
    """``sync.py`` command that always carries an explicit ``--config``."""
    return [sys.executable, str(Path(root) / "scripts" / "sync.py"),
            "--config", str(config_path(root)), *extra]


def run_step(cmd: List[str], root: Path, runner: Callable = subprocess.run):
    """Run one subprocess with ``cwd=root`` (never the caller's cwd)."""
    return runner(cmd, cwd=str(root), capture_output=True, text=True)


class Snapshot:
    """Byte-exact copy of files/dirs for rollback (no git involved)."""

    def __init__(self, root: Path, store: Path, files: dict, dirs: List[str]) -> None:
        self.root, self.store, self.files, self.dirs = root, store, files, dirs

    @staticmethod
    def take(root, paths, store) -> "Snapshot":
        root, store = Path(root), Path(store)
        files: dict = {}  # rel -> copy path in store, or None when absent
        dirs: List[str] = []
        for rel in paths:
            src = root / rel
            if src.is_dir():
                dirs.append(rel)
                members = [p for p in sorted(src.rglob("*")) if p.is_file()]
            else:
                members = [src] if src.is_file() else []
                if not members:
                    files[rel] = None
            for member in members:
                key = member.relative_to(root).as_posix()
                copy = store / key
                copy.parent.mkdir(parents=True, exist_ok=True)
                copy.write_bytes(member.read_bytes())
                files[key] = copy
        return Snapshot(root, store, files, dirs)

    def restore(self) -> None:
        for rel in self.dirs:  # files created inside a snapshotted dir
            for member in sorted((self.root / rel).rglob("*")):
                key = member.relative_to(self.root).as_posix()
                if member.is_file() and key not in self.files:
                    member.unlink()
        for rel, copy in self.files.items():
            target = self.root / rel
            if copy is None:
                if target.is_file():
                    target.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(copy.read_bytes())


# --- diff gate (convention boundary against accidental writes) --------------

HASHES_AC01 = "tests/fixtures/ac01-baseline/hashes.json"
HASHES_GENERATED = ".meta-config/generated-file-hashes.json"
HASHES_CONTEXT = ".meta-config/context-hashes.json"
DIGEST_TEST = "tests/test_opencode_v2_surface.py"
LOG_REL = ".meta-config/rebaseline-log.jsonl"
KEY_FILES = (HASHES_AC01, HASHES_GENERATED, HASHES_CONTEXT)

# = the "rebaseline artifacts" (spec: Diff-Gate 1.); DIGEST_TEST is checked line-wise elsewhere.
CLASS_ALLOWLIST = (
    HASHES_AC01, HASHES_GENERATED, HASHES_CONTEXT, "standalone/**", DIGEST_TEST,
    "tests/fixtures/topology-golden/a2a-delegation-gates.role-*.md", LOG_REL,
)
# Side effects of `sync.py --config`; completeness unverified (spec OF-9).
SYNC_SIDE_EFFECTS = ("CLAUDE.md", "AGENTS.md", "schemas/**")
_STEM_SOURCES = ("agents/", "rules/", "hooks/", "templates/")


def _match(path: str, patterns) -> bool:
    return any(fnmatchcase(path, p) for p in patterns)


def derive_expected_stems(changed_sources) -> set:
    """Role/rule/hook stems of changed sources; config/lib sources map to nothing."""
    stems = set()
    for src in changed_sources:
        if not src.startswith(_STEM_SOURCES):
            continue
        p = Path(src)
        stems.add(p.parent.name if p.name == "SKILL.md" else p.stem)
    return stems


def check_gate(changed_files, changed_keys, expect, expect_key, stems, sync_step=False) -> List[str]:
    """Return violations (empty = ok): files outside the allowlist, keys outside the expectation."""
    allowed = CLASS_ALLOWLIST + tuple(expect) + (SYNC_SIDE_EFFECTS if sync_step else ())
    out = ["unexpected file: " + f for f in sorted(changed_files) if not _match(f, allowed)]
    key_globs = tuple(expect_key) + tuple(g for s in stems for g in ("*/{}*".format(s), "{}*".format(s)))
    for fname, keys in sorted(changed_keys.items()):
        out += ["unexpected key in {}: {}".format(fname, k) for k in sorted(keys) if not _match(k, key_globs)]
    return out


# --- run context, git reads, preflight --------------------------------------

STEP_ORDER = ("ac01", "standalone", "sync", "topology", "digests", "ceilings")
TOPOLOGY_DIR = "tests/fixtures/topology-golden/"
_TOPOLOGY = {False: "a2a-delegation-gates.role-inactive.md", True: "a2a-delegation-gates.role-active.md"}
_DIGEST_LINE_RE = re.compile(r'^[+-]\s*"[A-Za-z0-9_-]+":\s*"[0-9a-f]{64}",?\s*$')
_TREES_REL = "tests/fixtures/"


class StepResult(NamedTuple):
    name: str
    wrote: int
    detail: str = ""
    violations: tuple = ()


class RunCtx:
    """Per-run state: root, injectable runner, scratch dir (tmp sink), render cache."""

    def __init__(self, root, runner, scratch, base="origin/main") -> None:
        self.root, self.runner, self.scratch, self.base = Path(root), runner, Path(scratch), base
        self.cache: dict = {}
        self.warnings: List[str] = []


def make_scratch(root: Path) -> Path:
    """Scratch dir inside the tmp sink (never system temp); disabled sink -> exit 2."""
    from lib.config import load_config
    from lib.tmp_paths import resolve_tmp_paths
    paths = resolve_tmp_paths(Path(root), load_config(config_path(root)))
    if not paths.enabled or paths.absolute is None:
        raise RebaselineError("tmp-sink is disabled: rebaseline needs it for scratch/rollback", EXIT_USAGE)
    base = Path(paths.absolute) / "rebaseline"
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(dir=str(base)))


def load_test_module(root: Path, name: str):
    """Import ``tests/<name>.py`` by path instead of copying its logic (spec OF-3)."""
    key = "_rb_" + name
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, str(Path(root) / "tests" / (name + ".py")))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def vcs_read(ctx: RunCtx, *args: str):
    """Read-only version-control call (status/diff/rev-parse only)."""
    return run_step(["git", *args], ctx.root, ctx.runner)


def resolve_base(ctx: RunCtx, base: str) -> str:
    if vcs_read(ctx, "rev-parse", "--verify", "--quiet", base).returncode == 0:
        return base
    if base == "origin/main" and vcs_read(ctx, "rev-parse", "--verify", "--quiet", "main").returncode == 0:
        ctx.warnings.append("base origin/main not reachable, falling back to local main")
        return "main"
    raise RebaselineError("base ref not found: " + base, EXIT_USAGE)


def _porcelain_paths(text: str) -> List[str]:
    paths = []
    for line in (text or "").splitlines():
        if len(line) > 3:
            paths.append(line[3:].split(" -> ")[-1].strip().strip('"'))
    return paths


def untracked_new(ctx: RunCtx, baseline: Dict[str, str]) -> List[str]:
    """Untracked paths that were not there at preflight (safe to remove on rollback)."""
    out = vcs_read(ctx, "status", "--porcelain", "-uall").stdout
    return [line[3:].strip() for line in out.splitlines()
            if line.startswith("?? ") and line[3:].strip() not in baseline]


def dirty_state(ctx: RunCtx) -> Dict[str, str]:
    """``{path: content sha}`` of every changed/untracked path (the gate works on differences)."""
    out = {}
    for rel in _porcelain_paths(vcs_read(ctx, "status", "--porcelain", "-uall").stdout):
        f = ctx.root / rel
        out[rel] = hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else "absent"
    return out


def preflight(ctx: RunCtx) -> Dict[str, str]:
    """Abort (exit 2) when rebaseline artifacts are already modified; return the dirty baseline."""
    state = dirty_state(ctx)
    bad = [p for p in state if p not in (DIGEST_TEST, LOG_REL) and _match(p, CLASS_ALLOWLIST)]
    if DIGEST_TEST in state:
        diff = vcs_read(ctx, "diff", "-U0", "--", DIGEST_TEST).stdout
        for line in diff.splitlines():
            if line[:1] in "+-" and line[:3] not in ("+++", "---") and not _DIGEST_LINE_RE.match(line):
                bad.append(DIGEST_TEST + " (outside _FIXTURE_TREES)")
                break
    if bad:
        raise RebaselineError("rebaseline artifacts already modified: " + ", ".join(sorted(bad)), EXIT_USAGE)
    return state


def read_keys(root: Path) -> Dict[str, dict]:
    out = {}
    for rel in KEY_FILES:
        f = Path(root) / rel
        doc = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
        out[rel] = doc.get("hashes", doc) if isinstance(doc, dict) else {}
    return out


def changed_keys(before: Dict[str, dict], after: Dict[str, dict]) -> Dict[str, List[str]]:
    out = {}
    for rel in after:
        old, new = before.get(rel, {}), after[rel]
        keys = [k for k in set(old) | set(new) if old.get(k) != new.get(k)]
        if keys:
            out[rel] = sorted(keys)
    return out


# --- write steps ---------------------------------------------------------------


def _checked(ctx: RunCtx, cmd: List[str], what: str):
    res = run_step(cmd, ctx.root, ctx.runner)
    if res.returncode != 0:
        raise RebaselineError("{} failed (exit {})".format(what, res.returncode), EXIT_STEP)
    return res


def render_matrix(ctx: RunCtx):
    """Matrix render in a fresh scratch dir, cached for ac01 and the full-profile ceilings."""
    if "matrix" not in ctx.cache:
        mod = load_test_module(ctx.root, "test_ac01_render_identity")
        scratch = Path(tempfile.mkdtemp(dir=str(ctx.scratch), prefix="ac01-"))
        ctx.cache["matrix"] = (mod.render_matrix_hashes(scratch), scratch)
    return ctx.cache["matrix"]


def render_drift(root: Path, ctx) -> List[str]:
    """AC-01 drift entries; ``ctx`` is a RunCtx or the detector dict (holds ``scratch``)."""
    if not isinstance(ctx, RunCtx):
        ctx = ctx.setdefault("_runctx", RunCtx(root, subprocess.run, ctx["scratch"]))
    mod = load_test_module(ctx.root, "test_ac01_render_identity")
    baseline = json.loads((Path(ctx.root) / HASHES_AC01).read_text(encoding="utf-8"))
    return mod.diff_against_manifest(render_matrix(ctx)[0], baseline)


def step_ac01(ctx: RunCtx) -> StepResult:
    """Write only the drifting keys of ``hashes.json`` (same format as the test's --write)."""
    mf = ctx.root / HASHES_AC01
    manifest = json.loads(mf.read_text(encoding="utf-8"))
    current = render_matrix(ctx)[0]
    drift = render_drift(ctx.root, ctx)
    for entry in drift:
        kind, path = entry.split(": ", 1)
        if kind == "removed":
            manifest.pop(path, None)
        else:
            manifest[path] = current[path]
    if drift:
        mf.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return StepResult("ac01", len(drift), "wrote {} of {} hashes".format(len(drift), len(manifest)))


def step_standalone(ctx: RunCtx) -> StepResult:
    _checked(ctx, build_sync_cmd(ctx.root, "--render-standalone"), "render-standalone")
    return StepResult("standalone", 0, "sync.py --render-standalone")


def step_sync(ctx: RunCtx) -> StepResult:
    _checked(ctx, build_sync_cmd(ctx.root), "sync")
    return StepResult("sync", 0, "sync.py")


def step_topology(ctx: RunCtx) -> StepResult:
    """Update the a2a golden fixtures per render (the schema-paths fixture stays report-only)."""
    mod = load_test_module(ctx.root, "test_ac01_render_identity")
    wrote = 0
    for active, name in _TOPOLOGY.items():
        scratch = Path(tempfile.mkdtemp(dir=str(ctx.scratch), prefix="topo-"))
        data = mod.render_topology_rule(active, scratch).encode("utf-8")
        target = ctx.root / TOPOLOGY_DIR / name
        if not target.is_file() or target.read_bytes() != data:
            target.write_bytes(data)
            wrote += 1
    return StepResult("topology", wrote, "wrote {} a2a fixtures".format(wrote))


def step_digests(ctx: RunCtx) -> StepResult:
    """Patch only the digest literal of a drifting ``_FIXTURE_TREES`` entry (line-exact)."""
    mod = load_test_module(ctx.root, "test_opencode_v2_surface")
    path = ctx.root / DIGEST_TEST
    text = path.read_bytes().decode("utf-8")
    wrote, violations, notes = 0, [], []
    for name, old in mod._FIXTURE_TREES.items():
        new = mod._fixture_tree_sha256(ctx.root / "tests" / "fixtures" / name)
        if new == old:
            continue
        changed = vcs_read(ctx, "diff", "--name-only", ctx.base, "--", _TREES_REL + name).stdout.strip()
        if not changed:
            violations.append("digest of {} differs but the tree is unchanged vs {}".format(name, ctx.base))
            continue
        text = text.replace('"{}": "{}"'.format(name, old), '"{}": "{}"'.format(name, new), 1)
        notes.append("{} {}->{}".format(name, old[:8], new[:8]))
        wrote += 1
    if wrote:
        path.write_bytes(text.encode("utf-8"))
    return StepResult("digests", wrote, "; ".join(notes) or "unchanged", tuple(violations))


# --- ceilings (report only), log, result ------------------------------------


def measure_full(ctx: RunCtx, mod) -> dict:
    """Full-profile sizes at the matrix render shared with the ac01 step."""
    from lib import context_report as cr
    from lib.providers import load_provider_capabilities, load_providers_config
    mappings = cr.merge_provider_mappings(
        load_providers_config(ctx.root, {}), load_provider_capabilities(ctx.root))
    scratch = render_matrix(ctx)[1]
    report: dict = {}
    for provider in sorted(p.name for p in scratch.iterdir() if p.is_dir()):
        report.update(cr.measure_artifacts(scratch / provider, [provider], mappings))
    return report


def measure_compact(ctx: RunCtx, mod) -> dict:
    """Compact-profile sizes at an own render (measurement basis of ``_IST_COMPACT``)."""
    from lib import context_report as cr
    from lib.tmp_paths import resolve_tmp_paths
    root = Path(tempfile.mkdtemp(dir=str(ctx.scratch), prefix="compact-"))
    mappings = mod._matrix_mappings()
    report: dict = {}
    for provider in sorted(mod._IST_COMPACT):
        config = mod._matrix_config(root, provider, [provider])
        work = root / (provider + "-work")
        cr.render_into_work_dir(ctx.root, config, work, profile="compact",
                                paths=resolve_tmp_paths(root / provider, {}))
        report.update(cr.measure_artifacts(work, [provider], mappings))
    return report


def ceiling_repin_block(report, ist_full, ist_compact, ceiling=None) -> str:
    """Re-pin text for artifacts above their ceiling; output only, no file is touched."""
    ceiling = ceiling or (lambda ist: ist)
    lines: List[str] = []
    for table, name, ist in (("full", "_IST_FULL", ist_full), ("compact", "_IST_COMPACT", ist_compact)):
        for provider, artifacts in sorted(report.get(table, {}).items()):
            for artifact, stat in sorted(artifacts.items()):
                old = (ist.get(provider) or {}).get(artifact)
                if old is None or stat["bytes"] > ceiling(old):
                    lines.append("{}  {}/{}: {} -> {}".format(name, provider, artifact, old, stat["bytes"]))
    return "\n".join(lines)


def step_ceilings(ctx: RunCtx) -> StepResult:
    mod = load_test_module(ctx.root, "test_context_budgets")
    report = {"full": measure_full(ctx, mod), "compact": measure_compact(ctx, mod)}
    block = ceiling_repin_block(report, mod._IST_FULL, mod._IST_COMPACT, mod._ceiling)
    return StepResult("ceilings", 0, block or "within ceilings")


LOG_FIELDS = ("ts", "reason", "base", "head", "steps", "changed_files", "changed_keys",
              "gate", "verify", "idempotency")


def append_log(root: Path, entry: dict) -> bool:
    """Append one JSON line; only runs that changed files are logged."""
    if not entry.get("changed_files"):
        return False
    path = Path(root) / LOG_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({k: entry.get(k) for k in LOG_FIELDS}, sort_keys=True) + "\n")
    return True


@dataclass
class PipelineResult:
    exit_code: int = EXIT_OK
    mode: str = "write"
    base: str = ""
    pre: list = field(default_factory=list)
    steps: list = field(default_factory=list)
    post: list = field(default_factory=list)
    changed_files: list = field(default_factory=list)
    changed_keys: dict = field(default_factory=dict)
    gate: str = "ok"
    verify: str = "skipped"
    idempotent: str = "ok"
    residual: list = field(default_factory=list)
    violations: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    log: str = ""


def result_to_json(res: PipelineResult) -> str:
    def conv(items):
        return [i._asdict() if hasattr(i, "_asdict") else i for i in items]
    doc = {"pre": conv(res.pre), "steps": conv(res.steps), "post": conv(res.post),
           "result": {"exit_code": res.exit_code, "mode": res.mode, "base": res.base,
                      "changed": len(res.changed_files), "changed_files": res.changed_files,
                      "gate": res.gate, "verify": res.verify, "idempotent": res.idempotent,
                      "residual": res.residual, "violations": res.violations,
                      "warnings": res.warnings, "log": res.log}}
    return json.dumps(doc, indent=1, sort_keys=True)


STEP_FUNCS: Dict[str, Callable[[RunCtx], StepResult]] = {
    "ac01": step_ac01, "standalone": step_standalone, "sync": step_sync,
    "topology": step_topology, "digests": step_digests, "ceilings": step_ceilings,
}
