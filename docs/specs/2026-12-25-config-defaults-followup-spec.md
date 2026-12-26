# Config-Defaults-Folgearbeiten (H-01, H-02, E-1 bis E-6) — Spec

> Status: APPROVED (2026-12-26) — nur Phase 1a und 1b; alle späteren Phasen bleiben Entwurf.
> Freigabe: Phase 1a (H-01, Task 1, O-3) am 2026-12-25; Phase 1b (O-1, O-2, O-11, O-12) am 2026-12-26.
> Datum: 2026-12-25 · Branch `fix/sync-user-file-protection` (Phase 1b; 1a ist gemergt)
> Quelle: `docs/analysis/2026-12-25-config-defaults-audit.md` (Befunde Abschnitt 2, Entscheidungen Abschnitt 7.3)
> Freigabe je Phase möglich; Phase 1 ist allein lieferbar.

## Problem / Ziel / Nicht-Ziele

### Problem

- **H-02:** Der Sync ersetzt gleichnamige eigene Agenten ohne Backup. Der Zweig für inaktive Skills in `skills.py` löscht `<agents_dir>/<role>.md` und `<skills_dir>/<skill>` ohne jede Besitzprüfung.
- **H-02 (Legacy-Cleanup, kritisch):** `sync_pipeline.py:_sync_stage_legacy_cleanup` löscht bei jedem Sync für jeden nicht aktiven Provider (auch nie konfigurierte) das Agents-Verzeichnis per `rmtree` und die Kontextdatei (`AGENTS.md`, `.github/copilot-instructions.md`) per `unlink`, ohne Besitzprüfung und ohne Backup. Symlinks innerhalb des Projekts werden aufgelöst (`io.py:safe_path`) und ihr Ziel gelöscht.
- **H-02 (Skill-Repos):** `skills.py:deinit_skill_repo` entfernt `external/<repo>` und `.git/modules/<repo>` samt lokalen Änderungen und ungepushten Commits.
- **H-01:** `hook_target()` prüft nicht, ob `project_root` die Git-Wurzel ist. Ein Unterprojekt installiert oder löscht den `pre-commit`-Hook des Eltern-Repos.
- **E-1 bis E-6:** Nutzerentscheidungen vom 2026-12-25 zu Defaults und wirkungslosen Optionen.

### Phasen

| Phase | Inhalt | Klasse | Spezifikationsstand |
|---|---|---|---|
| 1a | H-01 (eigener PR, unabhängig) | M | umgesetzt (O-3 entschieden) |
| 1b | H-02 Teil A inklusive Legacy-Cleanup | XL (mit Tests und Doku über 20 Dateien) | vollständig, APPROVED 2026-12-26 |
| 2 | H-02 Teil B | M bis L (ungeprüft) | nur Umriss, braucht eigene Detail-Spec |
| 3 | E-1, E-2, E-3, E-4, E-5 | zusammen XL, je PR S bis L | vollständig bis auf offene Fragen |
| 4 | E-6 | XL | nur `admin-ui.port`; Rest braucht eigene Specs |

### Nicht-Ziele

- Keine Umsetzung von E-7 bis E-14 und B-3.
- Kein Setup-Assistent-Umbau (M-06) und kein N-32 (`strict` ohne Orchestrator).
- Phase 1 führt keinen Backup-Schalter ein (E-5: der Schutz sitzt an der Schreibstelle).

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

### Phase 1

#### IC-1 `scripts/lib/generated_file_drift.py:backup_user_original`

Ersetzt `commands._backup_project_owned_command` (verschoben, nicht dupliziert).

```python
def backup_user_original(
    target_path: Path, rel_out: str, log: SyncLog, dry_run: bool, *, label: str
) -> bool:
```

- `label` ist das Log-Präfix (`"agents"`, `"commands"`, `"skills"`).
- Name der Sicherung: `<datei>.user-backup-<YYYYmmdd-HHMMSS>`, byte-genau.
- Kollisionslogik (Sekunden weiterzählen, identische Sicherung akzeptieren) bleibt wie bisher.
- `True`: Sicherung geschrieben oder (bei `dry_run`) nur angekündigt per `log.warning`.
- `False`: Datei unlesbar, Schreiben der Sicherung fehlgeschlagen oder kein freier Name. Es wird gewarnt und **keine** fremde Sicherung überschrieben.
- Wirft nicht. Arbeitet nur auf Bytes (keine Dekodierung).

#### IC-2 Aufbewahrung

- `.user-backup-*` passt bewusst nicht auf `_SYNC_BACKUP_PATTERN` und wird deshalb weder nach Alter (30 Tage) noch nach Anzahl gelöscht. Die Prune-Funktionen bleiben unverändert.
- `scripts/lib/gitignore.py` (Liste bei `"*.sync-backup-*"`): zusätzlich `"*.user-backup-*"`.
- Gemeinsames Prädikat `generated_file_drift.py:is_backup_name(name: str) -> bool` (ersetzt `_is_sync_backup_name`, wahr für beide Suffixe). Alle Leser nutzen es:
  - `external_tools_drift.py` (vier Aufrufe), `generated_file_drift.py` (Managed-File-Iteratoren),
  - `artifact_status.py:_legacy_inventory`, `artifact_locations.py:artifact_file_stats` (heute `BACKUP_MARKER`),
  - `sync_pipeline.py` bei Zeile 658 und 865, `measure_coverage.py:_BACKUP_MARK`.
- Die Prune-Auswahl braucht zusätzlich einen parsebaren `.sync-backup-<ts>`-Suffix; das breitere Prädikat macht `.user-backup-*` also nicht löschbar.
- `doctor.py:_iter_sync_backups` bleibt bewusst bei `.sync-backup-`: Die Prüfung mahnt die Aufbewahrungsregel an, die für `.user-backup-*` nicht gilt. Die übrigen Leser in `doctor.py` filtern auf `*.md` und sehen keine Sicherungen.

#### IC-15 `scripts/lib/sync_pipeline.py:_sync_stage_legacy_cleanup` (zuerst umsetzen)

Signatur unverändert. Für jeden nicht aktiven Provider, nach der bestehenden Containment-Prüfung (`safe_delete_path`, wirft weiter `ValueError`) und `rollback_runtime_gate`:

