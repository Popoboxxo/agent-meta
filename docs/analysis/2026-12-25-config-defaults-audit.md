# Audit: Projekt-Config und Framework-Defaults

> Status: ABGESCHLOSSEN

- Datum: 2026-12-25
- Auftrag: Nutzeranfrage: `.meta-config/project.yaml` dieses Projekts und die Defaults des Frameworks ausführlich prüfen, nur Analyse
- Scope: alle Schlüssel in `.meta-config/project.yaml`; Übereinstimmung von `config/project-config.schema.json`, `config/*` und Code-Fallbacks; Eignung der Defaults, Vorlagen und Anleitungen für neue Projekte
- Stand: Branch `fix/issues-1731-1733-1735`, HEAD `7033b24c`, Version 2.0.0-beta.18
- Quellen: vier Teilaudits (P1 = `project.yaml` Zeilen 1-304, P2 = Zeile 305 bis Ende, F1 = Schema/Config/Code, F2 = Defaults/Vorlagen/Doku) und eine unabhängige Gegenprüfung (V). Die Arbeitsdateien lagen in einem temporären Verzeichnis und sind nicht Teil des Repos.

**Lesehilfe**

- Befund-IDs dieses Berichts: H = hoch, M = mittel, N = niedrig, I = Info. Die Quell-IDs (P1-01 usw.) stehen jeweils dabei.
- *ausgeführt* = Funktion oder Prüfung lief mit Testdaten. *gelesen* = nur Code oder Doku verfolgt. *abgeleitet* = Schluss aus Belegen, nicht direkt beobachtet.
- "Schema" = `config/project-config.schema.json`.

## 1. Kurzfassung

**Urteil:** Die Projekt-Config ist im Kern stimmig, die meisten Werte entsprechen dem Default. Dringend sind zwei Fehler im Framework-Code. Daneben gibt es viele Schalter ohne Wirkung und einen Einstieg für neue Projekte, der nicht zusammenpasst.

| Schwere | Anzahl nach Zusammenführung |
|---|---|
| hoch | 2 |
| mittel | 9 |
| niedrig | 38 |
| info | 15 |
| **gesamt** | **64** (aus 89 Einzelbefunden) |

Alle 26 ursprünglich als hoch oder mittel gemeldeten Einzelbefunde wurden gegengeprüft: 14 bestätigt, 12 mit Korrektur bestätigt, keiner ganz widerlegt. Von den übrigen wurde eine Stichprobe von 14 geprüft und bestätigt.

**Zuerst tun:**

1. **Secret-Scan-Hook reparieren (H-01).** Er fehlt in diesem Checkout, obwohl `auto_commit: auto` sich auf ihn stützt. Ein neuer Sync allein reicht nicht: Sehr wahrscheinlich löscht der nächste volle lokale Testlauf den Hook wieder.
2. **Eigene Agenten beim ersten Sync schützen (H-02).** Gleichnamige Dateien werden ohne Backup ersetzt.
3. **Entscheidungen aus Abschnitt 7 treffen.** E-1 (DoD-Default) und E-2 (`strict`) bestimmen mehrere Arbeitspakete.

## 2. Befunde hoch und mittel

### H-01 Der Secret-Scan-Hook fehlt, vermutlich gelöscht von der eigenen Testsuite

- **Was passiert, für wen:** In diesem Checkout werden Commits nicht automatisch auf Secrets geprüft. Die Agenten-Prompts behaupten das Gegenteil, und 22 Rollen dürfen direkt committen.
- **Belege zum Zustand:**
  - Eingestellt ist `secret_scan_mode: commit` (`.meta-config/project.yaml:370`), `.git/hooks` enthält aber nur Beispieldateien.
  - `--validate` meldet es selbst (`scripts/lib/secret_scan.py:178`). Die Zusage im Prompt steht in `.claude/agents/senior-developer.md:207`.
  - Der Hook fehlte schon am 2026-12-22 (`docs/audits/2026-12-22-system-audit.md:165`).
  - In `.github/workflows` gibt es keinen Secret-Scan als zweites Netz.
- **Ursache:** `hook_target()` prüft nicht, ob das Projekt die Wurzel des Git-Repos ist (`scripts/lib/secret_scan.py:204-224`). Aus einem Unterordner trifft es deshalb den Hook des übergeordneten Repos. Bei Modus `manual` oder `off` löscht `install_commit_hook()` ihn dann (`scripts/lib/secret_scan.py:352-358`).
- **Auslöser:** `tests/test_artifact_locations_scenario.py:53` legt Testprojekte ohne eigenes Git-Repo unter `.tmp/` an, `:189` startet dort einen echten Sync ohne `auto_commit`, also mit Modus `manual`. Der Hook-Schritt läuft über `scripts/lib/cli_commands.py:3034`.
- **Weitere Folge:** Umgekehrt installiert Modus `commit` in einem Unterprojekt den Hook im Eltern-Repo. Fehlt das Unterprojekt in dessen Kandidatenliste, ist dort jeder Commit blockiert (`scripts/lib/secret_scan.py:246-264`, `:272-279`).
- **Prüfstand:**
  - Ausgeführt: Pfadauflösung, ein Dry-run mit dem echten Pfad (Ergebnis `removed`) und echtes Löschen an einer Testdatei.
  - Abgeleitet: Dass die Testsuite den Hook gelöscht hat, ist sehr stark belegt, der Löschmoment wurde **nicht beobachtet**. Der Zeitabgleich passt: `.git/hooks` wurde um 14:09:08 geändert, während ein pytest-Lauf in der Lücke dieses Testmoduls stand.
  - Dass dieselbe Ursache den Fund vom 2026-12-22 erklärt, ist plausibel, aber nicht belegt.
- **Schwere hoch:** Die technische Absicherung der automatischen Commits ist aus, und der Zustand kehrt wieder. Bisher kein Schaden bekannt: Ein nachträglicher Scan der drei Commits `1cada4be`, `9f70809c`, `7033b24c` ergab 0 Treffer.
- **Empfehlung, in dieser Reihenfolge:**
  1. `install_commit_hook()` nur handeln lassen, wenn `project_root` die Repo-Wurzel ist, sonst `skipped` mit Hinweis. Regressionstest ergänzen.
  2. Den Szenario-Test auf `tmp_path` umstellen.
  3. Einmal syncen, Hook prüfen, volle Suite laufen lassen, Hook erneut prüfen.
- **Quellen:** P2-01, P2-02

### H-02 Der Sync überschreibt gleichnamige eigene Agenten ohne Backup

