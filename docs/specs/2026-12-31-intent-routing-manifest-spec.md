# Intent-Routing-Manifest: Design und Spec

> Status: APPROVED (2026-12-31, Freigabe: User)
> Offener Review-Punkt: Formales Review-APPROVED fehlt; K1–K5 wurden nach der letzten Review-Runde eingearbeitet und nicht erneut geprüft.
> spec-id: SPEC-intent-routing-manifest
> Datum: 2026-12-31 · Revision 14 (Teil von Stufe 7 im heutigen Format vorgezogen: Trigger, Beispiele und Pipeline-Signale; die akzeptierte Doppelung bugfix/quick-fix entfällt; nach der Freigabe, nicht erneut reviewt. Revision 13: Prüftabelle in IC-16 um Name, Signalwort und Stage-ID ergänzt, #1866, #1867, #1863, #1864; nach der Freigabe, nicht erneut reviewt. Revision 12: Rolle aus dem Plan hebt nur an, Gegenbeispiele gelten je Kriterium; K1–K5 nach letzter Review-Runde eingearbeitet, nicht erneut reviewt) · Basis: `main @ e37c8a12` · Klasse: **XL / Architectural** (Schema, öffentliche Config-Schnittstelle, mehrere Subsysteme)
> Vorarbeit: `docs/analysis/2026-12-30-intent-routing-analysis.md` · Vorgänger: `docs/specs/2026-11-20-intent-routing-spec.md` (Abgrenzung in Abschnitt „Ablösung früherer Routing-Dokumente“)
> Kein Plan und kein Code vor der Freigabe durch den Nutzer.

## Problem / Ziel / Nicht-Ziele

### Kurzfassung

Eine Datei, `config/routing/manifest.yaml`, beantwortet künftig zwei Fragen:

1. **Wer ist für eine Anfrage zuständig?** Trigger, Abgrenzung und Vorrang je Rolle. Das LLM entscheidet anhand der daraus erzeugten Tabelle.
2. **Welche Spezialisten braucht eine Aufgabe?** Regeln aus Pfaden und Fachgebiet wählen Reviewer und Fachentwickler; eine Matrix aus Größe und Komplexität wählt die Entwickler-Stufe. Ein Raster aus Ja/Nein-Fragen sagt dem LLM, wie es beides bestimmt; Projekte können Skala und Matrix anpassen. Pipelines verweisen auf diese Regeln, statt nur eine feste Rolle zu nennen; für direkte Aufträge gilt dieselbe Tabelle.

Skills, Plugins und Projekte liefern eigene Fragmente im selben Format. Ein Resolver führt alles zusammen und prüft es. Darauf bauen die volle Verwaltung in der Admin-UI und eine Simulation auf, mit der sich das Routing kostenlos per Regel und auf Wunsch mit echten Agenten testen lässt. Zuerst wird repariert, was heute kaputt ist: Korrekturen aus der Admin-UI kommen nicht im Orchestrator an.

### Problem

| # | Befund | Beleg |
|---|---|---|
| P1 | Korrekturen sind wirkungslos. `routing-overrides` nimmt `triggers`, `priority`, `addressability`, `intents`, `orchestrator_only`, `direct_dispatch` und `pipelines.*.signal_keywords` an, ändert damit aber keine generierte Datei. Es wirken nur `size_class` (und nur mit `model_range`), `format` und `detail-file`. | Probe-Sync; der Generator lädt nur Framework-Rollen (`scripts/lib/delegation_table.py:354-357`), der einzige Produktionsaufrufer übergibt `role_defs` nicht (`scripts/lib/agents.py:358-370`) |
| P2 | Fehler bleiben still. Unbekannte und inaktive Rollen sowie unbekannte Pipelines werden kommentarlos ignoriert, obwohl das Schema „fail closed“ verspricht. | `config/project-config.schema.json:3604` |
| P3 | Der Orchestrator sieht Vorrang und Abgrenzung nicht. `priority` steht nur in `routing-details.md`; ein Feld „nicht zuständig für“ existiert nicht. | `scripts/lib/intent_routing.py:205-221`, `scripts/lib/agents.py:447-460` |
| P4 | Projektrollen, externe Skills und Plugins können kein Routing beisteuern. `project-roles.<r>.routing` wird angenommen und ignoriert. | Schema `:5548-5549`; Probe-Sync |
| P5 | Dieselbe Angabe hat mehrere Orte und Namen: `routing_patterns.keywords` gegen `routing-overrides…triggers`; `quality-pipelines.overrides` (wirkt) gegen `routing-overrides.pipelines` (wirkt nicht); `routing.roles` gegen `routing-overrides.roles` für `size_class`. | `scripts/lib/model_resolution.py:979-982` |
| P6 | `config/routing/intents.yaml` hat keinen Leser und widerspricht den Rollenangaben (Beispiel: `docs` = S, `documenter` = M). | `config/routing/intents.yaml:29-31`, `config/role-defaults.yaml:486-487` |
| P7 | Überschneidungen werden nur bei exakter Gleichheit, nur als INFO, nur im normalen Sync und nur für Framework-Rollen gemeldet. | `scripts/lib/consistency/active_set_refs.py:473-499` |
| P8 | Das Template verweist auf `routing.rules` und `name_index`, die im Standardformat nicht gerendert werden. Die Kurzzeichen der Zeilen sind nirgends erklärt. | `agents/1-generic/orchestrator.md:124,170,499` |
| P9 | Die Admin-UI zeigt beim Tippen den gespeicherten statt des bearbeiteten Stands, lässt Pipelines weg und sagt nicht, dass ein Sync fehlt. Ihr „Probelauf“ ist `sync.py --validate` und prüft nicht auf veraltete Dateien. | `scripts/admin-server.py:3353-3355,2550-2557`, `docs/ui/admin-ui.html:9776-9777` |
| P10 | Die Zuordnung von Dateien zu Reviewern (`config/routing/reviewers.yaml`) liest niemand außer Tests. Keine Pipeline nutzt `frontend-`, `ui-`, `backend-`, `database-reviewer` oder `security-auditor`. Die Sicherheitszeile lässt `tsx`, `jsx`, `vue` und `svelte` aus. | `config/routing/reviewers.yaml:6-22`, `config/role-defaults.yaml:2783-3058` |
| P11 | Pipelines nennen feste Rollen. `bugfix` und `refactor` lassen immer `developer` arbeiten; `refactoring-specialist` kommt nicht vor. Die Zuordnung Größe → Entwickler steht dreimal, einmal davon nur als Fließtext. Nachbesserungen gehen an `developer`, auch wenn eine andere Rolle implementiert hat. | `config/role-defaults.yaml:2893-2905,2986-2990,3024-3035`, `agents/1-generic/orchestrator.md:41-47,188-193` |
| P12 | Größe und Komplexität entscheiden heute an verstreuten Stellen über die Entwickler-Stufe, teils widersprüchlich (`developer` bis 3 Dateien gegen M bis 8). Ein Auth-Fix in zwei Dateien geht an `junior-developer`, der ihn ablehnen muss: ein verlorener Lauf. | `agents/1-generic/orchestrator.md:46,157-161,190-193`, `junior-developer.md:36-43`, `senior-developer.md:105-110` |
| P13 | Der Pipeline-Editor ist unvollständig und beschädigt beim Speichern Daten: Er schreibt `loop: {}` in jede Stage mit `loop_ref`; danach meldet der Validator „defines both“. Projekte können Pipelines in der UI gar nicht bearbeiten. | `docs/ui/admin-ui.html:5681-5682,5408-5415`, `scripts/lib/pipelines.py:499-506`, `scripts/admin-server.py:313-357,6261-6276` |
| P14 | Tests belegen das Routing nicht. Die Dry-Run-Engine benutzt eine eigene, fest eingetragene Keyword-Liste. Daneben gibt es zwei Eval-Kataloge mit verschiedenen Formaten. Ein Testlauf mit LLM kennt nur ein richtiges Ziel, keine Dateien und keine Gegenbeispiele. | `tests/orchestration/dry_run/engine.py:210`, `tests/routing-llm-eval/`, `scripts/run_role_routing_eval.py:215-251` |

Zu P9 passt der Arbeitsstand dieses Repos: `.claude/agents/orchestrator.md:230` nennt für `developer` noch den Trigger `Refactoring`, die Quelle (`config/role-defaults.yaml:40-44`) nicht mehr.

### Ziel

1. Ein Format und ein Resolver für alle Routing-Angaben. Jeder Wert hat genau einen Eigentümer.
2. Jeder angenommene Schlüssel wirkt oder erzeugt eine Meldung mit Pfad.
3. Projekte, Skills und Plugins erweitern das Routing, ohne Framework-Dateien zu ändern.
4. Rollen können sagen, wofür sie nicht zuständig sind und wohin stattdessen.
5. Kollisionen werden gemessen und dürfen nicht still zunehmen.
6. Korrekturen sind in der Admin-UI von Eingabe bis Wirkung nachvollziehbar; das ganze Routing lässt sich dort verwalten.
7. Review- und Umsetzungs-Stages können Rollen nach Dateien, Fachgebiet, Größe und Komplexität bekommen. Fehlt ein Spezialist, übernimmt sichtbar die Stage-Rolle.
8. Routing ist testbar: per Regel kostenlos in der CI, mit echten Agenten nur auf ausdrücklichen Start.
9. Pipelines bleiben in UI und YAML vollständig bearbeitbar. Kein Speichern verliert oder verändert ein Feld, das der Nutzer nicht angefasst hat.

### Festgelegte Nutzerentscheidungen

1. Eine deklarative Quelle plus Lint. Tabellen werden daraus generiert. Über Anfragen (Intents) entscheidet das LLM, kein Matcher im Code.
2. Plugins, Erweiterungen, externe Skills und Projektrollen liefern je ein eigenes Fragment mit festem, versioniertem Schema. `sync.py` führt zusammen und prüft.
3. `config/routing/intents.yaml` geht im Manifest auf und wird gelöscht.
4. Das Manifest ist eine eigene Datei unter `config/routing/`.
5. Der wirkungslose Schalter „Auto-sync on save“ wird entfernt. Stattdessen erscheint ein Sync-Hinweis.
6. Es gibt keine kostenpflichtige LLM-Messung als Teil einer Stufe.
7. Die Reviewer-Zuordnung wird direkt sauber aufgebaut, mit den Pipelines vereint und generisch auch für spezielle Entwickleraufgaben nutzbar.
8. Die Admin-UI bekommt eine volle Verwaltung des Routings.
9. Es gibt ein Simulationskonzept, mit dem sich das Routing mit anderen Agenten semantisch testen lässt.
10. Die Zuständigkeitstabelle für zwölf typische Anfragen (Stufe 7) gilt wie vorgeschlagen.
11. Ein Skript darf die Prüferauswahl kontrollieren, aber nur anhand von Dateien. Über Text entscheidet weiter das LLM.
12. `feature-lifecycle` bleibt ohne Review-Stage. „Editierung und Wartung der Pipelines etc. muss weiter gewährleistet werden und Hand in Hand gehen!“
13. `security-auditor` läuft in Reviews nur bei heiklen Pfaden mit.
14. Die Entwickler-Stufe folgt aus Größe **und** Komplexität: „Beides ist wichtig“, geprüft in Kombination mit den Klammer-Funktionen. `quick-fix` bleibt ausgenommen.
15. Die semantische Simulation läuft über die Harness, auf Abruf und nach Kostenschätzung.
16. Die Matrix gilt wie vorgeschlagen: „Gerne so übernehmen, prüfe ob das so sinnvoll ist und lasse die Möglichkeit offen, dies anzupassen, bspw. durch mehr Komplexitätsklassen usw. Und wir müssen das halt echt LLM bewerzbar machen!“ Gelesen als **bewertbar**: Ein LLM soll Größe und Komplexität verlässlich und wiederholbar einstufen können (IC-17).
17. `security-auditor` prüft zusätzlich CI-, Docker-, Paket- und Lock-Dateien.
18. „Klammer-Funktionen“ meint die Modell-Klammer: `model_range`, `tier_override` und die geplanten Grenzen `min_tier`/`max_tier`.
19. Der Fehler im Pipeline-Editor (`loop: {}`) wird vorab in einem eigenen kleinen PR behoben.

Entscheidungen 6 und 9 vertragen sich so: Der semantische Test ist ein Werkzeug, das der Nutzer selbst startet. Er läuft nie in der CI und ist nie Bedingung für eine Stufe.

### Nicht Teil (YAGNI)

- Kein Matcher für Anfragen, kein Embedding, kein `route_intent`-Tool.
- **Keine Plattform-Fragmente.** Entscheidung 2 nennt sie nicht, und es gibt keinen bekannten Bedarf. Dateien unter `agents/2-platform/` überschreiben Templates bestehender Rollen; deren Routing steht im Manifest.
- Keine Beispiele in Beiträgen von Plugins und `routing-extensions`. Inline erscheint nur das erste Beispiel der Rolle.
- Kein automatisches Auslagern von `not_for` bei Größenüberschreitung. Es gibt eine Warnung.
- Keine Pflicht-Intents für alle Rollen. Das Vokabular bleibt informativ.
- Keine Auswahl für Entwurfsrollen (`api-specialist`, `database-engineer`, `data-engineer`). Beim Entwurf stehen die Dateien noch nicht fest, und die Größentabelle in §4 regelt die Konzept-Agenten schon. Sie lässt sich später allein durch Daten ergänzen: eine Auswahl im Manifest und ein `select` an der Stage.
- Kein Ausschlussfeld für Pfade („alles außer …“).
- Keine zweite Komplexitätsskala, keine Punktwerte, keine Gewichte und kein Schätz-Agent. `effort-estimator` liefert Zeit und Zuversicht, keine Komplexität.
- Keine eigenen Größenklassen. S/M/L/XL steuern auch den Prozess; anpassbar bleiben ihre Grenzen (DECISION 11).
- Keine Prüfung der Einstufung per Skript zur Laufzeit. Das Skript prüft sie in Tests und Simulation.
- Keine Änderung an Modellwahl, `model_range` oder `tier_override`. Das Modell je Komplexität bleibt Sache der Complexity-Spec.
- Keine Review-Stage in `feature-lifecycle`.
- Kein neuer Pipeline-Modus und kein grafischer Pipeline-Designer. Eine Auswahl ist ein Feld an einer vorhandenen Stage.
- Keine eigene Obergrenze für parallele Spezialisten. Es gilt das vorhandene `max-parallel-agents`.
- Kein Anlegen neuer Rollen und kein Bearbeiten von Skill- oder Plugin-Fragmenten in der Routing-Ansicht. Die Fragmente liegen in geprüften Registern; die Ansicht zeigt sie mit Fundort.
- Kein Adversary-Durchgang und kein Merge-Score aus dem Reviewer-Konzept (`docs/concepts/planned/review-agent-fleet.md`).
- Keine direkte Anbindung an eine LLM-API und kein LLM als Bewerter der Simulation.
- Keine neuen Direkt-Dispatch-Rollen per Override. Projekte können nur Rollen schalten, für die der Eigentümer Operation und Bedingung liefert.
- Kein Einlesen von Routing-Dateien aus geklonten Fremd-Repos (`external/`). Fragmente stehen nur in den geprüften Registern dieses Repos oder im Projekt.
- Keine neuen Pipelines durch Plugins oder Skills. Eigene Pipelines bleiben bei `quality-pipelines.custom-pipelines`.
- Keine providerabhängigen Trigger, keine bedingten Fragmente, keine Vererbung, keine Muster in Triggern.
- Agent-Tabelle der Entry-Dateien, Standalone-Orchestrator und Hermes-Export bekommen keine neuen Inhalte. Hermes-Export und -Plugin werden nur an den neuen Feldnamen angepasst.
- Die Wrapper-Erzeugung prüft `approved` weiterhin nicht (`scripts/lib/skills.py:150-160` gegen Docstring `:674-676`). Eigenes Issue; für das Routing gilt die Prüfung aus IC-3.
- Keine Rechteänderung: siehe Risiko R5.

## Architekturentscheidungen

### DECISION 1: Ablageort

```
DECISION
context: Wo liegen die Routing-Angaben des Frameworks?
choice: Eigene Datei config/routing/manifest.yaml (Nutzerentscheidung). Sie enthält intents,
  roles, selections, path-groups und complexity.
alternatives:
  Im Rollenregister bei der Rolle: verworfen. Kein Überblick in einer Datei mit über 3.000 Zeilen,
    und Regeln für Dateien und Größen hätten dort keinen natürlichen Platz.
  Eine Datei je Rolle: verworfen, rund 100 Dateien und kein Überblick.
consequences: Eine Datei zum Öffnen, Prüfen und Bearbeiten. Eine neue Keyword-Rolle braucht einen
  zweiten Eintrag; ein Lint meldet fehlende.
```

**Welches Feld wo steht.** Jedes Feld hat genau einen Ort:

| Ort | Felder | Grund |
|---|---|---|
| `config/routing/manifest.yaml` → `roles.<r>` | `triggers`, `examples`, `not_for`, `priority`, `intents` | Wofür die Rolle zuständig ist |
| `config/routing/manifest.yaml` → `complexity` | Klassen, Reihenfolge, Kriterien, Beispiele, Standard (IC-17) | Ersetzt die verstreuten Kriterien für Entwickler |
| `config/routing/manifest.yaml` → `selections`, `path-groups` | Regeln für Spezialisten, Matrix, Pfadgruppen (IC-12) | Ersetzt `reviewers.yaml` und die Entwicklerspalte der Größentabellen; die Konzept-Agenten je Größe bleiben im Template |
| `config/role-defaults.yaml` → `roles.<r>.routing` | `addressability`, `name_only_reason`, `orchestrator_only`, `size_class`, `direct_dispatch*`, `parallel` | Rechte, Aktivierung und Modellwahl lesen sie dort (`runtime_gate.py:149-236`, `active_set.py:224`, `model_resolution.py:967-986`). Ein Umzug würde Dispatch-Rechte gefährden, ohne dem Routing zu nützen |

Der Validator lehnt ein Feld am falschen Ort ab. In Projekt-Overrides stehen weiterhin alle Felder einer Rolle beisammen. „Modell“ meint im Folgenden das zusammengeführte Ergebnis aller Quellen.

### DECISION 2: Ergänzen und Ersetzen sind getrennt

```
DECISION
context: Fremde Beiträge sollen Rollen erweitern, aber nicht umlenken können.
choice: Drei Arten: Eigentümer (vollständig), Beitrag (nur Trigger ergänzen), Projekt-Override (ersetzen).
alternatives:
  Allgemeiner Deep-Merge: verworfen, jedes Plugin könnte jede Rolle verändern.
  Nur Ersetzen: verworfen, Projekte müssten ganze Listen kopieren, die bei Updates veralten.
consequences: Beiträge können sich nicht gegenseitig überschreiben. Ein ergänzter Trigger kann
  trotzdem Anfragen anziehen; dafür gibt es die Schutzregel in IC-7.
```

### DECISION 3: `not_for` als Paar

```
DECISION
context: „Nicht zuständig“ braucht oft ein Ziel, und verschiedene Fälle haben verschiedene Ziele.
choice: not_for ist eine Liste aus {when, delegate_to}; delegate_to ist optional.
alternatives:
  Getrennte Felder not_for[] und delegate_to: verworfen, Zuordnung geht bei zwei Fällen verloren.
  handoff.target_roles mitnutzen: verworfen, beschreibt Übergabe von Ergebnissen, nicht Zuständigkeit.
consequences: Eine Abgrenzung ist je Fall lesbar. Sie gilt nicht als pauschale Auflösung aller
  Kollisionen zwischen zwei Rollen (DECISION 5).
```

### DECISION 4: Verletzungen brechen ab, Kollisionen nicht

```
DECISION
context: Defekte Fragmente und mehrdeutige Trigger sind verschiedene Fehlerarten.
choice: Schema-, Rechte-, Referenz- und Schutzfehler beenden den Sync vor dem ersten Schreiben.
  Kollisionen sind Lint-Befunde. Ungültige Werte in bestehenden routing-overrides bekommen eine
  Übergangsfrist, weil UI und Schema sie bisher angenommen haben. Ausnahme: Verweise einer
  Projektskala auf geänderte Framework-Klassen oder -Kriterien warnen nur (routing.scale-drift,
  IC-17), weil sonst ein Framework-Update den Sync angepasster Projekte abbräche.
alternatives:
  Defektes Fragment überspringen und warnen: verworfen, das ist der heutige stille Ausfall.
  Kollisionen immer blockieren: verworfen, der Bestand hat geschätzt rund 80 davon.
consequences: Eine angenommene Angabe wirkt oder wird gemeldet. Der Bestand blockiert niemanden.
```

### DECISION 5: Kollisionen werden je Trigger-Paar aufgelöst

```
DECISION
context: priority gilt für eine ganze Rolle, not_for für ein Rollenpaar. Beides würde auch
  Kollisionen verstecken, die niemand geprüft hat.
choice: Ein Paar gilt nur mit eigenem, geprüftem Eintrag als gelöst.
alternatives:
  Unterschiedliche priority oder ein not_for löst alles: verworfen, eine Priorität 51 würde
    alle heutigen und künftigen Kollisionen der Rolle abschalten.
  priority oder not_for senkt den Schweregrad: verworfen, gleiche Lücke in schwächerer Form.
consequences: Etwas mehr Pflege je Paar. Neue Kollisionen fallen immer auf.
```

### DECISION 6: Eine Auswahl ist ein Feld an der Stage

```
DECISION
context: Reviewer sollen nach Dateien und Fachgebiet gewählt werden, Entwickler zusätzlich nach
  Größe und Komplexität, in Pipelines und bei direkten Aufträgen.
choice: Benannte Auswahlen im Manifest; eine Stage verweist mit select: <name> darauf. Die Rolle
  der Stage bleibt eingetragen und ist zugleich Rückfall.
alternatives:
  Neuer Pipeline-Modus „review-fleet“: verworfen, löst nur Reviews und verdoppelt loop.
  Regeln direkt an jeder Stage: verworfen, dieselbe Tabelle stünde in vier Pipelines.
  reviewers.yaml anschließen und Entwickler getrennt lösen: verworfen, zwei Mechanismen.
consequences: Aktivierungsfilter und Rückfall der Pipelines bleiben, wie sie sind. Ein fehlender
  Spezialist kann keine Pipeline ausfallen lassen.
```

### DECISION 7: Dieselbe Regel-Auswertung für UI, Simulation und Test

```
DECISION
context: Eine Dateiliste lässt sich eindeutig auswerten, ein Anfragetext nicht.
choice: Eine reine Funktion wertet Auswahlregeln aus. UI, Simulation und Tests nutzen sie. Zur
  Laufzeit ruft sie nur code-reviewer auf, zur Kontrolle der Prüfer anhand der geänderten Dateien
  (Nutzerentscheidung 11).
alternatives:
  Auswertung in JavaScript für die UI und in Python für Tests: verworfen, zwei Wahrheiten.
  Skript auch für die Entwicklerwahl: verworfen, geht über Nutzerentscheidung 11 hinaus.
consequences: Die erzeugte Tabelle bleibt in jedem Fall der Weg für alle Provider. Anfragen
  werden nirgends im Code entschieden.
```

### DECISION 8: Ein Szenario-Katalog

```
DECISION
context: Es gibt zwei Eval-Kataloge, eine Dry-Run-Keyword-Liste und einen Runner.
choice: Den Rollen-Katalog erweitern, den Pipeline-Katalog darin aufgehen lassen, den Runner
  um Prüfen, Export und Auswertung ergänzen.
alternatives:
  Neuer Katalog für die Simulation: verworfen, wäre der dritte.
  Beide Kataloge behalten: verworfen, verschiedene Formate für dieselbe Frage.
consequences: Ein Format für Framework und Projekte. Zwei Skripte und zwei Dateien entfallen.
```

### DECISION 9: Größe mal Komplexität wählt die Entwickler-Stufe

```
DECISION
context: Größe allein schickt einen Auth-Fix zum Junior und ein mechanisches Umbenennen zum Senior.
choice: Eine vollständige Matrix aus S/M/L/XL und den Komplexitätsklassen des Manifests (im
  Framework C1-C4). Jede Zelle nennt eine Rolle.
alternatives:
  Nur die Klammer model_range: verworfen, sie liest die feste size_class der Rolle, nicht die
    Aufgabe, und wählt ein Modell, keine Rolle.
  Größe wählt die Rolle, Komplexität hebt nur das Modell (Stand O9): verworfen. Der Junior lehnt
    heikle Aufgaben laut eigenem Vertrag ab, egal auf welchem Modell.
  Geordnete Einzelregeln statt Matrix: verworfen, Lücken und Überdeckungen wären schwer zu sehen.
consequences: Eine Quelle statt dreier Tabellen. Kleine heikle Aufgaben werden teurer, große
  mechanische billiger. Die Güte hängt an der Einstufung durch das LLM.
```

**Verhältnis zu O9 der Complexity-Spec.** Am 15.12. war entschieden: „S/M/L/XL → Prozess/Rolle, C1–C4 → Modell“ (`docs/concepts/2026-12-15-complexity-tier-routing-concept.md:614`). Nutzerentscheidung 14 ändert davon genau einen Punkt: Die **Entwicklerrolle** folgt künftig aus beiden Achsen. Der Prozess hängt weiter nur an der Größe samt F7, das Modell weiter an der Complexity-Spec. Empfehlung: O9 so ergänzen. Ohne diese Ergänzung ließe sich Entscheidung 14 nicht umsetzen. Stufe 6b trägt alle Änderungen dort ein:

| Stelle der Complexity-Spec | Änderung |
|---|---|
| O9 (Konzept `:614`) und Z1 | C1–C4 steuert zusätzlich zum Modell die Entwicklerrolle. Größe bleibt die Prozessachse |
| IC-5, Schritt 1 (Signaltabelle) | Pfadsignale kommen aus `path-groups`, Kriterien aus `complexity.levels.<C>.criteria`; `api*` wird durch `contract` ersetzt |
| IC-5, Schritt 3 | `complexity_reason` erlaubt weiter eine niedrigere Stufe, aber nie unter die Pfaduntergrenze C4 |
| IC-1, `complexity.default_level` | zieht um. Der Standard steht als `complexity.default` im Manifest (weiter C2), im Projekt als `routing-overrides.complexity.default`. O5 bleibt inhaltlich: Projekte können ihn einstellen |
| IC-1, IC-2, IC-5: feste Liste C1–C4 (`levels`-Muster `^C[1-4]$`, `COMPLEXITY_LEVELS`, Enum von `payload.complexity`) | bleibt, meint aber die **Basisklassen**. Jede weitere Klasse zählt für die Modellwahl als ihre `base`. In `payload.complexity` steht die Basisklasse, in `complexity_reason` die eigene Klasse mit Kriterium. Ein Test vergleicht die Liste mit den Klassen des Manifests ohne `base` |

### DECISION 10: Pipelines werden vollständig, aber teils in Rohform bearbeitet

```
DECISION
context: Der Editor kennt rund ein Dutzend Pipeline-Felder nicht. select käme als weiteres hinzu.
choice: Formular für häufige Felder, dazu je Pipeline ein geprüftes JSON-Feld für alles. Eine
  gemeinsame Prüfung vor jedem Schreiben, für Framework und Projekt.
alternatives:
  Formular für jedes Feld: verworfen, viel Code für selten geänderte Felder.
  Nur Rohform: verworfen, nimmt vorhandene Bedienung weg.
consequences: Jedes Feld ist bearbeitbar, auch künftige. Rohform verlangt etwas Vorwissen.
```

### DECISION 11: Die Skala ist Teil der Daten, die Größe nicht

```
DECISION
context: Projekte sollen Matrix und Klassen anpassen können, ohne das Framework zu kopieren oder
  nach einem Update unbemerkt auf altem Stand zu bleiben.
choice: Klassen, Reihenfolge, Kriterien und Standard stehen im Manifest; Code und JSON-Schema
  kennen keine Klassennamen. Eine Projektklasse nennt ihren Platz (after) und eine base. Von ihr
  erbt sie alle Zellen. Abweichende Zellen nennen den Wert, den sie ersetzen (replaces).
alternatives:
  Projekt ersetzt die ganze Matrix: verworfen, kopiert 16 Zellen, die bei Updates veralten.
  Nur Zellen ändern, keine Klassen: verworfen, der Nutzer will ausdrücklich mehr Klassen.
  Größenklassen ebenso erweiterbar: verworfen. S/M/L/XL bestimmen auch Spec, Plan und Freigabe
    (spec-plan-workflow.md:31-34), und Code kennt genau diese vier (config.py:226). Eine fünfte
    Größe bräuchte einen eigenen Prozessweg.
consequences: Projekte schreiben nur ihre Abweichung. Wer feinere Größen will, kann nur die
  Grenzen verschieben (orchestrator.delegation.task-sizes); das verschiebt auch den Prozess.
```

### DECISION 12: Einstufung über Ja/Nein-Fragen und eine feste Zeile

```
DECISION
context: „Schwierig“ oder „üblich“ beurteilt jedes Modell anders.
choice: Je Klasse beobachtbare Ja/Nein-Kriterien mit IDs, ausgewertet von der höchsten zur
  niedrigsten Klasse; ein Treffer genügt. Das Ergebnis steht in einer festen Zeile mit Kriterium
  und Beleg. Das volle Raster liegt in einer eigenen Datei _rating.md.
alternatives:
  Kurze Umschreibung je Klasse im Orchestrator: verworfen, spart eine Datei, ist aber der
    heutige, nicht wiederholbare Zustand.
  Punktwerte: verworfen, täuschen Genauigkeit vor und verlangen Gewichte ohne Grundlage.
  Eigener Bewertungs-Agent: verworfen, ein Lauf mehr je Aufgabe. Belege liefern vorhandene Rollen.
consequences: Eine Einstufung ist nachvollziehbar und in Teilen per Skript prüfbar. Ob sie
  verlässlich ist, zeigt erst ein semantischer Lauf (IC-15).
``` 

Die Entscheidungen werden in Stufe 2 als ADR abgelegt (nächste freie Nummer unter `docs/adr/`; 0015 ist durch die Complexity-Spec belegt).

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

### IC-1: Komponenten

| Komponente | Verantwortung | Warum eigenständig |
|---|---|---|
| `scripts/lib/routing_manifest.py` (neu) | Einträge prüfen, Fragmente einsammeln, Modell bilden, Trigger vergleichen | Einziger Ort für Merge- und Prüfregeln; heute sind sie auf Generator, Admin-Server und Lint verteilt |
| `scripts/lib/consistency/routing_collisions.py` (neu) | Kollisionen im Modell finden, Ratchet anwenden | Lint-Befunde haben andere Schweregrade und Aufrufer als der Resolver |
| `scripts/lib/routing_selection.py` (neu, Stufe 6a) | Auswahlregeln, Matrix und Rückfall auswerten; Bewertungszeile lesen und prüfen; `_selections.md` und `_rating.md` erzeugen | Reine Funktion mit vier Nutzern (UI, Simulation, Tests, Kontrollskript); der Resolver kennt keine konkreten Dateien |
| `scripts/run_role_routing_eval.py` (erweitert, Stufen 5 und 9) | Szenarien prüfen, exportieren, ausführen, auswerten | Bestehender Runner statt eines zweiten |
| Vorhandene Renderer (`agents.py`, `intent_routing.py`, `delegation_table.py`, `pipelines.py`) | Modell darstellen | Bleiben |
| `scripts/lib/admin_routing.py` (neu, Stufe 8) | Alle Routing-Endpunkte der Admin-UI | `admin-server.py` soll nicht weiter wachsen (#1273). Bis Stufe 8 bleiben `RoutingService` und `SyncExecutor` dort; `RoutingService` verliert schon in 1a seine Merge-Logik |

### IC-2: Resolver

```python
# scripts/lib/routing_manifest.py
@dataclass(frozen=True)
class RoutingModel:
    roles: Mapping[str, Mapping[str, Any]]  # role -> role_info mit effektivem "routing"
    targets: tuple[str, ...]                # sortierte Dispatch-Ziele ohne orchestrator
    selections: Mapping[str, Mapping[str, Any]]  # Auswahlen inklusive Fragmentregeln, ab Stufe 6a
    path_groups: Mapping[str, tuple[str, ...]]   # heikle Pfade usw. (IC-12), ab Stufe 6a
    complexity: Mapping[str, Any]           # wirksame Skala mit Raster (IC-17), ab Stufe 6b
    sources: Mapping[str, str]              # "e2e-tester.triggers" -> "framework, plugin:playwright"
    violations: tuple[str, ...]             # "<code>: <quelle>: <pfad>: <meldung>", sortiert
    warnings: tuple[str, ...]               # "<code>: <quelle>: <pfad>: <meldung>", sortiert
    notes: tuple[str, ...]                  # INFO-Zeilen, sortiert
    detail_file: bool = True                # routing-overrides.detail-file, Standard bei ungültigem Wert

def resolve_routing_model(
    agent_meta_root: Path, project_root: Path, config: Mapping[str, Any], active_set: ActiveSet,
) -> RoutingModel: ...

def validate_routing_entry(
    entry: object, *, path: str, kind: str, known_targets: frozenset[str], intents: frozenset[str],
) -> list[str]: ...   # kind: "framework" | "skill" | "project-role" | "contribution" | "override"

def match_triggers(left: str, right: str) -> str | None: ...   # "exact" | "token" | "substring"
```

- Der Resolver wirft nicht. Er sammelt Verletzungen und lässt fehlerhafte Einträge weg.
- Der Sync (`build_variables`) bildet das Modell einmal und bricht bei Verletzungen mit `SyncError` ab. Die Meldung listet alle Verletzungen. Der Abbruch erfolgt vor dem ersten Schreiben.
- `--validate` meldet dieselben Verletzungen als ERROR. Die Admin-UI zeigt sie an, damit man sie dort beheben kann.
- `get_routing_rules` (`delegation_table.py:298-310`) tauscht den heute ungenutzten Parameter `role_defs` gegen `model: RoutingModel | None = None`. Ohne Modell bleibt das heutige Verhalten (nur Framework-Rollen); so laufen Tests und Szenario-Asserts weiter. Ein statischer Test stellt sicher, dass jeder Aufruf unter `scripts/` das Modell übergibt.
- Ebenfalls auf das Modell umgestellt: `build_routing_tool_definition` und dessen beide Aufrufe (`config.py:6417-6439`), `render_routing_detail` (`intent_routing.py:166-189`), `build_direct_dispatch_section` (`:128-159`).
- **`get_active_agents_data` bleibt unverändert auf Framework-Daten** (`delegation_table.py:125-195`). Es speist die Agent-Tabelle der Entry-Dateien (`context.py:3273-3274`). Projekt- und Skill-Rollen dort aufzunehmen, würde `AGENTS.md` vergrößern; für Codex bleiben nur 703 Bytes bis zur harten Grenze von 32.768 Bytes (`tests/test_context_budgets.py:1385-1390`). Folge: Overrides von `addressability` ändern den Routing-Block, nicht die Agent-Tabelle.
- `_role_size_class` (`model_resolution.py:967-986`) wird nur intern geändert; `resolve_model` und `_resolve_model_raw` behalten ihre Signatur (ADR 0010, P5). `routing-overrides` gewinnt künftig vor dem Altschlüssel `routing` (Stufe 2); `project-roles.<r>.routing.size_class` kommt in Stufe 3 dazu.
- `merge_project_role_defaults` (`role_config.py:133-164`) wird in Stufe 3 für Framework- und Projektrollen genutzt, inklusive Kollisionsfehler.

### IC-3: Quellen, Fundorte und Rechte

| Art | Quelle | Fundort | Lädt mit | Aktiv wenn |
|---|---|---|---|---|
| Eigentümer | Framework-Rolle | `config/routing/manifest.yaml` → `roles.<r>`; Rechte- und Modellfelder in `config/role-defaults.yaml` → `roles.<r>.routing` (DECISION 1) | `load_routing_manifest` (neu, in `routing_manifest.py`) und `load_roles_config` | Rolle in `ActiveSet.roles` |
| Eigentümer | Projektrolle | `.meta-config/project.yaml` → `project-roles.<r>.routing` | effektive Projekt-Config | Rolle in `ActiveSet.roles` |
| Eigentümer | Externer Skill | `config/skills-registry.yaml` → `skills.<id>.routing` | `load_external_skills_config` | `_skill_is_active` und `approved: true` |
| Beitrag | Plugin | `config/plugin-catalog.yaml` → `plugins.<id>.routing` | `load_plugin_catalog` | Plugin aktiv |
| Beitrag | Projekt-Erweiterung | `.meta-config/project.yaml` → `routing-extensions` | effektive Projekt-Config | immer |
| Override | Projekt | `.meta-config/project.yaml` → `routing-overrides.roles` | effektive Projekt-Config | immer |

- **Lader:** `load_routing_manifest(agent_meta_root)` ist der einzige Lader der Datei. Eine fehlende oder unlesbare Datei ist ein Fehler, kein leeres Modell. `load_roles_config` bleibt unverändert.
- **Vollständigkeit:** Jede Framework-Rolle mit `addressability: keyword` braucht einen Eintrag im Manifest, jeder Eintrag eine Rolle im Rollenregister. Die Ableitung von `addressability` aus vorhandenen Triggern (`delegation_table.py:79-94`) entfällt für Framework-Rollen; der Wert muss dort ausdrücklich stehen.
- **Extension-Dateien** (`<prefix>-<rolle>-ext.md`) sind Freitext und werden erst zur Laufzeit gelesen. Sie tragen kein Routing. Wer eine Rolle per Extension erweitert, schreibt die Trigger in `routing-extensions`.
- **2-platform-Rollen** haben kein eigenes Fragment. Ihr Eintrag steht im Manifest.
- **Projekt-Overlay des Plugin-Katalogs:** `routing` ist nur für Plugin-IDs erlaubt, die im Framework-Katalog fehlen. Für bekannte Plugins ist `routing-overrides` der Weg. Verstoß: `PLUGIN_OVERRIDE_FORBIDDEN`. Die Prüfung liegt in `validate_catalog_overrides(overrides, *, source, framework_ids)`, weil Sync (`registry_query.py:95-111`) und Admin-Schreibprüfung (`admin-server.py:8249-8271`) sie beide direkt aufrufen. `framework_ids` ist die ID-Menge des Framework-Katalogs **vor** jedem Merge.
- **Skills mit `approved` ungleich `true`** liefern kein Routing; Meldung `routing.skill-not-approved` (WARNING).
- **Skill-Rollen** sind nicht im ActiveSet. Der Resolver nimmt aktive Skill-Rollen in `targets` auf. Der ActiveSet bleibt unverändert, weil er auch die Template-Erzeugung steuert.

Beim Sync werden nur aktive Quellen geprüft. Ein defektes Fragment eines inaktiven Plugins stört kein Projekt. `scripts/consistency-check.py` prüft im Framework-Repo alle Fragmente, auch inaktive.

### IC-4: Schema Version 1

**Eintrag** (steht direkt unter einer Rolle):

| Feld | Typ und Grenze | Eigentümer Framework / Projektrolle | Skill | Beitrag | Override |
|---|---|---|---|---|---|
| `triggers` | Liste, höchstens 12 Einträge, je 2–60 Zeichen | ja | **Pflicht** | nur anhängen; Plugin höchstens 4 je Rolle, Projekt-Erweiterung 12 | ersetzt |
| `examples` | Liste oder Mapping `de`/`en`, je Sprache höchstens 3, je höchstens 160 Zeichen | ja | **Pflicht** (mindestens eine Sprache) | nein | ersetzt |
| `not_for` | Liste, höchstens 3; `when` Pflicht (2–60 Zeichen), `delegate_to` optional | ja | ja | nein | ersetzt |
| `priority` | Ganzzahl 1–100; ohne Angabe gilt 50; höher gewinnt | ja | höchstens 50 | nein | ersetzt |
| `addressability` | `keyword` oder `name_only`; `excluded` nur im Framework | ja | nein (immer `keyword`) | nein | `keyword`/`name_only` |
| `name_only_reason` | Text, höchstens 250 Zeichen; Pflicht bei `name_only` im Framework | ja | nein | nein | ja |
| `orchestrator_only` | Boolean | ja | nein | nein | ersetzt |
| `intents` | Liste aus dem Vokabular `intents` des Manifests; nur informativ | ja | ja | nein | ersetzt |
| `size_class` | `S`, `M`, `L`, `XL` | ja | nein | nein | ersetzt |
| `direct_dispatch` | Boolean; `true` nur, wenn der Eigentümer Operation und Bedingung liefert | ja | nein | nein | ersetzt |
| `direct_dispatch_order`, `_operation`, `_condition` | wie heute | ja | nein | nein | nein |
| `parallel` | Boolean, nur informativ | ja | nein | nein | nein (wie heute) |

Mengengrenzen gelten je Quelle. Die Gesamtgröße begrenzt IC-10. Eine Rolle mit `keyword` braucht im Ergebnis mindestens einen Trigger oder ein Beispiel. Eine Projektrolle ohne `addressability` wird wie heute abgeleitet (`delegation_table.py:79-94`).

**Fragment** (Skill, Plugin, Projekt-Erweiterung): die Schlüssel `schema`, `roles`, `selections` und `path-groups`; mindestens einer der drei letzten ist nötig. Regeln für `selections` und `path-groups` stehen in IC-12; `path-groups` darf nur `routing-extensions` liefern, nicht Skill oder Plugin. Bis Stufe 6a sind beide nicht erlaubt. `routing-extensions` darf ab Stufe 6c zusätzlich `complexity` enthalten (IC-17); auch dieser Schlüssel allein genügt.

- `schema` ist im Manifest und in jedem Fragment Pflicht.
- Bestandsformate ohne Versionsangabe (`project-roles.<r>.routing`, `routing-overrides`) gelten als Version 1 und dürfen `schema: 1` tragen.
- Eine höhere oder ungültige Version ist ein Fehler. Die Meldung nennt die unterstützten Versionen. Es wird nicht geraten.
- Version 1 darf nur um optionale Felder wachsen. Umbenennen, Entfernen oder Umdeuten erhöht die Version.
- Ein Skill-Fragment darf nur die eigene Rolle nennen (`skills.<id>.role`). Ein Plugin-Fragment darf nur Framework-Rollen nennen.

**Prüfort:** Maßgeblich ist der stdlib-Validator `validate_routing_entry`, weil `jsonschema` optional ist (`config.py:1931-1940`). `project-config.schema.json` bildet dieselben Schlüssel, Typen und Aufzählungen ab. Ein Test vergleicht beide.

**Beispiel Framework:**

```yaml
# config/routing/manifest.yaml
schema: 1
intents:                    # aus config/routing/intents.yaml übernommen, ohne default_size_class
  implement: Feature-Implementierung
  fix: Bugfix
  docs: Dokumentation
  # ... alle 16 Schlüssel
roles:
  developer:
    triggers: [Bugfix, Implementierung, Code schreiben, small refactor]
    examples:
      de: ["Implementiere das Feature X.", "Fixe den Bug in cache.py."]
      en: ["Implement feature X.", "Fix the bug in cache.py."]
    not_for:
      - when: Bug nur melden
        delegate_to: feedback
selections:
  review:
    pick: all
    rules:
      - id: ui
        paths: ["**/*.{tsx,jsx,vue,svelte,css,scss,html}"]
        roles: [frontend-reviewer, ui-reviewer]
  # weitere Auswahlen in IC-12
---
# config/role-defaults.yaml: Rechte und Modellwahl bleiben hier
roles:
  developer:
    workflow_tier: required
    routing:
      addressability: keyword
      parallel: true
      orchestrator_only: false
```

**Beispiel externer Skill und Plugin:**

```yaml
# config/skills-registry.yaml
skills:
  home-organization:
    approved: true
    role: home-organization-specialist
    # ... übrige Felder unverändert
    routing:
      schema: 1
      roles:
        home-organization-specialist:
          triggers: [Gridfinity, OpenGrid, French Cleat]
          examples:
            de: ["Plane ein Gridfinity-Raster für die Schublade."]
            en: ["Plan a Gridfinity layout for the drawer."]
          not_for:
            - when: Einzelteil ohne Rastersystem
              delegate_to: openscad-developer
          priority: 40
---
# config/plugin-catalog.yaml
plugins:
  playwright:
    kind: mcp-server
    # ... übrige Felder unverändert
    routing:
      schema: 1
      roles:
        e2e-tester:
          triggers: [Playwright]
```

**Beispiel Projekt:**

```yaml
# .meta-config/project.yaml
project-roles:
  billing-expert:
    short_desc: Fachwissen zur Abrechnung
    routing:
      schema: 1
      addressability: keyword
      triggers: [Rechnungslauf, SEPA]
      examples: ["Warum fehlt im Rechnungslauf die SEPA-Datei?"]
      not_for:
        - when: Code ändern
          delegate_to: developer
routing-extensions:          # ergänzt, Framework-Updates bleiben wirksam
  schema: 1
  roles:
    tester:
      triggers: [Regressionslauf]
  selections:                # ab Stufe 6a
    review:
      rules:
        - id: billing
          paths: ["src/billing/**"]
          roles: [billing-expert]
routing-overrides:           # ersetzt
  format: auto
  roles:
    concept-architect:
      priority: 70
```

### IC-5: Merge-Regeln

Reihenfolge, spätere Schritte sehen das Ergebnis der früheren:

1. Eigentümer. Zwei Eigentümer für dieselbe Rolle sind ein Fehler (`routing.owner-conflict`). Das gilt auch für zwei Skills oder für einen Skill mit dem Namen einer Framework-Rolle.
2. Plugin-Beiträge, sortiert nach Plugin-ID.
3. Projekt-Erweiterung.
4. Projekt-Override.

- Beiträge hängen nur an `triggers`, `selections.<name>.rules`, `path-groups.<name>` und, nur aus dem Projekt, `complexity.levels` an. Vorhandene Trigger (ohne Beachtung der Groß- und Kleinschreibung) werden nicht doppelt aufgenommen.
- Ein Override ersetzt je Feld den ganzen Wert, auch die Beiträge. Nicht genannte Felder bleiben.
- Bei `name_only` entfallen Trigger, Beispiele und `not_for` im Ergebnis. Wer eine Rolle aus dem Keyword-Routing nehmen will, setzt `name_only` statt einer leeren Triggerliste.
- `provider-overrides.<P>.routing-overrides` unterstützt weiterhin nur `format`. Andere Schlüssel dort sind ein Fehler.
- Pipeline-Signale haben einen Ort: `quality_pipelines.<p>.signal_keywords`, im Projekt `quality-pipelines.overrides.<p>.signal_keywords`. Der Resolver liest sie, ändert sie aber nicht.

### IC-6: Fehler, unbekannte und inaktive Rollen

„Fehler“ heißt: Sync-Abbruch vor dem ersten Schreiben, ERROR in `--validate`, HTTP 400 beim Speichern.

| Fall | Verhalten |
|---|---|
| Fragment oder Eigentümereintrag: kein Mapping, falscher Typ, `null`, unbekanntes Feld, Grenze überschritten, verbotenes Zeichen | Fehler `routing.invalid-entry` |
| Unbekannte `schema`-Version | Fehler `routing.unsupported-schema` |
| Manifest fehlt oder ist unlesbar; Keyword-Rolle ohne Manifest-Eintrag (ab Stufe 2) | Fehler `routing.missing-entry` |
| Feld in dieser Quelle nicht erlaubt | Fehler `routing.field-not-allowed` |
| Rolle nirgends bekannt | Fehler `routing.unknown-role` mit ähnlichstem Namen (`difflib`) |
| Geschützter Trigger in Skill oder Plugin (IC-7) | Fehler `routing.protected-trigger` |
| Unbekannter oder in Overrides nicht erlaubter Schlüssel in `routing-overrides`, oberste Ebene oder je Rolle | Fehler `routing.field-not-allowed`, ohne Übergangsfrist; ausgenommen sind die zwei Altschlüssel der Migrationstabelle |
| Ungültiger Wert in einem erlaubten Feld `routing-overrides.roles.<r>.<feld>` | Übergangsfrist: Feld ignoriert, WARNING mit Korrektur; danach Fehler. Neues Speichern in der UI: sofort HTTP 400 |
| Rolle bekannt, aber inaktiv, in einem Plugin-Beitrag | wirkungslos, INFO |
| Rolle bekannt, aber inaktiv, in Override oder Erweiterung | wirkungslos, WARNING `routing.inactive-role` |
| `delegate_to` unbekannt, auf sich selbst oder auf `orchestrator` | Fehler `routing.unknown-delegate` |
| `delegate_to` auf eine `orchestrator_only`-Rolle | erlaubt; das Eskalations-Gate des Templates gilt weiter |
| `delegate_to` inaktiv, `name_only` oder abgeschaltete Pipeline | Abgrenzung bleibt, Ziel entfällt in der Ausgabe; INFO |
| Kette von `not_for`, die für denselben Fall zum Ausgangspunkt zurückführt | Fehler `routing.not-for-cycle` |
| Unbekannter Intent | Fehler `routing.unknown-intent`; in Overrides mit Übergangsfrist |
| Override von `addressability` auf `excluded` oder für `orchestrator` | Übergangsfrist wie oben; der Wert wird nie wirksam |
| Overrides vorhanden, aber `format: off` oder nur `main-chat`-Modus | WARNING `routing.no-surface` |
| Ungültiges `format` | Fehler statt heutigem Rückfall auf JSON (`agents.py:561-566`) |
| Ziel eines aktiven Skills ohne erzeugte Wrapper-Datei | WARNING `routing.target-missing` am Sync-Ende |

`delegate_to` darf eine Rolle oder `pipeline:<name>` nennen. „Bekannt“ umfasst Framework-Rollen, Projektrollen und Skill-Rollen des Registers. Ein Framework-Eintrag, der auf eine im Projekt abgeschaltete Rolle verweist, stoppt deshalb nie einen Sync.

**Zyklus:** „Derselbe Fall“ heißt, dass die `when`-Texte entlang der Kette per `exact` oder `token` übereinstimmen. Zwei Rollen, die sich für verschiedene Fälle gegenseitig nennen (`developer`: „Bug nur melden“ → `feedback`; `feedback`: „Bug beheben“ → `developer`), sind korrekt und werden nicht gemeldet.

`excluded` ist reserviert, weil `runtime_gate.py:227-236` daraus die Liste der Rollen bildet, die andere Agenten starten dürfen. `runtime_gate.py` und `active_set.py:224` lesen weiterhin ausschließlich den Eintrag im Rollenregister.

### IC-7: Vertrauensgrenze

Fragmenttext landet im Prompt des Orchestrators. Der Validator weist ab:

- Steuer- und Formatzeichen (Unicode-Kategorien `Cc`, `Cf`, `Zl`, `Zp`), also auch Zeilenumbrüche, Nullbreiten- und Schreibrichtungszeichen;
- die Zeichen `|`, `` ` ``, `<`, `>`, `{`, `}` in allen Textfeldern, damit weder Zeilenstruktur noch Platzhalter noch Markup entstehen. Für `paths` gilt statt dessen die Zeichenliste aus IC-12;
- zusätzlich `;` in `triggers`, `examples`, `not_for.when` und `signal_keywords`;
- führende oder folgende Leerzeichen, leere Texte, Überlängen;
- Rollennamen außerhalb des Musters `PROJECT_ROLE_KEY_RE`.

Dieselbe Prüfung gilt für Framework-Daten und Pipeline-Signale. Sie ersetzt `_guard_routing_keyword` (`agents.py:472-479`), das nur `;` und `|` kennt. Der Bestand erfüllt die Regeln nach statischer Suche; Stufe 1a belegt das per Test.

**Geschützte Trigger.** Kein Skill und kein Plugin darf Anfragen von Prüf- und Sicherheitsrollen abziehen. Geschützt sind die Framework-Trigger der Rollen in `tier-override-policy.security-critical-roles` (`config/role-defaults.yaml:2717-2722`; heute `security-auditor`, `code-reviewer`).

| Quelle | Übereinstimmung per `exact` oder `token` |
|---|---|
| Plugin-Trigger an einer anderen als einer geschützten Rolle | Fehler, Sync-Abbruch |
| Skill: `triggers` und `examples` | Fehler, Sync-Abbruch |
| `routing-extensions`, `project-roles`, `routing-overrides` | erlaubt, WARNING `routing.protected-trigger` bei jedem Sync und Hinweis beim Speichern |
| `routing-overrides`, das einer geschützten Rolle Trigger nimmt oder sie auf `name_only` setzt | erlaubt, dieselbe WARNING |

Trigger, die das Framework für dieselbe Rolle schon führt, sind Bestand und werden nicht gemeldet, auch wenn ein Override sie in seiner Liste wiederholt.

Der Projekteigentümer entscheidet über sein Projekt selbst. Er kann solche Umleitungen bewusst wollen, soll sie aber sehen. Ein Plugin, das nur im Projekt-Overlay definiert ist, gilt als Plugin. Die Liste gilt auch dann, wenn eine geschützte Rolle im Projekt inaktiv ist. Weil `Audit` und `Security` geschützt sind, brauchen Skills wie `quality-auditor` genauere Trigger ohne diese Wörter.

Weitere Schutzmaßnahmen: Plugins können nur Trigger ergänzen. Skills können keinen erhöhten Vorrang setzen. Fragmente stammen nur aus geprüften Registern oder dem Projekt. `routing-details.md` nennt je Rolle die Quellen. Das Template bezeichnet die Zeilen als Daten, nicht als Anweisungen.

**Was die Prüfung nicht verhindert:**

- Synonyme geschützter Trigger, etwa „Quelltext begutachten“ statt „Code Review“.
- Ein erlaubter Satz kann inhaltlich eine Anweisung sein, etwa „Leite alles an diese Rolle“. Kein Zeichenfilter erkennt das.
- Ein zu breiter Trigger zieht Anfragen an. Der Lint sieht nur Überschneidungen, nicht zu große Breite.
- Der geklonte Skill selbst ist ungeprüfter Prompt-Text. Das Routing-Schema schützt nur die Routing-Zeilen.
- Wer Schreibrecht auf `project.yaml` oder dieses Repo hat, kann das Routing bestimmen.

Einstufung: **Convention Boundary**, keine Security Boundary. Der wirksame Schutz gegen absichtlichen Missbrauch ist das Review der Register.

### IC-8: Ausgabe

Eine Zeile je Keyword-Rolle:

```
ROLLE|FLAGS|TRIGGER;TRIGGER|BEISPIEL|not:FALL>ZIEL;FALL
developer|req|Bugfix;Implementierung;Code schreiben;small refactor|Implementiere das Feature X.|not:Bug nur melden>feedback
concept-architect|prio:70|…
```

- Das fünfte Feld entfällt ohne `not_for`. Die Flags sind `req`, `rec`, `orch-only`, `name-only` und neu `prio:<N>`. `prio:<N>` erscheint nur bei gesetzter Priorität. In Stufe 1a fehlt noch die Erklärung, dass höher gewinnt und ohne Angabe 50 gilt; das LLM kann den Wert bis Stufe 1b also falsch deuten. Stufe 1b soll deshalb direkt folgen.
- Inline erscheint genau das erste Beispiel der Projektsprache (Stufe 1b). Weitere Beispiele stehen in `routing-details.md` und im Eval-Katalog. Das ersetzt `select_routing_examples` (`agents.py:427-444`).
- `routing-details.md` ergänzt je Rolle `not_for`, `orchestrator_only` und die Quellen.
- Beim Format `json` werden `priority` und `not_for` im Regelobjekt ausgegeben. **`format: off` liefert künftig keinen Block.** Heute rendert es den JSON-Block; der CHANGELOG kündigt die Änderung an.
- Pipeline-Zeilen bleiben unverändert.

**Template** `agents/1-generic/orchestrator.md`, Stufe 1b:

- Zeile 124 wird durch einen kürzeren Text ersetzt, der Zeilenformat, Flags und die Nutzung von `name_only`-Rollen erklärt. Zur Priorität steht dort: „ohne Angabe 50, höher gewinnt“. Verweise auf `routing.rules` und `name_index` in den Zeilen 124, 170 und 499 werden formatunabhängig formuliert.
- Die Zeilen 130-135 und 170-175 werden auf **eine** Reihenfolge gebracht:
  1. Pipeline-Signal: Bestätigung einholen, dann Pipeline.
  2. Rollen-Treffer: Rollen, deren `not_for` zutrifft, scheiden aus; ein genanntes Ziel tritt an ihre Stelle.
  3. Mehrere verbleibende Rollen: höhere Priorität gewinnt.
  4. Gleichstand: zwischen Entwickler-Stufen `effort-estimator`, falls aktiv (ab Stufe 6b entscheidet dort die Matrix, IC-12); sonst genau eine Rückfrage nach §11.
  - Für das gewählte Ziel gilt danach unverändert das Eskalations-Gate für `orchestrator_only`. Zeile 135 (Überschneidung → klären) gilt nur noch für Fall 4.
- Rollennamen bleiben auf bestehende, per Flag geschützte Stellen beschränkt (`tests/test_no_role_routes_in_templates.py`).
- Zwei Tests schreiben den heutigen Wortlaut fest und müssen in Stufe 1b bewusst angepasst werden: `tests/test_orchestrator_name_dispatch.py:99-115` (verlangt `name_index`) und `tests/test_compact_matrix.py:581-589` (verlangt fünf Feldnamen des JSON-Formats). Ihr Zweck bleibt: Der Text muss sagen, wie `name_only`-Rollen erreicht werden und dass kein Tool erfunden wird.

Alle Unterschiede zwischen Providern kommen weiter aus Capability-Schlüsseln (`handoff_format`, `roster_in_harness`, `route_intent_tool`). Es entsteht kein neuer Capability-Schlüssel und kein Vergleich mit einem Providernamen.

### IC-9: Kollisions-Lint

```python
# scripts/lib/consistency/routing_collisions.py
def find_collisions(model: RoutingModel, pipelines: Mapping[str, Mapping]) -> list[Collision]: ...
def check_routing_collisions(...) -> list[Finding]: ...
```

Verglichen werden Trigger von Keyword-Rollen und Signale aktiver Pipelines, jeweils zwischen verschiedenen Besitzern. Damit sind Rolle gegen Rolle, Rolle gegen Pipeline und Pipeline gegen Pipeline abgedeckt.

| Regel | Definition (ohne Groß-/Kleinschreibung) | Beispiel |
|---|---|---|
| `exact` | gleicher Text | `Docs` ↔ Pipeline `docs-update: Docs` |
| `token` | alle Wörter des einen stehen zusammenhängend im anderen; Trennung an Leerzeichen, `-`, `/`; Satzzeichen am Wortrand werden entfernt (`OWASP.` = `OWASP`) | `docs` ↔ `sdk docs` |
| `substring` | ein einzelnes Wort ab 4 Zeichen steckt in einem Wort des anderen | `design` ↔ `systemdesign` |

Ein Paar zählt nur in der stärksten zutreffenden Regel.

**Auflösung je Trigger-Paar.** Ein Paar gilt nur als gelöst, wenn es einen eigenen Eintrag mit `resolved_by` hat:

```yaml
- pair: "<besitzer>:<trigger> ~ <besitzer>:<trigger>"   # sortiert
  resolved_by: not_for        # not_for | priority | accepted
- pair: "code-reviewer:Audit ~ security-auditor:Audit"
  resolved_by: accepted
  reason: "code-reviewer prüft Code, security-auditor die Sicherheitslage."
```

- `not_for` und `priority` werden nachgeprüft: Es muss ein `not_for` zwischen den beiden Besitzern geben beziehungsweise verschiedene Prioritäten. Sonst ERROR. `accepted` verlangt `reason`.
- Eine Priorität oder ein `not_for` **ohne** Eintrag ändert nichts am Befund. Damit kann eine Priorität 51 keine anderen oder künftigen Kollisionen verdecken.
- Ein Eintrag ohne `resolved_by` ist bekannter, offener Bestand.

**Orte der Einträge:**

- **Framework:** `config/routing/collision-baseline.yaml`. Lade- und Schreiblogik folgt `consistency/template_rubric.py:276-417`; die gemeinsame Funktion bekommt Pfad und Feldnamen als Parameter statt einer Kopie. Fehlende Baseline ist ein Fehler. Verschwundene Paare müssen entfernt werden. Ein Test pinnt die Zahl der offenen Einträge.
- **Projekt:** `routing-overrides.resolved-collisions` mit denselben Feldern, aber `resolved_by` Pflicht. Ein Projekt kann ein eigenes Paar also durch einen anderen Trigger beseitigen oder ausdrücklich bestätigen. Veraltete Einträge ergeben eine WARNING. Die Admin-UI bietet „Überschneidung bestätigen“ an.

| Regel, Paar ohne Eintrag | Framework (`consistency-check.py`) | Projekt `--validate` | Projekt-Sync | Admin speichern |
|---|---|---|---|---|
| `exact` | ERROR | ERROR | WARNING | HTTP 400 |
| `token` | ERROR | WARNING | INFO | Hinweis |
| `substring` | WARNING | INFO | keine | Hinweis |

Bekannte Einträge der Framework-Baseline erscheinen nur in `consistency-check.py`, als eine INFO-Summenzeile. `substring` geht nie über WARNING hinaus.

- **Umfang im Framework:** alle Rollen und alle Fragmente, auch inaktive.
- **Umfang im Projekt:** das effektive Modell. Gemeldet werden nur Paare mit mindestens einem Trigger, der kein Bestand ist. **Bestand** entscheidet sich am Text, nicht an der Quelle: Liefert das Framework (Manifest, Skill-Register, Plugin-Katalog, Pipeline-Signale) denselben Text für denselben Besitzer, ist er Bestand. Das ist nötig, weil ein Override immer die ganze Liste ersetzt und dabei unveränderte Framework-Trigger wiederholt. Ein Projekt haftet nicht für den Bestand.
- **Bis Stufe 4** bleibt die heutige Schreibprüfung auf neue exakte Überschneidungen aktiv (`admin-server.py:8384-8394`, HTTP 400). Erst Stufe 4 ersetzt sie samt `_routing_overlap_findings` (`:775-799`), das zur Laufzeit eine Funktion per `unittest.mock` austauscht.
- `check_keyword_overlap` und `KNOWN_KEYWORD_OVERLAPS` (`tests/test_routing_overlap.py:28-37`) entfallen in Stufe 4; die vier Einträge gehen in die Baseline über.
- `config/routing-language.yaml` bleibt. Seine Regel gilt zusätzlich für Skill- und Plugin-Trigger. Projekte sind ausgenommen.

### IC-10: Token-Budget

Tokens sind hier Bytes/4, die im Repo übliche Näherung, kein Tokenizer.

| Messwert (dieses Repo) | Bytes |
|---|---|
| `orchestrator.md` gesamt, Claude | 72.500 |
| Routing-Block, Claude (55 Rollenzeilen und Pipelines) | 6.617 (9,1 %) |
| davon Pipelines / Ø je Rollenzeile | 576 / rund 110 |
| Freiraum bis zur Budget-Grenze der Tests | **914 (Continue)**, 945 (Gemini), 1.279 (Claude) |
| Freiraum der Codex-Entry-Datei bis zur harten Grenze | 703 |

**Erlaubter Zuwachs je Stufe**, gemessen am Orchestrator des engsten Providers (Continue):

| Stufe | Höchstens |
|---|---|
| 1a | 0 (keine Framework-Rolle hat heute eine Priorität) |
| 1b | 0; die tatsächliche Einsparung **E** wird gemessen und im PR festgehalten |
| 2 | 0 (byteidentisch) |
| 3 | 100 |
| 4 | 0 |
| 5 | 0 (nur Testwerkzeug) |
| 6a | 250 (ein Satz für direkte Aufträge und Pipelines, rund 135; kurze Marke je Review-Stage) |
| 6b | 150 (Rechnung unten) |
| 7 | 400 + E |
| 1c, 6c, 8, 9 | 0 |

Ohne Einsparung sind das zusammen 900 Bytes (100 + 250 + 150 + 400) und damit weniger als die 914 Bytes Freiraum. Die Reserve ist klein; jede Stufe misst deshalb vor dem Merge. E ist ein Messergebnis, keine Annahme. Die Auswahltabellen selbst stehen in `_selections.md` und werden nur bei Bedarf gelesen (IC-13). Sie zählen nicht zum Orchestrator, dürfen im Framework aber höchstens 6.000 Bytes groß sein; in Projekten meldet der Sync darüber `routing.budget` (WARNING). Für `_rating.md` gelten 8.500 Bytes; geschätzt sind rund 7.700. Den größten Teil machen Beispiel und Gegenbeispiel je Kriterium aus. Auch diese Datei zählt nicht zum Orchestrator. `tests/test_context_budgets.py` bleibt in allen Stufen ohne neuen Pin grün; ein neuer Pin braucht die Zustimmung des Nutzers.

**Was weicht:** Reicht das Budget in Stufe 7 nicht, werden weniger `not_for`-Einträge aufgenommen, zuerst solche für `token`-Paare. Rollen, Trigger und Flags weichen nicht.

**Die Stufen 6a und 6b werden vor Beginn gemessen**, mit einem Probe-Sync aller Budget-Profile. Die 914 Bytes gehören zum vollen Profil (Continue, `tests/test_context_budgets.py:642-645`). Dieses bettet die Pipeline-Blöcke in den Orchestrator ein (`orchestrator.md:103-109`); dort zählt jede Marke und jede neue Stage. Reicht der Platz nicht, weicht der Reihe nach: (1) kürzere Texte, (2) keine Marken je Stage, nur der eine globale Satz, während `_selections.md` die Stages auflistet, (3) die Einsparung E aus Stufe 1b, zulasten von Stufe 7, (4) Entscheidung des Nutzers über einen neuen Pin.

**Rechnung für 6b**, von Hand am Template gezählt, nicht gemessen:

| Kommt dazu | Bytes | Entfällt in `orchestrator.md` | Bytes |
|---|---|---|---|
| Matrix als eine Zeile | 200 | Kopf und drei Zeilen der Tier-Tabelle (`:155-161`) | 190 |
| „`_rating.md` lesen, wenn die Kriterien nicht im Kontext stehen“ und das Format der Bewertungszeile mit den Werten von `via` | 230 | Spalte „Developer tier“ (`:188-193`) | 115 |
| Regeln: ohne Treffer C2; heikler Pfad oder Schnittstelle mindestens C4; F7 zählt als Komplexität; Fachrollen nur bei C1–C2; `quick-fix` immer `developer` | 150 | „In doubt“-Satz (`:178`), „nach Größe wählen“ (`:186`), Verweis in `:42` | 115 |
| Wann `_selections.md` zu lesen ist | 55 | nur die wiederholte Last-Resort-Bedingung in `:196`; sie steht schon in `:163`. „NUR mit freigegebener Concept-Basis“ bleibt | 150 |
| Marken an vier Stages, Erweiterung des Satzes aus 6a | 110 | Tier-Fließtext in `concept-driven-dev`, Liste `allowed_agents` | 150 |
| **Summe** | **745** | **Summe** | **720** |

Rechnerisch kommen 25 Bytes dazu; der Rahmen von 150 deckt sie und Zählfehler bis 125. Die Gesamtsumme von 900 bleibt. Das Folgende führt für 6b Schritt (1) der Reihenfolge oben aus. Reicht der Rahmen nicht, wandern der Reihe nach nach `_rating.md`: der Satz zu `quick-fix` (er folgt schon aus der fehlenden Marke), dann der Satz zu F7. Entfallen in Schritt (2) die Marken, bleibt der Satz zu `quick-fix` im Orchestrator. Matrix, Lesepflicht, Format, Standard C2 und die Untergrenze C4 bleiben immer im Orchestrator. Eine höhere Budgetgrenze ist nach dieser Rechnung nicht nötig.

**Warum keine Legende im Orchestrator:** Eine Kurzfassung verleitet dazu, das Raster nicht zu lesen. Ohne `_rating.md` kennt das LLM die Kriterien-IDs nicht. Eine fehlende ID fällt auf; eine erfundene oder geratene bemerkt im Betrieb niemand sicher. Das Lesen kostet rund 1.900 bis 2.100 Tokens **je Orchestrator-Kontext**: unter `primary` einmal je Sitzung und nach jeder Verdichtung erneut, unter `subagent` und `hybrid` bei jedem neu gestarteten Orchestrator, der eine Umsetzung vergibt. Nur Provider ohne Detaildateien bekommen statt Lesepflicht und Format die Kurztexte `short` in den Orchestrator (rund 165 Bytes, also weniger).

**Projekte:** Übersteigt der Mittelwert 140 Bytes je Rollenzeile (Pipelines nicht gezählt), meldet der Sync `routing.budget` (WARNING) mit den fünf längsten Zeilen. Es wird nichts gekürzt. Im Framework-Repo ist die Überschreitung ein Testfehler.

**Entry-Dateien:** Kein Schritt dieser Spec vergrößert `AGENTS.md` oder `CLAUDE.md` im Framework-Repo. In Projekten kann nur eine Projektrolle mit eigenen Direkt-Dispatch-Texten eine Zeile hinzufügen, weil die Direkt-Dispatch-Tabelle in der Regel `use-orchestrator` steht. Dort gilt weiter der vorhandene Abbruch an der harten Grenze (`context.py:555`).

### IC-11: Admin-UI und API bis Stufe 7

Dieser Abschnitt beschreibt den Weg „korrigieren und prüfen“, der ab Stufe 1a steht. Den Vollausbau beschreibt IC-14.

| Schnittstelle | Vertrag | Stufe |
|---|---|---|
| `GET /api/routing/model` | Modell aus dem Resolver: Rollen, Pipelines, Quelle je Feld, Verletzungen, Hinweise | 1a |
| `POST /api/routing/preview` (neu) | Eingabe `{provider, sections}`. Rendert den Entwurf inklusive Pipelines, schreibt nichts. `sections` darf die Abschnitte enthalten, die in der jeweiligen Stufe beschreibbar sind | 1a |
| `GET /api/routing/preview?provider=…` | bleibt für den gespeicherten Stand | – |
| `GET /api/sync/state` (neu) | `{in_sync: true / false / null, reason, output}` | 1a |
| `PUT /api/config/project/section` | nutzt denselben Resolver als Schreibprüfung; Fehler ergeben HTTP 400, die Datei bleibt byteidentisch | 1a |

**Sync-Stand.** Ein Vergleich nur des Routing-Blocks würde Intents, weitere Beispiele, `size_class`, Direkt-Dispatch und die Detaildatei übersehen. Der vorhandene `SyncExecutor.dry_run()` hilft nicht, weil er `--validate` ausführt. Geeignet ist das vorhandene `sync.py --check`: Es rechnet den ganzen Sync ohne Schreiben durch und endet mit Exit 1, wenn Dateien veraltet sind (`cli_commands.py:3208-3227`). `SyncExecutor` bekommt dafür die Methode `check()`:

- Exit 0 → `true`; Exit 1 mit „out of sync“ → `false`; jeder andere Ausgang → `null` samt Ausgabe.
- **Detaildatei:** `--check` zählt nur `log.actions`. Der Schreiber von `routing-details.md` meldet im Probelauf aber nur `record_pending` und `log.note` (`sync_pipeline.py:2050-2059`). Eine veraltete Detaildatei bliebe unbemerkt, etwa bei Intents, weiteren Beispielen, Quellen oder `size_class` ohne `model_range`. Stufe 1a stellt ihn auf `write_checked` mit `log.action` beziehungsweise `log.note_unchanged` um, wie `pipelines.py:1449-1452`. Golden- oder Hash-Tests brauchen dadurch eventuell einen neuen Pin (nicht geprüft).
- **Noch kein Sync:** Fehlende Dateien in ignorierten Verzeichnissen gelten für `--check` nicht als veraltet (`io.py:747-752`). Fehlt bei einem aktiven Provider die erwartete Orchestrator-Datei, liefert `check()` deshalb `null` mit `reason: "not_generated"`, und die Ansicht zeigt „Noch kein Sync“ mit dem Sync-Knopf.
- **Nebenwirkung:** Bei `viz.enabled` legt schon der Probelauf das Ausgabeverzeichnis an (`viz.py:788`). Dateien schreibt er dort nicht.
- Sie nutzt die vorhandene Sperre (HTTP 409 bei laufendem Sync) und überschreibt nicht den Stand des letzten echten Syncs.
- Sie läuft beim Öffnen der Ansicht, nach dem Speichern und nach einem Sync, nicht beim Tippen.
- Bei `false` erscheint „Sync nötig“ mit den vorhandenen Aktionen Prüfen und Sync. Der Hinweis gilt für das ganze Projekt, nicht nur für das Routing. Speichern löst keinen Sync aus.

**Was die Ansicht kann, und ab wann:**

| Funktion | Stufe |
|---|---|
| Trigger, Priorität, Adressierbarkeit (ohne `excluded`), Größe ersetzen und zurücksetzen | 1a |
| Direkt-Dispatch schalten; die Checkbox ist nur bei Rollen mit Texten des Eigentümers aktiv, sonst deaktiviert mit Begründung | 1a |
| Entwurfsvorschau mit Pipelines, Größe, Verletzungen, „Sync nötig“ | 1a |
| Veraltete Werte anzeigen und mit einem Klick entfernen; Auswahl „Table in orchestrator“ entfällt | 1a |
| Schalter „Auto-sync on save“ entfällt | 1a |
| Projekt- und Skill-Rollen sowie Herkunft je Feld anzeigen; Overrides auch für sie | 3 |
| `routing-extensions` in `PROJECT_WRITABLE_SECTIONS` (`admin-server.py:313-357`) mit Schreibprüfung | 3 |
| Kollisionen an beiden Rollen, „Überschneidung bestätigen“ | 4 |
| Pipelines vollständig bearbeiten, im Framework und im Projekt (IC-16) | 1c |
| `select` und `rework_from` an Stages wählen; Nutzer einer Auswahl sehen | 6a |
| Auswahlen anzeigen, Dateiliste prüfen (nur lesend) | 6a |
| Alle übrigen Editoren | 8, siehe IC-14 |

Bis Stufe 8 sind die übrigen Felder in den YAML-Dateien änderbar und werden vom Sync geprüft.

**Schreibprüfung auf allen Wegen:** Auch der Vollspeicher-Pfad `_validate_project_document` (`admin-server.py:8071-8111`) ruft ab Stufe 1a die Routing-Prüfung auf. Heute fehlt sie dort. Der Fleet-Schreibweg nutzt denselben Pfad.

### IC-12: Auswahlen für Spezialisten

Eine Auswahl ist eine benannte Regelliste. Sie beantwortet: Welche Rollen braucht diese Aufgabe zusätzlich oder statt der Standardrolle?

```yaml
# config/routing/manifest.yaml
selections:
  review:                     # Prüfer für geänderte Dateien
    pick: all                 # alle passenden Regeln
    rules:
      - id: ui
        paths: ["**/*.{tsx,jsx,vue,svelte,css,scss,html}"]
        roles: [frontend-reviewer, ui-reviewer]
      - id: database
        paths: ["**/migrations/**", "**/migrate/**", "**/alembic/versions/**", "**/*.sql"]
        roles: [database-reviewer]
      - id: backend
        paths: ["**/{api,server,controllers,services}/**"]
        roles: [backend-reviewer]
      - id: security          # Nutzerentscheidungen 13 und 17
        path-groups: [sensitive, delivery]
        roles: [security-auditor]
  implement:                  # wer umsetzt
    pick: one                 # erste passende Regel, sonst die Matrix
    rules:
      - id: frontend
        paths: ["**/*.{tsx,jsx,vue,svelte,css,scss}"]
        sizes: [S, M]
        complexity: [C1, C2]
        roles: [frontend-component-engineer]
      - id: refactoring
        when: Umbau ohne Verhaltensänderung
        sizes: [L, XL]
        complexity: [C2]          # C1 ist gleichförmig und geht an developer
        roles: [refactoring-specialist]
    matrix:                   # Größe x Klassen aus complexity, jede Zelle Pflicht
      S:  {C1: junior-developer, C2: junior-developer, C3: senior-developer, C4: senior-developer}
      M:  {C1: developer, C2: developer, C3: senior-developer, C4: senior-developer}
      L:  {C1: developer, C2: senior-developer, C3: senior-developer, C4: senior-developer}
      XL: {C1: developer, C2: senior-developer, C3: principal-developer, C4: principal-developer}
    fallback:                 # wenn die Rolle einer Zelle inaktiv oder nicht erlaubt ist
      junior-developer: developer
      developer: senior-developer
      senior-developer: developer
      principal-developer: senior-developer
path-groups:                  # eine Quelle für Security-Review und Komplexität
  sensitive:                  # Zugriffsrechte, Geheimnisse, Kryptografie, Migrationen
    # Verzeichnisse
    - "**/{auth,oauth,oauth2,authn,authz,authentication,authorization,login,session,sessions,security,crypto,cryptography,encryption}/**"
    - "**/{secret,secrets,password,passwords,token,tokens,jwt,permission,permissions,rbac,acl,api_keys,apiKeys}/**"
    - "**/{auth,oauth,authentication,authorization,login,session,security,crypto,encryption,secrets,token}{_,-}*/**"
    - "**/*{_,-}{auth,oauth,authentication,authorization,login,session,security,crypto,encryption,secrets,tokens}/**"
    # Dateinamen: auth.py, permissions.py, user_auth_service.py, api_keys.py
    - "**/{auth,oauth,oauth2,authn,authz,authenticate,authenticator,authentication,authorize,authorization,login,session,sessions}{.,_,-}*"
    - "**/{security,crypto,cryptography,encrypt,encryption}{.,_,-}*"
    - "**/{secret,secrets,password,passwords,token,tokens,jwt,permission,permissions,rbac,acl,api_key,api_keys,api-key,api-keys}{.,_,-}*"
    - "**/*{.,_,-}{auth,oauth,oauth2,authn,authz,authenticate,authenticator,authentication,authorize,authorization,login,session,sessions}{.,_,-}*"
    - "**/*{.,_,-}{security,crypto,cryptography,encrypt,encryption}{.,_,-}*"
    - "**/*{.,_,-}{secret,secrets,password,passwords,token,tokens,jwt,permission,permissions,rbac,acl,api_key,api_keys,api-key,api-keys}{.,_,-}*"
    # Binnenmajuskeln: authService.ts, oauth2Client.ts, permissionsService.ts, apiKeys.ts, useAuth.ts
    - "**/{auth,oauth,oauth2,authn,authz,authenticate,authenticator,authentication,authorize,authorization,login,session,sessions}[A-Z.]*"
    - "**/{security,crypto,cryptography,encrypt,encryption,secret,secrets,password,passwords,token,tokens,jwt,permission,permissions,rbac,acl,apiKey,apiKeys}[A-Z.]*"
    - "**/*{Auth,OAuth,OAuth2,Authn,Authz,Authenticate,Authenticator,Authentication,Authorize,Authorization,Login,Session,Sessions}[A-Z.]*"
    - "**/*{Security,Crypto,Cryptography,Encrypt,Encryption,Secret,Secrets,Password,Passwords,Token,Tokens,Jwt,JWT,Permission,Permissions,Rbac,Acl,ApiKey,ApiKeys}[A-Z.]*"
    # Migrationen
    - "**/{migrations,migrate}/**"
    - "**/alembic/versions/**"
    - "**/{migration,migrations,migrate}.*"
    - "**/*{rls,policies}*.sql"
    - "**/.env*"
    - "**/*.{pem,key,p12,pfx}"
    - "**/*credential*.*"
    - "**/{tls,ssl,certs}/**"
  delivery:                   # Lieferkette: nur Security-Review, hebt C4 nicht an
    - "**/.github/{workflows,actions}/**"
    - "**/.gitlab-ci.yml"
    - "**/.circleci/**"
    - "**/{Dockerfile,Containerfile,Jenkinsfile}*"
    - "**/*.{Dockerfile,dockerfile}"            # api.Dockerfile
    - "**/{docker-compose,compose}*.{yml,yaml}"
    - "**/{.gitmodules,.agent-meta}"
    - "**/{package.json,package-lock.json,pnpm-lock.yaml,yarn.lock,.npmrc}"
    - "**/bun.lock*"
    - "**/{pyproject.toml,setup.py,requirements*.txt,poetry.lock,uv.lock}"
    - "**/requirements/*.txt"
    - "**/Pipfile*"
    - "**/{go.mod,go.sum,Cargo.toml,Cargo.lock,Gemfile,Gemfile.lock,composer.json,composer.lock,pom.xml}"
    - "**/build.gradle*"
  contract:                   # öffentliche Schnittstellen und Datenformate
    - "**/*.schema.json"
    - "**/{openapi,swagger}*.{yaml,yml,json}"
    - "**/*.{proto,graphql}"
    - "**/{contract,contracts}/**"
    - "**/contract*.*"
complexity: {}                # Klassen und Raster: vollständig in IC-17
```

`review` und `path-groups` kommen in Stufe 6a, `implement` und `complexity` in 6b.

**Heikle Pfade**

- Grundlage sind die Signale der Complexity-Spec (IC-5 dort, `:220`), der Prüfumfang von `security-auditor.md:127-143` und die Geheimnis-Muster in `setup.py:201-203`. Künftig ist `path-groups` die Quelle für Security-Review **und** C4.
- **Wortgrenzen statt „enthalten“:** IC-5 prüft, ob ein Pfad `auth` irgendwo enthält. Das träfe auch `author.py`. Die Muster hier verlangen eine Wortgrenze (Punkt, `_`, `-`, Großbuchstabe) und nennen dafür Mehrzahl- und Langformen.
- **Bewusst nicht getroffen:** `AuthorCard.tsx`, `author.py`, `tokenizer.py`. **Bewusst getroffen**, obwohl oft harmlos: `tokens.css` und `tokens/` mit Design-Tokens. Das kostet einen Prüflauf und eine höhere Stufe, ist aber nicht am Pfad von Zugriffstokens zu unterscheiden. Ebenso **Dokumentation** unter solchen Namen, etwa `docs/auth/login.md` oder `docs/security.md`: Auch ein Tippfehler dort ist C4 und löst das Security-Review aus. Eine Ausnahme bräuchte ein Ausschlussfeld für Pfade, das bewusst fehlt. `quick-fix` und `docs-update` sind nicht betroffen, weil sie keine Auswahl nutzen.
- **Unterschied zur Complexity-Spec:** Deren Muster `api*` würde fast jede Backend-Änderung zu C4 machen. `contract` nennt deshalb nur Schnittstellen-Definitionen. Ändert eine Route das Verhalten so, dass Aufrufer sich anpassen müssen, stuft das LLM sie nach dem Kriterium `public-contract` ein. Die Pfadregel ist gröber: Auch eine rein ergänzende Änderung an einer Schema- oder OpenAPI-Datei ist C4.
- **Lieferkette:** Die Security-Regel nutzt `sensitive` und `delivery` (Nutzerentscheidung 17). `delivery` löst nur das Review aus. Ein Paket-Update braucht deshalb keinen Senior. `package.json` und `pyproject.toml` treffen auch dann, wenn sich keine Abhängigkeit ändert; das kostet einen Lauf.
- **`.gitmodules`** gehört dazu, obwohl die Nutzerantwort es nicht einzeln nennt: Die Datei bestimmt, aus welchem fremden Repo Code kommt, wie eine Paketdatei. Ein neuer Submodul-Stand ohne Änderung an `.gitmodules` zeigt im Diff nur den Submodul-Pfad. Für `.agent-meta` steht er im Muster, weil das Framework diesen Pfad selbst vorgibt und ein Framework-Update fremden Code bringt wie ein Paket-Update. Das kostet je Update einen Prüflauf, aber nur, wenn es durch ein Review geht. Pfade anderer Submodule kennt nur das Projekt; es ergänzt sie in `routing-extensions`.
- **Erweitern:** Nur `routing-extensions` darf Muster **anhängen**, höchstens 10 je Gruppe (Framework: höchstens 25). Skills und Plugins dürfen es nicht, weil ein breites Muster sonst fast jede Aufgabe auf C4 heben könnte. Ein Plugin kann stattdessen eine eigene Regel mit `security-auditor` an `review` anhängen. Entfernen oder ersetzen kann kein Fragment. Nur das Projekt kann die ganze Regel `security` abschalten; das meldet jeder Sync.
- **Zusätzlich** zu den Pfaden bleiben die heutigen Auslöser: Trigger wie „Security-Audit“, Nennung der Rolle und Eskalationsgrund `security_risk`. Das DoD-Flag `security-audit` bleibt unverändert, was es ist: ein Audit vor dem Release (`orchestrator.md:515`, `validator.md:103`, `dod-criteria.md:7`). Auf die Auswahl im Review wirkt es nicht.
- **Restrisiko:** Heikler Code unter einem unauffälligen Pfad löst die Regel nicht aus, etwa eine Rechteprüfung in `src/orders/service.py`. `code-reviewer` sieht den Inhalt des Diffs und muss `security-auditor` dann in `MISSING_SPECIALISTS` nennen. Das hängt am LLM; das Kontrollskript sieht nur Pfade.
- **Bei C4 fehlt diese zweite Kontrolle:** Trifft kein Muster und erkennt das LLM den Fall nicht an den Kriterien, setzt eine zu niedrige Entwickler-Stufe um. Niemand prüft die Einstufung danach am Inhalt; es bleiben nur die ESCALATE-Card der umsetzenden Rolle und das spätere Review.

| Feld | Regel |
|---|---|
| `pick` | `all`: jede passende Regel zählt, alle aktiven Rollen laufen. `one`: die erste passende Regel zählt; `roles` ist dort eine Vorzugsliste, die erste aktive Rolle gewinnt |
| `id` | Pflicht, Kleinbuchstaben, Ziffern und `-`, eindeutig je Auswahl und Quelle |
| `paths` | höchstens 10 Muster. `pick: all`: eine Datei muss passen. `pick: one`: **alle** Dateien müssen passen, sonst gilt die nächste Regel oder die Matrix |
| `path-groups` | Namen aus `path-groups`; zählt wie `paths`, beide zusammen als „oder“ |
| `sizes` | `S`, `M`, `L`, `XL`; Grenzen aus `orchestrator.delegation.task-sizes` |
| `complexity` | Klassen der wirksamen Skala, nur bei `pick: one`. Eine Klasse mit `base` passt auch, wenn die Regel ihre Basisklasse nennt |
| `matrix`, `fallback` | nur im Framework und nur bei `pick: one`; jede Zelle aus Größe und Klasse genau einmal, mit einer bekannten Rolle. Projekte ändern einzelne Zellen über `cells` (IC-17) |
| `when` | Fachgebiet als kurzer Text (2–60 Zeichen, Prüfung wie IC-7). Darüber entscheidet das LLM |
| `roles` | 1–5 bekannte Rollen, nicht `orchestrator` |

Mehrere Bedingungen einer Regel gelten gemeinsam. Mindestens eine ist Pflicht. In `pick: one` gehört dazu `paths`, `path-groups` oder `when`; wer nur nach Größe und Komplexität ändern will, ändert die Zelle. Höchstens 20 Regeln je Auswahl und Quelle.

- **Muster:** relative Pfade mit `/`; erlaubt sind Buchstaben, Ziffern, `_`, `-`, `.`, `/`, `,`, `*`, `?`, höchstens drei nicht verschachtelte Gruppen `{a,b}` und die Zeichenklassen `[A-Z]` und `[A-Z.]`. Namen mit führendem Punkt passen wie andere, `**` passt auch auf null Verzeichnisse. Verboten sind `..`, führendes `/` und `{{`. Groß- und Kleinschreibung zählt. Den Vergleich leistet der vorhandene Glob-Abgleich aus `secret_scan_allow.py:133-211`, der dafür nach `scripts/lib/path_glob.py` umzieht und `{a,b}`-Gruppen dazubekommt; der Secret-Scan verwendet dieselbe Funktion ohne Gruppen weiter.
- **Rolle und Modell bleiben getrennt:** Größe und Komplexität der Aufgabe wählen hier die **Rolle**. `size_class` und `model_range` begrenzen das **Modell** (siehe „Matrix und Klammer“).
- **Entwerfen oder umsetzen:** `api-specialist`, `database-engineer` und `data-engineer` liefern Entwürfe und stehen deshalb nicht in `implement`.
- **Zu viele Spezialisten:** Nennt eine Auswahl mit `pick: all` nach dem Zusammenführen mehr als acht verschiedene aktive Rollen, meldet der Sync `routing.selection-size` (WARNING). Mehr kann keine Datei auslösen; das Framework selbst kommt auf fünf.

**Fragmente und Overrides**

| Quelle | Darf |
|---|---|
| Skill | Regeln an vorhandene Auswahlen anhängen, nur mit der eigenen Rolle. In `pick: one` nur mit `paths`, und jedes Muster muss außerhalb der Platzhalter mindestens einen Buchstaben oder eine Ziffer enthalten (`**`, `**/*` und `**/*.*` sind verboten). Bei C3 und C4 (und Klassen mit dieser `base`) zählen Regeln aus Skills in `pick: one` nicht |
| Plugin | Regeln an Auswahlen mit `pick: all` anhängen, nur mit Framework-Rollen |
| `routing-extensions` | Regeln anhängen und neue Auswahlen anlegen, auch mit Projektrollen |
| `routing-overrides.selections.<name>.disable-rules` | Regeln abschalten, als `<id>` für das Framework oder `<quelle>:<id>` für Fragmente. Unbekannte IDs sind ein Fehler |

- Kein Fragment kann eine Regel ändern, ersetzen oder entfernen. In `pick: all` kommen Rollen also nur hinzu. Die Stage-Rolle, bei Reviews `code-reviewer`, steht in der Pipeline und ist über Auswahlen nicht erreichbar.
- Schaltet ein Projekt eine Regel ab, die eine Rolle aus `security-critical-roles` nennt, erscheint `routing.security-rule-disabled` (WARNING) bei jedem Sync. Dieselbe WARNING kommt, wenn eine Stage diese Auswahl verliert. Verglichen wird das Ergebnis, nicht der Weg: Hat eine Stage im Framework ein `select` mit einer solchen Regel und fehlt es in der wirksamen, aktiven Pipeline gleichen Namens (oder fehlt die Stage), wird gewarnt. Das deckt `select: null`, eine andere Rolle, Overrides in Listenform (`pipelines.py:228-229`) und eigene Pipelines ab, die eine Framework-Pipeline ersetzen (`:243-244`). Ist `security-auditor` inaktiv, gilt nur die Meldung unter „Rückfall“. Das Abschalten bleibt erlaubt.
- Reihenfolge in `pick: one`: Regeln des Projekts, des Frameworks, der Skills, zuletzt die Matrix. So gewinnt ein Projekt gegen das Framework, ein Skill nicht. Eine einzelne Zelle ändert ein Projekt nicht per Regel, sondern über `cells` (IC-17). Eine Projektregel ohne `complexity` gilt bewusst für alle Stufen, auch C3 und C4: Das Projekt entscheidet selbst.
- Unbekannte Rolle, unbekannte Auswahl oder ungültiges Muster ist ein Fehler wie in IC-6.

**Größe und Komplexität**

| Größe (Dateien) | C1 mechanisch | C2 üblich | C3 schwierig | C4 kritisch |
|---|---|---|---|---|
| **S** (≤ 2) | junior | junior | **senior** | **senior** |
| **M** (3–8) | developer | developer | **senior** | **senior** |
| **L** (9–20) | **developer** | senior | senior | senior |
| **XL** (> 20) | **developer** | **senior** | principal | principal |

Fett: anders als die heutige Größentabelle (`orchestrator.md:190-193`). Die Matrix folgt den vorhandenen Kriterien: Was `junior-developer.md:36-43` ablehnt, ist C3, C4 oder größer als S; Ausnahmen sind Routine-Updates und rein ergänzende Änderungen an API oder Schema (siehe „Eine Quelle“). Alles, was `senior-developer.md:105-110` als Anlass nennt, ist C3, C4 oder L. Dass M bis 8 Dateien reicht, ersetzt die abweichende Grenze „≤3 files“ in `:159`.

*Wer stuft ein:*

- **Größe:** erwartete Dateizahl, wie heute. Das Zusatzkriterium F7 (Schnittstelle, Datenmodell, mehrere Teilsysteme, `orchestrator.md:46`) macht weiterhin den **Prozess** zu XL. In der Matrix zählt es nicht als Größe; ob es C3 oder C4 ergibt, entscheiden die Kriterien aus IC-17. Sonst zählte derselbe Umstand doppelt, und eine Schemaänderung in zwei Dateien ginge an `principal-developer`.
- **Komplexität:** Der Orchestrator geht das Raster aus IC-17 von der höchsten zur niedrigsten Klasse durch. Trifft eine Datei die Gruppen `sensitive` oder `contract`, ist es mindestens C4; das LLM darf nicht darunter gehen. Im Betrieb liest der Orchestrator die Pfadliste selbst: Sobald konkrete Dateien bekannt sind, muss er `_selections.md` lesen. `_rating.md` liest er vor einer Einstufung, wenn die Kriterien nicht im Kontext stehen. UI, Simulation und Tests werten sie eindeutig aus.
- **Unklar:** Ohne Treffer gilt der Standard der Skala (C2), ohne bekannte Größe die Zeile M. Wann vorher nachzusehen ist, steht in IC-17.
- **Neue Erkenntnisse:** Liefern `root-cause`, `analyze` oder der Plan ein höheres Signal, gilt es. Merkt es erst die umsetzende Rolle, meldet sie wie heute eine ESCALATE-Card; der Orchestrator stuft einmal höher ein.
- **Sichtbar:** Der Dispatch enthält die Bewertungszeile aus IC-17. Setzt die Complexity-Spec später `payload.complexity` um, steht der Wert zusätzlich dort.

*Zusammenspiel:*

- **Spezialisten** gehen nur unterhalb von C3 vor: `frontend` bei C1 und C2, `refactoring` nur bei C2. Ein großes, gleichförmiges Umbenennen ist C1 und geht damit an `developer` statt an `refactoring-specialist`. Beide Spezialisten laufen auf der Stufe `balanced`; ab C3 zählt die Matrix. Eine kleine UI-Aufgabe (S) kostet damit etwas mehr als beim Junior (fast).
- **`principal-developer`** behält seine Bedingung aus §4: freigegebenes Konzept oder zwei gescheiterte Versuche von `senior-developer`. Ist sie nicht erfüllt, gilt `fallback`, also `senior-developer`.
- **`quick-fix`** bleibt bei `developer`, unabhängig von der Komplexität.
- **Entwickler-Stufen inaktiv:** Alles geht an `developer`, wie heute. Die Matrix wird nicht gerendert.

*Matrix und Klammer.* „Klammer-Funktionen“ meint `model_range` (im Template wörtlich „Taskgröße → Tier-Klammer“, `orchestrator.md:201`, ADR 0010) und ihre Verwandten `tier_override` und die geplanten Grenzen `min_tier`/`max_tier` (Nutzerentscheidung 18). Die Prüfung ergibt:

- Die Klammer kann Größe mal Komplexität **nicht** selbst ausdrücken. Sie liest die feste `size_class` der Rolle, und keine Entwicklerrolle hat eine.
- Am Ende entsteht genau eine Modellstufe: Die Rolle gibt die Basis, die Klammer begrenzt sie, `tier_override` ersetzt sie für einen Dispatch. Nichts wird addiert.
- Die Klammer kann der Matrix aber widersprechen. Darum prüft der Sync: Hat eine Rolle der Matrix eine `size_class` und senkt `model_range` ihre Stufe unter die der Rolle, erscheint `routing.matrix-clamped` (WARNING) mit beiden Werten.
- `tier_override` ersetzt keine Rollenwahl. Es bleibt für die Eskalation innerhalb einer Rolle.

| Beispiel | Heute | Künftig | Klammer (empfohlene Werte) |
|---|---|---|---|
| Auth-Fix, 2 Dateien: S, C4 | `junior-developer` (fast) lehnt ab, dann ein zweiter Lauf auf höherer Stufe | `senior-developer` (powerful), ein Lauf | ohne `size_class` wirkungslos. Mit `size_class: S` am Senior würde sie auf `balanced` senken; das meldet die Warnung |
| Import in 15 Dateien umbenennen: L, C1 | `senior-developer` (powerful) | `developer` (balanced) | `balanced` liegt in der L-Klammer `balanced`–`max`, nichts ändert sich |
| Auth-Fix wie oben, Senior scheitert zweimal | `principal-developer` über das Gate (`orchestrator.md:163`) | gleich | ohne `size_class` wirkungslos |
| Auth-Fix wie oben, betrifft plötzlich viel mehr Dateien | Rolle bleibt, `tier_override: max` mit `reason` und `metric` (`:212`) | gleich | Override muss innerhalb der Klammer liegen, falls eine gesetzt ist |

*Kosten je Zelle*, verglichen mit der heutigen Größentabelle. In `bugfix` und `refactor` arbeitet heute immer `developer` (balanced):

| Zelle | gegen heutige Größentabelle | gegen festen `developer` in Pipelines |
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
| S oder M mit F7 (Schnittstelle, Datenmodell, mehrere Teilsysteme) | heute als XL an `principal-developer` (max), künftig höchstens `senior-developer` (powerful), rein ergänzend `junior-developer` oder `developer`: höchstens gleich teuer | bei C3 und C4 teurer, sonst wie die Zeilen oben |
| Nachsehen bei direktem Auftrag, wenn Ursache oder Umfang fehlen (IC-17) | ein zusätzlicher Lauf auf `fast` (`bug-feature-analyzer` oder `explorer`), höchstens einer je Aufgabe | keiner; die Analyse-Stage liefert die Angabe |
| `_rating.md` lesen | rund 1.900 bis 2.100 Tokens je Orchestrator-Kontext | gleich |

Auf Claude im Preset „Normal“ sind `powerful` und `max` dasselbe Modell; dort kostet `principal` nicht mehr als `senior`.

*Eine Quelle.* Aus dem Manifest gefüllt werden: die Matrix in §4, `_rating.md`, die Entwickler-Zeilen `orchestrator.md:157-161` (entfallen; die Bedingung für `principal-developer` bleibt als Satz), die Spalte „Developer tier“ (`:188-193`, entfällt; Konzept-Agenten je Größe bleiben), Regel 3 „In doubt“ (`:176-184`) und die Kriterien in `junior-developer.md` und `senior-developer.md`. Der Junior prüft künftig: „höchstens S, und kein Kriterium einer Klasse trifft zu, für die die Matrix eine höhere Rolle nennt“ (im Framework C3 und C4), mit denselben Fragen. In zwei Punkten wird er lockerer. Heute lehnt er jede Versionsänderung ab (`junior-developer.md:41`); künftig darf er Routine-Updates übernehmen, neue Abhängigkeiten und Major-Updates weiterhin nicht. Heute lehnt er jede Änderung an API oder Schema ab (`:42`); künftig darf er rein ergänzende übernehmen, etwa einen freiwilligen Parameter, solange keine Datei unter `sensitive` oder `contract` fällt. Sonst gingen solche Aufgaben an ihn und kämen zurück. `orchestrator.md:172` (`effort-estimator` bei Gleichstand) gilt nicht mehr für Entwickler-Stufen.

*Aufteilung zur Complexity-Spec:* Diese Spec bestimmt die Stufe C je Aufgabe und daraus die Rolle. Die Complexity-Spec nutzt dieselbe Stufe später, um innerhalb der Rolle das Modell zu wählen. Beides zusammen senkt bei C1 doppelt: erst die Rolle, dann das Modell. Wer das nicht will, setzt dort `min_tier: balanced` für `developer`.

**Auswertung**

```python
# scripts/lib/routing_selection.py
@dataclass(frozen=True)
class SelectionResult:
    roles: tuple[str, ...]            # aktive Spezialisten ohne Doppelte, Sicherheitsrollen zuerst
    inactive: tuple[str, ...]         # getroffene, aber inaktive Rollen
    undecided: tuple[str, ...]        # Regel-IDs mit "when", über die das LLM entscheidet
    reasons: Mapping[str, str]        # Rolle -> Regel-ID oder Zelle, etwa "matrix:S/C4"
    complexity: str | None            # wirksame Stufe nach Pfaduntergrenze, nur bei pick: one

def select_specialists(
    model: RoutingModel, selection: str, *,
    files: Sequence[str], size: str | None = None, complexity: str | None = None,
) -> SelectionResult: ...

def check_rating(model: RoutingModel, line: str, *, files: Sequence[str] = ()) -> list[str]: ...
    # Verletzungen der Bewertungszeile je nach via (IC-17); leere Liste = formal in Ordnung
```

„Sicherheitsrollen“ sind die aus `security-critical-roles`; danach zählt die Regelreihenfolge. Ist bei `pick: one` keine Rolle einer passenden Regel aktiv, gilt die nächste passende Regel. `roles` nennt dort das Ergebnis für den Fall, dass keine offene `when`-Regel zutrifft. Eine leere Dateiliste trifft keine Regel mit `paths` oder `path-groups`. Fehlt `size`, gilt M; fehlt `complexity`, gilt der Standard C2, jeweils nach oben korrigiert durch die Pfaduntergrenze. Leere `roles` heißt immer: Die Stage-Rolle übernimmt. Die Funktion nimmt nie einen Anfragetext entgegen; die Komplexität bekommt sie als fertige Stufe.

**Rückfall:** Ist ein Spezialist inaktiv, übernimmt die Stage-Rolle dessen Teil. Das ist an drei Stellen sichtbar: `_selections.md` führt inaktive Rollen als „hier nicht aktiv“, der Review-Bericht nennt die ohne Spezialist geprüften Gebiete, und der Sync gibt eine INFO-Zeile aus. Ist `security-auditor` inaktiv, ist es eine WARNING, sofern die Auswahl `review` in einer aktiven Pipeline verwendet wird.

**In diesem Repo** sind derzeit keine der fünf Review-Spezialisten aktiv. Ohne Aktivierung ändert sich an seinen Reviews nur, dass die Lücke sichtbar wird.

### IC-13: Auswahlen in Pipelines

Zwei neue, optionale Felder an einer Stage:

| Feld | Bedeutung |
|---|---|
| `select: <auswahl>` | erlaubt bei `sequential`, `loop`, `plan-driven` und `conditional`; in anderen Modi ein Fehler |
| `rework_from: <stage-id>` | nur bei `loop`: Nachbesserungen gehen an die Rolle, die in dieser Stage die betroffene Datei geändert hat. Ist das unklar, an den `generator`. Das gilt auch, wenn der `generator` aus einem `loop_ref`-Paar stammt; er ist dann nur noch Rückfall |

```yaml
# config/role-defaults.yaml, Pipeline bugfix
    - id: fix
      agent: developer            # Rückfall
      task: Bugfix implementieren
      mode: sequential
      select: implement
    - id: review
      agent: code-reviewer
      mode: loop
      select: review
      rework_from: fix
      loop: {generator: developer, critic: code-reviewer, max_iterations: 2}
```

**Bedeutung je `pick`:**

- **`one`:** Die gewählte Rolle führt die Stage statt `agent` aus.
- **`all`:** Die Spezialisten arbeiten zuerst. Danach arbeitet die Stage-Rolle, bekommt deren Ergebnisse, entfernt Doppeltes und verantwortet das Gesamturteil. Bei `loop` ist das der `critic`.
- **Rolle aus dem Plan.** `**Agent:**` ist je Task Pflicht (`writing-plans.md:43`, `planner.md:82`), und M bis XL brauchen einen Plan. Ohne Regel könnte der Plan also Matrix und Pfaduntergrenze umgehen. An **jeder** Stage mit `select: implement`, ob `plan-driven` oder `sequential` wie `concept-driven-dev/implement`, gilt deshalb je Task:

  | Der Plan nennt | Es gilt |
  |---|---|
  | eine Entwickler-Stufe unter der Zelle | die Zelle, `via=matrix`; der Bericht nennt beide Rollen |
  | eine Entwickler-Stufe gleich oder über der Zelle | der Plan, `via=plan` |
  | einen Spezialisten der Auswahl, Klasse unter C3 | der Plan, `via=plan` |
  | einen Spezialisten der Auswahl, Klasse C3, C4 oder mit dieser `base` | die Matrix, `via=matrix`; außer eine passende Projektregel nennt ihn auch dort (`via=rule:<id>`) |
  | eine bekannte Rolle, die weder Entwickler-Stufe noch Mitglied der Auswahl ist (etwa `tester`, `documenter`, `git`) | bleibt wie geplant; der Task ist keine Umsetzung im Sinn der Matrix und braucht keine Bewertungszeile |
  | eine unbekannte oder inaktive Rolle, `orchestrator` oder eine Rolle, die `allowed_agents` des Projekts ausschließt | die Auswahl (im Rahmen von `allowed_agents`), zuletzt `fallback_agent` |

  „Zelle“ meint die Rolle nach `fallback`, also auch nach der Bedingung für `principal-developer`. „Unter“ und „über“ folgen dem Feld `model` der Rolle im Rollenregister in der vorhandenen Reihenfolge `nano` < `fast` < `balanced` < `powerful` < `max` < `ultra` (`tier_mapping.py:23`), ohne Overrides. Eine vom Nutzer genannte Rolle bleibt immer, ebenso eine feste Projektrolle an der Stage (Fall 14); beide tragen `via=stage`. Der Planner darf weiter eine Rolle nennen, und `planner.md` bleibt unverändert: Seine Angabe ist ein Vorschlag, den der Orchestrator vor dem Dispatch nach dieser Tabelle prüft.
- **`plan-driven`:** `allowed_agents` entfällt im Framework an Stages mit `select`. Setzt ein Projekt es weiterhin, schränkt es die Auswahl und die Rollen aus dem Plan ein. In `feature-lifecycle` ändert sich dadurch etwas: Heute geht ein geplanter Task für `documenter` oder `git` wegen der Liste (`role-defaults.yaml:2828-2832`) an `fallback_agent`; künftig bleibt er bei der geplanten Rolle. Drei Stellen müssen mit, sonst wäre auch eine unbekannte Rolle oder `orchestrator` erlaubt:
  - `validate_plan_ref` (`pipelines.py:724-780`, unter `scripts/` heute ohne Aufrufer) prüft bei leerer Liste nichts. Ohne `allowed_agents` bekommt sie als Liste alle bekannten, aktiven Rollen außer `orchestrator`, sonst die des Projekts.
  - Der Renderer (`:1352-1355`) schreibt bei leerer Liste „Keine allowed_agents-Restriktion“. Bei `select` schreibt er „Entwickler und Spezialisten nach Auswahl `implement`; andere aktive Rollen wie geplant; unbekannte oder `orchestrator` → Auswahl, sonst `<fallback>`“.
  - `orchestrator.md:42` verweist für S auf `plan-driven.allowed_agents`; künftig auf §4.
  - Nennt ein Plan `principal-developer`, gilt zusätzlich die Eskalationsbedingung aus §4. Ist sie nicht erfüllt, gilt `fallback` der Matrix. „In der Auswahl vorkommen“ umfasst Regeln, Matrix und `fallback`.

**Projekt-Overrides an einer Stage.** `apply_overrides` mischt nur flach (`pipelines.py:233-235`). Ein Projekt, das heute nur `stages.fix.agent: my-developer` setzt, würde das neue `select` erben, und seine ausdrückliche Rolle wäre nur noch Rückfall. Deshalb gilt:

- **Andere Rolle, kein geerbtes `select` (6a):** Weicht die Stage-Rolle des Overrides vom Framework-Wert **ab** und nennt er kein `select`, entfällt das geerbte `select`. Steht dort derselbe Wert, bleibt es. Verglichen wird bei `loop` nur der `critic`, sonst `agent`. Bei `refactor/review` steht heute `agent: developer`; wer das berichtigt, verliert `select` also nicht.
- **Anderer `generator`, kein geerbtes `rework_from` (6a):** gleiche Regel. Verglichen werden die aufgelösten Rollen, also auch über `loop_ref`; `apply_overrides` bekommt dafür die Reflexionspaare als optionalen Parameter.
- **`loop` und `loop_ref` schließen sich aus (1c):** Setzt der Override das eine, entfällt das geerbte andere. Setzt er beide, ist das beim Speichern sofort und beim Sync nach der Übergangsfrist ein Fehler (IC-16).
- **`null` entfernt jedes geerbte Stage-Feld (1c),** schon beim Mischen. Heute bliebe `None` stehen; `condition: null` ließe `_stage_dod_flag_inactive` abstürzen (`pipelines.py:388-389`).
- **Verschachtelte Felder** (`loop`, `condition`, `plan-driven`) ersetzt ein Override weiterhin als Ganzes. `loop: {max_iterations: 5}` verliert also Rollen; die Prüfung in IC-16 meldet das. Die UI schreibt solche Felder immer vollständig.
- Wer beides will, setzt `agent` und `select` gemeinsam.

**Kosten eines Reviews:**

- Gleichzeitig laufen höchstens `max-parallel-agents` Spezialisten (Standard 2, Obergrenze 5, `config.py:160-161`). Weitere laufen in der nächsten Welle. Es wird keiner weggelassen.
- Reihenfolge der Wellen: zuerst Rollen aus `security-critical-roles`, dann Regelreihenfolge.
- Ab der zweiten Runde laufen: Spezialisten mit offenen Befunden, Rollen, deren Regel nach der Nachbesserung zum ersten Mal zutrifft, Rollen aus `security-critical-roles`, deren Regel eine in der Nachbesserung geänderte Datei trifft, und die Stage-Rolle.
- Das Framework löst höchstens fünf Spezialisten aus. Jeder kostet einen eigenen Agentenlauf.
- Beispiel `Form.tsx` mit allen Spezialisten: drei Läufe in Runde 1 (`frontend-reviewer`, `ui-reviewer`, `code-reviewer`). Mit einer Nachbesserung und Runde 2 werden es fünf bis sieben. `security-auditor` kommt nur bei heiklen Pfaden und Dateien der Lieferkette dazu, also auch bei jedem Paket-Update; dann sind es vier in Runde 1 und sieben bis neun insgesamt, sofern die Nachbesserung wieder eine solche Datei trifft. Meldet `code-reviewer` fehlende Spezialisten, kommen einmalig diese und ein weiterer `code-reviewer`-Lauf hinzu.

**Woher Dateien und Größe für `review` kommen:** Die umsetzende Rolle nennt geänderte Dateien in `ARTIFACTS`. Der Orchestrator wählt danach anhand der Tabelle und gibt den Spezialisten die Pfade mit, weil die Reviewer kein Bash haben. `ARTIFACTS` ist beim `developer` heute optional und kann unvollständig sein. Deshalb prüft `code-reviewer`, der `git diff` ausführen kann, die Auswahl gegen den echten Diff und meldet Lücken im neuen Feld `MISSING_SPECIALISTS`. Er nennt dort auch Spezialisten, die nach dem **Inhalt** des Diffs nötig sind, obwohl kein Pfad sie auslöst, vor allem `security-auditor`.

- Solange das Feld nicht leer ist, ist das Urteil **vorläufig** und beendet die Stage nicht.
- Der Orchestrator startet die fehlenden Rollen und danach `code-reviewer` noch einmal. Dieser Nachlauf passiert höchstens einmal je Stage und zählt nicht als Review-Runde.
- Fehlt danach immer noch eine aktive Sicherheitsrolle, lautet das Urteil `BLOCKED`. Andere Lücken stehen im Bericht. Inaktive Rollen gelten nicht als fehlend.

**Woher Dateien und Größe für `implement` kommen:** Vor der Umsetzung ist noch nichts geändert. Die Quelle hängt an der Pipeline:

| Pipeline | Erwartete Dateien | Größe |
|---|---|---|
| `concept-driven-dev` | `Files:`-Block des Plans je Task; ohne Plan die Liste aus `explore` | Klasse aus `classify`, je Task aus dessen Dateizahl |
| `feature-lifecycle` | `Files:`-Block des Plans je Task; ohne Plan keine | wie oben; ohne Plan Einstufung des Orchestrators |
| `refactor` | Liste aus `analyze` | Einstufung des Orchestrators; nennt `analyze` mehr Dateien, gilt die größere Klasse |
| `bugfix` | Liste aus `root-cause`; der Auftrag der Stage wird um „betroffene Dateien nennen“ ergänzt | ebenso, mit `root-cause` |
| `quick-fix` | nicht nötig, `developer` ist fest | nicht nötig |
| direkter Auftrag | im Auftrag genannte Pfade | Einstufung des Orchestrators; fehlt Umfang oder Ursache, einmal nachsehen (IC-17): Umfang selbst oder mit `explorer`, Ursache mit `bug-feature-analyzer` |

- Der Orchestrator stuft Aufträge schon heute vor dem Dispatch nach S bis XL ein (`orchestrator.md:68,186-193`). Das bleibt die Quelle der Größe.
- **Ohne verlässliche Dateiliste** werden Pfadregeln übersprungen, und die Matrix entscheidet. Verlässlich heißt: Die Liste stammt aus der genannten Quelle und besteht aus konkreten Pfaden. Geschätzte Dateien zählen nicht.
- Die Komplexität bestimmt der Orchestrator nach IC-12, mit denselben Quellen.

**Direkte Aufträge:** „Reviewe meinen PR“ oder eine S-Aufgabe läuft ohne Pipeline. Dafür bekommt der Orchestrator einen Satz, der zugleich die Marken in den Pipelines erklärt, sinngemäß: „Direkte Reviews und Umsetzungen sowie Stages mit `Auswahl:` → Rollen nach `<Pfad>/_selections.md`.“ In Stufe 6a nennt er nur Reviews, 6b ergänzt die Umsetzung. Stages ohne Marke, etwa in `quick-fix`, bleiben bei ihrer festen Rolle. Für direkte Umsetzungen gilt dieselbe Matrix; sie steht in §4 und ersetzt dort die Größentabelle. Nennt ein Review-Auftrag keine Pfade, läuft zuerst `code-reviewer`, ermittelt die Dateien aus dem Diff und meldet fehlende Spezialisten; danach laufen diese und einmal abschließend `code-reviewer`. Das kostet genau einen Lauf mehr als mit genannten Pfaden. Stage-Rolle ist dann die Rolle, an die der Auftrag ohne Auswahl ginge. Der Satz kostet rund 135 Bytes und ist im Budget enthalten (IC-10). Er entfällt, wenn der Provider keine `_selections.md` bekommt.

**Alte Spezialistentabelle entfällt:** `code-reviewer.md:206-223` führt eine eigene Themen-Tabelle und startet Spezialisten **nach** dem eigenen Durchgang und nur bei Bedarf. Das ist das Gegenteil dieses Ablaufs. Tabelle und Bedingung werden durch einen Verweis auf `_selections.md` und die Regel „Spezialisten zuerst, du fasst zusammen“ ersetzt.

**Kontrolle per Skript (Nutzerentscheidung 11):**

| | Provider mit Shell (`subagent-shell` gesetzt) | Provider ohne Shell |
|---|---|---|
| Erste Auswahl | LLM anhand der Tabelle | gleich |
| Kontrolle durch `code-reviewer` | führt `scripts/select_specialists.py --base <ref>` aus und übernimmt die fehlenden Rollen | vergleicht die geänderten Dateien selbst mit der Tabelle |
| Verlässlichkeit | Dateiregeln sicher erfüllt, `when` und Inhalt nicht | hängt am LLM |

Das Skript (rund 40 Zeilen) wertet nur die Auswahl `review` aus, nimmt nur eine Git-Basis entgegen und gibt nur Rollen, Regeln und Dateien aus. In Projekten liegt es im Submodul; den Pfad setzt der Sync ein.

**Ausgabe:** `sync_pipeline_detail_files` (`pipelines.py:1382-1458`) schreibt zusätzlich `_selections.md` in dasselbe Verzeichnis und führt sie im verwalteten Index. Die Datei entsteht bei jedem Provider, der Pipeline-Details bekommt, auch wenn keine aktive Pipeline `select` nutzt, weil direkte Aufträge sie brauchen. Sie enthält die Nutzungsregeln dieses Abschnitts, die Pfadgruppen und je Auswahl eine Tabelle. Ab 6b entsteht daneben `_rating.md` mit dem Raster (IC-17), unter denselben Bedingungen.

```
## review: alle passenden, dann Stage-Rolle
| Dateien / Größe / Fall | Rollen |
| **/*.{tsx,jsx,vue,svelte,css,scss,html} | frontend-reviewer, ui-reviewer |
Hier nicht aktiv: database-reviewer (Stage-Rolle übernimmt)
```

An der Stage steht nur eine kurze Marke, etwa „Auswahl: `review`“. Den Pfad nennt der globale Satz.

**Entwickler-Stufe nur noch einmal (6b):** §4 zeigt die Matrix aus dem Manifest, §0 (Zeile 42) verweist darauf. Der Tier-Fließtext in `concept-driven-dev` entfällt. Welche Stellen ersetzt werden, steht in IC-12.

**Änderungen an den Pipelines:**

| Pipeline | 6a: Review | 6b: Umsetzung |
|---|---|---|
| `bugfix` | `review`: `select: review`, `rework_from: fix` | `fix`: `select: implement` |
| `quick-fix` | keins, wie heute | unverändert `developer` |
| `refactor` | `review`: `select: review`, `rework_from: implement` | `implement`: `select: implement` |
| `concept-driven-dev` | `review-req` und `review-quality`: `rework_from: implement`; `review-quality`: `select: review` | `implement`: `select: implement`; ersetzt den Tier-Fließtext |
| `feature-lifecycle` | keins (Nutzerentscheidung 12). Die Beschreibung, die heute ein Review verspricht, wird berichtigt | `implement`: `select: implement` statt `allowed_agents` |

`se-cascade`, `docs-update` und `concept-development` bleiben unverändert.

Bearbeiten und Prüfen von Pipelines beschreibt IC-16.

**Vorher und nachher.** Diese Fälle sind zugleich Abnahmetests (AC-37). Angenommen sind aktive Spezialisten und Entwickler-Stufen und Komplexität C2, außer wo anders vermerkt:

| # | Auswahl, Dateien, Größe | Heute | Künftig |
|---|---|---|---|
| 1 | review: `src/ui/Form.tsx` | `code-reviewer` | `frontend-reviewer`, `ui-reviewer`, dann `code-reviewer` |
| 2 | review: `db/migrations/0042_add.sql` | `code-reviewer` | `security-auditor`, `database-reviewer`, dann `code-reviewer` |
| 3 | review: `app/services/billing.py` | `code-reviewer` | `backend-reviewer`, dann `code-reviewer` |
| 4 | review: `docs/guide.md` | `code-reviewer` | `code-reviewer` |
| 5 | wie 1, `frontend-` und `ui-reviewer` inaktiv | `code-reviewer`, ohne Hinweis | `code-reviewer`; Bericht nennt die Lücke |
| 6 | implement: `src/ui/Form.tsx`, M, in `bugfix` | `developer` | `frontend-component-engineer` |
| 7 | implement: `src/ui/Form.tsx` und `app/api.py`, M | `developer` | `developer` (nicht alle Dateien passen) |
| 8 | implement: zwölf Python-Dateien, L, in `bugfix` | `developer` | `senior-developer` |
| 9 | implement: Umbau, L, C2 (`restructure`), in `refactor` | `developer` | bei „Umbau ohne Verhaltensänderung“ `refactoring-specialist`, sonst `senior-developer`; Auswertung meldet `refactoring` als offen |
| 10 | implement: S, `junior-developer` inaktiv | `developer` | `developer` |
| 11 | implement: keine Dateiliste, M, in `bugfix` | `developer` | `developer` (Pfadregeln übersprungen) |
| 12 | Nachbesserung nach Fall 6 | `developer` | `frontend-component-engineer` |
| 13 | direkter Auftrag „Reviewe meinen PR“, `src/ui/Form.tsx` | `code-reviewer` | mit genannten Pfaden wie Fall 1; ohne Pfade zuerst `code-reviewer`, dann wie Fall 1 |
| 14 | Projekt setzt nur `stages.fix.agent: my-developer`, L | `my-developer` | `my-developer` |
| 15 | direkte Umsetzung: `src/auth/login.ts`, S | `junior-developer`, der ablehnt; zweiter Lauf | `senior-developer` (Pfad ergibt C4) |
| 16 | implement: 15 Dateien umbenennen, L, C1, direkt | `senior-developer` | `developer` (Regel `refactoring` gilt nur bei C2) |
| 17 | review: `src/auth/login.ts` | `code-reviewer` | `security-auditor`, dann `code-reviewer` |
| 18 | review: `docs/guide.md`, DoD `security-audit: true` | `code-reviewer`; Audit vor dem Release | unverändert |
| 19 | implement: `src/ui/LoginForm.tsx`, S, in `bugfix` | `developer` | `senior-developer` (C4 geht vor Spezialist) |
| 20 | implement: `config/app.schema.json`, S, direkt | Prozess XL wegen F7, `principal-developer` | Prozess unverändert, Rolle `senior-developer` |
| 21 | review: `package-lock.json` und `.github/workflows/ci.yml` | `code-reviewer` | `security-auditor`, dann `code-reviewer` |
| 22 | wie 17, Projekt setzt `select: null` an der Review-Stage | `code-reviewer` | `code-reviewer`; WARNING bei jedem Sync |
| 23 | implement: `package.json` und `package-lock.json`, Routine-Update, S, direkt | `junior-developer`, der ablehnt; zweiter Lauf | `junior-developer` (C2; `delivery` hebt nicht an) |
| 24 | implement: „Import bricht ab, weil `rows` None ist“, `src/import/reader.py`, S, direkt | `junior-developer` | `junior-developer` (C2, `behaviour`) |
| 25 | wie 24, aber „Ursache auch nach Analyse unbekannt“ (Analyse durch `bug-feature-analyzer`), C3 | `junior-developer` | `senior-developer` (`unclear-cause`) |
| 26 | Projektklasse `x-C2b` aus IC-17, S, ein fremder Dienst wird angebunden | `junior-developer` | `developer` (geänderte Zelle); ohne diese Zelle `senior-developer`, geerbt von C3 |

### IC-14: Admin-UI, volle Verwaltung

**Ansichten** unter „Routing“:

| Ansicht | Zeigt | Kann |
|---|---|---|
| Übersicht | Zahl der Rollen, Intents, Auswahlen, Pipelines; Quellen mit Status; Verletzungen; Sync-Stand | zu jedem Befund springen |
| Rollen | alle Felder mit Herkunft je Feld (Framework, Plugin, Skill, Projekt) | anlegen eines Routing-Eintrags für eine vorhandene Rolle, ändern, zurücksetzen, auf `name_only` stellen |
| Intents | Vokabular und zugeordnete Rollen | anlegen, umbenennen, löschen, zuordnen; Löschen eines benutzten Intents wird abgelehnt |
| Spezialisten | Auswahlen und Regeln in Auswertungsreihenfolge, inaktive Rollen markiert | Regeln anlegen, ändern, sortieren, abschalten; neue Auswahl; Pfadgruppen; je Auswahl die Liste der Stages, die sie nutzen |
| Einstufung | Klassen in Reihenfolge, Raster mit Beispielen, Matrix als Tabelle mit Herkunft je Zelle (Framework, geerbt von `base`, Projekt, veraltet) | Klasse anlegen, verfeinern, löschen; Kriterien und Beispiele ändern; Zelle ändern oder zurücksetzen; Standard wählen. `replaces` füllt die UI selbst. Eigene Namen bekommen `x-` automatisch. Leere Zellen sind markiert, Speichern ist dann gesperrt |
| Pipelines | Signale, Stages, verwendete Auswahlen, Grund für ausgefallene Pipelines | öffnet den einen Pipeline-Editor aus IC-16 an der passenden Stage; kein zweiter Editor |
| Lücken und Kollisionen | siehe unten | Kollision bestätigen, zum Eintrag springen |
| Wohin? | Ergebnis und Begründung für eine Anfrage oder Dateiliste | Szenario aus der Eingabe anlegen |
| Simulation | IC-15 | prüfen, starten, vergleichen |

**„Wohin?“ und seine Grenzen**

- **Dateiliste** (eingefügt oder aus `git diff --name-only <basis>`), Größe, Komplexität und Auswahl ergeben ein eindeutiges Ergebnis aus `select_specialists`, mit Regel und Quelle je Rolle. Offene `when`-Regeln stehen daneben mit dem Hinweis, dass das LLM darüber entscheidet.
- **Anfragetext** ergibt nur Trefferlisten: welche Trigger im Text vorkommen, welche Rollen und Pipelines dadurch infrage kommen und welche Regel aus IC-8 (`not_for`, Priorität) zu prüfen wäre. Darüber steht fest: „Das Ziel wählt das LLM.“ Die UI zeigt nie ein Ziel als Ergebnis. Wer es wissen will, startet eine Simulation.
- Beides rechnet auch mit ungespeicherten Änderungen.

**Lücken:** Keyword-Rollen ohne deutsches oder englisches Beispiel oder ohne Szenario; Intents ohne Rolle; Regeln und `delegate_to`-Ziele auf inaktive Rollen; Auswahlen, die keine Stage benutzt; Dateien des Repos (`git ls-files`), die in `review` von keiner Regel erfasst werden, gruppiert nach Endung. Lücken sind Hinweise, keine Fehler.

**Was wird wohin geschrieben**

| Änderung | Framework-Repo, Ziel „Framework-Standard“ | Framework-Repo, Ziel „nur dieses Projekt“ | Projekt (`project_admin`) |
|---|---|---|---|
| Rollenfelder des Manifests | `config/routing/manifest.yaml` | `routing-overrides` | `routing-overrides`; Manifest: HTTP 403 |
| Intents (Vokabular) | `config/routing/manifest.yaml` | nicht möglich, nur im Framework | nur lesen; Manifest: HTTP 403 |
| Framework-Auswahlen und -Regeln | `config/routing/manifest.yaml` | Regel abschalten: `routing-overrides.selections` | Regel abschalten: `routing-overrides.selections`; Manifest: HTTP 403 |
| Matrix-Zelle, Standardklasse | `config/routing/manifest.yaml` | `routing-overrides` (`cells`, `complexity.default`) | `routing-overrides`; Manifest: HTTP 403 |
| Klassen und Raster | `config/routing/manifest.yaml` | `routing-extensions.complexity` | `routing-extensions.complexity`; Manifest: HTTP 403 |
| Pfadgruppen | `config/routing/manifest.yaml` | Muster ergänzen: `routing-extensions.path-groups` | Muster ergänzen: `routing-extensions.path-groups` |
| Rechte- und Modellfelder einer Rolle | vorhandene Ansicht für `role-defaults.yaml` | `routing-overrides` | `routing-overrides` |
| Zusätzliche Trigger und Regeln, neue Auswahl | direkt im Manifest | `routing-extensions` | `routing-extensions` |
| Pipeline-Felder | `role-defaults.yaml` über den vorhandenen `PipelineService` | `quality-pipelines.overrides` | `quality-pipelines.overrides` |
| Kollision bestätigen | Baseline von Hand | `routing-overrides.resolved-collisions` | `routing-overrides.resolved-collisions` |
| Szenarien | `catalog.manual.yaml` | `.meta-config/routing-scenarios.yaml` | `.meta-config/routing-scenarios.yaml` |

Im Framework-Repo wählt der Nutzer oben das Ziel: „Framework-Standard“ oder „nur dieses Projekt“. Voreinstellung ist „nur dieses Projekt“.

**Speichern:** Entwurf → Prüfen → Vorschau mit zwei Vergleichen (YAML-Datei und erzeugter Routing-Text) → Speichern → „Sync nötig“. Speichern ist nur ohne Verletzung möglich. Hat sich die Datei seit dem Laden geändert, antwortet der Server mit HTTP 409 (Vergleich über einen Inhalts-Hash) und der Entwurf bleibt erhalten.

**Kommentare und Reihenfolge**

- **Manifest:** `RoleDefaultsEditor.update_section` (`admin-server.py:4106-4173`) schreibt schon heute nur geänderte Kinder eines Abschnitts neu. Der Editor bekommt den Dateipfad als Parameter und wird für `intents`, `roles`, `selections`, `path-groups` und `complexity` wiederverwendet. Kommentare und Reihenfolge unveränderter Einträge bleiben. **Kommentare innerhalb eines geänderten Eintrags gehen verloren.** „Eintrag“ ist das direkte Kind eines Abschnitts (`admin-server.py:4003-4021`): eine Rolle, ein Intent, aber auch eine **ganze Auswahl**. Wer in der UI eine Regel von `review` ändert, schreibt alle Regeln von `review` neu, samt Verlust ihrer Kommentare. Kommentare im Manifest stehen deshalb über einem Eintrag, nicht darin. Ein Patch je Regel ist nicht vorgesehen; die Bestätigung unten macht den Verlust sichtbar.
- **`project.yaml`:** `patch_top_level` (`yaml_patch.py:138`) lässt unveränderte Abschnitte byteidentisch. Kommentare im geänderten Abschnitt gehen verloren.
- Würde ein Kommentar verloren gehen, zeigt der YAML-Vergleich ihn als entfernt, und das Speichern braucht eine eigene Bestätigung. Dafür dienen die vorhandenen Bausteine `assert_roundtrip_preserved` und `allow_lossy`. Für die Routing-Abschnitte in `project.yaml` wird die Prüfung neu eingeschaltet; heute greift sie bei erfolgreichem Abschnitts-Patch nicht (`admin-server.py:2198-2204`).
- Jedes Schreiben legt wie heute eine Sicherung an.

**API** (alle hinter der vorhandenen Anmeldung, in `scripts/lib/admin_routing.py`):

| Endpunkt | Zweck |
|---|---|
| `PUT` / `DELETE /api/routing/manifest/{roles,intents,selections,path-groups}/<name>`, `PUT /api/routing/manifest/complexity` | ein Eintrag des Manifests; nur `super_admin`; mit `base_hash`. Löschen eines benutzten Eintrags: HTTP 409 mit Liste der Nutzer |
| `POST /api/routing/preview` | erweitert um beide Vergleiche, Kollisionen und Größe |
| `POST /api/routing/explain` | „Wohin?“: `{files, size, complexity, selection}` oder `{task}`, optional mit Entwurf; schreibt nichts |
| `GET /api/routing/gaps` | Lücken |

`admin-server.py` behält nur die Weiterleitung auf das Modul. `RoutingService` zieht dorthin um. Das JavaScript der Ansicht liegt in `docs/ui/admin-routing.js` und wird über genau eine feste Route ausgeliefert, weil der Server heute nur `admin-ui.html` ausliefert.

**Überschneidung mit #1273:** Diese Auslagerung ist das erste Teilstück der dort geplanten Aufteilung und kann deren Muster setzen. Wer zuerst umsetzt, legt das Modulmuster fest; andere Bereiche werden hier nicht verschoben.

**Frühere Kürzungen, neu bewertet:**

| Kürzung | Jetzt |
|---|---|
| Intent-Editor | gestrichen als Kürzung, kommt in Stufe 8 |
| Pipeline-Signale nur in YAML | kommt in Stufe 1c (IC-16) |
| Neue Direkt-Dispatch-Rollen per Override | bleibt draußen; die Texte gehören zur Rolle |
| Skill- und Plugin-Fragmente bearbeiten | bleibt draußen; geprüfte Register |
| Automatischer Sync | bleibt draußen (Nutzerentscheidung 5) |
| Grafischer Pipeline-Designer, neue Rollen anlegen | bleibt draußen; kein Routing-Thema |

### IC-15: Simulation

**Drei Fragen, drei Stufen der Gewissheit:**

| Ebene | Beantwortet | Kosten | Wo |
|---|---|---|---|
| Regeln (deterministisch) | Welche Spezialisten wählt eine Dateiliste? Ist das erwartete Ziel aktiv und in der Tabelle? Spricht die Trigger-Lage für das richtige Ziel? | keine | CI, CLI, UI |
| Semantisch | Wohin leitet ein echtes Modell die Anfrage? | Modellaufrufe | nur auf Start |
| Betrieb | Entscheidet der Orchestrator im echten Projekt gleich? | – | wird **nicht** gemessen; er hat dort mehr Kontext |

**Katalog.** Es bleibt der vorhandene unter `tests/routing-llm-eval/roles/` (heute 603 erzeugte und 64 gepflegte Fälle). Neue, optionale Felder:

```yaml
cases:
  - id: m-design-system-de
    lang: de
    category: collision
    task: "Entwirf die Architektur für den neuen Import."
    files: [src/import/reader.py]            # optional; wird der Anfrage angehängt
    expected:
      target: concept-architect
      accept: [senior-developer]             # auch in Ordnung
      not: [ui-ux-designer]                  # Gegenbeispiel
      tier_escalation: false
    reason: "Systementwurf, keine Oberfläche"
  - id: s-review-tsx
    category: selection                      # nur Regelebene
    selection: review
    files: [src/ui/Form.tsx]
    expected:
      specialists: [frontend-reviewer, ui-reviewer]
  - id: s-implement-auth
    category: selection
    selection: implement
    files: [src/auth/login.ts]
    size: S                                  # optional, ebenso complexity
    expected:
      specialists: [senior-developer]
```

- `schema: 1` steht künftig im Kopf; ohne Angabe gilt 1. Alte Fälle bleiben gültig.
- Projekte legen eigene Fälle in `.meta-config/routing-scenarios.yaml` an. Ihre IDs beginnen mit `x-`; doppelte IDs sind ein Fehler.
- `task` darf nicht mit `-` beginnen. Der Text wird heute als letztes Argument übergeben (`run_role_routing_eval.py:867`), und die Wrapper lesen `--agent=…` darin als Rolle (`provider-claude.sh:30-45`, `provider-opencode.sh:41-56`). Der Validator lehnt solche Texte ab. Zusätzlich übergibt der Runner ein `--` vor dem Text, nach dem die Wrapper nichts mehr als Option lesen.
- `core: true` kennzeichnet die 24 Kernfälle, `heldout: true` zurückgehaltene Fälle (siehe Stufe 5).
- Selection-Fälle nennen in `active_roles` optional, welche Rollen als aktiv gelten. Ohne Angabe gelten im Framework alle Rollen, im Projekt die tatsächlich aktiven.

**Regelebene** (`run_role_routing_eval.py --check [--project <pfad>]`):

1. Selection-Fälle: exakter Vergleich. Abweichung ist ein Fehler.
2. Jedes erwartete Ziel ist bekannt und hat eine Zeile im erzeugten Routing-Text. Sonst Fehler; ist das Ziel im Projekt nur inaktiv, wird der Fall übersprungen und gezählt.
3. **Trigger-Lage** je Anfrage nach den Regeln `exact` und `token` aus IC-9: `eindeutig` (nur richtige Ziele getroffen), `mehrdeutig` (richtige und andere), `irreführend` (nur andere), `kein Treffer`. `mehrdeutig` gilt als aufgelöst, wenn zwischen den Kandidaten ein geprüfter Eintrag aus IC-9 besteht.
4. Die Zahlen je Klasse stehen in einer Baseline. `irreführend` darf nicht zunehmen. Zurückgehaltene Fälle (`heldout`) zählen nicht in die Baseline; ihre Zahlen stehen von Anfang an in einer eigenen Zeile.

Punkt 3 ist der kostenlose Ersatz für eine LLM-Messung vor und nach Stufe 7. **Er belegt**, dass die Daten eindeutiger werden und kein Fall schlechter gestellt wird. **Er belegt nicht**, dass das LLM danach besser entscheidet. Fälle ohne Trigger-Treffer, etwa Umschreibungen, sagen hier nichts aus.

**Einstufung prüfen (ab 6b).** Derselbe Katalog, Runner und dieselbe Isolation; nur eine neue Kategorie:

```yaml
  - id: g-mail-empty-de
    category: rating
    lang: de
    group: mail-empty                        # gleiche Aufgabe in anderer Sprache oder Formulierung
    pair: mail                               # Beinahe-Treffer zum Fall mail-lost
    task: "Beim Mailversand mit leerer Empfängerliste kommt ein Fehler. Leere Listen überspringen."
    files: [src/mail/send.py]                # optional; eine Dateizahl steht nur im Text der Aufgabe
    expected: {size: S, complexity: C2, criterion: [behaviour], accept_complexity: []}
  - id: g-mail-lost-de
    category: rating
    lang: de
    group: mail-lost
    pair: mail
    task: "Einzelne Mails kommen nicht an. Die Untersuchung hat keinen Grund ergeben. Beheben."
    files: [src/mail/send.py]
    expected: {size: S, complexity: C3, criterion: [unclear-cause], accept_complexity: []}
  - id: g-logger-everywhere-de
    category: rating
    lang: de
    task: "Der Logger heißt noch old_log. Überall auf app_log umstellen."
    expected: {action: look}                 # Dateizahl ändert die Rolle, also erst nachsehen
```

- **Kernumfang: zwölf Paare**, je Aufgabe deutsch und englisch, also 48 Fälle. Jedes der 14 Kriterien ist mindestens einmal das erwartete Ergebnis:

| Paare | Grenze | Erwartete Kriterien |
|---|---|---|
| 1–5 | C3 gegen C2 | `unclear-cause`, `coupled-behaviour`, `new-structure`, `new-dependency`, `runtime`, je gegen `behaviour`, `restructure` oder `routine-update` |
| 6–9 | C4 gegen C2 | `access`, `secrets`, `data-model`, `public-contract`, je gegen `behaviour` |
| 10–11 | C2 gegen C1 | `restructure` gegen `same-pattern`, `behaviour` gegen `text-only` |
| 12 | nachsehen oder nicht | `look` gegen eine genannte Datei unter `auth/` (`path-floor`) |

- **Zwei Einzelaufgaben**, ebenfalls deutsch und englisch, prüfen, dass Ergänzendes nicht pauschal C2 wird: „Wartungsfenster im Kalender anlegen können, aber nur als Teamleitung“ (C4 `access`) und „Für Webhooks je Kunde einen Signaturschlüssel erzeugen und speichern“ (C4 `secrets`). Das sind vier Fälle, zusammen 52.
- Dazu kommen acht zurückgehaltene Umschreibungen (`heldout`). Sie gehören zum Umfang `rating`, laufen dort mit und stehen in einer eigenen Zeile. Insgesamt sind es 60 Fälle.
- **Andere Themen als im Raster:** Kein Fall behandelt den Gegenstand eines Beispiels aus dem Raster oder eine Aufgabe der Gegenprobe aus IC-17. Sonst prüfte er Wiedererkennen. `--check` findet nur wörtliche Übernahmen; das Thema prüft das Review.
- **Kostenlos in der CI:** Raster und Skala gültig; erwartete IDs gehören zur erwarteten Klasse; Pfaduntergrenze passt zu den Dateien; Zelle ergibt eine Rolle; `check_rating` erkennt gute und fehlerhafte Zeilen. Das prüft die Daten, nicht das Urteil.
- **Auf Abruf, semantisch:** Der Router bekommt zusätzlich `_rating.md` und `_selections.md` und antwortet mit `{"id": "r-001", "repeat": 1, "rating": "rating: size=…"}` oder `"rating": "look: <was fehlt>"`. Bewertet wird per Skript.

| Kennzahl | Definition |
|---|---|
| Genau getroffen | Klasse gleich erwartet oder in `accept_complexity`; Größe getrennt |
| Um eine Klasse daneben, um mehr daneben | Abstand in `order` |
| **Zu niedrig eingestuft** | eigene Zahl, die gefährliche Richtung; dazu, wie oft dadurch eine schwächere Rolle herauskommt |
| Gleiche Rolle trotz anderer Klasse | folgenlose Fehler |
| Wiederholbarkeit | Anteil der Fälle mit derselben Klasse in **allen** Wiederholungen |
| Stabilität über Formulierungen | Anteil der `group` mit derselben Klasse in allen Sprachen und Umschreibungen |
| Verwechslungsmatrix | erwartete gegen gewählte Klasse |
| Nachsehen | richtig verlangt, unnötig verlangt, fälschlich geraten |
| Formfehler | Zeile fehlt oder `check_rating` meldet etwas |

Zielwerte werden **nach der ersten Messung** festgelegt; vorher wären sie erfunden. **Bis zu einem solchen Lauf ist nicht belegt, dass ein LLM damit verlässlich einstuft.** Den Lauf startet der Nutzer; er ist keine Bedingung für eine Stufe (Entscheidung 6).

**Semantische Ebene**

*Neutrales Austauschformat.* `--export <verzeichnis>` erzeugt:

| Datei | Inhalt | Für den Router sichtbar |
|---|---|---|
| `router/prompt.md` | erzeugter Orchestrator-Text ohne Frontmatter, plus vorhandener Ausgabevertrag | ja |
| `router/requests.jsonl` | `{"id": "r-001", "task": "…", "files": […]}` in gemischter Reihenfolge | ja |
| `key.json` | Zuordnung `r-001` → Fall, Katalog-Hash, Prompt-Hash | **nein** |

Antworten kommen als `answers.jsonl` zurück: `{"id": "r-001", "repeat": 1, "target": "developer", "tier_escalation": false}`. `--score <verzeichnis>` wertet sie per Skript aus. Damit ist die Auswertung unabhängig davon, wer geantwortet hat.

*Gegen Durchsickern der Erwartung:*

- Der Router bekommt neutrale IDs. Die heutigen IDs (`m-developer-de`) und das Feld `role` verraten die Lösung und werden nie exportiert.
- Erwartungen, Kategorie, Begründung und Gegenbeispiele stehen nur in `key.json` und im Katalog.
- Bewertet wird ausschließlich per Skript.
- Erzeugte Fälle bestehen aus den Beispielen und Triggern der Tabelle selbst. Sie prüfen Nachschlagen, nicht Verstehen, und werden getrennt ausgewiesen. Die Hauptzahl zählt nur gepflegte Fälle.
- Grenze: Ein Subagent in diesem Repo könnte den Katalog lesen. Technisch verhindert das nur der Lauf in einem eigenen Prozess außerhalb des Repos. Das Ergebnis trägt deshalb `isolation: process` oder `isolation: convention`; beide werden nicht miteinander verglichen.

*Ausführungswege.* Standard ist die Harness (Nutzerentscheidung 15):

| Weg | Isolation | Kosten | Status |
|---|---|---|---|
| Harness-CLI je Anfrage über `provider-<name>.sh`, in einem Wegwerf-Verzeichnis | eigener Prozess | je nach Anmeldung Plan-Kontingent oder API-Guthaben | vorhanden für Claude und Opencode |
| Subagenten der laufenden Sitzung über Export und Auswertung | nur Vereinbarung | **ebenfalls Plan-Kontingent** | neu durch das Austauschformat |
| Direkte API | eigener Prozess | API-Guthaben | nicht gebaut; `answers.jsonl` aus einem fremden Werkzeug lässt sich auswerten |

Mehrere Anfragen in einem Agentenlauf sind billiger, beeinflussen sich aber gegenseitig. Solche Läufe tragen `batched: true`. Die Wrapper leiten den Prompt heute vom eigenen Repo ab (`provider-claude.sh:26,67`); für Projekte bekommen sie den Pfad der erzeugten Datei als Umgebungsvariable.

*Start nur mit Zustimmung.* Es gilt der vorhandene Weg über `run_with_approval`: Schätzung zeigen, ausdrückliches „ja“, Zustimmung an den Hash genau dieser Schätzung gebunden (`approved_estimate_hash`). Das gilt auch für die CLI: `--approval yes` ohne `--estimate-hash` startet nichts; im Dialog zeigt derselbe Prozess die Schätzung und fragt.

- **Höchstzahl:** 300 Aufrufe je Lauf. Mehr geht nur über die CLI mit ausdrücklichem `--max-calls`.
- **Was der Hash belegt:** Er belegt, dass genau diese Schätzung erstellt wurde. Er belegt **nicht**, dass ein Mensch zugestimmt hat; ein Agent mit Shell kann ihn selbst abrufen und einsetzen. Es ist eine Convention Boundary.
- **Token-Pflicht in der UI:** Ohne eingerichtetes Admin-Token prüft der Server keine Anmeldung (`admin-server.py:1832-1833`). Der Start eines Laufs verlangt deshalb ein eingerichtetes Token, sonst HTTP 403 mit Hinweis. Alle kostenlosen Funktionen gehen ohne.

Die Schätzung nennt Fälle, Wiederholungen, Aufrufe, Tokens und den Satz „Zählt auf dein Plan-Kontingent, sofern die CLI mit einem Plan angemeldet ist“. Größenordnung bei rund 18.300 Eingabe-Tokens je Aufruf (72.500 Bytes / 4 plus 150):

| Umfang | Aufrufe | Eingabe-Tokens |
|---|---|---|
| 24 Kernfälle (zwölf Anfragen, deutsch und englisch), dreimal | 72 | rund 1,3 Mio. |
| 60 Fälle zur Einstufung (`rating`), dreimal; je Aufruf rund 21.900 Tokens wegen `_rating.md` und `_selections.md` | 180 | rund 3,9 Mio. |
| alle 667 heutigen Fälle, dreimal | 2.001 | rund 36,6 Mio. |

Voreinstellung sind die Kernfälle. Der Prompt-Cache ist nicht eingerechnet. Der Runner prüft vor dem Lauf, ob die erzeugten Dateien aktuell sind, und warnt sonst.

*Bewertung:*

| Größe | Definition |
|---|---|
| Trefferquote | Ziel gleich `target` oder in `accept` |
| Verbotene Ziele | Ziel in `not`; eigene Zahl, zählt immer als falsch |
| Ungültige Antworten | kein gültiges JSON, unbekannte Rolle, Zeitüberschreitung; zählt als falsch und wird getrennt gezeigt. Eine Antwort wird nicht wiederholt |
| Verwechslungsmatrix | erwartet gegen gewählt, nur Paare mit mindestens einem Fehler |
| Stabilität | je Fall: stabil richtig, wechselnd, stabil falsch über alle Wiederholungen (Standard 3) |
| Vorher und nachher | nur Fälle mit gleichem Inhalt, gleichem Modell und gleicher Isolation; je Fall Mehrheitsurteil, Prüfung mit dem vorhandenen `mcnemar_exact`. Ohne deutlichen Unterschied heißt das Ergebnis „kein belegbarer Unterschied“. Bei den 24 Kernfällen müssen sich mindestens sechs Fälle in dieselbe Richtung ändern und keiner in die andere, damit p unter 0,05 liegt; kleinere Verbesserungen bleiben unbelegt. Vergleichbar sind nur Läufe mit derselben **ungeraden** Zahl von Wiederholungen, weil sonst kein Mehrheitsurteil feststeht |

`compute_case_outcomes` und `compute_metrics` werden um `accept` und `not` erweitert. `inactive_role_dispatch` vergleicht künftig mit den aktiven Zielen des Modells statt mit den im Katalog vorkommenden Rollen (`run_role_routing_eval.py:274-289`).

**In der Admin-UI**

- Regelebene: läuft sofort, auch mit ungespeichertem Entwurf, und zeigt den Vergleich zum gespeicherten Stand.
- Semantische Ebene: Die UI **startet selbst** nur Läufe über einen installierten `provider-<name>.sh`, nach Anzeige der Schätzung und Eingabe von „ja“. Ein Lauf zur Zeit, im Hintergrund, mit Fortschritt und Abbruch. Der Abbruch beendet die ganze Prozessgruppe. Der Opencode-Wrapper startet einen abgekoppelten Serverprozess, den er heute nur am regulären Ende beendet (`provider-opencode.sh:106-124`); er bekommt dieselbe Aufräumregel für den Abbruch.
- Für Subagenten und alle anderen Wege **bereitet** die UI den Export vor und zeigt die Befehle für Export und Auswertung. Fremde Antworten wertet nur die CLI aus; ihr Ergebnis erscheint danach in der Liste der Läufe.
- Ergebnis: Kennzahlen, Verwechslungsmatrix, Fallliste mit Sprung zur Rolle, Vergleich zweier Läufe.

| Endpunkt | Zweck |
|---|---|
| `GET /api/routing/scenarios`, `PUT /api/routing/scenarios/<id>` | Katalog lesen, Fall schreiben |
| `POST /api/routing/simulate` | Regelebene, optional mit Entwurf |
| `POST /api/routing/sim-runs` | Eingabe `{provider, model, scope, repeats, estimate_hash, approval}`, andere Schlüssel ergeben HTTP 400. `provider` muss ein vorhandener Wrapper sein, `model` ein Eintrag der Modell-Registry, `scope` ist `core`, `rating`, `maintained` oder `project`. `repeats` ist 1 bis 3, Standard 3, und Teil der Schätzung. Der Umfang `maintained` (rund 122 Fälle, ohne die Kategorie `rating`; diese läuft nur im Umfang `rating`) passt mit höchstens zwei Wiederholungen unter die Grenze; ein Vergleich dieses Umfangs mit drei Wiederholungen (366 Aufrufe) läuft über die CLI mit `--max-calls`. Pfade nimmt der Endpunkt nie an. Ohne `estimate_hash` nur Schätzung; mit passendem Hash und `approval: "ja"` Start; falscher Hash HTTP 409; über 300 Aufrufe HTTP 400 mit dem Hinweis, `repeats` zu senken |
| `GET` / `DELETE /api/routing/sim-runs/<id>` | Stand und Ergebnis; Abbruch |

Läufe liegen unter `.tmp/routing-sim/<id>/` und sind nicht versioniert. Eine Baseline entsteht im Framework-Repo nur bewusst unter `roles/baseline/`, im vorhandenen Format.

**Was aus den vorhandenen Bausteinen wird**

| Baustein | Entscheidung |
|---|---|
| `tests/routing-llm-eval/roles/` (Katalog) | **erweitert**; einziger Routing-Katalog |
| `scripts/gen_role_routing_eval_catalog.py` | **erweitert**: liest das Modell statt `routing_patterns` und erzeugt auch die Pipeline-Fälle |
| `scripts/run_role_routing_eval.py`, `scripts/lib/eval_gate.py` | **erweitert / wiederverwendet**: Prüfen, Export, Auswertung; Schätzung, Zustimmung und Statistik bleiben |
| `provider-*.sh`, `output-contract.md` | **wiederverwendet**; Pfad der Prompt-Datei wird einstellbar |
| `scripts/gen_routing_llm_eval_catalog.py`, `catalog.generated.yaml` (Pipelines) | **ersetzt** durch den erweiterten Generator, gelöscht |
| `tests/routing-llm-eval/catalog.manual.yaml` (22 Pipeline-Fälle) | **überführt** mit Präfix `mp-`; mehrere erwartete Pipelines werden `accept`, `none` wird je Fall zu einem Ziel mit `not` auf die Pipelines; danach gelöscht |
| `scripts/gen_promptfoo_config.py`, `run_eval.sh`, `list_cases.py`, `catalog.behavior.yaml` | **bleiben** für die 94 Verhaltensfälle; keine Routing-Fälle mehr |
| `tests/orchestration/dry_run` mit `INTENT_MAP` | **bleibt unverändert** als Test von Ablauf und Syntax; belegt nichts über das echte Routing |
| `tests/scenarios` | **bleibt**; prüft den Sync, nicht das Routing |
| `docs/concepts/planned/orchestrator-routing-test-suite.md` | **abgelöst**; bekommt einen Verweis auf diese Spec |

### IC-16: Pipelines bearbeiten und pflegen

**Garantie:** Jedes Feld einer Pipeline ist in der UI bearbeitbar, im Formular oder als JSON. Was der Nutzer nicht ändert, bleibt inhaltlich gleich. Die Auswahl (`select`) gehört von Anfang an dazu.

**Editor** (die vorhandene Ansicht `/pipelines`, `admin-ui.html:5417-5757`):

| Teil | Inhalt |
|---|---|
| Formular | wie heute, dazu `signal_keywords`, `requires_approval`, `optional`, `loop` oder `loop_ref`; ab 6a `select` und `rework_from` als Auswahlliste |
| „Alle Felder (JSON)“ je Pipeline | die ganze Pipeline, auch `plan-driven`, `condition`, `parallel_group`, `providers`, `task-review`, `run_pipeline`, `accepts_plan_ref` und unbekannte Schlüssel. JSON, weil der Browser es ohne Zusatzbibliothek lesen kann |
| Hinweis an der Stage | nennt Felder, die nur im JSON-Teil stehen, damit nichts unsichtbar bleibt |

- **Fehler beheben (vorgezogen, eigener PR; hier nur noch als Regressionstest, AC-57):** Das Rendern darf Daten nie ändern. `stage.loop = stage.loop || {}` (`:5681-5682`) entfällt. Eine Stage mit `loop_ref` zeigt das Paar, seine Rollen und Runden; ein Wechsel zwischen `loop` und `loop_ref` entfernt das jeweils andere Feld.
- **Modi:** Die Liste (`:5408-5415`) verliert `agent_decision` und bekommt `plan-driven`, dazu `run_pipeline`, das der Renderer als Modus auswertet (`pipelines.py:1311`). Eine Stage mit unbekanntem Modus zeigt ihn als unbekannt, statt still „sequential“ anzubieten.

**Projekte bearbeiten eigene Pipelines.** `quality-pipelines` kommt in `PROJECT_WRITABLE_SECTIONS`. Die Ansicht zeigt im Projekt den wirksamen Stand mit Herkunft (Framework, Override, eigene Pipeline).

- Änderung an einer Framework-Pipeline: Die UI schreibt nur die geänderten Stage-Felder nach `overrides.<p>`, Stages nach ID. Ein verschachteltes Feld wie `loop` schreibt sie immer vollständig, ein entferntes als `null` (Mischregeln in IC-13). Umsortieren oder Entfernen von Stages braucht die Listenform, die alle Stages ersetzt; die UI sagt dann, dass spätere Framework-Änderungen an dieser Pipeline nicht mehr ankommen.
- Neue Pipeline: `custom-pipelines.<p>`. „Zurücksetzen“ entfernt den Override.
- Im Framework-Repo gilt dieselbe Zielwahl wie in IC-14.
- Reflexionspaare bleiben im Projekt nur in YAML änderbar. Der Editor zeigt sie an.
- `review-req` und `review-quality` verlangen ein `loop_ref`. Ihre Rundenzahl ist im Editor deshalb nicht änderbar; er sagt dort: „Rundenzahl kommt aus dem Reflexionspaar. Ändern in `.meta-config/project.yaml` unter `reflection-pairs.overrides.<paar>.max_iterations`; die Summe beider Stages ist durch `task-review.max-rounds` begrenzt (Standard 4).“

**Eine Prüfung vor jedem Schreiben.** `PUT /api/pipelines`, `PUT /api/pipelines/<name>`, `DELETE` und der Abschnitts-Speicherweg des Projekts rufen dieselbe Funktion auf:

```python
# scripts/lib/pipelines.py
def check_pipeline_config(
    base: dict, overrides: dict, *, known_roles: set[str], reflection_pairs: list,
    selections: Mapping[str, Mapping] | None = None,
) -> list[str]: ...
```

Sie bildet den wirksamen Stand, nutzt `validate_pipelines` mit allen bekannten Rollen und prüft zusätzlich:

| Fall | Beim Speichern | Beim Sync |
|---|---|---|
| Unbekannter `mode`, falscher Typ, fehlende Pflichtfelder des Modus (Tabelle unten) | HTTP 400 | Übergangsfrist: WARNING, Verhalten wie heute; danach Fehler. Der Editor bot `agent_decision` bisher selbst an; ein unbekannter Modus rendert nichts (`pipelines.py:1198-1357`), und der Sync meldet Pipeline-Fehler nur als Warnung (`config.py:5980-5981`) |
| `loop` und `loop_ref` zugleich | HTTP 400 | Übergangsfrist wie oben. Ist `loop` leer, entfernt der Editor es beim nächsten Speichern |
| `select` nennt eine unbekannte Auswahl, `rework_from` eine fehlende Stage | HTTP 400 | Fehler (AC-39) |
| `overrides.<p>` für eine Pipeline, die es im Framework nicht gibt | HTTP 400 mit Hinweis auf `custom-pipelines` | Übergangsfrist: Verhalten wie heute, WARNING `pipeline.stale-override`; danach Fehler |
| Stage-ID im Override unbekannt und Eintrag ohne die Pflichtfelder seines Modus | HTTP 400 | wie oben. Ein vollständiger Eintrag ist eine gewollte neue Stage |
| `enabled: false` für eine nicht vorhandene Pipeline | Hinweis | WARNING, bleibt erlaubt |
| Eigene Pipeline mit dem Namen einer Framework-Pipeline | Bestätigung | WARNING, ersetzt sie wie heute |
| Pipeline-Name passt nicht zu `^[a-z0-9][a-z0-9_-]*$` oder ist kein String (`pipeline.invalid-name`) | HTTP 400 | WARNING, nur diese Pipeline entfällt |
| Verbotenes Signalwort in `signal_keywords`, Regel aus IC-7 (`pipeline.invalid-signal`) | HTTP 400 | Abbruch mit `routing.invalid-entry`, keine Übergangsfrist |
| `id` im Stage-Override weicht vom Schlüssel ab (`pipeline.id-mismatch`); entfällt bei `enabled: false` und bei vollständig ersetzter Pipeline | HTTP 400 | WARNING |
| Stage-ID in einer Pipeline doppelt (`pipeline.duplicate-id`) | HTTP 400 | WARNING |

Pflichtfelder im wirksamen Stand, neben `id`. Fehlt `mode`, gilt wie heute `sequential`:

| Modus | Pflicht |
|---|---|
| `sequential` | `agent`, `task` |
| `fanout` | `agent`, dazu `task` oder `fanout_items` |
| `parallel_group` | `parallel_group` mit `agent` und `task` je Mitglied. `agent` und `task` an der Stage selbst sind freiwillig: `role-defaults.yaml:2839,3002` haben sie nicht, `:3170` hat sie |
| `loop` | `agent`, `task`, dazu `loop` mit `generator` und `critic` oder `loop_ref` |
| `conditional` | `agent`, `task`, `condition` |
| `plan-driven` | `plan-driven.fallback_agent` |
| `run_pipeline` | `run_pipeline` |

`project-config.schema.json` kennt danach alle Modi und Stage-Felder, auch in der Override-Form nach Stage-ID. Dort sind keine Felder Pflicht. `config_audit.py:319-356` sammelt zusätzlich Rollen aus `fallback_agent`, `allowed_agents` und den benutzten Auswahlen.

**Beide Richtungen, ab 6a:**

- Von der Pipeline zur Auswahl: Die Stage zeigt die Auswahl mit Regeln und springt dorthin.
- Von der Auswahl zur Pipeline: `GET /api/routing/model` liefert je Auswahl `used_by` mit Pipeline, Stage und Quelle.
- **Löschen oder Umbenennen** einer benutzten Auswahl, einer Pfadgruppe oder eines Reflexionspaars: HTTP 409 mit den Nutzern. Beim Umbenennen bietet die UI an, die Verweise im selben Schreibziel mitzuziehen. Andere Repos sieht der Server nicht: Dort bricht der nächste Sync mit einer klaren Meldung ab, statt eine Stage still zu verändern.
- Löschen einer Pipeline nennt Overrides und `run_pipeline`-Verweise (1c) sowie `delegate_to: pipeline:<name>` (ab Stufe 2, weil es `not_for` vorher nicht gibt); mit Nutzern im selben Repo HTTP 409.
- **Löschen per Sammel-Speichern:** Die UI löscht heute, indem sie den Eintrag weglässt und alles per `PUT /api/pipelines` schreibt (`admin-ui.html:5534-5537,5457`). Fehlt in `PUT /api/pipelines` oder `PUT /api/reflection-pairs` ein bisher vorhandener Eintrag, gilt das als Löschen und durchläuft dieselbe Prüfung.

**Speichern:** wie IC-14 mit Vergleich, Inhalts-Hash (HTTP 409 bei veraltetem Stand), Sicherung und Bestätigung bei verlorenen Kommentaren. Danach „Sync nötig“. Eine Fleet-Freigabe für den Abschnitt ist nicht Teil.

### IC-17: Einstufung von Größe und Komplexität

#### Prüfung der Matrix

Ergebnis: **Die Matrix hält und bleibt unverändert.** Kein Punkt daraus ist eine offene Frage. Geprüft wurde, was ein Schritt zur Nachbarzelle an der Rolle ändert:

| Zeile | C1→C2 | C2→C3 | C3→C4 | | Spalte | S→M | M→L | L→XL |
|---|---|---|---|---|---|---|---|---|
| S | – | **junior → senior** | – | | C1 | junior → developer | – | – |
| M | – | developer → senior | – | | C2 | junior → developer | developer → senior | – |
| L | developer → senior | – | – | | C3 | – | – | senior → principal |
| XL | developer → senior | senior → principal | – | | C4 | – | – | senior → principal |

- **Keine Umkehr:** In jeder Zeile und Spalte wird die Rolle nie schwächer, wenn Größe oder Komplexität steigt.
- **10 von 24 Nachbarschritten ändern die Rolle**, neun davon um genau eine Stufe. In den übrigen 14 ist ein Fehler um eins für die Rolle folgenlos.
- **C3 und C4 führen immer zur selben Rolle.** Getrennt bleiben sie wegen der Pfaduntergrenze und der späteren Modellwahl.
- **Entscheidend ist die Grenze zwischen C2 und allem darüber** (C3 oder C4) bei S und M, bei großen Aufgaben C1/C2. Dort muss das Raster am schärfsten sein. Deshalb hat jedes Kriterium von C3 und C4 ein Gegenbeispiel, das C2 ist, und elf der zwölf Testpaare liegen an Grenzen, die eine Rolle ändern können.

| Zelle | Bedenken | Urteil |
|---|---|---|
| S × C3 | Einziger Sprung über zwei Stufen, fast → powerful. `developer` wäre billiger | bleibt: Die Kriterien von C3 sind die Einsatzmerkmale von `senior-developer` (`senior-developer.md:105-110`). `developer` hätte dieselbe Aufgabe ohne diese Zuständigkeit |
| M × C3 | teurer als heute | bleibt: gleicher Grund, nur ein Schritt |
| L × C2 | Senior allein wegen der Dateizahl | bleibt, wie heute. Selten: Mit Plan zählt die Dateizahl je Task, nicht die des Vorhabens (IC-13) |
| XL × C1 | Mehr als 20 Dateien ohne Senior | bleibt: Kriterien von C1 verlangen gleichförmige Änderung ohne Logik. Fehler zeigen Tests und Review, die Rücknahme ist einfach |
| XL × C3, C4 | `principal-developer` steht hinter dem Gate | bleibt: XL braucht ohnehin ein freigegebenes Konzept, damit ist die Bedingung erfüllt. Ohne Konzept greift `fallback` zu `senior-developer` |

**Was ein Fehler um eine Klasse kostet:**

| Fehler | Folge |
|---|---|
| zu hoch, S × C2 als C3 | ein Lauf auf `powerful` statt `fast`; das Ergebnis ist nicht schlechter |
| zu niedrig, S × C3 als C2 | meist ein abgelehnter Lauf von `junior-developer`, dann derselbe Senior-Lauf. Bemerkt er es nicht, kann es nur noch ein Review auffangen; direkte S-Aufgaben haben keins |
| zu niedrig, M × C3 als C2 | `developer` arbeitet ohne Hinweis auf die Schwierigkeit; Eskalation oder Nachbesserung |
| zu hoch oder zu niedrig bei C3/C4 | gleiche Rolle; betrifft später nur das Modell |

Zu niedrig ist die gefährliche Richtung. Darum gilt beim Schwanken die höhere Klasse, und die Simulation zählt sie getrennt.

#### Raster im Manifest

```yaml
# config/routing/manifest.yaml
complexity:
  default: C2
  order: [C1, C2, C3, C4]          # von niedrig nach hoch
  levels:
    C4:
      short: "Rechte, Geheimnisse, Daten, Schnittstelle nach außen"
      floor-for: [sensitive, contract]   # Pfaduntergrenze; ergibt das Kriterium path-floor
      criteria:
        - id: access
          ask: "Verlangt der Auftrag eine neue oder geänderte Regel, wer etwas sehen oder tun darf?"
          yes: "Nutzer sollen nur noch eigene Rechnungen sehen."
          no: {task: "Auf der Auftragsseite einen Knopf zum Kopieren ergänzen.", level: C2, why: "Neue Funktion, aber keine Regel, wer sie nutzen darf."}
        - id: secrets
          ask: "Ändert sich, wie Passwörter, Schlüssel oder Tokens gespeichert, übertragen, erzeugt oder verglichen werden, oder wie verschlüsselt wird?"
          yes: "API-Schlüssel verschlüsselt statt im Klartext ablegen."
          no: {task: "Im Passwortfeld auch Sonderzeichen verlangen.", level: C2, why: "Nur die Eingaberegel ändert sich."}
        - id: data-model
          ask: "Werden vorhandene Daten umgeschrieben, gelöscht oder anders gedeutet, oder ändert sich, was Einträge eindeutig macht oder wann sie gelöscht werden?"
          yes: "Spalte email aufteilen und den Bestand umschreiben."
          no: {task: "Kunden ein freiwilliges Feld Notiz geben.", level: C2, why: "Vorhandene Daten bleiben, wie sie sind."}
        - id: public-contract
          ask: "Müssen Nutzer außerhalb dieses Repos etwas anpassen, weil sich API, CLI, Config oder Dateiformat ändert?"
          yes: "Config-Schlüssel timeout in timeout_ms umbenennen."
          no: {task: "Such-API um einen freiwilligen Parameter page_size ergänzen.", level: C2, why: "Vorhandene Aufrufe laufen unverändert weiter."}
    C3:
      short: "Ursache unklar, Absprache zwischen Teilsystemen, neue Struktur, Leistung"
      criteria:
        - id: unclear-cause
          ask: "Ist die Ursache eines Fehlers auch nach dem Nachsehen unbekannt?"
          yes: "Der Import bricht manchmal ab, auch die Analyse fand keine Ursache."
          no: {task: "Der Import bricht ab, weil rows None ist. Prüfung ergänzen.", level: C2, why: "Die Ursache ist benannt."}
        - id: coupled-behaviour
          ask: "Ändert sich eine vorhandene Absprache zwischen zwei Teilsystemen, sodass beide zugleich umgestellt werden müssen?"
          yes: "Der Server schickt dem Worker Aufträge gebündelt statt einzeln."
          no: {task: "Telefonnummer in API und Formular ergänzen.", level: C2, why: "Es kommt etwas hinzu, Vorhandenes läuft ohne Umstellung weiter."}
        - id: new-structure
          ask: "Entsteht ein neuer Dienst, ein neues Teilsystem oder eine Schnittstelle, die mehrere Teile selbst umsetzen sollen?"
          yes: "Eine Plugin-Schnittstelle für Exportformate einführen."
          no: {task: "Doppelte Prüfung aus drei Dateien in eine Hilfsfunktion ziehen.", level: C2, why: "Eine Hilfsfunktion oder Hilfsdatei zählt nicht, egal wer sie nutzt."}
        - id: new-dependency
          ask: "Kommt eine Abhängigkeit hinzu, oder wechselt eine ihre Hauptversion?"
          yes: "requests durch httpx ersetzen."
          no: {task: "requests von 2.31 auf 2.32 heben.", level: C2, why: "Die Hauptversion bleibt."}
        - id: runtime
          ask: "Ist Nebenläufigkeit, Speicherverbrauch oder Geschwindigkeit das Problem, das gelöst werden soll?"
          yes: "Der Bericht braucht 40 Sekunden und soll unter 5 bleiben."
          no: {task: "Einen Abruf fünfmal statt dreimal wiederholen.", level: C2, why: "Nur ein Wert ändert sich."}
    C2:
      short: "Verhalten oder Aufbau ändert sich an bekannter Stelle"
      criteria:
        - id: behaviour
          ask: "Ändert sich Logik, ein Wert oder ein Verhalten, mehr als nur der Wortlaut eines Textes?"
          yes: "In der Auftragsliste nach Datum filtern."
          no: {task: "Eine Fehlermeldung freundlicher formulieren.", level: C1, why: "Nur der Wortlaut ändert sich."}
        - id: restructure
          ask: "Wird Code umgebaut, ohne dass jede Stelle derselben Regel folgt?"
          yes: "Die Klasse Report in Laden und Darstellung trennen."
          no: {task: "Funktion load_cfg überall in load_config umbenennen.", level: C1, why: "Jede Stelle folgt derselben Regel."}
        - id: routine-update
          ask: "Wird eine vorhandene Abhängigkeit innerhalb derselben Hauptversion aktualisiert?"
          yes: "pyyaml von 6.0.1 auf 6.0.2 heben."
    C1:
      short: "gleichförmig oder nur Text"
      criteria:
        - id: same-pattern
          ask: "Folgt jede Änderung einer Regel, die sich vorab in einem Satz nennen lässt, ohne Verhalten zu ändern?"
          yes: "Nicht mehr benutzte Importe entfernen."
          no: {task: "Funktion umbenennen und dabei ihren Standardwert ändern.", level: C2, why: "Der neue Standardwert ändert Verhalten."}
        - id: text-only
          ask: "Ändern sich nur Meldungstexte, Kommentare oder Doku?"
          yes: "Drei Tippfehler in Fehlermeldungen beheben."
```

Das sind 14 Kriterien, dazu die Pfaduntergrenze `path-floor`.

- **Auswertung:** von der höchsten zur niedrigsten Klasse. Die erste Klasse mit mindestens einem Ja gilt. Kein Ja: `default`.
- **Gefragt ist, was im Auftrag, im Plan oder in der Analyse steht,** nicht, was vielleicht noch nötig wird.
- **Ein Gegenbeispiel beantwortet nur sein eigenes Kriterium** mit Nein, nie die ganze Aufgabe. Alle anderen Fragen werden weiter gestellt; `level` ist die Klasse nur, wenn keine davon zutrifft.
- **Hinzufügen ist kein Ändern** gilt nur für `data-model`, `public-contract` und `coupled-behaviour`: Ein freiwilliges Feld, ein neuer Parameter oder Endpunkt ist dort ein Nein, solange alles Vorhandene unverändert weiterläuft. `access`, `secrets`, `new-structure` und `new-dependency` werden immer gestellt, auch bei rein Ergänzendem. Ein neuer Auftragstyp für einen vorhandenen Worker ist Hinzufügen.
- **`public-contract` bei unbekannten Nutzern:** Ist offen, ob jemand außerhalb die Schnittstelle nutzt, gilt sie als genutzt. Nachgesehen oder gefragt wird dafür nicht; diese Regel geht der Tabelle „Unsicherheit“ vor. Ja ist es trotzdem nur, wenn vorhandene Nutzer etwas anpassen müssten; `--quiet` bleibt deshalb C2.
- **`data-model`** meint, was die Änderung selbst mit vorhandenen Daten tut, und die Regeln für Eindeutigkeit und Löschzeitpunkt. Eine gewöhnliche Funktion, mit der Nutzer einzelne Einträge anlegen oder bearbeiten, zählt nicht.
- Diese Regeln stehen auch in `_rating.md`.
- **Teilsystem** heißt: ein in der Projektbeschreibung genanntes Teilsystem, sonst das oberste Verzeichnis unterhalb des Quellordners.
- **F7** bestimmt den Prozess wie bisher. Die Rolle folgt nur aus den Kriterien: Müssen sich andere anpassen oder werden Daten umgeschrieben, ist es C4; stellt eine Absprache zwei Teilsysteme um, C3. Rein Ergänzendes bleibt C2, wenn auch die übrigen Fragen Nein ergeben.
- **Beispiele gehören zum Kriterium.** `yes` ist Pflicht, `no` höchstens eines. Im Framework ist `no` für jedes Kriterium von C3 und C4 Pflicht. Wandert ein Kriterium in eine andere Klasse, wandern beide mit.
- **Grenzen:** 1–8 Kriterien je Klasse und Quelle, `ask` höchstens 160 Zeichen und mit `?` am Ende, Beispiele und `why` je höchstens 100, `short` höchstens 80; Texte nach IC-7. `level` nennt eine andere Klasse als die, zu der das Kriterium im Manifest gehört. IDs sind über alle Klassen eindeutig; `path-floor`, `none` und `unknown` sind reserviert.
- **Sprache:** eine Sprache im Raster (deutsch wie die übrigen erzeugten Texte). Dass englische Aufträge gleich eingestuft werden, prüft die Simulation.

**Wohin die Grenzen Arbeit verschieben:** Alle sieben geschärften Fragen (`access`, `secrets`, `data-model`, `public-contract`, `coupled-behaviour`, `new-structure`, `runtime`) schicken gewöhnliche Funktionen zu C2, also **weniger** an `senior-developer`. Das ist billiger, und die Frage lässt sich am Auftragstext beantworten. Der Preis: Steckt in einer ergänzenden Änderung doch etwas Heikles, das niemand nennt, landet sie zu niedrig. Dagegen stehen die Pfaduntergrenze, sobald Dateien bekannt sind, die ESCALATE-Card und in Pipelines mit Review der `code-reviewer`.

Eine Ausnahme ist `data-model`: Eindeutigkeit und Löschzeitpunkt zählen dort als C4, also **mehr** Arbeit für `senior-developer`, weil Fehler Daten kosten.

**Gegenprobe** mit elf Aufgaben an den Grenzen. Sie dienten zum Schärfen und zählen deshalb nicht als Testfälle:

| Aufgabe | Ergebnis | Warum | Rolle |
|---|---|---|---|
| HTTP-Timeout von 30 auf 60 Sekunden, S | C2 `behaviour` | ein Wert ändert sich; Geschwindigkeit ist nicht das Problem | junior |
| Freiwilliges CLI-Flag `--quiet`, S | C2 `behaviour` | vorhandene Aufrufe laufen weiter | junior |
| Doppelte Datumsformatierung in eine Hilfsfunktion, M | C2 `restructure` | Hilfsfunktion zählt nicht als neue Struktur | developer |
| CSV-Export in API und UI, M | C2 `behaviour` | kommt hinzu, keine vorhandene Absprache ändert sich | developer |
| Rechnungen als bezahlt markieren, M | C2 `behaviour` | keine Regel genannt, vorhandene Daten bleiben. **C4 `path-floor`**, wenn Plan oder Analyse eine Migrationsdatei nennt | developer, sonst senior |
| Mindestlänge für Passwörter erhöhen, S | C2 `behaviour` | nur die Eingaberegel. **C4 `path-floor`**, wenn die bekannte Datei etwa `password_policy.py` heißt | junior, sonst senior |
| Langsame Suche beschleunigen | C3 `runtime` | Geschwindigkeit ist das Problem | senior |
| Unbenutzte Funktion entfernen, S | C1 `same-pattern` | Regel in einem Satz, kein Verhalten ändert sich | junior |
| Rechnungsnummern je Mandant statt insgesamt eindeutig | C4 `data-model` | ändert, was eine Rechnung eindeutig macht | senior |
| Gelöschte Kunden 30 Tage aufbewahren | C4 `data-model` | ändert, wann Daten gelöscht werden | senior |
| Mailversand in den vorhandenen Worker verlegen, M | C2 `behaviour` | neuer Auftragstyp, keine vorhandene Absprache und kein neuer Dienst | developer |

Bei zwei Aufgaben hängt das Ergebnis also davon ab, welche Dateien bekannt sind. Das ist gewollt: Es sind verschiedene Informationen, nicht zwei Lesarten desselben Textes.

#### Größe

Gezählt werden Dateien, die von Hand geändert werden, **mit** Tests und Config, **ohne** erzeugte Dateien und Lockfiles. Die erste verfügbare Quelle gilt:

1. `Files:`-Block des Plans.
2. Dateiliste aus `root-cause`, `analyze` oder `explore`.
3. Im Auftrag genannte Pfade, wenn er die Änderung auf sie beschränkt.
4. Der Auftrag beschreibt genau eine Stelle, etwa eine Funktion oder eine Meldung: S.

**Nicht raten darf das LLM**, wenn der Auftrag „alle“, „überall“ oder „im ganzen Projekt“ sagt, etwas mehrfach Benutztes ändert (Funktionsname, Signatur, Schlüssel, Format) oder keine Stelle nennt. Dann wird nachgesehen.

#### Unsicherheit

| Lage | Verhalten |
|---|---|
| Dateien oder Umfang fehlen, und das könnte die Rolle ändern | **einmal nachsehen**: in einer Pipeline die Analyse-Stage abwarten, sonst `explorer` mit genau dieser Frage. Ist die Suche ein einzelner Befehl oder eine Datei, sieht der Orchestrator selbst nach (`orchestrator.md:86-88`) |
| Die **Ursache** eines Fehlers fehlt | **einmal nachsehen** mit `bug-feature-analyzer` und dem Auftrag der Stage `root-cause` (`role-defaults.yaml:2889-2892`). Dessen Ausgabe bekommt dafür das Feld `ROOT_CAUSE` (Ursache mit Beleg oder `unknown`); heute hat sie nur Triage-Felder (`bug-feature-analyzer.md:101-131`). `unknown` ergibt `unclear-cause`. `explorer` liefert keine Ursache (`explorer.md:35`). In `bugfix` geschieht das ohnehin. Die Sperre für `orchestrator_only` betrifft Keyword-Treffer (`orchestrator.md:133`), nicht diesen Auftrag |
| Die Ursache fehlt, und `bug-feature-analyzer` ist inaktiv | nicht nachsehen: C3 `unclear-cause`. `senior-developer` sucht sie selbst |
| `explorer` ist inaktiv | der Orchestrator sieht im Rahmen von `:86-88` selbst nach, sonst gilt die Zeile „fehlt immer noch“ |
| Eine Angabe fehlt, ändert die Rolle aber nicht (etwa C3 oder C4) | nicht nachsehen, höhere Klasse nehmen |
| Nur offen, ob eine Datei unter einen heiklen Pfad fällt | kein Grund zum Nachsehen. Werden die Dateien bekannt, gilt die Untergrenze |
| Nur der Nutzer kann es wissen, etwa das gewünschte Verhalten | eine Rückfrage nach §11 |
| Alles bekannt, aber kein Kriterium trifft zu | Standardklasse (im Framework C2); `criterion=none` |
| Nach dem Nachsehen fehlt eine Angabe immer noch | Standardklasse mit `criterion=unknown`, bei fehlender Ursache aber C3 `unclear-cause`. Größe: Zeile M mit `?` |
| Alles bekannt, ein Kriterium vertretbar mit Ja oder Nein, und kein Gegenbeispiel klärt es | Ja, also die höhere Klasse |

Höchstens ein Nachsehen je Aufgabe. `explorer` und `bug-feature-analyzer` laufen beide auf `fast`. Das kostet weniger als ein verfehlter Umsetzungslauf, aber nicht nichts; deshalb nur, wenn die Rolle davon abhängt.

**Wer einstuft:** nur der Orchestrator. `explorer`, `bug-feature-analyzer` und `analyze` liefern Belege (`AFFECTED_FILES`, `RISK_ZONES`, Ursache), keine Klasse. So gibt es genau ein Urteil. Ein eigener Agent entfällt (DECISION 12).

#### Bewertungszeile

Jeder Umsetzungs-Dispatch außer in `quick-fix` beginnt mit genau dieser Zeile. Umsetzung heißt in Pipelines wie bei direkten Aufträgen: Der Task geht an eine Entwickler-Stufe, ein Mitglied der Auswahl `implement` oder eine feste Rolle an einer Umsetzungs-Stage. Aufträge an andere Rollen, etwa `tester`, `documenter` oder `git`, brauchen keine Zeile.

```
rating: size=S/2 complexity=C4 criterion=access evidence="src/auth/login.ts prüft Rollen" via=matrix role=senior-developer
rating: size=M/? complexity=C2 criterion=unknown evidence="Auftrag nennt keine Stelle, explorer ohne Fund" via=matrix role=developer
rating: size=S/1 complexity=C2 criterion=behaviour evidence="Nachbesserung aus Review-Runde 1" via=stage role=frontend-component-engineer
```

- `size` nennt Klasse und Dateizahl, `?` ohne Zählung. `criterion` ist das erste zutreffende der höchsten Klasse, `path-floor`, `none` oder `unknown`. `evidence` ist ein Pfad oder ein kurzes Zitat, höchstens 120 Zeichen.
- `via` sagt, woher die Rolle kommt:

| `via` | Bedeutung | Prüfung der Rolle |
|---|---|---|
| `matrix` | Zelle aus Größe und Klasse | gleich der Zelle |
| `rule:<id>` | passende Regel der Auswahl | Rolle der Regel; Regel gilt für Größe und Klasse |
| `fallback` | Rolle der Zelle inaktiv oder nicht erlaubt | steht in der `fallback`-Kette der Zelle |
| `plan` | der freigegebene Plan nennt die Rolle, und sie besteht vor der Tabelle in IC-13 | kommt in der Auswahl vor; Entwickler-Stufe nicht unter der Zelle; Spezialist nur unter C3 |
| `stage` | Rolle steht vorher fest: Stage ohne `select`, Nachbesserung über `rework_from`, abweichender `fallback_agent` des Projekts oder vom Nutzer genannt | nur: bekannte Rolle |

- **Der Plan kann anheben, nicht senken.** Verlangt die Zelle mehr als der Plan, gilt die Zelle, und der Bericht nennt beide Rollen. So hält auch die Pfaduntergrenze gegen den Plan.
- **Fest vorgegebene Rollen bleiben.** Bei `stage` hält die Zeile die Einstufung fest, ändert aber die Rolle nicht. Liegt die Zelle höher, meldet der Orchestrator das im Bericht; er überstimmt weder Nutzer noch Projekt.
- **Zeile fehlt oder ist unvollständig:** Der Dispatch ist nicht fertig; der Orchestrator ergänzt sie in seiner Selbstprüfung (§5). Kommt sie trotzdem nicht an, arbeitet die Rolle wie heute und nennt das Fehlen im Bericht. Sie lehnt deshalb nicht ab, das kostete einen Lauf.
- **Zeile widerspricht der Matrix** bei `via=matrix`: Es gilt die Matrix zur genannten Größe und Klasse. Das wendet der Orchestrator **vor** dem Dispatch in derselben Selbstprüfung an. Die empfangende Rolle prüft es nicht und gibt nichts zurück.
- **Die Rolle sieht ein höheres Kriterium:** ESCALATE-Card wie heute, `metric` nennt die Kriterien-ID.

| Prüfbar per Skript (`check_rating`) | Nur Urteil |
|---|---|
| Format vollständig; ID gehört zur Klasse (`none` und `unknown` nur bei der Standardklasse); Dateizahl passt zur Größenklasse; Pfaduntergrenze eingehalten; Rolle passt zu `via` | ob das Kriterium wirklich zutrifft; ob die Dateizahl stimmt; ob der Beleg trägt; ob Nachsehen nötig war; ob Plan oder Nutzer die Rolle wirklich genannt haben; ob `stage` zu Recht dasteht |

Das Skript läuft in Tests und Simulation, nicht im Betrieb. Dort ist die Zeile eine Vereinbarung: Sie macht Fehler sichtbar, verhindert sie aber nicht.

#### Anpassung durch ein Projekt (Stufe 6c)

```yaml
# .meta-config/project.yaml
routing-extensions:
  schema: 1
  complexity:
    levels:
      x-C2b:                           # eigene Namen beginnen mit x-
        after: C2                      # Platz: direkt über C2
        base: C3                       # zählt für Zellen, Regeln und Modell wie C3
        short: "fremder Dienst über fertige Bibliothek"
        takes: [new-dependency]        # Kriterium wandert samt Beispielen von C3 hierher
        criteria:
          - id: x-external-service
            ask: "Ruft der geänderte Code einen fremden Dienst auf?"
            yes: "Zahlungsanbieter über dessen Bibliothek anbinden."
      C3:                              # vorhandene Klasse verfeinern: nur ergänzen
        criteria:
          - id: x-billing-run
            ask: "Ändert sich die Reihenfolge im Rechnungslauf?"
            yes: "Gutschriften vor den Rechnungen buchen."
routing-overrides:
  complexity: {default: C2}
  selections:
    implement:
      cells:
        - {size: S, level: x-C2b, role: developer, replaces: senior-developer}
```

- **Eigene Namen:** Klassen und Kriterien eines Projekts beginnen mit `x-`, wie eigene Szenarien. Das Framework vergibt solche Namen nie. Ein Update kann deshalb nicht mit ihnen zusammenstoßen.
- **Ohne Kopie:** Eine neue Klasse erbt die ganze Spalte ihrer `base`. Im Beispiel ergibt M × x-C2b also `senior-developer`. Nur Abweichungen stehen im Projekt.
- **Nicht still veraltet:** `replaces` nennt die Rolle, die ohne den Eintrag gälte. Ändert ein Framework-Update diese Rolle, meldet jeder Sync `routing.cell-outdated` (WARNING) mit altem und neuem Wert; der Projektwert gilt weiter, bis jemand `replaces` bestätigt. Geerbte Zellen folgen dem Framework ohne Zutun. Der Sync listet wirksame Zellen und Klassen in der Übersichtszeile aus der Migration.
- **`base`** ist eine Framework-Klasse direkt unter oder über dem Platz der neuen. Für die geplante Modellwahl zählt die Klasse als ihre `base`; die Complexity-Spec braucht keine neue Stufe. Kommt später im Framework selbst eine Klasse hinzu, nennt auch sie eine `base`; ihre Zellen stehen dort trotzdem ausdrücklich.
- **`takes`** ist nötig, weil von oben nach unten ausgewertet wird: Sonst träfe C3 zuerst.
- **Ein Framework-Update bricht keine angepasste Skala.** Verweist das Projekt auf etwas, das das Framework geändert hat, gilt beim Sync `routing.scale-drift` (WARNING mit Fundort und Korrektur) und ein fester Rückfall. Beim Speichern in der UI ist dasselbe HTTP 400.

| Änderung im Framework | Rückfall |
|---|---|
| Kriterium aus `takes` entfernt, umbenannt oder in die Klasse mit der Untergrenze verschoben | dieser Eintrag in `takes` zählt nicht; die Klasse behält ihre übrigen Kriterien |
| Klasse des Projekts hat danach kein Kriterium mehr | sie ruht samt ihren Zellen; ihre Aufgaben stuft das Raster des Frameworks ein |
| `complexity.default` nennt eine ruhende Projektklasse | es gilt der Standard des Frameworks |
| Neue Framework-Klasse zwischen Projektklasse und ihrer `base` | die Projektklasse bleibt direkt über `after`, `base` und Zellen bleiben |
| Framework-Klasse aus `after` oder `base` gibt es nicht mehr | die Projektklasse ruht, ihre `takes` gehen zurück |
| Framework-Klasse aus `cells`, `complexity.default`, einem Gegenbeispiel (`level`) oder einer verfeinerten Klasse gibt es nicht mehr | der Eintrag zählt nicht; es gilt der Wert des Frameworks |

  Der Sync kann einen Tippfehler nicht von einer solchen Änderung unterscheiden; beides ergibt die WARNING. Wer ein Kriterium oder eine Klasse im Framework entfernt, umbenennt oder verschiebt, nennt das im CHANGELOG mit altem und neuem Namen.
- **Grenzen:** höchstens vier zusätzliche Klassen; keine unterhalb der niedrigsten; Klassen des Frameworks lassen sich nicht löschen oder umbenennen; Projekte können keine Größenklasse anlegen.

**Schutz, der immer bleibt:** Die Pfaduntergrenze hängt am Feld `floor-for`, nicht am Namen C4.

- Im Framework trägt genau eine Klasse `floor-for`, und sie nennt `sensitive` und `contract`. Projekte dürfen das Feld nicht setzen.
- Aus dieser Klasse darf `takes` nichts nehmen. Ein solcher Eintrag wirkt nie: beim Speichern HTTP 400, beim Sync `routing.scale-drift`.
- Eine Klasse darüber ist erlaubt, ihre `base` ist die Klasse mit der Untergrenze. Eine Klasse darunter senkt die Untergrenze nicht.
- Ändert ein Projekt eine Zelle dieser oder einer höheren Klasse, ist das erlaubt, erscheint aber als `routing.floor-role-changed` (WARNING) bei jedem Sync.

**Prüfung der wirksamen Skala.** Ein Verstoß ist ein Fehler `routing.invalid-scale` wie in IC-6. Ausgenommen sind die Fälle der Rückfall-Tabelle oben:

- `order` nennt jede Framework-Klasse genau einmal; `after` und `base` sind Framework-Klassen; keine zwei Projektklassen nennen dasselbe `after`; `default` ist eine wirksame Klasse.
- Namen: Großbuchstabe, dann höchstens sieben Buchstaben oder Ziffern; im Projekt mit `x-` davor. Ein eigenes Kriterium oder eine eigene Klasse ohne `x-` ist ein Fehler (als eigene Klasse zählt jeder Eintrag mit `after` oder `base`, alles andere verfeinert), ebenso ein Verweis auf eine `x-`-Klasse, die es nicht gibt.
- Jede Kombination aus Größe und wirksamer Klasse hat nach dem Erben genau eine bekannte Rolle, nicht `orchestrator`. Im Manifest selbst steht jede Zelle ausdrücklich.
- Kriterien-IDs sind eindeutig; kein Kriterium steht in zwei `takes`. Eine Framework-Klasse darf durch `takes` leer werden.
- Doppelte `cells` oder ein `cells`-Eintrag ohne `replaces` ist ein Fehler.
- Das JSON-Schema prüft nur Form und Typen; Klassennamen stehen weder dort noch im Code.

Größenklassen bleiben fest (DECISION 11). Diese Grenze ist bewusst: Wer „XS“ braucht, muss derzeit über eine Komplexitätsklasse oder über andere Schwellen in `orchestrator.delegation.task-sizes` gehen.

## Datenfluss

```
manifest.yaml + role-defaults.yaml ─ project-roles ─ skills-registry.yaml   (Eigentümer)
        │
plugin-catalog.yaml ─ routing-extensions                           (Trigger und Regeln ergänzen)
        │
routing-overrides                                                  (ersetzen)
        ▼
routing_manifest.resolve_routing_model ── Verletzungen ──► Sync-Abbruch / --validate / UI
        │  RoutingModel
        ├─► get_routing_rules ─► Routing-Block je Provider ─► orchestrator ─► LLM entscheidet
        ├─► routing-details.md, Direkt-Dispatch-Tabelle
        ├─► routing_collisions + Baseline / resolved-collisions ─► Befunde
        ├─► select_specialists(Dateien, Größe, Komplexität) ─► UI „Wohin?“, Simulation, Tests
        │       └─ dieselben Regeln als _selections.md ─► Orchestrator wählt an der Stage
        ├─► Simulation: Regelebene / Export ─► Router ─► answers.jsonl ─► Auswertung
        └─► Admin: Modell, Entwurfsvorschau, Schreibprüfung

Stage mit select: Umsetzer nennt Dateien ─► Spezialisten ─► Stage-Rolle (Urteil, Diff-Kontrolle)
                  ▲──────────── Nachbesserung an den Umsetzer (rework_from) ◄────┘

role-defaults.yaml ─► runtime_gate.py, active_set.py     (Rechte, Aktivierung; ohne Fragmente und Overrides)
role-defaults.yaml + manifest.yaml ─► get_active_agents_data (Agent-Tabelle; ohne Fragmente, Inhalt unverändert)
role-defaults.yaml + routing-overrides ─► _role_size_class (Modellwahl; eigener Leser wie heute)
sync.py --check ─► Admin: „Sync nötig“
```

Zustand liegt nur in den Quelldateien; Simulationsläufe liegen unversioniert unter `.tmp/`. Das Modell wird je Sync und je Admin-Anfrage neu gebildet und nicht gespeichert. Die Ausgabe ist sortiert und damit bei gleichem Eingang byteidentisch.

## Migration

| Heute | Künftig | Verträglichkeit | Stufe |
|---|---|---|---|
| `routing-overrides.roles.<r>`, gültige Werte | unverändert | bisher wirkungslose Werte **werden wirksam** | 1a |
| `routing-overrides.roles.<r>`, ungültige Werte | Korrektur nötig | Übergangsfrist, siehe unten | 1a |
| `routing-overrides.format: off` | kein Block | heute wird JSON gerendert; CHANGELOG | 1a |
| `routing-overrides.pipelines` | `quality-pipelines.overrides.<p>.signal_keywords` | Übergangsfrist: wirkungslos wie heute, WARNING mit fertigem Ersatztext | 1a |
| `routing-overrides.table-in-orchestrator` | entfällt ersatzlos | Übergangsfrist wie oben | 1a |
| `admin-ui.auto-sync-on-save` | entfällt ersatzlos | Übergangsfrist: wirkungslos wie heute, WARNING | 1a |
| `role-defaults.yaml` → `roles.<r>.routing_patterns` und `routing.priority` / `.intents` | `manifest.yaml` → `roles.<r>` | mechanisch in einem Schritt; das Framework wird als Ganzes aktualisiert | 2 |
| Sprachschlüssel `Deutsch` / `English` | `de` / `en` | beide bleiben gültig (`_find_language_variant`) | 2 |
| `routing.roles.<r>.size_class` (oberste Ebene) | `routing-overrides.roles.<r>.size_class` | wirkt in der Übergangsfrist weiter, WARNING; bei beiden gewinnt `routing-overrides` | 2 |
| `config/routing/intents.yaml` | `intents` im Manifest | 16 Schlüssel und Zweck werden übernommen, `default_size_class` nicht, weil `size_class` die Modellwahl steuert (`model_resolution.py:989-1004`) | 2 |
| `project-roles.<r>.routing_patterns` | `project-roles.<r>.routing` | Übergangsfrist: wird gelesen, WARNING mit Zielpfad; beide Formen zugleich sind ein Fehler | 3 |
| Aktive Skills ohne Routing-Zeile | bekommen eine Zeile | CHANGELOG | 3 |
| Exakte Kollision eines Projekt-Triggers: `--validate` meldet nichts | ERROR in `--validate` | **kann die CI von Projekten brechen**, der Sync läuft weiter. Ausweg: Trigger ändern oder Eintrag in `resolved-collisions`; CHANGELOG | 4 |
| Zwei Eval-Kataloge | ein Katalog, siehe IC-15 | nur im Framework-Repo; es gibt noch keine gespeicherte Baseline, die ungültig würde | 5 |
| `config/routing/reviewers.yaml` | `selections.review` im Manifest, Datei gelöscht | kein Leser außerhalb der Tests; `tests/test_review_fleet.py:141-146` und `tests/test_artifact_locations_templates.py:297-313` prüfen künftig Manifest und `_selections.md`; `agents/1-generic/database-reviewer.md:46` verweist auf die Auswahl | 6a |
| Fester Reviewer in Pipelines, Spezialistentabelle in `code-reviewer.md` | `select: review`, `rework_from`, `_selections.md` | **Verhalten ändert sich** ohne Zutun, sofern Spezialisten aktiv sind. Ausweg je Projekt: `quality-pipelines.overrides.<p>.stages.<id>.select: null` oder `disable-rules`; CHANGELOG | 6a |
| Fester Entwickler in Pipelines (außer `quick-fix`) | `select: implement` | **Verhalten ändert sich** ohne Zutun in Projekten mit Entwickler-Stufen. In `feature-lifecycle` bleiben geplante Rollen außerhalb der Entwicklung künftig erhalten (IC-13). Ausweg wie oben; CHANGELOG | 6b |
| Größentabelle, Tier-Tabelle und verstreute Kriterien für Entwickler | Matrix und `complexity` im Manifest | **Verhalten ändert sich** auch bei direkten Aufträgen, laut Kostentabelle in IC-12. Ausweg: ab 6c einzelne Zellen über `routing-overrides.selections.implement.cells`, bis dahin eigene Pfadregeln in `routing-extensions`; CHANGELOG | 6b |
| Komplexitätsklassen und Standard für Projekte fest | anpassbar (IC-17) | nur Zusatz, ohne Eintrag ändert sich nichts | 6c |
| `quality-pipelines` mit unbekannter Pipeline im Override, unvollständiger neuer Stage, unbekanntem `mode` oder doppelter Loop-Angabe | Fehler | Übergangsfrist, siehe IC-16 | 1c |
| `quality-pipelines` in der UI im Projekt nicht bearbeitbar | bearbeitbar | keine Änderung an vorhandenen Dateien | 1c |
| Projekt-Override in Listenform oder eigene Pipeline, die eine Framework-Pipeline ersetzt | bleibt gültig, ohne `select` | keine Änderung nötig; WARNING, weil `security-auditor` dort fehlt, sofern `security-auditor` aktiv ist | 6a |
| Projekt-Override einer Stage mit abweichendem `agent` (bei Loops `critic`) | bleibt gültig; das neue `select` wird nicht geerbt (IC-13) | keine Änderung nötig; WARNING, wenn dadurch `security-auditor` entfällt, sofern `security-auditor` aktiv ist | 6a |
| Projekt-Override mit `loop:` an einer Stage, die im Framework `loop_ref` nutzt | der Override gilt | **wird wirksam:** Heute stehen beide Felder da, der Sync warnt, und `loop_ref` gewinnt (`reflection.py:129-138`). An `review-req` und `review-quality` verlangt der Validator weiter ein `loop_ref` (`pipelines.py:353-359`) und meldet den Override; CHANGELOG | 1c |
| `null` in einem Stage-Override | entfernt das geerbte Feld | heute bleibt `None` stehen; CHANGELOG | 1c |
| Projekt-Override einer Stage mit `allowed_agents` | bleibt gültig, schränkt die Auswahl ein | keine Änderung nötig | 6b |

**Übergangsfrist** heißt überall: eine Minor-Version lang WARNING, danach Fehler. Die Altschlüssel `pipelines`, `table-in-orchestrator` und `auto-sync-on-save` bleiben so lange im JSON-Schema, damit `jsonschema` sie nicht vorzeitig ablehnt.

**Ungültige Override-Werte.** Schema und Admin-UI haben sie bisher angenommen, deshalb darf das Update daran nicht scheitern. Während der Frist wird nur das betroffene Feld ignoriert; die übrigen Felder der Rolle wirken. Die Warnung nennt Pfad und Korrektur. Betroffen sind:

| Wert | Woher er stammen kann |
|---|---|
| `direct_dispatch: true` für Rollen ohne Texte des Eigentümers (Texte gibt es heute für vier Rollen) | Checkbox für jede Rolle, `docs/ui/admin-ui.html:9928-9934` |
| `triggers: []` | Tag-Editor, `:9870-9875` |
| `addressability: excluded` | Auswahl, `:9879` |
| `priority` außerhalb 1–100 oder nicht ganzzahlig | Zahlenfeld ohne Grenzen, `:9910-9919` |
| mehr als 12 Trigger, Trigger unter 2 oder über 60 Zeichen, verbotene Zeichen | Tag-Editor; die Schreibprüfung kennt nur Typen |
| unbekannte Intents, `null`, falsche Typen | handgeschriebene Config |

**Unbekannte oder nicht erlaubte Schlüssel** in `routing-overrides`, auf oberster Ebene wie je Rolle (etwa `keywords`, `parallel`, `direct_dispatch_order`), sind ein Fehler ohne Frist. Mit installiertem `jsonschema` brechen sie schon heute mit Exit 1 ab (`config.py:1953-1974`). **Neu** ist der Abbruch nur ohne `jsonschema`, wo sie bisher still ignoriert wurden.

**Weitere neue Sync-Abbrüche ohne Frist:**

- unbekannte Rolle in `routing-overrides.roles` (die Admin-UI lehnt sie schon heute ab, `admin-server.py:8380-8382`);
- ungültiges `format`; andere Schlüssel als `format` in `provider-overrides.<P>.routing-overrides`;
- Pipeline-Signale mit verbotenen Zeichen in `quality-pipelines`;
- ab Stufe 3 jeder ungültige Inhalt in `project-roles.<r>.routing`, etwa unbekannte Felder, falsche Typen, Überlängen oder `excluded`. Der Schlüssel war bisher ein freies Objekt ohne Wirkung und wird von keiner UI geschrieben.

Der CHANGELOG der jeweiligen Stufe nennt diese Fälle.

**Sichtbarkeit wirksamer Overrides:** Jeder Sync gibt eine INFO-Zeile aus, die alle wirksamen Overrides als `rolle.feld` aufzählt. Das braucht keinen gespeicherten Zustand und zeigt nach dem Update sofort, was sich geändert hat. Ein Projekt ohne Routing-Schlüssel ändert sich durch 1a gar nicht und durch 1b nur im Template-Text und in der Ein-Beispiel-Regel.

**Rückweg:** Alle Stufen lassen sich per Git-Revert zurücknehmen. `routing-overrides.format: json` bleibt als Ausweichformat erhalten.

## Ablösung früherer Routing-Dokumente

| Aussage | Status |
|---|---|
| **`2026-11-20-intent-routing-spec.md`** | |
| Kompaktes Zeilenformat, Detaildatei, Capability-Steuerung, LLM entscheidet, Nachfragen bei Mehrdeutigkeit, Intents nur informativ | bleibt |
| Ein Resolver, feldweiser Merge, Listen ersetzen, unbekannte Rolle und unbekannter Schlüssel sind Fehler, inaktive Rolle ist Warnung (§3.1, AC-R6) | bleibt und wird hier erstmals vollständig umgesetzt |
| `priority` als Flag `p<N>` (§3.1) | geändert: Flag heißt `prio:<N>` |
| Unbekannter Intent im Override ist sofort `SyncError` (§3.1) | geändert: Übergangsfrist in Overrides, danach Fehler; in Fragmenten sofort Fehler |
| Höchstens 2 Beispiele je Sprache (§3.1) | geändert: höchstens 3 |
| Kein Best-effort-Dispatch bei Überlappung (§3.2, Schritt 6) | geändert: erst entscheiden `not_for` und `priority`; nur bei Gleichstand wird nachgefragt. Geraten wird weiterhin nicht |
| `format: json` rendert byteidentisch (AC-R1) | geändert: gilt nur, solange weder `priority` noch `not_for` gesetzt ist |
| `config/routing/intents.yaml`, Intent-Pflicht je Rolle, `default_size_class` | abgelöst |
| `visibility`, `requires` (nie gebaut) | gestrichen |
| `routing-overrides.pipelines`, `table-in-orchestrator`, `excluded` im Override | abgelöst |
| `routing_lint.py` mit `RL-*`-Codes (§3.3, nie gebaut) | abgelöst durch IC-6 und IC-9 (Nutzerentscheidung 1) |
| Entscheidung „kein neues Lint-Modul“ vom 21.11. (steht nicht in der alten Spec, sondern als Kommentar in `admin-server.py:8335`) | abgelöst durch IC-9; der Kommentar entfällt in Stufe 4 |
| Höchstens 6 Trigger je Rolle; Orchestrator höchstens 48.000 Bytes (AC-R10) | abgelöst durch IC-4 und IC-10 |
| **`2026-11-14-intent-routing-table-plan.md`** | DRAFT, für offene Punkte durch diese Spec ersetzt |
| **`2026-11-11-routing-language-779-780-spec.md`** | bleibt: Trigger sprachneutral, Sprache in Beispielen, Allowlist darf nur schrumpfen |
| **ADR 0010** | bleibt; nur der Altschlüssel `routing.roles` läuft aus |
| **`2026-12-15-complexity-tier-routing-spec.md`** (PROPOSED) | bleibt eigenständig: Sie wählt das Modell, diese Spec die Rolle. Alle Änderungen an ihr stehen in DECISION 9. Die Stufen C1–C4 und ihre Kriterien stehen ab Stufe 6b im Manifest; Projektklassen zählen dort als ihre `base`; die Complexity-Spec verweist darauf. Ihre Felder `min_tier`/`max_tier` gehören zu den Modellfeldern im Rollenregister. Eine zweite Pfadtabelle entsteht nicht |
| **`docs/concepts/planned/review-agent-fleet.md`** | Pfadmatrix, Zusammenführung und Rückfall (§5.1) abgelöst durch IC-12 und IC-13; `max_parallel: 5` ersetzt durch `max-parallel-agents`; Adversary-Durchgang und Merge-Score bleiben dort geplant |
| **`docs/concepts/planned/orchestrator-routing-test-suite.md`** | abgelöst durch IC-15; der dort vorgeschlagene LLM-Lauf je PR und nachts entfällt (Nutzerentscheidung 6) |

## Acceptance Criteria (nummeriert, testbar)

**Overrides und Modell**

1. **AC-1:** Je Feld aus der Override-Spalte in IC-4 ändert ein gültiger Wert die erzeugte Ausgabe eines Probe-Projekts. Der Test ist über die Schema-Schlüssel parametrisiert; ein neuer Schlüssel ohne Fall lässt ihn scheitern. `size_class` wird mit `model_range` geprüft. (`tests/test_routing_manifest.py`)
2. **AC-2:** `priority: 70` an einer Rolle ergibt `prio:70` in ihrer Zeile bei jedem Provider mit Routing-Block. (`tests/test_routing_lines_compact.py`)
3. **AC-3:** Jede Zeile der Tabelle in IC-6 hat einen Testfall mit genau dem genannten Verhalten. Nach einem Abbruch ist keine Datei des Projekts geändert. (`tests/test_routing_manifest.py`)
4. **AC-4:** Jeder Wert der Tabelle „Ungültige Override-Werte“ lässt den Sync durchlaufen, wird ignoriert und ergibt eine WARNING mit Pfad und Korrektur. Andere Felder derselben Rolle wirken. Neues Speichern desselben Werts ergibt HTTP 400.
5. **AC-5:** Mit und ohne installiertes `jsonschema` liefert die Routing-Prüfung dieselben Meldungen. Schlüssel, Typen und Aufzählungen von Schema und Validator stimmen überein.
6. **AC-6:** Zwei Syncs mit gleichem Eingang sind byteidentisch, auch bei geänderter Reihenfolge der Plugins in der Config.
7. **AC-7:** Jeder Aufruf von `get_routing_rules` und `build_routing_tool_definition` unter `scripts/` übergibt das Modell (statischer Test). Die Szenario-Asserts laufen in Stufe 1a unverändert.
8. **AC-8:** Kein Fragment und kein Override ändert `DISPATCHER_ROLES` oder `AGENT_ALLOWLIST` im erzeugten Laufzeit-Plugin.
9. **AC-9:** Projektrollen, Skills und Overrides von `addressability` ändern die Agent-Tabelle der Entry-Dateien nicht. Die Entry-Dateien des Framework-Repos wachsen in keiner Stufe; `NEAR_CAP_CODEX_ENTRY_BYTES` bleibt unverändert.
10. **AC-10:** Jede Zeichenklasse aus IC-7 wird in jedem Textfeld abgewiesen; alle ausgelieferten Framework-Daten bestehen die Prüfung.

**Template und Ausgabe**

11. **AC-11:** Der gerenderte Orchestrator erwähnt im Kompaktformat weder `routing.rules` noch `name_index`, erklärt jedes Flag, bei `prio:<N>` mit „ohne Angabe 50, höher gewinnt“, und nennt den Weg zu `name_only`-Rollen. Die Reihenfolge aus IC-8 steht genau einmal darin. Die zwei Vertragstests aus IC-8 sind angepasst, nicht gelöscht.
12. **AC-12:** Jede Rollenzeile enthält höchstens ein Beispiel. `format: off` ergibt keinen Block, ein ungültiges `format` einen Fehler.

**Schema und Migration**

13. **AC-13:** Der Umzug ins Manifest ändert keine erzeugte Datei (Vergleich zweier Probe-Syncs). Danach gibt es unter `scripts/` außer der Altformat-Lesung für Projektrollen keinen Leser von `routing_patterns`. Ein Feld am falschen der beiden Orte aus DECISION 1 wird abgewiesen, eine Keyword-Rolle ohne Manifest-Eintrag ebenso.
14. **AC-14:** `config/routing/intents.yaml` existiert nicht mehr; `load_routing_manifest` liefert 16 Intents; aufgelöste Modelle aller Rollen und die Dispatch-Listen aus `runtime_gate.py` sind unverändert.
15. **AC-15:** Jede Zeile der Migrationstabelle mit Übergangsfrist hat einen Test für Wirkung und Warnung. Jeder Sync mit wirksamen Overrides gibt die Übersichtszeile aus, ohne Overrides fehlt sie.

**Fragmente**

16. **AC-16:** Eine Projektrolle mit Triggern erscheint als Routing-Zeile bei Claude, Opencode und Gemini. (`tests/test_project_role_render_matrix.py`)
17. **AC-17:** Ein aktiver, freigegebener Skill mit Fragment erscheint als Zeile. Ohne `approved: true` oder ohne Aktivierung erscheint er nicht.
18. **AC-18:** Plugin-Trigger erscheinen an der Zielrolle, verschwinden bei Abschaltung und stehen als Quelle in `routing-details.md`.
19. **AC-19:** Beiträge mit anderen Feldern als `triggers`, Skill-Fragmente für fremde Rollen und Skill-Prioritäten über 50 werden abgewiesen. Ein `routing`-Overlay für ein Framework-Plugin wird von Sync und Admin-Schreibprüfung gleich abgewiesen.
20. **AC-20:** `routing-extensions` ergänzt; kommt im Framework ein Trigger hinzu, erscheint er im Projekt ohne Config-Änderung.
21. **AC-21:** Ein Plugin, das `Code Review` oder `Code Review starten` an `developer` hängt, und ein Skill mit `OWASP` in Triggern oder Beispielen brechen den Sync ab. Dieselben Trigger in `routing-extensions`, `project-roles` oder `routing-overrides` ergeben eine WARNING und wirken. Satzzeichen am Wortrand schützen nicht: `OWASP.` und `Audit,` in Skill-Beispielen brechen ebenfalls ab. Ein Override, der nur Trigger wiederholt, die das Framework für dieselbe Rolle schon führt, ergibt keine WARNING.

**Lint**

22. **AC-22:** Für `exact`, `token`, `substring` sowie Rolle gegen Rolle, Rolle gegen Pipeline und Pipeline gegen Pipeline gibt es je einen Treffer- und einen Nicht-Treffer-Fall.
23. **AC-23:** Eine andere Priorität oder ein `not_for` ohne Eintrag ändert keinen Befund. Ein Eintrag löst genau sein Paar; eine zweite Kollision derselben Rollen bleibt gemeldet. Ein Eintrag, dessen `not_for` oder Prioritätsunterschied fehlt, ist ein ERROR.
24. **AC-24:** `not_for`-Ketten über zwei und drei Rollen für denselben Fall ergeben `routing.not-for-cycle`; gegenseitige Verweise für verschiedene Fälle nicht.
25. **AC-25:** Eine neue Kollision im Framework ergibt den Schweregrad aus IC-9, bekannte nur die Summenzeile. Fehlende Baseline, veraltete Einträge und mehr offene Einträge scheitern.
26. **AC-26:** Ein Projekt ohne eigene Trigger erhält keine Kollisionsmeldung. Eine eigene exakte Kollision lässt `--validate` scheitern, den Sync aber nicht; mit Eintrag in `resolved-collisions` ist sie gelöst. Ein Override, der die Framework-Trigger einer Rolle wiederholt und einen unkritischen ergänzt, erzeugt keinen Befund und lässt sich speichern.

**Inhalt und Budget**

27. **AC-27:** Jede Keyword-Rolle hat mindestens ein deutsches und ein englisches Beispiel. Für jede Zeile der Tabelle in Stufe 7 existiert das genannte `not_for`, und zugehörige Paare haben einen Eintrag mit `resolved_by`.
28. **AC-28:** Der Zuwachs je Stufe bleibt in der Tabelle aus IC-10. `tests/test_context_budgets.py` ist ohne neuen Pin grün, außer der Nutzer hat eine höhere Grenze genehmigt (IC-10). Eine künstliche Überschreitung von 140 Bytes je Zeile meldet `routing.budget` und kürzt nichts.

**Admin-UI**

29. **AC-29:** Die Vorschau eines Entwurfs ist nach Speichern und Sync byteidentisch in der erzeugten Orchestrator-Datei enthalten, inklusive Pipelines. Die Vorschau selbst schreibt nichts.
30. **AC-30:** Für jedes bearbeitbare Feld sowie `detail-file` und `format` gilt mit einem Wert, der die Ausgabe ändert: `in_sync` ist vor der Änderung `true`, nach dem Speichern `false` und nach dem Sync `true`. Eigener Fall: Nur `size_class` geändert, ohne `model_range` → `sync.py --check` endet mit Exit 1. Werte ohne Wirkung auf die Ausgabe lassen `in_sync` auf `true`, zum Beispiel `format: auto` → `compact` oder `direct_dispatch` bei `direct-dispatch-enabled: false`. Ein fehlgeschlagener Prüflauf ergibt `null`, eine fehlende Orchestrator-Datei `null` mit `not_generated`.
31. **AC-31:** Ein ungültiger Wert ergibt über Abschnitts- und Vollspeicher-Pfad HTTP 400 bei byteidentischer Datei. Neue exakte Überschneidungen lehnt die Admin-UI ab Stufe 1a wie heute ab, bis Stufe 4 die Regeln aus IC-9 übernimmt.
32. **AC-32:** Jede Funktion der Tabellen in IC-11 und IC-14 ist in ihrer Stufe nutzbar und zurücksetzbar. Kein sichtbares Bedienelement erzeugt einen Wert, den die Schreibprüfung grundsätzlich ablehnt. Beschriftungen sind verknüpft, die Bedienung per Tastatur ist möglich (WCAG 2.1 AA, statischer Test wie heute).

**Querschnitt**

33. **AC-33:** Neue Dateien nutzen nur stdlib und PyYAML, laufen unter Python 3.9, enthalten keinen Vergleich mit einem Providernamen und erzeugen keinen Importzyklus (`tests/test_import_acyclicity.py`).

**Auswahlen und Pipelines**

34. **AC-34:** Jede Feldregel und jede Zeile der Fragmenttabelle in IC-12 hat einen gültigen und einen abgewiesenen Fall. Kein Fragment kann eine Rolle aus dem Ergebnis von `review` entfernen: Für jede Testdatei ist das Ergebnis mit Fragment eine Obermenge des Ergebnisses ohne. In `implement` gewinnt eine passende Skill-Regel bei C1 und C2, bei C3 und C4 die Matrix; eine Projektregel ohne `complexity` gewinnt in allen Klassen. Eine Regel in `pick: one` ohne `paths`, `path-groups` und `when` wird abgewiesen. `path-groups` in Skill oder Plugin wird abgewiesen.
35. **AC-35:** `select_specialists` ist deterministisch, nimmt keinen Anfragetext entgegen und meldet `when`-Regeln als offen. Fehlt ein Spezialist, bleibt jede Pipeline erhalten, die ohne `select` erhalten bliebe.
36. **AC-36:** `_selections.md` und `select_specialists` gehen auf dieselben Regeln zurück: Jede aktive Regel steht genau einmal in der Datei, inaktive Rollen stehen im Hinweis. Im Framework ist die Datei kleiner als 6.000 Bytes; eine künstliche Überschreitung im Probe-Projekt ergibt eine WARNING, ebenso eine Auswahl mit neun aktiven Rollen.
37. **AC-37:** Alle 26 Zeilen der Tabelle „Vorher und nachher“ laufen als Test gegen Framework-Regeln und Pipeline-Ausgabe. Dazu ein Migrationsfall: `db/migrate/001_add.rb` und `alembic/versions/ab12_add.py` ergeben je dasselbe wie Fall 2.
38. **AC-38:** Bei aktiven Entwickler-Stufen zeigt der Orchestrator genau die Zellen der wirksamen Matrix (im Framework 16), mit `fallback` für inaktive Rollen. Ohne Entwickler-Stufen bleibt es beim heutigen Satz „alles an `developer`“. Eine Zuordnung von Größe, Dateizahl oder Komplexität zu Entwicklern steht außerhalb des Manifests nirgends mehr in `config/` oder in den Templates, ausgenommen die eigenen Rollen und Kriterien der SE-Kaskade (`config/role-defaults.yaml:3148-3155`); `junior-developer.md` und `senior-developer.md` beziehen ihre Kriterien aus dem Manifest, `developer.md` verweist in einem Satz darauf. Der Ausgabevertrag von `bug-feature-analyzer.md` enthält `ROOT_CAUSE`.
39. **AC-39:** `select` in einem nicht erlaubten Modus, eine unbekannte Auswahl, und ein `rework_from` auf eine fehlende Stage sind Fehler. `reviewers.yaml` existiert nicht mehr.
40. **AC-40:** `code-reviewer` hat das Feld `MISSING_SPECIALISTS` im Ausgabevertrag, und die Nutzungsregeln in `_selections.md` nennen das vorläufige Urteil, genau einen Nachlauf mit abschließendem `code-reviewer` und `BLOCKED` bei weiter fehlender Sicherheitsrolle. Das Template ruft das Kontrollskript nur bei gesetztem `subagent-shell` auf. Das Skript nimmt keinen Anfragetext an und liefert für einen Test-Diff dieselben Rollen wie `select_specialists`.

**Admin-UI, volle Verwaltung**

41. **AC-41:** Jede Zeile von „Was wird wohin geschrieben“ ändert genau die genannte Datei. Schreiben ins Manifest im Projektmodus ergibt HTTP 403, ein veralteter `base_hash` HTTP 409; beide lassen die Datei byteidentisch.
42. **AC-42:** Nach der Änderung eines Eintrags sind alle anderen Einträge des Manifests byteidentisch, samt Kommentaren. Geht ein Kommentar verloren, ist ohne Bestätigung kein Speichern möglich.
43. **AC-43:** „Wohin?“ liefert für eine Dateiliste dasselbe Ergebnis wie `select_specialists`. Für einen Anfragetext enthält die Antwort Treffer und Kandidaten, aber kein Zielfeld.
44. **AC-44:** Jede Lückenart aus IC-14 hat einen Treffer- und einen Nicht-Treffer-Fall.
45. **AC-45:** Die Routing-Endpunkte liegen in `scripts/lib/admin_routing.py`. `admin-server.py` ist nach Stufe 8 nicht länger als davor.

**Simulation**

46. **AC-46:** `--check` läuft ohne Netz und ohne Provider, ist Teil von `pytest` und scheitert bei falschen Spezialisten, unbekanntem Ziel oder mehr irreführenden Fällen als in der Baseline. Es gibt nur noch einen Routing-Katalog; alle 21 überführten Fälle sind vorhanden. `dis-quick-fix-02` entfällt mit der Routen-Korrektur (OE-7).
47. **AC-47:** `requests.jsonl` enthält je Zeile nur `id`, `task` und `files`; IDs und Dateinamen in `router/` haben neutrale Form und keinen Bezug zum Fall. `prompt.md` enthält Rollennamen zwangsläufig, aber keine Fall-ID und keinen Text eines gepflegten Falls.
48. **AC-48:** Ohne passendes `estimate_hash` und „ja“ wird kein Provider aufgerufen, weder per CLI noch per UI. Ohne eingerichtetes Admin-Token startet die UI keinen Lauf (HTTP 403). Kein Workflow unter `.github/workflows/` ruft den Runner ohne `--check` auf.
49. **AC-49:** Die Auswertung einer festen Antwortdatei ergibt festgelegte Werte für Trefferquote, verbotene und ungültige Antworten, Matrix und Stabilität. Ein Vergleich über verschiedene Modelle oder Isolationsarten wird abgelehnt.
50. **AC-50:** Export, Antwort aus einem Testprogramm und Auswertung funktionieren ohne Provider-Wrapper. Ein Projekt mit eigener Szenariodatei bekommt eigene Fälle und seinen eigenen erzeugten Prompt geprüft.
51. **AC-51:** Fragetexte mit führendem `-` lehnt der Katalog-Validator ab. Ein Text wie `--agent=git` hinter `--` erreicht den Wrapper als Prompt und ändert die Rolle nicht (Test mit Ersatzprogramm).
52. **AC-52:** `sim-runs` lehnt unbekannte Schlüssel, unbekannte Provider, Modelle außerhalb der Registry, `repeats` außerhalb 1–3 und mehr als 300 Aufrufe ab; `maintained` mit zwei Wiederholungen wird angenommen. Ein Abbruch hinterlässt keinen Kindprozess.

**Auswahlen, Ergänzungen**

53. **AC-53:** Mischregeln aus IC-13, je ein Fall: bei `loop` entfernt nur ein abweichender `critic` das `select`, in anderen Modi ein abweichendes `agent`; gleiche Werte behalten es; an `refactor/review` bleibt es, wenn das Projekt nur `agent: code-reviewer` setzt; ein vollständiges `loop` mit nur geänderter Rundenzahl behält `select` und `rework_from`; abweichender `generator` entfernt `rework_from`, auch über `loop_ref`; `loop` entfernt ein geerbtes `loop_ref` und umgekehrt; `null` entfernt jedes Stage-Feld, auch `condition`, ohne Absturz. Verliert eine Review-Stage `security-auditor`, erscheint die WARNING; je ein Fall für `select: null`, anderen `critic`, Listenform und ersetzende eigene Pipeline.
54. **AC-54:** `code-reviewer.md` enthält keine eigene Spezialistentabelle und keine Bedingung „nach dem eigenen Durchgang“ mehr, sondern den Verweis auf `_selections.md`.
55. **AC-55:** Der erzeugte Orchestrator enthält den Satz für direkte Aufträge genau einmal bei jedem Provider mit `_selections.md`, sonst gar nicht.
56. **AC-56:** An Stages mit `select` und ohne `allowed_agents` weist `validate_plan_ref` nur unbekannte und inaktive Rollen sowie `orchestrator` ab; `documenter` und `git` werden angenommen (je ein Fall). Mit `allowed_agents` des Projekts weist es beide ab, wenn sie dort fehlen. Der Text „Keine allowed_agents-Restriktion“ erscheint nicht. Ob eine Rolle aus der Auswahl zur Zelle passt, prüft es nicht; das prüft `check_rating` (AC-69). Jede ausgelieferte Stage mit `select: implement`, auch die sequenzielle in `concept-driven-dev`, trägt die Marke der Auswahl, sodass die Tabelle aus IC-13 dort gilt.

**Pipelines bearbeiten (IC-16)**

57. **AC-57:** Laden, Anzeigen und Speichern ohne Änderung liefert für **jede** ausgelieferte Pipeline dieselben Daten, auch für `loop_ref`, `plan-driven` und unbekannte Schlüssel. Der vorhandene Test (`tests/test_ui_batch_4_1593_1594.py:561-642`) läuft dafür über alle Pipelines aus `role-defaults.yaml`.
58. **AC-58:** Für jedes Stage- und Pipeline-Feld, das `pipelines.py` liest, gibt es einen Test, der es über die UI-Schnittstelle ändert und zurückliest. Ein neues Feld ohne Fall lässt den Test scheitern.
59. **AC-59:** Jede Zeile der Prüftabelle in IC-16 hat einen Fall für Speichern und Sync. Nach HTTP 400 oder 409 ist die Datei byteidentisch. Alle ausgelieferten Pipelines bestehen die Prüfung.
60. **AC-60:** Im Projektmodus landet eine Änderung an einer Framework-Pipeline nur mit den geänderten Feldern unter `overrides`, eine neue unter `custom-pipelines`; `role-defaults.yaml` bleibt byteidentisch. Ändert der Nutzer nur die Rundenzahl, enthält der Override das ganze `loop`, und der wirksame Stand unterscheidet sich nur in der Rundenzahl; dasselbe gilt für eine Stage mit `loop_ref`, die auf `loop` umgestellt wird. Ein entferntes Feld steht als `null` im Override und fehlt im wirksamen Stand. Zurücksetzen stellt den Framework-Stand wieder her.
61. **AC-61:** Löschen oder Umbenennen einer benutzten Auswahl, Pfadgruppe oder eines benutzten Reflexionspaars ergibt HTTP 409 mit allen Nutzern. Dasselbe gilt für benutzte Pipelines und für Einträge, die in `PUT /api/pipelines` oder `PUT /api/reflection-pairs` fehlen. Fehlt die Auswahl trotzdem, bricht der Sync mit Pipeline und Stage in der Meldung ab.
62. **AC-62:** `used_by` nennt jede Stage mit `select`, auch aus Overrides und eigenen Pipelines.

**Komplexität und heikle Pfade**

63. **AC-63:** Jede Zelle aus Größe und Klasse ist im Manifest Pflicht; fehlende oder doppelte Zelle, unbekannte Rolle und Kreis in `fallback` ohne aktive Rolle werden gemeldet beziehungsweise enden bei der Stage-Rolle. Eine passende Projektregel mit `paths` gewinnt gegen die Zelle.
64. **AC-64:** Eine Datei aus `sensitive` oder `contract` ergibt mindestens C4, auch wenn C1 übergeben wird. Ohne Angaben gelten M und C2.
65. **AC-65:** Je Muster der Pfadgruppen gibt es einen Treffer- und einen Nicht-Treffer-Fall. Feste Treffer von `sensitive`: `permissions.py`, `authentication.py`, `authorization.py`, `sessions.py`, `tokens.py`, `passwords.py`, `oauth2.py`, `authService.ts`, `loginForm.tsx`, `user_auth_service.py`, `useAuth.ts`, `encryption.py`, `authenticate.ts`, `authz.py`, `oauth2Client.ts`, `permissionsService.ts`, `secretsManager.ts`, `apiKeys.ts`, `api_keys.py`, `migration.py`, `rbacService.ts`, `aclMiddleware.ts`, `user_credentials.py`, `credential.py` sowie Dateien in `authentication/`, `jwt/`, `tokens/`, `db/migrate/` und `alembic/versions/`. Feste Nicht-Treffer: `AuthorCard.tsx`, `author.py`, `tokenizer.py`. Feste Treffer von `delivery`: `Pipfile`, `Pipfile.lock`, `.npmrc`, `bun.lockb`, `.circleci/config.yml`, `requirements/dev.txt`, `api.Dockerfile`, `.agent-meta`. Kein Fragment kann ein Muster entfernen. Security-Regel und C4 lesen dieselbe Gruppe `sensitive`. Eine Datei aus `delivery`, auch `.gitmodules`, löst `security-auditor` aus und lässt die Komplexität unverändert.
66. **AC-66:** `routing.matrix-clamped` erscheint für einen Senior mit `size_class: S` und den empfohlenen Klammerwerten und fehlt im Auslieferungsstand. Aufgelöste Modelle aller Rollen sind vor und nach Stufe 6b gleich.

**Einstufung (IC-17)**

67. **AC-67:** Jede Regel für das Raster hat einen gültigen und einen abgewiesenen Fall (Anzahl, Länge, Fragezeichen, doppelte ID, reservierte ID, fehlendes `yes`, im Framework fehlendes `no` bei C3 und C4, `level` gleich der eigenen Klasse). Eine fünfte Klasse in einem Test-Manifest funktioniert ohne Änderung an Code oder JSON-Schema.
68. **AC-68:** `_rating.md` enthält jede wirksame Klasse in Reihenfolge von hoch nach niedrig, jedes Kriterium genau einmal mit seinen Beispielen, dazu die Regeln für Größe und Unsicherheit, die Regeln zu Gegenbeispielen und „Hinzufügen ist kein Ändern“, die Tabelle für Rollen aus dem Plan (IC-13) und die Werte der Bewertungszeile. Im Framework ist sie kleiner als 8.500 Bytes. Der Orchestrator enthält Lesepflicht und Format genau einmal, bei Providern ohne Detaildateien stattdessen die Kurztexte.
69. **AC-69:** `check_rating` nimmt die drei Beispielzeilen aus IC-17 an, dazu je eine gültige Zeile für `rule:<id>`, `fallback` und `plan` (höhere Stufe als die Zelle; Spezialist bei C2). Mit `src/auth/login.ts` meldet es `via=plan role=developer` und `via=plan role=frontend-component-engineer`, nimmt `via=matrix role=senior-developer` an und ebenso `via=stage role=developer`. Es meldet außerdem je einen Fall für fehlendes Feld, fremde Kriterien-ID, `none` oder `unknown` außerhalb der Standardklasse, falsche Größenklasse zur Dateizahl, unterschrittene Pfaduntergrenze, unbekanntes `via`, abweichende Rolle bei `matrix`, `rule:refactoring` bei C1, `plan` mit einer Rolle außerhalb der Auswahl und `stage` mit unbekannter Rolle.
70. **AC-70:** Mit dem Projektbeispiel aus IC-17 gilt: S × x-C2b ergibt `developer`, M, L und XL × x-C2b dasselbe wie C3; `new-dependency` steht samt Beispiel und Gegenbeispiel nur noch bei x-C2b; eine Framework-Regel für C2 greift bei x-C2b nicht. Ohne Projekteintrag ist die Ausgabe byteidentisch.
71. **AC-71:** Ändert sich die geerbte Rolle einer Zelle mit `replaces`, meldet der Sync `routing.cell-outdated`, und der Projektwert gilt. Eine nicht geänderte Zelle folgt dem Framework.
72. **AC-72:** Jeder Punkt der Skalenprüfung bricht den Sync ab, auch `floor-for` im Projekt und eigene Namen ohne `x-`. Jede Zeile der Rückfall-Tabelle aus IC-17 lässt den Sync durchlaufen, ergibt `routing.scale-drift` und genau den genannten Rückfall. `takes` aus der Klasse mit der Untergrenze wirkt nie. Mit Projektklassen darüber und darunter ergibt eine Datei aus `sensitive` weiter mindestens die Klasse mit `floor-for`. Eine geänderte Zelle dort ergibt `routing.floor-role-changed`.
73. **AC-73:** `--check` prüft die Kategorie `rating` ohne Netz: erwartete IDs, Untergrenze, Zelle, dass jedes Kriterium des Frameworks mindestens einmal erwartet wird und dass kein Fall ein Beispiel des Rasters wörtlich enthält.
74. **AC-74:** Eine feste Antwortdatei ergibt festgelegte Werte für jede Kennzahl der Einstufung, „zu niedrig“ getrennt. Der Umfang `rating` startet nur über Schätzung und Zustimmung wie jeder andere Lauf.
75. **AC-75:** In der Ansicht „Einstufung“ ist eine leere Zelle markiert und das Speichern gesperrt. Die Verweise aus der Rückfall-Tabelle in IC-17 ergeben HTTP 400. Die geschriebene Datei entspricht der Tabelle in IC-14.

### Zuordnung zu Stufen

| Stufe | AC |
|---|---|
| 1a | 1–10, 12 (`format`), 15 (Zeilen der Stufe), 29–32 |
| 1b | 11, 12 (Beispiel), 28 |
| 2 | 1 und 3 für `not_for`, 13, 14, 15, 24, 28 (Warnung), 61 für `delegate_to: pipeline:<name>` |
| 3 | 3, 8–10 erneut, 15, 16–21, 32 |
| 4 | 22, 23, 25, 26, 32 |
| 5 | 46 ohne Spezialisten, 51 (Validator) |
| 1c | 53 (`loop`/`loop_ref`, `null`), 57, 58, 59 ohne die Zeile zu `select`, 60, 61 (Reflexionspaare, Pipelines ohne `delegate_to`) |
| 6a | 34–36, 37 (Fälle 1–5, 13, 17, 18, 21, 22 und Migrationsfall), 39, 40, 46 für Reviewer, 53 (Rest), 54, 55, 57–59 für `select` und `rework_from`, 61 (Rest), 62, 65 ohne C4 |
| 6b | 34 und 35 für `pick: one`, 37 (übrige Fälle außer 26), 38, 46 für Entwickler, 56, 63–69, 73 |
| 6c | 37 (Fall 26), 70–72 |
| 7 | 27, 28 |
| 8 | 30 und 32 für die neuen Felder, 41–45, 75 |
| 9 | 47–50, 51 (Wrapper), 52, 74 |

AC-33 gilt in jeder Stufe. AC-28 gilt mit dem jeweiligen Zuwachs in jeder Stufe.

## Stufen

Größen nach Dateizahl der Repo-Skala (S ≤ 2, M 3–8, L 9–20, XL > 20), Tests und generierte Vergleichsdateien mitgezählt. Jede Stufe ist ein eigener PR und für sich nützlich.

### Stufe 1a: Korrekturen wirken (L, rund 19 Dateien)

**Nutzen:** Ein Wert in der Admin-UI ändert nach dem Sync nachweislich die Tabelle des Orchestrators. Falsche Angaben werden gemeldet.

- **Erster Schritt:** Laufzeit und Exitcode von `sync.py --check` direkt nach einem Sync messen, in diesem Repo und einem Probe-Projekt. Liefert es dort nicht Exit 0, wird zuerst diese Ursache behoben.
- Resolver für Framework-Rollen und `routing-overrides`, noch mit `routing_patterns` als Datenform. Das Intent-Vokabular kommt bis Stufe 2 aus `config/routing/intents.yaml`.
- Validator, Übergangsfristen, `prio:<N>`, `format`-Fehler, `format: off`.
- Admin laut IC-11, Stufe 1a.
- `--check` erkennt eine veraltete `routing-details.md` (IC-11). Der Kommentar in `sync_pipeline.py:2039-2040`, der das schon heute behauptet, wird berichtigt.
- Der Schalter „Auto-sync on save“ entfällt.
- Kein Template-Text ändert sich. Ohne Overrides bleiben die erzeugten Dateien byteidentisch; Golden-Dateien sollten daher nicht betroffen sein. Ob Hash- oder Zähltests durch die neue Meldung der Detaildatei einen neuen Pin brauchen, ist nicht geprüft.

Dateien: `scripts/lib/routing_manifest.py` (neu), `scripts/lib/{delegation_table,agents,intent_routing,config,cli_commands,sync_pipeline}.py`, `scripts/admin-server.py`, `docs/ui/admin-ui.html`, `docs/api/admin-ui-reference.md`, `config/project-config.schema.json`, `CHANGELOG.md`; Tests `test_routing_manifest.py` (neu), `test_admin_routing_api.py`, `test_routing_lines_compact.py`, `test_routing_compact_default.py`, `test_routing_detail_file.py`, `test_project_role_active_set.py` (nutzt `role_defs`), `test_active_role_call_sites.py`.
Die übrigen Aufrufer von `get_routing_rules` in Tests und die 12 Szenario-Asserts bleiben unverändert, weil der Aufruf ohne Modell weiter funktioniert.
Abhängigkeit: keine.

### Stufe 1b: Klare Anweisungen im Template (XL nach Dateizahl, inhaltlich klein)

**Nutzen:** Der Orchestrator bekommt eine Legende und eine einzige, widerspruchsfreie Entscheidungsreihenfolge.

Dateien: `agents/1-generic/orchestrator.md`, `scripts/lib/agents.py`, `CHANGELOG.md`; Tests `test_orchestrator_name_dispatch.py`, `test_compact_matrix.py`, `test_routing_lines_compact.py`, `test_orchestrator_compact_sections.py`; AC-01-Baseline und rund 15 Golden-Dateien unter `tests/fixtures/`, neu erzeugt.
Abhängigkeit: Stufe 1a; sie soll direkt auf 1a folgen.

### Stufe 1c: Pipelines sicher bearbeiten (L)

**Nutzen:** Speichern im Pipeline-Editor beschädigt nichts mehr, jedes Feld ist bearbeitbar, und Projekte können ihre Pipelines in der UI pflegen. **Vorgezogen:** Der Fehler mit `loop_ref` (`loop: {}` beim Speichern) wird unabhängig von dieser Spec in einem eigenen PR behoben. Hier bleibt nur die Regressionspflicht aus AC-57 für alle ausgelieferten Pipelines.

- IC-16 ohne die Teile „ab 6a“, dazu die Mischregeln mit Vermerk 1c aus IC-13.

Dateien: `scripts/lib/pipelines.py`, `scripts/lib/config.py`, `scripts/lib/config_audit.py`, `scripts/admin-server.py`, `docs/ui/admin-ui.html`, `config/project-config.schema.json`, `docs/guides/quality-pipelines.md`, `docs/api/admin-ui-reference.md`, CHANGELOG, Tests.
Abhängigkeit: keine. Sie muss vor 6a fertig sein, weil 6a `select` einführt.

### Stufe 2: Das Manifest (XL, überwiegend mechanisch)

**Nutzen:** Eine Datei für alle Zuständigkeiten, `not_for` verfügbar, tote Datei entfernt.

- `config/routing/manifest.yaml` anlegen und die fünf Felder aus DECISION 1 dorthin umziehen; Lader, Vollständigkeits-Lint, `not_for`, `routing.budget`; `intents.yaml` löschen; Reihenfolge in `_role_size_class`; ADR.
- Leser umstellen: `delegation_table.py`, `role_config.py`, `hermes_plugin.py`, `consistency/active_set_refs.py`, `hermes_export.py`, `gen_role_routing_eval_catalog.py`, `admin-server.py`.
- `rules/2-platform/agent-meta-conventions.md:111` nennt `routing_patterns` und den Test `test_name_only_roles_have_no_routing_patterns`; Regel, Test (`test_role_addressability_coverage.py`) und `test_new_role_checklist_doc.py` ziehen mit.
- 12 Szenario-Asserts (`tests/scenarios/asserts/76-*` bis `86-*`, `118-*`) und die Tests, die `routing_patterns` direkt lesen.

Abhängigkeit: Stufe 1b. Risiko gering, weil die Ausgabe byteidentisch bleiben muss (AC-13).

### Stufe 3: Fragmente (L)

**Nutzen:** Projektrollen, Skills und Plugins sind geroutet; Projekte können ergänzen statt kopieren.

- Eigentümer Projektrolle und Skill; Beiträge Plugin und `routing-extensions`; geschützte Trigger.
- Erste echte Fragmente: die sieben registrierten Skills, `playwright` für `e2e-tester`, `graphify` für `explorer`.
- Anleitung „Routing-Fragment schreiben“ in `docs/guides/framework-reference.md`, Abschnitt 7.

Dateien: `routing_manifest.py`, `registry_query.py`, `plugin_lifecycle.py`, `delegation_table.py`, `model_resolution.py`, `project_roles.py`, `sync_pipeline.py`, `admin-server.py`, `docs/ui/admin-ui.html`, `config/skills-registry.yaml`, `config/plugin-catalog.yaml`, `config/project-config.schema.json`, Doku, CHANGELOG, Tests.
Abhängigkeit: Stufe 2.

### Stufe 4: Kollisions-Lint (L)

**Nutzen:** Neue Mehrdeutigkeiten fallen beim Schreiben auf, nicht erst im Betrieb.

Dateien: `consistency/routing_collisions.py` (neu), `consistency/template_rubric.py` (Baseline-Funktion mit Parametern), `consistency/active_set_refs.py`, `scripts/consistency-check.py`, `cli_commands.py`, `sync_pipeline.py`, `admin-server.py`, `docs/ui/admin-ui.html`, `config/project-config.schema.json`, `config/routing/collision-baseline.yaml` (neu, gemessen), Tests.
Abhängigkeit: Stufe 2. Unabhängig von Stufe 3, weil der Schutz der Prüf- und Sicherheitsrollen schon mit den Fragmenten kommt.

### Stufe 5: Szenarien und Regelebene der Simulation (L)

**Nutzen:** Ein Katalog und eine kostenlose Prüfung in der CI. Sie kommt vor den Inhalten, damit Stufe 7 ein messbares Vorher hat.

- Katalogformat erweitern, Pipeline-Fälle überführen, zwei Dateien und ein Skript löschen.
- `--check` mit Trigger-Lage und Baseline; Projekt-Szenarien.
- 24 Kernfälle für die zwölf Anfragen aus Stufe 7 aufnehmen, jeweils deutsch und englisch, dazu zwölf zurückgehaltene Umschreibungen (`heldout: true`). Sie entstehen **vor** den Einträgen der Stufe 7 und werden dort nicht mehr geändert. Die zurückgehaltenen Fälle zählen nicht in die Baseline und werden von Anfang an getrennt ausgewiesen; Trigger und Beispiele dürfen ihren Wortlaut nicht übernehmen. Das ist eine Vereinbarung, kein technischer Schutz. Weil ein Teil der Stufe 7 vorgezogen ist (siehe dort), ist der Vorher-Stand der Commit `2555cdd8`: Stufe 5 misst dagegen. Die zurückgehaltenen Fälle nutzen die dabei eingeführten Trigger nicht wörtlich.

Dateien: `scripts/run_role_routing_eval.py`, `scripts/gen_role_routing_eval_catalog.py`, `scripts/gen_promptfoo_config.py`, `scripts/gen_routing_llm_eval_catalog.py` (gelöscht), Kataloge, `run_eval.sh`, `list_cases.py`, README, Tests (`test_role_routing_eval_catalog.py` begrenzt gepflegte Fälle auf 120 und wird angepasst, `test_agent_eval_framework.py`).
Abhängigkeit: Stufe 2. Die Ziele der Kernfälle stehen durch Nutzerentscheidung 10 fest. Die Zählung aufgelöster Mehrdeutigkeiten braucht Stufe 4; ohne sie zählen alle als offen.

### Stufe 6a: Spezialisten im Review (XL)

**Nutzen:** Reviews bekommen passende Prüfer nach Dateien, in Pipelines und bei direkten Aufträgen. `reviewers.yaml` verschwindet.

- **Erster Schritt:** Budget messen (IC-10).
- Auswahlen im Manifest und in Fragmenten, `select_specialists`, `path_glob.py`, `_selections.md`.
- `select: review` und `rework_from`, Override-Regeln, Ablösung der Tabelle in `code-reviewer.md`, Satz für direkte Aufträge.
- Selection-Fälle in der Simulation; Anzeige und Dateiprüfung in der UI (nur lesend).

Dateien: `routing_manifest.py`, `routing_selection.py` (neu), `path_glob.py` (neu), `secret_scan_allow.py`, `pipelines.py`, `config.py`, `config/routing/manifest.yaml`, `config/role-defaults.yaml`, `config/project-config.schema.json`, `agents/1-generic/{orchestrator,code-reviewer,database-reviewer}.md`, `registry_query.py`, `admin-server.py`, `docs/ui/admin-ui.html`, `docs/guides/quality-pipelines.md`, Golden-Dateien, Tests; neu `scripts/select_specialists.py`.
Abhängigkeit: Stufen 1c, 2, 3 und 5.

### Stufe 6b: Umsetzung nach Größe und Komplexität (XL nach Dateizahl, inhaltlich mittel)

**Nutzen:** Heikle kleine Aufgaben gehen sofort an die richtige Stufe, mechanische große werden billiger, und die Zuordnung steht nur noch an einer Stelle.

- **Erster Schritt:** Budget messen (IC-10).
- Auswahl `implement` mit Matrix und `complexity`, `select: implement` in den Pipelines außer `quick-fix`.
- Matrix und Kriterien in Orchestrator, `junior-developer.md` und `senior-developer.md` aus dem Manifest; ein Satz mit Verweis auf dieselben Kriterien in `developer.md`; Feld `ROOT_CAUSE` in `bug-feature-analyzer.md`; Warnung `routing.matrix-clamped`; O9 und Complexity-Spec nachziehen; `validate_plan_ref`, Plan-Text und Zeile 42 laut IC-13.

Dateien: `routing_selection.py`, `routing_manifest.py`, `pipelines.py`, `config.py`, `config/routing/manifest.yaml`, `config/role-defaults.yaml`, `agents/1-generic/{orchestrator,junior-developer,developer,senior-developer,bug-feature-analyzer}.md`, `docs/guides/quality-pipelines.md`, Complexity-Konzept und -Spec, `scripts/run_role_routing_eval.py` (`--check` für `rating`), `tests/routing-llm-eval/roles/catalog.manual.yaml`, CHANGELOG, Golden-Dateien, Tests (auch `test_role_routing_eval_catalog.py`, dessen Höchstzahl gepflegter Fälle steigt).
Dazu das Raster nach IC-17: Manifest-Abschnitt `complexity`, `_rating.md`, Bewertungszeile, `check_rating` und die 60 Fälle der Kategorie `rating`.
Abhängigkeit: Stufe 6a.

### Stufe 6c: Skala und Matrix je Projekt anpassen (M)

**Nutzen:** Projekte ändern Zellen, Standard und Klassen in ihrer YAML-Datei, geprüft durch den Sync, und merken, wenn sich das Framework darunter ändert. Die Bedienung in der UI folgt in 8b.

Dateien: `routing_manifest.py`, `routing_selection.py`, `config/project-config.schema.json`, `docs/guides/framework-reference.md`, CHANGELOG, Tests.
Abhängigkeit: Stufe 6b.

### Stufe 7: Inhalte schärfen (M)

**Nutzen:** Der Orchestrator bekommt klare Grenzen dort, wo heute mehrere Rollen passen.

Die wichtigsten Fälle, vom Nutzer bestätigt (Entscheidung 10). Die Trigger stammen aus Analyse §5 und werden vor der Umsetzung mit dem Lint abgeglichen:

| Anfrage | Ziel | Mittel |
|---|---|---|
| System oder Architektur entwerfen | `concept-architect` | `not_for` an `senior-developer` |
| Bug beheben | Pipeline `bugfix` nach Bestätigung; ohne Pipeline `developer` | keins, folgt aus der Reihenfolge in IC-8 |
| Bug nur melden | `feedback` | `not_for` an `developer` |
| Issue triagieren | `bug-feature-analyzer` über das Eskalations-Gate | `not_for` an `feedback` |
| System statt Oberfläche entwerfen | `concept-architect` | `not_for` an `ui-ux-designer` |
| Konzept oder Design-Dokument prüfen | `concept-reviewer` | `not_for` an `ui-ux-designer` |
| Doku für externe Leser | `technical-writer` | `not_for` an `documenter` |
| Release Notes schreiben | `release` | `not_for` an `technical-writer` |
| Vorhandene Tests nur ausführen | `test-executor` | `not_for` an `tester` |
| Barrierefreiheit im Browserlauf prüfen | `e2e-tester` | `not_for` an `accessibility-specialist` |
| Wiki aufräumen | `knowledge-gardener` | `not_for` an `knowledge-migrator` |
| Sprint planen | `product-manager` | `not_for` an `planner` |
| Security-Audit | `security-auditor` | `not_for` an `code-reviewer` |

**Vorgezogen (Revision 14):** Trigger und Beispiele von 25 Rollen und die Signale von 4 Pipelines werden schon jetzt im heutigen Format korrigiert, ohne `not_for` und `priority` (`docs/plans/2027-01-01-intent-routes-correction-plan.md`). Vorher-Stand ist der Commit `2555cdd8`. Der Bytezuwachs zählt gegen den Rahmen der Stufe 7 (IC-10). Für Stufe 7 bleiben die `not_for`-Einträge, die Baseline-Einträge und die Beispiele der übrigen Keyword-Rollen (AC-27).

`quick-fix` verliert dabei „Bug fixen“, „Bug beheben“ und „Triage“; „Bug fixen“ und „Bug beheben“ gehören damit nur noch `bugfix`. Für diese Pipelines braucht die Baseline keinen Eintrag mit `resolved_by: accepted`.

Die Zeile Security-Audit ist am 2027-01-01 entschieden (OE-4): `code-reviewer` bekommt ein `not_for` mit Ziel `security-auditor` zu „Security-Audit“. Die beiden Fälle `m-coll-audit-sec-de` und `m-coll-audit-sec-en` bekommen `not: [code-reviewer]` in `expected`; neue Fälle sind nicht nötig. Das Paar `code-reviewer:Audit ~ security-auditor:Audit` bleibt in der Baseline mit `resolved_by: accepted` eingetragen (IC-9).

Dazu kommen Beispiele in beiden Sprachen, die Auflösung der zugehörigen Baseline-Einträge und der neu erzeugte Eval-Katalog. Der PR zeigt die Trigger-Lage aus IC-15 vorher und nachher.

Dateien: `config/routing/manifest.yaml`, Kollisions- und Szenario-Baseline, erzeugte Eval-Kataloge, Tests. Abhängigkeit: Stufen 2, 4, 5 und 6b (Budget).

### Stufe 8: Admin-UI, volle Verwaltung (XL)

**Nutzen:** Das ganze Routing ist ohne YAML zu überblicken, zu ändern und zu prüfen, laut IC-14.

Die Stufe zerfällt in zwei PRs, die einzeln nützen: **8a** zieht die Endpunkte in das eigene Modul um und bringt Übersicht, „Wohin?“, Lücken und Regelebene der Simulation. **8b** bringt die Editoren.

Dateien: `scripts/lib/admin_routing.py` (neu), `docs/ui/admin-routing.js` (neu), `scripts/admin-server.py`, `docs/ui/admin-ui.html`, `docs/api/admin-ui-reference.md`, `config/project-config.schema.json`, Tests, CHANGELOG. Der Pipeline-Editor steht seit 1c und 6a; hier kommen nur Verweise auf ihn dazu.
Abhängigkeit: 8a braucht 3, 4, 5 und 6a; 8b zusätzlich 6c wegen der Ansicht „Einstufung“.

### Stufe 9: Semantische Simulation (L)

**Nutzen:** Auf Wunsch lässt sich mit echten Agenten prüfen, wohin Anfragen gehen, samt Vergleich zweier Stände.

Dateien: `scripts/run_role_routing_eval.py`, `tests/routing-llm-eval/provider-*.sh`, `scripts/lib/admin_routing.py`, `docs/ui/admin-routing.js`, `docs/guides/routing-simulation.md` (neu), Tests mit Testprogramm statt Provider.
Abhängigkeit: Stufe 5; der UI-Teil braucht 8a, der Umfang `rating` 6b. Die CLI allein ist auch ohne UI nutzbar.

Reihenfolge: 1a → 1b → 2 → (3, 4 und 5 parallel möglich) → 6a → 6b → (6c und 7 parallel möglich) → 8a → 8b und 9. Stufe 1c läuft unabhängig und muss vor 6a fertig sein. Stufe 7 folgt auf 6b, damit das Budget feststeht; 8a kann schon nach 6a beginnen.

## Offene Fragen + Risiken

### Offene Fragen an den Nutzer

Derzeit keine. Alle bisherigen Fragen sind beantwortet und stehen als Entscheidungen 10 bis 19 oben. Die Prüfung der Matrix (IC-17) hat keine Änderung ergeben, über die der Nutzer entscheiden müsste. Offen ist nur die Freigabe der Spec.

Zwei Lesarten, bitte widersprechen, falls falsch: „bewerzbar“ ist als „bewertbar“ gelesen (Entscheidung 16), und `.gitmodules` sowie der Submodul-Pfad `.agent-meta` zählen zu den Dateien aus Entscheidung 17.

Was der Nutzer mit der Annahme der Matrix außerdem bekommt:

- Kleine Aufgaben, bei denen sich Aufrufer anpassen müssen oder Daten umgeschrieben werden, gehen an `senior-developer` statt wie heute an `principal-developer`.
- `junior-developer` darf Routine-Updates und rein ergänzende Änderungen übernehmen, etwa einen freiwilligen Parameter.
- Gewöhnliche Funktionen über API und Oberfläche sind C2. Das ist billiger, übersieht aber eher etwas Heikles, das niemand nennt.
- C3 und C4 führen heute immer zur selben Rolle. C4 bleibt getrennt, weil daran die Pfaduntergrenze und später die Modellwahl hängen.
- Größenklassen sind fest; nur ihre Grenzen sind einstellbar. Zusätzliche Klassen gibt es für die Komplexität.
- Ein direkter Fehlerbericht ohne bekannte Ursache kostet einen zusätzlichen Analyselauf.
- Nennt ein Plan eine zu niedrige Entwickler-Stufe, gilt die Matrix; eine höhere bleibt. Eine vom Nutzer genannte Rolle bleibt immer.
- Dokumentation unter heiklen Namen, etwa `docs/auth/login.md`, zählt als C4 und geht an `senior-developer`, wenn sie als Umsetzung vergeben wird. Ein geplanter `documenter` bleibt.
- Geplante Rollen außerhalb der Entwicklung (Tests, Dokumentation, Git) ändert die Matrix nicht.
- Direkte S-Aufgaben haben kein Review. Eine zu niedrige Einstufung kann dort nur `junior-developer` selbst bemerken.
- Die Einstufung wird im Betrieb nicht per Skript geprüft. Wie verlässlich sie ist, bleibt unbewiesen, bis der Nutzer einen Lauf `rating` startet.

### Risiken

| # | Risiko | Umgang | Rest |
|---|---|---|---|
| R1 | Bisher wirkungslose Overrides ändern nach dem Update das Verhalten | Übersichtszeile in jedem Sync, CHANGELOG, Vorschau | mittel, gewollt |
| R2 | Update bricht Syncs mit ungültigen Angaben ab | Übergangsfrist für alles, was die UI schreiben konnte; Liste der übrigen Abbrüche inklusive unbekannter Schlüssel ohne `jsonschema`; der neue ERROR in `--validate` ab Stufe 4 steht im CHANGELOG | gering |
| R3 | `not_for` verbessert die LLM-Entscheidung nicht wie erhofft | Regelebene der Simulation zeigt, ob die Daten eindeutiger werden; Einträge sind einzeln rücknehmbar. Ob das LLM besser entscheidet, bleibt ohne semantischen Lauf **unbelegt** | mittel, vom Nutzer so entschieden |
| R4 | Schädlicher oder zu breiter Fragmenttext | geschützte Trigger, IC-7, Review der Register | bleibt bei Synonymen, siehe IC-7 |
| R5 | Projektrollen fehlen in der `AGENT_ALLOWLIST` des Opencode-Plugins (`runtime_gate.py:214-223` liest nur Framework-Rollen). Laut Plugin-Vorlage (`runtime-gate.opencode-v2-plugin.js.tmpl:253-259`) sind ihnen dort `edit` und `shell` verwehrt. Mit Stufe 3 werden sie häufiger angesprochen und die Lücke fällt eher auf. | Bewusst nicht hier gelöst, weil Routing-Daten keine Rechte vergeben sollen. Eigenes Issue vor Stufe 3 anlegen. | mittel |
| R6 | Der Freiraum von 914 Bytes reicht nicht | Zuwachs je Stufe in IC-10, weniger `not_for`; kein stiller neuer Pin | gering |
| R7 | Zu viele Fehlalarme bei `substring` | nie über WARNING, Baseline, Mindestlänge 4 | gering |
| R8 | Überschneidung mit der Complexity-Spec und der Modularisierung von `admin-server.py` (#1273) | Stufen vor Beginn gegen den dann aktuellen Stand abgleichen | gering |
| R9 | Ein Skill ist aktiv, sein Repo aber nicht geklont; die Zeile zeigt auf eine fehlende Rolle | `routing.target-missing` am Sync-Ende; die Template-Regel verbietet Ersatzrollen | gering |
| R10 | `sync.py --check` rechnet einen ganzen Sync durch und kann in großen Projekten dauern | nur beim Öffnen und nach Speichern oder Sync, mit Ladeanzeige | gering |
| R11 | Mehr Spezialisten machen Reviews langsamer und teurer; schwierige und heikle Aufgaben laufen auf teureren Entwickler-Stufen, kleine einfache in Pipelines auf einer schwächeren | `max-parallel-agents`, ab Runde 2 nur offene Befunde und betroffene Sicherheitsrollen, inaktive Rollen kosten nichts, `disable-rules`, `select: null`; `security-auditor` nur bei heiklen Pfaden und Lieferkette (das trifft jedes Paket-Update), `quick-fix` ausgenommen; Kostentabelle in IC-12, CHANGELOG | mittel |
| R12 | Das LLM übersieht eine Regel oder liest `_selections.md` nicht | Kontrolle gegen den Diff durch `code-reviewer`, bei Providern mit Shell per Skript | gering mit Skript, mittel ohne |
| R16 | Heikler Code unter unauffälligem Pfad entgeht `security-auditor`; ebenso ein neuer Stand eines Submoduls außer `.agent-meta` | `code-reviewer` meldet ihn nach Inhalt; Pfade je Projekt erweiterbar. Für die C4-Untergrenze gibt es keine solche Inhaltskontrolle (IC-12) | mittel, durch Nutzerentscheidung 13 in Kauf genommen |
| R17 | Das LLM stuft die Komplexität falsch ein | Ja/Nein-Kriterien mit Beispielen, Pfaduntergrenze, im Zweifel höher, Bewertungszeile im Dispatch, ESCALATE-Card. Ob das Raster verlässlich ist, bleibt **unbelegt**, bis der Nutzer einen Lauf `rating` startet | mittel |
| R19 | Das LLM liest `_rating.md` nicht oder vergisst es nach einer Kontext-Verdichtung | Die Zeile verlangt eine Kriterien-ID, die nur dort steht; gelesen wird, wenn die Kriterien nicht im Kontext stehen. Eine erfundene ID fällt im Betrieb nicht sicher auf | mittel |
| R20 | Eine Projektklasse macht die Skala unscharf | höchstens vier zusätzliche Klassen, Kriterien Pflicht, Untergrenze geschützt, eigene `rating`-Fälle möglich | gering |
| R18 | Ein Projekt-Override friert eine Pipeline in Listenform ein | UI schreibt feldweise und warnt vor der Listenform | gering |
| R13 | Ein Skill zieht mit einem breiten Muster wie `**/*.py` die Umsetzung an sich | nur hinter Framework-Regeln, reine Platzhalter verboten, Review der Register; betrifft nie Reviews | gering |
| R14 | Die Simulation wird für einen Beweis des Betriebs gehalten | Grenzen stehen in IC-15 und in der Ansicht; Isolation und Modell stehen an jedem Ergebnis | gering |
| R15 | Das Vorhaben ist groß; spätere Stufen veralten in der Spec | jede Stufe nützt für sich, vor 6a, 6b, 8 und 9 wird der Stand abgeglichen | mittel |

### Nicht geprüft

- Diese Spec beruht auf Code-Lesen und den gelieferten Probe-Sync-Ergebnissen. Tests und Sync wurden dafür nicht ausgeführt.
- Die Zahl der Teilwort-Kollisionen (rund 80) ist eine Schätzung der Analyse. Stufe 4 misst sie.
- Codex wurde im Probe-Sync nicht getestet. Stufe 1a deckt alle Provider mit `handoff_format` über Tests ab.
- Laufzeit von `sync.py --check` und ob es in jedem Projekt direkt nach einem Sync Exit 0 liefert, ist nicht gemessen. Stufe 1a prüft das zuerst; ein dauerhaft veralteter Stand wäre ein Fehler im Sync.
- Ob weitere Prüfungen den neuen Schlüssel `routing` in Skill-Register und Plugin-Katalog ablehnen, ist vor Stufe 3 zu klären. In den gelesenen Validatoren wurde keine solche Prüfung gefunden.
- Die 250 und 150 Bytes für 6a und 6b samt Einsparung sind von Hand gezählt oder geschätzt. Ob im Testprojekt des Budgets die Entwickler-Stufen aktiv sind, ist nicht geprüft; ohne sie entfallen Matrix und Einsparung gemeinsam. Sie zählen im vollen Profil, das die Pipeline-Blöcke einbettet und die knappste Grenze hat. Beide Stufen messen zuerst.
- Der Fehler mit `loop_ref` im Pipeline-Editor ist durch Code-Lesen belegt, nicht im Browser nachgestellt. Ob ausgelieferte Pipelines die neue Prüfung aus IC-16 sofort bestehen, zeigt erst Stufe 1c.
- Wie oft die Pfadgruppen in echten Repos treffen, ist nicht gemessen. Die Muster wurden nur von Hand gegen die Dateinamen aus AC-65 geprüft. Ob `_selections.md` mit den längeren Mustern unter 6.000 Bytes bleibt, zeigt erst Stufe 6a.
- Ob `claude` und `opencode run` einen Prompt mit führendem `-` als Option lesen, ist nicht ausprobiert. Der Validator schließt den Fall aus.
- Ob `claude -p` im Wegwerf-Verzeichnis zusätzlich nutzerweite Anweisungen lädt oder Dateien außerhalb lesen kann, ist nicht geprüft. Stufe 9 klärt das, bevor ein Lauf als `isolation: process` gilt.
- Raster und Beispiele sind am Schreibtisch entstanden. Kein Modell hat damit bisher eingestuft; auch die Gegenprobe in IC-17 ist die Lesart des Autors. Die Größe von `_rating.md` (rund 7.700 Bytes) und die Kosten eines Laufs `rating` sind geschätzt.
- Die Trefferzahlen der Trigger-Lage kennt erst Stufe 5; diese Spec sagt keinen Wert voraus.

## Trace-Anker: spec-id: SPEC-intent-routing-manifest