- **Symlinks:** Ist `agents_dir`, `prov_dir` oder eine Elternkomponente unterhalb von `project_root` ein Symlink, wird nichts gelöscht; `log.warning`. Die Prüfung läuft mit `is_symlink()` je Komponente auf dem **unaufgelösten** Pfad (`project_root / a_dir`), nicht auf dem Ergebnis von `safe_delete_path`/`safe_path` (beide lösen auf). Symlinks innerhalb der Verzeichnisse werden weder verfolgt noch gelöscht.
- **Agent-Dateien:** Löschkandidaten sind nur reguläre Dateien direkt in `agents_dir`, für die `_agent_has_provenance` wahr ist und `is_backup_name` falsch. Löschen über `rule_index.cleanup_stale_managed_files(..., backup=True)` (Muster `cleanup_retired_managed_dir`; `.sync-backup-<ts>`, bei fehlgeschlagener Sicherung bleibt die Datei). `.agent-meta-managed` wird nur entfernt, wenn mindestens diese Prüfung lief und kein indizierter Name mehr ohne Sicherung offen ist.
- **Kontextdateien:** werden **nur nach Bestätigung** gelöscht (IC-17, O-11). Kandidat ist jede vorhandene Kontextdatei eines nicht aktiven Providers, die kein aktiver Provider nutzt, mit oder ohne Managed-Marker. Jeder Pfad wird pro Lauf höchstens einmal behandelt (`opencode` und `gemini` teilen `AGENTS.md`). Ablauf je Datei:
  1. Ist die Datei oder eine Elternkomponente unterhalb von `project_root` ein Symlink (Prüfung wie oben auf dem unaufgelösten Pfad): behalten, `log.warning`, keine Frage, auch nicht mit `--force-user-files` (sonst würde das Linkziel gelöscht, z. B. `CLAUDE.md`).
  2. `confirm_destructive("<pfad> (Provider nicht aktiv) löschen?", ...)`. `False`: behalten, `log.warning` mit Pfad und `FORCE_USER_FILES_NOTICE` (IC-17).
  3. `backup_user_original(..., label="context")`. Schlägt die Sicherung fehl: Mit `--force-user-files` bleibt die Datei, mit `log.warning` (das Flag löscht Kontextdateien **nur nach erfolgreicher Sicherung**). Ohne Flag zweite Frage `confirm_destructive("<pfad> ohne Sicherung löschen?", ...)`; `False`: behalten.
  4. `log.action("DELETE", ...)` und `unlink` (bei `dry_run` kein `unlink`). Ohne Zustimmung wird **keine** Aktion protokolliert, damit `--check` eine behaltene Datei nicht als Drift wertet.
- **Verzeichnisse:** `agents_dir` und `prov_dir` nur per `rmdir`, von unten nach oben (`os.walk(topdown=False, followlinks=False)`), nur wenn leer. Kein `rmtree`.
- Ein `agents_dir`, das auch ein aktiver Provider nutzt, wird übersprungen.
- `dry_run`: gleiche Entscheidungen und Meldungen, keine Änderung.

#### IC-16 `scripts/lib/skills.py:deinit_skill_repo`

Neu nur das Keyword-Argument `pinned_commit: str = ""`; beide Aufrufer in `sync_external_skills_for_provider` übergeben den **effektiven** Pin des Repos, wie ihn `active_repos` bildet: Projekt-Override `external-skills.<skill>.pinned_commit`, sonst Registry-Pin `repos.<repo>.pinned_commit` (teilen sich mehrere Skills ein Repo, gilt der letzte Override in Registry-Reihenfolge; `awesome-claude-code` hat wie heute nur den Registry-Pin). Ein Pin, der `_PIN_RE` nicht voll erfüllt, wird nicht an Git übergeben. Die Prüfung liegt in **einem** Helfer in `skills.py`, den `deinit_skill_repo` und `ensure_skill_repo` nutzen, und läuft vor jeder Änderung. Ein Checkout ist nur prüfbar, wenn `target_dir/.git` existiert (ohne diese Bedingung würde Git das umgebende Repo befragen). Existiert `.git/modules/<local_path>`, aber kein prüfbarer Checkout (geleertes Verzeichnis, `git submodule deinit`, fehlendes `target_dir` im `ensure_skill_repo`-Zweig), wird nichts entfernt und `log.warning` mit beiden Pfaden ausgegeben: Das Modulverzeichnis kann ungepushte Commits und Stashes enthalten. Bei einem Checkout müssen `git status --porcelain --ignored --untracked-files=all`, `git stash list` und `git rev-list HEAD --branches --not --remotes` erfolgreich und leer sein. Ist der Pin im Checkout vorhanden (`git cat-file -e <pin>^{commit}`), steht er mit hinter `--not`: Ein nach `fetch origin <sha>` detached ausgecheckter Pin liegt auf keinem Remote-Ref und ist trotzdem nicht ungepusht. Sonst (auch bei Fehlern) nichts entfernen und `log.warning` mit Pfad. Ein Verzeichnis ohne `.git`, das nicht leer ist, bleibt ebenfalls. Kein Backup, kein Schalter.

**`ensure_skill_repo`** (Retry bei "is found locally"/"already exists", `skills.py` ca. Zeile 371-384): Derselbe Helfer läuft **vor** `git submodule deinit -f`, `git rm --cached`, `--remove-section` und beiden `rmtree`. Schlägt er fehl: keine Bereinigung, kein Retry, `log.warning` mit Pfaden (ohne `rm -rf`-Vorschlag), `return`. Ohne `target_dir`-Inhalt und ohne Modulverzeichnis läuft der Retry wie bisher.

#### IC-3 `scripts/lib/agent_sync.py:_write_agent_file`

Signatur unverändert. Neue Regel vor dem Schreiben:

- Bedingung: `target_path` existiert und `target_path.read_bytes() != content.encode("utf-8")`.
- **Eigene Datei** ist ausschließlich, was `_agent_has_provenance(target_path, text)` erfüllt. Der Index ist **kein** Besitznachweis (eine nachträglich ersetzte Datei steht weiter darin).
- Nicht als UTF-8 dekodierbar oder unlesbar: gilt als fremd.
- Fremde Datei: `backup_user_original(..., label="agents")`, danach überschreiben.
- Liefert das Backup `False`: `confirm_destructive("<pfad> ohne Sicherung überschreiben?", ...)` (IC-17). `True`: schreiben, erst **nach** erfolgreichem Schreiben `log.warning` "ohne Sicherung überschrieben". Ein Verzeichnis als Ziel bleibt ohne Frage stehen. `False`: **nicht** schreiben, `log.warning` mit `FORCE_USER_FILES_NOTICE` (IC-17), Datei bleibt stehen. Da der Index nicht zählt, versucht der nächste Sync erneut zu sichern; ungesichert wird nur mit ausdrücklicher Zustimmung überschrieben. Bei `dry_run` liefert IC-1 nur für eine unlesbare Datei (oder ohne freien Sicherungsnamen) `False`: Ohne Flag meldet IC-17 dann "would ask" und die Datei gilt als behalten, mit `--force-user-files` wird das Schreiben nur angekündigt.
- `io.py:write_checked(..., tolerate_unreadable=True)` behandelt bei `OSError` und `UnicodeDecodeError` das Ziel als geändert. Nur die Agenten- und Command-Schreibpfade setzen das; `is_unchanged` und alle übrigen Aufrufer werfen wie bisher, damit nichts ungesichert überschrieben wird.

Eine Datei **mit** Provenienz wird ohne zusätzliche Sicherung überschrieben, auch wenn sie von Hand geändert wurde (O-12 = nein); `_write_agent_file` liest keinen Hash-Stand.

