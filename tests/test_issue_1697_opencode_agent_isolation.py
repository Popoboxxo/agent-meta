"""Issue #1697: OpenCode agent-level allow rules must not cancel isolation.

OpenCode merges agent rules AFTER the global config and evaluates last matching
rule wins. Generated agents used to carry blanket ``edit: allow`` (and v1
``read: allow``), overriding the global provider-isolation deny for exactly the
agents agent-meta generates. Fixed by:

* appending the isolation deny globs (hard, analysis, private paths) AFTER a
  blanket allow in the agent frontmatter, from the same source as the global
  block (``isolation.opencode_isolation_globs``);
* not emitting v1 ``read: allow`` any more (OpenCode's default; restores the
  built-in ``*.env`` ask);
* computing the effective (last-match) rule per generated agent for every
  isolation path, on v1 and v2.

Run: python3 -m pytest tests/test_issue_1697_opencode_agent_isolation.py -q
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import isolation, provider_transform  # noqa: E402
from lib.frontmatter import _parse_frontmatter_yaml  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.providers import load_provider_capabilities, load_providers_config  # noqa: E402

PROVIDER = "Opencode"
_CONFIG = {
    "ai-providers": ["Claude", PROVIDER, "Gemini"],
    "orchestrator": {"mode": "advisory"},
    "provider-isolation-exceptions": {"claude-expert": [".claude/"]},
}


def _registry(surface: str) -> dict:
    config = copy.deepcopy(_CONFIG)
    if surface == "v2":
        config["provider-options"] = {PROVIDER: {"surface-version": "v2"}}
    return load_providers_config(_REPO_ROOT, config)


def _render(content: str, role: str, surface: str) -> str:
    registry = _registry(surface)
    return provider_transform.transform_agent_content_for_provider(
        content, PROVIDER, role, role, "desc",
        f"1-generic/{role}.md@1.0.0", _CONFIG, _REPO_ROOT, _REPO_ROOT,
        _REPO_ROOT / f".opencode/agents/{role}.md", registry, SyncLog(),
        provider_capabilities=load_provider_capabilities(_REPO_ROOT),
    )


def _templates() -> list[tuple[str, str]]:
    templates = []
    for path in sorted((_REPO_ROOT / "agents" / "1-generic").glob("*.md")):
        if path.name.startswith("_"):
            continue
        templates.append((path.stem, path.read_text(encoding="utf-8")))
    return templates


def _wildcard_match(pattern: str, resource: str) -> bool:
    """OpenCode wildcard matching: ``*`` zero or more chars, ``?`` exactly one."""
    regex = "".join(
        ".*" if ch == "*" else "." if ch == "?" else re.escape(ch)
        for ch in pattern
    )
    return re.fullmatch(regex, resource) is not None


def _concrete_path(glob: str) -> str:
    if glob.endswith("/**"):
        return f"{glob[:-3]}/probe.txt"
    if glob.startswith("**/"):
        return f"sub/{glob[3:]}"
    if glob.endswith("**"):
        return f"{glob[:-2]}probe.txt"
    return glob


def _v1_rule_items(value) -> list[tuple[str, str]]:
    if isinstance(value, str):
        return [("*", value)]
    if isinstance(value, dict):
        return [(str(k), str(v)) for k, v in value.items()]
    return []


def _effective_v1(global_doc: dict, agent_fm: dict, action: str, resource: str):
    rules = _v1_rule_items((global_doc.get("permission") or {}).get(action))
    agent_perms = agent_fm.get("permission") or {}
    rules += _v1_rule_items(agent_perms.get(action))
    decision = None
    for pattern, effect in rules:
        if _wildcard_match(pattern, resource):
            decision = effect
    return decision


def _effective_v2(global_doc: dict, agent_fm: dict, action: str, resource: str):
    rules = list(global_doc.get("permissions") or [])
    rules += list(agent_fm.get("permissions") or [])
    decision = None
    for entry in rules:
        if not isinstance(entry, dict):
            continue
        if entry.get("action") != action:
            continue
        if _wildcard_match(str(entry.get("resource", "")), resource):
            decision = entry.get("effect")
    return decision


def _global_doc(tmp_path: Path, surface: str) -> dict:
    registry = _registry(surface)
    providers = _CONFIG["ai-providers"]
    isolation.sync_provider_isolation(
        tmp_path, providers, registry, SyncLog(), False,
        agent_meta_root=_REPO_ROOT,
        exceptions=isolation.isolation_exceptions(_CONFIG),
    )
    return json.loads((tmp_path / "opencode.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("surface", ["v1", "v2"])
def test_every_generated_agent_effective_isolation_rules_match_global(
    tmp_path: Path, surface: str,
):
    """Effective (last-match) rule for every isolation path must stay global."""
    global_doc = _global_doc(tmp_path, surface)
    registry = _registry(surface)
    capabilities = load_provider_capabilities(_REPO_ROOT)
    globs = isolation.opencode_isolation_globs(
        PROVIDER, registry, _CONFIG, agent_meta_root=_REPO_ROOT,
        capabilities=capabilities, bare_file_forms=(surface == "v2"),
    )
    assert globs["edit"], "precondition: isolation rules exist for Opencode"
    paths = sorted({_concrete_path(g) for g in globs["edit"]})

    for role, content in _templates():
        fm = _parse_frontmatter_yaml(_render(content, role, surface))
        for action in ("read", "edit"):
            for resource in paths:
                if surface == "v1":
                    expected = _effective_v1(global_doc, {}, action, resource)
                    actual = _effective_v1(global_doc, fm, action, resource)
                else:
                    expected = _effective_v2(global_doc, {}, action, resource)
                    actual = _effective_v2(global_doc, fm, action, resource)
                assert actual == expected, (
                    f"{surface}/{role}: agent rule changed effective {action} "
                    f"decision for {resource!r} from {expected!r} to {actual!r}"
                )

    # The hard/analysis/private expectations themselves: hard and private are
    # fully denied, analysis dirs deny edit only.
    hard_paths = {_concrete_path(g) for g in globs["full_deny"]}
    edit_paths = {_concrete_path(g) for g in globs["edit"]}
    for resource in hard_paths:
        for action in ("read", "edit"):
            if surface == "v1":
                assert _effective_v1(global_doc, {}, action, resource) == "deny"
            else:
                assert _effective_v2(global_doc, {}, action, resource) == "deny"
    for resource in edit_paths:
        if surface == "v1":
            assert _effective_v1(global_doc, {}, "edit", resource) == "deny"
        else:
            assert _effective_v2(global_doc, {}, "edit", resource) == "deny"


@pytest.mark.parametrize("surface", ["v1", "v2"])
def test_write_agent_gets_isolation_denies_after_blanket_edit_allow(
    tmp_path: Path, surface: str,
):
    writer = (
        "---\nname: template-developer\ndescription: d\n"
        "tools:\n  - Read\n  - Write\n  - Edit\n  - Bash\n---\nbody\n"
    )
    fm = _parse_frontmatter_yaml(_render(writer, "developer", surface))
    registry = _registry(surface)
    globs = isolation.opencode_isolation_globs(
        PROVIDER, registry, _CONFIG, agent_meta_root=_REPO_ROOT,
        capabilities=load_provider_capabilities(_REPO_ROOT),
        bare_file_forms=(surface == "v2"),
    )["edit"]

    if surface == "v1":
        edit = fm["permission"]["edit"]
        assert isinstance(edit, dict)
        assert list(edit)[0] == "*" and edit["*"] == "allow"
        for glob in globs:
            assert edit[glob] == "deny"
        assert globs == list(edit)[1:]
    else:
        entries = fm["permissions"]
        allow_positions = [
            i for i, e in enumerate(entries)
            if e.get("action") == "edit" and e.get("effect") == "allow"
        ]
        assert allow_positions, entries
        for glob in globs:
            deny_positions = [
                i for i, e in enumerate(entries)
                if (e.get("action"), e.get("resource"), e.get("effect"))
                == ("edit", glob, "deny")
            ]
            assert deny_positions, (glob, entries)
            assert min(deny_positions) > max(allow_positions), (
                "the isolation deny must come after the blanket edit allow"
            )


@pytest.mark.parametrize("surface", ["v1", "v2"])
def test_primary_orchestrator_still_gets_read_allow_stripped(surface: str):
    content = (
        "---\nname: template-orchestrator\ndescription: d\n"
        "tools:\n  - Read\n  - Write\n  - Edit\n---\nbody\n"
    )
    fm = _parse_frontmatter_yaml(_render(content, "orchestrator", surface))
    if surface == "v1":
        assert "read" not in fm["permission"], fm["permission"]
        assert fm["permission"]["edit"] != "allow"
    else:
        assert not any(
            e.get("action") == "read" for e in fm["permissions"]
        ), fm["permissions"]


def test_v1_never_emits_blanket_read_allow():
    """Issue #1697 proposal 2: v1 default read allow is no longer emitted."""
    for role, content in _templates():
        fm = _parse_frontmatter_yaml(_render(content, role, "v1"))
        assert "read" not in (fm.get("permission") or {}), (
            f"{role}: v1 must not emit read: allow (cancels *.env ask)"
        )


