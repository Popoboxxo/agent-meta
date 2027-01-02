# Quality Pipelines

> **Zweck:** Anleitung und Referenz zu Pipelines: Pflichtfelder, Overrides, Bearbeitung in Framework und Projekt.
> **Stand:** 2027-01-01. **Quellen (gelesen):** `scripts/lib/pipelines.py` (`PIPELINE_MODES`, `apply_overrides`,
> `check_pipeline_config`, `pipeline_config_notices`), `scripts/admin-server.py` (`PipelineService`, `ReflectionService`,
> `RoleDefaultsEditor.save_checked`), `scripts/lib/config.py` (`_build_pipeline_variables`), `docs/ui/admin-ui.html` (`viewPipelines`).
> **Nicht abgedeckt:** Rendering der Pipeline-Blöcke und Provider-Notation (siehe Abschnitte unten).

## Konzept

Quality Pipelines sind vordefinierte Multi-Agent-Ketten die wiederkehrende Workflows
standardisieren. Statt jeden Workflow im Orchestrator hart zu codieren, werden sie
zentral in `config/role-defaults.yaml` definiert und provider-optimiert injiziert.

## Stage-Modi

| Modus | Beschreibung | Beispiel |
|-------|-------------|----------|
| `sequential` | Ein Agent nach dem anderen | branch → implement → review |
| `parallel_group` | Mehrere Agenten parallel | verifier + test-manager |
| `fanout` | Gleicher Agent, verschiedene Tasks | 3× developer für Bug A, B, C |
| `loop` | Generator/Critic-Schleife | developer ↔ code-reviewer (max 3x) |
| `conditional` | Bedingte Ausführung | termination: leaf or recurse |
| `plan-driven` | Agent aus dem freigegebenen Plan, sonst `fallback_agent` | implement (feature-lifecycle) |
| `run_pipeline` | Startet eine andere benannte Pipeline als Stage | Unter-Pipeline einbinden |

Der Modus `agent_decision` ist nicht mehr wählbar. Ein unbekannter Modus wird nicht gerendert und beim Speichern abgewiesen.

## Pflichtfelder je Modus

Referenz. Jede Stage braucht `id`. Fehlt `mode`, gilt `sequential`. Geprüft wird der wirksame Stand (Framework plus Projekt-Override).

| Modus | Pflichtfelder |
|-------|---------------|
| `sequential` | `agent`, `task` |
| `fanout` | `agent`, dazu `task` oder `fanout_items` |
| `parallel_group` | `parallel_group` mit je Mitglied `agent` und `task`; `agent` und `task` an der Stage selbst sind freiwillig |
| `loop` | `agent`, `task`, dazu genau eine Schleifenquelle: `loop` oder `loop_ref` |
| `conditional` | `agent`, `task`, `condition` |
| `plan-driven` | `plan-driven.fallback_agent` |
| `run_pipeline` | `run_pipeline` (Name einer anderen Pipeline) |

### `loop` oder `loop_ref`: genau eines

- `loop` ist inline: `generator`, `critic`, optional `max_iterations`.
- `loop_ref` verweist per `id` auf ein Reflexionspaar (`reflection-pairs`).
- Beides zugleich ist ein Fehler (Speichern: HTTP 400).
- In einem Override entfällt das geerbte andere Feld, sobald ein Override das eine setzt.
- Ein verschachteltes `loop` ersetzt das geerbte `loop` als Ganzes. `loop: {max_iterations: 5}` ohne `generator` und `critic` ist fehlerhaft.
- Die Stages `review-req` und `review-quality` brauchen `loop_ref` auf ein Paar mit explizitem `max_iterations` (>= 1). Ihre Rundenzahl kommt aus dem Paar. Die Summe beider Stages ist durch `task-review.max-rounds` begrenzt (Standard 4).

## Overrides nach Stage-ID

Ein Projekt ändert eine Framework-Pipeline unter `quality-pipelines.overrides.<pipeline>`.

```yaml
quality-pipelines:
  overrides:
    feature-lifecycle:
      stages:
        implement:            # Stage-ID = Schlüssel
          requires_approval: true
          loop: null          # entfernt ein geerbtes Feld
```

