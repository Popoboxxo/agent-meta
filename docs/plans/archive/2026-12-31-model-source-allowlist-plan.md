---
plan-id: model-source-allowlist
spec-id: SPEC-model-source-allowlist
pipeline_stages:
  implement: 1
---
# Model Source Allowlist Implementation Plan

> Status: complete (2026-12-31)
> Abschluss: P1 PR #1840 (a937b8a5), P2 PR #1842 (a0ae838f), P3 this PR
> Datum: 2026-12-31
> Issue: #1776
> Klasse: L (Bounded, 9–20 Dateien; Review-Loop)
> **Spec:** `docs/specs/2026-12-31-model-source-allowlist-spec.md` (Status: APPROVED (2026-12-31); `spec-id: SPEC-model-source-allowlist`)
> **Design:** `docs/specs/2026-12-31-model-source-allowlist-design.md` (D1–D8)
> **Spec-Status:** APPROVED (2026-12-31), AC 1–24, Q1–Q8 entschieden (alle A, wie empfohlen)
> **Plan-Review:** P1 APPROVED_WITH_RECOMMENDATIONS, P2 CHANGES_REQUESTED → fixed, P3 APPROVED_WITH_RECOMMENDATIONS; keine offenen Blocker

**Goal:** Positive Modell-Quellen-Allowlist (`orchestrator.allowed-sources` + `orchestrator.provider-overrides.<P>.allowed-sources`, plus `apply-to-orchestrator`) mit vier Quellklassen `tiers`/`free`/`preferred`/`local`, kompiliert in die bestehende ignore-Logik — local-only, free-only, local+free, tiers-only; provider-agnostisch, BC-neutral ohne neue Keys, ohne Prompt-Text-/Golden-Änderung.

**Architecture:** Additive Erweiterung bestehender Seams, kein neues Modul: `scripts/lib/model_resolution.py` (`resolve_source_allowlist`, `resolve_effective_routing_scope`, `resolve_model_collectors`-Metadaten, rollenabhängige `apply_allowlist`-Weitergabe), `scripts/lib/config.py` (Konstanten + `_validate_model_routing`-Erweiterung um `allowed-sources.*`), `scripts/lib/consistency/model_routing.py` (Provenienz-Trennung, 3 neue WARN-Checks, erweiterte Summary), `scripts/lib/agent_sync.py` (Driver-Keys), `config/project-config.schema.json`, `docs/ui/admin-ui.html`, `templates/configs/agent-meta.config.example.yaml`, `docs/api/admin-ui-reference.md`, `CHANGELOG.md`, Tests.

