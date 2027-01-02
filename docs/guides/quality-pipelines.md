# Quality Pipelines

> **Zweck:** Anleitung und Referenz zu Pipelines: Pflichtfelder, Overrides, Bearbeitung in Framework und Projekt.
> **Stand:** 2027-01-02. **Quellen (gelesen):** `scripts/lib/pipelines.py` (`PIPELINE_MODES`, `apply_overrides`,
> `check_pipeline_config`, `pipeline_config_notices`, `lost_security_selections`, `plan_agents`, `resolve_selections_path`,
> `resolve_rating_path`), `scripts/lib/routing_selection.py` (`select_specialists`, `render_selections`, `cell_role`,
> `matrix_clamp_warnings`), `scripts/lib/routing_complexity.py` (`render_rating`), `scripts/lib/routing_manifest.py`
> (`resolve_routing_model`), `config/routing/manifest.yaml` (`selections.implement`, `complexity`),
> `scripts/admin-server.py` (`PipelineService`, `ReflectionService`, `RoleDefaultsEditor.save_checked`),
> `scripts/lib/config.py` (`_build_pipeline_variables`), `docs/ui/admin-ui.html` (`viewPipelines`).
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

## Auswahl und Nachbesserung an einer Stage

Zwei optionale Felder an einer Stage verweisen auf Spezialisten-Auswahlen aus `config/routing/manifest.yaml` oder aus `routing-extensions` (Details zu Regeln und Pfadgruppen: [Framework-Referenz](framework-reference.md), Abschnitt 7).

| Feld | Erlaubt bei | Wirkung |
|------|-------------|---------|
| `select: <auswahl>` | `sequential`, `loop`, `plan-driven`, `conditional` | Die Stage nutzt die benannte Auswahl. In `parallel_group`, `fanout` und `run_pipeline` ist das Feld ein Fehler (`pipeline.invalid-selection`). |
| `rework_from: <stage-id>` | nur `loop` | Nachbesserungen gehen an die Rolle, die in dieser Stage die betroffene Datei geändert hat; ist das unklar, an den `generator`. Ein `generator` aus einem `loop_ref`-Paar zählt ebenfalls, ist aber nur Rückfall. |

- Erlaubt sind `pick: all` (Auswahl `review`) und `pick: one` (Auswahl `implement`, Etappe 6b). `pick: one` wählt die erste passende Regel und fällt sonst auf die Matrix aus Größe und Komplexitätsklasse zurück; `matrix` und `fallback` stehen nur im Framework-Manifest (Regeln und Raster: [Framework-Referenz](framework-reference.md), Abschnitt 7).
- Die Stage-Rolle bleibt eingetragen und ist Rückfall: laufen die Spezialisten zuerst (bei `pick: all`), fasst die Stage-Rolle (bei `loop` der `critic`) zusammen und verantwortet das Gesamturteil; bei `pick: one` führt die gewählte Rolle die Stage statt `agent` aus. Ein inaktiver Spezialist entfernt keine Pipeline; die Stage-Rolle übernimmt seinen Teil.
- Der Renderer setzt hinter die Stage-Zeile „Auswahl: `review`“ (bzw. `Auswahl: implement`) und bei `rework_from` zusätzlich „Nachbesserung: Rolle aus `fix`“ — nur bei Providern, die `_selections.md` erhalten. `_selections.md` und `_rating.md` werden neben den Pipeline-Detaildateien erzeugt (auch ohne aktive Pipeline mit `select`, für direkte Aufträge) und über die Variablen `SELECTIONS_PATH` und `RATING_PATH` verwiesen. Die frühere eigene Reviewer-Zuordnungsdatei ist abgelöst; Regeln, Pfadgruppen und Skala stehen jetzt in `selections`, `path-groups` und `complexity` des Manifests.
- Für die Kontrolle gegen den echten Diff nutzt `code-reviewer` bei gesetzter Shell-Fähigkeit `scripts/select_specialists.py --base <ref>`; ohne Shell vergleicht er die geänderten Dateien selbst mit der Tabelle.

