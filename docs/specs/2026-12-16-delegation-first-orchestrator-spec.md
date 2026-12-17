# Delegation-first Orchestrator mit Projekt-Option `orchestrator.delegation-first` — Spec

> Status: APPROVED — freigegeben am 2026-12-17 (User-Entscheidungen OQ-1..OQ-8).
> `spec-id: SPEC-delegation-first-orchestrator`
> Datum: 2026-12-16 · Rev. 3 (2026-12-17: User-Entscheidungen OQ-1..OQ-8 eingearbeitet, Kosten-Tier-Test entfällt, Status APPROVED)
> **Klassifikation:** **L / Bounded mit Review-Loop** — ca. 20 handgeschriebene Dateien (inkl. Schema-/Config-Verdrahtung, 2 Szenarien, Doku-/Beispielpflege), plus generierte Promptfoo-Config und Template-Rebaseline; kein Handoff-/Datenmodell-Eingriff, keine neue Rolle.
> **Bezug:** `agents/1-generic/orchestrator.md`, `agents/1-generic/explorer.md`, `agents/1-generic/_wf-orchestrator-reference.md`, `config/project-config.schema.json`, `docs/guides/project.yaml.example`, `templates/configs/project.yaml.example`, `README.md`, `tests/scenarios/registry.md:14-24`.
> **Diese Spec enthält keinen Produktivcode** — nur Verträge, Config-Keys, Gating, Dateilisten und Acceptance Criteria.

## Problem

Die Rolle des Orchestrators ist als Router deklariert, aber seine Fähigkeiten und Prompt-Verweise laden zu direktem Lesen ein. Belegte Punkte im Arbeitsstand:

- Die Orchestrator-Persona sagt „Router, not Worker. Execute nothing directly." (`agents/1-generic/orchestrator.md:18`) und verbietet ausdrücklich, Recherche selbst zu betreiben (`:497`: „do research/design/meta yourself").
- Trotzdem enthält das Frontmatter `Read` und `Write` (`agents/1-generic/orchestrator.md:7-12`) sowie direkte Lese-Verweise an mehreren Stellen (`:89`, `:114`, `:332`, `:343`, `:390`).
- Das Modell-Tier des Orchestrators ist `balanced` (`config/role-defaults.yaml:17`); der Explorer ist `fast` (`config/role-defaults.yaml:1808`) und liefert einen strukturierten `explorer-output-v1` (`agents/1-generic/explorer.md:48-58`, `:100-111`).
- `roles.explorer.handoff.target_roles` nennt `developer`, `ideation` und `code-reviewer`, aber nicht `orchestrator` (`config/role-defaults.yaml:1830-1833`); der Orchestrator kann also nicht als regulärer Empfänger eines Explorer-Outputs geführt werden.
- Das Pflicht-Context-Format (`agents/1-generic/orchestrator.md:276-289`) kennt `TASK`, `CONTEXT`, `CONSTRAINTS` und `EXPECTED_OUTPUT`, aber nicht `SCOPE`, `QUESTIONS`, `STOP_CONDITIONS` oder `FOLLOW_UP`.

Der Orchestrator liest daher Dateien und Codebase-Ausschnitte direkt über `Read`/`Grep`/`Glob`, statt Recherche an `explorer` zu delegieren. Das widerspricht seiner Rolle als Router und verbraucht Kontextfenster für Rohtreffer, die ein spezialisierter Rechercheagent verdichten sollte. Zusätzlich fehlt dem `explorer` ein explizites Eingabeformat, mit dem der Orchestrator Ziel, Scope und Abbruchkriterien kanonisch übergeben kann.

**Fehlende Projekt-Option:** Es gibt keine Möglichkeit, das Delegation-first-Verhalten projektweit zu steuern. Gefordert ist die boolesche Option `orchestrator.delegation-first` (Default `true`). Der Default rendert Delegation-first-Verhalten (Direct-Read Policy, Briefing-Format im Orchestrator, Briefing-Intake im Explorer); `false` schaltet auf das bisherige Legacy-Promptverhalten zurück. Beide Zweige müssen in gerenderten Prompts prüfbar sein, ohne dass Tools aus der Tool-Liste verschwinden.

