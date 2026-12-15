"""Regression tests for issue #1591 finding 2: symlink at the sink root.

The repo-containment verdict resolves the tmp-sink root with ``realpath``.
When ``<root>/.tmp`` is a symlink pointing outside the repository, an ``ALLOW``
via the sink gate used to bypass the root containment check.  The sink root
must itself stay inside the repository root.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.timeouts import SCRIPT_TIMEOUT

_REPO_ROOT = Path(__file__).resolve().parent.parent
_PATH_MODULE = _REPO_ROOT / "hooks" / "1-generic" / "lib" / "hook_containment_path.py"
_HOOK_SCRIPT = _REPO_ROOT / "hooks" / "1-generic" / "repo-containment.sh"
_BASH = shutil.which("bash") or "bash"


def _load_path_module():
    spec = importlib.util.spec_from_file_location("hook_containment_path_1591", _PATH_MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_cli(root: Path, sink_enabled: bool, sink_path: str, raw: str) -> str:
    result = subprocess.run(
        [
            sys.executable,
            str(_PATH_MODULE),
            str(root),
            str(root),
            "1" if sink_enabled else "0",
            sink_path,
            raw,
            "null",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=SCRIPT_TIMEOUT,
    )
    return result.stdout.strip()


def _run_hook(root: Path, file_path: Path) -> subprocess.CompletedProcess:
    payload = {
        "tool_name": "Write",
        "tool_input": {"file_path": str(file_path)},
        "cwd": str(root),
    }
    env = dict(os.environ)
    env.pop("AM_ALLOW_PROTECTED_WRITE", None)
    return subprocess.run(
        [_BASH, str(_HOOK_SCRIPT)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=str(root.parent),
        env=env,
        timeout=SCRIPT_TIMEOUT,
    )


def _project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    meta = root / ".meta-config"
    meta.mkdir(parents=True)
    (meta / "project.yaml").write_text(
        "repo_containment:\n"
        "  enabled: true\n"
        "  tmp-sink:\n"
        "    enabled: true\n"
        "    path: \".tmp\"\n",
        encoding="utf-8",
    )
    return root


def _symlink_dir(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")


def test_sink_root_symlink_outside_root_is_blocked(tmp_path):
    root = _project(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    _symlink_dir(root / ".tmp", outside)
    target = root / ".tmp" / "escape.txt"

    mod = _load_path_module()
    verdict = mod.path_verdict(str(root), str(root), True, ".tmp", str(target))
    assert verdict == "BLOCK"
    assert _run_cli(root, True, ".tmp", str(target)) == "BLOCK"

    result = _run_hook(root, target)
    assert result.returncode == 2, result.stderr
    assert "outside the repository root" in result.stderr


def test_sink_root_symlink_escape_with_traversal_target_is_blocked(tmp_path):
    root = _project(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    _symlink_dir(root / ".tmp", outside)
    target = str(root / ".tmp" / ".." / "outside" / "escape.txt")

    mod = _load_path_module()
    assert mod.path_verdict(str(root), str(root), True, ".tmp", target) == "BLOCK"
    assert _run_cli(root, True, ".tmp", target) == "BLOCK"


def test_sink_root_real_directory_inside_root_is_allowed(tmp_path):
    root = _project(tmp_path)
    (root / ".tmp").mkdir()
    target = root / ".tmp" / "artifact.txt"

    mod = _load_path_module()
    assert mod.path_verdict(str(root), str(root), True, ".tmp", str(target)) == "ALLOW"
    assert _run_cli(root, True, ".tmp", str(target)) == "ALLOW"

    result = _run_hook(root, target)
    assert result.returncode == 0, result.stderr


def test_sink_root_real_directory_new_file_is_allowed(tmp_path):
    root = _project(tmp_path)
    (root / ".tmp").mkdir()
    target = root / ".tmp" / "nested" / "new-file.txt"

    mod = _load_path_module()
    assert mod.path_verdict(str(root), str(root), True, ".tmp", str(target)) == "ALLOW"
    assert _run_cli(root, True, ".tmp", str(target)) == "ALLOW"


def test_absolute_sink_outside_root_is_not_allowlisted(tmp_path):
    root = _project(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / ".tmp").mkdir()
    target = outside / "escape.txt"

    mod = _load_path_module()
    verdict = mod.path_verdict(str(root), str(root), True, str(outside), str(target))
    assert verdict == "BLOCK"
    assert _run_cli(root, True, str(outside), str(target)) == "BLOCK"
