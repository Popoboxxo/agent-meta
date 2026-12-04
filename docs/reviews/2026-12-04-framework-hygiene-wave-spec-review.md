# Review — Framework-Hygiene-Welle (2026-12-04) — Spec, Runde 1

> **Reviewed artefact:** `docs/specs/2026-12-04-framework-hygiene-wave-spec.md` (Status: Entwurf, Rev. 1.0)
> **Reviewer:** concept-reviewer
> **Datum:** 2026-12-04
> **Basis:** HEAD `efe971e25a65eb45ab75e1349b3be85a4c06cec5` (read-only geprüft)
> **Verdict:** CHANGES_REQUESTED (1 BLOCKER, 6 MAJOR, 4 MINOR, 1 INFO)

## Scope

Geprüft wurde die Spec als Ganzes gegen den Quellbaum: Vollständigkeit, Logik,
ungeprüfte Annahmen, Alternativen, Risiken, Machbarkeit, Konsistenz — plus die
Pflichtsektionen des Spec-Templates, der Trace-Anker, der Approval-Marker und die
No-Placeholder-Regel.

**Unabhängig nachgemessen (nicht aus der Spec übernommen):**

- `scripts/lib/consistency/active_set_refs.py`: Token-Regex `:247`, Frontmatter-Zweig
  `:304-323`, `_collect` `:273-336`, `check_keyword_overlap` `:408-434`,
  `mention_allow` `:280`.
- `tests/test_no_role_routes_in_templates.py`: `iter_scope_files:249`,
  `marker_problems:317`, `conditional_block_roles:352`, `inline_conditional_spans:376`,
  Scope-Globs `:71-77` (schließt `snippets/`, `agents/2-platform/`,
  `rules/2-platform/` mit ein).
- `tests/test_routing_overlap.py:28-48`, Stale-Check `:110-112`;
  `tests/test_routing_keyword_overlap_check.py:36-57` (u. a. `len(findings) == 9`).
- `config/role-defaults.yaml`: kein `priority` (0 Treffer); Keyword-Zeilen
  `developer:34`, `senior-developer:124`, `ideation:212/214`, `e2e-tester:358-359`.
- `scripts/lib/consistency/crossrefs.py:151`, `_is_agent_or_command:302-306`;
  `scripts/consistency-check.py:141-154`, `:310-313`.
- `scripts/lib/consistency/temp_literals.py:118-124`, `:293-302`;
  `config/project-config.schema.json:3278`.
- `scripts/lib/consistency/context_budget.py:501-511`;
  `scripts/lib/doctor_predicates.py:238-263`;
  `scripts/lib/doctor_registry.py:307-315`;
  `config/known-issues.yaml:331-343`, `:462-475`;
  `config/provider-capabilities.yaml:193-201`, `:276-285`, `:360-369` (11 Paare bestätigt).
- `scripts/lib/doctor_detectors.py:576-593`;
  `scripts/lib/consistency/placeholders.py:50-64`;
  `.meta-config/project.yaml:95-154` (Rollen), `:248` (`CODE_QUALITY_RULES`).
- `scripts/lib/sync_pipeline.py:127`, `:425`, `:1540-1555`;
  `scripts/lib/config.py:3773-3804`; `scripts/lib/delegation_table.py:358-391`;
  `scripts/lib/intent_routing.py:217`.
- `scripts/lib/consistency/frontmatter.py:48-56` (`frontmatter.version-bump`);
  `tests/test_role_routing_eval_catalog.py:198-209`;
  `tests/routing-llm-eval/roles/catalog.generated.yaml` (`rc-a11y-e2e-tester-*`).

