"""Render-side tests for project-context injection (issue #1187).

Shared by T4-T10. Each task adds its own section; keep section boundaries so
later tasks can append without disturbing existing tests.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "scripts"))

from lib.agent_sync import _build_provider_vars  # noqa: E402
from lib.config import _PROJECT_CONTEXT_POINTER_TEXTS  # noqa: E402


# ---------------------------------------------------------------------------
# T4 — provider_vars
# ---------------------------------------------------------------------------


def test_provider_vars_default_injected_true_without_config():
    """No config/scope: conservative default is injected=true + mode=all.

    Backward compatibility for tests/test_orchestrator_name_dispatch.py:56.
    """
    merged = _build_provider_vars(
        {}, "Claude", {"PROJECT_CONTEXT": "P"}, _ROOT, active_set=frozenset()
    )
    assert merged["PROJECT_CONTEXT_INJECTED"] == "true"
    assert merged["PROJECT_CONTEXT_MODE"] == "all"


def test_provider_vars_carry_scope_from_variables():
    """A resolved scope travels through; INJECTED stays true here (T5 decides
    the per-role value)."""
    scope = {
        "mode": "core",
        "whitelist": ["developer"],
        "orchestrator": "inherit",
        "orchestrator_roles": ("orchestrator",),
        "pointer_text": _PROJECT_CONTEXT_POINTER_TEXTS["en"],
        "pointer_language": "en",
        "present": True,
    }
    merged = _build_provider_vars(
        {}, "Claude", {"_PROJECT_CONTEXT_SCOPE": scope}, _ROOT,
        active_set=frozenset(),
    )
    assert merged["PROJECT_CONTEXT_INJECTED"] == "true"
    assert merged["PROJECT_CONTEXT_MODE"] == "core"


def test_provider_vars_carry_formatted_pointer_per_provider():
    """The per-provider context file is substituted into the pointer, and a
    configured German pointer_text stays German (D8)."""
    cases = [
        ("Claude", "CLAUDE.md", None, "Project context"),
        ("Gemini", "AGENTS.md", None, "Project context"),
        ("Opencode", ".continue/rules/project-context.md",
         _PROJECT_CONTEXT_POINTER_TEXTS["de"], "Projektkontext"),
    ]
    for provider, context_file, pointer_text, expected_lead in cases:
        variables = {}
        if pointer_text is not None:
            variables["_PROJECT_CONTEXT_SCOPE"] = {"pointer_text": pointer_text}
        merged = _build_provider_vars(
            {"context_file": context_file}, provider, variables, _ROOT,
            active_set=frozenset(),
        )
        pointer = merged["_PROJECT_CONTEXT_POINTER"]
        assert context_file in pointer
        assert "{context_file}" not in pointer
        assert pointer.startswith(expected_lead)


# ---------------------------------------------------------------------------
# T5 — matrix / apply_scope
# ---------------------------------------------------------------------------


def _t5_impl():
    """Lazy imports: before T5 lands only these tests fail, T4 stays green."""
    from lib.config import project_context_injected_for_role
    from lib.agent_sync import apply_project_context_scope

    return project_context_injected_for_role, apply_project_context_scope


def _pc_scope(mode="all", whitelist=(), orchestrator="inherit",
              orchestrator_roles=("orchestrator",)):
    """Minimal resolved scope (spec §3.1) for matrix/scope tests."""
    return {
        "mode": mode,
        "whitelist": list(whitelist),
        "orchestrator": orchestrator,
        "orchestrator_roles": tuple(orchestrator_roles),
        "pointer_text": _PROJECT_CONTEXT_POINTER_TEXTS["en"],
        "pointer_language": "en",
        "present": True,
    }


# (mode, whitelist, orchestrator, role, expected) — spec §3.1 tables.
_MATRIX_CASES = [
    # all: everyone, except orchestrator roles when exclude wins (D6).
    ("all", (), "inherit", "developer", True),
    ("all", (), "inherit", "orchestrator", True),
    ("all", (), "exclude", "developer", True),
    ("all", (), "exclude", "orchestrator", False),
    # core: nobody, unless include promotes the orchestrator set.
    ("core", (), "inherit", "orchestrator", False),
    ("core", (), "include", "orchestrator", True),
    ("core", (), "include", "developer", False),
    # core+orchestrator: only the orchestrator set; exclude degenerates to core.
    ("core+orchestrator", (), "inherit", "orchestrator", True),
    ("core+orchestrator", (), "inherit", "developer", False),
    ("core+orchestrator", (), "exclude", "orchestrator", False),
    # core+whitelist: only the whitelist; orchestrator set only with include.
    ("core+whitelist", ("developer",), "inherit", "developer", True),
    ("core+whitelist", ("developer",), "inherit", "orchestrator", False),
    ("core+whitelist", ("developer",), "inherit", "planner", False),
    ("core+whitelist", ("developer",), "include", "orchestrator", True),
    ("core+whitelist", ("developer",), "exclude", "orchestrator", False),
    # A whitelisted role that is also a primary-role stays included on inherit.
    ("core+whitelist", ("orchestrator", "developer"), "inherit",
     "orchestrator", True),
]


@pytest.mark.parametrize(
    "mode, whitelist, orchestrator, role, expected",
    _MATRIX_CASES,
    ids=[f"{c[0]}-{c[2]}-{c[3]}" for c in _MATRIX_CASES],
)
def test_injection_matrix(mode, whitelist, orchestrator, role, expected):
    """Pure decision matrix from spec §3.1 (all mode × orchestrator combos)."""
    decision, _ = _t5_impl()
    scope = _pc_scope(mode, whitelist, orchestrator)
    assert decision(scope, role) is expected


def test_injection_matrix_uses_overridden_orchestrator_roles():
    """D5: an override replaces the default set — no silent mixing in."""
    decision, _ = _t5_impl()
    scope = _pc_scope(
        "core+orchestrator", orchestrator_roles=("senior-developer",))
    assert decision(scope, "senior-developer") is True
    assert decision(scope, "orchestrator") is False


def test_injection_matrix_empty_orchestrator_roles():
    """D5: an explicitly empty orchestrator set injects nothing."""
    decision, _ = _t5_impl()
    scope = _pc_scope("core+orchestrator", orchestrator_roles=())
    for role in ("orchestrator", "senior-developer", "developer"):
        assert decision(scope, role) is False


def test_apply_scope_blanks_context_for_excluded_role():
    """Excluded roles lose their paragraph and carry injected=false."""
    _, apply_scope = _t5_impl()
    merged = {"PROJECT_CONTEXT": "PARA", "PROJECT_CONTEXT_INJECTED": "true"}
    result = apply_scope(merged, "developer", _pc_scope("core"))
    assert result is False
    assert merged["PROJECT_CONTEXT"] == ""
    assert merged["PROJECT_CONTEXT_INJECTED"] == "false"


def test_apply_scope_keeps_paragraph_for_included_role():
    """Included roles keep their paragraph and carry injected=true."""
    _, apply_scope = _t5_impl()
    merged = {"PROJECT_CONTEXT": "PARA", "PROJECT_CONTEXT_INJECTED": "false"}
    result = apply_scope(merged, "developer", _pc_scope("all"))
    assert result is True
    assert merged["PROJECT_CONTEXT"] == "PARA"
    assert merged["PROJECT_CONTEXT_INJECTED"] == "true"


def test_apply_scope_does_not_mutate_shared_variables():
    """The caller's variables dict keeps PROJECT_CONTEXT (no role leakage)."""
    _, apply_scope = _t5_impl()
    variables = {"PROJECT_CONTEXT": "PARA", "PROJECT_CONTEXT_INJECTED": "true"}
    merged = dict(variables)
    apply_scope(merged, "developer", _pc_scope("core"))
    assert variables["PROJECT_CONTEXT"] == "PARA"
    assert variables["PROJECT_CONTEXT_INJECTED"] == "true"