```yaml
# .meta-config/project.yaml — Felder an der Stage (Override)
quality-pipelines:
  overrides:
    bugfix:
      stages:
        review:
          select: review
          rework_from: fix
```

### Mischregeln bei Overrides

Ein Stage-Override wird flach über die Framework-Stage gemischt; danach gelten diese Regeln:

- **Andere Rolle, kein geerbtes `select`:** Weicht die wirksame Stage-Rolle vom Framework-Wert ab und nennt der Override kein `select`, entfällt das geerbte `select`. Verglichen wird bei `loop` nur der `critic`, sonst `agent`. Steht dort derselbe Wert, bleibt `select` erhalten.
- **`loop`/`loop_ref`:** Die aufgelösten Rollen zählen (auch über `loop_ref`-Paare). Wer eine andere Rolle einsetzt und die Auswahl behalten will, setzt `agent` und `select` gemeinsam.
- **Anderer Generator, kein geerbtes `rework_from`:** Weicht der aufgelöste `generator` ab und fehlt `rework_from` im Override, entfällt das geerbte `rework_from`.
- **`select: null` / `rework_from: null`:** `null` entfernt das geerbte Feld schon beim Mischen.
- **Listenform:** `stages: [...]` ersetzt alle Stages. Ein Override in Listenform erbt kein `select` und kein `rework_from`.
- **Verschachtelte Felder:** `loop`, `condition` und `plan-driven` werden als Ganzes ersetzt; `loop` und `loop_ref` schließen sich aus.

```yaml
# Andere Rolle ohne select: die geerbte Auswahl entfällt
quality-pipelines:
  overrides:
    bugfix:
      stages:
        review:
          agent: my-reviewer
```

### Umsetzung nach Größe und Komplexität (`select: implement`)

Etappe 6b (`SPEC-intent-routing-manifest` DECISION 9, IC-12, IC-13, IC-17) ergänzt die Auswahl `implement` im Manifest und hängt sie an die Umsetzungs-Stages:

| Pipeline | Stage | Stage-Rolle (Rückfall) | Verhalten |
|---|---|---|---|
| `bugfix` | `fix` | `developer` | `select: implement`; die Stage `root-cause` ergänzt ihren Auftrag um „betroffene Dateien nennen“ |
| `refactor` | `implement` | `developer` | `select: implement` |
| `concept-driven-dev` | `implement` | `developer` | `select: implement`; der Tier-Fließtext in Beschreibung und Auftrag entfällt |
| `feature-lifecycle` | `implement` | `developer` | `plan-driven`, `select: implement`; `allowed_agents` entfällt im Framework |

`quick-fix` bleibt ohne `select` bei `developer` (immer); `se-cascade`, `docs-update` und `concept-development` sind unverändert.

**Rolle aus dem Plan.** Bei jeder Stage mit `select: implement` gilt je Task (`**Agent:**` im Plan):

| Der Plan nennt | Es gilt |
|---|---|
| eine Entwickler-Stufe unter der Zelle | die Zelle, `via=matrix`; der Bericht nennt beide Rollen |
| eine Entwickler-Stufe gleich oder über der Zelle | der Plan, `via=plan` |
| einen Spezialisten der Auswahl, Klasse unter C3 | der Plan, `via=plan` |
| einen Spezialisten der Auswahl, Klasse C3, C4 oder mit dieser `base` | die Matrix, `via=matrix`; außer eine passende Projektregel nennt ihn auch dort (`via=rule:<id>`) |
| eine bekannte Rolle, die weder Entwickler-Stufe noch Mitglied der Auswahl ist (etwa `tester`, `documenter`, `git`) | bleibt wie geplant; der Task ist keine Umsetzung im Sinn der Matrix und braucht keine Bewertungszeile |
| eine unbekannte oder inaktive Rolle, `orchestrator` oder eine Rolle, die `allowed_agents` des Projekts ausschließt | die Auswahl (im Rahmen von `allowed_agents`), zuletzt `fallback_agent` |

