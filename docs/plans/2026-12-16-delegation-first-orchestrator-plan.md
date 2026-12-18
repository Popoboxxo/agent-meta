---
plan-id: delegation-first-orchestrator
pipeline_stages:
  implement: 1
---
# Delegation-first Orchestrator mit Projekt-Option `orchestrator.delegation-first` Implementation Plan

> Status: APPROVED — freigegeben am 2026-12-17 (User-Entscheidungen OQ-1..OQ-8; Rev. 3)
> Rev.: 3 · Datum: 2026-12-16 (2026-12-17: User-Entscheidungen OQ-1..OQ-8 eingearbeitet, Kosten-Tier-Test entfällt, Status APPROVED)
> Klassifikation: **L / Bounded mit Review-Loop** — ca. 20 handgeschriebene Dateien inkl. Schema-/Config-Verdrahtung, 2 Szenarien und Doku-/Beispielpflege; plus generierte Promptfoo-Config und Template-Rebaseline.
> **Trace-Anker:** `spec-id: SPEC-delegation-first-orchestrator`
> **Spec:** `docs/specs/2026-12-16-delegation-first-orchestrator-spec.md` — `spec-id: SPEC-delegation-first-orchestrator`
> **Format-Vorbild:** `docs/plans/2026-12-15-hermes-plugin-and-provider-plan.md`

**Goal:** Der Orchestrator erhält ein Delegation-first-Promptverhalten (Direct-Read Policy, Research-Briefing-Format §6), der Explorer einen Briefing-Intake; beide Templates sind über die Projekt-Option `orchestrator.delegation-first` (boolean, Default `true`) gegated. Default rendert Delegation-first, `false` schaltet auf das bisherige Legacy-Promptverhalten zurück. Die Option wird in Schema, Variablen-Wiring und Standalone-Default verdrahtet, durch Tests, Szenarien `116-delegation-first-default`/`117-delegation-first-off`, Behavior-Eval und Doku-Beispiele abgesichert.

**Architecture:** Ein neuer boolescher Key `orchestrator.delegation-first` in `.meta-config/project.yaml` (Default `true`) wird in `config/project-config.schema.json` als Property `delegation-first` unter `orchestrator` deklariert und über `scripts/lib/config.py::_build_orch_variables` sowie `scripts/lib/variables.py` (`conditional_vars`) als Render-Variable `DELEGATION_FIRST_ENABLED` bereitgestellt; `scripts/lib/standalone.py` setzt sie auf `"true"`. `agents/1-generic/orchestrator.md` (Version `8.20.0`) und `agents/1-generic/explorer.md` (Version `1.6.0`) klammern ihre neuen Abschnitte in `{{#if DELEGATION_FIRST_ENABLED}}` und konservieren im `{{else}}`-Zweig das bisherige Legacy-Format. Tools (`Read`, `Write` und weitere) bleiben in beiden Zweigen erhalten. Rollen-Konfiguration, Orchestrator-Referenz, Doku-Beispiele, Behavior-Eval, Szenarien und Goldens werden nachgezogen.

**Tech Stack:** Python 3 (stdlib), PyYAML (dokumentierte Runtime-Ausnahme), pytest (`--basetemp=/var/tmp/agent-meta-pytest`), `scripts/sync.py` (`--validate`, `--dry-run`), `tests/scenarios/run.sh`, `scripts/gen_promptfoo_config.py`, Markdown/YAML/JSON.

## Ausführungs-Gate

- **Gate 1 — Spec + Plan `APPROVED`: ERFÜLLT (2026-12-17).** Spec (`Status: APPROVED`) und dieser Plan (`Status: APPROVED`) sind freigegeben; Tasks sind startbar.
- **Gate 2 — Offene Fragen OQ-1 bis OQ-8: ENTSCHIEDEN (2026-12-17).**
  - OQ-1 qualitative, weiche Heuristik: Koordinationsmetadaten, framework-eigene Infos, Pläne/Specs/Audits und einzelne Dateien/Verweise darf der Orchestrator selbst prüfen; große/lange Analysejobs und Suchen im Gesamtquellcode (Multi-Datei, Glob, Grep, Symbol-/Dependency-/Impact-Analysen) werden an `explorer` delegiert; bei Zweifel wird delegiert.
  - OQ-2 Explorer-Template wird geändert, gated über `DELEGATION_FIRST_ENABLED`, mit Briefing-Intake; der Legacy-Zweig bleibt unverändert.
  - OQ-3 kein neues Schema; der Research Brief wird auf `task-spec-v1` abgebildet.
  - OQ-4 statische Tests + Behavior-Katalog/Freshness-Prüfung + Szenarien 116/117; kein bezahlter LLM-Eval-Lauf.
  - OQ-5 bestehende direkte Lese-Verweise/Framework-Infos bleiben erlaubt; der Legacy-Zweig bei `false` bleibt inhaltlich unverändert (byte-identisch bis auf die Conditional-Zeilen).
  - OQ-6 KEIN Kosten-Tier-Test — Test und zugehörige Plan-Schritte entfallen ersatzlos.
  - OQ-7 globaler Default, pro Projekt in `.meta-config/project.yaml` überschreibbar; keine Provider-Overrides.
  - OQ-8 Standalone-Default `true`.

