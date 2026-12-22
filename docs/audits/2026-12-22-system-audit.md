# System-Audit: Vision, Konfiguration, Hooks, Admin-UI, Fleet-UI

> Status: ABGESCHLOSSEN

- Datum: 2026-12-22
- Version: agent-meta 2.0.0-beta.18
- Auftrag: Systemaudit der Framework-Vision (Konfiguration greift, Hooks funktionieren, Admin-UI und Fleet-Server-UI funktionieren)
- Scope: Sync-Pipeline (sync.py), Konfigurationsvalidierung, Hook-Verdrahtung und -Wirkung (Claude, Gemini, Opencode), Admin-Server (Backend-API), Fleet-Server (API)
- Datenquelle: Fünf Audit-Worker (Phase 1) plus Gegenprüfung und Browser-Klicktest durch den Dokumentations-Agenten (Phase 2, Abschnitte A-B). Befunde ohne Kennzeichnung sind Worker-Angaben mit path:line; "gegengeprüft" kennzeichnet Stellen, die in Phase 2 unabhängig nachgelesen wurden.
- Testartefakte: `.tmp/` (audit-vision, tp, hookaudit, aud-proj, aud-ui, fleet-audit5, fleet-audit5-b, inv). Pytest-Basetemp außerhalb des Repos.
- Browser: Chromium 1259 im User-Cache von Playwright ohne sudo installiert (Phase 2). Playwright-MCP danach nutzbar.

## Gesamturteil

- Vision: teilweise erfüllt.
- Konfiguration: funktioniert; Vollsuite nicht durchgelaufen.
- Hooks: teilweise. Claude-Guards wirken; Gemini-Default-Verdrahtung uneinheitlich (Block-Default vs. Surface-Profil, siehe A-1); Opencode nur Permission-Plugin, ohne Branch-Guard.
- Admin-UI: funktioniert mit Befunden. Backend und Browser-Klicktest (ca. 45 Seiten) geprüft; Auth und Origin funktionieren. Schreibende Endpunkte teils ungeprüft.
- Fleet-UI: funktioniert mit Befunden. Rendering, Login und Lesepfade im Browser geprüft; Schreibaktionen im UI nicht klickbar.
- agent-meta-manager: brauchbarer Berater mit Lücken, kein vollständiger Framework-Kenner (Abschnitt C).
- Keine ausnutzbare Sicherheitslücke gefunden. Repo ist öffentlich.

## Management-Summary: Priorisierung

