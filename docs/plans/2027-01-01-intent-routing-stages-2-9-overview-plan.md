---
pipeline_stages:
  implement: 1
status: APPROVED
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: XL
---
# Intent-Routing Etappen 2 bis 9 Overview Plan

> Status: APPROVED
> Freigabe: 2027-01-01 durch den Nutzer, übermittelt von der zuweisenden Session. Freigegeben ist der Plan-Satz; Implementierung und Merge je Etappe bleiben eigene Freigabe. Diese Datei ordnet die Etappen. Die Tasks stehen in den Etappenplänen.
> **Review am 2027-01-01:** Runde 1 `docs/reviews/2027-01-01-intent-routing-plans-review.md` (CHANGES_REQUESTED, 3 major/16 minor), Runde 2 `docs/reviews/2027-01-01-intent-routing-plans-review-r2.md` (APPROVED, 0 major). Die Befunde sind eingearbeitet. Kein Code daraus wurde ausgeführt; die Freigabe durch den Nutzer erfolgte am 2027-01-01.
> Die Pläne 8b und 9 sind knappe Fassungen: ein Teil des UI-Codes von 8b steht nur als Tabelle, weitere Testfälle und einige Hilfsfunktionen sind nur benannt.

**Goal:** Alle restlichen Etappen der Intent-Routing-Spec sind geordnet, ihren Anforderungen, Abnahmekriterien und offenen Befunden zugeordnet und einzeln umsetzbar.

**Architecture:** Je Etappe ein Plan, ein Branch, ein PR. Gemeinsame Schnittstellen stehen nur hier. Jede Etappe ist für sich nützlich und rücknehmbar.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest, Vanilla JS.

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Status APPROVED)