# ---------------------------------------------------------------------------
# T6 — pointer
# ---------------------------------------------------------------------------

# The English default is a single source of truth in config.py (D8). Keep this
# copy in the TEST only as the expected value; the renderer must not duplicate
# the sentence (test_pointer_line_text_is_exact).
_T6_EXPECTED_EN = (
    "Project context: read `{context_file}` first — it is the single source "
    "for project-specific facts (embedded here only when "
    "`project-context-injection.mode` includes this role)."
)


def _t6_impl():
    """Lazy imports: T6 helpers stay importable before T6 lands (T4/T5 green)."""
    from lib.agent_sync import insert_project_context_pointer
    from lib.config import resolve_project_context_scope
    from lib.log import SyncLog
    from lib.providers import load_providers_config

    return insert_project_context_pointer, resolve_project_context_scope, SyncLog, load_providers_config


def _t6_scope(section):
    """Resolve a project-context-injection config section into a scope dict."""
    _, resolve_scope, _, load_providers = _t6_impl()
    return resolve_scope(
        {"project-context-injection": section}, _ROOT,
        provider_config=load_providers(_ROOT))


def _t6_pointer_text(scope, provider):
    """Format a provider's pointer exactly as the renderer seam does (T4)."""
    from lib.agent_sync import _build_provider_vars
    from lib.providers import load_providers_config

    pc = dict(load_providers_config(_ROOT)[provider])
    merged = _build_provider_vars(
        pc, provider, {"_PROJECT_CONTEXT_SCOPE": scope}, _ROOT,
        active_set=frozenset())
    return merged["_PROJECT_CONTEXT_POINTER"]


@pytest.fixture(scope="module")
def t6_core_run(tmp_path_factory):
    """One real Claude render in core+whitelist (only ``planner`` injected).

    Covers all three fallback groups plus label cleanup in a single run:
    developer (</context>), intern-developer (</workflow>), mammouth-expert
    (EOF + note), orchestrator (dangling label). German is the configured
    pointer language, so the German default is exercised end-to-end.
    """
    from lib.config import resolve_project_context_scope
    from lib.log import SyncLog
    from lib.providers import load_providers_config
    from lib.agent_sync import sync_agents_for_provider

    provider_config = load_providers_config(_ROOT)
    scope = resolve_project_context_scope(
        {"project-context-injection": {
            "mode": "core+whitelist", "whitelist": ["planner"],
            "pointer-language": "de",
        }},
        _ROOT, provider_config=provider_config)
    config = {"project": {"name": "T6"}, "platforms": []}
    variables = {
        "PROJECT_CONTEXT": "PARA", "COMMUNICATION_LANGUAGE": "Deutsch",
        "_PROJECT_CONTEXT_SCOPE": scope,
    }
    project_root = tmp_path_factory.mktemp("t6-core")
    log = SyncLog()
    sync_agents_for_provider(
        _ROOT, project_root, config, variables, log, dry_run=False,
        provider="Claude", provider_config=provider_config)
    artifacts = {
        path.stem: path.read_text(encoding="utf-8")
        for path in (project_root / ".claude" / "agents").glob("*.md")
    }
    return {
        "artifacts": artifacts,
        "log": log,
        "pointer": scope["pointer_text"].format(context_file="CLAUDE.md"),
    }


def test_pointer_line_text_is_exact():
    """The English default is one line in config.py; no renderer-local copy."""
    insert, _, _, _ = _t6_impl()
    assert insert is not None
    assert _PROJECT_CONTEXT_POINTER_TEXTS["en"] == _T6_EXPECTED_EN
    assert "\n" not in _T6_EXPECTED_EN
    assert "`{context_file}`" in _T6_EXPECTED_EN
    source = (_ROOT / "scripts" / "lib" / "agent_sync.py").read_text(encoding="utf-8")
    assert "it is the single source for" not in source


def test_pointer_german_default_used(t6_core_run):
    """A German scope renders the German default (no English leak, D8)."""
    content = t6_core_run["artifacts"]["developer"]
    assert "Projektkontext: lies zuerst `CLAUDE.md`" in content
    assert "Project context: read" not in content


def test_pointer_text_override_used_verbatim():
    """``pointer-text`` wins verbatim over both language defaults."""
    insert, _, SyncLog, _ = _t6_impl()
    scope = _t6_scope({
        "mode": "core+whitelist", "whitelist": ["planner"],
        "pointer-text": "See `{context_file}` for project facts.",
    })
    pointer = _t6_pointer_text(scope, "Claude")
    assert pointer == "See `CLAUDE.md` for project facts."
    rendered = insert("<context>\nfoo\n</context>\n", pointer, "developer",
                      "developer.md", SyncLog())
    assert "See `CLAUDE.md` for project facts." in rendered.splitlines()
    assert "Project context" not in rendered
    assert "Projektkontext" not in rendered


def test_pointer_uses_resolved_context_file_per_provider():
    """Each provider's pointer names its own resolved ``context_file``."""
    scope = _t6_scope({"mode": "core"})
    expected = {
        "Claude": "CLAUDE.md",
        "Gemini": "AGENTS.md",
        "Opencode": "AGENTS.md",
        "Continue": ".continue/rules/project-context.md",
    }
    for provider, context_file in expected.items():
        pointer = _t6_pointer_text(scope, provider)
        assert f"`{context_file}`" in pointer, (provider, pointer)
        assert "{context_file}" not in pointer


def test_pointer_inserted_at_end_of_context_section(t6_core_run):
    """developer: exactly one pointer line immediately before the last </context>."""
    content = t6_core_run["artifacts"]["developer"]
    lines = content.splitlines()
    pointer = t6_core_run["pointer"]
    at = lines.index(pointer)
    close = max(i for i, line in enumerate(lines) if line.strip() == "</context>")
    assert at < close
    assert content.count(pointer) == 1


def test_pointer_inserted_before_workflow_when_no_context_section(t6_core_run):
    """intern-developer: no <context>, so the pointer goes before </workflow>."""
    content = t6_core_run["artifacts"]["intern-developer"]
    lines = content.splitlines()
    pointer = t6_core_run["pointer"]
    assert "<context>" not in content
    at = lines.index(pointer)
    close = max(i for i, line in enumerate(lines) if line.strip() == "</workflow>")
    assert at < close
    assert content.count(pointer) == 1


def test_pointer_appended_at_eof_with_note(t6_core_run):
    """Neither section: pointer at EOF plus an explicit log note."""
    content = t6_core_run["artifacts"]["mammouth-expert"]
    pointer = t6_core_run["pointer"]
    assert "<context>" not in content and "</workflow>" not in content
    lines = content.splitlines()
    assert lines.index(pointer) >= len(lines) - 3
    notes = " ".join(t6_core_run["log"].infos)
    assert ("no <context>/</workflow> in mammouth-expert.md — "
            "pointer appended at EOF") in notes


def test_dangling_project_context_label_is_removed(t6_core_run):
    """A blanked ``**Project context:**`` label line leaves no empty header."""
    content = t6_core_run["artifacts"]["orchestrator"]
    assert "**Project context:**" not in content


