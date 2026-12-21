"""Regression tests for COMPACT_MODE derivation from context_file.mode.

Issue #540 Phase C1: build_variables() must derive the boolean flag
COMPACT_MODE from the new top-level config key context_file.mode. Safe-side
direction is mandatory: True ONLY for mode == "compact" — a missing key, an
invalid value or a non-mapping block must all resolve to False (full mode),
so context compression can never activate by accident.

Also verifies the B2 wiring contract: {{#if COMPACT_MODE}} blocks in context
templates are resolved against exactly this variables dict by
TemplateBuilder.resolve_conditionals().

Phase B adds end-to-end coverage for the compression itself:
  - full mode must stay BYTE-IDENTICAL to the committed generated files
    (the core safety contract of the whole feature)
  - compact mode must shrink AGENTS.md while every mandatory instruction
    anchor survives (CRITICAL GATE, Branch-Guard, Commit-Konventionen,
    Sprachregeln, the still-active MCP prohibition core bans, short-form
    bootstrap, keywords directory table). Honcho/reqogniloom bans moved to
    native provider deny surfaces (#1322) and are no longer embedded here.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.lib.config import build_variables, load_config
from scripts.lib.context_templates.builder import TemplateBuilder
from tests.conftest import ALL_PROVIDERS

REPO_ROOT = Path(__file__).resolve().parents[1]


def _compact_mode(config: dict) -> str:
    """Run build_variables() and return the derived COMPACT_MODE flag."""
    repo_root = Path(__file__).resolve().parents[1]
    variables, _ = build_variables(config, repo_root)
    return variables["COMPACT_MODE"]


def test_compact_mode_true_when_mode_is_compact():
    assert _compact_mode({"context_file": {"mode": "compact"}}) == "true"


def test_compact_mode_false_when_mode_is_full():
    assert _compact_mode({"context_file": {"mode": "full"}}) == "false"


def test_compact_mode_false_when_key_missing():
    assert _compact_mode({}) == "false"


def test_compact_mode_false_when_value_invalid():
    # Any value other than "compact" (wrong casing, unknown word, wrong type)
    # must fall back to full mode — never enable compression by accident.
    for invalid in ("Compact", "COMPACT", "slim", "", None, True):
        assert _compact_mode({"context_file": {"mode": invalid}}) == "false", (
            f"mode={invalid!r} unexpectedly enabled compact mode"
        )


def test_compact_mode_false_when_context_file_not_a_mapping():
    # Defensive: a scalar context_file block (config typo) must not crash
    # and must not enable compact mode.
    assert _compact_mode({"context_file": "compact"}) == "false"


def test_compact_mode_overrides_stale_user_variable():
    # context_file.mode is the canonical source — a leftover
    # variables.COMPACT_MODE entry in project.yaml must not win.
    config = {
        "context_file": {"mode": "full"},
        "variables": {"COMPACT_MODE": "true"},
    }
    assert _compact_mode(config) == "false"


def test_if_conditional_resolves_against_derived_flag():
    # Wiring contract for B2: TemplateBuilder.resolve_conditionals() evaluates
    # {{#if COMPACT_MODE}} against the build_variables() output dict.
    template = "{{#if COMPACT_MODE}}compact{{else}}full{{/if}}"
    builder = TemplateBuilder(Path(__file__).resolve().parents[1] / "templates")
    compact_vars = {"COMPACT_MODE": "true"}
    full_vars = {"COMPACT_MODE": "false"}
    assert builder.resolve_conditionals(template, compact_vars).strip() == "compact"
    assert builder.resolve_conditionals(template, full_vars).strip() == "full"


# ---------------------------------------------------------------------------
# Phase B unit tests — generator-side keyword derivation (B1)
# ---------------------------------------------------------------------------

from scripts.lib.bootstrap import BootstrapEngine  # noqa: E402
from scripts.lib.delegation_table import derive_keywords  # noqa: E402


def test_derive_keywords_takes_first_comma_segments():
    desc = ("WCAG 2.1/2.2 Compliance-Audit, ARIA-Checks, Keyboard-Navigation, "
            "Screenreader...")
    assert derive_keywords(desc) == "WCAG 2.1/2.2 Compliance-Audit, ARIA-Checks, Keyboard-Navigation"


def test_derive_keywords_splits_on_und():
    assert derive_keywords("Feature-Implementierung und Bugfixes") == \
        "Feature-Implementierung, Bugfixes"


def test_derive_keywords_strips_egg_marker_and_caps_at_three():
    out = derive_keywords("[EASTER EGG / GAG] Der übereifrige Praktikant")
    assert "EASTER" not in out
    assert out == "Der übereifrige Praktikant"


def test_derive_keywords_first_sentence_only_and_empty_safe():
    assert derive_keywords("Erster Satz. Zweiter Satz.") == "Erster Satz"
    assert derive_keywords("") == ""
    assert derive_keywords(None) == ""


# ---------------------------------------------------------------------------
# Phase B unit tests — agents-table partial (B1)
# ---------------------------------------------------------------------------


def _agents_table_body() -> str:
    raw = (REPO_ROOT / "templates/context/partials/agents-table.md").read_text(encoding="utf-8")
    return raw.split("---", 2)[2].lstrip()


_SAMPLE_AGENTS = [
    {"name": "alpha", "short_desc": "Erstes Tool, zweites Feature, drittes Ding, viertes",
     "keywords": "Erstes Tool, zweites Feature, drittes Ding"},
    {"name": "beta", "short_desc": "Zweites Agent kurz", "keywords": "Zweites Agent"},
]


def test_agents_table_full_render_is_dense_without_blank_lines():
    # #540 Fix 1 unified the DESCRIPTION column to 1-3 keywords in BOTH
    # modes (derive_keywords); AC-20 (IC-15 Nr. 11) additionally removes
    # the old blank-line separation, so full mode now matches the dense
    # compact layout (single header, no blank lines).
    expected = ("| Agent | Core Capabilities |\n"
                "|-------|-------------------|\n"
                "| `alpha` | Erstes Tool, zweites Feature, drittes Ding |\n"
                "| `beta` | Zweites Agent |\n\n")
    builder = TemplateBuilder(REPO_ROOT / "templates" / "context")
    body = _agents_table_body()
    rendered = builder.resolve_conditionals(
        builder.resolve_loops(body, {"active_agents_table": _SAMPLE_AGENTS}),
        {"COMPACT_MODE": "false"},
    )
    assert rendered == expected
    assert "\n\n|" not in rendered  # no blank line inside the table (AC-20)
    assert "kurz" not in rendered  # full description must not leak (Fix 1)


def test_agents_table_compact_render_is_dense_with_keywords():
    builder = TemplateBuilder(REPO_ROOT / "templates" / "context")
    body = _agents_table_body()
    rendered = builder.resolve_conditionals(
        builder.resolve_loops(body, {"active_agents_table": _SAMPLE_AGENTS}),
        {"COMPACT_MODE": "true"},
    )
    lines = [line for line in rendered.splitlines() if line.strip()]
    # Header pair + one dense row per agent, no blank-line separators.
    assert len(lines) == 4
    assert rendered.count("\n\n") <= 1  # at most the single trailing blank line
    assert "| `alpha` | Erstes Tool, zweites Feature, drittes Ding |" in lines
    assert "kurz" not in rendered  # full description must not leak into compact


# ---------------------------------------------------------------------------
# Phase B unit tests — MCP / external-tool / knowledge sections (B3, B8)
# ---------------------------------------------------------------------------

from scripts.lib.agents import build_knowledge_engine_hints  # noqa: E402
from scripts.lib.external_tools import (  # noqa: E402
    EXTERNAL_HOOKS_DIR,
    _generate_tool_rule_content,
)
from scripts.lib.mcp import _generate_rule_content  # noqa: E402

_SERVER_DEF = {
    "description": "Demo server",
    "tools": {
        "allowed_tools": ["a_tool"],
        "blocked_tools": ["b_delete"],
    },
    "agent-hint": "Use a_tool wisely.",
    "connection": {"type": "sse", "url": "{{DEMO_URL}}"},
}


def test_mcp_full_content_keeps_hints_and_footer():
    content = _generate_rule_content("demo", _SERVER_DEF)
    assert "## Agent-Hinweise" in content
    assert "## Verbindungstyp" in content
    assert "- URL:" in content
    assert "Generiert von agent-meta aus `config/plugin-catalog.yaml`" in content


def test_mcp_compact_content_is_listen_only_with_mandatory_blocks():
    content = _generate_rule_content("demo", _SERVER_DEF, compact=True)
    # Mandatory anchors: both tool lists survive verbatim.
    assert "## Erlaubte Tools" in content and "- `a_tool`" in content
    assert "## Verbotene Tools (ABSOLUT — keine Ausnahmen)" in content
    assert "- `b_delete`" in content
    # Connection collapses to a single pointer line; prose/footer vanish.
    assert "**Verbindungstyp:** `sse` — Details: `config/plugin-catalog.yaml`." in content
    assert "## Agent-Hinweise" not in content
    assert "Use a_tool wisely." not in content
    assert "- URL:" not in content
    assert "Generiert von agent-meta aus" not in content


def test_external_tool_full_content_keeps_rule_body():
    tool_def = {"description": "demo tool", "rule-content": "Nutzungsregel Eins.",
                "hooks": ["guard-a"], "permitted-injections": []}
    content = _generate_tool_rule_content("demo", tool_def, {}, REPO_ROOT)
    assert "Nutzungsregel Eins." in content
    assert "## Hook-Wrapper" in content


def test_external_tool_compact_content_is_pointer(tmp_path):
    tool_def = {"description": "demo tool", "rule-content": "Nutzungsregel Eins.",
                "hooks": ["guard-a"], "permitted-injections": []}
    content = _generate_tool_rule_content("demo", tool_def, {}, tmp_path, compact=True)
    assert "> demo tool" in content
    assert f"`{EXTERNAL_HOOKS_DIR}/guard-a.sh`" in content
    assert "Details/Registrierung: `config/external-tools-registry.yaml`." in content
    assert "Nutzungsregel Eins." not in content


def test_knowledge_engine_hints_full_vs_compact():
    config = {"knowledge-engine": {"enabled": True, "domain": "personal", "bundle-path": "knowledge"}}
    full = build_knowledge_engine_hints(config)
    compact = build_knowledge_engine_hints(config, compact=True)
    assert "### Knowledge-Agenten" in full and "### Knowledge-Workflows" in full
    assert len(compact.splitlines()) < len(full.splitlines()) / 2
    assert "`knowledge/wiki/index.md`" in compact
    assert "`knowledge/schema.md`" in compact
    assert "modifiziert NIEMALS" in compact  # immutability rule is instruction


def test_agent_delegation_table_resolves_conditionals_both_modes():
    # AGENT_DELEGATION_TABLE is rendered in build_variables() via
    # resolve_partials + resolve_loops and injected into agent templates where
    # strip_inactive_conditional_blocks' final cleanup deletes leftover
    # {{#if}}/{{else}} markers VERBATIM — an unresolved conditional here would
    # concatenate both table variants into the orchestrator agents.
    from scripts.lib.config import load_config

    config = load_config(REPO_ROOT / ".meta-config" / "project.yaml")

    # Both modes now render the same dense table (AC-20); this guards that
    # the conditional/loop markers are fully resolved on either leg.
    full_config = dict(config)
    full_config["context_file"] = {"mode": "full"}
    variables, _ = build_variables(full_config, REPO_ROOT)
    full_table = variables["AGENT_DELEGATION_TABLE"]
    assert "{{#if" not in full_table and "{{else}}" not in full_table
    assert "\n\n| `" not in full_table  # dense keyword rows (AC-20)

    compact_config = dict(config)
    compact_config["context_file"] = {"mode": "compact"}
    compact_vars, _ = build_variables(compact_config, REPO_ROOT)
    compact_table = compact_vars["AGENT_DELEGATION_TABLE"]
    assert "{{#if" not in compact_table and "{{else}}" not in compact_table
    assert "\n\n| `" not in compact_table  # dense keyword rows (AC-20)
    assert "| `orchestrator` | Einstiegspunkt für alle Entwicklungsaufgaben |" in compact_table


def test_bootstrap_full_contains_enumerations(tmp_path):
    (tmp_path / "a.md").write_text("---\ndescription: A\n---\nbody", encoding="utf-8")
    (tmp_path / "b.md").write_text("---\ndescription: B\n---\nbody", encoding="utf-8")
    engine = BootstrapEngine()
    text = engine.generate_gemini_bootstrap_instructions(tmp_path)
    assert 'define_subagent(name="a", ...)' in text
    assert "- `a.md` → registriere als `a`" in text


def test_bootstrap_compact_is_short_form_without_enumeration(tmp_path):
    (tmp_path / "a.md").write_text("---\ndescription: A\n---\nbody", encoding="utf-8")
    engine = BootstrapEngine()
    text = engine.generate_gemini_bootstrap_instructions(
        tmp_path, compact=True, agents_label=".gemini/agents")
    assert "registriere jeden Agenten unter seinem Dateinamen (ohne `.md`) via `define_subagent`" in text
    assert ".gemini/agents" in text
    assert "NICHT in der Runtime" in text  # warning anchor preserved
    assert "define_subagent(name=" not in text
    assert len(text.splitlines()) <= 10


def test_bootstrap_compact_skips_empty_dir(tmp_path):
    engine = BootstrapEngine()
    assert engine.generate_gemini_bootstrap_instructions(
        tmp_path, compact=True, agents_label=".gemini/agents") == ""


def test_bootstrap_compact_fallback_when_full_form_exceeds_hard_cap(tmp_path):
    """Over-cap full roster -> compact instruction form (same obligation, no enumeration)."""
    from scripts.lib.io import SyncError

    agents_dir = tmp_path / "agents"
    agents_dir.mkdir()
    for index in range(20):
        (agents_dir / f"agent-{index}.md").write_text(
            "---\ndescription: Agent %d\n---\nbody\n" % index, encoding="utf-8")
    project = tmp_path / "project"
    project.mkdir()
    (project / "AGENTS.md").write_text("# project\n", encoding="utf-8")

    engine = BootstrapEngine()
    guard_bytes: list[int] = []

    def guard(_path, content):
        size = len(content.encode("utf-8"))
        guard_bytes.append(size)
        if size > 1200:
            raise SyncError("context.over-hard-cap: fake reader cap")

    result = engine._bootstrap_api_based(
        "Gemini",
        agents_dir,
        {"action": "inject-bootstrap-instructions", "context_file": "AGENTS.md"},
        project,
        hard_cap_guard=guard,
    )

    assert result["status"] == "success"
    assert len(guard_bytes) == 2 and guard_bytes[0] > guard_bytes[1]
    assert "define_subagent(name=" not in result["instructions"]
    assert "registriere jeden Agenten unter seinem Dateinamen" in result["instructions"]
    written = (project / "AGENTS.md").read_text(encoding="utf-8")
    assert "define_subagent(name=" not in written


def test_bootstrap_compact_fallback_skips_when_compact_form_already_on_disk(tmp_path):
    """Compact fallback must not log UPDATE when the composed content is identical.

    Regression: the fallback recomposed the compact block (identical to the file
    on disk) and logged UPDATE unconditionally, so `sync.py --check` reported
    false drift and exited 1 for a shared context file that sits over a reader's
    hard cap only in its full form.
    """
    from scripts.lib.io import SyncError
    from scripts.lib.log import SyncLog

    agents_dir = tmp_path / "agents"
    agents_dir.mkdir()
    for index in range(20):
        (agents_dir / f"agent-{index}.md").write_text(
            "---\ndescription: Agent %d\n---\nbody\n" % index, encoding="utf-8")

    engine = BootstrapEngine()
    compact = engine.generate_gemini_bootstrap_instructions(
        agents_dir, compact=True, agents_label="agents")

    project = tmp_path / "project"
    project.mkdir()
    before = (
        "# project\n\n"
        "<!-- agent-meta:bootstrap-begin:Gemini -->\n"
        + compact
        + "\n<!-- agent-meta:bootstrap-end:Gemini -->\n"
    )
    (project / "AGENTS.md").write_text(before, encoding="utf-8")

    calls: list[int] = []

    def guard(_path, content):
        size = len(content.encode("utf-8"))
        calls.append(size)
        if size > 1200:
            raise SyncError("context.over-hard-cap: fake reader cap")

    log = SyncLog()
    result = engine._bootstrap_api_based(
        "Gemini",
        agents_dir,
        {"action": "inject-bootstrap-instructions", "context_file": "AGENTS.md"},
        project,
        log=log,
        hard_cap_guard=guard,
    )

    assert len(calls) == 2 and calls[0] > calls[1]  # full form over cap, compact fits
    assert result["status"] == "skipped"
    assert "compact" in result["reason"]
    assert log.actions == []  # no spurious UPDATE -> no false --check drift
    assert (project / "AGENTS.md").read_text(encoding="utf-8") == before


# ---------------------------------------------------------------------------
# Phase B integration — full pipeline against the real templates
# ---------------------------------------------------------------------------


def _render_context(mode: str | None, workdir: Path) -> str:
    """Run the real opencode strategy for this repo's config into workdir.

    mode=None renders the repo's configured context_file block verbatim
    (freshness contract); an explicit mode overrides ONLY the mode key so
    the other context_file settings (max_lines, oversize_acknowledged)
    stay in effect exactly as in a real sync run.
    """
    import sys

    scripts_dir = str(REPO_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)

    from lib.context import sync_context_for_provider
    from lib.log import SyncLog
    from lib.providers import (
        load_provider_capabilities,
        load_providers_config,
        runtime_gate_vars,
    )

    config = load_config(REPO_ROOT / ".meta-config" / "project.yaml")
    if mode is not None:
        # Force the mode explicitly for BOTH legs, but keep the rest of the
        # context_file block (the repo's own project.yaml ships additional
        # keys there — replacing the whole block would diverge from a real
        # sync run). max_lines/oversize are warning-only signals, never
        # render inputs — verified: identical bytes with and without.
        context_block = dict(config.get("context_file") or {})
        context_block["mode"] = mode
        config["context_file"] = context_block
    variables, _ = build_variables(config, REPO_ROOT)
    # Production loads the registry WITH the project config (surface /
    # provider-options) so the per-provider gate tier reflects the verified
    # plugin runtime. Loading it bare resolves Opencode to ``permission`` and
    # renders a gate variant the shared AGENTS.md never carries.
    provider_config = load_providers_config(REPO_ROOT, config)
    capabilities = load_provider_capabilities(REPO_ROOT)
    log = SyncLog()

    def provider_variables_for(provider: str) -> dict:
        # Mirror the production runtime-gate seam exactly: both
        # sync_pipeline._sync_stage_contexts and _sync_stage_per_provider copy
        # the shared variables and merge runtime_gate_vars(pc, caps, config)
        # per provider BEFORE every renderer call (IC-04,
        # SPEC-OPENCODE-RUNTIME-GATE-2026-09-13). Calling
        # sync_context_for_provider with the bare shared dict bypassed that
        # seam, so the mutually-exclusive {{#if GATE_*}} blocks in
        # use-orchestrator.md were resolved with the fail-open
        # "missing => true" default and ALL THREE tiers rendered at once.
        # Resolve the tier through the real capability registry — never pin
        # one in the test.
        pc = provider_config[provider]
        provider_vars = dict(variables)
        provider_vars.update(
            runtime_gate_vars(pc, capabilities.get(provider, {}), config)
        )
        return provider_vars

    # Order mirrors how the committed AGENTS.md was produced: Gemini last
    # (its PENDING_TASKS_FILE/SKILLS_DIR flavor wins in the shared file).
    for provider in ("Opencode", "Gemini"):
        sync_context_for_provider(
            REPO_ROOT, workdir, config, provider_variables_for(provider), log,
            dry_run=False, provider=provider, provider_config=provider_config,
            active_set=frozenset(),
        )
    if mode == "compact":
        # The bootstrap block lives in the AGENTS.md injected footer and is
        # written by the agents step (B6 wiring) — run it like sync.py does,
        # using the same per-provider gate variables as the context leg.
        from lib.agent_sync import sync_agents_for_provider

        gemini_vars = provider_variables_for("Gemini")
        gemini_vars["PIPELINE_DETAILS_DIR"] = ".gemini/pipeline-details"
        sync_agents_for_provider(
            REPO_ROOT, workdir, config, gemini_vars, log,
            dry_run=False, provider="Gemini", provider_config=provider_config,
        )
    return (workdir / "AGENTS.md").read_text(encoding="utf-8")


@pytest.fixture
def seeded_project(tmp_path):
    """Temp copy of this repo's committed AGENTS.md as sync target."""
    shutil.copy(REPO_ROOT / "AGENTS.md", tmp_path / "AGENTS.md")
    return tmp_path