1. Gemini-Hooks: `--validate`-Widerspruch zur Surface-Konfiguration (mittel nach Gegenprüfung, vorher hoch; #1680).
2. Admin-Schreib-API ohne Typvalidierung: Config lässt sich mit ungültigen Typen korrumpieren (mittel, Integrität; #1681).
3. Unaufgelöster Platzhalter `{{ROUTING_DETAILS_PATH}}` in Regeln im main-chat-Modus (hoch/mittel; #1682).
4. README weicht bei Hook-Defaults ab (mittel; #1684).
5. Admin-UI-Projektmodus schreibt Pipelines in die Framework-Config (mittel, Boundary; #1685).
6. Prüflücken: keine Vollsuite, Schreibaktionen in Fleet-UI und viele Admin-Endpunkte nicht geklickt (Abschnitt "Nicht geprüft").

## Feld 1: Vision (teilweise)

### Belegt (vom Worker real ausgeführt)

Testprojekt `.tmp/audit-vision/proj`, Provider Claude, Opencode, Gemini, 5 Rollen.

- `sync.py --init` erzeugt 248 Dateien.
- Rollen-Whitelist greift.
- Zweiter Sync ist byte-identisch (sha256 über 247 Dateien); `--check` exit 0.
- Layer 3 (`--create-ext`) wird zur Laufzeit referenziert.
- Hand-Edit-Drift wird erkannt (`generated-file-drift`, Backup angelegt).
- Modus strict vs. main-chat ändert `orchestrator.md` und den Einstiegstext.
- `dod-preset standard` setzt `Tests: true`.
- Regel `speech-mode` wird gerendert.

### Befunde

- **F-V1 (hoch):** Unaufgelöster `{{ROUTING_DETAILS_PATH}}` im main-chat-Modus.
  - Belege (Worker): `.tmp/audit-vision/proj/.claude/rules/use-orchestrator.md:16`, `AGENTS.md:456`; Quelle `rules/1-generic/use-orchestrator.md:72`.
  - Der Platzhalter wird nur in `scripts/lib/agent_sync.py:924` für Agenten gesetzt, nicht für Regeln.
  - Repro: `orchestrator.mode: main-chat` setzen, sync ausführen, `grep ROUTING_DETAILS_PATH` im Projekt.
- **F-V2 (mittel):** Frischinstallation hinterlässt Platzhalter.
  - `{{PROJECT_DESCRIPTION}}` in `CLAUDE.md:30`, `AGENTS.md:8`.
  - `{{TEST_COMMAND}}` in `CLAUDE.md:52`.
  - `{{TEST_COMMANDS}}` in `tester.md`, `documenter.md`.
  - Aktuell nur Warnung; ab 2.1.0 `SyncError` geplant.
- **F-V3 (mittel):** Hook-Verdrahtung ist per Default minimal (nur `orchestrator-guard` und `repo-containment`).
  - `dod-push-check`, `lifecycle-check`, `sync-on-config-change`, `viz-log` benötigen `hooks.<name>.enabled: true`.
  - `README.md:400-410` und `README.md:75-85` erwähnen das nicht. Nur `docs/guides/setup/upgrade-guide.md:209,219` erwähnt es.
- **F-V4 (hoch, siehe H1):** Gemini-Hooks werden nach `.agents/hooks.json` geschrieben; gemini-cli liest diese Datei nicht. `.gemini/settings.json` enthält `"hooks": {}`. README (ca. Zeile 240) sagt "Gemini PreToolUse hooks: yes".
- **F-V5 (niedrig bis mittel):**
  - `sync.log` mit 49 Warnungen bei Minimalconfig.
  - `AGENTS.md` mit 28.524 Zeichen, Soft-Cap 12.000.
  - Dangling mentions: `requirements`, `release`.

### Nicht geprüft (Feld 1)

- Laufzeit-Hooks im Harness.
- Opencode-Topologien POS-1..3 und advisory.
- Provider Continue, Copilot, Mammouth, Codex, ZCode, KimiCode.
- Platform-Overrides, Layer 0, `--add-skill`.
- Knowledge Engine, auto_commit, release-checklist, compact profile, Standalone-Personas, `--setup`, `--restore`/`--backup`, `--doctor`/`--health`.
- README-Providertabelle gegen `config/ai-providers.yaml`.
- ADR-Inhalte.

## Feld 2: Konfiguration (funktioniert, Suite teilweise)

### Belegt

- `python3 scripts/sync.py --validate`: exit 0, 47 Warnungen, 0 Fehler.
- `--validate-config-only`: exit 0, 4 Warnungen.
- `--check`: exit 0, 0 actions, 13 Warnungen.
- Pytest: 17.172 Tests gesammelt (ohne `test_opencode_v2_surface.py`, siehe Nicht geprüft).
- Vollsuite nach ca. 10 Minuten bei ca. 90 Tests abgebrochen (Hostlast Load 34-52).
- Teilmenge von 14 Dateien: 307 passed, 0 failed, 0 skipped.
  - Dateien: `test_config_unknown_keys`, `test_config_null_blocks`, `test_config_variable_fallbacks`, `test_config_audit`, `test_auto_commit_schema`, `test_agent_meta_version_schema`, `test_issue_conventions_schema`, `test_merge_policy_schema`, `test_dod_gating_rendered`, `test_dod_platform_cascade`, `test_local_config_overlay`, `test_hook_target_validate`, `test_artifact_locations_validate`, `test_admin_tier_presets_update`.
- 11 Browser-Tests werden übersprungen (kein Playwright-Modul).
- Wirksamkeit im Testprojekt `.tmp/tp`:
  - `dod-preset rapid-prototyping` wird zu `full` (`CLAUDE.md:83`).
  - Variablen `PROJECT_NAME` u. a. (3 Treffer).
  - `tier-preset` Normal wird zu Cheap (sonnet-5-5 zu haiku-5-5).
  - `orchestrator.topology: primary`.
  - `auto_commit file_count_threshold 7`, `task-boundary` (`.meta-config/auto-commit-allowlist.json`).
  - `ai-providers` nur Claude.

### Ungültige Werte (Worker-Test)

| Eingabe | Verhalten |
|---|---|
| unbekannter Provider | harter Fehler, exit 1 |
| `dod-preset` bogus | Warnung, Fallback `full`, danach `[ERR] req-id.registry-missing`, exit 1 |
| `tier-preset NoSuchTier` | nur Schema-Warnung |
| `max-parallel-agents: "abc"` | nur Schema-Warnung |
| unbekannter Top-Level-Key | Warnung `config.unknown-key` |

### Befunde

- **C1 (mittel):** Gemini-Hook-Warnung, siehe F-V4 und H1.
- **C2 (mittel):** Ungültiger `speech-mode` (YAML `off` wird zu `False`) läuft nur mit Warnung weiter.
  - Meldung: `source file not found .../speech/False.md — skipping`.
  - Die alte `speech-mode.md` bleibt veraltet stehen.
- **C3 (mittel):** `--validate` meldet `Failed to checkout 3d8bde25 in external/awesome-claude-code: unable to read tree`. Der Submodul-Pin ist lokal nicht auflösbar. Zusätzlich: `pinned_commit` weicht ab (664ad2e gegen 3d8bde25).
- **C3a (info):** `sync.py` schreibt `sync.log` in den Repo-Root; die Datei ist gitignoriert.
- **C4 (niedrig):** `python3 -m pytest -q` im Root erzeugt 52 Collection-Errors. Das `scripts`-Paket aus `external/awesome-claude-code` verdeckt `scripts/`. Ohne Pfadangabe (`tests`) bricht die Suite. Es gibt keine `pytest.ini` und keine `pyproject`-Pytest-Konfiguration.
- **C5 (niedrig):** Platzhalter-Grace bis 2.1.0, siehe F-V2.
- **C6 (niedrig):**
  - 33x `report.completeness`.
  - `orchestrator.md` mit 573 Zeilen und `agent-meta-manager.md` mit 755 Zeilen über dem Soft-Cap.
  - `progress.*-dir-ignored`.
  - `hooks.unknown-tool-name` 10x.
  - `templates.audit-evidence-stale`.
- **C7 (info):** Schema-Key `cascades` möglicherweise ohne Wirkung (nicht verifiziert).
- **Niedrig:** Ausgabe `Error: claude native binary not installed` bei Sync (exit 0). Deprecated Alias `repo_containment.tmp-sink.path` im Default-Template. Backup `orchestrator.md.sync-backup-*` liegt in `.claude/agents/` und könnte geladen werden.

### Nicht geprüft (Feld 2)

- Vollsuite (über 17.000 Tests ohne Aussage).
- `test_opencode_v2_surface.py` (uncommittete Änderung, bewusst ausgelassen).
- Browser-Tests.
- Provider-Wechsel Opencode/Gemini und Feature-Flags im Testprojekt.
- `--cleanup-preview`, `--audit-config`, `--doctor`, `--health`.
- tier-preset für Nicht-Claude-Provider.

## Feld 3: Hooks (teilweise)

### Belegt Claude

- `.claude/settings.json` registriert (PreToolUse): `graphify-read-guard`, `graphify-search-guard`, `dod-push-check`, `orchestrator-guard`, `repo-containment`. Alle Skripte vorhanden.
- Real mit stdin-JSON aufgerufen (`.tmp/hookaudit`):
  - `dod-push-check` blockiert (exit 2): `push main`, `--force`, `--all`, `feat/x:main`, Varianten mit `bash -c`, `eval`, `$(...)`.
  - `echo "git push origin main"` exit 0 (korrekt, kein Push).
  - `orchestrator-guard` (strict) blockiert: Hauptchat Write/Bash/`git status`; Subagent `git commit`/`push`/`add`/`init`; `rm -rf`, `reset --hard`, `push --force`; gefälschter Sentinel; Worker-zu-orchestrator-Spawn; `isolation worktree`.
  - Rolle `git` mit Sentinel darf.
  - `repo-containment` blockiert Writes nach `/etc`, `~`, `..`, `/tmp`, Bash `> /tmp`, `tee`, `cp`, `sed -i`, `mkdir`, `> $X`; erlaubt `.tmp/`.
  - Dokumentierte Lücke: `bash -c` und `python3 -c` nach `/tmp` werden nicht geblockt.
- Fail-closed-Verhalten:
  - leeres stdin, kaputtes JSON, JSON-Array, fehlendes `python3`: alle drei Guards exit 2.
  - JSON ohne `tool_name`: `dod-push-check` exit 0, die anderen exit 2 (siehe H3).
- `graphify`-Guards sind fail-open (beratend).
- Opencode-Plugin-Mock (`.opencode/plugins/agent-meta-runtime-gate.js`): deny für Rolle `build` mit `edit`. `rm -rf /` durch delegierte Rolle ergibt `undefined` (also allow). Event-Form wurde geraten, nicht gegen Harness-Format geprüft.

### Befunde

- **H1 (hoch):** Gemini-Hooks wirkungslos.
  - `config/ai-providers.yaml` setzt `hook_protocol: gemini-cli-settings-json`, geschrieben wird aber nach `.agents/hooks.json`.
  - `.gemini/settings.json` enthält `"hooks": {}` und wird nicht überschrieben (`[SKIP] already exists`).
  - `.gemini/hooks/` fehlt.
  - `--validate` meldet gleichzeitig `WRN hook-target` und `enforcement: Gemini: hook (enforced)`. Das ist widersprüchlich.
  - Repro: `python3 scripts/sync.py --validate | grep -i "hook-target\|enforcement"`.
- **H2 (mittel):** Opencode hat keine Hooks, nur das Permission-Plugin. Kein Branch-Guard, kein DoD-Push, kein Destructive-Gate, kein Containment. `--validate`: `no-hook-support`, `partial` (dokumentiert). README-Erwartung ist zu prüfen.
- **H3 (niedrig):** `dod-push-check` lässt leeren oder fehlenden `tool_name` durch (exit 0). Die Kommentare in Zeilen 21-29 versprechen fail-closed.
- **H4 (niedrig):** `scratchpad_dir` als Zusatzwurzel wirkt nur, wenn der Harness den Pfad im Payload liefert.
- **H5 (niedrig):** ca. 20 Dateien `*.sync-backup-*` in `.claude/hooks/` und `hooks/lib/`.
- **H6 (mittel):** Secret-Scan ist kein Hook. `--validate` warnt: `secret_scan_mode 'commit' but no managed pre-commit hook is installed`. Kein BOM-Guard-Hook vorhanden.
- **H7 (info):** Ohne `python3` blockiert `dod-push-check` auch harmlose Bash-Befehle. Das ist konsistent mit #595, aber aggressiv.
- **Inaktive Hook-Skripte:** `artifact-path-guard`, `auto-github-release`, `config-change-guard`, `lifecycle-check`, `pre-compact-checkpoint`, `pre-release-check`, `subagent-lifecycle`, `sync-on-config-change`, `viz-log` sind in keinem Provider aktiviert (`enabled_by_default: false`). Geprüft wurde nur, dass sie ohne Crash laufen, nicht ihre Fachlogik.

### Nicht geprüft (Feld 3)

- Hook-Selbstheilung bei kaputtem `*-impl.sh`.
- Fehlendes `impl/lib/hook_common.sh` oder `hook_dod_push_classify.py`.
- Crash-Mapping rc=1 zu 2; `python3` mit exit 0 und Müllausgabe.
- DoD-Testgate: grüner Pfad und Cache.
- Echtes Verhalten Gemini/Antigravity und Opencode mit realem Harness-Event.
- Fachlogik der 9 inaktiven Hooks.
- Submodul-Push-Check.
- Destructive-Ask-Pfad (#1217, Default aus).
- Systematische Prüfung der Hook-Doku unter `docs/`.

## Feld 4: Admin-UI (teilweise; Backend geprüft; Browser-Klicktest in Abschnitt B nachgeholt)

Methode Phase 1: Testprojekt `.tmp/aud-proj`, Ports 7431 (local) und 7432 (network mit Token), `--no-viz`. Render-Check über headless-shell 1255 `--dump-dom` (ersatzweise für Playwright). Eigene Prozesse wurden beendet.
Methode Phase 2: siehe Abschnitt B (Testprojekt `.tmp/aud-ui`).

### Belegt

- Setup-Wizard rendert (Schritt 1/5 Identity). Normale UI mit Sidebar. Login-Overlay mit Token.
- `/api/setup/config`: leer 400; gültig 200 (`project.yaml` mit Modus 0600); zweiter Aufruf 409; Origin `evil.com` 403.
- `init-sync` ohne Config 409; mit Config 200, erzeugt Artefakte.
- 38 weitere GET-Endpunkte 200.
- Traversal `/api/agent-template/../../etc/passwd` 403; `/api/config/bogus` 403.
- Backups create/restore/delete 200; Traversal 400.
- PUT section gültig 200, mit `.bak`; unerlaubte Section 400.
- Auth:
  - network ohne Token: rc=1, fail-closed.
  - local mit `0.0.0.0`: abgewiesen.
  - `/api/*` ohne oder mit falschem oder leerem Token 401; mit richtigem Token 200.
  - `?token=` abgeschafft (401).
  - POST mit falscher Origin 403.
  - `/` und `favicon` öffentlich.
  - Token nicht in Log und nicht in `ps`.

### Befunde

- **A1 (hoch):** Schreib-API validiert keine Typen.
  - `scripts/admin-server.py:7393` (`_write_project_section`) speichert beliebige Werte.
  - `PUT /api/config/project/section` mit `{"section":"dod-preset","data":{"x":1}}` liefert 200. Danach wirft `sync.py --validate` `TypeError: cannot use 'dict' as a dict key` (`scripts/lib/dod.py:338`).
  - `{"section":"provider-options","data":"bad"}` liefert 200. `_validate_project_provider_options` (`:6901`) kehrt bei Nicht-Dict ohne Fehler zurück.
- **A2 (mittel):** `/api/routing/preview` ohne `provider` liefert 500 `ERR_INTERNAL` (ValueError, `scripts/admin-server.py:2889`, Aufruf `:5571`). Erwartet wäre 400. `model-suggestions` (`:6801`) macht es richtig.
- **A3 (mittel):** Modus `project_admin`.
  - SKILL.md sagt, nur `project.yaml` sei exponiert. `/api/mode` listet aber `role-defaults`; `dod-presets` sind schreibbar.
  - `PUT /api/pipelines/<name>` schrieb in `.agent-meta/config/role-defaults.yaml` (Submodul). Im Test war es eine Kopie. Das steht im Konflikt mit der Submodule-Protection.
- **A4 (niedrig):** Performance.
  - `consistency-check` 26,7 s (unter Last), `model-catalog` 6,5 s, `config/project` 5,8 s.
  - `models-dev` 14,7 MB unkomprimiert; `schema/project` 193 KB.
- **A5 (niedrig):** `/api/health` verlangt mit Token ebenfalls Token. SKILL.md (Zeile 910) beschreibt tokenloses Health als Start-Probe. Der detached Start ist nicht verifiziert.
- **A6/A7 (niedrig):** Uneinheitliche Statuscodes. `init-sync` liefert 200 mit `success: false` bei fehlendem `sync.py`.
- **A8 (niedrig):** `--allowed-hosts`: `Host: evil.com` mit Token ergibt bei GET 200. Schutz erfolgt nur durch das Token.

### Nicht geprüft (Feld 4)

- ~~Echte UI-Interaktion: Klicks, Wizard-Schritte, Toasts, Console- und Network-Panel.~~ (in Phase 2 erledigt, siehe B; Toasts/Console-Panel nur teilweise)
- Detached `start`/`stop`/`status`/`restart` und PID-Datei.
- Viz-Inhalte, Port-Kollision.
- Schreibende Endpunkte: `/api/models/*`, `pricing/*`, `ai-providers/update`, `tier-presets/update`, `provider-deactivation/*`, `roles/cleanup/*`, `config-audit/apply`, `sync/run`, `sync/render-standalone`, `labels/preview`, `environments`, `submodule-protection`, `PUT /api/config/<key>`, `reflection-pairs` gültig.
- `/api/plugins/<id>/test`, `/api/status-artifacts` (404).
- Super-Admin-Modus gegen echte Config.
- `--allowed-hosts` mit Fremdmaschine.
- REQ-ADM-03 (Fehler-Toast).

## Feld 5: Fleet-Server-UI (teilweise; API geprüft; Browser-Lesepfade in Abschnitt B geprüft)

Fundstellen (Worker): `scripts/fleet-server.py`, `scripts/lib/fleet_protocol.py`, `fleet_auth.py`, `fleet_client.py`, `docs/ui/fleet-ui.html` (62 KB), `docker-compose.fleet.yml`, `Dockerfile`, `scripts/build-fleet-image.sh`.

Methode: Server auf `127.0.0.1:47431`, State `.tmp/fleet-audit5`.

### Belegt

- State-Dir mit Modus 775 abgelehnt; 700 akzeptiert.
- `--host 0.0.0.0` ohne TLS abgelehnt.
- `/healthz` 200.
- `/` 200 mit CSP `default-src 'none'`, `nosniff`, `no-store`, Referrer-Policy.
- Inline-JS besteht `node --check`.
- `/api/instances` ohne, mit falschem oder mit Instanz-Token: 401; mit Admin-Token 200.
- `/v1/poll` mit Admin-Token 401 (Rollentrennung).
- Enroll leer: 400 `schema_invalid`; gültig: 200.
- Heartbeat vor Enroll 409, danach 200.
- Poll liefert Command.
- `model-catalog` 200.
- Unbekannte Routen 404.
- `trigger-sync` und `put-config`: 403 `write_disabled`.
- `sync_check`: 400 `unknown_command`.
- `get-config` ohne Instanz-Ack: 504 `command_timeout` (erwartbar).
- Pytest `test_fleet_server`, `test_fleet_auth`, `test_ui_1592_fleet_dashboard`, `test_fleet_write_server`, `test_fleet_protocol`: 176 passed, 1 skipped.

### Befunde

- **F1 (überholt):** Ursprünglich "UI nicht im Browser prüfbar". Durch Chromium-Installation in Phase 2 nachgeholt (Abschnitt B); Schreibaktionen bleiben offen.
- **F2 (niedrig):** Kein Brute-Force-Lockout. 12 falsche Tokens liefern 401; danach liefert der richtige Token sofort 200. Nur Audit-Log (`scripts/fleet-server.py` ca. Zeile 972). Das Soll laut Spezifikation wurde nicht geprüft.
- **F3 (niedrig):** `HEAD /` liefert 501 statt 200 oder 405 (`curl -I`).
- **F4 (info):** `unknown_command` wird vor der Instanzprüfung geprüft (`scripts/fleet-server.py` ca. 870-891).

### Nicht geprüft (Feld 5)

- ~~Browser-Rendering, Console, Klickflüsse.~~ (Lesepfade in Phase 2 geprüft, siehe B; Schreibaktionen nicht.)
- Echtes Schreiben mit `allow-remote-write` inkl. Write-Token und Confirm-Nonce (nur der 403-Pfad wurde geprüft).
- TLS, OIDC, Rollenleiter.
- Docker, Compose, Image-Build.
- `fleet_client` Heartbeat- und Poll-Loop (curl simuliert).
- Last, Rate-Limit, 503 busy.

## Querschnitt

- Prüflücken (Stand Phase 2): Browser-Lauf nachgeholt (Chromium 1259 installiert). Offen bleiben Vollsuite und `test_opencode_v2_surface.py` (ausgelassen).
- Wiederkehrendes Muster: Schutz wirkt über Konvention oder Teilmengen (Hooks per Default aus, Gemini-Hooks am falschen Ort, Admin-Schreib-API ohne Schema). Die Dokumentation beschreibt teils den Soll-Zustand.
- Seiteneffekte der Audits: `sync.log` im Repo-Root (gitignoriert); Testartefakte unter `.tmp/`; `git status` laut Workern sauber.

## A) Gegenprüfung (Phase 2)

Kennzeichnung: **gegengeprüft** = Dokumentations-Agent hat die Stelle selbst gelesen oder per Suche belegt. **Worker-Angabe** = aus Phase 1 bzw. Auftrag übernommen, nicht selbst nachgelesen.

| ID | Befund | Ergebnis | Schwere (Phase 1 zu Phase 2) | Beleg |
|---|---|---|---|---|
| H1 | Gemini-Hooks | Verhalten real. Block-Default ist dokumentiert (ADR 0007, `docs/providers/gemini-cli.md:182-204`; Worker-Angabe). Gegengeprüft: Default-Block mit `has_hooks`, `hook_protocol: antigravity-hooks-json`, `hooks_config_file: .agents/hooks.json` (`config/ai-providers.yaml:408-421`). Surface-Profil `gemini-cli` (`config/ai-providers.yaml:247-261`, `hook_protocol: gemini-cli-settings-json` in Zeile 261; Phase-1-Angabe 251-262 korrigiert) schreibt `.gemini/hooks` und `settings.json` BeforeTool korrekt (Artefakte geprüft; `--validate` dort nicht). Der Widerspruch entsteht in `scripts/lib/consistency/runtime_gate_status.py` und `scripts/lib/cli_commands.py:2445`, die `hook-target` nicht berücksichtigen (Worker-Angabe). | Bestätigt, Schwere hoch zu mittel | `config/ai-providers.yaml:247-261, 408-421` |
| H3 | `dod-push-check` lässt leeren `tool_name` durch | NICHT bestätigt, by design. Entfällt als Befund. | entfällt | `hooks/1-generic/dod-push-check.sh` ca. 139-153 (Worker-Angabe) |
| A1 | Schreib-API ohne Typvalidierung | Bestätigt. Gegengeprüft: `_write_project_section` (`scripts/admin-server.py:7393`) und `_validate_project_provider_options` (`:6901`). Keine ausnutzbare Lücke: Origin-Check blockiert Browser-CSRF. | bestätigt, mittel (Integrität) | `scripts/admin-server.py:6901, 7393`; `scripts/lib/dod.py:338` (Worker-Angabe) |
| V1 | `{{ROUTING_DETAILS_PATH}}` unaufgelöst | Bestätigt. Gegengeprüft per Suche: `ROUTING_DETAILS_PATH` wird im Code nur in `scripts/lib/agent_sync.py:924` gesetzt. `PIPELINE_DETAILS_DIR` wird zentral in `scripts/lib/sync_pipeline.py:1863` gesetzt. Der Kommentar in `sync_pipeline.py:1878-1882` beschreibt den Zeiger im Orchestrator-Prompt, weist die Variable aber nicht für Regeln zu. Regel-Renderer `scripts/lib/rules.py:1336-1380` nicht gegengeprüft (Worker-Angabe). Resolver `scripts/lib/intent_routing.py:225` (Worker-Angabe). | Bestätigt | `scripts/lib/agent_sync.py:924`, `scripts/lib/sync_pipeline.py:1863, 1878-1882` |
| V3 | Hook-Verdrahtung per Default minimal | Bestätigt (Worker-Angabe). | unverändert, mittel | `README.md:75-85, 400-410` |
| V2, A2, A3, C4 | Platzhalter-Grace, Routing-Preview 500, `project_admin`-Pipelines, Collection-Errors | Bestätigt (Worker-Angabe). A3 per UI bestätigt (Abschnitt B, U4). | wie Phase 1 | siehe Feldabschnitte |
| C2 | Ungültiger `speech-mode` (YAML `off` zu `False`) | Nur Code-Beleg, nicht reproduziert. | mittel | `scripts/lib/rules.py:2487-2570` (Worker-Angabe) |

Keine ausnutzbare Sicherheitslücke gefunden. Repo ist öffentlich. Befunde sind Konsistenz-, Integritäts- und Usability-Probleme.

## B) Browser-Klicktest (Phase 2, Chromium 1259)

Setup: Chromium 1259 im User-Cache von Playwright ohne sudo installiert. Playwright-MCP danach nutzbar. Worker-Angabe, nicht selbst reproduziert.

### Admin-UI (Worker-Angabe)

- Testprojekt `.tmp/aud-ui`; local Port 7441; network Port 7442 (Token-geschützt).
- Geprüft: Wizard Schritt 1-5 inkl. Fehlerfälle; Erst-Sync (ca. 2 min unter Last); Dashboard; Sync (Dry-run, Preview cleanup, Render standalone, Run); Viz start/stop; Hooks-JSON; Commit Trailers (Duplikat abgelehnt); Pipelines; Roles save; Environment Variables; Token-Modus (falsch: Login ohne Fehlertext; richtig: ok).
- Ergebnis: ca. 45 Seiten gerendert; ca. 90 Requests; nur erwartete 400er sowie 404 auf `/api/status-artifacts`.
- Nicht klickbar: Backups create (nutzt `window.prompt()`), da `browser_handle_dialog` verboten ist.

| ID | Befund | Schwere | Beleg |
|---|---|---|---|
| U1 | Advanced-Raw-YAML speichert `dod-preset {"x":1}`; `sync --validate` wirft TypeError. Hooks-Textarea speichert `"bad-string"`. A1 damit per UI bestätigt. | mittel | `scripts/lib/dod.py:338` |
| U2 | Standalone-Render: ca. 222 Meldungen "Variable not in config" bei 43 Variablen. | niedrig/mittel | Render-Ausgabe |
| U3 | Advanced: Meldung "section not allowed: variables"; Hilfetext "replaces entire file" ist falsch. | mittel | Admin-UI |
| U4 | Save pipelines schreibt `.agent-meta/config/role-defaults.yaml` (+45 Byte, `.bak` angelegt). A3 per UI bestätigt. | mittel | `scripts/admin-server.py:3635, 3700-3735` |
| U5 | Git-Seite liest `git.platform`; Wizard schreibt `variables.GIT_PLATFORM`. | mittel | Admin-UI |
| U6 | `/api/status-artifacts` liefert 404. | niedrig | `scripts/admin-server.py` |
| U7 | Config Audit "Roles without template (16)": sucht `<root>/agents/1-generic` statt `.agent-meta/agents/1-generic`; absolute Pfade. | mittel | Admin-UI |
| U8 | cytoscape wird von unpkg geladen. | niedrig | `docs/ui/live-dashboard.html:8` |
| U10-U16 | Wizard akzeptiert leere Namen; Token-Fehlertext unklar; `window.prompt()` bei Backups; Env-Var-Name wird still verworfen; Dry-run ohne Ladesignal (ca. 60 s); Live events dauerhaft "connecting"; doppelte H1. | niedrig | Admin-UI |
| U17 | Wizard schreibt `dod-preset standard`. | niedrig | Admin-UI |

### Fleet-UI (Worker-Angabe)

- Instanz `127.0.0.1:47441`, State `.tmp/fleet-audit5-b`, Instanz per curl simuliert.
- Geprüft: Rendering; Login falsch/richtig (klare Meldung); Instanzliste; Detail; Logs und Config laden; Escaping von Fremdtext (`<img onerror>` und `<script>` als Text, kein Script-Lauf); Wechsel `allow_remote_write` blendet Schreibbereiche ein und aus.
- Befunde: `/favicon.ico` 404; Polling alle 5 s auch bei 401; native `confirm()`.
- Nicht klickbar: alle Fleet-Schreibaktionen (`confirm()`-Dialog, `browser_handle_dialog` verboten).
- Alle eigenen Server beendet.

## C) agent-meta-manager-Audit (Phase 2, Worker-Angabe)

Urteil: brauchbarer Berater, aber kein vollständiger Framework-Kenner.

- Prompt: 732 Zeilen (`.claude/agents/agent-meta-manager.md`, Modell `claude-haiku-5-5` in Zeile 17). Phase 1 nannte 755 Zeilen (C6); die Abweichung ist ungeklärt.
- Flags: 25 von 104 `sync.py`-Flags im Prompt. Fehlend u.a.: `--health`, `--audit-config`, `--hash-report`, `--explain`, `--restore`, `--list-backups`, `--admin`, `--viz`, `--setup`, `--activate-providers`, `--validate-se`, `--validate-spec-plan`, `--prune-sync-backups`.
- Themen-Matrix:
  - Config-Keys: Verweis auf Schema (§15), ok.
  - Provider: dünn. Hooks: dünn (`dod-push-check` 0 Treffer). Rules: teilweise.
  - Pipelines: 1 Treffer. DoD-Presets: 0 Treffer. Fleet: 0 Treffer. Admin-UI: 4 Treffer. Knowledge Engine: 2 Treffer.
  - Extensions, Overrides, External Skills: abgedeckt.
  - Upgrade/Migration: abgedeckt, ohne CHANGELOG, `--restore`, `--list-backups`.
  - Troubleshooting: dünn (`--health`/`--explain` fehlen; `config/known-issues.yaml` nur angedeutet).
  - Kein Skill-Index (29 Skills; `rules/use-lazy-rules.md`).
- Realtest: 11 Fragen als frische Dispatches. Ergebnis: 7 korrekt, 4 teilweise, 0 falsch.
  - (a) `dod-push-check` aktivieren: teilweise. Key `hooks.dod-push-check.enabled` richtig, aber Aussage "kein variables.TEST_COMMAND" falsch (`project.yaml:211` setzt es).
  - (b) Gemini-Hooks: korrekt und gründlich.
  - (c) Provider/Rolle hinzufügen: korrekt; erkennt Doku-Widerspruch zu ADR 0016.
  - (d) Extension: korrekt. (e) Upgrade: korrekt; markiert `upgrade-guide.md` als veraltet.
  - (f) Flags: korrekt. (g) Admin-UI: korrekt, mit zwei unverifizierten Hinweisen (`admin-ui.port` wirkt evtl. nicht; `admin-server.py:704` vs. CLI-Default 7420).
  - (h) Fleet: korrekt mit Einschränkung (nur Docs gelesen).
  - (i) Knowledge Engine: teilweise (keine Aktivierungsanleitung).
  - (j) `ROUTING_DETAILS_PATH`: teilweise (Antwort aus Audit-Doku statt aus Wissen).
  - (k) tier-preset/model_range: korrekt.
- Verstoß: Manager führte bei einer reinen Beratungsfrage (Gemini) einen read-only `sync.py --check` aus.
- Vorschläge: Wo-steht-was-Index statt Inhalte kopieren; generierte Flag-Tabelle oder Pflicht zu `--help`; Konsistenzprüfung Template gegen argparse; Config per YAML-Parse lesen; Beratungsmodus ohne sync-Läufe; Modell-Tier prüfen; veraltete Guides aktualisieren (`docs/guides/setup/upgrade-guide.md` v0.2.0; `docs/guides/features/provider-abstraction-layer.md` "3 Dateien"; Knowledge Phase-C-Spec); Troubleshooting-Entscheidungsbaum.
- Nicht verifiziert: Gemini-Ursachen Cwd (#860) und Tool-Namen-Mapping; Wirkung `admin-ui.port`; Existenz Tag beta.17.

## D) Befund-Katalog und Issue-Zuordnung (Phase 2)

Issue-URLs: `https://github.com/Popoboxxo/agent-meta/issues/<Nr>`. Die Nummern stammen aus dem Auftrag; ob die Issues angelegt sind, wurde nicht geprüft. Schwere-Labels `priority:high`/P2/P3 dienen als Proxy. Keine Sicherheitslücke wird zurückgehalten.

| Issue | Befund | Schwere | Ursache | Lösungsvorschlag | Akzeptanzkriterium |
|---|---|---|---|---|---|
| #1680 | Gemini-`enforcement`-Zeile widerspricht `hook-target` (WRN) | mittel | `runtime_gate_status.py`, `cli_commands.py:2445` ignorieren Hook-Target | Hook-Target und Surface-Profil in der Gate-Statusprüfung berücksichtigen | `--validate` ohne widersprüchliche Zeile bei `gemini-cli`; Test vorhanden. Kommentar an #1676; verwandt #1432 |
| #1681 | Admin-Config-Write ohne Typvalidierung | mittel | `admin-server.py:7393`, `:6901` | Schema-Validierung vor Write, Fehler als 400; `dod.py` zusätzlich absichern (Defense-in-depth) | `dod-preset {"x":1}` liefert 400, Datei unverändert; `--validate` ohne TypeError |
| #1682 | `{{ROUTING_DETAILS_PATH}}` unaufgelöst in Regeln | hoch/mittel | Variable nur in `agent_sync.py:924` gesetzt | Variable im zentralen Provider-Variablenblock setzen (Muster `sync_pipeline.py:1863`); Lint-Test | Kein unaufgelöster Platzhalter im main-chat-Output; Lint-Test grün |
| #1683 | `--init` mit unaufgelösten Platzhaltern; Standalone-Render meldet unbekannte Variablen | niedrig/mittel | `CLAUDE.md:30, 52`, `AGENTS.md:8`; Render mit 43 Variablen | Platzhalterprüfung vor Ausgabe; SyncError ggf. vorziehen | Frischinstallation ohne `{{...}}`-Reste. Verwandt, geschlossen: #1037, #1517 |
| #1684 | README-Hook-Tabelle ohne Default/Opt-in-Angabe | mittel | `README.md:75-85, 400-410` | Spalte Default/Opt-in und Aktivierungsschlüssel ergänzen | Jede Hook-Zeile nennt Default und Key |
| #1685 | `project_admin` schreibt Pipelines in Framework-Config | mittel | `admin-server.py:3635, 3700-3735, 1705, 1719-1721` | Schreibpfad auf `project.yaml` begrenzen; SKILL.md angleichen | PUT pipelines im `project_admin` abgelehnt, `.agent-meta` unverändert. Kein Exploit, Boundary-Inkonsistenz |
| #1686 | Admin-UI `project_admin`: U3, U5, U7, U17 | mittel | Section-Whitelist, `git.platform` vs. `GIT_PLATFORM`, Config-Audit-Pfade, Wizard-Default | Meldung korrigieren; Schlüssel vereinheitlichen; Pfade auf `.agent-meta` | Advanced-Save ohne falsche Meldung; Git-Seite zeigt Wizard-Wert; Config Audit ohne Fehlzählung |
| #1687 | Admin-UI/API Kleinkram: A2, A4, U6, U8, U10-U16 | niedrig | siehe Abschnitte A und B | 400 statt 500; Endpunkt bereitstellen oder entfernen; cytoscape lokal bündeln; Ladesignal; Titel-Dopplung | Routing-Preview ohne Provider: 400; `status-artifacts` nicht 404; keine externe CDN-Abhängigkeit |
| #1688 | Ungültiger `speech-mode` (C2) | mittel | `rules.py:2487-2570` (Code-Beleg) | Wert vor Snippet-Lookup validieren; YAML-Bool-Keys normalisieren | `off` ergibt klare Fehlermeldung; keine veraltete `speech-mode.md` |
| #1689 | `pytest` im Root: 52 Collection-Errors | niedrig | `scripts`-Paket aus `external/awesome-claude-code` verdeckt `scripts/` | `pytest.ini` mit `testpaths = tests` | `python3 -m pytest -q` sammelt ohne Errors |
| #1690 | agent-meta-manager: Wissenslücken | mittel | Abschnitt C | Flag-Tabelle generieren; Konsistenzcheck; Beratungsmodus ohne sync-Läufe; Guides aktualisieren | Realtest 11 von 11 ohne teilweise oder falsche Antworten |
| #1691 | Fleet-UI Kleinkram: fehlendes Lockout, HEAD 501, favicon 404, Polling bei 401, `confirm()` | niedrig | `scripts/fleet-server.py` ca. 972 (Lockout fehlt, Worker-Angabe); Fleet-UI | Rate-Limit; HEAD 200/405; favicon; Polling bei 401 stoppen; eigener Dialog | 12 falsche Tokens bremsen; HEAD nicht 501; favicon 200 |
| #1692 | Hygiene-Cluster: `sync.log`-Warnungen, `*.sync-backup-*` in Hook-Ordnern, deprecated Alias `repo_containment.tmp-sink.path`, Pin-Abweichung `awesome-claude-code`, `secret_scan_mode`-Warnung, Claude-Binary-Meldung | niedrig | C3, C6, H5, H6 | Warnungen bereinigen; Backup-Dateien entfernen; Alias ersetzen; Pin prüfen | `--validate` ohne unbegründete Warnungen; keine Backup-Dateien in Hook-Ordnern |
| #1693 | Tracking-Issue | n/a | sammelt #1680-#1692 | verlinken | alle Teil-Issues verlinkt |

Nicht als Issue: H3 (by design); Opencode ohne Hooks (dokumentiert; nur im Tracking #1693 erwähnt).

## E) Gesamturteil-Aktualisierung (Phase 2)

| Bereich | Phase 1 | Phase 2 (nach Gegenprüfung und Klicktest) |
|---|---|---|
| Vision | teilweise | teilweise (unverändert) |
| Konfiguration | funktioniert, Suite nicht durchgelaufen | funktioniert, Suite weiterhin nicht durchgelaufen |
| Hooks | teilweise, Gemini wirkungslos | teilweise: Gemini-Default uneinheitlich (Block-Default vs. Surface-Profil), Claude-Guards wirken, Opencode nur Plugin |
| Admin-UI | teilweise, kein Klicktest | funktioniert mit Befunden (ca. 45 Seiten, Auth und Origin ok) |
| Fleet-UI | teilweise, nicht im Browser | funktioniert mit Befunden (Lesepfade im Browser, Schreibaktionen nicht klickbar) |
| agent-meta-manager | nicht geprüft | brauchbar mit Lücken |

## Nicht geprüft

- Fleet-Schreibaktionen (Confirm-Dialog nicht klickbar), TLS, OIDC, Rollenleiter, Docker/Compose/Image-Build.
- Fleet-Write-Pfad mit Write-Token und Confirm-Nonce (nur der 403-Pfad geprüft).
- Admin: Backup-Dialoge (`window.prompt()` nicht klickbar), viele schreibende Endpunkte und Seiten (Save nicht geklickt), detached `start`/`stop`/`status`/`restart`, Super-Admin-Modus.
- Responsives Layout, Tastatur, Screenreader, Cross-Browser.
- Backend-Ausfall-Verhalten.
- Gemini/Opencode-Laufzeit im echten Harness.
- Hook-Selbstheilung und Crash-Mapping (vom Auto-Mode-Classifier blockiert). Fachlogik der inaktiven Hooks.
- Provider Continue, Copilot, Mammouth, Codex, ZCode, KimiCode.
- Vollsuite Pytest (über 17.000 Tests, nur Teilmenge von 307 Tests); `test_opencode_v2_surface.py` (uncommittete Änderung, ausgelassen).
- Knowledge Engine, auto_commit im Live-Betrieb, Submodul-Push-Check, Destructive-Ask-Pfad (Default aus).
- Sonstige Hooks- und Provider-Pfade aus Phase 1 siehe Feldabschnitte 1-5.

## Empfohlene Folgeaufgaben

- Issues #1680-#1693 gemäß Abschnitt D anlegen bzw. zuordnen (Tracking #1693).
- Vor Abnahme: Vollsuite auf ruhigem Host laufen lassen.
- Chromium-Installation ist erledigt; Schreibaktionen von Admin- und Fleet-UI bleiben offen.

## Review-Vermerk

- Erstellt: 2026-12-22, Dokumentations-Agent (Worker-Berichte integriert).
- Phase 2 ergänzt: 2026-12-22, Dokumentations-Agent. Eigene Stichprobe: `config/ai-providers.yaml:247-261, 408-421`, `scripts/lib/sync_pipeline.py:1863, 1878-1882`, `scripts/admin-server.py:6901, 7393`, Suche nach `ROUTING_DETAILS_PATH` und `PIPELINE_DETAILS_DIR` in `scripts/`.
- Reviewer-Sign-off: ausstehend.
