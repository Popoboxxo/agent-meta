# Umsetzungs-Review: Intent-Routing Stufen 1a, 1b, 1c

> Status: ABGESCHLOSSEN
> Code-Review an `2555cdd8`, Browser-Prüfung der Admin-UI an `972ff247` (PR #1874).

- Datum: 2027-01-01
- Auftrag: unabhängiges Review der Umsetzung gegen Spec und Plan, ohne Korrekturen
- Scope: `705ee94a` (1a, PR #1833), `81686c68` (1b, PR #1846), `2555cdd8` (1c, PR #1850); geprüfter Stand `2555cdd8`

## Kontext

- Spec: `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Revision 12).
- Plan: `docs/plans/2026-12-31-intent-routing-stages-1a-1c-plan.md`.
- „Reproduziert“ heißt: mit Wegwerf-Skripten über die echte Admin-API, den echten Editor-Code (Node-Testharness) oder echte Syncs in Probe-Projekten beobachtet.

## Ergebnis

**Urteil: Korrekturen nötig (CHANGES_REQUESTED), Note C, Wirkungsradius SIGNIFICANT.** Resolver (1a) und Orchestrator-Text (1b) sind solide. Die Lücken liegen in der Schreibprüfung von 1c: Sie nimmt Werte an, mit denen der nächste Sync abbricht.

| Schwere | Anzahl | IDs |
|---|---|---|
| kritisch | 0 | – |
| hoch | 3 | R-01, R-02, R-16 |
| mittel | 3 | R-03, R-04, R-05 |
| niedrig | 11 | R-06 bis R-15, R-17 |

R-16 und R-17 stammen aus der Browser-Prüfung. R-01, R-02, R-04, R-10 und R-15 sind in PR #1874 behandelt (offen, nicht gemergt).

AC der drei Stufen: 25, davon 23 erfüllt, 2 teilweise (AC-3, AC-32), 0 nicht erfüllt. AC-3 bezieht sich auf `2555cdd8`; AC-32 ist im Browser an `972ff247` bewertet.

### Befunde

#### R-01 (hoch, blockierend, verifizierbar): Speichern nimmt Signalwörter an, die den Sync stoppen

- **Beleg, reproduziert:** `a|b`, `a;b`, `{{FOO}}`, `<b>`, Zeilenumbruch, leerer Text und führendes Leerzeichen in `quality-pipelines.overrides.quick-fix.signal_keywords` ergeben HTTP 200. Der folgende Sync endet mit Exit 1 und `routing.invalid-entry`, ohne eine Datei zu ändern. `a|b` wurde auch über den Dokument- und den Framework-Weg angenommen.
- **Ursache:** `check_pipeline_config` (`scripts/lib/pipelines.py:748`) prüft nur den Typ. Die Zeichenprüfung steht allein in `check_pipeline_signals` (`scripts/lib/routing_manifest.py:325`).
- **Verstoß:** IC-6 definiert „Fehler“ als Sync-Abbruch **und** HTTP 400. Die Migrationsliste der Spec und `CHANGELOG.md` zählen Signale mit verbotenen Zeichen dazu.
- **Auswirkung:** Ein Tippfehler in der Admin-UI legt jeden weiteren Sync des Projekts still; die UI meldet Erfolg.
- **Lösung:** `text_problem` je Signal in `check_pipeline_config` aufrufen. Den Importzyklus prüfen; `scripts/lib/routing_text.py` ist der gemeinsame Ort. Tests für alle drei Speicherwege.

#### R-02 (hoch, blockierend, verifizierbar): Pipeline-Namen werden nirgends geprüft

Der Name wird in `sync_pipeline_detail_files` (`scripts/lib/pipelines.py:1612`) zum Dateinamen `<name>.md`. „Add pipeline“ (`docs/ui/admin-ui.html:5798`) übernimmt jede Eingabe. Alle neun Probenamen wurden mit HTTP 200 gespeichert.

| Name | Reproduzierte Folge |
|---|---|
| `a/b` | Sync läuft und schreibt `a/b.md`. Nach dem Entfernen der Pipeline bricht **jeder** Sync mit `ValueError: Invalid name 'a/b.md.sync-backup-…'` ab (`scripts/lib/rule_index.py:158`) |
| `../../…` | Traceback im Sync statt einer Meldung. `safe_path` verhindert das Schreiben außerhalb; `project.yaml` wurde da schon neu geschrieben |
| `../agents/developer` | wie oben, kein Überschreiben der Agentendatei |
| Name mit Zeilenumbruch und `## …` | eigene Überschrift in der erzeugten `orchestrator.md` (drei Stellen) |

- **Auswirkung:** Der Fall `a/b` ist über die UI nicht reparierbar, weil die Datei und der Index-Eintrag von Hand entfernt werden müssen. Traversal führt nicht zu einem Schreibzugriff außerhalb.
- **Einordnung:** Die Sync-Schwäche ist älter. Seit 1c ist sie für `project_admin` über die UI erreichbar.
- **Lösung:** Namensregel (Vorschlag `^[a-z0-9][a-z0-9_-]*$`) in `check_pipeline_config`, beim Sync mit Übergangsfrist. Zusätzlich `cleanup_stale_managed_files` auf `stale_path.name` umstellen, damit betroffene Projekte sich erholen.

#### R-03 (mittel, nicht blockierend, verifizierbar): Paralleles Speichern verliert eine Pipeline-Änderung (#1860)

- **Beleg, reproduziert:** Während `POST /api/model-source` zwischen Lesen und Schreiben angehalten ist, liefert das Speichern einer Pipeline HTTP 200. Danach fehlt `quality-pipelines` in der Datei.
- **Ursache:** `_handle_post_model_source` (`scripts/admin-server.py:7723`) schreibt ohne `_PROJECT_CONFIG_WRITE_LOCK` (`scripts/admin-server.py:1970`). Weitere Schreibwege ohne Sperre, am Code gelesen: Zeilen 6650, 6669, 7806, 7927, 8030, 9672 und der Fleet-Weg 10060.
- **Lösung:** Sperre über den ganzen Zyklus aus Lesen, Ändern und Schreiben. Eine Sperre nur in `ConfigManager.write` (Vorschlag im Issue) reicht **nicht**, weil das Lesen davor liegt.

#### R-04 (mittel, nicht blockierend, verifizierbar): Doppelte Stage-IDs werden angenommen (#1863)

- **Beleg, reproduziert:** Schlüssel `triage` mit `id: root-cause` ergibt zwei Stages `root-cause`; HTTP 200, keine Warnung. Auch doppelte IDs in der Listenform werden angenommen.
- **Ursache:** `_merge_stage` (`scripts/lib/pipelines.py:207`) lässt die ID im Inhalt gewinnen; `check_pipeline_config` prüft keine Eindeutigkeit.
- **Lösung:** abweichende und doppelte IDs melden, HTTP 400 beim Speichern, WARNING beim Sync. Die Prüfung muss die Listenform einschließen.

#### R-05 (mittel, nicht blockierend, verifizierbar): `condition: null` schaltet alle Pipelines ab (#1851)

- **Beleg, reproduziert:** Eine Stage in Listenform mit `mode: conditional` und `condition: null` lässt den Sync mit Exit 0 durchlaufen; die Detaildateien der übrigen Pipelines werden entfernt. Meldung: `argument of type 'NoneType' is not iterable`.
- **Ursache:** `_stage_dod_flag_inactive` (`scripts/lib/pipelines.py:409`). Betrifft nur handgeschriebene Config, das Speichern weist den Wert ab.
- **Lösung:** wie im Issue; zusätzlich die Listenform testen.

#### R-06 (niedrig, nicht blockierend, verifizierbar): Reflexionspaare kaum geprüft

- **Beleg, reproduziert:** `PUT /api/reflection-pairs` nimmt für sechs der ausgelieferten Paare `max_iterations` `0`, `-3` und `"x"` an, ebenso doppelte Paar-IDs und Einträge, die kein Mapping sind. Für das direkte `loop` gilt dagegen mindestens 1.
- **Auswirkung:** nur Framework-Weg (`super_admin`); der Wert landet im Orchestrator-Text.
- **Lösung:** dieselbe Untergrenze und Typprüfung je Paar, Eindeutigkeit der ID.

#### R-07 (niedrig, nicht blockierend, verifizierbar): Tippfehler in Schlüsseln bleiben still

- **Beleg, reproduziert:** `quality-pipelines.overides` und falsch geschriebene Stage-Felder ergeben HTTP 200 ohne Hinweis, der Sync ohne Warnung. Die Änderung wirkt nicht.
- **Einordnung:** Unbekannte Felder müssen laut AC-57 erhalten bleiben. Passend ist daher ein Hinweis, kein Fehler.
- **Lösung:** WARNING `pipeline.unknown-key` mit ähnlichstem Namen.

#### R-08 (niedrig, nicht blockierend, verifizierbar): Vorschau strenger als Speichern

- **Beleg, reproduziert:** Ein Override mit ungültiger Form von `stages`, den der Sync in der Übergangsfrist duldet, ergibt in `POST /api/routing/preview` HTTP 400, sobald der Abschnitt `quality-pipelines` mitgeschickt wird.
- **Auswirkung:** derzeit nur für API-Nutzer, die Routing-Ansicht schickt nur `routing-overrides`.
- **Lösung:** Vorschau mit `check_pipeline_config` prüfen.

#### R-09 (niedrig, nicht blockierend, verifizierbar): Dokument-Speichern umgeht Kommentarschutz

- **Beleg, reproduziert:** `PUT /api/config/role-defaults` entfernt alle Kommentare mit HTTP 200; die Pipeline-Routen melden dafür 409 `lossy`. Auch ein veralteter `base_hash` wird dort ignoriert (#1856).
- **Einordnung:** älteres Verhalten des allgemeinen Editors.
- **Lösung:** zusammen mit #1856 auf den gemeinsamen Schreibweg legen.

#### R-10 (niedrig, nicht blockierend, verifizierbar): Falscher Pfad bei Apostroph im Namen

- **Beleg, reproduziert:** Der eigene Name `it's` erscheint als `framework: quality_pipelines.it`. Ursache ist der reguläre Ausdruck in `check_pipeline_config`. Die Namensregel aus R-02 erledigt das.

#### R-11 (niedrig, nicht blockierend, Einschätzung): Große Dateien, doppelte Mischlogik

- `scripts/admin-server.py` wuchs von 10071 auf 10657 Zeilen, `docs/ui/admin-ui.html` von 14900 auf 15693. Das neue Modul `scripts/lib/routing_manifest.py` bleibt mit 564 Zeilen unter der Grenze.
- Die Mischregeln stehen in Python (`scripts/lib/pipelines.py:220`) und gespiegelt in JavaScript (`docs/ui/admin-ui.html:5458`, `docs/ui/admin-ui.html:5498`). Tests vergleichen beide Seiten; das Risiko ist begrenzt.
- **Lösung:** Pipeline- und Routing-Dienst bei nächster Gelegenheit in eigene Module ziehen. Kein eigener Umbau nur dafür.

#### R-12 (niedrig, nicht blockierend, Einschätzung): Mehrzeilige Stage-Texte bilden eigene Überschriften

- **Beleg, reproduziert:** `task` mit `\n\n## 99. Injected` erzeugt diese Überschrift in `orchestrator.md`.
- **Einordnung:** Wer die Config schreiben darf, steuert den Prompt ohnehin; keine Rechteausweitung. Es ist eher ein Strukturfehler.
- **Lösung:** Zeilenumbrüche beim Rendern zusammenziehen oder einrücken.

### AC-Erfüllung

| AC | Stufe | Stand | Beleg |
|---|---|---|---|
| 1 | 1a | erfüllt | `tests/test_routing_manifest.py:192`, `:197`, `:207` |
| 2 | 1a | erfüllt | `tests/test_routing_lines_compact.py:362` |
| 3 | 1a | teilweise | Resolver-Fälle ab `tests/test_routing_manifest.py:271`; für Pipeline-Signale fehlt HTTP 400 (R-01) |
| 4 | 1a | erfüllt | `tests/test_routing_manifest.py:102`, `tests/test_admin_routing_api.py:373` |
| 5 | 1a | erfüllt | `tests/test_routing_manifest.py:698`, `:708`, `:724` |
| 6 | 1a | erfüllt | `tests/test_routing_detail_file.py:129`, `:134` |
| 7 | 1a | erfüllt | `tests/test_active_role_call_sites.py:90` |
| 8 | 1a | erfüllt | `tests/test_routing_detail_file.py:139` |
| 9 | 1a | erfüllt | `tests/test_routing_detail_file.py:155`, `tests/test_context_budgets.py:1412` |
| 10 | 1a | erfüllt | `tests/test_routing_manifest.py:437`, `:489` |
| 11 | 1b | erfüllt | `tests/test_orchestrator_name_dispatch.py:100`, `:131`; `agents/1-generic/orchestrator.md:141` |
| 12 | 1a, 1b | erfüllt | `tests/test_routing_lines_compact.py:87`, `:373`; `tests/test_routing_compact_default.py:64` |
| 15 | 1a | erfüllt | `tests/test_routing_manifest.py:781`, `:788`; `tests/test_routing_compact_default.py:138`, `:152` |
| 28 | alle | erfüllt | `tests/test_context_budgets.py` grün; die Warnung `routing.budget` gehört zu Stufe 2 |
| 29 | 1a | erfüllt | `tests/test_admin_routing_api.py:286`, `:342` |
| 30 | 1a | erfüllt | `tests/test_admin_routing_api.py:494`, `:524`, `:580`, `:660` |
| 31 | 1a | erfüllt | `tests/test_admin_routing_api.py:373`, `:385` (Routing-Werte; Signale siehe R-01) |
| 32 | 1a | teilweise | statisch ab `tests/test_admin_routing_api.py:709`; im Browser an `972ff247` geprüft, Mausbedienung bei 1280–1440 px gestört (R-16) |
| 33 | alle | erfüllt | `tests/test_import_acyclicity.py` und `tests/test_routing_manifest.py:804` grün; Python 3.9 nur über die grünen CI-Jobs von PR #1850 belegt |
| 53 | 1c | erfüllt | `tests/test_pipelines.py:1690`, `:1718` (nur `loop`, `loop_ref`, `null`) |
| 57 | 1c | erfüllt | `tests/test_pipeline_editing.py:1433`, `tests/test_ui_batch_4_1593_1594.py` |
| 58 | 1c | erfüllt | `tests/test_pipeline_editing.py:1310`, `:1334`, `:1346` |
| 59 | 1c | erfüllt | `tests/test_pipeline_editing.py:1393`, `:1418`; die Prüftabelle selbst nennt weder Signale noch Namen (R-01, R-02) |
| 60 | 1c | erfüllt | `tests/test_pipeline_editing.py:668`, `:1479`, `:1489`, `:1502`; Ausnahme im Parallelfall #1862 |
| 61 | 1c | erfüllt | `tests/test_pipeline_editing.py:140`, `:165`, `:182`, `:200` (ohne `select` und `delegate_to`) |

### Korrektheit und Sicherheit

| Thema | Ergebnis |
|---|---|
| Resolver | keine Fehler gefunden; fehlerhafte Config führt nicht zu Ausnahmen (`tests/test_routing_manifest.py:536`) |
| Abbruch vor dem ersten Schreiben | bei Routing-Fehlern reproduziert: null geänderte Dateien. Nicht so bei R-02 |
| `sync --check` | Exit 1 bei Routing-Fehlern und bei Traversal-Namen beobachtet |
| Orchestrator-Text | eine Reihenfolge, widerspruchsfrei. `not_for` wird genannt, obwohl erst Stufe 2 es ausgibt; im CHANGELOG dokumentiert |
| Token und Origin | alle schreibenden Methoden rufen beide Prüfungen auf (`scripts/admin-server.py:6110`, `scripts/admin-server.py:6135`), gelesen |
| YAML-Injection | Ausgabe über den YAML-Dumper, Ergebnis wird vor dem Schreiben zurückgelesen |
| XSS | neuer Code setzt Servertexte als Textknoten; CSP-Hashes stimmen mit den Skripten überein (nachgerechnet) |
| Byteidentität bei HTTP 400 | getestet: `tests/test_pipeline_editing.py:296`, `:609` |
| Fleet-Weg | `quality-pipelines` bleibt gesperrt (`tests/test_pipeline_editing.py:600`); Sperre fehlt (R-03) |

**Testqualität:** Die Tests prüfen Verhalten über API, echte Syncs und den echten Editor-Code. Lücken: Zeichen in Signalen, Pipeline-Namen, doppelte IDs, paralleles Schreiben anderer Abschnitte.

### Korrekturen ohne unabhängige Prüfung

PR-Kommentare oder Reviews gibt es zu keinem der drei PRs. Aus Plan, Spec und Commit-Folge ergibt sich die Liste; die Zuordnung „nach der letzten Review-Runde“ ist bei den Commits eine **Vermutung**.

| Korrektur | Bewertung |
|---|---|
| Spec K1–K5 (laut Spec nicht erneut geprüft) | Inhalt nicht zuordenbar: Spec und Plan nennen nur die Kürzel. Offen |
| 1a `f3654772`: veraltete Vorschau, „Remove“, Priorität, Fokus, Entwurfswarnung | in Ordnung nach Lesen: Sequenzzähler, Code-Liste und `badInput` greifen. Im Browser offen |
| 1a `2dc28c3b`: AC-Lücken, Vorschau nach fehlgeschlagenem Speichern | in Ordnung; Tests grün |
| 1b `fc07400a`: Digests nach Merge neu berechnet | nur Budget- und Kompakttests ausgeführt, grün. Goldens nicht erneut ausgeführt |
| 1c `f7f9d5da`: #1852 Rücklesen vor dem Schreiben | in Ordnung, Anker-Fall getestet. Rest: Gleichheitsvergleich verwirft Änderungen (#1857) |
| 1c `f7f9d5da`: #1853 `dry_run` abweisen | wirkt; Reihenfolge der Antworten falsch (#1857) |
| 1c `41ea608d`: Ersatz-Pipeline, `null` bei entfernter Loop-Quelle, Dirty-Zustand, fehlerhafte Einträge | in Ordnung; `tests/test_pipeline_editing.py:1080`, `:1095`, `:1108`, `:1181` |
| 1c `2224e978`: Löschen und Ersetzen während des Speicherns | in Ordnung für die zwei Fälle; Reset fehlt (#1862, reproduziert) |
| 1c `2224e978`: einheitliches Warnformat | unvollständig (#1864, reproduziert) |
| 1c `2224e978`: CSP-Hash | korrekt, nachgerechnet |

### Einordnung der Issues

| Issue | Am Code bestätigt | Schwere | Dringlichkeit |
|---|---|---|---|
| #1856 `base_hash` ignoriert | ja, reproduziert an vier Aufrufen (drei Routen) | mittel | zusammen mit #1860, vor Stufe 8 |
| #1857 Reihenfolge, `1`/`true`, 400 vor 404, Kommentar wandert | ja, alle vier Punkte; 400 vor 403 nur gelesen | niedrig bis mittel | Sammelkorrektur 1c |
| #1860 Sperre fehlt | ja, Datenverlust reproduziert (R-03) | mittel | zuerst von den sechs; Lösungsvorschlag anpassen |
| #1862 Reset während des Speicherns | ja, mit Editor-Code reproduziert | niedrig | Sammelkorrektur 1c |
| #1863 doppelte Stage-ID | ja, reproduziert, auch Listenform (R-04) | mittel | vor 6a, weil `rework_from` Stage-IDs verwendet |
| #1864 Warnung ohne Pfad | ja, reproduziert | niedrig | mit R-01 in derselben Funktion |

Echte Duplikate gibt es nicht. #1856 und #1860 betreffen denselben Schreibweg und gehören in eine Korrektur. #1863, #1864, R-01, R-02 und R-07 ändern `check_pipeline_config` und passen in einen PR.

### Empfohlene Reihenfolge

1. PR #1874 mergen (R-01, R-02, R-04, R-10, R-15, #1864).
2. R-16 (#1878); erst danach ist AC-32 erfüllbar.
3. #1860 mit #1856 und R-09.
4. #1851, #1857, #1862, danach R-06 bis R-08 sowie R-13, R-14 und R-17.

## Browser-Prüfung der Admin-UI

**Ergebnis: durchgeführt.** Speichern, Neuladen, Zurücksetzen und die neuen Schreibprüfungen funktionieren. In der Routing-Ansicht verdeckt die Vorschau-Spalte bei 1280 und 1440 px einen Teil der Bedienelemente (R-16).

**Verlauf:** Der erste Versuch war blockiert (`Browser "chrome-for-testing" is not installed`). Nach Freigabe wurde Chromium-Revision 1259 mit `npx @playwright/mcp install-browser chrome-for-testing` installiert. `config/plugin-catalog.yaml:282` startet weiterhin `@playwright/mcp@latest` ohne feste Version; das Problem kann wiederkehren.

### Geprüfter Stand und Umgebung

- **Getestet wurde `972ff247`** (PR #1874, offen, nicht gemergt: `2555cdd8` plus Korrekturen zu #1866, #1867, #1863, #1864), nicht der oben reviewte Stand `2555cdd8`.
- PR #1874 behandelt R-01, R-02, R-04, R-10 und R-15. Diese Befunde gelten für `main` bis zum Merge weiter.
- Wegwerf-Klon, Server nur an `127.0.0.1:7562`, ohne Viz und MCP, ohne Token, Modus `super_admin`; `GET /api/mode` nannte vor dem ersten Schreiben den Klon als `root`.
- Der Server ist beendet. Im Klon bleiben nur Test-Reste in `.meta-config/project.yaml`.

### Im Browser beobachtet

| Schritt | Ergebnis |
|---|---|
| Laden, Konsole, CSP | beide Ansichten rendern; keine Fehler, Warnungen oder CSP-Meldungen in der Konsole |
| Routing: Quellen, Vorschau, Sync | Badge „Default“ wechselt nach dem Speichern auf „Override“; Vorschau folgt dem Entwurf; im frischen Klon „State unknown: no sync has run yet“ mit „Go to sync“ |
| Routing: Projekt-Override | Trigger und Priorität gespeichert, nach Neuladen vorhanden, per „Reset to default“ entfernt; Rest `routing-overrides: {}` |
| Pipelines: Projekt-Ebene | eigene Pipeline angelegt, Stage ergänzt, gespeichert, neu geladen, gelöscht; Override gespeichert und per „Reset“ entfernt; dabei verschwindet das leere `custom-pipelines: {}` |
| Pipelines: Framework-Ebene | Beschreibung geändert und zurückgesetzt; Diff je eine Zeile, Kommentare bleiben, danach kein Diff |
| Vergleich vor dem Speichern | zeigt den Diff in einem eigenen Dialog |
| Routing: ungültige Trigger | `a\|b`, `{{FOO}}` werden am Feld abgewiesen, Leereingabe ignoriert; Priorität `-5` wird abgewiesen, der alte Wert bleibt |
| Pipelines: ungültige Signale | `a\|b`, `{{FOO}}` abgewiesen (R-01 behoben); Meldung im Dialog „Save rejected“ und in der Statuszeile, nicht am Feld |
| „Add pipeline“ | eigener Dialog (R-15 behoben); `a/b`, `it's`, leer: Fehler am Feld mit `invalid`, Dialog bleibt offen (R-02, R-10 behoben); `aria-describedby` am Code bestätigt |
| Enter und Escape | Enter bei gültigem Namen schließt ohne erneutes Öffnen; Escape schließt; Fokus kehrt zum auslösenden Knopf zurück |
| Doppelte Stage-ID | abgewiesen mit Pfad (R-04 behoben) |
| Warnung mit Pfad (#1864) | `pipeline.disabled-unknown: override: quality-pipelines.overrides.<name>` im Vergleichs-Dialog |
| Fokus-Sichtbarkeit | Fokusrahmen sichtbar |
| 375 px | Tabelle und Stage-Reihen scrollen in ihrem Bereich; die fixierte Navigation belegt etwa 40 % der Höhe |

### Nur am Code gelesen

- Die Routing-Ansicht enthält keinen Filter; IC-11 verlangt keinen.
- Die Fehlermeldung eines Triggers hängt per `aria-describedby` an der Tag-Gruppe, nicht am Eingabefeld.
- `max_iterations` `0` und leer werden wie negative Werte zu 1.

### Befunde zur Bedienung

#### R-16 (hoch, blockierend, verifizierbar): Vorschau-Spalte verdeckt Bedienelemente der Rollentabelle (#1878)

- **Beleg, im Browser beobachtet:** Bei 1280×900 und 1440×900 scheitert der Mausklick auf „Reset Priority“ und „Reset to default“, weil ein anderes Element den Zeiger abfängt. Bei 1280 px beginnt die Vorschau-Spalte bei x=860, die Tabelle reicht bis x=1037. Bei 1920 und 375 px waren die Knöpfe klickbar.
- **Ursache (aus CSS und Maßen gefolgert):** `.grid-routing` in `docs/ui/admin-ui.html` gibt der Tabelle `minmax(0, 3fr)`; sie ist breiter und läuft unter die zweite Spalte.
- **Auswirkung:** Auf üblichen Laptop-Breiten lassen sich Priorität (teilweise), Direkt-Dispatch und beide Zurücksetzen-Knöpfe nicht mit der Maus bedienen. Betrifft alle Rollen.
- **Lösung:** Linke Spalte mit `min-width: 0; overflow-x: auto`, oder die Vorschau früher unter die Tabelle setzen.

#### R-13 (niedrig, nicht blockierend, verifizierbar): Fokus geht nach Stage- und Pipeline-Aktionen verloren (#1879)

- **Beleg, im Browser beobachtet:** Nach Verschieben (per Enter), „+ Add stage“, Löschen einer Stage, „Delete pipeline“ und „Reset“ einer Pipeline liegt der Fokus auf dem Dokument.
- **Ursache, gelesen:** `renderForm` stellt den Fokus nur über eine Element-ID wieder her; die Knöpfe haben keine.
- **Auswirkung:** Per Tastatur muss nach jedem Schritt neu navigiert werden.
- **Lösung:** IDs für die Knöpfe und ein festes Fokusziel nach jeder Aktion.

#### R-14 (niedrig, nicht blockierend, verifizierbar): Ungültige Rundenzahl wird still zu 1 (#1880)

- **Beleg, im Browser beobachtet:** Eingabe `-3` in „Max iterations“; das Feld zeigt `-3`, Vergleich und Datei enthalten `max_iterations: 1`, ohne Meldung.
- **Auswirkung:** Gespeichert wird ein anderer Wert als angezeigt.
- **Lösung:** Am Feld melden statt ersetzen, wie bei der Priorität.

#### R-15 (niedrig, behoben in PR #1874): „Add pipeline“ nutzt den nativen Dialog

- **Beleg, gelesen an `2555cdd8`:** `prompt()` statt `promptDialog`. An `972ff247` im Browser als eigener Dialog beobachtet.

#### R-17 (niedrig, nicht blockierend, verifizierbar): Stage-Felder ohne Stage-Bezug im zugänglichen Namen (#1881)

- **Beleg, Accessibility-Snapshot:** „Stage ID“, „Mode“, „Agent“, „Task“, „Max iterations“ heißen in jeder Stage gleich; „Move stage 1 left“ und „Description“ wiederholen sich je Pipeline, ohne beschriftete Gruppe.
- **Auswirkung:** Mit Screenreader ist nicht erkennbar, zu welcher Stage ein Feld gehört.
- **Lösung:** Pipeline und Stage als beschriftete Gruppen auszeichnen.

### AC-32

**Teilweise erfüllt (bewertet an `972ff247`).**

- Erfüllt: Die IC-11-Funktionen sind nutzbar und zurücksetzbar, soweit geprüft; Beschriftungen sind verknüpft; die geprüften Abläufe gehen per Tastatur.
- Nicht erfüllt: Bei 1280 und 1440 px sind Bedienelemente der Routing-Ansicht mit der Maus nicht erreichbar (R-16). R-13 und R-17 erschweren die Bedienung mit Tastatur und Screenreader.
- Nicht belegt: die unter „Nicht geprüft“ genannten Felder.

## Evidenz

| Testlauf | Ergebnis |
|---|---|
| Routing-Manifest, Pipeline-Editor, Pipelines, Zeilenformat, Detaildatei, Aufrufstellen, Importzyklus (8 Dateien) | 633 bestanden |
| Admin-Routing-API, UI-Batch 4, Orchestrator-Text, Rollenrouten, Kontextbudgets (6 Dateien) | 231 bestanden, Exit 0 |
| `tests/test_admin_server.py` | 254 bestanden |

Summe: 1118 bestanden, 0 fehlgeschlagen (Python 3.13). Beim ersten und dritten Lauf lief die Ausgabe durch eine Pipe; belegt ist dort die Ergebniszeile, nicht der Exit-Code.

Browser-Belege (lokal, nicht versioniert): Screenshots `.tmp/shot-*.png` im Arbeitsverzeichnis des Reviews, unter anderem `shot-routing-overlap.png` (R-16), `shot-add-dialog.png`, `shot-warning.png`, `shot-pipe-375.png`. In der Browser-Prüfung liefen keine pytest-Läufe.

## Nicht geprüft

- Admin-UI im Modus `project_admin`: Es gibt keine Start-Option für den Modus, er folgt aus dem Aufbau des Wurzelverzeichnisses; ein Zielprojekt mit Submodul wurde nicht aufgebaut.
- Im Browser nicht ausgeführt: Speichern von Format, Detaildatei, Adressierbarkeit, Größenklasse und Direkt-Dispatch; eine vom Server abgewiesene Routing-Eingabe (der Client fängt Trigger und Priorität vorher ab); `max_iterations` `0` und leer; Löschen ganzer Framework-Pipelines; Aktivieren der Zurücksetzen-Knöpfe der Routing-Ansicht per Enter.
- Im Browser nicht ausgeführt: Sync-Stand nach einem echten Sync (`true`/`false`), Wechsel des Vorschau-Providers.
- #1862 (Reset während des Speicherns): Das Zeitfenster ist mit den erlaubten Werkzeugen nicht gezielt treffbar.
- Warnung vor dem Verlust ungespeicherter Eingaben: nativer `confirm`-Dialog, erschien, aber nicht bedienbar.
- Kontrast nicht gemessen, kein echter Screenreader; CSP nur über die Konsole geprüft.
- Inhalt von K1–K5 der Spec, weil kein Dokument die Kürzel auflöst.
- Voller Testlauf und Python 3.9 lokal (CI war grün); Goldens, Szenarien und `tests/test_compact_matrix.py` liefen hier nicht.
- Parallelfälle der übrigen Schreibwege ohne Sperre und des Fleet-Wegs: nur gelesen.
- Wirkung des Orchestrator-Textes auf ein echtes Modell.
- Andere Provider als Claude bei den Sync-Proben.