**Stale-Cleanup** (`agent_sync.py:plan_agent_cleanup`): Ein Kandidat wird nur entfernt, wenn er zusätzlich Provenienz trägt; das gilt auch für indizierte Namen. `plan_agent_cleanup` bleibt rein (kein Log) und liefert markerlose Dateien nicht; `_cleanup_stale_agents` meldet jede indizierte, nicht erwartete, markerlose Datei mit `log.warning`. Weil der Index danach ohne sie neu geschrieben wird, kommt die Meldung einmal. `--cleanup-preview` führt sie als `foreign` (`legacy_unmarked: true`); `sync.py` bleibt unverändert. Das **ersetzt AC-21/F-07 ("index-list case") aus `docs/specs/2026-09-13-stale-role-cleanup-design.md`**, wonach eine indizierte markerlose Datei gesichert und gelöscht wird; jene Spec wird nicht geändert. Damit ist der Indexeintrag einer behaltenen oder nie geschriebenen Datei ungefährlich, auch im Hash-Stand (eine spätere Handänderung wird nur gemeldet und gesichert, nie gelöscht).

**Markerpflicht:** Ein Test rendert für jeden Provider aus `config/ai-providers.yaml` mindestens eine Rolle und belegt `_agent_has_provenance`. Fehlt der Marker bei einem Ausgabeformat, ist die Folge nur Lärm (Sicherung bei jeder Änderung, stale Dateien bleiben), kein Verlust; dann Marker ergänzen.

**Commands** (`commands.py`) folgen derselben Fehlerregel: IC-1 mit `label="commands"` (Sicherung `.user-backup-`, O-1); bei `False` entscheidet `confirm_destructive` (IC-17). Ohne Zustimmung **nicht** schreiben und den Namen **nicht** in `now_managed` aufnehmen (sonst überschreibt der nächste Lauf ungesichert); mit Zustimmung schreiben und aufnehmen. Die Besitzregel bleibt der Commands-Index.

#### IC-17 `scripts/lib/generated_file_drift.py:confirm_destructive` und `--force-user-files`

Auslegung der Nutzerantworten zu O-2 und O-11 (2026-12-26). Flag-Name, Standardantwort und Frage-Häufigkeit sind Auslegung, nicht Wortlaut des Nutzers.

```python
def confirm_destructive(question: str, log: SyncLog, dry_run: bool) -> bool:
```

Entscheidung in dieser Reihenfolge:

| Fall | Ergebnis |
|---|---|
| `log.force_user_files` ist wahr (auch bei `dry_run`) | `True`, keine Frage |
| `dry_run` (auch `--check`) | `False`, keine Frage; `log.warning` "would ask: <question>" |
| `sys.stdin` oder `sys.stderr` ist `None`, geschlossen oder `isatty()` falsch | `False` (behalten) |
| interaktiv | Frage plus `[j/N] ` auf `stderr` (mit `flush`), Antwort per `input()`; `True` nur bei `j`, `ja`, `y`, `yes` (getrimmt, ohne Groß/Klein) |

- Leere Eingabe, jede andere Eingabe, `EOFError` und `KeyboardInterrupt`: `False`. Der Sync läuft weiter. Wirft nicht.
- Gefragt wird **je Datei**; keine "alle"-Antwort, die Antwort wird nicht gespeichert. Für Sammelzustimmung dient das Flag.
- Die TTY-Prüfung liegt in `generated_file_drift.py:_is_interactive() -> bool`. Ein autouse-Fixture `_no_interactive_prompts` in `tests/conftest.py` patcht sie auf `False`, damit kein Testlauf (auch `pytest -s`) fragt; die IC-17-Tests überschreiben das Fixture.
- `generated_file_drift.py:FORCE_USER_FILES_NOTICE: str`, ein Wortlaut für `--help` und jede Behalten-Warnung: `"--force-user-files is only for explicit user approval; agents must ask the user first. Prefer running sync in a terminal and answering the prompt."`
- `scripts/lib/log.py:SyncLog.__init__` setzt `self.force_user_files: bool = False`.
- `scripts/sync.py`: `parser.add_argument("--force-user-files", action="store_true", help=...)` (der Hilfetext enthält `FORCE_USER_FILES_NOTICE`); nach `log = SyncLog()` gilt `log.force_user_files = args.force_user_files`. Das ist die **einzige** Stelle, die den Wert setzt.
- Kein Config-Schlüssel, keine Umgebungsvariable, kein Default. Agenten-Templates, Hooks, Commands, Rules und `scripts/admin-server.py` übergeben das Flag nie.
- Das bestehende `--force` (`--update-ext`, `--restore`) bleibt unverändert und wirkt hier nicht.
- Wiederverwendung: Ein Ja/Nein-Helfer existiert nicht. `setup.py:_ask` liefert ohne TTY den Default und beendet bei Abbruch den Prozess, ist also ungeeignet; übernommen wird nur das Muster `isatty` plus `EOFError`/`KeyboardInterrupt`.
- Geltungsbereich des Flags: nur die Sicherungsfehler-Fälle (IC-3, Commands) und die Kontextdateien (IC-15; dort ersetzt es nur die erste Frage, gelöscht wird nur nach erfolgreicher Sicherung). Skills (IC-4), Agent-Dateien beim Legacy- und Stale-Cleanup und Skill-Repos (IC-16) behalten unabhängig vom Flag.

Aufrufpfade:

- **Admin-UI und Fleet-`trigger-sync`:** `SyncExecutor` startet `sync.py` mit `stdin=DEVNULL` und ohne das Flag; es wird nie gefragt, Dateien bleiben, die Warnung steht in der Ausgabe.
- **Cleanup:** Ein Flag `--cleanup` hat `sync.py` nicht. `--cleanup-preview` schreibt und fragt nicht.
- **`--deactivate-providers`:** `deactivation.py:remove_provider_dir` löscht nur den Provider-Ordner und gehört zu Phase 2; unverändert.

#### IC-4 `scripts/lib/skills.py:sync_external_skills_for_provider`, Zweig `not _skill_is_active`

Gelöscht werden nur einzelne Dateien, nie ein Baum:

| Artefakt | Löschen nur wenn | Sonst |
|---|---|---|
| `<agents_dir>/<role>.md` | `_agent_provenance_is_external_skill` wahr (wie `plan_agent_cleanup`, kein Hash-Vergleich); Löschen über `cleanup_stale_managed_files(..., backup=True)` | behalten; `log.warning` |
| `<skills_dir>/<skill>/<entry>` und jede Datei aus `additional_files` der Registry | `skill_name` im Skills-Index (vor dem Neuschreiben gelesen) **und** Hash gleich dem Hash-Stand **und** `backup_user_original(..., label="skills")` liefert `True` | behalten; `log.warning` |
| Ordner `<skills_dir>/<skill>/` und Unterordner | leer (`rmdir`) | behalten |

