"""Configurable secret-scan modes for the commit path (issue #1482).

The scanner itself lives in ``lib/secrets.py`` (patterns + ``scan_for_secrets``)
and is exposed by ``sync.py --scan-staged``. Until #1482 nothing ever invoked
it, while the rendered ``AUTO_COMMIT_BLOCK`` prose claimed a scan would block
the commit. This module makes the behaviour explicit and actually wires it:

    commit -- sync installs a managed ``pre-commit`` Git hook that runs
              ``sync.py --scan-staged``; a finding aborts the commit.
    manual -- nothing automatic; the rendered prose and the docs name
              ``python3 scripts/sync.py --scan-staged``.
    off    -- neither; the prose states that no scan runs.

Configuration (``.meta-config/project.yaml``)::

    auto_commit:
      secret_scan_mode: commit   # commit | manual | off (default: manual)
      secret_scan: true          # deprecated alias: true -> commit, false -> off

Precedence: an explicit ``secret_scan_mode`` wins; otherwise the legacy
boolean is mapped; otherwise the default ``manual`` applies. Everything here is
stdlib-only and never raises on malformed input -- ``--validate`` reports the
problem, the sync path degrades to the default.

The hook is a Convention boundary, not a Security boundary: ``git commit
--no-verify`` (or ``AGENT_META_SECRET_SCAN_SKIP=1``) bypasses it, exactly like
every other Git hook.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
from pathlib import Path
from typing import Mapping, Optional

SECRET_SCAN_MODES = ("commit", "manual", "off")
DEFAULT_SECRET_SCAN_MODE = "manual"

#: Marker comment that identifies a hook file as agent-meta managed. Only a
#: file carrying it is ever overwritten or removed; a foreign pre-commit hook
#: is never touched (issue #1482, AC5).
HOOK_MARKER = "# agent-meta:secret-scan"

#: The documented manual command (AC9).
SCAN_COMMAND = "python3 scripts/sync.py --scan-staged"


def scan_command(agent_meta_root: Optional[Path] = None, project_root: Optional[Path] = None) -> str:
    """Return the documented manual scan command for this checkout.

    Framework/self-host (agent-meta IS the project) uses ``scripts/sync.py``.
    A consumer project (agent-meta as submodule/checkout under .agent-meta) uses
    ``.agent-meta/scripts/sync.py``.
    """
    if agent_meta_root is not None and project_root is not None:
        try:
            am = Path(agent_meta_root).resolve()
            pr = Path(project_root).resolve()
            if am != pr:
                rel = am.relative_to(pr)
                return f"python3 {rel.as_posix()}/scripts/sync.py --scan-staged"
        except (OSError, ValueError):
            # agent-meta root is outside the project root; keep the stable
            # consumer default the issue specifies.
            return "python3 .agent-meta/scripts/sync.py --scan-staged"
    return SCAN_COMMAND


def sync_command(agent_meta_root: Optional[Path] = None, project_root: Optional[Path] = None) -> str:
    """Return the full-sync command for this checkout (installs the hook).

    Same checkout resolution as :func:`scan_command`, without ``--scan-staged``.
    """
    return scan_command(agent_meta_root, project_root).removesuffix(" --scan-staged")

_MODES_SET = frozenset(SECRET_SCAN_MODES)


def _ac_block(config: Optional[Mapping]) -> Mapping:
    if not isinstance(config, Mapping):
        return {}
    block = config.get("auto_commit")
    return block if isinstance(block, Mapping) else {}


def resolve_secret_scan_mode(config: Optional[Mapping]) -> tuple[str, str]:
    """Return ``(mode, source)`` for the project config.

    ``source`` is ``"explicit"`` (``secret_scan_mode`` set), ``"legacy"``
    (only the deprecated boolean is set) or ``"default"``. An invalid explicit
    value is returned as-is (an empty string when it is not a string) so the
    validator can name it; callers that need a safe value use
    :func:`normalized_mode`.
    """
    ac = _ac_block(config)
    explicit = ac.get("secret_scan_mode")
    if explicit is not None:
        return (explicit if isinstance(explicit, str) else ""), "explicit"
    legacy = ac.get("secret_scan")
    if isinstance(legacy, bool):
        return ("commit" if legacy else "off"), "legacy"
    return DEFAULT_SECRET_SCAN_MODE, "default"


def resolve_resolved_mode(resolved: Optional[Mapping]) -> str:
    """Mode from an already-resolved auto_commit dict (render path).

    Accepts ``secret_scan_mode``, falls back to the legacy ``secret_scan``
    boolean and finally to the default. Never returns an invalid value.
    """
    if isinstance(resolved, Mapping):
        explicit = resolved.get("secret_scan_mode")
        if isinstance(explicit, str) and explicit in _MODES_SET:
            return explicit
        legacy = resolved.get("secret_scan")
        if isinstance(legacy, bool):
            return "commit" if legacy else "off"
    return DEFAULT_SECRET_SCAN_MODE


def normalized_mode(mode: object) -> str:
    """Return ``mode`` when valid, otherwise the documented default."""
    return mode if isinstance(mode, str) and mode in _MODES_SET else DEFAULT_SECRET_SCAN_MODE


def scanner_reachable(agent_meta_root: Path) -> tuple[bool, str]:
    """Return ``(reachable, reason)`` for the in-repo scanner (AC6).

    Checks that ``scripts/lib/secrets.py`` exists, imports, defines a non-empty
    pattern list and exposes ``scan_for_secrets``. The module is loaded by path
    (never via ``sys.path`` mutation) so the probe cannot shadow a real import.
    """
    module_path = Path(agent_meta_root) / "scripts" / "lib" / "secrets.py"
    if not module_path.is_file():
        return False, f"{module_path} is missing"
    try:
        spec = importlib.util.spec_from_file_location(
            "_agent_meta_secret_probe", module_path)
        if spec is None or spec.loader is None:
            return False, "secrets.py is not loadable"
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001 - probe must never raise
        return False, f"import failed: {type(exc).__name__}: {exc}"
    patterns = getattr(module, "_SECRET_PATTERNS", None)
    if not patterns:
        return False, "secrets.py defines no patterns"
    if not callable(getattr(module, "scan_for_secrets", None)):
        return False, "secrets.py has no scan_for_secrets()"
    return True, ""


def secret_scan_violations(
    config: Optional[Mapping], agent_meta_root: Optional[Path] = None,
) -> list[str]:
    """Hard (ERROR) violations of the secret-scan configuration.

    ``agent_meta_root`` is optional so callers without a checkout (pure config
    checks) can still validate the enum.
    """
    ac = _ac_block(config)
    if not ac:
        return []
    violations: list[str] = []
    explicit = ac.get("secret_scan_mode")
    if explicit is not None and explicit not in _MODES_SET:
        violations.append(
            f"auto_commit.secret_scan_mode '{explicit}' is not one of commit|manual|off")
    mode = normalized_mode(resolve_secret_scan_mode(config)[0])
    if mode == "commit" and agent_meta_root is not None:
        reachable, reason = scanner_reachable(agent_meta_root)
        if not reachable:
            violations.append(
                "auto_commit.secret_scan_mode 'commit' cannot reach the secret "
                f"scanner: {reason}")
    return violations


def secret_scan_warnings(
    config: Optional[Mapping], project_root: Optional[Path] = None,
    agent_meta_root: Optional[Path] = None,
) -> list[str]:
    """Soft (WARNING) findings: legacy usage and an unwired commit gate."""
    ac = _ac_block(config)
    if not ac:
        return []
    warnings: list[str] = []
    has_explicit = "secret_scan_mode" in ac
    has_legacy = "secret_scan" in ac
    if has_legacy and not has_explicit:
        mapped = "commit" if ac.get("secret_scan") is True else "off"
        warnings.append(
            "auto_commit.secret_scan is deprecated; set auto_commit.secret_scan_mode "
            f"explicitly (legacy {ac.get('secret_scan')!r} currently maps to '{mapped}')")
    elif has_legacy and has_explicit:
        warnings.append(
            "auto_commit.secret_scan is deprecated and ignored because "
            "auto_commit.secret_scan_mode is set; remove the legacy key")
    mode = normalized_mode(resolve_secret_scan_mode(config)[0])
    if mode != "commit" or project_root is None:
        return warnings
    command = scan_command(agent_meta_root, project_root)
    scope = repo_scope(project_root)
    install_cmd = sync_command(agent_meta_root, project_root)
    if scope in ("nested", "shared-hooks"):
        reason = ("the project root is not the root of its Git repository"
                  if scope == "nested"
                  else "core.hooksPath points outside this repository")
        warnings.append(
            "auto_commit.secret_scan_mode 'commit' but no pre-commit hook is "
            f"managed here: {reason}; fix: add `{command}` to the parent/"
            "shared pre-commit hook manually or set "
            "auto_commit.secret_scan_mode: off")
        return warnings
    state = hook_state(project_root)
    if state == "no-repo":
        return warnings
    if state == "missing":
        warnings.append(
            "auto_commit.secret_scan_mode 'commit' but no managed pre-commit hook "
            f"is installed in this checkout; fix: run `{install_cmd}` to install "
            f"it (or add `{command}` to your own hook)")
    elif state == "foreign":
        warnings.append(
            "auto_commit.secret_scan_mode 'commit' but the checkout has a foreign "
            "pre-commit hook; agent-meta does not overwrite it, so the scan gate "
            f"is not wired -- fix: add `{command}` to that hook (or set "
            "auto_commit.secret_scan_mode: off)")
    elif state == "unreadable":
        warnings.append(
            "auto_commit.secret_scan_mode 'commit' but the pre-commit hook cannot "
            "be read; agent-meta does not overwrite it, so the scan gate is not "
            f"wired -- fix: make the hook readable and add `{command}` to it (or "
            "set auto_commit.secret_scan_mode: off)")
    return warnings


# --------------------------------------------------------------------------- #
# Hook management                                                             #
# --------------------------------------------------------------------------- #

def _git(project_root: Path, *args: str) -> subprocess.CompletedProcess:
    # An inherited GIT_DIR (e.g. inside a hook) would answer for another repo.
    env = {k: v for k, v in os.environ.items()
           if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR")}
    return subprocess.run(
        ["git", *args],
        cwd=str(project_root),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
    )


def _inspect_repo(project_root: Optional[Path]) -> tuple[str, Optional[Path]]:
    """``(scope, hooks_dir)``; ``hooks_dir`` is set only for scope ``root``."""
    if project_root is None:
        return "no-repo", None
    root = Path(project_root)
    try:
        result = _git(root, "rev-parse", "--show-toplevel",
                      "--git-common-dir", "--git-path", "hooks")
        lines = result.stdout.splitlines()
        if result.returncode != 0 or len(lines) != 3 or not all(lines):
            return "no-repo", None
        # Git prints paths relative to the cwd; joining keeps absolute ones.
        toplevel, common, hooks = (root / line for line in lines)
        if toplevel.resolve() != root.resolve():
            return "nested", None
        real_hooks = hooks.resolve()
        if not any(real_hooks.is_relative_to(base.resolve())
                   for base in (toplevel, common)):
            return "shared-hooks", None
    except (OSError, subprocess.SubprocessError):
        return "no-repo", None
    return "root", hooks


def repo_scope(project_root: Optional[Path]) -> str:
    """Return ``root`` | ``nested`` | ``shared-hooks`` | ``no-repo`` (#1741).

    Only ``root`` owns its ``pre-commit`` hook: a nested project would edit the
    parent repository's hook, an external ``core.hooksPath`` a shared one.
    """
    return _inspect_repo(project_root)[0]


def is_linked_worktree(project_root: Optional[Path]) -> bool:
    """True when *project_root* is a linked Git worktree (not the main checkout).

    Linked worktrees share the hooks directory of the main checkout, so
    destructive hook actions must not run from them (issue #1746).
    """
    if project_root is None:
        return False
    root = Path(project_root)
    try:
        result = _git(root, "rev-parse", "--git-dir", "--git-common-dir")
        lines = result.stdout.splitlines()
        if result.returncode != 0 or len(lines) != 2 or not all(lines):
            return False
        git_dir, common_dir = ((root / line).resolve() for line in lines)
        return git_dir != common_dir
    except (OSError, subprocess.SubprocessError):
        return False


def hook_target(project_root: Optional[Path]) -> Optional[Path]:
    """Absolute path of the repository's ``pre-commit`` hook, else ``None``.

    ``None`` unless :func:`repo_scope` is ``root``. ``--git-path hooks`` makes
    linked worktrees resolve the shared hooks directory exactly like Git does.
    """
    hooks = _inspect_repo(project_root)[1]
    return None if hooks is None else hooks / "pre-commit"


def hook_state(project_root: Optional[Path]) -> str:
    """Return ``ours`` | ``foreign`` | ``unreadable`` | ``missing`` | ``no-repo``."""
    target = hook_target(project_root)
    if target is None:
        return "no-repo"
    # Never classify or read through a symlinked hook: the target may live
    # outside this repository (issue #1745). Broken symlinks count too.
    if target.is_symlink():
        return "foreign"
    if not target.exists():
        return "missing"
    try:
        text = target.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "unreadable"
    return "ours" if _has_hook_marker(text) else "foreign"


def _has_hook_marker(text: str) -> bool:
    """True when a line is the managed-hook marker comment itself.

    The marker must stand alone or be followed by whitespace on its own
    comment line — a foreign hook that merely mentions the marker inside a
    command or a longer comment is not classified as ours.
    """
    marker_len = len(HOOK_MARKER)
    for line in text.splitlines():
        stripped = line.strip()
        if stripped == HOOK_MARKER:
            return True
        if stripped.startswith(HOOK_MARKER):
            rest = stripped[marker_len:]
            if rest and rest[0].isspace():
                return True
    return False


def _sh_quote(value: object) -> str:
    """Single-quote a value for POSIX sh (embedded single quotes escaped)."""
    return "'" + str(value).replace("'", "'\\''") + "'"


def _external_sync_candidate(
    agent_meta_root: Path, project_root: Optional[Path]
) -> Optional[Path]:
    """Absolute ``sync.py`` path, but only for a genuinely external install.

    An absolute path *inside* ``project_root`` is always shadowed by the first
    checkout-relative candidate (``$ROOT/scripts/sync.py``) and only creates a
    bug: linked worktrees share ``.git/hooks``, so embedding one worktree's
    absolute path makes commits in every other checkout execute that
    worktree's code (issue #1482 follow-up). Such paths are omitted entirely.
    """
    candidate = Path(agent_meta_root) / "scripts" / "sync.py"
    if project_root is None:
        return None
    try:
        candidate.resolve().relative_to(Path(project_root).resolve())
    except (OSError, ValueError):
        return candidate
    return None


def _hook_body(
    agent_meta_root: Path,
    python_executable: str,
    project_root: Optional[Path] = None,
) -> str:
    candidates = [
        '"$ROOT/scripts/sync.py"',
        '"$ROOT/.agent-meta/scripts/sync.py"',
        '"$ROOT/external/agent-meta/scripts/sync.py"',
    ]
    external = _external_sync_candidate(agent_meta_root, project_root)
    if external is not None:
        candidates.append(_sh_quote(external))
    return (
        "#!/bin/sh\n"
        f"{HOOK_MARKER} (managed by scripts/sync.py, issue #1482)\n"
        "# Generated file -- do not edit. Re-run a sync to refresh it; switch\n"
        "# auto_commit.secret_scan_mode to manual|off and sync again to remove it.\n"
        "# Bypass (not recommended): git commit --no-verify or\n"
        "# AGENT_META_SECRET_SCAN_SKIP=1 -- both are Convention boundaries only.\n"
        "set -u\n"
        '[ "${AGENT_META_SECRET_SCAN_SKIP:-0}" = "1" ] && exit 0\n'
        'ROOT=$(git rev-parse --show-toplevel 2>/dev/null)\n'
        'if [ -z "$ROOT" ]; then\n'
        '  echo "secret-scan: cannot resolve git repository root; commit blocked" >&2\n'
        "  exit 1\n"
        "fi\n"
        f"PY={_sh_quote(python_executable)}\n"
        'if [ ! -x "$PY" ]; then PY=$(command -v python3 2>/dev/null || true); fi\n'
        'if [ -z "$PY" ]; then\n'
        '  echo "secret-scan: no python3 interpreter; commit blocked (run sync.py)" >&2\n'
        "  exit 1\n"
        "fi\n"
        f"for SYNC in {' '.join(candidates)}; do\n"
        '  if [ -f "$SYNC" ]; then\n'
        '    "$PY" "$SYNC" --scan-staged\n'
        "    exit $?\n"
        "  fi\n"
        "done\n"
        'echo "secret-scan: scanner not found; commit blocked '
        "(re-run sync.py or set auto_commit.secret_scan_mode: off)\" >&2\n"
        "exit 1\n"
    )


def install_commit_hook(
    project_root: Optional[Path],
    agent_meta_root: Path,
    mode: object,
    python_executable: str,
    *,
    dry_run: bool = False,
) -> str:
    """Install, refresh or remove the managed ``pre-commit`` hook.

    Returns ``installed`` | ``unchanged`` | ``removed`` | ``foreign-kept`` |
    ``skipped`` | ``skipped-symlink`` | ``skipped-shared-worktree``. A foreign,
    unreadable or symlinked hook is never overwritten or removed. A linked
    worktree never removes the shared hook (issue #1746).
    """
    normalized = normalized_mode(mode)
    target = hook_target(project_root)
    if target is None:
        return "skipped"
    # Never write through a symlink: it may point outside the hooks dir and
    # target.write_text()/unlink() would follow it (issue #1745).
    if target.is_symlink():
        return "skipped-symlink"
    state = hook_state(project_root)

    if normalized == "commit":
        if state in ("foreign", "unreadable"):
            return "foreign-kept"
        body = _hook_body(
            Path(agent_meta_root), python_executable, Path(project_root)
        )
        current: Optional[str] = None
        if target.exists():
            try:
                current = target.read_text(encoding="utf-8", errors="replace")
            except OSError:
                current = None
        if current == body:
            _ensure_executable(target, dry_run)
            return "unchanged"
        if not dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, encoding="utf-8")
            _ensure_executable(target, dry_run)
        return "installed"

    if state == "ours":
        if is_linked_worktree(project_root):
            return "skipped-shared-worktree"
        if not dry_run:
            try:
                target.unlink()
            except OSError:
                return "skipped"
        return "removed"
    return "skipped"


def _ensure_executable(target: Path, dry_run: bool) -> None:
    if dry_run:
        return
    try:
        mode = target.stat().st_mode
        if not mode & 0o111:
            os.chmod(target, mode | 0o755)
    except OSError:
        pass


def render_scan_instruction(mode: object, authority: str, command: str = SCAN_COMMAND) -> str:
    """One prose line describing the configured scan mode for ``authority``."""
    normalized = normalized_mode(mode)
    if normalized == "off":
        return (
            "Secret scanning is disabled for this project "
            "(`auto_commit.secret_scan_mode: off`); no scan runs before commits."
        )
    if normalized == "commit":
        if authority == "delegate":
            return (
                "Secret scanning is enforced on the commit path: a generated "
                f"`pre-commit` hook runs `{command}` against the staged changes; "
                "a finding aborts the commit -- do not advise `git commit --no-verify`."
            )
        if authority == "notify":
            return (
                "Secret scanning is enforced on the caller/orchestrator's commit path "
                f"through the project's `pre-commit` hook (`{command}`); a finding "
                "aborts the commit."
            )
        return (
            "Secret scanning is enforced on the commit path: a generated `pre-commit` "
            f"hook runs `{command}` against your staged changes and aborts on a "
            "finding -- do not use `git commit --no-verify`."
        )
    # manual
    if authority == "delegate":
        return (
            f"Before delegating the commit, run `{command}` against the staged "
            "changes; a finding blocks the commit -- report it and ask for manual "
            "intervention instead of delegating anyway."
        )
    if authority == "notify":
        return (
            "Before the reported message is committed, the caller/orchestrator must "
            f"run `{command}` against the reported files; a finding blocks the "
            "commit -- report it and ask for manual intervention."
        )
    return (
        f"Before committing, run `{command}` against your staged changes; a "
        "finding means do not commit -- report it and ask for manual intervention."
    )