- **Was passiert, für wen:** Ein bestehendes Projekt hat zum Beispiel schon `.claude/agents/code-reviewer.md`. Der erste Sync ersetzt die Datei, ohne Warnung. Ohne `roles` sind 73 Rollen aktiv, eine Namensgleichheit ist also wahrscheinlich.
- **Belege:**
  - Schreiben ohne Besitzprüfung: `scripts/lib/agent_sync.py:2075-2105`, Aufruf `scripts/lib/agent_sync.py:2553`.
  - Der Drift-Scan überspringt Dateien ohne gespeicherten Hash (`scripts/lib/generated_file_drift.py:671-673`).
  - Andere Artefakte sind geschützt: Commands (`scripts/lib/commands.py:512-516`, #1351), Rules (`scripts/lib/rules.py:2388-2395`), Kontextdateien (`scripts/lib/context.py:249-273`).
- **Einordnung:** "Immer überschreiben" ist dokumentiert (`docs/guides/features/sync-concept.md:240`). Vor einer Kollision mit eigenen Dateien warnt die Doku aber nicht, und derselbe Fall wurde bei Commands als Fehler behoben.
- **Prüfstand:** Ausgeführt nur auf Funktionsebene (`_write_agent_file`: Fremddatei ersetzt, kein Backup, im Log nur `WRITE`). Ein **voller Sync wurde nicht ausgeführt**, dieser Weg ist gelesen.
- **Schwere hoch:** Einziger Befund, der nicht umkehrbar ist, sofern die Datei nicht in Git liegt.
- **Empfehlung:** Vor dem Schreiben prüfen, ob die Datei vom Framework stammt. Wenn nicht: Backup anlegen und warnen, wie bei Commands.
- **Quellen:** F2-01

### M-01 `git.main-branch` erreicht den Push-Hook nicht

- **Was passiert, für wen:** Ein Projekt aktiviert `dod-push-check` und setzt nur `git.main-branch: develop`. Prompts nennen dann `develop`, der Hook schützt es nicht. Die Admin-UI schreibt genau diesen Schlüssel (`docs/ui/admin-ui.html:8839-8842`). Dieses Repo ist nicht betroffen (`main`).
- **Belege:** `hooks/1-generic/dod-push-check.sh:247-251`, `hooks/1-generic/lib/hook_dod_push_config.py:17-36` (liest nur `variables`), `scripts/lib/config.py:3756-3758` (Prompts nutzen `git.main-branch`).
- **Prüfstand:** Ausgeführt: Der Leser liefert nichts, ein Push auf `develop` wird als `push` statt `block` eingestuft. Kein echter Push getestet.
- **Schwere mittel:** Der Hook ist per Default aus (`hooks/1-generic/dod-push-check.sh:8`). Betroffen sind nur Projekte mit aktivem Hook, anderem Hauptbranch und ohne `variables.GIT_MAIN_BRANCH`. Der Setup-Assistent setzt diese Variable (`scripts/lib/setup.py:359`).
- **Empfehlung:** Reihenfolge im Hook: `variables.GIT_MAIN_BRANCH`, dann `git.main-branch`, dann `main`. Erst danach `.meta-config/project.yaml:210` als Dublette entfernen. Den Hook im Assistenten anbieten.
- **Quellen:** P1-01, F1-01, F2-22, Teil von P1-13

### M-02 Gemini-Hooks sind in diesem Projekt wirkungslos

- **Was passiert, für wen:** Wer hier mit Gemini arbeitet, hat Strict-Gate, Containment und Push-Prüfung nur als Prompt-Text. Die Hooks landen in `.agents/hooks.json`, das die Gemini-CLI nicht liest; `.gemini/settings.json` enthält `hooks: {}`.
- **Belege:** Kein `surface-profile` in `.meta-config/project.yaml:184-190`. Schon am 2026-12-22 gemeldet (`docs/audits/2026-12-22-system-audit.md:155-160`).
- **Prüfstand:** Ausgeführt: Mit explizitem `gemini-cli` oder `antigravity` verschwindet die Meldung. **Nicht in einer echten Gemini-Sitzung getestet.**
- **Schwere mittel:** Ein aktiver Provider ohne technische Durchsetzung.
- **Empfehlung:** `provider-options.Gemini.surface-profile: gemini-cli` setzen. Die Roadmap legt "nur Gemini CLI (kein Antigravity)" fest (`docs/plans/2026-11-15-master-roadmap.md:294`, dort E-26). Bitte bestätigen, siehe B-3.
- **Quellen:** V-01

### M-03 Admin-UI-Schalter ohne Wirkung, darunter das Auto-Backup

- **Was passiert, für wen:** Wer in der Admin-UI "Auto-backup before sync" einschaltet, bekommt kein Backup und merkt es erst, wenn er es braucht. In diesem Projekt steht der Schalter auf `false`, also kein aktueller Schaden.
- **Belege:**
  - `backup.enabled`, `backup.auto-backup-before-sync`: kein Leser, nur Default und Docstring (`scripts/lib/backup.py:15`, `:57`); UI-Versprechen in `docs/ui/admin-ui.html:6896`, `:6912`, `:6925-6926`.
  - `submodule-protection`: Die UI schreibt den obersten Schlüssel (`scripts/admin-server.py:6026-6036`), der Regel-Sync liest nur `rules` und `rules-preset` (`scripts/lib/rules.py:145-172`). `howto/configs/project.yaml.example:23-25` bewirbt denselben toten Schlüssel, in einer Form, die die UI nicht zulässt (`scripts/admin-server.py:389`).
  - Projektweites `skills-registry` (`docs/ui/admin-ui.html:3662`) und `agent-prompts` (`scripts/admin-server.py:300`) haben keinen Leser.
- **Prüfstand:** gelesen (Volltextsuche), unabhängig bestätigt. Die UI wurde nicht bedient.
- **Schwere mittel:** Falsche Sicherheit bei Backup und Submodul-Schutz.
- **Empfehlung:** Die beiden Backup-Schalter **entfernen**. Der Schutz gehört an die Schreibstelle (H-02); ein per Default ausgeschalteter Schalter hätte den Verlust dort nicht verhindert. `backup.dir` und `backup.retention` bleiben, sie wirken. `submodule-protection` in der UI auf `rules.submodule-protection` umleiten oder entfernen, den Beispielblock löschen, `skills-registry` und `agent-prompts` aus UI bzw. Whitelist nehmen. Entscheidung E-5.
- **Quellen:** P2-03, F1-06, F2-23, Teil von F2-10

### M-04 Tippfehler in der Config werden im normalen Sync meist nicht gemeldet

- **Was passiert, für wen:** `dod-presett` oder `orchestrator.topolgy` bleiben wirkungslos, ohne dass der Sync etwas sagt. Das betrifft alle Projekte.
- **Belege:** Die Prüfung (`scripts/lib/consistency/config_unknown_keys.py:39-46`) läuft nur bei `--audit-config` und `--validate` (`scripts/lib/cli_commands.py:1105`, `:2669`) und nur als Warnung.
  - Offene Blöcke wie `orchestrator`, `conventions` und `release` werden auch dort nicht geprüft, ebenso wenig Rollennamen in `tier-overrides`.
  - Schema-Warnungen brauchen das optionale Paket `jsonschema` und sind auf 5 pro Lauf begrenzt (`scripts/lib/config.py:1574`).
- **Prüfstand:** Ausgeführt über den Config-Loader. `sync.py` selbst wurde nicht gestartet.
- **Schwere mittel:** Stille Fehlkonfiguration, aber über `--validate` teilweise auffindbar.
- **Empfehlung:** Erst fehlende Schlüssel ins Schema aufnehmen (N-23), dann dieselbe Prüfung im normalen Sync als Warnung. Offene Blöcke und Rollennamen einbeziehen.
- **Quellen:** F1-03

### M-05 Minimal-Config verlangt Prüfungen, deren Rollen fehlen

- **Was passiert, für wen:** Ein Projekt ohne `dod-preset` und `roles` bekommt DoD `full` mit REQ-ID-, Test- und Overview-Pflicht. `validator` und `senior-developer` sind aber nicht aktiv. Zugleich sind Spezialrollen wie `openscad-developer` an, insgesamt 73.
- **Belege:** `scripts/lib/dod.py:102`, `config/dod-presets.yaml:21-37`, `config/role-defaults.yaml:2692-2707`, `README.md:211` ("omit for all roles").
- **Prüfstand:** Ausgeführt und bestätigt für Rollen und DoD-Werte. Der Wegfall von `feature-lifecycle`, `concept-driven-dev` und `refactor` wurde in den Teilaudits ausgeführt, in der Gegenprüfung nicht wiederholt.
- **Schwere mittel:** Die Pflicht steht im Prompt, die Pipeline dazu fehlt.
- **Empfehlung:** Default auf `standard` vereinheitlichen und ein kuratiertes Rollenset verwenden; mindestens README und Schema korrigieren. Entscheidung E-1.
- **Quellen:** F2-02

### M-06 Der Setup-Assistent erzeugt eine unpassende Config

- **Was passiert, für wen:** Betrifft jeden, der den empfohlenen Weg `--setup` nutzt.
  - Tests sind Pflicht, aber unter den sieben Rollen fehlen `tester` und `code-reviewer` (`scripts/lib/setup.py:319-327`, `:340`).
  - Ohne Detailfragen gelten TypeScript und bun für jedes Projekt, auch für Python (`scripts/lib/setup.py:366-369`, `:476-478`).
  - Zwei Variablen enthalten wörtlich `\n` statt eines Zeilenumbruchs (`scripts/lib/setup.py:368-369`).
  - Die Prefix-Abfrage nennt 2-6 Zeichen (`scripts/lib/setup.py:408`), erlaubt sind 8 (`:183`).
  - Nur drei DoD-Presets sind wählbar (`scripts/lib/setup.py:200`).
- **Prüfstand:** Die ersten drei Punkte ausgeführt, die letzten beiden gelesen.
- **Schwere mittel:** Trifft viele, ist aber nach dem Setup korrigierbar.
- **Empfehlung:** `tester` und `code-reviewer` ergänzen, Sprachwerte leer lassen oder erkennen, Zeilenumbruch beheben, Presets aus `config/dod-presets.yaml` laden.
- **Quellen:** F2-03

### M-07 `strict` gilt ohne Angabe nur im Text, nicht im Hook

- **Was passiert, für wen:** Projekte ohne `orchestrator.mode` lesen in der Regel "CRITICAL GATE", der Hook setzt es aber nicht durch. Dieses Projekt setzt `mode: strict` ausdrücklich und ist nicht betroffen.
- **Belege:** Text-Default `scripts/lib/variables.py:68`; Hook-Default `hooks/1-generic/lib/hook_guard_policy.py:243-246`; Übergangsfrist bis 2.1.0 `scripts/lib/consistency/orchestrator_strict.py:52`. Die Warnung dazu erscheint nur in `--validate` (`scripts/lib/cli_commands.py:2561`, `:2592`).
- **Prüfstand:** Hook-Verhalten ausgeführt (ohne `mode` ergibt sich `false`). Dass der Hook ab 2.1.0 weich bleibt, weil er keine Version kennt, ist aus dem Code **abgeleitet**.
- **Schwere mittel:** Nutzer verlassen sich auf ein Gate, das nicht greift.
- **Empfehlung:** Vor 2.1.0 eine gemeinsame Auflösung für Hook und Text; der Assistent schreibt `orchestrator.mode` ausdrücklich. Entscheidung E-2.
- **Quellen:** F2-05

### M-08 `meta-feedback` ohne Anonymisierung und Bestätigung

- **Was passiert, für wen:** Die Rolle ist per Default der Rückfallweg und legt Issues in einem fremden, öffentlichen Repo an. Projektkontext kann dorthin gelangen.
- **Belege:** `agents/1-generic/meta-feedback.md:53` (`gh issue create`), Default `scripts/lib/config.py:4346`. `docs/guides/project.yaml.example:24` verspricht "anonymized feedback".
  - Eine schwache Schranke gibt es ("No feedback about project-specific topics", `agents/1-generic/meta-feedback.md:109`). Sie verlangt weder das Entfernen von Projektdaten noch eine Bestätigung. Der Prompt enthält sogar den Projektkontext.
- **Prüfstand:** Default ausgeführt, Vorlage gelesen. Kein tatsächlicher Abfluss belegt. Der Harness kann vor dem Befehl nachfragen.
- **Schwere mittel:** Mögliche Offenlegung, aber kein belegter Vorfall.
- **Empfehlung:** Projektdaten entfernen und den Issue-Text vor dem Absenden bestätigen lassen. Entscheidung E-3.
- **Quellen:** F2-07

### M-09 Onboarding-Anleitungen lassen sich nicht durchführen

- **Was passiert, für wen:** Wer der Einstiegsanleitung folgt, bricht beim Kopieren der Beispiel-Config ab.
- **Belege:**
  - `docs/guides/setup/first-steps.md:39` checkt den alten Tag `v0.21.1-beta` aus, ohne vorher nach `.agent-meta` zu wechseln. `:56` kopiert eine Datei, die es in diesem Tag nicht gibt.
  - `docs/guides/setup/instantiate-project.md:99` nutzt denselben alten Tag, die Kopierquelle in `:114` fehlt dort. Die Schema-Datei in `:121` fehlt im aktuellen Stand.
  - `README.md:342` und `:719` verlinken die Anleitung.
- **Prüfstand:** Dateibestand des Tags ausgeführt geprüft; die Anleitung wurde nicht als Ganzes durchgespielt.
- **Schwere mittel:** Der Einstieg scheitert, zerstört aber nichts.
- **Empfehlung:** Die Anleitungen auf `--setup` kürzen, statt Versionen doppelt zu pflegen.
- **Quellen:** F2-09

## 3. Befunde niedrig und info

Spalte "Gegengeprüft": *ja* = in der unabhängigen Prüfung bestätigt oder korrigiert, *teilweise* = nur ein Teil der Quellen oder, wo vermerkt, nur die Zusammenführung der Teilbefunde, *nein* = nur im Teilaudit geprüft.

### Niedrig

| ID | Befund | Beleg | Empfehlung | Gegengeprüft | Quellen |
|---|---|---|---|---|---|
| N-01 | Vier Kommando-Variablen nutzen `python`, das auf diesem Rechner fehlt. `TEST_COMMANDS` bricht vor pytest ab. CI ist nicht betroffen | `.meta-config/project.yaml:213`, `:215`, `:217-218`, `:279` | durchgängig `python3` | ja | P1-02 |
| N-02 | "Tests green" im Release-Agenten zeigt nur `--validate`, keine Tests. "CI green" steht direkt darüber | `agents/1-generic/release.md:59`, `:119` | dort `{{TEST_COMMANDS}}` verwenden | ja | P1-03 |
| N-03 | `dod-preset: rapid-prototyping` weicht von der weitergegebenen Erinnerung ab | `.meta-config/project.yaml:25`, Abschnitt 4 | so lassen (E-13 der Roadmap), siehe Abschnitt 4 | nein | P1-04 |
| N-04 | `se-component-requirements` steht nur wegen eines Tests in `roles`; die Rolle wird nie erzeugt, jeder Lauf warnt | `.meta-config/project.yaml:170`, `tests/test_context_catalog_active_roles.py:73` | Test auf synthetische Config umstellen, dann Zeile entfernen | ja | P1-05 |
| N-05 | Elf Knowledge-Engine-Schlüssel ohne Leser. `knowledge/wiki` enthält Typen, die `allowed-types` nicht erlaubt, ohne Meldung | `.meta-config/project.yaml:44-74`, `scripts/lib/config.py:4507-4508` | als deprecated markieren, aus UI und Projekt entfernen; maßgeblich bleibt `knowledge/schema.md`. `file-back-results` behalten. E-6 | ja | P1-07, Teil von F1-05 |
| N-06 | `CODE_QUALITY_RULES` erreicht keinen Agenten, auch nicht die Regel zum pytest-Basetemp | `.meta-config/project.yaml:272-276` | Regeln nach `CODE_CONVENTIONS` oder `EXTRA_DONTS` verschieben, Budget-Tests beachten | ja | P1-09 |
| N-07 | `PROJECT_STRUCTURE` nennt "je <= 600 Zeilen"; 54 von 237 Dateien sind länger. Dieselbe Grenze steht in einer Agentenvorlage und zwei Anleitungen. `docs/ui/architecture/` existiert nicht, Beispiel-Configs liegen nicht in `docs/guides/` | `.meta-config/project.yaml:238`, `:241-243`, `agents/2-platform/agent-meta-developer.md:65`, `:87`, `:164`, `docs/guides/features/sync-concept.md:33`, `docs/guides/framework-reference.md:167` | an allen Stellen korrigieren. E-13 | ja | P1-10 |
| N-08 | Der `docker`-Agent liest "(kein Docker-Stack)", obwohl es einen gibt | `.meta-config/project.yaml:288`, `docker-compose.fleet.yml` | Stack eintragen, `DEV_STACK_START` leeren | nein | P1-11 |
| N-09 | Identitäts- und Git-Werte doppelt gepflegt, `variables` gewinnt still | `.meta-config/project.yaml:33-36`, `:208-210` | `PROJECT_NAME`, `GIT_PLATFORM`, `GIT_REMOTE_URL` entfernen; `GIT_MAIN_BRANCH` erst nach M-01 | nein | P1-13 |
| N-10 | Sprachangaben uneinheitlich: Orchestrator sagt "Documents → Englisch", `CLAUDE.md` "Alle anderen Dokumente → Deutsch", das Changelog ist Englisch. Ob die Zeile ein Überbleibsel ist, wurde nicht geklärt | `agents/1-generic/orchestrator.md:568`, `agents/1-generic/release.md:154` | auf extern/intern aufteilen, handgepflegten Abschnitt in `CLAUDE.md` leeren oder ergänzen | nein | P1-17 |
| N-11 | Alle vier gesetzten `admin-ui`-Schlüssel sind wirkungslos. Nur für `port` steht das in der Doku, die dazu widersprüchlich ist | `.meta-config/project.yaml:351-355`, `scripts/admin-server.py:1078-1079`, `:9570`, `docs/howto/admin-ui-remote-access.md:70-74` | `port` anschließen (gilt nur ohne `--port`/`--admin-port`, deren Defaults dafür `None` sein müssen), die übrigen drei deprecaten; Block im Projekt entfernen. E-6 | teilweise | P2-04, F1-14, Teil von F1-05 |
| N-12 | `dev-review-loop.max_iterations: 5` wirkt nicht, es gelten 2 bis 3 Runden. In Konsumprojekten liest das Rendering zudem die Datei von agent-meta statt der des Projekts (nur gelesen) | `.meta-config/project.yaml:375-379`, `scripts/lib/agent_sync.py:1390`, `scripts/lib/reflection.py:81-98` | Override entfernen, Test `tests/test_reflection_overrides_source.py:39-49` auf Fixture umstellen, Leser korrigieren. E-8 | ja | P2-05, V-02 |
| N-13 | Auto-Commit bei bis zu 4 parallelen Agenten: Der Dateizähler zählt den ganzen Arbeitsbaum, der Text nennt keine Beschränkung auf eigene Dateien. Kein Vorfall belegt | `.meta-config/project.yaml:314`, `:366-369`, `scripts/lib/auto_commit.py:737` | siehe E-9 | ja | P2-06 |
| N-14 | Secret-Allowlist ist eng und passend. Zwei Test-Werte fehlen, Folge wäre nur ein blockierter Commit | `.meta-config/project.yaml:399-415`, `tests/test_hook_mod_guards.py:381`, `:398` | erst ergänzen, wenn die Zeilen angefasst werden | nein | P2-07 |
| N-15 | `max_depth`: Schema verspricht "HARD REJECT", tatsächlich ein weiches Limit. Opencode-Tiefe 3 ohne genannten Grund (Fallback 2) | Schema:3704, `scripts/lib/config.py:4350-4358`, `rules/1-generic/a2a-delegation-gates.md:45`, `.meta-config/project.yaml:190` | Schema-Text korrigieren, redundanten Schlüssel entfernen (Wert bleibt 10, wie in E-15 der Roadmap), Tiefe 3 kommentieren | teilweise (nur Zusammenführung) | P2-08, P1-16 |
| N-16 | `unknown-fallback.main-chat: true` neben `mode: strict` | `.meta-config/project.yaml:326-329`, `:335` | siehe E-10 | nein | P2-09 |
| N-17 | `direct-dispatch-enabled: true` unter `strict`: Der Orchestrator liest eine Anweisung, die für den Main Chat gedacht ist | `agents/1-generic/orchestrator.md:240`, `rules/1-generic/use-orchestrator.md:60` | im Projekt `false`, im Framework Abschnitt an den Modus binden | nein | P2-10 |
| N-18 | Größenangaben: Kommentar nennt 310 Zeilen, gemessen 333 (18025 Bytes). `oversize_acknowledged` gilt für alle Dateien. Für `CLAUDE.md` kursieren 200, 250 und "200–500" Zeilen. Schema-Text zu `auto_generate` überholt | `.meta-config/project.yaml:318-322`, `scripts/lib/consistency/context_size.py:70-76`, `config/provider-capabilities.yaml:569`, `templates/configs/CLAUDE.project-template.md:8`, Schema:1847 | Kopftext, Kommentare und Schema angleichen | nein | P2-11, F2-17 |
| N-19 | `viz`: `event_log` und `session_timeout_min` ohne Wirkung, `viz.mode` ohne Werteprüfung. `enabled: false` verhindert den Serverstart durch den Admin-Server nicht (nur Loopback), obwohl das Schema es zusagt | `scripts/lib/viz.py:1081-1091`, `scripts/admin-server.py:1641`, `:9291-9292`, Schema:3435 | beide deprecaten, Enum `off/static/dynamic/full`, Schema-Text korrigieren, Block im Projekt kürzen. E-6 | teilweise | P2-12, Teile von F1-05 und F1-08 |
| N-20 | `test-repo.enabled` ohne Leser; das Test-Repo steht auf 0.34.1, letzter Commit 2026-05-07 | `scripts/lib/cli_commands.py:129-165` | siehe E-11 | ja | P2-13 |
| N-21 | Zwei Skill-Regeln fehlen im Lazy-Index; `concept-reviewer` verweist auf eine nicht vorhandene Regeldatei | `.meta-config/project.yaml:416-425`, `rules/1-generic/use-lazy-rules.md`, `agents/1-generic/concept-reviewer.md:99` | Index ergänzen, Verweis auf den Skill umstellen | ja | P2-17 |
| N-22 | `orchestrator.checkpointing`: Schema und UI sagen aus, der Code sagt an. Die UI zeigt auch andere Optionen mit Default "an" als aus. `--fill-defaults` schreibt den falschen Wert **nicht** | Schema:3613-3616, `scripts/lib/config.py:4260-4264`, `docs/ui/admin-ui.html:7002`, `:8135` | Schema und UI auf `true`, `checkboxField` mit Default-Parameter. E-7 | teilweise | F1-02, F1-13 |
| N-23 | Vom Code gelesene Schlüssel fehlen im Schema, u. a. `rules-preset`, `backup`, `environments`, `test-repo`, `systems-engineering`, `se-export`, `provider-deactivation`. `tier-presets` wird fälschlich als Tippfehler gemeldet, `mcp` hat keinen gefundenen Leser | `scripts/lib/consistency/config_unknown_keys.py:39-46`, `scripts/lib/rules.py:150`, `scripts/lib/model_resolution.py:297` | ins Schema aufnehmen (außer `security`, bewusst), `tier-presets` bekannt machen, `mcp` aus der Ausnahmeliste streichen | teilweise (über F1-04 abgedeckt, P1-18 in der Stichprobe; P2-20 nicht einzeln geprüft) | P1-18, P2-20, F1-04 |
| N-24 | Weitere Optionen ohne Wirkung: `outcome-caching.*`, `analysis.enabled`, `delegation.a2a_envelope`, `cascades`, `issue-conventions.enforcement.*`, `issue-conventions.sync.create-boards`, `pipelineDefinition.on_error`, `adapterApi.*.id-from` | Schema:2447, :3877, :3508, :2687, :1111, :1105, :4637, :4384; `scripts/lib/issue_adapters.py:2312` | siehe E-6 | teilweise | F1-05 |
| N-25 | Neun Prüfrollen laden Regelkataloge aus `config/review-rules/`, das es in Konsumprojekten so nicht gibt. Sie nutzen dann kürzere eingebaute Regeln mit IDs. An einem echten Konsumprojekt bestätigt | `agents/1-generic/code-reviewer.md:37`, `agents/1-generic/security-auditor.md:34` | Pfad über Variable: Projekt zuerst, dann `.agent-meta/config/review-rules/`. `ai.yaml` lädt keine Rolle | ja | F1-07 |
| N-26 | Tippfehler in `tier-overrides` wird still zur Modell-ID. `max-parallel-agents: 99` löst nur eine Schema-Warnung aus | `scripts/lib/model_resolution.py:762-775`, `scripts/lib/config.py:3940-3942` | Warnung bei unbekanntem Wert; Obergrenze hart prüfen. Freie Modell-IDs bleiben erlaubt | ja | F1-08 |
| N-27 | Modell-Tiers: Zuordnung liegt dreifach vor, `ultra` nur im Preset `Normal` für drei Provider, `tier-preset` wirkt bei sieben Providern nicht. `default-model-source` wird genannt, existiert aber nicht | `config/tier-presets.yaml:32`, `:59`, `scripts/lib/providers.py:483-495`, Schema:562 | eine Quelle, `ultra` überall abbilden, Schema-Text korrigieren; optional `model-source-preference.Gemini: modelsdev` | nein | F1-09, F1-10, F1-11, P2-18 |
| N-28 | Widersprüchliche DoD-Defaults: effektiv `full`, CLI-Assistent `standard`, eine tote Kopie `rapid-prototyping`. Der UI-Assistent führt bei gleichen Rollen zu `full`; das leere Feld ist laut Kommentar Absicht. Das genannte Preset `strict` gibt es nicht. Fehlt die Preset-Datei, weicht der eingebaute Rückfall von `full` ab: `ai-security-review`, `prompt-governance` und `lifecycle-ownership` sind dort aus statt an | `scripts/lib/dod.py:102`, `:356-365`, `config/dod-presets.yaml:26-28`, `scripts/lib/config.py:202`, `:212`, `scripts/lib/setup.py:340`, `scripts/admin-server.py:6246-6248` | folgt E-1; tote Kopien und `strict` entfernen, Rückfall an `full` angleichen | ja | F1-12, F2-04 |
| N-29 | Dateien und Schlüssel in `config/` ohne Laufzeitleser, z. B. `config/routing/intents.yaml`. `cost_limit_eur` steht auch in `templates/SE-STRATEGY.template.md`, Bezug dort nicht verfolgt | `config/ai-providers.yaml:486`, `config/role-defaults.yaml:3189-3194` | entfernen oder im Kopf als Doku kennzeichnen | ja | F1-15 |
| N-30 | Ein Projekt-Override einer Regel ersetzt den Preset-Eintrag ganz, andere Optionen gehen still verloren | `scripts/lib/rules.py:165-172` | siehe E-12 | nein | F1-16 |
| N-31 | Preset `silent`: `issue-lifecycle` ohne `embed: false`, vermutlich ein Versehen | `config/rules-presets.yaml:117-134` | ergänzen | nein | F1-17 |
| N-32 | `strict` gilt auch ohne aktive Rolle `orchestrator`; der Prompt verweist dann auf eine fehlende Rolle | `rules/1-generic/use-orchestrator.md:1-14` | warnen oder auf `main-chat` auflösen, zusammen mit M-07 | ja | F2-06 |
| N-33 | Sechs Beispiel-Configs laufen auseinander: unbekannte Rolle `feature` (drei Dateien), fehlendes `project` (zwei), vier aktive Provider plus Opt-in-Hook, übernommene Containment-Ausnahme, alte Versionen, Verweis ohne Pfad | `templates/configs/project.yaml.example:106`, `:311-314`, `howto/configs/project.yaml.example:33-37`, `:403-404`, `docs/guides/setup/upgrade-guide.md:70` | eine gepflegte Vorlage, per Test gegen das Schema geprüft | teilweise | P1-19, F2-10, F2-12, F2-13, F2-14, F2-20 |
| N-34 | Komponenten halten "nur Tiers, keine Modell-IDs" ein. Beispieldateien zeigen noch Modellnamen, teils als Kommentar | `templates/configs/CODEX.agent-template.toml:22`, `templates/configs/project.yaml.example:377-381` | Beispiele auf Tier-Namen umstellen | teilweise (nur Zusammenführung) | F1-20, F2-21 |
| N-35 | Doku-Fehler: README nennt Hooks für Mammouth und Codex (tatsächlich nur Claude und Gemini). Irreführend ist auch das Codex-Feld `has_hooks: true`: Es reserviert nur den Pfad, die README nennt es aber als Maßstab. Dazu tote Links in Guides; die Command-Doku sagt "ohne Backup", obwohl gesichert wird; veraltete README-Verweise | `README.md:224`, `:249-250`, `:257`, `config/ai-providers.yaml:1013`, `:1125-1131`, `templates/context/partials/commands-section.md:7`, `docs/guides/features/commands.md:39`, `docs/guides/setup/instantiate-project.md:283`, `docs/guides/mcp-setup.md:61` | ein gemeinsames Doku-Paket, darin auch das Codex-Feld klarstellen | teilweise | F2-08, F2-18, F2-19, V-03 |
| N-36 | README beschreibt `--init` als nicht-interaktiv; im Terminal erscheint der Assistent | `README.md:73`, `:671`, `scripts/lib/cli_commands.py:950-971` | Text anpassen | nein | F2-11 |
| N-37 | Sprach-Default hängt vom Einrichtungsweg ab: ohne Variablen Deutsch, mit Assistent Englisch | `scripts/lib/config.py:318-321`, `scripts/lib/setup.py:351-355` | siehe E-4 | nein | F2-15 |
| N-38 | Secret-Muster in `.gitignore` kommen nur über den Assistenten, der Secret-Scan steht per Default auf `manual` | `scripts/lib/setup.py:333-334`, `scripts/lib/secret_scan.py:38` | Muster in die Framework-Baseline aufnehmen | nein | F2-16 |

### Info

| ID | Befund | Beleg | Empfehlung | Gegengeprüft | Quellen |
|---|---|---|---|---|---|
| I-01 | `honcho` und `reqogniloom` sind aus, anders als erinnert. Dokumentiert und durch einen Test festgeschrieben | `.meta-config/project.yaml:103-108`, `tests/test_config_hygiene_1_4.py:62-65` | so lassen, siehe Abschnitt 4 | nein | P1-06 |
| I-02 | Der Doku-Index wird bei `--validate` nicht geprüft, weil `index.mode: knowledge-engine` gilt. Bei der Prüfung im Audit 0 Fehler | `scripts/lib/consistency/doc_index.py:138-139` | Check mit `--index` in CI aufnehmen oder hinnehmen | nein | P1-08 |
| I-03 | 20 von 55 Variablen gehören nur zur Plattform `sharkord` | `.meta-config/project.yaml:211-212`, `:284-304` | entfernen, vorher Testsuite laufen lassen | ja | P1-12 |
| I-04 | `spec-plan-workflow` besteht fast nur aus Defaults; die Pfade nutzen einen veralteten Alias | `.meta-config/project.yaml:75-99`, `scripts/lib/artifact_migration.py:119-131` | auf `enabled` und `paths.legacy` kürzen | nein | P1-14 |
| I-05 | Einstellungen für inaktive Provider (Continue, Copilot, Mammouth) | `.meta-config/project.yaml:15-20`, `:185-187` | `provider-options.Continue` entfernen, Ausnahmen lassen | nein | P1-15 |
| I-06 | 58 aktive Rollen; die Kürzung auf rund 30 ist im Prinzip beschlossen, die Liste fehlt | `docs/plans/2026-11-15-master-roadmap.md:280`, `:305` | siehe E-14 | nein | P1-20 |
| I-07 | `REQ_CATEGORIES` passt nicht zu den Abschnitten in `docs/REQUIREMENTS.md` | `.meta-config/project.yaml:280-283` | nur angleichen, falls REQ-Traceability eingeschaltet wird | nein | P1-21 |
| I-08 | `--validate` empfiehlt einen Eintrag für Altverzeichnisse, der schon gesetzt ist | `scripts/lib/consistency/spec_plan.py:430-472` | deklarierte Verzeichnisse überspringen | ja | P1-22 |
| I-09 | `se-cascade.enabled: false` schaltet Ausgeschaltetes ab | `config/role-defaults.yaml:3181` | entfernbar | nein | P2-14 |
| I-10 | `extra-roots-sources` hat derzeit keine Wirkung, weil die Quellen keine Verzeichnisse liefern | `hooks/1-generic/lib/hook_containment_config.py:338-440` | keine Änderung nötig | nein | P2-15 |
| I-11 | Der Grund für `temp-root: /var/tmp` steht nicht in der Config | `.meta-config/project.yaml:451` | Kommentar ergänzen | nein | P2-16 |
| I-12 | `se-export` ohne vorhandenes Zielverzeichnis, wird vom CLI aber verlangt | `scripts/se-export.py:131-137` | belassen | nein | P2-19 |
| I-13 | `topology: subagent` war als Übergang angekündigt, das Konzept empfiehlt es inzwischen. Für Opencode ist `strict` dabei nur Prompt-Text | `docs/concepts/active/orchestrator-topology.md:166`, `:177`, `:197` | Kommentar mit Verweis ergänzen | nein | P2-21 |
| I-14 | Einige Standardmodelle fehlen in der generierten Modell-Registry; Folgen nicht verfolgt | `config/generated/model-registry.json` | bei der nächsten Aktualisierung prüfen | nein | F1-18 |
| I-15 | Kleine Lücken: keine Tool-Liste für Hermes und Mammouth, `short_desc` fehlt bei vier Prüfrollen, die Schema-Beschreibung nennt drei statt vier Release-Gates. Mammouth nutzt Sonnet und Opus 5.5, Claude 5.6 (Haiku ist bei beiden 5.5); ob das gewollt ist, ist nicht geklärt | `config/provider-tools.yaml`, `scripts/lib/config.py:4446`, Schema:874, `config/ai-providers.yaml:1069-1073`, `:150-154` | bei Gelegenheit ergänzen; Modellstand bei Mammouth klären | nein | F1-19 |

### Hinweise ohne eigene Befund-ID

Diese Punkte stehen in den Teilaudits nur als Hinweis. Sie zählen nicht zu den 64 Befunden und wurden nicht unabhängig gegengeprüft.

- **`spec-certified` ist in drei Prüfungen schwächer als `full` (F1).** Das Preset für "regulated environments" schaltet `ai-security-review`, `prompt-governance` und `lifecycle-ownership` aus (`config/dod-presets.yaml:127`, `:132-134`), `full` schaltet sie ein (`:26-28`). In anderen Punkten ist `spec-certified` strenger, etwa bei `security-audit` und den Release-Gates (`:131`, `:135-143`).
- **`docs/guides/reflection-loops.md:41` widerspricht seiner Quelle (P2).** Das Beispiel nennt für `dev-review-loop` `on_blocked: escalate_to_orchestrator`. In `config/role-defaults.yaml:2750` und in der Tabelle derselben Anleitung (`docs/guides/reflection-loops.md:59`) steht `escalate_to_principal-developer`.
- **Toter Eintrag in `config/active-set-references.yaml` (P1).** `--validate` meldet `templates.provider-literal-allow-dead`; das Teilaudit nennt den Eintrag nicht. Nach dem Code ist es `agents/2-platform/agent-meta-*-expert.md` (`config/active-set-references.yaml:40`, gelesen): Die Prüfung vergleicht nur mit Vorlagen unter `agents/1-generic` (`scripts/lib/consistency/provider_literals.py:124-135`, `scripts/lib/discovery.py:136`).
- **`.claude/agent-memory/` ist versionierbar, aber nicht in Git erfasst (P2).** `.gitignore:42` nimmt das Verzeichnis ausdrücklich vom Ignorieren aus. Vorhanden sind Dateien unter `.claude/agent-memory/senior-developer/`.

## 4. Frühere Entscheidungen und Stand im Repo

Die neun Entscheidungen wurden aus dem Gedächtnis der koordinierenden Sitzung weitergegeben und können veraltet sein. Die Roadmap-Einträge werden **nur von der Roadmap selbst** dem Nutzer zugeschrieben ("Entscheidungen des Nutzers vom 2026-11-15", `docs/plans/2026-11-15-master-roadmap.md:3-5`). Einen unabhängigen Beleg gibt es nicht. Um Verwechslungen zu vermeiden: "Roadmap E-11" usw. meint die Roadmap, "E-1" bis "E-14" ohne Zusatz die Entscheidungen in Abschnitt 7.

| Nr. | Weitergegebene Entscheidung | Stand im Repo | Beleg |
|---|---|---|---|
| 1 | `honcho` und `reqogniloom` bleiben trotz leerer Secrets an | **weicht ab:** beide aus seit `f7c73ec6` (2026-11-20). Begründung nur in Roadmap E-11 | `docs/plans/2026-11-15-master-roadmap.md:279` |
| 2 | `se-component-requirements` aus `roles` entfernen | **weicht ab:** entfernt mit `8c996398` (2026-10-31), am selben Tag mit `654fc534` zurückgeholt, weil ein Test den Eintrag verlangt | `tests/test_context_catalog_active_roles.py:73` |
| 3 | DoD-Preset 2026-11 auf `spec-driven` | **nicht belegt, Gegenteil dokumentiert:** `spec-driven` galt nur ab `eaf42169` (2026-06-17) bis `6b98dc6e` (2026-06-22). Roadmap E-13: "bleibt rapid-prototyping" | `docs/plans/2026-11-15-master-roadmap.md:281` |
| 4 | `auto_commit.mode: auto` bleibt | bestätigt, aber ohne wirksamen Secret-Scan (H-01) | `.meta-config/project.yaml:365` |
| 5 | `project.yaml.bak.*` nicht löschen | bestätigt, fünf Dateien vorhanden; ebenso Roadmap E-09 | `docs/plans/2026-11-15-master-roadmap.md:277` |
| 6 | `gitignore.ignore-provider-dirs: true` | bestätigt | `.meta-config/project.yaml:309` |
| 7 | `model-overrides` bleibt leer | bestätigt | `.meta-config/project.yaml:374` |
| 8 | Keine Modell-IDs in Komponenten | eingehalten; nur Beispieldateien weichen ab (N-34) | `templates/configs/CODEX.agent-template.toml:22` |
| 9 | `AGENTS.md` behält Profil `full` | bestätigt, aufgelöst `full`; `mode: compact` ist eine andere Achse | `scripts/lib/context_profile.py:9-19` |

**Gemeldete Abweichungen, keine offenen Fragen.** Zu den Nummern 1 und 3 gibt es einen schriftlichen Stand in der Roadmap. Empfehlung ist jeweils, ihn beizubehalten:

| Nr. | Ist-Stand | Grund | Empfehlung |
|---|---|---|---|
| 1 (I-01) | `honcho` und `reqogniloom` sind aus; erinnert war "bleiben an" | Roadmap E-11: beide "in diesem Repo aus". Ein Test schreibt das fest (`tests/test_config_hygiene_1_4.py:62-65`) | Beibehalten. Einschalten würde den Test brechen |
| 3 (N-03) | `dod-preset` ist `rapid-prototyping`; erinnert war `spec-driven` | Roadmap E-13: "bleibt rapid-prototyping" | Beibehalten. Alternativen wären, nur Test- und Root-Cause-Pflicht zuzuschalten, oder `spec-driven` mit zwei zusätzlichen Rollen |

Nummer 2 (`se-component-requirements`) wird mit N-04 umgesetzt.

**Weitere Roadmap-Einträge, die Empfehlungen dieses Berichts begrenzen** (`docs/plans/2026-11-15-master-roadmap.md:280-294`): Knowledge Engine bleibt an (E-14). `max_depth` bleibt 10 und `use-lazy-rules` bleibt (E-15). Gemini heißt nur Gemini CLI (E-26).

**Was `spec-driven` hier ändern würde:** REQ-ID-, Test- und Root-Cause-Pflicht kämen hinzu. Zwei verlangte Rollen (`ai-security-guardian`, `prompt-governor`) fehlen in `roles`. `--validate` bliebe bei den REQ-IDs grün. `--validate-spec-plan` über den Gesamtbestand bekäme deutlich mehr Fehler, läuft aber in keinem Workflow. (ausgeführt)

Grenze der Historie: Das Repo ist ein Shallow-Clone, `git blame` endet bei `2c6f7aae` (2026-10-18). Ältere Angaben stammen aus anderen Refs.

## 5. Vergleich: Framework-Default und Projektwert

Der Default ist der Wert, der gilt, wenn der Schlüssel fehlt.

- **gleich** = Projektwert entspricht dem Default
- **bewusst** = weicht ab, Grund belegt oder aus dem Zweck klar
- **ohne Grund** = weicht ab, keine Begründung gefunden
- **kein Default** = das Framework setzt nichts
- Zusatz **wirkungslos** = kein Leser gefunden (Volltextsuche) oder in diesem Projekt ohne Effekt

### 5.1 Projekt, Provider, Knowledge Engine, Spec/Plan, Plugins, Rollen

| Schlüssel | Projektwert | Framework-Default | Quelle des Defaults | Verhältnis |
|---|---|---|---|---|
| `agent-meta-version` | 2.0.0-beta.18 | aus `VERSION`, derselbe Wert | `scripts/lib/config.py:3222` | gleich |
| `_comment` | Hinweistext | wird ignoriert | Schema:12 | kein Default |
| `provider-isolation-exceptions` | 6 Rollen | keine Ausnahme | `scripts/lib/isolation.py:155-168` | bewusst; drei Einträge wirkungslos (I-05) |
| `ai-providers` | Claude, Opencode, Gemini | `default-provider`, sonst Claude | `scripts/lib/providers.py:1454-1456` | bewusst |
| `dod-preset` | rapid-prototyping | full | `scripts/lib/dod.py:102` | bewusst (Roadmap E-13); N-28 |
| `rules-preset` | lazy | default | `scripts/lib/rules.py:150` | bewusst (Roadmap E-15) |
| `git.platform` | GitHub | GitHub | `scripts/lib/config.py:3750-3752` | gleich |
| `git.remote-url` | Repo-URL | leer | `scripts/lib/config.py:3753-3755` | bewusst |
| `git.main-branch` | main | main | `scripts/lib/config.py:3756-3758` | gleich; der Push-Hook liest den Schlüssel nicht (M-01) |
| `systems-engineering.enabled` | false | false | `config/role-defaults.yaml:2679` | gleich |
| `knowledge-engine.enabled` | true | false | `scripts/lib/knowledge.py:135` | bewusst (Roadmap E-14) |
| `knowledge-engine.domain` | internal-docs | research | `scripts/lib/knowledge.py:143` | bewusst |
| `knowledge-engine.bundle-path` | knowledge | knowledge | `scripts/lib/knowledge.py:144` | gleich |
| `knowledge-engine.okf.enforce-frontmatter` | true | true (nur Schema) | Schema:3009 | gleich, wirkungslos |
| `knowledge-engine.okf.allowed-types` | 7 Typen | leer (nur Schema) | Schema:3013 | bewusst, wirkungslos |
| `knowledge-engine.okf.auto-index` / `auto-log` | true / true | true / true | `scripts/lib/knowledge.py:140-141` | gleich |
| `knowledge-engine.operations.ingest.auto-cross-reference` | true | true (nur Schema) | Schema:3038 | gleich, wirkungslos |
| `knowledge-engine.operations.ingest.auto-index-update` | true | true (nur Schema) | Schema:3042 | gleich, wirkungslos |
| `knowledge-engine.operations.ingest.batch-mode` | true | false (nur Schema) | Schema:3046 | ohne Grund, wirkungslos |
| `knowledge-engine.operations.query.file-back-results` | true | true (nur Schema) | Schema:3056 | gleich; wirkt nur, wenn der Agent die Config liest |
| `knowledge-engine.operations.lint.schedule` | post-ingest | on-demand (nur Schema) | Schema:3066 | ohne Grund, wirkungslos |
| `knowledge-engine.operations.lint.checks` | 5 Prüfungen | 2 Prüfungen (nur Schema) | Schema:3075 | ohne Grund, wirkungslos |
| `knowledge-engine.search.engine` / `mcp-server` | index-only / leer | index-only / leer (nur Schema) | Schema:3123, :3132 | gleich, wirkungslos |
| `knowledge-engine.sources-dir` / `wiki-dir` | sources / wiki | fest verdrahtet, dieselben | `scripts/lib/config.py:4507-4508` | gleich, wirkungslos |
| `spec-plan-workflow.enabled` | true | aus dem DoD-Preset, hier false | `config/spec-plan-groups.yaml:11-16` | bewusst |
| `spec-plan-workflow.paths.specs` / `plans` / `spikes` | `docs/specs`, `docs/plans`, `docs/spikes` | dieselben | Schema:3179-3187 | gleich, veralteter Alias |
| `spec-plan-workflow.paths.legacy` | 2 Verzeichnisse | leer | `scripts/lib/consistency/spec_plan.py:544` | bewusst |
| `spec-plan-workflow.scan.include` / `changed-files-only` | `*.md` / true | dieselben | `scripts/lib/consistency/spec_plan.py:536-537` | gleich |
| `spec-plan-workflow.index.mode` / `fallback-index` | knowledge-engine / `docs/INDEX.md` | dieselben | `scripts/lib/spec_plan_scaffold.py:38-39` | gleich |
| `spec-plan-workflow.archive.mode` / `agent` / `trigger` / `target` | ask / documenter / plan-complete / `docs/plans/archive` | dieselben | Schema:3259-3266 | gleich; nur Prompt-Text |
| `spec-plan-workflow.external-system-override.*` | false, leer, leer | dieselben | Schema:3273 | gleich; `system` und `note` ohne Leser |
| `platforms` | agent-meta | leer | `scripts/lib/active_set.py:145` | bewusst |
| `plugins.honcho.enabled` | false | false | `config/plugin-catalog.yaml:112` | gleich; durch Test festgeschrieben |
| `plugins.playwright.enabled` | true | false | `config/plugin-catalog.yaml:237` | bewusst (`e2e-tester`) |
| `plugins.reqogniloom.enabled` | false | false | `config/plugin-catalog.yaml:158` | gleich; durch Test festgeschrieben |
| `plugins.graphify.enabled` | true | false | `config/plugin-catalog.yaml:299` | bewusst |
| `plugins.viz-logger.enabled` | false | **true** auf Plattform agent-meta | `rules/2-platform/agent-meta-mcp.yaml:7-8` | bewusst (#1260), nicht entfernen |
| `roles` | 59 Einträge, 58 aktiv | 73 Rollen, ohne `validator` und Developer-Stufen | `config/role-defaults.yaml:2692-2707` | bewusst; Kürzung offen (I-06) |
| `project.name` / `prefix` / `short` | agent-meta / am / agent-meta | leer | `scripts/lib/config.py:3661-3663` | kein Default |
| `hooks.dod-push-check.enabled` | true | false | `hooks/1-generic/dod-push-check.sh:8` | bewusst |
| `hooks.graphify-read-guard.enabled` / `graphify-search-guard.enabled` | true / true | aus | Schema:1247 | bewusst |
| `provider-options.Continue.generate-prompts` | true | false | `scripts/lib/context.py:4004` | ohne Grund, wirkungslos (Provider inaktiv) |
| `provider-options.Continue.prompt-mode` | slim | full | `scripts/lib/context.py:4017` | ohne Grund, wirkungslos (Provider inaktiv) |
| `provider-options.Opencode.surface-version` | v2 | v1 | `config/ai-providers.yaml:555` | bewusst |
| `provider-options.Opencode.experimental-subagent-depth` | 3 | 2 | `scripts/lib/opencode_v2_config.py:571-575` | ohne Grund (N-15) |
| `speech-mode` | short | full | `scripts/lib/config.py:203` | bewusst |

Nicht gesetzt, aber wichtig: `provider-options.Gemini.surface-profile` (M-02).

### 5.2 `variables`

Für alle 55 Schlüssel wurde der Wert nach Entfernen des Eintrags ermittelt (ausgeführt).

| Schlüssel | Projektwert | Framework-Default | Quelle des Defaults | Verhältnis |
|---|---|---|---|---|
| `PROJECT_NAME` | agent-meta | aus `project.name` | `scripts/lib/config.py:3663` | gleich |
| `COMMUNICATION_LANGUAGE`, `USER_INPUT_LANGUAGE`, `INTERNAL_DOCS_LANGUAGE` | Deutsch | Deutsch | `scripts/lib/config.py:318-321` | gleich |
| `DOCS_LANGUAGE`, `CODE_LANGUAGE` | Englisch | Englisch | `scripts/lib/config.py:320-322` | gleich |
| `GIT_PLATFORM`, `GIT_REMOTE_URL`, `GIT_MAIN_BRANCH` | wie `git.*` | aus `git.*` | `scripts/lib/config.py:3750-3758` | gleich; `GIT_MAIN_BRANCH` ist bis M-01 der einzige Config-Wert, den der Push-Hook für den Hauptbranch liest |
| `AGENT_META_REPO` | Popoboxxo/agent-meta | aus dem Git-Remote abgeleitet | `scripts/lib/config.py:3767-3774` | gleich |
| `TESTER_SNIPPETS_PATH`, `DEVELOPER_SNIPPETS_PATH` | leer | leer | `scripts/lib/config.py:3786-3803` | gleich |
| `PROJECT_GOAL`, `PROJECT_CONTEXT` | Projekttext | `PROJECT_DESCRIPTION` | `scripts/lib/config.py:3917`, `:3927` | bewusst |
| `TEST_COMMAND`, `TEST_COMMANDS` | verschieden | jeweils der andere Wert | `scripts/lib/config.py:3710-3724` | bewusst (N-01, N-02) |
| `REQ_CATEGORIES` | 3 eigene | 3 generische | `scripts/lib/config.py:3804-3816` | bewusst (I-07) |
| `PROJECT_DESCRIPTION`, `PLATFORM`, `PROJECT_LANGUAGES`, `BUILD_COMMAND`, `DEV_COMMANDS`, `DEV_STACK_START`, `DEV_STACK_RELOAD`, `ENTRY_POINT_PATTERN`, `KEY_PATTERNS`, `ARCHITECTURE`, `CODE_CONVENTIONS` | Projekttext | leer | `scripts/lib/config.py:301-342`, `:3779-3780` | bewusst |
| `RUNTIME`, `LANGUAGE`, `PROJECT_STRUCTURE`, `EXTRA_DONTS`, `BUILD_COMMANDS`, `DOCKER_STACKS_OVERVIEW` | Projekttext | nicht definiert | ausgeführt | kein Default |
| `CODE_QUALITY_RULES` | Projekttext | nicht definiert | ausgeführt | kein Default, wirkungslos (N-06) |
| 20 sharkord-Variablen: `SYSTEM_DEPENDENCIES`, `SYSTEM_URLS`, `SERVICE_NAME`, `CONTAINER_NAME`, `PRIMARY_PORT`, `EXTRA_PORTS`, `EXTRA_VOLUMES`, `EXTRA_VOLUME_DEFINITIONS`, `EXTRA_ENV_VARS`, `EXTRA_STARTUP_INFO`, `HOST_LAN_IP`, `BUILD_OUTPUT`, `ARTIFACT_ZIP_CMD`, `ARTIFACT_TAR_CMD`, `GH_ASSETS`, `REQUIRED_BINARIES_SECTION`, `BINARY_INSTALL_STEPS`, `REQUIRED_BINARY_NAMES`, `BUILD_SYSTEM_NOTES`, `VERSION_DIST_BEHAVIOUR` | überwiegend leer oder "(kein …)" | nicht definiert | ausgeführt | kein Default, wirkungslos (I-03) |

### 5.3 Betrieb, Orchestrator, Commit, Backup, Containment

| Schlüssel | Projektwert | Framework-Default | Quelle des Defaults | Verhältnis |
|---|---|---|---|---|
| `se-export.type` | markdown | keiner, Pflichtfeld | `scripts/lib/se_export/__init__.py:39` | kein Default |
| `se-export.output_dir` | `docs/se` | `docs/se` | `scripts/lib/se_export/__init__.py:51` | gleich |
| `gitignore.ignore-provider-dirs` | true | false | `scripts/lib/gitignore.py:350` | bewusst (Entscheidung 6) |
| `test-repo.enabled` | true | kein Leser | `scripts/lib/cli_commands.py:129-165` | kein Default, wirkungslos |
| `test-repo.path` | `../agent-meta-test` | keiner | `scripts/lib/cli_commands.py:152` | kein Default |
| `test-repo.env-var` | AGENT_META_TEST_REPO | derselbe | `scripts/lib/cli_commands.py:140` | gleich |
| `max-parallel-agents` | 4 | 2, Obergrenze 5 | `scripts/lib/config.py:158-159` | ohne Grund |
| `context_file.mode` | compact | full | Schema:1790 (Block) | bewusst |
| `context_file.max_lines` | 250 | 250 | `scripts/lib/consistency/context_size.py:70` | gleich |
| `context_file.oversize_acknowledged` | true | false | `scripts/lib/consistency/context_size.py:73` | bewusst |
| `context_file.auto_generate` | true | true | `scripts/lib/sync_pipeline.py:434` | gleich |
| `orchestrator.direct-dispatch-enabled` | true | true | `scripts/lib/config.py:4105` | gleich (N-17) |
| `orchestrator.unknown-fallback.meta-feedback` | true | true | `scripts/lib/config.py:4346` | gleich |
| `orchestrator.unknown-fallback.main-chat` | true | true | `scripts/lib/config.py:4347` | gleich (N-16) |
| `orchestrator.unknown-fallback.ask-user` | false | false | `scripts/lib/config.py:4348` | gleich |
| `orchestrator.checkpointing` | true | true im Code, false im Schema | `scripts/lib/config.py:4260-4264`, Schema:3615 | gleich mit dem Code (N-22) |
| `orchestrator.native-extensions.enabled` | true | true | `scripts/lib/config.py:4307` | gleich |
| `orchestrator.handoff.protocol` | a2a-v1 | a2a-v1 | `scripts/lib/config.py:4229` | gleich |
| `orchestrator.mode` | strict | **Text `strict`, Hook nicht strikt** | `scripts/lib/variables.py:68`, `hooks/1-generic/lib/hook_guard_policy.py:243-246` | im Text gleich, im Hook abweichend: **nicht entfernen** (M-07) |
| `orchestrator.topology` | subagent | abgeleitet: `primary`, wenn der Provider eine aktive Primärrolle hat (Opencode), sonst `subagent` | `scripts/lib/topology.py:138-143` | bewusst; weicht nur für Opencode ab (I-13) |
| `orchestrator.delegation.max_depth` | 10 | 10 | `scripts/lib/config.py:4357` | gleich (N-15) |
| `viz.enabled` | false | false | `scripts/admin-server.py:249` | gleich |
| `viz.mode` | off | off | `scripts/lib/hooks.py:1385` | gleich |
| `viz.event_log` | `.meta-viz/events.jsonl` | fest verdrahtet, derselbe | `scripts/lib/viz.py:819-820` | gleich, wirkungslos |
| `viz.server.port` | 8765 | 8765 | `scripts/admin-server.py:246` | gleich |
| `viz.server.timeout_sec` | 300 | 300 | `scripts/admin-server.py:247` | gleich |
| `viz.mcp.port` | 9090 | 9090 | `scripts/admin-server.py:248` | gleich |
| `viz.report.retention_days` | 7 | 7 | `scripts/lib/cli_commands.py:1800` | gleich |
| `viz.report.session_timeout_min` | 5 | 5 | `scripts/admin-server.py:253` | gleich, nur Anzeige |
| `admin-ui.enabled` | true | true | `scripts/admin-server.py:1078` | gleich, wirkungslos |
| `admin-ui.port` | 7420 | 7420 | `scripts/admin-server.py:104` | gleich, wirkungslos |
| `admin-ui.auto-sync-on-save` | false | false (nur Schema) | Schema:2877 | gleich, wirkungslos |
| `admin-ui.watch-config` | false | false (nur Schema) | Schema:2882 | gleich, wirkungslos |
| `analysis.enabled` | false | false | `scripts/lib/config.py:4318` | gleich, wirkungslos (N-24) |
| `quality-pipelines.overrides.se-cascade.enabled` | false | false | `config/role-defaults.yaml:3181` | gleich |
| `quality-pipelines.custom-pipelines` | leer | leer | ausgeführt | gleich |
| `model-override-all` | leer | leer | `scripts/lib/model_resolution.py:705` | gleich |
| `auto_commit.mode` | auto | off | Schema:2306 | bewusst (Entscheidung 4) |
| `auto_commit.triggers` | task-boundary, file-count-threshold | leer | Schema:2309 | ohne Grund (N-13) |
| `auto_commit.file_count_threshold` | 5 | 5 | `scripts/lib/auto_commit.py:745` | gleich |
| `auto_commit.secret_scan_mode` | commit | manual | Schema:2346 | bewusst; derzeit nicht wirksam (H-01) |
| `model-inherit-main-chat.Opencode` | true | false | `scripts/lib/model_resolution.py:724` | ohne Grund |
| `model-inherit-main-chat.Claude` | false | false | `scripts/lib/model_resolution.py:724` | gleich |
| `model-overrides` | leer | leer | `scripts/lib/model_resolution.py:735` | gleich |
| `reflection-pairs.overrides.dev-review-loop.max_iterations` | 5 | 3 | `config/role-defaults.yaml:2749` | ohne Grund, wirkungslos (N-12) |
| `reflection-pairs.overrides.dev-review-loop.enabled` | true | true | `scripts/lib/reflection.py:72` | gleich |
| `tier-preset` | Normal | Normal | `scripts/lib/config.py:204` | gleich; wirkt hier nur für Claude |
| `provider-deactivation.enabled` | false | false | `scripts/lib/providers.py:1523` | gleich |
| `provider-deactivation.mode` | all | all | `scripts/lib/providers.py:1524` | gleich |
| `provider-deactivation.backup-dir` | `.backup/provider-deactivation` | derselbe | `scripts/lib/deactivation.py:30` | gleich |
| `backup.enabled` | true | true | `scripts/lib/backup.py:57` | gleich, wirkungslos (M-03) |
| `backup.dir` | `.backup/agent-meta` | derselbe | `scripts/lib/backup.py:43` | gleich |
| `backup.retention.max_backups` | 10 | 10 | `scripts/lib/backup.py:44` | gleich |
| `backup.retention.max_age_days` | 30 | 30 | `scripts/lib/backup.py:45` | gleich |
| `backup.auto-backup-before-sync` | false | kein Leser | `scripts/lib/backup.py:15` | kein Default, wirkungslos (M-03) |
| `environments` | leer | leer | `scripts/lib/env.py:50-55` | gleich |
| `model-source-preference.Claude` / `Opencode` | modelsdev / modelsdev | registry | `scripts/admin-server.py:140` | ohne Grund; nur Auswahllisten der Admin-UI |
| `se-focus` | false | false | `scripts/lib/config.py:205` | gleich |
| `debug-mode` | false | false | `scripts/lib/sync_pipeline.py:943` | gleich |
| `allow-committed-secrets` | false | false | `scripts/lib/sync_pipeline.py:946` | gleich |
| `security.secret-scan-allow.patterns` | 2 Muster | leer | `scripts/lib/secret_scan_allow.py` (ohne Zeile) | bewusst |
| `rules.threat-model-4-questions.channel` | skill | normale Regel | `config/rules-presets.yaml` (kein Eintrag) | ohne Grund (N-21) |
| `rules.security-paved-roads.channel` | skill | normale Regel | `config/rules-presets.yaml` (kein Eintrag) | ohne Grund (N-21) |
| `rules.*.skill-description` | je eigener Text | abgeleitete Beschreibung | `scripts/lib/skill_channel.py:98-101` | bewusst |
| `conventions-preset` | default | default | Schema:897 | gleich |
| `conventions.ci.workflow_naming.enabled` | true | false | `config/conventions-presets.yaml:136-137` | bewusst |
| `repo_containment.enabled` | true | true | Schema:3961 | gleich |
| `repo_containment.allow-harness-scratchpad` | true | true | `hooks/1-generic/lib/hook_containment_config.py:308` | gleich |
| `repo_containment.extra-roots-sources` | 2 Dateien | leer | `hooks/1-generic/lib/hook_containment_config.py:357` | bewusst, derzeit ohne Wirkung (I-10) |
| `repo_containment.tmp-sink.enabled` | true | true | `scripts/lib/config.py:1910` | gleich |
| `repo_containment.tmp-sink.gitignore` | true | true | `scripts/lib/gitignore.py:468` | gleich |
| `repo_containment.tmp-sink.cleanup` | manual | manual | Schema:4041 | gleich |
| `repo_containment.tmp-sink.system-temp-exception.enabled` | true | true | `scripts/lib/tmp_paths.py:119` | gleich |
| `repo_containment.tmp-sink.system-temp-exception.reason` | eigener Text | Framework-Text | `scripts/lib/tmp_paths.py:120-122` | bewusst; Pflicht, sobald der Block existiert |
| `repo_containment.tmp-sink.system-temp-exception.pytest-basetemp` | true | true | `scripts/lib/tmp_paths.py:123` | gleich |
| `repo_containment.tmp-sink.system-temp-exception.toolchain-caches` | false | false | `scripts/lib/tmp_paths.py:124` | gleich |
| `repo_containment.tmp-sink.system-temp-exception.temp-root` | `/var/tmp` | erstes vorhandenes aus `/tmp`, `/var/tmp`, `/usr/tmp` | `scripts/lib/repo_containment.py:832` | ohne Grund in der Config (I-11) |

**Lesart:** Werte, die dem Default gleichen, schützen nur vor künftigen Default-Änderungen. Das lohnt sich bei Sicherheits- und Verhaltensschaltern wie `repo_containment.enabled` und `allow-committed-secrets`, kaum bei `viz.*`, `admin-ui.*`, `environments` oder `model-override-all`. `orchestrator.mode` ist ein Sonderfall: Ohne den Eintrag wäre der Hook hier nicht mehr strikt.

### 5.4 Den Vergleich künftig automatisch erzeugen

Heute gibt es Bausteine, aber keine Ausgabe je Schlüssel. Die Defaults verteilen sich auf Schema, Code, `config/role-defaults.yaml`, Preset-Dateien und den Assistenten.

- **Kleinste sinnvolle Erweiterung:** `--audit-config` gibt zusätzlich eine nur lesende Tabelle aus: Schlüssel, Projektwert, Default, Quelle, Verhältnis (gleich, abweichend, nicht gesetzt, unbekannt).
- **Bausteine:** `_load_schema_defaults()` (`scripts/lib/config.py:3178`) und `config_field_defaults()` (`scripts/lib/config.py:3213`). Für `dod` und `rules` den aufgelösten Preset-Wert zeigen, für Rollen-Maps `config/role-defaults.yaml`.
- **Voraussetzung:** N-22 und N-23, sonst zeigt die Tabelle falsche oder fehlende Defaults.
- **Absicherung:** Ein Test vergleicht die Schema-Defaults mit dem Ergebnis bei leerer Config.

## 6. Effektive Defaults eines neuen Minimalprojekts

Grundlage: eine Config, die nur `project` mit `name`, `prefix` und `short` enthält. Ermittelt über einzelne Funktionen, nicht über einen vollen Sync.

| Schlüssel | Effektiver Wert | Quelle | Urteil |
|---|---|---|---|
| `ai-providers` | nur Claude | `scripts/lib/providers.py:1510` | ok |
| `roles` | 73 Rollen, ohne `validator` und Developer-Stufen | `config/role-defaults.yaml:2692-2707` | M-05 |
| `dod-preset` | full | `scripts/lib/dod.py:102` | M-05 |
| `orchestrator.mode` | Text `strict`, Hook nicht strikt | `scripts/lib/variables.py:68`, `hooks/1-generic/lib/hook_guard_policy.py:243-246` | M-07 |
| `orchestrator.topology` | subagent; Opencode primary | `scripts/lib/topology.py:138` | ok |
| `orchestrator.direct-dispatch-enabled` | true | `scripts/lib/config.py:4105` | ok |
| `orchestrator.unknown-fallback` | meta-feedback an, main-chat an, ask-user aus | `scripts/lib/config.py:4346-4348` | M-08 |
| `orchestrator.checkpointing` | an, obwohl das Schema "aus" sagt | `scripts/lib/config.py:4260-4264` | N-22 |
| `orchestrator.destructive-ask` | aus | `hooks/1-generic/lib/hook_guard_policy.py:270` | ok, bewusst (#1217) |
| `orchestrator.delegation.max_depth` | 10, weiches Limit | `scripts/lib/config.py:4357` | N-15 (Schema-Text) |
| `max-parallel-agents` | 2, Obergrenze 5 | `scripts/lib/config.py:158-159` | ok |
| `auto_commit` | off, keine Trigger, Schwelle 5 | `scripts/lib/auto_commit.py:686-689` | ok |
| Secret-Scan | manual | `scripts/lib/secret_scan.py:38` | N-38 |
| `allow-committed-secrets` | false | `scripts/lib/agent_sync.py:2097` | ok |
| `repo_containment` | an; geschützt `external/` und `.agent-meta/`; Ablage `.tmp`, Aufräumen manuell | `scripts/lib/repo_containment.py:46-51` | ok |
| `provider-isolation` | an, wirkt erst ab zwei Providern | `scripts/lib/isolation.py:397-428` | ok |
| Hooks | nur `orchestrator-guard` und `repo-containment` | `hooks/1-generic/orchestrator-guard.sh:7`, `hooks/1-generic/repo-containment.sh:7` | ok; ohne Hook-Unterstützung nur Prompt-Text |
| `dod-push-check` | aus | `hooks/1-generic/dod-push-check.sh:8` | M-01; Testpflicht ist damit nur Prompt-Text |
| Backup vor dem Sync | keins; nur Commands und Kontextdateien werden gesichert | `scripts/lib/backup.py:15`, `scripts/lib/commands.py:202` | H-02, M-03 |
| `tier-preset` | Normal | `scripts/lib/config.py:204` | ok |
| Modell-Vererbung | aus | `scripts/lib/model_resolution.py:724` | ok |
| `context_file` | full, automatisch erzeugt, 250 Zeilen | `scripts/lib/consistency/context_size.py:11`, `:70` | N-18 |
| Größenlimit Claude | weich, 200 Zeilen | `config/provider-capabilities.yaml:569` | N-18 |
| Größenlimit Gemini | weich, 12000 Zeichen, unverifiziert | `config/provider-capabilities.yaml:851-855` | nur Warnung |
| Größenlimit Copilot | weich, 4000 Zeichen | `config/provider-capabilities.yaml:1087-1090` | nur Warnung |
| Größenlimit Codex | hart, 32768 Bytes, stille Kürzung | `config/provider-capabilities.yaml:1343-1344` | bei Profil `full` beachten |
| Größenlimit ZCode / KimiCode | hart 102400 / weich 32768 Bytes | `config/provider-capabilities.yaml:1468`, `:1588` | ok |
| `context-profile` | full | `scripts/lib/context_profile.py:100` | ok |
| `rules-preset` | default | `scripts/lib/config.py:201` | ok |
| `speech-mode` | full | `scripts/lib/config.py:203` | ok |
| `spec-plan-workflow`, `knowledge-engine` | aus | `scripts/lib/config.py:4502` | ok |
| `viz` | aus | `scripts/lib/viz.py:856-870` | ok; Serverstart siehe N-19 |
| `admin-ui` | Port 7420, nur `127.0.0.1`, kein Token; Zugriff von außen ohne Token wird verweigert | `scripts/admin-server.py:104-105`, `:9211-9218` | ok |
| Plugins und MCP | keine | `scripts/lib/plugins.py:43-46`, `scripts/lib/registry_query.py:160-168` | ok |
| `gitignore` | lokale Dateien an; generierte Dateien, Settings und Provider-Verzeichnisse aus | `scripts/lib/gitignore.py:301-466` | N-38 |
| Sprache | Deutsch; externe Doku und Code Englisch | `scripts/lib/config.py:317-322` | N-37 |

## 7. Offene Entscheidungen

### 7.1 Neue Entscheidungen

| ID | Frage | Optionen | Empfehlung | Folge der Empfehlung |
|---|---|---|---|---|
| E-1 | Welcher DoD- und Rollen-Default gilt im Framework ohne Angabe? (M-05, N-28) | a) `standard` mit kuratiertem Rollenset; b) `full` und alle Rollen, `validator` mitaktivieren; c) nur dokumentieren | a | Verhaltensänderung für Projekte ohne `dod-preset`, daher Changelog-Hinweis. Dieses Projekt bleibt unverändert |
| E-2 | Was gilt für `strict` ab 2.1.0? (M-07) | a) hart, Hook anpassen; b) Default `advisory` | a, Assistent schreibt den Modus ausdrücklich | Projekte ohne `mode` werden ab 2.1.0 tatsächlich blockiert |
| E-3 | Wie arbeitet `meta-feedback`? (M-08) | a) an, mit Anonymisierung und Bestätigung; b) per Default aus | a | Ein zusätzlicher Bestätigungsschritt je Issue |
| E-4 | Einheitlicher Sprach-Default? (N-37) | a) überall Englisch; b) überall Deutsch | a, README und Assistent sind englisch | Projekte ohne Sprachvariablen wechseln von Deutsch zu Englisch. Dieses Projekt setzt die Werte selbst. Roadmap E-28 nennt Englisch nur für die Prompt-Sprache |
| E-5 | Backup-Schalter ohne Wirkung? (M-03) | a) `backup.enabled` und `auto-backup-before-sync` samt UI entfernen; b) anschließen | a | Kein falsches Versprechen mehr; der Schutz kommt über H-02 |
| E-6 | Übrige Optionen ohne Wirkung? (N-05, N-11, N-19, N-24) | a) deprecaten, aus der UI nehmen, mit einer Major-Version entfernen; b) anschließen | a; Ausnahme b für `admin-ui.port` und `issue-conventions.enforcement` | Bestehende Configs bleiben gültig, bekommen aber Hinweise |
| E-7 | `checkpointing`: Welcher Default stimmt? (N-22) | a) Schema und UI auf "an"; b) Code auf "aus" | a | Keine Verhaltensänderung |
| E-8 | Sind 5 Review-Runden gewollt? (N-12) | a) ja, über `quality-pipelines.overrides` für `bugfix` und `refactor`; b) nein, Override entfernen | b | Es bleibt bei 2 bis 3 Runden; ein Test muss angepasst werden |
| E-9 | Auto-Commit-Trigger bei parallelen Agenten? Der Modus `auto` steht nicht zur Debatte (N-13) | a) `file-count-threshold` streichen; b) Satz "nur eigene Dateien stagen" ergänzen; c) so lassen | a und b | Seltenere, dafür abgegrenzte Commits |
| E-10 | Rückfall bei unbekannter Absicht unter `strict`? (N-16) | a) `main-chat: false`, `ask-user: true`; b) belassen | a | Der Orchestrator fragt nach, statt an den Main Chat zurückzugeben |
| E-11 | Was geschieht mit dem veralteten Test-Repo? (N-20) | a) aktualisieren; b) Eintrag entfernen | a | Einmaliger Aufwand, danach wieder aussagekräftige Prüfung |
| E-12 | Regel-Overrides zusammenführen? (N-30) | a) feldweise zusammenführen; b) Ersetzen dokumentieren | b | Bestehende Projekte bleiben unverändert |
| E-13 | Soll die 600-Zeilen-Grenze Regel bleiben? (N-07) | a) nur für neue Module; b) für alle; c) streichen | a | Kein Umbau bestehender Dateien, Texte werden richtig |
| E-14 | Rollenliste 58 auf rund 30, laut Roadmap E-12 noch offen (I-06) | a) Liste ausarbeiten lassen; b) Vorhaben verwerfen | a | Vorlage zur Freigabe; bis dahin ändert sich nichts |