- Hash-Stand: `.meta-config/generated-file-hashes.json` (`generated_file_drift._load_hashes`, `content_hash`). Ohne Eintrag: behalten.
- **Index plus Hash beweisen keinen Besitz:** Heute indiziert `skills.py` den Skill vor den Repo- und Entry-Prüfungen; die Hash-Erfassung am Sync-Ende speichert dann auch eine Nutzerdatei. Solche Altstände existieren. Deshalb wird jede Entry- und Zusatzdatei vor dem Löschen als `.user-backup-<ts>` gesichert (nicht prunbar, weil sie ein Original sein kann); schlägt die Sicherung fehl, bleibt die Datei. Folge: Der Skill-Ordner bleibt mit den Sicherungen stehen.
- Der Wrapper trägt Provenienz, ist also generiert (ggf. von Hand geändert); seine `.sync-backup-<ts>` ist prunbar wie beim Stale-Cleanup.
- Zusätzliche eigene Dateien im Ordner werden nie angefasst. Symlinks werden weder verfolgt noch gelöscht; geprüft wird mit `is_symlink()` je Komponente unterhalb von `project_root` auf dem **unaufgelösten** Pfad (`agents_dir / f"{role}.md"`, `skills_dir / skill_name / <entry>`), weil `safe_path` Links auflöst.
- **Warnfälle:** Wrapper: die Datei existiert und ist ein Symlink oder trägt keine Provenienz (`_agent_has_provenance` falsch; unlesbar zählt dazu). Trägt sie Provenienz ohne `0-external/`-Ursprung (z. B. Skill-`role` gleich aktiver Rolle), bleibt sie ohne Warnung. Skill-Ordner: eine Warnung je Ordner, wenn mindestens ein Eintrag behalten wird, der keine Sicherung ist (`is_backup_name` falsch). Ein Ordner, der nur Sicherungen enthält, warnt nicht.
- Der Skills-Index allein beweist den Ordnerinhalt nicht und der Agents-Index nicht den Wrapper.
- **Index nur nach echtem Schreiben:** Neuer Skills-Index (im Namensraum der Registry) = {aktive Skills, für die der Entry-`write_checked` in diesem Lauf erreicht wurde, unabhängig vom Rückgabewert} ∪ {aktive, übersprungene Skills (Repo fehlt, Entry fehlt, unsicherer Pfad), die vorher im Index standen}. Inaktive Skills stehen nie darin. Einträge außerhalb der Registry bleiben (Merge über `universe` wie heute).
- Wrapper eines aktiven Skills ohne Repo wird nicht geschrieben; ein gleichnamiges eigenes `<role>.md` ist durch die Provenienzregel des Stale-Cleanups (IC-3) geschützt.
- Der `dry_run`-Zweig (`record_pending_removal`) folgt exakt derselben Entscheidung und warnt ebenso.
- Die Warnung erscheint nur, wenn etwas tatsächlich existiert.

#### IC-5 `scripts/lib/secret_scan.py:hook_target`

Signatur unverändert: `hook_target(project_root: Optional[Path]) -> Optional[Path]`.

Neu: `secret_scan.py:repo_scope(project_root) -> str` mit genau einem Ergebnis:

| Wert | Bedingung |
|---|---|
| `no-repo` | Git fehlt oder schlägt fehl (auch bare Repo) |
| `nested` | `resolve(toplevel) != resolve(project_root)` |
| `shared-hooks` | aufgelöstes Hook-Verzeichnis liegt weder unter dem Toplevel noch unter `--git-common-dir` (z. B. globales `core.hooksPath`) |
| `root` | sonst; Linked Worktrees, Submodule und ein `core.hooksPath` innerhalb des Repos (`.husky`) gehören dazu |

- Ein Aufruf `git rev-parse --show-toplevel --git-common-dir --git-path hooks`.
- `_git` entfernt `GIT_DIR`, `GIT_WORK_TREE` und `GIT_COMMON_DIR` aus der Umgebung des Aufrufs.
- `hook_target` liefert nur bei `root` einen Pfad. Folge ohne weiteren Code: `hook_state` meldet `no-repo`, `install_commit_hook` liefert `skipped` und installiert oder entfernt nichts.
- **Bereits verwaiste Eltern-Hooks** (früher von einem Unterprojekt installiert) entfernt kein Sync des Unterprojekts mehr. Die CHANGELOG-Zeile nennt den Ausweg: im Eltern-Repo die Datei `<hooks>/pre-commit` mit Zeile `# agent-meta:secret-scan` löschen.
- Dasselbe gilt für Hooks, die früher in ein externes `core.hooksPath` (außerhalb des Repos) installiert wurden: Sie werden weder aktualisiert noch entfernt. Die CHANGELOG-Zeile nennt auch diesen Fall (`<core.hooksPath>/pre-commit` mit derselben Markerzeile von Hand löschen).

**Prompt-Text:** `config.py:build_variables` setzt bei Modus `commit` und `repo_scope(project_root)` in `nested`/`shared-hooks`/`no-repo` den `secret_scan_mode` in `_AUTO_COMMIT_RESOLVED` auf `manual` und rendert `AUTO_COMMIT_BLOCK` neu, damit kein Agent einen Hook behauptet, den es nicht gibt. Ohne `project_root` unverändert.

#### IC-6 `scripts/lib/sync_pipeline.py:_sync_stage_secret_scan_hook`

Bei `mode == "commit"` und `action == "skipped"`:

```
nested:       log.warning("secret-scan: no pre-commit hook installed: project root is not the root of a Git repository; run `python3 scripts/sync.py --scan-staged` manually or configure the scan in the parent repository")
shared-hooks: log.warning("secret-scan: no pre-commit hook installed: core.hooksPath points outside this repository; add `python3 scripts/sync.py --scan-staged` to that hook manually")
```

Bei `no-repo` und bei `manual`/`off` bleibt `skipped` still.

#### IC-7 `scripts/lib/secret_scan.py:secret_scan_warnings` (O-3 = ja)

Bei Modus `commit` eine Warnung, wenn `repo_scope` `nested` oder `shared-hooks` liefert. Bei `no-repo` bleibt es still wie heute. Die Prüfung steht vor `hook_state`.

#### IC-8 `tests/test_artifact_locations_scenario.py`

Testprojekte liegen unter `tmp_path` statt `.tmp/scenario-artifacts-1186`.

### Phase 2 (Umriss, nicht freigabefähig)

Dieselbe Regel "fremd = sichern oder behalten" für:

- Hook-Sync (verwaltete `hooks/*`),
- Release-Gates,
- Skill-Channel (`scripts/lib/skill_channel.py`),
- **aktive** externe Skills (`skills.py`, Schreiben von Wrapper, `SKILL.md`, `additional_files`),
- `skills.py:ensure_skill_repo` (Konfliktpfad: `deinit -f`, `rmtree` von Ziel und `.git/modules/<repo>`),
- Snippets (`context.py:sync_snippets_for_provider`, Schreiben und Stale-Löschen),
- Continue-Rollen-Prompts (`context.py:sync_prompts_for_continue`),
- `deactivation.py:remove_provider_dir` (`rmtree` des Provider-Ordners, Zeile 300).

Die Liste ist nicht vollständig geprüft; die Detail-Spec beginnt mit einer Inventur aller `rmtree`/`unlink`/`write_text`-Stellen in `scripts/lib`. Signaturen folgen dort.

### Phase 3

#### IC-9 E-1: `scripts/lib/roles.py:_evaluate_config_predicate`