### Ziel

1. **Orchestrator-Template:** Ein neuer Abschnitt `### 1a. Delegation-first — Direct-Read Policy` definiert, wann der Orchestrator direkt lesen darf und wann er Recherche an `explorer` delegiert.
2. **Briefing-Format:** Ein neues §6-Briefing im Orchestrator liefert ein kanonisches `Research Brief`-Format mit den sieben Pflichtfeldern `TASK` (eine Zeile, max. 300 Zeichen), `CONTEXT` (Branch, REQ-ID, vorherige Ergebnisse/Report/`checkpoint_ref`), `SCOPE` (Read / Do not touch), `QUESTIONS`, `EXPECTED_OUTPUT`, `STOP_CONDITIONS` und `FOLLOW_UP`. Das Briefing wird auf `task-spec-v1` (`t`/`ctx`/`con`/`refs`) abgebildet, ohne neues Schema. Das Explorer-Ergebnis bleibt `explorer-output-v1` (`STATUS`, `RESULT`, `AFFECTED_FILES`, `PATTERNS`, `RISK_ZONES`, `COVERAGE`, `RECOMMENDED_APPROACH`, `ARTIFACTS`, `ERRORS`); es entsteht keine neue Rolle, die bestehenden Rollen decken die Arbeitsklassen, der günstige Agent ist über die bestehenden Tiers abgebildet (Orchestrator `balanced`, Explorer `fast`), Kontextökonomie und die bestehenden Review-/DoD-Gates bleiben. Ein Follow-up an einen beendeten Worker ist ausgeschlossen; Folgeaufträge laufen als frischer Dispatch mit vorherigem Report/`checkpoint_ref`.
3. **Explorer-Template:** Der `explorer` erhält einen Briefing-Intake-Abschnitt, der `Research Brief`, `SCOPE` und `STOP_CONDITIONS` als Eingabeformat liest.
4. **Rollen-Konfiguration und Referenz:** `config/role-defaults.yaml` und `agents/1-generic/_wf-orchestrator-reference.md` beschreiben Delegation-first und die Entscheidungstabelle; die Referenz dokumentiert zusätzlich die Option `orchestrator.delegation-first`. `roles.explorer.handoff.target_roles` wird um `orchestrator` ergänzt.
5. **Behavior-Eval:** Ein Verhaltensfall im Behavior-Eval-Katalog prüft Delegation-first-Verhalten; die generierte Promptfoo-Config wird nachgezogen; die Metriken werden ohne neue Instrumentierung aus `EVAL_STRUCTURED_OUTPUT` definiert.
6. **Render-Schutz:** Default-an- und Opt-out-Render sind durch Tests, Goldens und Szenarien abgesichert; der Legacy-Zweig bleibt ohne neue Marker und Briefing-Felder.
7. **Orchestrator-Option `orchestrator.delegation-first`:** Boolescher Config-Key mit Default `true`, abschaltbar per `false`; Schema-Property in `config/project-config.schema.json`, Variable `DELEGATION_FIRST_ENABLED` in `scripts/lib/variables.py` und `scripts/lib/config.py::_build_orch_variables`, Standalone-Default `true` in `scripts/lib/standalone.py`; Default- und Opt-out-Render in Orchestrator- und Explorer-Template über `{{#if DELEGATION_FIRST_ENABLED}}`/`{{else}}`; Szenarien `116-delegation-first-default` und `117-delegation-first-off`; Doku- und Beispielpflege.

### Nicht-Ziele

- **N1 — Keine neue Rolle** und keine Änderung der Rollenliste; die bestehenden Rollen decken die Arbeitsklassen.
- **N2 — Kein Eingriff in Handoff-Vertragsschemata oder das A2A-Datenmodell.**
- **N3 — Kein Provider-Override für die Option in v1 (nur global);** Provider-Unterschiede bleiben über Config-Daten/Capabilities geregelt.
- **N4 — Kein neues Handoff-/Datenmodell-Schema;** das Config-Schema erhält genau die eine boolesche Property `orchestrator.delegation-first` (IC-0).
- **N5 — Keine Laufzeiterzwingung** von Delegation-first; das Verhalten ist Prompt-Guidance und wird durch Render-/Config-Tests abgesichert.

