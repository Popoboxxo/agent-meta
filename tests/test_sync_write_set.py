"""#1474: ``--fail-on-p0`` is a *writing* run, and its write set is pinned here.

The flag is a modifier on a plain sync: it changes nothing about what is
written and only decides the exit code. Documenting it as a measuring
pre-step was wrong, so this module pins two contract properties:

1. Every path a ``sync.py --fail-on-p0`` run may write is inside a declared
   set: the provider output roots plus an exhaustive, literal allowlist of the
   ``.meta-config`` sidecars, ``sync.log`` and the ``.tmp`` sink.
2. The plain sync writes exactly the same set — the flag never adds a write.

A new sidecar/sink/log writer therefore fails this test instead of silently
joining the write set. Provider-scoped outputs (``agents/``, ``rules/``, …)
are deliberately matched by the root prefix ``_PROVIDER_ROOTS`` — i.e. every
path under ``.claude/`` — rather than enumerated: their contents follow the
framework's own rules/commands/hooks sources, so an exhaustive per-file list
would turn every template addition into a false failure. That prefix exclusion
is the only exclusion, and it is one-directional: a write landing *outside*
both the provider roots and the literal allowlist still fails.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_SYNC = _ROOT / "scripts" / "sync.py"
_FIX = Path(__file__).resolve().parent / "fixtures" / "active-set" / "p10"

#: The single provider of the fixture project below. Provider output stays
#: derived data (see the module docstring), so only the roots are pinned.
_PROVIDER_ROOTS = (".claude/",)

#: Exhaustive allowlist of every non-provider path a plain sync (and therefore
#: a ``--fail-on-p0`` sync) may create or modify in this fixture project.
#: Ordered:.meta-config sidecars first, then the sink/log artefacts.
_EXPECTED_NON_PROVIDER_WRITES = frozenset({
    ".meta-config/project.yaml",              # version bookkeeping (stage 15)
    ".meta-config/auto-commit-allowlist.json",  # stage 14
    ".meta-config/context-hashes.json",       # stage 13 (context reader hashes)
    ".meta-config/generated-file-hashes.json",  # stage 13 (drift baseline)
    ".meta-config/platform-defaults.resolved.yaml",  # stage 5c (gitignored)
    ".meta-config/artifact-locations.resolved.json",  # stage 14c (gitignored)
    ".meta-config/generated/model-library-base.json",  # stage 2c (one-time library seed)
    ".meta-config/generated/model-registry.json",
    ".meta-config/model-curation.yaml",
    ".meta-config/pricing-overlay.yaml",
    ".meta-config/env.sh",                    # common tail (gitignored)
    ".meta-config/env.ps1",
    ".meta-config/env.unset.sh",
    ".meta-config/env.unset.ps1",
    ".tmp/.gitignore",                        # repo-containment sink guard
    ".gitignore",                             # managed block (gitignore stage 11)
    "sync.log",                               # run log (gitignored)
    "CLAUDE.md",                              # entry file
    "CLAUDE.local.md",                        # gitignored local reader file
    "docs/issue-labels.md",                   # stage 12a generated issue taxonomy doc
    # artifact-scaffold markers for the resolved artifact classes (one
    # ``.gitkeep`` per enabled directory, see lib/artifact_scaffold.py:96)
    "docs/adr/.gitkeep",
    "docs/analysis/.gitkeep",
    "docs/audits/.gitkeep",
    "docs/concepts/.gitkeep",
    "docs/conclusions/.gitkeep",
    "docs/reports/.gitkeep",
    "docs/reviews/.gitkeep",
    "docs/runbooks/.gitkeep",
    "docs/traceability/.gitkeep",
})


def _init_project(tmp_path: Path) -> Path:
    project = tmp_path / "p10"
    (project / ".meta-config").mkdir(parents=True)
    shutil.copy(_FIX / ".meta-config" / "project.yaml",
                project / ".meta-config" / "project.yaml")
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    return project


def _sync(project: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_SYNC), "--config",
         str(project / ".meta-config" / "project.yaml"), *extra],
        cwd=project, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=600,
    )


def _written_paths(project: Path) -> set[str]:
    """Every created/modified path (tracked, untracked and gitignored)."""
    listed = subprocess.run(
        ["git", "status", "--porcelain", "-uall", "--ignored=matching"],
        cwd=project, capture_output=True, text=True, encoding="utf-8",
        errors="replace", check=True,
    )
    paths: set[str] = set()
    for line in listed.stdout.splitlines():
        if len(line) < 4:
            continue
        raw = line[3:]
        if " -> " in raw:  # rename: the destination is the written path
            raw = raw.split(" -> ", 1)[1]
        paths.add(raw.strip().strip('"'))
    # ``git status`` collapses a fully-ignored directory to ``dir/``; the sink
    # contents are asserted separately below, so drop the collapsed entry.
    for path in list(paths):
        if path.endswith("/"):
            paths.discard(path)
            root = project / path
            if root.is_dir():
                paths.update(
                    item.relative_to(project).as_posix()
                    for item in root.rglob("*") if item.is_file()
                )
    return paths


def _is_declared(path: str) -> bool:
    return path in _EXPECTED_NON_PROVIDER_WRITES or path.startswith(_PROVIDER_ROOTS)


@pytest.fixture
def fail_on_p0_run(tmp_path):
    project = _init_project(tmp_path)
    result = _sync(project, "--init", "--fail-on-p0")
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    return project, _written_paths(project)


def test_fail_on_p0_writes_only_declared_paths(fail_on_p0_run):
    _project, written = fail_on_p0_run

    unexpected = sorted(path for path in written if not _is_declared(path))
    assert unexpected == [], (
        "a --fail-on-p0 run wrote path(s) outside the declared write set; "
        "if the writer is intended, add it to _EXPECTED_NON_PROVIDER_WRITES:\n"
        + "\n".join(unexpected)
    )
    # The declared sidecars must actually appear — an allowlist that nothing
    # exercises would silently rot.
    missing = sorted(_EXPECTED_NON_PROVIDER_WRITES - written)
    assert missing == [], f"declared write set not produced: {missing}"
    assert any(path.startswith(_PROVIDER_ROOTS) for path in written)


def test_fail_on_p0_writes_the_same_set_as_a_plain_sync(tmp_path):
    """The flag is a modifier: it must never add a write to the plain sync."""
    with_flag = _init_project(tmp_path / "flag")
    plain = _init_project(tmp_path / "plain")

    assert _sync(with_flag, "--init", "--fail-on-p0").returncode == 0
    assert _sync(plain, "--init").returncode == 0

    assert _written_paths(with_flag) == _written_paths(plain)


def test_sink_gitignore_is_the_only_tmp_write(fail_on_p0_run):
    project, _written = fail_on_p0_run

    files = sorted(
        item.relative_to(project).as_posix()
        for item in (project / ".tmp").rglob("*") if item.is_file()
    )
    assert files == [".tmp/.gitignore"]
