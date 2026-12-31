# Intent-Routing des Orchestrators: Analyse (2026-12-30)

Stand: main @ e37c8a12. Rein lesende Analyse, keine Änderung an Code oder Config. Die Admin-UI wurde nicht ausgeführt, nur der Code gelesen. Tests und `--validate` wurden nicht gestartet. Quellen: drei Teilanalysen (Mechanik/SSOT, Admin-UI, Rollenmatrix per Skript plus gh read-only). Die Abgrenzungs- und Eskalations-Flags der Rollenmatrix sind Regex-Heuristik und überschätzen die Abdeckung.

## 1. Ist-Mechanik

Datenfluss:

```
config/role-defaults.yaml  roles.<r>.routing{addressability, orchestrator_only, parallel, priority,
                           size_class, direct_dispatch, intents}, routing_patterns{keywords, examples},
                           handoff, short_desc, description; quality_pipelines.*.signal_keywords (ab :2783)
config/routing/intents.yaml (16 Intents)   -> KEIN Leser im Code
.meta-config/project.yaml  roles, project-roles, routing-overrides
  -> scripts/lib/active_set.py compute_active_set (inaktive Rollen fallen raus)
  -> scripts/lib/config.py:6400-6439  INTENT_ROUTING_TABLE, _INTENT_ROUTING_TOOL_DEFS, _ROUTING_MODEL_RULES
  -> scripts/lib/delegation_table.py:298-452 get_routing_rules
  -> scripts/lib/agents.py (:320-406 Tool-Definition, :427-544 Compact-Zeilen, :600-714 Render je Provider)
  -> scripts/lib/agent_sync.py:936-977 (ROUTE_INTENT_CALLABLE, INTENT_ROUTING_TOOLS, ROUTING_DETAILS_PATH)
  -> scripts/lib/sync_pipeline.py:2039-2041 routing-details.md
  -> agents/1-generic/orchestrator.md §3 (:119-135), §2/§4 (:157-163)
  -> generiert: .claude/agents/orchestrator.md (:210-275), .claude/routing-details.md (+ .opencode, .gemini, standalone, Hermes-Export)
  -> LLM liest den Text, wählt das Ziel, dispatcht über das Harness-Tool Agent/Task
```

Deterministisch erzwungen (Code/Hook):
- Singleton- und Worktree-Gate: `hooks/1-generic/orchestrator-guard-impl.sh:302-313`, nur bei gesetzter AGENT_ID.
- OpenCode-Plugin im Strict-Modus: `templates/plugins/runtime-gate.opencode-v2-plugin.js.tmpl:183-212`.
- Schema- und Overlap-Guard beim Schreiben von `routing-overrides`: `scripts/admin-server.py:8332-8394`.
- Aktivmengen-Check: `active-set.dangling-dispatch` (ERROR) in `scripts/lib/consistency/active_set_refs.py:51-53,406`.

Nur Prompt-Konvention:
- Die Routing-Entscheidung selbst, das Keyword-Matching und die Tier-Wahl (§4).
- `orchestrator_only`-Eskalation, die `name_only`-Regel und die S/M/L/XL-Klassifikation (nur Prosa, `orchestrator.md:41-47`).
- Die Regel "bei Überlappung klären statt raten" (`orchestrator.md:135`).

Kein Code matcht Intent auf Zielrolle. `route_intent_tool` ist in allen Providern `false` (`config/provider-capabilities.yaml`, u.a. :571, :706, :859). Kein Code gleicht `target_agent` gegen die Routing-Tabelle ab.

## 2. Single Source of Truth

Neue Rolle X: mindestens diese Stellen
1. `agents/1-generic/X.md`: Frontmatter `description`/`hint` speist die Agent-Tabelle.
2. `config/role-defaults.yaml` `roles.X`: routing, keywords, examples, `short_desc`, handoff.
3. Optional `config/routing-language.yaml` (Keyword-Ratchet).
4. Bei Sonderregeln `orchestrator.md`, wo Rollennamen hartcodiert sind: `:75` (effort-estimator, ungegated), `:161-163` (Developer-Tiers), `:534`, `:640`, `:389`.
5. Projektebene: `project.yaml` (roles/project-roles).
6. `python scripts/sync.py`, danach `--validate`.