### 7.2 Abweichung, die eine kurze Bestätigung braucht

| ID | Abweichung | Empfehlung | Folge |
|---|---|---|---|
| B-3 | Gemini ohne `surface-profile`; Roadmap E-26 sagt "nur Gemini CLI" | `gemini-cli` setzen, sofern das weiter gilt; sonst `antigravity` | Hooks zielen auf die passende Datei. Im Profil `gemini-cli` ist kein Dispatch-Werkzeug hinterlegt (`docs/plans/2026-11-30-harness-compat-wave-plan.md:282`) |

Die Abweichungen von früheren Entscheidungen stehen in Abschnitt 4 und brauchen keine Entscheidung.

### 7.3 Entschieden 2026-12-25

Quelle: Entscheidungen des Nutzers in der Sitzung vom 2026-12-25, eingetragen durch den Documentation-Agenten. Die Spalte "Gegen Empfehlung" vergleicht mit der Empfehlung aus 7.1 bzw. 7.2. Die Spalte "Folge" nennt die betroffenen Befunde und Arbeitspakete aus Abschnitt 8. Abschnitt 8 ist in diesem Schritt nicht geändert.

| ID | Entscheidung | Gegen Empfehlung | Folge (Befunde, Paket) |
|---|---|---|---|
| E-1 | Option b: `full` als Default, alle Rollen aktiv, `validator` wird mitaktiviert | ja (Empfehlung a) | M-05, N-28; Paket 6 und 11. Spannung zu E-14 (Kürzung auf rund 30), siehe unten |
| E-2 | Default `advisory`, gilt für Text und Hook gleich. Variante von Option b, nicht im Wortlaut der Optionen | ja (Empfehlung a) | M-07, N-32; Paket 5. Projekte ohne `orchestrator.mode` werden nicht blockiert |
| E-3 | Option a: `meta-feedback` an, mit Anonymisierung und Bestätigung | nein | M-08; Paket 7 |
| E-4 | Option a: Englisch als Sprach-Default | nein | N-37; Paket 6. Spannung zu Roadmap E-28, siehe unten |
| E-5 | Option b: `backup.enabled` und `backup.auto-backup-before-sync` anschließen. Spätere Aufgabe, nicht Teil des H-02-Fixes | ja (Empfehlung a) | M-03; eigene spätere Aufgabe, H-02 wird ohne Backup-Schalter umgesetzt |
| E-6 | Option b: alle wirkungslosen Optionen anschließen, nicht deprecaten | ja (Empfehlung a) | N-05, N-11, N-19, N-24; Paket 9. Umfang neu zu schätzen |
| E-7 | Option a: `checkpointing` auf "an", Schema und UI korrigieren | nein | N-22; Paket 8 |
| E-8 | Option b: `dev-review-loop.max_iterations` aus dem Projekt entfernen | nein | N-12; Paket 11, Test anpassen |
| E-9 | Beide Optionen: Trigger `file-count-threshold` streichen und Regel "nur eigene Dateien stagen" ergänzen | nein | N-13; Paket 12 |
| E-10 | Option b: belassen, `unknown-fallback.main-chat: true` bleibt | nein | N-16; Paket 11 entfällt als Änderung |
| E-11 | Option a: Test-Repo `../agent-meta-test` aktualisieren | nein | N-20; Paket 11. Die Aktualisierung ist nicht Teil dieses Dokuments |
| E-12 | Option b: Ersetzen von Regel-Overrides dokumentieren, keine Zusammenführung | nein | N-30; Paket 12, reine Dokumentation |
| E-13 | Option a: 600-Zeilen-Grenze nur für neue Module | nein | N-07; Paket 11. Bestehende 54 Dateien bleiben unverändert |
| E-14 | Option a: Rollenliste ausarbeiten. Die Liste liegt noch nicht vor und ist zur Freigabe bestimmt | nein | I-06; Paket 11 |
| B-3 | `gemini-cli` | nein | M-02; Paket 4. Das Profil `gemini-cli` hat laut 7.2 noch kein Dispatch-Werkzeug |

