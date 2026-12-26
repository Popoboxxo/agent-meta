---
plan-id: config-defaults-followup
pipeline_stages:
  implement: 1
---
# Config-Defaults-Folgearbeiten Implementation Plan

**Spec:** docs/specs/2026-12-25-config-defaults-followup-spec.md

> Status: APPROVED (2026-12-26) — nur Phase 1a und 1b; alle späteren Phasen bleiben Entwurf.
> Freigabe: Phase 1a (Task 1, O-3) am 2026-12-25; Phase 1b (Tasks 2 bis 5, O-1, O-2, O-11, O-12) am 2026-12-26.
> Datum: 2026-12-25 · Branch `fix/sync-user-file-protection` (Phase 1b; 1a ist gemergt)
> **Trace-Anker:** `spec-id: SPEC-config-defaults-followup`
> Klasse: Phase 1a **M** · Phase 1b **XL** · Phase 2 offen · Phase 3 **XL** (5 PRs) · Phase 4 **XL**

**Goal:** Die in Phase 1 benannten Datenverlust-Pfade beim Sync schließen (Agent- und Command-Dateien, inaktive Skills, Legacy-Cleanup, Skill-Repos) und kein fremdes Anfassen des Git-Hooks, danach die Nutzerentscheidungen E-1 bis E-6. Aktive externe Skills, Hooks und Snippets bleiben bis Phase 2 ungeschützt.

**Architecture:** Besitzprüfung an der Schreib- und Löschstelle mit einer gemeinsamen Sicherungsfunktion; Toplevel-Vergleich in `hook_target`; Default-Änderungen jeweils an ihrer einen Auflösungsstelle.

**Tech Stack:** Python 3 (Stdlib, PyYAML), pytest, `scripts/sync.py --validate`, Markdown.

## Global Constraints

- Rot vor grün; ein Commit je Task; Conventional Commits, Englisch, erste Zeile höchstens 72 Zeichen.
- Keine neuen Dependencies, keine Provider-Namens-Verzweigungen.
- Module-Grenze 600 Zeilen nur für neue Module (E-13); hier entsteht keines.
- Tests legen Git-Repos nur unter `tmp_path` an.
- Phase 1 wird allein freigegeben und ausgeliefert; Phase 3 und 4 ändern sie nicht.
- Vor Änderungen an `config/` und `templates/` den Stand der parallel laufenden Arbeit prüfen.
- Testläufe, die den Szenario-Test enthalten, erst nach Task 1 starten (sonst wird der Hook gelöscht).

## File Structure

- Phase 1a: `scripts/lib/{secret_scan,sync_pipeline,config}.py`, zwei Testdateien, `CHANGELOG.md`.
- Phase 1b: `scripts/lib/{generated_file_drift,external_tools_drift,artifact_status,artifact_locations,measure_coverage,sync_pipeline,commands,agent_sync,skills,gitignore,io,log}.py`, `scripts/sync.py`, `tests/`, `docs/guides/features/{sync-concept,commands}.md`, `CHANGELOG.md`.
- Phase 3: `scripts/lib/{roles,dod,variables,config,delegation_table,cli_commands,backup}.py`, `scripts/lib/consistency/orchestrator_strict.py`, `config/project-config.schema.json`, `agents/1-generic/meta-feedback.md`.
- Phase 4: `scripts/admin-server.py`.

## Phase 1 — H-01 und H-02 Teil A

Reihenfolge 1a: Task 1 (eigener PR, sofort lieferbar, hängt an nichts aus 1b). Reihenfolge 1b: 2, 2b, 2a, 3, 4, 4a, 5.

### Task 1: Hook nur an der Repo-Wurzel (eigener PR)

**Files:**
- Modify: `scripts/lib/secret_scan.py`
- Modify: `scripts/lib/sync_pipeline.py`
- Modify: `tests/test_secret_scan_modes.py`
- Modify: `tests/test_artifact_locations_scenario.py`
- Modify: `scripts/lib/config.py`
- Modify: `CHANGELOG.md`

**Interfaces:** IC-5, IC-6, IC-7, IC-8 · AC-10 bis AC-14, AC-35, AC-36

**Agent:** developer · **Depends on:** none · O-3 entschieden (ja) · **Status: erledigt** (Commit `9a743188`)

