# Threat-Model-Re-Review — Fleet-Server Schreibpfad (Phase 3+4)

- Reviewed artifacts: `docs/specs/2026-10-23-fleet-server-spec.md` (`spec-id: SPEC-FLEET-SERVER-2026-10-23`, `status: APPROVED (2026-10-29)`, Revision 1.6) und `docs/plans/2026-10-23-fleet-server-f2-plan.md` (`status: geplant`)
- Branch / Anker-Basis: `feat/fleet-server-f2`; Code-Stand von F1 gemergt (`scripts/fleet-server.py` 1264 Z., `scripts/lib/fleet_client.py` 598 Z., `scripts/lib/fleet_protocol.py` 350 Z.)
- Auftrag: Entry-Kriterium 4 aus Phase 3 (Spec Abschnitt „Phasen"; Plan Abschnitt „Entry-/Exit-Kriterien", Kriterium 4) — „der Threat-Model-Abschnitt der Spec ist für den Schreibpfad durch `concept-reviewer` erneut gereviewt (Wirksamkeitsprüfung laut Threat Model, Frage 4)".
- Modus: Concept-/Threat-Model-Review, 7 Dimensionen plus Wirksamkeitsprüfung nach Threat-Model-Frage 4 (Skill `threat-model-4-questions`). Read-only bzgl. Code, Spec, Plan, Tests. Kein Edit an den reviewed Artefakten, kein Commit, kein Push, kein `pytest`-Lauf.

## Scope

Prüfung des Schreibpfads (Phase 3 `trigger-sync`, Phase 4 `put-config`) gegen den Threat-Model-Abschnitt der Spec (`:766-804`, alle vier Fragen, STRIDE-Tabelle, Restrisiko-Absatz), die zugehörigen Verträge (AC-37 bis AC-46, AC-52, AC-53, IC-4, IC-13, IC-14, IC-15, D11, D12, R-15, R-16, R-17) und die F2-Tasks 1 bis 20 im Überblick. Fünf explizite Review-Fragen; jede wird unten mit `Datei:Zeile`-Evidenz beantwortet.

### Verifizierte Code-Befunde (Grundlage der Bewertung)

