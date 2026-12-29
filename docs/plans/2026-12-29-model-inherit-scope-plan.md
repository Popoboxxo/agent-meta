---
pipeline_stages:
  implement: 1
status: geplant
date: 2026-12-29
spec-id: SPEC-model-inherit-scope
rev: "1"
klasse: L
---

# model-inherit-main-chat Scope (off|all|orchestrator) Implementation Plan

> Status: geplant
> Rev. 1 (2026-12-29) — Ersetzt den DRAFT/blocked-Entwurf. Gegen Spec Rev. 2026-12-29 (APPROVED) + Review (CHANGES_REQUESTED, M1-M4/minors in Spec eingearbeitet) geplant. Keine Code-Änderung in diesem Schritt.
> **Spec:** `docs/specs/2026-12-29-model-inherit-scope-spec.md` (SPEC-model-inherit-scope, Status: APPROVED 2026-12-29, "go!")

**Goal:** `model-inherit-main-chat` von bool auf den scoped Enum `off|all|orchestrator` erweitern (bool-Read-BC, Enum-String-Writes), sodass `orchestrator` + `model-routing: orchestrator-decides` gültig wird, während `all + orchestrator-decides` ein ERROR bleibt und Worker unter Scope `orchestrator` normal routen.

**Architecture:** Eine zentrale Normalisierungs-/Scope-Predicate-API in `scripts/lib/model_resolution.py` ist die einzige Wahrheitsquelle (§5.2/M1). Resolver, Config-Validierung, Admin-API/Guard, Consistency-Checks und UI konsumieren nur diese Predicates; kein roher Truthy-Check auf `model-inherit-main-chat`. Schema + Doku + Tests spiegeln den selben Contract (F1-F5, §5.4 Matrix, §5.5 Shadow-Regel).

**Tech Stack:** Python 3.11 (Stdlib; PyYAML als dokumentierte Runtime-Ausnahme), JSON-Schema (`config/project-config.schema.json`), vanilla HTML/JS (`docs/ui/admin-ui.html`), pytest, `python3 scripts/sync.py --validate`, `rg`.

**Spec:** `docs/specs/2026-12-29-model-inherit-scope-spec.md`

## Global Constraints

- **Spec-Gate erfüllt:** Spec ist `APPROVED` (2026-12-29). Keine Implementierung vor diesem Plan; dieser Plan ändert nur die Plan-Datei.
- **Scope-Grenzen (nicht verhandelbar):** keine neuen Routing-Modi, keine Auto-Migration/Rewrite von User-Config-Dateien auf Disk (außer expliziter Admin-API-Write-Semantik), keine Aliase (`none`/`main`/`orchestrator-only`/`on`/Case-Varianten ungültig), `orchestrator-iteration` bleibt außerhalb Scope `orchestrator`, Bool-Read-Compat bleibt für immer akzeptiert, neue Writes persistieren nur kanonische Enum-Strings `"off"|"all"|"orchestrator"`.
- **Eine Normalisierungsquelle (M1/R1):** `normalize_inherit_scope`/`inherit_scope_for_provider`/`role_inherits_main_chat` (§5.2) sind die einzige Entscheidungsquelle. Kein `bool(...)`, kein `is True`, kein truthy `if inherit.get(provider):` als Scope-Entscheidung.
- **Matrix bindend (§5.4):** `all + orchestrator-decides` = ERROR (unverändert). `orchestrator + orchestrator-decides` = OK (Ziel). `orchestrator + static` = OK. `off + *` = OK. `model-override-all` konfligiert mit aktivem Scope (`all`/`orchestrator`), nicht mit `off`. `local-workers + orchestrator` = OK (Orchestrator erbt Main-Chat; Worker nicht). `orchestrator-iteration` erbt nie per Scope `orchestrator`.
- **Shadow nur bei `all` (§5.5/M4):** `model-collector.inherit-shadow` feuert nur bei effektivem Scope `all`; `orchestrator` und `off` erzeugen keine Shadow-Warnung.
- **Grep-Audit-Gate (§6.1/R1):** vor Abschluss muss ein Grep/Audit belegen: `0 remaining raw truthy decision sites for model-inherit-main-chat` (oder jede verbleibende Stelle ist begründet kein Decision-Site). Kein Read/Serialization-Surface darf rohen bool/legacy-ambigen Wert exponieren.
- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- **Keine fremden Dirty-Files anfassen:** `docker-compose.fleet.yml` und `.claude/agent-memory/` sind nicht Teil dieses Plans.