_MANDATORY_ANCHORS = (
    "CRITICAL GATE",
    "# Branch-Guard",
    "# Commit-Konventionen",         # commit conventions section survives
    "Conventional Commits (feat, fix, chore)",  # concrete convention statement
    "# Sprachregeln",
    "`browser_run_code_unsafe`",     # playwright prohibitions (no native deny)
    "`browser_evaluate`",            # playwright prohibitions (no native deny)
    # honcho / reqogniloom deny tokens moved to native provider surfaces
    # (#1322) and are no longer embedded in the managed block.
)


def test_committed_agents_md_equals_configured_mode_render(seeded_project):
    # THE freshness contract of issue #540 Iteration 2, made mode-agnostic:
    # the committed AGENTS.md MUST equal a fresh render in the CONFIGURED
    # context_file.mode, byte-for-byte. Originally pinned to compact (the
    # mode this repo shipped then); issue #695 flipped the repo's own
    # project.yaml to `mode: full` (+ max_lines) and the re-sync commit
    # regenerated the outputs correctly — the hardcoded-compact premise,
    # not the outputs, had gone stale. Comparing against the configured
    # mode guards the same Iteration-1 failure mode (config flipped,
    # generated outputs never re-committed) for WHATEVER mode is active.
    assert _render_context(None, seeded_project) == (
        REPO_ROOT / "AGENTS.md"
    ).read_text(encoding="utf-8")