| Behauptung aus dem Auftrag | Befund | Evidenz |
|---|---|---|
| `ConfigManager.write` versucht `lib.yaml_patch.patch_top_level` für `key == "project"` und guardet nur den Full-Dump-Fallback | **BESTÄTIGT** | `scripts/admin-server.py:1587-1600` (Patch vor dem Dump), `:1607` `guarded_key = key == "ai-providers" or (key == "project" and patched is None)`, erklärender Kommentar `:1602-1606` |
| `_route_put_config` enthält über die vier IC-15-Aufrufe hinaus `_guard_commit_write` und `_guard_test_environments_config` auf `_deep_merge(existing, body)` | **BESTÄTIGT** | `scripts/admin-server.py:4754-4755`, `:4756-4758`; die vier IC-15-Aufrufe stehen davor in `:4739`, `:4743`, `:4747-4750` |
| `fleet_client._fleet_enabled()` liefert bei unlesbarer Config `True` und cached `self._allow_remote_write` | **BESTÄTIGT** | `scripts/lib/fleet_client.py:408-414`, insbesondere `:410` (Kommentar „an unreadable config never revokes a healthy instance") und `:413` |
| Modulgrößen `fleet_client.py` 598 Z. (Grenze 600), `fleet-server.py` 1264 Z. (Grenze 1300) | **BESTÄTIGT**; zusätzlich `fleet_protocol.py` 350 Z. bei Grenze 350 | `:598` letzte Zeile in `fleet_client.py`; `fleet-server.py:1263` `__main__`-Guard; `fleet_protocol.py:350` letzte Zeile; Grenzen in Spec `:217` |
| F2 greift in Phase 3/4 tatsächlich neues Verhalten ab (F1 lehnt Write-Kommandos ab) | **BESTÄTIGT** | `scripts/fleet-server.py:697-703` (`unknown_command` für `WRITE_COMMANDS`), `scripts/lib/fleet_client.py:566-567` (`_READ_HANDLERS` ohne Write-Eintrag) |

## Findings by severity

### RVW-1 / blocker — Die Prämisse von D12/AC-45 ist durch `patch_top_level` widerlegt; AC-45 und zwei Plan-Schritte sind so nicht erfüllbar (Dimension: Logic gaps, Unchecked assumptions; Phase 4)

- **Widerlegte Prämisse.** Die Spec behauptet an drei Stellen, ein verlustfreies Remote-Schreiben von `project.yaml` sei unmöglich, weil PyYAML keine Kommentare erhält: DECISION A9 `context` (`:170` „ConfigManager.write serialisiert project.yaml mit PyYAML, das Kommentare nicht erhält; der Round-Trip-Guard greift heute nur für ai-providers (VERIFIED)"), IC-15 Schritt 6 (`:719-721`) und R-17 (`:927` „PyYAML erhält Kommentare nie, ein verlustfreies Remote-Schreiben ist damit nicht möglich"). Seit D14 (#1074/#1092) rendert `write` für `key == "project"` nur die tatsächlich geänderten Top-Level-Segmente neu und kopiert jeden unveränderten Abschnitt byteweise, inklusive Kommentaren, Leerzeilen, Reihenfolge und CRLF (`scripts/admin-server.py:1587-1600`, `scripts/lib/yaml_patch.py:1-21` Vertrag, `:184-199` unverändertes Segment verbatim, `:202-215` neue Keys).
- **Folge.** Eine kommentierte `project.yaml`, deren Kommentare in unveränderten Segmenten oder als führender Kommentarblock über dem geänderten Key stehen, wird **verlustfrei** geschrieben: der Patch greift, `guarded_key` ist `False`, die Datei wird ersetzt, `backup` wird gesetzt (`:1620-1623`). Ein `put-config` auf genau dieser Datei endet also mit `ok`, nicht mit `error/comments_lost`.
- **Nicht erfüllbare Stellen.**
  1. **AC-45 Satz 1** (`:854`): „Ein gültiges `put-config` … auf einer `project.yaml` **mit mindestens einer Kommentarzeile** → nach `accepted` Terminal-Ack `error/comments_lost`". Für den Regelfall (Kommentar außerhalb des geänderten Segments) ist das falsch; der Test würde `ok` messen.
  2. **Plan Task 15 Step 6 (f)** (`docs/plans/2026-10-23-fleet-server-f2-plan.md:401`): „dasselbe Kommando auf der **kommentierten** Fixture → `error/comments_lost`" — dieselbe unerfüllbare Erwartung.
  3. **Plan Task 19** `test_ac45_commented_file_aborts_comments_lost` (`:447`) erbt den Fixture-Fehler; ebenso `TestConfigManagerRoundtripGuard.test_roundtrip_guard_aborts_commented_file` (`:449`), sofern die Fixture nur „irgendwo" einen Kommentar trägt.
  4. **IC-15 Schritt 6** (`:719`) beschreibt den Guard nur als „mit aktivem Guard prüft `write` …", ohne den Patch-Fall zu nennen; in der heute gültigen Formulierung wäre der Guard für gepatchte Dokumente gar nicht erreichbar (`:1607`).
  5. **IC-13 F2** (`:701`) und **Plan Task 16** (`:411`, Warntext „Enthält die project.yaml YAML-Kommentare, bricht die Instanz ab") sowie **Plan Task 17** (`:424`, „eine kommentierte `project.yaml` ist remote nicht editierbar") dokumentieren eine falsche Invariante gegenüber dem Bediener.
- **Nicht betroffen.** Der normative Satz von **D12** (`:100`) ist bereits verlust-, nicht kommentarorientiert formuliert („Würde das Schreiben YAML-Kommentare (oder die Schlüsselreihenfolge) … verlieren (`analyze_roundtrip` → `RoundTripReport.lossy`), schreibt die Instanz nicht"). Die bindende Nutzerentscheidung bleibt damit unverändert gültig; nur die daraus gezogenen Folgerungen sind falsch.
- **Minimale Korrektur (ohne Abschwächung).**
  1. D12/A9-Entscheidung und `roundtrip_guard=True` unverändert lassen (Abbruch bei Verlust bleibt bindend).
  2. **AC-45** verlustbasiert neu fassen: Abbruch genau dann, wenn die Serialisierung des Ziel-Dokuments Kommentare verlieren oder die Schlüsselreihenfolge ändern würde. Zwei deterministische Fixtures benennen: (a) **lossy** — Inline-Kommentar auf der geänderten Key-Zeile (das neu gerenderte Segment verliert ihn) **oder** ein Dokument, das `patch_top_level` verweigert (`yaml_patch.py:153-160`: `---`-Marker, Tab-Einrückung; `:159` Anker/Alias) und damit in den Full-Dump-Fallback läuft; (b) **nicht lossy** — Kommentar ausschließlich in unveränderten Segmenten → `ok`, Kommentare byte-identisch erhalten.
  3. **IC-15 Schritt 6** muss ausdrücklich festhalten, dass `roundtrip_guard=True` auf den **finalen** Text wirkt, also auch wenn `patched is not None` ist (die Bedingung darf nicht in den `patched is None`-Zweig fallen). Der Plan formuliert das in Task 15 Step 3 (`:398`) bereits richtig; die Spec muss es spiegeln, sonst ist die Umsetzung von der Plan-Formulierung abhängig.
  4. **AC-44** um die Gegenprobe ergänzen (patchbares, kommentiertes Dokument wird geschrieben und behält seine Kommentare byte-identisch) — das ist die stärkere Zusage und ersetzt die falsche Aussage „nur kommentarfrei nutzbar".
  5. **A9-`context`, R-17, IC-13-F2-Satz, Task 15 Step 6(f), Task 16-Warntext, Task 17-Howto-Text** an die Patch-Realität anpassen; R-17 bleibt als Risiko bestehen, aber mit korrektem Auslöser („Verlust-Fall", nicht „Kommentar vorhanden").

### RVW-2 / major — Die Wirksamkeitsprüfung des Threat Models stützt sich auf optionale Tests ohne Merge-Gate (Dimension: Risiken, Completeness; Phase 3)

- Threat-Model-Frage 4 erklärt die Wirksamkeit ausdrücklich über „die mit ‚empfohlen (Security)' markierten Tests … und ein `concept-reviewer`-Durchlauf dieses Abschnitts vor F2-Start" (`:804`). Dieselben Tests sind per D8 (`:96`, `:875`) **optional** und laut Plan ausdrücklich **kein Merge-Gate** (`plan:15`, „separate Tasks und kein Merge-Gate"; Exit Phase 3 `plan:35` prüft sie nur „soweit umgesetzt").
- Damit ist die im Threat Model behauptete Wirksamkeit für den riskantesten Teil (R-7, `:917`) nicht nachweisbar: der Nachweis darf entfallen, ohne dass ein Gate anschlägt. Für Phase 1+2 ist das tragbar (Lesepfad, R-8); für einen Schreibpfad, dessen Worst Case laut Frage 4 „Abfluss von MCP-/API-Credentials mehrerer Repos und fremdgesteuerte Syncs mit Schreibzugriff auf Agent-Konfigurationen" ist, ist es eine Lücke in genau der Prüfung, die dieses Review leisten soll.
- Improvement: benenne im Plan (Exit Phase 3 / Phase 4) eine **Mindestmenge** nicht-optionaler Write-Path-Tests — mindestens AC-37, AC-38, AC-41, AC-43, AC-44, AC-45, AC-52 aus der bestehenden „empfohlen (Security)"-Liste sowie der Fail-closed-Fall aus RVW-3 — oder hole eine ausdrückliche Nutzerentscheidung ein, dass diese Tests entfallen dürfen. D8 bleibt für alles andere unangetastet.

### RVW-3 / major — Das instanzseitige `allow-remote-write`-Gate ist bei unlesbarer Config nicht als fail closed spezifiziert; der benachbarte Helper macht das Gegenteil (Dimension: Risiken, Unchecked assumptions; Phase 3)

- Spec: STRIDE-Zeile „Elevation of Privilege — Kompromittierter Server löst Sync/Edit aus" nennt als Gegenmaßnahme „Instanz-Gate `allow-remote-write` (Default false, autoritativ, **frisch gelesen**)" (`:796`); IC-4 `:424`/`:429` und IC-14 `:707` fordern die frische Prüfung, sagen aber nichts über den **Lesefehler**.
- Verifiziert: `_fleet_enabled()` liefert bei unlesbarer/fehlender Config `True` („an unreadable config never revokes a healthy instance", `fleet_client.py:410`) und schreibt dabei `self._allow_remote_write` (`:413`) — also Fail-**open** plus Cache, exakt die Semantik, die für das Write-Gate verboten ist. `_config()` (`:569-573`) liefert bei jedem Fehler `None`, d. h. ein naiver Nachbau über `_config()` plus `is True`-Prüfung wäre zwar fail closed, aber das ist nirgends als Anforderung fixiert und wird von keinem AC und keinem Test geprüft (Task 10 `:331` listet keinen Lesefehler-Fall).
- Improvement: in IC-14 (und im Threat-Model-Eintrag) den Lesefehler explizit als Ablehnung festschreiben (`rejected/remote_write_disabled`, Audit `write_gate_denied`, kein Subprozess) und als AC- bzw. Testfall aufnehmen; zusätzlich als Grep-Nachweis fordern, dass der Write-Gate-Pfad `_fleet_enabled`/`self._allow_remote_write` nicht verwendet.

### RVW-4 / major — Validierungsparität für `put-config` ist unvollständig: zwei Guards des Referenzpfads fehlen in IC-15 Schritt 5 und AC-53 (Dimension: Consistency, Completeness; Phase 4)

- Befund siehe Frage 3 unten. Kurz: `_route_put_config` führt im `key == "project"`-Zweig **sechs** Prüfungen aus, IC-15 Schritt 5 (`:719`) und AC-53 (`:865`) nennen **vier**. `_guard_commit_write` (`:4754-4755`) und `_guard_test_environments_config` (`:4756-4758`) fehlen.
- Wirkung heute: keine, weil `commit`, `environments` und `test-environments` nicht in `REMOTE_WRITE_ALLOWLIST` stehen (`:716`) und daher vorher mit `path_not_writable` abgewiesen werden. Wirkung ab der O-F3-Entscheidung: sobald einer dieser Keys aufgenommen wird, kann der Fleet-Pfad eine Konfiguration schreiben, die `PUT /api/config/project` mit HTTP 400 abgelehnt hätte — genau die Bedrohung der STRIDE-Zeile „Tampering — Remote-Edit erzeugt eine Config, die die Admin-UI-Validierung abgelehnt hätte" (`:792`). O-F3 ist noch der **einzige offene Eintrittspunkt** (`plan:30`, `plan:483`), die Lücke ist also entscheidungsnah, nicht hypothetisch.
- Improvement: IC-15 und AC-53 um die zwei Guards ergänzen und im Fleet-Handler auf dem **Ziel-Dokument** ausführen (nicht auf `_deep_merge(existing, new)` — siehe Frage 3); O-F3 verpflichtend machen, für jeden neu aufgenommenen Key die zugehörige Guard-Pflicht zu benennen (heute nur für `model-override-all`/`model-inherit-main-chat`, `:891`).

### RVW-5 / major — Das Modulgrößen-Budget ist für F2 nicht einhaltbar (Dimension: Feasibility; Phase 3)

- Ist-Stand gegen Grenze: `fleet_client.py` 598/600 (2 Zeilen Reserve), `fleet-server.py` 1264/1300 (36 Zeilen), `fleet_protocol.py` 350/350 (0 Zeilen) — Spec `:217`.
- F2-Umfang laut Plan: Client (Task 2, 4, 14) `FLEET_WRITE_GATE`, `validate_write_args`, `validate_put_config_args`, `apply_config_ops`, `REMOTE_WRITE_ALLOWLIST`, `REMOTE_NEVER_WRITABLE`, `MAX_CONFIG_OPS`, `_WriteJob`, `_load_write_allowed`, `_register_command_id`, `_handle_write_command`, `_ack_posted`, Worker-Schleife, `start`/`stop`-Erweiterung (`plan:204-252`, `:372-381`) — realistisch 200-260 Zeilen, also ~800-860. Server (Task 3, 5) `NonceStore`, `canonical_args_digest`, `write_token_matches`, `--write-token-file` inkl. Laden, `check_write_gates`, Antwort-Mapping (`plan:217-274`) — realistisch 150-180 Zeilen, also ~1415-1445. Beide Grenzen werden um ~35 % bzw. ~10 % überschritten.
- Die Alternative zur Grenzanhebung ist Golfen von Security-Code (Nonce-Store, Gate-Kette) — exakt das, was Rev. 1.6 für den Server als riskanter verworfen hat (`:30`).
- **Empfehlung (eine Option):** Grenzen in einer Revision 1.7 anheben — `fleet_client.py` ≤ 900, `fleet-server.py` ≤ 1500 — mit der Begründung aus Rev. 1.6 (Security-kritischer, kohäsiver Code; Golfen ist riskanter als die Grenze; F2 fügt keinen neuen Konsumentenkreis hinzu). Entscheidung **vor** Task 2 und Task 3, weil `self._write_gate`/`NonceStore` sonst gegen eine unerfüllbare Grenze implementiert werden. Verworfen (nur als Fallback, falls die Grenze 600 gehalten werden soll): Auslagern der rein funktionalen Schreiblogik (`REMOTE_WRITE_ALLOWLIST`, `REMOTE_NEVER_WRITABLE`, `MAX_CONFIG_OPS`, `validate_write_args`, `validate_put_config_args`, `apply_config_ops`) in `scripts/lib/fleet_write.py` — automatisch vom 3.9-Check erfasst (`scripts/lib/consistency/python_compat.py:36`, `_SCAN_DIRS` enthält `("scripts","lib")`), aber es zerteilt den Gate-/Worker-Vertrag und braucht eine weitere Spec-Revision.

### RVW-6 / major — `X-Fleet-Write-Token` hat keine Gegenmaßnahme gegen Proxy-/Log-Abfluss (Dimension: Risiken, Completeness; Phase 3)

- Die STRIDE-Zeile „Information Disclosure — Token in `ps`/argv, URL, Proxy-Logs, stdout" ist mit AC-8/AC-29 belegt (`:785`); AC-29 prüft aber nur argv und Query-Parameter (`:838`). Der neue Write-Token reist als **Custom-Header** `X-Fleet-Write-Token` (IC-14 `:705`, `plan:262`).
- Wertformat laut PA-1 (`plan:107`): `openssl rand -base64 32` — also **ohne** erkennbares Präfix. Keines der `TEXT_PATTERNS` (`scripts/lib/redaction.py:53-80`: URL-Basic-Auth, `Authorization: Bearer`, `bearer …`, `key=value`, `--token …`, bekannte Prefixe, `amf_…`, PEM) und auch `SECRET_KEY_RE` (`:47`) greift auf einen solchen Wert. Der Fleet-Instanz-Token ist über `amf_` abgedeckt, der Write-Token bewusst nicht.
- Praktischer Pfad: Reverse-Proxy ist die dokumentierte Standardtopologie (IC-12 `:688-690`), und Header-Logging ist in Access-Logs üblich. IC-12 und die Howto-Pflichtliste (`:881`, `plan:307`, `plan:424`) sagen dazu nichts.
- Improvement: (a) Howto-Pflicht ergänzen: der Proxy darf den Header nicht loggen (analog zur bestehenden Pflicht „Fingerprint nie per Netzabruf"), und (b) entweder ein Präfix für `--write-token-file`-Werte empfehlen, das in `TEXT_PATTERNS` aufgenommen werden kann, oder einen Pattern für `X-Fleet-Write-Token: <wert>` in `redaction.py` fordern. Ohne (a)/(b) ist die Wirksamkeitsaussage zu dieser STRIDE-Zeile für Phase 3 nicht belegt.

### RVW-7 / minor — Repudiation auf dem Config-Schreibpfad: kein Inhalt im Audit (Dimension: Risiken, Completeness; Phase 4)

- IC-9 (`:610-611`) und AC-26 (`:835`) fordern `command_id`, `command`, `actor`, `detail` (≤ 200 Zeichen, redigiert). Für `put-config` wird damit **nie** festgehalten, welche Keys geändert wurden; nach einem Incident lässt sich „was wurde geändert" nur aus den Backups rekonstruieren (`MAX_BACKUPS = 5`, `scripts/admin-server.py:96`), und `comments_lost`-Fälle hinterlassen gar kein Backup.
- Improvement: für `put-config` einen nicht-sensitiven Inhaltsfingerabdruck ins Audit aufnehmen (z. B. `canonical_args_digest` der Ops, der in F2-A1 ohnehin existiert, `plan:223`) und in IC-9/AC-26 als Feldinhalt von `detail` nennen. Damit bleibt die STRIDE-Zeile „Unklar, wer ein Kommando ausgelöst hat" (`:783`) auch inhaltlich gedeckt.

### RVW-8 / minor — Backup- und `.tmp`-Dateien des Schreibpfads tragen Secrets mit umask-abhängigen Rechten (Dimension: Risiken; Phase 4)

- `ConfigManager._backup` schreibt `path.read_bytes()` per `write_bytes` ohne Modus-Setzung (`scripts/admin-server.py:1668-1680`) — die Kopie enthält den vollständigen Inhalt von `project.yaml` inklusive `admin-ui.token` und ggf. MCP-Credentials. Ebenso entsteht die `.tmp`-Datei per `tmp_path.open("w")` (`:1625-1635`) mit umask-Rechten, bevor `os.replace` sie zum Ziel macht; die Ziel-Datei erhält erst danach `chmod 0600` (`:1652-1655`).
- AC-44 nennt nur „Datei 0600" (`:853`) und deckt weder die Backup- noch die `.tmp`-Datei ab; AC-49 fordert für Server-/Registry-Dateien ausdrücklich modus-sichere Erzeugung (`create_private_file`), der Instanz-Schreibpfad folgt dem nicht.
- Ein Repo-Leak ist ausgeschlossen (`*.bak.*` ist in `.gitignore:65` ignoriert); es bleibt das lokale Mehrtnutzer-Risiko, das Phase 4 ferngesteuert auslösbar macht.
- Improvement: entweder AC-44 um „Backup- und `.tmp`-Datei 0600" erweitern (oder begründet als Nicht-Ziel festhalten) und in der Howto (Task 17) als Restrisiko dokumentieren: „Backups enthalten Secrets des Repos, Verzeichnis 0700 halten, nicht off-host kopieren".

### RVW-9 / minor — R-15 unterschätzt die Wirkung eines erfolgreichen Remote-Writes (Dimension: Risiken; Phase 4)

- R-15 (`:925`) beschreibt die Auswirkung als „Instanz-Sync bricht ab, bis der Wert korrigiert ist". Ein **gültiger** Schreibvorgang auf `ai-providers`, `model-overrides`, `roles` oder `platforms` (alle im Default-Allowlist, `:716`) landet jedoch in generierten Agenten-/Provider-Dateien; die Wirkung ist dann nicht ein abgebrochener Sync, sondern persistierte, fremdbestimmte Agent-Konfiguration — genau der Worst Case, den Threat-Model-Frage 4 selbst formuliert (`:804`).
- Improvement: R-15 und die Howto (Task 17) um diese Wirkung und um die Konsequenz ergänzen, dass es dafür keine Wertvalidierung und keine zweite Freigabe gibt (nur Admin-Token, Nonce, optional Write-Token); O-F3 ist der einzige Ort, an dem die Liste verkleinert werden kann.

### RVW-10 / minor — „Timeout ≠ nicht ausgeführt": Operator-Hinweis fehlt in der Doku-Planung (Dimension: Risiken, Completeness; Phase 3)

- Zustellgarantie ist at-most-once bzgl. der Auslieferung (`:425`), nicht bzgl. der Wirkung: bleibt das Terminal-Ack aus, meldet der Server `error/command_timeout` (`:566`, `:672`), obwohl der Handler gelaufen sein kann (PA-3, `plan:109`). Für `put-config` schützt `base_sha256` gegen ein doppeltes Anwenden, für `trigger-sync` ist ein Wiederholungslauf harmlos — aber nur, wenn der Bediener das weiß.
- Task 8 (`plan:307`) und Task 17 (`plan:424`) nennen `command_timeout`, aber nicht die Handlungsanweisung.
- Improvement: Howto-Pflicht ergänzen: „Bei `command_timeout`/`busy` nicht blind wiederholen; zuerst `get-config` erneut lesen (neuer `sha256`) bzw. den Kommandostatus über `/api/commands/<id>` abfragen."

### RVW-11 / note — CSP `script-src 'unsafe-inline'` gewinnt durch den Schreibpfad an Bedeutung (Dimension: Risiken; beide Phasen)

- IC-13 erlaubt Inline-Skripte (`:697`) und legt Admin-Token und (F2) Write-Token in `sessionStorage` ab (`:698`, `plan:293`). AC-28 (`:837`) verhindert heute den Datenpfad (kein `innerHTML`, `displaySafe`), aber ein künftiger DOM-Sink würde mit einem Schlag **beide** Credentials preisgeben — und damit den einzigen verbleibenden Schreibschutz neben der Nonce.
- Improvement: als Restrisiko in der Spec benennen und in der Howto (Task 8) den Hinweis aufnehmen, dass Dashboard und Fleet-Server nicht über öffentliche Netze ohne zusätzliche Authentisierung erreichbar sein sollen; keine Codeänderung in F2.

## Antworten auf die Review-Fragen

### Frage 1 — Ist die STRIDE-Abdeckung des Schreibpfads mit dem heutigen Code noch angemessen?

Grundsätzlich ja: F2 ändert weder Kanal noch Token-Modell; Pinning vor dem ersten Request-Byte (`:420`), Identität nur aus dem Token-Hash (`:475`), instanzseitig autoritatives Gate, Allowlist plus Sperrliste (inkl. `fleet`, `admin-ui`, `hooks`, `:716`), Nonce-Bindung an `(instance_id, type, args-Digest)` mit Einmaligkeit (`:706`), Dedupe und at-most-once (`:425`, `:791`) tragen die Zeilen Spoofing/Tampering/EoP weiter. F1 lehnt Write-Typen heute tatsächlich ab (`fleet-server.py:697-703`), der Angriffsflächenzuwachs ist also real und vollständig in F2 verortet.

Nicht oder unzureichend gedeckt sind fünf Punkte, alle oben als Findings: das **Lesefehler-Verhalten** des autoritativen Gates (RVW-3, Gegenbeispiel im Nachbarhelper `fleet_client.py:410`), der **Header-Abfluss** des neuen Write-Tokens (RVW-6, keine `TEXT_PATTERNS`-Deckung `redaction.py:53-80`), **Repudiation** des Config-Inhalts (RVW-7), **Wiederholung nach Timeout** (RVW-10) und die **Wirksamkeitsprüfung selbst** (RVW-2). Zusätzlich unterschätzt R-15 die Wirkung (RVW-9). Ohne diese fünf Punkte ist die Aussage „STRIDE vollständig behandelt" (`:768`) für Phase 3+4 nicht belegt.

### Frage 2 — Hält die Prämisse von D12/AC-45 noch, gegeben `patch_top_level`?

Nein, sie ist widerlegt (Details RVW-1). Betroffene, nicht mehr erfüllbare Stellen: **AC-45 Satz 1**, **Plan Task 15 Step 6 (f)**, **Plan Task 19** `test_ac45_commented_file_aborts_comments_lost` (und `test_roundtrip_guard_aborts_commented_file`, solange die Fixture nur irgendwo einen Kommentar trägt). Zusätzlich inhaltlich falsch, aber nicht „unmöglich": DECISION A9-`context` (`:170`), IC-15 Schritt 6 (`:719`), R-17 (`:927`), IC-13-F2-Satz (`:701`), Task 16-Warntext, Task 17-Howto-Text.

Minimale Korrektur bei unveränderter bindender Entscheidung: D12/A9-Entscheidung und `roundtrip_guard=True` bleiben; AC-45 wird verlustbasiert (Abbruch genau bei `RoundTripReport.lossy`), mit zwei Fixtures — lossy über einen Inline-Kommentar im neu gerenderten Segment oder ein von `patch_top_level` verweigertes Dokument (`yaml_patch.py:153-160`), nicht-lossy über einen Kommentar ausschließlich in unveränderten Segmenten; IC-15 Schritt 6 hält fest, dass der Guard auch bei `patched is not None` läuft; AC-44 bekommt die Gegenprobe „patchbares kommentiertes Dokument wird geschrieben, Kommentare byte-identisch". Der Plan formuliert die Guard-Bedingung in Task 15 Step 3 (`:398`) bereits korrekt — die Spec war nur nicht nachgezogen.

### Frage 3 — Ändert die geplante Extraktion von `_validate_project_document` mit nur den vier Aufrufen aus IC-15 Schritt 5 das Verhalten von `PUT /api/config/project`?

**Nein, wenn die zwei weiteren Guards an ihrer Stelle bleiben.** Der `key == "project"`-Zweig enthält in dieser Reihenfolge: `_assert_project_update_writable` (`admin-server.py:4739`), `_validate_project_provider_options` (`:4743`), `_guard_context_profile_write` für `context-profile` und `provider-overrides` (`:4747-4750`), `_guard_commit_write` bei `"commit" in body` (`:4754-4755`), `_guard_test_environments_config` bei `"test-environments"`/`"environments"` in `body` (`:4756-4758`), danach `write("project", _deep_merge(existing, body), allow_lossy=…)` (`:4759-4761`). Werden genau die vier Aufrufe in die Methode gezogen und die zwei bedingten Guards inline belassen, ist das Verhalten von `PUT /api/config/project` identisch — AC-53s Exit-Kriterium („gleiche Antworten für dieselben Bodies", `:865`) ist erfüllt.

**Verhaltenswahrend ist also der Aufrufsatz: die vier Aufrufe in der Methode, die zwei bedingten Guards unverändert an ihrer Position in `_route_put_config`.** Würde man alle sechs in die Methode ziehen, bliebe `PUT` ebenfalls unverändert (sofern die zwei `in body`-Bedingungen und das Argument `_deep_merge(existing, body)` wortgleich reproduziert werden), aber der Fleet-Handler würde die Guards dann auf `_deep_merge(existing, new)` auswerten — und `_deep_merge` fügt durch `delete`-Ops entfernte Keys aus `existing` wieder hinzu, sodass z. B. ein `delete environments` gegen den **alten** Stand geprüft würde. Das ist die falsche Bezugsgröße.

**Empfohlene Kombination:** vier Aufrufe extrahieren (Admin-Verhalten unverändert), die zwei Guards zusätzlich **im Fleet-Handler** auf dem Ziel-Dokument `new` aufrufen — beide akzeptieren das vollständige Dokument (`_guard_commit_write(cfg)`, `:6296`; `_guard_test_environments_config(candidate)`, `:6655`), analog zur bereits geplanten Lösch-Prüfung `_assert_project_sections_writable(set(existing) - set(new))` in `plan:392`. Damit ist RVW-4 geschlossen, ohne AC-53s „genau die drei Aufrufe"-Grep zu verletzen. Zusatzhinweis: der Teilsektions-Pfad `_write_project_section` führt sieben weitere Guards (`:6282-6291`: model-block, context-profile, test-environments-write, release-checklist, commit, routing-overrides, artifact-locations); die Wahl von `_route_put_config` als Referenz ist zulässig, verpflichtet aber O-F3, für jeden künftig aufgenommenen Key die Guard-Pflicht zu benennen.

### Frage 4 — Ist das Modulgrößen-Budget für F2 machbar?

Nein (RVW-5): 2 Zeilen Reserve im Client, 36 im Server, 0 im Protokoll, bei ~200-260 bzw. ~150-180 erwarteten neuen Zeilen. **Empfehlung:** Grenzen in Revision 1.7 anheben (`fleet_client.py` ≤ 900, `fleet-server.py` ≤ 1500) mit der Begründung aus Rev. 1.6; Entscheidung vor Task 2 und Task 3. Kein Umsetzungsschritt in diesem Review.

### Frage 5 — Welches akzeptierte Restrisiko fehlt in der Howto-Planung (Task 8/17)?

Fehlend sind fünf Punkte: (1) die korrigierte `comments_lost`-Semantik, inklusive der Aussage, dass Kommentare in unveränderten Segmenten erhalten bleiben und nur der Verlust-Fall abbricht (RVW-1); (2) der Header-Abfluss des Write-Tokens über Proxy-Logs (RVW-6); (3) „Timeout heißt nicht nicht-ausgeführt" plus die Handlungsanweisung, vor einer Wiederholung neu zu lesen (RVW-10); (4) Backup-/`.tmp`-Dateien enthalten Secrets und tragen umask-Rechte (RVW-8); (5) die tatsächliche Wirkung eines erfolgreichen Writes auf `ai-providers`/`model-overrides`/`roles`/`platforms` (RVW-9). Bereits korrekt geplant sind PA-5 (Restfenster ohne Dateisperre, Task 17) und R-16/PA-8 (paralleler Sync, Task 8).

## Verdict + Begründung

Die Architektur des Schreibpfads ist tragfähig: Gate-Kette, Nonce-Bindung, Dedupe, modulweites Busy-Gate, Allowlist plus Sperrliste, Admin-UI-Parität als Prinzip und die Trennung von `SyncExecutor` (D11) sind konsistent zur F1-Basis, und die STRIDE-Struktur trägt weiter. Das Review kann die Wirksamkeit für Phase 3+4 dennoch nicht bestätigen: **eine** der beiden load-bearing Zusagen von Phase 4 (AC-45, Abbruch bei Kommentarverlust) ist in der heutigen Form nicht erfüllbar und beruht auf einer durch den Repo-Code widerlegten Prämisse; dazu kommen vier Major-Punkte, die vor dem jeweiligen Phasenstart entschieden werden müssen (Wirksamkeitsnachweis ohne Gate, Fail-closed-Verhalten des autoritativen Gates, unvollständige Validierungsparität, nicht einhaltbares Modulbudget) sowie ein Major zur Doku/Redaction des neuen Credentials.

VERDICT: CHANGES_REQUESTED

### Erforderliche Änderungen vor Phase 3

| ID | Severity | Erforderliche Änderung | Fällig vor |
|---|---|---|---|
| RVW-1 | blocker | Spec-Revision: AC-45 verlustbasiert neu fassen (lossy-/nicht-lossy-Fixture), IC-15 Schritt 6 um „Guard gilt auch bei `patched is not None`" ergänzen, AC-44-Gegenprobe; A9-`context`, R-17, IC-13-F2-Satz angleichen — D12-Entscheidung unverändert | Phase 4 (Spec-Text mit der Revision vor Phase 3 einspielen, da IC-15 gemeinsam genutzt wird) |
| RVW-2 | major | Mindestmenge nicht-optionaler Write-Path-Tests als Exit-Kriterium benennen (mind. AC-37, AC-38, AC-41, AC-43, AC-44, AC-45, AC-52 + RVW-3-Fall) oder Nutzerentscheidung über den Verzicht einholen | Phase 3 |
| RVW-3 | major | Lesefehler der Config im Write-Gate als Ablehnung festschreiben (IC-14 + AC + Test) und Grep-Nachweis „kein `_fleet_enabled`/`self._allow_remote_write` im Gate-Pfad" | Phase 3 |
| RVW-5 | major | Modulgrenzen in Rev. 1.7 anheben (`fleet_client.py` ≤ 900, `fleet-server.py` ≤ 1500) mit Rev.-1.6-Begründung | Phase 3 (vor Task 2 und Task 3) |
| RVW-6 | major | `X-Fleet-Write-Token`-Abfluss: Howto-Pflicht „Proxy loggt den Header nicht" plus Redaction-Ergänzung oder Wertpräfix; Formulierung in IC-12/IC-9 und Task 8 aufnehmen | Phase 3 |
| RVW-10 | minor | Howto-Pflicht „Timeout/`busy` ≠ nicht ausgeführt": `get-config` neu lesen bzw. `/api/commands/<id>` abfragen, vor Wiederholung | Phase 3 |
| RVW-11 | note | CSP-`'unsafe-inline'`-Restrisiko in Spec und Howto benennen | Phase 3 |

### Erforderliche Änderungen vor Phase 4

| ID | Severity | Erforderliche Änderung | Fällig vor |
|---|---|---|---|
| RVW-1 | blocker | AC-45, IC-15 Schritt 6, Task 15 Step 6(f), Task 19-Fixture, Task 16-Warntext, Task 17-Text wie oben korrigieren; Plan-Step „kommentierte Fixture → `comments_lost`" durch Lossy-Fixture ersetzen | Phase 4 (Task 15, 16, 17, 19) |
| RVW-4 | major | IC-15/AC-53 um `_guard_commit_write` und `_guard_test_environments_config` erweitern; im Fleet-Handler auf `new` ausführen; O-F3-Entscheidung um Guard-Pflicht je neu aufgenommenem Key ergänzen | Phase 4 (vor Task 15) |
| RVW-7 | minor | Audit-Inhaltsfingerabdruck (Ops-Digest) in IC-9/AC-26 für `put-config` aufnehmen | Phase 4 |
| RVW-8 | minor | Backup- und `.tmp`-Rechte in AC-44 adressieren oder als Restrisiko in der Howto dokumentieren | Phase 4 (Task 17) |
| RVW-9 | minor | R-15-Wirkung präzisieren (persistierte Agent-Konfiguration statt „Sync bricht ab") und in der Howto wiedergeben | Phase 4 (Task 17) |

## Entscheidungen zum Review (Nachtrag 2026-11-30)

Der Nachtrag dokumentiert die am 2026-11-30 getroffenen Nutzerentscheidungen. Der Review-Body oben und die Verdict-Zeile bleiben unverändert (historischer Stand); wirksam werden die Entscheidungen erst mit den genannten Artefakt-Änderungen.

| ID | Entscheidung | Wirkt auf | Status |
|---|---|---|---|
| E1 = (b) | D12-Semantik bleibt („abort instead of lossy write"). AC-45 wird verlustbasiert neu gefasst: `error/comments_lost` feuert genau dann, wenn `ConfigManager.write(..., roundtrip_guard=True)` `YamlRoundTripLoss` wirft — also wenn der kommentarerhaltende Segment-Patch nicht anwendbar ist (Anker/Alias, Multi-Doc, Tabs, Self-Check-Mismatch) oder der Guard das gepatchte Ergebnis ablehnt. Patchbare kommentierte Dateien werden mit intakten Kommentaren geschrieben. | RVW-1 (blocker) | entschieden; formale Schließung mit Spec Rev. 1.7 + Plan-Patch |
| E2 = (a) | Modulgrenzen in Spec Rev. 1.7 angehoben: `fleet_client.py` ≤ 900, `fleet-server.py` ≤ 1500. `fleet_protocol.py` ≤ 350 und `redaction` ≤ 250 bleiben unverändert. | RVW-5 (major) | entschieden; formale Schließung mit Spec Rev. 1.7 |
| D-B = yes | Die Write-Path-Security-Tests T1 (`tests/test_fleet_write_server.py`), T2 (`tests/test_fleet_write.py`), T3 (`tests/test_fleet_write_gate.py`) werden für Phase 3 **mandatory**. D8 bleibt für alles andere optional, einschließlich T4/T5 in Phase 4. | RVW-2 (major) | entschieden; formale Schließung mit Plan-Patch (Phase-3-Exit-Kriterien) + grünen T1/T2/T3 |
| E3 | Die Validierungsextraktion zieht **alle sechs** Checks von `_route_put_config` in die Methode, inklusive `_guard_commit_write` und `_guard_test_environments_config`; `_guard_model_block_write` bleibt ausgeschlossen. Plan-Task 13 und AC-53 werden entsprechend korrigiert. | RVW-4 (major) | entschieden; formale Schließung mit Spec Rev. 1.7 + Plan-Patch (Task 13) |
| N3 | Bereits im Plan gelöst: F2-Task 4 spezifiziert `_load_write_allowed()` mit frischem, fail-closed Read. Das Finding wird geschlossen als „Plan bereits korrekt, Spec-Formulierung in Rev. 1.7 präzisiert". | RVW-3 (major) | geschlossen durch Entscheidung; Spec-Präzisierung in Rev. 1.7 |
| N2 | Als neue Anforderung übernommen: Spec Rev. 1.7 erhält AC-55 (`X-Fleet-Write-Token` maskiert durch `redaction.TEXT_PATTERNS`, sowohl in `Header: value`- als auch in `key=value`-Form) plus Howto-Regel, dass ein Reverse-Proxy den Header nicht im Klartext loggen darf. Umsetzung ist in F2-Task 3 gefaltet (ändert zusätzlich `scripts/lib/redaction.py`), Test in Task 9. | RVW-6 (major) | entschieden; formale Schließung mit Spec Rev. 1.7 + Plan-Patch (Task 3, Task 9) |
| E8 (User, hart) | Die F2-**Implementierung ist pausiert**, bis Fleet F1 auf einer realen Instanz erprobt worden ist. Phase 3 startet erst danach; Phase 4 bekommt einen eigenen Branch nach dem Phase-3-Merge. | Prozess / Gate (Phase 3 + 4) | offen — Gate-Blocker |

### Gate-Status

Durch Entscheidung inhaltlich entschieden sind RVW-1, RVW-2, RVW-3, RVW-4, RVW-5 und RVW-6. Materiell geschlossen ist davon jedoch noch **kein** Finding, weil die Entscheidungen erst mit den Artefakt-Änderungen wirksam werden: Spec Rev. 1.7 in `docs/specs/2026-10-23-fleet-server-spec.md` (AC-45, AC-53, AC-55, Modulbudget, R-18/R-19/R-20, Howto-Pflichten) und der Plan-Patch in `docs/plans/2026-10-23-fleet-server-f2-plan.md` (Task 3 inkl. `scripts/lib/redaction.py`, Task 4, Task 9, Task 13, Task 15/16/17, Phase-3-Exit-Kriterien mit T1/T2/T3 als Pflicht). RVW-3 ist als Finding geschlossen (der Plan war bereits korrekt), benötigt aber wie die übrigen die Präzisierung in Rev. 1.7; RVW-2 schließt zusätzlich erst mit implementierten und grünen T1/T2/T3.

Der ursprüngliche `VERDICT: CHANGES_REQUESTED` bleibt als historisches Verdikt dieses Reviews stehen und wird nicht rückwirkend geändert.

**Das Gate für Phase 3 ist derzeit nicht offen.** Neben den offenen Artefakt-Änderungen blockiert E8 (F1-Feldtest auf einer realen Instanz) den Phasenstart hart.

Das Gate öffnet genau dann, wenn alle vier Bedingungen gleichzeitig erfüllt sind: (1) Spec Rev. 1.7 und der Plan-Patch sind gelandet, (2) `python3 scripts/sync.py --validate` liefert rc 0, (3) der F1-Feldtest ist vom Operator bestätigt, (4) T1/T2/T3 sind gemäß D-B implementiert und grün.

### Offene Minor-Findings

Die folgenden Findings sind akzeptiert und nicht release-blockierend; sie sind in der Howto-Planung (Task 8/17) bzw. als Risiken R-18/R-19/R-20 in Spec Rev. 1.7 dokumentiert:

| ID | Severity | Ablage | Blockierend |
|---|---|---|---|
| RVW-7 | minor | Howto Task 8/17 (Audit-Inhaltsfingerabdruck für `put-config`) | nein |
| RVW-8 | minor | Howto Task 17 (Backup-/`.tmp`-Rechte und Secret-Gehalt als Restrisiko) | nein |
| RVW-9 | minor | R-18 / Howto Task 17 (Wirkung eines erfolgreichen Remote-Writes) | nein |
| RVW-10 | minor | R-19 / Howto Task 8/17 („Timeout ≠ nicht ausgeführt", Handlungsanweisung) | nein |
| RVW-11 | note | R-20 / Howto Task 8 (CSP-`'unsafe-inline'`-Restrisiko) | nein |
