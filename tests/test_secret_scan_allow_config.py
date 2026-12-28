"""Allowlist config validation (SPEC-secret-scan-allowlist, task 3).

Every over-broad, malformed or self-protecting ``security.secret-scan-allow``
block is a hard ``--validate`` error (V1-V5); an ineffective block only warns
(V6/V7). No test carries a literal credential pattern.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import secret_scan_allow as allow  # noqa: E402


def _config(block, mode: str = "commit") -> dict:
    return {"security": {"secret-scan-allow": block},
            "auto_commit": {"secret_scan_mode": mode}}


# --------------------------------------------------------------------------- #
# V3/V3b -- path globs                                                        #
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("pattern", ["tests/**x.yaml", "**", "*", "**/**", "", " ",
                                     "/abs/**", "../up/**", "a\\b", "a:b", "a b"])
def test_task_3_rejects_broad_paths(pattern):
    violations = allow.allow_config_violations(_config({"paths": [pattern]}))
    assert violations, pattern
    assert violations[0].startswith("security.secret-scan-allow.")


def test_task_3_rejects_broad_paths_in_pattern_entries():
    violations = allow.allow_config_violations(_config({"patterns": [{
        "regex": r"^sk-test-[0-9a-f]{8}$", "paths": ["**"], "reason": "x",
    }]}))
    assert any("paths" in v for v in violations)


def test_task_3_protects_scanner_sources():
    for protected in (".meta-config/project.yaml", "scripts/lib/secrets.py",
                      "scripts/lib/secret_scan.py", "scripts/lib/secret_scan_allow.py"):
        violations = allow.allow_config_violations(_config({"paths": [protected]}))
        assert violations, protected
        assert "protected path" in violations[0]
    # A parent glob that swallows a protected path is rejected too.
    violations = allow.allow_config_violations(_config({"paths": ["scripts/**"]}))
    assert violations and "protected path" in violations[0]


# --------------------------------------------------------------------------- #
# V4 -- pattern entries                                                       #
# --------------------------------------------------------------------------- #

def test_task_3_rejects_bad_regex():
    for regex in ("(", ".*", "a*", "[]"):
        violations = allow.allow_config_violations(_config({"patterns": [{
            "regex": regex, "paths": ["tests/fixtures/**"], "reason": "x",
        }]}))
        assert violations, regex


def test_task_3_requires_entry_paths_and_reason():
    no_paths = allow.allow_config_violations(_config({"patterns": [{
        "regex": r"^token-[0-9]{8}$", "reason": "x",
    }]}))
    assert any(".paths" in v for v in no_paths)

    empty_paths = allow.allow_config_violations(_config({"patterns": [{
        "regex": r"^token-[0-9]{8}$", "paths": [], "reason": "x",
    }]}))
    assert any("must not be empty" in v for v in empty_paths)

    for reason in (None, "", "   "):
        entry = {"regex": r"^token-[0-9]{8}$", "paths": ["tests/**"]}
        if reason is not None:
            entry["reason"] = reason
        violations = allow.allow_config_violations(_config({"patterns": [entry]}))
        assert any(".reason" in v for v in violations), reason


def test_task_3_rejects_unknown_keys():
    block = allow.allow_config_violations(_config({"paths": [], "extra": True}))
    assert any("unknown key" in v for v in block)

    entry = allow.allow_config_violations(_config({"patterns": [{
        "regex": r"^token-[0-9]{8}$", "paths": ["tests/**"], "reason": "x",
        "note": "nope",
    }]}))
    assert any("unknown key" in v for v in entry)


def test_task_3_rejects_non_mapping_blocks():
    assert allow.allow_config_violations({"security": []})
    assert allow.allow_config_violations({"security": None})
    assert allow.allow_config_violations({"security": {"secret-scan-allow": "docs/**"}})
    assert allow.allow_config_violations({"security": {"secret-scan-allow": None}})
    assert allow.allow_config_violations(
        {"security": {"secret-scan-allow": {"patterns": ["nope"]}}})


# --------------------------------------------------------------------------- #
# V5 -- no partial success                                                    #
# --------------------------------------------------------------------------- #

def test_task_3_one_bad_entry_invalidates_the_whole_block():
    config = _config({
        "paths": ["tests/fixtures/**"],
        "patterns": [{"regex": "(", "paths": ["tests/fixtures/**"], "reason": "x"}],
    })
    assert allow.allow_config_violations(config)
    assert allow.normalize_allow_config(config) == allow.AllowRules()


# --------------------------------------------------------------------------- #
# V6/V7 -- warnings                                                           #
# --------------------------------------------------------------------------- #

def test_task_3_empty_block_warns():
    warnings = allow.allow_config_warnings(_config({}))
    assert len(warnings) == 1 and "no effective entries" in warnings[0]
    assert allow.normalize_allow_config(_config({})) == allow.AllowRules()


def test_task_3_mode_off_warns():
    warnings = allow.allow_config_warnings(_config({"paths": ["docs/examples/*.md"]},
                                                   mode="off"))
    assert any("secret_scan_mode is 'off'" in w for w in warnings)


def test_task_3_no_block_no_output():
    assert allow.allow_config_violations({}) == []
    assert allow.allow_config_warnings({}) == []
    assert allow.allow_config_warnings({"security": {}}) == []


# --------------------------------------------------------------------------- #
# --validate wiring (subprocess)                                              #
# --------------------------------------------------------------------------- #

def _project(tmp_path: Path, extra: str) -> Path:
    (tmp_path / ".meta-config").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "REQUIREMENTS.md").write_text("# Requirements\n", encoding="utf-8")
    (tmp_path / "docs" / "INDEX.md").write_text(
        "# Documentation Index\n\n- [Requirements](REQUIREMENTS.md)\n", encoding="utf-8")
    (tmp_path / ".meta-config" / "project.yaml").write_text(
        "project:\n  name: t\n  prefix: t\nai-providers: [Claude]\n"
        "roles: [orchestrator, developer, git]\n" + extra, encoding="utf-8")
    return tmp_path


def _sync(project: Path, *flags: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py"), *flags],
        cwd=project, capture_output=True, text=True)


def test_task_3_validate_exit_code_nonzero(tmp_path):
    project = _project(tmp_path, "security:\n  secret-scan-allow:\n    paths: ['**']\n")
    result = _sync(project, "--validate")
    assert result.returncode == 1, result.stdout + result.stderr
    assert "security.secret-scan-allow." in result.stdout + result.stderr


def test_task_3_validate_clean_without_block(tmp_path):
    project = _project(tmp_path, "")
    result = _sync(project, "--validate")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "secret-scan-allow" not in result.stdout + result.stderr


def test_task_1729_pragma_paths_validated_like_paths():
    # bad glob rejected
    violations = allow.allow_config_violations(_config({"pragma-paths": ["**"]}))
    assert violations
    assert any("pragma-paths" in v for v in violations)
    # protected path rejected
    violations = allow.allow_config_violations(
        _config({"pragma-paths": ["scripts/lib/secrets.py"]}))
    assert violations and "protected path" in violations[0]
    # valid pragma-paths accepted
    assert allow.allow_config_violations(
        _config({"pragma-paths": ["tests/fixtures/**"]})) == []


def test_task_1729_pragma_paths_only_block_is_effective():
    config = _config({"pragma-paths": ["tests/fixtures/**"]})
    rules = allow.normalize_allow_config(config)
    assert rules  # not empty
    assert rules.pragma_paths == ("tests/fixtures/**",)
    assert rules.paths == ()
    # no "no effective entries" warning
    assert allow.allow_config_warnings(config) == []