- Das Mapping `stages` wird nach Stage-ID gelesen. Die ID kommt aus dem Schlüssel; nennt der Eintrag selbst eine `id`, gewinnt sie. Eine vom Schlüssel abweichende `id` wird gemeldet (`pipeline.id-mismatch`), außer der Override steht auf `enabled: false` oder eine eigene Pipeline ersetzt die Pipeline.
- Ein Eintrag mit einer unbekannten Stage-ID und vollständigen Pflichtfeldern legt eine neue Stage an. Ein unvollständiger Eintrag wird abgewiesen (`pipeline.incomplete-stage`).
- `null` an einer Stage entfernt das geerbte Feld.
- Auf Pipeline-Ebene ist `null` bei bekannten Schlüsseln (z. B. `description`, `on_error`, `max_depth`) ein ungültiger Typ. Pipeline-Felder entfernt man nicht per `null`.
- Einträge, die kein Mapping sind, werden ignoriert und gemeldet.
- `enabled: false` deaktiviert eine Framework-Pipeline.

### Listenform (`stages: [...]`)

Eine Liste ersetzt alle Stages. Sie braucht man für Umsortieren und Entfernen.

- Spätere Framework-Änderungen an dieser Pipeline kommen im Projekt nicht mehr an.
- Die Admin-UI zeigt dafür eine Warnung (englischer Text in der UI: "Stages are saved as a full list: later framework changes to this pipeline no longer arrive.").
- Ein vorhandenes Override in Listenform bleibt beim Speichern über die UI eine Liste.

## Neue und eigene Pipelines

Eine Pipeline, die es im Framework nicht gibt, gehört nach `quality-pipelines.custom-pipelines.<name>`. Sie wird vollständig geschrieben.

- Der Name folgt `^[a-z0-9][a-z0-9_-]*$`, weil er zum Dateinamen wird. Sonst: HTTP 400 beim Speichern; der Sync warnt (`pipeline.invalid-name`) und lässt nur diese Pipeline weg.
- `signal_keywords` dürfen nicht leer sein, keine Leerzeichen am Rand und keines der Zeichen `| ; < > { }`, Backtick oder Steuerzeichen enthalten. Sonst: HTTP 400 beim Speichern, Sync-Abbruch (`routing.invalid-entry`).
- Ein Override für eine nicht vorhandene Pipeline wird abgewiesen (`pipeline.stale-override`), außer `enabled: false` (dann nur ein Hinweis).
- Trägt eine eigene Pipeline den Namen einer Framework-Pipeline, ersetzt sie diese vollständig (Hinweis `pipeline.replaces-framework`).

## Zurücksetzen

- Admin-UI: „Reset“ je Pipeline entfernt `overrides.<name>`; danach gilt wieder der Framework-Stand. Eigene Pipelines löscht man statt sie zurückzusetzen.
- API: den Eintrag aus `quality-pipelines.overrides` entfernen und den Abschnitt über `PUT /api/config/project/section` (Abschnitt `quality-pipelines`) speichern.

## Bearbeiten: Projekt oder Framework

| Ziel | Ort | Wer darf schreiben |
|------|-----|--------------------|
| Projekt | `.meta-config/project.yaml`, Schlüssel `quality-pipelines` (`overrides`, `custom-pipelines`) | `super_admin` und `project_admin` |
| Framework | `config/role-defaults.yaml`, Schlüssel `quality_pipelines` | nur `super_admin` |

- Reflexionspaare liegen im Framework (`reflection_pairs`, nur `super_admin`). Im Projekt ändert man sie nur in YAML über `reflection-pairs.overrides.<id>`, nicht über die Admin-UI. Ein Override mit `enabled: false` blendet das Paar im Projekt aus.
- `project_admin` darf Projekt-Pipelines bearbeiten, aber nie `role-defaults.yaml`.

## Prüfung beim Speichern und im Sync

