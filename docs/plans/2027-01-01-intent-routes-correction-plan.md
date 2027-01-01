---
pipeline_stages:
  implement: 1
status: APPROVED
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: L
---
# Intent-Routen: Korrektur im heutigen Format — Implementation Plan

> Status: APPROVED
> Freigabe: 2027-01-01 durch den User, übermittelt von der zuweisenden Session. Entschieden: E-1 B, E-2 A, E-3 A, E-4 A, E-5 A, E-6 A. Zusatz: `not_for` code-reviewer -> security-auditor freigegeben, nur für Stufe 2 vorgemerkt.

**Goal:** Die zwölf freigegebenen Anfragen treffen im heutigen Format so weit wie möglich die richtige Rolle; tote und zu breite Trigger verschwinden.

**Architecture:** Nur Daten (`config/role-defaults.yaml`) plus eine Korrektur im Eval-Katalog-Generator. Kein neues Feld, keine neue Stufe, keine Template-Änderung.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest.

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Status APPROVED; Stufe 7 mit Nutzerentscheidung 10, IC-8, IC-9, IC-10). Dieser Plan zieht den Teil von Stufe 7 vor, der ohne `not_for` geht (E-4).

## Global Constraints

- **Routing:** Alle Implementierungs-, Review- und Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein.
- Kein `not_for`, kein `priority`, keine Manifest-Datei, keine Änderung an `agents/1-generic/`.
- Tests immer `python3 -m pytest -p no:homeassistant <Dateien>`, nie parallel; volle Suite nur in der CI.
- Höchstens 12 Trigger je Rolle, je 2–60 Zeichen, ohne `;` und `|`.
- Neue Trigger ohne Umlaut und ohne Wort aus `_STOPLIST`; `keyword_allow` darf nur schrumpfen.
- Kein neuer Pin in `tests/test_context_budgets.py`.
- Generierte Dateien nur per `python3 scripts/sync.py` ändern.
- Commits Englisch, mit den Trailern der Projektregel.

## Befund: was heute wirkt

| Punkt | Stand | Beleg |
|---|---|---|
| `not_for` | Wirkt nirgends. In `routing-overrides` und `role-defaults.yaml` bricht es den Sync ab (`routing.field-not-allowed`) | `scripts/lib/routing_manifest.py`: `_OVERRIDE_FIELDS`, `_entry_findings`, `check_framework` |
| `not_for` im Renderer | kein fünftes Feld | `scripts/lib/agents.py`: `render_routing_lines` |
| `not_for` im Schema | fehlt | `config/project-config.schema.json` |
| `not_for` im Orchestrator | Schritt 2 der Match-Reihenfolge nennt es schon, ohne Daten | `agents/1-generic/orchestrator.md` §3 |
| `priority` | wirkt (`prio:<N>`), keine Rolle setzt sie; `tests/test_routing_priority.py::test_rule_dict_without_priority_has_no_key` verlangt das | `delegation_table.get_routing_rules` |
| Reihenfolge | Pipeline-Signal schlägt jeden Rollen-Treffer | `orchestrator.md` §3, Schritt 1 |
| Eval-Generator | **Fehler:** liest ein de/en-Mapping als Schlüsselliste. `rx-tester-01` hat `task: Deutsch` | `scripts/gen_role_routing_eval_catalog.py::_patterns`, `tests/routing-llm-eval/roles/catalog.generated.yaml` |
| Überschneidungs-Test | `_examples_by_role` liest Mappings ebenso; ein zweites Mapping macht ihn rot | `tests/test_routing_overlap.py` |

Folge der Reihenfolge: `documenter` (alle vier Trigger gleich den Signalen von `docs-update`), `knowledge-gardener` („aufräumen“ von `refactor`), `concept-reviewer` („Konzept“ von `concept-development`) und `bug-feature-analyzer` („Triage“ von `quick-fix`) werden heute von Pipelines überdeckt.

## Zählung der Rollen (Quelle `config/role-defaults.yaml`)

| Gruppe | Anzahl | davon `orchestrator_only` | Plan |
|---|---|---|---|
| `keyword` | 88 | 2 (`bug-feature-analyzer`, `knowledge-indexer`) | 25 geändert, 63 unverändert |
| `name_only` | 15 | 13 | unverändert |
| `excluded` (`orchestrator`) | 1 | 0 | unverändert |
| **Summe** | **104** | **15** | |

Geändert: 22 Rollen bei den Triggern, 12 bei den Beispielen, 25 in der Vereinigung.

