# Spec/Plan-Pfade erreichen die Agenten nicht (Legacy-Ablagen bleiben De-facto-Konvention) — Spec

> Status: APPROVED (2026-12-09)
> **Rev. 2 (2026-12-09):** Review-Runde 1 eingearbeitet (4 Major, 7 Minor, 1 Info) — Matrix als kanonische Quelle fuer die Sync-Zeile, ideation-Abdeckung, mechanisierbare AC-6-Anker, ArtifactLocationsError-Fehlerpfad; Basiszeile verifiziert.
> **Issue:** #1510
> **Verwandt:** #1406/#1425 (umgesetzt, siehe `docs/specs/2026-12-06-specpath-and-digest-spec.md`), #1314, #1514 (Codex-32-KiB-Cap)
> **Basis:** `agent-meta` v2.0.0-beta.13 (`README.md:3`), Arbeitsbaum `feat/orchestrator-model-routing` @ `f124ccdd`
> **Klassifikation:** **L (9–20 Dateien) → Bounded**, Review-Loop über `reflection_pairs.concept-specify-loop`
> **Dateischätzung:** 14–17 Dateien inkl. generierter Rebaseline-Fixtures (PR 1 ≈ 8, PR 2 ≈ 7)

## Problem

In Konsumentenprojekten (beobachtet in ReqogniLoom) entstehen neue Specs/Pläne weiter unter
den Legacy-Ablagen `docs/superpowers/{specs,plans}`, obwohl die kanonischen Pfade
`docs/specs` / `docs/plans` heißen. Der Agent hat zur Laufzeit keine verbindliche
Pfadinformation: er folgt dem sichtbaren historischen Korpus.

### Issue-Claims gegen den aktuellen Stand (beta.13+)

| # | Claim aus #1510 | Aktuelle Fundstelle | Befund | Status |
|---|---|---|---|---|
| 1 | Dangling Master-Rule-Referenz in `concept-specifier.md:38`, `concept-reviewer.md:96-99`, `orchestrator.md:51` | `agents/1-generic/concept-specifier.md:38`; `agents/1-generic/concept-reviewer.md:96-99`; `agents/1-generic/orchestrator.md:51` | Specifier und Reviewer verweisen **unbedingt** auf die Master-Rule; der Orchestrator-Verweis liegt bereits im `{{#if SPEC_PLAN_WORKFLOW_ENABLED}}`-Block (`orchestrator.md:33-65`, Schließung `:65`) und wird bei deaktiviertem Workflow entfernt. Zusätzlich unbedingt: `agents/1-generic/planner.md:37` | **reproduziert** (Specifier, Reviewer, Planner) / **veraltet** (Orchestrator) |
| 2 | Master-Rule wird im Konsumenten gar nicht ausgeliefert | `scripts/lib/rules.py:70-85` (`_rule_gate_satisfied`), `config/rules-presets.yaml:223-235`, `config/spec-plan-groups.yaml:8-13` | Seit beta.13 wertet das Rule-Gate den **aufgelösten Seed** aus, nicht mehr den rohen Config-Key. Bei Seed `true` (explizit oder via DoD) wird die Rule ausgeliefert; bei Seed `false` nicht. ReqogniLoom hatte laut Issue keinen `spec-plan-workflow`-Block; ohne DoD-Flag `spec-plan-required` ist der Seed `false` (`rapid-prototyping` setzt es auf `false`, `config/dod-presets.yaml:56-66`) | **teilweise**: „gar nicht" ist falsch, „bei Seed false nicht" reproduziert |
| 3 | Kein aufgelöster Pfad erreicht den Agenten-Prompt | `scripts/lib/config.py:3320-3328` (Variablen), `scripts/lib/consistency/placeholders.py:119` (Registrierung), `rules/1-generic/spec-plan-workflow.md:77` (einzige Verwendung von `SPEC_PLAN_SPECS_DIR`), `agents/1-generic/planner.md:75,100,128` (`ARTIFACT_PLANS_DIR`), `agents/1-generic/explorer.md:72` (`ARTIFACT_SPIKES_DIR`) | Specs: **kein** Agent-Prompt nutzt `ARTIFACT_SPECS_DIR` oder `SPEC_PLAN_SPECS_DIR`; Pläne und Spikes erreichen Planner/Explorer bereits über `ARTIFACT_*_DIR`. Die Variablen werden berechnet, aber nur in Regeln bzw. für Plans/Spikes in Agenten verwendet | **reproduziert für Specs** / **teilweise** für Plans/Spikes |
| 4 | Legacy-Verzeichnisse werden nur gewarnt, nie migriert | `scripts/lib/consistency/spec_plan.py:222-280` (Check), `:251-252` (nur bei Seed `false`), `:261-279` (nur Specs), `:50-54` (`LEGACY_SPEC_DIRS`), `tests/test_spec_plan_migration.py:1,19-26,29-35` | Zeilennummern veraltet (Issue nannte `:258-301`), Substanz unverändert: WARNING, kein Move, „never auto-moved" gepinnt. Zusätzliche Lücken: nur bei Seed `false`, nur drei Spec-Verzeichnisse, **kein** `docs/superpowers/plans` | **reproduziert** (Substanz), Zeilen **veraltet** |
| 5 | Drei konkurrierende Plan-Ablagen | `agents/1-generic/planner.md:74-75`; real: `docs/plans/*.md`, `docs/superpowers/plans/*.md` (~29 Dateien), `knowledge/wiki/plans/*.md` (4 Dateien); `rules/1-generic/plan-ledger.md:76`; `agents/1-generic/documenter.md:81`; `config/project-config.schema.json:2664-2666` (`archive.target`-Default) | Planner nennt aktuell **zwei** Ziele (Knowledge-Wiki vs. `{{ARTIFACT_PLANS_DIR}}`) — „Projektwurzel" aus dem Issue ist veraltet. Dazu kommen Legacy-Korpus, Wiki-Plans und das hartcodierte Archiv-Default. Der Widerspruch reproduziert und ist breiter als im Issue | **teilweise** |

