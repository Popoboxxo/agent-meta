"""External skills: loading, commit checks, sync, add."""
from __future__ import annotations

import os
import re
import stat
import subprocess
from pathlib import Path

from .generated_file_drift import _load_hashes, backup_user_original, is_backup_name
from .io import (
    SyncError,
    _load_yaml_or_json,
    _normalize_enabled_config,
    content_hash,
    has_symlink_component,
    record_pending_removal,
    safe_path,
    write_checked,
)
from .log import SyncLog
from .rule_index import cleanup_stale_managed_files
from .secret_scan import _git

EXTERNAL_SKILLS_CONFIG = "config/skills-registry.yaml"
_EXTERNAL_SKILLS_CONFIG_LEGACY = "external-skills.config.yaml"
_EXTERNAL_SKILLS_CONFIG_JSON = "external-skills.config.json"  # legacy fallback

#: Upper bound for one network git operation (clone/submodule add/update).
_NETWORK_GIT_TIMEOUT_S = 300


def _run_git_network(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    """Run a network git command with a timeout; a timeout is a failed result.

    ``subprocess.TimeoutExpired`` would otherwise abort the whole sync; the
    callers only inspect ``returncode``/``stderr``, so the timeout is reported
    as a regular failed command (exit 124, like GNU ``timeout``).
    """
    try:
        return subprocess.run(
            cmd, cwd=str(cwd), capture_output=True,
            timeout=_NETWORK_GIT_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            cmd, 124, b"",
            f"timeout after {_NETWORK_GIT_TIMEOUT_S}s".encode(),
        )


def _rmtree_force(path) -> None:
    """shutil.rmtree that survives Windows' read-only .git pack/idx files.

    Git marks objects in .git/objects/pack/* read-only; plain shutil.rmtree()
    fails there with [WinError 5] Access Denied. On error, clear the
    read-only bit and retry the removal once.
    """
    import shutil

    def _on_error(func, target_path, exc_info):
        try:
            existing_mode = stat.S_IMODE(os.stat(target_path).st_mode)
        except OSError:
            existing_mode = 0o666
        try:
            os.chmod(target_path, existing_mode | stat.S_IWRITE)
        except OSError:
            pass
        func(target_path)

    shutil.rmtree(path, onerror=_on_error)




def _read_skills_managed_index(skills_dir: Path) -> set[str]:
    """Read the .agent-meta-managed index from skills_dir.

    Returns empty set if file doesn't exist.

    Overlay-aware (#1475/C1): while a :func:`lib.io.dry_run_overlay` is open the
    index text the run *would* have written wins over the on-disk one. Without
    that, a second writer of the shared index (the lazy-rules ``channel: skill``
    mechanism in :mod:`lib.skill_channel`, or the external-skill sync itself)
    rebuilds its merge from the unchanged on-disk index and drops every entry
    an earlier writer only recorded as pending -- the same "last write wins"
    class as ``B1``, on the index side.
    """
    from .io import dry_run_pending_text  # noqa: PLC0415 - avoids a cycle

    managed_index_path = skills_dir / ".agent-meta-managed"
    text = dry_run_pending_text(managed_index_path)
    if text is None:
        if not managed_index_path.exists():
            return set()
        text = managed_index_path.read_text(encoding="utf-8")
    return {line.strip() for line in text.splitlines() if line.strip()}


def _write_skills_managed_index(
    skills_dir: Path,
    now_managed: set[str],
    dry_run: bool,
    universe: set[str] | None = None,
) -> None:
    """Write (or merge into) the .agent-meta-managed index for skills_dir.

    skills_dir has two independent writers now: external-skill sync (this
    module) and the lazy-rules 'channel: skill' mechanism (see
    scripts/lib/skill_channel.py). universe=None (default): full replace —
    legacy behavior, skipped if now_managed is empty. universe=<set>: merge
    mode — only entries within `universe` (this caller's own name-space) are
    added/removed, so another writer's entries in the same shared index
    survive untouched.

    In ``dry_run`` nothing reaches disk, but the index content the run *would*
    have written is recorded in the :func:`lib.io.dry_run_overlay` (#1475/B2),
    so a skill the run would create is visible to a measuring caller. An
    emptied index is recorded as empty (the write would truncate it), not as
    "no change".
    """
    managed_index_path = skills_dir / ".agent-meta-managed"
    if not dry_run:
        managed_index_path.parent.mkdir(parents=True, exist_ok=True)
    if universe is None:
        if not now_managed:
            return
        merged = set(now_managed)
    else:
        existing = _read_skills_managed_index(skills_dir)
        merged = (existing - universe) | now_managed
    if merged:
        text = "\n".join(sorted(merged)) + "\n"
        if dry_run:
            from .io import record_pending  # noqa: PLC0415 - avoids a cycle

            record_pending(managed_index_path, text)
            return
        managed_index_path.write_text(text, encoding="utf-8")
    elif managed_index_path.exists():
        if dry_run:
            from .io import record_pending  # noqa: PLC0415 - avoids a cycle

            record_pending(managed_index_path, "")
            return
        managed_index_path.unlink()


def _skill_is_active(skill_name: str, skill_cfg: dict, project_skills: dict) -> bool:
    """Return True if a skill should be generated for the current project.

    Project explicitly enables/disables? -> Use project setting (Override)
    Else -> Use enabled-by-default flag from skills-registry.yaml (Default)
    """
    if skill_name in project_skills and "enabled" in project_skills[skill_name]:
        return project_skills[skill_name]["enabled"]
    if "enabled-by-default" in skill_cfg:
        return skill_cfg["enabled-by-default"]
    return not skill_cfg.get("planned", True)


def load_external_skills_config(agent_meta_root: Path) -> dict:
    """Load config/skills-registry.yaml with fallback to legacy paths."""
    data, _ = _load_yaml_or_json(
        agent_meta_root / EXTERNAL_SKILLS_CONFIG,
        agent_meta_root / _EXTERNAL_SKILLS_CONFIG_LEGACY,
        agent_meta_root / _EXTERNAL_SKILLS_CONFIG_JSON,
    )
    if not data:
        return {"repos": {}, "skills": {}}
    # Strip _comment keys (JSON legacy)
    return {
        "repos":   {k: v for k, v in data.get("repos", {}).items()   if not k.startswith("_")},
        "skills":  {k: v for k, v in data.get("skills", {}).items()  if not k.startswith("_")},
    }


def check_pinned_commits(ext_config: dict, agent_meta_root: Path, log: SyncLog) -> None:
    """Warn if any dynamically cloned skill repo is not at its pinned_commit."""
    for repo_name, repo_cfg in ext_config.get("repos", {}).items():
        pinned = repo_cfg.get("pinned_commit", "")
        if not pinned:
            continue
        local_path = repo_cfg.get("local_path", f"external/{repo_name}")
        repo_dir = agent_meta_root / local_path
        if not repo_dir.exists():
            continue  # Not cloned, which is fine if not enabled
        if not _is_usable_pin(pinned, local_path, log):
            continue

        actual = get_skill_commit(agent_meta_root, local_path)
        # get_skill_commit returns short hash — compare prefix
        if actual != "unknown" and not pinned.startswith(actual):
            if _is_ahead_of_pin(repo_dir, pinned):
                log.note(
                    local_path,
                    f"checkout {actual} is ahead of pinned_commit {pinned[:8]} — "
                    f"local bump kept, consider bumping the registry pin",
                )
            else:
                log.warning(
                    f"repo '{repo_name}': dynamic clone is at {actual}, "
                    f"expected pinned_commit {pinned[:8]} — "
                    f"run: git -C {local_path} checkout {pinned[:8]}"
                )


def get_skill_commit(agent_meta_root: Path, submodule_path: str) -> str:
    """Return short commit hash of a submodule. Falls back to 'unknown'."""
    try:
        result = subprocess.run(  # noqa: PLW1510
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(agent_meta_root / submodule_path),
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return "unknown"


def build_additional_files_section(skill_name: str, additional_files: list[str], skill_base_path: str) -> str:
    """Render the additional_files read-list for the wrapper template."""
    if not additional_files:
        return "_Keine weiteren Referenzdateien konfiguriert._"
    lines = ["Falls du detaillierte Referenzen brauchst, lies mit dem Read-Tool:"]
    for f in additional_files:
        lines.append(f"- `{skill_base_path}/{f}`")
    return "\n".join(lines)


def normalize_skill_paths(content: str, skill_base_path: str) -> str:
    """Replace relative ./file references in skill content with absolute .claude/skills/... paths.

    Handles patterns like:
      - ./reference.md
      - **./reference.md**
      - [text](./reference.md)

    This allows SKILL.md files from external repos to use relative paths
    without knowing the agent-meta directory structure.
    """
    # Replace markdown link targets: (./file) → (skill_base_path/file)
    content = re.sub(
        r'\(\./([^)]+)\)',
        lambda m: f"({skill_base_path}/{m.group(1)})",
        content
    )
    # Replace bare ./file references (bold, plain, list items)
    content = re.sub(
        r'(?<!\()\.\/([^\s\)]+\.md)',
        lambda m: f"{skill_base_path}/{m.group(1)}",
        content
    )
    return content


_PIN_RE = re.compile(r"[0-9a-fA-F]{7,40}")


def _is_usable_pin(pinned_commit, local_path: str, log: SyncLog) -> bool:
    """Gate before any git call: a pin is a hex SHA, never an option or ref.

    Short SHAs stay valid because ``add_skill`` records them.
    """
    if isinstance(pinned_commit, str) and _PIN_RE.fullmatch(pinned_commit):
        return True
    log.warning(
        f"{local_path}: pinned_commit {pinned_commit!r} is not a commit SHA — ignored.\n"
        f"  -> Fix: set a 40-hex 'pinned_commit' in config/skills-registry.yaml"
    )
    return False


def _is_ahead_of_pin(repo_dir: Path, pinned_commit: str) -> bool:
    """True when the checked-out HEAD is a descendant of the pinned commit.

    A consumer that deliberately bumps an external skill repo forward used to get
    that bump reverted by every sync (issue #513). Such a bump is honored instead
    of overwritten. Shallow clones cannot answer the ancestry question — the
    check then returns False and the pin is enforced exactly as before.
    """
    probe = subprocess.run(  # noqa: PLW1510
        ["git", "merge-base", "--is-ancestor", pinned_commit, "HEAD"],
        cwd=str(repo_dir), capture_output=True,
    )
    if probe.returncode != 0:
        return False
    head = subprocess.run(  # noqa: PLW1510
        ["git", "rev-parse", "HEAD"], cwd=str(repo_dir), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return head.returncode == 0 and head.stdout.strip() != pinned_commit


def _fetch_missing_pin(repo_dir: Path, pinned_commit: str) -> str:
    """Fetch the pin when a just created ``--depth 1`` clone does not contain it.

    The clone is unshallowed so a later bump stays provably ahead of the pin.

    Never call this on an existing checkout: it would make a deliberate bump
    look unrelated to the pin (#513). Returns the fetch error, else ``""``.
    Only a full SHA can be fetched.
    """
    if len(pinned_commit) != 40 or not (repo_dir / ".git").exists():
        return ""
    probe = subprocess.run(  # noqa: PLW1510
        ["git", "cat-file", "-e", f"{pinned_commit}^{{commit}}"],
        cwd=str(repo_dir), capture_output=True,
    )
    if probe.returncode == 0:
        return ""
    shallow = subprocess.run(  # noqa: PLW1510
        ["git", "rev-parse", "--is-shallow-repository"],
        cwd=str(repo_dir), capture_output=True,
    )
    # git rejects --unshallow on a complete repository.
    unshallow = ["--unshallow"] if shallow.stdout.strip() == b"true" else []
    result = _run_git_network(
        ["git", "fetch", *unshallow, "origin", pinned_commit], repo_dir)
    if result.returncode == 0:
        return ""
    return result.stderr.decode("utf-8", errors="ignore").strip()


def _skill_repo_is_disposable(
    root: Path, local_path: str, pinned_commit: str, log: SyncLog
) -> bool:
    """False, with a warning, when removing the skill repo could lose local work.

    Local work is any changed, untracked or ignored file, a file hidden from
    ``git status`` by an index flag, a stash, or a commit on no remote ref that
    a branch, tag or reflog still reaches. The pin does not count: fetched by SHA and checked
    out detached it is on no remote ref either. Any doubt keeps the repo (#1742).
    """
    target_dir = root / local_path
    modules_dir = root / ".git" / "modules" / local_path

    def keep(why: str) -> bool:
        paths = f"'{local_path}'"
        if modules_dir.exists():
            paths += f" and '.git/modules/{local_path}'"
        log.warning(
            f"skills: skill repo {paths} was kept: {why}. Remove it manually if it is "
            f"no longer needed.")
        return False

    # Without its own .git, git would answer for the surrounding repository.
    if not (target_dir / ".git").exists():
        if modules_dir.exists():
            return keep("no usable checkout, but the module directory may hold "
                        "unpushed commits or stashes")
        if target_dir.exists() and any(target_dir.iterdir()):
            return keep("it is not empty and not a Git checkout")
        return True
    try:
        pushed = ["--remotes"]
        if _PIN_RE.fullmatch(str(pinned_commit)) and _git(
            target_dir, "cat-file", "-e", f"{pinned_commit}^{{commit}}"
        ).returncode == 0:
            pushed.append(str(pinned_commit))
        for what, args in (
            ("changed, untracked or ignored files",
             ("status", "--porcelain", "--ignored", "--untracked-files=all")),
            ("a stash", ("stash", "list")),
            ("unpushed commits", ("rev-list", "HEAD", "--branches", "--tags",
                                  "--reflog", "--not", *pushed)),
        ):
            result = _git(target_dir, *args)
            if result.returncode != 0:
                return keep(f"git {args[0]} failed: {result.stderr.strip()}")
            if result.stdout.strip():
                return keep(f"it contains {what}")
        # status hides edits to skip-worktree ("S") and assume-unchanged
        # (lowercase tag) entries.
        result = _git(target_dir, "ls-files", "-v")
        if result.returncode != 0:
            return keep(f"git ls-files failed: {result.stderr.strip()}")
        if any(line[0] == "S" or line[0].islower() for line in result.stdout.splitlines()):
            return keep("it contains skip-worktree or assume-unchanged files")
    except (OSError, subprocess.SubprocessError) as exc:
        return keep(f"it could not be checked ({type(exc).__name__}: {exc})")
    return True


def ensure_skill_repo(
    agent_meta_root: Path,
    project_root: Path,
    repo_name: str,
    repo_cfg: dict,
    pinned_commit: str,
    log: SyncLog,
    dry_run: bool = False,
) -> None:
    """Dynamically clone or submodule add a skill repository if it doesn't exist.

    ``dry_run`` is the missing F05 guard (issue #803): this helper mutates the
    working tree (``git submodule add`` / ``git clone`` / ``git checkout`` on the
    skill repo HEAD), so it must refuse to run whenever the caller is in
    dry-run — exactly like ``write_checked``. Previously the safety depended
    solely on the caller's ``if not dry_run:`` at the dispatch site; a caller
    that forgot the guard (or a refactor that dropped it) silently created
    ``.gitmodules`` and populated ``external/<repo>`` during a dry run.
    """
    if dry_run:
        return
    import shutil
    repo_url = repo_cfg.get("repo", "")
    if not repo_url:
        return
        
    local_path = repo_cfg.get("local_path", f"external/{repo_name}")
    is_project_admin = agent_meta_root != project_root
    created = False  # True only when this call cloned/added the repo
    
    if is_project_admin:
        target_dir = project_root / local_path
        if target_dir.exists() and not any(target_dir.iterdir()):
            log.note(local_path, f"Initializing existing skill submodule: {repo_url}")
            result = _run_git_network(
                ["git", "submodule", "update", "--init", local_path], project_root)
            if result.returncode != 0:
                stderr = result.stderr.decode('utf-8', errors='ignore').strip()
                log.warning(
                    f"Failed to init submodule {local_path}: {stderr}\n"
                    f"  -> Fix: cd {project_root} && git submodule update --init {local_path}"
                )
                return
        elif not target_dir.exists():
            created = True
            log.note(local_path, f"Adding skill submodule: {repo_url}")
            result = _run_git_network(
                ["git", "submodule", "add", "--depth", "1", repo_url, local_path],
                project_root)
            if result.returncode != 0:
                stderr = result.stderr.decode('utf-8', errors='ignore').strip()
                if "is found locally" in stderr or "already exists" in stderr:
                    if not _skill_repo_is_disposable(
                            project_root, local_path, pinned_commit, log):
                        return
                    log.note(local_path, f"Local git directory conflict for {local_path} — cleaning up and retrying with force")
                    # Proper git cleanup: deinit, rm from index, remove config, then filesystem cleanup
                    subprocess.run(["git", "submodule", "deinit", "-f", local_path],
                                   cwd=str(project_root), capture_output=True)
                    subprocess.run(["git", "rm", "--cached", "-f", local_path],
                                   cwd=str(project_root), capture_output=True)
                    subprocess.run(["git", "config", "--remove-section", f"submodule.{local_path}"],
                                   cwd=str(project_root), capture_output=True)
                    shutil.rmtree(str(target_dir), ignore_errors=True)
                    git_modules_dir = project_root / ".git" / "modules" / local_path
                    if git_modules_dir.exists():
                        shutil.rmtree(str(git_modules_dir), ignore_errors=True)
                    result2 = _run_git_network(
                        ["git", "submodule", "add", "--force", "--depth", "1", repo_url, local_path],
                        project_root)
                    if result2.returncode != 0:
                        stderr2 = result2.stderr.decode('utf-8', errors='ignore').strip()
                        log.warning(
                            f"Failed to add submodule {local_path} (retry with --force): {stderr2}\n"
                            f"  -> Fix: cd {project_root} && rm -rf {local_path} && git submodule add --depth 1 {repo_url} {local_path}"
                        )
                        return
                else:
                    log.warning(
                        f"Failed to add submodule {local_path}: {stderr}\n"
                        f"  -> Fix: cd {project_root} && git submodule add --depth 1 {repo_url} {local_path}"
                    )
                    return
        # Verify submodule is properly initialized after add/init
        if target_dir.exists() and not any(target_dir.iterdir()):
            log.warning(
                f"Submodule directory {local_path} exists but is empty after init.\n"
                f"  -> Fix: cd {project_root} && git submodule update --init --recursive {local_path}"
            )
            return
    else:
        target_dir = agent_meta_root / local_path
        if not target_dir.exists():
            created = True
            log.note(local_path, f"Dynamically cloning skill repo: {repo_url}")
            result = _run_git_network(
                ["git", "clone", "--no-recursive", "--depth", "1", repo_url, local_path],
                agent_meta_root)
            if result.returncode != 0:
                stderr = result.stderr.decode('utf-8', errors='ignore').strip()
                log.warning(
                    f"Failed to clone {repo_url} into {local_path}: {stderr}\n"
                    f"  -> Fix: cd {agent_meta_root} && git clone --depth 1 {repo_url} {local_path}"
                )
                return
            
    if pinned_commit:
        if not _is_usable_pin(pinned_commit, local_path, log):
            return
        fetch_error = _fetch_missing_pin(target_dir, pinned_commit) if created else ""
        # A fresh clone's HEAD is the upstream tip, not a local bump.
        if not created and _is_ahead_of_pin(target_dir, pinned_commit):
            log.warning(
                f"{local_path}: checkout is ahead of pinned_commit {pinned_commit[:8]} — "
                f"keeping the local bump instead of reverting it.\n"
                f"  -> Fix: bump 'pinned_commit' for this repo in config/skills-registry.yaml, "
                f"or run: git -C {target_dir} checkout {pinned_commit[:8]} to go back to the pin"
            )
            return
        result = subprocess.run(["git", "checkout", pinned_commit], cwd=str(target_dir), capture_output=True)
        if result.returncode != 0:
            stderr = result.stderr.decode('utf-8', errors='ignore').strip()
            if fetch_error:
                stderr = f"{stderr} (fetch failed: {fetch_error})"
            log.warning(
                f"Failed to checkout {pinned_commit} in {local_path}: {stderr}\n"
                f"  -> Fix: cd {target_dir} && git checkout {pinned_commit}"
            )


def deinit_skill_repo(agent_meta_root: Path, project_root: Path, local_path: str, log: SyncLog, dry_run: bool, is_submodule: bool = True, pinned_commit: str = "") -> None:
    """Deinit a skill submodule when no active skill references its repo.

    A repo that may hold local work is kept (:func:`_skill_repo_is_disposable`).
    """
    is_project_admin = agent_meta_root != project_root
    cwd = str(project_root) if is_project_admin else str(agent_meta_root)
    target_dir = Path(cwd) / local_path

    if not target_dir.exists():
        return
    if not _skill_repo_is_disposable(Path(cwd), local_path, pinned_commit, log):
        return

    log.note(local_path, f"Deinitializing unused skill repo: {local_path}")
    if not dry_run:
        if is_submodule:
            result = subprocess.run(
                ["git", "submodule", "deinit", "-f", local_path],
                cwd=cwd, capture_output=True, timeout=30,
            )
            if result.returncode != 0:
                log.warning(
                    f"Failed to deinit submodule {local_path}: "
                    f"{result.stderr.decode('utf-8', errors='ignore').strip()}"
                )
            result = subprocess.run(
                ["git", "rm", "-f", local_path],
                cwd=cwd, capture_output=True, timeout=30,
            )
            if result.returncode != 0:
                log.warning(
                    f"Failed to rm submodule {local_path} from git index: "
                    f"{result.stderr.decode('utf-8', errors='ignore').strip()}"
                )
            modules_dir = Path(cwd) / ".git" / "modules" / local_path
            if modules_dir.exists():
                try:
                    _rmtree_force(modules_dir)
                except Exception as e:
                    log.warning(f"Failed to remove .git/modules/{local_path}: {e}")
            try:
                _rmtree_force(target_dir)
            except Exception as e:
                log.warning(f"Failed to remove working directory {local_path}: {e}")
        else:
            try:
                _rmtree_force(target_dir)
            except Exception as e:
                log.warning(f"Failed to remove cloned repo {local_path}: {e}")


def _remove_inactive_skill(
    project_root: Path, agents_dir_rel: str, skills_dir_rel: str,
    skill_name: str, skill_cfg: dict, indexed: bool, hashes: dict,
    log: SyncLog, dry_run: bool,
) -> None:
    """Remove the generated artifacts of an inactive skill, file by file (#1742).

    The wrapper needs the ``0-external/`` provenance marker. Entry and additional
    files need the skills index plus an unchanged hash; older syncs also recorded
    user files that way, so each one is backed up as a possible original first.
    Everything else stays, and symlinks are never followed.
    """
    from .agent_sync import (  # noqa: PLC0415 - cycle
        _agent_has_provenance,
        _agent_provenance_is_external_skill,
        _read_text_or_none,
    )

    reason = f"skill '{skill_name}' is not active"
    wrapper_name = f"{skill_cfg.get('role', skill_name)}.md"
    wrapper_rel = f"{agents_dir_rel}/{wrapper_name}"
    if has_symlink_component(project_root, wrapper_rel):
        if (project_root / wrapper_rel).exists():
            log.warning(f"skills: '{wrapper_rel}' was kept: it is reached through a symlink")
    else:
        wrapper = safe_path(project_root / agents_dir_rel, wrapper_name)
        text = _read_text_or_none(wrapper)
        if text is not None and _agent_provenance_is_external_skill(wrapper, text):
            cleanup_stale_managed_files(
                project_root / agents_dir_rel, project_root.resolve(), {wrapper_name}, set(),
                log, dry_run, reason, backup=True)
        elif wrapper.exists() and (text is None or not _agent_has_provenance(wrapper, text)):
            log.warning(
                f"skills: '{wrapper_rel}' was kept although {reason}: it carries no "
                f"agent-meta marker")

    skill_rel = f"{skills_dir_rel}/{skill_name}"
    if has_symlink_component(project_root, skill_rel):
        if (project_root / skill_rel).exists():
            log.warning(f"skills: '{skill_rel}' was kept: it is reached through a symlink")
        return
    skill_dir = safe_path(project_root / skills_dir_rel, skill_name)
    if not skill_dir.is_dir():
        return

    removed: set[Path] = set()
    names = [skill_cfg.get("entry", "SKILL.md"), *skill_cfg.get("additional_files", [])]
    for name in names if indexed else ():
        rel = Path(skill_rel, str(name)).as_posix()
        if has_symlink_component(project_root, rel):
            continue
        try:
            path = safe_path(skill_dir, str(name))
        except ValueError:
            continue  # never written by the sync either
        text = _read_text_or_none(path)
        if text is None or hashes.get(rel) != content_hash(text):
            continue
        if not backup_user_original(path, rel, log, dry_run, label="skills"):
            continue
        if dry_run:
            record_pending_removal(path)
        else:
            try:
                path.unlink()
            except OSError as exc:
                log.warning(f"skills: could not delete '{rel}': {type(exc).__name__}: {exc}")
                continue
        removed.add(path)
        log.action("DELETE", rel, reason)

    if any(
        p.is_symlink() or (p.is_file() and p not in removed and not is_backup_name(p.name))
        for p in skill_dir.rglob("*")
    ):
        log.warning(
            f"skills: '{skill_rel}' was kept although {reason}: it contains files that are "
            f"not known to be generated or could not be backed up")
    if not dry_run:
        for base, _dirs, _files in os.walk(skill_dir, topdown=False):
            try:
                os.rmdir(base)
            except OSError:
                continue  # not empty


def sync_external_skills_for_provider(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
    provider_config: dict,
    active_set=None,
):
    """Generate provider-specific wrapper agents for approved + project-enabled skills.

    ``active_set`` (IC-17): the awesome-claude-code scout condition is the
    sanctioned ``ActiveSet.raw_roles`` allowlist AND
    ``ActiveSet.has("agent-meta-scout")`` (intersection, so a gate-dropped scout
    never pulls the repo in; no ``roles:`` key -> ``raw_roles is None`` ->
    condition false). Computed here when omitted.

    Two-gate check per skill:
    1. approved: true in external-skills.config.yaml  (meta-maintainer quality gate)
    2. enabled:  true in .meta-config/project.yaml        (project opt-in)

    Skill files are copied into the provider-specific skills_dir so that every
    active provider gets its own self-contained skill reference tree.
    """
    from .frontmatter import AGENTS_DIR, EXTERNAL_DIR, SKILL_WRAPPER
    from .variables import substitute

    pc = provider_config.get(provider, {})
    agents_dir_rel = pc.get('agents_dir', '.claude/agents')
    skills_dir_rel = pc.get('skills_dir', '.claude/skills')
    agents_dir = project_root / agents_dir_rel
    skills_dir = project_root / skills_dir_rel

    # Issue #1329 (Stage-2 F1): the opencode-native permission mappers derive a
    # rendered shell permission from the declared ``subagent-shell`` capability.
    # Resolving the registry here mirrors agent_sync._load_artifact_capabilities
    # (fail-soft: an unreadable registry yields {} so every provider resolves
    # from its own entry). Without it the transform's UNSET sentinel allowed
    # Bash silently for non-grant providers — a fail-open on the wrapper path.
    from .providers import load_provider_capabilities
    try:
        provider_capabilities = load_provider_capabilities(agent_meta_root) or {}
    except (OSError, UnicodeError, SyncError) as exc:
        # Expected registry-read failures keep the optional-file default, but
        # never silently: an unexpected exception still propagates instead of
        # turning into a fail-open permission decision.
        log.warning(
            f"Provider capabilities unavailable ({exc}); "
            "falling back to per-provider defaults"
        )
        provider_capabilities = {}

    now_managed: set[str] = set()
    previously_managed = _read_skills_managed_index(skills_dir)
    hashes = _load_hashes(project_root)

    ext_config = load_external_skills_config(agent_meta_root)
    skills = ext_config.get("skills", {})
    repos = ext_config.get("repos", {})
    project_skills = _normalize_enabled_config(config.get("external-skills", {}))

    # Collect active repos for dynamic cloning/submodule
    active_repos = {}
    for skill_name, skill_cfg in skills.items():
        if _skill_is_active(skill_name, skill_cfg, project_skills):
            repo = skill_cfg.get("repo")
            if repo:
                override_commit = project_skills.get(skill_name, {}).get("pinned_commit")
                default_commit = repos.get(repo, {}).get("pinned_commit", "")
                active_repos[repo] = override_commit or default_commit
            
    # agent-meta-scout implicitly requires awesome-claude-code (unless disabled via enabled: false)
    # Project can override: external-skills.awesome-claude-code.enabled: false
    if active_set is None:
        from .active_set import compute_active_set
        active_set = compute_active_set(config, agent_meta_root, project_root, warn_sink=[])
    listed_roles = active_set.raw_roles or ()
    scout_active = "agent-meta-scout" in listed_roles and active_set.has("agent-meta-scout")
    acc_cfg = repos.get("awesome-claude-code", {})
    acc_project_override = project_skills.get("awesome-claude-code", {})
    if (
        acc_cfg.get("enabled", True)
        and acc_project_override.get("enabled", True)
        and scout_active
    ):
        active_repos["awesome-claude-code"] = acc_cfg.get("pinned_commit", "")
        
    # Ensure all active repos are present locally
    if not dry_run:
        for repo_name, pinned_commit in active_repos.items():
            if repo_name and repo_name in repos:
                ensure_skill_repo(agent_meta_root, project_root, repo_name, repos[repo_name],
                                  pinned_commit, log, dry_run=dry_run)

    wrapper_path = agent_meta_root / AGENTS_DIR / EXTERNAL_DIR / SKILL_WRAPPER
    if not wrapper_path.exists():
        log.warning(f"Skill wrapper template not found: {wrapper_path}")
        return

    wrapper_template = wrapper_path.read_text(encoding="utf-8")

    for skill_name, skill_cfg in skills.items():
        role = skill_cfg.get('role', skill_name)
        role_label = f"{agents_dir_rel}/{role}.md"

        if not _skill_is_active(skill_name, skill_cfg, project_skills):
            log.note(role_label, f"skill '{skill_name}' is not active — skipping")
            _remove_inactive_skill(
                project_root, agents_dir_rel, skills_dir_rel, skill_name, skill_cfg,
                skill_name in previously_managed, hashes, log, dry_run)
            continue

        agent_target = safe_path(agents_dir, f"{role}.md")
        skill_target_dir = safe_path(skills_dir, skill_name)
        # A skill skipped below keeps its entry, but never gains one: the index
        # must not claim files this sync did not write (#1742).
        if skill_name in previously_managed:
            now_managed.add(skill_name)

        repo_key   = skill_cfg.get("repo", "")
        repo_cfg   = repos.get(repo_key, {})
        local_path = repo_cfg.get("local_path", f"external/{repo_key}")
        source_rel    = skill_cfg.get("source", "")
        entry_file    = skill_cfg.get("entry", "SKILL.md")
        display_name  = skill_cfg.get("name", skill_name)
        description   = skill_cfg.get("description", "")
        additional    = skill_cfg.get("additional_files", [])

        is_project_admin = agent_meta_root != project_root
        if is_project_admin:
            repo_dir = project_root / local_path
            commit_root = project_root
        else:
            repo_dir = agent_meta_root / local_path
            commit_root = agent_meta_root
        try:
            skill_source_dir = safe_path(repo_dir, str(source_rel))
            entry_path = safe_path(skill_source_dir, str(entry_file))
            entry_target = safe_path(skill_target_dir, str(entry_file))
        except ValueError as exc:
            log.warning(
                f"Skill '{skill_name}': unsafe source/entry path — skipped: {exc}"
            )
            continue
        commit = get_skill_commit(commit_root, local_path)

        # Ensure repo directory is valid
        if not repo_dir.exists() or not any(repo_dir.iterdir()):
            log.warning(f"Dynamic skill repo '{local_path}' is missing or empty.")
            continue

        if not entry_path.exists():
            log.warning(f"Skill entry not found: {entry_path}")
            continue

        # Canonical paths in the target project (provider-specific)
        skill_base_path  = f"{skills_dir_rel}/{skill_name}"
        skill_entry_path = f"{skill_base_path}/{entry_file}"

        # Build skill-specific variables (extend project variables)
        skill_vars = dict(variables)
        skill_vars["SKILL_NAME"]          = skill_name
        skill_vars["SKILL_NAME_DISPLAY"]  = display_name
        skill_vars["SKILL_ROLE"]          = role
        skill_vars["SKILL_DESCRIPTION"]   = description
        skill_vars["SKILL_COMMIT"]        = commit
        skill_vars["SKILL_ENTRY_PATH"]    = skill_entry_path
        skill_vars["SKILL_BASE_PATH"]     = skill_base_path
        skill_vars["SKILL_ADDITIONAL_FILES_SECTION"] = build_additional_files_section(
            skill_name, additional, skill_base_path
        )

        # Generate thin wrapper agent (no inline skill content)
        agent_content = substitute(wrapper_template, skill_vars,
                                   f"0-external/{skill_name}", log)

        agent_target = safe_path(agents_dir, f"{role}.md")

        # Apply provider-specific transformations (Opencode, Continue, etc.)
        from .provider_transform import transform_agent_content_for_provider
        agent_content = transform_agent_content_for_provider(
            content=agent_content,
            provider=provider,
            role=role,
            name=role,
            description=description,
            generated_from=f"0-external/{skill_name}@{commit}",
            config=config,
            agent_meta_root=agent_meta_root,
            project_root=project_root,
            target_path=agent_target,
            provider_config=provider_config,
            log=log,
            provider_capabilities=provider_capabilities,
        )
        # Route every external-skill write through write_checked/is_unchanged
        # so a byte-identical artifact is a no-op (log.skip) rather than an
        # unconditional WRITE/COPY action. Without this, `sync.py --check`
        # reported drift forever on a converged tree with an active external
        # skill (issue #802).
        #
        # allow_secrets=True: external-skill content is THIRD-PARTY. The raw
        # write_text this replaced never scanned it, so a foreign SKILL.md or
        # additional_file containing a secret-looking line must only warn
        # (never raise SyncError and break an otherwise-working sync) — same
        # non-blocking semantics as the pre-write_checked path (review F3).
        rel_agent = str(agent_target.relative_to(project_root))
        if write_checked(agent_target, agent_content, log, f"0-external/{skill_name}",
                         dry_run=dry_run, allow_secrets=True):
            log.action("WRITE", rel_agent, f"0-external/{skill_name}@{commit}")
        else:
            log.note_unchanged(rel_agent)


        skill_target_dir = safe_path(skills_dir, skill_name)


        entry_content = entry_path.read_text(encoding="utf-8")
        entry_content = normalize_skill_paths(entry_content, skill_base_path)
        rel_entry = str(entry_target.relative_to(project_root))
        entry_src_label = f"{local_path}/{source_rel}/{entry_file}"
        if write_checked(entry_target, entry_content, log, entry_src_label,
                         dry_run=dry_run, allow_secrets=True):
            log.action("COPY", rel_entry, entry_src_label)
        else:
            log.note_unchanged(rel_entry)
        now_managed.add(skill_name)

        for af in additional:
            try:
                af_source = safe_path(skill_source_dir, str(af))
                af_target = safe_path(skill_target_dir, str(af))
            except ValueError as exc:
                log.warning(
                    f"Skill '{skill_name}': unsafe additional_file {af!r} — "
                    f"skipped: {exc}"
                )
                continue
            if not af_source.exists():
                log.warning(f"additional_file not found: {af_source}")
                continue
            af_content = af_source.read_text(encoding="utf-8")
            rel_af = str(af_target.relative_to(project_root))
            af_src_label = f"{local_path}/{source_rel}/{af}"
            if write_checked(af_target, af_content, log, af_src_label,
                             dry_run=dry_run, allow_secrets=True):
                log.action("COPY", rel_af, af_src_label)
            else:
                log.note_unchanged(rel_af)

    _write_skills_managed_index(skills_dir, now_managed, dry_run, universe=set(skills.keys()))

    # Deinit repos that are no longer needed by any active skill
    is_project_admin = agent_meta_root != project_root
    all_skill_repos: set[str] = set()
    active_skill_repos: set[str] = set()
    pins = {name: repo_cfg.get("pinned_commit", "") for name, repo_cfg in repos.items()}
    for skill_name, skill_cfg in skills.items():
        repo = skill_cfg.get("repo")
        if repo:
            all_skill_repos.add(repo)
            override_commit = project_skills.get(skill_name, {}).get("pinned_commit")
            if override_commit:
                pins[repo] = override_commit
            if _skill_is_active(skill_name, skill_cfg, project_skills):
                active_skill_repos.add(repo)

    inactive_repos = all_skill_repos - active_skill_repos
    if not dry_run:
        for repo_name in inactive_repos:
            repo_cfg = repos.get(repo_name, {})
            local_path = repo_cfg.get("local_path", f"external/{repo_name}")
            deinit_skill_repo(agent_meta_root, project_root, local_path, log, dry_run,
                              is_submodule=is_project_admin, pinned_commit=pins.get(repo_name, ""))

    # awesome-claude-code is a reference-data repo (no skill entries), only needed by agent-meta-scout
    if not dry_run and "awesome-claude-code" in repos and (
        not acc_cfg.get("enabled", True) or not scout_active
    ):
        acc_local = acc_cfg.get("local_path", "external/awesome-claude-code")
        deinit_skill_repo(agent_meta_root, project_root, acc_local, log, dry_run,
                          is_submodule=is_project_admin,
                          pinned_commit=acc_cfg.get("pinned_commit", ""))