def test_full_render_is_larger_than_compact_render(seeded_project, tmp_path):
    # Compression is real: rendering the SAME seed in full vs compact mode must
    # yield a strictly larger full output. Mode-independent (does not compare to
    # the committed file, which is itself compact now).
    # Post-#192 calibration: the big compression moved to the file channel
    # (rules + MCP/tool sections leave BOTH modes' blocks), so the remaining
    # mode delta is table layout + knowledge/build density — hence 1.2, not
    # the pre-#192 1.3.
    full = _render_context("full", seeded_project)
    compact_seed = tmp_path / "AGENTS.md"
    shutil.copy(REPO_ROOT / "AGENTS.md", compact_seed)
    compact = _render_context("compact", tmp_path)
    # Full carries the layout/density mass the paper flags as non-instruction;
    # the delta must stay positive and meaningful.
    assert len(full.splitlines()) > len(compact.splitlines()) * 1.2


def test_compact_mode_shrinks_and_preserves_mandatory_anchors(seeded_project, tmp_path):
    full = _render_context("full", seeded_project)
    full_lines = full.splitlines()
    compact_seed = tmp_path / "AGENTS.md"
    shutil.copy(REPO_ROOT / "AGENTS.md", compact_seed)
    compact = _render_context("compact", tmp_path)
    lines = compact.splitlines()

    # Compact must shrink vs the full render of the same seed. Post-#192
    # calibration: the big compression moved to the file channel (rules +
    # MCP/tool sections leave BOTH modes), so the mode delta is table layout,
    # knowledge and build density only — hence 1.2, not the pre-#192 1.3. The
    # hard size guarantee now lives in the block-budget ratchet below.
    assert len(full_lines) > len(lines) * 1.2

    for anchor in _MANDATORY_ANCHORS:
        assert anchor in compact, f"mandatory anchor missing in compact render: {anchor}"

    # Overviews are gone (discoverable via ls/find).
    for overview in ("## Architektur", "## Tech-Stack", "## Build & Development"):
        assert overview not in compact, f"overview still present: {overview}"

    # Issue #546 value retention, revised by #437 (derivable content): the
    # stack VALUE line is derivable from the project manifests and is now a
    # pointer; build/test commands are instructions and stay as dense values.
    assert "Runtime & Abhängigkeiten: siehe Projekt-Manifest" in compact   # #437 pointer
    assert "> Build: `python scripts/sync.py`" in compact       # BUILD_COMMAND value
    assert "`python3 scripts/sync.py --validate`" in compact    # TEST_COMMAND value
    assert "**Entry-Point:** `scripts/sync.py — Haupt-CLI" in compact  # ENTRY_POINT_PATTERN
    assert "**Besondere Patterns:**" in compact                 # KEY_PATTERNS section
    assert "> Struktur: siehe Verzeichnisstruktur im Repo" in compact  # #437 pointer

    # MCP/tool sections left the block entirely (#192 Phase 2 file channel):
    # only the embedded mcp-guardrails one-liners stay always-on; the full
    # per-server sections live in the separate SKILL.md files.
    assert "## Agent-Hinweise" not in compact
    assert "**Verbindungstyp:** `sse` — Details: `config/plugin-catalog.yaml`." not in compact
    assert "# MCP Hard Prohibitions" in compact
    assert "- **playwright:** `browser_run_code_unsafe`" in compact  # one-liner stays
    assert "## Erlaubte Tools" not in compact  # full per-server lists are lazy
    # Pointer to the lazy channel is present.
    assert "## Übrige Regeln (Lazy-Load)" in compact

    # Directory uses dense keyword rows instead of blank-line-separated prose.
    assert "\n\n| `" not in compact
    assert "| `orchestrator` | Einstiegspunkt für alle Entwicklungsaufgaben |" in compact

    # Knowledge hints reduced to the pointer form.
    assert "### Knowledge-Workflows" not in compact
    assert "`knowledge/wiki/index.md`" in compact

    # Bootstrap block uses the short form (B6): instruction core preserved,
    # per-agent enumeration gone.
    assert "registriere jeden Agenten unter seinem Dateinamen (ohne `.md`) via `define_subagent`" in compact
    assert "NICHT in der Runtime" in compact
    assert "define_subagent(name=" not in compact

    # graphify section left the block via the file channel (#192 Phase 2);
    # only the lazy pointer and the guardrails one-liners stay.
    assert "Beziehungsfragen. Bei Bedarf" not in compact
    assert "Details/Registrierung: `config/external-tools-registry.yaml`." not in compact