def test_mechanism_less_active_provider_gets_no_agent_isolation_denies():
    """#1697: a provider without isolation-mechanism must not get agent denies.

    ``sync_provider_isolation`` skips providers that declare no
    ``isolation-mechanism`` (e.g. Mammouth), so the agent-side glob resolver
    must return nothing for them as well — otherwise the transform appends
    deny globs that no global isolation block backs.
    """
    config = {
        "ai-providers": ["Claude", "Opencode", "Mammouth"],
        "orchestrator": {"mode": "advisory"},
        "provider-isolation-exceptions": {"claude-expert": [".claude/"]},
    }
    registry = load_providers_config(_REPO_ROOT, config)
    capabilities = load_provider_capabilities(_REPO_ROOT)
    assert registry["Mammouth"].get("isolation-mechanism") is None

    assert isolation.resolve_provider_isolation_paths(
        "Mammouth", registry, config, agent_meta_root=_REPO_ROOT,
        capabilities=capabilities,
    ) == ([], [], [])
    assert isolation.opencode_isolation_globs(
        "Mammouth", registry, config, agent_meta_root=_REPO_ROOT,
        capabilities=capabilities,
    ) == {"analysis": [], "full_deny": [], "edit": []}

    # Opencode still gets its globs in the same active set.
    opencode_globs = isolation.opencode_isolation_globs(
        "Opencode", registry, config, agent_meta_root=_REPO_ROOT,
        capabilities=capabilities,
    )
    assert opencode_globs["edit"]

    writer = (
        "---\nname: template-developer\ndescription: d\n"
        "tools:\n  - Read\n  - Write\n  - Edit\n  - Bash\n---\nbody\n"
    )
    rendered = provider_transform.transform_agent_content_for_provider(
        writer, "Mammouth", "developer", "developer", "desc",
        "1-generic/developer.md@1.0.0", config, _REPO_ROOT, _REPO_ROOT,
        _REPO_ROOT / ".mammouth/agents/developer.md", registry, SyncLog(),
        provider_capabilities=capabilities,
    )
    fm = _parse_frontmatter_yaml(rendered)
    assert fm["permission"]["edit"] == "allow", (
        "mechanism-less provider must not get isolation deny globs appended"
    )


