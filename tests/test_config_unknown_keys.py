"""Regression tests for unknown top-level config keys (#1141, #1785).

The consistency check (``check_unknown_config_keys``) emits a ``config.unknown-key``
WARNING with a ``did you mean`` suggestion. The schema validation path
(``_validate_config``) enforces the closed-schema typo guard as a hard error
(#1785), so CLI validate/audit-config/validate-config-only exit non-zero.

Run: python3 -m pytest tests/test_config_unknown_keys.py -q
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SYNC_PY = _REPO_ROOT / "scripts" / "sync.py"
_SCENARIO_CONFIG = (
    _REPO_ROOT / "tests" / "scenarios" / "configs" / "01-minimal-claude.project.yaml"
)
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.consistency.config_unknown_keys import check_unknown_config_keys  # noqa: E402
from lib.consistency.report import Severity, print_report  # noqa: E402


def _cfg(tmp_path: Path, body: str) -> Path:
    path = tmp_path / ".meta-config" / "project.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def _unknown(findings):
    return [f for f in findings if f.check == "config.unknown-key"]


_BASE = "project:\n  name: p\n  prefix: p\n  short: p\n"


# ---------------------------------------------------------------------------
# Unit level
# ---------------------------------------------------------------------------


def test_valid_config_has_no_unknown_key_finding(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path, _BASE)
    assert _unknown(check_unknown_config_keys(_REPO_ROOT, cfg)) == []


def test_typo_dod_presett_errors_with_suggestion(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path, _BASE + "dod-presett: full\n")
    findings = _unknown(check_unknown_config_keys(_REPO_ROOT, cfg))
    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert "dod-presett" in findings[0].message
    assert "did you mean" in findings[0].message
    assert "dod-preset" in findings[0].message


def test_orchestator_typo_suggests_orchestrator(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path, _BASE + "orchestator:\n  max_depth: 3\n")
    findings = _unknown(check_unknown_config_keys(_REPO_ROOT, cfg))
    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert "orchestrator" in findings[0].message


def test_unknown_key_is_hard_error_in_report(tmp_path: Path, capsys) -> None:
    """#1785: typo guard is fatal (ERROR), not warn-only."""
    cfg = _cfg(tmp_path, _BASE + "dod-presett: full\n")
    findings = check_unknown_config_keys(_REPO_ROOT, cfg)
    assert print_report(findings, cfg.parent, changed_only=False) == 1
    output = capsys.readouterr().out
    assert "ERR" in output
    assert "1 error(s) found" in output
    assert "did you mean" in output


def test_no_close_match_omits_suggestion(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path, _BASE + "zzzqqqxyz: true\n")
    findings = _unknown(check_unknown_config_keys(_REPO_ROOT, cfg))
    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert "did you mean" not in findings[0].message


def test_nested_unknown_key_is_not_reported(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path, _BASE + "dod:\n  typo: full\n")
    assert _unknown(check_unknown_config_keys(_REPO_ROOT, cfg)) == []


def test_missing_config_is_silent(tmp_path: Path) -> None:
    missing = tmp_path / ".meta-config" / "project.yaml"
    assert check_unknown_config_keys(_REPO_ROOT, missing) == []


# ---------------------------------------------------------------------------
# `security` is a known top-level key (SPEC-secret-scan-allowlist, #1656)
# ---------------------------------------------------------------------------


_SECURITY_BLOCK = (
    _BASE
    + "security:\n"
    + "  secret-scan-allow:\n"
    + "    paths: ['tests/fixtures/**']\n"
    + "    patterns:\n"
    + "      - regex: '^sk-test-[0-9a-f]{8}$'\n"
    + "        paths: ['tests/fixtures/**']\n"
    + "        reason: 'synthetic fixture token'\n"
)


def test_security_top_level_key_is_known(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path, _SECURITY_BLOCK)
    assert _unknown(check_unknown_config_keys(_REPO_ROOT, cfg)) == []


def test_security_key_only_is_known(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path, _BASE + "security:\n  secret-patterns: []\n")
    assert _unknown(check_unknown_config_keys(_REPO_ROOT, cfg)) == []


def test_nested_typo_inside_security_is_not_reported(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path, _BASE + "security:\n  secret-scan-alow: {}\n")
    assert _unknown(check_unknown_config_keys(_REPO_ROOT, cfg)) == []


def test_security_secret_scan_allow_still_validates(tmp_path: Path) -> None:
    """The known-key entry must not weaken ``secret-scan-allow`` validation."""
    from lib.secret_scan_allow import (
        ALLOW_KEY,
        allow_config_violations,
        allow_config_warnings,
    )

    cfg = _cfg(tmp_path, _SECURITY_BLOCK)
    assert ALLOW_KEY[0] == "security"
    assert _unknown(check_unknown_config_keys(_REPO_ROOT, cfg)) == []
    assert allow_config_violations({"security": {"secret-scan-allow": {
        "paths": ["tests/fixtures/**"],
        "patterns": [{
            "regex": "^sk-test-[0-9a-f]{8}$",
            "paths": ["tests/fixtures/**"],
            "reason": "synthetic fixture token",
        }],
    }}}) == []
    assert allow_config_warnings({"security": {"secret-scan-allow": {
        "paths": ["tests/fixtures/**"],
        "patterns": [{
            "regex": "^sk-test-[0-9a-f]{8}$",
            "paths": ["tests/fixtures/**"],
            "reason": "synthetic fixture token",
        }],
    }}}) == []


def test_repo_config_has_no_unknown_top_level_key() -> None:
    """Self-hosted config must not produce any ``config.unknown-key`` finding."""
    assert check_unknown_config_keys(_REPO_ROOT) == []


