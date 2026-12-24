"""Provider-isolation analysis exceptions + private-path boundary.

An expert role (claude-expert, gemini-expert, ...) must be able to READ a
foreign provider configuration without being able to CHANGE it. The exception
is declared per role in project.yaml (``provider-isolation-exceptions``) and
turns a foreign isolation-dir into a READ-ONLY isolation:

* Claude   -- ``Read(<glob>)`` + ``Edit(<glob>)`` / ``Edit(<glob>)`` instead of the
              invalid bare glob (issue #1698)
* Opencode -- v1: analysis ``read: allow`` (before the deny globs) + ``edit: deny``;
              v2: only an ``edit`` deny triple
* Gemini   -- TOML rule with the write tools only
* Continue -- soft "read-only" section

Private provider paths (agent memory, local settings, managed state) keep the
FULL read+write deny even below an exempt parent dir: memory is owner-only
state, never an analysis subject.

Provider-agnostic by construction: the split is driven by the role->dirs data
and the ``isolation-private-paths`` registry key, never by a provider name.

Run: python3 -m pytest tests/test_provider_isolation_exceptions.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import isolation  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402

_OPENCODE_STATE = ".opencode/agent-meta-state.json"
_GEMINI_TOML = ".gemini/policies/provider-isolation.toml"


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

def _claude_entry(private: bool = True) -> dict:
    entry = {
        "isolation-dirs": [".claude/", "CLAUDE.md"],
        "isolation-mechanism": "claude-settings-deny",
    }
    if private:
        entry["isolation-private-paths"] = [
            ".claude/agent-memory/",
            ".claude/agent-memory-local/",
            ".claude/settings.local.json",
            ".claude/agent-meta-state.json",
        ]
    return entry


def _opencode_entry(v2: bool = False, private: bool = True) -> dict:
    entry = {
        "isolation-dirs": [".opencode/", "opencode.json", "AGENTS.md"],
        "isolation-mechanism": "opencode-permissions",
    }
    if private:
        entry["isolation-private-paths"] = [
            ".opencode/agent-meta-state.json",
            ".opencode/settings.local.json",
        ]
    if v2:
        entry["agent-transform"] = {"frontmatter-mechanism": "opencode-native-v2"}
        entry["mcp-config"] = {
            "committed-file": "opencode.json",
            "format": "opencode-json-v2",
            "surface-formats": {"v1": "opencode-json", "v2": "opencode-json-v2"},
        }
    return entry


def _gemini_entry(private: bool = True) -> dict:
    entry = {
        "isolation-dirs": [".gemini/"],
        "isolation-mechanism": "gemini-toml-policy",
    }
    if private:
        entry["isolation-private-paths"] = [".gemini/settings.local.json"]
    return entry


def _full_registry(v2: bool = False) -> dict:
    return {
        "Claude": _claude_entry(),
        "Opencode": _opencode_entry(v2=v2),
        "Gemini": _gemini_entry(),
    }


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _deny(path: Path) -> list[str]:
    return _read_json(path)["permissions"]["deny"]


def _state(path: Path) -> dict:
    return _read_json(path)


def _toml_rules(path: Path) -> list[list[str]]:
    """The generated TOML split into per-rule line lists."""
    text = path.read_text(encoding="utf-8")
    rules: list[list[str]] = []
    for line in text.splitlines():
        if line == "[[rule]]":
            rules.append([])
        elif rules and line.strip():
            rules[-1].append(line)
    return rules


def _rule_value(rule: list[str], key: str) -> str:
    prefix = f"{key} = "
    for line in rule:
        if line.startswith(prefix):
            return line[len(prefix):]
    raise AssertionError(f"{key} not in {rule}")


# ---------------------------------------------------------------------------
# 1. Default (no exceptions) is byte-identical to exceptions={}
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("v2", [False, True], ids=["opencode-v1", "opencode-v2"])
def test_no_exceptions_is_byte_identical_to_empty_exceptions(tmp_path: Path, v2: bool):
    registry = _full_registry(v2=v2)
    providers = ["Claude", "Opencode", "Gemini"]
    for name in ("none", "empty"):
        (tmp_path / name).mkdir()

    isolation.sync_provider_isolation(
        tmp_path / "none", providers, registry, SyncLog(), False, exceptions=None,
    )
    isolation.sync_provider_isolation(
        tmp_path / "empty", providers, registry, SyncLog(), False, exceptions={},
    )

    for rel in (".claude/settings.json", "opencode.json", _OPENCODE_STATE, _GEMINI_TOML):
        assert (tmp_path / "none" / rel).read_bytes() == (tmp_path / "empty" / rel).read_bytes(), rel


# ---------------------------------------------------------------------------
# 2. Claude: exception dir -> Edit, no bare deny/Write; hard dir gets Read+Edit
# ---------------------------------------------------------------------------

def test_claude_exception_is_read_only_and_hard_dir_uses_tool_form(tmp_path: Path):
    registry = {
        "Claude": _claude_entry(private=False),
        "Opencode": _opencode_entry(private=False),
    }
    isolation.sync_provider_isolation(
        tmp_path, ["Claude", "Opencode"], registry, SyncLog(), False,
        exceptions={"opencode-expert": [".opencode/"]},
    )

    deny = _deny(tmp_path / ".claude" / "settings.json")
    assert "Edit(.opencode/**)" in deny
    assert not any(entry.startswith("Write(") for entry in deny), (
        "Write(<glob>) is accepted but never matched by Claude Code (#1698)"
    )
    assert ".opencode/**" not in deny, "an exception must not keep the full read+write deny"
    # Non-exempt foreign dirs keep the full deny in Tool(glob) form.
    for glob in ("**/opencode.json", "**/AGENTS.md"):
        assert f"Read({glob})" in deny
        assert f"Edit({glob})" in deny
        assert glob not in deny, "bare globs match tool names and nothing else"


# ---------------------------------------------------------------------------
# 3. Claude: private path below an exempt dir -> Read + Edit
# ---------------------------------------------------------------------------

def test_claude_private_path_below_exception_is_fully_denied(tmp_path: Path):
    registry = {
        "Claude": _claude_entry(),
        "Opencode": _opencode_entry(),
    }
    isolation.sync_provider_isolation(
        tmp_path, ["Claude", "Opencode"], registry, SyncLog(), False,
        exceptions={"opencode-expert": [".opencode/"]},
    )

    deny = _deny(tmp_path / ".claude" / "settings.json")
    assert "Edit(.opencode/**)" in deny
    for private in (".opencode/agent-meta-state.json", ".opencode/settings.local.json"):
        glob = f"**/{private}"
        assert f"Read({glob})" in deny
        assert f"Edit({glob})" in deny
        assert f"Write({glob})" not in deny


# ---------------------------------------------------------------------------
# 4. Opencode v1: analysis allow in read (after user entries), deny in edit
# ---------------------------------------------------------------------------

def test_opencode_v1_analysis_allow_after_user_entries_and_private_deny(tmp_path: Path):
    settings = tmp_path / "opencode.json"
    settings.write_text(
        json.dumps({"permission": {"read": {"src/**": "deny"}}}), encoding="utf-8"
    )
    registry = {
        "Claude": _claude_entry(),
        "Opencode": _opencode_entry(),
    }
    isolation.sync_provider_isolation(
        tmp_path, ["Claude", "Opencode"], registry, SyncLog(), False,
        exceptions={"claude-expert": [".claude/"]},
    )

    permission = _read_json(settings)["permission"]
    read = permission["read"]
    assert read["src/**"] == "deny", "user entries stay first"
    assert read[".claude/**"] == "allow"
    assert read[".claude/agent-memory/**"] == "deny"
    assert list(read).index(".claude/**") > list(read).index("src/**")
    assert list(read).index(".claude/agent-memory/**") > list(read).index(".claude/**")
    assert permission["edit"][".claude/**"] == "deny"
    assert permission["edit"][".claude/agent-memory/**"] == "deny"

    state = _state(tmp_path / _OPENCODE_STATE)
    assert ".claude/**" in state["isolation-deny"]
    assert state["isolation-read-allow"] == [".claude/**"]


def test_opencode_v1_rolls_back_recorded_v2_triples(tmp_path: Path):
    settings = tmp_path / "opencode.json"
    settings.write_text(json.dumps({"permission": {}}), encoding="utf-8")
    (tmp_path / ".opencode").mkdir()
    (tmp_path / _OPENCODE_STATE).write_text(
        json.dumps({"isolation-v2": {"triples": [["read", ".claude/**", "deny"]]}}),
        encoding="utf-8",
    )
    registry = {"Claude": _claude_entry(), "Opencode": _opencode_entry()}

    isolation.sync_provider_isolation(
        tmp_path, ["Claude", "Opencode"], registry, SyncLog(), False,
    )

    state = _state(tmp_path / _OPENCODE_STATE)
    assert "isolation-v2" not in state
    assert not _read_json(settings).get("permissions")


# ---------------------------------------------------------------------------
# 5. Opencode v2: triple forms, shared merge, exact rollback
# ---------------------------------------------------------------------------

def _opencode_v2_dirs() -> tuple[list, list, list]:
    return (
        [".hard/"],            # hard foreign dir
        [".analysis/"],        # analysis exception
        [".analysis/private.json"],  # private below the exception
    )


def test_opencode_v2_triple_forms(tmp_path: Path):
    isolation._sync_opencode_isolation(
        tmp_path, *_opencode_v2_dirs(), {}, _full_registry(v2=True), SyncLog(), False,
        "Opencode",
    )

    permissions = [
        (entry["action"], entry["resource"], entry["effect"])
        for entry in _read_json(tmp_path / "opencode.json")["permissions"]
    ]
    assert ("edit", ".analysis/**", "deny") in permissions
    assert ("read", ".analysis/**", "deny") not in permissions, "analysis stays readable"
    assert ("read", ".hard/**", "deny") in permissions
    assert ("edit", ".hard/**", "deny") in permissions
    assert ("read", "**/.analysis/private.json", "deny") in permissions
    assert ("edit", "**/.analysis/private.json", "deny") in permissions


def test_opencode_v2_second_sync_rolls_back_only_recorded_triples(tmp_path: Path):
    user_triple = {"action": "edit", "resource": "src/**", "effect": "allow"}
    (tmp_path / "opencode.json").write_text(
        json.dumps({"permissions": [user_triple]}), encoding="utf-8"
    )
    registry = _full_registry(v2=True)
    isolation._sync_opencode_isolation(
        tmp_path, *_opencode_v2_dirs(), {}, registry, SyncLog(), False, "Opencode",
    )
    first = _read_json(tmp_path / "opencode.json")["permissions"]
    assert first[0] == user_triple
    assert len(first) > 1

    isolation._sync_opencode_isolation(
        tmp_path, [], [], [], {}, registry, SyncLog(), False, "Opencode",
    )

    remaining = _read_json(tmp_path / "opencode.json")["permissions"]
    assert remaining == [user_triple], "only the recorded triples were removed"
    assert "isolation-v2" not in _state(tmp_path / _OPENCODE_STATE)


def test_opencode_v2_rolls_back_recorded_v1_map(tmp_path: Path):
    (tmp_path / "opencode.json").write_text(
        json.dumps({
            "permission": {
                "read": {".claude/**": "deny"},
                "edit": {".claude/**": "deny"},
            },
        }),
        encoding="utf-8",
    )
    (tmp_path / ".opencode").mkdir()
    (tmp_path / _OPENCODE_STATE).write_text(
        json.dumps({
            "isolation-deny": [".claude/**"],
            "isolation-read-allow": [".gemini/**"],
        }),
        encoding="utf-8",
    )

    isolation._sync_opencode_isolation(
        tmp_path, [".hard/"], [], [], {}, _full_registry(v2=True), SyncLog(), False,
        "Opencode",
    )

    document = _read_json(tmp_path / "opencode.json")
    assert "permission" not in document or not document["permission"]
    state = _state(tmp_path / _OPENCODE_STATE)
    assert "isolation-deny" not in state
    assert "isolation-read-allow" not in state
    assert state["isolation-v2"]["triples"], "the v2 triples are recorded instead"


# ---------------------------------------------------------------------------
# 6. Gemini TOML: three rule modes, private priority above analysis
# ---------------------------------------------------------------------------

def test_gemini_toml_rule_modes_and_priority(tmp_path: Path):
    isolation._sync_gemini_isolation(
        tmp_path,
        [".hard/"],
        [".analysis/"],
        [".analysis/settings.local.json"],
        {},
        _full_registry(),
        SyncLog(),
        False,
        "Gemini",
    )

    rules = _toml_rules(tmp_path / _GEMINI_TOML)
    assert len(rules) == 3
    hard, analysis, private = rules

    assert "read_file" in _rule_value(hard, "toolName")
    assert "write_file" in _rule_value(hard, "toolName")
    assert int(_rule_value(hard, "priority")) == 900

    assert _rule_value(analysis, "toolName") == '["write_file", "replace"]'
    # Analysis rules sit BELOW the hard rules: a read-allow must never outrank
    # the full deny of a hard dir (Gemini evaluates higher priorities first).
    assert int(_rule_value(analysis, "priority")) == 880
    assert int(_rule_value(analysis, "priority")) < int(_rule_value(hard, "priority"))

    assert "read_file" in _rule_value(private, "toolName")
    assert int(_rule_value(private, "priority")) > int(_rule_value(analysis, "priority"))
    assert int(_rule_value(private, "priority")) >= 990


# ---------------------------------------------------------------------------
# 7. Unknown dir warns and is ignored; invalid shapes never crash
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw", [
    None,
    {},
    {"provider-isolation-exceptions": "bogus"},
    {"provider-isolation-exceptions": {"role": "not-a-list"}},
    {"provider-isolation-exceptions": {"role": [1, None, ""]}},
    {"provider-isolation-exceptions": {1: [".claude/"]}},
])
def test_isolation_exceptions_invalid_shapes_degrade_to_empty(raw):
    parsed = isolation.isolation_exceptions(raw)
    assert isinstance(parsed, dict)
    assert parsed == {}


def test_isolation_exceptions_filters_entries():
    assert isolation.isolation_exceptions({
        "provider-isolation-exceptions": {
            "claude-expert": [".claude/", 3, "", "  "],
            "empty": [],
        }
    }) == {"claude-expert": [".claude/"]}


def test_unknown_exception_dir_warns_and_is_ignored(tmp_path: Path):
    registry = {"Claude": _claude_entry(), "Opencode": _opencode_entry()}
    log = SyncLog()

    isolation.sync_provider_isolation(
        tmp_path, ["Claude", "Opencode"], registry, log, False,
        exceptions={"claude-expert": [".unknown/"]},
    )

    assert any(
        "exception dir '.unknown/' of role 'claude-expert' is not an isolation-dir"
        in warning
        for warning in log.warnings
    ), log.warnings
    # Ignored means ignored: the foreign dirs keep their full deny.
    assert "Edit(**/opencode.json)" in _deny(tmp_path / ".claude" / "settings.json")


def test_non_mapping_exceptions_argument_does_not_crash(tmp_path: Path):
    registry = {"Claude": _claude_entry(), "Opencode": _opencode_entry()}
    isolation.sync_provider_isolation(
        tmp_path, ["Claude", "Opencode"], registry, SyncLog(), False,
        exceptions="bogus",  # type: ignore[arg-type]
    )
    assert (tmp_path / ".claude" / "settings.json").exists()


# ---------------------------------------------------------------------------
# 8. Registry declares the private memory paths
# ---------------------------------------------------------------------------

def test_registry_declares_claude_memory_as_private():
    registry = load_providers_config(_REPO_ROOT)
    private = registry["Claude"]["isolation-private-paths"]
    assert ".claude/agent-memory/" in private
    assert ".claude/agent-memory-local/" in private


# ---------------------------------------------------------------------------
# 9. provider-isolation: disabled still suppresses everything
# ---------------------------------------------------------------------------

def test_pipeline_disabled_suppresses_and_enabled_passes_exceptions(
    tmp_path: Path, monkeypatch,
):
    from lib import sync_pipeline

    calls: list[dict] = []
    monkeypatch.setattr(
        sync_pipeline, "sync_provider_isolation",
        lambda *args, **kwargs: calls.append(kwargs),
    )
    for helper in (
        "sync_knowledge_engine", "scaffold_spec_plan_dirs",
        "_report_spec_plan_locations", "scaffold_artifact_dirs",
        "scaffold_release_process",
    ):
        monkeypatch.setattr(sync_pipeline, helper, lambda *a, **kw: None)

    registry = {"A": {"isolation-dirs": [".a/"]}, "B": {"isolation-dirs": [".b/"]}}
    args = SimpleNamespace(dry_run=True)
    log = SyncLog()

    sync_pipeline._sync_stage_knowledge_and_isolation(
        _REPO_ROOT, tmp_path, {"provider-isolation": "disabled"},
        ["A", "B"], registry, {}, args, log,
    )
    assert calls == [], "the explicit opt-out still skips the isolation stage"

    sync_pipeline._sync_stage_knowledge_and_isolation(
        _REPO_ROOT, tmp_path,
        {"provider-isolation-exceptions": {"a-expert": [".a/"]}},
        ["A", "B"], registry, {}, args, log,
    )
    assert len(calls) == 1
    assert calls[0]["exceptions"] == {"a-expert": [".a/"]}


# ---------------------------------------------------------------------------
# 10. Dry run writes neither a document nor the state
# ---------------------------------------------------------------------------

def test_dry_run_writes_neither_document_nor_state(tmp_path: Path):
    isolation.sync_provider_isolation(
        tmp_path, ["Claude", "Opencode", "Gemini"], _full_registry(),
        SyncLog(), True,
        exceptions={"opencode-expert": [".opencode/"]},
    )

    for rel in (
        ".claude/settings.json", "opencode.json", _OPENCODE_STATE, _GEMINI_TOML,
    ):
        assert not (tmp_path / rel).exists(), rel


# ---------------------------------------------------------------------------
# 11. v2: provider removal rolls the isolation triples back (state dies with
#     the provider dir, so the document must be cleaned up in the same run)
# ---------------------------------------------------------------------------

def test_v2_isolation_is_rolled_back_on_provider_removal(tmp_path: Path):
    registry = _full_registry(v2=True)
    isolation._sync_opencode_isolation(
        tmp_path, [".hard/"], [], [], {}, registry, SyncLog(), False, "Opencode",
    )
    document = _read_json(tmp_path / "opencode.json")
    assert {"action": "read", "resource": ".hard/**", "effect": "deny"} in document["permissions"]
    assert _state(tmp_path / _OPENCODE_STATE)["isolation-v2"]["triples"]

    isolation.rollback_runtime_gate(
        tmp_path, "Opencode", registry, SyncLog(), False, config={},
        include_isolation_deny=True,
    )

    document = _read_json(tmp_path / "opencode.json")
    assert not [
        entry for entry in document.get("permissions", [])
        if (entry.get("action"), entry.get("resource"), entry.get("effect"))
        == ("read", ".hard/**", "deny")
    ], "the recorded isolation triples must be gone"
    assert "permissions" not in document
    state_path = tmp_path / _OPENCODE_STATE
    assert "isolation-v2" not in (_state(state_path) if state_path.exists() else {})


# ---------------------------------------------------------------------------
# 12. v1: a pre-existing identical key is re-inserted at the end (last match
#     wins), so the private deny stays effective after the analysis allow
# ---------------------------------------------------------------------------

def test_opencode_v1_preexisting_key_is_reinserted_last(tmp_path: Path):
    settings = tmp_path / "opencode.json"
    settings.write_text(
        json.dumps({"permission": {"read": {".claude/agent-memory/**": "deny"}}}),
        encoding="utf-8",
    )
    registry = {"Claude": _claude_entry(), "Opencode": _opencode_entry()}

    isolation.sync_provider_isolation(
        tmp_path, ["Claude", "Opencode"], registry, SyncLog(), False,
        exceptions={"claude-expert": [".claude/"]},
    )

    read = _read_json(settings)["permission"]["read"]
    keys = list(read)
    assert read[".claude/**"] == "allow"
    assert read[".claude/agent-memory/**"] == "deny"
    assert keys.index(".claude/agent-memory/**") > keys.index(".claude/**"), (
        "the managed private deny must be evaluated after the analysis allow"
    )


# ---------------------------------------------------------------------------
# 13. Path containment is component-based, not a string prefix
# ---------------------------------------------------------------------------

def test_is_under_component_boundary():
    assert isolation._is_under(".claude/agent-memory/x", ".claude/agent-memory")
    assert isolation._is_under(".claude/agent-memory", ".claude/agent-memory")
    assert not isolation._is_under(".claude/agent-memory-local/x", ".claude/agent-memory")
    assert not isolation._is_under(".claude/agent-memoryx", ".claude/agent-memory")


# ---------------------------------------------------------------------------
# 14. Role-union semantics: the exception is provider-wide, every declared
#     role's dirs are exempt for one provider (documented, not per-role)
# ---------------------------------------------------------------------------

def test_exception_roles_are_unioned_provider_wide(tmp_path: Path):
    isolation.sync_provider_isolation(
        tmp_path, ["Claude", "Opencode", "Gemini"], _full_registry(),
        SyncLog(), False,
        exceptions={"claude-expert": [".claude/"], "gemini-expert": [".gemini/"]},
    )

    read = _read_json(tmp_path / "opencode.json")["permission"]["read"]
    assert read[".claude/**"] == "allow"
    assert read[".gemini/**"] == "allow"


# ---------------------------------------------------------------------------
# 15. Registry-wide: a declared secrets-bearing file is private below an
#     exempt parent dir (data-driven, not a hand-maintained list)
# ---------------------------------------------------------------------------

def test_declared_secrets_files_are_private_below_exempt_dir(tmp_path: Path):
    registry = load_providers_config(_REPO_ROOT)
    host = {
        "isolation-dirs": [".host/"],
        "isolation-mechanism": "continue-soft-rule",
    }
    covered_names: set[str] = set()

    for name, entry in registry.items():
        declared: list[str] = []
        local = entry.get("settings_local_file")
        if isinstance(local, str) and local.strip():
            declared.append(local.strip())
        mcp_config = entry.get("mcp-config")
        if isinstance(mcp_config, dict):
            secrets = mcp_config.get("secrets-file")
            if isinstance(secrets, str) and secrets.strip():
                declared.append(secrets.strip())
        isolation_dirs = [
            d for d in entry.get("isolation-dirs", []) if isinstance(d, str)
        ]
        # Only files that actually live below an isolatable dir can be covered
        # by an exempt parent (e.g. Claude's root .mcp.json cannot).
        covered = [
            p for p in declared
            if any(isolation._is_under(p.rstrip("/"), d.rstrip("/")) for d in isolation_dirs)
        ]
        if not covered:
            continue

        covered_names.add(name)
        case = tmp_path / name
        case.mkdir()
        # Host runs LAST so its soft rule wins over the foreign provider's own
        # soft rule when the foreign provider is Continue itself.
        isolation.sync_provider_isolation(
            case, [name, "Host"], {"Host": host, name: entry}, SyncLog(), False,
            exceptions={"expert": isolation_dirs},
        )
        soft = (case / ".continue" / "rules" / "provider-isolation.md").read_text(
            encoding="utf-8"
        )
        for path in covered:
            assert f"`{path.rstrip('/')}`" in soft, (name, path, soft)

    assert {"Claude", "Gemini", "Opencode", "Continue", "Mammouth"} <= covered_names


# ---------------------------------------------------------------------------
# Opencode v2: file entries are emitted in bare and nested form
# ---------------------------------------------------------------------------

def _sync_v2(root: Path, exception_dirs: list[str], v2: bool = True) -> None:
    isolation.sync_provider_isolation(
        root, ["Claude", "Opencode"],
        {"Claude": _claude_entry(), "Opencode": _opencode_entry(v2=v2)},
        SyncLog(), False,
        exceptions={"claude-expert": exception_dirs} if exception_dirs else {},
    )


def _triples(root: Path) -> list[tuple[str, str, str]]:
    return [
        (e["action"], e["resource"], e["effect"])
        for e in _read_json(root / "opencode.json")["permissions"]
    ]


def _both_forms(path: str, *actions: str) -> set[tuple[str, str, str]]:
    return {(a, r, "deny") for a in actions for r in (path, f"**/{path}")}


def test_opencode_v2_file_forms_without_exception(tmp_path: Path):
    _sync_v2(tmp_path, [])

    assert _both_forms("CLAUDE.md", "read", "edit") <= set(_triples(tmp_path))


def test_opencode_v2_file_forms_with_exception(tmp_path: Path):
    _sync_v2(tmp_path, [".claude/", "CLAUDE.md"])

    triples = set(_triples(tmp_path))
    assert _both_forms("CLAUDE.md", "edit") <= triples
    assert not _both_forms("CLAUDE.md", "read") & triples
    for private in (".claude/settings.local.json", ".claude/agent-meta-state.json"):
        assert _both_forms(private, "read", "edit") <= triples


def test_opencode_v2_existing_state_gets_root_forms_appended(tmp_path: Path):
    old = [[a, "**/CLAUDE.md", "deny"] for a in ("read", "edit")]
    (tmp_path / "opencode.json").write_text(
        json.dumps({"permissions": [
            {"action": a, "resource": r, "effect": e} for a, r, e in old
        ]}),
        encoding="utf-8",
    )
    (tmp_path / ".opencode").mkdir()
    (tmp_path / _OPENCODE_STATE).write_text(
        json.dumps({"isolation-v2": {"triples": old}}), encoding="utf-8"
    )

    _sync_v2(tmp_path, [])
    document = (tmp_path / "opencode.json").read_text(encoding="utf-8")
    state = (tmp_path / _OPENCODE_STATE).read_text(encoding="utf-8")
    triples = _triples(tmp_path)
    recorded = [tuple(t) for t in json.loads(state)["isolation-v2"]["triples"]]
    for action in ("read", "edit"):
        new = (action, "CLAUDE.md", "deny")
        assert triples.index(new) > triples.index((action, "**/CLAUDE.md", "deny"))
        assert new in recorded

    _sync_v2(tmp_path, [])
    assert (tmp_path / "opencode.json").read_text(encoding="utf-8") == document
    assert (tmp_path / _OPENCODE_STATE).read_text(encoding="utf-8") == state


@pytest.mark.parametrize("leave", ["rollback", "v1"])
def test_opencode_v2_keeps_identical_user_triple(tmp_path: Path, leave: str):
    user = {"action": "read", "resource": "CLAUDE.md", "effect": "deny"}
    (tmp_path / "opencode.json").write_text(
        json.dumps({"permissions": [user]}), encoding="utf-8"
    )
    _sync_v2(tmp_path, [])
    _sync_v2(tmp_path, [])
    assert _triples(tmp_path).count(("read", "CLAUDE.md", "deny")) == 1
    assert ("edit", "CLAUDE.md", "deny") in _triples(tmp_path)

    if leave == "rollback":
        isolation._rollback_opencode_isolation_v2(
            tmp_path, _full_registry(v2=True), SyncLog(), False,
        )
    else:
        _sync_v2(tmp_path, [], v2=False)

    document = _read_json(tmp_path / "opencode.json")
    assert document["permissions"] == [user]
    assert "isolation-v2" not in _state(tmp_path / _OPENCODE_STATE)
    if leave == "v1":
        for family in ("read", "edit"):
            assert "CLAUDE.md" not in document["permission"][family]