**Tech Stack:** Python 3 stdlib + PyYAML, JSON Schema, YAML, Markdown, `scripts/sync.py --validate`, `scripts/consistency-check.py`, `scripts/doc-index-check.py`, pytest (nur betroffene Testdateien).

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- **Approval-Gate:** Spec per User-Entscheidung 2026-12-31 APPROVED; Plan freigegeben und umgesetzt (complete, 2026-12-31).
- **Branch-Guard:** Änderungen nur auf `feat/1776-model-source-allowlist`, nie direkt auf `main`/`master`.
- **TDD:** Jeder Task schreibt zuerst den roten Test (beobachtet fail), dann implementiert er, dann grün, dann Live-Verifikation, dann Commit.
- **One commit per task:** genau ein Conventional-Commit je Task, Englisch, erste Zeile ≤ 72 Zeichen, kein UTF-8-BOM, kein `git add -A`/`commit -a`.
- **No new dependencies:** ausschließlich stdlib + PyYAML; kein neues Resolver-Modul.
- **Provider-agnostisch:** kein `if provider == …` in `scripts/lib/`; Steuerung nur über Config-Keys/Schema/Capability-Daten.
- **No worktree isolation** beim Spawnen; Agenten arbeiten im Worktree-Verzeichnis.
- **BC:** ohne neue Keys bleiben Modellauflösung, Prompt-Bytes, Pool-Zeilen sowie Validator-/Consistency-Ergebnisse identisch; keine Template-Textänderung, kein neuer Platzhalter, kein Template-Version-Bump, kein Golden-Re-Pin.
- **OMR-Freeze:** `_TIER_SEQUENCE`, `_KNOWN_TIERS`, `config/tier-presets.yaml`, `model_range`-Klemme, `tier_override`-Semantik, `model-tiers`, `model-aliases` bleiben unverändert.
- **Keine Runtime-Interception:** Allowlist wirkt in Last-Validierung, Resolver/Pools, Pool-Render, A2A-Pool-Guard, Consistency und Admin-Pre-Write-Guard; kein Harness-Hook, kein Config-Auto-Write.
- **Kein stiller externer Fallback:** Allowlist fügt keinen Fallback hinzu; exkludierte Quellen sind leer, leere Auflösung bleibt `""` + bestehende Warnung bzw. bestehender `model-routing.empty-pool`-Fehler.
- **Verification scope:** keine volle Test-Suite; je Task nur die genannten Testdateien plus `python3 scripts/sync.py --validate`.
- **No placeholders:** kein `TODO`/`TBD`/`...`/leere Pflichtfelder in Tasks.
- **Parallelität:** Der offene Draft-PR #1833 (`feat/intent-routing-1a`) berührt `scripts/lib/model_resolution.py`, `scripts/lib/config.py`, `config/project-config.schema.json`, `CHANGELOG.md` und `docs/INDEX.md`; vor Umsetzung Merge-Reihenfolge/Rebase dagegen klären.

## File Structure

