#!/usr/bin/env python3
"""Report the review specialists selected for the files changed since a git base.

Contract (IC-12/IC-13): takes only ``--base <ref>``, evaluates the ``review``
selection for the current project, and prints roles with their rule and matching
files, then inactive roles and open rules. Exit 0 on success, 2 on input errors.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_ROOT / "scripts"))


def _tmp_env() -> dict[str, str]:
    env = dict(os.environ)
    try:
        from lib.config import load_config
        from lib.tmp_paths import resolve_tmp_paths, tmp_env

        project = Path.cwd()
        config_path = project / ".meta-config" / "project.yaml"
        if config_path.exists():
            paths = resolve_tmp_paths(project, load_config(config_path))
            if paths.enabled:
                return tmp_env(paths, env)
    except (Exception, SystemExit):  # noqa: BLE001 - git probes fall back to the inherited env
        pass
    return env


def _git(tmp_env: dict[str, str], *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, env=tmp_env)


def _changed_files(base: str, tmp_env: dict[str, str]) -> list[str] | None:
    resolved = _git(
        tmp_env, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{base}^{{commit}}")
    if resolved.returncode != 0:
        return None
    commit = resolved.stdout.decode("utf-8", "replace").strip()
    files: list[str] = []
    for args in (("diff", "--name-only", "-z", commit),
                 ("ls-files", "--others", "--exclude-standard", "-z")):
        result = _git(tmp_env, *args)
        if result.returncode != 0:
            return None
        files.extend(name for name in result.stdout.decode("utf-8", "replace").split("\0") if name)
    return list(dict.fromkeys(files))


def _matched_files(model, rule, files: list[str]) -> list[str]:
    from lib.path_glob import matches_glob

    patterns = [*rule.get("paths", ()), *(
        pattern for group in rule.get("path-groups", ())
        for pattern in model.path_groups.get(group, ())
    )]
    return [name for name in files if not patterns or any(
        matches_glob(pattern, name, groups=True) for pattern in patterns)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="select_specialists.py", allow_abbrev=False)
    parser.add_argument("--base", required=True)
    args = parser.parse_args(argv)

    tmp_env = _tmp_env()
    files = _changed_files(args.base, tmp_env)
    if files is None:
        print(f"error: invalid git base {args.base!r}", file=sys.stderr)
        return 2
    try:
        from lib.active_set import compute_active_set
        from lib.config import load_config
        from lib.routing_manifest import resolve_routing_model
        from lib.routing_selection import select_specialists

        project = Path.cwd()
        config_path = project / ".meta-config" / "project.yaml"
        config = load_config(config_path) if config_path.exists() else {}
        active = compute_active_set(config, _ROOT, project, warn_sink=[])
        model = resolve_routing_model(_ROOT, project, config, active)
        result = select_specialists(model, "review", files=files)
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - report as a clean input error
        print(f"error: {exc}", file=sys.stderr)
        return 2

    rules = [rule for rule in model.selections.get("review", {}).get("rules", [])
             if isinstance(rule, dict)]
    by_id = {rule.get("id"): rule for rule in rules}
    for role in result.roles:
        rule = by_id.get(result.reasons.get(role), {})
        hits = _matched_files(model, rule, files)
        print(f"{role} [{rule.get('id', '?')}]: {', '.join(hits) or '(no files)'}")
    for role in result.inactive:
        rule = next((item for item in rules
                     if role in item.get("roles", ()) and _matched_files(model, item, files)), {})
        hits = _matched_files(model, rule, files)
        print(f"{role} [{rule.get('id', '?')}] (inactive): {', '.join(hits) or '(no files)'}")
    if result.undecided:
        print("open rules: " + ", ".join(result.undecided))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