def test_no_pointer_when_injected(t6_core_run):
    """Whitelisted (injected) roles keep their paragraph and get no pointer."""
    pointer = t6_core_run["pointer"]
    planner = t6_core_run["artifacts"]["planner"]
    assert "PARA" in planner
    assert pointer not in planner


def test_exactly_one_pointer_per_excluded_role(t6_core_run):
    """Every excluded role has exactly one pointer; injected roles have none.

    The run covers all three fallback groups (developer, intern-developer,
    mammouth-expert).
    """
    pointer = t6_core_run["pointer"]
    artifacts = t6_core_run["artifacts"]
    assert "<context>" in artifacts["developer"]
    assert "<context>" not in artifacts["intern-developer"]
    assert "</workflow>" in artifacts["intern-developer"]
    assert "<context>" not in artifacts["mammouth-expert"]
    assert "</workflow>" not in artifacts["mammouth-expert"]
    excluded = 0
    for role, content in artifacts.items():
        count = content.count(pointer)
        if role == "planner":
            assert count == 0, role
        else:
            assert count == 1, (role, count)
            excluded += 1
    assert excluded >= 3


# ---------------------------------------------------------------------------
# T7 — log
# ---------------------------------------------------------------------------

# Three roles that each carry a ``{{PROJECT_CONTEXT}}`` placeholder in their
# template, so every excluded role contributes a positive paragraph delta.
_T7_ROLES = ("developer", "planner", "bug-feature-analyzer")

# A paragraph deliberately longer than the pointer line so that "chars saved"
# is a positive number (as in a real sync) and the accounting is deterministic.
_T7_PARA = (
    "Project context: this is a deliberately long paragraph used to make the "
    "delta accounting positive and deterministic in the T7 log-line tests. "
    "It stands in for a real project description and is longer than the "
    "pointer line, so 'chars saved' resolves to a positive number."
)


def _t7_impl():
    """Lazy imports for the T7 log seam (T4-T6 stay importable/unchanged)."""
    from lib.agent_sync import sync_agents_for_provider
    from lib.config import resolve_project_context_scope
    from lib.log import SyncLog
    from lib.providers import load_providers_config

    return sync_agents_for_provider, resolve_project_context_scope, SyncLog, load_providers_config


def _t7_run(mode_cfg, tmp_path, dry_run=False, para=None):
    """Run one real Claude sync over the controlled 3-role set; return (scope, log)."""
    sync, resolve_scope, SyncLog, load_providers = _t7_impl()
    provider_config = load_providers(_ROOT)
    scope = resolve_scope(
        {"project-context-injection": dict(mode_cfg)}, _ROOT,
        provider_config=provider_config)
    config = {"project": {"name": "T7"}, "platforms": [], "roles": list(_T7_ROLES)}
    variables = {
        "PROJECT_CONTEXT": para if para is not None else _T7_PARA,
        "COMMUNICATION_LANGUAGE": "English",
        "_PROJECT_CONTEXT_SCOPE": scope,
    }
    log = SyncLog()
    sync(
        _ROOT, tmp_path / "root", config, variables, log, dry_run=dry_run,
        provider="Claude", provider_config=provider_config)
    return scope, log


def _t7_log_line(log):
    """Return the single delta log line (distinct from the EOF-pointer note)."""
    matches = [
        info for info in log.infos
        if "project-context-injection" in info and "mode=" in info
    ]
    assert len(matches) == 1, matches
    return matches[0]


def test_log_line_format_all_mode(tmp_path):
    """All mode logs the exact AC6 format with a zero pointer/savings delta."""
    line = _t7_log_line(_t7_run({"mode": "all"}, tmp_path)[1])
    expected = (
        f"mode=all injected={len(_T7_ROLES)}/{len(_T7_ROLES)} roles, "
        "pointer=0, chars saved=0 (vs mode=all)"
    )
    assert expected in line, line


def test_log_line_counts_pointer_and_savings(tmp_path):
    """Core mode: pointer count = excluded roles; savings = Σpara - Σpointer."""
    scope, log = _t7_run({"mode": "core"}, tmp_path)
    line = _t7_log_line(log)
    pointer = scope["pointer_text"].format(context_file="CLAUDE.md")
    expected_saved = len(_T7_ROLES) * len(_T7_PARA) - len(_T7_ROLES) * len(pointer)
    expected = (
        f"mode=core injected=0/{len(_T7_ROLES)} roles, "
        f"pointer={len(_T7_ROLES)}, chars saved={expected_saved} (vs mode=all)"
    )
    assert expected in line, (line, expected)


def test_log_line_chars_saved_is_zero_for_all(tmp_path):
    """All mode saves exactly 0 — no 'approximate' or signed value."""
    line = _t7_log_line(_t7_run({"mode": "all"}, tmp_path)[1])
    assert "chars saved=0 (vs mode=all)" in line, line
    assert "chars saved=-" not in line, line


def test_log_line_emitted_in_dry_run(tmp_path):
    """--check (dry_run) emits the very same delta line as a real write."""
    _, dry_log = _t7_run({"mode": "core"}, tmp_path / "dry", dry_run=True)
    _, real_log = _t7_run({"mode": "core"}, tmp_path / "real", dry_run=False)
    assert _t7_log_line(dry_log) == _t7_log_line(real_log)


# ---------------------------------------------------------------------------
# T8 — render contracts per mode (AC2, AC3, AC4, AC5)
# ---------------------------------------------------------------------------

# A distinctive marker we inject as PROJECT_CONTEXT; counting it in a rendered
# artifact tells us exactly how many project-context blocks survived.
_T8_PARA = "T8_MARKER_PROJECT_CONTEXT_PARAGRAPH_2026"

# The eight roles named in the plan's T8 contract matrix. Two of them
# (knowledge-curator, knowledge-migrator) sit behind activation groups, which
# _render_run enables explicitly (see below).
_T8_ROLES = (
    "developer", "orchestrator", "ui-ux-designer", "bug-feature-analyzer",
    "knowledge-curator", "knowledge-migrator", "intern-developer",
    "mammouth-expert",
)