### Was am Code fehlt

- **Zwei Pfadquellen:** `spec-plan-workflow.paths.*` ist laut Code ein *deprecated alias* der
  `artifact-locations`-Matrix („the matrix value wins", `scripts/lib/config.py:3204-3219`),
  aber `SPEC_PLAN_SPECS_DIR`/`SPEC_PLAN_PLANS_DIR` werden weiterhin direkt aus dem Alias
  gelesen (`config.py:3320-3323`). Die Master-Rule nutzt den Alias, Agenten nutzen die Matrix
  (`ARTIFACT_PLANS_DIR`) → sie können unterschiedliche Pfade zeigen.
- **Kein Spec-Pfad im Prompt:** `ARTIFACT_SPECS_DIR` wird in `config.py:3136` erzeugt, aber von
  keinem Agenten-Template referenziert.
- **Unbedingte Regel-Verweise:** siehe Claim 1; bei deaktiviertem Workflow zeigt der Prompt auf
  eine Rule, die das Rule-Gate zurückhält.
- **Blinde Legacy-Erkennung:** der Check läuft nur bei Seed `false` (`spec_plan.py:251-252`),
  zählt nur Spec-Verzeichnisse (`:50-54`, `:261-279`), obwohl `.meta-config/project.yaml:63-65`
  auch `docs/superpowers/plans` als Legacy deklariert.
- **Doppelte Plan-Ablage:** Planner schreibt bei aktiver Knowledge Engine nach
  `knowledge/wiki/plans/<topic>.md` (`planner.md:74`) und sonst nach
  `{{ARTIFACT_PLANS_DIR}}/plan-…` (`:75`) — der Validator scannt kanonische **und** Legacy-
  Specs (`spec_plan.py:353` liest `paths.legacy`, `:363-365` scannt beide), aber
  `knowledge/wiki/plans` steht in keiner der beiden Listen.

## Ziel

1. **Eine Pfadquelle:** `ARTIFACT_{SPECS,PLANS,SPIKES}_DIR` aus der `artifact-locations`-Matrix
   sind die einzigen aufgelösten Pfade; `SPEC_PLAN_SPECS_DIR`/`SPEC_PLAN_PLANS_DIR` bleiben als
   reine, abwärtskompatible Aliase darauf erhalten.
2. **Pfade im Prompt:** `concept-specifier`, `concept-reviewer` und `planner` nennen die
   aufgelösten Ablageorte für Specs/Plans/Spikes als gerenderte Variablen (provider-agnostisch,
   ohne neue Always-on-Prosa).
3. **Keine dangling Verweise:** jede Referenz auf die Master-Rule in einem Agenten-Template ist
   an `SPEC_PLAN_WORKFLOW_ENABLED` gebunden oder selbsttragend (Inline-Template bleibt).
4. **Eine Plan-Ablage:** `planner` schreibt Pläne ausschließlich unter
   `{{ARTIFACT_PLANS_DIR}}`; bei aktiver Knowledge Engine nur zusätzlich Index-/Log-Eintrag,
   keine zweite Plan-Kopie.
5. **Legacy sichtbar:** vorhandene Legacy-Artefakte (Specs **und** Plans) erzeugen eine
   handlungsfähige Meldung mit Anzahl und kanonischem Pfad — WARNING bei deaktiviertem
   Workflow, INFO bei aktiviertem. Kein automatisches Verschieben.

## Nicht-Ziele

- Keine automatische Migration/Verschiebung von Dateien (bleibt gepinnt:
  `tests/test_spec_plan_migration.py:29-35`); ein Migrations-Command ist zurückgestellt (Q2).
- Keine Änderung an Seed-/Aspekt-Auflösung (`config/spec-plan-groups.yaml:8-13`,
  `scripts/lib/dod.py::resolve_spec_plan_bundle`) und keiner Pipeline-Stage.
- Keine Entfernung des Schema-Keys `spec-plan-workflow.paths` (Deprecation bleibt, Q1).
- Keine Migration bestehender `knowledge/wiki/plans/*.md`-Seiten.
- Keine Änderung an `archive.target`-Semantik (Q5).
- Keine neuen Platzhalter; keine neue Always-on-Prosa in `AGENTS.md` (#1514).
- Keine Implementierung durch diese Spec.

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

### IC-1: `scripts/lib/config.py::_build_dod_variables`

Signatur unverändert:
`def _build_dod_variables(variables: dict, config: dict, agent_meta_root: Path) -> dict`

- **Vorbedingung:** `_build_artifact_variables()` ist bereits gelaufen
  (`build_variables` Reihenfolge `config.py:3755` vor `:3764`).
- **Kontrakt:** `variables["SPEC_PLAN_SPECS_DIR"] == variables["ARTIFACT_SPECS_DIR"]` und
  `variables["SPEC_PLAN_PLANS_DIR"] == variables["ARTIFACT_PLANS_DIR"]`. Der Block
  `spec-plan-workflow.paths` wird nicht mehr direkt gelesen.
- **Unverändert:** `variables["SPEC_PLAN_WORKFLOW_ENABLED"]` aus
  `resolve_spec_plan_bundle(...)["template-conditional"]` (`config.py:3324-3328`).
- **Fehlerpfade:** keine; die Funktion ist total und wirft nicht.

### IC-2: Agenten-Templates (Dokument-Kontrakt)

Betroffene Dateien und Stellen:

- `agents/1-generic/concept-specifier.md` §3 (um `:38`)
- `agents/1-generic/concept-reviewer.md` §8 (`:96-99`)
- `agents/1-generic/planner.md` (`:28`, `:37`, §5 `:72-75`, `:100`, `:128`)
- `agents/1-generic/requirements.md:77`
- `agents/1-generic/ideation.md:48` (unbedingte Master-Rule-Nennung)

Kontrakt:

- Neue Pfadnennungen verwenden ausschließlich bereits registrierte Builtins:
  `{{ARTIFACT_SPECS_DIR}}`, `{{ARTIFACT_PLANS_DIR}}`, `{{ARTIFACT_SPIKES_DIR}}`
  (`scripts/lib/consistency/placeholders.py:200`, Fallback `scripts/lib/standalone.py:337-340`).
  **Kein** neuer Platzhalter, insbesondere **kein** `SPEC_PLAN_SPIKES_DIR`.
- Jede Master-Rule-Referenz in diesen Dateien steht in
  `{{#if SPEC_PLAN_WORKFLOW_ENABLED}}…{{/if}}` oder ist so umformuliert, dass sie ohne die Rule
  verständlich bleibt; die Inline-Templates (`concept-specifier.md:41-50`,
  `planner.md:41-66`, `concept-reviewer.md:102-107`) bleiben unverändert.
- Provider-agnostisch: keine `if provider == …`-Logik, keine plattformspezifische Anweisung.
- Fehlerpfade: keine Laufzeitfehler; ein fehlender Platzhalter wäre ein Sync-Fehler
  (Placeholder-Check), deshalb nur registrierte Namen.

### IC-3: `scripts/lib/consistency/spec_plan.py::check_spec_plan_locations`

Signatur unverändert:
`def check_spec_plan_locations(project_root: Path, config: dict | None = None, *, agent_meta_root: Path | None = None) -> list[Finding]`

- **Kandidaten:** `LEGACY_SPEC_DIRS` (bestehend, `:50-54`) plus neues
  `LEGACY_PLAN_DIRS: tuple[str, ...] = ("docs/superpowers/plans",)`. Rolle pro Kandidat
  (`spec`/`plan`) steuert die kanonische Vergleichs-Ablage.
- **Kanonisch:** `resolve_artifact_locations(config, agent_meta_root, project_root).classes[role].path`
  (`scripts/lib/artifact_locations.py:642`) — dieselbe Matrix wie die Prompts (IC-1/IC-2).
- **Severity:** `WARNING`, wenn `resolve_spec_plan_bundle(...)["consistency-noop"]` `false` ist
  (bestehendes Verhalten), sonst `INFO`. Check-ID bleibt `spec_plan_legacy_location`.
- **Message:** `"<n> <role> document(s) in '<legacy>'; canonical is '<canonical>'"`.
- **Suggestion:** verweist auf `artifact-locations.classes.<role>.path: <canonical>` (Matrix ist
  autoritativ) und darauf, dass Legacy-Ablagen nie automatisch übernommen werden; bei
  bewusster Beibehaltung auf `spec-plan-workflow.paths.legacy`.
- **Kein Fund:** wenn `legacy == canonical` oder `count == 0`.
- **Fail-soft (unverändert):** `config is None`, `agent_meta_root is None`, fehlender Block,
  nicht lesbares Verzeichnis → `[]`, keine Exception (`spec_plan.py:243-250,283-290`).
  Die Matrix-Auflösung läuft in `try/except ArtifactLocationsError → []` (der Schwester-Check
  macht dasselbe: `consistency/artifact_locations.py:443-446`; `resolve_artifact_locations`
  ruft `validate_preset`, das `ArtifactLocationsError` wirft, `artifact_locations.py:255-258`).
- **Nebenwirkungsfrei:** liest nur; verschiebt/löscht nie.

### IC-4: `scripts/lib/sync_pipeline.py::_report_spec_plan_locations`

Signatur unverändert:
`def _report_spec_plan_locations(agent_meta_root: Path, project_root: Path, config: dict, log: SyncLog) -> None`

- Pro Finding: `log.warn(...)` bei `WARNING`, `log.note(...)` bei `INFO`.
- Die kanonische Sichtbarkeitszeile (`sync_pipeline.py:1972`) wird aus
  `resolve_artifact_locations(config, agent_meta_root, project_root).classes[role].path`
  aufgelöst (dieselbe Matrix wie IC-3), **nicht** aus dem deprecated Alias
  `spec-plan-workflow.paths` (`:1971` liest heute `paths.get("specs") or "docs/specs"`;
  der Docstring `:1960-1966` behauptet fälschlich, das sei die einzige Deklaration).
  AC-12 deckt den Fall „nur Matrix, kein Alias" ab.
- **Fehlerpfade:** niemals den Sync brechen (bestehendes `try/except`, `:1974-1982`).

### IC-5: `planner`-Persistenz-Kontrakt

Genau ein Zielpfad: `{{ARTIFACT_PLANS_DIR}}/plan-<YYYY-MM-DD>-<topic>.md`.

- Bei aktiver Knowledge Engine (`knowledge-engine.enabled: true`) zusätzlich: Eintrag in
  `knowledge/wiki/index.md` und `knowledge/wiki/log.md`, der auf die geschriebene Datei
  verlinkt. **Keine** Plan-Seite unter `knowledge/wiki/plans/` durch den Planner.
- Kein zweiter Zielpfad in `planner.md`, `requirements.md` oder im Output-Contract.

## Datenfluss

```
.meta-config/project.yaml
  ├─ artifact-locations.classes.{specs,plans,spikes}.path   ← einzige Pfadquelle
  └─ spec-plan-workflow.paths.*                             ← deprecated Alias (Warnung, config.py:3204-3219)
        │
        ▼ resolve_artifact_locations()          artifact_locations.py:642
  ARTIFACT_{SPECS,PLANS,SPIKES}_DIR              config.py:3136
        │
        ▼ _build_dod_variables()                config.py:3298 (nach :3755)
  SPEC_PLAN_{SPECS,PLANS}_DIR (Alias) + SPEC_PLAN_WORKFLOW_ENABLED
        │  (Alias-Konsumenten: rules/1-generic/spec-plan-workflow.md:77, plan-ledger.md:76)
        │  (Agenten-Prompts nutzen ARTIFACT_{SPECS,PLANS,SPIKES}_DIR, nicht die Aliase)
        │
        ▼ substitute_placeholders()             substitution.py:96
  Agenten-Prompt concept-specifier / concept-reviewer / planner
        │
        ▼
  Spec/Plan-Datei unter dem aufgelösten Pfad

Legacy-Meldung:
  check_spec_plan_locations(project_root, config)          spec_plan.py:222
    → WARNING (Seed false) | INFO (Seed true) je Legacy-Kandidat (Specs+Plans)
    → sync_pipeline._report_spec_plan_locations()          :1957
    → consistency-check.py::run_checks()                   :296
    → Exit 0 bei INFO (report.py:75; --strict zählt nur WARNING, consistency-check.py:404)
```

## Optionen (bewertet)

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(a) Master-Rule immer ausliefern** | Referenz löst sich; eine Quelle | Widerspricht Opt-in (`rules/1-generic/spec-plan-workflow.md:4-6`); nur in einbettenden Presets (`default: {}`) ~5 KiB Always-on-Prosa; bei `rules-preset: lazy` (wie agent-meta, `.meta-config/project.yaml:17`) fuer Codex nur eine Pointer-Zeile → Codex-32-KiB-Cap (#1514, `tests/test_context_budgets.py:894,900-904`); in `lazy` nur Name+Beschreibung, der Agent muss die Rule trotzdem laden; löst Pfad-Sichtbarkeit nicht | **abgelehnt** |
| **(b) Pfade in Agenten-Prompts rendern** | Klein (~1 Zeile/Agent → ~100 B), provider-agnostisch, nutzt vorhandene `ARTIFACT_*`-Builtins, wirkt auch bei deaktiviertem Workflow, kein AGENTS.md-Zuwachs | Dupliziert Pfadwissen in Templates; nur korrekt mit D1 (sonst zwei Quellen); statisch pro Sync | **empfohlen** (mit D1) |
| **(c1) Actionable Notice erweitern (INFO bei aktivem Workflow, Plans einschließen)** | Klein; keine Datenbewegung; respektiert #1406-Grundentscheidung; macht Legacy im aktiven Workflow sichtbar; deckt `docs/superpowers/plans` | Ändert die exakte AC-1406.4-Erwartung (`== []` → INFO); zwei Meldungen pro Sync in agent-meta; verschiebt nichts | **empfohlen** (PR2) |
| **(c2) Migrations-Command (`sync.py --migrate-spec-plan`)** | Behebt Ursache; explizite Nutzeraktion, vereinbar mit „never auto-move" | Neue CLI-Oberfläche, Move-/Kollisions-/Containment-Semantik, Tests, Doku; Datenverlust-Risiko; L-Umfang; #1510-AC erlaubt ausdrücklich „oder notice" | **zurückgestellt** (Follow-up) |
| **(d) Planner: eine Location** | Beendet Doppelablage; Validator/Archiv/Ledger sehen Pläne wieder; testbar | Knowledge-Engine-Nutzer verlieren direkte Plan-Seiten (Mitigation: Index-/Log-Pointer); bestehende Wiki-Plans bleiben liegen | **empfohlen** |

**Empfehlung:** (b) + (d) + (c1), aufbauend auf D1 (Matrix als einzige Quelle). Kein (a), kein (c2) in diesem Slice.

## Entscheidungen (ADR-Kurzform)

| ID | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| **D1** | `spec-plan-workflow.paths` ist deprecated Alias; Matrix gewinnt (`config.py:3204-3219`), aber `SPEC_PLAN_*_DIR` liest den Alias (`:3322-3323`) | `SPEC_PLAN_*_DIR` werden nach `_build_artifact_variables` aus `ARTIFACT_*_DIR` zugewiesen; Matrix bleibt einzige Quelle | Master-Rule und Agenten zeigen denselben Pfad; Konsumenten mit nur `spec-plan-workflow.paths` müssen auf `artifact-locations` umziehen (Warnung existiert bereits); Test-Update in `test_spec_plan_enabled_render_paths.py`. Der Matrix-Default wird gerendert und bleibt projektseitig über `artifact-locations.classes.*.path` überschreibbar (Default → Render → Override) |
| **D2** | Kein Spec-Pfad in Agenten-Prompts | `{{ARTIFACT_SPECS_DIR}}` in `concept-specifier`/`concept-reviewer`, `{{ARTIFACT_PLANS_DIR}}` im `planner`, `{{ARTIFACT_SPIKES_DIR}}` im `explorer` (Spike-Writer ist `explorer.md:72,117`, der Planner hat keinen Spike-Pfad) | Wenige Bytes; keine neuen Platzhalter; #1514 unberührt |
| **D3** | Unbedingte Master-Rule-Verweise bei Seed `false` | Rule-Auslieferung bleibt seed-gated; Verweise in `{{#if SPEC_PLAN_WORKFLOW_ENABLED}}` binden; Orchestrator bleibt unverändert (`:33-65`) | Kein always-on-Zuwachs; Inline-Templates tragen den Workflow weiter |
| **D4** | Planner schreibt in zwei Ablagen (`:74-75`) | `ARTIFACT_PLANS_DIR` ist die einzige Plan-Ablage; KE erhält nur Index-/Log-Pointer | Validator sieht Pläne; Archiv/Ledger konsistent; Wiki-Plans bleiben als Bestand |
| **D5** | Legacy-Meldung blind bei aktivem Workflow und für Plans | Legacy-Check um Plans erweitern, kanonisch aus der Matrix, WARNING nur bei Seed `false`, sonst INFO | AC-1406.4 wird bewusst weiter gefasst (INFO statt 0 Findings); kein Move |

## Umsetzungs-Schnitt (PR-Split)

**PR 1 (M): Pfad-Wahrheit + Prompt-Rendering + bedingte Referenzen**
`scripts/lib/config.py` (D1), `agents/1-generic/concept-specifier.md` (D2/D3),
`agents/1-generic/concept-reviewer.md` (D2/D3), `agents/1-generic/planner.md` (D2/D3, Persist noch offen),
`tests/test_spec_plan_enabled_render_paths.py` (Update), `tests/test_spec_plan_path_rendering.py` (neu),
`docs/spec-plan-workflow-coverage.md` (Update) + Rebaseline-Fixtures.

**PR 2 (M): Eine Plan-Ablage + Legacy-Sichtbarkeit**
`agents/1-generic/planner.md` (D4), `agents/1-generic/requirements.md` (D4),
`scripts/lib/consistency/spec_plan.py` (D5), `scripts/lib/sync_pipeline.py` (IC-4),
`tests/test_spec_plan_locations.py` (Update), `docs/spec-plan-workflow-coverage.md` (Update) + Rebaseline-Fixtures.

Gesamt: **L (Bounded)**; jedes PR einzeln **M**.

## Acceptance Criteria (nummeriert, testbar)

Jedes AC nennt den Interface Contract, den es beobachtet (Pflicht: jedes AC mappt auf mindestens einen IC).

1. **AC-1 (IC-1, Pfad-Single-Source):** *Given* eine Consumer-Config mit
   `artifact-locations.classes.specs.path: consumer/specs` (analog `plans`; `spikes` nur ueber `ARTIFACT_SPIKES_DIR`, es gibt bewusst kein `SPEC_PLAN_SPIKES_DIR`),
   *when* `build_variables(config, agent_meta_root=REPO_ROOT, project_root=<tmp>)` läuft,
   *then* gilt `variables["SPEC_PLAN_SPECS_DIR"] == variables["ARTIFACT_SPECS_DIR"] == "consumer/specs"`
   (analog Plans) und `variables["SPEC_PLAN_WORKFLOW_ENABLED"]` ist unverändert korrekt.
2. **AC-2 (IC-1, Alias bleibt lesbar):** *Given* nur `spec-plan-workflow.paths.specs: docs/specs`
   (ohne Matrix-Override), *when* `build_variables` läuft, *then* sind `ARTIFACT_SPECS_DIR` und
   `SPEC_PLAN_SPECS_DIR` gleich `docs/specs`; ein abweichender Alias erzeugt weiterhin die
   Deprecation-Warnung (`config.py:3215-3219`, emittiert nur bei `active_set is not None`,
   `:3736-3739`; der Test ruft `build_variables(..., active_set=frozenset())`) und ueberschreibt
   die Matrix nicht.
3. **AC-3 (IC-2, Consumer-Simulation Specs):** *Given* `agent_meta_root=REPO_ROOT` und
   `project_root=<tmp_path>` (verschiedene Baeume, Muster `test_spec_plan_locations.py:164-176`)
   und die Matrix setzt `specs: consumer/specs`, *when*
   `agents/1-generic/concept-specifier.md` mit den Variablen gerendert wird, *then* enthält der
   gerenderte Text `consumer/specs`; die Zeile, die `ARTIFACT_SPECS_DIR` substituiert,
   enthaelt **nicht** `docs/specs` (kein Framework-Wurzelpfad, kein absoluter Pfad).
4. **AC-4 (IC-2, Consumer-Simulation Plans/Spikes):** *Given* dieselbe Consumer-Config mit
   `plans: consumer/plans`, `spikes: consumer/spikes`, *when* `planner.md` gerendert wird,
   *then* enthaelt `planner.md` `consumer/plans` und `explorer.md` `consumer/spikes`;
   `concept-reviewer.md` enthaelt `consumer/specs`.
5. **AC-5 (IC-2, keine dangling Referenz):** *Given* `SPEC_PLAN_WORKFLOW_ENABLED=false`,
   *when* die Conditional-Bloecke gestrippt werden (`strip_inactive_conditional_blocks`),
   *then* enthaelt keines der gerenderten Templates `concept-specifier`, `concept-reviewer`,
   `planner`, `ideation`, `requirements` den Regex ``Master-Rule `spec-plan-workflow`(?![-\w])``
   (kein Trailing-Space-String, real folgen Komma oder `)`); bei `true` ist er in jeder der
   fuenf Dateien vorhanden. `orchestrator.md` bleibt byte-gleich.
6. **AC-6 (IC-5, Planner eine Location):** *Given* `planner.md` (Quelle und gerendert),
   *when* die Persistenz-Abschnitte geprueft werden, *then* (a) die `**Persisted to:**`-Zeile
   enthaelt exakt einen Pfad `{{ARTIFACT_PLANS_DIR}}/plan-<YYYY-MM-DD>-<topic>.md`, (b) das
   Write-Bullet enthaelt exakt ein Ziel, (c) `knowledge/wiki/plans/` erscheint nur in genau
   einem markierten Satz als Bestand/Nicht-Ziel (Soll-Anzahl 1, regex-gepinnt) und nie in
   einem Write-Kontext.
7. **AC-7 (IC-5, Requirements):** *Given* `requirements.md`, *when* die Plan-Referenz gelesen
   wird, *then* nennt sie nur `{{ARTIFACT_PLANS_DIR}}/plan-…` (kein `knowledge/wiki/plans`-Alternativpfad).
8. **AC-8 (IC-3, Legacy-Notice Specs+Plans, Seed false):** *Given* Seed `false` und je eine
   `.md` in `docs/superpowers/specs` und `docs/superpowers/plans`, *when*
   `check_spec_plan_locations` läuft, *then* gibt es genau zwei `WARNING`-Findings mit
   `check == "spec_plan_legacy_location"`, korrekter Anzahl und kanonischem Pfad aus der Matrix.
9. **AC-9 (IC-3, Legacy-Notice bei aktivem Workflow):** *Given* Seed `true` und dieselben
   Legacy-Dateien, *when* der Check läuft, *then* sind alle Findings `INFO` (kein `WARNING`,
   kein `ERROR`); damit liefern `print_report` (`report.py:75`) und `--strict`
   (`consistency-check.py:404`) Exit 0.
10. **AC-10 (IC-3, kein Auto-Move gepinnt):** *Given* Legacy-Dateien, *when* Check und Sync
    laufen, *then* existieren alle Dateien unverändert weiter
    (`tests/test_spec_plan_migration.py:29-35` bleibt unverändert grün).
11. **AC-11 (IC-3, Fail-soft/Idempotenz):** *Given* `config=None`, fehlender `agent_meta_root`,
    nicht lesbares Verzeichnis, ungueltiges Matrix-Preset (`ArtifactLocationsError`) oder
    `legacy == canonical`, *when* der Check laeuft, *then* ist das Ergebnis `[]` ohne Exception.
12. **AC-12 (IC-4, Sync-Kanal):** *Given* ein Fake-`SyncLog`, *when*
    `_report_spec_plan_locations` mit WARNING- bzw. INFO-Findings läuft, *then* geht WARNING
    über `log.warn` und INFO über `log.note`; die kanonische Sichtbarkeitszeile erscheint
    in beiden Fällen; ein werfender Check bricht den Sync nicht.
13. **AC-13 (Rebaseline):** *Given* die Template-Änderungen, *when* `scripts/rebaseline.py`
    läuft, *then* sind die AC-01-Fixtures (`tests/fixtures/ac01-baseline/hashes.json` u. a.)
    regeneriert (nicht hand-editiert) und `python3 scripts/rebaseline.py --check-only` ist clean.
14. **AC-14 (32-KiB-Cap):** *Given* eine Default-Config, *when* der Codex-Kontext gemessen
    wird, *then* ist `AGENTS.md` unverändert (keine neue Always-on-Prosa) und
    `tests/test_context_budgets.py` grün.
15. **AC-15 (Doku/Regression):** *Given* der Slice, *when* die defined Tests laufen, *then*
    sind `docs/spec-plan-workflow-coverage.md` um die neuen Mechanismus-Zeilen ergänzt
    (reale `file:symbol` + Tests) und `python3 scripts/sync.py --validate` sowie
    `tests/test_spec_plan_*.py`, `tests/test_rules_activation_gate.py`,
    `tests/test_frontmatter_parity.py` grün.

## Offene Fragen + Risiken

### Offene Fragen (jeweils mit Default)

| ID | Frage | Default |
|---|---|---|
| **Q1** | Wann wird `spec-plan-workflow.paths` aus dem Schema entfernt? | Nicht in diesem Slice; Deprecation bleibt, Entfernung nur mit Major-Bump (Breaking Change) |
| **Q2** | Migrations-Command (`--migrate-spec-plan`) statt/neben Notice? | Zurückgestellt; Notice reicht für #1510; Follow-up-Issue, falls gewünscht |
| **Q3** | INFO oder WARNING bei aktivem Workflow? | INFO (bewahrt AC-1406.4-Intention: kein Warn-Rauschen in agent-meta) |
| **Q4** | Bestehende `knowledge/wiki/plans/*.md` migrieren? | Nein (kein Auto-Move); Planner schreibt dort nicht mehr neu |
| **Q5** | `archive.target`-Default ist literales `docs/plans/archive` (`schema:2664-2666`), auch bei custom Plans-Pfad | Keine Code-Änderung: `documenter.md:81`/`plan-ledger.md:76` nutzen bereits `ARTIFACT_PLANS_DIR`/`SPEC_PLAN_PLANS_DIR`; Schema-Literal dokumentiert nur das Default-Layout |
| **Q6** | Master-Rule-Spec-Template listet `## Problem / Ziel / Nicht-Ziele` kombiniert, der Validator verlangt aber getrennte `## Problem`, `## Ziel`, `## Nicht-Ziele` (`spec_plan.py:31-35`) | Getrennte Headings schreiben (wie bestehende Specs); Template-Text in der Master-Rule ist ein separater Doku-Fix |
| **Q7** | Scaffold kann bei divergierendem Alias zusätzlich das Default-Verzeichnis anlegen (`artifact_scaffold.py:73-98` parallel zu `:115-132`) | Follow-up; dieser Slice ändert kein Scaffold-Verhalten |

### Risiken

- **R1 (Rebaseline-Konflikt):** Template-Änderungen bewegen die AC-01-Pins. Vor dem Rebaseline auf aktuellen `main` rebasen (Muster aus `docs/specs/2026-12-06-specpath-and-digest-spec.md` AC-1425.7), nie Hashes von Hand editieren.
- **R2 (Überdehnen von #1406):** AC-1406.4 erwartete `[]` bei Seed `true`. Die Änderung auf INFO ist eine bewusste Erweiterung, kein Rückbau der Warnungen; im ADR dokumentiert und durch AC-9 abgesichert.
- **R3 (Alias-Verhalten):** Konsumenten, die nur `spec-plan-workflow.paths` setzen, sehen künftig den Matrix-Wert. Das entspricht der bestehenden Warnung („matrix value wins"), ist aber beobachtbar; Minderung: Doku + Warnung.
- **R4 (Doppelte Pfadnennungen):** gerenderte Pfade können veralten, wenn ein Projekt die Config zur Laufzeit ändert; Pfade sind statisch pro Sync (wie alle Templates).
- **R5 (INFO-Rauschen):** agent-meta zeigt nach dem Fix 2 INFO-Zeilen pro Sync (Specs+Plans). Akzeptiert; bei Bedarf über `scan`/Legacy-Liste steuerbar.
- **R6 (Planner-KE-Umstellung):** Nutzer mit aktiven Wiki-Planseiten verlieren den direkten Planner-Schreibpfad. Minderung: Index-/Log-Pointer + Bestand bleibt lesbar.

## Trace-Anker

- `spec-id: SPEC-spec-plan-paths-2026-12-09`
- Issue #1510. Verwandt: #1406, #1425, #1314, #1514.
- Plan muss `**Spec:** docs/specs/2026-12-09-spec-plan-paths-1510-spec.md` und diesen `spec-id` referenzieren.