- [x] Test (rot): Unterprojekt in `tmp_path`-Repo mit verwaltetem Hook, alle drei Modi liefern `skipped`, Hook byte-gleich; externes `core.hooksPath`; gesetztes `GIT_DIR`.
- [x] `repo_scope`, bereinigte Git-Umgebung, Warnungen nach IC-6 und IC-7, Prompt-Text in `build_variables`.
- [x] Szenario-Test auf `tmp_path`; andere Tests suchen, die Projekte innerhalb des Repos ohne eigenes `.git` syncen.
- [x] CHANGELOG mit Hinweis zu verwaisten Eltern-Hooks und verwaisten Hooks in externem `core.hooksPath`.
- [x] Commit `fix: manage pre-commit hook only at the git root`.

### Task 2: Sicherungsfunktion verschieben

**Files:**
- Modify: `scripts/lib/generated_file_drift.py`
- Modify: `scripts/lib/commands.py`
- Modify: `scripts/lib/gitignore.py`
- Modify: `scripts/lib/{external_tools_drift,artifact_status,artifact_locations,measure_coverage,sync_pipeline}.py`
- Modify: `scripts/lib/context.py` (nur Docstring von `_free_backup_stamp`: nennt `commands._backup_project_owned_command`)
- Modify: `tests/test_commands_hard_error.py`
- Modify: `tests/test_gitignore_platform_defaults.py`
- Modify: `tests/test_generated_file_drift.py` (Tests für Prune und Drift mit `.user-backup-*`)

**Interfaces:** IC-1, IC-2 · AC-5, AC-9, AC-32, AC-4 (Commands)

**Agent:** developer · **Depends on:** none · O-1 (ja), O-2 entschieden

- [ ] Test (rot): 60 Tage alte `.user-backup-*` übersteht den Prune; Command-Sicherung trägt den neuen Suffix; fehlgeschlagene Command-Sicherung über zwei Läufe; keine Injection-Drift-Warnung.
- [ ] `_backup_project_owned_command` als `backup_user_original(..., label)` verschieben, Rückgabe `bool`; keine fremde Sicherung überschreiben; Commands bei `False` nicht schreiben und nicht indizieren.
- [ ] `is_backup_name` einführen und alle Leser nach IC-2 umstellen, Gitignore-Zeile ergänzen, betroffene Gitignore-Tests nachziehen.
- [ ] Docstring-Verweis in `context.py` auf `backup_user_original` umstellen.
- [ ] Commit `fix: keep user original backups out of pruning`.

### Task 2b: Rückfrage und `--force-user-files` (vor Task 2a)

**Files:**
- Modify: `scripts/lib/generated_file_drift.py`
- Modify: `scripts/lib/log.py`
- Modify: `scripts/sync.py`
- Modify: `scripts/lib/commands.py`
- Create: `tests/test_confirm_destructive.py`
- Modify: `tests/test_commands_hard_error.py`
- Modify: `tests/conftest.py` (autouse-Fixture `_no_interactive_prompts`)

**Interfaces:** IC-17, Commands-Regel · AC-46, AC-47, AC-50, AC-52 (Commands-Anteil)

**Agent:** developer · **Depends on:** Task 2

- [ ] Test (rot): Tabelle aus IC-17 mit gepatchtem `isatty` und `input` (Flag, `dry_run`, kein TTY, `stdin`/`stderr` `None` oder geschlossen, `j`/`yes`, Enter, `n`, EOF, Ctrl-C), Testdatei überschreibt `_no_interactive_prompts`; Flag-Verdrahtung; `--force` setzt nichts; Command mit fehlgeschlagener Sicherung behalten oder überschrieben und indiziert.
- [ ] Test: `--force-user-files` kommt in `agents/`, `hooks/`, `commands/`, `rules/`, `scripts/admin-server.py` nicht vor.
- [ ] Test: `sync.py --help` und die Command-Behalten-Warnung enthalten den Wortlaut von `FORCE_USER_FILES_NOTICE` (AC-52).
- [ ] `FORCE_USER_FILES_NOTICE` (Wortlaut in IC-17), `_is_interactive`, autouse-Fixture in `tests/conftest.py`.
- [ ] `confirm_destructive`, `SyncLog.force_user_files`, Argument und Zuweisung in `sync.py`, Commands-Anschluss.
- [ ] Commit `feat: ask before destroying user files during sync`.

### Task 2a: Legacy-Cleanup nur mit Besitznachweis (vor Task 3)

**Files:**
- Modify: `scripts/lib/sync_pipeline.py`
- Create: `tests/test_legacy_cleanup_ownership.py`
- Modify: `tests/test_security_1592_containment.py`
- Modify: `tests/test_issue_1020_gate_rollback.py` (`test_legacy_cleanup_of_removed_provider_rolls_back_gate` erwartet, dass das Agents-Verzeichnis mit markerloser Datei verschwindet)

