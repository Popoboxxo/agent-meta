"""Symmetric removal and collision cleanup (#958, IC-7, D4).

Spec ``docs/specs/2026-12-14-project-roles-958-spec.md``:
- AC-13: after the declaration (file + key) is removed, ``--check`` announces
  the deletion first, the sync deletes the files of every active provider, a
  backup is written, the managed index no longer lists the entry and a second
  sync changes nothing.
- AC-13/D4: no new cleanup mechanism -- the existing
  ``expected_filenames``/``plan_agent_cleanup`` path does the work.
- Collision case: a role dropped by a stem collision is not in
  ``expected_filenames``, so a file generated earlier is cleaned as
  "role removed from config" (no orphan artifact).

Section ownership (plan S3-T1): authored red; S3-T2 turns them green.
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib.providers import load_providers_config  # noqa: E402

_SYNC = _ROOT / "scripts" / "sync.py"

_AUDITOR = {
    "short_desc": "audits one contract",
    "model": "balanced",
    "description": "audits one contract",
}


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _template(name: str) -> str:
    return (
        "---\n"
        f"name: {name}\n"
        "version: 1.0.0\n"
        f"description: project-local {name}\n"
        "tools: [Read]\n"
        "---\n\n"
        f"# {name}\n\nPROJECT-LOCAL-{name.upper()}\n"
    )


def _generated_agent(name: str) -> str:
    """Content of a provider agent file as a sync would have written it.

    Mirrors the shape observed from a real project-role render: merged
    frontmatter, the ``generated-from`` provenance marker and the template
    body (marker included) -- so the seeded file is indistinguishable from an
    earlier sync output for the cleanup path.
    """
    return (
        "---\n"
        f"name: {name}\n"
        "version: 1.0.0\n"
        f"description: project-local {name}\n"
        "tools:\n"
        "- Read\n"
        f"generated-from: agents/{name}.md@1.0.0\n"
        "---\n\n"
        f"# {name}\n\nPROJECT-LOCAL-{name.upper()}\n"
    )


def _roles_block(declared: dict) -> str:
    if not declared:
        return ""
    lines = ["project-roles:"]
    for role, entry in declared.items():
        lines.append(f"  {role}:")
        for key, value in entry.items():
            lines.append(f"    {key}: {value}")
    return "\n".join(lines) + "\n"


def _write_config(
    project: Path,
    *,
    providers: tuple[str, ...],
    platforms: tuple[str, ...] = (),
    declared: dict,
) -> None:
    platforms_line = f"platforms: [{', '.join(platforms)}]\n" if platforms else ""
    _write(
        project / ".meta-config" / "project.yaml",
        "project:\n  name: fixture\n  prefix: fx\n  short: fixture\n"
        f"ai-providers: [{', '.join(providers)}]\n"
        "roles: [orchestrator, developer, git]\n"
        f"{platforms_line}"
        f"{_roles_block(declared)}",
    )


def _project(
    tmp_path: Path,
    *,
    providers: tuple[str, ...],
    platforms: tuple[str, ...] = (),
    declared: dict | None = None,
) -> Path:
    project = tmp_path / "project"
    declared = {"auditor": dict(_AUDITOR)} if declared is None else declared
    for role in declared:
        _write(project / ".meta-config" / "agents" / f"{role}.md", _template(role))
    _write_config(project, providers=providers, platforms=platforms, declared=declared)
    return project


def _run_sync(project: Path, *flags: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_SYNC), *flags],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=300,
    )


def _snapshot(root: Path) -> dict[str, str]:
    snapshot: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if path.name == "sync.log" or ".sync-backup-" in path.name:
            continue
        rel = path.relative_to(root).as_posix()
        snapshot[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return snapshot


def _md_providers() -> list[tuple[str, dict]]:
    entries = load_providers_config(_ROOT)
    return sorted(
        (name, entry)
        for name, entry in entries.items()
        if "agents" in (entry.get("capabilities") or [])
        and entry.get("agent_ext", ".md") == ".md"
    )


def _index(target_dir: Path) -> list[str]:
    return (target_dir / ".agent-meta-managed").read_text(encoding="utf-8").splitlines()


# ---------------------------------------------------------------------------
# AC-13 -- declaration removed: announce, delete everywhere, backup, index
# ---------------------------------------------------------------------------

def test_removed_declaration_is_announced_then_cleaned_for_all_providers(tmp_path: Path):
    providers = _md_providers()[:2]
    assert len(providers) == 2, providers
    names = tuple(name for name, _entry in providers)
    project = _project(tmp_path, providers=names)

    first = _run_sync(project)
    assert first.returncode == 0, first.stderr[-2000:]
    role_files = {
        name: project / entry["agents_dir"] / "auditor.md"
        for name, entry in providers
    }
    assert all(path.is_file() for path in role_files.values()), role_files

    (project / ".meta-config" / "agents" / "auditor.md").unlink()
    _write_config(project, providers=names, declared={})

    # (a) --check announces the deletion before anything is removed.
    check = _run_sync(project, "--check")
    assert check.returncode == 1
    for name, entry in providers:
        assert str(Path(entry["agents_dir"]) / "auditor.md") in check.stdout, name
    assert "role removed from config" in check.stdout
    assert all(path.is_file() for path in role_files.values())

    # (b)-(d) the sync removes every provider file, backup-first, and updates
    # the managed index.
    second = _run_sync(project)
    assert second.returncode == 0, second.stderr[-2000:]
    for name, entry in providers:
        target_dir = project / entry["agents_dir"]
        assert not role_files[name].exists(), name
        backups = list(target_dir.glob("auditor.md.sync-backup-*"))
        assert len(backups) == 1, (name, backups)
        assert "PROJECT-LOCAL-AUDITOR" in backups[0].read_text(encoding="utf-8")
        assert "auditor.md" not in _index(target_dir), name

    # (e) a second sync is a no-op.
    before = _snapshot(project)
    third = _run_sync(project)
    assert third.returncode == 0, third.stderr[-2000:]
    assert _snapshot(project) == before


# ---------------------------------------------------------------------------
# Collision -- a dropped role is not expected, an earlier file is cleaned
# ---------------------------------------------------------------------------

def test_collision_dropped_role_leaves_no_orphan_file(tmp_path: Path):
    # `claude-expert` is a framework stem: `config/role-defaults.yaml` carries
    # the key, so `compute_active_set` lists it in `framework_stems`. A project
    # role with that stem therefore always collides (D3/B2-a; the
    # `project-role.stem-collision` rule covers role-defaults keys too) and
    # `compute_active_set` never activates it -- so it is never rendered.
    #
    # S3-T1 step 5 still has to hold: a role dropped by collision is not in
    # `expected_filenames`, and a file generated earlier is cleaned as
    # "role removed from config" instead of being orphaned. The earlier state
    # is seeded exactly as a prior sync would have left it (provider file +
    # managed index entry), because with the current framework the role can
    # never render.
    provider, entry = _md_providers()[0]
    project = _project(tmp_path, providers=(provider,),
                       declared={"claude-expert": dict(_AUDITOR)})
    target_dir = project / entry["agents_dir"]
    role_file = target_dir / "claude-expert.md"
    _write(role_file, _generated_agent("claude-expert"))
    _write(target_dir / ".agent-meta-managed", "claude-expert.md\n")

    # The collision is announced and the stale file is previewed as removed.
    check = _run_sync(project, "--check")
    assert check.returncode == 1
    assert "claude-expert.md" in check.stdout
    assert "role removed from config" in check.stdout
    assert role_file.is_file()

    # rc is not asserted here: the collision exit contract is S3-T4's task.
    second = _run_sync(project)
    assert not role_file.exists(), "project file must be cleaned, not orphaned"
    backups = list(target_dir.glob("claude-expert.md.sync-backup-*"))
    assert len(backups) == 1, backups
    assert "PROJECT-LOCAL-CLAUDE-EXPERT" in backups[0].read_text(encoding="utf-8")
    assert "claude-expert.md" not in _index(target_dir)

    before = _snapshot(project)
    third = _run_sync(project)
    assert _snapshot(project) == before