## Interface Contracts

### IC-0 — Orchestrator-Option `orchestrator.delegation-first`

- **Schema:** `config/project-config.schema.json` — neue Property `delegation-first` unter `orchestrator`, `type: boolean`, `default: true`, mit Beschreibung. Es ist die einzige Schema-Ergänzung.
- **Variable:** `scripts/lib/variables.py` — `DELEGATION_FIRST_ENABLED` in das `conditional_vars`-Tupel aufnehmen; `scripts/lib/config.py::_build_orch_variables` setzt den Wert aus `orch_config.get("delegation-first", True)` (als `"true"`/`"false"` für die Conditional-Render-Schicht).
- **Standalone:** `scripts/lib/standalone.py` setzt `DELEGATION_FIRST_ENABLED` auf `"true"` (Default-on auch im Standalone-Render).
- **Topologie-Doku-Allowlist:** `tests/test_orchestrator_topology_docs.py` — `_AC26_ALLOWED_NEW_PROPERTY_PREFIXES` um `"orchestrator.delegation-first"` mit Kommentar ergänzen; `tests/fixtures/topology-golden/schema-property-paths.json` bleibt dadurch unverändert.
- **Verhaltenstabelle:**

| Wert in `.meta-config/project.yaml` | Effektiver Wert | Gerenderter Zweig |
|---|---|---|
| Key unset | `true` (Default) | `{{#if DELEGATION_FIRST_ENABLED}}` — Delegation-first |
| `orchestrator.delegation-first: true` | `true` | `{{#if DELEGATION_FIRST_ENABLED}}` — Delegation-first |
| `orchestrator.delegation-first: false` | `false` | `{{else}}` — Legacy-Promptverhalten |

- **Fehlerpfade:** nicht-boolescher Wert wird vom Schema abgewiesen; ein unbekannter Key bleibt Schema-Fehler.

### IC-1 — Orchestrator-Template: Delegation-first Direct-Read Policy

- **Datei:** `agents/1-generic/orchestrator.md`, Version `8.20.0`.
- **Gating:** Der neue Abschnitt `### 1a. Delegation-first — Direct-Read Policy` steht innerhalb von `{{#if DELEGATION_FIRST_ENABLED}}`. Der `{{else}}`-Zweig konserviert das bisherige Legacy-Format und -Verhalten (inklusive Vollform und Tool-Liste) ohne neue Marker und ohne neue Briefing-Felder.
- **Pflicht-Marker (enabled):** `Delegation-first`, `Direct-Read Policy`, `When in doubt, delegate.`, `coordination metadata`, `delegate to explorer`.
- **Erlaubte direkte Reads (OQ-1, qualitativ):** eigene Koordinationsmetadaten (Routing-/Pipeline-Details, `agents/1-generic/_wf-orchestrator-reference.md`, eigene Extension, nötige `project.yaml`-Werte), framework-eigene Infos, Pläne/Specs/Audits sowie einzelne Dateien/Verweise (kurze Einzelprüfung eines genannten/zurückgemeldeten Pfads), plus blockierender Fallback mit Tracker-Vermerk `direct-read-fallback`. Die bestehenden direkten Verweise `:89`, `:114`, `:332`, `:343`, `:390` sind ausdrücklich erlaubte Framework-/Koordinationsinfos (offene Fragen/Status gelten im enabled-Zweig).
- **Heuristik (weich, qualitativ):** Große/lange Analysejobs und Suchen im Gesamtquellcode (Multi-Datei, Glob, Grep, Symbol-, Dependency-, Impact- oder Analyse-Aufwand) werden an `explorer` delegiert; bei Zweifel wird delegiert. `When in doubt, delegate.`
- **Rollen-Mapping:** `explorer` für Recherche; `log-analyzer`/`test-executor`/`tester` für Logs/Tests; `git` für Git; `documenter`/`technical-writer` für Doku/Reports; `concept-*`/`planner` für Specs/Pläne; `code-reviewer`/`validator` für Urteile.
- **Write:** nur für eigene operationale Artefakte, Checkpoint- und Status-Dateien.
- **Tools:** `Read`, `Write`, `Agent`, `TodoWrite`, `AskUserQuestion` bleiben in der Tool-Liste in **beiden** Zweigen unverändert erhalten.
- **Fehlerpfade:** keine Runtime-Fehler; Prompt-Guidance.