Außerhalb der Tabelle, weil die Quelle für sie kein Routing hat: sieben Skill-Rollen in `config/skills-registry.yaml` (`change-manager`, `quality-auditor`, `requirements-architect`, `risk-analyst`, `test-engineer`, `home-organization-specialist`, `opengrid-designer`; Routing erst Stufe 3) und die Plattform-Templates ohne `role-defaults`-Eintrag (Issue #1696). `routing-overrides` setzt dieses Projekt nicht.

## Rollentabelle

`de:`/`en:` = neues Mapping `{"Deutsch": [...], "English": [...]}`. „—“ = kein `not_for` vorgesehen. Wortlaut der `not_for` steht im Abschnitt „Vormerkung `not_for`“; alle gelten **ab Stufe 2** (Daten) und erscheinen ab dann in der Zeile.

| Rolle | Trigger vorher | Trigger nachher | Beispiele vorher / nachher | not_for (ab Stufe) | Begründung |
|---|---|---|---|---|---|
| accessibility-specialist | accessibility;a11y;WCAG;ARIA;screen reader;keyboard navigation;color contrast;focus management | unverändert | unverändert | Stufe 2 | Liste ist per Test gepinnt; Browserfall über e2e-tester |
| agent-meta-manager | Meta-Fragen;agent-meta;Agenten verwalten | unverändert | unverändert | — | passt |
| agent-meta-scout | Scout;neue Skills;Ökosystem | unverändert | unverändert | — | passt |
| ai-governance-engineer | Modellrisiko;Model Card;EU AI Act;NIST AI RMF;Risikoklassifikation KI;Bias-Bewertung;Decision Record;KI-Governance | unverändert | unverändert | — | passt |
| ai-observability-engineer | Task Success Rate;Reasoning Quality;Approval Request Rate;Agenten-Telemetrie;Token-Kosten pro Task;Drift-Erkennung;Agenten-Observability | unverändert | unverändert | — | passt |
| ai-security-guardian | AI code security;vibe coding security;halluzinierte Dependencies;fake packages;fabricated IAM;insecure defaults;brittle logic;phantom endpoints | unverändert | unverändert | — | passt |
| api-specialist | API;OpenAPI;Contract-First | **REST endpoint**;**API design**;**API contract**;OpenAPI;Contract-First | unverändert | — | „API“ fängt jede API-Doku und API-Review |
| app-lifecycle-governor | App Ownership;orphan app;Lifecycle Management;Deprecation Plan;SLA Validation;Data Classification;App Inventory | unverändert | unverändert | — | passt |
| backend-reviewer | Backend Review;API prüfen;Silent Failures | unverändert | unverändert | — | passt |
| bug-feature-analyzer | Triage;Bug/Feature;klassifizieren | Triage;Bug/Feature;klassifizieren;**Issue triagieren** | vorher „Triagiere die neue Issue-Meldung.“; de: „Triagiere das Issue: Bug oder Feature?“ en: „Triage this issue: bug or feature request?“ | — | Anfrage 4 bekommt einen wörtlichen Treffer |
| chaos-engineer | name_only | unverändert | unverändert | — | name_only |
| claude-expert | Claude;Claude Code | **Claude Code** | unverändert | — | „Claude“ trifft jede Erwähnung des Modells oder Providers |
| code-reviewer | Code Review;Code-Qualität;Audit | unverändert | unverändert | Stufe 2 | „Audit“ bleibt: bekannte Überschneidung, Test braucht dieses Paar |
| concept-architect | Systemdesign;Systemarchitektur;Komponenten-Design;Trade-off | Systemdesign;Systemarchitektur;Komponenten-Design;Trade-off;**Trade-offs** | vorher „Entwirf das Systemdesign für die komplexe Änderung.“, „Analysiere die Trade-offs für die Komponenten-Grenzen.“; de: „Entwirf die Systemarchitektur für das Event-System.“ en: „Design the system architecture for the event system.“ | — | Anfragen 1 und 5. „Trade-offs“ kommt von der Pipeline concept-development |
| concept-reviewer | Konzept Review;Design Review | Konzept Review;Design Review;**concept review**;**Design-Dokument** | vorher „Reviewe das Konzept auf Vollständigkeit und Risiken.“; de: „Prüfe das Design-Dokument auf Lücken und Risiken.“ en: „Review the design document for gaps and risks.“ | — | Anfrage 6; englischer Begriff fehlte |
| concept-specifier | Spezifikation;Konzept-Spezifikation;Interface-Contracts | unverändert | unverändert | — | passt |
| context-engineer | name_only | unverändert | unverändert | — | name_only |
| continue-expert | Continue | **Continue.dev**;**Continue-Agents** | unverändert | — | „continue“ ist Alltagswort |
| control-framework-assessor | Kontrollrahmen pruefen;COSO;COBIT;ITGC;Kontrollaktivitaeten bewerten;Wirksamkeit der Kontrollen;Kontrollumfeld;Pruefungsfeststellung;Restrisiko bewerten;Three Lines | unverändert | unverändert | — | passt |
| copilot-expert | Copilot;GitHub Copilot | unverändert | unverändert | — | passt |
| copyeditor | Lektorat;Stil verbessern;Satzbau;Wortwiederholungen;roter Faden;copyediting | unverändert | unverändert | — | passt |
| data-engineer | ETL;ELT;data pipeline;data quality;lineage;streaming;batch;schema registry | unverändert | unverändert | — | passt |
| database-engineer | database;schema;migration;query optimization;index;SQL;db-design | unverändert | unverändert | — | breit, aber Kerngebiet |
| database-reviewer | Datenbank Review;Migration prüfen;SQL Review | unverändert | unverändert | — | passt |
| dependency-auditor | dependency;license;SBOM;package audit;vulnerability;outdated;supply chain | unverändert | unverändert | — | passt |
| design-system-architect | Design-System;Design-Token;Design-Tokens;Farbschema;Variant-Contract | unverändert | unverändert | — | passt |
| developer | Bugfix;Implementierung;Code schreiben;small refactor | unverändert | vorher „Implementiere das Feature X.“, „Fixe den Bug in cache.py.“; de: „Implementiere das Feature X.“ en: „Implement feature X.“ | Stufe 2 | englisches Beispiel fehlte |
| devops-engineer | CI/CD;Kubernetes;Infrastruktur | unverändert | unverändert | — | passt |
| docker | Docker;Dev-Stack;Container | unverändert | unverändert | — | passt |
| documenter | Dokumentation;README;Docs;Doku | unverändert | vorher „Aktualisiere README und CODEBASE_OVERVIEW.“; de: „Aktualisiere CODEBASE_OVERVIEW und ARCHITECTURE.“ en: „Update CODEBASE_OVERVIEW and ARCHITECTURE.“ | Stufe 2 | Beispiel zeigt das interne Gebiet; Überdeckung behebt die Pipeline-Änderung |
| e2e-tester | E2E;End-to-End;Browser-Test;visuelle Regression;browser accessibility;browser a11y check | wie vorher plus **Browser-Barrierefreiheit** | vorher „Führe einen E2E-Browser-Test für den Login-Flow aus.“; de: „Prüfe die Barrierefreiheit der Login-Seite im Browser.“ en: „Check the accessibility of the login page in a real browser.“ | — | Anfrage 10 |
| effort-estimator | Aufwand;Schätzung;Kosten | unverändert | unverändert | — | passt |
| explorer | Codebase;Dependencies;Impact;Recherche | unverändert | unverändert | — | bekannte Lücke: „Dependencies prüfen“ trifft explorer statt dependency-auditor; nicht Teil dieses Plans |
| export-manager | Export;Routing;Target | Export;**Confluence**;**Jira XRay** | unverändert | — | „Routing“ und „Target“ treffen fachfremde Aufgaben |
| feedback | Feedback;Issue;Bug melden | Feedback;Bug melden;**report a bug**;**create issue**;**Issue anlegen**;**Issue erstellen**;**GitHub-Issue**;**Feature-Request** | vorher „Melde diesen Bug als GitHub-Issue.“; de: „Melde diesen Bug als GitHub-Issue.“ en: „Report this bug as a GitHub issue.“ | Stufe 2 | „Issue“ fängt auch Triage und Umsetzung |
| fraud-risk-assessor | Betrugsrisiko bewerten;fraud risk assessment;Betrugsdreieck;Fraud Triangle;Red Flags bewerten;Anti-Fraud-Programm;Hinweisgeber-Hotline;Betrugspraevention;occupational fraud;Fraud Hexagon | unverändert | unverändert | — | passt |
| frontend-component-engineer | UI-Komponente;React-Komponente;Frontend-Komponente;Komponente bauen | unverändert | unverändert | — | passt |
| frontend-reviewer | Frontend Review;Komponenten prüfen;React/Vue prüfen | unverändert | unverändert | — | passt |
| gemini-expert | Gemini;Antigravity | unverändert | unverändert | — | passt |
| git | Git;Commit;Branch;Push;Pull | Git;Commit;Branch;Push;**git pull**;**open PR**;**create PR**;**PR erstellen** | unverändert | — | „Pull“ trifft „Pull Request reviewen“; PR-Erstellung fehlte |
| ideation | Idee;Konzept;product vision;product idea | unverändert | unverändert | — | Liste ist per Test gepinnt |
| incident-responder | incident;outage;RCA;root cause;post-mortem;hotfix;P0;P1 | ohne **hotfix** | unverändert | — | Wort ist durch `quick-fix` immer überdeckt |
| intern-developer | name_only | unverändert | unverändert | — | name_only |
| junior-developer | Trivialer Fix;kleiner Fix;≤2 Dateien | wie vorher plus **trivial fix** | unverändert | — | englischer Begriff fehlte |
| knowledge-curator | Knowledge;Wiki;Wissen;Schema;Knowledge-Engine | **Wiki-Schema**;**Knowledge-Schema**;**Wiki-Strategie**;**Wiki-Struktur**;Knowledge-Engine;**OKF** | unverändert | — | „Wiki“, „Wissen“, „Schema“ fangen alle Wiki-Nachbarn und die Datenbank |
| knowledge-gardener | Wiki-Pflege;Links reparieren;Tags aufräumen;Wiki aufräumen | unverändert | vorher „Repariere die kaputten Wiki-Links.“; de: „Räum die Wiki-Seiten auf.“ en: „Tidy up the wiki pages.“ | — | Anfrage 11 |
| knowledge-indexer | Index aktualisieren;Index pflegen;log pflegen | unverändert | unverändert | — | passt; `orch-only` |
| knowledge-ingestor | Ingest;Source verarbeiten;einlesen | unverändert | unverändert | — | passt |
| knowledge-linter | Wiki-Lint;Wiki-Check;Knowledge Lint;Wiki-Gesundheit | unverändert | unverändert | — | passt |
| knowledge-migrator | Migrieren;Aufräumen;Wiki-Migration;Docs migrieren;Vorhandene Docs ins Wiki | ohne **Aufräumen** | unverändert | Stufe 2 | Aufräumen gehört laut Freigabe dem gardener |
| knowledge-querier | Wiki-Frage;Was wissen wir;Knowledge Query;Recherche im Wiki | unverändert | unverändert | — | passt |
| llm-evaluator | LLM Evaluation;Eval-Suite;Golden Dataset;LLM-as-judge;Rubrik;Regressions-Gate;Prompt-Änderung bewerten | unverändert | unverändert | — | passt |
| log-analyzer | Log;Logs;Fehleranalyse | unverändert | unverändert | — | passt |
| mammouth-expert | Mammouth;Mammouth Code | unverändert | unverändert | — | passt |
| memory-architect | name_only | unverändert | unverändert | — | name_only |
| meta-doctor | name_only | unverändert | unverändert | — | name_only |
| meta-feedback | Meta-Feedback;Verbesserung | Meta-Feedback;**Framework-Verbesserung**;**Framework-Feedback** | unverändert | — | „Verbesserung“ trifft jede Code-Verbesserung |
| meta-optimizer | name_only | unverändert | unverändert | — | name_only |
| openscad-developer | OpenSCAD;3D-Modell;CAD-Modell;parametrisches Modell;STL-Export | unverändert | unverändert | — | passt |
| opencode-expert | Opencode | unverändert | unverändert | — | passt |
| orchestrator | excluded | unverändert | unverändert | — | nie Ziel |
| performance-optimizer | Performance;Bottleneck;Optimierung | unverändert | unverändert | — | passt |
| planner | Plan;Planung;Schritte;Umsetzungsplan;wie setzen wir das um;plane;Plan erstellen;Umsetzungsplan erstellen;Implementierungsplan | unverändert | unverändert | Stufe 2 | Sprintfall über den längeren Trigger des product-manager |
| plugin-lifecycle-manager | name_only | unverändert | unverändert | — | name_only |
| principal-developer | name_only | unverändert | unverändert | — | name_only, `orch-only` |
| privacy-compliance-officer | name_only | unverändert | unverändert | — | name_only; Datenschutz hat kein Keyword-Routing |
| product-manager | backlog;user story;sprint planning;prioritization;RICE;MoSCoW;roadmap;KPI | wie vorher plus **sprint planen** | vorher „Priorisiere das Backlog für den Sprint.“; de: „Plane den Sprint und priorisiere das Backlog.“ en: „Plan the sprint and prioritise the backlog.“ | — | Anfrage 12 |
| prompt-engineer | Prompt;Prompt Engineering;Agenten-Definition | unverändert | unverändert | — | breit, aber gewollt |
| prompt-governor | Prompt Governance;Prompt Audit;PromptBOM;Prompt Provenance;banned prompt pattern;Prompt Safety | unverändert | unverändert | — | passt |
| proofreader | Korrektorat;Rechtschreibung;Grammatik prüfen;Zeichensetzung;proofreading;Tippfehler | unverändert | unverändert | — | passt |
| provider-expert | name_only | unverändert | unverändert | — | name_only |
| rag-engineer | RAG;Retrieval;Chunking;Embedding;Vektordatenbank;Reranking;Hybrid Search;recall@k | unverändert | unverändert | — | passt |
| red-team-agent | name_only | unverändert | unverändert | — | name_only |
| refactoring-specialist | refactoring;strangler fig;legacy modernization;code smell;systematic transformation;framework upgrade | unverändert | unverändert | — | Liste ist per Test gepinnt; siehe E-5 |
| release | Release;Version;Changelog | Release;**version bump**;**neue Version**;Changelog;**release notes** | vorher „Erstelle den Release mit Changelog.“; de: „Schreibe die Release Notes und erstelle den Release.“ en: „Write the release notes and cut the release.“ | — | Anfrage 8; „Version“ trifft „Python-Version“ |
| reproducible-builds-engineer | name_only | unverändert | unverändert | — | name_only |
| requirements | Anforderungen;REQ-ID;Requirements | unverändert | unverändert | — | passt |
| risk-based-audit-planner | risikobasierte Pruefungsplanung;Pruefungsuniversum;audit universe;Auditable Area;Pruefungsumfang festlegen;Kontrollmatrix;Pruefungsprogramm erstellen;Fraud-Brainstorming;Inhaerentes und Restrisiko;risikobasierter Pruefungsplan | unverändert | unverändert | — | passt |
| se-architect | SE Architektur;Decomposition | unverändert | unverändert | — | passt |
| se-component-requirements | SE Component Requirements;Komponenten-Anforderungen | unverändert | unverändert | — | passt |
| se-critic | SE Critic;Architektur Review | **SE Critic** | unverändert | — | „Architektur Review“ ist nicht SE-spezifisch |
| se-developer | SE Implementierung;SE Leaf | unverändert | unverändert | — | bekannte Überschneidung mit se-junior-developer |
| se-integration-and-test-manager | SE Integration;V&V | unverändert | unverändert | — | passt |
| se-interface-mgr | SE Interface;Schnittstellen | SE Interface;**SE Schnittstellen** | unverändert | — | „Schnittstellen“ trifft jede Schnittstellenfrage |
| se-junior-developer | SE trivial;SE Leaf | unverändert | unverändert | — | passt |
| se-requirements | SE Requirements;Stakeholder Needs | unverändert | unverändert | — | passt |
| se-senior-developer | SE komplex;SE Boundary | unverändert | unverändert | — | passt |
| se-termination | SE Termination | unverändert | unverändert | — | passt |
| se-test-engineer | SE Test;MBSE Tests | unverändert | unverändert | — | passt |
| se-testreviewer | SE Test Review | unverändert | unverändert | — | passt |
| se-validator | SE Validation | unverändert | unverändert | — | passt |
| se-verifier | SE Verification | unverändert | unverändert | — | passt |
| secrets-manager | name_only | unverändert | unverändert | — | name_only |
| security-auditor | Security;Audit;OWASP | unverändert | unverändert | — | passt |
| senior-developer | Komplex;Architektur;schwieriger Bug;Cross-Cutting | Komplex;**Architekturentscheidung**;**Architektur-Entscheidung**;schwieriger Bug;Cross-Cutting (E-1) | unverändert | Stufe 2 | „Architektur“ zieht reine Entwürfe zur teuren Rolle |
| sre-engineer | SLO;SLI;error budget;reliability;runbook;capacity planning;toil;post-mortem | unverändert | unverändert | — | passt |
| technical-writer | API reference;getting started;tutorial;SDK docs;release notes;quickstart;user guide;microcopy | ohne **release notes**, plus **externe Leser**;**external documentation** | vorher „Schreibe die Getting-Started-Doku.“; de: „Schreibe die Anleitung für externe Nutzer.“ en: „Write the getting-started guide for external users.“ | Stufe 2 | Anfragen 7 und 8 |
| template-auditor | name_only | unverändert | unverändert | — | name_only |
| test-executor | Tests ausführen;Test-Suite;Re-Run;Fix-Verify;CI-Verify | wie vorher plus **run tests**;**vorhandene Tests** | vorher „Führe die bestehende Test-Suite aus und melde die Counts.“; de: „Führe nur die vorhandenen Tests aus.“ en: „Just run the existing tests.“ | — | Anfrage 9; englischer Begriff fehlte |
| tester | Tests;TDD;Testabdeckung | unverändert | unverändert (bereits de/en) | Stufe 2 | Grenze zum test-executor braucht `not_for` |
| ui-reviewer | UI Review;Design-Token prüfen;UI-Konsistenz | unverändert | unverändert | — | passt |
| ui-ux-designer | UI;UX;Mockup;Design | unverändert | unverändert | Stufe 2 | „design“ ist per Test als Eigentum gepinnt |
| ux-researcher | name_only | unverändert | unverändert | — | name_only |
| validator | Validierung;DoD;Traceability | unverändert | unverändert | — | passt |

## Pipelines

| Pipeline | Signale vorher | Signale nachher | Begründung |
|---|---|---|---|
| quick-fix | Bug fixen, Bug beheben, Triage, schneller Fix, Hotfix | schneller Fix, Hotfix, quick fix | Anfragen 2 und 4 (E-2) |
| docs-update | Dokumentation, README, Docs, Doku | Doku-Update, Dokumentation aktualisieren, README aktualisieren, update docs | überdeckte `documenter` vollständig und Anfrage 7 |
| concept-development | Konzept, Design-Doc, Architektur-Recherche, Trade-offs | Konzept erarbeiten, Konzept erstellen, Design-Doc, Architektur-Recherche | „Konzept“ allein überdeckte Anfrage 6; „Design-Doc“ bleibt, sonst zieht ui-ux-designer:Design; „Trade-offs“ gehört `concept-architect` |
| refactor | Refactoring, aufräumen, Cleanup, Code verbessern | Refactoring, Code aufräumen, Cleanup, Code verbessern | überdeckte Anfrage 11 |
| bugfix | Bug fixen, Bug beheben, Fehler beheben | unverändert | Ziel von Anfrage 2 |
| feature-lifecycle | Feature implementieren, Feature bauen, neues Feature, Funktion bauen, Feature Lifecycle, komplexes Feature, Feature Pipeline | unverändert | per Test gepinnt |
| concept-driven-dev | concept-driven-dev, Konzept-Pipeline, gegen Spezifikation implementieren, spec-first | unverändert | spezifisch |
| se-cascade | SE-Kaskade, Zerlegung, Systems Engineering, SE-Breakdown | unverändert | spezifisch; hier deaktiviert in `overrides`, erscheint nicht im generierten Orchestrator |

## Überschneidungen (IC-9: exact, token, substring)

Per Skript mit `routing_text.match_triggers` über alle 88 Keyword-Rollen und alle Signale gemessen: exakt 15 -> 4 (neu 0), token 86 -> 70 (neu 13), substring 363 -> 495 (neu 150) (Vorher -> nachher, zwischen verschiedenen Besitzern; Rollen- und Pipeline-Signale; gemessen gegen 2555cdd8 nach Task 4). Die frühere Fassung nannte token 66 und substring 426; diese Zahlen sind überholt. Die Änderungen entfernen die schädlichen exakten Paare; neue exakte Paare entstehen nicht. Neue substring-Paare entstehen (gemeinsame Wörter wie „Wiki“, „Review“); `substring` geht laut IC-9 nie über WARNING. Neue token-Paare entstehen ebenfalls (neue Signale ↔ documenter/ideation, „run tests“/„vorhandene Tests“ ↔ tester, „Wiki-Schema“ ↔ database-engineer:schema); Stufe 4 braucht dafür Baseline-Einträge. Nach Task 4 nicht mehr neu gezählt.

| Paar | Art | Regel | Vorschlag |
|---|---|---|---|
| documenter ↔ docs-update (4 Trigger) | Rolle-Pipeline | exact | Signale ändern |
| ideation:Konzept ↔ concept-development | Rolle-Pipeline | exact | Signal ändern |
| bug-feature-analyzer:Triage ↔ quick-fix | Rolle-Pipeline | exact | Signal entfernen |
| incident-responder:hotfix ↔ quick-fix | Rolle-Pipeline | exact | Trigger entfernen |
| knowledge-migrator:Aufräumen ↔ refactor | Rolle-Pipeline | exact | Trigger entfernen, Signal ändern |
| refactoring-specialist:refactoring ↔ refactor | Rolle-Pipeline | exact | akzeptieren (E-5) |
| quick-fix ↔ bugfix („Bug fixen“, „Bug beheben“) | Pipeline-Pipeline | exact | Signale aus quick-fix entfernen (E-2) |
| database-engineer:schema ↔ knowledge-curator:Schema | Rolle-Rolle | exact | Trigger ändern; Testausnahme „schema“ entfällt |
| security-auditor ↔ code-reviewer („Audit“) | Rolle-Rolle | exact | akzeptieren (Testausnahme bleibt) |
| incident-responder ↔ sre-engineer („post-mortem“) | Rolle-Rolle | exact | akzeptieren |
| se-developer ↔ se-junior-developer („SE Leaf“) | Rolle-Rolle | exact | akzeptieren |
| senior-developer:Architektur ↔ se-architect, concept-development | Rolle-Rolle/Pipeline | token | Trigger ändern (E-1) |
| release ↔ technical-writer („release notes“) | Rolle-Rolle | token | Trigger verschieben |
| tester:Tests ↔ test-executor | Rolle-Rolle | token | `not_for` (Stufe 2); bis dahin längerer Trigger |
| ui-ux-designer:Design/UI ↔ design-system-architect, ui-reviewer, concept-reviewer, database-engineer, concept-development | Rolle-Rolle/Pipeline | token | `not_for` (Stufe 2) für die Freigabefälle, Rest akzeptieren |
| accessibility-specialist ↔ e2e-tester | Rolle-Rolle | token | `not_for` (Stufe 2) |
| planner:Plan ↔ product-manager, sre-engineer, audit-planner, app-lifecycle-governor | Rolle-Rolle | token/substring | `not_for` (Stufe 2) für Sprint, Rest akzeptieren |
| prompt-engineer:Prompt ↔ prompt-governor, llm-evaluator | Rolle-Rolle | token/substring | akzeptieren (längerer Trigger ist eindeutig) |
| api-specialist:API ↔ technical-writer, backend-reviewer | Rolle-Rolle | token | Trigger ändern |
| knowledge-curator:Wiki/Wissen/Knowledge ↔ querier, linter, gardener, migrator | Rolle-Rolle | token | Trigger ändern |
| übrige SE-Paare (`SE …` ↔ Grundrolle) | Rolle-Rolle | token | akzeptieren (Präfix „SE“ trennt) |
| database-engineer:index ↔ knowledge-indexer („Index aktualisieren/pflegen“) | Rolle-Rolle | token | akzeptieren |
| database-engineer:migration ↔ knowledge-migrator:Wiki-Migration, database-reviewer | Rolle-Rolle | token | akzeptieren |
| effort-estimator:Kosten ↔ ai-observability-engineer („Token-Kosten pro Task“) | Rolle-Rolle | token | akzeptieren |

## Die zwölf freigegebenen Anfragen

„Wörtlich“ = alle Wörter eines Triggers stehen zusammenhängend in der Anfrage (per Skript, framework-weit). Das Ziel wählt weiterhin das LLM; die Spalte ist eine Prognose, kein Messwert.

| # | Anfrage | Freigabe | Wörtlich heute | Wörtlich nachher | Prognose nachher | Rest |
|---|---|---|---|---|---|---|
| 1 | System oder Architektur entwerfen | concept-architect | senior-developer | keiner | concept-architect über das Beispiel | E-1; ohne E-1 = B trifft weiter senior-developer |
| 2 | Bug beheben | Pipeline bugfix, sonst developer | bugfix, quick-fix | bugfix | erfüllt | E-2 |
| 3 | Bug nur melden | feedback | keiner | keiner | feedback | `not_for` Stufe 2 |
| 4 | Issue triagieren | bug-feature-analyzer | feedback | bug-feature-analyzer | erfüllt, Eskalations-Gate | — |
| 5 | System statt Oberfläche entwerfen | concept-architect | keiner | keiner | offen zwischen concept-architect und ui-ux-designer | erst Stufe 2 sicher |
| 6 | Konzept oder Design-Dokument prüfen | concept-reviewer | concept-development, ideation, ui-ux-designer | concept-reviewer, ideation, ui-ux-designer | concept-reviewer | `not_for` Stufe 2 |
| 7 | Doku für externe Leser | technical-writer | docs-update, documenter | documenter, technical-writer | unsicher | erst Stufe 2 sicher |
| 8 | Release Notes schreiben | release | release, technical-writer | release | erfüllt | — |
| 9 | Vorhandene Tests nur ausführen | test-executor | tester | test-executor, tester | test-executor (längerer Trigger) | `not_for` Stufe 2 |
| 10 | Barrierefreiheit im Browserlauf prüfen | e2e-tester | keiner | keiner | e2e-tester über das Beispiel | erst Stufe 2 sicher |
| 11 | Wiki aufräumen | knowledge-gardener | refactor, curator, gardener, migrator | knowledge-gardener | erfüllt | — |
| 12 | Sprint planen | product-manager | keiner (planner über Teilwort „Plan“) | product-manager | erfüllt | `not_for` Stufe 2 |

## Vormerkung `not_for` (ab Stufe 2, nicht in diesem Plan)

Format nach IC-4: `{when, delegate_to}`, `when` 2–60 Zeichen, höchstens drei je Rolle.

| Rolle | when | delegate_to |
|---|---|---|
| senior-developer | System oder Architektur nur entwerfen | concept-architect |
| developer | Bug nur melden | feedback |
| feedback | Issue triagieren | bug-feature-analyzer |
| ui-ux-designer | System statt Oberfläche entwerfen | concept-architect |
| ui-ux-designer | Konzept oder Design-Dokument prüfen | concept-reviewer |
| documenter | Doku für externe Leser | technical-writer |
| technical-writer | Release Notes schreiben | release |
| tester | Vorhandene Tests nur ausführen | test-executor |
| accessibility-specialist | Barrierefreiheit im Browserlauf prüfen | e2e-tester |
| knowledge-migrator | Wiki aufräumen | knowledge-gardener |
| planner | Sprint planen | product-manager |
| code-reviewer | Security-Audit | security-auditor (Zusatzvorschlag, nicht Teil von Nutzerentscheidung 10; am 2027-01-01 freigegeben, nur für Stufe 2 vorgemerkt) |

Ab Stufe 3: Routing der sieben Skill-Rollen. Ab Stufe 4: Baseline für die akzeptierten Paare oben. Ab Stufe 7: englische Beispiele für alle übrigen Keyword-Rollen (AC-27).

## Auswirkungen

### Byte-Budget (IC-10)

**Messung nach Task 4 (gilt):** +460 Byte je Orchestrator nach Budget-Test-Messung, für alle Provider; +546 Byte im rohen deutschen Rendering (Claude); English nicht gemessen. Kein Budget-Pin überschritten oder angehoben; kleinster Restraum 797 Byte (Opencode compact). Die Tabelle unten zeigt den Stand vor der Gegenprüfung und ist überholt.

Gemessen durch Rendern der Routing-Zeilen und der Signal-Tabelle im Speicher, mit der Aktivmenge dieses Repos (55 Rollenzeilen, 7 Pipelines). Kein Sync. Die absoluten Zeilenblock-Werte enthalten die hier nicht gerenderte se-cascade-Zeile und sind entsprechend zu hoch; die Zuwächse stimmen. Die Zahlen gelten für den Triggerstand vor der Gegenprüfung; Task 4 misst neu.

| Teil | Deutsch vorher → nachher | English vorher → nachher |
|---|---|---|
| Zeilenblock, Roster im Harness | 6581 → 6834 (+253) | 6578 → 6807 (+229) |
| Zeilenblock, mit `name-only`-Zeile (z. B. Continue) | 6846 → 7099 (+253) | 6843 → 7072 (+229) |
| Signal-Tabelle §2 (erste drei Signale) | 508 → 571 (+63) | 571 (sprachunabhängig) |
| **Summe je Orchestrator** | **+316** | **+292** |

Grenze: IC-10 erlaubt Stufe 7 „400 + E“; E aus Stufe 1b ist laut CHANGELOG mindestens 1146 Bytes. Der Zuwachs verbraucht damit einen Teil des Rahmens von Stufe 7. Der Freiraum unter den Budget-Pins ist nach Task 4 gemessen: kleinster Rest 797 Byte (Opencode compact). Der Mittelwert je Rollenzeile bleibt unter 140 Bytes. `routing-details.md` wächst zusätzlich, zählt nicht zum Orchestrator. Entry-Dateien wachsen nicht.

### Tests und Artefakte

| Datei | Wirkung |
|---|---|
| `tests/test_routing_overlap.py` | Ausnahme „schema“ entfällt; Mappings flach lesen |
| `tests/test_routing_keywords_language_neutral.py`, `config/routing-language.yaml` | „Aufräumen“ entfällt, `PHASE0_ALLOW_MAX` 17 → 16; bei E-1 = B `_APPROVED_OWNERS` („architektur“ raus, „architekturentscheidung“ rein) |
| `tests/test_role_routing_eval_catalog.py`, Generator | Mappings flach lesen |
| `tests/routing-llm-eval/roles/*.generated.yaml` | neu erzeugen |
| `tests/routing-llm-eval/catalog.generated.yaml`, `promptfooconfig.generated.yaml` | neu erzeugen; `dis-quick-fix-02` (`source_keyword: "Triage"`) aus `catalog.manual.yaml` entfernen; zusätzlich `drift-docs-update-01` und `drift-concept-development-01` in `catalog.manual.yaml` auf neue Signale umstellen |
| Goldens (`compact-golden`, `slimming-golden`, `topology-golden/orchestrator.*`, `developer-tiers`, AC-01-Baseline) | neu erzeugen, wo der Test rot wird |
| `routing-details.md`, Hermes-Skill-Beschreibungen | ändern sich durch Sync |
| `docs/guides/framework-reference.md` | „17 Einträge“ und `PHASE0_ALLOW_MAX = 17` auf 16 |
| `CHANGELOG.md`, `docs/INDEX.md` | Eintrag und Indexzeile |

## File Structure

- Modify: `config/role-defaults.yaml` — Signale, Trigger, Beispiele
- Modify: `config/routing-language.yaml` — ein Eintrag weniger
- Modify: `scripts/gen_role_routing_eval_catalog.py` — de/en-Mapping
- Create: `tests/test_intent_routes_requests.py` — wörtliche Treffer der zwölf Anfragen
- Modify: Tests, Kataloge, Goldens, Doku wie oben

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  T1 --> T2 --> T3 --> T4 --> T5 --> T6
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1–6 | je ein Task | — | Tasks 2 und 3 ändern beide `role-defaults.yaml`; Testläufe nie parallel | 1 |

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P1 | PR-1 | 1–6 | Tasks `success`, `Verification:` grün beobachtet, offene Befunde: keine |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Eval-Generator und Overlap-Test lesen de/en-Mappings | developer | P1 | — | — | — | `fix: read de/en routing examples in eval catalog` |
| 2 | Pipeline-Signale schärfen | developer | P1 | 1 | — | 3 | — |
| 3 | Rollen-Trigger und Beispiele korrigieren | developer | P1 | 2 | — | 2 | — |
| 4 | Goldens erneuern und Budget messen | tester | P1 | 3 | — | — | `fix: correct intent routes and pipeline signals` |
| 5 | Doku und CHANGELOG | documenter | P1 | 4 | — | — | `docs: record intent route corrections` |
| 6 | Push und PR | git | P1 | 5 | — | — | — |

### Task 1: Eval-Generator und Overlap-Test lesen de/en-Mappings

**Agent:** developer
**Files:**
- Modify: `scripts/gen_role_routing_eval_catalog.py` — `_patterns`, Beispiel- und Kollisionsschleife
- Modify: `tests/test_role_routing_eval_catalog.py` — `test_ac62_every_keyword_and_example_is_covered`
- Modify: `tests/test_routing_overlap.py` — `_examples_by_role`
- Modify: `tests/routing-llm-eval/roles/catalog.generated.yaml`, `tests/routing-llm-eval/roles/promptfooconfig.generated.yaml` — neu erzeugt

**Interfaces:** **Consumes:** `roles.<r>.routing_patterns.examples` als Liste oder Mapping. **Produces:** `_examples(raw) -> list[tuple[str, str]]` (`(lang, text)`).
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_role_routing_eval_catalog.py tests/test_routing_overlap.py` → grün; `grep -c "task: Deutsch" tests/routing-llm-eval/roles/catalog.generated.yaml` → 0
**Nachweis:** Commit adf5e3e0. Verification auf dem Endstand nicht lokal ausgeführt; die CI entscheidet.

**Akzeptanz:** Kein Eval-Fall hat als `task` einen Sprachschlüssel; englische Beispiele tragen `lang: en`.

- [x] **Step 1:** In `tests/test_role_routing_eval_catalog.py` ergänzen:

```python
def test_mapping_examples_become_cases_not_language_keys(generated_cases):
    tasks = {c["task"]: c["lang"] for c in generated_cases if c["role"] == "tester"}
    assert "Deutsch" not in tasks and "English" not in tasks
    assert tasks["Write tests for the module (TDD)."] == "en"
```

- [x] **Step 2:** `python3 -m pytest -p no:homeassistant tests/test_role_routing_eval_catalog.py` → der neue Test scheitert.
- [x] **Step 3:** Im Generator `_normalize_language` aus `scripts.lib.delegation_table` mitimportieren und ergänzen:

```python
def _examples(raw: object) -> list:
    """(lang, text) per example; a de/en mapping is flattened, a flat list counts as de."""
    if isinstance(raw, dict):
        return [("en" if _normalize_language(key) == "english" else "de", text)
                for key, texts in raw.items() for text in texts]
    return [("de", text) for text in raw or []]
```

  `_patterns` gibt `list(triggers), _examples(examples)` zurück. Beispielschleife: `for n_ex, (lang, example) in enumerate(examples, start=1)` mit `lang` statt `"de"`. Kollisionsschleife: `base = examples[0][1] if examples else (...)`.
- [x] **Step 4:** In beiden Tests Mappings flach lesen:

```python
def _flat(examples):
    if isinstance(examples, dict):
        return [e for values in examples.values() for e in values]
    return examples or []
```

- [x] **Step 5:** `python3 scripts/gen_role_routing_eval_catalog.py`, dann Verification.
- [x] **Step 6:** Commit. (adf5e3e0)

### Task 2: Pipeline-Signale schärfen

**Agent:** developer
**Files:**
- Modify: `config/role-defaults.yaml` — `quality_pipelines.{quick-fix,docs-update,concept-development,refactor}.signal_keywords`, Werte laut Abschnitt „Pipelines“
- Create: `tests/test_intent_routes_requests.py` — wörtliche Treffer
- Modify: `tests/routing-llm-eval/catalog.manual.yaml` — `dis-quick-fix-02` entfernen; `drift-docs-update-01` auf `task: "Please update docs, they are outdated."`, `source_keyword: "update docs"`; `drift-concept-development-01` auf `task: "Wir brauchen eine Architektur-Recherche zu beiden Ansätzen."`, `source_keyword: "Architektur-Recherche"`. Step 3 in Task 2 passend ergänzen.
- Modify: `tests/routing-llm-eval/catalog.generated.yaml`, `tests/routing-llm-eval/promptfooconfig.generated.yaml` — neu erzeugt
- Modify: `tests/routing-llm-eval/catalog.manual.yaml` (zusätzlich) — Fälle `mkw-docs-update-01` und `mkw-concept-development-01`, Wortlaut an die neuen Signale angepasst (nicht im Ursprungsplan gelistet)
- Modify: `scripts/gen_routing_llm_eval_catalog.py` — nur Kommentare (nicht im Ursprungsplan gelistet)

**Interfaces:** **Consumes:** `routing_text._words`, `routing_text._contains_run`, `pipelines.load_quality_pipelines`. **Produces:** `hits(request) -> set[str]` im Test.
**Depends on:** 1
**Parallel with:** —
**Conflicts with:** 3
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_intent_routes_requests.py tests/test_agent_eval_framework.py tests/test_pipelines.py tests/test_routing_manifest.py tests/test_delegation_table.py tests/test_routing_tool_definitions.py` → grün, mit Ausnahme der in Step 2 genannten Rollenfälle, die erst Task 3 grün macht
**Nachweis:** verified: literale Treffer der zwölf Anfragen → grün (Worker-Meldung, Stand nach Task 3). Den roten Zwischenstand vor Task 3 belegt die Zuweisung nicht; einzelne Verification-Befehle nicht einzeln übermittelt. Commit c73a8593 (Tasks 2–4). Verification auf dem Endstand nicht lokal ausgeführt; die CI entscheidet.

**Akzeptanz:** Kein Signal einer Pipeline ist gleich einem Rollen-Trigger außer „Refactoring“ (E-5).

- [x] **Step 1:** Test anlegen:

```python
"""Literal trigger hits for the twelve approved requests (spec stage 7, decision 10)."""
from pathlib import Path

import pytest

from scripts.lib.pipelines import load_quality_pipelines
from scripts.lib.roles import load_roles_config
from scripts.lib.routing_text import _contains_run, _words

ROOT = Path(__file__).resolve().parents[1]

EXPECTED = {
    "System oder Architektur entwerfen": set(),
    "Bug beheben": {"pipeline:bugfix"},
    "Bug nur melden": set(),
    "Issue triagieren": {"bug-feature-analyzer"},
    "System statt Oberfläche entwerfen": set(),
    "Konzept oder Design-Dokument prüfen": {"concept-reviewer", "ideation", "ui-ux-designer"},
    "Doku für externe Leser": {"documenter", "technical-writer"},
    "Release Notes schreiben": {"release"},
    "Vorhandene Tests nur ausführen": {"test-executor", "tester"},
    "Barrierefreiheit im Browserlauf prüfen": set(),
    "Wiki aufräumen": {"knowledge-gardener"},
    "Sprint planen": {"product-manager"},
}


def hits(request: str) -> set:
    owners = {name: (info.get("routing_patterns") or {}).get("keywords") or []
              for name, info in load_roles_config(ROOT)["roles"].items()}
    owners.update({f"pipeline:{name}": pipeline.get("signal_keywords") or []
                   for name, pipeline in load_quality_pipelines(str(ROOT)).items()})
    words = _words(request)
    return {name for name, triggers in owners.items()
            if any(_contains_run(words, _words(trigger)) for trigger in triggers)}


@pytest.mark.parametrize("request_text,expected", EXPECTED.items())
def test_literal_hits(request_text, expected):
    assert hits(request_text) == expected
```

  Bei E-1 = A gilt für die erste Anfrage `{"senior-developer"}`; bei E-2 = B für „Bug beheben“ `{"pipeline:bugfix", "pipeline:quick-fix"}`.
- [x] **Step 2:** Test laufen lassen → scheitert. Rot bleiben bis Task 3 nur die Anfragen 1, 4, 6, 7, 8, 9, 11, 12.
- [x] **Step 3:** Signale in `config/role-defaults.yaml` ändern; `dis-quick-fix-02` entfernen; `drift-docs-update-01` und `drift-concept-development-01` wie in „Files“ umstellen.
- [x] **Step 4:** `python3 scripts/gen_routing_llm_eval_catalog.py`, danach `python3 scripts/gen_promptfoo_config.py`.
- [ ] **Step 5:** Verification (auf dem Endstand nicht lokal ausgeführt; die CI entscheidet). Nicht committen; Tasks 2 bis 4 werden nach Task 4 gemeinsam committet, weil die Goldens erst dort passen.

### Task 3: Rollen-Trigger und Beispiele korrigieren

**Agent:** developer
**Files:**
- Modify: `config/role-defaults.yaml` — `routing_patterns` der 25 Rollen laut Rollentabelle
- Modify: `config/routing-language.yaml` — Eintrag „Aufräumen“ entfernen
- Modify: `tests/test_routing_keywords_language_neutral.py` — `PHASE0_ALLOW_MAX = 16`; bei E-1 = B `_APPROVED_OWNERS`
- Modify: `tests/test_routing_overlap.py` — Ausnahme „schema“ entfernen
- Modify: `tests/routing-llm-eval/roles/catalog.generated.yaml`, `tests/routing-llm-eval/roles/promptfooconfig.generated.yaml` — neu erzeugt
- Modify: `docs/specs/2026-12-31-intent-routing-manifest-spec.md` — Revision 14 (nicht im Ursprungsplan gelistet; hier geführt, weil die Trigger-Änderungen dort nachgezogen werden)
- Test: `tests/test_intent_routes_requests.py` — aus Task 2

**Interfaces:** **Consumes:** `_examples` aus Task 1. **Produces:** neue Trigger für Task 4.
**Depends on:** 2
**Parallel with:** —
**Conflicts with:** 2
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Nachweis:** verified: literale Treffer der zwölf Anfragen → grün (Worker-Meldung). Überschneidungen gegen 2555cdd8: exakt 15 -> 4 (neu 0), token 86 -> 70 (neu 13), substring 363 -> 495 (neu 150). Commit c73a8593. Übrige Verification-Befehle und `sync.py --validate` auf dem Endstand nicht lokal ausgeführt; die CI entscheidet.
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_intent_routes_requests.py tests/test_routing_overlap.py tests/test_routing_keywords_language_neutral.py tests/test_routing_language_guard.py tests/test_routing_keyword_overlap_check.py tests/test_role_routing_eval_catalog.py tests/test_role_addressability_coverage.py tests/test_routing_priority.py tests/test_routing_examples_language.py tests/test_routing_manifest.py tests/test_admin_routing_api.py tests/test_hermes_export.py` → grün; `python3 scripts/sync.py --validate` → ohne neue Meldung

**Akzeptanz:** `test_literal_hits` ist für alle zwölf Anfragen grün; jede Rolle hat höchstens 12 Trigger.

- [x] **Step 1:** Trigger und Beispiele wortgleich aus der Rollentabelle übernehmen. Beispiele in dieser Form:

```yaml
    routing_patterns:
      examples:
        Deutsch:
        - "Räum die Wiki-Seiten auf."
        English:
        - "Tidy up the wiki pages."
```

- [x] **Step 2:** Sprachliste und die zwei Tests anpassen.
- [x] **Step 3:** `python3 scripts/gen_role_routing_eval_catalog.py`.
- [ ] **Step 4:** Verification. Nicht committen (siehe Task 2). Auf dem Endstand nicht lokal ausgeführt; die CI entscheidet.

### Task 4: Goldens erneuern und Budget messen

**Agent:** tester
**Files:**
- Modify: `tests/fixtures/{compact-golden,slimming-golden,topology-golden,developer-tiers}` nur Dateien mit Routing-Text; `tests/fixtures/ac01-baseline/hashes.json`
- Modify: `tests/test_model_range_render.py` — Revert-Schritt für die AC-1-Prüfung (nicht im Ursprungsplan gelistet; committet in c73a8593)

**Interfaces:** **Consumes:** Trigger aus Task 3. **Produces:** Bytezuwachs je Orchestrator für Task 5.
**Depends on:** 3
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_context_budgets.py tests/test_ac01_render_identity.py tests/test_compact_matrix.py tests/test_orchestrator_compact_sections.py tests/test_template_slimming_equivalence.py tests/test_model_range_render.py` → grün ohne neuen Pin
**Nachweis:** verified: Budget-Messung je Orchestrator +460 Byte (Budget-Test-Maß, alle Provider), +546 Byte (Claude, rohes deutsches Rendering), English nicht gemessen. Keine Pins überschritten oder angehoben; kleinster Restraum 797 Byte (Opencode compact). Goldens: siehe Step 2. Zu `tests/test_model_range_render.py`: Revert-Schritt für die AC-1-Prüfung committet in c73a8593. Verification auf dem Endstand nicht lokal ausgeführt; die CI entscheidet. LLM-Verhalten nicht gemessen.

**Akzeptanz:** Im Golden-Diff ändern sich nur Routing-Zeilen, Signal-Tabelle und Pipeline-Signale; Zuwachs je Provider in Bytes notiert.

- [x] **Step 1:** Verification laufen lassen, rote Goldens notieren.
- [x] **Step 2:** Wie in Task 13 des Plans `2026-12-31-intent-routing-stages-1a-1c-plan.md` neu erzeugen (`python3 scripts/rebaseline.py --dry-run`, dann `--reason "..."`; kein `tests/test_ac01_render_identity.py --write`). `slimming-golden` ist laut seiner README eingefroren: nur `orchestrator.md` anfassen, und nur wenn der Test es verlangt. Die 12 Dateien `tests/fixtures/topology-golden/orchestrator.*.md` wurden in diesem PR mit `render_orchestrator` neu erzeugt; die Tests bemerken veraltete Goldens sehr wohl (CI rot). `baseline-aaed14c2-orchestrator.md` und `schema-property-paths.json` bleiben unverändert. Status: Goldens erneuert, Pins nachgezogen; CI entscheidet.
- [x] **Step 3:** Reicht ein Pin nicht: anhalten und dem User melden, keinen Pin setzen. Kein Pin überschritten; kein Pin gesetzt.
- [ ] **Step 4:** Verification erneut, dann ein Commit über die Änderungen der Tasks 2 bis 4. Commit erfolgt (c73a8593); erneute Verification nicht lokal ausgeführt, die CI entscheidet.

### Task 5: Doku und CHANGELOG

**Agent:** documenter
**Files:**
- Modify: `CHANGELOG.md` — Eintrag unter `[Unreleased]`
- Modify: `docs/guides/framework-reference.md` — Zahl der `keyword_allow`-Einträge 16
- Modify: `docs/INDEX.md` — Zeile für diesen Plan, Zähler und Stand
- Modify: `docs/plans/2027-01-01-intent-routes-correction-plan.md` — Status und Verifikationsnotizen

**Interfaces:** **Consumes:** Bytezahlen aus Task 4.
**Depends on:** 4
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `python3 scripts/doc-index-check.py` → Exit 0
**Nachweis:** Commit 916e857d; Nacharbeit nach dem Code-Review folgt im nächsten Commit. `python3 scripts/doc-index-check.py` → Exit 0, meldet aber „skipped (knowledge engine owns indexing)“, prüft hier also nichts.

**Akzeptanz:** CHANGELOG nennt die vier geänderten Pipelines, die geänderten Rollen und den Bytezuwachs.

- [x] **Step 1:** CHANGELOG, Guide und Index ändern. (CHANGELOG, `framework-reference.md`, `docs/INDEX.md` und der Plan selbst geändert.)
- [x] **Step 2:** Verification, dann Commit. (916e857d; Index-Check übersprungen, siehe Nachweis)

### Task 6: Push und PR

**Agent:** git
**Files:** keine

**Interfaces:** **Consumes:** Commits aus Tasks 1–5.
**Depends on:** 5
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `python3 scripts/check_plan_scope.py --plan docs/plans/2027-01-01-intent-routes-correction-plan.md --base origin/main` → keine Datei außerhalb des Plans (Branch-eigene Altdateien ausgenommen)

**Akzeptanz:** PR offen, CI grün, kein Merge.

- [ ] **Step 1:** Verification, Push, PR mit Vorher/Nachher der zwölf Anfragen. Stand: Branch bis 916e857d gepusht; `check_plan_scope.py` nicht lokal ausgeführt, PR noch nicht offen, CI entscheidet.

## Live-Verifikation

- Jeder Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>`.
- Ob das LLM besser routet, belegt dieser Plan nicht; die LLM-Eval ist kostenpflichtig und startet nur auf ausdrücklichen Wunsch.

## Offene Entscheidungen

| ID | Frage | Optionen | Empfehlung |
|---|---|---|---|
| E-1 | „Architektur“ beim `senior-developer`? Die Eigentümerschaft ist seit #1442 per Test freigegeben; die Stufe-7-Tabelle sieht dafür `not_for` vor. | A: behalten, Anfrage 1 bleibt bis Stufe 2 falsch gewichtet. B: „Architekturentscheidung“ / „Architektur-Entscheidung“. | **B** |
| E-2 | `quick-fix` ohne „Bug fixen“, „Bug beheben“, „Triage“? Die Spec will die Doppelung als akzeptiert in die Baseline nehmen. Bei A oder C ist die Spec-Aussage zur akzeptierten Doppelung bugfix/quick-fix (Stufe 7) nachzuziehen. Testwert für C wie bei B. | A: alle drei entfernen. B: behalten. C: nur „Triage“ entfernen. | **A** |
| E-3 | Wie weit Beispiele auf de/en? | A: die 12 Rollen dieses Plans (plus `tester`, schon de/en). B: alle 88 jetzt. C: nichts bis Stufe 7. | **A** |
| E-4 | Vor Stufe 2–7 umsetzen? Stufe 5 soll die Testfälle vor den Inhalten aufnehmen; einige neue Trigger übernehmen den Wortlaut der Anfragen. | A: jetzt; Vorher-Stand ist in diesem Plan festgehalten, Stufe 5 nimmt ihn als Baseline. B: warten bis Stufe 7. | **A**, wenn der Vorher-Stand als Commit 2555cdd8 gilt (Stufe 5 misst dagegen), die zurückgehaltenen Fälle die neuen Trigger nicht wörtlich nutzen und der Byte-Verbrauch vor den Stufen 6a/6b akzeptiert ist |
| E-5 | `refactoring-specialist` wird bei „Refactoring“ immer von der Pipeline `refactor` überdeckt, deren Stages ihn nicht nutzen. | A: akzeptieren, Pipeline fragt vorher; ab Stufe 6b neu bewerten. B: Signal „Refactoring“ entfernen. | **A** |
| E-6 | Alltagssignale („Dokumentation“, „README“, „Konzept“, „aufräumen“) aus docs-update, concept-development und refactor nehmen? Folge: Diese Anfragen gehen direkt an eine Rolle, ohne Pipeline-Bestätigung und Stages. | A: entfernen wie in „Pipelines“. B: behalten; Anfragen 6, 7 und 11 bleiben bis auf Weiteres überdeckt. | **A**, weil sonst drei freigegebene Anfragen die Rolle nicht erreichen |

**Entschieden am 2027-01-01** (Freigabe durch den User, übermittelt von der zuweisenden Session): E-1 B, E-2 A, E-3 A, E-4 A, E-5 A, E-6 A. E-2 A ist in der Spec nachgezogen: Revision 14 deckt es ab (`docs/specs/2026-12-31-intent-routing-manifest-spec.md`, Kopfzeile, Abschnitt „Stufe 7: Inhalte schärfen“ und das Baseline-Beispiel mit `resolved_by: accepted`); Revision 13 unverändert.

## Self-Review

- Jeder Task hat genau eine Rolle und messbare Akzeptanz; zehn Felder, `Files:` vor `Interfaces:`.
- Keine Parallelität behauptet.
- 104 Rollenzeilen, Summe laut Zählung.
- Nicht geprüft: Testläufe auf dem Endstand (nicht lokal ausgeführt, CI entscheidet), LLM-Verhalten, Admin-UI-Ansicht mit de/en-Mappings. Budget-Freiraum nach Task 4 gemessen (IC-10-Abschnitt). `sync.py` am 2027-01-01 ausgeführt.
- Code-Review von 916e857d: APPROVED, keine Blocker, 9 kleine Befunde; ein Teil ist in der Nacharbeit behoben.
- Validierung (validator): vor dem Ergebnis abgebrochen, liefert keinen Nachweis.
- Gegenprüfung durch concept-reviewer (2027-01-01): CHANGES_REQUESTED, Befunde eingearbeitet, danach nicht erneut geprüft.