def test_compact_mode_render_is_idempotent(seeded_project):
    first = _render_context("compact", seeded_project)
    second = _render_context("compact", seeded_project)
    assert first == second


def test_compact_managed_block_stays_within_progressive_disclosure_budget(seeded_project):
    # Size ratchet for issues #192 Phase 2 + #540 Fix 1: with this repo's own
    # config (lazy preset, all AGENTS.md sharers having a skills_dir), the
    # compact managed block MUST stay within the progressive-disclosure
    # budget. Current measured state: 224 lines — at the budget ceiling
    # (core rules ~122 + agent directory ~61 + scaffold). No headroom is left:
    # reclaim lines before embedding more always-on content — a REGRESSION
    # beyond this budget means non-embedded content leaked back into the block.
    #
    # Runtime-gate tiers (SPEC-OPENCODE-RUNTIME-GATE-2026-09-13): the three
    # {{#if GATE_ENFORCED}} / {{#if GATE_PARTIAL}} / {{#if GATE_ADVISORY}}
    # blocks in use-orchestrator.md are mutually exclusive and resolve through
    # the per-provider runtime_gate_vars seam that _render_context mirrors.
    # Phase 0 of SPEC-CONTEXT-FILE-MODES-2026-09-13 (unified shared render) makes
    # the shared AGENTS.md canonical at the WEAKEST active sharer tier --
    # permission, not the previously last-written hook variant -- so the 2-line
    # enforced block is replaced by the 4-line partial block (+2 => 222). That is
    # the documented one-time canonicalization, not leaked content. (Before the
    # helper mirrored the seam, the fail-open "missing => true" default in
    # strip_inactive_conditional_blocks activated ALL THREE blocks and the
    # block inflated to 227.)
    #
    # Lit-cluster (2026-09-16): selecting `product-manager` and
    # `app-lifecycle-governor` in `.meta-config/project.yaml` adds their two
    # rows to the data-driven agent directory (+2 => 224). That is a deliberate
    # selection change, not leaked prose — the b7 behavioral eval cases for
    # both roles need the roles to be synced to be runnable. The directory is
    # derived from the selected-role set, so this ratchet tracks it rather than
    # forbidding it; the "reclaim before embedding" rule above still applies to
    # hand-written always-on content.
    compact = _render_context("compact", seeded_project)
    begin = compact.index("<!-- agent-meta:managed-begin -->")
    end = compact.index("<!-- agent-meta:managed-end -->")
    block_lines = compact[begin:end].count("\n")
    assert block_lines <= 224, (
        f"compact managed block grew to {block_lines} lines (budget 224) — "
        "content leaked back into the always-on block instead of the file channel"
    )
    # And the always-on MCP hard prohibitions stay present as one-liners.
    # Only servers without a native deny surface remain embedded (#1322):
    # playwright stays, honcho/reqogniloom are handled natively per provider.
    assert "# MCP Hard Prohibitions" in compact
    assert "- **playwright:**" in compact