## File Structure

- Modify: `scripts/lib/model_resolution.py` — zentrale Normalisierung/Scope-Predicates (§5.2) + role-aware inherit gate (IC-2/IC-3).
- Modify: `config/project-config.schema.json` — `model-inherit-main-chat` Werte akzeptieren bool + kanonische Enum-Strings (IC-1).
- Modify: `scripts/lib/config.py` — normalize + Konfliktmatrix + `_static_local_token_path` + Warntexte scope-aware (IC-4, §5.4).
- Modify: `scripts/lib/variables.py` — `_has_static_local_assignment` scope-aware (nur `all` supprimiert global) (IC-5, R5).
- Modify: `scripts/lib/consistency/model_routing.py` — `model-collector.inherit-shadow` nur bei Scope `all` (IC-8, §5.5).
- Modify: `scripts/admin-server.py` — POST/GET/read/write/guard BC+mode-Contract, off=delete, mode-wins, normalisierte Response (IC-6, F1).
- Modify: `docs/ui/admin-ui.html` — 3-State Control `Off | All roles | Orchestrator only`, BC-Anzeige, sendet `mode` (IC-7, F5).
- Modify: `templates/configs/project.yaml.example` — Enum + BC + Matrix dokumentieren (IC-9).
- Modify: `howto/configs/project.yaml.example` — Enum + BC + Matrix dokumentieren (IC-9).
- Modify: `docs/guides/project.yaml.example` — Enum + BC + Matrix dokumentieren (IC-9).
- Modify: `tests/test_model_inherit.py` — primäre BC/Matrix/Resolver-Regressionen (IC-10).
- Modify (nur falls Grep-Audit bool-only Assertionen zeigt): `tests/test_admin_orchestrator_model_routing.py`, `tests/test_admin_server.py`, `tests/test_admin_setup_mode.py`, `tests/test_config_null_blocks.py`, `tests/test_local_model_routing_consistency.py`, `tests/test_local_model_routing_validation.py`, `tests/test_model_range_consistency.py`, `tests/test_model_range_resolution.py`, `tests/test_orchestrator_model_routing_config.py`, `tests/test_orchestrator_model_routing_consistency.py`, `tests/test_orchestrator_model_routing.py`, `tests/test_provider_toml_transform.py` (IC-10/§6.1 Audit-Liste).

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1 — Task 1 (foundation)"] --> W2["Welle 2 — Tasks 2,3,4,5,7 parallel (disjunkt)"]
  W2 --> W3["Welle 3 — Task 6 (UI, nach API-Contract)"]
  W3 --> W4["Welle 4 — Task 8 (Tests + Grep-Audit)"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1 | — | — | 1 |
| 2 | task-2, task-3, task-4, task-5, task-7 | task-2, task-3, task-4, task-5, task-7 | — | 5 |
| 3 | task-6 | — | — | 1 |
| 4 | task-8 | — | — | 1 |

## Phasen- und PR-Grenzen

Eine Phase = ein PR; Phasen parallel nur bei disjunkten Dateilisten.

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P1 | PR-1 | task-1, task-2, task-3, task-4, task-5, task-6, task-7, task-8 | Tasks `success`, `Verification:` grün beobachtet (inkl. Grep-Audit: 0 remaining raw truthy decision sites), offene Befunde: keine |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Normalization/Scope-API + Resolver + Schema | senior-developer | P1 | — | — | — | `feat: add inherit-main-chat scope normalization` |
| 2 | Config-Matrix + static_local_token_path scope-aware | senior-developer | P1 | task-1 | task-3, task-4, task-5, task-7 | — | `fix: enforce inherit-main-chat scope conflict matrix` |
| 3 | Variables `_has_static_local_assignment` scope-aware | senior-developer | P1 | task-1 | task-2, task-4, task-5, task-7 | — | `fix: scope static local assignment detection` |
| 4 | Consistency inherit-shadow scope-aware | developer | P1 | task-1 | task-2, task-3, task-5, task-7 | — | `fix: make inherit-shadow scope aware` |
| 5 | Admin API/Guard BC+mode contract | senior-developer | P1 | task-1 | task-2, task-3, task-4, task-7 | — | `feat: support inherit-main-chat mode api` |
| 6 | Admin UI 3-state control | developer | P1 | task-5 | — | — | `feat: add inherit-main-chat scope selector` |
| 7 | Docs/templates/examples | developer | P1 | task-1 | task-2, task-3, task-4, task-5 | — | `docs: document inherit-main-chat scope enum` |
| 8 | Tests + Grep-Audit | tester | P1 | task-1, task-2, task-3, task-4, task-5, task-6, task-7 | — | — | `test: cover inherit-main-chat scope matrix` |

### Task 1: Normalization/Scope-API + Resolver + Schema
**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/model_resolution.py` — `normalize_inherit_scope`, `inherit_scope_for_provider`, `is_inherit_active/all/orchestrator`, `role_inherits_main_chat` (§5.2) + inherit gate role-aware (IC-2/IC-3).
- Modify: `config/project-config.schema.json` — `model-inherit-main-chat` Wertdefinition akzeptiert bool oder Enum-String `off|all|orchestrator` (IC-1).
**Interfaces:** Spec §5.1-§5.3, §6.1 rows `model_resolution.py` + `schema.json`, IC-1..IC-3. **Produces:** kanonische Scope-API/Predicates für alle Consumer; Resolver entscheidet nur per `role_inherits_main_chat(scope, role)`. **Consumes:** bestehende `project_config.get("model-inherit-main-chat", {})`-Leseform; bestehende Resolver-Stage-1/2 Struktur.
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-concept-review M1 <fixed> → Task 1; RVW-concept-review M2 <fixed> → Task 1/2 (Matrix-Verbrauch)
**Verification:** `python3 -m pytest tests/test_model_inherit.py -q --basetemp=/var/tmp/agent-meta-pytest -k "inherit"` → grün für neue/aktualisierte Normalisierungs- und Resolver-Scoping-Fälle (TC-N1..N6, TC-R1..R4).
- [ ] Step 1: Tests für TC-N1..N6 und TC-R1..R4 in `tests/test_model_inherit.py` ergänzen/anpassen (fail first): `false->off`, `true->all`, exakte Strings akzeptiert, Aliase/Case/Typen abgelehnt, Role-Scoping.
- [ ] Step 2: In `scripts/lib/model_resolution.py` die zentrale API aus §5.2 implementieren (`InheritScope`, `normalize_inherit_scope`, `inherit_scope_for_provider`, `is_inherit_active/all/orchestrator`, `role_inherits_main_chat`); invalide Werte nicht truthy behandeln.
- [ ] Step 3: Inherit-Gate in `scripts/lib/model_resolution.py` (~1182-1189) auf `role_inherits_main_chat(scope, agent_role)` umstellen; `all` erbt für alle Rollen, `orchestrator` nur für Role-ID `orchestrator`, `off` nie.
- [ ] Step 4: `config/project-config.schema.json` für `model-inherit-main-chat` so erweitern, dass pro Providerwert bool oder Enum `"off"|"all"|"orchestrator"` erlaubt ist (keine Aliase); Beschreibung/Beispiele auf BC + Scope aktualisieren.
- [ ] Step 5: Lokale Verifikation ausführen (`pytest -k inherit`), Ergebnis als `verified:` notieren.
- [ ] Step 6: commit `feat: add inherit-main-chat scope normalization`

### Task 2: Config-Matrix + static_local_token_path scope-aware
**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/config.py` — `_validate_model_inheritance`, Routing-Conflict-Check, `_static_local_token_path`, Warntexte um `model-inherit-main-chat` scope-aware (IC-4, §5.4).
**Interfaces:** Spec §5.2, §5.4, §6.1 rows `config.py`, IC-4. **Produces:** deterministische Validierung nach Matrix (inkl. override-all/active-scope) und scope-aware static-local-token-Pfadwahl. **Consumes:** Normalisierungs-/Predicate-API aus Task 1.
**Depends on:** task-1
**Parallel with:** task-3, task-4, task-5, task-7
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-concept-review M2 <fixed> → Task 2
**Verification:** `python3 -m pytest tests/test_model_inherit.py tests/test_local_model_routing_validation.py tests/test_orchestrator_model_routing_config.py -q --basetemp=/var/tmp/agent-meta-pytest -k "inherit or routing or orchestrator"` → grün (TC-M1..M5, TC-C1..C3,C5).
- [ ] Step 1: Tests für TC-M1..M5 und TC-C1..C3,C5 ergänzen (fail first), inkl. `orchestrator+static` OK, `orchestrator+orchestrator-decides` OK, `all+orchestrator-decides` ERROR, override-all Konflikt nur bei aktivem Scope.
- [ ] Step 2: `_validate_model_inheritance` auf Normalisierung umstellen: bool/enum akzeptieren; `model-override-all` Konflikt nur wenn Scope aktiv (`all`/`orchestrator`), `off` erlaubt (TC-C3).
- [ ] Step 3: Routing-Conflict-Block (~3783-3812) umstellen: ERROR nur bei Scope `all` + `orchestrator-decides`; Scope `orchestrator` ist für `static` und `orchestrator-decides` gültig (F3).
- [ ] Step 4: `_static_local_token_path` (~3562-3588) scope-aware machen: nur Scope `all` supprimiert den lokalen static-token-Pfad wie bisher; Scope `orchestrator` supprimiert nicht (R5).
- [ ] Step 5: Warntexte (~2845-2875) scope-aware formulieren (kein "active" ohne Scope-Bedeutung, wo irreführend).
- [ ] Step 6: Lokale Verifikation ausführen, Ergebnis als `verified:` notieren.
- [ ] Step 7: commit `fix: enforce inherit-main-chat scope conflict matrix`

### Task 3: Variables `_has_static_local_assignment` scope-aware
**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/variables.py` — `_has_static_local_assignment` behandelt nur Scope `all` als globale Inherit-Suppression (IC-5, R5).
**Interfaces:** Spec §5.2, §5.4, §6.1 row `variables.py`, IC-5. **Produces:** Worker-static-local-Assignment-Erkennung bleibt unter Scope `orchestrator` korrekt (kein falsches Suppress). **Consumes:** Normalisierungs-/Predicate-API aus Task 1.
**Depends on:** task-1
**Parallel with:** task-2, task-4, task-5, task-7
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-concept-review R5 <fixed> → Task 3
**Verification:** `python3 -m pytest tests/test_model_inherit.py tests/test_model_range_consistency.py tests/test_local_model_routing_consistency.py -q --basetemp=/var/tmp/agent-meta-pytest -k "inherit or static_local or local_workers"` → grün (TC-C4, TC-R2/R3-Naheffekte).
- [ ] Step 1: Testfall ergänzen (fail first): `local-workers + scope orchestrator` ist gültig; `_has_static_local_assignment` liefert für Worker unter Scope `orchestrator` nicht fälschlich "global inherit suppress" (TC-C4/R5).
- [ ] Step 2: `_has_static_local_assignment` (~707-792) auf Normalisierung umstellen; nur `is_inherit_all(scope)` supprimiert global wie bisher; `orchestrator`/`off` supprimieren nicht.
- [ ] Step 3: Prüfen, dass keine andere Truthy-Stelle in `variables.py` den Key als globale All-Rollen-Inheritance behandelt (lokaler rg-Check).
- [ ] Step 4: Lokale Verifikation ausführen, Ergebnis als `verified:` notieren.
- [ ] Step 5: commit `fix: scope static local assignment detection`

### Task 4: Consistency inherit-shadow scope-aware
**Agent:** developer
**Files:**
- Modify: `scripts/lib/consistency/model_routing.py` — `model-collector.inherit-shadow` nur bei Scope `all` (IC-8, §5.5).
**Interfaces:** Spec §5.5, §6.1 row `model_routing.py`, IC-8. **Produces:** Shadow-Warnung nur für `all` + konfigurierte Collectors; kein False Positive für `orchestrator`/`off`. **Consumes:** Normalisierungs-/Predicate-API aus Task 1.
**Depends on:** task-1
**Parallel with:** task-2, task-3, task-5, task-7
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-concept-review M4 <fixed> → Task 4
**Verification:** `python3 -m pytest tests/test_local_model_routing_consistency.py tests/test_orchestrator_model_routing_consistency.py -q --basetemp=/var/tmp/agent-meta-pytest -k "inherit_shadow or inherit"` → grün (TC-S1..S4).
- [ ] Step 1: Tests für TC-S1..S4 ergänzen (fail first): `all`+Collectors => WARNING; `orchestrator`+Collectors => kein Shadow; `off`+Collectors => kein Shadow; Meldung nennt `all`/all-roles.
- [ ] Step 2: `model-collector.inherit-shadow`-Bedingung auf `is_inherit_all(scope)`/normalisierten Scope umstellen (kein truthy Check).
- [ ] Step 3: Warntext scope-aware anpassen ("scope `all` / all roles inherit main chat"), ohne False Positive bei `orchestrator`.
- [ ] Step 4: Lokale Verifikation ausführen, Ergebnis als `verified:` notieren.
- [ ] Step 5: commit `fix: make inherit-shadow scope aware`

### Task 5: Admin API/Guard BC+mode contract
**Agent:** senior-developer
**Files:**
- Modify: `scripts/admin-server.py` — `/api/model-inherit` POST/GET/read/serialization + Guard/Exclusive-Block-Handling für Scope-Enum (IC-6, F1, M3).
**Interfaces:** Spec §5.2, §5.3, §5.4, §10/F1, §6.1 rows `admin-server.py`, IC-6. **Produces:** BC-Request `{provider,enabled:bool}` + neuer Request `{provider,mode:"off"|"all"|"orchestrator"}` (mode gewinnt); `off`/false=delete-disable; Writes persistieren Enum-String für `all`/`orchestrator`; GET/read/response normalisieren auf effektiven Scope; Guard erlaubt bool oder kanonischen Enum-String und blockt active scope gegen `model-override-all`. **Consumes:** Normalisierungs-/Predicate-API aus Task 1; bestehende Endpoint-Shape/Fehlerklassen in `admin-server.py`.
**Depends on:** task-1
**Parallel with:** task-2, task-3, task-4, task-7
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-concept-review M3 <fixed> → Task 5
**Verification:** `python3 -m pytest tests/test_admin_orchestrator_model_routing.py tests/test_admin_server.py -q --basetemp=/var/tmp/agent-meta-pytest -k "model_inherit or inherit"` → grün (TC-A1..A9).
- [ ] Step 1: Tests für TC-A1..A9 ergänzen (fail first): legacy enabled true/false, mode off/all/orchestrator, mode-wins, invalid mode 400, normalized response, GET/read normalisiert bool/missing, off delete/empty-block, active-scope vs override-all Konflikt.
- [ ] Step 2: POST `/api/model-inherit` auf BC+mode Contract umstellen: `enabled` bool + `mode` enum akzeptieren, `mode` gewinnt, `enabled true->all`, `enabled false->off`.
- [ ] Step 3: Write-Semantik umstellen: `all`/`orchestrator` als kanonischer Enum-String persistieren; `off` entfernt Provider-Eintrag und leert/leert+entfernt Block wie bisher.
- [ ] Step 4: GET/read/serialization-Pfade für `model-inherit-main-chat` normalisieren (legacy bool/missing -> `off|all|orchestrator`), keine rohe ambige Bool-Form exponieren.
- [ ] Step 5: `_guard_model_block_write` / `MODEL_EXCLUSIVE_BLOCKS`-Handling scope-aware machen: bool oder kanonischer Enum-String akzeptiert; Konflikt mit `model-override-all` nur bei aktivem Scope (`all`/`orchestrator`), `off` erlaubt.
- [ ] Step 6: Lokale Verifikation ausführen, Ergebnis als `verified:` notieren.
- [ ] Step 7: commit `feat: support inherit-main-chat mode api`

### Task 6: Admin UI 3-state control
**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html` — Inherit-Control auf 3-State `Off | All roles | Orchestrator only` umstellen (IC-7, F5).
**Interfaces:** Spec §10/F5, IC-7, Admin-API-Contract aus Task 5. **Produces:** UI zeigt/liest normalisierten Scope, sendet `{provider, mode: ...}`, bildet legacy bool/missing korrekt ab. **Consumes:** `/api/model-inherit` Response-Shape aus Task 5.
**Depends on:** task-5
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-concept-review minor (API/UI contract) <fixed> → Task 6
**Verification:** `python3 -m pytest tests/test_admin_orchestrator_model_routing.py -q --basetemp=/var/tmp/agent-meta-pytest -k "inherit"` → grün; manueller Check: `rg -n "Orchestrator only|model-inherit" docs/ui/admin-ui.html` zeigt 3-State-Labels und `mode`-Payload.
- [ ] Step 1: UI-Testfall/Assertion (falls vorhanden) oder serverseitigen Contract-Test für UI-konsumierte Response ergänzen (TC-U2/U3-Contract); sonst Test-Fixture für Response-Mapping in bestehendem Admin-Test ergänzen (fail first).
- [ ] Step 2: `inheritEntries`/State-Mapping auf normalisierte Scope-Werte `off|all|orchestrator` umstellen (`true -> All roles`, `false/missing -> Off`).
- [ ] Step 3: 3-State Control (`Off | All roles | Orchestrator only`) einbauen; Auswahl sendet `api.post("/api/model-inherit", { provider, mode })`.
- [ ] Step 4: Status-/Toast-/Hilfetext auf Scope-Semantik aktualisieren (kein bool-only Wording).
- [ ] Step 5: Lokale Verifikation ausführen, Ergebnis als `verified:` notieren.
- [ ] Step 6: commit `feat: add inherit-main-chat scope selector`

### Task 7: Docs/templates/examples
**Agent:** developer
**Files:**
- Modify: `templates/configs/project.yaml.example` — Enum/BC/Matrix dokumentieren.
- Modify: `howto/configs/project.yaml.example` — Enum/BC/Matrix dokumentieren.
- Modify: `docs/guides/project.yaml.example` — Enum/BC/Matrix dokumentieren.
**Interfaces:** Spec §5.1-§5.5, §10/F1-F5, IC-9, AC-13. **Produces:** konsistente Beispiele/Doku für `off|all|orchestrator`, Bool-BC, Ziel-Case `orchestrator + orchestrator-decides`. **Consumes:** finaler Contract aus Task 1-5.
**Depends on:** task-1
**Parallel with:** task-2, task-3, task-4, task-5
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-concept-review minor (doc consistency) <fixed> → Task 7
**Verification:** `rg -n "model-inherit-main-chat|orchestrator-decides|off\|all\|orchestrator" templates/configs/project.yaml.example howto/configs/project.yaml.example docs/guides/project.yaml.example` → zeigt Enum + BC + Ziel-Case in allen drei Dateien.
- [ ] Step 1: Bestehende Beispiele in allen drei Dateien auf bool-only Stellen prüfen (fail-first Check: rg muss Ziel-Case noch nicht vollständig zeigen).
- [ ] Step 2: `model-inherit-main-chat` Kommentar/Beispiel auf kanonische Enum-Werte + Bool-Read-BC aktualisieren.
- [ ] Step 3: Ziel-Case dokumentieren: `orchestrator` + `model-routing: orchestrator-decides` (Orchestrator erbt Main-Chat, Worker routed/decided normal).
- [ ] Step 4: Konfliktfall dokumentieren: `all` + `orchestrator-decides` = ERROR; `orchestrator` nur Role `orchestrator` (nicht `orchestrator-iteration`).
- [ ] Step 5: Lokale Verifikation ausführen, Ergebnis als `verified:` notieren.
- [ ] Step 6: commit `docs: document inherit-main-chat scope enum`

### Task 8: Tests + Grep-Audit
**Agent:** tester
**Files:**
- Modify: `tests/test_model_inherit.py` — primäre Abdeckung für Normalisierung/Matrix/Resolver/Admin-BC laut Spec.
- Modify (nur falls Grep-Audit bool-only/truthy Assertionen für diesen Key findet): `tests/test_admin_orchestrator_model_routing.py`, `tests/test_admin_server.py`, `tests/test_admin_setup_mode.py`, `tests/test_config_null_blocks.py`, `tests/test_local_model_routing_consistency.py`, `tests/test_local_model_routing_validation.py`, `tests/test_model_range_consistency.py`, `tests/test_model_range_resolution.py`, `tests/test_orchestrator_model_routing_config.py`, `tests/test_orchestrator_model_routing_consistency.py`, `tests/test_orchestrator_model_routing.py`, `tests/test_provider_toml_transform.py`.
**Interfaces:** Spec §6.1 (Grep-Audit), §7 AC-1..AC-14, §7.1 TC-N/M/C/R/S/A/U, IC-10. **Produces:** reproduzierbare Testabdeckung + dokumentierter Grep-Audit-Nachweis (0 remaining raw truthy decision sites). **Consumes:** Implementierung aus Tasks 1-7.
**Depends on:** task-1, task-2, task-3, task-4, task-5, task-6, task-7
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** RVW-concept-review M1/M2/M3/M4 minors <fixed> → Task 8 (Regression/grep proof)
**Verification:** `python3 -m pytest tests/test_model_inherit.py tests/test_local_model_routing_validation.py tests/test_local_model_routing_consistency.py tests/test_orchestrator_model_routing_config.py tests/test_orchestrator_model_routing_consistency.py tests/test_admin_orchestrator_model_routing.py tests/test_admin_server.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; `rg -n "model-inherit-main-chat" scripts/lib scripts/admin-server.py docs/ui/admin-ui.html config/project-config.schema.json` + manuelle Sichtung liefert `0 remaining raw truthy decision sites`.
- [ ] Step 1: Testmatrix in `tests/test_model_inherit.py` auf AC-1..AC-14 / TC-N/M/C/R/S/A/U vervollständigen (fail first wo Lücke).
- [ ] Step 2: Grep-Audit ausführen: `rg -n "model-inherit-main-chat|inherit_main_chat" scripts/lib scripts/admin-server.py docs/ui/admin-ui.html config/project-config.schema.json templates/configs/project.yaml.example howto/configs/project.yaml.example docs/guides/project.yaml.example tests` und alle Truthy-/Bool-Annahmen markieren.
- [ ] Step 3: Betroffene andere Tests aus der Audit-Liste nur dort anpassen, wo sie bool-only Semantik für diesen Key hart verdrahten; keine unrelated Snapshots umbauen.
- [ ] Step 4: Verifikation ausführen: fokussierte pytest-Suite + grep-Audit-Ergebnis notieren (`0 remaining raw truthy decision sites` oder begründete Non-Decision-Site-Ausnahmen).
- [ ] Step 5: commit `test: cover inherit-main-chat scope matrix`

## Live-Verifikation

- Task 1 notiert nach dem Lauf `verified: python3 -m pytest tests/test_model_inherit.py -q --basetemp=/var/tmp/agent-meta-pytest -k "inherit" → <ergebnis>`.
- Task 2 notiert nach dem Lauf `verified: python3 -m pytest tests/test_model_inherit.py tests/test_local_model_routing_validation.py tests/test_orchestrator_model_routing_config.py -q --basetemp=/var/tmp/agent-meta-pytest -k "inherit or routing or orchestrator" → <ergebnis>`.
- Task 3 notiert nach dem Lauf `verified: python3 -m pytest tests/test_model_inherit.py tests/test_model_range_consistency.py tests/test_local_model_routing_consistency.py -q --basetemp=/var/tmp/agent-meta-pytest -k "inherit or static_local or local_workers" → <ergebnis>`.
- Task 4 notiert nach dem Lauf `verified: python3 -m pytest tests/test_local_model_routing_consistency.py tests/test_orchestrator_model_routing_consistency.py -q --basetemp=/var/tmp/agent-meta-pytest -k "inherit_shadow or inherit" → <ergebnis>`.
- Task 5 notiert nach dem Lauf `verified: python3 -m pytest tests/test_admin_orchestrator_model_routing.py tests/test_admin_server.py -q --basetemp=/var/tmp/agent-meta-pytest -k "model_inherit or inherit" → <ergebnis>`.
- Task 6 notiert nach dem Lauf `verified: python3 -m pytest tests/test_admin_orchestrator_model_routing.py -q --basetemp=/var/tmp/agent-meta-pytest -k "inherit" && rg -n "Orchestrator only|mode" docs/ui/admin-ui.html → <ergebnis>`.
- Task 7 notiert nach dem Lauf `verified: rg -n "model-inherit-main-chat|orchestrator-decides|off\|all\|orchestrator" templates/configs/project.yaml.example howto/configs/project.yaml.example docs/guides/project.yaml.example → <ergebnis>`.
- Task 8 notiert nach dem Lauf `verified: <fokussierte pytest-Suite> + rg-Audit → 0 remaining raw truthy decision sites (oder begründete Non-Decision-Site-Liste)`.
- „Grün angenommen" ist kein Beleg; jeder Task trägt sein beobachtetes Ergebnis.

## Self-Review

- Jeder Task mappt auf genau eine Rolle (`senior-developer`/`developer`/`tester`), jedes Akzeptanzkriterium ist über `Verification:`/TC-Referenzen messbar.
- Zehn Pflichtfelder vollständig in fester Reihenfolge, `Files:` vor `Interfaces:` in jedem Task.
- Dateiüberlappung in `Parallel with`-Gruppen ausgeschlossen: Welle 2 teilt `scripts/lib/config.py` / `scripts/lib/variables.py` / `scripts/lib/consistency/model_routing.py` / `scripts/admin-server.py` / die drei Example-YAMLs disjunkt; Welle 3/4 sequenziell. `Conflicts with` ist `—` (keine Widersprüche).
- Pro Phase genau ein PR + Gate: P1/PR-1, Gate = Tasks `success`, alle Verifikationen grün beobachtet, Grep-Audit 0 remaining raw truthy decision sites, offene Befunde keine.
- `pipeline_stages` deckt die plan-driven `implement`-Stage ab (`implement: 1`).
- Spec-Coverage: F1-F5 (§10) abgedeckt (Task 1/2/3/5/6/7/8); M1-M4 abgedeckt (Task 1/2/4/5/8); IC-1..IC-10 + §6.1 Sites/Audit abgedeckt (Tasks 1-8); AC-1..AC-14 + TC-N/M/C/R/S/A/U abgedeckt (Task-Mapping + Task 8); §5.2 API/Predicates (Task 1), §5.3 Read/Write/BC (Tasks 1/5/8), §5.4 Matrix (Tasks 2/3/5/8), §5.5 Shadow (Task 4/8).
- Scope-Grenzen eingehalten: keine neuen Routing-Modi, keine Auto-Migration-Rewrite, keine Aliase, kein `orchestrator-iteration`-Scope, Bool-Read-Compat forever, Enum-String-Writes only.