def _render_run(config, tmp_path, roles=None, para=_T8_PARA,
                provider="Claude", provider_config=None):
    """Render a controlled role set through the real per-role sync path.

    Pattern from tests/test_template_slimming_equivalence.py:1191-1240:
    ``config`` is passed directly instead of via ``load_config``; variables are
    produced by the real ``build_variables`` (so config -> scope resolution and
    its D6/D8 warnings are exercised), and every role goes through the
    production ``_compose_role_content`` -> ``_apply_content_pipeline`` ->
    ``_finalize_agent_content`` chain inside ``sync_agents_for_provider``.
    That loop also applies the per-role scope (T5) and pointer (T6), which is
    why the full sync function is used rather than rebuilding the pipeline by
    hand.

    ``provider_config`` optionally re-resolves the scope against a fake
    provider registry (to exercise primary-role derivation at render level);
    the actual sync always uses the real registry. Returns a dict exposing the
    artifacts, build warnings, log, resolved scope and the formatted pointer.
    """
    from lib.config import build_variables, resolve_project_context_scope
    from lib.log import SyncLog
    from lib.providers import load_providers_config
    from lib.agent_sync import sync_agents_for_provider

    roles = tuple(roles) if roles is not None else _T8_ROLES
    full = {
        "project": {"name": "T8"},
        "platforms": [],
        "roles": list(roles),
        "variables": {"PROJECT_CONTEXT": para},
        # Enable the two activation groups gating contract roles.
        "knowledge-engine": {"enabled": True},
        "systems-engineering": {"enabled": True},
    }
    full.update(config)  # `config` may override any base key, incl. the section
    # Keep the marker under our control even if a caller replaced `variables`.
    full.setdefault("variables", {})["PROJECT_CONTEXT"] = para

    variables, warnings = build_variables(full, _ROOT, tmp_path)
    if provider_config is not None:
        variables["_PROJECT_CONTEXT_SCOPE"] = resolve_project_context_scope(
            full, _ROOT, provider_config=provider_config,
            communication_language=variables.get("COMMUNICATION_LANGUAGE"),
            warn_sink=warnings,
        )
        variables["PROJECT_CONTEXT_MODE"] = (
            variables["_PROJECT_CONTEXT_SCOPE"]["mode"])

    real_provider_config = load_providers_config(_ROOT)
    log = SyncLog()
    sync_agents_for_provider(
        _ROOT, tmp_path / "project", full, variables, log,
        dry_run=False, provider=provider, provider_config=real_provider_config,
    )
    artifacts = {
        path.stem: path.read_text(encoding="utf-8")
        for path in (tmp_path / "project").rglob("*.md")
        if path.stem in roles
    }
    scope = variables["_PROJECT_CONTEXT_SCOPE"]
    context_file = real_provider_config[provider]["context_file"]
    return {
        "artifacts": artifacts,
        "warnings": warnings,
        "log": log,
        "scope": scope,
        "pointer": scope["pointer_text"].format(context_file=context_file),
    }


def _render(role, config, tmp_path):
    """Return one rendered artifact (plan T8 render-helper signature)."""
    return _render_run(config, tmp_path)["artifacts"][role]


def _pc_warnings(run):
    """Only the once-per-run project-context-injection warnings."""
    return [w for w in run["warnings"] if "project-context-injection." in w]


def test_all_matches_default_absent_key(tmp_path):
    """AC2: an absent section and explicit mode=all render byte-identically."""
    absent = _render_run({}, tmp_path / "absent")["artifacts"]
    explicit = _render_run(
        {"project-context-injection": {"mode": "all"}},
        tmp_path / "explicit",
    )["artifacts"]
    for role in _T8_ROLES:
        assert role in absent and role in explicit, role
        assert absent[role] == explicit[role], role
    # The single-role helper renders the same bytes as the full-run helper.
    assert _render("developer", {}, tmp_path / "helper") == absent["developer"]


def test_core_renders_zero_blocks(tmp_path):
    """AC3: core embeds zero paragraphs and exactly one pointer per role."""
    run = _render_run({"project-context-injection": {"mode": "core"}}, tmp_path)
    for role in _T8_ROLES:
        content = run["artifacts"][role]
        assert content.count(_T8_PARA) == 0, role
        assert content.count(run["pointer"]) == 1, role


def test_core_whitelist_only_whitelisted_roles(tmp_path):
    """AC4: only whitelisted roles keep the block; inherit adds no orchestrator."""
    run = _render_run(
        {"project-context-injection": {
            "mode": "core+whitelist", "whitelist": ["developer"]}},
        tmp_path,
        roles=_T8_ROLES + ("planner",),
    )
    artifacts = run["artifacts"]
    assert artifacts["developer"].count(_T8_PARA) >= 1
    assert run["pointer"] not in artifacts["developer"]
    # `planner` is not whitelisted; `orchestrator` is excluded because inherit
    # is the mode default (it does NOT promote the orchestrator set).
    for role in ("planner", "orchestrator"):
        assert artifacts[role].count(_T8_PARA) == 0, role
        assert artifacts[role].count(run["pointer"]) == 1, role


def test_core_whitelist_include_adds_orchestrator(tmp_path):
    """AC4/AC5: include promotes the orchestrator set; exclude does not."""
    included = _render_run(
        {"project-context-injection": {
            "mode": "core+whitelist", "whitelist": ["developer"],
            "orchestrator": "include"}},
        tmp_path / "include",
    )["artifacts"]
    assert included["developer"].count(_T8_PARA) >= 1
    assert included["orchestrator"].count(_T8_PARA) >= 1

    excluded = _render_run(
        {"project-context-injection": {
            "mode": "core+whitelist", "whitelist": ["developer"],
            "orchestrator": "exclude"}},
        tmp_path / "exclude",
    )["artifacts"]
    assert excluded["developer"].count(_T8_PARA) >= 1
    assert excluded["orchestrator"].count(_T8_PARA) == 0


def test_core_whitelist_unknown_name_fails_render(tmp_path):
    """AC4: an unknown whitelist name aborts the render through build_variables."""
    from lib.io import SyncError

    with pytest.raises(SyncError, match="whitelist-unknown-role") as exc_info:
        _render_run(
            {"project-context-injection": {
                "mode": "core+whitelist", "whitelist": ["developer", "nope"]}},
            tmp_path,
        )
    assert "nope" in str(exc_info.value)


def test_core_orchestrator_only_orchestrator_roles(tmp_path):
    """AC5: core+orchestrator embeds only the orchestrator set.

    A fake provider registry supplies a distinct ``primary-role`` (``planner``)
    so the provider-derived member is verified separately from ``orchestrator``.
    """
    run = _render_run(
        {"project-context-injection": {"mode": "core+orchestrator"}},
        tmp_path,
        roles=_T8_ROLES + ("planner",),
        provider_config={"Claude": {"primary-role": "planner"}},
    )
    scope_roles = run["scope"]["orchestrator_roles"]
    assert "orchestrator" in scope_roles and "planner" in scope_roles
    artifacts = run["artifacts"]
    for role in ("orchestrator", "planner"):
        assert artifacts[role].count(_T8_PARA) >= 1, role
        assert run["pointer"] not in artifacts[role], role
    assert artifacts["developer"].count(_T8_PARA) == 0
    assert artifacts["developer"].count(run["pointer"]) == 1


def test_core_include_moves_orchestrator_in(tmp_path):
    """AC5: core + orchestrator=include behaves like core+orchestrator."""
    run = _render_run(
        {"project-context-injection": {
            "mode": "core", "orchestrator": "include"}},
        tmp_path,
    )
    assert "orchestrator" in run["scope"]["orchestrator_roles"]
    artifacts = run["artifacts"]
    assert artifacts["orchestrator"].count(_T8_PARA) >= 1
    assert run["pointer"] not in artifacts["orchestrator"]
    assert artifacts["developer"].count(_T8_PARA) == 0
    assert artifacts["developer"].count(run["pointer"]) == 1


def test_core_keeps_required_sections_non_empty(tmp_path):
    """AC7 pre-gate: core never drops frontmatter, headings or context bodies."""
    all_run = _render_run({}, tmp_path / "all")
    core_run = _render_run(
        {"project-context-injection": {"mode": "core"}}, tmp_path / "core")
    for role in _T8_ROLES:
        base = all_run["artifacts"][role]
        core = core_run["artifacts"][role]
        assert base.startswith("---") and core.startswith("---"), role
        base_heads = [line for line in base.splitlines() if line.startswith("## ")]
        core_heads = [line for line in core.splitlines() if line.startswith("## ")]
        assert base_heads == core_heads, role
        # The paragraph placeholder is substituted/blanked, never left raw.
        assert "{{PROJECT_CONTEXT}}" not in core, role
        if "<context>" in base:
            body = core.split("<context>", 1)[1].split("</context>", 1)[0]
            assert body.strip(), role
        else:
            # intern-developer / mammouth-expert / knowledge-* have no context
            # section: the pointer fallback must be present instead.
            assert core_run["pointer"] in core, role