# ---------------------------------------------------------------------------
# Schema validation path (_validate_config) — #1785 strict typo guard
# ---------------------------------------------------------------------------


def test_validate_config_unknown_nested_key_exits(tmp_path: Path) -> None:
    """#1785: additionalProperties violation is a hard error (exit 1)."""
    pytest.importorskip("jsonschema")
    from unittest.mock import patch

    from lib.config import _validate_config

    # Root schema allows unknown top-level keys; nested objects are closed.
    cfg = {"project": {"name": "p", "prefix": "p", "short": "p", "typo_nested": True}}
    config_path = tmp_path / ".meta-config" / "project.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text("project:\n  name: p\n", encoding="utf-8")

    noop = lambda *a, **k: None
    patches = [
        patch("lib.config._validate_model_inheritance", noop),
        patch("lib.config._validate_model_range", noop),
        patch("lib.config._validate_delegation", noop),
        patch("lib.config._validate_max_parallel_agents", noop),
        patch("lib.config._validate_providers", noop),
        patch("lib.config._validate_provider_registry", noop),
        patch("lib.config._validate_orchestrator_topology", noop),
        patch("lib.config._validate_repo_containment", noop),
        patch("lib.config._validate_artifact_locations", noop),
        patch("lib.config._validate_fleet_auth", noop),
        patch("lib.config._validate_subagent_permissions", noop),
        patch("lib.config._validate_subagent_controls", noop),
        patch("lib.config._validate_spec_plan_approval", noop),
        patch("lib.config._validate_project_rules", noop),
        patch("lib.config._validate_speech_mode", noop),
        patch("lib.config._validate_family", noop),
        patch("lib.config.validate_test_environments", noop),
        patch("lib.config._emit_provider_option_warnings", noop),
        patch("lib.release_checklist.validate_release_checklist", noop),
    ]
    for p in patches:
        p.start()
    try:
        with pytest.raises(SystemExit) as exc:
            _validate_config(cfg, config_path)
        assert exc.value.code == 1
    finally:
        for p in patches:
            p.stop()


def test_validate_config_known_schema_valid_unaffected(tmp_path: Path) -> None:
    """#1785: a schema-valid config still passes the schema step."""
    pytest.importorskip("jsonschema")
    from unittest.mock import patch

    from lib.config import _validate_config

    # Minimal config that is schema-valid at top level for the checked fields.
    cfg = {"project": {"name": "p", "prefix": "p", "short": "p"}}
    config_path = tmp_path / ".meta-config" / "project.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text("project:\n  name: p\n", encoding="utf-8")

    noop = lambda *a, **k: None
    patches = [
        patch("lib.config._validate_model_inheritance", noop),
        patch("lib.config._validate_model_range", noop),
        patch("lib.config._validate_delegation", noop),
        patch("lib.config._validate_max_parallel_agents", noop),
        patch("lib.config._validate_providers", noop),
        patch("lib.config._validate_provider_registry", noop),
        patch("lib.config._validate_orchestrator_topology", noop),
        patch("lib.config._validate_repo_containment", noop),
        patch("lib.config._validate_artifact_locations", noop),
        patch("lib.config._validate_fleet_auth", noop),
        patch("lib.config._validate_subagent_permissions", noop),
        patch("lib.config._validate_subagent_controls", noop),
        patch("lib.config._validate_spec_plan_approval", noop),
        patch("lib.config._validate_project_rules", noop),
        patch("lib.config._validate_speech_mode", noop),
        patch("lib.config._validate_family", noop),
        patch("lib.config.validate_test_environments", noop),
        patch("lib.config._emit_provider_option_warnings", noop),
        patch("lib.release_checklist.validate_release_checklist", noop),
    ]
    for p in patches:
        p.start()
    try:
        _validate_config(cfg, config_path)  # must not raise
    finally:
        for p in patches:
            p.stop()


# ---------------------------------------------------------------------------
# CLI level — #1785 strict typo guard (unknown key => non-zero)
# ---------------------------------------------------------------------------


def _run_cli(tmp_path: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    config_dir = tmp_path / ".meta-config"
    config_dir.mkdir(parents=True, exist_ok=True)
    body = _SCENARIO_CONFIG.read_text(encoding="utf-8")
    (config_dir / "project.yaml").write_text(
        body + "\ndod-presett: full\n", encoding="utf-8"
    )
    env = os.environ.copy()
    env["TMPDIR"] = str(tmp_path / "tmp")
    (tmp_path / "tmp").mkdir(exist_ok=True)
    return subprocess.run(
        [sys.executable, str(_SYNC_PY), *flags],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_validate_cli_errors_on_unknown_key_and_returns_nonzero(tmp_path: Path) -> None:
    """#1785: closed-schema typo guard — unknown key is a hard error in schema validation."""
    result = _run_cli(tmp_path, "--validate")
    output = result.stdout + result.stderr
    assert result.returncode != 0, output
    assert "dod-presett" in output
    assert "config.unknown-key" in output or "unknown" in output.lower()


def test_audit_config_cli_errors_on_unknown_key(tmp_path: Path) -> None:
    """#1785: unknown key is reported as a hard consistency error."""
    result = _run_cli(tmp_path, "--audit-config")
    output = result.stdout + result.stderr
    assert "dod-presett" in output
    assert "config.unknown-key" in output
    assert "[ERR]" in output or "error" in output.lower()


def test_validate_config_only_cli_errors_on_unknown_key_and_returns_nonzero(tmp_path: Path) -> None:
    """#1785: closed-schema typo guard applies to validate-config-only."""
    result = _run_cli(tmp_path, "--validate-config-only")
    output = result.stdout + result.stderr
    assert result.returncode != 0, output
    assert "dod-presett" in output