- `kind == "roles_membership"` und `config.get("roles") is None` → `True` (kein Schlüssel oder `null` = alle Rollen).
- `roles: []` und jede explizite Liste verhalten sich wie bisher.
- Damit sind `validator`, `junior-developer`, `senior-developer`, `principal-developer` ohne `roles` aktiv.
- `config_flag`-Gruppen (`se-*`, `knowledge-*`) bleiben an ihre Schalter gebunden (siehe O-4).
- DoD: `dod.py` löst ohne Angabe bereits `full` auf. Anzugleichen ist nur der eingebaute Rückfall in `dod.py:resolve_dod` (`ai-security-review`, `prompt-governance`, `lifecycle-ownership` = an, wie in `config/dod-presets.yaml`).

#### IC-10 E-2: Default `advisory`

- `scripts/lib/variables.py:_ORCH_STRICT_DEFAULT = False` → ohne `mode` und ohne Legacy-Schlüssel löst `_resolve_orch_mode` zu `advisory` auf.
- `scripts/lib/config.py` (`ORCHESTRATOR_STRICT`): `orch_config.get("strict", False)`.
- `scripts/lib/consistency/orchestrator_strict.py`: Grace-Mechanik entfernen (`_STRICT_DEFAULT_GRACE_UNTIL`, `_STRICT_DEFAULT_NOTICE`, `strict_default_grace_active`, `strict_default_notice`, `_strict_is_default_derived`); Aufrufer in `sync_pipeline.py` mitentfernen. `_resolve_effective_strict` behält seine Signatur.
- `config/project-config.schema.json`, `orchestrator.mode`: `"default": "advisory"`.
- Hook: `hooks/1-generic/lib/hook_guard_policy.py:_strict` liefert ohne Angabe bereits `false`; keine Codeänderung, aber Paritätstest.
- Regeltext: `rules/1-generic/use-orchestrator.md` rendert über `ORCH_MODE_ADVISORY`; keine Textänderung nötig, Rendering wird per Test belegt.
- Explizites `mode: strict` und `strict: true` bleiben strikt.

#### IC-11 E-3: `agents/1-generic/meta-feedback.md`

- Vor `gh issue create`: Projektname, interne Pfade, URLs, Hostnamen, Personen und Geheimnisse entfernen oder generalisieren.
- Titel, Labels und Body vollständig zeigen; Anlegen nur nach ausdrücklicher Bestätigung des Nutzers.
- Ohne Bestätigung (auch headless): Entwurf zurückgeben, `STATUS: partial`, nichts anlegen.
- Template-Version anheben. Durchsetzung ist Prompt-Text, keine technische Sperre.

#### IC-12 E-4: Sprach-Default Englisch

- `scripts/lib/config.py` Defaults: `COMMUNICATION_LANGUAGE`, `USER_INPUT_LANGUAGE`, `INTERNAL_DOCS_LANGUAGE` = `"Englisch"` (Schreibweise wie `DOCS_LANGUAGE`).
- `scripts/lib/delegation_table.py:_LANGUAGE_ALIASES` um `"englisch": "english"` ergänzen. Ohne den Alias findet `"Englisch"` die Variante `"English"` nicht und fällt auf die erste (deutsche) zurück.
- Explizit gesetzte Variablen bleiben unverändert (dieses Projekt ist nicht betroffen).

#### IC-13 E-5: Backup vor dem Sync

- **Voraussetzung:** O-10 ist umgesetzt. `backup.py:create_backup` nimmt die vorhandenen Kontextdateien aller bekannten Provider (`resolve_context_filename`) in `extra_files` auf; `restore_backup` stellt sie wieder her (im Task belegen).
- Ort: `scripts/lib/cli_commands.py:_handle_sync`, **vor** `_sync_stage_config_and_presets`. Dort schreibt bereits `fill_defaults` in `project.yaml`, danach folgen `tmp_sink` (löscht), `model_library`, `claude_base` (Rollback von Kontext-Adaptern), `contexts` und `legacy_cleanup`. `provider_config` und die aktiven Provider werden dafür lesend aus `ctx.config` aufgelöst (`load_providers_config`, `resolve_providers`). Im Task belegen, dass vor `_handle_sync` nichts Projektdateien schreibt.
- Bedingung: `backup.enabled` (Default `true`) **und** `backup.auto-backup-before-sync` (Default `false`) sind wahr.
- Aufruf: `create_backup(project_root, <aktive Provider>, provider_config, config, log, label="auto-before-sync", dry_run=args.dry_run, source_version=<Framework-Version>)`.
- Nicht bei `--check` und `--validate`.
- Fehler (`TmpSinkError`, `OSError`): Sync bricht vor dem ersten Schreiben mit Exit ungleich 0 ab.
- `backup.enabled: false` schaltet nur das automatische Backup ab; `--backup` bleibt nutzbar (O-6).
- Die Admin-UI schreibt den Schlüssel bereits; keine UI-Änderung.

### Phase 4

#### IC-14 E-6 erster Schritt: `scripts/admin-server.py`, `--port`

- `--port` bekommt `default=None`; nach `parse_args` und nachdem `root` feststeht gilt `if args.port is None: args.port = _load_admin_ui_config(root)["port"]` (ein Ort, vor allen Verwendungen).
- Vorrang: CLI-Flag, dann `admin-ui.port`, dann `7420`.
- Ungültig ist: kein `int` (auch `bool`, Text wie `"abc"`) oder außerhalb 1 bis 65535. Folge: Warnung und `7420`, **nur für den Port**. Heute wirft `int(...)` innerhalb des gemeinsamen `try` und verwirft damit auch `token` und `bind-host`; die Portprüfung steht deshalb außerhalb dieses Fallbacks.

#### Übrige Optionen (ohne Vertrag)

`knowledge-engine.okf.*` und `operations.*` (N-05), `admin-ui.enabled`, `auto-sync-on-save`, `watch-config` (N-11), `viz.event_log`, `session_timeout_min`, `viz.mode`-Prüfung, `viz.enabled` (N-19), `outcome-caching.*`, `analysis.enabled`, `delegation.a2a_envelope`, `cascades`, `issue-conventions.enforcement.*`, `sync.create-boards`, `on_error`, `id-from` (N-24), `submodule-protection`, `skills-registry`, `agent-prompts` (M-03), `test-repo.enabled` (N-20). Für die meisten ist das gewollte Verhalten nirgends definiert; siehe O-7.

## Datenfluss

1. **Agent-Schreiben:** Template → Render → Ziel existiert und Bytes weichen ab? → Provenienz → fremd: `.user-backup-<ts>` → Schreiben (bei Sicherungsfehler nur mit Zustimmung nach IC-17, sonst bleibt die Datei) → Index neu.
2. **Inaktiver Skill:** Registry → inaktiv → Wrapper: Provenienz → `.sync-backup-<ts>` → löschen; Skill-Dateien: Index und Hash → `.user-backup-<ts>` → löschen oder behalten → leere Ordner entfernen.
3. **Entfernter Provider:** Agent-Dateien mit Marker → `.sync-backup-<ts>` → `unlink` → leere Ordner; Kontextdatei → Zustimmung (IC-17) → `.user-backup-<ts>` → `unlink`, sonst bleibt sie (bei Sicherungsfehler nur nach zweiter interaktiver Zustimmung, nie per Flag).
4. **Hook:** `project_root` → `repo_scope` → Hook-Aktion nur bei `root`.
5. **Auto-Backup:** Config → `create_backup` → Zip unter `backup.dir` → erst dann alle Stages.

