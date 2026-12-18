"""Agent hint/table builders for config/context files.

The bulk of the former agents.py was split (Issue #561) into the neutral
frontmatter layer, the provider_transform formatting layer and the agent_sync
orchestration layer. This module keeps only the config/context-facing hint
builders (build_agent_hints/build_agent_table/build_knowledge_engine_hints)
plus the structured intent-routing tool-definition generators (issue #264).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from .frontmatter import (
    AGENTS_DIR,
    collect_sources,
    extract_frontmatter_field,
    target_filename,
)
from .io import SyncError

if TYPE_CHECKING:
    from .active_set import ActiveSet
    from .delegation_syntax import DelegationSyntaxEngine

try:
    import yaml as _yaml  # only used by the yaml_text_block serializer
except ImportError:  # pragma: no cover — mirrors io.py/frontmatter.py loader guards
    _yaml = None

# Native function-calling tool name for intent routing (issue #264). The
# orchestrator dispatches through the harness's own subagent tool; this
# definition is the structured routing contract consumed per provider format
# (handoff_format mechanism key from config/provider-capabilities.yaml).
ROUTING_TOOL_NAME = "route_intent"

# Static, deterministic tool description (English — code artifact convention).
# Provider-agnostic by design: it names no harness tool and no provider.
_ROUTING_TOOL_DESCRIPTION = (
    "Resolve a user request to a dispatch target before delegating. Prefer a "
    "pipeline route when the intent matches a pipeline's signal_keywords. "
    "Otherwise match the intent against the routing rules (keywords, example "
    "phrases) and return the best-fitting target_agent. Never dispatch to "
    "yourself; orchestrator_only targets require the escalation gate."
)

# Known serialization formats, keyed exactly like the existing
# handoff_format mechanism key in config/provider-capabilities.yaml
# ("json" | "yaml_text_block"). The dispatch table below is the single
# declaration: adding a format = one renderer entry + config change — never a
# provider-name branch (provider-agnostic policy).


def _resolve_role_set(
    agent_meta_root: Path,
    config: dict,
    active_set: "ActiveSet | None",
    template_roles: set[str] | None,
    warn_sink: list[str] | None,
    project_root: Path | None = None,
) -> set[str]:
    """Active (Layer-2) role set: the shared ActiveSet when given, else resolved locally.

    ``ActiveSet.roles`` equals ``resolve_active_roles(require_template=True)``
    (IC-17); the sync pipeline passes its single per-sync object so no
    generator recomputes the set (QG-13 dynamic).

    ``project_root`` (#958, IC-6): a standalone caller without an ActiveSet
    still needs the project-local roles -- they are only known through
    ``compute_active_set``, which takes the consumer project root. ``None``
    keeps the historic resolution unchanged.
    """
    if active_set is None and project_root is not None:
        from .active_set import compute_active_set

        active_set = compute_active_set(
            config, agent_meta_root, project_root, warn_sink=warn_sink)
    if active_set is not None:
        return set(active_set.roles)
    from .roles import resolve_active_roles

    return set(resolve_active_roles(
        agent_meta_root,
        config,
        require_template=True,
        template_roles=template_roles,
        warn_sink=warn_sink,
    ))


def build_knowledge_engine_hints(config: dict, compact: bool = False) -> str:
    """Generate the Knowledge Engine instructions block if enabled in config.

    compact=True reduces the block to a pointer (bundle path + wiki index +
    schema) per the target rule "discoverable via ls/Read → out of the context
    file" (issue #540 B8). The path table and the agent/workflow prose are
    OVERVIEW and discoverable inside the bundle itself.
    """
    lines = []
    ke_config = config.get("knowledge-engine", {})
    if ke_config.get("enabled", False):
        bundle = ke_config.get("bundle-path", "knowledge")
        domain = ke_config.get("domain", "research")
        wiki = f"{bundle}/wiki"
        sources = f"{bundle}/sources"

        if compact:
            lines.append("## Knowledge Engine")
            lines.append("")
            lines.append(
                f"Aktiviert (Domäne: **{domain}**). Bundle: `{bundle}/` — "
                f"Index: `{wiki}/index.md`, Schema/Workflows: `{bundle}/schema.md`, "
                f"immutable Sources: `{sources}/` (LLM liest, modifiziert NIEMALS)."
            )
            return "\n".join(lines)

        lines.append("## Knowledge Engine")
        lines.append("")
        lines.append(f"Die Knowledge Engine ist aktiviert. Domäne: **{domain}**.")
        lines.append("")
        lines.append(f"**Bundle-Pfad:** `{bundle}/`")
        lines.append("| Pfad | Zweck |")
        lines.append("|------|-------|")
        lines.append(f"| `{bundle}/schema.md` | Steuerungsdokument — Konventionen, Concept Types, Workflows |")
        lines.append(f"| `{sources}/` | Immutable Raw Sources — LLM liest, modifiziert NIEMALS |")
        lines.append(f"| `{wiki}/` | OKF Knowledge Bundle — LLM-owned, strukturiertes Wiki |")
        lines.append(f"| `{wiki}/index.md` | Content-Katalog aller Wiki-Seiten (OKF §6) |")
        lines.append(f"| `{wiki}/log.md` | Chronologisches Event-Log (OKF §7) |")
        lines.append("")
        lines.append("### Knowledge-Agenten")
        lines.append(f"- **Schema-Owner:** `knowledge-curator` verwaltet `{bundle}/schema.md` und Concept-Type-Konventionen")
        lines.append("")
        lines.append("### Knowledge-Workflows")
        lines.append(f"- **Ingest:** Source in `{sources}/` ablegen → `knowledge-ingestor` verarbeitet → Wiki aktualisiert")
        lines.append("- **Query:** Frage stellen → `knowledge-querier` durchsucht Index → synthetisiert Antwort")
        lines.append("- **Lint:** `knowledge-linter` prüft Wiki-Gesundheit (Widersprüche, Orphans, OKF-Compliance)")
        lines.append("- **Migration:** `knowledge-migrator` räumt vorhandene Inhalte auf und migriert ins OKF-Format")
        lines.append("- **Gardening:** `knowledge-gardener` pflegt Links, Tags, Typos, Timestamps")
        
    return "\n".join(lines)

def build_agent_hints(
    config: dict,
    agent_meta_root: Path,
    include_table: bool = True,
    *,
    template_roles: set[str] | None = None,
    warn_sink: list[str] | None = None,
    active_set: "ActiveSet | None" = None,
    position: str = "neutral",
) -> str:
    """Generate agent usage hints for {{AGENT_HINTS}}.

    Reads hint (preferred) or description from each active agent's template frontmatter.
    If orchestrator is active, adds a prominent start hint.

    include_table:
      True  → full output: entry-point hint + per-agent role/description table.
      False → entry-point hint only. Used for providers (e.g. Claude) that inject
              agent descriptions natively — the table would be a ~1.5 KB duplication.

    ``position`` selects the entry-point text ONLY — this function resolves
    nothing (no provider, no target file, no sharer set; SPEC orchestrator
    topology §5-G5). Callers that know the physical file and its readers pass
    the resolved effective position ("primary"/"subagent"); the default
    ``"neutral"`` is the safe statement every reader can rely on and is what
    the provider-less global callers (``config.build_variables``) use.

    The active set is the shared Layer-2 resolution (gates + whitelist ∩
    generatable templates), identical to the routing targets. ``active_set``
    (IC-17) is the per-sync ActiveSet shared by all generators; when given it
    replaces the local resolution (``template_roles``/``warn_sink`` then unused).
    """
    platforms = config.get("platforms", [])
    overrides, _ = collect_sources(agent_meta_root, platforms)
    active_roles = _resolve_role_set(
        agent_meta_root, config, active_set, template_roles, warn_sink)

    lines = []
    # Determine if main-chat mode is active (no orchestrator subagent in this mode)
    _orch_cfg = config.get("orchestrator", {})
    _orch_mode_explicit = _orch_cfg.get("mode")
    if _orch_mode_explicit is not None:
        _is_main_chat_mode = str(_orch_mode_explicit).strip().lower() == "main-chat"
    else:
        # Legacy fallback: enabled=false was the old way to disable orchestrator
        _is_main_chat_mode = not _orch_cfg.get("enabled", True)

    has_orchestrator = "orchestrator" in active_roles and not _is_main_chat_mode
    if has_orchestrator and position == "primary":
        # AC-20: the role is this session's entry. Deliberately no absolute
        # spawnability claim — a provider may still support the subagent form.
        lines.append(
            "> **Einstiegspunkt:** Diese Session startet im `orchestrator`-Agenten. Ein Start im Main Chat erfüllt das Gate nur bei Delegation an den `orchestrator` — siehe `use-orchestrator.md`."
        )
    elif has_orchestrator and position == "subagent":
        # AC-16 (RVW2-1190-01): the historic wording stays byte-identical.
        lines.append(
            "> **Einstiegspunkt:** Starte mit dem `orchestrator`-Agenten für alle Entwicklungsaufgaben — Ausnahmen siehe Abschnitt »Orchestrator — Universal Router«."
        )
    elif has_orchestrator:
        # Mixed/unknown position (e.g. a shared file whose active sharers
        # disagree): state only what is true for every reader (§5-G5).
        lines.append(
            "> **Einstiegspunkt:** Entwicklungsaufgaben laufen über den `orchestrator`-Agenten. Ob er der Session-Einstieg ist oder ein Subagent, hängt von `orchestrator.topology` ab — siehe `use-orchestrator.md`."
        )
    elif _is_main_chat_mode:
        lines.append(
            "> **Einstiegspunkt:** Du bist im `main-chat` Modus. Du agierst direkt als Router und Worker (siehe `use-orchestrator.md`)."
        )

    if include_table:
        if has_orchestrator:
            lines.append("")
        lines.append("| Agent | Zuständigkeit |")
        lines.append("|-------|--------------|")
        for role, source_path in sorted(overrides.items()):
            if role not in active_roles:
                continue
            content = source_path.read_text(encoding="utf-8")
            hint = extract_frontmatter_field(content, "hint") \
                or extract_frontmatter_field(content, "description") \
                or ""
            lines.append(f"| `{role}` | {hint} |")

    # Knowledge Engine hints (only when enabled). Emitted regardless of
    # include_table — this section is not a per-agent table duplication, it's
    # entry-point orientation that every provider (including Claude, which
    # gets AGENT_HINTS_CLAUDE with include_table=False) needs to see.
    ke_hints = build_knowledge_engine_hints(config)
    if ke_hints:
        lines.append("")
        lines.append(ke_hints)

    return "\n".join(lines)


def _source_layer(source_path: Path, agent_meta_root: Path) -> str:
    """Override layer of a template: first path component below ``agents/``.

    Folder depth is not a layer priority (spec D12, #820): a domain role lives
    in ``agents/1-generic/<domain>/<role>.md`` and stays a ``1-generic`` role.
    ``source_path.parts[-2]`` reported the domain folder name instead of the
    layer. Flat and platform templates keep their historic value unchanged.

    A source outside ``agent_meta_root`` is a project-local role template
    (#958, IC-6): its layer is ``project`` -- the historic parent-folder
    fallback showed ``.meta-config``, a directory name, as a layer (R13).
    """
    try:
        rel = source_path.relative_to(agent_meta_root)
    except ValueError:
        return "project"
    if len(rel.parts) >= 3 and rel.parts[0] == AGENTS_DIR:
        return rel.parts[1]
    return source_path.parts[-2]


def build_agent_table(
    config: dict,
    agent_meta_root: Path,
    *,
    template_roles: set[str] | None = None,
    warn_sink: list[str] | None = None,
    active_set: "ActiveSet | None" = None,
    project_root: Path | None = None,
) -> tuple[str, list[str]]:
    """Generate markdown table for {{AGENT_TABLE}}. Returns (table, unmapped_warnings).

    Rows follow the shared Layer-2 activation set (config whitelist/gates ∩
    generatable templates); templates without a ROLE_MAP entry are reported in
    the returned ``unmapped`` list.

    ``project_root`` (#958, IC-6): the consumer project root as the second
    source, so a project-local role gets a row with layer ``project`` and its
    role stem as source (AC-11 c). ``None`` keeps the historic table.
    """
    from .roles import build_role_map

    platforms = config.get("platforms", [])
    overrides, _ = collect_sources(
        agent_meta_root, platforms, project_root=project_root)
    role_map = build_role_map(agent_meta_root)
    active_roles = _resolve_role_set(
        agent_meta_root, config, active_set, template_roles, warn_sink,
        project_root=project_root)

    rows = []
    unmapped = []
    for role, source_path in sorted(overrides.items()):
        if role not in active_roles:
            if not target_filename(role, role_map):
                unmapped.append(
                    f"Role '{role}' ({source_path.name}) not in ROLE_MAP — skipped in AGENT_TABLE"
                )
            continue
        layer = _source_layer(source_path, agent_meta_root)
        rows.append(f"| `{role}` | `{source_path.name}` | {layer} |")

    header = "| Agent | Quelle | Layer |\n|-------|--------|-------|"
    return header + "\n" + "\n".join(rows), unmapped


# ---------------------------------------------------------------------------
# Structured intent-routing tool definitions (issue #264)
# ---------------------------------------------------------------------------
#
# Generation-side replacement for the orchestrator prompt's prose routing
# tables. Data layer: delegation_table.get_routing_rules() (same activation
# filters as the existing tables). Emission layer (below): provider-neutral
# tool definition → per-format serialization via a mechanism-key dispatch
# table ("json" | "yaml_text_block" — the same keys the existing
# handoff_format capability uses). No provider names appear anywhere in code.

def build_routing_tool_definition(
    agent_meta_root: Path,
    config: dict,
    variables: dict,
    pipelines: dict | None = None,
    *,
    template_roles: set[str] | None = None,
    warn_sink: list[str] | None = None,
    info_sink: list[str] | None = None,
    active_set: "ActiveSet | None" = None,
) -> dict:
    """Build the provider-neutral intent-routing tool definition (issue #264).

    Args:
        agent_meta_root: agent-meta source root (for config/role-defaults.yaml).
        config: loaded project.yaml dict (``roles`` whitelist, read-only).
        variables: build-time variables (SE_ENABLED/VALIDATOR_ENABLED/
            KNOWLEDGE_ENGINE_ENABLED/DEVELOPER_TIERS_ENABLED gates).
        pipelines: effective quality-pipelines dict (same object the
            INTENT_ROUTING_TABLE builder receives) — pipelines with
            signal_keywords become structured pipeline routes.

    Returns:
        A JSON-serializable dict with two members:

        - ``tool``: the native function-calling definition —
          ``{"name", "description", "input_schema"}`` where
          ``input_schema.properties.target_agent.enum`` lists every active
          non-orchestrator role (the structured replacement for the prose
          routing table's role column).
        - ``routing``: the embedded routing knowledge —
          ``{"rules": [<per-role rule dicts>], "pipelines": [<signal-keyword
          route dicts>], "name_index": [<name-dispatch entries>]}`` (see
          :func:`delegation_table.get_routing_rules`).

        Deterministic: sorted roles/pipelines/name_index, no timestamps — two
        calls over unchanged config produce equal dicts (idempotent output
        guarantee).
    """
    # Lazy import — keeps agents.py import-light.
    from .delegation_table import get_routing_rules

    rules_data = get_routing_rules(
        agent_meta_root,
        config,
        variables,
        pipelines=pipelines,
        template_roles=template_roles,
        warn_sink=warn_sink,
        active_set=active_set,
        # Design C (#780): render examples in the project language; keywords
        # stay canonical/language-neutral.
        language=variables.get("COMMUNICATION_LANGUAGE", "en"),
        info_sink=info_sink,
    )
    return {
        "tool": {
            "name": ROUTING_TOOL_NAME,
            "description": _ROUTING_TOOL_DESCRIPTION,
            "input_schema": {
                "type": "object",
                "properties": {
                    "intent": {
                        "type": "string",
                        "description": "Verbatim user request or task line.",
                    },
                    "target_agent": {
                        "type": "string",
                        "enum": rules_data["target_agents"],
                        "description": (
                            "Active agent role to dispatch to (orchestrator "
                            "excluded: self-dispatch is forbidden)."
                        ),
                    },
                    "matched_rule": {
                        "type": "string",
                        "description": (
                            "Optional provenance: the matched keyword, example "
                            "phrase, or pipeline route."
                        ),
                    },
                },
                "required": ["intent", "target_agent"],
            },
        },
        "routing": {
            "rules": rules_data["rules"],
            "pipelines": rules_data["pipelines"],
            "name_index": rules_data["name_index"],
        },
    }


# ---------------------------------------------------------------------------
# Compact routing lines (IC-04, SPEC-CONTEXT-PROFILES-2026-10-11)
# ---------------------------------------------------------------------------
#
# Active ONLY under ``context-profile: compact`` AND ROUTE_INTENT_CALLABLE=false;
# otherwise the json / yaml_text_block render stays byte-identical (AC-01/AC-35).
# Provider selection is config/capability driven (resolved context profile +
# ``route_intent_tool`` capability) — never a provider-name branch.
#
# Deliberate deviation (C2 precedence, plan Task 2b.1): there is NO compact
# branch for ``PIPELINE_MATCH_TABLE`` — the §2 pipeline table stays verbatim
# under ``compact``. The IC-04 "single-source" clause is revisable only after the
# 2f eval, so it is intentionally not implemented here.

# Field separators the line grammar reserves: keywords use ";", fields use "|".
_ROUTING_LINE_FIELD_SEPARATORS = (";", "|")


def select_routing_examples(rule: dict) -> list[str]:
    """IC-04: the first example plus every later example without an own keyword.

    The examples arrive already language-selected (``get_routing_rules`` →
    ``_select_examples``, project language); keywords stay canonical. An example
    that repeats one of the role's own keywords (case-insensitive substring)
    adds no routing signal beyond the keyword and is dropped.
    """
    examples = [str(example) for example in (rule.get("examples") or [])]
    if not examples:
        return []
    keywords = [str(k).casefold() for k in (rule.get("keywords") or []) if str(k)]
    selected = [examples[0]]
    for example in examples[1:]:
        folded = example.casefold()
        if not any(keyword in folded for keyword in keywords):
            selected.append(example)
    return selected


def _routing_line_flags(rule: dict, name_only_agents: set[str]) -> str:
    """Flags only when non-default, fixed order: ``req``, ``rec``, ``orch-only``,
    ``name-only``; empty renders as the empty field (``||``)."""
    flags = []
    tier = rule.get("tier", "optional")
    if tier == "required":
        flags.append("req")
    elif tier == "recommended":
        flags.append("rec")
    if rule.get("orchestrator_only"):
        flags.append("orch-only")
    if rule.get("agent") in name_only_agents or rule.get("addressability") == "name_only":
        flags.append("name-only")
    return ",".join(flags)


def _routing_name_only_entries(name_index: list[dict]) -> list[dict]:
    """The ``name_only`` roles of a routing name index (agent + reason)."""
    return [
        {"agent": entry.get("agent", ""), "reason": entry.get("name_only_reason", "")}
        for entry in name_index
        if entry.get("addressability") == "name_only"
    ]


def _guard_routing_keyword(target: str, keyword: str, kind: str = "keyword") -> None:
    """Fail closed on a field the compact line format cannot represent."""
    for separator in _ROUTING_LINE_FIELD_SEPARATORS:
        if separator in keyword:
            raise SyncError(
                f"compact routing line: {target} {kind} {keyword!r} contains "
                "a line separator (';' or '|')"
            )


def render_routing_lines(
    rules: list[dict],
    pipelines: list[dict],
    name_only: list[dict],
    *,
    roster_in_harness: bool = False,
) -> str:
    """Render the compact routing line block (DEFAULT since PR 4.1).

    Line forms, deterministic and sorted by name (byte-stability):

    - ``<agent>|<flags>|<kw1>;<kw2>|<example>[/<example>]`` per keyword rule,
    - ``pipeline:<name>|<signal_keywords>`` per pipeline route,
    - one reduced ``name-only: <agent> (<reason>); …`` line (E2), dropped
      entirely when ``roster_in_harness`` is true (AC-R3).

    Returns "" when there is nothing to render.

    Raises:
        SyncError: when a keyword or selected example contains ``;`` or ``|``
            (the message names the role / pipeline and the offending value — AC-31).
    """
    from .intent_routing import render_routing_name_index_line

    name_only_agents = {str(entry.get("agent", "")) for entry in name_only}
    lines: list[str] = []
    for rule in sorted(rules, key=lambda entry: str(entry.get("agent", ""))):
        agent = str(rule.get("agent", ""))
        keywords = [str(keyword) for keyword in (rule.get("keywords") or [])]
        for keyword in keywords:
            _guard_routing_keyword(f"role '{agent}'", keyword)
        examples = select_routing_examples(rule)
        for example in examples:
            _guard_routing_keyword(f"role '{agent}'", example, kind="example")
        lines.append(
            "|".join([
                agent,
                _routing_line_flags(rule, name_only_agents),
                ";".join(keywords),
                "/".join(examples),
            ])
        )
    for pipeline in sorted(pipelines, key=lambda entry: str(entry.get("pipeline", ""))):
        name = str(pipeline.get("pipeline", ""))
        keywords = [str(keyword) for keyword in (pipeline.get("keywords") or [])]
        for keyword in keywords:
            _guard_routing_keyword(f"pipeline '{name}'", keyword)
        lines.append(f"pipeline:{name}|{';'.join(keywords)}")
    # Reduced name_index (E2): agent + reason only, and gone entirely when the
    # harness already carries the roster (AC-R3). `name_only` arrives as
    # {"agent", "reason"} from `_routing_name_only_entries` — map back to the
    # `addressability` shape the shared renderer reads.
    reduced_index = [
        {"agent": entry.get("agent", ""), "addressability": "name_only",
         "name_only_reason": entry.get("reason") or entry.get("name_only_reason") or ""}
        for entry in name_only
    ]
    reduced_line = render_routing_name_index_line(
        reduced_index, roster_in_harness=roster_in_harness
    )
    if reduced_line:
        lines.append(reduced_line)
    return "\n".join(lines) + "\n" if lines else ""


def _render_compact_routing(
    config: dict, provider: str, engine: "DelegationSyntaxEngine"
) -> bool:
    """PR 4.1 activation gate: compact routing is the DEFAULT (E-23).

    The gate is config/capability driven through ``routing-overrides.format``
    (``auto`` → compact unless a callable ``route_intent`` tool exists). It is
    deliberately decoupled from the global ``context-profile`` (W1/E-29): no
    global compact profile is activated here. An invalid format fails closed in
    :func:`resolve_routing_format`; here it degrades to the legacy render so the
    routing render never raises earlier than the config validation gate.
    """
    from .intent_routing import resolve_routing_format

    try:
        fmt = resolve_routing_format(
            config, provider, route_intent_tool=engine.has_route_intent_tool(provider)
        )
    except Exception:  # fail-soft here; validation reports the real error
        return False
    return fmt == "compact"


def _render_json_tool_definition(payload: dict) -> str:
    # Compact separators (G7, #1161): pure token cost for the model, the
    # data is identical; the block becomes one long line.
    # Limit: one ~31-40 KB line; line-wise file readers may truncate it
    # (system prompt unaffected); json.loads consumers fine.
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"


def _render_yaml_tool_definition(payload: dict) -> str:
    if _yaml is None:
        raise ValueError(
            "tool_format 'yaml_text_block' requires PyYAML "
            "(pip install pyyaml)"
        )
    return _yaml.safe_dump(
        payload,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        width=100,
    )


_TOOL_FORMAT_RENDERERS = {
    "json": _render_json_tool_definition,
    "yaml_text_block": _render_yaml_tool_definition,
}
_TOOL_FORMAT_KEYS = frozenset(_TOOL_FORMAT_RENDERERS)


def render_routing_tool_definition(
    definition: dict, tool_format: str, *, roster_in_harness: bool = False
) -> str:
    """Serialize a routing tool definition in a provider's native format.

    Format dispatch is mechanism-keyed: ``tool_format`` uses the same value
    domain as the existing ``handoff_format`` capability key in
    ``config/provider-capabilities.yaml`` — ``"json"`` for providers with
    native tool-call envelopes, ``"yaml_text_block"`` for text-mention
    providers. Known-key validation is fail-closed (mechanism-key precedent,
    see docs/spikes/2026-09-06-issue-265-async-fanout-spike.md §5.1).

    Args:
        definition: dict from :func:`build_routing_tool_definition`.
        tool_format: mechanism key — ``"json"`` or ``"yaml_text_block"``.

    Returns:
        The serialized artifact as text (``json``: compact single line with
        trailing newline).

    Raises:
        ValueError: on an unknown format key (never silently falsifies a
            provider's format); the message lists known keys only.
    """
    payload = definition
    if roster_in_harness and isinstance(definition.get("routing"), dict):
        # AC-R3: the harness already carries the roster, so the name_index
        # fallback is dropped in both the compact and json render paths.
        payload = {
            **definition,
            "routing": {
                key: value for key, value in definition["routing"].items()
                if key != "name_index"
            },
        }
    renderer = _TOOL_FORMAT_RENDERERS.get(tool_format)
    if renderer is None:
        raise ValueError(
            f"Unknown routing tool format '{tool_format}' — known formats: "
            f"{', '.join(sorted(_TOOL_FORMAT_KEYS))}"
        )
    return renderer(payload)


def build_routing_tool_definitions_for_providers(
    agent_meta_root: Path,
    config: dict,
    variables: dict,
    providers: list[str],
    pipelines: dict | None = None,
    syntax_engine: DelegationSyntaxEngine | None = None,
    *,
    template_roles: set[str] | None = None,
    warn_sink: list[str] | None = None,
    info_sink: list[str] | None = None,
    active_set: "ActiveSet | None" = None,
) -> dict[str, str]:
    """Render the routing tool definition once per provider, in its format.

    The format is read from each provider's existing ``handoff_format``
    capability key (config/provider-capabilities.yaml) via
    :class:`delegation_syntax.DelegationSyntaxEngine` — config-driven, no
    provider-name branch. Providers with an empty/absent ``handoff_format``
    get an empty string (same fail-soft semantics as the PAL engine's
    missing-definition placeholders; drift detection is the later
    consistency-check step's job).

    Args:
        agent_meta_root, config, variables, pipelines: as in
            :func:`build_routing_tool_definition` (built exactly once).
        providers: provider registry keys to render for.
        syntax_engine: optional pre-built engine (reused to avoid re-parsing
            the capability registry per caller).

    Returns:
        ``{provider: rendered artifact or ""}``.
    """
    from .delegation_syntax import DelegationSyntaxEngine  # lazy import

    engine = syntax_engine or DelegationSyntaxEngine()
    definition = build_routing_tool_definition(
        agent_meta_root,
        config,
        variables,
        pipelines=pipelines,
        template_roles=template_roles,
        warn_sink=warn_sink,
        info_sink=info_sink,
        active_set=active_set,
    )
    rendered: dict[str, str] = {}
    name_only = _routing_name_only_entries(definition["routing"]["name_index"])
    for provider in providers:
        caps = engine.get_capabilities(provider)
        tool_format = str(caps.get("handoff_format") or "")
        # IC-09 / AC-R3: provider-agnostic capability flag (never a provider
        # name branch). With the roster already in the harness, the name_index
        # is dropped from both render forms.
        roster_in_harness = bool(caps.get("roster_in_harness", False))
        if not tool_format:
            rendered[provider] = ""
        elif _render_compact_routing(config, provider, engine):
            # PR 4.1: the compact line block is the DEFAULT for providers
            # without a callable route_intent tool (capability-gated).
            rendered[provider] = render_routing_lines(
                definition["routing"]["rules"],
                definition["routing"]["pipelines"],
                name_only,
                roster_in_harness=roster_in_harness,
            )
        else:
            rendered[provider] = render_routing_tool_definition(
                definition, tool_format, roster_in_harness=roster_in_harness
            )
    return rendered