def test_all_plus_exclude_only_orchestrator_excluded(tmp_path):
    """AC5/D6: all + exclude excludes only the orchestrator set, with one WARN."""
    run = _render_run(
        {"project-context-injection": {
            "mode": "all", "orchestrator": "exclude"}},
        tmp_path,
    )
    artifacts = run["artifacts"]
    assert artifacts["orchestrator"].count(_T8_PARA) == 0
    assert artifacts["orchestrator"].count(run["pointer"]) == 1
    assert artifacts["developer"].count(_T8_PARA) >= 1
    assert run["pointer"] not in artifacts["developer"]
    warns = _pc_warnings(run)
    assert len(warns) == 1, warns
    assert "exclude-overrides-mode" in warns[0] and "mode=all" in warns[0]


def test_core_orchestrator_with_overridden_roles(tmp_path):
    """AC5/D5: an explicit orchestrator-roles override replaces the default set."""
    run = _render_run(
        {"project-context-injection": {
            "mode": "core+orchestrator",
            "orchestrator-roles": ["senior-developer"]}},
        tmp_path,
        roles=_T8_ROLES + ("senior-developer", "junior-developer"),
    )
    artifacts = run["artifacts"]
    assert artifacts["senior-developer"].count(_T8_PARA) >= 1
    assert artifacts["orchestrator"].count(_T8_PARA) == 0
    assert artifacts["developer"].count(_T8_PARA) == 0


def test_core_orchestrator_with_empty_roles_injects_nothing(tmp_path):
    """AC5/D5: an empty orchestrator set injects nothing and warns once."""
    run = _render_run(
        {"project-context-injection": {
            "mode": "core+orchestrator", "orchestrator-roles": []}},
        tmp_path,
    )
    for role in _T8_ROLES:
        content = run["artifacts"][role]
        assert content.count(_T8_PARA) == 0, role
        assert content.count(run["pointer"]) == 1, role
    warns = _pc_warnings(run)
    assert len(warns) == 1, warns
    assert "empty-orchestrator-set" in warns[0]


def test_pointer_language_de_renders_german_pointer(tmp_path):
    """AC3/D8: German pointer text renders per provider; all mode stays clean."""
    for provider, context_file in (("Claude", "CLAUDE.md"),
                                   ("Gemini", "AGENTS.md")):
        run = _render_run(
            {"project-context-injection": {
                "mode": "core", "pointer-language": "de"}},
            tmp_path / provider,
            provider=provider,
        )
        pointer = run["pointer"]
        assert f"Projektkontext: lies zuerst `{context_file}`" in pointer
        for role in _T8_ROLES:
            content = run["artifacts"][role]
            assert content.count(pointer) == 1, (provider, role)
            assert "Project context: read" not in content, (provider, role)

        all_run = _render_run(
            {"project-context-injection": {
                "mode": "all", "pointer-language": "de"}},
            tmp_path / f"{provider}-all",
            provider=provider,
        )
        for role in _T8_ROLES:
            assert all_run["pointer"] not in all_run["artifacts"][role], role


# ---------------------------------------------------------------------------
# T9 — prose conditionals (D-3)
# ---------------------------------------------------------------------------

# The four roles that carry an in-sentence `{{PROJECT_CONTEXT}}` prose site.
_T9_ROLES = (
    "ui-ux-designer", "bug-feature-analyzer",
    "knowledge-curator", "knowledge-migrator",
)

_T9_TEMPLATES = {
    role: _ROOT / "agents" / "1-generic" / f"{role}.md" for role in _T9_ROLES
}

# Distinctive fragments identifying each of the five prose sites. The mapping
# is role -> tuple of fragments (ui-ux-designer has two prose sites).
_T9_PROSE_FRAGMENTS = {
    "ui-ux-designer": (
        "provides the design vision and context for all UI decisions",
        "No designs without a `",
    ),
    "bug-feature-analyzer": ("Behavior covered by `",),
    "knowledge-curator": ("**Zielrepo-Adaption:** Liest `",),
    "knowledge-migrator": ("1. Lies `",),
}


def _t9_if_body(text):
    """Return the bodies of every `{{#if PROJECT_CONTEXT_INJECTED}}` branch."""
    import re
    return re.findall(
        r"\{\{#if PROJECT_CONTEXT_INJECTED\}\}(.*?)\{\{/if\}\}",
        text,
        flags=re.DOTALL,
    )


def test_no_bare_prose_placeholder_remains():
    """D-3: every non-block `{{PROJECT_CONTEXT}}` sits inside a conditional.

    The four `**Project context:** {{PROJECT_CONTEXT}}` block occurrences are
    renderer-controlled (spec D-4) and stay bare; every other occurrence must
    live inside a `{{#if PROJECT_CONTEXT_INJECTED}}` branch.
    """
    import re
    for role, path in _T9_TEMPLATES.items():
        text = path.read_text(encoding="utf-8")
        total = text.count("{{PROJECT_CONTEXT}}")
        # Two block shapes occur in the corpus: a labelled
        # `**Project context:** {{PROJECT_CONTEXT}}` line and a bare standalone
        # `{{PROJECT_CONTEXT}}` line. Both are renderer-controlled (spec D-4).
        labelled = len(re.findall(
            r"\*\*Project context:\*\* \{\{PROJECT_CONTEXT\}\}", text
        ))
        bare_line = sum(
            1 for line in text.splitlines()
            if line.strip() == "{{PROJECT_CONTEXT}}"
        )
        block = labelled + bare_line
        wrapped = sum(body.count("{{PROJECT_CONTEXT}}")
                      for body in _t9_if_body(text))
        assert total == block + wrapped, (
            f"{role}: {total} occurrences but {block} block + {wrapped} wrapped"
        )
        assert wrapped >= 1, f"{role}: no conditional prose site found"


def test_core_prose_stays_grammatical(tmp_path):
    """D-3: core render shows `CLAUDE.md`, never an empty double-backtick."""
    run = _render_run(
        {"project-context-injection": {"mode": "core"}},
        tmp_path / "t9-core", roles=("ui-ux-designer",),
    )
    art = run["artifacts"]["ui-ux-designer"]
    assert "`CLAUDE.md` provides the design vision" in art
    assert "`` provides the design vision" not in art


def _t9_line_with(lines, fragment):
    matches = [line for line in lines if fragment in line]
    assert len(matches) == 1, (
        f"expected exactly one line for {fragment!r}, got {len(matches)}"
    )
    return matches[0]


def _t9_all_render(tmp_path):
    """Render the four roles with the golden fixture config (default all mode)."""
    from scripts.lib.config import build_variables, load_config
    from scripts.lib.providers import load_providers_config
    from scripts.lib.log import SyncLog
    from scripts.lib.agent_sync import sync_agents_for_provider

    config = load_config(_ROOT / "tests" / "fixtures" / "golden-config" / "project.yaml")
    variables, _warnings = build_variables(config, _ROOT, tmp_path)
    log = SyncLog()
    sync_agents_for_provider(
        _ROOT, tmp_path / "project", config, variables, log,
        dry_run=False, provider="Claude",
        provider_config=load_providers_config(_ROOT),
    )
    artifacts = {
        path.stem: path.read_text(encoding="utf-8")
        for path in (tmp_path / "project").rglob("*.md")
        if path.stem in _T9_ROLES
    }
    return artifacts, variables


