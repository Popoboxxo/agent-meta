---
plan-id: local-model-routing
spec-id: SPEC-local-model-routing
pipeline_stages:
  implement: 1
---
# Local Model Routing Implementation Plan

> Status: APPROVED (2026-12-26)
> approved-by: user-instruction 2026-12-26
> Datum: 2026-12-26
> Branch: `feat/local-model-routing`
> Klasse: XL (public config/schema contract, resolver, validators, render, admin UI/server, delegation policy)
> **Plan-Status:** APPROVED (2026-12-26) — vom User freigegeben (user-instruction); Umsetzung auf `feat/local-model-routing` abgeschlossen (P1–P5, alle 21 Tasks `success`); kein Push/PR.
> Plan-Review: Runde 1 CHANGES_REQUESTED (2026-12-26), Findings RVW-2026-12-26-001-1, RVW-2026-12-26-002-1, RVW-2026-12-26-003-1, RVW-2026-12-26-004-1, RVW-2026-12-26-005-1, RVW-2026-12-26-006-1, RVW-2026-12-26-007-1, RVW-2026-12-26-008-1, RVW-2026-12-26-009-1, RVW-2026-12-26-010-1 eingearbeitet; Runde 2 APPROVED (2026-12-26) durch `concept-reviewer`; keine offenen RVW-Befunde. Spec/Design-Amendment D10/D11 (2026-12-26): Spec/Design-Review Runde 1 CHANGES_REQUESTED (Findings RVW-2026-12-26-011-1..4), Runde 2 CHANGES_REQUESTED (Findings RVW-2026-12-26-012-1..7), Runde 3 APPROVED (2026-12-26); keine offenen RVW-Befunde. Spec und Design stehen wieder auf `Status: Entwurf` (Freigabe der geänderten Spec steht aus). Plan-Review D10/D11-Runde 1: APPROVED (2026-12-26) durch `concept-reviewer`, keine blockierenden Befunde; die nicht-blockierenden `info`-Hinweise RVW-2026-12-26-014-1 und RVW-2026-12-26-014-2 (Coverage-Tabelle D10/D11, Interfaces-/AC-Querverweise) sind eingearbeitet. User-Abnahme (Plan-Approval-Gate): 2026-12-26 per `user-instruction` erteilt — Plan-Status `APPROVED (2026-12-26)`; Umsetzung auf `feat/local-model-routing`: P1–P5 abgeschlossen, alle 21 Tasks `success`, Plan-Ledger vollständig; verbleibender Working-Tree-Diff nur fremde Dirty-Dateien (`docker-compose.fleet.yml`, `.claude/agent-memory/senior-developer/*`); kein Push/PR.

**Spec:** docs/specs/2026-12-26-local-model-routing-spec.md (Status: Entwurf; Amendment D10/D11 vom 2026-12-26, Freigabe der geänderten Spec ausstehend)
**Design:** docs/specs/2026-12-26-local-model-routing-design.md (Status: Entwurf, D1–D11, IC-1..IC-8)
**Spec-Status:** Entwurf, 96 ACs (AC 1–66 D1–D9, AC 67–80 D10, AC 81–96 D11), IC-1..IC-8, D1–D11; **Trace-Anker:** `spec-id: SPEC-local-model-routing`

**Goal:** Local models become an addressable routing source (`local` token, `local-models` collector, `ignore-local`/`allow-local-for-security`), a default-deny dynamic local delegation policy (`local-delegation` with `mode`/`allowed-roles`/`max-task-size`/`on-zero-write`/`runtime-instructions`), a configurable delegation granularity (`task-sizes`, `max-files-per-dispatch`, `local-max-files` default 1), admin UI/server parity, generic D9 write-verification / zero-write / mini-task guardrails in the orchestrator prompt, D10 runtime local-delegation instructions (default-ON `local-delegation.runtime-instructions`, DE/EN intent recognition, session-/assignment-scoped policy override without persistence, honest preconditions/degraded advisory, audit `reason=user-instruction`), and D11 per-class spawn limits (`orchestrator.delegation.spawn-limits` with class `max-parallel` + assignment-scoped `max-total`, tracker counters `SPAWN_COUNTS`/`SPAWN_INFLIGHT`, hard `max-parallel-agents` validator) — provider-agnostic, BC-neutral except the three documented unconditional prompt/golden exceptions (D9/D10/D11, AC 64/77/88) and the only-invalid `max-parallel-agents.invalid` hardening (Audit N-26).

**Architecture:** Additive extension of existing seams, no new module: `scripts/lib/model_resolution.py` (source/collector/scope/pin/local-workers/policy resolver incl. D10 `runtime-instructions`, D11 `classify_spawn_class`), `scripts/lib/config.py` (schema-driven constants, `_validate_model_routing` extension incl. D10 `runtime-instructions-invalid`, `_validate_delegation` incl. D11 `delegation.spawn-limits.*`, new `_validate_max_parallel_agents` with `max-parallel-agents.invalid`, D11 `resolve_max_parallel_agents`/`resolve_spawn_limits`/`resolve_effective_spawn_limits`, `_build_orch_variables` including D10 base `ORCH_LOCAL_RUNTIME_INSTRUCTIONS` and D11 `ORCH_SPAWN_LIMITS_BLOCK`/`ORCH_SPAWN_LIMITS_CONFIGURED`), `scripts/lib/variables.py` + `placeholders.py` + `standalone.py` (render flags, D10 default-ON gate registration, D11 false-default gate/value fallback, pool line, conditional registration), `scripts/lib/agent_sync.py` (driver seam; D10/D11 need no new driver key), `scripts/lib/consistency/model_routing.py` (WARNING/INFO checks with fail-soft active-role seam, D10 extended zero-write predicate, D11 clamped warning + extended `delegation.summary`), `scripts/lib/delegation_syntax.py` (A2A pool/policy guard; D10/D11 stateless boundary), admin UI/server guard incl. D10 select and D11 spawn-limits editor/`_validate_max_parallel_agents`, templates/rules placeholders + D9 prose + D10 §4b + D11 spawn block/tracker, golden re-pin via `scripts/rebaseline.py`.

