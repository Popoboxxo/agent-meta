# Umsetzungs-Review: Intent-Routing Stufen 1a, 1b, 1c

> Status: ABGESCHLOSSEN
> Gilt für das Code-Review. Die Browser-Prüfung der Admin-UI ist offen: Playwright konnte keinen Browser starten.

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
| hoch | 2 | R-01, R-02 |
| mittel | 3 | R-03, R-04, R-05 |
| niedrig | 10 | R-06 bis R-15 (R-13 bis R-15 nur gelesen, siehe Browser-Prüfung) |

AC der drei Stufen: 25, davon 23 erfüllt, 2 teilweise (AC-3, AC-32), 0 nicht erfüllt. Die Browser-Prüfung für AC-32 war blockiert, weil der Browser nicht startete.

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
| 32 | 1a | teilweise | statisch ab `tests/test_admin_routing_api.py:709`; Bedienung im Browser nicht geprüft (Blocker, siehe Browser-Prüfung) |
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

1. R-01 und R-02, dazu #1863 und #1864.
2. #1860 mit #1856 und R-09.
3. #1851, #1857, #1862, danach R-06 bis R-08 sowie R-13 und R-14. R-15 passt zu R-02 in Schritt 1.
4. Browser installieren und die Browser-Prüfung nachholen; erst danach ist AC-32 abschließend bewertbar.

## Browser-Prüfung der Admin-UI

**Ergebnis: nicht durchgeführt, blockiert.** Der Browser startete nicht. Keine Seite wurde geöffnet, kein Schreibtest lief. Die Befunde R-13 bis R-15 stammen aus dem Lesen des Codes, nicht aus dem Browser.

### Blocker

- Der Playwright-MCP-Server erwartet Chromium in Revision 1259. Vorhanden sind 1228 und 1234; für 1255 gibt es einen Symlink auf 1234.
- Jeder Aufruf (`browser_tabs`, `browser_navigate`) endete mit `Browser "chrome-for-testing" is not installed`.
- Vermutliche Ursache: `config/plugin-catalog.yaml:282` startet `@playwright/mcp@latest` ohne feste Version. Eine neue Version verlangt dann eine Revision, die noch nicht installiert ist.
- Nicht umgangen: Die Installation schreibt außerhalb des Repos in den Nutzer-Cache und war nicht beauftragt. Ein Symlink oder ein anderes Browser-Skript wurde ebenfalls nicht verwendet.
- **Lösung:** `npx @playwright/mcp install-browser chrome-for-testing` nach Freigabe ausführen, dann die Prüfung wiederholen. Dauerhaft die MCP-Version festlegen.

### Umgebung

- Wegwerf-Klon von `2555cdd8`, Server nur an `127.0.0.1:7561`, ohne Viz und MCP, Modus `super_admin`, ohne Token.
- `GET /api/mode` nannte den Klon als `root`; die Prozess-Argumente ebenso.
- Der Server ist beendet, der Klon hat keine geänderten Dateien.

### Prüfschritte

| Schritt | Ergebnis |
|---|---|
| Endpunkte beider Ansichten per HTTP (`/`, Routing-Modell, Pipelines, Reflexionspaare, Hierarchie, Provider) | alle HTTP 200 |
| `GET /api/sync/state` im frischen Klon | `null` mit `not_generated`, wie in IC-11 verlangt; die Anzeige ist nicht geprüft |
| Konsole, CSP-Verstöße, Darstellung, Quellen je Feld, Vorschau, Sync-Hinweis | nicht geprüft (Blocker) |
| Filter | am Code gelesen: Die Routing-Ansicht enthält keinen Filter, IC-11 verlangt keinen |
| Schreibtests Routing und Pipelines, Projekt- und Framework-Ebene | nicht geprüft (Blocker) |
| Ungültige Eingaben, Anzeige von R-01 und R-02 | nicht geprüft (Blocker) |
| #1862 und #1864 in der UI | nicht geprüft; die Reproduktionen oben liefen ohne Browser |
| Tastatur, Fokus, Accessibility-Snapshot, schmale Breite | nicht geprüft (Blocker) |
| Verlust ungespeicherter Eingaben | nicht geprüft; laut Code schützt ein nativer `confirm`-Dialog (`docs/ui/admin-ui.html:1418`), der mit den erlaubten Werkzeugen nicht bedienbar ist |