**Offene Spannungen aus den Entscheidungen** (keine Entscheidung getroffen, nur benannt):

- E-1 (alle Rollen aktiv) und E-14 (Kürzung auf rund 30) widersprechen sich. Vor der Umsetzung von E-1 klären, ob die Kürzung für das Default-Set gilt.
- E-4 (Englisch) und Roadmap E-28 (Englisch nur für die Prompt-Sprache) sind nicht deckungsgleich. Vor der Umsetzung klären, ob der Sprach-Default auch Dokumentation betrifft.
- E-6 (alle Optionen anschließen) erhöht den Umfang von Paket 9 deutlich gegenüber der Empfehlung aus 7.1.

## 8. Vorgeschlagene Arbeitspakete

Es wurde noch kein Issue angelegt.

| Reihenfolge | Paket | Befunde | Voraussetzung |
|---|---|---|---|
| 1 | Secret-Scan-Hook: Repo-Wurzel prüfen, Test umstellen, Hook neu installieren | H-01 | keine |
| 2 | Eigene Agenten vor dem Überschreiben sichern | H-02 | keine |
| 3 | Push-Hook liest `git.main-branch`, danach Dubletten entfernen | M-01, N-09 | keine |
| 4 | Gemini-Profil setzen und in echter Sitzung prüfen | M-02 | B-3 |
| 5 | `strict` einheitlich auflösen, vor Version 2.1.0 | M-07, N-32 | E-2 |
| 6 | Defaults und Setup-Assistent für neue Projekte | M-05, M-06, N-28, N-37, N-38 | E-1, E-4 |
| 7 | `meta-feedback` absichern | M-08 | E-3 |
| 8 | Schema vervollständigen, Tippfehler melden, dann Vergleichstabelle in `--audit-config` | M-04, N-22, N-23, N-26, I-08, Abschnitt 5.4 | E-7 |
| 9 | Optionen und UI-Schalter ohne Wirkung bereinigen | M-03, N-05, N-11, N-19, N-24, N-29 | E-5, E-6 |
| 10 | Anleitungen, Beispielvorlage und README | M-09, N-18, N-33, N-34, N-35, N-36 | nach Paket 6 |
| 11 | `project.yaml` dieses Projekts aufräumen | N-01, N-03, N-04, N-06, N-07, N-08, N-12 (Override, Test), N-14, N-15 (Schlüssel, Kommentar), N-16, N-17 (Projektwert), N-20, I-01 bis I-07, I-09 bis I-13 | E-8, E-10, E-11, E-13, E-14 |
| 12 | Kleinere Framework-Korrekturen | N-02, N-10, N-12 (Leser korrigieren), N-13, N-15 (Schema-Text), N-17 (Abschnitt an den Modus binden), N-21, N-25, N-27, N-30, N-31, I-14, I-15 | E-9, E-12 |