## Global Constraints

- **Option:** `orchestrator.delegation-first` ist ein boolescher Key mit Default `true`; global-only, kein Provider-Override in v1.
- **Gating:** Beide Templates kapseln die neuen Abschnitte in `{{#if DELEGATION_FIRST_ENABLED}}`; der `{{else}}`-Zweig ist das bisherige Legacy-Format ohne neue Marker und ohne neue Briefing-Felder.
- **Tools bleiben:** `Read`/`Write`/`Agent`/`TodoWrite`/`AskUserQuestion` (Orchestrator) und die Explorer-Tools bleiben in beiden Branches unverändert.
- **Schema-Property:** `config/project-config.schema.json` erhält genau die eine Property `delegation-first` unter `orchestrator` (boolean, default true); `tests/test_orchestrator_topology_docs.py` Allowlist `_AC26_ALLOWED_NEW_PROPERTY_PREFIXES` wird um `"orchestrator.delegation-first"` mit Kommentar ergänzt, `tests/fixtures/topology-golden/schema-property-paths.json` bleibt dadurch unverändert.
- **Kein Handoff-/Datenmodell-Eingriff:** keine neue Rolle, kein neues Handoff-Contract-Schema, keine Änderung der A2A-Datenform.
- **Provider-agnostisch:** kein `if provider == "Name"`; Steuerung über Config-Keys/Capabilities.
- **Szenarien sind Pflicht:** nach `tests/scenarios/registry.md:14-24` müssen `116-delegation-first-default` und `117-delegation-first-off` Configs, Asserts und Registry-Einträge erhalten.
- **Repo-Config unset:** `.meta-config/project.yaml` des Repos bleibt für den Key unset; der Default-true-Pfad wird selbst gerendert, der Opt-out-Pfad nur in Tests und Szenario 117.
- **Verifikationsumfang:** statische Tests + Katalog/Freshness + Szenarien 116/117, kein bezahlter LLM-Eval-Lauf (OQ-4).
- **Kein Kosten-Tier-Test:** der frühere Tier-Vergleichstest entfällt ersatzlos (OQ-6).
- **Doku-Index:** Status-Zelle der Spec-/Plan-Zeile in `docs/INDEX.md` auf `APPROVED (2026-12-17, OQ-1..OQ-8 entschieden) · Rev. 3` setzen; Link, Titel und Datum bleiben unverändert.
- **TDD und Konventionen:** roter Test zuerst, dann Implementierung, dann grüner Lauf; pytest mit `--basetemp=/var/tmp/agent-meta-pytest`; ein Commit pro Task, Conventional Commits, Englisch, erste Zeile ≤ 72 Zeichen, kein UTF-8-BOM; Tests grün vor Commit; der Planer führt kein Git aus.

## File Structure

Zählung gegen den Arbeitsstand: ca. 20 handgeschriebene Repo-Dateien plus generierte Promptfoo-Config und Template-Rebaseline. Jede Datei ist in genau einem `**Files:**`-Block unten als `Create:`/`Modify:` owned.

### Tasks 1–4 — Kerntemplates und Config-Option

- Create `tests/test_orchestrator_delegation_first.py` — vier Config-/Render-Tests (`test_delegation_first_default_on`, `test_delegation_first_opt_out`, `test_delegation_first_schema_default_true`, `test_delegation_first_standalone_default`) und fünf Contract-Tests (`test_orchestrator_tools_keep_read_write`, `test_orchestrator_prompt_has_delegation_first_policy`, `test_orchestrator_dispatch_brief_fields`, `test_explorer_briefing_and_output_contract`, `test_explorer_handoff_targets_include_orchestrator`). → IC-0, IC-1, IC-2, IC-3, IC-6, AC-1, AC-2, AC-3, AC-4, AC-12, AC-13
- Modify `config/project-config.schema.json` — Property `delegation-first` unter `orchestrator` (boolean, default true, Beschreibung). → IC-0, AC-11, AC-12
- Modify `scripts/lib/config.py` — `_build_orch_variables` liest `orch_config.get("delegation-first", True)` in `DELEGATION_FIRST_ENABLED`. → IC-0, AC-12
- Modify `scripts/lib/variables.py` — `DELEGATION_FIRST_ENABLED` in `conditional_vars` aufnehmen. → IC-0, AC-12
- Modify `scripts/lib/standalone.py` — `DELEGATION_FIRST_ENABLED = "true"`. → IC-0, AC-12
- Modify `tests/test_orchestrator_topology_docs.py` — Allowlist `_AC26_ALLOWED_NEW_PROPERTY_PREFIXES` um `"orchestrator.delegation-first"` mit Kommentar ergänzen; `tests/fixtures/topology-golden/schema-property-paths.json` unverändert. → IC-0, AC-11, AC-12
- Modify `agents/1-generic/orchestrator.md` — `{{#if DELEGATION_FIRST_ENABLED}}`/`{{else}}`, `### 1a. Delegation-first — Direct-Read Policy`, §6-Briefing, Version `8.20.0`. → IC-1, IC-2, AC-1, AC-2, AC-4, AC-7, AC-10
- Modify `agents/1-generic/explorer.md` — `{{#if DELEGATION_FIRST_ENABLED}}`/`{{else}}`, `## 1. Briefing intake`, Version `1.6.0`. → IC-3, AC-3, AC-7, AC-10