**Speichern** (Admin-UI und API): Befunde führen zu HTTP 400 mit der Liste `errors`; es wird nichts geschrieben. Blockiert wird nur, was neu ist oder an einem geänderten Eintrag hängt. Ein bereits gespeicherter Befund an einem unveränderten Eintrag blockiert nicht. Reflexionspaare prüft das Speichern der Framework-Config: jeder Eintrag ist ein Mapping, die `id` ist eindeutig, `max_iterations` ist eine Ganzzahl ab 1 (`reflection.invalid-type`, `.duplicate-id`, `.out-of-range`).

**Sync**: Befunde erscheinen als WARNING im Sync-Log; der Sync bricht deswegen noch nicht ab. Die eigenen Codes dieser Prüfung und „`loop` und `loop_ref` zugleich“ tragen den Zusatz „(tolerated for now, will become an error)“. Die übrigen `pipeline.invalid`-Befunde meldet der Sync als `quality-pipelines: Pipeline '<name>': …` ohne Zusatz und prüft sie nur gegen aktive Rollen und DoD-Flags. Eine Pipeline mit inaktiver Pflichtrolle erscheint als `active-set.pipeline-dropped`. Ab wann der Sync abbricht, steht nicht im Code.

Wichtige Befund-Codes:

| Code | Bedeutung |
|------|-----------|
| `pipeline.invalid-type` | Wert hat den falschen Typ |
| `pipeline.unknown-mode` | Unbekannter Modus |
| `pipeline.missing-field` | Pflichtfeld des Modus fehlt |
| `pipeline.incomplete-stage` | Neue Stage-ID mit unvollständigen Feldern |
| `pipeline.stale-override` | Override für eine Pipeline, die es im Framework nicht gibt |
| `pipeline.invalid` | Prüfung von `validate_pipelines()` (z. B. beide Schleifenquellen, unbekannte Rolle) |
| `pipeline.out-of-range` | Zahl unter 1 bei `max-rounds` oder `max_iterations` |
| `pipeline.invalid-name` | Pipeline-Name passt nicht zur Namensregel; der Sync lässt die Pipeline weg |
| `pipeline.invalid-signal` | Verbotenes Signalwort (nur Speichern; der Sync bricht mit `routing.invalid-entry` ab) |
| `pipeline.id-mismatch` | `id` im Stage-Override weicht vom Schlüssel ab |
| `pipeline.duplicate-id` | Stage-ID kommt in einer Pipeline mehrfach vor |

Hinweise ohne Blockade: `pipeline.disabled-unknown`, `pipeline.replaces-framework`, `pipeline.unknown-key`. Ein unbekannter Schlüssel, der einem bekannten ähnelt, ergibt den Hinweis `pipeline.unknown-key` mit dem vermuteten Namen. Er blockiert nicht. Andere eigene Schlüssel bleiben ohne Meldung erhalten.

**Löschen benutzter Einträge** ist HTTP 409 (`in_use`) und nennt die Nutzer: `run_pipeline`-Verweise, `loop_ref`-Stages und Overrides. Das gilt mit und ohne Hash.

## Verfügbare Pipelines (8)

Quelle: `quality_pipelines` in `config/role-defaults.yaml` (Stages dort maßgeblich).

| Pipeline | Stages | Zweck |
|----------|--------|-------|
| `feature-lifecycle` | branch → requirement → tests → implement (plan-driven) → verify → validate+document (parallel) → commit | Voller Feature-Lifecycle mit optionalem Plan-Input, REQ, TDD, Review, PR |
| `quick-fix` | root-cause → fix → commit | Schneller Bugfix ohne Review |
| `bugfix` | triage → root-cause → fix → review (Loop) → document | Bugfix mit Review-Loop; FANOUT-fähig für unabhängige Bugs |
| `concept-development` | research → concept (Loop, ideation) → handoff (requirements) | Vorfeld-/Designarbeit ohne Code |
| `concept-driven-dev` | explore → classify → specify → review (Loop, max 3) → approve → plan → implement → review-req/review-quality (Loops) → validate | Entwicklung gegen freigegebene Spec; classify/approve/plan an das spec-plan-Gate gebunden |
| `refactor` | analyze (senior-developer) → implement → review (Loop) → commit | Cross-cutting Refactoring |
| `docs-update` | update → commit | Reine Doku-Änderungen |
| `se-cascade` | l0-stakeholder → l1..l3 requirements/architecture (Loops) → l2-interface → termination → l3-component-requirements → implementation → validation (12 Stages) | Systems Engineering, siehe [SE-Kaskade](../se-cascade/se-workflow.md) |