### IC-2 — Orchestrator-Template: Briefing-Format §6

- **Datei:** `agents/1-generic/orchestrator.md`.
- **Gating:** Das neue §6-Briefing steht ebenfalls innerhalb von `{{#if DELEGATION_FIRST_ENABLED}}`; im `{{else}}`-Zweig bleibt das Legacy-Format unverändert, ohne die neuen Briefing-Felder.
- **Format:** `Research Brief` mit allen sieben Pflichtfeldern:
  - `TASK` — eine Zeile, max. 300 Zeichen,
  - `CONTEXT` — Branch, REQ-ID, vorherige Ergebnisse/Report/`checkpoint_ref`,
  - `SCOPE` — Read / Do not touch,
  - `QUESTIONS` — zu beantwortende Fragen in Reihenfolge,
  - `EXPECTED_OUTPUT` — messbares Ergebnis,
  - `STOP_CONDITIONS` — Abbruchkriterien bei Lücke oder Mehrdeutigkeit,
  - `FOLLOW_UP` — Regel für Anschlussarbeit.
- **A2A-Abbildung:** Die sieben Felder werden auf `task-spec-v1` (`t`/`ctx`/`con`/`refs`) abgebildet; es entsteht kein neues Schema. `Research Brief` entspricht `t`, `CONTEXT`/`SCOPE`/`QUESTIONS`/`STOP_CONDITIONS`/`FOLLOW_UP` entsprechen `ctx`/`con`/`refs`, `EXPECTED_OUTPUT` entspricht `con`/Erwartungsvertrag.
- **Fehlerpfade:** fehlendes Briefing-Feld ⇒ Dispatch unvollständig; fehlendes Rollen-Ziel ⇒ fail-closed an `main_chat`; `STATUS: partial|failed` ⇒ bestehende Barrier-/Retry-Regeln. Follow-up-Regel: kein Follow-up an einen beendeten Worker; neuer frischer Dispatch mit vorherigem Report/`checkpoint_ref`.

### IC-3 — Explorer-Template: Briefing intake

- **Datei:** `agents/1-generic/explorer.md`, Version `1.6.0`.
- **Gating:** Der neue Abschnitt `## 1. Briefing intake` mit den Markern `Research Brief`, `SCOPE` und `STOP_CONDITIONS` steht innerhalb von `{{#if DELEGATION_FIRST_ENABLED}}`. Im `{{else}}`-Zweig bleibt das alte Explorer-Template-Verhalten unverändert (kein Briefing-Intake).
- **Inhalt (enabled):** Der Explorer liest das `Research Brief`-Format, beantwortet `QUESTIONS` der Reihe nach, bleibt innerhalb von `SCOPE`, stoppt bei Lücke oder Mehrdeutigkeit mit `STATUS: partial` und ausgewiesener `COVERAGE`-Lücke und gibt `explorer-output-v1` kompakt (10–20 Zeilen) zurück. Er bleibt read-only für Code, führt keine Shell/Git/Tests aus, fällt keine Urteile und ergänzt keine neuen Output-Felder.
- **Tools:** Die bestehende Explorer-Tool-Liste bleibt in beiden Zweigen unverändert.
- **Fehlerpfade:** fehlende Briefing-Felder werden als Lücke gemeldet; keine stille Annahme.

### IC-4 — Rollen-Konfiguration