### Tasks 5–6 — Rollen/Referenz und Doku

- Modify `config/role-defaults.yaml` — `roles.explorer.handoff.target_roles` um `orchestrator` ergänzen (`[developer, ideation, code-reviewer, orchestrator]`), `output_contract`/`input_contracts` unverändert, keine neue Rolle, Handoff-Schema unverändert. → IC-4, AC-9
- Modify `agents/1-generic/_wf-orchestrator-reference.md` — Entscheidungstabelle und Option `orchestrator.delegation-first` (Default true; false = Legacy-Verhalten). → IC-5, AC-5
- Modify `docs/guides/project.yaml.example` — `orchestrator.delegation-first` mit Default true und Opt-out false. → IC-6, AC-15
- Modify `templates/configs/project.yaml.example` — `orchestrator.delegation-first` mit Default true und Opt-out false. → IC-6, AC-15
- Modify `README.md` — Common-keys-Tabelle um `orchestrator.delegation-first` mit Default true und Opt-out false. → IC-6, AC-15

### Tasks 7–8 — Behavior-Eval und Szenarien

- Modify `tests/routing-llm-eval/catalog.behavior.yaml` — Delegation-first-Fall. → IC-6, AC-6
- Modify `tests/routing-llm-eval/promptfooconfig.generated.yaml` — generierte Config aus dem Katalog nachziehen. → IC-6, AC-6
- Create `tests/scenarios/configs/116-delegation-first-default.project.yaml` — Key unset, Marker vorhanden. → IC-6, AC-14
- Create `tests/scenarios/asserts/116-delegation-first-default.sh` — Assert Marker/Default-Verhalten. → IC-6, AC-14
- Create `tests/scenarios/configs/117-delegation-first-off.project.yaml` — `orchestrator.delegation-first: false`, Legacy-Format. → IC-6, AC-14
- Create `tests/scenarios/asserts/117-delegation-first-off.sh` — Assert Marker fehlen, Legacy-Format, Tools bleiben. → IC-6, AC-14
- Modify `tests/scenarios/registry.md` — Einträge für 116 und 117. → IC-6, AC-14

### Tasks 9–11 — Rebaseline, Context-Ceilings, Abschluss

- Rebaseline-Liste (konkretisiert in Task 9): `tests/fixtures/slimming-golden/{orchestrator,explorer}.md`, `tests/fixtures/slimming-golden/README.md`, `tests/fixtures/compact-golden/orchestrator.md`, `tests/fixtures/topology-golden/orchestrator.*.md`, `tests/fixtures/topology-golden/README.md`, `standalone/agents/{orchestrator,explorer}.md`, `tests/fixtures/ac01-baseline/hashes.json`, `.meta-config/generated-file-hashes.json`/`context-hashes.json` soweit ausgewiesen, `tests/test_orchestrator_compact_sections.py` Rebaseline-Log; `tests/fixtures/topology-golden/schema-property-paths.json` bleibt unverändert. → IC-6, AC-8, AC-11
- Modify Context-Ceilings in den bestehenden Budget-/Pin-Dateien gemäß Task 10. → AC-8
- Modify `CHANGELOG.md` — Eintrag zur Delegation-first-Option. → Abschluss

## Task-Übersicht

| Task | Umfang | Commit |
|---|---|---|
| Task 1 | Rote Tests (`tests/test_orchestrator_delegation_first.py`) | `test: add failing tests for delegation-first config option` |
| Task 2 | Config-Option-Wiring (Schema, Variable, Standalone, Allowlist) | `feat: add orchestrator delegation-first config option` |
| Task 3 | Orchestrator-Template-Gating | `feat: add delegation-first direct-read policy to orchestrator` |
| Task 4 | Explorer-Template-Gating | `feat: accept research brief fields in explorer template` |
| Task 5 | Rollen-Config + Referenz-Doku | `docs: document delegation-first decision table in orchestrator reference` |
| Task 6 | Doku + Beispiele | `docs: document orchestrator delegation-first option` |
| Task 7 | Behavior-Eval | `test: add delegation-first behavior eval case` |
| Task 8 | Szenarien 116/117 + Registry | `test: add delegation-first config scenarios` |
| Task 9 | Rebaseline Goldens | `chore: rebaseline orchestrator and explorer render goldens` |
| Task 10 | Context-Ceilings | `chore: repin context budget ceilings after delegation-first prompt` |
| Task 11 | Changelog + Abschlussprüfung | `docs: document delegation-first orchestrator change` |

### Task 1: Rote Tests für Delegation-first und Config-Option