`plan_agents(stage, active_roles)` liefert die Projektliste `plan-driven.allowed_agents`, sonst alle aktiven Rollen außer `orchestrator`; `validate_plan_ref` nutzt diese Liste. Der Renderer schreibt an einer Plan-Stage ohne `allowed_agents`: „Entwickler und Spezialisten nach Auswahl `implement`; andere aktive Rollen wie geplant; unbekannte oder `orchestrator` → Auswahl, sonst `<fallback>`“ (statt „Keine allowed_agents-Restriktion“). Setzt ein Projekt `allowed_agents`, schränkt es die Auswahl und die Rollen aus dem Plan ein. Bei `principal-developer` gilt zusätzlich die Bedingung aus §4 (freigegebenes Konzept oder zwei gescheiterte `senior-developer`-Läufe), sonst greift `fallback`.

**Nachbesserung (`rework_from`).** Die Regel aus 6a gilt unverändert: Nachbesserungen gehen an die Rolle, die die betroffene Datei geändert hat; ist das unklar, an den `generator`. `bugfix/review` → `rework_from: fix`, `refactor/review` → `rework_from: implement`, `concept-driven-dev/review-req` und `-review-quality` → `rework_from: implement`. Ein `generator` aus einem `loop_ref`-Paar zählt, ist aber nur Rückfall.

**Kosten je Zelle** (gegenüber der früheren Größentabelle bzw. festem `developer` in `bugfix` und `refactor`):

| Zelle | Gegen frühere Größentabelle | Gegen festen `developer` in Pipelines |
|---|---|---|
| S × C1, C2 | gleich (fast) | billiger |
| S × C3, C4 | teurer je Lauf (fast → powerful); spart meist den abgelehnten ersten Lauf | teurer |
| M × C1, C2 | gleich (balanced) | gleich |
| M × C3, C4 | teurer (balanced → powerful) | teurer |
| L × C1 | billiger (powerful → balanced) | gleich |
| L × C2–C4 | gleich (powerful) | teurer |
| XL × C1 | billiger (max → balanced) | gleich |
| XL × C2 | höchstens gleich teuer (max → powerful) | teurer |
| XL × C3, C4 | gleich (max) | teurer |
| S oder M mit F7 (Schnittstelle, Datenmodell, mehrere Teilsysteme) | früher als XL an `principal-developer` (max), künftig höchstens `senior-developer` (powerful), rein ergänzend `junior-developer` oder `developer`: höchstens gleich teuer | bei C3/C4 teurer, sonst wie die Zeilen oben |

`bugfix` und `refactor` nutzen ab jetzt nicht mehr immer `developer`: kleine Aufgaben werden günstiger, ab C3/C4 und ab L teurer. Auf Claude im Preset „Normal“ sind `powerful` und `max` dasselbe Modell; dort kostet `principal` nicht mehr als `senior`. Regeln, Raster, Bewertungszeile und Plan-Rollen im Detail: [Framework-Referenz](framework-reference.md), Abschnitt 7.

**Einstufung und Bewertungszeile.** Jede Umsetzung außer `quick-fix` beginnt mit der Zeile `rating: size=<S|M|L|XL>/<n|?> complexity=<Klasse> criterion=<id> evidence="<Beleg>" via=<matrix|rule:<id>|fallback|plan|stage> role=<Rolle>`. Der Orchestrator liest das Raster aus `_rating.md` (`RATING_PATH`; Datei neben `_selections.md`, Grenze 8.500 Bytes) und die Pfadgruppen aus `_selections.md`. Ohne Treffer gilt der Standard C2, ohne bekannte Größe M; Pfade aus `sensitive` oder `contract` heben auf mindestens C4. Siehe [Framework-Referenz](framework-reference.md), Abschnitt 7.