**Nicht geprüft:** Testläufe (keine Ausführung in dieser Session), Issue-Texte
(#1441/1442/1443/1444/1445), PR-Policy der CI.

## Findings

### B1 — BLOCKER — Der #1441-Source-Guard ist mit der 13-Datei-Liste nicht grün zu bekommen

**Spec:** `:177-181` (Ziel 1), `:250-270` (IC-1441-2), `:427-431` (AC-1441.1/.2),
`:556-570` (Dateiliste PR-A1).

**Problem:** IC-1441-2 definiert die neue Prüfklasse über
`iter_scope_files(repo_root)`. Diese Funktion scannt laut
`tests/test_no_role_routes_in_templates.py:71-77` auch `snippets/**/*.md`,
`agents/2-platform/*.md` und `rules/2-platform/*.md` — nicht nur
`agents/1-generic/**` und `rules/1-generic/**`, wie AC-1441.2 suggeriert. Der
Allow-Set der neuen Klasse ist nur `D-CONDITIONAL` + `D-PROVENANCE`; die im
bestehenden Guard etablierten `D-BOUNDARY`, `D-REFERENCE`, `D-NONROLE` fehlen.
Damit sind ungezählte Bestandsnennungen sofort Findings. Belege im Quellbaum
(Dateien, die **nicht** in der PR-A1-Liste stehen):

- `agents/1-generic/data-engineer.md:28,149,153` (`database-engineer`),
  `:30,153` (`rag-engineer`) — `data-engineer` ist aktiv (`project.yaml:137`).
- `agents/1-generic/app-lifecycle-governor.md:17,74,112` (`sre-engineer`) —
  aktiv (`project.yaml:154`).
- `agents/1-generic/log-analyzer.md:140` (`security-auditor`) — aktiv
  (`project.yaml:109`; `:89-95` ist korrekt bedingt, `:140` nicht).
- `rules/1-generic/dod-criteria.md:8,9` (`ai-security-guardian`,
  `prompt-governor`) — `{{#if DOD_*}}` ist **kein** `ROLE_*_ACTIVE`-Gate.
- `rules/1-generic/security-paved-roads.md:27` (`security-auditor`).

Dieselben Dateien erzeugen auch `active-set.dangling-mention` in den gerenderten
Artefakten; AC-1441.1 (=0) ist daher mit den 10 genannten Content-Dateien
ebenfalls unerreichbar. Zusätzlich würden die drei Routen in
`slimming-golden/` (`data-engineer.md`, `app-lifecycle-governor.md`,
`log-analyzer.md` existieren dort) den A2-Rebaseline-Umfang von 11 auf ≥14
heben.

**Erforderliche Änderung:** Die Spec muss den Source-Mention-Bestand **vollständig**
neu messen (analog zum `--check`-Lauf) und daraus (a) die Guard-Policy
(`D-BOUNDARY`/`D-REFERENCE` wiederverwenden oder eine explizite, begründete
Ausnahmeliste), (b) die echte Dateiliste je PR und (c) die Klassifikation
ableiten. Bei >20 Dateien ist PR-A1 nicht mehr Bounded; dann greift der
XL-Zuschnitt (vorgelagertes Systemdesign) bzw. eine weitere Abspaltung. Die
Aussage „24 Dateien“ (`:617-623`) ist nachweislich zu klein.

---

### M1 — MAJOR — PR-B-Dateiliste und AC-Gates übersehen drei rot werdende Tests/Artefakte

**Spec:** `:586-604` (Dateiliste PR-B), `:452-476` (ACs #1442), `:471-474`
(AC-1442.7).

**Problem:** Drei bestehende Gates werden durch die Keyword-Schärfung
deterministisch rot, ohne in der Spec vorzukommen:

1. `tests/test_routing_keyword_overlap_check.py:36-44` pinnt
   `len(findings) == 9` für das `pall`-Fixture. Nach der Auflösung der fünf
   Token bleiben nur `audit`, `post-mortem`, `schema`, ggf. `se leaf` → der Test
   schlägt hart fehl.
2. `tests/test_role_routing_eval_catalog.py:198-209`
   (`test_ac62_generated_files_are_deterministic_and_drift_free`,
   `test_ac62_check_mode_passes_on_committed_files`) erzwingt Byte-Gleichheit
   von `tests/routing-llm-eval/roles/catalog.generated.yaml` und
   `promptfooconfig.generated.yaml`; der Generator liest
   `routing_patterns.keywords` (`scripts/gen_role_routing_eval_catalog.py:86-102`),
   der Katalog enthält heute `rc-a11y-e2e-tester-*`-Fälle. Ohne Regeneration rot.
3. `tests/fixtures/compact-golden/orchestrator.md:105-161` rendert die
   Keyword-Tabelle und fehlt in der Liste.

Zusätzlich ist die Topologie-Aufzählung sachlich falsch: Von den neun genannten
`orchestrator.unset-derived-subagent.{claude,codex,…}.md` enthalten nur
`…claude`, `…gemini`, `…opencode` die Tabelle (in `…codex.md` nachweislich
nicht), während `orchestrator.declared-primary.md:240`,
`orchestrator.declared-subagent.md:240`,
`orchestrator.derived-primary.opencode.md:247` sie enthalten und als „können
mitwandern“ abgetan werden.

**Erforderliche Änderung:** Dateiliste korrigieren (mindestens +4 Dateien:
`tests/test_routing_keyword_overlap_check.py`,
`tests/fixtures/compact-golden/orchestrator.md`,
`tests/routing-llm-eval/roles/catalog.generated.yaml`,
`tests/routing-llm-eval/roles/promptfooconfig.generated.yaml`), Topologie-Set
durch eine Messung ersetzen, Dateizahl neu bestimmen (≈20, nicht 16–19) und die
PR-B2-Abspaltung nicht als „falls“ sondern als erwarteten Fall behandeln.
AC-1442.7/AC-1442.8 um die drei Gates erweitern.

---

### M2 — MAJOR — AC-1442.6 ist nicht testbar und widerspricht AC-1442.3/IC-1442-1

**Spec:** `:468-470` (AC-1442.6), `:458-465` (AC-1442.3/.4), `:280-283`.

**Problem:** AC-1442.6 behauptet einen „bestehenden Test“ gegen
`tests/orchestration/fixtures/intents.yaml`. Es gibt keinen Konsumenten dieser
Datei (kein Test lädt `intents`; `tests/orchestration/dry_run/engine.py` nimmt
programmatische `SubTask`s). Der AC kann also weder vorher noch nachher fehlschlagen.
Schlimmer: die Fixture selbst enthält
`input: "Analysiere die Architektur"` → `expected_agent: ideation`
(`tests/orchestration/fixtures/intents.yaml:24-25`), während IC-1442-1
`Architektur` genau aus `ideation` entfernt — „unverändertes Ergebnis“ ist damit
inhaltlich falsch.

**Erforderliche Änderung:** AC-1442.6 streichen oder durch ein reales Gate
ersetzen (`catalog.behavior.yaml`-Fälle bzw. die Rollen-Eval-Korpus-Prüfung) und
die Intent-Fixture mit der neuen Keyword-Zuordnung in Einklang bringen.

---

### M3 — MAJOR — Die Ersatz-Keywords sind als Routing-Contract unterbestimmt

**Spec:** `:274-286` (IC-1442-1-Tabelle), `:466-467` (AC-1442.5).

**Problem:** Die Tabelle nennt die Ersatzstrings ausdrücklich als „Vorschlag“
(„falls nötig“). Solche künstlichen Komposita (`E2E-Accessibility-Check`,
`Refactoring-Bedarf`, `Architektur-Recherche`) sind als LLM-Intent-Signal
praktisch nicht auffindbar; `developer` verliert mit `Refactoring` seinen
natürlichsten Trigger für kleine Refactorings, `e2e-tester` mit
`Accessibility` den für E2E-A11y-Arbeit. AC-1442.5 prüft nur „Liste nicht leer“
— das ist **nicht** die im Ziel (`:182-184`) behauptete Invariante „keine Rolle
verliert ihren letzten Trigger“.

**Erforderliche Änderung:** Die konkreten Ersatzstrings in der Spec festschreiben
(sie sind der konsumentensichtbare Routing-Contract, kein Implementierungsdetail)
und je betroffener Rolle mindestens einen natürlichsprachigen Trigger erhalten.
AC-1442.5 auf „mindestens ein nicht-kompositer, nutzersprachlicher Trigger je
Rolle“ bzw. auf die Eval-Fälle der betroffenen Rollen schärfen.

---

### M4 — MAJOR — Template-Version-Bumps fehlen; `frontmatter.version-bump` wird rot

**Spec:** `:15-16` („Kein Versions-Bump“), `:630-634` (Commits PR-A1).

**Problem:** `scripts/lib/consistency/frontmatter.py:48-56` meldet für jede
git-geänderte Agent-Datei mit unveränderter `version:` einen **ERROR**
(`frontmatter.version-bump`), aktiv im `--changed`-Modus. PR-A1 ändert sieben
Agent-Templates (`code-reviewer`, `agent-meta-manager`, `api-specialist`,
`tester`, `ui-ux-designer`, `prompt-engineer`, `concept-architect`); ohne
Patch-Bump ist das Gate rot. Die Spec nennt kein AC, das
`consistency-check.py --changed` fährt, und die Formulierung „Kein Versions-Bump“
verwechselt Repo-`VERSION` mit Template-Versionen. Zusätzlich ist zu klären, ob
`based-on`-Pins der 2-platform-Ableitungen (`agents/2-platform/*.md`) mitgeführt
werden müssen (Konvention `conventions` §Hard Invariants 2).

**Erforderliche Änderung:** Explizit festhalten: Repo-`VERSION`/`CHANGELOG`
unverändert, aber Patch-Bump in jedem geänderten Template (und Entscheidung zu
`based-on` dokumentieren); AC ergänzen, das `python3 scripts/consistency-check.py
--changed` grün fordert.

---

### M5 — MAJOR — Scope-Widerspruch im #1441-Guard und ein still brechender Pin

**Spec:** `:250-270` (IC-1441-2 nutzt `iter_scope_files`), `:430-431`
(AC-1441.2 nennt nur `agents/1-generic`/`rules/1-generic`), `:560`
(`tests/test_active_set_dangling.py` nur „Provenance-/Body-Trennung“).

**Problem:** (a) Die drei Stellen beschreiben drei verschiedene Scopes. (b)
`tests/test_active_set_dangling.py:56-59` pinnt Body-Mention-Paare als
Teilmenge, u. a. `("code-reviewer.md", "validator")` und
`("tester.md", "se-test-engineer")`; die in PR-A1 geplante Neutralisierung
entfernt genau diese Paare → die Subset-Assertion wird rot. Die Datei steht
zwar in der Liste, aber mit einer anderen Begründung; der benötigte Eingriff
(Assertion anpassen oder auf „keine unerwarteten Paare“ umstellen) ist nicht
beschrieben.

**Erforderliche Änderung:** Einen Scope festlegen (empfohlen: exakt die
bestehenden `_SCOPE_GLOBS`) und in IC/AC identisch benennen; den Pin in
`test_active_set_dangling.py` als expliziten Arbeitsposten mit Begründung
aufnehmen.

---

### M6 — MAJOR — #1444/#1445-ACs messen teils nicht den Fix, und die Begründungsanforderung ist beliebig

**Spec:** `:497-500` (AC-1444.3), `:503-504` (AC-1444.5), `:410-418`
(Datenfluss), `:349-368` (IC-1445-1).

**Problem:** AC-1444.5 („`--check` Exit 0 ohne Rebaseline“) ist bereits vor dem
Fix grün und kann den eigentlichen Risikofall (Warnung im `--check`-/`--init`-Lauf,
geänderte `len(log.warnings)`-Erwartungen) nicht fangen. AC-1444.3 akzeptiert
jeden nicht-leeren String — „TODO“ würde bestehen; die Spec verlangt an anderer
Stelle explizit No-Placeholder. Für #1445 ist die Semantikänderung von
`_is_agent_or_command` (Substring → `startswith`) korrekt beschrieben, aber
AC-1445.2/.3 prüfen nur `_is_agent_or_command` und die Funktion, nicht den
Ende-zu-Ende-Fall `consistency-check.py --changed` (der einzige Pfad, der
`get_new_files_vs_main` aufruft).

**Erforderliche Änderung:** AC-1444.3 auf einen inhaltlichen Minimal-Rubric
heben (z. B. „nennt konkret, wodurch die Surface unverifiziert ist und welcher
Probe sie verifizieren würde“, Mindestlänge). AC-1444.5 um „die Warnung erscheint
in `--check`/`--init` und bricht keine bestehende Warnungszählung“ ergänzen.
AC-1445.2 um einen `--changed`-Lauf im Scratch-Repo erweitern.

---

### m1 — MINOR — Provenance-Skip deckt nur einzeilige Skalare

**Spec:** `:235-246` (IC-1441-1).

**Problem:** `_provenance_value` prüft `^<key>\s*:`. Ein YAML-Block-Skalar oder
eine Liste unter `generated-from:` (`- 1-generic/provider-expert.md@1.5.1`)
trifft die Regel nicht; der Rollen-Token im Pfad matcht weiterhin
(`(?<![\w-])…(?![\w-])` erlaubt `/` davor und `.` danach). Der Vertrag
„Provenance-Werte sind keine Rollen-Mentions“ (`:177-181`) gilt damit nur für
die heutige Einzeiler-Form.

**Erforderliche Änderung:** Entweder den Skip auf den gesamten
Frontmatter-Block des Keys ausdehnen oder die Einschränkung als bekannte Grenze
in IC-1441-1 dokumentieren.

---

### m2 — MINOR — AC-1442.2/.4 nennen die falschen Identifier bzw. Schreibweisen

**Spec:** `:456-457` (AC-1442.2), `:461-465` (AC-1442.4).

**Problem:** `--doctor` meldet die Known-Issue-ID `routing-keyword-overlap-active`
(`config/known-issues.yaml:505-509`), nicht `routing.keyword-overlap`. Und
`KNOWN_KEYWORD_OVERLAPS` ist auf normalisierte (casefold) Keys geschlüsselt
(`tests/test_routing_overlap.py:28-48`, `_normalize:58-59`); „erwartet: `Audit`“
würde als Key nie greifen — richtig ist `audit`.

**Erforderliche Änderung:** Identifier/Schreibweise in den ACs korrigieren.

---

### m3 — MINOR — AC-1443.2 kann auf dem Pre-Fix-Stand nicht fehlschlagen

**Spec:** `:483-485`.

**Problem:** Beide Zahlen (0 `variable-unreferenced`, 1
`doctor.dead-variable-code-quality-rules`) sind bereits vor der Schließung
identisch. Als Nicht-Regressionsanker ist das legitim, als „Given/When/Then“-AC
ohne Kennzeichnung irreführend.

**Erforderliche Änderung:** AC als expliziten Nicht-Regressions-Check labeln
(oder mit einem zweiten, echten Kriterium verbinden, z. B. Wortlaut-Präsenz im
Issue-Kommentar).

---

### m4 — MINOR — „Einziger Konsument der Keywords“ unterschätzt den Render-Fan-out

**Spec:** `:109-112`.

**Problem:** Gelesen wird die Keyword-Config tatsächlich nur in
`delegation_table.py`; gerendert werden die Keywords aber auch über
`config.py:3773` (`INTENT_ROUTING_TABLE`), `agents.py:276+` (route_intent-Tool-
Definition) und `intent_routing.py:217`/`:162-208` (`routing-details.md`, neun
Provider-Dateien, in `tests/fixtures/ac01-baseline/hashes.json` gehasht). Kein
zusätzlicher getrackter Datei-Effekt, aber R2 (`:706-708`) beschreibt den
Blast-Radius zu klein.

**Erforderliche Änderung:** Satz präzisieren; R2 um `routing-details.md` ergänzen.

---

### i1 — INFO — Bewusste Grenzen sind sauber dokumentiert

Frontmatter-/Detektor-Trennung (ADR-1), `routing.priority`-Verzicht (ADR-2),
`--doctor`-Semantik unverändert (Nicht-Ziele), leere Allowlist (ADR-7) und
No-Bump (ADR-6) sind sauber begründet. Trace-Anker (`:782-789`) und
`Status: Entwurf` sind korrekt, es gibt keinen APPROVED-Marker. Die `<…>`-Notation
in den Interface Contracts ist Signatur-/Beispielnotation, kein unaufgelöster
Platzhalter.

## Verdict

**CHANGES_REQUESTED.**

Die Evidenzqualität ist überwiegend hoch — die zitierten Zeilen in
`active_set_refs.py`, `crossrefs.py`, `temp_literals.py`, `context_budget.py`,
`doctor_predicates.py`, `doctor_registry.py`, `known-issues.yaml`,
`doctor_detectors.py`, das Schema `:3278` und die Keyword-Zeilen in
`role-defaults.yaml` stimmen am HEAD. Der Entwurf scheitert jedoch an zwei
gemessenen Größen, die die gesamte PR-/Gate-Struktur tragen:

1. **#1441-Umfang (B1):** Der neue Source-Guard ist mit 13 Dateien nicht grün;
   mehrere aktive Templates und Rule-Dateien außerhalb der Liste enthalten
   ungeschützte Nennungen inaktiver Rollen. Damit fallen AC-1441.1, AC-1441.2
   und das Wellen-Gate; PR-A1 ist mit hoher Wahrscheinlichkeit XL.
2. **#1442-Dateiliste/Gates (M1):** Drei bestehende Tests/Artefakte werden rot,
   ohne in der Spec vorzukommen (Keyword-Overlap-Check mit hartkodierter 9,
   Rollen-Eval-Korpus, Compact-Golden); die Topologie-Aufzählung ist sachlich
   falsch, und AC-1442.6 ist nicht testbar (M2).

Dazu kommen zwei Vertrags-Lücken (M3 Keyword-Strings, M4 Template-Version-Bump),
die vor einer Freigabe entschieden sein müssen, weil sie konsumentensichtbar
sind. Nach Korrektur von B1, M1–M4 ist die Welle als Konzept tragfähig und kann
in `quality_pipelines.concept-driven-dev` weiterlaufen; die Richtung
(sequenzielle, einzeln revertierbare PRs, keine Schema-/Contract-Änderung) ist
richtig.

## Was dieses Review nicht abdeckt

- Keine Ausführung der Gates (read-only Review); die Zahlen wurden aus dem
  Quellbaum und den zitierten Tests abgeleitet, nicht neu gemessen.
- Keine Bewertung der Issue-Texte selbst.
- Keine Prüfung der späteren Plan-/Implementierungsdetails.

---

# Runde 2 — Rev. 1.1 (2026-12-04)

> **Reviewed artefact:** Rev. 1.1, 37 ACs, 4 PRs (A1 16 / A2 17 / B 18 / C 8)
> **Basis:** HEAD `efe971e25a65eb45ab75e1349b3be85a4c06cec5` (read-only)
> **Verdict Runde 2:** CHANGES_REQUESTED (3 MAJOR, 4 MINOR, 1 INFO)

## Status der Runde-1-Findings

| Finding | Status | Beleg |
|---|---|---|
| **B1** Guard-Scope | **OFFEN (Rest)** | Scope-Quelle ist `project.yaml:roles:` statt `ActiveSet.roles`; dadurch `se-component-requirements.md` im Scope (11 Nennungen), und `validator.md:100` bleibt ungedeckt (DOD-Gate statt `ROLE_*`). AC-1441.2 (`[]`) scheitert an zwei Dateien, die nicht in PR-A1 stehen. |
| **M1** PR-B-Liste/Gates | **RESOLVED** | Die 6 Topologie-Goldens stimmen exakt mit der Messung (`grep -l "ideation||"`): `declared-primary`, `declared-subagent`, `derived-primary.opencode`, `unset-derived-subagent.{claude,gemini,opencode}`; `compact-golden/orchestrator.md`, beide `roles/*.generated.yaml` und `test_routing_keyword_overlap_check.py` sind enthalten; 18 ≤ 20. |
| **M2** `intents.yaml`-AC | **RESOLVED (MINOR-Rest)** | Kein nicht existierender Test mehr; AC-1442.8 ist aber weiterhin eine Inhalts-, keine Programm-Assertion. |
| **M3** Keyword-Strings | **OFFEN (neu)** | Strings sind jetzt natürlichsprachig, verletzen aber den eingefrorenen Routing-Language-Guard (Umlaute/ß, Allowlist-Ratchet). |
| **M4** Template-Bumps | **RESOLVED** | 13 Patch-Bumps + AC-1441.8 (`--changed`) + ADR-10; `_PLAN_CHANGED_ROLES` (`test_conventions_platform_cascade.py:77-80`) deckt die drei Pins wirklich nicht — Entscheidung korrekt belegt. |
| **M5** Scope/Pin | **TEILWEISE** | Eine Scope-Definition + Pin-Arbeitsposten vorhanden; die Definition selbst ist die falsche Quelle (siehe B1-Rest). |
| **M6** #1444/#1445-ACs | **RESOLVED (mit Folgefehler)** | Rationale-Rubric, Pre-Fix-Rot, E2E-`--changed` vorhanden; AC-1444.6 widerspricht aber dem neuen Signal (neues Finding, s. u.). |
| **m1** Block-Skalar | **RESOLVED** | `_provenance_block` deckt Skalar, `|`-Block und Liste; Grenzen dokumentiert. |
| **m2** Doctor-ID/casefold | **RESOLVED** | `doctor.routing-keyword-overlap-active`, casefold-Keys. |
| **m3** Nicht-Regression | **RESOLVED** | AC-1443.2 explizit gelabelt. |
| **m4** Fan-out | **RESOLVED** | `:141-149` nennt alle vier Materialisierungen, R2 entsprechend. |

## Neue/verbleibende Findings

### B1-Rest — MAJOR — Guard-Scope nutzt die ungefilterte `roles:`-Liste, nicht den aktiven Satz

**Spec:** `:287-294` (`active_render_files`), `:494-495` (AC-1441.2), `:643-660`
(PR-A1-Liste), ADR-9 `:910`.

**Problem:** `active_render_files` ist definiert als „`agents/1-generic/<role>.md`
für jede Rolle aus `.meta-config/project.yaml` → `roles:` (Datei muss existieren)“.
Die produktive Menge ist aber `compute_active_set(...).roles`
(`scripts/lib/active_set.py:131-134`, `resolve_active_roles(...,
require_template=True)`), die zusätzlich die Activation-Gates anwendet
(`scripts/lib/roles.py:256-268`). Konkret:

1. `se-component-requirements` steht in `roles:` (`project.yaml:152`), wird aber
   vom Gate `se` (`activation_groups.se.default: false`,
   `role-defaults.yaml:2587-2593`, `systems-engineering.enabled: false` in
   `project.yaml:18-19`) verworfen — es ist der eine
   `active-set.gate-dropped`-Warning der Baseline. Der Guard nach Spec-Definition
   scannt die Datei dennoch; sie enthält ungeschützte `se-critic`/`se-architect`/
   `se-interface-mgr`-Nennungen in Prosa, JSON und einem YAML-Fence
   (`se-component-requirements.md:26,28,56,94,103,120,131,144,172,179,276`).
2. `validator.md` ist aktiv (`project.yaml:135`, Gate `validator` erfüllt), steht
   nicht in den 13, hat aber `{{#if DOD_SECURITY_AUDIT}}…security-auditor…{{/if}}`
   (`validator.md:100`). `D-CONDITIONAL` deckt nur `ROLE_*_ACTIVE`
   (`conditional_block_roles:352`, `_flag_role:307-311`); das `<context>` von
   `validator.md:91-103` hat keine `## Role and boundary`-Überschrift, also
   greift auch `D-BOUNDARY` nicht.

Beides verletzt AC-1441.2 (`inactive_role_mentions() == []`) und widerspricht
ADR-9 („kein Fix ohne Produktionsbefund“) — ADR-9 gilt hier in die andere
Richtung: ein Guard-Finding ohne Produktionsbefund.

**Erforderliche Änderung:** Scope-Quelle auf `compute_active_set(...).roles`
(aktiv, post-gate) festlegen und in IC-1441-2/AC-1441.2 identisch benennen.
Zusätzlich `validator.md:100` entweder rollenneutral umformulieren (Datei in
PR-A1 aufnehmen → 17 Dateien, noch ≤20; PR-A2 dann 18) oder `D-CONDITIONAL` um
positive Nicht-`ROLE_*`-Flags erweitern und diese Erweiterung mit einem
Fixture-Negativanker absichern. Eine pauschale Ausnahme für
`se-component-requirements` wäre eine zweite Scope-Verletzung.

---

### N1 — MAJOR — Die finalen Keyword-Strings brechen den eingefrorenen Routing-Language-Guard

**Spec:** `:329-343` (IC-1442-1), `:533-537` (AC-1442.5), PR-B-Liste `:686-705`.

**Problem:** Der Guard ist ein Ratchet, kein Hinweis:

- `tests/test_routing_language_guard.py:59-83` ruft
  `find_german_keywords` (`tests/test_routing_keywords_language_neutral.py:36-45`),
  das `_UMLAUT_RE = [äöüßÄÖÜ]` **oder** ein Stoplist-Wort außerhalb
  `config/routing-language.yaml: keyword_allow` als rot wertet.
- Zwei der neuen Strings enthalten Umlaute/ß: `A11y im Browser prüfen`
  (`ü`) und `kleine Umbaumaßnahme` (`ß`). Beide sind nicht allowlistet →
  `test_keywords_are_canonical` und
  `test_real_keywords_are_language_neutral_or_allowlisted` werden rot.
- Ein Allowlist-Eintrag ist keine Ausweichlösung: `keyword_allow` darf nur
  schrumpfen (`test_allowlist_only_shrinks`, `PHASE0_ALLOW_MAX = 17`,
  `test_routing_keywords_language_neutral.py:23,77-79`).
- `tests/test_routing_language_guard.py` fehlt in der PR-B-Liste und in jedem AC.

**Erforderliche Änderung:** Die beiden Strings sprachneutral fassen (z. B.
`browser accessibility`, `small refactor`) und `tests/test_routing_language_guard.py`
in AC-1442.5/.10 als Gate aufnehmen.

---

### N2 — MAJOR — AC-1444.6 widerspricht AC-1444.5 und IC-1444-2

**Spec:** `:582-587` (AC-1444.5/.6), `:384-388` (IC-1444-2).

**Problem:** Die `--check`-Summary zählt `len(self.warnings)`
(`scripts/lib/log.py:172-180`). IC-1444-2 emittiert pro aktivem Provider eine
`log.warning(...)`, und AC-1444.5 verlangt genau diese 3 Zeilen im
`--check`-Output. Damit steigt die Summary von `11 warning(s)` auf `14`;
AC-1444.6 fordert aber ausdrücklich „bestehende Warnungszählung
(`11 warning(s)`) ist unverändert“. Beide ACs können nicht gleichzeitig grün
sein. (Aktiv sind genau Claude/Opencode/Gemini, `project.yaml:6-9` — die Zahl 3
selbst stimmt.)

**Erforderliche Änderung:** AC-1444.6 auf `14 warning(s)` (bzw. `11 + 3`) ändern
und die Zahl als Pre-/Post-Delta dokumentieren; alternativ das Signal als
`log.note`/INFO ohne Warning-Zähler emittieren — dann AC-1444.5 anpassen.

---

### m5 — MINOR — Die 66/72-Arithmetik schließt nicht, die Erklärung ist technisch falsch

**Spec:** `:69-88`.

**Problem:** Die Tabelle summiert 66, die Gate-Zahl ist 72; die Differenz wird
mit „Dedupe-Zählung `(check, file, message)`“ erklärt. `_dedupe`
(`active_set_refs.py:234-241`) kann nur exakte Duplikate entfernen, nie 6
Findings hinzufügen; die Message enthält Rolle und Zeilenzahl, ist also je
Rolle/Datei distinkt. Zudem ist eine Finding-Menge nie größer als die Zahl der
Mention-Zeilen. Die Dateimenge (13) ist davon nicht betroffen, die Tabelle aber
ist als Beleg unbrauchbar.

**Erforderliche Änderung:** Entweder die echte Per-Datei-Aufschlüsselung aus
`--check` einsetzen oder die Spalte streichen und nur „13 Dateien, 72 Findings
(gemessen)“ stehen lassen.

---

### m6 — MINOR — „fünf verbotene Komposita“, benannt sind drei

**Spec:** `:533-537` (AC-1442.5) vs. `:339-341`.

**Problem:** AC-1442.5 fordert „**keinen** der fünf verbotenen Komposita“, die
Spec nennt aber nur drei (`E2E-Accessibility-Check`, `Refactoring-Bedarf`,
`Architektur-Recherche`). Der fünfte Bezug existiert nicht.

**Erforderliche Änderung:** Zahl auf drei korrigieren oder die Liste ergänzen.

---

### m7 — MINOR — AC-1441.4 beschreibt eine ungültige YAML-Fixture

**Spec:** `:500-503`.

**Problem:** „Given eine Fixture mit Frontmatter `based-on: "…"`,
`based-on: |` mit Folgezeile und `generated-from:` + Liste“ — zwei `based-on`-Keys
in einem Dokument sind ungültiges/überschreibendes YAML. Der Test kann so nicht
gebaut werden wie beschrieben.

**Erforderliche Änderung:** „je eine Fixture“ (drei getrennte Fälle) formulieren.

---

### m8 — MINOR — AC-1442.8 bleibt ohne ausführbares Gate

**Spec:** `:547-549`.

**Problem:** `tests/orchestration/fixtures/intents.yaml` hat weiterhin keinen
Konsumenten (kein Test lädt `intents`; die Dry-Run-Engine nimmt programmatische
`SubTask`s). AC-1442.8 ist als Inhaltsänderung sinnvoll, aber „When der Test/die
Fixture-Prüfung läuft“ benennt keinen ausführbaren Test und kann nicht rot
werden.

**Erforderliche Änderung:** Entweder einen kleinen Fixture-Konsistenztest
(`intents.yaml` × aktive Keywords) ergänzen oder AC-1442.8 als redaktionellen
Schritt ohne Gate-Ambition labeln.

---

### i2 — INFO — ADR-10 ist korrekt belegt

`test_conventions_platform_cascade.py:77-80` prüft nur `_PLAN_CHANGED_ROLES`
(ideation, explorer, concept-architect, concept-specifier, concept-reviewer,
planner, orchestrator, documenter); die drei Pins (`hacs-code-reviewer`,
`hacs-tester`, `homeassistant-log-analyzer`) liegen außerhalb. Die Entscheidung
„Pin unverändert + R11“ ist nachvollziehbar; `concept-architect`/
`concept-reviewer` werden gebumpt, haben aber keine pin­nenden Overrides.

## Verdict Runde 2

**CHANGES_REQUESTED.**

Die Revision hat den Großteil der Runde-1-Findings sauber geschlossen: PR-B ist
mit 18 Dateien und der exakt gemessenen 8er-Golden-Menge korrekt, M4 inklusive
`--changed`-AC und `based-on`-Entscheidung ist belegt, m1–m4 sind eingearbeitet,
IC-1445-2 vermeidet die `/tmp/`-Falle korrekt (`{{` ist in
`_ABSOLUTE_VALUE_PREFIXES`, `temp_literals.py:118-119`; `SYSTEM_TEMP_LITERAL_RE`
greift nicht). Die Änderungslog-/ADR-Nummerierung (ADR-1…ADR-10) und die
AC-Zählung (9+10+2+7+7+2 = 37) stimmen.

Drei Punkte sind aber keine Wortkosmetik, sondern deterministisch rot:

1. **B1-Rest:** Scope-Quelle `roles:` statt `ActiveSet.roles` zieht
   `se-component-requirements.md` (11 Nennungen) in den Guard; `validator.md:100`
   (DOD-Gate) bleibt ungedeckt. AC-1441.2 ist mit der 16-Datei-Liste nicht
   erreichbar.
2. **N1:** Zwei finale Keywords enthalten Umlaute/ß und verletzen den
   eingefrorenen Ratchet (`tests/test_routing_language_guard.py`), der weder in
   der Dateiliste noch in einem AC auftaucht.
3. **N2:** AC-1444.5 und AC-1444.6 können nicht beide grün sein (Warning-Zähler
   `log.py:178`).

Nach Korrektur dieser drei Punkte (plus der vier MINOR-Wortlaute) ist die Spec
freigabefähig; die Struktur (4 sequenzielle PRs, alle ≤20 Dateien, kein
XL-Zuschnitt) trägt.

---

# Runde 3 — Rev. 1.2 (FINAL, 2026-12-04)

> **Reviewed artefact:** Rev. 1.2, 38 ACs, 4 PRs (A1 17 / A2 17 / B 18 / C 8)
> **Basis:** HEAD `efe971e25a65eb45ab75e1349b3be85a4c06cec5` (read-only)
> **Verdict Runde 3:** CHANGES_REQUESTED (1 MAJOR, 3 MINOR, 1 INFO)

## Status der Runde-2-Findings

| Finding | Status | Beleg |
|---|---|---|
| **B1-Rest** Scope | **RESOLVED** | `active_render_files` nutzt `compute_active_set(cfg, REPO_ROOT, repo_root).roles` (`:320-334`), Signatur stimmt (`scripts/lib/active_set.py:103-134`, `roles.py:256-268`). `se-component-requirements` fällt über das SE-Gate raus (`project.yaml:18-19`, `role-defaults.yaml:2587-2593`); `validator` ist aktiv (`project.yaml:135`). `validator.md:100`-Fix ist `marker_problems`-konform (Inline-Marker derselben Zeile, vgl. `test_marker_problems_accepts_nested_block_directives_on_one_line:892-893`) und `inline_conditional_spans` deckt den positiven `ROLE_SECURITY_AUDITOR_ACTIVE`-Zweig. A1=17 plausibel. |
| **Gemini-Provenance** | **RESOLVED** | Verifiziert: `.gemini/agents/claude-expert.md:19` = `<!-- agent-meta-provenance: version=1.0.0 hint=… based-on=1-generic/provider-expert.md@1.5.1 generated-from=… -->`, `.claude/agents/claude-expert.md:17` = `based-on: …`, `.opencode/agents/claude-expert.md` = keins. Damit 6 INFO + 6 WARNING = 12 Detektor-Artefakte über 6 Rollen; 66 + 6 = 72 ✓, 72 + 6 = 78 ✓. `_is_provenance_comment`-Regex + `based-on=`-Bedingung trifft die reale Zeile exakt. |
| **N1** Sprachneutralität | **RESOLVED** | Alle neuen Strings ASCII (`browser accessibility`, `browser a11y check`, `product vision`, `product idea`, `small refactor`) ohne Umlaut/ß und ohne Stoplist-Wort; `test_routing_keywords_language_neutral.py` in PR-B (Nr. 4) und AC-1442.9; `keyword_allow`/`PHASE0_ALLOW_MAX` explizit unberührt (`:257`, `:392-394`, ADR-11). |
| **N2** Warning-Zähler | **RESOLVED** | AC-1444.6 und AC-W.1 fordern `14 warning(s)`; `doctor.surface-unverified` bleibt 11; IC-1444-2/R5 dokumentieren das Delta; V0 Schritt 5 prüft auf `11 warning`-Pins. |
| **m5** 66/72 | **RESOLVED** | Tabelle summiert 66 (21+6+6+6+3·9) + 6 Gemini = 72; WARNINGs separat als 6. |
| **m6** drei Komposita | **RESOLVED** | `:376` und AC-1442.5 „drei“. |
| **m7** Fixtures | **RESOLVED** | Drei getrennte Fixtures (AC-1441.4/.5/.6). |
| **m8** `intents.yaml` | **RESOLVED** | Aus PR-B entfernt, AC gestrichen, in Nicht-Ziele + R12 dokumentiert. |

## Verbleibendes Finding

### R3-1 — MAJOR — Der `standalone/`-Export fehlt in PR-A2; `test_standalone_export_in_sync.py` wird rot

**Spec:** `:716-743` (PR-A2-Liste), `:679-681` (Klassen/≤20), `:805` und `:924`
(„34 Dateien“), `:893-896` (R1-Rebaseline-Umfang).

**Problem:** `standalone/agents/<role>.md` wird aus `agents/1-generic/<role>.md`
gerendert (`scripts/lib/standalone.py:439-461`; Frontmatter wird entfernt, Body
nicht). Die 13 Body-Neutralisierungen ändern daher 13 **getrackte** Dateien:
`standalone/agents/{code-reviewer,agent-meta-manager,tester,data-engineer,api-specialist,
app-lifecycle-governor,concept-architect,concept-reviewer,dependency-auditor,
incident-responder,log-analyzer,prompt-engineer,ui-ux-designer}.md` (alle
vorhanden; z. B. `standalone/agents/code-reviewer.md:176-179` trägt
`backend-reviewer`/`database-reviewer`/`ui-reviewer`).

Das ist ein deterministisches Gate:
`tests/test_standalone_export_in_sync.py:14-22` führt
`sync.py --render-standalone --check` aus und schlägt bei stale `standalone/` fehl
(„nothing gated it“ ist der dokumentierte Grund des Tests). `sync.py --check`
deckt `standalone/` nicht ab (`cli_commands.py:597` nur mit
`--render-standalone`), deshalb fängt keiner der ACs (1441.8/.9, W.1/.2) den
Fehler. Auch `scripts/rebaseline.py` kennt die Fläche
(`step_standalone`, `standalone/**` in der Allowlist, `rebaseline.py:182,317-318`),
sodass der vorgeschriebene Rebaseline-Lauf die Dateien als geändert meldet.

Folgen: (a) AC-1441.8 („einzigen geänderten … die der PR-A2-Liste“) ist falsch;
(b) A2 wären 17 + 13 = **30** Dateien, also >20 → die Aussage „kein XL-Zuschnitt“
(`:679-681`) und „34 Dateien“ (`:805`, `:924`) stimmen nicht; (c) CI wird rot.
`validator.md` bleibt korrekt außen vor: der Body-Diff liegt im
`DOD_SECURITY_AUDIT`-Zweig, der in `_CONDITIONAL_FALSE_FLAGS`
(`standalone.py:135`) false ist, und der Golden hat kein Frontmatter
(`slimming-golden/validator.md:85-86`, verifiziert).

**Erforderliche Änderung:** Die 13 `standalone/agents/*.md` in die Rebaseline
aufnehmen und A2 in zwei PRs ≤20 aufteilen (z. B. A2 = 13 Golden + 4 Manifeste,
A2b = 13 Standalone-Exporte) → 5 PRs; `tests/test_standalone_export_in_sync.py`
in AC-1441.8/.9 bzw. AC-W.2 als Gate ergänzen; R1/Q1-Dateizahlen korrigieren.

### m9 — MINOR — `get_intent_routing_table`-Zeile

**Spec:** `:147` nennt `delegation_table.get_intent_routing_table (:447)`.
Tatsächlich steht die Funktion bei `scripts/lib/delegation_table.py:437`. Reine
Evidenzdrift (V0 fängt sie); keine Verhaltenswirkung.

### m10 — MINOR — AC-1442.5 zählt zwei unveränderte Rollen als „betroffen“

**Spec:** `:573-578` nennt „die fünf betroffenen Rollen“ inkl.
`accessibility-specialist` und `refactoring-specialist`, die laut IC-1442-1
(`:369`, `:374`) **unverändert** bleiben. Die Assertion ist harmlos (sie müssen
ihre Trigger behalten), aber „betroffen“ ist irreführend.

### m11 — MINOR — Kein Full-Suite-Gate in der Welle

**Spec:** AC-1441.9, AC-1442.9, AC-1445.7, AC-W.2 nennen jeweils nur eine
Datei-Teilmenge. Genau dadurch blieb R3-1 unentdeckt. Empfehlung für den Plan:
in AC-W.2 zusätzlich `python -m pytest -q` (oder mindestens
`tests/test_standalone_export_in_sync.py tests/test_context_budgets.py
tests/test_ac01_render_identity.py`) aufnehmen. `tests/test_context_budgets.py`
ist unkritisch: `harness-roster` hat 4 KB Toleranz
(`test_context_budgets.py:46-48,375`), die Body-Deltas liegen darunter — deshalb
nur ein Hinweis, kein Blocker.

### i3 — INFO — Restliche Prüfpunkte sind konsistent

- AC-Zählung: 11 + 9 + 2 + 7 + 7 + 2 = 38 ✓; Änderungslog 30 → 37 → 38 ✓.
- ADR-1…ADR-11 vorhanden und referenziert (ADR-9/ADR-11 in Q-Abschluss, ADR-10 in
  R11) ✓; `spec-id`/Trace-Anker/`Status: Entwurf` ✓; kein APPROVED-Marker.
- Dateizahlen B=18/C=8 unverändert ≤20 ✓; Topologie-Set (6) deckt sich mit der
  Messung; `compact-golden` und die zwei Eval-YAMLs enthalten ✓.
- `intents.yaml`-Rest ist als Out-of-Scope (R12) sauber deklariert; kein Gate
  hängt daran.
- Gemini-Kommentar-Skip verbreitert den Detektor nicht: die Regex verlangt
  `<!-- agent-meta-provenance:` **und** `based-on=`/`generated-from=`; eine
  normale Prosa-Zeile bleibt Finding (AC-1441.6).

## Verdict Runde 3

**CHANGES_REQUESTED.**

Alle Runde-2-Findings und die Orchestrator-Korrektur sind inhaltlich korrekt
eingearbeitet; die Spec ist bis auf **einen** strukturellen Punkt freigabefähig.
Der verbleibende MAJOR ist mechanisch behebbar (13 Dateien + eine PR-Abspaltung +
ein Gate) und ändert das Design nicht: `standalone/` ist eine getrackte,
generierte Fläche, die `sync.py --check` nicht abdeckt, deren Frische aber
`tests/test_standalone_export_in_sync.py` erzwingt. Nach dieser einen Korrektur
ist die Welle aus Review-Sicht **APPROVED**-fähig; die vier MINOR-Punkte sind
Plan-/Wortlaut-Hinweise ohne Verhaltensrisiko.