### Befunde aus dem Lesen

#### R-13 (niedrig, nicht blockierend, Einschätzung): Fokus geht beim Verschieben und Löschen von Stages verloren

- **Beleg, gelesen:** `renderForm` ersetzt das Formular und stellt den Fokus nur über eine Element-ID wieder her (`docs/ui/admin-ui.html:6024`). Die Knöpfe zum Verschieben und Löschen (`docs/ui/admin-ui.html:6149`) und „+ Add stage“ haben keine ID.
- **Auswirkung:** Wer per Tastatur eine Stage um mehrere Plätze verschiebt, muss nach jedem Schritt neu dorthin navigieren.
- **Lösung:** IDs für die Knöpfe; nach dem Verschieben den Fokus auf die neue Position setzen, nach dem Löschen auf die Nachbar-Stage.

#### R-14 (niedrig, nicht blockierend, Einschätzung): Ungültige Rundenzahl wird still zu 1

- **Beleg, gelesen:** Ein leeres Feld, `0` oder ein negativer Wert in „Max iterations“ setzt `max_iterations` auf 1 (`docs/ui/admin-ui.html:6225`). Das Feld zeigt weiter die Eingabe, eine Meldung fehlt.
- **Auswirkung:** Gespeichert wird ein anderer Wert als angezeigt. Nur der Vergleich vor dem Speichern und der JSON-Teil zeigen ihn.
- **Lösung:** Wert nicht ersetzen, sondern am Feld melden, wie es die Priorität in der Routing-Ansicht macht.

#### R-15 (niedrig, nicht blockierend, Einschätzung): „Add pipeline“ nutzt den nativen Dialog

- **Beleg, gelesen:** `prompt()` in `docs/ui/admin-ui.html:5799`, obwohl `promptDialog` vorhanden ist (`docs/ui/admin-ui.html:951`). #1687 (U12) hat denselben Punkt für Backups behoben.
- **Auswirkung:** Der Ablauf ist mit den erlaubten Browser-Werkzeugen nicht prüfbar, und eine Namensregel (R-02) lässt sich nicht am Feld melden.
- **Lösung:** `promptDialog` verwenden, zusammen mit der Namensregel aus R-02.

### AC-32

**Teilweise erfüllt, nicht abschließend bewertet.** Die statischen Tests bestehen; Nutzbarkeit, Zurücksetzen und Tastaturbedienung sind im Browser weiterhin unbelegt. R-13 betrifft die Bedienung per Tastatur, widerlegt sie aber nicht.

## Evidenz

| Testlauf | Ergebnis |
|---|---|
| Routing-Manifest, Pipeline-Editor, Pipelines, Zeilenformat, Detaildatei, Aufrufstellen, Importzyklus (8 Dateien) | 633 bestanden |
| Admin-Routing-API, UI-Batch 4, Orchestrator-Text, Rollenrouten, Kontextbudgets (6 Dateien) | 231 bestanden, Exit 0 |
| `tests/test_admin_server.py` | 254 bestanden |

Summe: 1118 bestanden, 0 fehlgeschlagen (Python 3.13). Beim ersten und dritten Lauf lief die Ausgabe durch eine Pipe; belegt ist dort die Ergebniszeile, nicht der Exit-Code.

## Nicht geprüft

- Die gesamte Admin-UI im echten Browser: Laden, Konsole, CSP, Schreibtests, Fehlermeldungen, Tastatur, Fokus, Screenreader, Kontrast, schmale Breite. Grund: Der Browser startete nicht.
- R-13 bis R-15 sind nur am Code gelesen.
- Inhalt von K1–K5 der Spec, weil kein Dokument die Kürzel auflöst.
- Voller Testlauf und Python 3.9 lokal (CI war grün); Goldens, Szenarien und `tests/test_compact_matrix.py` liefen hier nicht.
- Parallelfälle der übrigen Schreibwege ohne Sperre und des Fleet-Wegs: nur gelesen.
- Wirkung des Orchestrator-Textes auf ein echtes Modell.
- Andere Provider als Claude bei den Sync-Proben.