- **Datei:** `config/role-defaults.yaml`.
- **Kontrakt:** `roles.explorer.handoff.target_roles` wird um `orchestrator` ergänzt: `[developer, ideation, code-reviewer, orchestrator]`. `output_contract: explorer-output-v1` und `input_contracts: [task-spec-v1]` bleiben unverändert; die Modelle bleiben Orchestrator `balanced` und Explorer `fast`; keine neuen Contract-Namen, Rollen oder Pipelines. Die Orchestrator-Beschreibung kann Delegation-first optional zusätzlich erwähnen; keine Handoff-Schema-Änderung.
- **Grenzen des Explorers:** Lücken, die kein Shell/Tests/Git, keine Code-Änderung und kein Urteil erlauben, werden an `git`, `test-executor`, `log-analyzer` oder `code-reviewer` geroutet.
- **Fehlerpfade:** keine; Validierung über bestehende `role-defaults.yaml`-Prüfungen und `scripts/consistency-check.py`.

### IC-5 — Referenz-Dokumentation

- **Datei:** `agents/1-generic/_wf-orchestrator-reference.md`.
- **Kontrakt:** Ein Referenz-Abschnitt dokumentiert die Delegation-first-Entscheidungstabelle (direkt lesen versus an `explorer` delegieren) und zusätzlich die Option `orchestrator.delegation-first` mit Default `true`; `false` bedeutet Legacy-Verhalten.
- **Fehlerpfade:** keine.

### IC-6 — Tests, Behavior-Eval, Szenarien und Doku-Beispiele

- **Testdatei:** neu `tests/test_orchestrator_delegation_first.py` mit mindestens:
  - `test_delegation_first_default_on` (Key unset und `true` ⇒ Marker vorhanden),
  - `test_delegation_first_opt_out` (`false` ⇒ Legacy-Zweig, keine Marker, keine neuen Briefing-Felder, Explorer ohne Briefing-Intake, `Read`/`Write` bleiben),
  - `test_delegation_first_schema_default_true` (Schema-Property `delegation-first` type boolean, default `true`),
  - `test_delegation_first_standalone_default` (Standalone setzt `DELEGATION_FIRST_ENABLED` auf `"true"`),
  - `test_orchestrator_tools_keep_read_write`,
  - `test_orchestrator_prompt_has_delegation_first_policy`,
  - `test_orchestrator_dispatch_brief_fields`,
  - `test_explorer_briefing_and_output_contract`,
  - `test_explorer_handoff_targets_include_orchestrator`.
- **Verifikationsumfang (OQ-4):** statische Tests + Behavior-Katalog-/Freshness-Prüfung + Szenarien 116/117; kein bezahlter LLM-Eval-Lauf.
- **Bestehende Tests:** `tests/test_orchestrator_topology_docs.py` Allowlist `_AC26_ALLOWED_NEW_PROPERTY_PREFIXES` um `"orchestrator.delegation-first"` mit Kommentar; `tests/fixtures/topology-golden/schema-property-paths.json` bleibt unverändert.
- **Behavior-Eval:** Katalog `tests/routing-llm-eval/catalog.behavior.yaml` erhält einen Delegation-first-Fall; `tests/routing-llm-eval/promptfooconfig.generated.yaml` wird generiert nachgezogen. Metriken ohne neue Instrumentierung, definiert aus `EVAL_STRUCTURED_OUTPUT` (`tests/routing-llm-eval/provider-opencode.sh:126-165`): `direct_repo_reads` = Anzahl `tool_events` mit `tool` in {`Read`, `Grep`, `Glob`}; `delegation_rate` = `spawn_attempts / (spawn_attempts + direct_repo_reads)`; `direct_read_share` = `direct_repo_reads / (spawn_attempts + direct_repo_reads)`. Hinweis: `provider-claude.sh` liefert leeres `tool_events`. Kein LLM-Lauf in CI; ein bezahlter Lauf erfolgt nur mit Freigabe.
- **Szenarien (Pflicht nach `tests/scenarios/registry.md:14-24`):** neu
  - `tests/scenarios/configs/116-delegation-first-default.project.yaml` (Key unset, Marker vorhanden) + `tests/scenarios/asserts/116-delegation-first-default.sh`,
  - `tests/scenarios/configs/117-delegation-first-off.project.yaml` (`orchestrator.delegation-first: false`, Marker fehlen, Legacy-Format) + `tests/scenarios/asserts/117-delegation-first-off.sh`,
  - Registry-Einträge in `tests/scenarios/registry.md`.