def test_all_prose_matches_golden(tmp_path):
    """AC2: all-mode prose sites stay byte-identical to the frozen goldens."""
    sys.path.insert(0, str(Path(__file__).parent))
    from test_template_slimming_equivalence import _port_golden_meta_tokens

    render, variables = _t9_all_render(tmp_path / "t9-all")
    golden_dir = _ROOT / "tests" / "fixtures" / "slimming-golden"
    for role, fragments in _T9_PROSE_FRAGMENTS.items():
        assert role in render, role
        current = render[role]
        golden = _port_golden_meta_tokens(
            (golden_dir / f"{role}.md").read_text(encoding="utf-8"),
            variables,
        )
        g_lines = golden.splitlines()
        r_lines = current.splitlines()
        for fragment in fragments:
            g_line = _t9_line_with(g_lines, fragment)
            r_line = _t9_line_with(r_lines, fragment)
            assert g_line == r_line, (
                f"{role}: prose line drift for {fragment!r}\n"
                f"golden: {g_line}\nrender: {r_line}"
            )


# ---------------------------------------------------------------------------
# T10 — golden gate (AC2 evidence)
# ---------------------------------------------------------------------------


#: Frozen SHA-256 over the golden corpus: the equivalence gate itself plus
#: every golden fixture, keyed by repo-relative path and raw bytes. AC2 pins
#: this content, not a commit-ancestry range: in squashed rebaseline bundles
#: the legitimate rebaseline lands in the same commit as the change that
#: causes it, so a `base..HEAD` diff cannot distinguish an approved rebaseline
#: from later drift. A content pin keeps the guard meaningful in both layouts.
# Latest advance: Batch 4 orchestrator-runtime rebaseline (PR #1783): template/
# contract changes moved multiple slimming goldens, so the corpus pin follows
# a26079ee -> d0e9ed98.
# 2.0.0-beta.21 release bump: re-pinned d0e9ed98.. -> 70b371b6.. (corpus drift).
# Issue #1674 refused-commit fallback: developer 4.10.0 / orchestrator 8.24.0 move the
# developer/orchestrator goldens and the in-corpus equivalence-harness reason log;
# reviewed pin advance.
# Issue #1794 spec/plan pipeline guard: orchestrator 8.26.0, concept-specifier 1.7.0,
# planner 1.11.0 and concept-reviewer 1.11.0 move their goldens plus the in-corpus
# reason log and README diff-manifest entry; reviewed pin advance.
# Issue #1767 native ask-user default: the six affected goldens, the in-corpus
# reason log and the README diff-manifest entry move the corpus; reviewed pin
# advance.
# Issue #1696 template audit P1 fixes: the five provider-expert goldens, the
# in-corpus reason log and the README diff-manifest entry move the corpus;
# reviewed pin advance.
# Issue #1696 template audit low-priority fixes: twelve goldens (nine extension
# hooks, six stale schema-prefix removals), the in-corpus reason log and the
# README diff-manifest entry move the corpus; reviewed pin advance.
# Issue #1696 audit prompt_mode fixes: seven knowledge-* goldens (version pins
# plus `prompt_mode: modern`), the in-corpus reason log and the README
# diff-manifest entry move the corpus; reviewed pin advance.
# Issue #1696 audit template version stabilization: seven goldens
# (0.x -> 1.0.0 version/generated-from pins only), the in-corpus reason log and
# the README diff-manifest entry move the corpus; reviewed pin advance.
# Intent-routing stage 3 (IC-5/AC-18, 2027-01-01): the plugin fragments add
# Playwright/Graphify, moving the slimming orchestrator golden, its README diff
# manifest and the equivalence-test reason log; reviewed pin advance.
# Intent-routing stage 6a (IC-12/IC-13, 2027-01-02): the orchestrator golden
# gains the five selection marks and the `_selections.md` pointer line, the
# code-reviewer golden moves the specialists before the pass; the README diff
# manifest and the equivalence-test reason log record the same scope; reviewed
# pin advance.
# Intent-routing stage 6b Task 6 (IC-10/IC-12/IC-13/IC-17, 2027-01-02): five
# goldens move (orchestrator, junior-developer, senior-developer, developer,
# bug-feature-analyzer), the corpus README diff manifest and the equivalence
# reason log record the same scope; reviewed pin advance.
_GOLDEN_CORPUS_SHA256 = "c3ea9b4ddfd0f1ebb75bd2cc6aec301b3c631453ffcf0737a429702cd48d902b"


def _golden_corpus_paths():
    return [
        Path("tests/test_template_slimming_equivalence.py"),
        *sorted(Path("tests/fixtures/slimming-golden").rglob("*.md")),
    ]


