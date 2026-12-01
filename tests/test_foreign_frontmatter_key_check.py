"""#1418 AC-1418-4 / AC-1418-5: ``--validate`` finding ``foreign-frontmatter-key``.

The check is data-driven: only providers whose registry entry declares
``agent-transform.validate-allowed-keys`` (today: Gemini) are scanned; a
rendered agent with a key outside that list -- or a keep list that would
re-emit such a key -- is a ``Severity.ERROR`` finding, so ``--validate``
exits non-zero. Providers without the key yield no finding (AC-1418-5).

Run: python -m pytest tests/test_foreign_frontmatter_key_check.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

_TESTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TESTS_DIR.parent
for _path in (str(_TESTS_DIR), str(_REPO_ROOT / "scripts")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_ac01_render_identity as matrix  # noqa: E402
from lib.consistency.foreign_frontmatter_keys import (  # noqa: E402
    CHECK_FOREIGN_FRONTMATTER_KEY,
    check_foreign_frontmatter_keys,
    foreign_frontmatter_keys,
    resolve_validate_allowed_keys,
)
from lib.consistency.report import Severity  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402

_CLEAN = "---\nname: dev\ndescription: d\ntools:\n- view_file\n---\n\nBody.\n"
_FOREIGN = "---\nname: dev\nversion: 1.0.0\ndescription: d\nprompt_mode: modern\n---\n\nBody.\n"


def _agent(project: Path, rel_dir: str, name: str, text: str) -> Path:
    path = project / rel_dir / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _check(project: Path, config: dict):
    return check_foreign_frontmatter_keys(project, config, _REPO_ROOT)


def test_only_gemini_declares_validate_allowed_keys():
    declared = sorted(
        name for name, entry in load_providers_config(_REPO_ROOT).items()
        if resolve_validate_allowed_keys(entry, {}) is not None
    )
    assert declared == ["Gemini"]


def test_foreign_keys_helper():
    allowed = frozenset({"name", "description", "tools"})
    assert foreign_frontmatter_keys(_CLEAN, allowed) == []
    assert foreign_frontmatter_keys(_FOREIGN, allowed) == ["prompt_mode", "version"]
    assert foreign_frontmatter_keys("no frontmatter", allowed) == []


def test_ac1418_4_foreign_key_is_error_finding(tmp_path):
    _agent(tmp_path, ".gemini/agents", "dev.md", _FOREIGN)
    _agent(tmp_path, ".gemini/agents", "ok.md", _CLEAN)
    findings = _check(tmp_path, {"ai-providers": ["Gemini"]})
    assert [f.severity for f in findings] == [Severity.ERROR, Severity.ERROR]
    assert {f.check for f in findings} == {CHECK_FOREIGN_FRONTMATTER_KEY}
    assert {f.file for f in findings} == {".gemini/agents/dev.md"}
    joined = " ".join(f.message for f in findings)
    assert "'version'" in joined and "'prompt_mode'" in joined and "Gemini" in joined


def test_clean_render_has_no_finding(tmp_path):
    _agent(tmp_path, ".gemini/agents", "ok.md", _CLEAN)
    assert _check(tmp_path, {"ai-providers": ["Gemini"]}) == []


def test_ac1418_5_provider_without_key_has_no_finding(tmp_path):
    _agent(tmp_path, ".claude/agents", "dev.md", _FOREIGN)
    _agent(tmp_path, ".opencode/agents", "dev.md", _FOREIGN)
    assert _check(tmp_path, {"ai-providers": ["Claude", "Opencode"]}) == []


def test_inactive_provider_is_not_scanned(tmp_path):
    _agent(tmp_path, ".gemini/agents", "dev.md", _FOREIGN)
    assert _check(tmp_path, {"ai-providers": ["Claude"]}) == []


def test_target_project_keep_list_is_caught(tmp_path):
    config = {
        "ai-providers": ["Gemini"],
        "provider-options": {"Gemini": {"frontmatter-keep-fields": ["version", "name"]}},
    }
    findings = _check(tmp_path, config)
    assert len(findings) == 1
    assert findings[0].check == CHECK_FOREIGN_FRONTMATTER_KEY
    assert findings[0].severity == Severity.ERROR
    assert "'version'" in findings[0].message and "frontmatter-keep-fields" in findings[0].message


def test_project_override_replaces_allow_list(tmp_path):
    _agent(tmp_path, ".gemini/agents", "dev.md", _FOREIGN)
    config = {
        "ai-providers": ["Gemini"],
        "provider-options": {"Gemini": {
            "validate-allowed-keys": ["name", "description", "version", "prompt_mode"]}},
    }
    assert _check(tmp_path, config) == []


def test_discovery_surface_is_scanned(tmp_path):
    entry = load_providers_config(_REPO_ROOT)["Gemini"]
    discovery_dir = entry["discovery"]["agents_dir"]
    _agent(tmp_path, discovery_dir, "dev.md", _FOREIGN)
    config = {"ai-providers": ["Gemini"], "provider-options": {"Gemini": {"agent-discovery": True}}}
    files = {f.file for f in _check(tmp_path, config)}
    assert files == {f"{discovery_dir}/dev.md"}


def test_schema_models_gemini_validate_allowed_keys():
    import json

    import pytest

    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((_REPO_ROOT / "config" / "project-config.schema.json").read_text(encoding="utf-8"))
    base = {"project": {"name": "t", "prefix": "t", "short": "t"}, "ai-providers": ["Gemini"]}

    def _with(value):
        return dict(base, **{"provider-options": {"Gemini": {"validate-allowed-keys": value}}})

    jsonschema.validate(_with(["name", "description"]), schema)
    for bad in (["name", "name"], "name", ["name", 1]):
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(_with(bad), schema)


def test_validate_cli_end_to_end(tmp_path):
    # Fresh render is clean; an injected foreign key fails --validate (AC-1418-4).
    project = matrix._make_project(tmp_path, "Gemini")
    clean = matrix._run_sync(project, "--validate")
    assert CHECK_FOREIGN_FRONTMATTER_KEY not in clean.stdout + clean.stderr

    victim = sorted((project / ".gemini" / "agents").glob("*.md"))[0]
    text = victim.read_text(encoding="utf-8")
    victim.write_text(text.replace("---\n", "---\nversion: 9.9.9\n", 1), encoding="utf-8")
    dirty = matrix._run_sync(project, "--validate")
    output = dirty.stdout + dirty.stderr
    assert dirty.returncode != 0, output[-2000:]
    assert CHECK_FOREIGN_FRONTMATTER_KEY in output, output[-2000:]
    assert victim.name in output, output[-2000:]