- **Doku und Beispiele:** `docs/guides/project.yaml.example`, `templates/configs/project.yaml.example` und `README.md` (Common-keys-Tabelle) dokumentieren `orchestrator.delegation-first` mit Default `true` und Opt-out `false`.
- **Rebaseline und Ceilings:** Goldens über `scripts/rebaseline.py`, Context-Ceilings über `scripts/measure_context_repin.py`.
- **Fehlerpfade:** rote Tests vor Implementierung; Szenarien liefern bei Abweichung Exit-Code ungleich null.

## Datenfluss

1. Anfrage trifft beim Orchestrator ein.
2. Klassifikation: direkter Zugriff erfolgt nur auf Koordinationsmetadaten; alles Weitere wird als Dispatch klassifiziert.
3. Briefing bauen und auf `task-spec-v1` (`t`/`ctx`/`con`/`refs`) abbilden.
4. Dispatch an `explorer` über den Background-/Barrier-Contract.
5. Kompakten Report konsumieren (`STATUS`/`COVERAGE`/`ERRORS`/`ARTIFACTS`/`checkpoint_ref`).
6. Follow-up als frischer Dispatch mit vorherigem Report/`checkpoint_ref`.
7. Übergabe an `planner`/`concept-*`/`developer`/Review; Verifikation über Tests, Behavior-Eval und Metrikdefinitionen; ohne Zielrolle fail-closed an `main_chat` ohne Spezialagent. Der Orchestrator liest Rohdateien nicht selbst.

## Acceptance Criteria

- **AC-1:** Default-an (`orchestrator.delegation-first` unset oder `true`) rendert im Orchestrator den Delegation-first-Abschnitt und das neue Briefing-Format; `Read`/`Write`/`Agent`/`TodoWrite`/`AskUserQuestion` bleiben in beiden Branches erhalten.
- **AC-2:** `### 1a. Delegation-first — Direct-Read Policy` ist im enabled-Branch mit den Markern `Delegation-first`, `Direct-Read Policy`, `When in doubt, delegate.`, `coordination metadata` und `delegate to explorer` vorhanden und im Legacy-Branch nicht.
- **AC-3:** `explorer` rendert bei Default an `## 1. Briefing intake` mit `Research Brief`, `SCOPE` und `STOP_CONDITIONS`; das Ergebnis bleibt `explorer-output-v1`.
- **AC-4:** Das neue §6-Briefing-Format ist im enabled-Branch des Orchestrators mit den sieben Pflichtfeldern `TASK`, `CONTEXT`, `SCOPE`, `QUESTIONS`, `EXPECTED_OUTPUT`, `STOP_CONDITIONS`, `FOLLOW_UP` vorhanden, bildet auf `task-spec-v1` (`t`/`ctx`/`con`/`refs`) ab und ändert das Config-Schema nicht (einzige Schema-Ergänzung bleibt die Option aus AC-12).
- **AC-5:** `_wf-orchestrator-reference.md` dokumentiert Delegation-first-Entscheidungstabelle und Option `orchestrator.delegation-first` (Default `true`; `false` = Legacy-Verhalten) im Default-an-Sinn; der Legacy-Zweig zeigt die Option nicht als Delegation-first-Marker.
- **AC-6:** Der Behavior-Eval-Katalog enthält den Delegation-first-Fall; die generierte Promptfoo-Config ist konsistent nachgezogen; die Metrikdefinitionen aus `EVAL_STRUCTURED_OUTPUT` sind dokumentiert.
- **AC-7:** `Read` und `Write` (sowie die übrigen Tools) bleiben in der Tool-Liste in beiden Branches unverändert; `Read`/`Write` bleiben auch bei `delegation-first: false` erhalten.
- **AC-8:** Goldens und Render-Snapshots sind über `scripts/rebaseline.py` rebaselined; Context-Ceilings über `scripts/measure_context_repin.py` nachgepinnt; `python3 scripts/sync.py --validate` läuft grün.
- **AC-9:** Keine neue Rolle, keine neue Pipeline und kein neues Handoff-Schema; `config/role-defaults.yaml` bleibt ohne neue Rolle, ergänzt aber `orchestrator` in `roles.explorer.handoff.target_roles`.
- **AC-10:** Versionen der Templates sind aktualisiert (`orchestrator.md` `8.20.0`, `explorer.md` `1.6.0`).
- **AC-11:** Kein neues Handoff-Contract-Schema, keine neue Rolle und keine neue Pipeline; die neue Config-Property `orchestrator.delegation-first` ist die einzige Schema-Ergänzung.
- **AC-12:** `config/project-config.schema.json` definiert `orchestrator.delegation-first` als Boolean mit Default `true`; das Variable-Wiring liefert `DELEGATION_FIRST_ENABLED` aus `orch_config.get("delegation-first", True)`; unset und `true` führen zum enabled-Branch.
- **AC-13:** `orchestrator.delegation-first: false` rendert Legacy-Verhalten: keine Delegation-first-Marker, keine neuen Briefing-Felder, Explorer ohne Briefing-Intake; `Read`/`Write` bleiben in der Tool-Liste.
- **AC-14:** Beide Szenarien `116-delegation-first-default` und `117-delegation-first-off` sind mit Configs, Asserts und Registry-Einträgen vorhanden und laufen grün (`tests/scenarios/run.sh 116 117`).
- **AC-15:** `docs/guides/project.yaml.example`, `templates/configs/project.yaml.example` und `README.md` dokumentieren `orchestrator.delegation-first` mit Default `true` und Opt-out `false`.