## Nicht geprüft

**Zu den wichtigsten Befunden**

- H-01: Das Löschen durch die Testsuite wurde nicht beobachtet. Der Beweis wäre ein Lauf des betreffenden Tests mit vorhandenem Hook; er war nicht zulässig, weil er den Hook löschen würde. Nicht jeder andere Test wurde auf dasselbe Verhalten gelesen.
- H-02: Kein voller Sync, nur Funktionsebene.
- M-01: Kein echter Push gegen den Hook.
- M-02: Kein Test in einer echten Gemini-Sitzung. Welches Gemini-Produkt der Nutzer heute verwendet, ist nur durch die Roadmap belegt.
- M-05: Der Wegfall der drei Pipelines wurde in der Gegenprüfung nicht wiederholt.
- M-07: Das Verhalten ab 2.1.0 ist aus dem Code abgeleitet.
- N-12: Der falsche Leser in Konsumprojekten ist nur gelesen.
- N-13: Nicht nach tatsächlich vermischten Commits gesucht.

**Methodische Grenzen**

- "Kein Leser" und "wirkungslos" beruhen auf Volltextsuche. Zusammengesetzte Schlüsselnamen kann sie übersehen.
- Niedrige und Info-Befunde mit "nein" oder "teilweise (nur Zusammenführung)" in der Spalte "Gegengeprüft" wurden nicht unabhängig bestätigt.
- `sync.py` lief nur einmal mit `--validate`. Aussagen zum normalen Sync stammen aus Codeverfolgung und Funktionsaufrufen.
- Die Admin-UI wurde nicht gestartet oder bedient, auch nicht ihr Assistent.
- Repo-Containment- und andere Hooks wurden nicht in echten Gemini- oder Opencode-Sitzungen geprüft.
- Einzelne Schema-Angaben stützen sich auf eine ausgelesene Liste, nicht auf eine nachgeschlagene Zeile.

