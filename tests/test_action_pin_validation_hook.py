"""Behavioural tests for the action-pin-validation release gate (#1594).

The gate verified action pins with an unencoded ref in the api path and reported
*every* ``gh`` failure as a missing pin. These tests drive the real script
against a stub ``gh`` and assert what actually reached the api and how a
transport error is worded.

Run: python -m pytest tests/test_action_pin_validation_hook.py -v
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.timeouts import SCRIPT_TIMEOUT

_REPO_ROOT = Path(__file__).resolve().parent.parent
_GATE = (
    _REPO_ROOT / "hooks" / "1-generic" / "release-gates" / "action-pin-validation.sh"
)
_BASH = shutil.which("bash") or "bash"

pytestmark = pytest.mark.skipif(
    sys.platform not in ("linux", "darwin"), reason="requires bash"
)


def _env(**extra: str) -> dict:
    env = dict(os.environ)
    for key in ("AM_PROJECT_DIR", "PRE_RELEASE_GATE_ENABLED", "PROJECT_ROOT"):
        env.pop(key, None)
    env.update(extra)
    return env


def _project(tmp_path: Path, workflow_body: str) -> Path:
    root = tmp_path / "project"
    workflows = root / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "ci.yml").write_text(
        "jobs:\n  a:\n    steps:\n" + workflow_body, encoding="utf-8"
    )
    return root


def _stub_gh(tmp_path: Path, body: str) -> tuple[Path, Path]:
    """A fake ``gh``; ``$GH_LOG`` records every api call (path only)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "gh.log"
    gh = bin_dir / "gh"
    gh.write_text(
        "#!/bin/sh\n"
        'printf "%s\\n" "$*" >> "$GH_LOG"\n'
        '[ "$1" = auth ] && exit 0\n'
        + body,
        encoding="utf-8",
    )
    gh.chmod(0o755)
    return bin_dir, log


def _run(root: Path, bin_dir: Path, log: Path, extra_env: dict | None = None):
    env = _env(
        PATH=f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
        GH_LOG=str(log),
        PRE_RELEASE_GATE_ENABLED="true",
        PROJECT_ROOT=str(root),
        **(extra_env or {}),
    )
    result = subprocess.run(
        [_BASH, str(_GATE)],
        capture_output=True, text=True, cwd=str(root), env=env,
        timeout=SCRIPT_TIMEOUT,
    )
    return result


def _api_paths(log: Path) -> list[str]:
    if not log.exists():
        return []
    return [
        line[len("api "):]
        for line in log.read_text(encoding="utf-8").splitlines()
        if line.startswith("api ")
    ]


def test_ref_is_percent_encoded_in_the_api_path(tmp_path):
    """A tag with '+' or a branch ref with '/' must be sent as one segment."""
    root = _project(
        tmp_path,
        "      - uses: acme/plus@v1.2.3+meta\n"
        "      - uses: acme/slash@feat/x\n",
    )
    bin_dir, log = _stub_gh(tmp_path, "exit 0\n")

    result = _run(root, bin_dir, log)

    assert result.returncode == 0, result.stdout + result.stderr
    paths = _api_paths(log)
    assert "repos/acme/plus/git/ref/tags/v1.2.3%2Bmeta" in paths
    assert "repos/acme/slash/git/ref/tags/feat%2Fx" in paths
    # Neither ref may be truncated to the first character outside [A-Za-z0-9_.-].
    assert not any(p.endswith("v1.2.3") or p.endswith("feat") for p in paths)


def test_quoted_uses_line_is_verified(tmp_path):
    root = _project(tmp_path, '      - uses: "acme/quoted@v1"\n')
    bin_dir, log = _stub_gh(tmp_path, "exit 0\n")

    result = _run(root, bin_dir, log)

    assert result.returncode == 0, result.stdout + result.stderr
    assert _api_paths(log) == ["repos/acme/quoted/git/ref/tags/v1"]


def test_full_sha_pin_uses_the_commit_endpoint(tmp_path):
    sha = "a" * 40
    root = _project(tmp_path, f"      - uses: acme/sha@{sha}\n")
    bin_dir, log = _stub_gh(tmp_path, "exit 0\n")

    result = _run(root, bin_dir, log)

    assert result.returncode == 0, result.stdout + result.stderr
    assert _api_paths(log) == [f"repos/acme/sha/commits/{sha}"]


def test_missing_ref_is_reported_as_not_found(tmp_path):
    root = _project(tmp_path, "      - uses: acme/gone@v9\n")
    bin_dir, log = _stub_gh(
        tmp_path, 'echo "gh: Not Found (HTTP 404)" >&2\nexit 1\n'
    )

    result = _run(root, bin_dir, log)

    assert result.returncode == 1
    assert "acme/gone@v9 — tag not found upstream" in result.stdout
    assert "could not verify" not in result.stdout


def test_transport_error_is_unverified_not_a_missing_pin(tmp_path):
    """A 502 / rate limit must never be worded as a deleted action (#1594)."""
    root = _project(tmp_path, "      - uses: acme/flaky@v2\n")
    bin_dir, log = _stub_gh(
        tmp_path, 'echo "gh: Something went wrong (HTTP 502)" >&2\nexit 1\n'
    )

    result = _run(root, bin_dir, log)

    assert result.returncode == 1
    assert "could not verify the tag" in result.stdout
    assert "NOT a missing pin" in result.stdout
    assert "not found upstream" not in result.stdout


def test_rate_limit_is_classified_as_unverified(tmp_path):
    root = _project(tmp_path, "      - uses: acme/limited@v3\n")
    bin_dir, log = _stub_gh(
        tmp_path,
        'echo "gh: API rate limit exceeded for 1.2.3.4. (HTTP 403)" >&2\nexit 1\n',
    )

    result = _run(root, bin_dir, log)

    assert result.returncode == 1
    assert "could not verify the tag" in result.stdout
    assert "rate limit" in result.stdout


def test_a_missing_pin_still_names_only_that_pin(tmp_path):
    """Existing contract kept: the passing pin is not reported at all."""
    root = _project(
        tmp_path,
        "      - uses: acme/good@v1\n"
        "      - uses: acme/gone@v9\n",
    )
    bin_dir, log = _stub_gh(
        tmp_path,
        'case "$2" in *acme/good/*) exit 0 ;; esac\n'
        'echo "gh: Not Found (HTTP 404)" >&2\n'
        "exit 1\n",
    )

    result = _run(root, bin_dir, log)

    assert result.returncode == 1
    assert "acme/gone@v9" in result.stdout
    assert "acme/good" not in result.stdout