## Acceptance Criteria (nummeriert, testbar)

### Phase 1

- **AC-1** (IC-3) Given eigene Datei `agents/developer.md` ohne Marker und ohne Indexeintrag, when Sync, then die Datei ist generiert, `developer.md.user-backup-<ts>` hält die alten Bytes, eine Warnung nennt beide.
- **AC-2** (IC-3) Given Datei mit Provenienz-Marker (auch von Hand geändert), when Sync, then keine `.user-backup-` und keine Sicherungswarnung. Given indizierte, aber vom Nutzer durch markerlosen Inhalt ersetzte Datei, then Sicherung.
- **AC-3** (IC-3) Given fremde Datei, when `--dry-run`, then Warnung mit Sicherungsnamen; keine Datei entsteht oder ändert sich.
- **AC-4** (IC-1, IC-3, IC-17) Given Schreiben der Sicherung schlägt fehl, kein TTY und kein `--force-user-files`, when zweimal gesynct wird, then die Originaldatei (Agent und Command) bleibt nach beiden Läufen byte-gleich und jeder Lauf warnt; auch nach Deaktivieren der Rolle wird sie nicht gelöscht.
- **AC-5** (IC-2) Given eine `.user-backup-*` mit 60 Tage altem Zeitstempel und vier Sicherungen derselben Quelle, when Prune, then alle bleiben; `.gitignore` enthält `*.user-backup-*`.
- **AC-6** (IC-4) Given inaktiver Skill, eigene markerlose Datei `<role>.md` sowie eigener Ordner `<skill>/` mit mindestens einer Datei, die keine Sicherung ist, when Sync, then beide bleiben, je eine Warnung. Given `<role>.md` ist die generierte Datei einer aktiven Rolle, then keine Warnung dazu.
- **AC-7** (IC-4) Given inaktiver Skill mit unverändertem generiertem Wrapper, Entry und `additional_files`, Skill im Index, when Sync, then diese Dateien sind entfernt, der Wrapper mit `.sync-backup-<ts>`, Entry und `additional_files` je mit `.user-backup-<ts>`; der Skill-Ordner bleibt wegen der Sicherungen (leere Unterordner sind entfernt).
- **AC-39** (IC-4) Given vorab angelegter Altstand (Skill im Index, Hash-Eintrag gleich einer eigenen `SKILL.md`) und inaktiver Skill, when Sync, then `SKILL.md.user-backup-<ts>` hält die Bytes. Given die Sicherung schlägt fehl, then `SKILL.md` bleibt byte-gleich und der Lauf warnt.
- **AC-23** (IC-4) Given AC-7 plus eigene Datei im Skill-Ordner, then sie und der Ordner bleiben.
- **AC-24** (IC-4) Given AC-7 mit von Hand geänderter `SKILL.md`, then die geänderten Bytes bleiben erhalten und der Lauf warnt.
- **AC-25** (IC-4, IC-3) Given aktiver Skill ohne Repo und eigene `<role>.md` sowie `<skill>/`, when Sync, dann Skill deaktivieren und erneut syncen, then beide sind byte-gleich vorhanden.
- **AC-8** (IC-4) Given AC-6, when `--dry-run`, then keine `pending removal` für fremde Artefakte.
- **AC-9** (IC-1) Given projekt-eigene Command-Datei, when Sync, then `.user-backup-<ts>` entsteht und die Command wird überschrieben.
- **AC-10** (IC-5) Given Unterprojekt ohne eigenes `.git` in einem Repo mit verwaltetem Hook, when `install_commit_hook` mit `commit`, `manual` oder `off`, then `skipped`, Eltern-Hook byte-gleich.
- **AC-11** (IC-5) Given Repo-Wurzel oder linked Worktree, when Installation, then Verhalten wie bisher (bestehende Tests grün).
- **AC-12** (IC-6) Given Unterprojekt und `mode: commit`, when Sync, then genau eine `secret-scan`-Warnung; bei `manual` keine.
- **AC-13** (IC-7) Given Unterprojekt und `mode: commit`, when `--validate`, then eine Warnung.
- **AC-14** (IC-8) Given installierter Hook im Repo, when das Szenario-Testmodul läuft, then der Hook bleibt byte-gleich.
- **AC-26** (IC-15) Given nie konfigurierter Provider mit eigenen Dateien in `agents_dir` und eigener Kontextdatei, when nicht interaktiver Sync ohne `--force-user-files`, then alles bleibt byte-gleich.
- **AC-27** (IC-15) Given ein nicht aktiver Provider, dessen `agents_dir` kein Symlink ist, von keinem aktiven Provider genutzt wird und reguläre Dateien mit primärem Marker (keine Sicherungsnamen) sowie markerlose Dateien enthält, when Sync, then nur die markierten sind entfernt, je mit `.sync-backup-*`; die markerlosen sind byte-gleich; das Verzeichnis bleibt. Given `agents_dir` ist leer oder enthält nur `.agent-meta-managed`, then es wird entfernt (`prov_dir` ebenso, falls dann leer). Ein zweiter Lauf ändert nichts.
- **AC-28** (IC-15, IC-17) Given entfernter Provider und `AGENTS.md` mit Nutzertext, kein TTY, kein Flag, when Sync, then die Datei bleibt byte-gleich, eine Warnung nennt sie und enthält `FORCE_USER_FILES_NOTICE`, und keine `DELETE`-Aktion wird protokolliert.
- **AC-29** (IC-15) Given `agents_dir` (bzw. eine Datei darin) ist ein Symlink auf ein Ziel im Projekt, then Link und Ziel bleiben, mit Warnung bei verlinktem Verzeichnis. Zeigt er nach außen, bleibt das Ziel unberührt (Verzeichnis: `ValueError` wie bisher; Datei: übersprungen).
- **AC-30** (IC-15) Given AC-27, when `--dry-run`, then dieselben Meldungen und keine Dateiänderung.
- **AC-31** (IC-16) Given inaktives Skill-Repo mit geänderter Datei, Stash oder ungepushtem Commit, when Sync, then Checkout und `.git/modules` bleiben, mit Warnung; ein sauberer Checkout wird wie bisher entfernt.
- **AC-40** (IC-16) Given sauberer Checkout, detached auf dem Registry-Pin, den kein Remote-Ref enthält, when Sync mit inaktivem Skill, then er wird entfernt.
- **AC-32** (IC-2) Given `.user-backup-*` in Agents- und Skills-Ordner, when Sync und `--status-artifacts`, then keine Injection-Drift-Warnung und keine Mitzählung.
- **AC-33** (IC-3) Given eigene Nicht-UTF-8-Datei `developer.md`, when Sync, then die Sicherung hält die Bytes, die Datei ist generiert, kein Abbruch.
- **AC-34** (IC-3) Für jeden konfigurierbaren Provider trägt die gerenderte Agent-Datei Provenienz.
- **AC-35** (IC-5) Given `core.hooksPath` außerhalb des Repos, when Sync mit `commit`, `manual` oder `off`, then `skipped` und das Verzeichnis bleibt unverändert; `.husky` im Repo funktioniert wie bisher. Gesetztes `GIT_DIR` ändert das Ergebnis nicht.
- **AC-36** (IC-5) Given Unterprojekt und `mode: commit`, then der gerenderte Auto-Commit-Text nennt den manuellen Scan und keinen Hook.
- **AC-41** entfällt (O-12 = nein).
- **AC-42** (IC-16) Given Projekt-Override `pinned_commit` abweichend vom Registry-Pin, sauberer Checkout detached auf dem Override-Pin ohne Remote-Ref, when Sync mit inaktivem Skill, then er wird entfernt.
- **AC-43** (IC-4) Given aktiver Skill ohne Repo, when Sync, then er steht genau dann im Skills-Index, wenn er vorher darin stand; ein Eintrag außerhalb der Registry bleibt.
- **AC-44** (IC-4) Given inaktiver Skill, bei dem `<role>.md` oder `<skill>/` ein Symlink auf ein Ziel im Projekt ist, when Sync, then Link und Ziel bleiben, mit Warnung.
- **AC-45** (IC-3) Given indizierte, nicht erwartete Agent-Datei ohne Marker, when Sync, then sie bleibt byte-gleich, eine Warnung nennt sie und `--cleanup-preview` führt sie als `foreign`, nicht als `stale`.
- **AC-46** (IC-17, IC-3) Given fehlgeschlagene Sicherung (Agent und Command) im Terminal, when Antwort `j` oder `yes`, then die Datei ist generiert, die Command steht im Index, eine Warnung nennt "ohne Sicherung". When Enter, `n`, EOF oder Ctrl-C, then byte-gleich und der Sync läuft zu Ende. Bei zwei betroffenen Dateien wird zweimal gefragt. Given `sys.stdin` bzw. `sys.stderr` ist `None` oder geschlossen, then `False`, keine Frage, keine Exception.
- **AC-47** (IC-17) Given fehlgeschlagene Sicherung und `--force-user-files`, mit oder ohne TTY, then ohne Frage überschrieben, mit Warnung. Gelingt die Sicherung, entsteht sie auch mit Flag.
- **AC-48** (IC-15, IC-17) Given Kontextdatei eines nicht aktiven Providers, when im Terminal bestätigt oder mit `--force-user-files`, then `.user-backup-<ts>` hält die Bytes und die Datei ist gelöscht.
- **AC-49** (IC-15, IC-17) Given wie AC-48, Sicherung schlägt fehl: when im Terminal erste Frage ja, zweite nein, then byte-gleich; zweite ja, then gelöscht; mit `--force-user-files` byte-gleich, ohne Frage, mit Warnung.
- **AC-50** (IC-17) Given `--dry-run` oder `--check`, mit und ohne Flag, im Terminal, then `input` wird nie aufgerufen und keine Datei ändert sich; ohne Flag entsteht durch eine Kontextdatei keine `DELETE`-Aktion, mit Flag wird sie angekündigt.
- **AC-51** (IC-15) Given zwei nicht aktive Provider mit gemeinsamer `AGENTS.md`, then höchstens eine Frage. Given ein aktiver Provider nutzt die Datei, then keine Frage und byte-gleich. Given die Datei ist ein Symlink, then Link und Ziel bleiben, auch mit Flag, mit Warnung.
- **AC-52** (IC-17) `force_user_files` ist ohne CLI-Flag `False`, unabhängig von Config und Umgebung; `--force` setzt es nicht. Ein Test belegt, dass `--force-user-files` in `agents/`, `hooks/`, `commands/`, `rules/` und `scripts/admin-server.py` nicht vorkommt, und dass `sync.py --help` sowie die Behalten-Warnungen (Agent, Command, Kontextdatei) den Wortlaut von `FORCE_USER_FILES_NOTICE` enthalten: nur mit ausdrücklicher Nutzerfreigabe, Agenten fragen vorher, Sync im Terminal empfohlen.
- **AC-53** (IC-16) Given inaktives Skill-Repo, `.git/modules/<local_path>` vorhanden und Checkout geleert oder per `git submodule deinit` entfernt (kein `target_dir/.git`), when Sync, then Verzeichnis und Modulverzeichnis bleiben, mit Warnung. Given Checkout mit nur ignorierter Datei, then er bleibt ebenfalls.
- **AC-54** (IC-16) Given `git submodule add` meldet "already exists" und das Modulverzeichnis enthält lokale Arbeit ohne prüfbaren Checkout, when `ensure_skill_repo`, then nichts wird entfernt, kein Retry, eine Warnung.