**Nicht verfolgte Punkte**

- Einführungsdatum von Werten vor 2026-10-18 (Shallow-Clone) und ob die Roadmap-Einträge wörtlich vom Nutzer stammen.
- Welche Tests beim Entfernen toter oder doppelter Schlüssel brechen. Es lief keine Testsuite.
- Ursache der Validate-Meldung zu verwaisten Vorlagen-Markern.
- Ob die Sprachzeile in `agents/1-generic/orchestrator.md:568` das Ergebnis der geplanten Korrektur (Roadmap E-16) ist.
- Laufzeitwirkung von `spec-plan-workflow.archive.*`; gefunden wurden nur Prompt-Texte.
- Tatsächliche Tiefengrenze für Subagenten bei Claude.
- Zahlen-Defaults in `fleet` und `auth`, `orchestrator.max-instances`, `progress.checkpoint-dir` sowie die Wirkung von `retention` in `artifact-locations`.
- Inhalte der Regelkataloge in `config/review-rules/`, des Tool-Manifests für `reqogniloom` und mehrerer nur teilweise geprüfter Dateien, u. a. `config/plugin-catalog.yaml`, `config/skills-registry.yaml`, `config/model-curation.yaml`, `config/domains.yaml`.
- Richtigkeit der als unverifiziert markierten Größenlimits der Provider.
- Vollständige inhaltliche Prüfung von `docs/guides/features/`; dort nur Links und Default-Aussagen.
- Seit wann die Rolle `feature` fehlt.
- Ob eine Prüfung in `--validate` den Fall N-32 (`strict` ohne Orchestrator) meldet.