- Modify: `config/project-config.schema.json` — Schema-Properties `orchestrator.allowed-sources`, `orchestrator.apply-to-orchestrator` und dieselben zwei unter `provider-overrides.<P>` (Enum/uniqueItems/minItems/null/Beschreibungen) (task-1).
- Create: `tests/test_model_source_allowlist_schema.py` — Schema-Tests beider Scopes (task-1).
- Modify: `scripts/lib/model_resolution.py` — IC-1: `_SOURCE_ALLOWLIST_TOKENS`, `_ALLOWLIST_SOURCE_IGNORE_KEYS`, `resolve_source_allowlist`, `resolve_effective_routing_scope`, `resolve_model_collectors(..., apply_allowlist=True)` + `allowlist`-Metadaten (task-2); rollenabhängige Weitergabe in `_resolve_tier_to_model`, `_resolve_orchestrator_pin`, `resolve_model`, `_resolve_model_raw`, `_collector_fallback`, `has_routing_effective_tiers` + `_classify_model_source` (task-3).
- Create: `tests/test_model_source_allowlist_resolver.py` — Resolver-Kern-Tests (task-2).
- Create: `tests/test_model_source_allowlist_orchestrator_scope.py` — Rollen-/Pin-/Fallback-/A2A-Guard-Tests (task-3).
- Modify: `scripts/lib/config.py` — `_ALLOWLIST_SOURCES`, `_ALLOWLIST_IGNORE_KEYS`, `_ROUTING_PROJECT_KEYS`-Erweiterung, `_validate_model_routing`-Erweiterung (`allowed-sources.*`-Codes) (task-4).
- Create: `tests/test_model_source_allowlist_validation.py` — Last-Validierungs-Tests (task-4).
- Modify: `scripts/lib/consistency/model_routing.py` — Provenienz-Trennung der Flag-Checks, erweiterte Summary, Checks `model-source-allowlist.inherit-shadow`, `.unclassified-override`, `.literal-override` (task-5).
- Create: `tests/test_model_source_allowlist_consistency.py` — Consistency-Tests (task-5).
- Modify: `scripts/lib/agent_sync.py` — `_MODEL_ROUTING_DRIVER_KEYS` + `allowed-sources`, `apply-to-orchestrator` (task-6).
- Create: `tests/test_model_source_allowlist_driver.py` — Driver-/Pool-BC-Tests (task-6).
- Modify: `docs/ui/admin-ui.html` — General- und Provider-Panel: Allowed-Sources-Checkbox-Gruppe + Apply-to-Orchestrator-Checkbox (task-7).
- Create: `tests/test_model_source_allowlist_admin_ui.py` — UI-Round-Trip-Tests (task-7).
- Create: `tests/test_model_source_allowlist_admin_guard.py` — HTTP-400-Pre-Write-Guard-Tests (task-7).
- Modify: `templates/configs/agent-meta.config.example.yaml` — kommentierte `allowed-sources`/`apply-to-orchestrator`-Beispiele (global + Provider) (task-8).
- Modify: `docs/api/admin-ui-reference.md` — Admin-Referenz-Abschnitt für beide Keys (task-8).
- Modify: `CHANGELOG.md` — Feature-Eintrag inkl. Modi und BC-Aussage (task-8).

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1 — 2 parallel: task-1, task-2"] --> W2["Welle 2 — 3 parallel: task-3, task-5, task-6"]
  W2 --> W3["Welle 3 — 1: task-4"]
  W3 --> W4["Welle 4 — 2 parallel: task-7, task-8"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1, task-2 | task-1, task-2 | — | 2 |
| 2 | task-3, task-5, task-6 | task-3, task-5, task-6 | task-3 ↔ task-2 (bereits abgeschlossen) | 3 |
| 3 | task-4 | — | — | 1 |
| 4 | task-7, task-8 | task-7, task-8 | — | 2 |

Maximale Batch-Größe 3 ≤ `max-parallel-agents: 4` (Projekt-Config). Disjunktheit: task-3 (`scripts/lib/model_resolution.py`) ↔ task-5 (`scripts/lib/consistency/model_routing.py`) ↔ task-6 (`scripts/lib/agent_sync.py`) sind dateidisjunkt; task-2 und task-3 teilen `scripts/lib/model_resolution.py` → Konfliktkante; task-4 (`scripts/lib/config.py`) hängt von task-3 ab; task-7 (`docs/ui/admin-ui.html` + zwei neue Testdateien) und task-8 (Doku-Dateien) sind disjunkt.

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P1 | PR-1 | task-1, task-2, task-3 | alle Tasks `success`, jede `Verification:` beobachtet grün, kein offener Befund |
| P2 | PR-2 | task-4, task-5, task-6 | alle Tasks `success`, jede `Verification:` beobachtet grün, kein offener Befund |
| P3 | PR-3 | task-7, task-8 | alle Tasks `success`, jede `Verification:` beobachtet grün, kein offener Befund |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Schema-Keys `allowed-sources`/`apply-to-orchestrator` (global + Provider) | developer | P1 | — | task-2 | — | `feat: add model source allowlist schema keys` |
| 2 | Resolver-Kern: `resolve_source_allowlist`, `resolve_effective_routing_scope`, Collector-Metadaten | senior-developer | P1 | — | task-1 | task-3 | `feat: add model source allowlist resolver` |
| 3 | Rollenabhängige Anwendung (Pin/Raw/Fallback/Tier-Guard) + Klassifikationshelfer | senior-developer | P1 | task-2 | — | task-2 | `feat: apply allowlist to orchestrator and worker resolution` |
| 4 | Last-Validierung `allowed-sources.*`-Codes | senior-developer | P2 | task-2, task-3 | task-5, task-6 | — | `feat: validate model source allowlist config` |
| 5 | Consistency: Provenienz-Trennung, Summary, 3 neue WARN-Checks | developer | P2 | task-2 | task-4, task-6 | — | `feat: add model source allowlist consistency checks` |
| 6 | Driver-Seam: Pool-Flags für Allowlist | developer | P2 | task-2 | task-4, task-5 | — | `feat: drive pool flags for source allowlist` |
| 7 | Admin-UI-Panels + Guard-Tests | developer | P3 | task-4 | task-8 | — | `feat: add model source allowlist admin editor` |
| 8 | Beispiel-Config, Admin-Referenz, CHANGELOG | developer | P3 | task-4 | task-7 | — | `docs: document model source allowlist` |

### Task task-1: Schema-Keys `allowed-sources`/`apply-to-orchestrator`

**Agent:** developer
**Files:**
- Modify: `config/project-config.schema.json` — vier Properties (global + `provider-overrides.<P>`) mit Enum/uniqueItems/minItems/null/Defaults
- Create: `tests/test_model_source_allowlist_schema.py` — Schema-Tests
**Interfaces:** IC-2. **Produces:** `orchestrator.allowed-sources` (array|null, enum `tiers|free|preferred|local`, uniqueItems, minItems 1, default null), `orchestrator.apply-to-orchestrator` (boolean, default false), `orchestrator.provider-overrides.<P>.allowed-sources`, `orchestrator.provider-overrides.<P>.apply-to-orchestrator`. **Consumes:** bestehende `orchestrator`-/`provider-overrides`-Schema-Struktur (`config/project-config.schema.json:3652+`).
**Depends on:** — | **Parallel with:** task-2 | **Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `pytest tests/test_model_source_allowlist_schema.py → rot vor Implementierung, danach grün (Schema-Properties vorhanden, Enum/Defaults geprüft)`; `python3 scripts/sync.py --validate → rc 0`
- verified: `pytest tests/test_model_source_allowlist_schema.py` → 4 passed; `python3 scripts/sync.py --validate` → rc 0
- [x] Step 1: Roten Test schreiben (Properties fehlen / Enum-Weite / Defaults)
- [x] Step 2: Schema-Properties ergänzen
- [x] Step 3: Tests grün
- [x] Step 4: `python3 scripts/sync.py --validate` rc 0
- [x] Step 5: Commit `feat: add model source allowlist schema keys`

### Task task-2: Resolver-Kern

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/model_resolution.py` — Konstanten, `resolve_source_allowlist`, `resolve_effective_routing_scope`, `resolve_model_collectors(..., apply_allowlist=True)` + `allowlist`-Metadaten
- Create: `tests/test_model_source_allowlist_resolver.py` — Resolver-Kern-Tests (AC 1–5)
**Interfaces:** IC-1. **Produces:** `_SOURCE_ALLOWLIST_TOKENS`, `_ALLOWLIST_SOURCE_IGNORE_KEYS`, `resolve_source_allowlist(project_config, provider) -> dict`, `resolve_effective_routing_scope(project_config, provider, *, apply_allowlist=True) -> dict`, `resolve_model_collectors(..., *, apply_allowlist: bool = True) -> dict` mit Zusatzschlüssel `allowlist: {"allowed": list|None, "excluded": list[str]}`. **Consumes:** `resolve_routing_scope` (`:172`), `_collector_entries` (`:616`), `_active_collector_models` (`:674`), `SyncError`.
**Depends on:** — | **Parallel with:** task-1 | **Conflicts with:** task-3
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `pytest tests/test_model_source_allowlist_resolver.py → rot vor Implementierung, danach grün`; `pytest tests/test_orchestrator_model_routing.py tests/test_local_model_routing_resolver.py → pass (keine Regression)`; `python3 scripts/sync.py --validate → rc 0`
- verified: `pytest tests/test_model_source_allowlist_resolver.py` → 35 passed; `pytest tests/test_orchestrator_model_routing.py tests/test_orchestrator_model_routing_config.py tests/test_local_model_routing_resolver.py tests/test_local_model_routing_validation.py tests/test_local_model_routing_scenarios.py tests/test_local_model_routing_local_policy.py` → 106 passed; `python3 scripts/sync.py --validate` → rc 0
- [x] Step 1: Roten Test schreiben (Allowlist → ignore-Map, Provider-Ersetzung, Per-Key-Inherit, BC `None`, defensive Normalisierung)
- [x] Step 2: Konstanten + `resolve_source_allowlist` + `resolve_effective_routing_scope` + Collector-Metadaten implementieren
- [x] Step 3: Tests grün; bestehende Resolver-Tests grün
- [x] Step 4: `python3 scripts/sync.py --validate` rc 0
- [x] Step 5: Commit `feat: add model source allowlist resolver`

### Task task-3: Rollenabhängige Anwendung

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/model_resolution.py` — `apply_allowlist`-Weitergabe in `_resolve_tier_to_model`, `_resolve_orchestrator_pin`, `resolve_model`, `_resolve_model_raw`, `_collector_fallback`, `has_routing_effective_tiers`; `_classify_model_source`
- Create: `tests/test_model_source_allowlist_orchestrator_scope.py` — Pin-/Rollen-/Fallback-/A2A-Guard-Tests (AC 12–16, 22)
**Interfaces:** IC-1. **Produces:** rollenabhängige `apply_allowlist`-Weitergabe (Worker `True`, Orchestrator = `apply-to-orchestrator`), Pin-`ignored-source` für Quellentoken und Tier-Pin bei exkludiertem `tiers`, `_classify_model_source(provider, provider_config, project_config, model_or_token) -> str | None`. **Consumes:** task-2s `resolve_source_allowlist`, `resolve_effective_routing_scope`, `resolve_model_collectors(..., apply_allowlist=...)`.
**Depends on:** task-2 | **Parallel with:** — | **Conflicts with:** task-2
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `pytest tests/test_model_source_allowlist_orchestrator_scope.py → rot vor Implementierung, danach grün`; `pytest tests/test_local_model_routing_scenarios.py tests/test_orchestrator_model_routing.py → pass`; `python3 scripts/sync.py --validate → rc 0`
- verified: `pytest tests/test_model_source_allowlist_orchestrator_scope.py` → 35 passed; `pytest` P1 + Regression (9 Dateien) → 180 passed; `python3 scripts/sync.py --validate` → rc 0; `python3 scripts/consistency-check.py` → rc 0
- [x] Step 1: Roten Test schreiben (Pin mit `apply-to-orchestrator` false/true, Tier-Pin bei exkludiertem `tiers`, Worker-Fallback ohne exkludierte Quelle, A2A-`resolve_model_override`-Ablehnung, Klassifikationshelfer)
- [x] Step 2: Rollen-Plumbing + `_classify_model_source` implementieren
- [x] Step 3: Tests grün; bestehende Szenario-/Routing-Tests grün
- [x] Step 4: `python3 scripts/sync.py --validate` rc 0
- [x] Step 5: Commit `feat: apply allowlist to orchestrator and worker resolution`

### Task task-4: Last-Validierung

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/config.py` — `_ALLOWLIST_SOURCES`, `_ALLOWLIST_IGNORE_KEYS`, `_ROUTING_PROJECT_KEYS`-Erweiterung, `_validate_model_routing`-Erweiterung
- Create: `tests/test_model_source_allowlist_validation.py` — Last-Validierungs-Tests (AC 6–12)
**Interfaces:** IC-3. **Produces:** Fehlercodes `allowed-sources.invalid`, `allowed-sources.empty`, `allowed-sources.unknown-source`, `allowed-sources.flag-type`, `allowed-sources.ignore-conflict`, `allowed-sources.local-workers-conflict`, `allowed-sources.override-all-conflict` in `_validate_model_routing(config, config_path, provider_config, active_set)`. **Consumes:** `_routing_scopes`, `resolve_source_allowlist`, `_classify_model_source`, bestehende Pool-/Pin-/`local-workers`-Prüfungen (`scripts/lib/config.py:3659+`).
**Depends on:** task-2, task-3 | **Parallel with:** task-5, task-6 | **Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `pytest tests/test_model_source_allowlist_validation.py → rot vor Implementierung, danach grün`; `pytest tests/test_local_model_routing_validation.py tests/test_local_model_routing_admin_guard.py → pass`; `python3 scripts/sync.py --validate → rc 0`
- verified: `pytest tests/test_model_source_allowlist_validation.py` → 14 passed; `pytest` P1 + Validierung (5 dateien) → 97 passed; Regression (6 dateien) → 74 passed; `python3 scripts/sync.py --validate` → rc 0
- [x] Step 1: Roten Test je Fehlercode + Same-Scope-Konflikt + Cross-Scope-Schnittmenge + `model-override-all`-Konflikt + Pin-Fälle schreiben
- [x] Step 2: Konstanten und Prüfungen implementieren (Findings sammeln, `exit 1`)
- [x] Step 3: Tests grün; bestehende Validierungs-/Guard-Tests grün
- [x] Step 4: `python3 scripts/sync.py --validate` rc 0
- [x] Step 5: Commit `feat: validate model source allowlist config`

### Task task-5: Consistency

**Agent:** developer
**Files:**
- Modify: `scripts/lib/consistency/model_routing.py` — Flag-Checks auf explizite Scope-Flags umstellen, Summary erweitern, drei neue WARN-Checks
- Create: `tests/test_model_source_allowlist_consistency.py` — Consistency-Tests (AC 18, 11, 10-unclassified, D7)
**Interfaces:** IC-4. **Produces:** Checks `model-source-allowlist.inherit-shadow`, `model-source-allowlist.unclassified-override`, `model-source-allowlist.literal-override`; `model-routing.summary` mit `allowlist=…`; Flag-Checks `model-routing.ignore-static`/`ignore-dead` nutzen `resolve_routing_scope` (explizit). **Consumes:** task-2s Collector-Metadaten `allowlist`, `_classify_model_source`, bestehendes `_check_provider`.
**Depends on:** task-2 | **Parallel with:** task-4, task-6 | **Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `pytest tests/test_model_source_allowlist_consistency.py → rot vor Implementierung, danach grün`; `pytest tests/test_local_model_routing_consistency.py tests/test_orchestrator_model_routing_consistency.py → pass`; `python3 scripts/consistency-check.py → rc 0 (keine neuen Findings im Repo)`
- verified: `pytest tests/test_model_source_allowlist_consistency.py` → 6 passed; `pytest tests/test_local_model_routing_consistency.py tests/test_orchestrator_model_routing_consistency.py` → 20 passed; `python3 scripts/consistency-check.py` → rc 0
- [x] Step 1: Roten Test schreiben (kein Flag-Finding für Allowlist-Ignore, Summary-Erweiterung, drei WARN-Checks, kein Finding ohne neue Keys)
- [x] Step 2: Implementieren
- [x] Step 3: Tests grün; bestehende Consistency-Tests grün
- [x] Step 4: `python3 scripts/consistency-check.py` rc 0
- [x] Step 5: Commit `feat: add model source allowlist consistency checks`

### Task task-6: Driver-Seam

**Agent:** developer
**Files:**
- Modify: `scripts/lib/agent_sync.py` — `_MODEL_ROUTING_DRIVER_KEYS` um `allowed-sources`, `apply-to-orchestrator`
- Create: `tests/test_model_source_allowlist_driver.py` — Driver-/Pool-BC-Tests (AC 17, 3)
**Interfaces:** IC-5. **Produces:** `_MODEL_ROUTING_DRIVER_KEYS` enthält beide neuen Keys; `_model_routing_driven` true bei gesetztem Key in irgendeinem Scope. **Consumes:** `resolve_model_collectors` (effektives Ignore) über `variables.py`.
**Depends on:** task-2 | **Parallel with:** task-4, task-5 | **Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `pytest tests/test_model_source_allowlist_driver.py → rot vor Implementierung, danach grün`; `pytest tests/test_local_model_routing_driver.py tests/test_local_model_routing_render.py → pass`; `python3 scripts/sync.py --validate → rc 0`
- verified: `pytest tests/test_model_source_allowlist_driver.py` → 8 passed; `pytest tests/test_local_model_routing_driver.py tests/test_local_model_routing_render.py` → 33 passed; P2 gesamt (3 dateien) → 28 passed; Regression (6 dateien) → 74 passed; `python3 scripts/sync.py --validate` → rc 0
- [x] Step 1: Roten Test schreiben (Driver-Key gesetzt → Pool-Block listet nur erlaubte Quellen; ohne Key byte-identischer Pool-Block)
- [x] Step 2: `_MODEL_ROUTING_DRIVER_KEYS` erweitern
- [x] Step 3: Tests grün; bestehende Driver-/Render-Tests grün
- [x] Step 4: `python3 scripts/sync.py --validate` rc 0
- [x] Step 5: Commit `feat: drive pool flags for source allowlist`

### Task task-7: Admin-UI-Panels + Guard-Tests

**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html` — General-Panel und Provider-Overrides-Panel: Allowed-Sources-Checkbox-Gruppe, Apply-to-Orchestrator-Checkbox
- Create: `tests/test_model_source_allowlist_admin_ui.py` — UI-Round-Trip-Tests (AC 19)
- Create: `tests/test_model_source_allowlist_admin_guard.py` — HTTP-400-Guard-Tests (AC 20)
**Interfaces:** IC-6. **Produces:** UI-Editoren (Unset: kein Haken ⇒ Key entfernt; Provider: kein Haken ⇒ Key abwesend = inherit; nie leeres Array) und Guard-Tests gegen `_guard_orchestrator_model_routing_write`. **Consumes:** task-4-Validierungscodes, bestehende Admin-UI-Feldfunktionen (`docs/ui/admin-ui.html:8356-8376`, `:8567-8577`).
**Depends on:** task-4 | **Parallel with:** task-8 | **Conflicts with:** —
**Phase:** P3
**PR:** PR-3
**Review-Findings:** —
**Verification:** `pytest tests/test_model_source_allowlist_admin_ui.py tests/test_model_source_allowlist_admin_guard.py → rot vor Implementierung, danach grün`; `pytest tests/test_local_model_routing_admin_ui.py tests/test_local_model_routing_admin_guard.py → pass`
- verified: `pytest tests/test_model_source_allowlist_admin_ui.py tests/test_model_source_allowlist_admin_guard.py` → 8 passed; `pytest tests/test_local_model_routing_admin_ui.py tests/test_local_model_routing_admin_guard.py tests/test_admin_orchestrator_model_routing.py` → 17 passed; `python3 scripts/sync.py --validate` → rc 0
- [x] Step 1: Roten Test schreiben (UI-Felder vorhanden, Save-Roundtrip, Unset/Inherit, HTTP 400 bei `[]`/unbekanntem Token/falschem Flag-Typ, `project.yaml` unverändert)
- [x] Step 2: Admin-UI-Felder implementieren (Guard erwartet keine Codeänderung — Tests belegen es)
- [x] Step 3: Tests grün; bestehende Admin-Tests grün
- [x] Step 4: Live-Verifikation per Testlauf
- [x] Step 5: Commit `feat: add model source allowlist admin editor`

### Task task-8: Beispiel-Config, Admin-Referenz, CHANGELOG

**Agent:** developer
**Files:**
- Modify: `templates/configs/agent-meta.config.example.yaml` — kommentierte `allowed-sources`/`apply-to-orchestrator`-Beispiele global und Provider (local-only, free-only, local+free)
- Modify: `docs/api/admin-ui-reference.md` — Abschnitt zu beiden Keys inkl. Unset/Inherit-Semantik
- Modify: `CHANGELOG.md` — Feature-Eintrag (Modi, BC-Aussage, kein Prompt-/Golden-Change)
**Interfaces:** IC-6, AC 23. **Produces:** dokumentierte Keys/Semantik in Beispiel-Config, Admin-Referenz, CHANGELOG. **Consumes:** IC-2/IC-3-Codes und IC-6-Semantik.
**Depends on:** task-4 | **Parallel with:** task-7 | **Conflicts with:** —
**Phase:** P3
**PR:** PR-3
**Review-Findings:** —
**Verification:** `grep -c "allowed-sources" templates/configs/agent-meta.config.example.yaml docs/api/admin-ui-reference.md CHANGELOG.md → je Datei ≥ 1`; `grep -c "apply-to-orchestrator" templates/configs/agent-meta.config.example.yaml docs/api/admin-ui-reference.md → je Datei ≥ 1`; `python3 scripts/doc-index-check.py → rc 0`
- verified: `grep -c "allowed-sources"` → example 3, admin-ui-reference 2, CHANGELOG 1; `grep -c "apply-to-orchestrator"` → example 2, admin-ui-reference 1; `python3 scripts/doc-index-check.py` → rc 0; `python3 scripts/consistency-check.py` → rc 0
- [x] Step 1: Doku-Assertion rot (Strings fehlen)
- [x] Step 2: Beispiel-Config, Admin-Referenz und CHANGELOG ergänzen
- [x] Step 3: Assertions grün
- [x] Step 4: `python3 scripts/doc-index-check.py` rc 0
- [x] Step 5: Commit `docs: document model source allowlist`

## Live-Verifikation

- `pytest tests/test_model_source_allowlist_schema.py tests/test_model_source_allowlist_resolver.py tests/test_model_source_allowlist_orchestrator_scope.py tests/test_model_source_allowlist_validation.py tests/test_model_source_allowlist_consistency.py tests/test_model_source_allowlist_driver.py tests/test_model_source_allowlist_admin_ui.py tests/test_model_source_allowlist_admin_guard.py` → alle grün.
- `python3 scripts/sync.py --validate` → rc 0.
- `python3 scripts/consistency-check.py` → rc 0 (keine neuen Findings im Repo).
- Regressions-Stichprobe: `pytest tests/test_orchestrator_model_routing.py tests/test_orchestrator_model_routing_config.py tests/test_orchestrator_model_routing_consistency.py tests/test_orchestrator_model_routing_render.py tests/test_local_model_routing_resolver.py tests/test_local_model_routing_validation.py tests/test_local_model_routing_consistency.py tests/test_local_model_routing_driver.py tests/test_local_model_routing_scenarios.py tests/test_local_model_routing_admin_ui.py tests/test_local_model_routing_admin_guard.py` → pass.
- Nach jedem Lauf notiert der Task `verified: <befehl> → <ergebnis>`.

## Self-Review

- **AC-Abdeckung:** AC 1–5 → task-2; AC 6–12 → task-4; AC 12–16, 22 → task-3 (+ task-2); AC 17, 3 → task-6; AC 18, 11, 10 (unclassified), D7 → task-5; AC 19–20 → task-7; AC 21 → task-1; AC 23 → task-8; AC 24 → Global Constraints + alle Tasks. Jeder AC hat mindestens einen Task und jede Task-Verification ist rot-vor-grün formulé.
- **Vertrag:** zehn Pflichtfelder je Task in Reihenfolge (`Agent`, `Files`, `Interfaces`, `Depends on`, `Parallel with`, `Conflicts with`, `Phase`, `PR`, `Review-Findings`, `Verification`), `Files:` vor `Interfaces:`, Mermaid-Matrix + Gruppentabelle, Phasen-/PR-Tabelle, `Spec:`-Referenz + `spec-id`, `pipeline_stages`-Frontmatter vorhanden.
- **Keine Platzhalter:** alle Dateipfade, Symbole, Fehlercodes, Commit-Messages konkret; keine leeren Felder (`—` nur als „keine").
- **Traceability:** Spec `spec-id: SPEC-model-source-allowlist` ↔ Plan `spec-id: SPEC-model-source-allowlist`; jede Task nennt IC- und AC-Bezug.