# ---------------------------------------------------------------------------
# v1 output is frozen: permission map, agent frontmatter and state literals
# ---------------------------------------------------------------------------

_V1_GLOBS_EXCEPTION = [
    ".claude/**", "**/CLAUDE.md", ".gemini/**", ".claude/agent-memory/**",
    ".claude/agent-memory-local/**", "**/.claude/settings.local.json",
    "**/.claude/agent-meta-state.json",
]
_V1_GLOBS_PLAIN = [".claude/**", "**/CLAUDE.md", ".gemini/**"]
_USER_PERMISSION = {"read": {"CLAUDE.md": "deny"}}


def _json_text(document: dict) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


@pytest.mark.parametrize("exception, user_entry", [(True, True), (False, False)])
def test_v1_output_is_unchanged(
    tmp_path: Path, monkeypatch, exception: bool, user_entry: bool,
):
    if not exception:
        monkeypatch.delitem(_CONFIG, "provider-isolation-exceptions")
    globs = _V1_GLOBS_EXCEPTION if exception else _V1_GLOBS_PLAIN
    settings = tmp_path / "opencode.json"
    state_path = tmp_path / ".opencode" / "agent-meta-state.json"
    if user_entry:
        settings.write_text(_json_text({"permission": _USER_PERMISSION}), encoding="utf-8")

    read = dict(_USER_PERMISSION["read"]) if user_entry else {}
    if exception:
        read[".claude/**"] = "allow"
    read.update({g: "deny" for g in globs if not (exception and g == ".claude/**")})
    expected_settings = _json_text(
        {"permission": {"read": read, "edit": {g: "deny" for g in globs}}}
    )
    expected_state = {
        "isolation-deny": globs,
        "_agent-meta": "agent-meta managed — do not edit manually",
    }
    if exception:
        expected_state["isolation-read-allow"] = [".claude/**"]
    writer = (
        "---\nname: template-developer\ndescription: d\n"
        "tools:\n  - Read\n  - Write\n  - Edit\n  - Bash\n---\nbody\n"
    )

    for _ in range(2):
        _global_doc(tmp_path, "v1")
        assert settings.read_text(encoding="utf-8") == expected_settings
        assert state_path.read_text(encoding="utf-8") == _json_text(expected_state)
        permission = _parse_frontmatter_yaml(_render(writer, "developer", "v1"))["permission"]
        assert list(permission) == ["edit", "bash"]
        assert list(permission["edit"].items()) == (
            [("*", "allow")] + [(g, "deny") for g in globs]
        )

    isolation._rollback_opencode_isolation_deny(tmp_path, SyncLog(), False)

    remaining = json.loads(settings.read_text(encoding="utf-8"))
    assert remaining.get("permission", {}) == (_USER_PERMISSION if user_entry else {})
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert "isolation-deny" not in state
    assert "isolation-read-allow" not in state


# ---------------------------------------------------------------------------
# v2 file entries apply at the root and nested, globally and per agent
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("resource, read, edit", [
    ("CLAUDE.md", "deny", "deny"),
    ("sub/CLAUDE.md", "deny", "deny"),
    (".claude/settings.local.json", "deny", "deny"),
    ("MY_CLAUDE.md", None, None),
    ("docs/CLAUDE.md.bak", None, None),
    (".claude/settings.json", None, "deny"),
])
def test_v2_effective_file_rules(tmp_path: Path, resource: str, read, edit):
    global_doc = _global_doc(tmp_path, "v2")
    writer = (
        "---\nname: template-developer\ndescription: d\n"
        "tools:\n  - Read\n  - Write\n  - Edit\n  - Bash\n---\nbody\n"
    )
    fm = _parse_frontmatter_yaml(_render(writer, "developer", "v2"))

    assert _effective_v2(global_doc, {}, "read", resource) == read
    assert _effective_v2(global_doc, {}, "edit", resource) == edit
    assert _effective_v2(global_doc, fm, "edit", resource) == (edit or "allow")
