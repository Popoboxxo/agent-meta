"""Render matrix, agent table, placeholder and idempotence (#958, IC-6/IC-7).

Spec ``docs/specs/2026-12-14-project-roles-958-spec.md``:
- AC-11 (c): ``AGENT_TABLE`` shows the project role with layer ``project`` and
  the role stem as source -- never ``.meta-config`` (R13).
- AC-11 (d): ``PROJECT_SPECIFIC_AGENTS`` lists the role; without project roles
  the value stays byte-identical ``""`` (AC-1 corpus hash untouched).
- AC-12: every active provider gets the file in its own ``agents_dir`` with its
  ``agent_ext`` -- no provider flag, no ``if provider``.
- AC-16: two runs are byte-identical, ``--check`` is clean afterwards, a
  manually deleted generated file is announced by ``--check`` and restored.
- R11: the strict-permission scan resolves with the project root, so a project
  role is not silently omitted from the scan.

Section ownership (plan S3-T1): these tests are authored red. S3-T2 turns the
provider/idempotence cases green, S3-T3 the table/placeholder/strict cases.
"""
from __future__ import annotations

import ast
import hashlib
import re
import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib import config as config_mod  # noqa: E402
from lib.agents import _source_layer  # noqa: E402
from lib.config import build_variables, load_config  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402

_SYNC = _ROOT / "scripts" / "sync.py"

_PROJECT_ROLE = {
    "short_desc": "audits one contract",
    "model": "balanced",
    "description": "audits one contract",
    "routing": {"addressability": "keyword"},
    "routing_patterns": {"keywords": ["audit", "contract"]},
    "handoff": {"output_contract": "audit-report"},
}


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _template(name: str, *, tools: str | None = "[Read]") -> str:
    tools_line = f"tools: {tools}\n" if tools else ""
    return (
        "---\n"
        f"name: {name}\n"
        "version: 1.0.0\n"
        f"description: project-local {name}\n"
        f"{tools_line}"
        "---\n\n"
        f"# {name}\n\nPROJECT-LOCAL-{name.upper()}\n"
    )


def _project_roles_block(declared: dict) -> str:
    if not declared:
        return ""
    lines = ["project-roles:"]
    for role, entry in declared.items():
        lines.append(f"  {role}:")
        for key, value in entry.items():
            if isinstance(value, dict):
                lines.append(f"    {key}:")
                for sub, subvalue in value.items():
                    if isinstance(subvalue, list):
                        rendered = "[" + ", ".join(map(str, subvalue)) + "]"
                        lines.append(f"      {sub}: {rendered}")
                    else:
                        lines.append(f"      {sub}: {subvalue}")
            else:
                lines.append(f"    {key}: {value}")
    return "\n".join(lines) + "\n"


def _project(
    tmp_path: Path,
    *,
    providers: tuple[str, ...] = ("Claude", "Opencode"),
    platforms: tuple[str, ...] = (),
    declared: dict | None = None,
    tools: str | None = "[Read]",
) -> Path:
    """Consumer project with declared project roles and provider config."""
    project = tmp_path / "project"
    declared = {"auditor": dict(_PROJECT_ROLE)} if declared is None else declared
    for role in declared:
        _write(
            project / ".meta-config" / "agents" / f"{role}.md",
            _template(role, tools=tools),
        )
    platforms_line = (
        f"platforms: [{', '.join(platforms)}]\n" if platforms else ""
    )
    _write(
        project / ".meta-config" / "project.yaml",
        "project:\n  name: fixture\n  prefix: fx\n  short: fixture\n"
        f"ai-providers: [{', '.join(providers)}]\n"
        "roles: [orchestrator, developer, git]\n"
        f"{platforms_line}"
        f"{_project_roles_block(declared)}",
    )
    return project


def _variables(project: Path) -> dict:
    config = load_config(project / ".meta-config" / "project.yaml")
    variables, _unmapped = build_variables(config, _ROOT, project)
    return variables