**Agent:** developer
**Files:**
- Create: `tests/test_orchestrator_delegation_first.py`
**Interfaces:** IC-0, IC-1, IC-2, IC-3, IC-6. **Produces:** vier Config-/Render-Tests (`test_delegation_first_default_on`, `test_delegation_first_opt_out`, `test_delegation_first_schema_default_true`, `test_delegation_first_standalone_default`) und fünf Contract-Tests (`test_orchestrator_tools_keep_read_write`, `test_orchestrator_prompt_has_delegation_first_policy`, `test_orchestrator_dispatch_brief_fields`, `test_explorer_briefing_and_output_contract`, `test_explorer_handoff_targets_include_orchestrator`). **Consumes:** `scripts/sync.py`-Render-Helfer und bestehende Template-Render-Tests als Muster.
**Depends on:** Gate 1 (Spec + Plan `APPROVED`, erfüllt 2026-12-17)

- [ ] Step 1: Tests rot schreiben: Default-an-Render des Orchestrators enthält `### 1a. Delegation-first — Direct-Read Policy` mit allen Markern (`Delegation-first`, `Direct-Read Policy`, `When in doubt, delegate.`, `coordination metadata`, `delegate to explorer`) und das §6-Briefing mit den sieben Pflichtfeldern (`TASK` max. 300 Zeichen, `CONTEXT`, `SCOPE`, `QUESTIONS`, `EXPECTED_OUTPUT`, `STOP_CONDITIONS`, `FOLLOW_UP`) samt erlaubter Direktlese-Ausnahmen (Koordinationsmetadaten, kurze Einzelprüfung, `direct-read-fallback`); Explorer-Default enthält `## 1. Briefing intake` mit `Research Brief`, `SCOPE`, `STOP_CONDITIONS` und hält `explorer-output-v1` (inklusive `COVERAGE`/`partial`-Verhalten) unverändert.
- [ ] Step 2: Opt-out-Test rot schreiben: Render mit `orchestrator.delegation-first: false` enthält keine neuen Marker und keine neuen Briefing-Felder, kein Briefing-Intake im Explorer, behält aber `Read`, `Write`, `Agent`, `TodoWrite`, `AskUserQuestion` im Orchestrator; `test_orchestrator_tools_keep_read_write` prüft die Tools in beiden Branches; `test_orchestrator_prompt_has_delegation_first_policy` und `test_explorer_handoff_targets_include_orchestrator` (target_roles enthält `orchestrator`) rot schreiben.
- [ ] Step 3: Schema-Test rot schreiben: Property `delegation-first` unter `orchestrator` existiert, `type == "boolean"`, `default is True`.
- [ ] Step 4: Standalone-Test rot schreiben: `DELEGATION_FIRST_ENABLED == "true"` im Standalone-Render-Kontext.
- [ ] Step 5: Verifikation: `python3 -m pytest tests/test_orchestrator_delegation_first.py -q --basetemp=/var/tmp/agent-meta-pytest` schlägt erwartungsgemäß fehl (rot).
- [ ] Step 6: Commit `test: add failing tests for delegation-first config option`.

**Acceptance:** AC-1, AC-2, AC-3, AC-4, AC-12, AC-13 als rote Tests vorhanden; keine Testabschwächung; die Szenario-/Doku-Aspekte folgen in eigenen Tasks.

### Task 2: Config-Option-Wiring

**Agent:** developer
**Files:**
- Modify: `config/project-config.schema.json`
- Modify: `scripts/lib/config.py`
- Modify: `scripts/lib/variables.py`
- Modify: `scripts/lib/standalone.py`
- Modify: `tests/test_orchestrator_topology_docs.py`
**Interfaces:** IC-0, AC-11, AC-12. **Produces:** Schema-Property `delegation-first` (boolean, default true, Beschreibung) unter `orchestrator`; `DELEGATION_FIRST_ENABLED` in `conditional_vars` (`scripts/lib/variables.py`) und in `_build_orch_variables` (`scripts/lib/config.py`) aus `orch_config.get("delegation-first", True)`; Standalone-Default `"true"` (`scripts/lib/standalone.py`); Allowlist-Eintrag `"orchestrator.delegation-first"` mit Kommentar in `_AC26_ALLOWED_NEW_PROPERTY_PREFIXES`. **Consumes:** `tests/test_orchestrator_delegation_first.py` aus Task 1, bestehende Variablen-Verdrahtung `ORCH_MODE_*` als Muster.
**Depends on:** Task 1

