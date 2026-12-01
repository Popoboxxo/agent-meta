"""Provider hook-config consistency (#1417, Spec IC-1417) and adapter header (#1416 9f).

AC-1417-2: every provider with ``has_hooks: true`` carries a ``hook_protocol``
           or a ``hooks_unmirrored_reason`` (a path reservation is never silent).
AC-1417-3: a Mammouth sync creates no ``.mammouth/hooks`` directory.
AC-1416-5: antigravity-json-adapter.sh -- exit 2 -> ``{"decision":"deny"}``,
           exit 0 -> empty stdout, never ``allow``/``auto_approve``; the header
           lists the current Antigravity decision values with a date.

Run: python -m pytest tests/test_provider_hooks_consistency.py -v
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SYNC = _REPO_ROOT / "scripts" / "sync.py"
_PROVIDERS_CONFIG = _REPO_ROOT / "config" / "ai-providers.yaml"
_ADAPTER = _REPO_ROOT / "hooks" / "1-generic" / "antigravity-json-adapter.sh"
_DECISIONS = ("allow", "auto_approve", "deny", "ask", "force_ask", "deny_unless_prior_grant")


def _providers() -> dict:
    with _PROVIDERS_CONFIG.open(encoding="utf-8") as f:
        return yaml.safe_load(f)["providers"]


def test_has_hooks_true_requires_protocol_or_unmirrored_reason():
    offenders = [
        name for name, pc in _providers().items()
        if pc.get("has_hooks") is True
        and not pc.get("hook_protocol")
        and not str(pc.get("hooks_unmirrored_reason") or "").strip()
    ]
    assert offenders == [], f"has_hooks: true without hook_protocol/hooks_unmirrored_reason: {offenders}"


def test_unmirrored_reason_only_where_no_protocol():
    both = [n for n, pc in _providers().items()
            if pc.get("hook_protocol") and pc.get("hooks_unmirrored_reason")]
    assert both == []


def test_mammouth_does_not_declare_unverified_hooks_dir():
    mammouth = _providers()["Mammouth"]
    assert mammouth.get("has_hooks") is False
    assert "hooks_dir" not in mammouth


def test_mammouth_sync_creates_no_hooks_dir(tmp_path):
    project = tmp_path / "Mammouth"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        'agent-meta-version: "2.0.0-beta.1"\n'
        "ai-providers:\n- Mammouth\n"
        "dod-preset: rapid-prototyping\n"
        "variables:\n  PROJECT_NAME: matrix\n  PROJECT_PREFIX: mx\n"
        "  AGENT_META_REPO: example/agent-meta\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    result = subprocess.run(
        [sys.executable, str(_SYNC), "--config",
         str(project / ".meta-config" / "project.yaml"), "--init"],
        cwd=project, capture_output=True, text=True, timeout=300,
    )
    assert result.returncode == 0, result.stdout[-1500:] + result.stderr[-1500:]
    assert not (project / ".mammouth" / "hooks").exists()
    assert "skipped for Mammouth — not supported" in result.stdout + result.stderr


# --- AC-1416-5 (9f): antigravity-json-adapter header + behaviour -----------

def test_adapter_header_lists_decisions_with_date():
    header = _ADAPTER.read_text(encoding="utf-8").split("set -uo pipefail", 1)[0]
    for decision in _DECISIONS:
        assert decision in header, decision
    assert re.search(r"\b20\d\d-\d\d(-\d\d)?\b", header)
    assert "decision list" in header.lower()


def _run_adapter(tmp_path: Path, target_body: str) -> subprocess.CompletedProcess:
    d = tmp_path / "agy"
    d.mkdir()
    shutil.copy(_ADAPTER, d / "antigravity-json-adapter.sh")
    (d / "target.sh").write_text(target_body, encoding="utf-8")
    payload = json.dumps({"hookEventName": "PreToolUse",
                          "toolCall": {"name": "run_command", "args": {}}})
    return subprocess.run(
        ["bash", str(d / "antigravity-json-adapter.sh"), "target.sh"],
        input=payload, capture_output=True, text=True, cwd=d, timeout=60,
    )


def test_adapter_exit2_denies_and_never_allows(tmp_path):
    result = _run_adapter(tmp_path, '#!/bin/bash\necho "no" >&2\nexit 2\n')
    assert result.returncode == 0
    assert json.loads(result.stdout)["decision"] == "deny"
    assert "allow" not in result.stdout and "auto_approve" not in result.stdout


def test_adapter_exit0_is_silent(tmp_path):
    result = _run_adapter(tmp_path, "#!/bin/bash\nexit 0\n")
    assert result.returncode == 0
    assert result.stdout == ""