# ---------------------------------------------------------------------------
# Phase D (D3b) — provider matrix: Compact×Claude and Compact×Opencode
# ---------------------------------------------------------------------------


def _compact_variables():
    config = load_config(REPO_ROOT / ".meta-config" / "project.yaml")
    config["context_file"] = {"mode": "compact"}
    variables, _ = build_variables(config, REPO_ROOT)
    return config, variables


def test_540_d3b_compact_claude_renders_managed_block_without_placeholders(tmp_path):
    # Compact×Claude leg of the provider matrix (issue #540 plan D3b): the
    # CLAUDE.md managed block must render cleanly in compact mode — no crash,
    # intact managed markers, zero unresolved {{PLACEHOLDER}} tokens.
    import sys

    scripts_dir = str(REPO_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from lib.context import sync_context_for_provider
    from lib.log import SyncLog
    from lib.providers import load_providers_config

    shutil.copy(REPO_ROOT / "CLAUDE.md", tmp_path / "CLAUDE.md")

    config, variables = _compact_variables()
    provider_config = load_providers_config(REPO_ROOT)
    log = SyncLog()
    sync_context_for_provider(
        REPO_ROOT, tmp_path, config, variables, log,
        dry_run=False, provider="Claude", provider_config=provider_config,
        active_set=frozenset(),
    )
    claude_md = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    assert "<!-- agent-meta:managed-begin -->" in claude_md
    assert "<!-- agent-meta:managed-end -->" in claude_md
    block = claude_md.split("<!-- agent-meta:managed-begin -->", 1)[1]
    block = block.split("<!-- agent-meta:managed-end -->", 1)[0]
    assert "{{" not in block and "}}" not in block


def test_540_d3b_opencode_core_rules_inline_mcp_sections_lazy(seeded_project):
    # Compact×Opencode leg of the provider matrix (issue #540 plan D3b,
    # revised by #192 Phase 2). Opencode declares has_rules:false — CORE
    # rules (always-on instruction payload: branch-guard, commit-conventions,
    # language, use-orchestrator, mcp-guardrails) MUST stay embedded in
    # AGENTS.md verbatim; rules flagged embed:false/channel:skill AND the
    # per-server MCP/tool sections leave the block via the #192 file channel
    # (every AGENTS.md sharer has a skills_dir).
    compact = _render_context("compact", seeded_project)

    # Embedded core rule bodies survive inline (instruction anchors are real
    # rule-file content, not pointers).
    assert "# Branch-Guard" in compact
    assert "Verwende Conventional Commits (feat, fix, chore)." in compact
    assert "## Regeln" in compact

    # The rules-pointer variant (used when rules live natively per provider)
    # must NOT appear — Opencode has no native rules dir.
    assert "Alle Regeln werden nativ über den Provider-Rules-Mechanismus geladen." \
        not in compact

    # MCP/tool sections are lazy now: the per-server full variant is gone
    # from the block; the always-on guardrails one-liners remain.
    assert "**Verbindungstyp:** `sse` — Details: `config/plugin-catalog.yaml`." not in compact
    assert "## Agent-Hinweise" not in compact
    assert "# MCP Hard Prohibitions" in compact


# ---------------------------------------------------------------------------
# Phase D (Iteration 2) — full six-provider compact matrix
#
# Extends D3b (Claude×Opencode only) to every provider in ai-providers.yaml,
# including the ones not active in this repo's project.yaml (Continue, Copilot).
# Guards three invariants at once:
#   1. compact render never leaves an unresolved template marker in any file,
#   2. has_rules:true providers keep the three agent-meta platform rules FULL
#      in their native rules/skill channel (compaction is embed-only),
#   3. has_rules:false Opencode embeds those rules in the COMPACT variant.
# ---------------------------------------------------------------------------

_LEFTOVER_MARKERS = ("{{#if", "{{else}}", "{{/if}}", "{{#each", "{{/each}}",
                     "{{#unless", "{{/unless}}", "{{>")
# OVERVIEW section headings dropped from the three platform rules in compact
# embed mode — their presence proves the FULL (uncompacted) rule body.
_PLATFORM_RULE_FULL_MARKERS = {
    "sync-interface": "## Neue Funktionen",
    "architecture": "## Schichten-Modell",
    "conventions": "## Change Checklist",
    "admin-ui": "## Troubleshooting",
}


def _render_provider_context(provider: str, workdir: Path):
    """Render one provider's context file in compact mode into workdir.

    Returns the (relative context-file path, rendered text). Seeds a minimal
    file with an empty managed block so the update path (not just INIT) runs.
    """
    import sys

    scripts_dir = str(REPO_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from lib.context import sync_context_for_provider
    from lib.log import SyncLog
    from lib.providers import load_providers_config

    provider_config = load_providers_config(REPO_ROOT)
    config, variables = _compact_variables()

    context_file = provider_config[provider]["context_file"]
    if not context_file:
        # ``context_file: null`` is the declared "no repo context file" state
        # (profile-based harnesses such as Hermes): there is no compact artifact
        # to inspect, so the marker check has nothing to assert.
        pytest.skip(f"{provider} declares no repo context file (context_file: null)")
    target = workdir / context_file
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "# seed\n\n<!-- agent-meta:managed-begin -->\n<!-- agent-meta:managed-end -->\n",
        encoding="utf-8",
    )
    sync_context_for_provider(
        REPO_ROOT, workdir, config, variables, SyncLog(),
        dry_run=False, provider=provider, provider_config=provider_config,
        active_set=frozenset(),
    )
    return context_file, target.read_text(encoding="utf-8")


@pytest.mark.parametrize("provider", ALL_PROVIDERS)
def test_540_compact_matrix_no_leftover_markers(provider, tmp_path):
    # Every provider's compact context file must render without a single
    # unresolved handlebars marker — the failure mode raw {{#if COMPACT_MODE}}
    # source markers produced (both branches kept, markers stripped verbatim).
    _cf, out = _render_provider_context(provider, tmp_path)
    for marker in _LEFTOVER_MARKERS:
        assert marker not in out, f"{provider}: leftover template marker {marker!r}"


@pytest.mark.parametrize("provider", ("Claude", "Continue", "Copilot", "Mammouth"))
def test_540_compact_native_rules_providers_keep_platform_rules_full(provider, tmp_path):
    # has_rules:true providers receive the three agent-meta platform rules via
    # their native rules/skill channel — compaction is embed-only, so those
    # files must stay FULL here (design: native rule artifacts are lazy-loaded,
    # not part of the always-on footprint that compact mode trims).
    import sys

    scripts_dir = str(REPO_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from lib.log import SyncLog
    from lib.providers import load_provider_capabilities, load_providers_config
    from lib.rule_channels import merged_caps
    from lib.rules import sync_rules

    provider_config = load_providers_config(REPO_ROOT)
    config, variables = _compact_variables()
    pc = provider_config[provider]
    rules_dir = pc.get("rules_dir", ".claude/rules")
    # Task 1.29 (IC-15 Nr. 3): a provider may require a rule-file suffix
    # (Copilot writes `.github/instructions/<name>.instructions.md`). Honour the
    # resolved capability so the native artifact is found, not assumed `.md`.
    caps = merged_caps(provider, provider_config, load_provider_capabilities(REPO_ROOT))
    rule_suffix = caps.get("rules_required_suffix") or ".md"

    sync_rules(
        REPO_ROOT, tmp_path, config, SyncLog(), dry_run=False, variables=variables,
        rules_dir=rules_dir, provider=provider, provider_config=provider_config,
        active_set=frozenset(),
    )

    for name, full_marker in _PLATFORM_RULE_FULL_MARKERS.items():
        skill = tmp_path / pc["skills_dir"] / name / "SKILL.md"
        rule = tmp_path / rules_dir / f"{name}{rule_suffix}"
        path = skill if skill.exists() else rule
        assert path.exists(), f"{provider}: {name} not rendered natively"
        text = path.read_text(encoding="utf-8")
        assert full_marker in text, (
            f"{provider}: native {name} was compacted (missing {full_marker!r}) "
            f"— compaction must be embed-only"
        )


def test_540_compact_opencode_separates_platform_rules_via_file_channel(
        seeded_project, tmp_path):
    # Issue #192 Phase 2 (selective rule embedding) revised contract: the
    # platform rules (sync-interface, architecture, conventions, admin-ui)
    # are channel: skill in the lazy preset — with the whole AGENTS.md sharer
    # group having a skills_dir (config/ai-providers.yaml), they leave the
    # managed block entirely and render as separate SKILL.md files instead.
    # The block keeps only the one-line pointer (progressive disclosure).
    import sys

    scripts_dir = str(REPO_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from lib.log import SyncLog
    from lib.providers import load_providers_config as _load_providers
    from lib.rules import sync_embedded_rule_files

    compact = _render_context("compact", seeded_project)

    # The managed block carries the pointer, not the rule bodies: neither the
    # INSTRUCTION anchors nor the OVERVIEW sections of the platform rules may
    # appear in AGENTS.md anymore.
    assert "## Übrige Regeln (Lazy-Load)" in compact
    assert "{{SKILLS_DIR}}" not in compact  # pointer resolves to real paths
    for gone_anchor in (
        "## Branch-Guard-Erweiterung für agent-meta",   # sync-interface
        "## Abhängigkeitsprinzip",                      # architecture
        "## Hard Invariants",                           # conventions
        "## Host-Bindung + Token-Regeln",               # admin-ui
    ):
        assert gone_anchor not in compact, (
            f"platform rule still embedded in AGENTS.md: {gone_anchor}"
        )

    # The separate-file channel renders the rules for Opencode into
    # .opencode/skills/<name>/SKILL.md — INSTRUCTION anchors survive there
    # (the anchors live in the rules' `keep` sections, compact_embedded_rule).
    from lib.config import build_variables

    config = load_config(REPO_ROOT / ".meta-config" / "project.yaml")
    variables, _ = build_variables(config, REPO_ROOT)
    sync_embedded_rule_files(
        REPO_ROOT, tmp_path, config, SyncLog(), dry_run=False,
        variables=variables, provider="Opencode",
        provider_config=_load_providers(REPO_ROOT),
        active_set=frozenset(),
    )
    for name, anchor in (
        ("sync-interface", "## Branch-Guard-Erweiterung für agent-meta"),
        ("architecture", "## Abhängigkeitsprinzip"),
        ("conventions", "## Hard Invariants"),
        ("admin-ui", "## Host-Bindung + Token-Regeln"),
    ):
        skill = tmp_path / ".opencode" / "skills" / name / "SKILL.md"
        assert skill.exists(), f"{name}: separate SKILL.md not rendered for Opencode"
        assert anchor in skill.read_text(encoding="utf-8"), (
            f"{name}: INSTRUCTION anchor lost in separate file"
        )


def test_844_compact_branch_guard_embeds_pointer_not_overview(seeded_project):
    # AC-4 (issue #844): branch-guard has no rules-presets.yaml opt-out, so
    # (unlike the four pre-existing _COMPACT_PLATFORM_RULES entries) it always
    # reaches the embed path for Opencode/Gemini — the new table entry must
    # pointer-ize its two explanatory H2 sections while the H1 title + the
    # two-line directive (the actual instruction) survive verbatim.
    compact = _render_context("compact", seeded_project)
    assert "# Branch-Guard" in compact
    assert (
        "Verwende Feature-Branches (`feat/`, `fix/`, `chore/`). "
        "Keine Code-Änderungen direkt auf `main` oder `master`."
    ) in compact
    assert "## Guard-Terminologie" not in compact
    assert "## Bekannte Grenzen" not in compact
    assert "rules/1-generic/branch-guard.md" in compact


def test_844_full_branch_guard_keeps_both_overview_sections_byte_identical(
        seeded_project):
    # Regression guard: full mode must never call compact_embedded_rule for
    # branch-guard, so both OVERVIEW sections stay byte-identical to the
    # canonical source — no knowledge loss for the full-mode render or for
    # Claude's native rules channel (which always renders the raw source).
    full = _render_context("full", seeded_project)
    source = (REPO_ROOT / "rules" / "1-generic" / "branch-guard.md").read_text(
        encoding="utf-8"
    )
    overview_start = source.index("## Guard-Terminologie")
    assert source[overview_start:].strip() in full
