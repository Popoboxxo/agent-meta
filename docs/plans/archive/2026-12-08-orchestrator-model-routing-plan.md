# Orchestrator Model Routing (OMR) Implementation Plan

> Status: complete (2026-12-11) · APPROVED (2026-12-10) · Rev. 2 (Plan-Review RVW-PLAN-1…23 eingearbeitet, 2026-12-08)
> Branch: `feat/omr-1501` (gestapelt auf `feat/issue-batch-1106-1113-1278-1279-1349-1501-1518` / PR #1552; Branch-Guard: keine Änderungen direkt auf `main`)

**Goal:** Eine orthogonale Orchestrator-Achse (`model-routing`, drei Auswahlquellen mit Ignore-Schaltern, Orchestrator-Modell-Pin, Runtime-Capability, Admin-UI) gemäß der approvten Spec umsetzen.
**Architecture:** Datengetrieben über `project.yaml` → `orchestrator`, Provider-Registry und `provider-capabilities`; ein Resolver in `roles.py`, ein Render-Seam in `variables.py`/`agent_sync.py`, laute Degradation ohne verifizierten Runtime-Parameter. Kein Provider-Name im Syncer.
**Tech Stack:** Python 3.9+ (stdlib + PyYAML), Markdown/YAML/JSON, pytest, bestehende Szenario-Suite.

**Spec:** `docs/specs/2026-12-07-orchestrator-model-routing-spec.md` (`spec-id: SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07`)

**Beschlossene Entscheidungen (User, 2026-12-10):**

- **Q1 Gemini-Runtime-Tokens:** Probe im Plan vorsehen; `token_map: {}` bleibt vorerst (live unverifiziert, #860).
- **Q2 Fallback-Reihenfolge:** Free vor Preferred (kostensicher).
- **Q3 `payload.model_override`:** bleibt Teil des MVP (IC-8).
- **Q4 `require-runtime-model-routing: true`:** wird NICHT eingeführt; WARNUNG statt ERROR bleibt Default-Verhalten.
- **Q6 `model-catalog`:** Format-/Pattern-Prüfung überall; Catalog-Containment nur, wenn der Provider `model-catalog` deklariert.
- **R1–R7:** mit den dokumentierten Defaults akzeptiert (keine zusätzlichen Maßnahmen in v1).

**Hinweis Findings #1/#2 (Issue #1501):** laut Issue-AC in separaten PRs; nicht Teil dieses Branches (Follow-up).

## Global Constraints

- Keine Änderung an `_TIER_SEQUENCE`, `_KNOWN_TIERS`, `model-tiers`, `model-aliases` oder der `tier_override`-Semantik.
- Kein `if provider == "..."` in `scripts/lib/`; alle Unterschiede über Config-/Capability-Keys.
- Ohne neue Keys (und ohne `free`/`preferred`-Token) bleibt der Sync-Output byte-identisch.
- Nur stdlib + PyYAML; keine neuen Runtime-Dependencies.
- Jede Änderung: erst Test (fail), dann Implementierung, dann Test (pass), dann Commit.
- Nach jeder Code-Änderung: `python scripts/sync.py --dry-run` fehlerfrei; vor dem Task-Commit `python scripts/sync.py --validate`.
- pytest immer mit Basetemp außerhalb des Arbeitsbaums: `--basetemp=/var/tmp/agent-meta-pytest`.
- Golden-/Fixture-Rebaselines nur über den dokumentierten Generator, nie handgeschrieben, und im Commit begründet.
- Conventional Commits, Englisch, ≤72 Zeichen erste Zeile.
- Neue `project.yaml`-Optionen brauchen zeitgleich ein Szenario in `tests/scenarios/` (Konvention `tests/scenarios/registry.md:14-25`).
- Keine Worktree-Isolation (`rules/1-generic/no-worktree-isolation.md`).

## File Structure

**Modify:**
- `config/project-config.schema.json` — Orchestrator-Routing-Keys (global + provider-overrides).
- `schemas/provider-entry.schema.json` — `modelChoice`/`modelChoiceList`, `free-models`, `preferred-models`, `model-literal-overrides`.
- `config/ai-providers.yaml` — Registry-Defaults der Sammler (initial nur Opencode).
- `config/provider-capabilities.yaml` — `runtime_model_override` je Provider, `by-surface.antigravity` für Gemini.
- `scripts/lib/surface_view.py` — `resolve_runtime_model_capability` (Surface-Overlay).
- `scripts/lib/roles.py` — Routing-Scope, Sammler, Ignore-Semantik, Pin, Alias-Pfad.
- `scripts/lib/provider_transform.py` — Per-Rollen-Literal vor `model-literal`.
- `scripts/lib/config.py` — `_validate_model_routing` + Aufruf in `_validate_config`.
- `scripts/lib/variables.py` — `ORCH_MODEL_*`-Flags, Pool-Block, Budget, Conditional-Registrierung.
- `config/delegation-syntax.yaml` — `{{PAL_MODEL_SLOT}}` in den Dispatch-Strings (leer ohne Daten).
- `scripts/lib/delegation_syntax.py` — `PAL_MODEL_SLOT`, `apply(..., model_slot=...)`, `resolve_model_override`.
- `scripts/lib/agent_sync.py` — Slot-Berechnung für die Orchestrator-Rolle und Übergabe an die Engine.
- `scripts/consistency-check.py` — Registrierung des neuen Checks.
- `schemas/a2a-handoff.schema.json` — `payload.model_override` (Objekt + Batch-Items).
- `rules/1-generic/a2a-delegation-gates.md` — `model_override`-Guardrails.
- `agents/1-generic/orchestrator.md` — §4a Model Routing + Frontmatter-Version.
- `docs/ui/admin-ui.html` — Orchestrator-Formular + Provider-Zeilen + Preservation-Fix.
- `scripts/admin-server.py` — `_guard_orchestrator_model_routing_write`.
- `templates/configs/agent-meta.config.example.yaml` — dokumentierter Orchestrator-Block.
- `docs/INDEX.md` — Spec-Eintrag.
- `CHANGELOG.md` — Feature-Eintrag.
- `VERSION` — Beta-Bump gemäß `conventions`-Skill.
- `AGENTS.md`, `CLAUDE.md` — versionstragende Managed Blocks nach dem Bump.
- `tests/test_provider_entry_schema.py` — Sammler-/Literal-Schema.
- `tests/test_provider_agnostic_dispatch.py` — Capability-Invariante.
- `tests/test_provider_capabilities_surface.py` — Surface-Overlay-Tests.
- `tests/test_delegation_syntax.py` — Model-Slot, `resolve_model_override`, `tier_override` lehnt `free` ab.
- `tests/test_orchestrator_topology_docs.json`-Umfeld: `tests/test_orchestrator_topology_docs.py` (AC-26-Allowlist + Kommentar); `tests/fixtures/topology-golden/schema-property-paths.json` bleibt unverändert, solange die Allowlist greift.
- `tests/fixtures/compact-golden/orchestrator.md`, `tests/fixtures/slimming-golden/orchestrator.md` (+ `README.md`) — Versions-Rebaseline.
- `tests/fixtures/topology-golden/orchestrator.declared-primary.md`, `orchestrator.declared-subagent.md`, `orchestrator.derived-primary.opencode.md`, `README.md` — Versions-Rebaseline.
- `tests/fixtures/topology-golden/a2a-delegation-gates.derived-subagent.md`, `a2a-delegation-gates.role-active.md`, `a2a-delegation-gates.declared-subagent.md`, `a2a-delegation-gates.role-inactive.md`, `tests/fixtures/active-set-prose/rules-all-active/a2a-delegation-gates.md` — Rule-Rebaseline.
- `tests/scenarios/registry.md` — Szenarien 109/110.
- `docs/plans/2026-12-08-orchestrator-model-routing-plan.md` — Status/Self-Review (OMR-18).

**Create:**
- `scripts/lib/consistency/model_routing.py` — WARNING/INFO-Checks (kein ERROR-Duplikat).
- `tests/test_orchestrator_model_routing.py` — Rollen-Auflösung, Ignore-Matrix, Pin.
- `tests/test_orchestrator_model_routing_render.py` — Variablen, Pool-Block, Template-Render.
- `tests/test_orchestrator_model_routing_config.py` — Schema- und Validierungsmatrix.
- `tests/test_orchestrator_model_routing_consistency.py` — Consistency-Findings.
- `tests/test_admin_orchestrator_model_routing.py` — Admin-Guard und Preservation.
- `tests/test_provider_transform_model_literal.py` — Per-Rollen-Literal.
- `tests/scenarios/configs/109-orchestrator-model-routing.project.yaml` + `tests/scenarios/asserts/109-orchestrator-model-routing.sh`.
- `tests/scenarios/configs/110-orchestrator-model-routing-security.project.yaml` + `tests/scenarios/asserts/110-orchestrator-model-routing-security.sh`.

**Bewusst unverändert in v1:**
- `scripts/lib/sync_pipeline.py` — die provider-skopierte Routing-Auflösung lebt in `agent_sync.py` und `roles.py`; die Mode-/Topology-Seams bleiben unverändert.
- `config/delegation-syntax.yaml`-Providerwerte für `model_slot` — der Extension-Point ist gesetzt, aber kein Provider bekommt einen Wert ohne verifizierte Probe.

---
pipeline_stages:
  implement: 3
---

### Task OMR-01: Projekt-Schema für Orchestrator-Routing

**Files:** Modify `config/project-config.schema.json`, `tests/test_orchestrator_topology_docs.py`; Create `tests/test_orchestrator_model_routing_config.py`
**Interfaces:**
- Produces: Schema-Properties `orchestrator.model` (string), `orchestrator.model-routing` (enum `static|orchestrator-decides`, default `static`), `orchestrator.ignore-tiers|ignore-free|ignore-preferred` (boolean, default `false`), `orchestrator.allow-free-for-security` (boolean, default `false`); in `orchestrator.provider-overrides.<Provider>` dieselben Keys plus `free-models`, `preferred-models` (Array), `model-literal-overrides` (StringMap).
- Consumes: bestehender `orchestrator`-Block `config/project-config.schema.json:2952`, `provider-overrides` `:3090`; AC-26-Freeze `tests/test_orchestrator_topology_docs.py:1163-1180`.
**Depends on:** keine · **Parallel:** PG-A (mit OMR-02, OMR-03)
- [ ] Step 1: Test `test_orchestrator_model_routing_schema_accepts_full_block` validiert eine Config mit allen neuen Keys per `jsonschema.Draft7Validator` (Skip-Muster wie `tests/test_context_profile_schema.py`); `test_orchestrator_model_routing_schema_rejects_unknown_enum` erwartet einen Fehler für `model-routing: dynamic`.
- [ ] Step 2: `python3 -m pytest tests/test_orchestrator_model_routing_config.py -q --basetemp=/var/tmp/agent-meta-pytest` → fail.
- [ ] Step 3: Schema-Keys ergänzen (`provider-overrides.additionalProperties` bleibt `false`).
- [ ] Step 4: `_AC26_ALLOWED_NEW_PROPERTY_PREFIXES` um begründete Einträge ergänzen (`orchestrator.model`, `orchestrator.model-routing`, `orchestrator.ignore-`, `orchestrator.allow-free-for-security`, `orchestrator.provider-overrides` mit Verweis auf diese Spec) und `python3 -m pytest tests/test_orchestrator_topology_docs.py::test_schema_has_no_new_properties -q --basetemp=/var/tmp/agent-meta-pytest` → pass. Das Fixture `tests/fixtures/topology-golden/schema-property-paths.json` bleibt unverändert, weil die Allowlist die neuen Pfade ausnimmt.
- [ ] Step 5: Test erneut → pass; `python scripts/sync.py --dry-run` fehlerfrei.
- [ ] Step 6: Commit `feat: extend orchestrator schema for model routing`.

### Task OMR-02: Provider-Registry-Schema und Sammler-Defaults

**Files:** Modify `schemas/provider-entry.schema.json`, `config/ai-providers.yaml`, `tests/test_provider_entry_schema.py`
**Interfaces:**
- Produces: `definitions.modelChoice` (`oneOf` string | object `{model, best_for}`), `definitions.modelChoiceList`; `providerEntry.properties.free-models`/`preferred-models` (`$ref modelChoiceList`), `model-literal-overrides` (StringMap).
- Consumes: `providerEntry.additionalProperties: false` (`schemas/provider-entry.schema.json:270`).
**Depends on:** keine · **Parallel:** PG-A
- [ ] Step 1: Tests `test_collector_forms_accepted` (String und Objekt), `test_best_for_over_120_chars_rejected`, `test_unknown_provider_key_still_rejected`, `test_registry_with_collectors_validates` via `providers.validate_provider_registry`.
- [ ] Step 2: pytest → fail.
- [ ] Step 3: Schema-Patch und Opencode-Defaults (`free-models: [opencode-go/deepseek-v4.1-flash, opencode-go/qwen3.7-plus]`, `preferred-models: [opencode-go/deepseek-v4-pro, opencode-go/kimi-k3]`, `best_for`-Texte ≤120 Zeichen).
- [ ] Step 4: pytest → pass; `python scripts/sync.py --dry-run` fehlerfrei.
- [ ] Step 5: Commit `feat: add model collectors to the provider registry schema`.

### Task OMR-03: Runtime-Model-Capability und Surface-Overlay

**Files:** Modify `config/provider-capabilities.yaml`, `scripts/lib/surface_view.py`, `tests/test_provider_agnostic_dispatch.py`, `tests/test_provider_capabilities_surface.py`
**Interfaces:**
- Produces: `capabilities.<Provider>.runtime_model_override` mit Basis-Keys `supported`, `verified_state`, `tool_param`, `value_kind`, `token_map`, `probe_ref`; optional `by-surface.<Profile>`; `surface_view.resolve_runtime_model_capability(provider: str, config: dict, provider_config: dict, capabilities: dict) -> dict`.
- Consumes: `runtime-gate-by-surface`-Muster (`config/provider-capabilities.yaml:325-327`), Surface-Profile (`config/ai-providers.yaml:217-300`), bestehende `surface_view`-Profilauflösung.
**Depends on:** keine · **Parallel:** PG-A
- [ ] Step 1: Tests `test_runtime_model_override_declared_for_every_provider` (Basis-Keys vorhanden), `test_verified_runtime_requires_probe_evidence` (synthetische Capability-Dicts: `VERIFIED-RUNTIME` ohne `probe_ref` bzw. `enum-token` ohne `token_map` → Fehler), `test_resolve_runtime_model_capability_without_profile`, `test_resolve_runtime_model_capability_antigravity_overlay` (synthetische Profile).
- [ ] Step 2: pytest → fail.
- [ ] Step 3: Daten eintragen: alle Provider `supported: false`, `verified_state: UNVERIFIED`, `tool_param: null`, `value_kind: null`, `token_map: {}`, `probe_ref: null`; Gemini zusätzlich `by-surface: {antigravity: {supported: true, verified_state: UNVERIFIED, tool_param: model, value_kind: enum-token}}`; Overlay-Funktion implementieren.
- [ ] Step 4: pytest → pass.
- [ ] Step 5: Commit `feat: resolve runtime model override capability`.

### Task OMR-04: Routing-Scope und Sammler auflösen

**Files:** Modify `scripts/lib/roles.py`; Create `tests/test_orchestrator_model_routing.py`
**Interfaces:**
- Produces: `_SOURCE_TOKENS: frozenset[str] = frozenset({"free", "preferred"})`; `resolve_routing_scope(project_config: dict, provider: str) -> dict`; `resolve_model_collectors(provider: str, provider_config: dict, project_config: dict) -> dict`; `has_routing_effective_tiers(provider: str, provider_config: dict, project_config: dict) -> bool`.
- Consumes: `_resolve_tier_to_model` (`scripts/lib/roles.py:293`), `apply_model_format` (`:328`).
**Depends on:** OMR-01 (Schema), OMR-02 (Registry) · **Parallel:** PG-B mit OMR-07
- [ ] Step 1: Tests `test_scope_precedence_provider_override_wins`, `test_registry_list_replaced_not_appended`, `test_collector_format_applied_once`, `test_ignore_flags_default_false`, `test_routing_effective_tiers_false_when_ignored`, `test_tier_sequence_unchanged`.
- [ ] Step 2: pytest → fail.
- [ ] Step 3: Konstanten und drei Funktionen implementieren; `modelChoice`-Einträge zu `{"model": str, "best_for": str}` normalisieren.
- [ ] Step 4: pytest → pass.
- [ ] Step 5: Commit `feat: resolve orchestrator model routing sources`.

### Task OMR-05: Ignore-Schalter in der Auflösung anwenden

**Files:** Modify `scripts/lib/roles.py`, `tests/test_orchestrator_model_routing.py`
**Interfaces:**
- Produces: `_resolve_tier_to_model(tier_or_alias: str, provider: str, provider_config: dict, project_config: dict | None = None) -> str` (Quellentokens `free`/`preferred`); `_collector_fallback(provider: str, provider_config: dict, project_config: dict, role: str) -> str`; `resolve_model()` überspringt unter `ignore-tiers` die Tier-Re-Resolution.
- Consumes: OMR-04-Funktionen.
**Depends on:** OMR-04
- [ ] Step 1: Parametrisierter Test `test_ignore_matrix` über alle 8 Kombinationen; `test_concrete_id_survives_ignore_tiers`; `test_alias_resolved_with_and_without_ignore_tiers`; `test_unmapped_tier_does_not_downgrade_to_free`; `test_empty_tiers_falls_back_to_collector`; `test_security_role_never_free_without_opt_in`.
- [ ] Step 2: pytest → fail.
- [ ] Step 3: In `_resolve_model_raw` `ignore-tiers` vor Preset-/Tier-Overrides und se-focus durchsetzen; Alias-Pfad `model_aliases` unabhängig halten; Fallback-Regeln (nur ohne routing-effektive Tiers, nie für Security ohne Opt-in, nie für Pin) implementieren.
- [ ] Step 4: pytest → pass; `python scripts/sync.py --dry-run` fehlerfrei.
- [ ] Step 5: Commit `feat: apply model source ignores during resolution`.

### Task OMR-06: Orchestrator-Modell-Pin

**Files:** Modify `scripts/lib/roles.py`, `tests/test_orchestrator_model_routing.py`
**Interfaces:**
- Produces: `ORCHESTRATOR_ROLE = "orchestrator"`; Pin-Stufe 0 in `resolve_model(role, project_config, agent_meta_root, provider="Claude", provider_config=None, log=None) -> str`.
- Consumes: `resolve_routing_scope`, `_resolve_tier_to_model`.
**Depends on:** OMR-05
- [ ] Step 1: Tests `test_pin_wins_over_inherit_and_override_all`, `test_tier_pin_resolves_under_ignore_tiers`, `test_unresolved_pin_raises_sync_error`, `test_free_pin_with_ignored_source_raises`, `test_pin_not_applied_to_worker_roles`.
- [ ] Step 2: pytest → fail.
- [ ] Step 3: Pin-Stufe implementieren (Tier/Alias/ID, `apply_model_format` genau einmal, unabhängig von `ignore-tiers` und Sammler-Fallback).
- [ ] Step 4: pytest → pass.
- [ ] Step 5: Commit `feat: pin the orchestrator model independently`.

### Task OMR-07: Per-Rollen-Literal im Provider-Transform

**Files:** Modify `scripts/lib/provider_transform.py`; Create `tests/test_provider_transform_model_literal.py`
**Interfaces:**
- Produces: effektive Literal-Auswahl `model-literal-overrides.<role>` > `model-literal` > `resolve_model()` in `_apply_agent_transform`.
- Consumes: Registry-Keys aus OMR-02, Projekt-Override `orchestrator.provider-overrides.<Provider>.model-literal-overrides` (IC-1), Rollen-Registry (`load_roles_config`).
**Depends on:** OMR-02 · **Parallel:** PG-B mit der OMR-04/05/06-Kette
- [ ] Step 1: Tests `test_role_literal_beats_provider_literal`, `test_other_roles_keep_provider_literal`, `test_no_literal_override_keeps_resolve_model`, `test_project_override_beats_registry`.
- [ ] Step 2: pytest → fail.
- [ ] Step 3: Literal-Auflösung implementieren (kein Provider-Name im Code).
- [ ] Step 4: pytest → pass.
- [ ] Step 5: Commit `feat: honor per-role model literal overrides`.

### Task OMR-08: Render-Variablen und Pool-Budget

**Files:** Modify `scripts/lib/variables.py`; Create `tests/test_orchestrator_model_routing_render.py`
**Interfaces:**
- Produces: `MODEL_POOL_LIMITS = {"compact": (20, 1600), "full": (40, 4000)}`; `_model_routing_flags(config: dict, provider: str, provider_config: dict) -> dict[str, str]`; `_model_pool_block(provider: str, provider_config: dict, project_config: dict) -> str`; Conditionals `ORCH_MODEL_ROUTING_DECIDES`, `ORCH_MODEL_ROUTING_EFFECTIVE`, `ORCH_MODEL_ROUTING_DEGRADED`, `ORCH_MODEL_FIXED_SET`, `ORCH_DYNAMIC_TIERS`, `ORCH_DYNAMIC_FREE`, `ORCH_DYNAMIC_PREFERRED`; Werte `ORCH_MODEL_FIXED`, `ORCH_MODEL_POOL_BLOCK`.
- Consumes: `_FALSE_DEFAULT_CONDITIONALS` (`scripts/lib/variables.py:80-112`), `strip_inactive_conditional_blocks` (`:690`), OMR-03-Capability, OMR-05-Resolver.
**Depends on:** OMR-03, OMR-05
- [ ] Step 1: Tests `test_flags_default_inactive`, `test_pool_contains_only_active_sources`, `test_tier_line_carries_resolved_model_id`, `test_pool_truncates_compact_budget`, `test_pool_truncates_full_budget`.
- [ ] Step 2: pytest → fail.
- [ ] Step 3: Builder und Registrierung implementieren (Boolean-Gates nur als `true`/`false`; Werte nie als `{{#if}}`).
- [ ] Step 4: pytest → pass.
- [ ] Step 5: Commit `feat: render the orchestrator model pool`.

### Task OMR-09: Config-Validierung für Model Routing

**Files:** Modify `scripts/lib/config.py`, `tests/test_orchestrator_model_routing_config.py`
**Interfaces:**
- Produces: `_validate_model_routing(config: dict, config_path: Path, provider_config: dict, active_set: ActiveSet) -> None`; Aufruf in `_validate_config` nach `_validate_model_inheritance`.
- Consumes: `resolve_routing_scope`, `resolve_model_collectors`, `has_routing_effective_tiers`, `_apply_agent_transform`-Literaldaten, `load_providers_config`.
**Depends on:** OMR-03, OMR-06, OMR-07, OMR-08
- [ ] Step 1: Tabellengetriebene Tests `test_routing_mode_matrix` (`invalid`, `main-chat-conflict`, `inert`), `test_model_block_conflicts` (`override-all-conflict`, `inherit-conflict`, `conflict`), `test_orchestrator_pin` (`unresolved`, `ignored-source`, `global-nonportable`, `double-pin`), `test_ignore_flags` (`empty-pool`, `ignore-type`), `test_security_free_only`, `test_collector_entries` (`duplicate`, `empty-model`, `best-for-invalid`, `invalid-model`, `unknown-provider`, `model-literal.unknown-role`) mit `pytest.raises(SystemExit)` bzw. Warn-Assertion.
- [ ] Step 2: pytest → fail.
- [ ] Step 3: `_validate_model_routing` implementieren; ERRORs `sys.exit(1)`, WARNUNGEN über `SyncLog`; `empty-pool` nur bei projekt-konfigurierten Routing-Keys.
- [ ] Step 4: pytest → pass; `python scripts/sync.py --validate` auf dem eigenen Repo grün.
- [ ] Step 5: Commit `feat: validate orchestrator model routing`.

### Task OMR-10: Orchestrator-Template §4a und Versions-Rebaseline

**Files:** Modify `agents/1-generic/orchestrator.md`, `tests/test_orchestrator_model_routing_render.py`, `tests/fixtures/compact-golden/orchestrator.md`, `tests/fixtures/slimming-golden/orchestrator.md`, `tests/fixtures/slimming-golden/README.md`, `tests/fixtures/topology-golden/orchestrator.declared-primary.md`, `tests/fixtures/topology-golden/orchestrator.declared-subagent.md`, `tests/fixtures/topology-golden/orchestrator.derived-primary.opencode.md`, `tests/fixtures/topology-golden/README.md`
**Interfaces:**
- Consumes: `ORCH_MODEL_ROUTING_DECIDES`, `ORCH_MODEL_FIXED_SET`, `ORCH_MODEL_FIXED`, `ORCH_MODEL_POOL_BLOCK`, `ORCH_MODEL_ROUTING_DEGRADED`.
- Produces: Abschnitt `## 4a. Model routing (orchestrator-decides)` direkt nach §4, vor §5; Orchestrator-Frontmatter-Version gebumpt.
**Depends on:** OMR-08
- [ ] Step 1: Render-Tests `test_section_absent_without_decides`, `test_section_renders_pool_and_rules`, `test_section_renders_degraded_note`, `test_section_renders_fixed_model`, `test_orchestrator_version_bumped` (Golden-Vergleich normalisiert die `version:`/`generated-from:`-Zeile).
- [ ] Step 2: pytest → fail.
- [ ] Step 3: Template-Abschnitt mit `{{#if}}`-Gates einfügen und Frontmatter-Version bumpen; ohne neue Keys bleibt der Render (außer Version) byte-identisch.
- [ ] Step 4: Golden-Fixtures über das dokumentierte Verfahren (`tests/fixtures/topology-golden/README.md` „How the fixtures were generated", `tests/fixtures/slimming-golden/README.md`) regenerieren; `python3 -m pytest tests/test_ac01_render_identity.py tests/test_orchestrator_topology_docs.py tests/test_context_budgets.py -q --basetemp=/var/tmp/agent-meta-pytest` → pass.
- [ ] Step 5: `python scripts/sync.py --dry-run` fehlerfrei.
- [ ] Step 6: Commit `feat: add the model routing section to the orchestrator`.

### Task OMR-11: Model-Slot durch die Delegation reichen

**Files:** Modify `scripts/lib/delegation_syntax.py`, `scripts/lib/agent_sync.py`, `config/delegation-syntax.yaml`, `tests/test_delegation_syntax.py`
**Interfaces:**
- Produces: `DelegationSyntaxEngine.PLACEHOLDERS["PAL_MODEL_SLOT"] = "model_slot"`; `DelegationSyntaxEngine.apply(self, content: str, provider: str, log: SyncLog | None = None, model_slot: str | None = None) -> str`; `agent_sync._model_slot_for_role(role: str, merged_vars: dict, provider_config: dict) -> str`; `agent_sync._model_token_hint(provider: str, provider_config: dict, merged_vars: dict) -> str`.
- Consumes: `ORCH_MODEL_ROUTING_EFFECTIVE`, `runtime_model_override.token_map`, Agent-Render-Seam `scripts/lib/agent_sync.py:1135-1136`.
- Semantik: `<model>` wird zur Laufzeit vom Orchestrator aus dem Pool gefüllt; `token_map` wird als Hinweis in §4a gerendert, nie sync-zeitlich in den Slot eingesetzt. Der Pin füllt die Agent-Frontmatter, nicht den Delegations-Slot.
**Depends on:** OMR-03, OMR-08
- [ ] Step 1: Tests `test_apply_replaces_model_slot`, `test_apply_without_slot_keeps_delegate_bytes`, `test_slot_only_for_orchestrator_and_effective`, `test_unmapped_token_warns_and_emits_empty`, `test_tier_override_rejects_free`.
- [ ] Step 2: pytest → fail.
- [ ] Step 3: `apply`-kwarg, `{{PAL_MODEL_SLOT}}` am Ende der Dispatch-Ausdrücke in `config/delegation-syntax.yaml`, Slot-/Hint-Berechnung im Aufrufer (Rolle + Variablen) und Übergabe implementieren.
- [ ] Step 4: pytest → pass.
- [ ] Step 5: Commit `feat: pass the runtime model slot through delegation`.

### Task OMR-12: A2A-`model_override`-Contract

**Files:** Modify `schemas/a2a-handoff.schema.json`, `rules/1-generic/a2a-delegation-gates.md`, `scripts/lib/delegation_syntax.py`, `tests/test_delegation_syntax.py`, `tests/fixtures/topology-golden/a2a-delegation-gates.derived-subagent.md`, `tests/fixtures/topology-golden/a2a-delegation-gates.role-active.md`, `tests/fixtures/topology-golden/a2a-delegation-gates.declared-subagent.md`, `tests/fixtures/topology-golden/a2a-delegation-gates.role-inactive.md`, `tests/fixtures/active-set-prose/rules-all-active/a2a-delegation-gates.md`
**Interfaces:**
- Produces: `DelegationSyntaxEngine.resolve_model_override(self, envelope: dict, provider: str, role: str | None = None, project_config: dict | None = None, provider_config: dict | None = None) -> dict`; Schema-Feld `payload.model_override` (string, auch je Batch-Item).
- Consumes: `resolve_routing_scope`, `resolve_model_collectors`, `_resolve_tier_to_model`, `apply_model_format`, `has_routing_effective_tiers`, `tier-override-policy.security-critical-roles`.
**Depends on:** OMR-11 (gleiche Dateien)
- [ ] Step 1: Tests `test_model_override_outside_pool_rejected`, `test_model_override_batch_default_and_entry`, `test_security_role_free_blocked_without_opt_in`, `test_audit_record_applied_and_rejected`, `test_schema_accepts_model_override`.
- [ ] Step 2: pytest → fail.
- [ ] Step 3: Schema, Rule-Abschnitt und Referenz-Implementierung ergänzen (dormant by design dokumentiert; `provider` ist Pflicht und wird nie aus dem Envelope abgeleitet; Audit-Record je Eintrag).
- [ ] Step 4: Rule-Fixtures über `render_topology_rule` (`tests/test_ac01_render_identity.py`) bzw. `_render_gate_rule` (`tests/test_opencode_positions.py`) regenerieren; `python3 -m pytest tests/test_ac01_render_identity.py tests/test_orchestrator_topology_docs.py -q --basetemp=/var/tmp/agent-meta-pytest` → pass.
- [ ] Step 5: Commit `feat: add model override to the a2a handoff`.

### Task OMR-13: Consistency-Check

**Files:** Create `scripts/lib/consistency/model_routing.py`; Modify `scripts/consistency-check.py`; Create `tests/test_orchestrator_model_routing_consistency.py`
**Interfaces:**
- Produces: `check_model_routing(project_root: Path, config: dict, provider_config: dict, agent_meta_root: Path) -> list[Finding]`.
- Consumes: `Finding`/`Severity` (`scripts/lib/consistency/report.py`), Runner-Muster `scripts/consistency-check.py:65,270`, OMR-03-Capability, OMR-08-Budget, OMR-09-Validierungsdaten.
**Depends on:** OMR-03, OMR-08, OMR-09
- [ ] Step 1: Tests `test_each_warning_emitted_once`, `test_no_load_time_error_duplicated`, `test_consistency_warnings` (degraded, ignore-static, ignore-dead, security-free-optin, inherit-shadow, free-priced, inert), `test_literal_shadow`, `test_prompt_budget`, `test_summary_info_per_provider`.
- [ ] Step 2: pytest → fail.
- [ ] Step 3: Check implementieren und im Runner registrieren; nur WARNING/INFO.
- [ ] Step 4: pytest → pass; `python scripts/sync.py --validate` grün.
- [ ] Step 5: Commit `feat: report model routing consistency findings`.

### Task OMR-14: Admin-UI und Server-Guard

**Files:** Modify `docs/ui/admin-ui.html`, `scripts/admin-server.py`; Create `tests/test_admin_orchestrator_model_routing.py`
**Interfaces:**
- Produces: `_guard_orchestrator_model_routing_write(self, section: str, data: Any, existing: dict) -> None`; UI-Felder im Orchestrator-Formular (`model`, `model-routing`, `ignore-*`, `allow-free-for-security`, Sammler, `model-literal-overrides`).
- Consumes: `_guard_model_block_write`-Muster (`scripts/admin-server.py:6600-6647`), Save-Site `:6312`.
**Depends on:** OMR-09
- [ ] Step 1: Tests `test_mode_reset_preserves_other_provider_keys`, `test_empty_provider_entry_deleted`, `test_guard_rejects_decides_with_inherit`, `test_guard_rejects_empty_pool`, `test_orchestrator_fields_roundtrip`.
- [ ] Step 2: pytest → fail.
- [ ] Step 3: Preservation-Fix (`delete provOverrides[provider].mode`; Eintrag erst löschen, wenn er leer ist), Guard und Formularfelder implementieren.
- [ ] Step 4: pytest → pass; `python scripts/sync.py --dry-run` fehlerfrei.
- [ ] Step 5: Commit `feat: edit orchestrator model routing in the admin ui`.

### Task OMR-15: Doku und Release-Metadaten

**Files:** Modify `templates/configs/agent-meta.config.example.yaml`, `docs/INDEX.md`, `CHANGELOG.md`, `VERSION`, `AGENTS.md`, `CLAUDE.md`
**Interfaces:**
- Produces: dokumentierter Beispiel-Block, Spec-Index-Eintrag, CHANGELOG-Zeile, `VERSION`-Bump und regenerierte versionstragende Managed Blocks.
- Consumes: `conventions`-Skill (Bump-Pflicht), OMR-10 (Orchestrator-Version ist dort bereits gebumpt).
**Depends on:** OMR-10, OMR-11, OMR-12, OMR-13, OMR-14
- [ ] Step 1: Beispiel-Block mit allen Keys und Kommentaren ergänzen; `docs/INDEX.md` und `CHANGELOG.md` aktualisieren; `VERSION` bumpen.
- [ ] Step 2: `python scripts/sync.py` (ggf. `--render-standalone`) ausführen, `git status` prüfen und nur die versionstragenden Managed Blocks (`AGENTS.md`, `CLAUDE.md`) übernehmen.
- [ ] Step 3: `python scripts/sync.py --dry-run` und `--validate` → grün; `python scripts/sync.py --check` → rc 0.
- [ ] Step 4: Commit `docs: document orchestrator model routing`; Commit `chore: bump version for model routing`.

### Task OMR-16: Szenario 109 (Pool, Pin, Degradation)

**Files:** Create `tests/scenarios/configs/109-orchestrator-model-routing.project.yaml`, `tests/scenarios/asserts/109-orchestrator-model-routing.sh`; Modify `tests/scenarios/registry.md`
**Interfaces:**
- Consumes: alle Framework-Keys aus OMR-01 bis OMR-15.
- Produces: Katalog-Eintrag `109-orchestrator-model-routing`.
**Depends on:** OMR-15
- [ ] Step 1: Szenario-Config anlegen: Provider Claude + Opencode; `model-routing: orchestrator-decides`; Opencode `ignore-tiers: true`, `ignore-free: false`, `ignore-preferred: true`, Sammler befüllt, `model`-Pin, `model-inherit-main-chat.Opencode: false`; Claude `ignore-tiers: false`.
- [ ] Step 2: Assert-Script anlegen. Präzise pro Datei:
  - `.opencode/agents/orchestrator.md`: §4a vorhanden; `free:`-Zeile vorhanden; **keine** `tiers:`-Zeile; **keine** `preferred:`-Zeile; Degradations-Hinweis vorhanden; Frontmatter `model:` = aufgelöster Pin.
  - `.claude/agents/orchestrator.md`: `tiers:`-Zeile mit Modell-ID vorhanden; `preferred:`-Zeile vorhanden (Claude hat keinen Ignore-Override); Free-Zeile vorhanden.
  - Genau ein Orchestrator-Artefakt je Provider (kein `orchestrator--*`).
- [ ] Step 3: `SCENARIO_PROFILE=dev tests/scenarios/run.sh 109` → fail.
- [ ] Step 4: `SCENARIO_PROFILE=dev tests/scenarios/run.sh 109` und `SCENARIO_PROFILE=release tests/scenarios/run.sh 109` → PASS.
- [ ] Step 5: Commit `test: add the orchestrator model routing scenario`.

### Task OMR-17: Szenario 110 (Free-only + Security-Opt-in)

**Files:** Create `tests/scenarios/configs/110-orchestrator-model-routing-security.project.yaml`, `tests/scenarios/asserts/110-orchestrator-model-routing-security.sh`; Modify `tests/scenarios/registry.md`
**Interfaces:**
- Consumes: `allow-free-for-security`, `ignore-tiers`, `ignore-preferred`, Free-Sammler.
- Produces: Katalog-Eintrag `110-orchestrator-model-routing-security`; der Negativfall (ohne Opt-in → exit 1) bleibt in `tests/test_orchestrator_model_routing_config.py::test_security_free_only`.
**Depends on:** OMR-16 (gleiche Registry-Datei)
- [ ] Step 1: Szenario-Config anlegen (Opencode free-only, Security-Rolle aktiv, `allow-free-for-security: true`) und Assert-Script anlegen.
- [ ] Step 2: `SCENARIO_PROFILE=dev tests/scenarios/run.sh 110` → fail.
- [ ] Step 3: Assert-Split: `dev` prüft rc 0 und das Security-Rollen-Modell aus dem Free-Pool; `release` prüft zusätzlich die Consistency-WARNUNG `model-routing.security-free-optin` im Sync-Log (dev läuft nur `--validate-config-only`, `registry.md:35-40`).
- [ ] Step 4: `SCENARIO_PROFILE=dev tests/scenarios/run.sh 110` und `SCENARIO_PROFILE=release tests/scenarios/run.sh 110` → PASS.
- [ ] Step 5: Commit `test: cover free-only security routing`.

### Task OMR-18: Gesamt-Verifikation und Self-Review

**Files:** Modify `docs/plans/2026-12-08-orchestrator-model-routing-plan.md` (Status/Self-Review), keine Produktdateien
**Interfaces:**
- Consumes: alle vorherigen Tasks.
- Produces: grüne Verifikation und dokumentiertes AC-Mapping.
**Depends on:** OMR-16, OMR-17
- [ ] Step 1: `python scripts/sync.py --dry-run` und `python scripts/sync.py --validate` → fehlerfrei.
- [ ] Step 2: `python scripts/sync.py --check` → kein unerwarteter Drift.
- [ ] Step 3: `python3 -m pytest tests/test_orchestrator_model_routing.py tests/test_orchestrator_model_routing_render.py tests/test_orchestrator_model_routing_config.py tests/test_orchestrator_model_routing_consistency.py tests/test_admin_orchestrator_model_routing.py tests/test_provider_transform_model_literal.py tests/test_provider_entry_schema.py tests/test_provider_agnostic_dispatch.py tests/test_provider_capabilities_surface.py tests/test_delegation_syntax.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 4: `tests/scenarios/run.sh` (release) → ohne neue FAILs.
- [ ] Step 5: Plan-Self-Review unten aktualisieren (jedes AC abgedeckt), `Status: complete`.
- [ ] Step 6: Commit `chore: verify orchestrator model routing`.

## Self-Review (Spec ↔ Task ↔ Test)

| AC | Task(s) | Test/Szenario (exakt) | Ergebnis (Verifikation 2026-12-11) |
|---|---|---|---|
| AC-1 | OMR-08, OMR-10, OMR-18 | `test_flags_default_inactive`, `test_section_absent_without_decides`, Szenario `71-check-idempotency-all-providers` | ✔ beide Tests grün; Szenario 71 PASS |
| AC-2 | OMR-04, OMR-05 | `test_tier_sequence_unchanged`, `test_unmapped_tier_does_not_downgrade_to_free` | ✔ grün |
| AC-3 | OMR-05, OMR-11 | `test_ignore_matrix`, `test_tier_override_rejects_free` | ✔ `test_ignore_matrix` 8/8, `test_tier_override_rejects_free` grün |
| AC-4 | OMR-05 | `test_ignore_matrix` (8 Kombinationen) | ✔ 8/8 grün |
| AC-5 | OMR-05 | `test_ignore_matrix`, `test_concrete_id_survives_ignore_tiers` | ✔ grün; zusätzlich `test_resolve_model_skips_tier_reresolution_under_ignore_tiers`, `test_alias_resolved_with_and_without_ignore_tiers` |
| AC-6 | OMR-05 | `test_empty_tiers_falls_back_to_collector`, `test_unmapped_tier_does_not_downgrade_to_free` | ✔ grün |
| AC-7 | OMR-06, OMR-07, OMR-09 | `test_pin_wins_over_inherit_and_override_all`, `test_tier_pin_resolves_under_ignore_tiers`, `test_role_literal_beats_provider_literal`, `test_orchestrator_pin` | ✔ grün (`test_orchestrator_pin` 4/4; zusätzlich `test_pinned_orchestrator_skips_collector_fallback`) |
| AC-8 | OMR-09 | `test_routing_mode_matrix` | ✔ `test_routing_mode_matrix_errors` 4/4 + `test_routing_mode_matrix_inert` grün |
| AC-9 | OMR-09 | `test_model_block_conflicts` | ✔ 3/3 grün |
| AC-10 | OMR-09, OMR-17 | `test_security_free_only`, Szenario `110-orchestrator-model-routing-security` | ✔ Test grün; Szenario 110 PASS (`dev` + `release`) |
| AC-11 | OMR-13 | `test_each_warning_emitted_once`, `test_no_load_time_error_duplicated` | ✔ grün |
| AC-12 | OMR-04 | `test_registry_list_replaced_not_appended` | ✔ grün |
| AC-13 | OMR-04, OMR-09 | `test_collector_format_applied_once`, `test_collector_entries` | ✔ grün |
| AC-14 | OMR-08, OMR-10 | `test_pool_truncates_compact_budget`, `test_pool_truncates_full_budget`, `test_tier_line_carries_resolved_model_id` | ✔ grün |
| AC-15 | OMR-16 | Szenario `109-orchestrator-model-routing` Assert „genau ein Orchestrator-Artefakt je Provider" | ✔ Szenario 109 PASS (`dev` + `release`) |
| AC-16 | OMR-12 | `test_model_override_outside_pool_rejected`, `test_model_override_batch_default_and_entry`, `test_schema_accepts_model_override` | ✔ grün |
| AC-17 | OMR-14 | `test_orchestrator_fields_roundtrip`, `test_mode_reset_preserves_other_provider_keys`, `test_empty_provider_entry_deleted`, `test_guard_rejects_decides_with_inherit`, `test_guard_rejects_empty_pool` | ✔ 5/5 grün |
| AC-18 | OMR-02 | `test_registry_with_collectors_validates`, `test_unknown_provider_key_still_rejected` | ✔ grün |
| AC-19 | OMR-03 | `test_runtime_model_override_declared_for_every_provider`, `test_verified_runtime_requires_probe_evidence`, `test_resolve_runtime_model_capability_antigravity_overlay` | ✔ grün (`test_runtime_model_override_declared_for_every_provider` 9/9) |
| AC-20 | OMR-16, OMR-17 | Szenarien 109/110 je `dev` **und** `release` | ✔ alle vier Läufe PASS |
| AC-21 | OMR-15, OMR-18 | `sync.py --validate`, `--check`, INDEX/CHANGELOG | ✔ `--validate` rc 0, `--check` rc 0; Spec in `docs/INDEX.md`, CHANGELOG-Eintrag vorhanden |
| AC-22 | OMR-09 | die acht Code-Gruppen-Tests aus IC-5 | ✔ `test_routing_mode_matrix_errors`/`_inert`, `test_model_block_conflicts`, `test_orchestrator_pin`, `test_ignore_flags`, `test_security_free_only`, `test_collector_entries`, `test_consistency_warnings` (7/7), `test_literal_shadow`; `model-slot.unmapped` in `test_unmapped_token_warns_and_emits_empty`, `security-free-blocked` in `test_security_role_never_free_without_opt_in` |

**Self-Review-Ergebnis:** Jedes AC hat mindestens einen Task und einen exakt benannten Test. Jeder Task nennt Dateien, Symbole und Commit-Message. Datei-Ownership ist über `Depends on` disjunkt gehalten (roles.py-Kette OMR-04→05→06, delegation_syntax-Kette OMR-11→12, Registry-Datei OMR-16→17). Golden-/Rebaseline-Artefakte sind OMR-10 (Version) und OMR-12 (A2A-Rule) zugeordnet. Das Plan-Review RVW-PLAN-1…23 ist vollständig eingearbeitet.

## Umsetzungsstand (OMR-18, 2026-12-11)

Verifikation auf `feat/omr-1501` (Arbeitsbaum; finaler Rebaseline-Commit `8647a3c2`):

- `python3 scripts/sync.py --dry-run` → rc 0 (`0 action(s) | 464 unchanged | 67 skipped | 12 warning(s)`).
- `python3 scripts/sync.py --validate` → rc 0.
- `python3 scripts/sync.py --check` → rc 0 (kein Drift; „Provider context files are up to date").
- pytest der zehn OMR-Testdateien → **293 passed**, rc 0.
- `SCENARIO_PROFILE=release tests/scenarios/run.sh` → 106 Szenarien, 105 PASS, 1 FAIL: `64-codex-toml-validity` (`validate=1`, `doc-index.missing-index` im Szenario-Temp-Projekt). Auf `HEAD` ohne die OMR-Arbeitsbaum-Änderungen identisch reproduziert → pre-existing, nicht OMR-verursacht. `109`/`110` PASS; `SCENARIO_PROFILE=dev` für `109`/`110` ebenfalls PASS.

**Abweichungen (bewusst):** keine offenen.

**Aufgelöst (2026-12-12):**
- Fanout-Model-Slot: Der Fanout-Dispatch trägt den Slot jetzt für alle 9 Provider (IC-7; `{{PAL_MODEL_SLOT}}` in `config/delegation-syntax.yaml`).
- `_model_token_hint`: erhält die echte Projekt-Config und wendet das Surface-Overlay an (IC-3; `resolve_runtime_model_capability`).

**Follow-ups:**
- `scripts/lib/roles.py` > 1000 Zeilen → Modul-Split in separatem Ticket/PR.
- Findings #1/#2 aus Issue #1501 → separate PRs.
- Pre-existing, nicht OMR-verursachte Testausfälle: `tests/test_runtime_config_readers.py` (2), `tests/test_orchestrator_topology_effective_flags.py` (9, auch auf `HEAD` rot), Szenario `64-codex-toml-validity`.