**Interfaces:** IC-15, IC-17 · AC-26 bis AC-30, AC-48 bis AC-51

**Agent:** senior-developer · **Depends on:** Task 2b · O-11 entschieden (nachfragen)

- [ ] Test (rot): nie konfigurierter Provider mit eigenen Dateien, entfernter Provider, `AGENTS.md` mit Nutzertext, beide Symlink-Richtungen, `dry_run`.
- [ ] Test (rot): Kontextdatei mit Zustimmung, Ablehnung, Flag, fehlgeschlagener Sicherung (zweite Frage), geteilte und verlinkte `AGENTS.md`, keine `DELETE`-Aktion ohne Zustimmung.
- [ ] `rmtree`/`unlink` nach IC-15 ersetzen. Die Literale `log.debug("provider-cleanup"` und `except OSError as e:` bleiben in `sync_pipeline.py` erhalten (`tests/test_exception_specificity.py` prüft sie).
- [ ] Mit Flag Kontextdatei nur nach erfolgreicher Sicherung löschen, sonst behalten und warnen; Behalten-Warnung mit `FORCE_USER_FILES_NOTICE`.
- [ ] Commit `fix: keep user files when cleaning up inactive providers`.

### Task 3: Agent-Dateien vor dem Überschreiben sichern

**Files:**
- Modify: `scripts/lib/agent_sync.py`
- Modify: `scripts/lib/io.py`
- Modify: `tests/test_agent_sync_helpers.py`
- Modify: `tests/test_cleanup_preview_cli.py`

**Interfaces:** IC-3, IC-17 · AC-1 bis AC-4, AC-33, AC-34, AC-45 bis AC-47

**Agent:** senior-developer · **Depends on:** Task 2a · O-2 entschieden, O-12 = nein

- [ ] Test (rot): fremd, indiziert aber markerlos, mit Marker, Nicht-UTF-8, `dry_run`, fehlgeschlagene Sicherung über zwei Läufe, ebenso mit Zustimmung und mit `--force-user-files`.
- [ ] Bei fehlgeschlagener Sicherung `confirm_destructive` nach IC-3 aufrufen; die Behalten-Warnung nutzt `FORCE_USER_FILES_NOTICE` aus Task 2b (kein eigener Wortlaut, per Test belegt).
- [ ] Markertest über alle Provider.
- [ ] Besitzregel in `_write_agent_file` und `plan_agent_cleanup` (bleibt rein); Warnung für indizierte markerlose Dateien in `_cleanup_stale_agents`; `is_unchanged` tolerant.
- [ ] Cleanup-Tests nachziehen: `test_index_listed_phantom_deleted_with_restorable_backup` kehrt sich um (D-3 ersetzt AC-21/F-07), markerlose Fixtures bekommen Marker, wo sie als stale gelten sollen; Preview führt markerlose Dateien als `foreign`.
- [ ] Ein Ende-zu-Ende-Sync auf `tmp_path` mit vorab angelegter eigener `developer.md`, zweiter Lauf ohne neue Sicherung.
- [ ] Commit `fix: back up user agents before first overwrite`.

### Task 4: Inaktive Skills löschen nur Eigenes

**Files:**
- Modify: `scripts/lib/skills.py`
- Create: `tests/test_inactive_skill_ownership.py`
- Modify: `tests/test_rebaseline_measure_coverage.py`

**Interfaces:** IC-4 · AC-6 bis AC-8, AC-23 bis AC-25, AC-39, AC-43, AC-44

**Agent:** senior-developer · **Depends on:** Task 3 (gleiches Testmuster; nutzt `backup_user_original` aus Task 2)

- [ ] Test (rot): eigene Datei und eigener Ordner bleiben; unveränderte generierte werden mit Sicherung entfernt, Ordner bleibt wegen der Sicherungen; Zusatzdatei; geänderte `SKILL.md`; vorab angelegter Altstand aus Index und Hash; fehlgeschlagene Sicherung; aktiver Skill ohne Repo; `dry_run` gleich; Skill-`role` gleich aktiver Rolle (ohne Warnung); Ordner nur mit Sicherungen (ohne Warnung); Symlink auf `<role>.md` und `<skill>/` (Prüfung auf unaufgelöstem Pfad); Index-Inhalt nach AC-43.
- [ ] Zweig `not _skill_is_active` umstellen: Wrapper über `cleanup_stale_managed_files(backup=True)`, Entry und `additional_files` erst nach `backup_user_original(..., label="skills")` löschen; `now_managed.add` hinter den Entry-Write.
- [ ] Commit `fix: delete only owned files of inactive skills`.