- [ ] Step 1: `config/project-config.schema.json` um Property `delegation-first` unter `orchestrator` ergänzen (type boolean, default true, Beschreibung Default/Opt-out); einzige Schema-Ergänzung.
- [ ] Step 2: `scripts/lib/variables.py` — `DELEGATION_FIRST_ENABLED` in das `conditional_vars`-Tupel aufnehmen.
- [ ] Step 3: `scripts/lib/config.py::_build_orch_variables` — `DELEGATION_FIRST_ENABLED` aus `orch_config.get("delegation-first", True)` setzen.
- [ ] Step 4: `scripts/lib/standalone.py` — `DELEGATION_FIRST_ENABLED = "true"` (Default-on auch im Standalone).
- [ ] Step 5: `tests/test_orchestrator_topology_docs.py` — `_AC26_ALLOWED_NEW_PROPERTY_PREFIXES` um `"orchestrator.delegation-first"` mit Kommentar ergänzen; prüfen, dass `tests/fixtures/topology-golden/schema-property-paths.json` unverändert bleibt.
- [ ] Step 6: Verifikation: `python3 -m pytest tests/test_orchestrator_delegation_first.py tests/test_orchestrator_topology_docs.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün für Schema-/Standalone-Tests; `python3 scripts/sync.py --validate` → rc 0.
- [ ] Step 7: Commit `feat: add orchestrator delegation-first config option`.

**Acceptance:** AC-11, AC-12: Schema-Property default true, Variable-Wiring, unset/true = enabled; Allowlist ergänzt; Schema-Pfad-Golden unverändert.

### Task 3: Orchestrator-Template-Gating

**Agent:** senior-developer
**Files:**
- Modify: `agents/1-generic/orchestrator.md`
**Interfaces:** IC-1, IC-2, AC-1, AC-2, AC-4, AC-7, AC-10. **Produces:** Version `8.20.0`; neuer Abschnitt `### 1a. Delegation-first — Direct-Read Policy` und neues §6-Briefing innerhalb von `{{#if DELEGATION_FIRST_ENABLED}}`; `{{else}}`-Zweig mit bisherigem Legacy-Format und -Verhalten ohne neue Marker/Briefing-Felder; Tool-Liste unverändert (`TodoWrite`, `Agent`, `Read`, `Write`, `AskUserQuestion`). **Consumes:** `DELEGATION_FIRST_ENABLED` aus Task 2.
**Depends on:** Task 2

- [ ] Step 1: Neuen `{{#if DELEGATION_FIRST_ENABLED}}`-Branch um `### 1a. Delegation-first — Direct-Read Policy` legen: Pflicht-Marker `Delegation-first`, `Direct-Read Policy`, `When in doubt, delegate.`, `coordination metadata` und `delegate to explorer`; erlaubte direkte Reads (eigene Koordinationsmetadaten und framework-eigene Infos inklusive `:89`, `:114`, `:332`, `:343`, `:390`, `_wf-orchestrator-reference.md`, eigene Extension, nötige `project.yaml`-Werte, Pläne/Specs/Audits, kurze Einzelprüfung eines genannten/zurückgemeldeten Pfads, blockierender Fallback mit Tracker-Vermerk `direct-read-fallback`), Heuristik (ein kurzer Einzelausschnitt pro Entscheidungsphase; alles mit mehr als einer Datei/Glob/Grep/Symbol/Dependency/Impact/Analyse wird delegiert), Rollen-Mapping und Write nur für eigene operationale Artefakte/Checkpoint-/Status-Dateien.
- [ ] Step 2: Im selben enabled-Branch das neue §6-Briefing mit allen sieben Pflichtfeldern (`TASK` eine Zeile max. 300 Zeichen, `CONTEXT` Branch/REQ-ID/vorherige Ergebnisse/Report/`checkpoint_ref`, `SCOPE` Read/Do not touch, `QUESTIONS`, `EXPECTED_OUTPUT`, `STOP_CONDITIONS`, `FOLLOW_UP`) und der Abbildung auf `task-spec-v1` (`t`/`ctx`/`con`/`refs`) ohne neues Schema formulieren.
- [ ] Step 3: `{{else}}`-Zweig mit dem bisherigen Legacy-Format/Verhalten (alte Vollform) füllen; sicherstellen, dass dort keine neuen Marker und keine neuen Briefing-Felder erscheinen und die Tool-Liste unverändert bleibt.
- [ ] Step 4: Frontmatter-Version auf `8.20.0` setzen; Tool-Liste in beiden Branches unverändert lassen (`Read`, `Write`, `Agent`, `TodoWrite`, `AskUserQuestion`).
- [ ] Step 5: Verifikation: `python3 -m pytest tests/test_orchestrator_delegation_first.py -k "default_on or opt_out" -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 6: Commit `feat: add delegation-first direct-read policy to orchestrator`.

**Acceptance:** AC-1, AC-2, AC-4, AC-7, AC-10: Orchestrator rendert Default-an neue Marker und Legacy bei `false`; Tools bleiben in beiden Branches.

### Task 4: Explorer-Template-Gating

**Agent:** developer
**Files:**
- Modify: `agents/1-generic/explorer.md`
**Interfaces:** IC-3, AC-3, AC-7, AC-10. **Produces:** Version `1.6.0`; `## 1. Briefing intake` mit Markern `Research Brief`, `SCOPE`, `STOP_CONDITIONS` in `{{#if DELEGATION_FIRST_ENABLED}}`; `{{else}}` unverändertes altes Explorer-Template-Verhalten ohne Briefing-Intake; Tool-Liste unverändert. **Consumes:** `DELEGATION_FIRST_ENABLED` aus Task 2, Briefing-Feldnamen aus Task 3.
**Depends on:** Task 3