Befunde:
- **F3 Textverweis auf nicht gerenderte Tool-Definition.** Das Template verweist auf eine generierte Tool-Definition, `routing.rules` und `name_index` (`orchestrator.md:124,170,297,344,347`). Der Default-Render ist aber `compact` (`intent_routing.py:72-76`, `agents.py:701-709`): nur Zeilen, ohne tier, `orchestrator_only` und addressability (außer der name-only-Zeile, `agents.py:530-543`). `tests/test_orchestrator_name_dispatch.py:42-44` erzwingt `format json` und testet den Default-Pfad damit nicht.
- **F2 Toter Callable-Pfad.** `ROUTE_INTENT_CALLABLE` ist immer `false` (`agent_sync.py:940`). Der Mandat-Text `orchestrator.md:122` wird nie gerendert.
- **F4 Zwei Beschreibungsquellen.** Die Agent-Tabelle nutzt Template-`hint`/`description` (`agents.py:218-225`). Der `name_index` nutzt `short_desc`/`description` aus role-defaults (`delegation_table.py:424`). Drift ist möglich, Beispiel developer: `developer.md:5` gegen `role-defaults.yaml:34`.
- **F8 Tote Config.** `config/routing/intents.yaml` hat keinen Leser (bestätigt in `docs/analysis/2026-12-25-config-defaults-audit.md:204`). Die dort genannten Lints RL-MISSING-INTENT und RL-UNKNOWN-INTENT sind nicht implementiert. `config/routing/reviewers.yaml` hat keine Code-Referenz. Der Plan `docs/plans/2026-11-14-intent-routing-table-plan.md:141,152,162` ist nicht umgesetzt.
- **F7 Intent-Felder nur an 4 Rollen.** `size_class`, `direct_dispatch` und `intents` sind nur dort gesetzt (`role-defaults.yaml:486-488,663-665,708-710,824-826`). `intents` landet nur in `routing-details.md` (`intent_routing.py:186`).
- **F11 Duplikate der Routing-Daten** in generierten Kopien: `.claude`, `.opencode`, `.gemini`, `standalone/agents/orchestrator.md` und der Hermes-Export (`scripts/hermes_export.py:362-413`). Das ist generiert und damit kein Drift im engeren Sinn.
- **Priority:** 0 von 104 Rollen setzen `routing.priority`. Der Code kennt es (`intent_routing.py:205-221`), die Default-Daten nutzen es nie. Überlappungen haben keinen Tie-Breaker.
- **Pipelines:** Pipeline-Keywords stehen separat in `quality_pipelines` und werden nicht gegen Rollen-Keywords abgeglichen.

Absicherung (vorhandene Checks und Tests):
- IC-29 `check_keyword_overlap` (`active_set_refs.py:473-499`): nur INFO, nur exakte casefold-Gleichheit.
- `tests/test_routing_overlap.py:28-44`: `KNOWN_KEYWORD_OVERLAPS` mit 4 exakten Tokens (audit, post-mortem, schema, "se leaf"), `KNOWN_EXAMPLE_OVERLAPS` leer.
- Weitere Tests: `test_routing_keywords_language_neutral.py`, `test_routing_language_guard.py`, `test_role_addressability_coverage.py`, `test_routing_lines_compact.py`, `test_routing_tool_definitions.py`, `test_no_role_routes_in_templates.py`.
- Nicht gefunden: ein Test, der `intents.yaml` an die Config koppelt, und ein Test für die Wirkung von Admin-Overrides auf die generierte Tabelle (F15).