## Anhang: Vorschlag zur Rollenkürzung (E-14, nicht umgesetzt)

Vorschlag zur Freigabe. Keine Rolle wurde geändert. Maßstab ist dieses Projekt (Python-CLI, Provider Claude, Opencode, Gemini), nicht das Framework-Default-Set (siehe Spannung zu E-1). Ausgangsbasis: 59 Einträge in `roles`, 58 aktiv. Nutzungsdaten je Rolle wurden nicht erhoben; die Auswahl ist eine Einschätzung. Referenzen aus Quality-Pipelines und Routing auf gestrichene Rollen sind vor der Umsetzung zu prüfen.

**Behalten (30):**

| Gruppe | Rollen |
|---|---|
| Steuerung und Planung | `orchestrator`, `planner`, `ideation`, `requirements` |
| Entwicklung | `junior-developer`, `developer`, `senior-developer`, `explorer` |
| Konzept und Review | `concept-specifier`, `concept-architect`, `concept-reviewer`, `code-reviewer` |
| Test und Abnahme | `tester`, `validator` |
| Betrieb und Doku | `git`, `release`, `documenter`, `log-analyzer` |
| Feedback und Meta | `feedback`, `meta-feedback`, `agent-meta-manager`, `prompt-engineer` |
| Provider | `claude-expert`, `gemini-expert`, `opencode-expert` |
| Knowledge und UI | `knowledge-curator`, `knowledge-ingestor`, `knowledge-querier`, `ui-ux-designer`, `frontend-component-engineer` |