- [ ] Step 1: `{{#if DELEGATION_FIRST_ENABLED}}`-Branch mit `## 1. Briefing intake` anlegen; `Research Brief`, `SCOPE`, `STOP_CONDITIONS` als Eingabefelder beschreiben, Antworten auf `QUESTIONS` der Reihe nach, Scope-Treue, `STATUS: partial` mit `COVERAGE`-Lücke bei Lücke/Mehrdeutigkeit, kompakte `explorer-output-v1`-Ausgabe (10–20 Zeilen, Felder `STATUS`, `RESULT`, `AFFECTED_FILES`, `PATTERNS`, `RISK_ZONES`, `COVERAGE`, `RECOMMENDED_APPROACH`, `ARTIFACTS`, `ERRORS`) ohne neue Felder und ohne Shell/Git/Tests/Urteile.
- [ ] Step 2: `{{else}}`-Zweig so belassen, dass das alte Explorer-Template-Verhalten unverändert bleibt (kein Briefing-Intake).
- [ ] Step 3: Frontmatter-Version auf `1.6.0` setzen; Tool-Liste unverändert lassen.
- [ ] Step 4: Verifikation: `python3 -m pytest tests/test_orchestrator_delegation_first.py -k "default_on or opt_out" -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 5: Commit `feat: accept research brief fields in explorer template`.

**Acceptance:** AC-3, AC-7, AC-10: Explorer-Default zeigt Briefing-Intake, Opt-out nicht; Tools bleiben.

### Task 5: Rollen-Config + Referenz-Doku

**Agent:** developer
**Files:**
- Modify: `config/role-defaults.yaml`
- Modify: `agents/1-generic/_wf-orchestrator-reference.md`
**Interfaces:** IC-4, IC-5, AC-5, AC-9. **Produces:** `roles.explorer.handoff.target_roles` um `orchestrator` ergänzt; Referenz-Abschnitt mit Entscheidungstabelle (direkt lesen versus Explorer-Delegation) und Option `orchestrator.delegation-first` (Default true; false = Legacy-Verhalten); keine neue Rolle, Handoff-Schema unverändert. **Consumes:** Beschlossene Semantik aus IC-0 bis IC-3.
**Depends on:** Task 4

- [ ] Step 1: `config/role-defaults.yaml` — `roles.explorer.handoff.target_roles` um `orchestrator` ergänzen (`[developer, ideation, code-reviewer, orchestrator]`); `output_contract: explorer-output-v1` und `input_contracts: [task-spec-v1]` bleiben unverändert; Modelle bleiben Orchestrator `balanced` und Explorer `fast`; keine neuen Contract-Namen/Rollen/Pipelines; Beschreibung nur optional um Delegation-first zusätzlich ergänzen.
- [ ] Step 2: `agents/1-generic/_wf-orchestrator-reference.md` — Delegation-first-Entscheidungstabelle dokumentieren (inklusive erlaubter direkter Reads, Rollen-Mapping und Explorer-Lücken-Routing an `git`/`test-executor`/`log-analyzer`/`code-reviewer`).
- [ ] Step 3: Im Referenz-Abschnitt die Option `orchestrator.delegation-first` mit Default `true` und Opt-out `false` (Legacy-Verhalten) dokumentieren.
- [ ] Step 4: Verifikation: `python3 scripts/sync.py --validate` → rc 0; `python3 scripts/consistency-check.py` → grün; `python3 -m pytest tests/test_orchestrator_delegation_first.py -k "explorer_handoff_targets_include_orchestrator or default_on or opt_out" -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 5: Commit `docs: document delegation-first decision table in orchestrator reference`.

**Acceptance:** AC-5, AC-9: Referenz enthält Entscheidungstabelle und Option; Rollen-Config ohne neue Rolle und ohne Handoff-Schema-Änderung, `orchestrator` steht in `roles.explorer.handoff.target_roles`.

### Task 6: Doku + Beispiele

**Agent:** developer
**Files:**
- Modify: `docs/guides/project.yaml.example`
- Modify: `templates/configs/project.yaml.example`
- Modify: `README.md`
**Interfaces:** IC-6, AC-15. **Produces:** Dokumentation von `orchestrator.delegation-first` mit Default `true` und Opt-out `false` in beiden Beispiel-Configs und in der Common-keys-Tabelle des README. **Consumes:** Schema-Property aus Task 2.
**Depends on:** Task 5

- [ ] Step 1: `docs/guides/project.yaml.example` — Beispiel-Eintrag `delegation-first: true` mit Kommentar Default true / Opt-out false.
- [ ] Step 2: `templates/configs/project.yaml.example` — denselben Beispiel-Eintrag ergänzen.
- [ ] Step 3: `README.md` — Common-keys-Tabelle um `orchestrator.delegation-first` mit Default `true` und Opt-out `false` ergänzen.
- [ ] Step 4: Verifikation: `grep -n "orchestrator.delegation-first\|delegation-first" docs/guides/project.yaml.example templates/configs/project.yaml.example README.md` liefert alle drei Fundstellen.
- [ ] Step 5: Commit `docs: document orchestrator delegation-first option`.