def _run_sync(project: Path, *flags: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_SYNC), *flags],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=300,
    )


def _snapshot(root: Path) -> dict[str, str]:
    """Content hash per file, excluding the append-only log and backups."""
    snapshot: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if path.name == "sync.log" or ".sync-backup-" in path.name:
            continue
        rel = path.relative_to(root).as_posix()
        snapshot[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return snapshot


def _agent_providers() -> dict[str, dict]:
    """Providers that render agents, straight from the registry."""
    entries = load_providers_config(_ROOT)
    return {
        name: entry
        for name, entry in entries.items()
        if "agents" in (entry.get("capabilities") or [])
    }


def _md_providers() -> list[str]:
    return sorted(
        name
        for name, entry in _agent_providers().items()
        if entry.get("agent_ext", ".md") == ".md"
    )


# ---------------------------------------------------------------------------
# AC-11 (c) / R13 -- layer label and table row, S3-T3
# ---------------------------------------------------------------------------

def test_source_layer_labels_project_paths_as_project(tmp_path: Path):
    project_file = tmp_path / "project" / ".meta-config" / "agents" / "auditor.md"

    assert _source_layer(project_file, _ROOT) == "project"
    # Existing labels stay unchanged (no regression of the folder-depth rule).
    assert _source_layer(_ROOT / "agents" / "1-generic" / "developer.md", _ROOT) == "1-generic"
    assert (
        _source_layer(_ROOT / "agents" / "2-platform" / "agent-meta-developer.md", _ROOT)
        == "2-platform"
    )


def test_agent_table_row_uses_layer_project_and_role_stem(tmp_path: Path):
    table = _variables(_project(tmp_path))["AGENT_TABLE"]

    rows = [line for line in table.splitlines() if "auditor" in line]
    assert len(rows) == 1, table
    assert "auditor.md" in rows[0], rows[0]
    assert rows[0].rstrip().endswith("| project |"), rows[0]
    assert ".meta-config" not in rows[0], rows[0]


# ---------------------------------------------------------------------------
# AC-11 (d) -- PROJECT_SPECIFIC_AGENTS, S3-T3
# ---------------------------------------------------------------------------

def test_project_specific_agents_lists_the_project_role(tmp_path: Path):
    value = _variables(_project(tmp_path))["PROJECT_SPECIFIC_AGENTS"]

    assert value != ""
    assert "Rolle" in value and "Datei" in value, value
    rows = [line for line in value.splitlines() if re.search(r"\bauditor\b", line)]
    assert len(rows) == 1, value
    assert "auditor.md" in rows[0], rows[0]


def test_without_project_roles_table_has_no_row_and_placeholder_is_empty(tmp_path: Path):
    variables = _variables(_project(tmp_path, declared={}))

    assert "auditor" not in variables["AGENT_TABLE"]
    assert variables["PROJECT_SPECIFIC_AGENTS"] == ""


# ---------------------------------------------------------------------------
# AC-12 -- provider matrix over agents_dir/agent_ext, S3-T2
# ---------------------------------------------------------------------------

def test_project_role_is_rendered_for_every_active_provider(tmp_path: Path):
    providers = _agent_providers()
    names = _md_providers()[:2]
    assert len(names) == 2, names
    project = _project(tmp_path, providers=tuple(names))

    result = _run_sync(project)

    assert result.returncode == 0, result.stderr[-2000:]
    for name in names:
        agents_dir = project / providers[name]["agents_dir"]
        ext = providers[name].get("agent_ext", ".md")
        assert (agents_dir / f"auditor{ext}").is_file(), name
        index = (agents_dir / ".agent-meta-managed").read_text(encoding="utf-8")
        assert f"auditor{ext}" in index.splitlines(), (name, index)


def test_agent_ext_provider_uses_the_provider_specific_filename(tmp_path: Path):
    non_md = sorted(
        (name, entry)
        for name, entry in _agent_providers().items()
        if entry.get("agent_ext", ".md") != ".md"
    )
    assert non_md, "registry must offer a provider with agent_ext != .md"
    name, entry = non_md[0]
    project = _project(tmp_path, providers=(name,))

    result = _run_sync(project)

    assert result.returncode == 0, result.stderr[-2000:]
    agents_dir = project / entry["agents_dir"]
    ext = entry["agent_ext"]
    assert (agents_dir / f"auditor{ext}").is_file()
    assert not (agents_dir / "auditor.md").exists()


def test_changed_render_modules_do_not_branch_on_a_provider_name():
    # AC-12 grep guard, AST-based so docstrings/comments that *name* the
    # anti-pattern do not count -- only a real comparison on `provider`.
    offenders = []
    for rel in (
        "scripts/lib/agent_sync.py",
        "scripts/lib/agents.py",
        "scripts/lib/config.py",
    ):
        tree = ast.parse((_ROOT / rel).read_text(encoding="utf-8"), filename=rel)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Compare):
                continue
            left = node.left
            if isinstance(left, ast.Name) and left.id == "provider" and any(
                isinstance(op, (ast.Eq, ast.NotEq)) for op in node.ops
            ):
                offenders.append(f"{rel}:{node.lineno}")

    assert offenders == [], offenders