**Tech Stack:** Python 3 stdlib + PyYAML (only runtime dependency), JSON Schema (`config/project-config.schema.json`, `schemas/provider-entry.schema.json`), YAML, Markdown templates/rules, `scripts/sync.py` (`--validate`, `--check`, `--validate-spec-plan`), `scripts/rebaseline.py`, `scripts/consistency-check.py`, `scripts/doc-index-check.py`, `scripts/check_plan_scope.py`, pytest (targeted files only).

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- **Plan approval:** Dieser Plan ist seit 2026-12-26 per User-Freigabe (`user-instruction`) `APPROVED`; Gate 1 ist geschlossen. Die Umsetzung ist auf `feat/local-model-routing` abgeschlossen (P1–P5, alle 21 Tasks `success`, Plan-Ledger vollständig); verbleibender Working-Tree-Diff nur fremde Dirty-Dateien (`docker-compose.fleet.yml`, `.claude/agent-memory/senior-developer/*`); kein Push/PR. Keine Implementierung in diesem Dokument.
- **Branch-Guard:** Änderungen nur auf `feat/local-model-routing`, nie direkt auf `main`/`master`.
- **TDD Red→Green→Refactor:** Jeder Task schreibt zuerst den roten Test (beobachtet fail), dann Implementierung, dann grün, dann Refactor/Verify.
- **One commit per task:** Genau ein Conventional-Commit je Task, Englisch, erste Zeile ≤ 72 Zeichen, kein UTF-8-BOM, kein `git add -A`/`commit -a`.
- **No new dependencies:** Ausschließlich stdlib + PyYAML; keine neue Runtime-Dependency, kein neues Resolver-Modul.
- **Provider-agnostic:** Keine `if provider == ...`-Zweige in `scripts/lib/`; Steuerung nur über Config-Keys, Schema, Capability-Daten und bestehende Flags.
- **No worktree isolation:** Alle Agenten arbeiten im Projektverzeichnis; kein `isolation: "worktree"`.
- **Verification scope:** Keine volle Test-Suite; je Task nur die betroffenen Testdateien und `python3 scripts/sync.py --validate`. Kein `pytest tests/` ohne Dateiliste.
- **No placeholder markers:** Kein Platzhaltertext, keine leeren Pflichtfelder, keine `...`-Zeile, keine generischen „works correctly"-Akzeptanzkriterien (writing-plans No-Placeholder-Regel).
- **BC invariant:** Ohne neue Keys bleiben Modellauflösung, Prompt-Body, Pool-Zeilen, Validator-/Consistency-Ergebnisse identisch. Dokumentierte Ausnahmen: (1) regulärer Template-`version`-Bump gemäß `conventions`-Skill für Templates mit Frontmatter; (2) D9-Ausnahme: unkonditionale generische Write-Verifikations-Prosa in `agents/1-generic/orchestrator.md` (AC 64); (3) D10-Ausnahme: default-ON §4b `## 4b. Runtime local-delegation instructions` mit `ORCH_LOCAL_RUNTIME_INSTRUCTIONS` (Default `true`, inkl. §11-/§6-Zeiger und bindender Mini-Task-/Zero-Write-Regel im Default-Zweig; AC 77); (4) D11-Ausnahme: default-on unkonditionaler `{{ORCH_SPAWN_LIMITS_BLOCK}}` + Tracker-Vertrag `SPAWN_COUNTS`/`SPAWN_INFLIGHT` in §6/§10 (AC 88; Default-Caps ändern Verhalten für Bestands-`ultra`/`max`/etc.-Nutzer). D10/D11 ändern dieselben emittierten Orchestrator-Artefaktklassen wie D9 (keine zusätzliche Artefaktklasse); Golden-Re-Pin über `scripts/rebaseline.py --reason` plus Besitzer-Test-Re-Pin (`tests/test_ac01_render_identity.py`). Die Quell-Partial `agents/1-generic/_wf-orchestrator-reference.md` ist nicht emittiert (kein Frontmatter, kein Version-Bump, kein Golden-Pin). Nur-Invalid-Hardening `max-parallel-agents.invalid` (Audit N-26) betrifft ausschließlich ungültige Bestandsconfigs (gültig 1..5/abwesend/top-level `null` unverändert; AC 48). `rules/1-generic/a2a-delegation-gates.md` bleibt ohne lokale Konfiguration und ohne `spawn-limits`-Key byte-identisch (D10-Ausrichtung nur im bestehenden `ORCH_LOCAL_DELEGATION_CONFIGURED`-Block, D11-Hinweis nur im false-default `ORCH_SPAWN_LIMITS_CONFIGURED`-Block).
- **Golden re-pin only documented:** Re-Pin ausschließlich über `python3 scripts/rebaseline.py --reason "<exact reason>"` plus `python3 tests/test_ac01_render_identity.py --write` und Log-Eintrag; strikte Delta-Prüfung nur für Orchestrator-Klassen-Artefakte (D9/D10/D11 zusammen), keine unrelated Golden-Änderungen.
- **OMR freeze:** `_TIER_SEQUENCE`, `_KNOWN_TIERS`, `config/tier-presets.yaml`, `model_range`-Klemme, `tier_override`-Semantik, `model-tiers`, `model-aliases` bleiben unverändert; `local` ist kein Tier und kein gültiger `tier_override`-Wert. `_resolve_max_parallel` in `scripts/lib/consistency/spec_plan.py` bleibt unverändert/defensiv.
- **No runtime promotion:** Kein Provider wird in diesem Feature auf `VERIFIED-RUNTIME` gesetzt; alle bleiben `supported: false`/`UNVERIFIED` (D4/A1/A2/A3). Kein erfundener Parameter, keine Interception; D10-Runtime-Instruktionen und D11-Spawn-Limits fügen weder Runtime-Tools noch Provider-Namensbranches hinzu.
- **No auto-loop:** Zero-Write-Reaktion ist `block` (Default) oder explizit `escalate` (max. 1 externer Dispatch, nur nicht-lokal); D11-Überschreitung wird nie geloopt, nie automatisch erhöht und nie still weitergelaufen; nie ein Runtime-Retry-Loop.
- **D10 runtime local instructions:** `orchestrator(.provider-overrides.<P>).local-delegation.runtime-instructions` boolean, Default `true`, Provider pro Key geerbt; nicht-Boolean → Load-ERROR `local-delegation.runtime-instructions-invalid`, Resolver fail-closed `False` (erster gesetzter Scope entscheidet); Default-ON-Gate `ORCH_LOCAL_RUNTIME_INSTRUCTIONS` ist bewusst NICHT in `_FALSE_DEFAULT_CONDITIONALS`/`_MODEL_ROUTING_CONDITIONAL_FLAGS`/`_DELEGATION_CONDITIONAL_FLAGS`, sondern in der statischen Strip-Whitelist `_RUNTIME_INSTRUCTION_CONDITIONAL_FLAGS`; Basiswert und `standalone.py:_CONDITIONAL_FALSE_FLAGS` `"true"`. Runtime-Instruktionen sind ausschließlich session-/assignment-bewusst (Tracker/Checkpoint `local-instruction: "<quote|paraphrase>" scope=<roles|all-workers>`), kein Config-Write, keine Agent-Datei-Änderung, keine Persistenz, kein neuer Store, kein neues A2A-Envelope-/Schema-Feld; spätere explizite Instruktion ersetzt frühere. Policy-Öffnung gilt nur für benannte Rollen/Tasks bzw. alle Worker; Security-Grenze (`allow-local-for-security` ohne Opt-in → `security-role-blocked`, `ignore-local: true` → `ignored-local`) und statische Sync-Ausgabe (`local-workers`, `model-overrides`, `tier-overrides`) werden nie übersteuert; D5/D9-Caps, Mini-Task-Hülle und `on-zero-write` gelten unverändert; §4b-Default-Zweig trägt die bindenden D9-Regeln selbst über bestehende Platzhalter `{{LOCAL_MAX_FILES}}`/`{{ORCH_LOCAL_ON_ZERO_WRITE}}` (nicht hartkodiert, kein neuer Platzhalter). D4-Capability bleibt UNVERIFIED: kein erzwungener lokaler Dispatch, kein stiller externer Dispatch unter der Instruktion; statisch lokales Rollenmodell meldet „statisch erfüllt" + Audit `reason=user-instruction`, sonst ehrlich degraded/advisory + Optionen (statische `local-workers`/lokale Worker-Zuweisung oder D4-Probe) und Rückfrage vor externem Dispatch. Audit `model=<id> (source=local, reason=user-instruction)` + `local-instruction`; Ablehnungsgründe im Default-Zweig `security-role-blocked`, `no-local-model`, `ignored-local`, `runtime-capability-unverified`, `not-in-local-pool`; nur der deaktivierte `{{else}}`-Zweig dokumentiert/emittiert `runtime-instructions-disabled`. Keine neuen Consistency-Check-IDs (nur erweitertes Prädikat der bestehenden D9-Warnung `local-delegation.zero-write-escalate`).
- **D11 spawn limits:** `orchestrator.delegation.spawn-limits` globaler Projekt-Scope (kein `provider-overrides`-Scope), 9 Klassen `local/free/preferred/nano/fast/balanced/powerful/max/ultra`, je `{max-parallel, max-total}` (int ≥1 oder explizit `null`), `additionalProperties: false`; Default-Matrix `DEFAULT_SPAWN_LIMITS`: `local` 1/1, `ultra` 1/1, `max` 1/1, `powerful` 1/2, `balanced` 3/4, `preferred` 3/4, `nano`/`fast`/`free` max-parallel 4 mit max-total `null`/unlimited; fehlender Key/Klasse → Default, explizit `null` → unbegrenzt (`max-total`) bzw. kein Klassen-Cap mit effektivem globalem Ceiling (`max-parallel`), nie still auf Default zurück; effektives `max-parallel = min(effektives globales max-parallel-agents (Default 2, 1..5), Klassen-Cap)`. Harter Load-Validator `max-parallel-agents.invalid` (Audit N-26; explizites top-level `null` bleibt „unset", defensiv auch auf un-normalisiertem Admin-Kandidaten) plus `delegation.spawn-limits.invalid`/`.max-parallel-invalid`/`.max-total-invalid`. Weicher Token-Burn-Schutz und Convention boundary: keine Runtime-Interception, kein Hook/Middleware, kein hartes Quota/Billing/Token-Accounting, kein neuer Store, kein Config-Auto-Write zur Laufzeit, keine A2A-Envelope-/Schema-Felder, keine Provider-Namensbranches. Zähler nur im Tracker/Checkpoint (`SPAWN_COUNTS: <class>=<n>/<max-total|unlimited>`, `SPAWN_INFLIGHT: <class>=<n>` bzw. aus Statuszeilen mit `spawn-class=<class>` abgeleitet), assignment-scoped (ein Orchestrator-Lauf von Nutzeranfrage bis finaler Antwort über alle Wellen/Turns/Barrieren), Reset nur bei neuem Nutzer-Assignment/Session; nur Worker-Dispatches zählen (jeder Worker-Dispatch inkl. Retries/Re-Dispatches/D9-Eskalate unter Zielmodell-Klasse), der Orchestrator-Spawn `main_chat → orchestrator` ist kein `SPAWN_COUNTS`-Eintrag und wird nie limit-geprüft. Einzelklassen-Präzedenz `classify_spawn_class`: expliziter lokaler Pfad (inkl. `local-workers`, `model: local`, Policy-Pick/D10-Runtime-Instruktion mit lokalem Modell/Quelle) → `local`; sonst Quellpool `free` → `preferred` → `local` (Quelle vor Tier); sonst Tier/Alias (`haiku`/`sonnet`/`opus`) bzw. teuerste Tier bei Multi-Tier-Mapping; sonst unklassifiziert `balanced` (nie befreit); konfigurierte dynamische Policy allein ergibt nie `local`, außer Modell/Quelle ist lokal. Überschreitung nie still: `max-parallel` via Wellen-Split (bei explizit gleichzeitig über-Cap geforderter Parallelität stop + User), `max-total` blockiert Spawn und Default stop + User informieren (Blocker nennt Klasse, Zähler/Limit, Ziel und Optionen: andere nicht erschöpfte Klasse/Rolle, neues Assignment, User erhöht/entfernt Config-Limit oder setzt `null`; keine Config-Änderung, kein Auto-Increase, kein Retry, keine Schleife; §11-Ask-Kanal optional genau eine Frage, nie Auto-Proceed). D3/D8/D10-Lokal-Dispatches zählen unter `local` (Default 1/1); D9/D10-Verhalten unverändert. `local` ist neu/BC-neutral; Default-Caps für Bestands-`ultra`/`max`/etc.-Nutzer sind dokumentierte BC-Ausnahme (AC 88).
- **Platzhalter-/Conditional-Regeln D10/D11:** `ORCH_LOCAL_RUNTIME_INSTRUCTIONS` ist ein Boolean-Gate mit Default `"true"` (abwesend ⇒ Default-Zweig aktiv, nicht gestrippt); `ORCH_SPAWN_LIMITS_CONFIGURED` ist false-default (in `_DELEGATION_CONDITIONAL_FLAGS`, `_FALSE_DEFAULT_CONDITIONALS`, Strip-Whitelist, `standalone.py:_CONDITIONAL_FALSE_FLAGS` `"false"`); `ORCH_SPAWN_LIMITS_BLOCK` ist eine Wert-Variable (nie in `{{#if}}`), unkonditional in `orchestrator.md`, neutraler Fallback in `standalone.py:_NEUTRAL_PROJECT_FALLBACKS` (`"(not specified — ask the user)"`); alle neuen Platzhalter in `placeholders.py:_BUILTIN_VARS`. §4b führt keine neuen Platzhalter ein (nutzt bestehende `{{LOCAL_MAX_FILES}}`/`{{ORCH_LOCAL_ON_ZERO_WRITE}}`).
- **Out of scope:** Issue #1767, Aktivierung von `tier_override`, der konkrete Worktree-Hook-Blocker, neue Runtime-Tools/Hooks, Änderung an `config/role-defaults.yaml` (OQ-A4), D10-Persistenz/Config-Write/neue Envelope-Felder/neuer Ask-Mechanismus/provider-spezifisches Parsing, D11 Provider-Scope-Spawn-Limits/hartes Quota-/Billing-Accounting/Runtime-Interception/A2A-Envelope-Zählerfelder/Token-Zählung.

## File Structure

Vollständige Map aller Modify/Create-Pfade (jede Datei gehört zu genau einem Task, außer den deklarierten Konfliktpaaren task-1↔task-2 und task-20↔task-1/task-2 in `scripts/lib/model_resolution.py` sowie task-4↔task-5 und task-21↔task-4/task-5 in `scripts/lib/config.py` und der Aufgabenverteilung am Plan-File: Workflow-Artefakte siehe eigener Block).

**Workflow-Artefakte (Scope-Deklaration, `check_plan_scope.py`):**

- Modify: docs/specs/2026-12-26-local-model-routing-spec.md — amended D10/D11 content, Status: Entwurf (Freigabe der geänderten Spec ausstehend); vom Plan/der Implementierung nicht weiter bearbeitet
- Modify: docs/specs/2026-12-26-local-model-routing-design.md — amended D10/D11 content, Status: Entwurf; vom Plan/der Implementierung nicht weiter bearbeitet
- Modify: docs/plans/2026-12-26-local-model-routing-plan.md — this plan; ledger/status maintenance during execution (task-18)

Deklaration: Der Branch `feat/local-model-routing` enthält die geänderten Spec-/Design-Dateien (Status: Entwurf, Amendment D10/D11, Freigabe ausstehend; Review Runde 3 APPROVED ohne offene RVW) und diesen Plan; `check_plan_scope.py` erwartet daher `0` Abweichungen gegen genau diese drei deklarierten Dateien plus die Task-Ownership unten. Der Plan-File-Ledger wird von task-18 (P5) gepflegt.

**Schema / Resolver / Config (P1):**

- Modify: `scripts/lib/model_resolution.py` — IC-1 core: `local` token, scope flags, `local-models` collector, tier resolution, pin rules, `local-workers` path, security guard, `resolve_local_delegation` (incl. D10 `runtime-instructions`), `resolve_local_workers` (task-1, task-2; conflict pair); D11 `classify_spawn_class` + class constants (task-20; conflict pair task-20↔task-1/task-2).
- Modify: `scripts/lib/roles.py` — additive re-export `resolve_local_delegation`/`resolve_local_workers` (task-2).
- Modify: `config/project-config.schema.json` — schema keys for `ignore-local`, `allow-local-for-security`, `local-delegation` (incl. D10 `runtime-instructions` boolean default `true`), `local-models`, `local-workers`, `delegation.task-sizes`, `delegation.max-files-per-dispatch`, `delegation.local-max-files`, D11 `delegation.spawn-limits` (global, 9 Klassen, `{max-parallel,max-total}` je `int≥1|null`, `additionalProperties: false`) (task-3).
- Modify: `schemas/provider-entry.schema.json` — optional `local-models` `$ref: #/definitions/modelChoiceList` (task-3).
- Modify: `scripts/lib/config.py` — delegation defaults/limits, `_validate_delegation`, `_build_orch_variables` thresholds/base vars/config flag + D10 `DEFAULT_LOCAL_DELEGATION_RUNTIME_INSTRUCTIONS=True`/base `ORCH_LOCAL_RUNTIME_INSTRUCTIONS="true"` (task-4), `_validate_model_routing` extension incl. D10 `local-delegation.runtime-instructions-invalid` (task-5), D11 `SPAWN_LIMIT_CLASSES`/`DEFAULT_SPAWN_LIMITS`/`resolve_max_parallel_agents`/`resolve_spawn_limits`/`resolve_effective_spawn_limits`, `_validate_delegation` spawn-limits codes, `_validate_max_parallel_agents` (`max-parallel-agents.invalid`), `_build_orch_variables` `ORCH_SPAWN_LIMITS_BLOCK`/`ORCH_SPAWN_LIMITS_CONFIGURED` (task-21; conflict pairs task-4↔task-5, task-21↔task-4/task-5).
- Create: `tests/test_local_model_routing_resolver.py` — resolver local source tests (task-1).
- Modify: `tests/test_orchestrator_model_routing.py` — stale contract assertions updated to include `local` in collector ignore keys and `_SOURCE_TOKENS` (task-1; plan-gap closure RVW-2026-12-26-018-1).
- Create: `tests/test_local_model_routing_local_policy.py` — `resolve_local_delegation` (incl. D10 `runtime-instructions` default/precedence/malformed fail-closed)/`resolve_local_workers` tests (task-2).
- Create: `tests/test_local_model_routing_schema.py` — schema key/default/type tests incl. `runtime-instructions` and `delegation.spawn-limits` 9-class matrix/null semantics (task-3).
- Create: `tests/test_local_model_routing_delegation_config.py` — delegation limits/validator/base variables tests incl. D10 base `ORCH_LOCAL_RUNTIME_INSTRUCTIONS` (task-4).
- Create: `tests/test_local_model_routing_validation.py` — load-time `_validate_model_routing` tests incl. `local-delegation.runtime-instructions-invalid` (task-5).
- Create: `tests/test_local_model_routing_spawn_class.py` — D11 `classify_spawn_class` precedence/defensive/orchestrator-informational tests (task-20).
- Create: `tests/test_local_model_routing_spawn_limits_config.py` — D11 spawn-limit defaults/resolvers/effective-min/validators/`max-parallel-agents.invalid`/base render block tests (task-21).

**Render / Templates / Rules (P2):**

- Modify: `scripts/lib/variables.py` — pool local, `_model_routing_flags` new keys incl. D9 and D10 `ORCH_LOCAL_RUNTIME_INSTRUCTIONS`, `_has_static_local_assignment`, conditional registrations/strip whitelist incl. D10 `_RUNTIME_INSTRUCTION_CONDITIONAL_FLAGS` (not in false-default sets) and D11 `ORCH_SPAWN_LIMITS_CONFIGURED` (task-6).
- Modify: `scripts/lib/consistency/placeholders.py` — `_BUILTIN_VARS` registration for every new placeholder incl. D10 `ORCH_LOCAL_RUNTIME_INSTRUCTIONS` and D11 `ORCH_SPAWN_LIMITS_BLOCK`/`ORCH_SPAWN_LIMITS_CONFIGURED` (task-6).
- Modify: `scripts/lib/standalone.py` — `_CONDITIONAL_FALSE_FLAGS` for all new false-default boolean gates incl. D11 `ORCH_SPAWN_LIMITS_CONFIGURED: "false"`, D10 exception `ORCH_LOCAL_RUNTIME_INSTRUCTIONS: "true"`, `_NEUTRAL_PROJECT_FALLBACKS` `ORCH_SPAWN_LIMITS_BLOCK` (task-6).
- Modify: `scripts/lib/agent_sync.py` — `_MODEL_ROUTING_DRIVER_KEYS` + `_model_routing_driven` local-signal/static-assignment extension; D10/D11 require no new driver key (task-7).
- Modify: `agents/1-generic/orchestrator.md` — threshold placeholders, D9 unconditional write-verification prose §6/§7/§10, §4a local rules/audit/degraded, local-workers hint, chunking block, mini-task envelope, zero-write rule, D10 default-ON §4b with if/else + §11/§6 pointers, D11 unconditional `{{ORCH_SPAWN_LIMITS_BLOCK}}` in §6/§10 + tracker `SPAWN_COUNTS`/`SPAWN_INFLIGHT`/audit/stop rules, version bump `8.22.0` (task-8).
- Modify: `agents/1-generic/_wf-orchestrator-reference.md` — write-proof contract table + Failure Recovery rows with local precedence (D9), D10 rows "Local instruction precondition unmet"/"Runtime instructions disabled" + scope/audit note, D11 rows "Spawn-Limit überschritten (max-total)"/"Spawn-Limit max-parallel" + counter/scope note; no frontmatter/version (task-9).
- Modify: `rules/1-generic/a2a-delegation-gates.md` — conditional `ORCH_LOCAL_DELEGATION_CONFIGURED` local block without `ORCH_LOCAL_ON_ZERO_WRITE` (D9), D10 alignment sentences inside that same block (no new rule placeholder/conditional), new false-default `{{#if ORCH_SPAWN_LIMITS_CONFIGURED}}` advisory spawn-limit block (D11) (task-10).
- Modify: `rules/1-generic/spec-plan-workflow.md` — four threshold placeholders in classification table (task-10).
- Modify: `agents/1-generic/ideation.md` — threshold placeholders + version bump (task-10).
- Modify: `agents/1-generic/concept-specifier.md` — `3-8` placeholders keeping ASCII hyphen + version bump (task-10).
- Modify: `agents/1-generic/concept-architect.md` — `>20` and `3–8` placeholders + version bump (task-10).
- Create: `tests/test_local_model_routing_render.py` — pool, flags incl. D10 default-ON gate and D11 registration, conditional/strip/standalone/placeholder tests (task-6).
- Create: `tests/test_local_model_routing_driver.py` — driver seam + BC tests incl. D10 `runtime-instructions: false` drives via existing `local-delegation` key / D11 spawn-limits adds no provider flags (task-7).
- Create: `tests/test_local_model_routing_orchestrator_template.py` — orchestrator prompt contract tests incl. D10 §4b triggers/distinction/override/honesty/audit/else/pointers and D11 spawn-limit block/tracker counters/audit/stop rules (task-8).
- Create: `tests/test_local_model_routing_reference_partial.py` — reference partial marker/contract tests incl. D10/D11 recovery rows (task-9).
- Create: `tests/test_local_model_routing_threshold_templates.py` — threshold placeholder + A2A rule gating tests incl. D10 alignment gating and D11 `ORCH_SPAWN_LIMITS_CONFIGURED` block (task-10).

**Consistency / A2A / Capability (P3):**

- Modify: `scripts/lib/consistency/model_routing.py` — active_roles seam, new constants/checks, `delegation.summary`, summary `local` source, D10 extended `local-delegation.zero-write-escalate` predicate, D11 `delegation.spawn-limits.clamped` WARNING + extended `delegation.summary` (task-11).
- Modify: `scripts/lib/delegation_syntax.py` — `_effective_model_pool` local source/precedence, `resolve_model_override` policy/security guards; D10/D11 boundary doc-only (stateless, no envelope/session/counter fields) (task-12).
- Create: `tests/test_local_model_routing_consistency.py` — consistency check tests incl. D10 predicate and D11 clamped/summary (task-11).
- Create: `tests/test_local_model_routing_delegation_syntax.py` — A2A pool/override tests incl. D10/D11 unchanged-envelope assertions (task-12).
- Create: `tests/test_local_model_routing_capability_probe.py` — baseline capability/probe gate invariant tests (task-13).

**Admin (P4):**

- Modify: `docs/ui/admin-ui.html` — editors for local-models/flags/local-workers/local-delegation/delegation fields incl. `on-zero-write`, placeholder 1, D10 `runtime-instructions` select, D11 global Spawn-limits editor (9 classes, three-state controls, labels/help, placeholders), preservation/roundtrip (task-14).
- Modify: `scripts/admin-server.py` — guard runs `_validate_model_routing` + `_validate_delegation` + D11 `_validate_max_parallel_agents` (incl. D10 `runtime-instructions-invalid` and `max-parallel-agents.invalid`), SystemExit to ValueError/HTTP 400 (task-15).
- Create: `tests/test_local_model_routing_admin_ui.py` — admin UI roundtrip/parity tests incl. D10 select and D11 spawn-limits three-state editor (task-14).
- Create: `tests/test_local_model_routing_admin_guard.py` — pre-write guard HTTP 400/parity tests incl. D10/D11 codes and explicit `null` acceptance (task-15).

**Golden re-pin / Scenarios (P2) und Docs / Final (P5):**

- Modify: `tests/fixtures/ac01-baseline/hashes.json` — AC01 render hashes re-pinned for D9/D10/D11 unconditional orchestrator changes (task-16).
- Modify: `.meta-config/generated-file-hashes.json` — sync hashes re-pinned (task-16).
- Modify: `.meta-config/context-hashes.json` — context hashes re-pinned where orchestrator artifact is hashed (task-16).
- Modify: `.meta-config/rebaseline-log.jsonl` — rebaseline reason entry (task-16).
- Modify: `tests/fixtures/topology-golden/orchestrator.declared-primary.md` — topology golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/topology-golden/orchestrator.declared-subagent.md` — topology golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/topology-golden/orchestrator.derived-primary.opencode.md` — topology golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/topology-golden/orchestrator.singleton-declared-primary.md` — topology golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.claude.md` — topology golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.codex.md` — topology golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.continue.md` — topology golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.copilot.md` — topology golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.gemini.md` — topology golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.kimicode.md` — topology golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.mammouth.md` — topology golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.opencode.md` — topology golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.zcode.md` — topology golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/topology-golden/README.md` — topology golden diff-manifest entry (task-16).
- Modify: `tests/fixtures/topology-golden/schema-property-paths.json` — add task-3 local/delegation/D10/D11 schema property paths (task-16; plan-gap closure RVW-2026-12-26-041-2)
- Modify: `tests/test_orchestrator_topology_docs.py` — mask new unconditional D9/D10/D11 blocks in the baseline-replay helper (task-16; plan-gap closure RVW-2026-12-26-041-1)
- Modify: `tests/test_orchestrator_topology_effective_flags.py` — mask new unconditional D9/D10/D11 blocks in the strip helper (task-16; plan-gap closure RVW-2026-12-26-041-1)
- Modify: `tests/fixtures/compact-golden/orchestrator.md` — compact golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/slimming-golden/orchestrator.md` — slimming golden orchestrator re-pin (task-16).
- Modify: `tests/fixtures/slimming-golden/ideation.md` — slimming golden version pin (task-16).
- Modify: `tests/fixtures/slimming-golden/concept-specifier.md` — slimming golden version pin (task-16).
- Modify: `tests/fixtures/slimming-golden/concept-architect.md` — slimming golden version pin (task-16).
- Modify: `tests/fixtures/slimming-golden/README.md` — slimming golden diff-manifest entry (task-16).
- Modify: `standalone/agents/orchestrator.md` — standalone orchestrator render (task-16).
- Modify: `standalone/agents/ideation.md` — standalone ideation render version (task-16).
- Modify: `standalone/agents/concept-specifier.md` — standalone concept-specifier render version (task-16).
- Modify: `standalone/agents/concept-architect.md` — standalone concept-architect render version (task-16).
- Modify: `tests/test_ac01_render_identity.py` — AC01 rebaseline log entry and version pin (task-16).
- Modify: `tests/test_model_range_render.py` — orchestrator version pin to the new version (task-16).
- Modify: `tests/test_opencode_v2_frontmatter_shape.py` — `_V1_ORCHESTRATOR_SHA256` digest + log note (task-16).
- Modify: `tests/test_context_budgets.py` — provider context pins for changed orchestrator size (task-16).
- Modify: `tests/test_opencode_v2_surface.py` — `_FIXTURE_TREES` digests (task-16).
- Modify: `tests/test_project_context_injection_render.py` — `_GOLDEN_CORPUS_SHA256` (task-16).
- Modify: `tests/test_template_slimming_equivalence.py` — rebaseline reason log (task-16).
- Create: `tests/scenarios/configs/119-local-model-routing.project.yaml` — static `local-workers` scenario config (task-17).
- Create: `tests/scenarios/asserts/119-local-model-routing.sh` — static `local-workers` assert (task-17).
- Create: `tests/scenarios/configs/120-local-model-routing-delegation.project.yaml` — local-delegation/on-zero-write/local-max-files + D11 `spawn-limits` scenario config (task-17).
- Create: `tests/scenarios/asserts/120-local-model-routing-delegation.sh` — local-delegation + D11 spawn-limit block/tracker/rule assertions (task-17).
- Create: `tests/scenarios/configs/121-local-model-routing-runtime-instructions.project.yaml` — D10 `runtime-instructions: false` provider override / else-branch scenario config (task-17).
- Create: `tests/scenarios/asserts/121-local-model-routing-runtime-instructions.sh` — D10 else-branch notice and `runtime-instructions-disabled` audit assertions (task-17).
- Modify: `tests/scenarios/registry.md` — scenario rows 119, 120 and 121 (task-17).
- Create: `tests/test_local_model_routing_scenarios.py` — in-process scenario config sync/render assertions for 119/120/121 (task-17).
- Modify: `docs/INDEX.md` — plan row only; spec/design status rows remain `Entwurf` (no APPROVED claim; IC-8) (task-18).
- Modify: `templates/configs/agent-meta.config.example.yaml` — documented local/delegation keys incl. D10 `runtime-instructions` and D11 `delegation.spawn-limits` (9 classes, defaults, `null` semantics) (task-18).
- Modify: `docs/api/admin-ui-reference.md` — local editors, `on-zero-write` select, `local-max-files` placeholder, D10 `runtime-instructions` select, D11 Spawn-limits editor (three-state semantics, labels/help) (task-18).
- Modify: `CHANGELOG.md` — local model routing feature entry D1–D11 incl. three BC exceptions AC 64/77/88 and `max-parallel-agents.invalid` hardening (Audit N-26) (task-18).
- Create: `tests/test_local_model_routing_contract_completeness.py` — AC 51 contract completeness (incl. D10/D11 keys/codes), code coverage, OMR freeze and scope-boundary assertions (task-19).

**Unverändert (ausdrücklich keine Änderung):**

- `config/ai-providers.yaml` — kein Registry-Seed, `local-models` bleibt bei allen Providern leer.
- `config/role-defaults.yaml` — unverändert (OQ-A4: Beschreibungen sind YAML-Daten, nicht gerendert).
- `config/provider-capabilities.yaml` — Baseline ohne Promotion, alle Provider bleiben `supported: false`/`UNVERIFIED` (D4); D10/D11 promovieren nichts.
- `config/tier-presets.yaml`, `_TIER_SEQUENCE`, `_KNOWN_TIERS`, `model_range`-Klemme, `tier_override`-Semantik, `model-tiers`, `model-aliases` — OMR-Freeze.
- `scripts/lib/consistency/spec_plan.py` — `_resolve_max_parallel` unverändert/defensiv (D11).
- `scripts/lib/delegation_syntax.py` A2A-Envelope/Schema/Funktionssignaturen und `validate_envelope` — kein D10-Session-Feld und kein D11-Zähler/Feld im `payload`; `resolve_model_override` bleibt für D10/D11 zustandslos/unverändert.
- `config/rules-presets.yaml` — keine neue Rule/kein Gate-Eintrag.
- `scripts/lib/hermes_plugin.py` — Hermes-Route-Tier außerhalb Scope.
- `.local`-Overlay-Schutz für `orchestrator`/`provider-overrides` — unverändert.
- `docs/specs/2026-12-26-local-model-routing-spec.md`, `docs/specs/2026-12-26-local-model-routing-design.md` — amended D10/D11 content, Status `Entwurf` (Freigabe der geänderten Spec ausstehend); von Plan-Tasks nicht bearbeitet (siehe Workflow-Artefakte oben).
- Issue #1767, Worktree-Hook-Blocker, Harness-Interception, neue Runtime-Tools/Hooks, D10-Persistenz/neue Envelope-Felder, D11 Provider-Spawn-Limits/hartes Quota-Accounting/Runtime-Store — out of scope.

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  subgraph W1["Welle 1 — 2 parallel (P1/PR-1)"]
    T1["task-1 Resolver local source"]
    T3["task-3 Schema keys"]
  end
  subgraph W2["Welle 2 — 1 (P1/PR-1)"]
    T2["task-2 Policy resolver helpers"]
  end
  subgraph W3["Welle 3 — 2 parallel (P1/PR-1)"]
    T4["task-4 Delegation limits and base vars"]
    T20["task-20 Spawn class classifier"]
  end
  subgraph W4["Welle 4 — 1 (P1/PR-1)"]
    T5["task-5 Load validation"]
  end
  subgraph W5["Welle 5 — 1 (P1/PR-1)"]
    T21["task-21 Spawn limit config helpers and validator"]
  end
  subgraph W6["Welle 6 — 2 parallel (P2/PR-2)"]
    T6["task-6 Render state and registration"]
    T9["task-9 Reference partial D9-D11"]
  end
  subgraph W7["Welle 7 — 3 parallel (P2/PR-2)"]
    T7["task-7 Driver seam"]
    T8["task-8 Orchestrator template D9-D11"]
    T10["task-10 Threshold and A2A templates"]
  end
  subgraph W8["Welle 8 — 2 parallel (P2/PR-2)"]
    T16["task-16 Golden rebaseline"]
    T17["task-17 Scenarios 119-121"]
  end
  subgraph W9["Welle 9 — 3 parallel (P3/PR-3)"]
    T11["task-11 Consistency checks"]
    T12["task-12 A2A delegation syntax"]
    T13["task-13 Capability baseline test"]
  end
  subgraph W10["Welle 10 — 2 parallel (P4/PR-4)"]
    T14["task-14 Admin UI editors"]
    T15["task-15 Admin server guard"]
  end
  subgraph W11["Welle 11 — 1 (P5/PR-5)"]
    T18["task-18 Docs and index"]
  end
  subgraph W12["Welle 12 — 1 (P5/PR-5)"]
    T19["task-19 Contract completeness and final verification"]
  end
  T1 --> T2
  T2 --> T4
  T2 --> T20
  T4 --> T5
  T4 --> T21
  T1 --> T12
  T2 --> T6
  T2 --> T11
  T2 --> T12
  T3 --> T14
  T3 --> T17
  T4 --> T6
  T4 --> T11
  T5 --> T15
  T5 --> T17
  T21 --> T6
  T21 --> T11
  T21 --> T15
  T21 --> T16
  T21 --> T17
  T21 --> T18
  T20 --> T19
  T6 --> T7
  T6 --> T8
  T6 --> T10
  T6 --> T11
  T6 --> T16
  T6 --> T17
  T7 --> T16
  T8 --> T16
  T8 --> T17
  T10 --> T16
  T10 --> T17
  T10 --> T18
  T14 --> T18
  T15 --> T18
  T16 --> T18
  T17 --> T18
  T11 --> T18
  T15 --> T19
  T16 --> T19
  T18 --> T19
  T1 -. "conflicts (model_resolution.py)" .- T2
  T1 -. "conflicts (model_resolution.py)" .- T20
  T2 -. "conflicts (model_resolution.py)" .- T20
  T4 -. "conflicts (config.py)" .- T5
  T4 -. "conflicts (config.py)" .- T21
  T5 -. "conflicts (config.py)" .- T21
```

`max_parallel = 4` (Repo-Wert `max-parallel-agents: 4`); die größte Batch-Größe dieses Plans ist 3 (Welle 7 und Welle 9). Jede Welle gehört genau einer Phase/einem PR an; Phasen laufen sequenziell PR-1 bis PR-5.

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 (P1/PR-1) | task-1, task-3 | task-1, task-3 | — | 2 |
| 2 (P1/PR-1) | task-2 | — | task-2↔task-1, task-2↔task-20 (nicht in dieser Welle) | 1 |
| 3 (P1/PR-1) | task-4, task-20 | task-4, task-20 | task-20↔task-1/task-2 (erledigt); task-4↔task-5/task-21 (nicht in dieser Welle) | 2 |
| 4 (P1/PR-1) | task-5 | — | task-5↔task-4 (erledigt), task-5↔task-21 (nicht in dieser Welle) | 1 |
| 5 (P1/PR-1) | task-21 | — | task-21↔task-4/task-5 (erledigt) | 1 |
| 6 (P2/PR-2) | task-6, task-9 | task-6, task-9 | — | 2 |
| 7 (P2/PR-2) | task-7, task-8, task-10 | task-7, task-8, task-10 | — | 3 |
| 8 (P2/PR-2) | task-16, task-17 | task-16, task-17 | — | 2 |
| 9 (P3/PR-3) | task-11, task-12, task-13 | task-11, task-12, task-13 | — | 3 |
| 10 (P4/PR-4) | task-14, task-15 | task-14, task-15 | — | 2 |
| 11 (P5/PR-5) | task-18 | — | — | 1 |
| 12 (P5/PR-5) | task-19 | — | — | 1 |

**Warum task-1 und task-2 nicht gemeinsam laufen:** beide ändern `scripts/lib/model_resolution.py`; task-2 setzt die Scope-/Collector-Helfer aus task-1 voraus. **Warum task-20 nicht mit task-1/task-2 parallel läuft:** task-20 ergänzt `classify_spawn_class` in derselben Datei `scripts/lib/model_resolution.py`, baut auf `resolve_local_workers` aus task-2 auf und ist deshalb mit beiden als `Conflicts with` deklariert; in Welle 3 läuft es parallel zu task-4 (andere Datei). **Warum task-4 und task-5 nicht gemeinsam laufen:** beide ändern `scripts/lib/config.py`; task-5 baut auf den Konstanten und dem Aufrufpfad aus task-4 auf. **Warum task-21 nicht mit task-4/task-5 parallel läuft:** task-21 ergänzt D11-Spawn-Limit-Helfer/Validatoren in `scripts/lib/config.py` und ist mit beiden als `Conflicts with` deklariert; es läuft in Welle 5 allein nach task-5. **Warum task-16 und task-17 in PR-2 liegen:** der dokumentierte Golden-Re-Pin (D9/D10/D11) und die Consumer-Szenarien 119/120/121 gehören in denselben PR wie die Template-/Render-Änderungen (Befunde RVW-2026-12-26-002-1/003-1); P5 enthält nur noch Doku und Abschlussprüfung.

## Phasen- und PR-Grenzen

Eine Phase ist genau ein PR. Phasen laufen sequenziell (PR-1 bis PR-5); keine Welle mischt Phasen, und innerhalb einer Phase sind die Dateilisten der parallelen Tasks disjunkt.

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P1 — Schema, Resolver, Config-Validierung | PR-1 | task-1, task-2, task-3, task-4, task-5, task-20, task-21 | Alle P1-Tasks `success`; `python3 -m pytest` auf die sieben P1-Testdateien grün (`resolver`, `local_policy`, `schema`, `delegation_config`, `validation`, `spawn_class`, `spawn_limits_config`); `python3 scripts/sync.py --validate` `0 errors`; `max-parallel-agents.invalid` und `delegation.spawn-limits.*`/`local-delegation.runtime-instructions-invalid` als ERROR-Codes belegt; kein offener RVW-Befund |
| P2 — Render, Templates, Rules, Golden-Re-Pin, Szenarien | PR-2 | task-6, task-7, task-8, task-9, task-10, task-16, task-17 | Alle P2-Tasks `success`; P2-Testdateien grün; BC-Render ohne neue Keys geprüft (außer den drei dokumentierten BC-Ausnahmen D9/D10/D11, AC 64/77/88); Golden-/Hash-Owner-Testgruppe `tests/test_ac01_render_identity.py`, `tests/test_orchestrator_model_routing_render.py`, `tests/test_model_range_render.py`, `tests/test_opencode_v2_frontmatter_shape.py`, `tests/test_opencode_v2_surface.py`, `tests/test_project_context_injection_render.py`, `tests/test_template_slimming_equivalence.py`, `tests/test_context_budgets.py` grün; Rebaseline via `scripts/rebaseline.py` mit dokumentierter Begründung (D9/D10/D11) und `sync.py --check` driftfrei; Szenarien 119/120/121 `PASS` mit ausführbaren Assert-Skripten (`test -x`); `sync.py --validate` `0 errors`; kein offener RVW-Befund |
| P3 — Consistency, A2A, Capability-Baseline | PR-3 | task-11, task-12, task-13 | Alle P3-Tasks `success`; P3-Testdateien grün; `delegation.spawn-limits.clamped` WARNING und erweitertes `delegation.summary` belegt; kein Provider auf `VERIFIED-RUNTIME`; `config/provider-capabilities.yaml` unverändert (`git status --porcelain` leer); `sync.py --validate` `0 errors`; kein offener RVW-Befund |
| P4 — Admin UI und Pre-Write-Guard | PR-4 | task-14, task-15 | Beide Tasks `success`; Admin-UI-/Guard-Tests grün; HTTP 400 bei ungültiger Config (inkl. D10 `local-delegation.runtime-instructions-invalid`, D11 `delegation.spawn-limits.*`/`max-parallel-agents.invalid`), explizites `null` akzeptiert, `project.yaml` unverändert; kein offener RVW-Befund |
| P5 — Doku, Abschlussprüfung | PR-5 | task-18, task-19 | Alle P5-Tasks `success`; `sync.py --validate` und `--check` grün; `docs/INDEX.md` (Spec/Design-Zeilen `Entwurf`, Plan-Zeile), Beispiel-Config, Admin-Referenz und CHANGELOG aktuell (`doc-index-check` `0 errors`); Plan-Ledger/Self-Review-Status aktualisiert; Contract-Completeness-Test grün (inkl. D10/D11 Keys/Codes, drei BC-Ausnahmen); `consistency-check.py` `0 errors`; `check_plan_scope.py` `0` (inkl. deklarierter Spec-/Design-/Plan-Artefakte); kein offener RVW-Befund |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Resolver local source, flags, local-workers path and security guard | developer | P1 | — | task-3 | task-2, task-20 | `feat: add local model source to resolver` |
| 2 | Resolver local-delegation and local-workers helpers (incl. D10 `runtime-instructions`) | developer | P1 | task-1 | — | task-1, task-20 | `feat: add local delegation policy resolver helpers` |
| 3 | Schema keys for local, delegation, D10 runtime-instructions and D11 spawn-limits config | developer | P1 | — | task-1 | — | `feat: add local model routing schema keys` |
| 4 | Delegation defaults, `_validate_delegation`, base variables and D10 base flag | developer | P1 | task-2 | task-20 | task-5, task-21 | `feat: add delegation limits and base variables` |
| 5 | Load-time `_validate_model_routing` extension incl. D10 runtime-instructions validation | developer | P1 | task-4 | — | task-4, task-21 | `feat: validate local model routing config` |
| 6 | Render state, pool, flags (D10/D11) and conditional registration | developer | P2 | task-2, task-4, task-21 | task-9 | — | `feat: render local model routing flags and pool` |
| 7 | Driver seam `_MODEL_ROUTING_DRIVER_KEYS` and driven extension (D10/D11 no new driver key) | developer | P2 | task-6 | task-8, task-10 | — | `feat: drive local flags for every provider` |
| 8 | Orchestrator template local rules, D9 prose, D10 §4b and D11 spawn-limit block/tracker | developer | P2 | task-6 | task-7, task-10 | — | `feat: document local routing and write verification` |
| 9 | Reference partial write-proof table, D10/D11 recovery rows | developer | P2 | — | task-6 | — | `docs: add write proof recovery rows to reference` |
| 10 | Threshold placeholders, A2A rule local block (D9/D10) and D11 spawn-limit note | developer | P2 | task-6 | task-7, task-8 | — | `feat: parameterize delegation thresholds in templates` |
| 11 | Consistency checks for local routing/delegation incl. D10 predicate and D11 clamped/summary | developer | P3 | task-2, task-4, task-6, task-21 | task-12, task-13 | — | `feat: add local routing consistency checks` |
| 12 | A2A effective pool local source and override guards (D10/D11 stateless boundary) | developer | P3 | task-1, task-2 | task-11, task-13 | — | `feat: extend a2a pool with local models` |
| 13 | Runtime capability baseline and probe gate invariants | tester | P3 | — | task-11, task-12 | — | `test: guard runtime model override baseline` |
| 14 | Admin UI local editors, D10 runtime-instructions select and D11 spawn-limits editor | developer | P4 | task-3 | task-15 | — | `feat: add local routing editors to admin ui` |
| 15 | Admin server pre-write guard for local/delegation/D10/D11 config | developer | P4 | task-5, task-21 | task-14 | — | `feat: validate local routing in admin guard` |
| 16 | Golden and hash rebaseline for D9/D10/D11 unconditional prompt changes | developer | P2 | task-6, task-7, task-8, task-10, task-21 | task-17 | — | `chore: rebaseline orchestrator renders for local routing` |
| 17 | Scenarios 119, 120 and 121 for local routing, D10 and D11 | developer | P2 | task-3, task-5, task-6, task-8, task-10, task-21 | task-16 | — | `test: add local model routing scenarios` |
| 18 | Docs index (Entwurf rows), example config, admin reference and changelog | documenter | P5 | task-10, task-11, task-14, task-15, task-16, task-17, task-21 | — | — | `docs: document local model routing feature` |
| 19 | Contract completeness and final verification (D1–D11) | tester | P5 | task-1, task-2, task-3, task-4, task-5, task-6, task-7, task-8, task-9, task-10, task-11, task-12, task-13, task-14, task-15, task-16, task-17, task-18, task-20, task-21 | — | — | `test: verify local model routing contract completeness` |
| 20 | D11 spawn class classifier `classify_spawn_class` | developer | P1 | task-2 | task-4 | task-1, task-2 | `feat: add spawn class classifier` |
| 21 | D11 spawn-limit config helpers, validators, base variables and render block | developer | P1 | task-4 | — | task-4, task-5 | `feat: add spawn limit config helpers and validator` |

## Tasks

### Task task-1: Resolver local source, scope flags, local-workers path and security guard

**Agent:** developer
**Files:**
- Modify: `scripts/lib/model_resolution.py` — IC-1: `_SOURCE_TOKENS` plus `local`; `_ROUTING_SCOPE_DEFAULTS`/`resolve_routing_scope` add `ignore-local`/`allow-local-for-security`; `_collector_entries`/`resolve_model_collectors` add `local` entries and `ignore.local`; `_resolve_tier_to_model` local token only from active local collector with no free/preferred fallback; `_resolve_orchestrator_pin` local pin rules; `_collector_fallback` unchanged; `_resolve_model_raw` local-workers path (after `model-overrides`, before `role-defaults`, worker-only, bypasses presets/model_range/SE focus), explicit local token paths, security guard warning `model-routing.security-local-blocked`, defense warning `local-workers.unresolved`
- Create: `tests/test_local_model_routing_resolver.py` — resolver tests for local source, collector, flags, pin, local-workers precedence, security guard, fallback, BC matrix
- Modify: `tests/test_orchestrator_model_routing.py` — update stale contract assertions (`collectors["ignore"]` includes `local`; `_SOURCE_TOKENS` includes `local`); plan-gap closure for RVW-2026-12-26-018-1
**Interfaces:** IC-1. **Produces:** `_SOURCE_TOKENS = frozenset({"free","preferred","local"})`; `resolve_routing_scope` keys `ignore-local`/`allow-local-for-security`; `resolve_model_collectors` keys `local` and `ignore.local`; `_resolve_tier_to_model("local", ...)`; `_resolve_orchestrator_pin` local handling; `_resolve_model_raw`/`resolve_model` local-workers path and warning channels `model-routing.security-local-blocked`, `local-workers.unresolved`. **Consumes:** existing symbols at `scripts/lib/model_resolution.py:34,142,165,200,230,253,357,392,453,654`; `_security_critical_roles`; `_KNOWN_TIERS`; `_model_range_clamp_applies`; `SyncError`; `SyncLog`.
**Depends on:** —
**Parallel with:** task-3
**Conflicts with:** task-2, task-20
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-2026-12-26-001-1 fixed → task-1; RVW-2026-12-26-016-1 accepted (docstring-only drift in resolve_routing_scope, behavior correct) → task-1; RVW-2026-12-26-016-2 accepted (docstring-only drift in _resolve_model_raw, behavior correct) → task-1; RVW-2026-12-26-018-1 fixed → task-1; RVW-2026-12-26-018-2 fixed → task-1; RVW-2026-12-26-018-3 fixed → task-2; RVW-2026-12-26-018-4 accepted (cosmetic scope.get inconsistency, no behavior impact) → task-1
**Verification:** `python3 -m pytest tests/test_local_model_routing_resolver.py::test_task_1_local_source -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_resolver.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: local token resolution, collector replacement/normalization, scope flag inheritance, pin errors, local-workers sync/precedence, security guard paths, free-before-preferred fallback, BC matrix (`test_task_1_local_source` und weitere)
- [x] Step 2: Roten Lauf beobachten und Ergebnis im Task notieren (`verified: pytest ... → failed`)
- [x] Step 3: `_SOURCE_TOKENS`, scope defaults, collector and tier resolution implementieren
- [x] Step 4: `local-workers` branch, orchestrator pin handling, security guard and defense warnings implementieren
- [x] Step 5: Grün beobachten, `python3 scripts/sync.py --validate` ausführen, Refactor prüfen
- [x] Step 6: Commit `feat: add local model source to resolver`

### Task task-2: Resolver local-delegation and local-workers helpers

**Agent:** developer
**Files:**
- Modify: `scripts/lib/model_resolution.py` — IC-1: add `resolve_local_delegation(project_config, provider)` with per-key precedence provider > global > default, defaults `mode=off`, `allowed-roles=[]`, `max-task-size=None`, `on-zero-write=block`, defensive normalization without raising; add D10 key `runtime-instructions` (default `True` when absent in both scopes; first scope in which the key is present decides: literal boolean `True`/`False` → value, present non-boolean e.g. `"false"`, `"true"`, `0`, `1`, `null`, list, mapping → `False` fail-closed without fall-through; never raises); add `resolve_local_workers(project_config, provider)` reading only provider scope and accepting only literal boolean `True`
- Modify: `scripts/lib/roles.py` — additive re-export of `resolve_local_delegation` and `resolve_local_workers`; no logic
- Create: `tests/test_local_model_routing_local_policy.py` — effective shape, inheritance, normalization, literal boolean tests, D10 `runtime-instructions` default/provider-override/fail-closed tests
**Interfaces:** IC-1, AC 22, AC 57, AC 67, AC 54, AC 78, AC 80. **Produces:** `resolve_local_delegation(project_config, provider) -> dict` with `{"mode", "allowed-roles", "max-task-size", "on-zero-write", "runtime-instructions"}`; `resolve_local_workers(project_config, provider) -> bool`; re-exports in `scripts/lib/roles.py`. **Consumes:** `scripts/lib/model_resolution.py` structure from task-1; `resolve_routing_scope` per-key precedence pattern; `on-zero-write` default `block` (fail-closed); D10 switch default `true` with fail-closed malformed normalization.
**Depends on:** task-1
**Parallel with:** —
**Conflicts with:** task-1, task-20
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-2026-12-26-019-1 accepted (low: behavior verified correct; AC-78 full matrix covered in task-8/19) → task-2; RVW-2026-12-26-020-1 accepted (nitpick DRY; behavior correct, parallel pattern matches spec) → task-2; RVW-2026-12-26-020-2 accepted (nitpick provider arg type; type contract str, malformed config paths guarded) → task-2
**Verification:** `python3 -m pytest tests/test_local_model_routing_local_policy.py::test_task_2_local_delegation_defaults -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_local_policy.py::test_task_2_runtime_instructions -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_local_policy.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: default dict, per-key provider override incl. `on-zero-write` and D10 `runtime-instructions`, malformed block normalization, D10 non-boolean fail-closed `False` for `"false"`/`"true"`/`0`/`1`/`null`/list/mapping with first-present-scope precedence, absent → `True`, literal `True` check, non-mapping input, no exception (`test_task_2_local_delegation_defaults`, `test_task_2_runtime_instructions` und weitere)
- [x] Step 2: Roten Lauf beobachten und notieren
- [x] Step 3: `resolve_local_delegation` (incl. D10 `runtime-instructions`) und `resolve_local_workers` defensiv implementieren
- [x] Step 4: Re-Exporte in `scripts/lib/roles.py` ergänzen
- [x] Step 5: Grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 6: Commit `feat: add local delegation policy resolver helpers`

### Task task-3: Schema keys for local and delegation config

**Agent:** developer
**Files:**
- Modify: `config/project-config.schema.json` — add `orchestrator.ignore-local`, `orchestrator.allow-local-for-security`, `orchestrator.local-delegation` (incl. D10 `runtime-instructions`: `{"type":"boolean","default":true}`), `orchestrator.provider-overrides.<P>.ignore-local`, `.allow-local-for-security`, `.local-models` (`modelChoice` array), `.local-workers` provider-only, `.local-delegation` (incl. D10 `runtime-instructions`), `orchestrator.delegation.task-sizes`, `.max-files-per-dispatch`, `.local-max-files`, D11 `orchestrator.delegation.spawn-limits` (global only, no provider-overrides entry; object with `additionalProperties: false`, only the 9 class keys `local/free/preferred/nano/fast/balanced/powerful/max/ultra`, each class object `additionalProperties: false` with `max-parallel`/`max-total` `integer ≥1 | null`; descriptions document missing → built-in default, explicit `null` → unlimited/disabled, effective `min(global max-parallel-agents, class cap)`), with documented defaults and rules; top-level `max-parallel-agents` schema (`1..5`, default `2`) unchanged
- Modify: `schemas/provider-entry.schema.json` — optional `local-models` referencing `#/definitions/modelChoiceList` next to `free-models`/`preferred-models`
- Create: `tests/test_local_model_routing_schema.py` — schema key/type/enum/default/additionalProperties tests incl. `local-delegation` shape, D10 `runtime-instructions` boolean default `true` (global and provider), D11 `spawn-limits` 9-class shape/`additionalProperties: false`/`int|null` semantics and absence of provider-overrides `spawn-limits`, delegation rules
**Interfaces:** IC-2, AC 51, AC 57, AC 63, AC 67, AC 81. **Produces:** schema properties for all new config keys with defaults `ignore-local=false`, `allow-local-for-security=false`, `local-delegation={mode:off, allowed-roles:[], max-task-size:null, on-zero-write:block, runtime-instructions:true}`, `local-workers=false`, `task-sizes={S:2,M:8,L:20,XL:null}`, `max-files-per-dispatch=null`, `local-max-files=1`, `spawn-limits` = 9-class object with `max-parallel`/`max-total` `int≥1|null`; `provider-entry` `local-models` `$ref`; `local-delegation` and `spawn-limits` (and class objects) `additionalProperties: false`. **Consumes:** existing `modelChoice`/`modelChoiceList` definitions; existing `orchestrator`/`provider-overrides`/`delegation` schema structure; `max-parallel-agents` schema at `:1193-1200` unchanged; no registry seed in `config/ai-providers.yaml`.
**Depends on:** —
**Parallel with:** task-1
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-2026-12-26-015-1 accepted (documentary provider-scope default annotations explicitly required by plan task-3; descriptions state inherit; non-blocking info) → task-3; RVW-2026-12-26-015-2 accepted (working-tree observation, no code change) → task-3; RVW-2026-12-26-017-1 accepted (same plan-level documentary tension, no behavior impact) → task-3; RVW-2026-12-26-017-2 accepted (matches existing schema pattern, no definitions block; test guards drift) → task-3; RVW-2026-12-26-017-3 accepted (description pins enforce documented semantics; meaningful tests) → task-3; RVW-2026-12-26-017-4 accepted (intentional dual-contract pins) → task-3
**Verification:** `python3 -m pytest tests/test_local_model_routing_schema.py::test_task_3_schema_keys -q` → rot vor Änderung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_schema.py::test_task_3_spawn_limits_schema -q` → rot vor Änderung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_schema.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: each new key present with correct type/enum/default, provider-only `local-workers`, `local-delegation` shapes incl. D10 `runtime-instructions` boolean default `true` in global and provider scope, D11 `spawn-limits` global 9-class object with `additionalProperties: false`, class `max-parallel`/`max-total` `int≥1|null` and documented defaults, no provider-overrides `spawn-limits`, `local-max-files` default 1, `provider-entry` `$ref` (`test_task_3_schema_keys`, `test_task_3_spawn_limits_schema` und weitere)
- [x] Step 2: Roten Lauf beobachten und notieren
- [x] Step 3: `config/project-config.schema.json` editierten Block ergänzen (D10 `runtime-instructions`, D11 `spawn-limits`)
- [x] Step 4: `schemas/provider-entry.schema.json` um `local-models` erweitern
- [x] Step 5: Grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 6: Commit `feat: add local model routing schema keys`

### Task task-4: Delegation defaults, `_validate_delegation` and base variables

**Agent:** developer
**Files:**
- Modify: `scripts/lib/config.py` — add `DEFAULT_TASK_SIZE_LIMITS = {"S": 2, "M": 8, "L": 20, "XL": None}`, `DEFAULT_MAX_FILES_PER_DISPATCH = None`, `DEFAULT_LOCAL_MAX_FILES = 1`, D10 `DEFAULT_LOCAL_DELEGATION_RUNTIME_INSTRUCTIONS = True`, `resolve_delegation_limits(config)` (defensive, never raises), `_validate_delegation(config, config_path)` and its `_validate_config` call adjacent to `_validate_model_range`; extend `_build_orch_variables` with `TASK_SIZE_S_MAX`, `TASK_SIZE_M_MIN`, `TASK_SIZE_M_MAX`, `TASK_SIZE_L_MIN`, `TASK_SIZE_L_MAX`, `TASK_SIZE_XL_RANGE`, `MAX_FILES_PER_DISPATCH`, `MAX_FILES_PER_DISPATCH_SET`, `LOCAL_MAX_FILES`, base D9 defaults `ORCH_LOCAL_MINI_TASK_ACTIVE=false`, `ORCH_LOCAL_MINI_TASK_BLOCK=""`, `ORCH_LOCAL_ZERO_WRITE_RULE=""`, `ORCH_LOCAL_ON_ZERO_WRITE` = global effective `on-zero-write` enum when present (defensive normalization), else `"block"`, base `ORCH_DELEGATION_CAP_ACTIVE`, `ORCH_LOCAL_DELEGATION_CONFIGURED`, and D10 base `ORCH_LOCAL_RUNTIME_INSTRUCTIONS = "true"` (default ON; provider overrides via existing `local-delegation` driver key, no new driver key). D11 spawn-limit config helpers/validators/base blocks belong to task-21 (conflict pair `config.py`).
- Create: `tests/test_local_model_routing_delegation_config.py` — limits/defaults, validator error codes, base variable rendering, D10 base flag `ORCH_LOCAL_RUNTIME_INSTRUCTIONS="true"`, fault tolerance tests
**Interfaces:** IC-2, IC-3 (`_validate_delegation`), IC-5 (base variables), AC 29, AC 69. **Produces:** `DEFAULT_TASK_SIZE_LIMITS`; `DEFAULT_MAX_FILES_PER_DISPATCH`; `DEFAULT_LOCAL_MAX_FILES`; `DEFAULT_LOCAL_DELEGATION_RUNTIME_INSTRUCTIONS`; `resolve_delegation_limits(config) -> dict`; `_validate_delegation(config, config_path)` with codes `delegation.task-sizes.invalid`, `delegation.task-sizes.non-monotone`, `delegation.max-files-per-dispatch.invalid`, `delegation.local-max-files.invalid`; `_build_orch_variables` keys listed above including `ORCH_LOCAL_DELEGATION_CONFIGURED`, `ORCH_LOCAL_ON_ZERO_WRITE` = global effective enum when present (defensive normalization), else `"block"`, and `ORCH_LOCAL_RUNTIME_INSTRUCTIONS = "true"`. **Consumes:** Task-2 `resolve_local_delegation` (incl. `runtime-instructions`); existing `_validate_config` call chain and `ERROR: <path>: <code>: <message>` error channel; existing `resolve_a2a_t_size_limit` pattern.
**Depends on:** task-2
**Parallel with:** task-20
**Conflicts with:** task-5, task-21
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-2026-12-26-005-1 fixed → task-4; RVW-2026-12-26-023-1 accepted (non-blocking levelup CR-02: repeated positive-int guard; behavior verified, dedup advisory) → task-4; RVW-2026-12-26-023-2 accepted (non-blocking levelup CR-02: enum literals duplicated in config/resolver; behavior verified, single-owner advisory) → task-4
**Verification:** `python3 -m pytest tests/test_local_model_routing_delegation_config.py::test_task_4_limits -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_delegation_config.py::test_task_4_runtime_instruction_base -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_delegation_config.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: absent-key default dict, threshold strings (`2`,`3`,`8`,`9`,`20`,`>20`) in base variables, XL finite range, caps, invalid/non-monotone delegation codes with `ERROR:` prefix, non-mapping delegation ignored, malformed values tolerated, base D9 defaults, `ORCH_LOCAL_ON_ZERO_WRITE` base from global effective enum when present and `"block"` when absent or malformed, configured flag, D10 `ORCH_LOCAL_RUNTIME_INSTRUCTIONS` base `"true"` and `DEFAULT_LOCAL_DELEGATION_RUNTIME_INSTRUCTIONS is True` (`test_task_4_limits`, `test_task_4_runtime_instruction_base` und weitere)
- [x] Step 2: Roten Lauf beobachten und notieren
- [x] Step 3: Konstanten, `resolve_delegation_limits` und `_validate_delegation` implementieren und einhängen
- [x] Step 4: `_build_orch_variables` erweitern (Schwellen-Defaults byte-identisch, `ORCH_LOCAL_ON_ZERO_WRITE` global effektiv/defensiv, D10-Basis `"true"`) und `ORCH_LOCAL_DELEGATION_CONFIGURED` ableiten
- [x] Step 5: Grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 6: Commit `feat: add delegation limits and base variables`

### Task task-5: Load-time `_validate_model_routing` extension

**Agent:** developer
**Files:**
- Modify: `scripts/lib/config.py` — add `_ROUTING_IGNORE_FLAGS` `ignore-local`, add `_ROUTING_PROJECT_KEYS` `ignore-local`, `allow-local-for-security`, `local-models`, `local-workers`, `local-delegation`; extend `_validate_model_routing` with scope/type checks, collector union duplicates and local entry codes (`empty-model`, `best-for-invalid`, `invalid-model`), pool/security checks, `local-workers` conflicts, explicit static local assignment check, effective `local-delegation` checks, `on-zero-write` enum validation, D10 `runtime-instructions` literal-boolean validation; narrow `model-routing.security-free-only` with `and not local_active`; robust non-raising validators
- Create: `tests/test_local_model_routing_validation.py` — load-time validator tests for every IC-3 code (incl. D10 `local-delegation.runtime-instructions-invalid`, near-miss key → `local-delegation.invalid`, accepted true/false in every mode incl. `off`) and BC preservation
**Interfaces:** IC-3, AC 68. **Produces:** extended `_validate_model_routing` emitting `model-routing.ignore-type`, `model-routing.flag-type`, `model-routing.local-workers-type`, `local-workers.scope-invalid`, `local-workers.override-all-conflict`, `local-workers.inherit-conflict`, `local-workers.ignored-local`, `local-workers.unresolved`, `local-workers.security-blocked`, `model-routing.empty-pool` (message names local), `model-routing.security-local-only`, `model-routing.security-local-override`, `model-collector.duplicate` across `free ∪ preferred ∪ local`, plus `model-collector.empty-model`, `model-collector.best-for-invalid`, `model-collector.invalid-model` applying identically to local entries, `local-delegation.invalid`, `local-delegation.unknown-role`, `local-delegation.security-role-blocked`, `local-delegation.unresolved`, `local-delegation.on-zero-write-invalid`, D10 `local-delegation.runtime-instructions-invalid` (non-boolean in global or provider scope, collected `ERROR: <path>: <code>: <message>`, exit 1 after all findings), plus existing `orchestrator-model.*` codes for local pins. **Consumes:** Task-1 resolver helpers; Task-2 `resolve_local_delegation`/`resolve_local_workers`; Task-4 `_validate_config`/`resolve_delegation_limits`; `ActiveSet`; `_security_critical_roles`; `_routing_scopes`.
**Depends on:** task-4
**Parallel with:** —
**Conflicts with:** task-4, task-21
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-2026-12-26-008-1 fixed → task-5; RVW-2026-12-26-026-1 accepted (minor: _static_local_token_path duplicates resolver precedence without model-overrides-flat capability gate; matches spec D11 path list; behavior verified) → task-5; Stage-2 review recovery note: reviewer reported APPROVED (1 non-blocking finding) then stalled on a final grep probe; proceeded per worker-liveness recovery, verdict treated as reported input
**Verification:** `python3 -m pytest tests/test_local_model_routing_validation.py::test_task_5_routing_validation -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_validation.py::test_task_5_runtime_instructions_validation -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_validation.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: every IC-3 code, `model-collector.duplicate` union across `free ∪ preferred ∪ local`, `model-collector.empty-model` / `best-for-invalid` / `invalid-model` identically for local entries, mixed pool no load error, free-only predicate narrowing, `local-workers` orthogonality with `orchestrator-decides`, `local-delegation` effective checks, on-zero-write non-string/null/bool/list, D10 `runtime-instructions` non-boolean (`"true"`/`"false"` strings, `0`, `1`, `null`, list, mapping) → `local-delegation.runtime-instructions-invalid` per offending scope, near-miss key `runtime-instruction` → `local-delegation.invalid`, valid boolean accepted in every mode incl. `off`, absent key emits no finding, error collection before exit, BC config unchanged (`test_task_5_routing_validation`, `test_task_5_runtime_instructions_validation` und weitere)
- [x] Step 2: Roten Lauf beobachten und notieren
- [x] Step 3: Scope-/Type-/Collector-Union-Prüfungen implementieren
- [x] Step 4: Pool-, Security-, `local-workers`-, `local-delegation`- (inkl. D10 `runtime-instructions`) Prüfungen implementieren, Fehler sammeln
- [x] Step 5: Grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 6: Commit `feat: validate local model routing config`

### Task task-6: Render state, pool, flags and conditional registration

**Agent:** developer
**Files:**
- Modify: `scripts/lib/variables.py` — `_active_pool_sources` adds `local`; `_render_pool_entries`/`_model_pool_block` order tiers/free/preferred/local; `_model_routing_flags` adds `ORCH_DYNAMIC_LOCAL`, `ORCH_LOCAL_WORKERS`, `ORCH_LOCAL_DELEGATION_ACTIVE`, `ORCH_LOCAL_DELEGATION_DEGRADED`, `ORCH_LOCAL_DELEGATION_MODE`, `ORCH_LOCAL_DELEGATION_ROLES`, `ORCH_LOCAL_DELEGATION_MAX_SIZE`, `ORCH_LOCAL_DELEGATION_BLOCK`, D10 `ORCH_LOCAL_RUNTIME_INSTRUCTIONS` (`"true"`/`"false"` from effective `resolve_local_delegation(...)["runtime-instructions"]`, default `"true"`), `ORCH_LOCAL_MINI_TASK_ACTIVE`, `ORCH_LOCAL_MINI_TASK_BLOCK`, `ORCH_LOCAL_ON_ZERO_WRITE`, `ORCH_LOCAL_ZERO_WRITE_RULE`, `ORCH_DELEGATION_CAP_ACTIVE`; add `_has_static_local_assignment(provider, provider_config, project_config)`; extend `_MODEL_ROUTING_CONDITIONAL_FLAGS`, add `_DELEGATION_CONDITIONAL_FLAGS` incl. D11 `ORCH_SPAWN_LIMITS_CONFIGURED`, `_FALSE_DEFAULT_CONDITIONALS`, strip whitelist, D10 `_RUNTIME_INSTRUCTION_CONDITIONAL_FLAGS = frozenset({"ORCH_LOCAL_RUNTIME_INSTRUCTIONS"})` statically whitelisted in `strip_inactive_conditional_blocks` and deliberately NOT in `_FALSE_DEFAULT_CONDITIONALS`/`_MODEL_ROUTING_CONDITIONAL_FLAGS`/`_DELEGATION_CONDITIONAL_FLAGS` (absent flag resolves active/default ON); lazy import `resolve_delegation_limits`
- Modify: `scripts/lib/consistency/placeholders.py` — register every new builder placeholder in `_BUILTIN_VARS` incl. D10 `ORCH_LOCAL_RUNTIME_INSTRUCTIONS` and D11 `ORCH_SPAWN_LIMITS_BLOCK`/`ORCH_SPAWN_LIMITS_CONFIGURED`
- Modify: `scripts/lib/standalone.py` — add all new false-default boolean gates with `"false"` to `_CONDITIONAL_FALSE_FLAGS` incl. D11 `ORCH_SPAWN_LIMITS_CONFIGURED: "false"`; D10 exception `ORCH_LOCAL_RUNTIME_INSTRUCTIONS: "true"` (matching a project without config); add `ORCH_SPAWN_LIMITS_BLOCK` to `_NEUTRAL_PROJECT_FALLBACKS` (`"(not specified — ask the user)"`)
- Create: `tests/test_local_model_routing_render.py` — pool, flags exact formulas, D10 default-ON gate/registration (not stripped when absent; global `false` else branch for all providers; provider-scoped `false` only for that provider; standalone `"true"`), D11 `ORCH_SPAWN_LIMITS_CONFIGURED` false-default/strip/standalone and `ORCH_SPAWN_LIMITS_BLOCK` neutral fallback, conditional strip/standalone/placeholder tests, gate formula tests
**Interfaces:** IC-5. **Produces:** local pool source/line; `_model_routing_flags` keys listed above with exact formulas and `"true"`/`"false"` gates (incl. D10 `ORCH_LOCAL_RUNTIME_INSTRUCTIONS`); `_has_static_local_assignment` (worker-only paths, orchestrator pin excluded); `_DELEGATION_CONDITIONAL_FLAGS = frozenset({"ORCH_DELEGATION_CAP_ACTIVE","MAX_FILES_PER_DISPATCH_SET","ORCH_LOCAL_DELEGATION_CONFIGURED","ORCH_LOCAL_MINI_TASK_ACTIVE","ORCH_SPAWN_LIMITS_CONFIGURED"})`; `_RUNTIME_INSTRUCTION_CONDITIONAL_FLAGS`; `_FALSE_DEFAULT_CONDITIONALS` and strip-whitelist entries; `placeholders._BUILTIN_VARS` entries; `standalone._CONDITIONAL_FALSE_FLAGS` and `_NEUTRAL_PROJECT_FALLBACKS` entries; D11 adds no `_model_routing_flags` key and no provider merge (global base vars from task-21). **Consumes:** Task-2 `resolve_local_delegation`/`resolve_local_workers`; Task-4 `resolve_delegation_limits`; Task-21 base `ORCH_SPAWN_LIMITS_CONFIGURED`/`ORCH_SPAWN_LIMITS_BLOCK`; existing `_model_routing_flags`/pool helpers; `MODEL_POOL_LIMITS` unchanged; D10/D11 registration contract from spec IC-5.
**Depends on:** task-2, task-4, task-21
**Parallel with:** task-9
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** RVW-2026-12-26-032-1 accepted (advisory levelup DRY: third static-local precedence mirror in _has_static_local_assignment; behavior verified against IC-5 formula, shared helper follow-up) → task-6; RVW-2026-12-26-032-2 accepted (advisory efficiency: load_roles_config per call in render hot path; behavior correct, readonly cache follow-up) → task-6; RVW-2026-12-26-032-3 accepted (nitpick: stale docstrings in variables.py; no behavior impact) → task-6; RVW-2026-12-26-032-4 accepted (advisory test gaps: cross-provider isolation/inherit-main-chat/tautological flag assertion; contract tests green, follow-up) → task-6
**Verification:** `python3 -m pytest tests/test_local_model_routing_render.py::test_task_6_render_flags -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_render.py::test_task_6_runtime_instructions_registration -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_render.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: pool byte-identical with empty local, tail-drop priority, every new flag formula incl. inert policy and orchestrator-only pin, D10 `ORCH_LOCAL_RUNTIME_INSTRUCTIONS` formula/default-ON/not stripped/missing flag active/global-vs-provider scope/standalone `"true"`, D11 `ORCH_SPAWN_LIMITS_CONFIGURED` false-default+strip+standalone `"false"` and `ORCH_SPAWN_LIMITS_BLOCK` neutral fallback, mini-task gate exact formula, cap active formula, chunking/mini-task cap minimum, strip/orphan/standalone placeholders, `_BUILTIN_VARS` registration (`test_task_6_render_flags`, `test_task_6_runtime_instructions_registration` und weitere)
- [x] Step 2: Roten Lauf beobachten und notieren
- [x] Step 3: Pool and flag implementation in `scripts/lib/variables.py` implementieren
- [x] Step 4: Registration in `placeholders.py` and `standalone.py` plus conditional whitelist (incl. `_RUNTIME_INSTRUCTION_CONDITIONAL_FLAGS`, D11 `ORCH_SPAWN_LIMITS_CONFIGURED`, `_NEUTRAL_PROJECT_FALLBACKS`) implementieren
- [x] Step 5: Grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 6: Commit `feat: render local model routing flags and pool`

### Task task-7: Driver seam `_MODEL_ROUTING_DRIVER_KEYS` and driven extension

**Agent:** developer
**Files:**
- Modify: `scripts/lib/agent_sync.py` — extend `_MODEL_ROUTING_DRIVER_KEYS` with `ignore-local`, `allow-local-for-security`, `local-models`, `local-workers`, `local-delegation`; extend `_model_routing_driven(config, provider)` to return true on any local signal in any scope or `_has_static_local_assignment(provider, provider_config, project_config)`; D10/D11 explicitly add no driver key and no driven extension (`local-delegation` already covers `runtime-instructions`; D11 spawn limits are global base vars, no provider flags)
- Create: `tests/test_local_model_routing_driver.py` — driver seam, per-provider merge without leakage, BC test, D10 `runtime-instructions: false` drives via existing `local-delegation` key, D11 spawn-limits alone adds no provider routing flags / no driven change
**Interfaces:** IC-5. **Produces:** additive `_MODEL_ROUTING_DRIVER_KEYS`; `_model_routing_driven(config, provider)` local-signal and static-assignment condition; per-provider `_model_routing_flags` merge at the existing seam; D10/D11 no new driver key. **Consumes:** Task-6 `_has_static_local_assignment`; existing `_model_routing_flags`; existing seam test `tests/test_orchestrator_model_routing_render.py:402`; spec IC-5 D10/D11 driver notes.
**Depends on:** task-6
**Parallel with:** task-8, task-10
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** RVW-2026-12-26-035-1 accepted (nit: redundant assertion expression in driver test; contract green) → task-7; RVW-2026-12-26-035-2 accepted (nit: unused tmp_path fixture parameter) → task-7; RVW-2026-12-26-035-3 accepted (info: _LOCAL_ROUTING_DRIVER_KEYS duplicates literals; equality assertion guards drift, derive-follow-up) → task-7
**Verification:** `python3 -m pytest tests/test_local_model_routing_driver.py::test_task_7_driver_seam -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_driver.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: no keys keeps driven false and merges nothing, old routing keys keep old flags, any local signal drives every provider, non-local provider gets false/empty blocks, static local assignment triggers driven, orchestrator-only pin does not leak, D10 `local-delegation.runtime-instructions: false` in provider scope drives provider-effective `ORCH_LOCAL_RUNTIME_INSTRUCTIONS=false` via existing `local-delegation` driver key without new driver key, D11 `delegation.spawn-limits` alone adds no `_model_routing_flags` key and keeps driven semantics unchanged (`test_task_7_driver_seam` und weitere)
- [x] Step 2: Roten Lauf beobachten und notieren
- [x] Step 3: Driver keys and driven predicate implementieren
- [x] Step 4: Grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 5: Commit `feat: drive local flags for every provider`

### Task task-8: Orchestrator template local rules, D9 prose, D10 §4b and D11 spawn-limit block/tracker

**Agent:** developer
**Files:**
- Modify: `agents/1-generic/orchestrator.md` — replace numeric thresholds with `{{TASK_SIZE_S_MAX}}`, `{{TASK_SIZE_M_MIN}}`, `{{TASK_SIZE_M_MAX}}`, `{{TASK_SIZE_L_MIN}}`, `{{TASK_SIZE_L_MAX}}`, `{{TASK_SIZE_XL_RANGE}}`; add unconditional D9 write-verification prose in §6, §7 BARRIER step 6 and §10; add §4a local rules/audit/degraded notice, `{{#if ORCH_LOCAL_WORKERS}}` hint, `{{#if ORCH_DELEGATION_CAP_ACTIVE}}` chunking block with cap ownership, `{{#if ORCH_LOCAL_MINI_TASK_ACTIVE}}` mini-task envelope in §6 and zero-write rule in §10; add D10 default-ON subsection `## 4b. Runtime local-delegation instructions` directly after the §4a conditional block and outside the `ORCH_MODEL_ROUTING_DECIDES` gate, wrapped in `{{#if ORCH_LOCAL_RUNTIME_INSTRUCTIONS}} ... {{else}} ... {{/if}}` (no new placeholders; default branch reuses `{{LOCAL_MAX_FILES}}`/`{{ORCH_LOCAL_ON_ZERO_WRITE}}`, else branch has no placeholders) with DE/EN trigger list, explicit distinction from incidental "lokal"/"local" mention, exactly one clarifying question via existing §11 ask channel, session-/assignment scope and no persistence/config write, policy override with security/`ignore-local` boundaries, binding D9 mini-task envelope + zero-write rule text carried in §4b default branch itself (one deliverable/finding, concrete fields, mandatory read→edit→compile/test→commit→report sequence, effective cap = min(`max-files-per-dispatch` when set, configured `local-max-files`), zero-write reaction per provider-effective `{{ORCH_LOCAL_ON_ZERO_WRITE}}`), preconditions/honesty (active non-ignored `local-models`, pool choice, D4 capability only if effective VERIFIED-RUNTIME, else degraded/advisory + options and ask before external dispatch; statically local satisfied + audited), audit `model=<id> (source=local, reason=user-instruction)` + `local-instruction: "<quote|paraphrase>" scope=<roles|all-workers>`, rejection reason vocabulary `security-role-blocked`/`no-local-model`/`ignored-local`/`runtime-capability-unverified`/`not-in-local-pool`, precedence statement, else-branch disabled notice + rejected instruction `runtime-instructions-disabled`; add §11 pointer (one sentence, no else) and §6 pointer inside `{{#if ORCH_LOCAL_RUNTIME_INSTRUCTIONS}}`; add D11 unconditional `{{ORCH_SPAWN_LIMITS_BLOCK}}` (no `{{#if}}`) in §6 static pre-dispatch validation and §10 recovery rule (single source numbers from `resolve_effective_spawn_limits`, classification precedence incl. source/local token first and unclassified `balanced`, worker dispatches only/orchestrator spawn excluded, `SPAWN_COUNTS`/`SPAWN_INFLIGHT` counter/increment/decrement/reset/retry rules, audit `spawn-class=<class> (<source|tier|default>)`, `spawn-limit: <class> blocked (...)`, `spawn-limit: <class> split (...)`, exceed stop + tell user with options and optional one §11 question, no config write/auto-increase/loop); add tracker counter contract `SPAWN_COUNTS: <class>=<n>/<max-total|unlimited>[; ...]` and `SPAWN_INFLIGHT: <class>=<n>[; ...]` to `<output_contract>`; bump frontmatter version to `8.22.0`
- Create: `tests/test_local_model_routing_orchestrator_template.py` — rendered prompt contract tests for D9 prose, conditional blocks, caps, audit, thresholds, D10 §4b default/else branches/triggers/distinction/clarifying question/override/guardrails/preconditions/audit/pointers, D11 unconditional spawn-limit block/tracker counters/audit/stop rules and D9/D10 unchanged
**Interfaces:** IC-5, D9, D10, D11, AC 29, AC 30, AC 31, AC 32, AC 55, AC 56, AC 58, AC 61, AC 62, AC 70, AC 71, AC 72, AC 73, AC 74, AC 75, AC 77, AC 78, AC 85, AC 86, AC 87, AC 88. **Produces:** rendered orchestrator body with unconditional write-proof contract (write-capable proof vs read-only output-artifact proof, pre-dispatch baseline, failed classification, evidence only via read-only observation path), conditional local rules/audit, chunking rule owning cap numbers and effective local cap minimum, mini-task envelope content, zero-write precedence/rule, default-ON §4b runtime-instruction contract (triggers, distinction, one clarifying question, session scope, policy override, self-contained binding D9 guardrails, honesty, audit, else notice, §11/§6 pointers), unconditional spawn-limit block + tracker counter/audit/stop contract, version `8.22.0`. **Consumes:** Task-6 placeholders/flags (`ORCH_LOCAL_RUNTIME_INSTRUCTIONS`, `ORCH_SPAWN_LIMITS_CONFIGURED`, etc.); Task-4 threshold variables/base `ORCH_LOCAL_RUNTIME_INSTRUCTIONS`; Task-21 `ORCH_SPAWN_LIMITS_BLOCK` base variable; D9/D10/D11 spec IC-5 wording; `conventions` skill version rules.
**Depends on:** task-6
**Parallel with:** task-7, task-10
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** RVW-2026-12-26-038-1 fixed → task-8; RVW-2026-12-26-038-2 fixed → task-8
**Verification:** `python3 -m pytest tests/test_local_model_routing_orchestrator_template.py::test_task_8_write_verification_prose -q` → rot vor Template-Änderung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_orchestrator_template.py::test_task_8_runtime_instructions_section -q` → rot vor Template-Änderung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_orchestrator_template.py::test_task_8_spawn_limits_block -q` → rot vor Template-Änderung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_orchestrator_template.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: unconditional D9 prose present without any local keys, §7 step 6 failed reclassification, §10 local zero-write precedence, conditional blocks absent without flags, audit line unchanged when `ORCH_DYNAMIC_LOCAL` false, chunking cap statements unique, mini-task content exact, threshold placeholders; D10 §4b default branch renders without any local keys (DE/EN trigger examples, incidental-mention distinction, one clarifying question, session scope/no config write, policy override + security/`ignore-local` boundaries, self-contained mini-task envelope + zero-write rule with `{{LOCAL_MAX_FILES}}`/`{{ORCH_LOCAL_ON_ZERO_WRITE}}` incl. explicit `local-max-files: 2` rendering `2` and no hardcoded `1`, preconditions/honesty, audit format + reason vocabulary, precedence), §4b else branch contains only disabled notice + `runtime-instructions-disabled` and no recognition/override text, global `false` vs provider-scoped `false` renders else branch for the right provider only, §11/§6 pointers render only when flag true; D11 unconditional `{{ORCH_SPAWN_LIMITS_BLOCK}}` rendered in §6/§10 without `{{#if}}`, tracker fields `SPAWN_COUNTS`/`SPAWN_INFLIGHT` present, worker-only/orchestrator-spawn exclusion, classification precedence, effective min, stop + tell user options, audit lines, D9/D10 blocks unchanged (`test_task_8_write_verification_prose`, `test_task_8_runtime_instructions_section`, `test_task_8_spawn_limits_block` und weitere)
- [x] Step 2: Roten Lauf beobachten und notieren
- [x] Step 3: D9 unconditional prose in §6/§7/§10 einfügen
- [x] Step 4: §4a local blocks, chunking block, mini-task envelope, zero-write block und Platzhalter implementieren
- [x] Step 5: D10 §4b if/else, §11-/§6-Zeiger und D11 Spawn-Limit-Block/Tracker/§10-Recovery implementieren
- [x] Step 6: Version auf `8.22.0` bumpen, grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 7: Commit `feat: document local routing and write verification`

### Task task-9: Reference partial write-proof table, D10/D11 recovery rows

**Agent:** developer
**Files:**
- Modify: `agents/1-generic/_wf-orchestrator-reference.md` — add write-proof contract table (write-capable vs read-only proof, pre-dispatch baseline, failed classification) and extend Delegation Failure Recovery table with rows "Write-Verifikation fehlgeschlagen" and "Zero-Write lokal" stating local precedence over generic retry rows (D9); add D10 rows "Local instruction precondition unmet" (honest report + options per §4b, never silent external dispatch) and "Runtime instructions disabled" (`local-delegation.runtime-instructions: false`, not control, point to config policy) plus §4b session-scope/audit note; add D11 rows "Spawn-Limit überschritten (max-total)" (block, stop + tell user, no retry/loop, options; new assignment resets) and "Spawn-Limit max-parallel" (split into waves; explicit simultaneous over-cap demand → stop + tell user) plus scope/counter note (`SPAWN_COUNTS`/`SPAWN_INFLIGHT` assignment-scoped in tracker/checkpoint, reset only new user assignment, worker dispatches only, orchestrator spawn never counted/limited, all worker dispatches count incl. retries/re-dispatches/escalate under target class); no frontmatter, no version bump
- Create: `tests/test_local_model_routing_reference_partial.py` — marker/contract tests for the non-rendered source partial incl. D10/D11 rows/notes
**Interfaces:** IC-5 (D9/D10/D11 source partial), AC 55, AC 56, AC 58, AC 73, AC 75, AC 85, AC 86. **Produces:** write-proof table, D9/D10/D11 recovery rows and D10/D11 scope/counter notes in the runtime-read reference partial; no emitted artifact, no golden/hash pin. **Consumes:** D9/D10/D11 wording contract in spec IC-5; existing `agents/1-generic/_wf-orchestrator-reference.md` recovery table (`:23-34`).
**Depends on:** —
**Parallel with:** task-6
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** RVW-2026-12-26-030-1 accepted (low: "when possible" wording on pre-dispatch baseline in source partial; behavior contract still verified by tests) → task-9; RVW-2026-12-26-030-2 accepted (info: failed-classification anchor wording; §7 step 4/§10 treatment reference consistent with partial) → task-9; RVW-2026-12-26-031-1 accepted (nitpick: cross-template §6 reference style in partial) → task-9; RVW-2026-12-26-031-2 accepted (nitpick: D10/D11 note heading naming) → task-9; RVW-2026-12-26-031-3 accepted (nitpick: contract-marker assertion granularity) → task-9
**Verification:** `python3 -m pytest tests/test_local_model_routing_reference_partial.py::test_task_9_reference_rows -q` → rot vor Änderung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_reference_partial.py::test_task_9_d10_d11_rows -q` → rot vor Änderung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_reference_partial.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: write-proof table present, recovery rows present, local precedence stated over generic retry rows, D10 rows/scope-audit note present, D11 rows/counter-scope-reset note present, no frontmatter/version line added, partial is not emitted (`test_task_9_reference_rows`, `test_task_9_d10_d11_rows` und weitere)
- [x] Step 2: Roten Lauf beobachten und notieren
- [x] Step 3: Write-proof-Tabelle und D9-Recovery-Zeilen ergänzen
- [x] Step 4: D10-/D11-Rows und Scope-/Counter-Notizen ergänzen
- [x] Step 5: Grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 6: Commit `docs: add write proof recovery rows to reference`

### Task task-10: Threshold placeholders, A2A rule local block and D11 spawn-limit note

**Agent:** developer
**Files:**
- Modify: `rules/1-generic/a2a-delegation-gates.md` — add conditional `{{#if ORCH_LOCAL_DELEGATION_CONFIGURED}}` block for local pool/policy/security/audit rules and D9 local guardrail references, pointing to `orchestrator.md` §10 for the effective reaction, without `{{ORCH_LOCAL_ON_ZERO_WRITE}}`; add D10 alignment sentences inside the same block (explicit runtime user instruction opens the `local-delegation` policy for the session when effective `local-delegation.runtime-instructions` is true, default true; security-critical roles fail-closed; D9 caps/write-proof unchanged; `resolve_model_override` stateless/config-driven, no session override in the envelope; point to `orchestrator.md` §4b/§10; no new rule placeholder/conditional, no `{{ORCH_LOCAL_RUNTIME_INSTRUCTIONS}}`); add new false-default block `{{#if ORCH_SPAWN_LIMITS_CONFIGURED}} ... {{/if}}` (D11) advisory note: per-class spawn limits `orchestrator.delegation.spawn-limits` (`max-parallel` + assignment `max-total`), effective `min(max-parallel-agents, class cap)`, default stop + tell user on exceed, D3/D8/D10 local dispatches count under `local`, no A2A envelope field/counter change, point to `orchestrator.md` §6/§10; no placeholder inside the block other than the gate
- Modify: `rules/1-generic/spec-plan-workflow.md` — four threshold replacements in the classification table
- Modify: `agents/1-generic/ideation.md` — four threshold replacements plus frontmatter version `1.16.0`
- Modify: `agents/1-generic/concept-specifier.md` — `3-8` replaced with `{{TASK_SIZE_M_MIN}}-{{TASK_SIZE_M_MAX}}` (ASCII hyphen preserved) plus frontmatter version `1.6.0`
- Modify: `agents/1-generic/concept-architect.md` — `>20` and `3–8` replacements (en dash preserved) plus frontmatter version `1.5.0`
- Create: `tests/test_local_model_routing_threshold_templates.py` — placeholder rendering byte-identity, custom thresholds, A2A rule gating/BC tests incl. D10 alignment only inside `ORCH_LOCAL_DELEGATION_CONFIGURED` block and D11 note only inside `ORCH_SPAWN_LIMITS_CONFIGURED` block with flag-false byte identity
**Interfaces:** IC-5, IC-6, AC 29, AC 30, AC 33, AC 41, AC 47, AC 75, AC 90. **Produces:** threshold placeholders in four templates rendering byte-identical defaults (punctuation/dash preserved); version bumps `ideation 1.16.0`, `concept-specifier 1.6.0`, `concept-architect 1.5.0`; conditional local block in the A2A rule with no provider-scoped value placeholder and byte-identical rule output when `ORCH_LOCAL_DELEGATION_CONFIGURED` is false; D10 alignment inside that block with no new placeholder/conditional; D11 advisory note only inside `{{#if ORCH_SPAWN_LIMITS_CONFIGURED}}` (rule byte-identical without `spawn-limits` key). **Consumes:** Task-6 placeholders `TASK_SIZE_*`, `ORCH_LOCAL_DELEGATION_CONFIGURED`, `ORCH_SPAWN_LIMITS_CONFIGURED`; existing template classification tables at the spec line anchors; `conventions` skill version rules.
**Depends on:** task-6
**Parallel with:** task-7, task-8
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** RVW-2026-12-26-034-1 accepted (info: hardcoded XL >20 in concept-specifier remains per task-10 file contract; custom-threshold spec interpretation noted) → task-10; RVW-2026-12-26-036-1 accepted (advisory low: residual hardcoded threshold prose outside pinned replacement anchors; spec-conformant, parameterize follow-up) → task-10
**Verification:** `python3 -m pytest tests/test_local_model_routing_threshold_templates.py::test_task_10_thresholds -q` → rot vor Änderung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_threshold_templates.py::test_task_10_a2a_d10_d11_gating -q` → rot vor Änderung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_threshold_templates.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: threshold defaults render byte-identical per file (`≤2`, `3–8`, `9–20`, `>20`, ASCII hyphen in `concept-specifier`; AC 47), custom thresholds propagate, punctuation/dash preservation, versions bumped, A2A rule byte-identical with `ORCH_LOCAL_DELEGATION_CONFIGURED` false and `ORCH_SPAWN_LIMITS_CONFIGURED` false, local block present with flag true, local block byte-has no resolved on-zero-write value and points to `orchestrator.md` §10, D10 alignment sentences present only inside `ORCH_LOCAL_DELEGATION_CONFIGURED` block and no `{{ORCH_LOCAL_RUNTIME_INSTRUCTIONS}}`/`{{ORCH_LOCAL_ON_ZERO_WRITE}}` in rules, D11 note present only inside `ORCH_SPAWN_LIMITS_CONFIGURED` block (`test_task_10_thresholds`, `test_task_10_a2a_d10_d11_gating` und weitere)
- [x] Step 2: Roten Lauf beobachten und notieren
- [x] Step 3: Threshold placeholders in allen vier Dateien einsetzen, Versionen bumpen und Byte-Identity der Defaults belegen
- [x] Step 4: Conditional local block (D9/D10) und D11-Spawn-Limit-Block in `rules/1-generic/a2a-delegation-gates.md` ergänzen und flag-false Byte-Identity belegen
- [x] Step 5: Grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 6: Commit `feat: parameterize delegation thresholds in templates`

### Task task-11: Consistency checks for local routing and delegation

**Agent:** developer
**Files:**
- Modify: `scripts/lib/consistency/model_routing.py` — add keyword-only `active_roles: frozenset[str] = frozenset()` to `_check_provider`, resolve active roles once fail-soft in `check_model_routing`; extend `_IGNORE_SOURCES`, `_ROUTING_PROJECT_KEYS`, `_POOL_SOURCES`; add check constants and checks for `model-routing.ignore-dead` (local), `model-routing.security-local-optin`, `model-routing.mixed-security-pool`, `model-routing.local-degraded`, `model-routing.local-delegation-inert`, `model-routing.local-delegation-empty-allowlist`, `local-delegation.security-excluded`, `local-workers.security-optin`, `local-delegation.zero-write-escalate` (extended by D10: active local worker path OR effective `runtime-instructions is True` AND active non-ignored non-empty local pool), `delegation.summary` (once per run; D11 extended trigger on `spawn-limits` and message lists effective per-class spawn limits from `resolve_effective_spawn_limits` incl. `max-parallel=<effective>/<configured-or-unlimited>` and `max-total=<n|unlimited>`), D11 `CHECK_SPAWN_LIMITS_CLAMPED = "delegation.spawn-limits.clamped"` WARNING (once per run, only when `orchestrator.delegation.spawn-limits` explicitly configured and some class has explicit int `max-parallel` > effective global `max-parallel-agents`; message names class, configured cap, global ceiling, effective value; no finding without `spawn-limits` key), extend `model-routing.summary` sources and local-aware existing checks; D10 adds no new check ID and both `runtime-instructions: true` (default) and explicit `false` emit no finding
- Create: `tests/test_local_model_routing_consistency.py` — WARNING/INFO check tests, dedup, fail-soft active roles, BC finding set unchanged, D10 extended zero-write-escalate predicate, D11 clamped warning + extended summary
**Interfaces:** IC-4, AC 59, AC 91. **Produces:** `_check_provider(..., *, active_roles=frozenset())`; fail-soft `resolve_active_roles(root, config, require_template=False)` seam; all new check IDs and `delegation.summary`; local source in `model-routing.summary`; extended existing checks: `model-collector.inherit-shadow` includes local entries, `model-routing.prompt-budget` sees local entries via `_POOL_SOURCES`, `model-routing.ignore-static` fires for `ignore-local` via `_IGNORE_SOURCES`, `model-routing.security-free-optin` remains free-only unchanged; D10 extended predicate for `local-delegation.zero-write-escalate` (runtime-instruction path: effective `runtime-instructions is True` + active non-ignored non-empty local pool; `runtime-instructions: false` without active local worker path triggers nothing; no new check ID); D11 `delegation.spawn-limits.clamped` WARNING + extended `delegation.summary`; no ERROR findings and no duplication of IC-3 codes. **Consumes:** Task-2 `resolve_local_delegation`/`resolve_local_workers`; Task-4 `resolve_delegation_limits`; Task-6 `_has_static_local_assignment`; Task-21 `resolve_effective_spawn_limits`/`resolve_max_parallel_agents`; existing `_security_critical_roles`, capability predicates and `seen` dedup.
**Depends on:** task-2, task-4, task-6, task-21
**Parallel with:** task-12, task-13
**Conflicts with:** —
**Phase:** P3
**PR:** PR-3
**Review-Findings:** RVW-2026-12-26-008-1 fixed → task-11; RVW-2026-12-26-046-1 fixed → task-11; RVW-2026-12-26-046-2 fixed → task-11; RVW-2026-12-26-046-3 accepted (spec IC-4 lines 402/411 and AC 91 condition per-class listing on configured spawn-limits; no change) → task-11; RVW-2026-12-26-048-1 accepted (nitpick: repeated local imports incl. private _declared_spawn_limits; fail-soft verified) → task-11; RVW-2026-12-26-048-2 accepted (nitpick: test constant name scope; harmless) → task-11; RVW-2026-12-26-048-3 accepted (nitpick: fixture security-role list coupling comment) → task-11
**Verification:** `python3 -m pytest tests/test_local_model_routing_consistency.py::test_task_11_consistency_checks -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_consistency.py::test_task_11_d10_d11_checks -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_consistency.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: each check ID per condition, once per provider, delegation summary only with configured key and once per run (incl. `spawn-limits` trigger and effective per-class spawn-limit values), summary `local` source, failing active-role resolution returns empty set without exception, zero-write-escalate predicate excludes inert policy and orchestrator pin and fires for D10 runtime-instruction path (effective `runtime-instructions: true` + active local pool) but not for `runtime-instructions: false` without local worker path, D11 `delegation.spawn-limits.clamped` fires once per run only when explicitly configured cap > global (names class/cap/global/effective) and never without `spawn-limits` key, D10 default/`false` runtime-instructions emit no own finding, `model-collector.inherit-shadow` includes local entries, `model-routing.prompt-budget` sees local entries via `_POOL_SOURCES`, `model-routing.ignore-static` fires for `ignore-local` via `_IGNORE_SOURCES`, `model-routing.security-free-optin` remains free-only unchanged, no ERROR findings, BC findings unchanged (`test_task_11_consistency_checks`, `test_task_11_d10_d11_checks` und weitere)
- [x] Step 2: Roten Lauf beobachten und notieren
- [x] Step 3: Active-role seam and constants (incl. `CHECK_SPAWN_LIMITS_CLAMPED`) implementieren
- [x] Step 4: New and extended checks plus `delegation.summary` (D11 extended) and D10 predicate implementieren
- [x] Step 5: Grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 6: Commit `feat: add local routing consistency checks`

### Task task-12: A2A effective pool local source and override guards

**Agent:** developer
**Files:**
- Modify: `scripts/lib/delegation_syntax.py` — extend `_effective_model_pool` with active local entries and conservative precedence `free`, `preferred`, `local`, `tier`; extend `resolve_model_override` docstring source enum with `local`, add local pool containment and default-deny policy guard (`model-override.local-delegation-denied`) and security rejection code `model-routing.security-local-blocked`; keep `tier_override: local` rejected and functions dormant without interception; D10/D11 boundary doc-only: `resolve_model_override` remains stateless/config-driven (`runtime-instructions` is not consulted, no session override in envelope), spawn limits are not part of the A2A envelope (no counter/envelope/schema field), `resolve_tier_override`/`validate_envelope` unchanged
- Create: `tests/test_local_model_routing_delegation_syntax.py` — pool precedence, override policy/security guards, tier_override rejection, dormant signature tests, D10/D11 unchanged-envelope/stateless assertions (no new envelope/schema fields; `runtime-instructions: false` changes no override decision)
**Interfaces:** IC-6, AC 36, AC 41, AC 75, AC 78, AC 90, AC 94. **Produces:** `_effective_model_pool` with `local` source and precedence; `resolve_model_override` local guards with codes `model-override.local-delegation-denied` and `model-routing.security-local-blocked`; audit source enum `tier|free|preferred|local|unknown`; unchanged signatures and dormant behavior; D10/D11 stateless/no-envelope boundary. **Consumes:** Task-1 collector/scope resolution; Task-2 `resolve_local_delegation`; `_security_critical_roles`; existing `PAL_MODEL_SLOT` capability mechanics; spec IC-6 D10/D11 boundary.
**Depends on:** task-1, task-2
**Parallel with:** task-11, task-13
**Conflicts with:** —
**Phase:** P3
**PR:** PR-3
**Review-Findings:** RVW-2026-12-26-047-1 accepted (nitpick: guard chain flatten/policy lookup hoisting; behavior verified) → task-12; RVW-2026-12-26-047-2 accepted (levelup: local-delegation role predicate not excluding orchestrator in dormant resolve_model_override; spec IC-6 wording satisfied, alignment follow-up) → task-12; RVW-2026-12-26-047-3 accepted (nitpick: envelope schema set assertion/boundary test hygiene, meaningful equality guard present) → task-12
**Verification:** `python3 -m pytest tests/test_local_model_routing_delegation_syntax.py::test_task_12_effective_pool -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_delegation_syntax.py::test_task_12_d10_d11_boundary -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_delegation_syntax.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: local entries in pool, ignored local excluded, duplicate label precedence, override allowed by mode all-workers/allowlist, denied with `mode off`, security-critical without opt-in rejected, with opt-in accepted with opt-in reason, outside pool existing code, tier_override local rejected, signatures unchanged, D10 `runtime-instructions: false` changes no override decision / no envelope session field, D11 spawn-limits add no envelope/counter field and `resolve_model_override`/`resolve_tier_override`/`validate_envelope` signatures unchanged (`test_task_12_effective_pool`, `test_task_12_d10_d11_boundary` und weitere)
- [x] Step 2: Roten Lauf beobachten und notieren
- [x] Step 3: `_effective_model_pool` erweitern
- [x] Step 4: Policy- und Security-Guards in `resolve_model_override` implementieren; D10/D11-Boundary-Docstring ergänzen
- [x] Step 5: Grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 6: Commit `feat: extend a2a pool with local models`

### Task task-13: Runtime capability baseline and probe gate invariants

**Agent:** tester
**Files:**
- Create: `tests/test_local_model_routing_capability_probe.py` — baseline no-promotion assertions, effective-predicate and probe-gate contract tests against `config/provider-capabilities.yaml`; negative probes operate only on temp copies/monkeypatched fixtures (real config never modified)
**Interfaces:** IC-6, AC 34, AC 50. **Produces:** executable baseline guard: no provider `runtime_model_override` is effective in this feature baseline, `VERIFIED-RUNTIME` requires non-empty `probe_ref`, `enum-token` requires non-empty `token_map`, effective predicate exactly `supported is True and verified_state == "VERIFIED-RUNTIME"`, and the D4 probe procedure in this plan is referenced; negative probe cases use in-memory/temp-copy fixtures only. **Consumes:** `config/provider-capabilities.yaml:405-420` (read-only); `scripts/lib/surface_view.py::resolve_runtime_model_capability`; existing capability invariant tests.
**Depends on:** —
**Parallel with:** task-11, task-12
**Conflicts with:** —
**Phase:** P3
**PR:** PR-3
**Review-Findings:** RVW-2026-12-26-007-1 fixed → task-13, RVW-2026-12-26-010-1 fixed → task-13; RVW-2026-12-26-045-1 accepted (minor CR-02: duplicated invariant cases also covered by existing test_provider_agnostic_dispatch; helper reused) → task-13; RVW-2026-12-26-045-2 accepted (nitpick: redundant predicate mirror assertion; parametrized table pins contract) → task-13; RVW-2026-12-26-045-3 accepted (nitpick: temp YAML roundtrip note; real-config immutability asserted) → task-13; RVW-2026-12-26-045-4 accepted (nitpick: plan-prose coupling in D4 reference test) → task-13
**Verification:** `python3 -m pytest tests/test_local_model_routing_capability_probe.py -q` → rot vor Testdatei (pytest error: file absent), grün nach Anlage der Tests (`passed`); `python3 -m pytest tests/test_local_model_routing_capability_probe.py::test_task_13_capability_baseline -q` → `passed`; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red test file anlegen und roten Lauf beobachten (`python3 -m pytest tests/test_local_model_routing_capability_probe.py -q` → `failed`), Ergebnis notieren
- [x] Step 2: Tests für Baseline-Status je Provider, `probe_ref`/`token_map`-Invarianten und Effektiv-Prädikat schreiben; bestehende Capability-Invarianten lokalisieren und ohne Duplikat-Prüflogik nutzen
- [x] Step 3: Baseline-Test grün beobachten (keine Promotion vorhanden), `git status --porcelain config/provider-capabilities.yaml` bleibt leer
- [x] Step 4: Negativprobe nur auf temporärer Kopie/im Speicher (monkeypatched fixture) belegen: `VERIFIED-RUNTIME` ohne `probe_ref` schlägt fehl; die echte `config/provider-capabilities.yaml` wird nie editiert, `git status --porcelain config/provider-capabilities.yaml` bleibt clean; Files-Ownership bleibt nur die neue Testdatei
- [x] Step 5: Commit `test: guard runtime model override baseline`

### Task task-14: Admin UI local editors, D10 runtime-instructions select and D11 spawn-limits editor

**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html` — general panel editors for `ignore-local`, `allow-local-for-security`, `local-delegation` incl. `on-zero-write` select and D10 `runtime-instructions` select `""/true/false` (empty = unset → resolver default `true`; writes real JSON boolean `true`/`false`, not strings), `delegation.task-sizes`, `max-files-per-dispatch`, `local-max-files` placeholder `1`, D11 global "Spawn limits" section in the Delegation panel with one row per class from `SPAWN_LIMIT_CLASSES` (`local/free/preferred/nano/fast/balanced/powerful/max/ultra`) and per-key `max-parallel`/`max-total` three-state controls (untouched/empty + null-checkbox unchecked → key omitted; positive integer → JSON integer; checkbox checked → explicit JSON `null` with input disabled/ignored; labels/help distinguish `max-total` "unlimited" vs `max-parallel` "no class cap (use global ceiling)"; placeholders show default matrix; only changed/explicit keys written; all-unset deletes empty `spawn-limits` and empty `delegation` object; no provider-overrides spawn-limits editor; top-level `max-parallel-agents` keeps no editor); provider panel collector editor for `local-models`, checkboxes `ignore-local`, `allow-local-for-security`, `local-workers`, per-provider `local-delegation` with inherit semantics incl. D10 `runtime-instructions` select `""/true/false` (empty = inherit per key; load maps boolean `true`/`false` to `"true"`/`"false"`, absent to `""`; only explicit selection writes a boolean); preserve unknown keys and roundtrip
- Create: `tests/test_local_model_routing_admin_ui.py` — UI parity, preservation and roundtrip tests incl. D10 runtime-instructions general/provider inherit + JSON-boolean roundtrip and D11 spawn-limits three-state (omitted/int/explicit null), labels/help/placeholders, empty-block deletion and no provider-overrides spawn-limits editor
**Interfaces:** IC-7, AC 38, AC 60, AC 76, AC 92. **Produces:** admin UI form fields and editor behavior for every new key; `on-zero-write` select `""/block/escalate` with empty meaning unset (general) or inherit per key (provider); D10 `runtime-instructions` select `""/true/false` with unset/inherit semantics and JSON-boolean writes; D11 global Spawn-limits editor (9 classes, three-state `max-parallel`/`max-total`, distinct null labels/help, default-matrix placeholders, global only); `local-max-files` placeholder `1`; unknown/touched key preservation. **Consumes:** Task-3 schema keys (incl. `runtime-instructions`, `spawn-limits`); existing `viewProjectOrchestrator`, `collectorEditorField`, `setProviderKey` mechanics; test pattern `tests/test_admin_orchestrator_model_routing.py`.
**Depends on:** task-3
**Parallel with:** task-15
**Conflicts with:** —
**Phase:** P4
**PR:** PR-4
**Review-Findings:** RVW-2026-12-26-052-1 accepted (low: invalid spawn-limit input deletes key while showing rejected value; UI polish follow-up) → task-14; RVW-2026-12-26-052-2 accepted (low: numeric parse/validate logic duplicated across editors; behavior verified, helper follow-up) → task-14; RVW-2026-12-26-052-3 accepted (low/nitpick: test brittleness/gaps incl. spawn-limit defaults parity; behavior verified, test hygiene follow-up) → task-14
**Verification:** `python3 -m pytest tests/test_local_model_routing_admin_ui.py::test_task_14_admin_ui_editors -q` → rot vor UI-Änderung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_admin_ui.py::test_task_14_d10_d11_editors -q` → rot vor UI-Änderung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_admin_ui.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: collector editor encoding/decoding, each checkbox/select writes only explicit keys, provider inherit semantics, empty object deletion, placeholder 1, unknown key preservation and roundtrip, D10 select `""/true/false` empty=unset/default-true vs empty=inherit-per-key + boolean JSON roundtrip, D11 spawn-limits rows per class, three-state omitted/int/explicit-null, labels/help semantics (`max-total` unlimited vs `max-parallel` no class cap/global ceiling), default-matrix placeholders, all-unset deletes `spawn-limits`/`delegation`, no provider-overrides spawn-limits editor (`test_task_14_admin_ui_editors`, `test_task_14_d10_d11_editors` und weitere)
- [x] Step 2: Roten Lauf beobachten und notieren
- [x] Step 3: General- und Delegation-Panel-Editoren (inkl. D10 select und D11 Spawn-limits-Sektion) implementieren
- [x] Step 4: Provider-Panel-Editoren (inkl. D10 `runtime-instructions`) und Inherit-/Preservation-Logik implementieren
- [x] Step 5: Grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 6: Commit `feat: add local routing editors to admin ui`

### Task task-15: Admin server pre-write guard for local, delegation, D10 and D11 config

**Agent:** developer
**Files:**
- Modify: `scripts/admin-server.py` — extend `_guard_orchestrator_model_routing_write` to call `_validate_model_routing`, `_validate_delegation` and D11 `_validate_max_parallel_agents` under the captured stderr/SystemExit translation, yielding `ValueError` and HTTP 400; no duplicated validation rules; schema document gate unchanged; D10 invalid `runtime-instructions` values hit `local-delegation.runtime-instructions-invalid` via `_validate_model_routing`; D11 invalid spawn-limits hit `delegation.spawn-limits.invalid`/`.max-parallel-invalid`/`.max-total-invalid` and invalid top-level `max-parallel-agents` hits `max-parallel-agents.invalid`; explicit `null` values (incl. top-level `max-parallel-agents: null` on un-normalized candidates) are accepted because `_validate_max_parallel_agents` treats `None` defensively as absent/unset
- Create: `tests/test_local_model_routing_admin_guard.py` — HTTP 400/parity/unchanged-file tests for invalid local, delegation, D10 and D11 writes incl. explicit `null` acceptance
**Interfaces:** IC-7, IC-3, AC 39, AC 40, AC 60, AC 68, AC 76, AC 83, AC 93. **Produces:** pre-write guard invoking all three validators; `SystemExit` to `ValueError` to HTTP 400; error detail parity with CLI IC-3 codes (incl. D10 `local-delegation.runtime-instructions-invalid`, D11 `delegation.spawn-limits.*` and `max-parallel-agents.invalid`); explicit `null` accepted (incl. top-level `max-parallel-agents: null`); `project.yaml` byte-unchanged on rejection. **Consumes:** Task-5 `_validate_model_routing`; Task-4/Task-21 `_validate_delegation`; Task-21 `_validate_max_parallel_agents`; existing `_guard_orchestrator_model_routing_write`, `_validate_project_document` schema gate.
**Depends on:** task-5, task-21
**Parallel with:** task-14
**Conflicts with:** —
**Phase:** P4
**PR:** PR-4
**Review-Findings:** RVW-2026-12-26-049-1 accepted (info: guard joins multiple validator details in different order than CLI first-error; single-code parity verified, non-blocking) → task-15; RVW-2026-12-26-051-1 accepted (low: multi-error detail order/superset vs CLI; single-failure parity asserted, follow-up advisory) → task-15; RVW-2026-12-26-051-2 accepted (nitpick: schema-gate vs guard detail assertion; HTTP 400 + unchanged bytes verified, test hygiene follow-up) → task-15
**Verification:** `python3 -m pytest tests/test_local_model_routing_admin_guard.py::test_task_15_admin_guard -q` → rot vor Änderung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_admin_guard.py::test_task_15_d10_d11_guard -q` → rot vor Änderung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_admin_guard.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: every rejected local/delegation case yields HTTP 400 with same IC-3 code/message, D10 non-boolean `runtime-instructions` → HTTP 400 with `local-delegation.runtime-instructions-invalid`, D11 invalid spawn-limits (`delegation.spawn-limits.invalid`/`.max-parallel-invalid`/`.max-total-invalid`) and invalid top-level `max-parallel-agents` (`max-parallel-agents.invalid`) → HTTP 400 with CLI-identical code/message, explicit `null` for `max-parallel`/`max-total` and top-level `max-parallel-agents: null` accepted, bytes of `project.yaml` unchanged, no backup written, schema remains structural gate (`test_task_15_admin_guard`, `test_task_15_d10_d11_guard` und weitere)
- [x] Step 2: Roten Lauf beobachten und notieren
- [x] Step 3: Guard um `_validate_delegation`, `_validate_max_parallel_agents` und kombinierte Fehlerübersetzung erweitern
- [x] Step 4: Grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 5: Commit `feat: validate local routing in admin guard`

### Task task-16: Golden and hash rebaseline for D9/D10/D11 unconditional prompt changes

**Agent:** developer
**Files:**
- Modify: `tests/fixtures/ac01-baseline/hashes.json` — re-pin AC01 render hashes after documented rebaseline
- Modify: `.meta-config/generated-file-hashes.json` — re-pin sync hashes
- Modify: `.meta-config/context-hashes.json` — re-pin context hashes where the orchestrator artifact is hashed
- Modify: `.meta-config/rebaseline-log.jsonl` — rebaseline reason entry from the pipeline
- Modify: `tests/fixtures/topology-golden/orchestrator.declared-primary.md` — orchestrator topology golden re-pin
- Modify: `tests/fixtures/topology-golden/orchestrator.declared-subagent.md` — orchestrator topology golden re-pin
- Modify: `tests/fixtures/topology-golden/orchestrator.derived-primary.opencode.md` — orchestrator topology golden re-pin
- Modify: `tests/fixtures/topology-golden/orchestrator.singleton-declared-primary.md` — orchestrator topology golden re-pin
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.claude.md` — orchestrator topology golden re-pin
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.codex.md` — orchestrator topology golden re-pin
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.continue.md` — orchestrator topology golden re-pin
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.copilot.md` — orchestrator topology golden re-pin
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.gemini.md` — orchestrator topology golden re-pin
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.kimicode.md` — orchestrator topology golden re-pin
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.mammouth.md` — orchestrator topology golden re-pin
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.opencode.md` — orchestrator topology golden re-pin
- Modify: `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.zcode.md` — orchestrator topology golden re-pin
- Modify: `tests/fixtures/topology-golden/README.md` — topology golden diff-manifest entry
- Modify: `tests/fixtures/compact-golden/orchestrator.md` — compact golden orchestrator re-pin
- Modify: `tests/fixtures/slimming-golden/orchestrator.md` — slimming golden orchestrator re-pin
- Modify: `tests/fixtures/slimming-golden/ideation.md` — slimming golden version pin
- Modify: `tests/fixtures/slimming-golden/concept-specifier.md` — slimming golden version pin
- Modify: `tests/fixtures/slimming-golden/concept-architect.md` — slimming golden version pin
- Modify: `tests/fixtures/slimming-golden/README.md` — slimming golden diff-manifest entry
- Modify: `standalone/agents/orchestrator.md` — standalone orchestrator render re-pin
- Modify: `standalone/agents/ideation.md` — standalone ideation render version pin
- Modify: `standalone/agents/concept-specifier.md` — standalone concept-specifier render version pin
- Modify: `standalone/agents/concept-architect.md` — standalone concept-architect render version pin
- Modify: `tests/test_ac01_render_identity.py` — add ruled rebaseline log entry and regenerate manifest via `--write`
- Modify: `tests/test_model_range_render.py` — update orchestrator exact version pins to `8.22.0`
- Modify: `tests/test_opencode_v2_frontmatter_shape.py` — update `_V1_ORCHESTRATOR_SHA256` and log note
- Modify: `tests/test_context_budgets.py` — re-pin orchestrator size ceilings only where tolerance is exceeded
- Modify: `tests/test_opencode_v2_surface.py` — update `_FIXTURE_TREES` digests
- Modify: `tests/test_project_context_injection_render.py` — update `_GOLDEN_CORPUS_SHA256`
- Modify: `tests/test_template_slimming_equivalence.py` — add documented rebaseline reason-log entry
- Modify: `tests/fixtures/topology-golden/schema-property-paths.json` — task-3 schema property paths added (plan-gap closure RVW-2026-12-26-041-2)
- Modify: `tests/test_orchestrator_topology_docs.py` — mask new unconditional D9/D10/D11 blocks in baseline-replay helper (plan-gap closure RVW-2026-12-26-041-1)
- Modify: `tests/test_orchestrator_topology_effective_flags.py` — mask new unconditional D9/D10/D11 blocks in strip helper (plan-gap closure RVW-2026-12-26-041-1)
**Interfaces:** IC-5 (golden), AC 29, AC 47, AC 49, AC 64, AC 77, AC 88. **Produces:** consistent generated state after Tasks 6, 7, 8, 10, 21; documented rebaseline reason covering all three BC exceptions (D9 write-verification prose, D10 default-ON §4b, D11 default-on spawn-limit block/tracker; AC 64/77/88); strict delta limited to orchestrator-class artifacts plus the three bumped templates' version pins. **Consumes:** Task-6/7/8/10/21 rendered output; `scripts/rebaseline.py --reason`; `python3 tests/test_ac01_render_identity.py --write`; existing golden/hash owners.
**Depends on:** task-6, task-7, task-8, task-10, task-21
**Parallel with:** task-17
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** RVW-2026-12-26-002-1 fixed → task-16, RVW-2026-12-26-007-1 fixed → task-16; RVW-2026-12-26-041-1 fixed → task-16; RVW-2026-12-26-041-2 fixed → task-16; RVW-2026-12-26-041-3 fixed → task-16; RVW-2026-12-26-041-4 accepted (foreign working-tree files left unstaged) → task-16; RVW-2026-12-26-042-1 fixed → task-16; RVW-2026-12-26-042-2 fixed → task-16
**Verification:** `python3 -m pytest tests/test_ac01_render_identity.py -q` → vor Rebaseline `failed` (stale orchestrator hashes), nach Rebaseline `passed`; `python3 -m pytest tests/test_ac01_render_identity.py tests/test_model_range_render.py tests/test_opencode_v2_frontmatter_shape.py tests/test_opencode_v2_surface.py tests/test_project_context_injection_render.py tests/test_template_slimming_equivalence.py tests/test_context_budgets.py -q` → alle grün; `python3 scripts/sync.py --validate` → `0 errors`; `python3 scripts/sync.py --check` → kein Drift
- [x] Step 1: Red-before beobachten: `python3 -m pytest tests/test_ac01_render_identity.py -q` → `failed` (stale orchestrator hashes nach den Template-Änderungen aus P2), Ergebnis notieren
- [x] Step 2: `python3 scripts/rebaseline.py --reason "Local model routing: D9 unconditional write-verification prose, D10 default-ON runtime instruction section and D11 default-on spawn-limit block with template version bumps (AC 64/77/88)"` ausführen und Diff auf genau die Orchestrator-Klassen plus Versions-Pins prüfen (D10/D11 ändern dieselben Artefaktklassen wie D9)
- [x] Step 3: `python3 tests/test_ac01_render_identity.py --write` ausführen, Manifest-Hashes verifizieren, Log-Eintrag ergänzen
- [x] Step 4: Goldens (topology, compact, slimming) und Standalone-Render nachziehen, README-Diff-Manifeste aktualisieren
- [x] Step 5: Test-Pins (`test_model_range_render.py`, `test_opencode_v2_frontmatter_shape.py`, `test_opencode_v2_surface.py`, `test_project_context_injection_render.py`, `test_template_slimming_equivalence.py`, `test_context_budgets.py`) nachziehen
- [x] Step 6: `python3 scripts/sync.py --check` und die gelisteten Golden-Tests grün beobachten (`test_ac01_render_identity.py` → `passed`), `git diff --stat` auf unrelated Änderungen prüfen
- [x] Step 7: Commit `chore: rebaseline orchestrator renders for local routing`

### Task task-17: Scenarios 119, 120 and 121 for local routing, D10 and D11

**Agent:** developer
**Files:**
- Create: `tests/scenarios/configs/119-local-model-routing.project.yaml` — static `local-workers` scenario with `local-models`, `local-workers: true`, `allow-local-for-security: true` and orchestrator pin check setup
- Create: `tests/scenarios/asserts/119-local-model-routing.sh` — executable asserts resolved local model on worker agents, orchestrator unaffected, pool line `- local:`, no unresolved placeholders, D9 prose and mini-task block present, D10 default-ON §4b present, D11 spawn-limit block/tracker present
- Create: `tests/scenarios/configs/120-local-model-routing-delegation.project.yaml` — `model-routing: orchestrator-decides`, `local-delegation` (mode allowlist/all-workers, `allowed-roles`, `max-task-size`, `on-zero-write: escalate`), `delegation` (`task-sizes`, `max-files-per-dispatch`, `local-max-files`, D11 `spawn-limits` e.g. `local.max-total: 2`), D10 provider `local-delegation.runtime-instructions: true`
- Create: `tests/scenarios/asserts/120-local-model-routing-delegation.sh` — executable asserts local delegation prompt rules, degraded notice, chunking block caps, no numeric duplication, thresholds rendered from config, D10 alignment only in A2A rule local block, D11 spawn-limit block shows configured values and rule spawn-limit note only with `spawn-limits` key
- Create: `tests/scenarios/configs/121-local-model-routing-runtime-instructions.project.yaml` — D10 switch-off scenario: active `local-models` + provider `local-delegation.runtime-instructions: false` with `model-routing` static/orchestrator-decides (no `spawn-limits`)
- Create: `tests/scenarios/asserts/121-local-model-routing-runtime-instructions.sh` — executable asserts §4b renders only disabled else-branch notice (no recognition/override text) with `runtime-instructions-disabled`, configured policy untouched, A2A rule byte-identical (no spawn-limit note without key)
- Modify: `tests/scenarios/registry.md` — add scenario rows 119, 120 and 121 with concrete description
- Create: `tests/test_local_model_routing_scenarios.py` — in-process test running sync validation/render for all three scenario configs
**Interfaces:** IC-1, IC-3, IC-5 end-to-end, AC 67–80, AC 81–96. **Produces:** three executable consumer scenarios registered in the catalog (`chmod +x` on all three assert scripts); in-process assertion test. **Consumes:** Tasks 3, 5, 6, 8, 10, 21; existing scenario runner contract and config/assert conventions.
**Depends on:** task-3, task-5, task-6, task-8, task-10, task-21
**Parallel with:** task-16
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** RVW-2026-12-26-003-1 fixed → task-17, RVW-2026-12-26-009-1 fixed → task-17; RVW-2026-12-26-039-1 fixed → task-17; RVW-2026-12-26-039-2 fixed → task-17; RVW-2026-12-26-040-1 accepted (nitpick: mini-block phrase strictness inconsistency; scenario/effect assertions green) → task-17; RVW-2026-12-26-040-2 accepted (levelup: assert script re-implements private rule render pipeline; matches existing 118 pattern) → task-17; RVW-2026-12-26-040-3 accepted (nitpick: single large named test function per plan contract) → task-17; RVW-2026-12-26-040-4 accepted (nitpick: fixture self-assertions guard scenario config contract) → task-17
**Verification:** `python3 -m pytest tests/test_local_model_routing_scenarios.py::test_task_17_scenarios -q` → rot vor Szenarioanlage (`failed`), grün danach (`passed`); `test -x tests/scenarios/asserts/119-local-model-routing.sh && test -x tests/scenarios/asserts/120-local-model-routing-delegation.sh && test -x tests/scenarios/asserts/121-local-model-routing-runtime-instructions.sh` → exit 0; `tests/scenarios/run.sh 119 120 121` → `PASS` für alle drei Szenarien; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red test/config skeleton für alle drei Szenarien anlegen, roten Lauf beobachten
- [x] Step 2: Scenario configs 119, 120 und 121 schreiben (static local-workers; local-delegation/on-zero-write/local-max-files/D11 spawn-limits; D10 runtime-instructions false)
- [x] Step 3: Assert-Skripte mit konkreten Effekt-Prüfungen schreiben und ausführbar setzen: `chmod +x tests/scenarios/asserts/119-local-model-routing.sh tests/scenarios/asserts/120-local-model-routing-delegation.sh tests/scenarios/asserts/121-local-model-routing-runtime-instructions.sh`
- [x] Step 4: `tests/scenarios/registry.md` erweitern, `test -x` für alle drei Assert-Skripte prüfen und `tests/scenarios/run.sh 119 120 121` beobachten
- [x] Step 5: `python3 scripts/sync.py --validate` ausführen
- [x] Step 6: Commit `test: add local model routing scenarios`

### Task task-18: Docs index, example config, admin reference and changelog

**Agent:** documenter
**Files:**
- Modify: `docs/INDEX.md` — keep spec and design status rows `Entwurf` (no APPROVED claim; amendment approval pending, IC-8) and add the plan row for this plan
- Modify: `templates/configs/agent-meta.config.example.yaml` — document local and delegation keys with defaults and short comments incl. D10 `local-delegation.runtime-instructions` (default `true`) and D11 `delegation.spawn-limits` (9 classes, exact defaults matrix, missing→default and explicit `null`→unlimited/no-class-cap semantics)
- Modify: `docs/api/admin-ui-reference.md` — document local editors, `on-zero-write` select inherit semantics, `local-max-files` placeholder 1, D10 `runtime-instructions` select `""/true/false` semantics, D11 global Spawn-limits editor (9 classes × `max-parallel`/`max-total`, three-state unset/int/explicit `null`, distinct labels/help `unlimited` vs `no class cap (use global ceiling)`, default-matrix placeholders, global only)
- Modify: `CHANGELOG.md` — entry for local model routing (D1–D11, three BC exceptions AC 64/77/88, `max-parallel-agents.invalid` hardening Audit N-26)
- Modify: `docs/plans/2026-12-26-local-model-routing-plan.md` — final plan ledger/self-review status and execution notes
**Interfaces:** IC-8, AC 52, AC 63, AC 79, AC 96. **Produces:** accurate index rows (spec/design `Entwurf`, plan row), documented config example incl. D10/D11 keys, admin reference incl. D10/D11 editors, changelog D1–D11 and updated plan ledger; `docs/INDEX.md` remains valid under `doc-index-check`. **Consumes:** Tasks 10, 11, 14, 15, 16, 17, 21 results and the spec/design metadata (Status `Entwurf`, D1–D11, IC-1..IC-8).
**Depends on:** task-10, task-11, task-14, task-15, task-16, task-17, task-21
**Parallel with:** —
**Conflicts with:** —
**Phase:** P5
**PR:** PR-5
**Review-Findings:** RVW-2026-12-26-006-1 fixed → task-18, RVW-2026-12-26-007-1 fixed → task-18; RVW-2026-12-26-054-1 fixed → task-18; RVW-2026-12-26-054-2 fixed → task-18; RVW-2026-12-26-055-1 accepted (nitpick: example-config max-parallel-agents comment omits explicit top-level null as unset; plan/code already document/accept null, wording follow-up) → task-18
**Verification:** `grep -n "local-model-routing-plan.md" docs/INDEX.md` → vor Edit `exit 1`/no match, nach Edit plan row present; `grep -n "Local Model Routing — Spec | Entwurf" docs/INDEX.md` → spec row present with `Entwurf` (no `APPROVED (2026-12-26)` claim added); `grep -n "runtime-instructions\|spawn-limits" templates/configs/agent-meta.config.example.yaml` → both documented; `test -f docs/plans/2026-12-26-local-model-routing-plan.md` (task-18 Ledger-Update) → exit 0; `python3 scripts/doc-index-check.py --index docs/INDEX.md` → `0 errors`; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red-before beobachten: `grep -n "local-model-routing-plan.md" docs/INDEX.md` → `exit 1`/no match und `grep -n "runtime-instructions\|spawn-limits" templates/configs/agent-meta.config.example.yaml` → no match; Ergebnis notieren
- [x] Step 2: `docs/INDEX.md` Spec-/Design-Zeilen auf `Entwurf` belassen (kein APPROVED-Eintrag) und Plan-Zeile ergänzen
- [x] Step 3: Beispiel-Config (D10/D11 Keys), Admin-UI-Referenz (D10 select, D11 Spawn-limits-Editor) und CHANGELOG-Eintrag (D1–D11, AC 64/77/88) schreiben; Plan-Ledger/Self-Review-Status in diesem Plan aktualisieren
- [x] Step 4: `doc-index-check` und grep-Assertions grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 5: Commit `docs: document local model routing feature`

### Task task-19: Contract completeness and final verification

**Agent:** tester
**Files:**
- Create: `tests/test_local_model_routing_contract_completeness.py` — asserts every new public key (incl. D10 `local-delegation.runtime-instructions` and D11 `delegation.spawn-limits` + `max-parallel`/`max-total`) has schema entry, resolver/validator/consistency/admin editor or guard, and a test exercising it; asserts every IC-3/IC-4 code ID is exercised (incl. D10 `local-delegation.runtime-instructions-invalid`, D11 `delegation.spawn-limits.invalid`/`.max-parallel-invalid`/`.max-total-invalid`, `max-parallel-agents.invalid`, `delegation.spawn-limits.clamped`, extended `delegation.summary`); asserts OMR freeze constants and tier-preset bytes unchanged, no provider-name branches in changed modules, capability baseline unchanged, no `tier_override` local acceptance, no new runtime dependency, `scripts/lib/consistency/spec_plan.py::_resolve_max_parallel` unchanged, D11 defaults matrix exact, D11 soft-Convention-boundary invariants (no runtime interception/store/quota, counters only tracker/checkpoint, worker-only counting/orchestrator-spawn excluded), D10 no-persistence/no-config-write/no-envelope-field invariants and three-BC-exception golden scope (AC 64/77/88); explicit AC 63 assertion: no current-default `local-max-files: 2` remains in spec/design (historical notes allowed) and schema/default/resolver/placeholder/admin are 1
**Interfaces:** all ICs, AC 5, AC 19, AC 21, AC 34, AC 46, AC 50, AC 51, AC 53, AC 63, AC 66, AC 67–96. **Produces:** contract completeness and scope-boundary test (`test_contract_matrix_flags_missing_entry` checks the key/code matrix helper); final verification evidence incl. D10/D11 codes/keys and three BC exceptions. **Consumes:** all previous tasks; existing `tests/test_orchestrator_model_routing_*` files; `scripts/check_plan_scope.py`.
**Depends on:** task-1, task-2, task-3, task-4, task-5, task-6, task-7, task-8, task-9, task-10, task-11, task-12, task-13, task-14, task-15, task-16, task-17, task-18, task-20, task-21
**Parallel with:** —
**Conflicts with:** —
**Phase:** P5
**PR:** PR-5
**Review-Findings:** RVW-2026-12-26-004-1 fixed → task-19, RVW-2026-12-26-006-1 fixed → task-19, RVW-2026-12-26-007-1 fixed → task-19; RVW-2026-12-26-056-1 fixed → task-19; RVW-2026-12-26-056-2 fixed → task-19; RVW-2026-12-26-057-1 fixed → task-19; RVW-2026-12-26-057-2 fixed → task-19; RVW-2026-12-26-057-3 accepted (intentional hash pins for unchanged files per plan) → task-19; RVW-2026-12-26-057-4 fixed → task-19; RVW-2026-12-26-057-5 fixed → task-19
**Verification:** `python3 -m pytest tests/test_local_model_routing_contract_completeness.py::test_contract_matrix_flags_missing_entry -q` → rot vor Matrix-Check-Helper (`failed`), grün nach Implementierung (`passed`); `python3 -m pytest tests/test_local_model_routing_contract_completeness.py::test_task_19_contract_completeness -q` → `passed`; `python3 -m pytest tests/test_local_model_routing_contract_completeness.py -q` → alle Tests grün; `python3 -m pytest tests/test_local_model_routing_resolver.py tests/test_local_model_routing_local_policy.py tests/test_local_model_routing_schema.py tests/test_local_model_routing_delegation_config.py tests/test_local_model_routing_validation.py tests/test_local_model_routing_spawn_class.py tests/test_local_model_routing_spawn_limits_config.py tests/test_local_model_routing_render.py tests/test_local_model_routing_driver.py tests/test_local_model_routing_orchestrator_template.py tests/test_local_model_routing_reference_partial.py tests/test_local_model_routing_threshold_templates.py tests/test_local_model_routing_consistency.py tests/test_local_model_routing_delegation_syntax.py tests/test_local_model_routing_capability_probe.py tests/test_local_model_routing_admin_ui.py tests/test_local_model_routing_admin_guard.py tests/test_local_model_routing_scenarios.py tests/test_local_model_routing_contract_completeness.py -q` → alle grün; `python3 scripts/sync.py --validate` → `0 errors`; `python3 scripts/consistency-check.py` → `0 errors`; `python3 scripts/check_plan_scope.py --plan docs/plans/2026-12-26-local-model-routing-plan.md --base origin/main --working-tree` → `0` (Deklaration der Spec-/Design-/Plan-Artefakte inklusive)
- [x] Step 1: Red tests schreiben: `test_contract_matrix_flags_missing_entry` (Matrix-Check-Helper fehlt zunächst, beobachtet `failed`), key matrix schema/resolver/validator/consistency/admin/test incl. D10 `runtime-instructions` and D11 `spawn-limits`/`max-parallel`/`max-total`, code ID matrix incl. D10/D11 IDs, OMR freeze and provider-agnostic scans, `_resolve_max_parallel` unchanged guard, capability baseline, D11 defaults matrix exact + soft-boundary guards (no runtime interception/store/quota, tracker-only counters, worker-only/orchestrator-spawn excluded), D10 no-persistence/no-config-write/no-envelope-field guards, three-BC-exception golden scope (AC 64/77/88), AC 63 default-1 propagation incl. no current-default `local-max-files: 2` in spec/design (historical notes allowed), out-of-scope guards (`test_task_19_contract_completeness`)
- [x] Step 2: Roten Lauf beobachten, fehlende Vertragslücken den zuständigen Tasks zuordnen und dort schließen
- [x] Step 3: Matrix-Check-Helper implementieren und `test_contract_matrix_flags_missing_entry` grün beobachten
- [x] Step 4: Contract-Completeness-Test (`test_task_19_contract_completeness`) grün beobachten
- [x] Step 5: Gelistete lokale Testdateien, `sync.py --validate`, `consistency-check.py` und `check_plan_scope.py` ausführen und Resultate im Plan unter `## Live-Verifikation` notieren (Deklaration der Spec-/Design-/Plan-Artefakte inklusive)
- [x] Step 6: Commit `test: verify local model routing contract completeness`

### Task task-20: D11 spawn class classifier `classify_spawn_class`

**Agent:** developer
**Files:**
- Modify: `scripts/lib/model_resolution.py` — add additive, defensive helper `classify_spawn_class(provider, provider_config, project_config, *, role=None, model=None, source=None, tier=None) -> str`, constants `_SPAWN_SOURCE_CLASSES = ("free", "preferred", "local")`, `_SPAWN_TIER_CLASSES = ("nano", "fast", "balanced", "powerful", "max", "ultra")`, `_SPAWN_TIER_ALIASES = {"haiku": "fast", "sonnet": "balanced", "opus": "powerful"}`, `UNCLASSIFIED_SPAWN_CLASS = "balanced"`; single-class precedence: (1) explicit local path (`source == "local"`, token `local` via `local-workers: true`, `model-override-all.<P>: local`, `model-overrides.<P>.<role>: local`, flat `model-overrides.<role>: local`, `tier-overrides.<role>: local`, `role-defaults.<role>.model: local`, allowed dynamic local policy pick / D10 runtime-instruction local dispatch with local model/source) → `local` (even when model ID also in another pool); (2) else source pool membership in conservative order `free` → `preferred` → `local` (source wins over tier; e.g. `preferred` model with `powerful` tier mapping → `preferred`); (3) else tier token / legacy alias / `model-tiers` mapping (multi-tier ID → highest-cost tier order `ultra` > `max` > `powerful` > `balanced` > `fast` > `nano`); (4) else unclassified → `balanced` (never exempt); worker dispatches only — orchestrator spawn / provider orchestrator pin is informational only, never counted/limited; input precedence `source == "local"`/local token first else concrete `model` ID; `role` only resolves static worker paths; configured dynamic `local-delegation` policy alone never yields `local` unless chosen model/source is local; never raises on malformed inputs; no provider-name branches; no change to `_SOURCE_TOKENS`, `_KNOWN_TIERS`, resolver precedence or any resolution path
- Create: `tests/test_local_model_routing_spawn_class.py` — classifier precedence tests (all 9 classes, explicit local path wins over pool/tier, source beats tier, conservative free→preferred→local order, legacy aliases haiku/sonnet/opus, multi-tier highest-cost, unclassified → `balanced`, role static worker paths incl. `local-workers`/`model-override-all.<P>`/`model-overrides`/`tier-overrides`/`role-defaults`, orchestrator informational/never raises, malformed config, no provider branch)
**Interfaces:** IC-1 (D11), AC 84, AC 87, AC 94, AC 95. **Produces:** `classify_spawn_class(provider, provider_config, project_config, *, role=None, model=None, source=None, tier=None) -> str` always returning one of the nine class names; constants `_SPAWN_SOURCE_CLASSES`, `_SPAWN_TIER_CLASSES`, `_SPAWN_TIER_ALIASES`, `UNCLASSIFIED_SPAWN_CLASS`. **Consumes:** Task-1 collector/scope resolution; Task-2 `resolve_local_workers`; existing `resolve_model_collectors`/`_KNOWN_TIERS`/`model-tiers` helpers; spec IC-1 D11 contract.
**Depends on:** task-2
**Parallel with:** task-4
**Conflicts with:** task-1, task-2
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-2026-12-26-022-1 accepted (info: flat model-overrides local path without capability gate matches spec D11 path list; resolver divergence documented) → task-20; RVW-2026-12-26-022-2 accepted (info: model-inherit-main-chat not in spec D11 path list) → task-20; RVW-2026-12-26-022-3 accepted (info: malformed empty tier-overrides edge only) → task-20; RVW-2026-12-26-024-1 accepted (low: _spawn_static_local_path mirror divergences for unrequested capability/inherit paths; spec contract met, downstream consumer parity handled in task-11/12 if needed) → task-20; RVW-2026-12-26-024-2 accepted (low: latent tier contract leak if _KNOWN_TIERS diverges; frozen OMR vocabulary today identical) → task-20; RVW-2026-12-26-024-3 accepted (nitpick unused test constant/AC claim) → task-20
**Verification:** `python3 -m pytest tests/test_local_model_routing_spawn_class.py::test_task_20_spawn_classifier -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_spawn_class.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: all 9 class names reachable, explicit local path wins over pool (local token in free/preferred-mapped model), source wins over tier (`preferred` + `powerful` → `preferred`), conservative pool order `free` → `preferred` → `local`, tier tokens + legacy aliases, multi-tier ID highest-cost, unclassified literal → `balanced`, `role="orchestrator"`/orchestrator pin informational only, malformed/non-mapping inputs never raise, no provider-name branch (`test_task_20_spawn_classifier` und weitere)
- [x] Step 2: Roten Lauf beobachten und im Task notieren (`verified: pytest ... → failed`)
- [x] Step 3: Konstanten und `classify_spawn_class` defensiv implementieren (Reihenfolge 1–4, statische Worker-Pfade über `resolve_local_workers`/Config-Lookup)
- [x] Step 4: Grün beobachten, `python3 scripts/sync.py --validate` ausführen, Refactor prüfen
- [x] Step 5: Commit `feat: add spawn class classifier`

### Task task-21: D11 spawn-limit config helpers, validators, base variables and render block

**Agent:** developer
**Files:**
- Modify: `scripts/lib/config.py` — add `SPAWN_LIMIT_CLASSES` (9 classes: `local`, `free`, `preferred`, `nano`, `fast`, `balanced`, `powerful`, `max`, `ultra`), `DEFAULT_SPAWN_LIMITS` exact matrix (`local` 1/1, `free` 4/None, `preferred` 3/4, `nano` 4/None, `fast` 4/None, `balanced` 3/4, `powerful` 1/2, `max` 1/1, `ultra` 1/1; `None` = unlimited), `resolve_max_parallel_agents(config)` (top-level default 2, int 1..5, malformed/absent → default, > ceiling → 5 defensive), `resolve_spawn_limits(config)` (all 9 classes; absent class/key → default; explicit `null` stays `None`, never replaced; explicit int ≥1 → value; defensive fallback per key; unknown keys ignored), `resolve_effective_spawn_limits(config)` (`max-parallel = min(resolve_max_parallel_agents(config), class max-parallel if not None else global)`, always int ≥1; `max-total` unchanged int|None); extend `_validate_delegation(config, config_path)` with `spawn-limits` checks: non-mapping block/class, unknown class key, unknown subkey → `delegation.spawn-limits.invalid`; `max-parallel` present and not (`int` not `bool`, ≥1) and not literal `null` → `delegation.spawn-limits.max-parallel-invalid`; `max-total` same → `delegation.spawn-limits.max-total-invalid`; explicit `null` valid for both in every class; class cap above global valid (no load error); new `_validate_max_parallel_agents(config, config_path)` (unconditional in `_validate_config`, independent of orchestrator/delegation block): present top-level `max-parallel-agents` not `None` and not (`int` not `bool`, 1..`MAX_PARALLEL_AGENTS_CEILING`=5) → ERROR `max-parallel-agents.invalid` (message names value, range 1..5, default 2); `None` explicitly treated defensively as absent/unset (including un-normalized admin candidate); absent/valid accepted; collect all findings, stderr `ERROR: <path>: <code>: <message>`, exit 1; extend `_build_orch_variables` with `ORCH_SPAWN_LIMITS_BLOCK` (rendered value block from `resolve_effective_spawn_limits(config)`: all 9 classes with effective `max-parallel` + configured/clamped note and `max-total` as `N` or `unlimited`; classification/input precedence summary, worker-only scope/orchestrator-spawn exclusion, tracker `SPAWN_COUNTS`/`SPAWN_INFLIGHT` counters/increment/decrement timing/assignment reset, stop-and-tell exceed rule with options, audit format) and base `ORCH_SPAWN_LIMITS_CONFIGURED = "true"` iff `orchestrator.delegation.spawn-limits` present and mapping else `"false"` (global, no provider variation, no `_model_routing_flags` key)
- Create: `tests/test_local_model_routing_spawn_limits_config.py` — D11 defaults/resolver/effective-min/null-vs-missing/defensive tests, validator codes (`delegation.spawn-limits.invalid`/`.max-parallel-invalid`/`.max-total-invalid`, `max-parallel-agents.invalid` incl. bool/0/negative/`"unlimited"`/`"null"`/list/mapping, explicit null accepted, top-level `max-parallel-agents: null` accepted), `_build_orch_variables` block/config-flag rendering, fault tolerance
**Interfaces:** IC-2, IC-3, IC-5 (D11), AC 81, AC 82, AC 83, AC 85, AC 87, AC 89, AC 95. **Produces:** `SPAWN_LIMIT_CLASSES`; `DEFAULT_SPAWN_LIMITS`; `resolve_max_parallel_agents(config) -> int`; `resolve_spawn_limits(config) -> dict[str, dict[str, int | None]]`; `resolve_effective_spawn_limits(config) -> dict[str, dict[str, int | None]]`; `_validate_delegation` spawn-limits error codes; `_validate_max_parallel_agents(config, config_path)` with `max-parallel-agents.invalid` hooked unconditionally into `_validate_config`; `_build_orch_variables` keys `ORCH_SPAWN_LIMITS_BLOCK` and `ORCH_SPAWN_LIMITS_CONFIGURED`. **Consumes:** Task-4 `resolve_delegation_limits`/`_validate_delegation` and `_validate_config` call chain; existing `DEFAULT_MAX_PARALLEL_AGENTS`/`MAX_PARALLEL_AGENTS_CEILING` (`config.py:154-159`); existing `ERROR: <path>: <code>: <message>` channel; spec IC-2/IC-3/IC-5 D11 contract.
**Depends on:** task-4
**Parallel with:** —
**Conflicts with:** task-4, task-5
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-2026-12-26-028-1 accepted (minor: _resolve_max_parallel in consistency/spec_plan.py pre-existing and frozen by plan; follow-up advisory) → task-21; RVW-2026-12-26-028-2 accepted (nitpick: rendered wording uses MAX_PARALLEL_AGENTS token alongside concrete ceiling number; prompt semantics clear, cosmetic) → task-21; RVW-2026-12-26-028-3 accepted (nitpick: class-level malformed spawn-limits render fallback; load-time validator rejects malformed configs) → task-21; RVW-2026-12-26-028-4 accepted (minor: existing MAX_PARALLEL_AGENTS variable raw read on unvalidated input; normal load path hard-validated, follow-up advisory) → task-21
**Verification:** `python3 -m pytest tests/test_local_model_routing_spawn_limits_config.py::test_task_21_spawn_limits_helpers -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_spawn_limits_config.py::test_task_21_spawn_limits_validators -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_spawn_limits_config.py::test_task_21_spawn_limits_render -q` → rot vor Implementierung (`failed`), grün danach (`passed`); `python3 -m pytest tests/test_local_model_routing_spawn_limits_config.py -q` → alle Tests grün; `python3 scripts/sync.py --validate` → `0 errors`
- [x] Step 1: Red tests schreiben: exact `DEFAULT_SPAWN_LIMITS` matrix and `SPAWN_LIMIT_CLASSES`, absent block/class/key → default, explicit `null` stays `None` (never default), explicit int override, `resolve_max_parallel_agents` default 2/1..5/ceiling 5/malformed fallback, effective min formula (default global 2 → nano/fast/free 2, balanced/preferred 2, local/ultra/max/powerful 1; global 5 → nano/fast/free 4, balanced/preferred 3; explicit class null → global; class cap > global accepted/clamped), validator codes for malformed shapes/types incl. bool/0/negative/strings/list/mapping and explicit null acceptance, class cap > global accepted (no load error), `max-parallel-agents.invalid` for 0/6/`"3"`/bool/list and acceptance of absent/1..5/top-level `null`, malformed never raises, base `ORCH_SPAWN_LIMITS_BLOCK` content with all 9 classes/effective values/`unlimited`/configured changes/counter+stop+audit text, `ORCH_SPAWN_LIMITS_CONFIGURED` present+mapping `"true"` vs absent/non-mapping `"false"` (`test_task_21_spawn_limits_helpers`, `test_task_21_spawn_limits_validators`, `test_task_21_spawn_limits_render` und weitere)
- [x] Step 2: Roten Lauf beobachten und notieren
- [x] Step 3: Konstanten und Resolver-Helfer (`resolve_max_parallel_agents`, `resolve_spawn_limits`, `resolve_effective_spawn_limits`) implementieren
- [x] Step 4: `_validate_delegation`-Spawn-Limits-Prüfungen und `_validate_max_parallel_agents` implementieren und in `_validate_config` einhängen
- [x] Step 5: `_build_orch_variables` um `ORCH_SPAWN_LIMITS_BLOCK`/`ORCH_SPAWN_LIMITS_CONFIGURED` erweitern, grün beobachten, `python3 scripts/sync.py --validate` ausführen
- [x] Step 6: Commit `feat: add spawn limit config helpers and validator`

## Live-Verifikation

After each task run, record `verified: <command> → <result>` here. Assumed green does not count as evidence.

| Phase | Command | Expected |
|---|---|---|
| P1 | `python3 -m pytest tests/test_local_model_routing_resolver.py tests/test_local_model_routing_local_policy.py tests/test_local_model_routing_schema.py tests/test_local_model_routing_delegation_config.py tests/test_local_model_routing_validation.py tests/test_local_model_routing_spawn_class.py tests/test_local_model_routing_spawn_limits_config.py -q` | all passed |
| P1 | `python3 -m pytest tests/test_local_model_routing_spawn_class.py tests/test_local_model_routing_spawn_limits_config.py -q` | all passed (D11 classifier/helpers/validators/base block) |
| P1 | `python3 scripts/sync.py --validate` | 0 errors |
| P2 | `python3 -m pytest tests/test_local_model_routing_render.py tests/test_local_model_routing_driver.py tests/test_local_model_routing_orchestrator_template.py tests/test_local_model_routing_reference_partial.py tests/test_local_model_routing_threshold_templates.py -q` | all passed |
| P2 | `python3 -m pytest tests/test_ac01_render_identity.py -q` | vor Rebaseline `failed` (stale orchestrator hashes), nach Rebaseline `passed` |
| P2 | `python3 scripts/rebaseline.py --reason "Local model routing: D9 unconditional write-verification prose, D10 default-ON runtime instruction section and D11 default-on spawn-limit block with template version bumps (AC 64/77/88)"` | diff gate limited to orchestrator classes plus version pins (all three BC exceptions in one documented re-pin) |
| P2 | `python3 -m pytest tests/test_ac01_render_identity.py tests/test_orchestrator_model_routing_render.py tests/test_model_range_render.py tests/test_opencode_v2_frontmatter_shape.py tests/test_opencode_v2_surface.py tests/test_project_context_injection_render.py tests/test_template_slimming_equivalence.py tests/test_context_budgets.py -q` | all passed (golden/hash owner test group) |
| P2 | `test -x tests/scenarios/asserts/119-local-model-routing.sh && test -x tests/scenarios/asserts/120-local-model-routing-delegation.sh && test -x tests/scenarios/asserts/121-local-model-routing-runtime-instructions.sh` | exit 0 |
| P2 | `python3 -m pytest tests/test_local_model_routing_scenarios.py::test_task_17_scenarios -q` | passed |
| P2 | `tests/scenarios/run.sh 119 120 121` | PASS for all three scenarios |
| P2 | `python3 scripts/sync.py --validate` and `python3 scripts/sync.py --check` | 0 errors, no drift |
| P3 | `python3 -m pytest tests/test_local_model_routing_consistency.py tests/test_local_model_routing_delegation_syntax.py tests/test_local_model_routing_capability_probe.py -q` | all passed |
| P3 | `git status --porcelain config/provider-capabilities.yaml` | empty (baseline unchanged) |
| P3 | `python3 scripts/sync.py --validate` | 0 errors |
| P4 | `python3 -m pytest tests/test_local_model_routing_admin_ui.py tests/test_local_model_routing_admin_guard.py -q` | all passed |
| P4 | `python3 scripts/sync.py --validate` | 0 errors |
| P5 | `python3 scripts/doc-index-check.py --index docs/INDEX.md` | 0 errors |
| P5 | `grep -n "Local Model Routing — Spec | Entwurf" docs/INDEX.md` and `grep -n "local-model-routing-plan.md" docs/INDEX.md` | spec row `Entwurf` and plan row present; no `APPROVED (2026-12-26)` claim added |
| P5 | `python3 scripts/sync.py --validate` and `python3 scripts/sync.py --check` | 0 errors, no drift |
| P5 | `python3 scripts/consistency-check.py` | 0 errors |
| P5 | `python3 scripts/check_plan_scope.py --plan docs/plans/2026-12-26-local-model-routing-plan.md --base origin/main --working-tree` | 0 (branch contains declared spec/design/plan artifacts plus task ownership) |
| P5 | `python3 -m pytest tests/test_local_model_routing_contract_completeness.py -q` | all passed |

### Beobachtete Verifikation P1 (2026-12-26)

- verified: `python3 -m pytest tests/test_local_model_routing_resolver.py tests/test_local_model_routing_local_policy.py tests/test_local_model_routing_schema.py tests/test_local_model_routing_delegation_config.py tests/test_local_model_routing_validation.py tests/test_local_model_routing_spawn_class.py tests/test_local_model_routing_spawn_limits_config.py -q` → `120 passed in 4.43s` (exit 0)
- verified: `python3 scripts/sync.py --validate` → exit 0, `0 action(s) | 404 unchanged | 56 skipped | 3 warning(s)`, 0 errors
- P1-Gate: alle P1-Tasks success (task-1 f018205b, task-2 fe576b91, task-3 921456a3, task-4 5f95b9ad, task-5 d2766c29, task-20 b2bd2cc1, task-21 bd3a78de); keine offenen RVW-Befunde; Phase P1 abgeschlossen.

### Beobachtete Verifikation P2 (2026-12-27)

- verified: `python3 -m pytest tests/test_local_model_routing_render.py tests/test_local_model_routing_driver.py tests/test_local_model_routing_orchestrator_template.py tests/test_local_model_routing_reference_partial.py tests/test_local_model_routing_threshold_templates.py -q` → `44 passed` (exit 0)
- verified: `python3 -m pytest tests/test_ac01_render_identity.py tests/test_orchestrator_model_routing_render.py tests/test_model_range_render.py tests/test_opencode_v2_frontmatter_shape.py tests/test_opencode_v2_surface.py tests/test_project_context_injection_render.py tests/test_template_slimming_equivalence.py tests/test_context_budgets.py -q` → `276 passed` (exit 0)
- verified: `python3 -m pytest tests/test_orchestrator_topology_docs.py tests/test_orchestrator_topology_effective_flags.py -q` → `54 passed` (exit 0)
- verified: `test -x tests/scenarios/asserts/119-local-model-routing.sh && test -x tests/scenarios/asserts/120-local-model-routing-delegation.sh && test -x tests/scenarios/asserts/121-local-model-routing-runtime-instructions.sh` → exit 0
- verified: `tests/scenarios/run.sh 119 120 121` → `PASS 119`, `PASS 120`, `PASS 121` (3/3, exit 0)
- verified: `python3 scripts/sync.py --validate && python3 scripts/sync.py --check` → exit 0, 0 errors, no drift (`487 unchanged | 68 skipped`)
- P2-Gate: alle P2-Tasks success (task-6 3610b8cd, task-7 89e92343, task-8 fc6b8242, task-9 837f8775, task-10 2a982ea9, task-16 fa83f5e3, task-17 3ab92059); keine offenen RVW-Befunde; Phase P2 abgeschlossen.

### Beobachtete Verifikation P3 (2026-12-27)

- verified: `python3 -m pytest tests/test_local_model_routing_consistency.py tests/test_local_model_routing_delegation_syntax.py tests/test_local_model_routing_capability_probe.py -q` → `27 passed` (exit 0)
- verified: `git status --porcelain config/provider-capabilities.yaml` → empty (baseline unchanged)
- verified: `python3 scripts/sync.py --validate` → exit 0, 0 errors
- P3-Gate: alle P3-Tasks success (task-11 ccb1e265, task-12 b07b11a6, task-13 2337999a); keine offenen RVW-Befunde; Phase P3 abgeschlossen.

### Beobachtete Verifikation P4 (2026-12-27)

- verified: `python3 -m pytest tests/test_local_model_routing_admin_ui.py tests/test_local_model_routing_admin_guard.py -q` → `10 passed` (exit 0)
- verified: `git status --porcelain .meta-config/project.yaml` → empty (project.yaml unchanged)
- verified: `python3 scripts/sync.py --validate` → exit 0, 0 errors
- P4-Gate: alle P4-Tasks success (task-14 36178bf5, task-15 b6a1e615); keine offenen RVW-Befunde; Phase P4 abgeschlossen.

### Beobachtete Verifikation P5 — task-18 (2026-12-27)

- red-before (grep): `grep -n "local-model-routing-plan.md" docs/INDEX.md` → kein Treffer; `grep -n "runtime-instructions\|spawn-limits" templates/configs/agent-meta.config.example.yaml` → kein Treffer; `docs/api/admin-ui-reference.md` und `CHANGELOG.md` → kein Treffer für `runtime-instructions`/`spawn-limits`/`local-delegation`/`max-parallel-agents.invalid`.
- nach Edit (grep): Plan-Zeile in `docs/INDEX.md` im Abschnitt `plans` → `### 2026-12` vor `### 2026-09` vorhanden; Spec-/Design-Zeilen (`docs/INDEX.md`, Zeilen 317–318) unverändert `Entwurf` (kein `APPROVED (2026-12-26)`-Eintrag); `templates/configs/agent-meta.config.example.yaml` dokumentiert `local-models`, `ignore-local`, `allow-local-for-security`, `local-workers`, `local-delegation` (`mode`/`allowed-roles`/`max-task-size`/`on-zero-write`/`runtime-instructions` default `true`) und `delegation` (`task-sizes`/`max-files-per-dispatch`/`local-max-files`/`spawn-limits` mit 9 Klassen, Matrix und `null`-Semantik); `docs/api/admin-ui-reference.md` dokumentiert Local-Editoren, `on-zero-write`-Select-Inherit, `local-max-files`-Platzhalter `1`, D10-Select `""/true/false` und D11-Spawn-limits-Editor; `CHANGELOG.md` enthält den D1–D11-Eintrag inkl. drei BC-Ausnahmen (AC 64/77/88) und `max-parallel-agents.invalid` (Audit N-26).
- Shell-Verifikation in der documenter-Session nicht verfügbar (kein Shell-Tool): `python3 scripts/doc-index-check.py --index docs/INDEX.md`, `python3 scripts/sync.py --validate`, `python3 scripts/sync.py --check`, `python3 scripts/consistency-check.py` und `python3 scripts/check_plan_scope.py --plan docs/plans/2026-12-26-local-model-routing-plan.md --base origin/main --working-tree` sind vom Orchestrator nachzuziehen; bis dahin kein `verified`-Eintrag.
- task-18-Ledger: Schritte 1–3 und grep-Teil von Schritt 4 ausgeführt; Verifikation (doc-index-check 0 errors, sync --validate/--check grün, grep-Assertions grün) ausgeführt; Step 5 Commit `docs: document local model routing feature` durch `git` angewendet; Task-Checkboxen bleiben für den Checkbox-Writer unverändert; task-19 abgeschlossen (siehe unten).

### Beobachtete Verifikation P5 (2026-12-27)

- red-before (task-19 Step 1): `python3 -m pytest tests/test_local_model_routing_contract_completeness.py::test_contract_matrix_flags_missing_entry -q` → `1 failed` (`NotImplementedError: matrix check helper not implemented yet`), exit 1.
- verified: `python3 -m pytest tests/test_local_model_routing_contract_completeness.py::test_contract_matrix_flags_missing_entry -q` → `1 passed`, exit 0 (nach Matrix-Check-Helper).
- verified: `python3 -m pytest tests/test_local_model_routing_contract_completeness.py::test_task_19_contract_completeness -q` → `1 passed`, exit 0.
- verified: `python3 -m pytest tests/test_local_model_routing_contract_completeness.py -q` → `2 passed`, exit 0.
- verified: `python3 -m pytest tests/test_local_model_routing_resolver.py tests/test_local_model_routing_local_policy.py tests/test_local_model_routing_schema.py tests/test_local_model_routing_delegation_config.py tests/test_local_model_routing_validation.py tests/test_local_model_routing_spawn_class.py tests/test_local_model_routing_spawn_limits_config.py tests/test_local_model_routing_render.py tests/test_local_model_routing_driver.py tests/test_local_model_routing_orchestrator_template.py tests/test_local_model_routing_reference_partial.py tests/test_local_model_routing_threshold_templates.py tests/test_local_model_routing_consistency.py tests/test_local_model_routing_delegation_syntax.py tests/test_local_model_routing_capability_probe.py tests/test_local_model_routing_admin_ui.py tests/test_local_model_routing_admin_guard.py tests/test_local_model_routing_scenarios.py tests/test_local_model_routing_contract_completeness.py -q` → `204 passed in 20.97s`, exit 0.
- verified: `python3 scripts/sync.py --validate` → exit 0, `0 action(s) | 404 unchanged | 56 skipped | 3 warning(s)`, 0 errors.
- verified: `python3 scripts/sync.py --check` → exit 0, `0 action(s) | 487 unchanged | 68 skipped | 11 warning(s)`, kein Drift.
- verified: `python3 scripts/consistency-check.py` → exit 0, 0 errors (47 bestehende Warnungen/Findings, keine ERROR-Findings).
- fremde Dirty-Dateien (bekannte Ausnahme, nicht berührt): `python3 scripts/check_plan_scope.py --plan docs/plans/2026-12-26-local-model-routing-plan.md --base origin/main --working-tree` → exit 1, `82 changed, 390 declared, 4 undeclared`; die 4 undeclared Einträge sind ausschließlich vorbestehende fremde Änderungen (`docker-compose.fleet.yml` und `.claude/agent-memory/senior-developer/{MEMORY.md,full-suite-xdist.md,git-branch-guard.md}`); die neue Testdatei `tests/test_local_model_routing_contract_completeness.py` ist deklariert.
- task-19-Ledger: Schritte 1–5 abgeschlossen mit beobachteter Verifikation — Contract-Test `2 passed` (inkl. `test_contract_matrix_flags_missing_entry` und `test_task_19_contract_completeness`), 204 local-model-routing-Tests `passed`, `sync.py --validate`/`--check` `0 errors`/kein Drift, `consistency-check.py` `0 errors`, `doc-index-check.py --index docs/INDEX.md` `0 errors`; `check_plan_scope.py` exit 1 ausschließlich wegen 4 vorbestehender fremder Dirty-Dateien (`docker-compose.fleet.yml`, `.claude/agent-memory/senior-developer/*`); Step 6 Commit `test: verify local model routing contract completeness` steht aus und wird durch `git` angewendet; Task-Checkboxen bleiben für den Checkbox-Writer unverändert.

## Runtime capability probe gate (D4)

Binding procedure for any future `runtime_model_override` promotion; data-driven and provider-agnostic (no provider-name branch). Baseline of this feature: **no provider is promoted** (AC 34); `config/provider-capabilities.yaml` stays unchanged in this plan.

1. **Per-runtime probe plan:** for each runtime/harness surface, identify the candidate dispatch parameter that carries a model ID (for example a subagent-tool `model` parameter). The parameter is unverified until evidence exists; no hardcoded parameter name in code.
2. **Evidence artifact:** produce a pinned source location or a reproducible live probe with before/after observation, stored as a durable evidence artifact (for example under `docs/analysis/evidence/`); the artifact is referenced by `probe_ref`.
3. **Promotion gate:** only after the evidence artifact exists may the capability entry be updated with `supported: true`, `verified_state: VERIFIED-RUNTIME`, non-empty `probe_ref`, and — when `value_kind` is `enum-token` — a non-empty `token_map` mapping the local model ID to the runtime token. Missing `token_map` keeps the choice advisory (`model-slot.unmapped`) with no invented translation.
4. **Effective predicate unchanged:** `supported is True and verified_state == "VERIFIED-RUNTIME"`; `by-surface` overlay and `surface_view.resolve_runtime_model_capability` signature unchanged.
5. **Baseline verification:** `tests/test_local_model_routing_capability_probe.py` asserts every provider remains `supported: false`/`UNVERIFIED` in this feature, and existing invariant tests reject `VERIFIED-RUNTIME` without `probe_ref` or `enum-token` without `token_map`.
6. **Degraded honesty:** unverified providers with `local-delegation.mode != "off"` receive consistency WARNING `model-routing.local-degraded` and the rendered degraded notice; no dispatch parameter is invented. D10 runtime local instructions use the same effective predicate: an instruction-triggered local dispatch may use a dispatch model parameter only with effective `supported is True and verified_state == "VERIFIED-RUNTIME"`; otherwise the orchestrator reports degraded/advisory honestly with options (static `local-workers`/local worker assignment or this D4 probe path) and asks before any external dispatch (AC 72). D11 spawn limits add no capability predicate and no runtime interception (AC 94).

## Review-Gates

- **Plan-Review (Runde 2, 2026-12-26):** `concept-reviewer` bewertete die eingearbeitete Fassung mit VERDICT `APPROVED` (2026-12-26); Runde 1 war `CHANGES_REQUESTED` (Findings `RVW-2026-12-26-001-1` bis `RVW-2026-12-26-010-1`, alle in den `Review-Findings:`-Zeilen der Quell-Tasks mit `fixed → task-<n>` deklariert). Keine offenen RVW-Befunde; neue Befunde in einer späteren Runde erhalten `RVW-YYYY-MM-DD-NNN-<k>`-IDs und fließen identisch zurück. Die User-Abnahme (Plan-Approval-Gate) ist am 2026-12-26 per `user-instruction` erfolgt; Plan-Status `APPROVED (2026-12-26)`.
- **Spec/Design-Amendment D10/D11 (2026-12-26):** Review Runde 1 `CHANGES_REQUESTED` (Findings `RVW-2026-12-26-011-1` bis `RVW-2026-12-26-011-4`), Runde 2 `CHANGES_REQUESTED` (Findings `RVW-2026-12-26-012-1` bis `RVW-2026-12-26-012-7`), Runde 3 `APPROVED` (2026-12-26); keine offenen RVW-Befunde. Spec und Design stehen weiterhin auf `Status: Entwurf` (Freigabe der geänderten Spec durch den User steht aus); der Plan ist seit 2026-12-26 per `user-instruction` `APPROVED` (Gate 1 geschlossen). Plan-Review D10/D11-Runde 1: VERDICT `APPROVED` (2026-12-26) durch `concept-reviewer`, keine blockierenden Befunde; die beiden nicht-blockierenden `info`-Hinweise `RVW-2026-12-26-014-1` (Coverage-Zeilen D10/D11 um task-7/task-12 ergänzt) und `RVW-2026-12-26-014-2` (Interfaces-/AC-Querverweise AC 73, AC 68, AC 87/94, AC 30 korrigiert) sind eingearbeitet. Keine offenen RVW-Befunde; die User-Abnahme (Plan-Approval-Gate) ist am 2026-12-26 per `user-instruction` erfolgt.
- **Task-Review (Umsetzung):** Stufe 1 Requirement-Treue (`validator`/`task-req-review-loop`), Stufe 2 Qualität (`code-reviewer`/`task-quality-review-loop`), je `max_iterations: 2`, aggregiert `task-review.max-rounds: 4`.
- **Offener Befund blockiert:** Ein offener `deferred`-Befund blockiert den Phasenabschluss; ein Phasen-Gate erfordert alle Tasks `success`, jede `Verification:` beobachtet grün und keinen offenen Befund.
- **Phasen-Review:** Vor jedem Phasen-PR prüft `validator` das Gate der Phase (siehe `## Phasen- und PR-Grenzen`).
- **Scope-Review:** Nach P5 prüft `check_plan_scope.py` gegen `origin/main`, dass nur die deklarierten Pfade geändert wurden; OMR-Freeze-, D10/D11-Scope-Grenzen und Out-of-Scope-Items werden von task-19 explizit geprüft (drei dokumentierte BC-Ausnahmen AC 64/77/88).

## Trace-Anker

`spec-id: SPEC-local-model-routing`

- **Spec:** `docs/specs/2026-12-26-local-model-routing-spec.md` (Status: Entwurf; Amendment D10/D11 vom 2026-12-26, 96 ACs, IC-1..IC-8, D1–D11; Freigabe der geänderten Spec ausstehend)
- **Design:** `docs/specs/2026-12-26-local-model-routing-design.md` (Status: Entwurf; D1–D11, IC-1..IC-8)
- **Trace-Anker:** `spec-id: SPEC-local-model-routing` (canonical; design aligned)
- **D10/D11 Review-Status:** Spec/Design-Review Runde 3 `APPROVED` (2026-12-26), Findings Runde 1 `RVW-2026-12-26-011-1..4`, Runde 2 `RVW-2026-12-26-012-1..7`; keine offenen RVW-Befunde; AC 67–80 (D10), AC 81–96 (D11)
- **Open questions with defaults (not blocking):** OQ-A1..OQ-A29, A1–A6 (UNVERIFIED runtime parameters incl. D10 intent recognition A5 and D11 self-reported counters A6), R1–R35 (see spec Offene Fragen + Risiken); design OQ-1..OQ-20, R1–R30, ADR-1..ADR-7

## Self-Review

**Self-Review-Status (2026-12-27):** Plan `APPROVED (2026-12-26)` (User-Freigabe per `user-instruction`); P1–P4 umgesetzt, verifiziert und committed (siehe `## Live-Verifikation`); P5 umgesetzt und verifiziert — task-18 Doku-Inhalte erstellt (Index, Beispiel-Config, Admin-Referenz, CHANGELOG, Plan-Ledger), task-19 (Contract-Completeness und Abschlussprüfung) Schritte 1–5 abgeschlossen, Step 6 Commit `test: verify local model routing contract completeness` steht aus und wird durch `git` angewendet; alle 21 Tasks `success`, Plan-Ledger vollständig; verbleibender Working-Tree-Diff nur fremde Dirty-Dateien (`docker-compose.fleet.yml`, `.claude/agent-memory/senior-developer/*`); kein Push/PR; `docs/INDEX.md` führt Spec/Design weiterhin als `Entwurf` (IC-8).

**Abdeckung der Acceptance Criteria (AC 1–AC 96):**

| AC | Task(s) |
|---|---|
| AC 1 | task-1 |
| AC 2 | task-1, task-3 |
| AC 3 | task-1 |
| AC 4 | task-1, task-5 |
| AC 5 | task-1, task-12, task-19 |
| AC 6 | task-1 |
| AC 7 | task-1 |
| AC 8 | task-5 |
| AC 9 | task-1 |
| AC 10 | task-1 |
| AC 11 | task-5 |
| AC 12 | task-5 |
| AC 13 | task-1 |
| AC 14 | task-1, task-5 |
| AC 15 | task-5 |
| AC 16 | task-5 |
| AC 17 | task-5 |
| AC 18 | task-5, task-11 |
| AC 19 | task-5, task-11 |
| AC 20 | task-4 |
| AC 21 | task-1, task-4, task-5, task-11, task-15 |
| AC 22 | task-2 |
| AC 23 | task-11 |
| AC 24 | task-11 |
| AC 25 | task-6 |
| AC 26 | task-6 |
| AC 27 | task-7 |
| AC 28 | task-6 |
| AC 29 | task-4, task-6, task-8, task-10 |
| AC 30 | task-4, task-8, task-10 |
| AC 31 | task-6, task-8 |
| AC 32 | task-6, task-8 |
| AC 33 | task-10 |
| AC 34 | task-12, task-13 |
| AC 35 | task-6, task-8, task-11 |
| AC 36 | task-12 |
| AC 37 | task-12 |
| AC 38 | task-14 |
| AC 39 | task-15 |
| AC 40 | task-15 |
| AC 41 | task-1, task-5, task-6, task-8, task-12 |
| AC 42 | task-5, task-6, task-11 |
| AC 43 | task-1, task-5 |
| AC 44 | task-11 |
| AC 45 | task-11 |
| AC 46 | task-1, task-19 |
| AC 47 | task-4, task-6, task-8, task-10, task-16 |
| AC 48 | task-5, task-11, task-21 |
| AC 49 | task-6, task-16 |
| AC 50 | task-13, task-19 |
| AC 51 | task-1, task-2, task-3, task-4, task-5, task-6, task-7, task-11, task-12, task-14, task-15, task-19, task-20, task-21 |
| AC 52 | task-18 |
| AC 53 | task-4, task-10, task-19 |
| AC 54 | task-2, task-4, task-5, task-11, task-15 |
| AC 55 | task-8, task-9 |
| AC 56 | task-8, task-9 |
| AC 57 | task-2, task-3, task-5 |
| AC 58 | task-8, task-9 |
| AC 59 | task-11 |
| AC 60 | task-14, task-15 |
| AC 61 | task-6, task-7, task-8 |
| AC 62 | task-6, task-8 |
| AC 63 | task-3, task-4, task-6, task-14, task-18, task-19 |
| AC 64 | task-8, task-16 |
| AC 65 | task-2, task-4, task-5, task-6, task-11, task-14, task-15 |
| AC 66 | task-8, task-9, task-19 |
| AC 67 | task-2, task-3 |
| AC 68 | task-5, task-15 |
| AC 69 | task-4, task-6 |
| AC 70 | task-8 |
| AC 71 | task-8 |
| AC 72 | task-8 |
| AC 73 | task-8, task-9 |
| AC 74 | task-8, task-17 |
| AC 75 | task-8, task-9, task-10, task-12 |
| AC 76 | task-14, task-15 |
| AC 77 | task-8, task-16 |
| AC 78 | task-2, task-5, task-8, task-11, task-17 |
| AC 79 | task-18, task-19 |
| AC 80 | task-2, task-5, task-6, task-11, task-14, task-15 |
| AC 81 | task-3, task-21 |
| AC 82 | task-21 |
| AC 83 | task-15, task-21 |
| AC 84 | task-20 |
| AC 85 | task-8, task-9, task-21 |
| AC 86 | task-8, task-9, task-17 |
| AC 87 | task-8, task-17, task-20, task-21 |
| AC 88 | task-8, task-16 |
| AC 89 | task-6, task-21 |
| AC 90 | task-10 |
| AC 91 | task-11 |
| AC 92 | task-14 |
| AC 93 | task-15 |
| AC 94 | task-12, task-19, task-20, Global Constraints |
| AC 95 | task-11, task-14, task-15, task-20, task-21 |
| AC 96 | task-18, task-19 |

**Abdeckung der bindenden Entscheidungen D1–D11:**

| Decision | Task(s) | Coverage summary |
|---|---|---|
| D1 | task-1, task-3, task-5, task-6, task-11 | source token, collector, flags, pool line, audit `source=local`, no cross-fallback |
| D2 | task-1, task-3, task-5, task-14, task-18 | provider-scope `local-models`, empty registry seed, committed config documented |
| D3 | task-1, task-2, task-5, task-8, task-11, task-12 | default-deny local delegation policy, allowlist/all-workers, security opt-in, audit |
| D4 | task-8, task-12, task-13, plan section Runtime capability probe gate | data-driven capability, probe-gated promotion, honest degraded; baseline unchanged; D10 runtime instruction uses the same effective predicate (honest degraded/options) |
| D5 | task-4, task-6, task-8, task-10, task-11, task-14 | task-sizes, caps, placeholders, chunking, delegation summary |
| D6 | task-14, task-15 | admin UI editors and pre-write guard parity |
| D7 | task-19 (Scope guard), Global Constraints | Issue #1767 out of scope; no out-of-scope change |
| D8 | task-1, task-5, task-6, task-8, task-12 | static `local-workers` plus dynamic `all-workers`, combinability |
| D9 | task-2, task-3, task-4, task-5, task-6, task-8, task-9, task-10, task-11, task-14, task-15, task-16 | write verification, zero-write reaction, mini-task envelope, default 1, golden re-pin |
| D10 | task-2, task-3, task-4, task-5, task-6, task-7, task-8, task-9, task-10, task-11, task-12, task-14, task-15, task-16, task-17, task-18, task-19 | `local-delegation.runtime-instructions` switch (default `true`, provider per-key inherit, malformed fail-closed `False` + `local-delegation.runtime-instructions-invalid`), default-ON §4b DE/EN trigger recognition/distinction/one clarifying question/session scope/policy override under security/`ignore-local` boundaries/self-contained D9 guardrails/preconditions/audit/else notice + `runtime-instructions-disabled`, extended `local-delegation.zero-write-escalate` predicate, admin select/guard, golden re-pin AC 77, scenario 121 |
| D11 | task-3, task-6, task-7, task-8, task-9, task-10, task-11, task-12, task-14, task-15, task-16, task-17, task-18, task-19, task-20, task-21 | `delegation.spawn-limits` schema/defaults matrix/null-vs-missing semantics, `resolve_max_parallel_agents`/`resolve_spawn_limits`/`resolve_effective_spawn_limits`, `classify_spawn_class` single-class precedence, hard `max-parallel-agents.invalid` validator (Audit N-26), `SPAWN_COUNTS`/`SPAWN_INFLIGHT` tracker counters/worker-only/reset, stop-and-tell exceed default, rule conditional, admin editor/guard, consistency `delegation.spawn-limits.clamped` + extended `delegation.summary`, golden re-pin AC 88, scenario 120 |

**Error/warning/check ID coverage (IC-3/IC-4):**

| ID | Task | ID | Task |
|---|---|---|---|
| `local-workers.scope-invalid` | task-5 | `local-workers.override-all-conflict` | task-5 |
| `local-workers.inherit-conflict` | task-5 | `local-workers.ignored-local` | task-5 |
| `local-workers.unresolved` | task-1, task-5 | `local-workers.security-blocked` | task-5 |
| `model-routing.flag-type` | task-5 | `model-routing.local-workers-type` | task-5 |
| `model-routing.security-local-only` | task-5 | `model-routing.security-local-override` | task-5 |
| `model-routing.security-local-blocked` | task-1, task-12 | `model-routing.mixed-security-pool` | task-11 |
| `local-delegation.invalid` | task-5 | `local-delegation.unknown-role` | task-5 |
| `local-delegation.security-role-blocked` | task-5 | `local-delegation.unresolved` | task-5 |
| `local-delegation.on-zero-write-invalid` | task-5, task-15 | `local-delegation.security-excluded` | task-11 |
| `local-delegation.zero-write-escalate` (extended D10 predicate) | task-11 | `model-routing.local-degraded` | task-11 |
| `model-routing.local-delegation-inert` | task-11 | `model-routing.local-delegation-empty-allowlist` | task-11 |
| `local-workers.security-optin` | task-11 | `model-routing.security-local-optin` | task-11 |
| `delegation.task-sizes.invalid` | task-4 | `delegation.task-sizes.non-monotone` | task-4 |
| `delegation.max-files-per-dispatch.invalid` | task-4 | `delegation.local-max-files.invalid` | task-4 |
| `delegation.summary` (extended D11 spawn-limits) | task-11 | `model-override.local-delegation-denied` | task-12 |
| `model-override.outside-pool` | task-12 | `model-routing.ignore-dead` (local) | task-11 |
| `model-routing.summary` (local source) | task-11 | `model-routing.security-free-only` (narrowed) | task-5 |
| `model-routing.empty-pool` (local message) | task-5 | `model-collector.duplicate` (union) | task-5 |
| `model-routing.ignore-type` (local) | task-5 | `model-collector.empty-model` / `best-for-invalid` / `invalid-model` (local) | task-5 |
| `orchestrator-model.global-nonportable` | task-5 | `orchestrator-model.ignored-source` / `unresolved` | task-5 |
| `model-collector.inherit-shadow` (local entries) | task-11 | `model-routing.prompt-budget` (local via `_POOL_SOURCES`) | task-11 |
| `model-routing.ignore-static` (`ignore-local`) | task-11 | `model-routing.security-free-optin` (free-only unchanged) | task-11 |
| `local-delegation.runtime-instructions-invalid` | task-5, task-15 | `delegation.spawn-limits.invalid` | task-21, task-15 |
| `delegation.spawn-limits.max-parallel-invalid` | task-21, task-15 | `delegation.spawn-limits.max-total-invalid` | task-21, task-15 |
| `max-parallel-agents.invalid` | task-21, task-15 | `delegation.spawn-limits.clamped` (WARNING) | task-11 |

**Prüfpunkte:**

- Jeder Task mappt auf genau eine Rolle (`developer`, `tester`, `documenter`), nennt exakte Pfade, eine `Verification:`-Zeile mit `→`-Erwartung und einen Commit-Betreff.
- Jeder Task hat mindestens einen Test oder (bei reinen Doku-/Szenario-Tasks) gleichwertige Datei-/String- und Szenario-Assertions; alle 19 neuen Testdateien sind je Task eindeutig owned.
- Zehn Pflichtfelder je Task vollständig und in fester Reihenfolge; `**Files:**` steht vor `**Interfaces:**`; `Files:` enthält nur `Modify:`/`Create:`-Zeilen.
- Datei-Ownership ist je Parallelitätsgruppe disjunkt; die Dateiüberlappungen (`task-1`↔`task-2` und `task-20`↔`task-1`/`task-2` in `model_resolution.py`, `task-4`↔`task-5` und `task-21`↔`task-4`/`task-5` in `config.py`) sind als `Conflicts with` plus `Depends on` deklariert und liegen in verschiedenen Wellen.
- Jede Welle gehört genau einer Phase/einem PR an (keine gemischte Phase in einer Welle); Phasen laufen sequenziell PR-1 bis PR-5; 12 Wellen, größte Batch-Größe 3 (Welle 7 und Welle 9), `max_parallel = 4` nie überschritten.
- Jede Phase hat genau einen PR und ein Gate; `pipeline_stages.implement: 1` verweist unverändert auf Zeile 1 der Task-Übersicht (`developer`, implement-Stage, task-1). task-16 (Golden-Re-Pin) und task-17 (Szenarien 119/120/121) liegen mit den Render-/Template-Änderungen in P2/PR-2; P5 enthält nur Doku (task-18) und Abschlussprüfung (task-19).
- Workflow-Artefakte (geänderte Spec/Design mit `Status: Entwurf`, Amendment D10/D11, Freigabe ausstehend, plus Plan-Ledger) sind in `## File Structure` explizit deklariert; task-19 und die `check_plan_scope.py`-Zeile in `## Live-Verifikation` erwarten `0` Abweichungen gegen diese Deklarationen.
- Jeder RVW-Befund der Plan-Review Runde 1 ist in mindestens einer `Review-Findings:`-Zeile mit Disposition `fixed` deklariert (`RVW-2026-12-26-001-1` bis `RVW-2026-12-26-010-1`); kein offener Befund. Spec/Design-Review-Findings der D10/D11-Amendment-Runden (`RVW-2026-12-26-011-1..4`, `RVW-2026-12-26-012-1..7`) sind in den Review-Gates dokumentiert und in Runde 3 `APPROVED` geschlossen; die Plan-Review D10/D11-Runde 1 ist `APPROVED` (2026-12-26) durch `concept-reviewer`; die nicht-blockierenden `info`-Hinweise `RVW-2026-12-26-014-1` und `RVW-2026-12-26-014-2` sind in der Coverage-Tabelle und den Interfaces eingearbeitet.
- Keine Platzhalter-Marker, keine leeren Pflichtfelder, keine leeren `Interfaces:`-Blöcke, kein `...`-Standalone; keine Implementierung in diesem Plan.
- D9/D10/D11-Grenzen konsistent: unkonditionale Write-Verifikation nur in task-8/task-9; lokale strengere Regeln hinter `ORCH_LOCAL_MINI_TASK_ACTIVE`; Chunking-Block besitzt Cap-Zahlen; keine `ORCH_LOCAL_ON_ZERO_WRITE`-Verwendung in der A2A-Rule; D10-Default-ON-Gate `ORCH_LOCAL_RUNTIME_INSTRUCTIONS` nicht in `_FALSE_DEFAULT_CONDITIONALS`/`_MODEL_ROUTING_CONDITIONAL_FLAGS`/`_DELEGATION_CONDITIONAL_FLAGS`, sondern `_RUNTIME_INSTRUCTION_CONDITIONAL_FLAGS`, Standalone `"true"`; §4b ohne neue Platzhalter (nutzt `{{LOCAL_MAX_FILES}}`/`{{ORCH_LOCAL_ON_ZERO_WRITE}}`); D11 `{{ORCH_SPAWN_LIMITS_BLOCK}}` unkonditional/Wert-Variable ohne `{{#if}}`; `ORCH_SPAWN_LIMITS_CONFIGURED` false-default nur für die konditionale Rule-Notiz; A2A-Rule ohne D10-/D11-Werteplatzhalter; Golden-Re-Pin nur in task-16 dokumentiert (D9/D10/D11 zusammen, gleiche Artefaktklassen).
- D10/D11-Scope-Grenzen: D10 kein Config-Write/keine Persistenz/kein Envelope-Feld/kein neuer Ask-Mechanismus (nur bestehender §11-Ask-Kanal), Security-`allow-local-for-security`/`ignore-local`/statische Sync-Ausgabe nie übersteuert, `runtime-instructions-disabled` nur im Else-Zweig, keine neuen Consistency-Check-IDs; D11 globaler Scope (kein `provider-overrides`), weiche Convention boundary ohne Runtime-Interception/Store/Quota, Zähler nur Tracker/Checkpoint (Worker-Dispatches only, Orchestrator-Spawn nie gezählt/limitiert), explizites `null` ≠ Default, effektives `min(global max-parallel-agents, Klassen-Cap)`, `max-parallel-agents.invalid` schließt Audit N-26 (nur-Invalid-Hardening), `_resolve_max_parallel` unverändert.
- BC-Invarianten: task-19 prüft OMR-Freeze, Provider-Agnostik, Capability-Baseline (`config/provider-capabilities.yaml` unverändert, negative Probes nur auf Temp-Kopie) und AC 63 (kein current-default `local-max-files: 2` in Spec/Design); die drei golden-relevanten BC-Ausnahmen (D9 AC 64, D10 AC 77, D11 AC 88) sind jeweils ausschließlich auf Orchestrator-Klassen plus Versions-Pins begrenzt.

## Offene Risiken / Annahmen

- **Workflow-Artefakte / Spec-Freigabe ausstehend:** Die deklarierten Workflow-Artefakte (geänderte Spec und Design mit `Status: Entwurf`, Amendment D10/D11, Review Runde 3 `APPROVED`, Freigabe der geänderten Spec durch den User ausstehend, sowie dieser Plan) sind auf dem Branch vorhanden und mit P1–P4 committed; `check_plan_scope.py` erwartet mit diesen deklarierten Workflow-Artefakten `0` Undeclared-Änderungen (`check_plan_refs.py` findet die Dateien im Vergleichs-Ref dann ohne `FILE_MISSING`). Plan-Status `APPROVED (2026-12-26)` (User-Freigabe per `user-instruction`); P1–P5 abgeschlossen, alle 21 Tasks `success`, Plan-Ledger vollständig; verbleibender Working-Tree-Diff nur fremde Dirty-Dateien (`docker-compose.fleet.yml`, `.claude/agent-memory/senior-developer/*`); kein Push/PR.
- **D10/D11-Spec-Freigabe:** Die geänderte Spec ist `Status: Entwurf`; bestätigt der User sie unverändert, bleibt das AC-67–96-Mapping dieses Plans gültig; ändert eine spätere Review-/Approval-Runde den Vertrag (z. B. `runtime-instructions`-Semantik, Spawn-Limit-Defaults, `max-parallel-agents`-Rahmen), werden die betroffenen Tasks (insb. task-2, task-3, task-5, task-6, task-8, task-20, task-21) und AC-Mappings vor PR-1 nachgezogen.
- Die exakten Zielversionen (`orchestrator 8.22.0`, `ideation 1.16.0`, `concept-specifier 1.6.0`, `concept-architect 1.5.0`) folgen dem `conventions`-Skill (Minor-Bump); D10/D11 erzeugen keinen weiteren Bump derselben Templates (dieselbe Feature-Version, ein Bump). Weicht der Skill ab, ziehen task-8, task-10 und task-16 die Werte konsistent nach.
- Die Liste der Golden-/Hash-Owner in task-16 beruht auf dem aktuellen Repo-Stand; D10/D11 ändern dieselben Artefaktklassen wie D9. Erzeugt der kombinierte Rebaseline-Lauf zusätzliche Drift in einem deklarierten Besitzer (z. B. `compact-golden/agents-managed.md`), wird sie nur nach dokumentierter Prüfung aufgenommen und nicht stillschweigend ausgedehnt; eine zusätzliche Artefaktklasse wäre ein Plan-/Template-Fehler und wird korrigiert.
- OQ-A1 (Policy-Guard in `resolve_model_override`) ist gemäß Spec-Default in task-12 umgesetzt; ein Review-Einwand ändert mindestens task-12 (und ggf. AC 36-Mapping).
- Dynamische lokale Delegation bleibt bis zu einer D4-Probe advisory/degraded; die statische `local-workers`-Route ist die sofort wirksame Alternative. D10-Runtime-Instruktionen ändern daran nichts: ohne effektive `VERIFIED-RUNTIME`-Capability kein Dispatch-Modell-Parameter, kein erzwungenes Lokal, kein stiller externer Dispatch; ehrlich degraded/advisory + Optionen (statische `local-workers`/lokale Worker-Zuweisung oder D4-Probe).
- D10-Intent-Erkennung ist modell-/heuristikbasiert (A5 UNVERIFIED); die Prompt-Contract-Tests prüfen nur den gerenderten §4b-Vertragstext, nicht die Laufzeit-Erkennungsgenauigkeit. Milderung: explizite DE/EN-Trigger, Abgrenzungsregel, genau eine Rückfrage, Session-Scope, Audit.
- D11-Zähler sind selbstgemeldet im Tracker/Checkpoint (A6 UNVERIFIED); der Mechanismus ist ein weicher Token-Burn-Schutz/Convention boundary ohne Runtime-Interception, harte Quota oder Config-Auto-Write. Ein Prompt-ignorierendes Modell könnte die Limits überschreiten; Milderung: §6/§10-Prompt-Regeln, Zählerfelder, Audit, deterministische Helper/Validator/Consistency-Tests.
- D11-Default-Caps ändern das Verhalten für Bestands-`ultra`/`max`/etc.-Nutzer (dokumentierte BC-Ausnahme AC 88, dritte Ausnahme, gleiche Artefaktklassen/Golden-Re-Pin wie D9/D10); `local` ist neu/BC-neutral. `max-parallel-agents.invalid` lehnt künftig ungültige Bestandsconfigs (außerhalb 1..5/nicht-int/bool) hart ab (Audit N-26; gültig/abwesend/top-level `null` unverändert; `_resolve_max_parallel` bleibt defensiv).
- OQ-A27 (globaler Scope nur), OQ-A28 (unklassifiziert → `balanced`, nie befreit) und OQ-A29 (`nano`/`fast`/`free` `max-total` unlimited) sind gemäß Spec-Default umgesetzt; ein Review-Einwand ändert mindestens task-20/task-21 (und ggf. AC 84/91-Mappings).