**Acceptance:** AC-15: alle drei Doku-/Beispielstellen dokumentieren Option und Default.

### Task 7: Behavior-Eval

**Agent:** developer
**Files:**
- Modify: `tests/routing-llm-eval/catalog.behavior.yaml`
- Modify: `tests/routing-llm-eval/promptfooconfig.generated.yaml`
**Interfaces:** IC-6, AC-6. **Produces:** Delegation-first-Fall im Behavior-Katalog; generierte Promptfoo-Config nachgezogen. **Consumes:** gerenderte Prompts aus Task 3/4.
**Depends on:** Task 6

- [ ] Step 1: Delegation-first-Fall in `tests/routing-llm-eval/catalog.behavior.yaml` ergänzen (Rolle `orchestrator`, Prompt mit Rechercheauftrag, erwartete Delegation an `explorer`).
- [ ] Step 2: `python3 scripts/gen_promptfoo_config.py` ausführen und `tests/routing-llm-eval/promptfooconfig.generated.yaml` aktualisieren; keine Handänderung der generierten Datei.
- [ ] Step 3: Verifikation: `python3 tests/routing-llm-eval/list_cases.py` listet den neuen Fall; `git diff` der generierten Datei zeigt nur den Katalog-Delta.
- [ ] Step 4: Commit `test: add delegation-first behavior eval case`.

**Acceptance:** AC-6: Katalog und generierte Config konsistent.

### Task 8: Szenarien 116/117 + Registry

**Agent:** developer
**Files:**
- Create: `tests/scenarios/configs/116-delegation-first-default.project.yaml`
- Create: `tests/scenarios/asserts/116-delegation-first-default.sh`
- Create: `tests/scenarios/configs/117-delegation-first-off.project.yaml`
- Create: `tests/scenarios/asserts/117-delegation-first-off.sh`
- Modify: `tests/scenarios/registry.md`
**Interfaces:** IC-6, AC-14. **Produces:** Szenario `116-delegation-first-default` (Key unset, Marker vorhanden) und `117-delegation-first-off` (`orchestrator.delegation-first: false`, Marker fehlen, Legacy-Format) mit Configs, Asserts und Registry-Einträgen. **Consumes:** `tests/scenarios/registry.md:14-24`, Task 2/3/4.
**Depends on:** Task 7

- [ ] Step 1: `tests/scenarios/configs/116-delegation-first-default.project.yaml` anlegen (Key unset) und `tests/scenarios/asserts/116-delegation-first-default.sh` mit Asserts auf Delegation-first-Marker (`### 1a. Delegation-first — Direct-Read Policy`, `Research Brief`, Explorer `## 1. Briefing intake`).
- [ ] Step 2: `tests/scenarios/configs/117-delegation-first-off.project.yaml` mit `orchestrator.delegation-first: false` anlegen und `tests/scenarios/asserts/117-delegation-first-off.sh` mit Asserts auf fehlende Marker, Legacy-Format und erhaltene Tools (`Read`, `Write`).
- [ ] Step 3: `tests/scenarios/registry.md` um die Einträge 116 und 117 ergänzen (Pflicht nach `:14-24`).
- [ ] Step 4: Verifikation: `tests/scenarios/run.sh 116 117` läuft grün.
- [ ] Step 5: Commit `test: add delegation-first config scenarios`.

**Acceptance:** AC-14: beide Szenarien existieren mit Config, Assert und Registry-Eintrag und laufen grün.

### Task 9: Rebaseline Goldens

**Agent:** developer
**Files:**
- Modify: `tests/fixtures/slimming-golden/orchestrator.md`, `tests/fixtures/slimming-golden/explorer.md`, `tests/fixtures/slimming-golden/README.md`
- Modify: `tests/fixtures/compact-golden/orchestrator.md`
- Modify: `tests/fixtures/topology-golden/orchestrator.*.md`, `tests/fixtures/topology-golden/README.md`
- Modify: `standalone/agents/orchestrator.md`, `standalone/agents/explorer.md`
- Modify: `tests/fixtures/ac01-baseline/hashes.json`
- Modify: `.meta-config/generated-file-hashes.json` und `.meta-config/context-hashes.json` soweit ausgewiesen
- Modify: `tests/test_orchestrator_compact_sections.py` (Rebaseline-Log)
- Nicht ändern: `tests/fixtures/topology-golden/schema-property-paths.json` (bleibt unverändert)
**Interfaces:** IC-6, AC-8, AC-11. **Produces:** rebaselinete Orchestrator-/Explorer-Render-Goldens nach Delegation-first-Änderung; unverändertes Schema-Pfad-Golden. **Consumes:** Template-Änderungen aus Task 3/4, Rebaseline-Helfer `scripts/rebaseline.py`.
**Depends on:** Task 8