**Streichen (29):**

| Rolle | Begründung bzw. Ersatz |
|---|---|
| `continue-expert`, `copilot-expert`, `mammouth-expert` | Provider hier nicht aktiv |
| `principal-developer` | `senior-developer` |
| `intern-developer` | Scherzrolle |
| `test-executor`, `e2e-tester` | `tester` |
| `refactoring-specialist`, `performance-optimizer` | `senior-developer` |
| `api-specialist` | `concept-architect` |
| `design-system-architect`, `accessibility-specialist` | `ui-ux-designer` bzw. `frontend-component-engineer` |
| `technical-writer` | `documenter` |
| `knowledge-linter`, `knowledge-indexer`, `knowledge-gardener`, `knowledge-migrator` | `knowledge-curator` bzw. `knowledge-ingestor` |
| `bug-feature-analyzer`, `effort-estimator`, `product-manager` | `requirements` bzw. `planner` |
| `agent-meta-scout` | `agent-meta-manager` |
| `export-manager` | kein Exportziel im Alltag |
| `devops-engineer`, `docker` | kein Dev-Stack, kein Container |
| `data-engineer`, `incident-responder`, `app-lifecycle-governor`, `dependency-auditor` | kein passender Anwendungsfall in diesem Repo |
| `se-component-requirements` | bereits inaktiv (`systems-engineering.enabled: false`) |