Stand: `origin/main` @ 5d34fc0c vom 2027-01-01. Die Etappen 1a, 1b und 1c sind gemergt (PR #1833, #1846, #1850; Nachbesserung PR #1874). Ihr Plan: `docs/plans/2026-12-31-intent-routing-stages-1a-1c-plan.md`. Inzwischen sind PR #1885 und PR #1888 gemergt (`origin/main` 324842ac). Zeilenangaben und Messwerte dieses Plans beziehen sich weiterhin auf 5d34fc0c und sind vor jeder Etappe neu zu prüfen.

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- Je Etappe ein PR. Kein Merge ohne Freigabe.
- Keine Etappe startet einen kostenpflichtigen LLM-Lauf (Entscheidung 6).
- Über Anfragetext entscheidet das LLM. Skripte prüfen nur Daten und Dateilisten (Entscheidungen 1 und 11).
- `feature-lifecycle` bekommt keine Review-Stage (Entscheidung 12).
- Python 3.9, Stdlib + PyYAML, kein Vergleich mit Providernamen, kein Importzyklus. Arbeitsregel: neue Module unter 600 Zeilen (AGENTS.md / `.meta-config/project.yaml` `rules.working-tree-rules`).
- Erzeugte Dateien nur per `python3 scripts/sync.py`. Tests gezielt mit `python3 -m pytest -p no:homeassistant <Dateien>`, volle Suite nur in der CI.
- Budget nach IC-10, gemessen im engsten Profil. Kein neuer Pin ohne Genehmigung (AC-28).
- Vor jeder Etappe Fundstellen neu prüfen: Zeilennummern gelten für 5d34fc0c.

## File Structure

| Datei | Zweck |
|---|---|
| Create `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md` | diese Übersicht |
| Create `docs/plans/2027-01-01-intent-routing-stage-2-plan.md` | Manifest |
| Create `docs/plans/2027-01-01-intent-routing-stage-3-plan.md` | Fragmente |
| Create `docs/plans/2027-01-01-intent-routing-stage-4-plan.md` | Kollisions-Lint |
| Create `docs/plans/2027-01-01-intent-routing-stage-5-plan.md` | Szenarien und Regelebene |
| Create `docs/plans/2027-01-01-intent-routing-stage-6a-plan.md` | Spezialisten im Review |
| Create `docs/plans/2027-01-01-intent-routing-stage-6b-plan.md` | Umsetzung nach Größe und Komplexität |
| Create `docs/plans/2027-01-01-intent-routing-stage-6c-plan.md` | Skala und Matrix je Projekt |
| Create `docs/plans/2027-01-01-intent-routing-stage-7-plan.md` | Inhalte schärfen |
| Create `docs/plans/2027-01-01-intent-routing-preliminary-fixes-plan.md` | Vorab-PRs V1, V2, V3 |
| Create `docs/plans/2027-01-01-intent-routing-stage-8a-plan.md` | Admin-UI: Übersicht, „Wohin?“, Lücken, Regelebene |
| Create `docs/plans/2027-01-01-intent-routing-stage-8b-plan.md` | Admin-UI: Bearbeiten und Speichern |
| Create `docs/plans/2027-01-01-intent-routing-stage-9-plan.md` | Simulation mit Modell |

## Reihenfolge

```mermaid
flowchart TD
  K["Routen-Korrektur"] --> S2
  L["PR 1885"] --> S2["Etappe 2: Manifest"]
  L --> S3
  L --> S4
  L --> S6a
  L --> S7
  L --> S8b
  V1["V1: Vorschau-Layout"] --> S3
  S2 --> S3["Etappe 3: Fragmente"]
  S2 --> S4["Etappe 4: Kollisionen"]
  S3 -->|"OE-9"| S4
  S4 --> S5["Etappe 5: Szenarien"]
  V2["V2: Pipeline-Prüfungen"] --> S6a
  V3["V3: Pipeline-Editor"] --> S6a
  S3 --> S6a["Etappe 6a: Reviewer"]
  S5 --> S6a
  S6a --> S6b["Etappe 6b: Entwickler"]
  S6b --> S6c["Etappe 6c: eigene Klassen"]
  S6b --> S7["Etappe 7: Inhalte"]
  S4 --> S7
  S5 --> S7
  S4 --> S8a["Etappe 8a: Übersicht"]
  S6a --> S8a
  S8a --> S8b["Etappe 8b: Editoren"]
  S6c --> S8b
  L --> S8a
  V1 --> S8a
  V2 --> S8a
  V3 --> S8a
  S3 --> S8a
  S5 --> S8a
  S5 --> S9["Etappe 9: Simulation"]
  S6b -. "Umfang rating" .-> S9
  S8b -. "nur Tasks 5, 6" .-> S9
```

**Reihenfolge:** 3 vor 4 (OE-9), 4 vor 5 (Etappe 5 braucht `effective_signal_pipelines` und `is_resolved` aus Etappe 4 und löscht `scripts/gen_routing_llm_eval_catalog.py`, das 4 noch nutzt). **Parallel möglich:** 6c neben 7 (gemeinsam `CHANGELOG.md` und `docs/guides/framework-reference.md`, der zweite PR rebased); V1 neben V3 (gemeinsam `admin-ui.html` und `CHANGELOG.md`, CSP-Hash neu); 5 neben V2 (gemeinsam `CHANGELOG.md`, der zweite PR rebased; Etappe 5 ändert `scripts/admin-server.py` nicht); 9 (CLI) neben 8b. **Nicht parallel:** 3 und 4, weil beide `scripts/admin-server.py`, `docs/ui/admin-ui.html`, `config/project-config.schema.json` und `scripts/lib/sync_pipeline.py` ändern (OE-9).

## Etappen

Aufwand nach Dateizahl der Spec: S bis 2, M 3–8, L 9–20, XL über 20. Agentenläufe sind geschätzt, nicht gemessen.

| Etappe | PR, Branch | Nutzen | Aufwand | Risiko | Hängt ab von | Budget | Plan |
|---|---|---|---|---|---|---|---|
| 2 | PR-S2 `feat/intent-routing-manifest` | eine Datei für alle Zuständigkeiten, `not_for` nutzbar | XL, ca. 45 Dateien, 14–18 Läufe, 9 Tasks | mittel | Routen-Korrektur, #1885 | 0 | `docs/plans/2027-01-01-intent-routing-stage-2-plan.md` |
| 3 | PR-S3 `feat/intent-routing-fragments` | Skills, Plugins, Projektrollen und Projekt-Trigger im Routing | L, ca. 20 Dateien, 14–18 Läufe, 9 Tasks | mittel | 2, V1, Issue zu R5, #1885 | ≤ 100 | `docs/plans/2027-01-01-intent-routing-stage-3-plan.md` |
| 4 | PR-S4 `feat/intent-routing-collisions` | neue Überschneidungen fallen beim Schreiben auf | L, ca. 20 Dateien, 12–16 Läufe, 7 Tasks | mittel | 2, 3 vor 4 (OE-9), #1885 | 0 | `docs/plans/2027-01-01-intent-routing-stage-4-plan.md` |
| 5 | PR-S5 `feat/intent-routing-scenarios` | ein Katalog, kostenlose Prüfung in der CI | L, ca. 19 Dateien, 10–14 Läufe, 7 Tasks | gering | 2, 4 | 0 | `docs/plans/2027-01-01-intent-routing-stage-5-plan.md` |
| 6a | PR-S6a `feat/intent-routing-reviewers` | Reviews bekommen passende Prüfer nach Dateien | XL, ca. 32 Dateien, 18–24 Läufe, 11 Tasks | hoch | 1c, 2, 3, 5, V2, V3, #1885 | 250 | `docs/plans/2027-01-01-intent-routing-stage-6a-plan.md` |
| 6b | PR-S6b `feat/intent-routing-developers` | Entwickler-Stufe nach Größe und Komplexität, vom LLM bewertbar | XL, ca. 30 Dateien, 18–24 Läufe, 9 Tasks | hoch | 6a | 150 | `docs/plans/2027-01-01-intent-routing-stage-6b-plan.md` |
| 6c | PR-S6c `feat/intent-routing-project-scale` | Projekte ergänzen eigene Komplexitätsklassen | M, ca. 9 Dateien, 6–9 Läufe, 4 Tasks | mittel | 6b | 0 | `docs/plans/2027-01-01-intent-routing-stage-6c-plan.md` |
| 7 | PR-S7 `feat/intent-routing-content` | klare Grenzen für die zwölf Anfragen, Beispiele de/en | M, ca. 9 Dateien, 7–10 Läufe, 5 Tasks | mittel | 2, 4, 5, 6b, #1885 | 400 + E | `docs/plans/2027-01-01-intent-routing-stage-7-plan.md` |
| 8a | PR-S8a `feat/intent-routing-admin-overview` | Übersicht, „Wohin?“, Lücken, Regelebene in der UI | L, 7 Tasks | mittel | 3, 4, 5, 6a, V1–V3, #1885 | 0 | `docs/plans/2027-01-01-intent-routing-stage-8a-plan.md` |
| 8b | PR-S8b `feat/intent-routing-admin-editors` | Editoren für alles ohne YAML | XL, 9 Tasks | hoch | 8a, 6c, #1885 | 0 | `docs/plans/2027-01-01-intent-routing-stage-8b-plan.md` |
| 9 | PR-S9 `feat/intent-routing-simulation` | semantische Simulation auf Abruf mit Schätzung | L, 8 Tasks | mittel | 5, 6b; Tasks 5, 6 nach Merge von 8b | 0 | `docs/plans/2027-01-01-intent-routing-stage-9-plan.md` |

Die Spec bewertet nur Etappe 8 als Ganzes (XL). Die Aufteilung auf 8a (L) und 8b (XL) ist eine Schätzung des Planautors.

**E** ist der in 1b eingesparte Betrag aus IC-10. Die Routen-Korrektur verbraucht laut ihrem Plan rund 316 Bytes davon (OE-8).

### Vorab, eigene PRs

**Voraussetzung erfüllt:** PR #1888 (Routen-Korrektur) und PR #1885 (Config-Schreib-Lock) sind gemergt; `origin/main` steht auf 324842ac. Etappe 2 beginnt erst nach der Freigabe dieses Plans durch den Nutzer.

| ID | Inhalt | Warum vorab | Aufwand |
|---|---|---|---|
| V0 | PR #1885 mergen (#1860, #1856) | Ohne Sperre gehen parallele Änderungen verloren; jede weitere Etappe fügt Schreibwege hinzu | erledigt: PR #1885 gemergt (324842ac) |
| V1 | #1878: `.grid-routing` in `docs/ui/admin-ui.html:200` bricht erst ab 900 px Breite und darunter um | Hoch und blockierend: Bedienelemente sind mit der Maus nicht erreichbar; AC-32 ist sonst für keine UI-Etappe erfüllbar | S |
| V2 | Pipeline-Prüfungen: #1851, #1857, #1862, #1875, #1876, #1877, R-06, R-07, R-08, R-12 | Alle im selben Schreibweg; 6a baut mit `select` und `rework_from` darauf auf | L (laut Vorab-Plan, 10–14 Läufe) |
| V3 | Pipeline-Editor: #1879, #1880, #1881 | Barrierefreiheit und falsche Werte; 6a und 8b erweitern denselben Editor. Spätestens vor 6a | M |

V1 bis V3 brauchen laut Regel `spec-plan-workflow` je einen eigenen Auftrag. Ihre 14 Tasks stehen in `docs/plans/2027-01-01-intent-routing-preliminary-fixes-plan.md`. V1 und V3 laufen parallel. V2 läuft strikt nacheinander (Task 2 bis 11); PR #1885 ist bereits gemergt (324842ac).

**Dateiüberschneidungen V1–V3 mit den Etappen 2 bis 7** (aus den `Files:`-Blöcken, `CHANGELOG.md` überall):

| Datei | Vorab-Tasks | Etappen-Tasks |
|---|---|---|
| `docs/ui/admin-ui.html` | V1 T1, V2 T11, V3 T12–14 | 3/T7, 4/T5, 6a/T9 |
| `scripts/admin-server.py` | V2 T6–10 | 2/T2, T7; 3/T4, T6; 4/T3, T4; 6a/T6, T9 |
| `scripts/lib/pipelines.py` | V2 T2, T4, T5 | 4/T1; 6a/T6, T7; 6b/T5 |
| `scripts/lib/config.py` | V2 T3 | 2/T5; 6a/T6; 6b/T2, T6; 6c/T2 |
| `docs/guides/quality-pipelines.md` | V2 T5, T9 | 6a/T10; 6b/T8 |
| `tests/test_pipelines.py` | V2 T2–5 | 6a/T6, T7; 6b/T5 |
| `tests/test_pipeline_editing.py` | V2 T6–9, T11 | 2/T3, T7; 6a/T6, T9 |
| `tests/test_admin_routing_api.py` | V2 T10 | 3/T6, T7; 4/T4, T5; 6a/T9; 6c/T2 |

Folge: V1 vor 3, V2 und V3 vor 6a. Laufen V2 oder V3 neben 2, 3 oder 4, rebased der zweite PR; nach Änderungen an `admin-ui.html` wird der CSP-Hash neu erzeugt.

**Gemeinsame Dateien der Etappen 8a, 8b, 9:**

| Datei | Auch geändert von |
|---|---|
| `scripts/admin-server.py` | 8a, 8b, V2, PR #1885, 3, 4, 6a |
| `docs/ui/admin-ui.html` | 8a, 8b, V1, V3, 6a |
| `scripts/lib/admin_routing.py`, `docs/ui/admin-routing.js` | 8a, 8b, 9 |
| `CHANGELOG.md`, `docs/api/admin-ui-reference.md` | 8a, 8b, 9 |

V2 Task 10 ändert einen Handler, den 8a verschiebt. V2 Task 7 und 8 ändern den Editor, den 8b verschiebt. V2 deshalb vor 8a.

## Nutzeranforderungen

| Anforderung | Etappe, Task |
|---|---|
| Ein Manifest als Quelle | 2: Task 1–3 |
| Fragmente für Plugins, Skills, Projektrollen, Erweiterungen | 3: Task 2–6 |
| Abgrenzung statt reiner Triggerliste | 2: Task 4; Inhalte 7: Task 2, 3 |
| Überschneidungen sichtbar und verwaltbar | 4: Task 1–5 |
| Spezialisten-Auswahl in Reviews | 6a: Task 3–7, 9 |
| Entwickler nach Größe **und** Komplexität | 6b: Task 2, 3, 5, 6 |
| Auswahl anpassbar, mehr Komplexitätsklassen | 6a: Task 5; 6c: Task 1, 2; UI 8b: Task 4, 7 |
| Komplexität vom LLM bewertbar | 6b: Task 4, 6; Prüffälle `rating` 6b: Task 7; Lauf 9: Task 1–4 |
| Pipelines Hand in Hand, keine Review-Stage in `feature-lifecycle` | 2: Task 7 (Löschschutz); 4: Task 1 (Signale im Lint); 6a: Task 6, 7 |
| Pipelines bearbeiten und warten | 1c erledigt; V2, V3; 6a: Task 6, 9; 8b: Task 2, 3, 6 |
| Ausgeklügeltes Admin-UI-Management | 3: Task 6, 7; 4: Task 4, 5; 6a: Task 9; 8a: Task 2–5; 8b: Task 2–7 |
| Semantische Simulation über die Harness, nur auf Abruf, mit Aufwandsschätzung | Grundlage 5: Task 1–4; Lauf 9: Task 1–6 |
| Zuständigkeitstabelle für zwölf Anfragen | Fälle 5: Task 3; Inhalte 7: Task 3 |

## Gemeinsame Konventionen

- **Befunde:** Verletzung (Sync-Abbruch, `--validate` ERROR, HTTP 400), Warnung (Übergangsfrist), Hinweis. Format `"<code>: <quelle>: <pfad>: <text>"`.
- **Datenform:** ab Etappe 2 liegt jeder Eintrag unter `model.roles[<rolle>]["routing"]` mit den Schlüsseln `triggers`, `examples`, `not_for`, `priority`, `intents`, `addressability`, `size_class`, `orchestrator_only`.
- **Quellenname:** `framework`, `override`, `extension`, `project`, `skill:<id>`, `plugin:<id>`. Mehrere Trigger-Quellen stehen mit `, ` getrennt.
- **Besitzer in Kollisionen und Szenarien:** Rollenname oder `pipeline:<name>`.
- **Tests:** zuerst rot, dann Umsetzung, dann genau der genannte Befehl. Ergebnis im Etappenplan als `verified: <befehl> → <ergebnis>`.
- **Baselines:** werden gemessen, nie geschätzt. Nach einem Rebase neu messen.
- **Externe Inhalte:** nur über `_shown` in Meldungen ausgeben.

### Interfaces für spätere Etappen

```python
# Etappe 1a (vorhanden): scripts/lib/routing_manifest.py
resolve_routing_model(agent_meta_root, project_root, config, active_set) -> RoutingModel
routing_write_errors(...)        # HTTP-400-Grundlage
# RoutingModel: roles, targets, sources, violations, warnings, notes, detail_file, ... ; ab 3 skill_targets

# Etappe 2
routing_source.load_routing_manifest(root) -> dict          # schema, intents, roles; 6a/6b ergänzen Schlüssel
routing_source.load_routed_roles(root) -> dict[str, dict]
routing_source.manifest_location_findings(roles, manifest) -> list[tuple[str, str, str]]
routing_manifest.framework_routing_model(root) -> RoutingModel
routing_manifest.find_not_for_cycles(entries) -> list[tuple[str, ...]]
intent_routing.routing_budget_warning(block) -> str | None
admin-server.delegate_users(roles, prefix, pipeline) -> list[str]     # 6a: Muster für Auswahl und Pfadgruppe

# Etappe 3
routing_fragments.collect_sources(root, project_root, config, *, framework_roles, everything=False) -> CollectedSources
routing_fragments._ENVELOPE                                  # 6a: selections, path-groups; 6c: complexity
routing_fragments.protected_hits(texts, protected) -> list[tuple[str, str]]
plugin_lifecycle.validate_catalog_overrides(overrides, *, source, framework_ids)

# Etappe 4
pipelines.effective_signal_pipelines(root, config, active_set) -> dict
routing_collisions.find_collisions(model, pipelines) -> list[Collision]      # .rule, .left, .right, .pair
routing_collisions.is_resolved(collision, entry, model) -> bool
routing_collisions.project_collision_findings(root, config, model, active_set, *, surface) -> list[Finding]
routing_collisions.load_collision_baseline(root) -> list[dict[str, str]]

# Etappe 5
routing_text.trigger_hits(text, triggers) -> list[str]                        # 8a: „Wohin?“
routing_scenarios.load_scenarios(path, *, project=False) -> list[dict]        # 9
routing_scenarios.check_scenarios(cases, model, pipelines, *, known, entries=(), baseline=None) -> CheckReport
run_role_routing_eval.compute_metrics(cases, predictions, *, active_targets=None) -> dict
```

**Schreibwege (PR #1885, gemergt mit 324842ac, Stand d1959dca):** Jede neue Schreibroute der Projekt-Config nutzt `_locked_project_config()`. Der Kontextmanager hält `_PROJECT_CONFIG_WRITE_LOCK` und liefert den Config-Manager; ein veralteter `base_hash` ergibt HTTP 409. Für `role-defaults.yaml` gilt `_ROLE_DEFAULTS_WRITE_LOCK`; Reihenfolge: erst Rollen, dann Projekt. Neue Routen mit `base_hash` kommen in `_BASE_HASH_PATHS`. Für `config/routing/manifest.yaml` (8b) braucht es dieselbe Regel. Ein vom Server gestartetes `sync.py` ist von der Sperre nicht erfasst.

**Interfaces der Etappen 6a, 6b, 6c, 7:** Abschnitt „Interfaces“ im jeweiligen Etappenplan. 8a, 8b, 9: ebenso.

## Abnahmekriterien

Belege der Etappen 1a–1c stammen aus dem Umsetzungsreview (Zeilen an 2555cdd8). Ihre Tests wurden für diesen Plan nicht neu ausgeführt. „fertig“ heißt: Test vorhanden. Schreibweise `2/T4` ist Etappe 2, Task 4.

| AC | Haupttask oder Beleg |
|---|---|
| 1 | fertig `tests/test_routing_manifest.py:192`; `not_for`: 2/T4 |
| 2 | fertig `tests/test_routing_lines_compact.py:362` |
| 3 | fertig `tests/test_routing_manifest.py:271` ff., Pipeline-Signale seit #1874 in `tests/test_pipeline_editing.py`; `not_for`: 2/T4; Fragmente: 3/T2 |
| 4 | fertig `tests/test_routing_manifest.py:102` |
| 5 | fertig `tests/test_routing_manifest.py:698`; Erweiterung auf neue Blöcke: 3/T6 |
| 6 | fertig `tests/test_routing_detail_file.py:129`; Plugin-Reihenfolge war mangels Plugin-Quellen nicht prüfbar: 3/T3 |
| 7 | fertig `tests/test_active_role_call_sites.py:90` |
| 8 | fertig `tests/test_routing_detail_file.py:139`; Fragmente: 3/T3 |
| 9 | fertig `tests/test_routing_detail_file.py:155`; Fragmente: 3/T3 |
| 10 | fertig `tests/test_routing_manifest.py:437`; Fragmente: 3/T3 |
| 11 | fertig `tests/test_orchestrator_name_dispatch.py:100` |
| 12 | fertig `tests/test_routing_lines_compact.py:87`, `tests/test_routing_compact_default.py:64` |
| 13 | 2/T2 (Leser); byteidentische Ausgabe: 2/T3 (Ausnahme: Kopien der geänderten Konventionsregel) |
| 14 | 2/T3 |
| 15 | fertig für 1a `tests/test_routing_manifest.py:781`; `size_class`: 2/T6; Projektrollen-Altform: 3/T2 |
| 16 | 3/T3 |
| 17 | 3/T5 |
| 18 | 3/T3 |
| 19 | 3/T4 (Overlay); Felder und Grenzen: 3/T2 |
| 20 | 3/T3 |
| 21 | 3/T2 |
| 22 | 4/T1 |
| 23 | 4/T2 |
| 24 | 2/T4 |
| 25 | 4/T2 |
| 26 | 4/T3 (`--validate`, Sync); Speichern: 4/T4 |
| 27 | Beispiele: 7/T2; `not_for` und `resolved_by`: 7/T3 (Budget: OE-26) |
| 28 | Warnung: 2/T5; je Etappe: 2/T3, 3/T5, 4/T7, 5/T6, 6a/T1 und T7, 6b/T1 und T6, 6c/T2, 7/T2 und T3; 8a, 8b, 9: je im Etappenplan |
| 29 | fertig `tests/test_admin_routing_api.py:286` |
| 30 | fertig für 1a `tests/test_admin_routing_api.py:494`; neue Felder: 8b/T7 |
| 31 | fertig `tests/test_admin_routing_api.py:373`; Regeln ab Etappe 4: 4/T4 |
| 32 | **Lücke** aus 1a: #1878, V1; Herkunft: 3/T7; Kollisionen: 4/T5; neue Ansichten: 8a/T5; neue Felder und Auswahlprüfung: 6a/T9; neue Felder: 8b/T6, T7 |
| 33 | fertig für 1a–1c; je Etappe: 2/T7, 3/T7, 4/T5, 5/T4, 6a/T3; Importzyklus-Test in 6b/T2, T3 und 6c/T1; die 600-Zeilen-Grenze ist Arbeitsregel (AGENTS.md / `.meta-config/project.yaml` `rules.working-tree-rules`), nicht AC-33: **offen:** 6b und 7 prüfen die 600-Zeilen-Grenze in keinem Task (7 nennt AC-33 nur im Kopf); 6c/T1 zählt die Zeilen (unter 600), 9/T7 prüft per `wc -l` (je unter 600), 8a und 8b nennen sie nur im Global Constraint; 8a/T2, T3; 8b/T2, T3, T8; 9/T1, T7 |
| 34 | 6a/T3, T5; `pick: one` 6b/T3 |
| 35 | 6a/T4; `pick: one` 6b/T3 |
| 36 | 6a/T4, T5, T7; `implement` 6b/T4 |
| 37 | Fälle 1–5, 17, 18, 21, Migration: 6a/T4; 22: 6a/T6; 13: 6a/T4 (Test für Pfad-Fall und Regelsatz; der Ablauf ohne Pfade bleibt Regeltext); 6, 8, 12, 14: 6b/T5; übrige: 6b/T3; 26: 6c/T1 |
| 38 | 6b/T5, T6 |
| 39 | 6a/T3, T6 |
| 40 | 6a/T7 |
| 41 | 8b/T3–T5 |
| 42 | 8b/T2–T5 |
| 43 | 8a/T3–T5 |
| 44 | 8a/T3–T5 |
| 45 | Zwischenstand 8a/T1, T2, T6; endgültig 8b/T1, T8 |
| 46 | ohne Spezialisten: 5/T4; ein Katalog: 5/T2; Reviewer: 6a/T8; Entwickler: 6b/T7; Spec-Nachtrag 21 Fälle: 5/T7 |
| 47 | 9/T1 |
| 48 | 9/T4, T5 |
| 49 | 9/T2 |
| 50 | 9/T1, T4 |
| 51 | Validator: 5/T1; Wrapper: 9/T3 |
| 52 | 9/T3–T5 |
| 53 | `loop`/`loop_ref`, `null`: fertig `tests/test_pipelines.py:1690`; Rest: 6a/T6 |
| 54 | 6a/T7 |
| 55 | 6a/T7 |
| 56 | 6b/T5 |
| 57 | fertig `tests/test_pipeline_editing.py:1433`; `select`, `rework_from`: 6a/T9 |
| 58 | fertig `tests/test_pipeline_editing.py:1310`; neue Felder: 6a/T6 |
| 59 | fertig `tests/test_pipeline_editing.py:1393`; neue Felder: 6a/T6 |
| 60 | fertig `tests/test_pipeline_editing.py:668`; Ausnahme im Parallelfall #1862: V2 T11; neue Felder: 6a/T9 |
| 61 | Reflexionspaare und Pipelines fertig `tests/test_pipeline_editing.py:140`; `delegate_to: pipeline:<name>`: 2/T7; Projekt-Auswahl und fehlende Auswahl: 6a/T6, T9; Manifest-Einträge und Pfadgruppen: 8b/T3 (OE-15) |
| 62 | 6a/T9 |
| 63 | 6b/T2, T3 |
| 64 | 6b/T3 |
| 65 | ohne C4: 6a/T3, T5; C4: 6b/T3 |
| 66 | 6b/T3, T6 |
| 67 | 6b/T2 |
| 68 | 6b/T4, T6 |
| 69 | 6b/T4 |
| 70 | 6c/T1, T2 |
| 71 | 6c/T1 |
| 72 | 6c/T1, T2 |
| 73 | 6b/T7 |
| 74 | 9/T2, T4 |
| 75 | 8b/T3, T4, T7 |

## Befunde und Issues

| Befund | Zuordnung | Begründung |
|---|---|---|
| R-01, R-02, R-04, R-10, R-15, #1863, #1864, #1866, #1867 | erledigt mit #1874 | gemergt als c229daf7 |
| R-03, #1860, #1856 | erledigt mit PR #1885 (324842ac) | Datenverlust beim parallelen Speichern |
| R-05, #1851 | V2 | ein Wert schaltet alle Pipelines ab |
| R-06 | V2 | 6a prüft Reflexionspaare mit |
| R-07 | V2 | Tippfehler ab 6a teurer, neue Felder kommen hinzu |
| R-08 | V2 | gleiche Prüffunktion |
| R-09 (Kommentarverlust) | 8b | der Schutz aus AC-42 gilt dort für alle Framework-Dateien; der `base_hash`-Teil liegt in PR #1885 (gemergt) |
| R-11 | 8a | AC-45 zieht die Endpunkte um |
| R-12 | V2 | eine Zeile beim Rendern |
| R-13, #1879 | V3 | Fokus im Editor |
| R-14, #1880 | V3 | falscher Wert ohne Meldung |
| R-16, #1878 | V1 | blockiert AC-32 |
| R-17, #1881 | V3 | Accessible Names |
| #1857 | V2 | gleicher Schreibweg |
| #1862 | V2 | gleicher Schreibweg |
| #1875 | V2 | Projekte mit Altnamen können nicht speichern |
| #1876 | V2 | HTTP 500 statt 400 |
| #1877 | V2 | Ausgabe über `_shown` |
| R5 der Spec (`AGENT_ALLOWLIST`) | 3/T1 | Spec verlangt ein Issue vor Etappe 3 |
| #1273 | 8a, 8b | Teilstück Modulmuster (OE-30) |
| `load_plugin_catalog` mischt den Hüllschlüssel `plugins` mit ein | 3/T4 | beim Planen gelesen, nicht ausgeführt |
| YAML-Editor: eingerückte Kommentare mit Doppelpunkt werden beim Speichern gelöscht (`scripts/admin-server.py:4030`) | 8b/T2 | Verdacht, nur gelesen, noch ohne Issue; erst Test als Beleg, dann Fix |
| YAML-Editor: ein geänderter Textwert schreibt den ganzen Abschnitt ohne Kommentare neu (`scripts/admin-server.py:4126`) | 8b/T2 | wie oben |

## Offene Entscheidungen

„Protokolliert“ heißt: in der Hauptsitzung als Nutzerantwort festgehalten. Die Spalte `Ergebnis` hält die Nutzerantwort vom 2027-01-01 fest.

| ID | Widerspruch und Fundort | Optionen | Empfehlung | Etappe | Blockiert Start | Ergebnis |
|---|---|---|---|---|---|---|
| OE-1 | `RoutingModel` hat `warnings` und `detail_file`; IC-2 nennt sie nicht | A: behalten, Spec nachziehen. B: entfernen | **A** | 2 | nein | A, entschieden 2027-01-01 |
| OE-2 | Der Korrekturplan stellt `not_for`-Inhalte „ab Stufe 2“ in Aussicht; die Spec legt sie in Stufe 7 und verlangt für 2 byteidentische Ausgabe (AC-13) | A: Inhalte erst in 7. B: direkt nach 2 als eigener PR, dann fehlt das Vorher aus 5 | **A** | 2, 7 | nein | A, entschieden 2027-01-01 |
| OE-3 | Spec, Stufe 7: `quick-fix` und `bugfix` teilen „Bug fixen“ und „Bug beheben“, akzeptiert. Protokolliert: beide Signale aus `quick-fix` nehmen | A: kein Baseline-Eintrag, Spec-Satz streichen. B: Signale zurücknehmen | **A** | 4, 7 | nein | A, entschieden 2027-01-01 |
| OE-4 | Protokolliert: Security-Audits gehen an `security-auditor` statt `code-reviewer`. Die Tabelle aus Entscheidung 10 kennt diese Zeile nicht | A: Zusatzzeile und Fall in 7, Spec ergänzen. B: nur über Trigger lösen | **A** | 7 | nein | A, entschieden 2027-01-01 |
| OE-5 | Die Spec schätzt rund 80 Teilwort-Paare; der gemergte Korrekturplan nennt 4 exakte, 70 Token- und 495 Teilwort-Paare (die früheren Zahlen 66 und 426 sind überholt, Task 2 in Etappe 4 misst verbindlich) | A: volle erzeugte Baseline. B: nur `exact` und `token` in der Baseline, `substring` als Zahl. C: Mindestlänge 4 auf 6 erhöhen | **A**, weil sie der Spec folgt und kein Wissen verwirft. Wird die Datei im Review unlesbar, B | 4 | nein | A, entschieden 2027-01-01 |
| OE-6 | Trigger der sieben externen Skills beruhen nur auf Name und Beschreibung im Register; die Repos wurden nicht gelesen | A: Vorschlag aus dem Plan bestätigen. B: erst die Skill-Repos lesen. C: nur `playwright` und `graphify` in 3 | **A**, Korrektur später möglich | 3 | nur Task 5 | A, entschieden 2027-01-01 |
| OE-7 | AC-46 verlangt 22 überführte Fälle. Die Korrektur entfernt `dis-quick-fix-02` | A: 21, Grund im PR, Spec nachziehen. B: Fall mit Ziel `bug-feature-analyzer` behalten | **A** | 5 | nein | A, entschieden 2027-01-01 |
| OE-8 | IC-10 rechnet mit 914 freien Bytes. Die Routen-Korrektur verbraucht rund 316, bevor 3, 6a und 6b ihre 500 brauchen | A: nach dem Merge neu messen, Verbrauch auf E anrechnen, 7 bekommt entsprechend weniger. B: höhere Grenze genehmigen. C: Trigger der Korrektur kürzen | **A** | 3, 6a, 6b, 7 | erst bei 6a, falls die Messung unter 500 liegt | A, entschieden 2027-01-01 |
| OE-9 | Die Spec nennt 3, 4 und 5 unabhängig. 3 und 4 ändern vier gemeinsame Dateien | A: 3 vor 4, 5 daneben. B: 3 und 4 parallel mit Rebase | **A** | 3, 4 | nein | A, entschieden 2027-01-01 |
| OE-10 | Pipeline `refactor` verdeckt `refactoring-specialist`. Protokolliert: vorerst hinnehmen | A: in 6b neu bewerten (`pick: one` in der Umsetzungs-Stage). B: dauerhaft so lassen | **A** | 6b | nein | A, entschieden 2027-01-01 |
| OE-11 | `agents/1-generic/orchestrator.md:141` nennt vier Felder; das fünfte Feld `not:FALL>ZIEL` ist nicht erklärt | A: Erklärung in 7, aus deren Budget. B: schon in 2, dann keine byteidentische Ausgabe | **A** | 7 | nein | A, entschieden 2027-01-01 |
| OE-12 | Datei- und Zeilenangaben der Spec stimmen nicht mehr: `hermes_export.py` liegt unter `scripts/`, `role_config.py` liest `routing_patterns` nicht, die Szenario-Asserts brauchen keine Änderung | A: Pläne gelten, Spec bleibt. B: Spec berichtigen | **A** | 2 | nein | A, entschieden 2027-01-01 |
| OE-13 | `select_specialists` sortiert Sicherheitsrollen zuerst, `RoutingModel` kennt sie nicht | A: Feld `security_roles`. B: Datei in der Funktion lesen | **A** | 6a | nein | A, entschieden 2027-01-01 |
| OE-15 | AC-61 liegt in 6a, die Löschwege für das Manifest entstehen erst in 8b | A: auf 6a und 8b aufteilen. B: Löschweg vorziehen | **A** | 6a, 8b | nein | A, entschieden 2027-01-01 |
| OE-16 | Alle fünf Review-Spezialisten sind in diesem Repo inaktiv; ab 6a warnt jeder Sync | A: hinnehmen. B: `security-auditor` aktivieren. C: alle fünf | **A**; B als eigener Auftrag | 6a | nein | A, entschieden 2027-01-01 |
| OE-17 | Regeln hängen an „C3 und C4“, Klassennamen sind im Code verboten | A: „über dem Framework-Standard“. B: Feld `raised` je Klasse | **A** | 6b, 6c | nein | A, entschieden 2027-01-01 |
| OE-18 | Die Bedingung für `principal-developer` kennt keine Funktion | A: Zelle nennen, `via=fallback` gilt als richtig. B: neuer Parameter | **A** | 6b | nein | A, entschieden 2027-01-01 |
| OE-19 | `check_rating` braucht die Größengrenzen aus der Config | A: Feld `size_limits` im Modell. B: feste Grenzen | **A** | 6b | nein | A, entschieden 2027-01-01 |
| OE-20 | AC-38 verlangt Stellen, die die Spec nicht nennt | A: mit ändern. B: nur die genannten | **A** | 6b | nein | A, entschieden 2027-01-01 |
| OE-21 | Kriterien vergrößern Junior und Senior um je rund 1 KB (Schätzung) | A: messen, bei gerissenem Pin kürzen. B: höherer Pin | **A** | 6b | nein | **B** (höherer Pin), entschieden 2027-01-01 |
| OE-22 | PyYAML liest `yes:` und `no:` als `true` und `false` | A: Lader gibt den Namen zurück. B: Anführungszeichen verlangen | **A** | 6b, 6c | nein | A, entschieden 2027-01-01 |
| OE-23 | `base` nicht direkt neben dem Platz: Fehler oder Drift | A: weiter oben Drift, unterhalb von `after` Fehler. B: beides Fehler | **A** | 6c | nein | A, entschieden 2027-01-01 |
| OE-24 | Erbt eine Projektklasse geänderte Zellen ihrer `base` | A: Framework-Wert. B: wirksamer Wert | **A** | 6c, 8b | nein | A, entschieden 2027-01-01 |
| OE-25 | Regel nennt eine weggefallene Framework-Klasse | A: wie Drift behandeln. B: Fehler | **A** | 6c | nein | A, entschieden 2027-01-01 |
| OE-26 | AC-27 verlangt jedes `not_for`, IC-10 lässt Einträge bei knappem Budget weichen. **Wird voraussichtlich akut:** von Hand gezählt 457 Bytes (lang) oder 379 (kurz) gegen 400 + E | A: kurze Texte, reicht das nicht, entscheidet der Nutzer. B: Einträge weglassen | **A** | 7 | nein, 7/T1 misst | A, entschieden 2027-01-01 |
| OE-27 | „Zugehörige Paare“ in AC-27: nicht jede Zeile hat ein Triggerpaar | A: nur vorhandene Paare. B: je Zeile ein Paar erzwingen | **A** | 7 | nein | A, entschieden 2027-01-01 |
| OE-28 | `not_for` und Beispiele ändern die Trigger-Lage kaum | A: Zahl zeigen, neue Trigger nur vorschlagen. B: Trigger mit ändern | **A** | 7 | nein | A, entschieden 2027-01-01 |
| OE-29 | Git-Diff-Basis in „Wohin?“ | A: Ausgabe einfügen, Befehl anzeigen | **A** | 8a | nein | A, entschieden 2027-01-01 |
| OE-30 | Modulmuster für #1273 | A: Mixin-Klasse mit Routentabellen | **A** | 8a | nein | A, entschieden 2027-01-01 |
| OE-31 | Ort des Rollen-Editors | A: bleibt in `admin-ui.html` | **A** | 8a | nein | A, entschieden 2027-01-01 |
| OE-32 | Folgeänderungen bei Intent-Umbenennung und neuer Framework-Klasse | A: im selben Schreibvorgang | **A** | 8b | **ja, ab 8b/T3** | A, entschieden 2027-01-01 |
| OE-33 | Wie viel vom Editor nach `lib` wandert | A: nur der Textteil | **A** | 8b | nein | A, entschieden 2027-01-01 |
| OE-34 | Speichern zweier Projekt-Abschnitte | A: ein gemeinsamer Endpunkt | **A** | 8b | nein | A, entschieden 2027-01-01 |
| OE-35 | Core- und Heldout-Fälle in der UI | A: nur lesen | **A** | 8b | nein | A, entschieden 2027-01-01 |
| OE-36 | `name_only` im Framework | A: Link zur Rollenansicht | **A** | 8b | nein | A, entschieden 2027-01-01 |
| OE-37 | `--approval yes` ohne Hash | A: sofort verbieten | **A** | 9 | nein | A, entschieden 2027-01-01 |
| OE-38 | Label-Isolation | A: Prozess bleibt vorerst Konvention | **A** | 9 | nein | A, entschieden 2027-01-01 |
| OE-39 | Aufräumen von opencode | A: eigene Markierung plus Prozessgruppe (Markierung nur Linux) | **A** | 9 | nein | A, entschieden 2027-01-01 |
| OE-40 | Dateien im Wrapper-Pfad | A: an den Text anhängen | **A** | 9 | nein | A, entschieden 2027-01-01 |
| OE-41 | Zahl der Fälle | A: gepflegte Fälle immer zählen, nie fest eintragen | **A** | 9 | nein | A, entschieden 2027-01-01 |
| OE-42 | Prüfung „erzeugte Dateien aktuell“ | A: nur den Routing-Block vergleichen | **A** | 9 | nein | A, entschieden 2027-01-01 |
| OE-43 | Baseline schreiben | A: nicht mit `--run-dir` | **A** | 9 | nein | A, entschieden 2027-01-01 |

OE-14 ist nicht vergeben. Am 2027-01-01 hat der Nutzer alle Entscheidungen getroffen: OE-1 bis OE-43 (ohne OE-14) jeweils wie empfohlen (A), außer OE-21 = B (höherer Pin). OE-5, OE-6, OE-8, OE-16, OE-26 und OE-32 wurden einzeln vorgelegt, die übrigen gesammelt. Die ausführliche Fassung ab OE-13 steht im jeweiligen Etappenplan; bei OE-29 bis OE-43 stehen die Alternativen zu A nur dort. Der Plan steht auf `Status: APPROVED`; die Freigabe erfolgte am 2027-01-01 durch den Nutzer.

### Vorab-PRs

| ID | Frage | Empfehlung | Betrifft | Ergebnis |
|---|---|---|---|---|
| VE-1 | #1878: linke Spalte scrollt oder Umbruch | scrollt | V1 | A, bestätigt 2027-01-01 |
| VE-2 | #1857: Kommentar über gelöschtem Eintrag | geht mit, 409 `lossy` | V2 | A, bestätigt 2027-01-01 |
| VE-3 | R-07: welche unbekannten Schlüssel melden | nur Tippfehler mit ähnlichem Namen | V2 | A, bestätigt 2027-01-01 |
| VE-4 | #1880: gültige Rundenzahl | Ganzzahl ab 1, keine Obergrenze | V3 | A, bestätigt 2027-01-01 |
| VE-5 | #1876: Speichern mit Nicht-Text-Schlüssel | 200 statt 400 | V2 | A, bestätigt 2027-01-01 |

Vom Nutzer am 2027-01-01 bestätigt.

## Parallelisierungs-Matrix

Etappen statt Tasks; die Task-Wellen stehen in den Etappenplänen.

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 0 | V1, V3 | V1 mit V3 (gemeinsam `docs/ui/admin-ui.html`, `CHANGELOG.md`; CSP-Hash neu) | — | 2 |
| 1 | Etappe 2 | V3 | V2 | 1 |
| 2 | Etappe 3 | — | Etappe 4, V2 | 1 |
| 3 | Etappe 4 | — | V2 | 1 |
| 4 | Etappe 5, V2 | Etappe 5 mit V2 (gemeinsam `CHANGELOG.md`, der zweite PR rebased) | V2 mit jeder Etappe, die `scripts/admin-server.py` ändert | 2 |
| 5 | Etappe 6a | — | V2, V3 (vorher mergen) | 1 |
| 6 | Etappe 6b | — | 6a (vorher mergen) | 1 |
| 7 | Etappe 6c, Etappe 7 | 6c mit 7 | `CHANGELOG.md`, `docs/guides/framework-reference.md` | 2 |
| 8 | Etappe 8a | — | V2 (vorher mergen) | 1 |
| 9 | Etappe 8b, Etappe 9 Tasks 1–4 | 8b mit 9/T1–T4 | `scripts/lib/admin_routing.py`, `docs/api/admin-ui-reference.md`, `CHANGELOG.md` | 2 |
| 10 | Etappe 9 Tasks 5, 6 und Rest | — | 8b (vorher mergen) | 1 |

Die Wellen 2 bis 4 sind streng nacheinander: 3 vor 4 (OE-9), 4 vor 5. V2 kollidiert mit jeder Etappe, die `scripts/admin-server.py` ändert; Etappe 5 tut das nicht, deshalb steht V2 neben Etappe 5.

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P1 | PR-Docs | Task 1 | Pläne eingecheckt, Review ohne offene Major-Befunde |
| P2 | PR-S2 | Etappenplan 2 | siehe dort |
| P3 | PR-S3 | Etappenplan 3 | siehe dort |
| P4 | PR-S4 | Etappenplan 4 | siehe dort |
| P5 | PR-S5 | Etappenplan 5 | siehe dort |
| V1–V3 | `fix/routing-preview-layout`, `fix/pipeline-config-checks`, `fix/pipeline-editor-a11y` | Vorab-Plan | siehe dort |
| P6a | PR-S6a | Etappenplan 6a | siehe dort |
| P6b | PR-S6b | Etappenplan 6b | siehe dort |
| P6c | PR-S6c | Etappenplan 6c | siehe dort |
| P7 | PR-S7 | Etappenplan 7 | siehe dort |
| P8a | PR-S8a | Etappenplan 8a | siehe dort |
| P8b | PR-S8b | Etappenplan 8b | siehe dort |
| P9 | PR-S9 | Etappenplan 9 | siehe dort |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Pläne einchecken | git | P1 | — | — | — | `docs: add intent routing plans for stages 2 to 9` |

### Task 1: Pläne einchecken

**Agent:** git
**Files:**
- Create: `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md` — Übersicht
- Create: `docs/plans/2027-01-01-intent-routing-stage-2-plan.md` — Etappe 2
- Create: `docs/plans/2027-01-01-intent-routing-stage-3-plan.md` — Etappe 3
- Create: `docs/plans/2027-01-01-intent-routing-stage-4-plan.md` — Etappe 4
- Create: `docs/plans/2027-01-01-intent-routing-stage-5-plan.md` — Etappe 5
- Create: `docs/plans/2027-01-01-intent-routing-stage-6a-plan.md` — Etappe 6a
- Create: `docs/plans/2027-01-01-intent-routing-stage-6b-plan.md` — Etappe 6b
- Create: `docs/plans/2027-01-01-intent-routing-stage-6c-plan.md` — Etappe 6c
- Create: `docs/plans/2027-01-01-intent-routing-stage-7-plan.md` — Etappe 7
- Create: `docs/plans/2027-01-01-intent-routing-stage-8a-plan.md` — Etappe 8a
- Create: `docs/plans/2027-01-01-intent-routing-stage-8b-plan.md` — Etappe 8b
- Create: `docs/plans/2027-01-01-intent-routing-stage-9-plan.md` — Etappe 9
- Create: `docs/plans/2027-01-01-intent-routing-preliminary-fixes-plan.md` — V1 bis V3
**Interfaces:** —. **Produces:** PR mit allen Plänen. **Consumes:** die Etappenpläne.
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-Docs
**Review-Findings:** —
**Verification:** `git ls-files 'docs/plans/2027-01-01-intent-routing-*'` → genau die 13 Dateien oben

- [x] Step 1: Pläne gegenlesen lassen
- [x] Step 2: commit, push, PR öffnen; Index-Zeile in `docs/INDEX.md` prüfen, falls die Index-Regel sie für `docs/plans/` verlangt

## Live-Verifikation

- Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>`; „grün angenommen" ist kein Beleg.
- Je Etappe ein Probe-Sync in diesem Repo und in einem Probe-Projekt vor dem PR.

## Nicht geprüft

- Die Pläne wurden am 2027-01-01 reviewt (Runde 1 „CHANGES_REQUESTED“, Runde 2 „APPROVED“; siehe `docs/reviews/2027-01-01-intent-routing-plans-review.md` und `docs/reviews/2027-01-01-intent-routing-plans-review-r2.md`). Keine Tests, kein Sync und keine Messung wurden für sie ausgeführt. Der Code in den Plänen ist gelesen und abgeleitet, nicht gelaufen.
- 8b und 9 sind knappe Fassungen: Teile des UI-Codes von 8b stehen nur als Tabelle, weitere Testfälle und einige Hilfsfunktionen sind nur benannt.
- Die zwei Verdachtsfälle im YAML-Editor sind nur gelesen, nicht nachgestellt.
- Byte-Freiraum nach der Routen-Korrektur; Zahl der Kollisionspaare; Trigger-Lage der Kernfälle.
- Inhalt der externen Skill-Repos.
- PR #1888 (Routen-Korrektur) und PR #1885 (Config-Schreib-Lock) sind inzwischen gemergt (`origin/main` 324842ac). Die Byte- und Paarzahlen (OE-5, OE-8) und die Trigger-Lage der Tests von Etappe 4 wurden danach nicht neu gemessen.
- Ob das LLM nach allen Etappen besser routet, belegt keine davon. Das zeigt erst ein freiwilliger Lauf nach Etappe 9.
## Self-Review

- Alle 75 Abnahmekriterien haben eine Zeile; verteilte Teilaspekte je genau einen Ort.
- Jedes genannte Issue und jeder Befund R-01 bis R-17 hat genau eine Zuordnung.
- Offene Entscheidungen sind nicht still aufgelöst; die Etappenpläne verweisen mit `OE-n` hierher.