- [ ] Step 1: Golden-Abweichungen erheben: `python3 scripts/rebaseline.py --check-only --root .` und rote Diffs bestätigen.
- [ ] Step 2: Goldens mit dem bestehenden Rebaseline-Helfer aktualisieren: `python3 scripts/rebaseline.py --reason "delegation-first orchestrator template change" --root .`; keine manuellen Massenedits.
- [ ] Step 3: Prüfen, dass `tests/fixtures/topology-golden/schema-property-paths.json` unverändert ist und die `*.md`-Goldens nur die erwarteten Delegation-first-/Explorer-Deltas tragen.
- [ ] Step 4: Verifikation: betroffene Golden-/Render-Tests grün; `python3 scripts/sync.py --validate` → rc 0.
- [ ] Step 5: Commit `chore: rebaseline orchestrator and explorer render goldens`.

**Acceptance:** AC-8, AC-11: Goldens konsistent rebaselined; Schema-Pfad-Golden unverändert; Validierung grün.

### Task 10: Context-Ceilings

**Agent:** developer
**Files:**
- Modify: `tests/test_context_budgets.py` (`FULL_BUDGET_CEILINGS`/`COMPACT_BUDGET_CEILINGS`)
**Interfaces:** AC-8. **Produces:** neu gepinnte Context-Ceilings nach der Delegation-first-Prompt-Erweiterung über `scripts/measure_context_repin.py`. **Consumes:** Goldens aus Task 9.
**Depends on:** Task 9

- [ ] Step 1: Messwerte erheben: `python3 scripts/measure_context_repin.py` ausführen und die neuen Orchestrator-/Explorer-Tokenwerte festhalten.
- [ ] Step 2: `tests/test_context_budgets.py` nachpinnen: `FULL_BUDGET_CEILINGS` und `COMPACT_BUDGET_CEILINGS` gemäß Messung aktualisieren; keine Absenkung bestehender Schutzgrenzen ohne Messwert.
- [ ] Step 3: Verifikation: `python3 -m pytest tests/test_context_budgets.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --validate` → rc 0.
- [ ] Step 4: Commit `chore: repin context budget ceilings after delegation-first prompt`.

**Acceptance:** AC-8: Ceilings passen zum neuen Prompt und sind durch Tests grün.

### Task 11: Changelog + Abschlussprüfung

**Agent:** developer
**Files:**
- Modify: `CHANGELOG.md`
**Interfaces:** alle ICs/ACs. **Produces:** Changelog-Eintrag zur Delegation-first-Änderung inklusive Option `orchestrator.delegation-first`; vollständige Abschlussprüfung. **Consumes:** Tasks 1–10.
**Depends on:** Task 10

- [ ] Step 1: `CHANGELOG.md` um Delegation-first-Orchestrator, Explorer-Briefing-Intake und Option `orchestrator.delegation-first` (Default true, opt-out false) ergänzen.
- [ ] Step 2: Gesamtverifikation: `python3 -m pytest tests/test_orchestrator_delegation_first.py tests/test_orchestrator_topology_docs.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --validate` → rc 0; `tests/scenarios/run.sh 116 117` → grün.
- [ ] Step 3: `python3 scripts/doc-index-check.py --index docs/INDEX.md` prüfen; `docs/INDEX.md` ist auf dem Stand `APPROVED (2026-12-17, OQ-1..OQ-8 entschieden) · Rev. 3` für Spec und Plan, Links/Titel/Datum unverändert.
- [ ] Step 4: Commit `docs: document delegation-first orchestrator change`.

**Acceptance:** AC-8, AC-12, AC-13, AC-14, AC-15 sind durch die Verifikation belegt; Changelog vollständig.

## Self-Review — AC-Mapping (AC-1 bis AC-15 auf Tasks 1 bis 11)

| AC | Abgedeckt durch Tasks |
|---|---|
| AC-1 | Task 1, Task 3 |
| AC-2 | Task 1, Task 3 |
| AC-3 | Task 1, Task 4 |
| AC-4 | Task 1, Task 3 |
| AC-5 | Task 5 |
| AC-6 | Task 7 |
| AC-7 | Task 1, Task 3, Task 4 |
| AC-8 | Task 9, Task 10, Task 11 |
| AC-9 | Task 5 |
| AC-10 | Task 3, Task 4 |
| AC-11 | Task 2, Task 9 |
| AC-12 | Task 1, Task 2 |
| AC-13 | Task 1, Task 3, Task 4 |
| AC-14 | Task 8, Task 11 |
| AC-15 | Task 6 |

Alle Acceptance Criteria aus der Spec sind genau einem oder mehreren Tasks zugeordnet. Klarstellung: Es wird kein Tool entfernt (`Read`/`Write` bleiben in beiden Branches), es entsteht keine neue Rolle, es gibt keinen Handoff-/Datenmodell-Eingriff, die Config-Property `orchestrator.delegation-first` ist die einzige Schema-Ergänzung, und `orchestrator` wird neu in `roles.explorer.handoff.target_roles` aufgenommen. Die Option ist global-only (kein Provider-Override in v1), Default `true`; der Legacy-Zweig bei `false` bleibt über `{{else}}` erhalten.