### Phase 2

Keine Kriterien bis zur Detail-Spec.

### Phase 3

- **AC-15** (IC-9) Given Config ohne `roles`, then `validator` und die drei Developer-Stufen sind aktiv; mit `roles: [developer]` nicht.
- **AC-16** (IC-9) Given Config ohne `dod-preset`, then aufgelöste DoD gleich `full`; mit fehlender Preset-Datei dieselben Werte für die drei genannten Schlüssel.
- **AC-17** (IC-10) Given Config ohne `orchestrator`, then Regeltext ist die Advisory-Fassung, der Hook-Leser liefert `false`, keine Grace-Warnung; mit `mode: strict` beides strikt.
- **AC-18** (IC-11) Der gerenderte `meta-feedback`-Agent enthält Anonymisierungsschritt und Bestätigungspflicht vor dem `gh issue create`-Block.
- **AC-19** (IC-12) Given Config ohne Sprachvariablen, then die drei Werte sind `Englisch` und Routing-Beispiele nutzen die `English`-Variante.
- **AC-20** (IC-13) Given beide Schalter wahr, when Sync, then vor der ersten Änderung liegt ein Archiv mit Label `auto-before-sync` in `backup.dir`; bei `auto-backup-before-sync: false` oder `enabled: false` keines.
- **AC-21** (IC-13) Given Backup schlägt fehl, then Exit ungleich 0 und keine Datei im Projekt geändert, auch nicht `project.yaml`.
- **AC-37** (IC-13) Given beide Schalter wahr, then das Archiv enthält die vorhandenen Kontextdateien und `--restore` stellt sie her.

### Phase 4

- **AC-22** (IC-14) Given `admin-ui.port: 7500`, when Start ohne `--port`, then Port 7500; mit `--port 7600` Port 7600.
- **AC-38** (IC-14) Given `admin-ui.port: abc` oder `70000` und ein `admin-ui.token`, then Warnung, Port 7420 und das Token gilt weiter.

## Offene Fragen + Risiken

### Offene Fragen