# ---------------------------------------------------------------------------
# AC-16 — routing line in every orchestrator, entry table unchanged (AC-9)
# ---------------------------------------------------------------------------

_AC16_PROJECT_ROLE = {
    "short_desc": "checks contracts",
    "model": "balanced",
    "description": "checks contracts",
    "routing": {
        "schema": 1,
        "addressability": "keyword",
        "triggers": ["Vertragsprüfung", "Contract Review"],
        "examples": ["Prüfe den Vertrag auf Lücken."],
    },
    "handoff": {"output_contract": "contract-report"},
}


def _agent_directory_table(text: str) -> list[str]:
    """The Agent Directory markdown table of an entry file (all lines if absent)."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.strip() == "## Agent Directory"), None)
    if start is None:
        return lines
    rows = []
    for line in lines[start + 1:]:
        if line.startswith("|"):
            rows.append(line)
        elif rows:
            break
    return rows


def test_project_role_routing_line_appears_for_every_provider_and_entry_table_is_unchanged(
        tmp_path: Path):
    providers = ("Claude", "Opencode", "Gemini")
    with_role = _project(
        tmp_path / "with-role", providers=providers,
        declared={"auditor": dict(_AC16_PROJECT_ROLE)})
    without = _project(tmp_path / "without-role", providers=providers, declared={})
    for project in (with_role, without):
        result = _run_sync(project)
        assert result.returncode == 0, result.stderr[-2000:]

    for name in providers:
        entry = _agent_providers()[name]
        extension = entry.get("agent_ext", ".md")
        orchestrator = (
            with_role / entry["agents_dir"] / f"orchestrator{extension}"
        ).read_text(encoding="utf-8")
        assert any(line.startswith("auditor|") for line in orchestrator.splitlines()), name
        context_file = entry["context_file"]
        assert (
            _agent_directory_table((with_role / context_file).read_text(encoding="utf-8"))
            == _agent_directory_table((without / context_file).read_text(encoding="utf-8"))
        ), name


# ---------------------------------------------------------------------------
# AC-16 -- idempotence, --check and restore, S3-T2
# ---------------------------------------------------------------------------

def test_two_runs_are_byte_identical_and_check_restores_a_deleted_file(tmp_path: Path):
    provider = _md_providers()[0]
    entry = _agent_providers()[provider]
    project = _project(tmp_path, providers=(provider,))

    first = _run_sync(project)
    assert first.returncode == 0, first.stderr[-2000:]
    role_file = project / entry["agents_dir"] / f"auditor{entry.get('agent_ext', '.md')}"
    assert role_file.is_file(), "the project role must be rendered at all"

    before = _snapshot(project)
    second = _run_sync(project)
    assert second.returncode == 0, second.stderr[-2000:]
    assert _snapshot(project) == before, "two runs must be byte-identical"

    clean = _run_sync(project, "--check")
    assert clean.returncode == 0, clean.stdout[-2000:]

    role_file.unlink()
    drift = _run_sync(project, "--check")
    assert drift.returncode == 1
    assert role_file.name in drift.stdout

    restored = _run_sync(project)
    assert restored.returncode == 0, restored.stderr[-2000:]
    assert role_file.is_file()


# ---------------------------------------------------------------------------
# R11 -- the strict-permission scan resolves with the project root, S3-T3
# ---------------------------------------------------------------------------

def test_strict_permission_scan_passes_the_project_root_to_the_source_gate(
    tmp_path: Path, monkeypatch
):
    project = _project(tmp_path, providers=("Claude",))
    config = load_config(project / ".meta-config" / "project.yaml")
    config["subagent_permissions"] = {"mode": "strict"}
    calls = []
    scanned = []
    real_collect = config_mod.collect_sources
    real_missing = config_mod.missing_tools_roles

    def _capture(*args, **kwargs):
        calls.append(kwargs)
        return real_collect(*args, **kwargs)

    def _capture_scan(active_roles, *args, **kwargs):
        scanned.extend(active_roles)
        return real_missing(active_roles, *args, **kwargs)

    monkeypatch.setattr(config_mod, "collect_sources", _capture)
    monkeypatch.setattr(config_mod, "missing_tools_roles", _capture_scan)

    config_mod._validate_subagent_permissions(
        config, project / ".meta-config" / "project.yaml"
    )

    assert any(call.get("project_root") == project for call in calls), calls
    # The project role is actually in the scanned set, not just resolvable.
    assert "auditor" in scanned, scanned


# ---------------------------------------------------------------------------
# AC-7 -- exit contract: a collision fails the normal sync (S3-T4, IC-2/IC-11)
# ---------------------------------------------------------------------------

def _colliding_project(tmp_path: Path, providers: tuple[str, ...]) -> Path:
    """Declare a role with a framework stem -- always a collision (D3/B2-a).

    ``developer`` is in the fixture whitelist, so the project stays otherwise
    clean: the only error the sync records is the owner collision.
    """
    return _project(
        tmp_path, providers=providers, declared={"developer": dict(_PROJECT_ROLE)}
    )


def test_collision_fails_the_normal_sync_without_validate(tmp_path: Path):
    provider = _md_providers()[0]
    project = _colliding_project(tmp_path, (provider,))

    result = _run_sync(project)

    assert result.returncode == 1, result.stdout[-2000:]
    assert "routing.owner-conflict" in result.stderr, result.stderr[-2000:]
    assert "roles.developer" in result.stderr, result.stderr[-2000:]
    # The sync aborts before the first write: nothing is rendered for the collision.
    entry = _agent_providers()[provider]
    assert not (project / entry["agents_dir"] / "developer.md").exists()


def test_without_project_roles_the_normal_sync_stays_rc_0(tmp_path: Path):
    project = _project(tmp_path, providers=(_md_providers()[0],), declared={})

    result = _run_sync(project)

    assert result.returncode == 0, result.stderr[-2000:]


def test_check_counts_the_collision_as_open_action_and_writes_nothing(tmp_path: Path):
    provider = _md_providers()[0]
    project = _colliding_project(tmp_path, (provider,))
    # Two runs converge the tree: the first writes, the second changes nothing,
    # so --check below has no pending action left to mask the collision.
    for _ in range(2):
        run = _run_sync(project)
        assert run.returncode == 1, run.stdout[-2000:]
    before = _snapshot(project)

    check = _run_sync(project, "--check")

    assert check.returncode == 1
    assert "routing.owner-conflict" in check.stderr, check.stderr[-2000:]
    assert _snapshot(project) == before, "--check must not write"