def _golden_corpus_digest() -> str:
    digest = hashlib.sha256()
    for path in _golden_corpus_paths():
        digest.update(path.as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update((_ROOT / path).read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def test_golden_gate_file_untouched_by_this_issue():
    """AC2 evidence: the golden gate and its fixtures match the frozen corpus.

    Any edit to the equivalence test or the golden fixtures — committed or
    only in the working tree — turns this gate red instead of silently
    accepting a rebaseline. Legitimate rebaselines are recorded by advancing
    ``_GOLDEN_CORPUS_SHA256`` in a reviewed change (the historical commit-base
    pins were advanced the same way: ``6eeeff44`` -> ``e22b0ed4`` ->
    ``99be710e`` -> ``47e338cb`` -> ``6fde198b`` -> ``aee986c8`` ->
    ``14efcb23`` -> ``a9f23fc4`` -> ``1adfabb8`` -> ``10f0be22`` ->
    ``690c8101`` -> ``55733cdf`` (#1401 docker compose `-p` + 1.10.1 rebaseline);
    #1335 + T21: slimming-golden corpus rebaselined (payload attribution variant C + REQ
    gating); #1344: orchestrator 8.12.5 version pins in five goldens plus the
    equivalence-harness reason log; #1188: P3 render mirror — the equivalence
    harness gained the P3 role-block cases, so the corpus pin advances; #1399
    (+ #1341): 1.28.1 rebaseline after the template cleanup — the equivalence
    harness gained the #1341 cleanup reason-log entry and the
    agent-meta-manager golden advanced, so the corpus pin follows; #1414 +
    #1417: harness compat wave rebaseline — orchestrator 8.12.6 and release
    1.13.1 advanced the slimming goldens, so the corpus pin follows; #1431 T5:
    release 1.13.2 (`{{AGENT_META_REL_PATH}}docs/RELEASE_GATES.md`) rebaselines
    the release golden and the equivalence-harness reason log, so the corpus
    pin follows; #1442: routing-keyword sharpening rebaselines the orchestrator
    golden (keyword table only), so the corpus pin follows; #1461: manager
    2.0.0 rebaselines the `agent-meta-manager` golden (§10b semantics fix,
    unconditional §10c/§10d, optimizer -> §10e), so the corpus pin follows —
    cycle 1 `1f5ba69a..` -> `7be99d73..`; cycle 2 (corrected §10b skip reasons,
    §10c gate order + evidence rule, §10d triage + `fix_owner`, manager 2.0.1)
    `7be99d73..` -> `f8cf1663..`; #1426: the capability-conditional orchestrator
    §7 barrier sentence bumps the template to 8.12.7 (the `{{else}}` branch is
    byte-identical, so only the release pins in the orchestrator golden move),
    so the corpus pin follows `f8cf1663..` -> `549a05f6..`); #1390 small-wins wave:
    the `agent-meta-manager` golden was rebaselined (template 2.0.1 -> 2.0.2, three
    #1390 write-back corrections) and the slimming-golden README gained its
    diff-manifest entry, so the corpus pin follows `549a05f6..` -> `e7031e92..`); the
    review findings on the same wave moved the orchestrator to 8.12.8 (BARRIER steps
    1/3/6 gated on `SUBAGENT_BACKGROUND_ALWAYS`), rebaselining the orchestrator
    golden (Claude `{{else}}`: pins only) and its README entry, so the corpus pin
    follows `e7031e92..` -> `8511b06b..`; #1176 waiting-handback rebaseline:
    orchestrator 8.12.8 -> 8.13.0 (capability-gated `HANDOFF_STATE` contract)
    moved the slimming golden by the two release pins only, so the corpus pin
    follows `8511b06b..` -> `11db6cb4..`; #1400 delivery-contract: the
    unconditional pointer line lands in the orchestrator and git slimming
    goldens, so the corpus pin follows `11db6cb4..` -> `8534e507..`; #1337
    approval delegation: the four role-template version bumps (orchestrator
    8.14.0, concept-specifier 1.5.0, concept-reviewer 1.10.0, validator 4.9.0)
    move the slimming goldens by their release pins only (the delegated
    convention text is stripped in the default `user-only` render), so the
    corpus pin follows `8534e507..` -> `0589ffa6..`; #1510 PR 1: path-rendering
    and conditional-reference changes bump concept-specifier 1.5.1,
    concept-reviewer 1.10.1, planner 1.6.3, ideation 1.15.2 and requirements
    1.10.1, moving those five goldens by their release pins plus the rendered
    path/reference lines, so the corpus pin follows `0589ffa6..` ->
    `792f30cc..`; #1510 PR 2: plan-persistence consolidation bumps planner
    (1.7.0) and requirements (1.10.2), moving those two goldens, so the corpus
    pin follows `792f30cc..` -> `fad63748..`.
    #1278: report-contract wired into the audit roles rebaselines three
    audit-role goldens (`app-lifecycle-governor`, `dependency-auditor`,
    `log-analyzer`) and the equivalence-harness reason log, so the corpus pin
    follows `fad63748..` -> `9a36d457..`.
    #1279: the checkpoint/progress read-side documentation rewrites the
    orchestrator checkpointing block (8.15.0), rebaselining the orchestrator
    golden and the equivalence-harness reason log, so the corpus pin follows
    `9a36d457..` -> `37a5d71a..`.
    #1501 (OMR-01..OMR-15): orchestrator model routing (§4a, 8.16.0) rebaselines
    the orchestrator golden and the equivalence-harness/README reason log, so the
    corpus pin follows `37a5d71a..` -> `8faee8cd..`.
    Checkpointing PAL gate restore: the gate renders the `41dd69ac` baseline
    checkpointing text for every non-Opencode provider again, rebaselining the
    Claude orchestrator slimming golden and its README manifest (the compact
    and topology goldens are outside this corpus), so the corpus pin follows
    `37a5d71a..` -> `f67ab13c..`.
    Post-merge (2026-12-11): both rebaselines apply together, so the corpus pin
    is the merged value `1e8fd2fd..` (neither `8faee8cd..` nor `f67ab13c..`).
    #1113 ask-user guide: the orchestrator golden is rebaselined with the
    gated ask-user guide, so the corpus pin follows `1e8fd2fd..` ->
    `d84c6f45..`.
    #1549 dispatch verification: the orchestrator golden is rebaselined with
    the dispatch-verification paragraph (8.18.0) and the equivalence-harness
    reason log, so the corpus pin follows `d84c6f45..` -> `7e1b5c30..`.
    #1546 agent-description trim: 50 slimming goldens were re-pinned in their
    frontmatter `description:` block only (plus the equivalence-harness reason
    log and the golden README manifest entry), so the corpus pin follows
    `7e1b5c30..` -> `dee50c89..`.
    #960 model range: the orchestrator golden is rebaselined with the §4
    model_range tier-bracket paragraph and the 8.18.0 -> 8.19.0 pins (plus the
    equivalence-harness reason log and the golden README manifest entry), so
    the corpus pin follows `dee50c89..` -> `0c3beedb..`.
    #783 configurable merge policy: the equivalence harness rolls itself back
    to the historical `hook-agent-id`-only variant B by also dropping the new
    `merge-gate-hook` capability (additive filter only) and documents that in
    its docstring; no slimming-golden content changed, so the corpus pin
    follows `0c3beedb..` -> `946d813f..`.
    #1211 issue-conventions default flip: four goldens (`feedback`,
    `meta-feedback`, `bug-feature-analyzer`, `git`) render the taxonomy instead
    of the deleted legacy tables, so the corpus pin follows `946d813f..` ->
    `add6ee9e..`; #1256 P6 green (2026-12-16): the `agent-meta-manager`
    template §10f flip rebaselines one golden (`agent-meta-manager.md`,
    2.0.3 -> 2.0.4) plus the equivalence-harness reason log and README
    manifest, same final pin `add6ee9e..`.
    #957 PR templates (S5-T2/S5-T3/S5-T4): four slimming goldens (`git`,
    `release`, `agent-meta-manager`, `meta-feedback`) were rebaselined for the
    `pr-template` rule pointer and the bumped role pins, so the corpus pin
    follows `add6ee9e..` -> `074874a7..`.
    SPEC-delegation-first-orchestrator: the orchestrator golden (8.20.0) and
    explorer golden (1.6.0) are rebaselined for the gated §1a Direct-Read
    Policy / Research Brief and Briefing intake sections (plus the
    `render_env` `PIPELINE_DETAILS_DIR` mirror and golden README manifest
    entry), so the corpus pin follows `074874a7..` -> `71573610..`.
    Delegation-first follow-up: the orchestrator golden's §1a reference pointer
    gains the rendered `{{AGENT_META_REL_PATH}}` prefix (and the golden README
    manifest entry documents it), so the corpus pin follows `71573610..` ->
    `16c583ea..`.
    #1004 Phase 1 (planner 1.7.1 -> 1.8.0 plan contract): the planner golden is
    rebaselined with the §3 rewrite (ten mandatory task fields, the three
    mandatory sections, the extended task overview and the precedence rules)
    plus the equivalence-harness reason log and the golden README manifest
    entry, so the corpus pin follows `16c583ea..` -> `a9ec7ec8..`.
    #1004 part F (planner 1.8.0 -> 1.9.0 read-only Bash allowlist; orchestrator
    8.20.0 -> 8.21.0 wave resume): the planner golden gains the allowlist
    section and its two bullets, the orchestrator golden the `### 7a. Resume`
    section and the `PLAN_RESUME` field (both goldens also move by their
    version pins), plus the equivalence-harness reason log and the golden
    README manifest entry, so the corpus pin follows `a9ec7ec8..` ->
    `84e358f7..`.
    #1004 part F follow-up (CI repair): the §7a reference pointer gains the
    `{{AGENT_META_REL_PATH}}` prefix required by the #932 invariant
    (`test_932_orchestrator_reference_resolves_through_rel_path`), so the
    orchestrator golden moves by that one line and the corpus pin follows
    `84e358f7..` -> `c03cd63c..`.
    #1690 (manager 2.1.0 -> 2.2.0 topic index): the `agent-meta-manager`
    golden gains §19 plus its version pins, plus the equivalence-harness reason
    log and the golden README manifest entry, so the corpus pin follows
    `c03cd63c..` -> `b4c6df91..`.
    #1713 (planner 1.10.0 orchestrator-routing contract): the planner golden
    gains the Global Constraints routing bullet, the hand-off routing sentence
    and the constraints routing bullet (plus the 1.9.0 -> 1.10.0 version pins),
    so the corpus pin follows `b4c6df91..` -> `cc4026ec..`.
    Model-default refresh (2026-12-23, Claude 5.6, no Fable in tiers): five
    goldens move only their resolved `model:` line (sonnet/opus 5-5 -> 5-6) and
    the harness `_GOLDEN_MODEL_MAP` ports the frozen IDs to the 5.6 targets, so
    the corpus pin follows `cc4026ec..` -> `fb66a637..`.
    Model library (manager 2.2.0 -> 2.3.0, §8d): the `agent-meta-manager` golden
    plus the reason log and the README manifest entry, so the corpus pin follows
    `fb66a637..` -> `b88c48eb..`.
    Release defaults (release 1.15.0, git 2.3.1, manager 2.3.1): these three
    goldens plus the reason log and the README manifest entry, so the corpus pin
    follows `b88c48eb..` -> `714c50e2..`.
    #1690 AC3 (manager 2.3.2 -> 2.4.0): the `agent-meta-manager` golden moves
    to the progressive-disclosure prompt (soft cap) and its README manifest
    entry is added, so the corpus pin follows after recomputation.
    Unapproved drift still fails loudly.
    ``--validate`` output hint (manager 2.3.1 -> 2.3.2): the
    ``agent-meta-manager`` golden and its README manifest entry are rebaselined,
    so the corpus pin follows ``714c50e2..`` -> ``435dca8e..``.

    Local model routing (D9/D10/D11 rebaseline): the orchestrator golden
    gains the default-ON §4b runtime local-delegation instructions, the
    unconditional D9 write verification/pointer, the default-on D11
    spawn-limit block and tracker counters, the D9/D10/D11 recovery rows and
    the §11 local mention; the ideation/concept-specifier/concept-architect
    goldens move by their version pins only, plus the equivalence-harness
    reason log and the golden README manifest entry, so the corpus pin
    follows ``435dca8e..`` -> ``47cc7a69..``.

    D11 spawn-row namespace nesting fix (reviewed pin advance; source commit
    ``230e77e4``, PR #1774; CI run 52093968710, golden-gate failure #2): the
    orchestrator golden rebaselines for the intentional nested-spawn render —
    the nine per-class D11 spawn rows render as two-space nested bullets under
    the ``Effective per-class limits`` parent in both the §6 and §10 blocks (18
    rows; ``_render_spawn_limits_block`` in ``scripts/lib/config.py``), so a doc
    row such as ``- preferred: max-parallel=…`` no longer satisfies the anchored
    top-level pool-line grep ``^- preferred: `` (scenario 109 false-fail under
    ``ignore-preferred: true``). No value, prose, meta token or other golden
    line changed; the in-corpus Golden rebaseline log entry in
    ``tests/test_template_slimming_equivalence.py`` (added by ``230e77e4``)
    records the same reason, and the compact/topology orchestrator goldens, the
    AC-01 per-provider hashes (``test_ac01_render_identity.py --write``), the
    1344 dispatch-form neutralizers and the developer-tiers §4b fixture were
    regenerated in that same fix round. No gate, assertion, ignore-*/D10/D11
    contract or golden check was skipped, deleted or weakened: this is a
    reviewed, approved pin advance, not a silent gate bypass, and future
    unauthorized corpus drift still fails loudly. The corpus pin follows
    ``47cc7a69..`` -> ``afe80d15..``.

    D11 nested-spawn provenance completion (2026-12-27, ``feat/local-model-routing``;
    render ``230e77e4``, PR #1774, CI run 52093968710): the formal slimming-golden
    README diff-manifest row and the ``rebaseline-log.jsonl`` reason for the
    post-``fa83f5e3`` nested-spawn render were added after the fact — the golden
    bytes, the in-corpus reason log and the AC-01/compact/topology re-pins landed
    in ``230e77e4``, and the first corpus-pin advance to ``afe80d15..`` in
    ``80de7c92``. The README manifest addition itself moves the rglob-hashed
    corpus, so the content pin follows ``afe80d15..`` -> ``a26079ee..``; the
    AC-T4 slimming tree follows via the narrow local
    ``rebaseline.py --base HEAD --steps digests`` path. No template, golden byte,
    assertion, whitelist or normalization entry changed in this bookkeeping
    follow-up.
    """
    actual = _golden_corpus_digest()
    assert actual == _GOLDEN_CORPUS_SHA256, (
        "golden gate drifted — AC2 forbids rebaselining: "
        f"expected {_GOLDEN_CORPUS_SHA256}, got {actual}"
    )



# ---------------------------------------------------------------------------
# #1593 — generated Continue prompt frontmatter is YAML-safe
# ---------------------------------------------------------------------------

def _prompt_agent_meta_root(tmp_path: Path, description_line: str) -> Path:
    """Scratch agent-meta root with one developer template."""
    root = tmp_path / "agent-meta"
    (root / "config").mkdir(parents=True)
    (root / "agents" / "1-generic").mkdir(parents=True)
    (root / "config" / "role-defaults.yaml").write_text(
        "roles:\n  developer: {}\n", encoding="utf-8"
    )
    (root / "agents" / "1-generic" / "developer.md").write_text(
        "---\n"
        "name: developer\n"
        f"{description_line}\n"
        "version: 1.0.0\n"
        "tools: []\n"
        "---\n"
        "Body for the developer role.\n",
        encoding="utf-8",
    )
    return root


def _developer_active_set():
    from lib.active_set import ActiveSet

    return ActiveSet(
        roles=frozenset({"developer"}), routable=frozenset({"developer"}),
        known_roles=frozenset({"developer"}), sources={}, gates={},
        gate_dropped=(), missing_template=(), producers={},
        raw_roles=frozenset({"developer"}),
    )


def test_continue_prompt_description_is_yaml_safe(tmp_path):
    """Quotes/newlines in a template description never break the prompt YAML.

    #1593: the description was interpolated verbatim into a double-quoted
    scalar, so a `"` or a folded newline produced unparseable frontmatter.
    """
    import yaml

    from lib.context import sync_prompts_for_continue
    from lib.log import SyncLog

    # YAML source value: embedded escaped quote, backslash and a folded newline.
    raw_line = (
        'description: "Line one \\"quoted\\" — line two\n'
        'second line: #hash \\\\ path"'
    )
    expected = yaml.safe_load(raw_line + "\n")["description"]

    agent_meta_root = _prompt_agent_meta_root(tmp_path, raw_line)
    project_root = tmp_path / "project"
    config = {
        "project": {"name": "TestProj"},
        "roles": ["developer"],
        "provider-options": {"Continue": {"generate-prompts": True}},
    }
    sync_prompts_for_continue(
        agent_meta_root, project_root, config, {}, SyncLog(), dry_run=False,
        provider_config={"Continue": {"commands_dir": ".continue/prompts"}},
        provider="Continue",
        active_set=_developer_active_set(),
    )

    prompt = (project_root / ".continue" / "prompts" / "developer.md").read_text(
        encoding="utf-8"
    )
    frontmatter, _, body = prompt.removeprefix("---\n").partition("\n---\n")
    parsed = yaml.safe_load(frontmatter)

    assert parsed["name"] == "developer"
    assert parsed["invokable"] is True
    assert parsed["description"] == expected
    assert "Body for the developer role." in body