**Auswege (je Projekt):** `quality-pipelines.overrides.<pipeline>.stages.<id>.select: null` (die Stage fällt auf ihre feste Rolle zurück) oder die Entwickler-Stufen insgesamt abschalten (dann geht jede Umsetzung an `developer`). Insgesamt hilft ein Git-Revert.

### Kosten eines Reviews

- Gleichzeitig laufen höchstens `max-parallel-agents` Spezialisten (Standard 2, Obergrenze 5); weitere folgen in der nächsten Welle. Es wird keiner weggelassen. Zuerst laufen Rollen aus `security-critical-roles`, dann in Regelreihenfolge.
- Ab Runde 2 laufen: Spezialisten mit offenen Befunden, Rollen, deren Regel nach der Nachbesserung erstmals trifft, Sicherheitsrollen, deren Regel eine geänderte Datei trifft, und die Stage-Rolle.
- Das Framework löst höchstens fünf Spezialisten aus; jeder kostet einen eigenen Agentenlauf.
- **Beispiel `Form.tsx` mit allen Spezialisten:** drei Läufe in Runde 1 (`frontend-reviewer`, `ui-reviewer`, `code-reviewer`). Mit einer Nachbesserung und Runde 2 werden es fünf bis sieben. `security-auditor` kommt nur bei heiklen Pfaden und Dateien der Lieferkette dazu, also auch bei jedem Paket-Update; dann sind es vier in Runde 1 und sieben bis neun insgesamt, sofern die Nachbesserung wieder eine solche Datei trifft. Meldet `code-reviewer` fehlende Spezialisten (`MISSING_SPECIALISTS`), kommen einmalig diese und ein weiterer `code-reviewer`-Lauf hinzu; das zählt nicht als Review-Runde.
- Sind Spezialisten inaktiv, laufen sie nicht und die Stage-Rolle übernimmt; `_selections.md`, der Review-Bericht und der Sync nennen die Lücke.

### Auswege und Warnungen

**Einzelne Stage ohne Auswahl (je Projekt):**

```yaml
quality-pipelines:
  overrides:
    bugfix:
      stages:
        review:
          select: null
```

**Einzelne Regeln abschalten:** Framework-Regeln mit ihrer ID, Fragment-Regeln mit `<quelle>:<id>` (Quelle ist `extension`, `skill:<skill-id>` oder `plugin:<plugin-id>`). Unbekannte IDs sind ein Fehler (`routing.invalid-entry`); Regeln hinzufügen oder ersetzen kann ein Override nicht.

```yaml
routing-overrides:
  selections:
    review:
      disable-rules:
        - ui                                # Framework-Regel
        - extension:billing                 # Regel aus routing-extensions
        - skill:home-organization:home-org  # Regel aus einem Skill-Fragment
        - plugin:playwright:e2e             # Regel aus einem Plugin-Fragment
```

**Eigene Auswahl oder Regel im Projekt** (`routing-extensions`; eine neue Auswahl braucht `pick`):

```yaml
routing-extensions:
  schema: 1
  selections:
    review:                      # bestehende Auswahl: nur rules erlaubt
      rules:
        - id: billing
          paths: ["src/billing/**"]
          roles: [billing-expert]
    papers:                      # neue Auswahl
      pick: all
      rules:
        - id: x-docs
          paths: ["docs/**"]
          roles: [documenter]
```

**Pfadgruppen-Muster ergänzen:** Nur Muster an bestehende Gruppen anhängen (bestehende Namen: `sensitive`, `delivery`, `contract`), höchstens 10 je Fragment und Gruppe, zusammen höchstens 25 je Gruppe; neue Pfadgruppen sind in dieser Etappe nicht möglich.

```yaml
routing-extensions:
  schema: 1
  path-groups:
    sensitive:
      - "**/billing/keys/**"
```

**Warnungen im Sync:**