Beispiel `feature-lifecycle` (Stages aus `config/role-defaults.yaml`): Die Stages `requirement`, `tests` und `verify` laufen nur bei den DoD-Flags `req-traceability` bzw. `tests-required`. `validate-and-document` ist eine `parallel_group`. Bei Fehlern greift `on_error: escalate_to_orchestrator`.

```mermaid
flowchart TD
    B["branch (git): Feature-Branch anlegen"]
    RQ["requirement (requirements): REQ-ID, nur bei req-traceability"]
    T1["tests (tester): TDD Red, nur bei tests-required"]
    I["implement (developer): plan-driven, Plan über plan_ref"]
    V["verify (tester): Tests grün, nur bei tests-required"]
    VA["validator: DoD-Check"]
    DO["documenter: CODEBASE_OVERVIEW aktualisieren"]
    C["commit (git): Commit und PR"]
    B --> RQ --> T1 --> I --> V
    V --> VA
    V --> DO
    VA --> C
    DO --> C
```

## Zentrale Konfiguration

### Base-Pipelines: `config/role-defaults.yaml`
```yaml
quality_pipelines:
  feature-lifecycle:
    description: "..."
    stages: [...]
```

### Projekt-Overrides: `.meta-config/project.yaml`
```yaml
quality-pipelines:
  overrides:
    feature-lifecycle:
      stages:
        implement:
          plan-driven:
            fallback_agent: senior-developer
  custom-pipelines:
    my-pipeline:
      stages: [...]
```

## Provider-optimierte Injektion

Jeder Provider bekommt angepasste Notation:

| Provider | Notation | Beispiel |
|----------|----------|----------|
| Opencode | `subagent()` Tool-Calls | `subagent(agent="developer", prompt="...")` |
| Claude | `background` Tool-Calls | `background(agent="developer", prompt="...")` |
| Gemini | `define_subagent` + `invoke_subagent` | `invoke_subagent("developer", "...")` |
| Continue | Sequentieller Text | `1. @developer ...` |