## Entscheidungen (2026-12-17)

- **OQ-1 — Direct-Read-Schwelle:** qualitative, weiche Heuristik. Der Orchestrator darf Koordinationsmetadaten, framework-eigene Infos, Pläne/Specs/Audits schnell selbst prüfen und einzelne Dateien/Verweise lesen. Große/lange Analysejobs und Suchen im Gesamtquellcode (Multi-Datei, Glob, Grep, Symbol-/Dependency-/Impact-Analysen) werden an `explorer` delegiert; bei Zweifel wird delegiert.
- **OQ-2:** Explorer-Template wird geändert, gated über `DELEGATION_FIRST_ENABLED`, mit Briefing-Intake; der Legacy-Zweig bleibt unverändert.
- **OQ-3:** kein neues Schema; der Research Brief wird auf `task-spec-v1` abgebildet.
- **OQ-4:** statische Tests + Behavior-Katalog/Freshness-Prüfung + Szenarien 116/117; kein bezahlter LLM-Eval-Lauf.
- **OQ-5:** bestehende direkte Lese-Verweise/Framework-Infos bleiben erlaubt; der Legacy-Zweig bei `false` bleibt inhaltlich unverändert (byte-identisch bis auf die Conditional-Zeilen).
- **OQ-6:** KEIN Kosten-Tier-Test (Explorer `fast` ≤ Orchestrator `balanced`) — Test und zugehörige Plan-Schritte entfallen ersatzlos.
- **OQ-7:** globaler Default, pro Projekt in `.meta-config/project.yaml` überschreibbar; keine Provider-Overrides.
- **OQ-8:** Standalone-Default `true`.

## Trace-Anker

- `spec-id: SPEC-delegation-first-orchestrator`
- Status: `APPROVED`
- Rev.: `3` · Datum: `2026-12-16` · Ergänzung vom `2026-12-17`

