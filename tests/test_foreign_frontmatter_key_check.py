"""#1418 AC-1418-4 / AC-1418-5: ``--validate`` finding ``foreign-frontmatter-key``.

The check is data-driven: only providers whose registry entry declares
``agent-transform.validate-allowed-keys`` (Claude, Gemini, Opencode) are scanned; a
rendered agent with a key outside that list -- or a keep list that would
re-emit such a key -- is a ``Severity.ERROR`` finding, so ``--validate``
exits non-zero. Providers without the key (e.g. Continue) yield no finding (AC-1418-5).

Run: python -m pytest tests/test_foreign_frontmatter_key_check.py -q
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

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


_DECLARING = ("Claude", "Gemini", "Opencode")
_CLAUDE_KEYS = (
    "name", "description", "tools", "disallowedTools", "model", "permissionMode",
    "maxTurns", "autoCompactWindow", "skills", "mcpServers", "hooks", "memory",
    "background", "omitClaudeMd", "effort", "isolation", "color",
    "initialPrompt", "experimental", "version", "based-on", "hint",
    "prompt_mode", "generated-from",
)
_OPENCODE_KEYS = (
    "name", "description", "mode", "model", "system", "permissions", "steps",
    "hidden", "color", "disabled", "request", "permission", "tools",
    "temperature", "top_p", "prompt", "disable", "maxSteps", "subagent",
    "prompt_mode", "max_tokens", "version", "generated-from",
)
_GEMINI_KEYS = (
    "name", "description", "kind", "tools", "mcpServers", "model", "temperature",
    "max_turns", "timeout_mins", "mainAgent", "subagent",
    "commandExecutionPolicy", "skills", "plugins",
)
_SYNTHETIC = "---\nname: dev\nfuture_key: x\n---\n\nBody.\n"


def test_claude_gemini_opencode_declare_validate_allowed_keys():
    declared = sorted(
        name for name, entry in load_providers_config(_REPO_ROOT).items()
        if resolve_validate_allowed_keys(entry, {}) is not None
    )
    assert declared == sorted(_DECLARING)


def test_validate_allowed_keys_sets_are_exact():
    entries = load_providers_config(_REPO_ROOT)
    expected = {
        "Claude": _CLAUDE_KEYS,
        "Opencode": _OPENCODE_KEYS,
        "Gemini": _GEMINI_KEYS,
    }
    for provider, keys in expected.items():
        actual = entries[provider]["agent-transform"]["validate-allowed-keys"]
        assert list(actual) == list(keys), provider
        assert len(actual) == len(set(actual)), provider
    assert (len(_CLAUDE_KEYS), len(_OPENCODE_KEYS), len(_GEMINI_KEYS)) == (24, 23, 14)


_CANONICAL_SOURCE_RE = re.compile(
    r"^      # Source: https?://\S+, retrieved \d{4}-\d{2}-\d{2}\.$")
_MARKER_1429 = "      # #1429 check-only allow-list; never used for emission."


def test_allow_lists_document_their_source():
    lines = (_REPO_ROOT / "config" / "ai-providers.yaml").read_text(
        encoding="utf-8").splitlines()
    assert lines.count(_MARKER_1429) == 3
    source_counts = []
    for index, line in enumerate(lines):
        if line != _MARKER_1429:
            continue
        sources = []
        cursor = index + 1
        while cursor < len(lines) and lines[cursor].startswith("      # Source:"):
            sources.append(lines[cursor])
            cursor += 1
        assert sources, "the #1429 marker must be followed by a source block"
        for source in sources:
            assert _CANONICAL_SOURCE_RE.match(source), source
        assert lines[cursor] == "      validate-allowed-keys:"
        source_counts.append(len(sources))
    # Config order: Claude (1), Gemini (two surfaces), Opencode (1).
    assert source_counts == [1, 2, 1]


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
    entries = load_providers_config(_REPO_ROOT)
    declared = {
        name for name, entry in entries.items()
        if resolve_validate_allowed_keys(entry, {}) is not None
    }
    assert resolve_validate_allowed_keys(entries["Continue"], {}) is None
    provider = "Continue"
    _agent(tmp_path, entries[provider]["agents_dir"], "dev.md", _FOREIGN)
    assert _check(tmp_path, {"ai-providers": [provider]}) == []


@pytest.mark.parametrize("provider", _DECLARING)
def test_current_render_has_no_foreign_frontmatter_key(provider, tmp_path):
    project = matrix._make_project(tmp_path, provider)
    assert _check(project, {"ai-providers": [provider]}) == []


@pytest.mark.parametrize("provider", _DECLARING)
def test_synthetic_future_key_is_exactly_one_error(provider, tmp_path):
    entry = load_providers_config(_REPO_ROOT)[provider]
    _agent(tmp_path, entry["agents_dir"], "dev.md", _SYNTHETIC)
    findings = _check(tmp_path, {"ai-providers": [provider]})
    assert len(findings) == 1, findings
    assert findings[0].severity == Severity.ERROR
    assert findings[0].check == CHECK_FOREIGN_FRONTMATTER_KEY
    assert "future_key" in findings[0].message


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