**Opencode-Dispatch-Semantik (#1344):** Der Orchestrator ist die primäre Session-Instanz; Stages werden als Subagenten über das einzige native Primitive `subagent(agent="<named role>")` dispatchet (`agent` ist der Pflicht-Parameter; `description`/`prompt` folgen der üblichen Subagent-Konvention). `task()` und `route_intent` sind auf Opencode keine eingebauten Tools und werden nicht emittiert. Rollennamen stammen aus den Routing-Daten in §3 des Orchestrators. Ist eine benannte Rolle im Runtime nicht verfügbar, eskaliert der Orchestrator fail-closed an `main_chat` — ein stiller Downgrade auf `general` ist untersagt. Die Notation ist datengetrieben in `config/delegation-syntax.yaml` und `config/provider-capabilities.yaml` hinterlegt; andere Provider bleiben unverändert.

## Approval Gates (Abnahme)

Jede Stage kann optional eine explizite Nutzer-Abnahme erzwingen, bevor sie startet:

```yaml
quality_pipelines:
  feature-lifecycle:
    approval_default: false   # Pipeline-weiter Default (optional)
    stages:
    - id: implement
      mode: plan-driven
      requires_approval: true # Override pro Stage (optional)
      ...
```

- **Stage-Ebene** (`requires_approval`) überschreibt **Pipeline-Ebene** (`approval_default`).
- Fehlen beide Felder → `false` (Default, abwärtskompatibel — keine bestehende Pipeline setzt sie).
- Gilt für jeden Stage-Modus, nicht nur `plan-driven` — z.B. auch vor `commit`.
- Rendering: eine `⏸`-Zeile vor dem normalen Stage-Block, provider-unabhängig (rein instruktiv, kein Runtime-Enforcement — wie bei `Execution mode`).

Beispiel für den Planner-Anwendungsfall (Plan muss vor Ausführung abgenommen werden), als Projekt-Override in `.meta-config/project.yaml`:
```yaml
quality-pipelines:
  overrides:
    feature-lifecycle:
      stages:
        implement:
          requires_approval: true
```

## Stage-Detail-Sichtbarkeit: Full-Inline vs. Lean-Reference

Der gerenderte Stage-Detail-Block (`_generate_pipeline_block`) erreicht Agenten auf zwei Wegen, je nach Orchestrator-Modus:

| Modus | Mechanismus | Wo | Token-Kosten |
|---|---|---|---|
| `strict`/`advisory` (dedizierter `orchestrator`-Subagent) | `{{PIPELINE_DETAIL_BLOCKS}}` — alle aktiven Pipelines voll inline | `agents/1-generic/orchestrator.md` | einmalig beim Subagent-Spawn, nicht immer-on |
| `main-chat` (kein Orchestrator-Subagent) | `{{PIPELINE_DETAILS_DIR}}` — ein Zeiger pro Sync, volle Details in separaten Dateien | `rules/1-generic/use-orchestrator.md` (immer geladen) | eine Zeile always-on, volle Details nur per `Read` bei Bedarf |

Für `main-chat` schreibt `sync_pipeline_detail_files()` (`scripts/lib/pipelines.py`) bei jedem Sync eine `<pipeline-name>.md`-Datei pro aktiver Pipeline nach `<PIPELINE_DETAILS_DIR>/` (Default: Geschwisterverzeichnis von `agents_dir`, z.B. `.claude/pipeline-details/`) — inklusive Stale-Cleanup über einen `.agent-meta-managed`-Index (gleiches Muster wie `mcp.py`/`external_tools.py`, siehe `scripts/lib/rule_index.py`). `main_chat` liest die passende Datei erst, wenn eine Pipeline tatsächlich gematcht wurde — die immer geladene `use-orchestrator.md` wächst dadurch nur um einen fixen Hinweis-Satz, unabhängig von der Anzahl der Pipelines.

## Voraussetzung für `plan-driven`-Stages: eigenständiges Plan-Dokument

Eine `plan-driven`-Stage (z.B. `feature-lifecycle` → `implement`) liest die Agent-Zuweisung aus
`payload.plan_ref` — das setzt ein **eigenständiges Plan-Dokument** voraus, kein Kapitel in
`docs/REQUIREMENTS.md` oder einem anderen Anforderungsdokument. Die Konvention (Quelle:
`agents/1-generic/planner.md` §4 „Persist"):

- Knowledge Engine aktiv: `knowledge/wiki/plans/<topic>.md` mit Frontmatter `type: Plan`
- Knowledge Engine inaktiv: `plan-<topic>.md` im Projekt-Root
- Pflicht-Frontmatter für `plan-driven`-Pipelines: `pipeline_stages:` (Mapping Stage-ID → Schrittnummer), z.B.:
  ```yaml
  pipeline_stages:
    implement: 3
  ```

Ohne dieses Dokument gibt es kein gültiges `plan_ref` — die Stage fällt auf `fallback_agent` zurück
(siehe `parse_plan_ref()`/`validate_plan_ref()` in `scripts/lib/pipelines.py`). Eingebettete
Umsetzungspläne (z.B. ein Plan-Kapitel in `REQUIREMENTS.md`) werden von der Pipeline nicht erkannt
und sind für `plan-driven`-Stages wirkungslos (Issue #677).

## SE-Kaskade als Pipeline

Die Systems-Engineering-Kaskade ist als `se-cascade` Pipeline definiert:
- L1 Requirements (Loop mit Critic)
- L2 Architecture (Loop mit Critic)
- Interface Synchronization
- Termination Decision
- Validation (Parallel Group)

## Eigene Pipelines definieren

1. Pipeline in `config/role-defaults.yaml` hinzufügen
2. Oder Projekt-spezifisch in `.meta-config/project.yaml` unter `custom-pipelines`
3. `sync.py` ausführen → Platzhalter werden generiert
4. Wird automatisch über `{{PIPELINE_DETAIL_BLOCKS}}` in `agents/1-generic/orchestrator.md` gerendert
   (aggregiert alle aktiven Pipelines) — für eine einzelne Pipeline gezielt: `{{PIPELINE_<NAME>_BLOCK}}`