| Gegenstand | Pfad / Anker | Zweck in dieser Spec |
|---|---|---|
| Orchestrator-Persona | `agents/1-generic/orchestrator.md:18`, `:497` | Router-Rolle und Rechercheverbot |
| Orchestrator-Tools | `agents/1-generic/orchestrator.md:7-12` | `Read`/`Write` in beiden Branches |
| Direkte Lese-Verweise | `agents/1-generic/orchestrator.md:89`, `:114`, `:332`, `:343`, `:390` | erlaubte Koordinationsmetadaten im enabled-Zweig |
| Pflicht-Context-Format | `agents/1-generic/orchestrator.md:276-289` | `TASK`/`CONTEXT`/`CONSTRAINTS`/`EXPECTED_OUTPUT` |
| Rollen-Tiers | `config/role-defaults.yaml:17`, `:1808` | Orchestrator `balanced`, Explorer `fast` |
| Explorer-Output | `agents/1-generic/explorer.md:48-58`, `:100-111` | `explorer-output-v1` |
| Explorer-handoff-Ziele | `config/role-defaults.yaml:1830-1833` | `developer`/`ideation`/`code-reviewer`, künftig plus `orchestrator` |
| Config-Schema | `config/project-config.schema.json` (`orchestrator`-Objekt) | Property `delegation-first` (boolean, default true) |
| Variable-Wiring Orchestrator | `scripts/lib/config.py::_build_orch_variables` | `DELEGATION_FIRST_ENABLED` aus `orch_config.get("delegation-first", True)` |
| Conditional-Variablen | `scripts/lib/variables.py` (`conditional_vars`) | Aufnahme von `DELEGATION_FIRST_ENABLED` |
| Standalone-Render | `scripts/lib/standalone.py` | `DELEGATION_FIRST_ENABLED = "true"` als Default |
| Topologie-Doku-Allowlist | `tests/test_orchestrator_topology_docs.py` (`_AC26_ALLOWED_NEW_PROPERTY_PREFIXES`) | `"orchestrator.delegation-first"` ergänzen |
| Unveränderte Schema-Pfad-Golden | `tests/fixtures/topology-golden/schema-property-paths.json` | bleibt unverändert |
| Szenario-Registrierungspflicht | `tests/scenarios/registry.md:14-24` | Pflicht für neue Config-Option-Szenarien 116/117 |
| Orchestrator-Template | `agents/1-generic/orchestrator.md` | Gating `{{#if DELEGATION_FIRST_ENABLED}}` / `{{else}}`, Version 8.20.0 |
| Explorer-Template | `agents/1-generic/explorer.md` | Briefing-Intake gated, Version 1.6.0 |
| Rollen-Config | `config/role-defaults.yaml` (`roles.orchestrator`, `roles.explorer`) | `target_roles` um `orchestrator`, Handoff unverändert |
| Referenz-Doku | `agents/1-generic/_wf-orchestrator-reference.md` | Entscheidungstabelle + Option `orchestrator.delegation-first` |
| Doku-Beispiele | `docs/guides/project.yaml.example`, `templates/configs/project.yaml.example`, `README.md` | Option mit Default/Opt-out dokumentieren |
| Behavior-Eval | `tests/routing-llm-eval/catalog.behavior.yaml`, `tests/routing-llm-eval/promptfooconfig.generated.yaml` | Fall + generierte Config |
| Eval-Metriken | `tests/routing-llm-eval/provider-opencode.sh:126-165`, `provider-claude.sh` | `EVAL_STRUCTURED_OUTPUT`-Metrikdefinitionen; Claude liefert leeres `tool_events` |
| Rebaseline / Ceilings | `scripts/rebaseline.py`, `scripts/measure_context_repin.py` | Goldens und Context-Ceilings |
| Neue Tests | `tests/test_orchestrator_delegation_first.py` | vier Config-Tests und fünf Contract-Tests aus IC-6 |
| Neue Szenarien | `tests/scenarios/configs/116-delegation-first-default.project.yaml`, `tests/scenarios/asserts/116-delegation-first-default.sh`, `tests/scenarios/configs/117-delegation-first-off.project.yaml`, `tests/scenarios/asserts/117-delegation-first-off.sh` | Default an / Opt-out |