### Task 4a: Skill-Repo mit lokalen Änderungen behalten

**Files:**
- Modify: `scripts/lib/skills.py`
- Create: `tests/test_deinit_skill_repo_guard.py`

**Interfaces:** IC-16 · AC-31, AC-40, AC-42, AC-53, AC-54

**Agent:** developer · **Depends on:** Task 4 (gleiche Datei)

- [ ] Test (rot): geänderte Datei, Stash, ungepushter Commit, sauberer Checkout, sauberer detached Pin ohne Remote-Ref, ebenso mit Projekt-Override-Pin; geleerter und deinitialisierter Checkout mit vorhandenem `.git/modules/<repo>`; nur ignorierte Datei; "already exists"-Retry in `ensure_skill_repo`.
- [ ] Gemeinsamer Guard-Helfer (`target_dir/.git`, `git status --porcelain --ignored --untracked-files=all`) in `deinit_skill_repo` und vor der Retry-Bereinigung in `ensure_skill_repo` (IC-16).
- [ ] Guard in `deinit_skill_repo` (effektiver `pinned_commit` inklusive Override von beiden Aufrufern), Commit `fix: keep skill repos with local work`.

### Task 5: Doku und Abnahme

**Files:**
- Modify: `docs/guides/features/sync-concept.md`
- Modify: `docs/guides/features/commands.md`
- Modify: `docs/guides/setup/instantiate-project.md` (Zeile 67: "ohne Backup überschrieben")
- Modify: `docs/guides/setup/upgrade-guide.md` (Zeile 11: Überschreiben aktiver Rollen)
- Modify: `CHANGELOG.md`

**Interfaces:** AC-1 bis AC-14, AC-23 bis AC-36, AC-39, AC-40, AC-42 bis AC-54

**Agent:** documenter, danach validator · **Depends on:** Tasks 2, 2b, 2a, 3, 4, 4a (Task 1 bringt eigene Doku und Abnahme mit: volle Suite, `--validate`, Hook vor und nach dem Lauf prüfen)

- [ ] `sync-concept.md`: Tabelle "Immer überschreiben" um Sicherung fremder Dateien und die Regel für inaktive Skills ergänzen; Grenzen aus Phase 2 benennen.
- [ ] `instantiate-project.md` und `upgrade-guide.md`: fremde Dateien werden vor dem Überschreiben als `.user-backup-<ts>` gesichert.
- [ ] `sync-concept.md`: Rückfrage, nicht interaktives Verhalten, `--force-user-files`, Kontextdateien nicht aktiver Provider.
- [ ] CHANGELOG `[Unreleased]` → `### Fixed`.
- [ ] Volle Suite und `python3 scripts/sync.py --validate`.
- [ ] In diesem Checkout einmal syncen, Hook prüfen, Suite erneut, Hook erneut prüfen.
- [ ] Commit `docs: describe user file protection during sync`.

## Phase 2 — H-02 Teil B

### Task 6: Detail-Spec für die übrigen Schreib- und Löschstellen

**Files:**
- Create: `docs/specs/2027-01-05-sync-user-file-protection-spec.md`

**Interfaces:** Umriss "Phase 2" der Spec (Inventur aller Schreib- und Löschstellen; Hooks, Release-Gates, Skill-Channel, aktive externe Skills, `ensure_skill_repo`, Snippets, Continue-Prompts, `remove_provider_dir`)

**Agent:** concept-specifier · **Depends on:** Phase 1 · Dateiname am Erstellungstag anpassen

- [ ] Stellen lesen, Verträge und Kriterien schreiben, Review, Freigabe.

## Phase 3 — E-1 bis E-5

Je Task ein PR; untereinander unabhängig bis auf die gemeinsame `CHANGELOG.md` (nacheinander mergen).

### Task 7: E-1 alle Rollen ohne `roles`

**Files:**
- Modify: `scripts/lib/roles.py`
- Modify: `scripts/lib/dod.py`
- Modify: `tests/test_active_set.py`
- Modify: `README.md`
- Modify: `CHANGELOG.md`

**Interfaces:** IC-9 · AC-15, AC-16

**Agent:** developer · **Depends on:** O-4, O-5