| Code | Schwere | Auslöser |
|------|---------|----------|
| `routing.security-role-inactive` | WARNING | Eine Auswahl nennt eine Sicherheitsrolle aus `security-critical-roles`, die im Projekt inaktiv ist, und eine aktive Pipeline nutzt diese Auswahl über `select`. Die Meldung nennt Auswahl, Rolle und nutzende Stages; die Stage-Rolle übernimmt. In diesem Repo sind alle fünf Review-Spezialisten inaktiv, deshalb warnt hier jeder Sync. |
| `routing.security-rule-disabled` | WARNING | Ein Projekt schaltet per `disable-rules` eine Regel ab, die eine Sicherheitsrolle nennt, oder eine Framework-Stage verliert eine solche Auswahl in der wirksamen Pipeline (`select: null`, andere Rolle, Listenform, eigene Pipeline als Ersatz). Das Abschalten bleibt erlaubt. Ist die Sicherheitsrolle inaktiv, gilt stattdessen `routing.security-role-inactive`. |
| `routing.selection-size` | WARNING | Eine Auswahl mit `pick: all` nennt nach dem Zusammenführen mehr als acht verschiedene aktive Rollen. |
| `routing.budget` | WARNING | Die erzeugte `_selections.md` ist größer als 6.000 Bytes oder `_rating.md` größer als 8.500 Bytes; es wird nichts gekürzt. |
| `routing.matrix-clamped` | WARNING | Eine Rolle der Matrix `implement` hat eine `size_class`, und die aktive `model_range`-Klammer senkt ihre Stufe unter die Rollenstufe; die Meldung nennt Rolle und beide Werte (`lowers <role> from <tier> to <clamped>`). Im Auslieferungsstand fehlt sie; Rollen mit `tier-overrides` werden übersprungen. |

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

**Sync**: Befunde erscheinen als WARNING im Sync-Log; der Sync bricht deswegen noch nicht ab. Ausnahme: Auswahlfehler (`pipeline.invalid-selection`: unbekannte Auswahl, `select` in verbotenem Modus, `rework_from` außerhalb von `loop` oder auf fehlende/eigene Stage) brechen den Sync sofort ohne Übergangsfrist ab. Die eigenen Codes dieser Prüfung und „`loop` und `loop_ref` zugleich“ tragen den Zusatz „(tolerated for now, will become an error)“. Die übrigen `pipeline.invalid`-Befunde meldet der Sync als `quality-pipelines: Pipeline '<name>': …` ohne Zusatz und prüft sie nur gegen aktive Rollen und DoD-Flags. Eine Pipeline mit inaktiver Pflichtrolle erscheint als `active-set.pipeline-dropped`. Ab wann der Sync abbricht, steht nicht im Code.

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
| `pipeline.invalid-selection` | `select` in einem Modus, der es nicht erlaubt, unbekannte Auswahl, oder `rework_from` außerhalb von `loop`, auf die eigene oder eine fehlende Stage; bricht den Sync ohne Übergangsfrist ab |

Hinweise ohne Blockade: `pipeline.disabled-unknown`, `pipeline.replaces-framework`, `pipeline.unknown-key`. Ein unbekannter Schlüssel, der einem bekannten ähnelt, ergibt den Hinweis `pipeline.unknown-key` mit dem vermuteten Namen. Er blockiert nicht. Andere eigene Schlüssel bleiben ohne Meldung erhalten.

**Löschen benutzter Einträge** ist HTTP 409 (`in_use`) und nennt die Nutzer: `run_pipeline`-Verweise, `loop_ref`-Stages und Overrides. Das gilt mit und ohne Hash.

## Verfügbare Pipelines (8)

Quelle: `quality_pipelines` in `config/role-defaults.yaml` (Stages dort maßgeblich).

| Pipeline | Stages | Zweck |
|----------|--------|-------|
| `feature-lifecycle` | branch → requirement → tests → implement (plan-driven) → verify → validate+document (parallel) → commit | Voller Feature-Lifecycle mit optionalem Plan-Input, REQ, TDD, Implementierung, PR; ohne Review-Stage |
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
