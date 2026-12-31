"""External-skill admin operations (`sync.py --add-skill`).

Split out of ``scripts/lib/skills.py`` (module size limit — see CLAUDE.md
"Python (scripts/lib/)" conventions, <= 600 lines per module) to keep the
CLI-only skill-registration flow separate from the sync-time skill pipeline
in that module.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .io import _load_yaml_or_json, _write_yaml, write_atomic, SyncError
from .log import SyncLog
from .skills import (
    _EXTERNAL_SKILLS_CONFIG_JSON,
    _EXTERNAL_SKILLS_CONFIG_LEGACY,
    EXTERNAL_SKILLS_CONFIG,
    get_skill_commit,
)


#: A submodule name becomes one path segment below ``external/``: no
#: separators, no traversal, no drive/URL syntax.
_SUBMODULE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def _submodule_name(repo_url: str) -> str:
    """Derive the submodule directory name; reject anything that is not a segment.

    ``https://host/org/..`` or ``.../.git`` would otherwise yield ``..``/``""``
    and point the clone target (and the registry ``local_path``) outside
    ``external/``.
    """
    name = repo_url.rstrip("/").split("/")[-1].removesuffix(".git")
    if not name or name in (".", "..") or not _SUBMODULE_NAME_RE.fullmatch(name):
        raise SyncError(
            f"Cannot derive a safe submodule name from repo URL {repo_url!r} "
            f"(got {name!r}); the last path segment must be a plain name "
            "(letters, digits, '.', '_' or '-')."
        )
    return name


def add_skill(
    agent_meta_root: Path,
    repo_url: str,
    skill_name: str,
    source_path: str,
    role: str,
    entry: str,
    log: SyncLog,
    dry_run: bool,
):
    """Register a new submodule + skill entry in external-skills.config.yaml.

    Runs: git submodule add <repo_url> external/<submodule_name>
    Then updates external-skills.config.yaml (or .json fallback) with the new entry.
    """
    # Derive submodule name from repo URL (last path segment without .git)
    submodule_name = _submodule_name(repo_url)
    local_path = f"external/{submodule_name}"

    # Run git clone (skip if already exists)
    submodule_target = agent_meta_root / local_path
    if submodule_target.exists():
        print(f"  i  Repo clone already exists: {local_path}")
    else:
        print(f"  >  git clone {repo_url} {local_path}")
        if not dry_run:
            result = subprocess.run(  # noqa: PLW1510
                ["git", "clone", repo_url, local_path],
                cwd=str(agent_meta_root),
                capture_output=False,
                check=False,
            )
            if result.returncode != 0:
                # A failed clone leaves no submodule behind, so continuing to
                # register the skill would pin a nonexistent path (#1593-99).
                raise SyncError(
                    f"git clone of {repo_url!r} into {local_path!r} failed "
                    f"(exit {result.returncode}); nothing was registered."
                )

    # Update config/skills-registry.yaml (or legacy fallback)
    yaml_path = agent_meta_root / EXTERNAL_SKILLS_CONFIG
    legacy_path = agent_meta_root / _EXTERNAL_SKILLS_CONFIG_LEGACY
    json_path = agent_meta_root / _EXTERNAL_SKILLS_CONFIG_JSON

    raw, used_path = _load_yaml_or_json(yaml_path, legacy_path, json_path)
    if not raw:
        raw = {"repos": {}, "skills": {}}
    for section in ("repos", "skills"):
        # A top-level mapping is already enforced by _load_yaml_or_json, but a
        # section can still be a list/scalar and would fail later with an
        # opaque TypeError on item assignment.
        value = raw.setdefault(section, {})
        if not isinstance(value, dict):
            raise SyncError(
                f"Invalid config '{used_path}': section '{section}' must be a "
                f"mapping, got {type(value).__name__}."
            )
    # Write to the new yaml_path even when legacy_path was the read source
    # (migrates off the legacy filename); json_path is preserved as-is since
    # switching an existing JSON registry to YAML on a routine add would be
    # a surprising, unrelated format change.
    config_path = json_path if used_path == json_path else yaml_path

    # Capture current commit for pinning
    actual_commit = get_skill_commit(agent_meta_root, local_path)
    short_commit = (
        str(actual_commit)[:8] if actual_commit is not None else "unknown"
    )

    raw.setdefault("repos", {})[submodule_name] = {
        "repo": repo_url,
        "local_path": local_path,
        "pinned_commit": actual_commit,
    }
    raw.setdefault("skills", {})[skill_name] = {
        "approved": False,
        "repo": submodule_name,
        "source": source_path,
        "entry": entry,
        "role": role,
        "name": skill_name.replace("-", " ").title(),
        "description": f"Specialist for {skill_name}.",
        "additional_files": [],
    }

    log.action("UPDATE", EXTERNAL_SKILLS_CONFIG,
               f"added repo '{submodule_name}' @{short_commit}, skill '{skill_name}'")
    if not dry_run:
        if config_path.suffix.lower() in (".yaml", ".yml"):
            _write_yaml(config_path, raw)
        else:
            write_atomic(config_path, json.dumps(raw, indent=2, ensure_ascii=False))
        print(f"  +  {config_path.name} updated")
        print(f"  i  Repo '{submodule_name}' pinned to commit {short_commit}")
        print(f"  i  Skill '{skill_name}' added (approved: false) → role: '{role}'")
        print(f"  i  To activate: set enabled: true in .meta-config/project.yaml (or approved: true in registry)")