- [ ] Test (rot), Umsetzung, README "omit for all roles" angleichen, Commit `feat!: activate all roles when roles is omitted`.

### Task 8: E-2 Default `advisory`

**Files:**
- Modify: `scripts/lib/variables.py`
- Modify: `scripts/lib/config.py`
- Modify: `scripts/lib/consistency/orchestrator_strict.py`
- Modify: `scripts/lib/sync_pipeline.py`
- Modify: `config/project-config.schema.json`
- Modify: `tests/test_opencode_runtime_gate.py`
- Modify: `CHANGELOG.md`

**Interfaces:** IC-10 · AC-17

**Agent:** senior-developer · **Depends on:** Phase 1

- [ ] Paritätstest Text gegen Hook (rot), Umsetzung, Grace-Mechanik entfernen.
- [ ] Golden-Dateien und Matrix-Tests bewusst neu erzeugen, Diff prüfen.
- [ ] Doku nach "default strict" durchsuchen und angleichen.
- [ ] Commit `feat!: default orchestrator mode to advisory`.

### Task 9: E-3 `meta-feedback` mit Anonymisierung und Bestätigung

**Files:**
- Modify: `agents/1-generic/meta-feedback.md`
- Modify: `CHANGELOG.md`

**Interfaces:** IC-11 · AC-18

**Agent:** developer · **Depends on:** none · Klasse S

- [ ] Workflow-Schritt und Constraint ergänzen, Version anheben, `--validate`, Commit `feat: require anonymized, confirmed meta feedback`.

### Task 10: E-4 Sprach-Default Englisch

**Files:**
- Modify: `scripts/lib/config.py`
- Modify: `scripts/lib/delegation_table.py`
- Create: `tests/test_language_defaults.py`
- Modify: `CHANGELOG.md`

**Interfaces:** IC-12 · AC-19

**Agent:** developer · **Depends on:** O-8, nach Task 8 (gleiche Datei `config.py`, gleiche Goldens)

- [ ] Test (rot), Umsetzung, Goldens neu erzeugen, `standalone.py` und Doku auf "Deutsch"-Default prüfen, Commit `feat!: default project languages to English`.

### Task 10a: Kontextdateien ins Backup (O-10, Voraussetzung für Task 11)

**Files:**
- Modify: `scripts/lib/backup.py`
- Create: `tests/test_backup_context_files.py`
- Modify: `CHANGELOG.md`

**Interfaces:** IC-13 (Voraussetzung) · AC-37

**Agent:** developer · **Depends on:** O-10

- [ ] Test (rot): Archiv enthält die Kontextdateien, Restore stellt sie her; Umsetzung; Commit `feat: include context files in backups`.

### Task 11: E-5 Auto-Backup anschließen

**Files:**
- Modify: `scripts/lib/cli_commands.py`
- Create: `tests/test_auto_backup_before_sync.py`
- Modify: `docs/guides/features/sync-concept.md`
- Modify: `CHANGELOG.md`

**Interfaces:** IC-13 · AC-20, AC-21

**Agent:** developer · **Depends on:** Phase 1, Task 10a, O-6

- [ ] Backup vor `_sync_stage_config_and_presets` einhängen; belegen, dass vor `_handle_sync` nichts Projektdateien schreibt.
- [ ] Prüfen, ob `backup.dir` gitignored ist (das Archiv kann `secrets.local.yaml` enthalten); sonst Eintrag ergänzen.
- [ ] Test (rot), Umsetzung, Commit `feat: run configured auto backup before sync`.

## Phase 4 — E-6

### Task 12: `admin-ui.port` anschließen

**Files:**
- Modify: `scripts/admin-server.py`
- Create: `tests/test_admin_port_from_config.py`
- Modify: `CHANGELOG.md`

**Interfaces:** IC-14 · AC-22, AC-38

**Agent:** developer · **Depends on:** none

- [ ] Test (rot), Umsetzung, Doku `docs/howto/admin-ui-remote-access.md` prüfen, Commit `fix: honor admin-ui.port from project config`.

### Task 13: Specs für die übrigen E-6-Cluster

**Files:**
- Create: `docs/specs/2027-01-05-inert-options-wiring-spec.md`

**Interfaces:** Liste "Übrige Optionen" der Spec, O-7

**Agent:** concept-specifier · **Depends on:** Nutzerentscheidung zu O-7 · Dateiname am Erstellungstag anpassen

- [ ] Je Option gewolltes Verhalten benennen oder dem Nutzer erneut vorlegen; bei Bedarf in Cluster-Specs teilen.