Zählungen (per Skript): 99 Templates in `agents/1-generic`, 104 Einträge in role-defaults, 5 Rollen nur über 2-platform (claude/gemini/opencode/continue/copilot-expert), keine Rolle ohne Routing-Eintrag. Addressability: 83 keyword, 15 name_only, 1 excluded (orchestrator). `orchestrator_only`: bug-feature-analyzer, knowledge-indexer plus 13 der 15 name_only-Rollen. 12 Plattform-Rollen ohne role-defaults-Eintrag (Issue #1696).

## 3. Konfigurierbarkeit je Projekt
- **Aktivierung:** `project.yaml` `roles` und `project-roles` steuern die Aktivmenge. Inaktive Rollen fehlen in Rules und `name_index` (`delegation_table.py:358-367`).
- **Statische Verweise:** Template-Verweise auf inaktive Rollen fängt nur der dangling-dispatch-Check ab (ERROR). Ungegatete Namen in `orchestrator.md:75,534,640` sind der Schwachpunkt (F9).
- **F6 Project-roles ohne Routing-Zeilen.** `get_routing_rules` lädt nur Framework-Rollen (`delegation_table.py:354-357`), der Parameter `role_defs` wird von keinem Caller gesetzt. Project-roles erscheinen nur als abgeleitete `name_index`-Einträge (:417). Ein alternativer Pfad wurde nicht gefunden (ungeprüft).
- **Extensions:** `{{EXTENSION_DIR}}/{{PREFIX}}-orchestrator-ext.md` (`orchestrator.md:15`). Im Repo gibt es keine `.claude/3-project/*`-Dateien.
- **Provider:** capability-gesteuert (`handoff_format`, `roster_in_harness` bei 6 Providern entfernt die name-only-Zeile, `agents.py:625`), keine Namensverzweigung (`agents.py:416`). `tests/routing-llm-eval/` existiert, wurde nicht ausgeführt.

## 4. Admin-UI
Vorhanden (nur Code gelesen):
- Ansicht `/project/routing` (`docs/ui/admin-ui.html:2015,9729-9989`).
- Read-Model und Vorschau: `/api/routing/model`, `/api/routing/preview` (`scripts/admin-server.py:5864-5865`, `RoutingService` :3231-3377). Die Vorschau nutzt denselben Render-Pfad wie sync.py (:3234-3237).
- Editierbar sind Triggers, Addressability, Size, Priority und Direct dispatch (`admin-ui.html:9870-9928`). Gespeichert wird in `routing-overrides` in `project.yaml` (PUT `/api/config/project/section`, `admin-server.py:8178-8247`) mit Schema-Check und Guard (:8332-8394); fail-closed bei Fehlern.
- Sync-Dry-Run existiert (`/api/sync/dry-run`, :5892), ist aber nicht routing-spezifisch.

Fehlt:
- Kein UI-Feld für `examples`, `intents`, `orchestrator_only`, `pipelines.*.signal_keywords` (Schema-seitig vorhanden, `schema:3622-3637`) und kein "nicht für"-Feld.
- Kein Sync-Aufruf beim Speichern in `_write_project_section`. Ob `config_manager.write` intern synct, ist ungeprüft.
- Kein Dead-Reference-Check. Der Guard prüft Overlap nur für `triggers`, nicht für `intents`/`addressability`. Der Lint ist INFO.
- Die Vorschau zeigt Triggers-Overrides (:3364), aber die Wirkung auf die generierte Tabelle fehlt.
- **Kern-Befund (F5):** Beim Sync wirken von `routing-overrides` nur `size_class` (`model_resolution.py:979-980`) und `format`/`detail-file` (`config.py:5217-5221`, `intent_routing.py:50`). `triggers`, `priority`, `addressability`, `intents`, `orchestrator_only`, `direct_dispatch` und die Pipeline-`signal_keywords` werden nur in der Admin-Vorschau und im Guard gelesen (`admin-server.py:3364,8384-8394,3310-3313`), nicht im Generator. Eine Korrektur über die UI erscheint damit nicht in der generierten Routing-Tabelle. Dieser Befund stammt aus dem Code-Lesen; er sollte vor Maßnahmen per Probe-Sync verifiziert werden.
- `RoutingService._ROLE_FIELDS` enthält `parallel` (:3245), das Schema nicht (:3628-3635).
- `admin-ui/SKILL.md` enthält keine Routing-Doku.
- CLI: kein routing-spezifisches Sync-Flag, keine CLI-Entsprechung der Vorschau. Ob `--validate` Routing-Overlaps prüft, ist ungeprüft.

## 5. Rollenmatrix
B = Abgrenzung im Body, E = Eskalations-/Handover-Wort, T = `handoff.target_roles` gesetzt (B/E per Regex, grob). a: k = keyword, n = name_only; O = orchestrator_only; Zahlen = Keywords/Examples.

accessibility-specialist k 8/1 BET; agent-meta-manager k 3/1 BE-; agent-meta-scout k 3/1 ---; ai-governance-engineer k 8/2 BET; ai-observability-engineer k 7/2 BET; ai-security-guardian k 8/1 BE-; api-specialist k 3/1 B-T; app-lifecycle-governor k 7/1 BET; backend-reviewer k 3/1 BE-; bug-feature-analyzer kO 3/1 BE-; chaos-engineer nO 0/0 BET; code-reviewer k 3/1 BET; concept-architect k 4/2 BET; concept-reviewer k 2/1 BE-; concept-specifier k 3/2 BET; context-engineer nO 0/0 B-T; control-framework-assessor k 10/3 BET; copyeditor k 6/1 BE-; data-engineer k 8/1 BET; database-engineer k 7/1 BET; database-reviewer k 3/1 BE-; dependency-auditor k 7/1 BET; design-system-architect k 5/1 BET; developer k 4/2 BE-; devops-engineer k 3/1 ---; docker k 3/1 ---; documenter k 4/1 BE-; e2e-tester k 6/1 BET; effort-estimator k 3/1 BE-; explorer k 4/1 B-T; export-manager k 3/1 B--; feedback k 3/1 B--; fraud-risk-assessor k 10/3 BET; frontend-component-engineer k 4/1 BET; frontend-reviewer k 3/1 BE-; git k 5/2 B--; ideation k 4/1 BET; incident-responder k 8/1 BET; intern-developer n 0/0 B--; junior-developer k 3/2 BE-; knowledge-curator k 5/1 -E-; knowledge-gardener k 4/1 -E-; knowledge-indexer kO 3/1 -E-; knowledge-ingestor k 3/1 BE-; knowledge-linter k 4/1 -E-; knowledge-migrator k 5/1 -E-; knowledge-querier k 4/1 -E-; llm-evaluator k 7/2 BET; log-analyzer k 3/1 B-T; mammouth-expert k 2/1 B--; memory-architect nO 0/0 BET; meta-doctor nO 0/0 B-T; meta-feedback k 2/1 BE-; meta-optimizer nO 0/0 BET; openscad-developer k 5/2 ---; performance-optimizer k 3/1 B--; planner k 9/2 BE-; plugin-lifecycle-manager nO 0/0 BE-; principal-developer nO 0/0 BE-; privacy-compliance-officer nO 0/0 BET; product-manager k 8/1 BET; prompt-engineer k 3/1 BET; prompt-governor k 6/1 BET; proofreader k 6/1 BE-; provider-expert n 0/0 B--; rag-engineer k 8/2 BET; red-team-agent nO 0/0 BET; refactoring-specialist k 6/1 BET; release k 3/1 BE-; reproducible-builds-engineer nO 0/0 BET; requirements k 3/1 B-T; risk-based-audit-planner k 10/3 BET; se-architect k 2/1 BET; se-component-requirements k 2/1 BET; se-critic k 2/1 BET; se-developer k 2/1 BE-; se-integration-and-test-manager k 2/1 -E-; se-interface-mgr k 2/1 -ET; se-junior-developer k 2/1 BE-; se-requirements k 2/1 BET; se-senior-developer k 2/1 BE-; se-termination k 1/1 BET; se-test-engineer k 2/1 BE-; se-testreviewer k 1/1 BE-; se-validator k 1/1 BE-; se-verifier k 1/1 BE-; secrets-manager nO 0/0 B-T; security-auditor k 3/1 BE-; senior-developer k 4/2 BE-; sre-engineer k 8/1 BET; technical-writer k 8/1 BE-; template-auditor nO 0/0 -E-; test-executor k 5/1 BE-; tester k 3/2 BE-; ui-reviewer k 3/1 BE-; ui-ux-designer k 4/1 BET; ux-researcher nO 0/0 B-T; validator k 3/1 B--; orchestrator excluded.

Auffällig: 13 Rollen ohne Abgrenzung im Body (agent-meta-scout, devops-engineer, docker, die 6 knowledge-*, openscad-developer, se-integration-and-test-manager, se-interface-mgr, template-auditor), 20 ohne Eskalationswort, T nur bei 46 von 99. Die meisten Keyword-Rollen haben genau 1 Example.

Keyword-Überlappungen: exakt 4 (alle im Test freigegeben: audit, post-mortem, schema, "se leaf"). Substring-Kollisionen: rund 80 Paare, vom Test nicht erfasst. Die relevantesten:
- `design` (ui-ux-designer) gegen systemdesign/komponenten-design (concept-architect), design review (concept-reviewer), design-system (design-system-architect), db-design (database-engineer).
- `architektur` (senior-developer) gegen systemarchitektur (concept-architect), se architektur (se-architect).
- `konzept` (ideation) gegen konzept review (concept-reviewer), konzept-spezifikation (concept-specifier) und Pipeline concept-development.
- `docs`/`doku` (documenter) gegen sdk docs (technical-writer), docs migrieren (knowledge-migrator) und Pipeline docs-update.
- `tests` (tester) gegen tests ausführen (test-executor); `wiki` (knowledge-curator) gegen 9 Keywords in gardener/linter/migrator/querier; `aufräumen` (knowledge-migrator) gegen Pipeline refactor und knowledge-gardener.
- `a11y` (accessibility-specialist) gegen browser a11y check (e2e-tester); `release` gegen release notes (technical-writer); `plan` (planner) gegen sprint planning (product-manager).

Kollisions- und Lückenbeispiele (Prognose nach den Regeln, nicht gemessen):

| # | User-Satz | Konkurrenten |
|---|---|---|
| 1 | "Fix den Bug in cache.py" | developer (Bugfix), Pipelines quick-fix/bugfix ("Bug fixen"), feedback ("Bug melden") |
| 2 | "Report this bug as a ticket" | feedback, bug-feature-analyzer (orchestrator_only), developer; Englisch nur über Examples |
| 3 | "Mach das Design für den Checkout" | ui-ux-designer, concept-architect, design-system-architect |
| 4 | "Review the design of the new cache layer" | concept-reviewer, code-reviewer, ui-ux-designer, senior-developer |
| 5 | "Wir brauchen eine Architektur für das Event-System" | senior-developer (teuer) gegen concept-architect (dokumentierter Pfad) gegen Pipeline concept-development |
| 6 | "Aktualisiere die Doku für die API" | documenter, technical-writer, api-specialist, Pipeline docs-update; Grenze intern/extern nur im Body |
| 7 | "Write the release notes" | release gegen technical-writer, beide Direkttreffer |
| 8 | "Prüf die Accessibility der Login-Seite im Browser" | accessibility-specialist gegen e2e-tester |
| 9 | "Run the tests" | tester (schreibt) gegen test-executor (führt aus) gegen e2e-tester; kein EN-Keyword |
| 10 | "Räum die Wiki-Seiten auf" | knowledge-gardener, knowledge-migrator, knowledge-curator, Pipeline refactor |
| 11 | "Plane den Sprint" | planner gegen product-manager |
| 12 | "Security audit des Codes" | code-reviewer, security-auditor, dependency-auditor, ai-security-guardian; security-auditor ist oft inaktiv |
| 13 | "Prüf den Datenschutz / DSGVO" | privacy-compliance-officer ist name_only: kein Match, Rückfrage nach §11 |
| 14 | "Verifiziere die Anforderung" | se-verifier hat 1 Keyword, ohne SE-Kontext kein Match |
| 15 | "Triage dieses Issue" | bug-feature-analyzer (keyword plus orchestrator_only, semantischer Widerspruch) gegen Pipeline quick-fix ("Triage") |

Der Zielwahl-Mechanismus bei Überlappung (priority) ist nicht belegt. Empirische Messung wäre über `tests/routing-llm-eval/` möglich (nicht ausgeführt).

## 6. Bewertung

| Kriterium | Note | Beleg |
|---|---|---|
| Wartbar | 3- | Zentrale Daten in role-defaults, Templates frei von Routing (Test vorhanden). Aber: hartcodierte Rollennamen im Template (F9), zwei Beschreibungsquellen (F4), tote Config (F8), Text-Verweise auf nicht gerenderte Artefakte (F3) |
| Konfigurierbar | 3 | Aktivmenge, Overrides und Provider-Capabilities sind deklarativ. Project-roles ohne Routing-Zeilen (F6), `priority` nirgends genutzt |
| Anpassbar je Projekt | 4 | Overrides werden beim Sync nur für `size_class` und Format ausgewertet (F5, aus Code gelesen, Probe-Sync steht aus) |
| Über Admin-UI korrigierbar | 4 | UI und Vorschau sind gut gebaut, aber die Änderung erreicht den Generator nicht (F5); Felder für examples/intents/not-for fehlen |
| Intent-Informationen je Rolle | 4 | 1 Example, kein not-for-Feld, dünne EN-Abdeckung, rund 80 unkontrollierte Substring-Kollisionen, kein Tie-Breaker |

Priorisierte Maßnahmen (Aufwand S/M/L):
1. **F5 beheben (M):** Generator wertet `routing-overrides` feldweise aus (`delegation_table.get_routing_rules`), ein Test koppelt Override zu generierter Tabelle. Zuerst per Probe-Sync verifizieren, ob F5 stimmt. Ohne das ist die UI-Korrektur wirkungslos.
2. **F2/F3 bereinigen (S):** Template-Text und Default-Render angleichen: entweder Compact-Format um tier/orchestrator_only/addressability ergänzen oder Verweise auf nicht gerendertes `name_index`/`routing.rules` entfernen. Test für den Default-Pfad ergänzen.
3. **Kollisions-Lint (M):** IC-29 um Substring-/Token-Kollisionen und Pipeline-gegen-Rollen-Abgleich erweitern, mit Ratchet-Baseline statt Pauschal-INFO.
4. **Strukturierte Abgrenzung (M):** Felder `not_for` und `delegate_to` in `routing`, Pflicht für die 13 Rollen ohne Abgrenzung, Ausgabe im Routing-Render. Abhängig von 2.
5. **Tie-Breaker (S):** `priority` für die Kollisionspaare setzen (Beispiele 1, 5, 6, 7, 10) und im Render ausgeben. Optional ergänzend `routing-llm-eval` als Gate.
6. **F8 entscheiden (S bis M):** `intents.yaml` entweder anbinden (RL-Lints implementieren) oder löschen. Aktuell tote Config.
7. **F6 (M):** Project-roles in `get_routing_rules` einspeisen.
8. **Admin-UI-Ausbau (M bis L):** Editoren für examples, intents, orchestrator_only, `signal_keywords`, Dead-Reference-Check, Sync-Hinweis oder Sync-Trigger nach Speichern. Abhängig von 1. Parallel `admin-server.py` modularisieren (#1273).
9. **Beispiele je Rolle auf mindestens 2 bis 3, davon eins englisch (M, Fleißarbeit).**

Zielbild: eine deklarative Routing-Quelle (`config/routing/*.yaml` mit Keywords, Examples, not_for, delegate_to, priority, Intents), aus der Tabelle, Details und Admin-Ansicht generiert werden, mit Overrides als reiner Feld-Merge-Schicht. Alternative: Status quo (Prompt-Routing) behalten und nur F2/F3/F5 plus Lint (Maßnahmen 1 bis 3) umsetzen. Das ist billiger, löst aber die Tie-Breaker- und Abgrenzungsfrage nicht. Eine zweite Alternative wäre ein deterministischer Matcher im Code, was die Design-Entscheidung "LLM routet" (§1 Centralization policy) kippt und eine Entscheidung des Users braucht.

## 7. Abgleich offene Issues (gh read-only)
Kein offenes Issue behandelt Keyword-Kollisionen, Priority, Intent-Qualität oder Admin-UI-Routing-Korrektur direkt. Nächstliegend:
- #1696 (L0-Baseline aller Templates, 12 Rollen ohne role-defaults, Routing-Eval-Gate): hoch relevant.
- #1794 (Spec/Plan-Pipeline nicht durchgesetzt): hoch (Classify-Route/Gate).
- #1273 (admin-server modularisieren): mittel.
- #1767 (ask-user-Tool als Default für Rückfragen, §11): mittel.
- #1693/#1593/#1594 (Sammelaudits): mittel, nicht geprüft.
- #1732, #1722, #1672: Orchestrator-Gates und -Laufzeit, mittel bis niedrig.

## 8. Ungeprüft
- Admin-UI nicht ausgeführt; Wirkung von `config_manager.write` auf Sync offen.
- Weder `--validate` noch Tests gelaufen.
- `.opencode`/`.gemini`-Kopien, Hermes-Export und `spec_plan.py`/`approval.py` nicht im Detail geprüft.
- Abgrenzungs-Flags sind Regex-Heuristik; Kollisionsprognosen sind regelbasiert, nicht per LLM-Eval gemessen.