| ID | Frage | Empfehlung |
|---|---|---|
| O-1 | Sollen auch Command-Sicherungen von `.sync-backup-` auf `.user-backup-` wechseln (ändert bestehende Tests)? | **Entschieden 2026-12-26 (ja):** `.user-backup-`, nie geprunt. |
| O-2 | Backup schlägt fehl: Agent- und Command-Datei behalten? | **Entschieden 2026-12-26:** "Ja behalten, außer User enforced, dann überschrieben. Daher nachfragen!" Auslegung: IC-17. |
| O-11 | Kontextdateien nicht aktiver Provider nie löschen oder löschen? | **Entschieden 2026-12-26:** "Nachfragen". Auslegung: IC-15, IC-17. |
| O-3 | H-01: verschachtelte Projekte ganz überspringen oder nur das Entfernen verbieten? Soll `--validate` warnen? | **Entschieden 2026-12-25 (ja), umgesetzt:** ganz überspringen; `--validate` warnt (Umfang: IC-7). |
| O-4 | E-1 "alle Rollen": auch `se-*` und `knowledge-*` ohne Feature-Schalter? | Nein, Feature-Schalter bleiben. |
| O-5 | E-1 gegen E-14 (Kürzung auf rund 30) | E-1 gilt für den Framework-Default, E-14 für die `roles`-Liste dieses Projekts. Keine Rolle wird aus dem Framework entfernt. |
| O-6 | E-5: Wirkt `backup.enabled: false` auch auf manuelles `--backup`? | Nein, nur auf das automatische. |
| O-7 | E-6: Verhalten der übrigen Optionen ist nicht definiert. | Je Cluster (Knowledge, viz, admin-ui, issue-conventions, Pipeline/Delegation, UI-Schalter) eine eigene Spec; wo kein Verhalten benennbar ist, E-6 für diese Option erneut vorlegen. |
| O-8 | E-4 gegen Roadmap E-28 (Englisch nur Prompt-Sprache) | E-4 ist jünger und gilt für alle drei Defaults inklusive interner Doku. |
| O-9 | E-1: Soll der Setup-Assistent (`setup.py`, Default `standard`) mitziehen? | Ja, zusammen mit M-06, nicht in dieser Spec. |
| O-10 | E-5: Kontextdateien in der Projektwurzel (`CLAUDE.md`, `AGENTS.md`) sind nicht Teil von `create_backup`. | Ins Archiv aufnehmen; Voraussetzung für E-5 (IC-13). |
| O-12 | Ein von Hand geänderter generierter Agent behält den Marker; er wird nur durch die prunbare Drift-Sicherung geschützt. Akzeptieren oder zusätzlich `.user-backup-` schreiben, wenn der Hash-Eintrag fehlt oder abweicht? | **Entschieden 2026-12-26 (nein):** keine zusätzliche Sicherung. |

### ADR

| Entscheidung | Kontext | Konsequenz |
|---|---|---|
| D-1: eigener Suffix `.user-backup-` | `.sync-backup-*` wird nach 30 Tagen und über 3 Stück gelöscht | Originale bleiben ohne Sonderlogik im Prune; der Nutzer löscht sie selbst |
| D-2: Löschen nur mit Positivnachweis | Löschen ist nicht umkehrbar | Verwaiste eigene Artefakte können liegen bleiben; die Warnung nennt sie |
| D-3: Besitz von Agent-Dateien nur über Provenienz | Der Index überlebt das Ersetzen der Datei durch den Nutzer | Eine Regel für Schreiben, Stale-Cleanup und Legacy-Cleanup; sehr alte markerlose Dateien werden beim Überschreiben gesichert und nie automatisch gelöscht. Ersetzt AC-21/F-07 aus `docs/specs/2026-09-13-stale-role-cleanup-design.md` (dort nicht geändert) |
| D-4: `repo_scope` vor `hook_target` | Eine Stelle für Installieren, Entfernen, Status | Unterprojekte und geteilte Hook-Verzeichnisse bekommen keinen Hook und müssen den Scan selbst verdrahten |
| D-5: Kontextdateien nur nach Zustimmung löschen, vorher sichern | Nutzertext und Fremdwerkzeuge in derselben Datei; Nutzerentscheidung O-11 | Nicht interaktiv bleiben sie; interaktiv wird bei jedem Sync erneut gefragt |
| D-6: Ein CLI-Flag `--force-user-files`, kein Config/Env | Zerstörung nur durch ausdrückliche Handlung; `--force` ist schon anders belegt | Ein Flag deckt Überschreiben ohne Sicherung (O-2) und Löschen der Kontextdateien ohne Frage, letzteres nur nach erfolgreicher Sicherung |

### Risiken

- **Phase 1:** Generierte Dateien ohne Marker (sehr alte Stände) erhalten einmalig Sicherungen und bleiben beim Cleanup liegen.
- **Phase 1:** Ein vom Nutzer geänderter generierter Agent behält den Marker und wird ohne `.user-backup-` überschrieben; dafür bleibt nur die Drift-Erkennung, die bei `drift-detection.enabled: false`, fehlendem Hash-Stand (frischer Checkout) oder nicht indizierter Datei nicht greift (O-12, akzeptiert).
- **Phase 1:** Ein Harness mit Pseudo-Terminal gilt als interaktiv; dort könnte ein Agent die Frage beantworten oder das in der Warnung genannte Flag setzen. Der Schutz ist Konvention, keine Sperre; `FORCE_USER_FILES_NOTICE` mindert dieses Restrisiko, beseitigt es nicht.
- **Phase 1:** Ignorierte Dateien (z. B. `__pycache__`) halten ein inaktives Skill-Repo zurück, und ein verwaistes `.git/modules/<repo>` verhindert den automatischen Retry; beides muss der Nutzer von Hand bereinigen.
- **Phase 1:** Die Kontextdatei-Frage kommt bei jedem interaktiven Sync erneut, auch für selbst angelegte Dateien nie konfigurierter Provider.
- **Phase 1:** Bestehende Tests erwarten das alte Verhalten (`test_security_1592_containment.py::test_legacy_cleanup_legitimate_provider_still_removed`, ggf. Cleanup- und Command-Tests mit markerlosen Dateien); sie werden bewusst angepasst.
- **Phase 1:** `.sync-backup-*` in Ordnern entfernter Provider wird nicht sicher geprunt; das Verzeichnis bleibt dann stehen.
- **Phase 1:** `.user-backup-*` kann Geheimnisse enthalten; deshalb gitignored. Bei abgeschalteter `.gitignore`-Verwaltung fehlt der Eintrag.
- **Phase 1:** Die Szenario-Phase mit Containment-Scratch kann vom Ort unter `.tmp/` abhängen; beim Umzug prüfen.
- **E-2:** Projekte ohne `mode` verlieren den "CRITICAL GATE"-Text. Bestehende Golden-Dateien ändern sich.
- **E-1:** Projekte ohne `roles` erhalten mehr Agenten.
- **E-5:** `create_backup` begrenzt nur nach Anzahl (10); automatische Archive verdrängen manuelle. Große Provider-Ordner (Worktrees, Agent-Memory) verlängern jeden Sync.
- Nicht geprüft: Schreib- und Löschstellen der Phase 2.

## Trace-Anker: spec-id: SPEC-config-defaults-followup
