# Phase C — Sync/Config-Robustheit Implementation Plan

> Status: DRAFT
> Base: `origin/main a3d65da4` | Roadmap: `docs/` Backlog-Roadmap 2026-11-10, Phase C (Welle 2) | Datum: 2026-11-11
> Issues (12): #1141, #1142, #1085, #1086, #1155, #1195, #1208, #1189, #1182, #1183, #1180, #1000
> Abhängigkeiten (Roadmap §3): Welle 2, hängt ab von Phase B (gleiche Dateien `context.py`, `sync_pipeline.py`); #1000 braucht freigegebene Mini-Spec; parallel zu Phase E nur bei disjunkter `Files:`-Liste; `#1086i` (`context.py`-Split) hat einen eigenen Plan und läuft als **letzter** Teil von C.

**Goal:** Sync/Config-Fehlerklassen "still akzeptiert / still falsch / exit 0" schließen, ohne Plain-Sync-Exit-Codes zu ändern (Entscheidungen 3, 4, 5, 6, 8 sind bindend).
**Architecture:** Mehrere Teil-PRs (siehe Abschnitt "PR-Schnitt"), je ein Branch von `origin/main`. Fixes bleiben in den bestehenden Modulen (`sync_pipeline.py`, `cli_commands.py`, `config.py`, `log.py`, `context.py`, `generated_file_drift.py`, `progress_paths.py`); keine neue Provider-Verzweigung, Unterschiede nur über Config-Keys.
**Tech Stack:** Python 3.9+ (stdlib, PyYAML-Ausnahme), pytest, JSON-Schema (`config/project-config.schema.json`), GitHub Actions.
**Spec:** keine, siehe Task 0 Spec-Gate (gebündelte Spec für die M-Issues) und Task 0b (Mini-Spec #1000). #1189: bestehender APPROVED-Plan `docs/plans/2026-11-09-1189-tmp-sink-pin-plan.md` (Spec `docs/specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-spec.md`, APPROVED 2026-11-09) — **nicht** dupliziert, nur referenziert (Task 14).

`pipeline_stages`:
```yaml
pipeline_stages:
  implement: 3
```
(Stage-ID `implement` = Schritt-Gruppe Tasks 1-13; Tasks 0/0b sind das Spec-Gate davor.)

## Klassifikation (Spec/Plan-Gate)

| Issue | Klasse | Weg |
|---|---|---|
| #1142 | S | direkt (Entscheidung 3 ist die Spec-Aussage) |
| #1141 | M | Spec-Abschnitt in Task 0 |
| #1085 | S-M | b/c: Spec-Abschnitt Task 0; a: **Entscheidung N2** (offen) |
| #1086 a-e, g, h | S je Punkt | direkt; g hängt an **Entscheidung N1** |
| #1086 f | S-M | zurückgestellt bis **Entscheidung N4** (siehe Tabelle 1086) |
| #1086 i | L | eigener Plan `docs/superpowers/plans/2026-11-11-phase-c-1086i-context-split.md` (anderer Worker), nur Referenz |
| #1155 | M (Rest) | Spec-Abschnitt Task 0 (nur Flag + F10) |
| #1195 | M | Spec-Abschnitt Task 0 |
| #1208 | M | Spec-Abschnitt Task 0 |
| #1182, #1183 | M (P1) | Spec-Abschnitt Task 0 |
| #1180 | S-M | Spec-Abschnitt Task 0 (Strategie-Wahl) |
| #1189 | M | existierender APPROVED-Plan, eigener PR |
| #1000 | M | Mini-Spec Task 0b; Implementierung erst nach APPROVED |

Kein Implementierungs-Task mit Klasse M darf vor `Status: APPROVED` der jeweiligen Spec starten. S-Tasks (1, 3, 11, 12 ohne N1-Teil) sind sofort ausführbar.

## Global Constraints

- Python 3.9-kompatibel (`from __future__ import annotations`, kein `match`, kein `X | Y` zur Laufzeit), nur Stdlib + PyYAML.
- Provider-agnostisch: Unterschiede über Config-Keys/Capability-Flags (`pc["hooks_config_file"]` usw.), nie `if provider == "Name"`.
- Commits: Conventional Commits, Englisch, <= 72 Zeichen Subject, ein Commit pro Task; Bodies später als Datei. Kein `Co-Authored-By` selbst setzen.
- Kein `isolation: "worktree"` beim Spawnen von Subagenten.
- Tests: `python3 -m pytest <datei>::<test>`; Gesamtgate: `python3 scripts/sync.py --validate`.
- Plain-`sync.py` behält Exit 0 für `[ERROR]`/`[P0]`-Logzeilen (Entscheidung 4, Test `tests/test_sync_end_checks.py` pinnt das laut Issue #1155; Existenz nicht verifiziert).
- Vor Ausführung: `check_plan_refs.py` gegen `origin/main` (Existenz **nicht** verifiziert; `scripts/check_plan_refs.py` existiert in W nicht, siehe Abweichung A9).

## PR-Schnitt (Roadmap: "C (Teil-PRs)")

| PR | Inhalt | Reihenfolge |
|---|---|---|
| C-1 `fix/c1-sync-config-robustness` | Tasks 1-6, 11, 12 (Validierung, Exit-Flag, Backups, Log-UX, Tier/Priority) | 1. |
| C-2 `fix/c2-compact-profile-and-docs` | Tasks 7-10 (#1182, #1183, #1180, #1208) — berührt `context.py`, `AGENTS.md` | 2. (nach C-1, vor C-5) |
| C-3 `feat/1189-tmp-sink-pin` | Task 14 = bestehender Plan #1189 | parallel zu C-1/C-2 (Dateien: `admin-server.py`, `repo_containment.py`, `tmp_paths.py`, `config.py`-Validator — **`config.py` kollidiert** mit Task 2/5, daher nach C-1 mergen) |
| C-4 `feat/1000-checkpoint-tracking` | Task 13 | nach Mini-Spec-Freigabe |
| C-5 `refactor/1086i-context-split` | eigener Plan, **letzter** in C | zuletzt |

## File Structure

- Modify `scripts/lib/sync_pipeline.py` — #1142 Allowlist-Gate (`_sync_stage_auto_commit_allowlist`, :1893), #1195 Retention-Konstanten (:945-946) und `_prune_managed_sync_backups` (:1005)
- Modify `scripts/lib/cli_commands.py` — #1142 Validate-Zusammenfassung; #1085b/#1155 Exit-Pfad (:1694-1719)
- Modify `scripts/sync.py` — neue Flags `--fail-on-p0`, `--prune-sync-backups`; `_validate_doctor_flags` (:122) bleibt
- Modify `scripts/lib/log.py` — `SyncLog.warn` (:39), `skip` (:70), `write` (:113) für 1086 c/d, P0-Marker
- Modify `scripts/lib/gitignore.py` — `detect_shadowed_provider_roots` Warntext (:507-514) für #1085c
- Modify `scripts/lib/hooks.py` — 1086b Text (:648-649)
- Modify `scripts/lib/mcp_provider_config.py` — 1086a Label (Symbol-Ort nicht verifiziert, siehe A5)
- Modify `scripts/lib/generated_file_drift.py` — #1195 Selektion (:147-196), Backup-Schreiben (:462-515)
- Modify `config/project-config.schema.json` — #1141 fehlende Keys (`rules-preset`, `test-repo`, `backup`, `mcp`)
- Modify `scripts/lib/config.py` — #1141 Unknown-Key-Finding in der Validierung (:661-713)
- Modify `scripts/lib/context.py` — #1182 `build_gate_card` (:2170-2214), #1183 Embedded-Rules/Compact-Pfad (:2604-2750), #1086f (`init_claude_personal`, Ort nicht verifiziert)
- Modify `rules/1-generic/branch-guard.md`, `rules/1-generic/repo-containment.md` — #1180 (Strategie aus Spec)
- Modify `scripts/lib/consistency/context_budget.py` — #1180 Check für relative Doc-Pfade (Funktionsname `context.dangling-pointer` laut Issue; Datei nicht gelesen)
- Modify `config/tier-presets.yaml` — #1086g (:32-48)
- Modify `config/role-defaults.yaml` — #1086h `priority` (Routing-Block, z.B. :19-30)
- Modify `scripts/lib/progress_paths.py`, `scripts/lib/checkpoint.py` (Ort nicht gelesen), `snippets/orchestrator/checkpointing.md` — #1000
- Modify `scripts/topology-probe.py` — #1155 F10 (:229-236), plus 18 weitere `text=True`-Stellen (nicht lokalisiert)
- Modify `AGENTS.md` (regeneriert) — #1208
- Modify `.github/workflows/<datei>` — CI setzt `--fail-on-p0` (Dateiname **nicht verifiziert**: `ci.yml`/`ci.yaml`/`test.yml` existieren in W nicht, Task 4 Step 1 lokalisiert)
- Create `docs/specs/2026-11-11-phase-c-sync-config-spec.md`, `docs/specs/2026-11-11-1000-checkpoint-tracking-spec.md`
- Create Tests: `tests/test_auto_commit_invalid_sync.py`, `tests/test_config_unknown_keys.py`, `tests/test_fail_on_p0.py`, `tests/test_sync_backup_retention.py`, `tests/test_sync_log_output.py`, `tests/test_gate_card_modes.py`, `tests/test_compact_rule_fallback.py`, `tests/test_rule_doc_pointers.py`, `tests/test_check_context_drift.py`, `tests/test_tier_presets_max.py`, `tests/test_routing_priority.py`, `tests/test_checkpoint_tracking.py`, `tests/test_subprocess_encoding.py`

## Abweichungen zur Roadmap (in W gegen Code verifiziert)

- **A1 (#1155):** Roadmap "F10 `topology-probe.py:232` offen" meint den Issue-Punkt F10 (Subprocess ohne `encoding`): `scripts/topology-probe.py:229-236` ruft `runner(..., text=True, ...)` ohne `encoding` — bestätigt. Aber F2 (`deactivation.py:279` zweiargig), F3 (`frontmatter.py:103-118` lässt Inhalt unverändert), F6 (`io.py:374-399` erhält Mode), F8 (`config.py:710` warnt), F9 (`pipelines.py:293-296` fängt nicht mehr `BaseException`) sind **bereits behoben** (Code-Kommentare "#1155"). F5 `--check` ist **bereits gebaut**: `cli_commands.py:1702-1717` exit 1 bei `log.errors`. Offen bleibt nur: F10 (19 Stellen, nur 1 lokalisiert), F4/F7 (nicht verifiziert) und die Opt-in-Flag-Policy für Plain-Sync.
- **A2 (#1085):** `hooks.py:649` ist die Text-Zeile "registered in settings.json" (Roadmap korrekt), Issue nannte :611. `--strict` existiert nur für `--doctor` (`sync.py:122-131`, `_validate_doctor_flags` lehnt es sonst ab) — bestätigt.
- **A3 (#1086d):** Doppelausgabe bestätigt: `log.py:52-53` (Echo auf stderr) plus WARNINGS-Block in `write()` (:159-161, stdout-Print :183).
- **A4 (#1086c):** `log.py:77` (`skip`) und :166 (`{len(self.skipped)} skipped`); `hooks.py:593` ruft `log.skip(rel_out, "unchanged")` — Zähler mischt No-op-Writes und echte Skips, bestätigt.
- **A5 (#1086a):** Anker `mcp_provider_config.py:282-291` ist veraltet (dort `_build_entry`-Code, :277-289); `_config_rel_label` nicht gelesen, Position unbekannt.
- **A6 (#1086h):** Anker `active_set_refs.py:346-352` ist `check_dangling_mention`, **nicht** die Keyword-Überlappungserkennung. Fundort der Überlappungserkennung nicht verifiziert. `config/role-defaults.yaml` hat im `routing`-Block (:19-30) kein `priority`-Feld.
- **A7 (#1086g):** `config/tier-presets.yaml` Preset "Normal": top-level `max: claude-fable-5-1` (:39), aber `Claude.tiers.max: claude-opus-5-5` (:47) = `powerful` (:46), `ultra: claude-fable-5-1` (:48). Befund bestätigt für Claude; Gemini `max`=`powerful`=`ultra` = `gemini-3.1-pro-high` (:54-56) ebenfalls identisch.
- **A8 (#1208):** Roadmap-Anker `context.py:2147` ist die Docstring-Zeile von `_extract_rule_section` und hat nichts mit AGENTS.md zu tun; `AGENTS.md:140` nicht gelesen. `--check`-Blindstelle nicht reproduziert.
- **A9:** `scripts/check_plan_refs.py` existiert in W nicht (Read: file does not exist).
- **A10 (#1000):** Optionswortlaut gegen `.tmp/issues/1000.md` geprüft: A = tracked location, B = warn/fail bei untracked/missing Referenz, C = Prozessregel (Status im selben PR). Entscheidung 8 "B+C" entspricht exakt der Issue-Empfehlung ("B as enforcement floor, C as process rule"). Keine Abweichung. `progress_paths.py:34-35` bestätigt (`DEFAULT_PROGRESS_DIR`, `DEFAULT_CHECKPOINT_DIR`), `checkpointing.md` nennt `.meta-viz/...` als Resume-Quelle (bestätigt).
- **A11 (#1183):** `context.py` enthält bereits `context.rule-reference-fallback` (:2703-2707) und `compact_embedded_rule` (:2708); Teilfortschritt unklar, `templates/context/agents-managed.md:8` nicht gelesen.

## #1086 — Vollständige Sub-Item-Zuordnung (a..i)

Roadmap: "8 von 9 offen, 1086e unverifiziert". Entscheidung 6 bindet nur g, h, i. a-f sind Kosmetik-S ohne eigene Entscheidung; Acceptance des Issues: "fixed or closed with documented decision".

| Punkt | Status in W | Zuordnung |
|---|---|---|
| a MCP-Label | offen (Ort A5) | **dieser Plan**, Task 11 (S, Scope-Annahme, siehe N4) |
| b Hooks-Text | offen (`hooks.py:648-649` hartkodiert "settings.json") | Task 11 |
| c Skip-Zähler | offen (A4) | Task 11 |
| d Doppelausgabe | offen (A3) | Task 11 |
| e Cap-Meldung | **unverifiziert** (`context_budget.py:254-285` nicht gelesen; Gate-Karte/Cap-Pfad evtl. geändert) | Task 11 Step 1 = Verifikation; Fix nur wenn reproduziert, sonst Schließ-Kommentar mit Evidenz |
| f Legacy-Notes | offen laut Roadmap; berührt `context.py` + `.gitignore`-Logik, Verhaltensänderung | **zurückgestellt** bis N4; Grund: Auto-Migration schreibt Nutzerdateien (Entscheidung nötig), `context.py` wird in C-5 gesplittet |
| g Tier-Mapping | offen (A7) | Task 12 (Teil 1), hängt an **N1** |
| h `priority` in role-defaults | offen (A6) | Task 12 (Teil 2) |
| i `context.py` splitten | offen | **eigener Plan**, C-5, zuletzt; hier nur Referenz |

---

### Task 0: Spec schreiben + Freigabe-Gate (gebündelt)

**Rolle:** `concept-spec`/`ideation`-Rolle nach Orchestrator-Wahl (ein Agent: `senior-developer` schreibt, `requirements` reviewt).
**Files:** Create `docs/specs/2026-11-11-phase-c-sync-config-spec.md`
**Interfaces:** Produces: Spec mit `Status: APPROVED` und je einem Abschnitt pro M-Issue (#1141, #1085b/c, #1155-Rest, #1195, #1208, #1182, #1183, #1180) und den Entscheidungen N1-N4.
**Blockiert:** Tasks 2, 4, 6, 7, 8, 9, 10 (alle M). Nicht blockiert: Tasks 1, 3, 5 (S), 11, 12 (außer N1-Teil).

- [ ] Step 1: Spec-Entwurf mit Abschnitten und messbaren Akzeptanzkriterien je Issue (aus diesem Plan übernommen, nicht neu entschieden: Entscheidungen 3, 4, 5, 8).
- [ ] Step 2: Spec dem User zur Freigabe vorlegen (`Status: APPROVED`, Datum).
- [ ] Step 3: Verifikation: `python3 scripts/sync.py --validate-spec-plan` o.ä. — Flag-Name **nicht verifiziert** (`_handle_validate_spec_plan` importiert in `sync.py:101`); Aufruf beim Ausführen aus `--help` ablesen. Erwartung: kein Fehler.
- [ ] Step 4: Commit `docs: add phase C sync/config spec`

**Abnahme:** Datei trägt `Status: APPROVED`; jeder M-Task referenziert den Abschnittsnamen.

### Task 0b: Mini-Spec #1000 Checkpoint-Tracking + Freigabe-Gate

**Rolle:** `senior-developer` (schreiben), User-Freigabe.
**Files:** Create `docs/specs/2026-11-11-1000-checkpoint-tracking-spec.md`
**Interfaces:** Produces: Spec, die B+C (Entscheidung 8) festschreibt. Consumes: `.tmp/issues/1000.md`.
Pflichtinhalt:
- Optionswortlaut (bestätigt, A10): **A** Referenzierte Checkpoints an getrackten Ort legen; **B** Warnung/Fehler, wenn ein Checkpoint in einen gitignorierten Ordner geschrieben oder ein untracked/fehlender Checkpoint-Pfad in Plan/Handoff zitiert wird; **C** Prozessregel: Umsetzungsstand im **selben PR** wie die dokumentierte Phase committen. Gewählt: B (Durchsetzungsboden) + C (Prozess); A nur optional, **nicht** Teil dieser Runde.
- B konkret: Erweiterung der Pfadauflösung in `scripts/lib/progress_paths.py` (`resolve_progress_paths`, :180) um `git check-ignore`-Prüfung des Checkpoint-/Progress-Verzeichnisses als **Finding** (`ProgressPathFinding`, :49, Level `warning`, Code `progress.checkpoint-dir-ignored`); Modul bleibt Leaf, Finding statt Exception; Git-Aufruf über die bestehende Hilfe `run_git_check_ignore` (in `gitignore.py` benutzt, :496) — Import-Zyklus prüfen. Zweite Fläche: Validierung zitierter Checkpoint-Pfade (`--validate-spec-plan`-Pfad), Fehler bei untracked/missing.
- C konkret: Absatz in `snippets/orchestrator/checkpointing.md` + Planvorlage-Hinweis; Akzeptanz: Text benennt ephemer/clone-lokal vs. tracked.
- Akzeptanzkriterien = Issue-DoR 1-4.
- Offene Frage an Spec: Verhalten bei fehlendem Git-Repo (Finding unterdrücken, fail-soft).

- [ ] Step 1: Entwurf; Step 2: Freigabe; Step 3 Commit `docs: add checkpoint tracking mini-spec (#1000)`

**Abnahme:** `Status: APPROVED`. Task 13 ist vorher nicht ausführbar.

---

### Task 1: #1142 — ungültiges `auto_commit`: fail-soft, Allowlist nicht schreiben, Validate-Summary (Entscheidung 3)

**Klasse S. Rolle:** `developer`.
**Files:** Modify `scripts/lib/sync_pipeline.py` (`_sync_stage_auto_commit_allowlist`, :1893-1924); Modify `scripts/lib/cli_commands.py` (Stelle der `config-audit [ERROR] auto_commit`-Ausgabe, **nicht lokalisiert**, Issue nennt `log.warning()` dort); Create `tests/test_auto_commit_invalid_sync.py`.
**Interfaces:** Consumes `auto_commit_violations(config)` (Aufruf :1912), `resolve_auto_commit_config(...)` (:1916), `write_atomic` (:1924). Produces: unverändert rc 0 in Plain-Sync; bei Verstoß kein Write; Validate zählt Fehler.

Ist-Zustand (gelesen): Verstoß -> `log.warn(...)` (:1913), danach wird die sanitisierte Allowlist **trotzdem** geschrieben (:1921-1924).

- [ ] Step 1 (Test, fail): `tests/test_auto_commit_invalid_sync.py` mit zwei Varianten (A: `mode: off` + `triggers: [task-boundary]`; B: `mode: custom` ohne `custom_script`), tmp-Projekt, `main()` von `sync.py` aufrufen (über `subprocess.run([sys.executable, "scripts/sync.py", "--config", cfg])`, `cwd` tmp). Assertions: `returncode == 0`; `not (proj/".meta-config/auto-commit-allowlist.json").exists()`; stderr enthält `auto_commit is invalid`. Zweiter Test `--validate`: `returncode == 1` und stdout/stderr-Zusammenfassung enthält `1 error(s)`.
- [ ] Step 2: `python3 -m pytest tests/test_auto_commit_invalid_sync.py -q` -> Erwartung: FAIL (Allowlist existiert; Summary zählt 3 warnings/0 errors).
- [ ] Step 3 (implementieren): in `_sync_stage_auto_commit_allowlist` bei nicht leerer Verstoßliste `log.warn(...)`, dann **`return` vor dem Write**; eine bereits vorhandene (stale) Allowlist unverändert lassen und in der Warnung nennen (Spec-Detail: "delete a stale one" optional — hier: nicht löschen, um destruktive Writes zu vermeiden). In der `--validate`-Pfadstelle `log.warning` durch `log.error(target, msg)` ersetzen und Summary-Zähler (`cli_commands`, `[WARN] N warning(s) found (M total findings)`) um Fehler erweitern.
- [ ] Step 4: Test erneut -> PASS; `python3 -m pytest tests/test_sync_end_checks.py -q` -> PASS (Exit-0-Pin bleibt); `python3 scripts/sync.py --validate` -> exit 0 auf diesem Repo.
- [ ] Step 5: Commit `fix: skip allowlist write for invalid auto_commit (#1142)`

**Abnahme:** Variante A+B: Plain-Sync rc 0, keine Allowlist-Datei, `--validate` rc 1 mit `1 error(s)` in der Summary.

### Task 2: #1141 — Schema um fehlende Keys ergänzen, Warnung bei unbekannten Top-Level-Keys (Entscheidung 5)

**Klasse M. Voraussetzung: Task 0 APPROVED. Rolle:** `developer`.
**Files:** Modify `config/project-config.schema.json` (top-level `properties` ab :7; `additionalProperties` bleibt `true`); Modify `scripts/lib/config.py` (Validierungsfunktion mit Schema-Block :661-713); Create `tests/test_config_unknown_keys.py`.
**Interfaces:** Consumes: Schema-`properties`-Keys. Produces: Funktion `find_unknown_top_level_keys(config: dict, schema: dict) -> list[tuple[str, Optional[str]]]` (Key, "did you mean") in `config.py`; Ausgabe als stderr-Warnung `config.unknown-key: '<key>' ... did you mean '<x>'?` analog dem Print-Stil :702-707.

- [ ] Step 1 (Test, fail): (a) `find_unknown_top_level_keys({"dod-presett": "x"}, schema)` -> `[("dod-presett", "dod-preset")]` (Schema-Key `dod-preset` vor der Implementierung per `json.load` prüfen); (b) alle Top-Level-Keys aus `.meta-config/project.yaml` dieses Repos (via `yaml.safe_load`) ergeben `[]` — das deckt `rules-preset`, `test-repo`, `backup`, `mcp`, `_comment` ab; (c) Integrationstest: `sync.py --validate` auf tmp-Projekt mit Tippfehler-Key -> stderr enthält `config.unknown-key` und rc bleibt 0 (Warnung, Schema offen).
- [ ] Step 2: `python3 -m pytest tests/test_config_unknown_keys.py -q` -> FAIL (Funktion fehlt; Schema kennt `rules-preset`/`test-repo`/`backup`/`mcp` nicht). Hinweis: `_comment` ist bereits vorhanden (Schema :12-15) — **Abweichung zum Issue** (Issue listet `_comment` als fehlend).
- [ ] Step 3: Schema-Keys mit korrekten Typen ergänzen (Typen aus Verwendung in `.meta-config/project.yaml` und Konsumenten ableiten; `mcp`: object, `backup`: object, `test-repo`: object, `rules-preset`: string — **Typen nicht verifiziert**, vor dem Eintragen die Konsumenten lesen). `find_unknown_top_level_keys` mit `difflib.get_close_matches(key, known, n=1)`; Aufruf in der Validierung nach dem Schema-Block, **auch wenn `jsonschema` fehlt** (sonst `return` :684 vor der Prüfung — Prüfung vor das `return` ziehen, da sie nur `properties` braucht).
- [ ] Step 4: Test -> PASS; `python3 scripts/sync.py --validate` auf diesem Repo: keine neuen Warnungen; `python3 -m pytest tests/ -q -k "schema or config"` -> PASS.
- [ ] Step 5: Commit `fix: warn on unknown top-level config keys (#1141)`

**Abnahme:** unbekannter Key -> Warnung mit Vorschlag, `--validate` rc 0; Repo-eigene Config ohne neue Warnung. Nicht verifiziert: ob verschachtelte Objekte `additionalProperties: true` haben (Issue-Caveat), bleibt außerhalb des Scopes.

### Task 3: #1085c — P0-Gitignore-Warnung nennt `ignore-provider-dirs`

**Klasse S. Rolle:** `developer`.
**Files:** Modify `scripts/lib/gitignore.py` (Warntext :507-514); Create `tests/test_fail_on_p0.py` (gemeinsam mit Task 4) oder erweitere bestehenden Gitignore-Test (Name nicht verifiziert).
**Interfaces:** Consumes `detect_shadowed_provider_roots(project_root, providers, provider_config, ignore_provider_dirs)` (:457). Produces: Warntext mit Teilstring `gitignore: {ignore-provider-dirs: true}`.

Hinweis: Der Code-Pfad verhindert die Warnung bereits bei `ignore_provider_dirs=True` (:478), das Issue-Anliegen ist nur der Hinweis im Text.

- [ ] Step 1 (Test, fail): tmp-Git-Repo, `.gitignore` mit `.claude/agents/` außerhalb des Managed-Blocks, `detect_shadowed_provider_roots(root, ["Claude"], {"Claude": {"agents_dir": ".claude/agents"}}, False)`; Assertion: genau 1 Warnung, `"ignore-provider-dirs" in warning`.
- [ ] Step 2: pytest -> FAIL (Text nennt nur `gitignore.exceptions`).
- [ ] Step 3: Satz am Textende ergänzen: `For self-hosting repos set gitignore: {ignore-provider-dirs: true} to silence this warning.` (Englisch, konsistent mit Umgebungstext).
- [ ] Step 4: pytest -> PASS; bestehende Gitignore-Tests (`python3 -m pytest tests -q -k gitignore`) -> PASS.
- [ ] Step 5: Commit `fix: name ignore-provider-dirs in shadowing warning (#1085)`

### Task 4: #1085b / #1155-F5 — opt-in `--fail-on-p0`, CI setzt das Flag (Entscheidung 4)

**Klasse M. Voraussetzung: Task 0 APPROVED. Rolle:** `developer`.
**Files:** Modify `scripts/sync.py` (Parser nach `--check`-nahem Block; `_validate_*`-Hilfen :122-185 unberührt); Modify `scripts/lib/log.py` (`warn` :39; neues Feld); Modify `scripts/lib/gitignore.py` oder Aufrufer von `detect_shadowed_provider_roots` (Aufrufer **nicht lokalisiert**: `grep -rn "detect_shadowed_provider_roots(" scripts/` im Ausführungs-Schritt); Modify `scripts/lib/cli_commands.py` (Exit-Pfad :1694-1719); Modify `.github/workflows/<Datei>` (Name nicht verifiziert); Modify `tests/test_fail_on_p0.py`.
**Interfaces:** Produces: `SyncLog.warn(message: str, p0: bool = False)` mit `self.p0: list[str]`; CLI-Flag `--fail-on-p0` (store_true). Consumes: `log.errors`.
Semantik (Spec-Abschnitt): Mit `--fail-on-p0` endet ein **Plain-Sync** mit Exit 1, wenn `log.p0` oder `log.errors` nicht leer ist; ohne Flag unverändert Exit 0. `--check` unverändert (exit 1 bei Actions oder `log.errors`, :1702-1717). `--strict` bleibt `--doctor`-exklusiv (siehe N3).

- [ ] Step 1 (Test, fail): (a) `SyncLog().warn("x", p0=True)`; `assert log.p0 == ["x"]` und Dedup-Verhalten bleibt (`_seen_warnings`). (b) tmp-Projekt mit Shadowing-Regel: `sync.py --config ...` rc 0; `sync.py --config ... --fail-on-p0` rc 1; stderr enthält `[P0]`. (c) tmp-Projekt ohne P0: mit Flag rc 0. (d) `sync.py --check --fail-on-p0` akzeptiert (kein argparse-Fehler).
- [ ] Step 2: `python3 -m pytest tests/test_fail_on_p0.py -q` -> FAIL.
- [ ] Step 3: Implementierung; Gitignore-Warnung an der Aufrufstelle mit `p0=True` loggen; Exit-Prüfung in `cli_commands.py` direkt nach `log.write(...)` (:1697-1698) und **vor** `--check`-Block oder danach — Reihenfolge so, dass `--check` unverändert bleibt.
- [ ] Step 4: pytest -> PASS; `python3 -m pytest tests/test_sync_end_checks.py -q` -> PASS (Plain-Exit-0 unverändert).
- [ ] Step 5: CI-Workflow lokalisieren (`.github/workflows/*.yml`), im Job, der `sync.py` ausführt (--validate/--check), `--fail-on-p0` ergänzen; YAML mit `python3 -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]))" <datei>` parsen -> kein Fehler.
- [ ] Step 6: Commit `feat: add --fail-on-p0 for opt-in P0 exit code (#1085)`; separater Commit `ci: set --fail-on-p0 in sync workflow (#1085)`

**Abnahme:** Flag gesetzt + P0 vorhanden -> Exit 1; Plain ohne Flag Exit 0; CI-Datei enthält das Flag. Nicht verifiziert: ob die CI-Umgebung dieses Repos überhaupt P0 produziert (self-hosting `ignore-provider-dirs`).

### Task 5: #1155 — verbleibende Punkte F10 (Subprocess-Encoding), Verifikation F4/F7

**Klasse S-M (Spec-Abschnitt Task 0 für Umfang). Rolle:** `developer`.
**Files:** Modify `scripts/topology-probe.py` (:229-236) und die übrigen `text=True`-Aufrufstellen (Liste im Schritt erzeugen); Create `tests/test_subprocess_encoding.py`.
**Interfaces:** Consumes: `subprocess.run(..., text=True, ...)`. Produces: überall zusätzlich `encoding="utf-8", errors="replace"`.
Bereits behoben (nicht anfassen, nur Regressionstests nicht nötig): F2, F3, F5(`--check`), F6, F8, F9 (siehe A1).

- [ ] Step 1 (Test, fail): statischer Test mit `ast`: parse alle `scripts/**/*.py`; jede `Call` auf `subprocess.run|check_output|Popen` mit Keyword `text=True` (oder `universal_newlines=True`) muss Keyword `encoding` besitzen; Assertion: Liste der Verstöße leer. Zusätzlich Runtime-Test für `topology-probe._run` mit Fake-`runner`, der die übergebenen kwargs erfasst: `kwargs["encoding"] == "utf-8"`.
- [ ] Step 2: pytest -> FAIL mit Liste der Stellen (Issue: 19).
- [ ] Step 3: Alle gelisteten Stellen ergänzen (`encoding="utf-8", errors="replace"`); Stellen mit `capture_output` + Binärausgabe auslassen.
- [ ] Step 4: pytest -> PASS; `python3 -m pytest tests -q -x` (Gesamtlauf oder CI-Shard) -> PASS.
- [ ] Step 5 (F4/F7 verifizieren): `hooks: {x: true}` und `viz: true` in tmp-Config -> `sync.py --validate` ohne `AttributeError` (hooks.py nutzt `_strict_enabled`, :623-626, Teil-Fix sichtbar); `project.yaml`-Schreibpfade (`config.py`, `sync_pipeline.py:859`, `skill_admin.py:99` laut Issue) auf `write_atomic` prüfen. Befund je Punkt: behoben (Evidenz in Kommentar) oder neuer Test + Fix. **Nicht verifiziert** — Ergebnis offen.
- [ ] Step 6: Commit `fix: set utf-8 encoding on text-mode subprocess calls (#1155)`

**Abnahme:** AST-Test grün; F4/F7 mit Evidenz belegt oder behoben.

### Task 6: #1195 — globale Backup-Retention, Content-Dedup, CLI-Cleanup

**Klasse M. Voraussetzung: Task 0 APPROVED. Rolle:** `developer`.
**Files:** Modify `scripts/lib/generated_file_drift.py` (`select_prunable_sync_backups` :147-196, `backup_drifted_files` :462-515); Modify `scripts/lib/sync_pipeline.py` (:945-946, `_prune_managed_sync_backups` :1005-1015); Modify `scripts/sync.py` (`--prune-sync-backups`, neben `--prune-backups` :472); Create `tests/test_sync_backup_retention.py`.
**Interfaces:** Consumes: `select_prunable_sync_backups(target_dir, max_per_source, log=None) -> list[Path]`. Produces: erweiterte Signatur `select_prunable_sync_backups(target_dir, max_per_source, log=None, max_total=None)`; Konstante `SYNC_BACKUP_MAX_TOTAL_PER_DIR` (Wert aus Spec, Vorschlag 30); `backup_drifted_files` überspringt Backups mit Inhalt identisch zum neuesten Backup derselben Quelle.
Parität: `--cleanup-preview` nutzt dieselbe Selektionsfunktion (Docstring :160-162) -> automatisch konsistent; Test sichert das.

- [ ] Step 1 (Tests, fail): tmp-Dir mit 10 Quellen x 3 Backups (30 Dateien) und `max_per_source=3`, `max_total=12` -> `len(select_prunable_sync_backups(...)) == 18`, und die jeweils neueste Datei je Quelle bleibt (Invariante: "newest of every source survives" bleibt, daher Total-Limit nur oberhalb `Quellen x 1`; Spec klärt, was bei mehr Quellen als `max_total` gilt). (b) `backup_drifted_files` zweimal mit identischem `pre_text` und verschiedenen Zeitstempeln (Zeit patchen) -> nur 1 Datei. (c) `sync.py --prune-sync-backups --dry-run` auf tmp-Projekt listet, löscht nichts; ohne `--dry-run` löscht es auf `max_total`. (d) Bestehende Tests des Moduls bleiben grün (Name nicht verifiziert: `python3 -m pytest tests -q -k "sync_backup or cleanup_preview"`).
- [ ] Step 2: -> FAIL.
- [ ] Step 3: Implementieren (Dedup per `content_hash`-Vergleich mit neuestem Backup der Quelle; Total-Cap nach Per-Source-Selektion auf die verbleibenden ältesten anwenden; CLI-Handler ruft `_managed_dirs_for_prune` + `prune_sync_backups`).
- [ ] Step 4: -> PASS; Steady-State-Test: 5 Syncs hintereinander mit Drift -> Anzahl <= `max_total` je Dir.
- [ ] Step 5: Commit `feat: bound sync-backup retention globally (#1195)`

**Abnahme:** Akzeptanzkriterien 1-4 des Issues je durch einen Test belegt. Nicht verifiziert: `:945-946` aktuell als Retention-Konstanten (gelesen, bestätigt), Windows-Verhalten.

### Task 7: #1182 — Compact-Profil bricht bei `orchestrator.mode != strict` nicht mehr ab

**Klasse M (P1). Voraussetzung: Task 0 APPROVED. Rolle:** `developer`. **PR C-2.**
**Files:** Modify `scripts/lib/context.py` (`build_gate_card` :2170-2214, ggf. Aufrufer `_build_managed_block` ~:2821-2824); Modify `scripts/lib/context_profile.py` (`context_profile_log_lines` :184-202 laut Issue, Override-Warnung); Create `tests/test_gate_card_modes.py`.
**Interfaces:** Consumes: `build_gate_card(agent_meta_root: Path, config: dict, variables: dict, log: SyncLog) -> str` (:2170), `_extract_rule_section(rule_text, heading) -> str | None` (:2141). Produces: Verhalten: fehlende **Überschrift** (Regel vorhanden) -> `log.warn("context.gate-card: section '<heading>' not rendered for orchestrator.mode=<mode>")` genau einmal, kein `SyncError`; fehlende **Regel** wirft weiter (:2197-2200).

Ist-Zustand (gelesen): `rules/1-generic/use-orchestrator.md:1-24` — alle `# CRITICAL GATE`-Varianten stecken in `{{#if ORCH_MODE_STRICT}}`; ADVISORY-Zweig (:25-31) und MAIN_CHAT-Zweig (:32-48) haben keine Überschrift -> `_extract_rule_section` liefert `None` -> `raise SyncError` (:2209-2212). Issue-Aussage bestätigt.
Spec-Wahl (Task 0): Option 1 (WARN + Sektion auslassen), kein Reject-Pfad; Option 3 (Überschrift in advisory/main-chat-Branch) als Folge-Entscheidung, hier nicht geplant.

- [ ] Step 1 (Test, fail): `build_gate_card(AGENT_META_ROOT, {"platforms": [...], "orchestrator": {"mode": "advisory"}}, variables_for_mode("advisory"), log)`; `variables_for_mode` im Test aus der echten Variablenquelle bauen (Funktion **nicht lokalisiert**: zuerst `grep -n "ORCH_MODE_ADVISORY" scripts/lib/*.py`) — sonst Variablen von Hand: `{"ORCH_MODE_ADVISORY": True, "ORCH_MODE_STRICT": False, "ORCH_MODE_MAIN_CHAT": False}`. Assertions: kein `SyncError`; `len([w for w in log.warnings if "CRITICAL GATE" in w and "advisory" in w]) == 1`; Rückgabe enthält `Git Delegation`. Gleich für `main-chat`. Zusätzlich End-to-End: tmp-Projekt `context-profile: compact` + `orchestrator.mode: advisory`, `sync.py` rc 0, `AGENTS.md` vorhanden.
- [ ] Step 2: pytest -> FAIL (`SyncError`).
- [ ] Step 3: Implementieren (Mode aus `config.get("orchestrator", {}).get("mode")`, Default-Wert **nicht verifiziert**; Mode im Text).
- [ ] Step 4: Zweiter Test (Override-Warnung): `context-profile: compact` + `context_file.mode: full` -> eine Warnung `context-profile.mode-override: ...` (Wortlaut aus Issue). -> FAIL, implementieren, PASS.
- [ ] Step 5: `python3 scripts/sync.py --validate` -> exit 0; `python3 -m pytest tests/test_context_compact_mode.py -q` -> PASS (bis auf bekannten #1208-Test, falls vor Task 10).
- [ ] Step 6: Commit `fix: render gate card without missing section per mode (#1182)`; Commit `fix: warn when explicit context_file.mode overrides compact (#1182)`

### Task 8: #1183 — Compact-Profil: keine still verlorenen Regeln ohne Skill/Pointer

**Klasse M (P1). Voraussetzung: Task 0 APPROVED, nach Task 7. Rolle:** `developer`. **PR C-2.**
**Files:** Modify `scripts/lib/context.py` (Embedded-Rules-Schleife :2604-2750, `sync_compact_reference_skills` ~:2281, `compact_embedded_rule` :2082 laut Issue); Modify `templates/context/agents-managed.md` (:8 laut Issue, Datei **nicht gelesen**); Modify `config/context-anchors.yaml` (`gate_card_sections`, :82-89 laut Issue); Create `tests/test_compact_rule_fallback.py`.
**Interfaces:** Produces: Warnung `context.rule-compacted-away: rule '<stem>' removed for provider '<p>' without a skills channel` genau einmal je Regel; Prädikat-Funktion `rule_reachable_in_compact(...)` (Name frei), von Block-Render **und** `sync_compact_reference_skills` gemeinsam benutzt.
Teilfortschritt: `context.rule-reference-fallback` existiert bereits (:2703-2707, nur für REFERENCE-Anteile) — Abgrenzung in der Spec.

- [ ] Step 1 (Test, fail): tmp-Projekt `ai-providers: [Claude, Opencode, Gemini]`, `context-profile: compact`, `orchestrator.mode: strict` (nach Task 7 auch advisory). Rendern `full` und `compact`. Assertion A: für jede Überschrift, die in `AGENTS.md`(full) steht, aber nicht in `AGENTS.md`(compact): (eingebettet) oder (Skill existiert **und** Pointer-Zeile im Block) oder (genau eine `context.rule-compacted-away`-WARN). Assertion B: für jede `.opencode/skills/<rule>/SKILL.md` existiert ein Verweis im Block (`<rule>` im AGENTS.md-Text). Assertion C: kein Fix für Soft-Cap erzwungen — nur falls Compact-Render > `context_soft_cap_chars` (12000), dann Warnung mit Begründung (Issue-Kriterium 4).
- [ ] Step 2: pytest -> FAIL.
- [ ] Step 3: Implementieren nach Spec-Entscheidung (Pointer-Zeile im Gate-Card-Partial für Regeln mit Skill-Channel; WARN für Regeln ohne Channel; Skill nur schreiben, wenn Block verweist).
- [ ] Step 4: pytest -> PASS; `python3 scripts/sync.py --validate` -> exit 0; `python3 -m pytest tests -q -k "context or compact"` -> PASS.
- [ ] Step 5: Commit `fix: add pointer or warning for rules dropped by compact (#1183)`

### Task 9: #1180 — Regeln verweisen auf `docs/concepts/*.md`, die Konsumenten nie bekommen

**Klasse S-M. Voraussetzung: Task 0 APPROVED (Strategiewahl). Rolle:** `developer`. **PR C-2.**
**Files:** Modify `rules/1-generic/branch-guard.md` (Pointer :21 laut Issue), `rules/1-generic/repo-containment.md` (:5 laut Issue), `rules/1-generic/a2a-delegation-gates.md` (:16 laut Roadmap, Pointer-Art nicht gelesen); Modify `scripts/lib/consistency/context_budget.py` (neuer Check oder Erweiterung neben `context.dangling-pointer`, :293 laut Issue); Create `tests/test_rule_doc_pointers.py`.
**Interfaces:** Produces: Test `test_no_unresolvable_relative_doc_pointers`: scannt alle `rules/**/*.md`, extrahiert Backtick-Pfade `docs/...md`, und lässt sie nur zu, wenn (a) Ziel im Delivery-Pfad (`docs/` wird nicht geliefert, daher nie) oder (b) absolute URL. Check `context.dangling-doc-pointer` (WARNING) für relative Markdown-Pfade in generierten Artefakten.
Empfohlene Strategie (Spec bestätigt): **Absolutize** per `{{AGENT_META_DOCS_URL}}`-artiger Variable **nur wenn** eine solche Variable existiert (nicht verifiziert) — sonst Self-contain (Kernlimits inline, kurz). "Deliver" scheidet wegen Hash-Tracking/Managed-Index-Aufwand aus.

- [ ] Step 1 (Test, fail): Regex über `rules/1-generic/*.md`; erwartete Verstöße: `branch-guard.md`, `repo-containment.md`. Assertion: Liste leer.
- [ ] Step 2: -> FAIL mit 2 Treffern (plus ggf. `a2a-delegation-gates.md`).
- [ ] Step 3: Pointer ersetzen (Strategie aus Spec); Check implementieren (`Finding(Severity.WARNING, "context.dangling-doc-pointer", rel, ...)` analog `active_set_refs.py`-Stil, `Finding` aus `lib.consistency`).
- [ ] Step 4: pytest -> PASS; `python3 scripts/sync.py --validate` -> exit 0.
- [ ] Step 5: Commit `fix: remove consumer-relative docs pointers from rules (#1180)`; `feat: check relative doc pointers in generated artifacts (#1180)`

### Task 10: #1208 — `--check` Blindstelle für `AGENTS.md`, Render nachziehen

**Klasse M. Voraussetzung: Task 0 APPROVED, **nach** Tasks 7-9 (Render ändert sich). Rolle:** `developer`. **PR C-2 (letzter Task).**
**Files:** Modify `scripts/lib/context.py` / Schreibpfad der Context-Datei (Fundort der `--check`-Lücke **nicht lokalisiert**: `--check` zählt `len(log.actions)` (`cli_commands.py:1703`); der Context-Writer muss im Dry-Run eine Action loggen); Modify `AGENTS.md` (Regeneration); Create `tests/test_check_context_drift.py`; Bestehend `tests/test_context_compact_mode.py::test_committed_agents_md_equals_configured_mode_render`.
**Interfaces:** Consumes `log.actions`; Produces: Invariante "Test und `--check` widersprechen sich nie für `AGENTS.md`".

- [ ] Step 1 (Repro/Test, fail): tmp-Projekt, einmal `sync.py`, dann `AGENTS.md` im tmp um die Zeile `# CRITICAL GATE (runtime-partially enforced)` -> `# CRITICAL GATE` verfälschen; `sync.py --check --config ...` -> Assertion `returncode == 1` und stderr `out of sync`. (Die Blindstelle ist nicht reproduziert; schlägt der Test **nicht** fehl, ist die Ursache eine andere (z.B. Hash-Baseline-Drift-Logik): Befund festhalten, Task 0-Spec ergänzen, dann Fix in der tatsächlichen Stelle.)
- [ ] Step 2: pytest -> erwartet FAIL (Rc 0).
- [ ] Step 3: Fix: Context-Writer loggt bei abweichendem Inhalt eine Action (auch `dry_run`); Test grün.
- [ ] Step 4: `python3 scripts/sync.py` (Repo-Root) -> `AGENTS.md` regeneriert; `python3 scripts/sync.py --check` -> exit 0; `python3 -m pytest tests/test_context_compact_mode.py::test_committed_agents_md_equals_configured_mode_render -q` -> PASS.
- [ ] Step 5: Commits `fix: report context file drift in --check (#1208)`, `chore: regenerate AGENTS.md (#1208)`

### Task 11: #1086 a-e — Sync-Ausgabe/Texte (Kosmetik)

**Klasse S je Punkt. Rolle:** `developer`. **PR C-1.** Scope-Annahme siehe N4.
**Files:** Modify `scripts/lib/mcp_provider_config.py`, `scripts/lib/hooks.py` (:648-649), `scripts/lib/log.py` (:39-53, :70-77, :159-183), `scripts/lib/hooks.py` (:593), `scripts/lib/consistency/context_budget.py` (e); Create `tests/test_sync_log_output.py`.
**Interfaces:** Produces: `SyncLog.skip(target, reason)` bleibt; neue Liste `SyncLog.unchanged` + `SyncLog.note_unchanged(target)`; Summary `N unchanged | M skipped`.

- [ ] Step 1a (1086d Test, fail): `SyncLog.warn("w")`, dann `write(tmp_path/"s.log", ...)` mit `capsys`; Assertion: `"w"` erscheint **einmal** in stderr+stdout zusammen (Ist: zweimal, A3); `sync.log`-Datei enthält es einmal. Fix: in `write()` den WARNINGS-Block im stdout-Print durch `WARNINGS: N (siehe oben)` ersetzen, Datei-Inhalt unverändert (Echo auf stderr bleibt für Abbruchpfade erhalten).
- [ ] Step 1b (1086c Test, fail): `hooks`-Aufruf mit unveränderter Datei -> `log.skipped == []` und `log.unchanged` enthält Eintrag; Summary-Text enthält `unchanged` und `skipped` getrennt. Fix `hooks.py:593` und alle `log.skip(..., "unchanged")`-Aufrufer (Liste per `grep -rn '"unchanged"' scripts/` beim Ausführen).
- [ ] Step 1c (1086b Test, fail): Gemini-ähnliche Provider-Config (`hooks_config_file: ".agents/hooks.json"`) -> Note enthält `.agents/hooks.json`, nicht `settings.json`. Fix `hooks.py:648-649` mit `pc["hooks_config_file"]` (Quelle `config/ai-providers.yaml:156-158` laut Issue; Variable im Scope von `hooks.py:~540-650` **nicht verifiziert**, ggf. `pc.get("hooks_config_file", "settings.json")`).
- [ ] Step 1d (1086a Test, fail): `_config_rel_label(Path(root)/".mcp.json")` -> `".mcp.json"` (Ist laut Issue: `<checkout>/.mcp.json`). Funktion lokalisieren (A5), Label relativ zu `project_root`.
- [ ] Step 1e (1086e): erst reproduzieren: `context_budget`-Meldung für geteilte Datei mit zwei Providern; fehlt "shared with", Test + Fix; sonst Schließ-Evidenz.
- [ ] Step 2: jeweils `python3 -m pytest tests/test_sync_log_output.py::<test> -q` -> FAIL, dann Fix, dann PASS. Gesamt: `python3 -m pytest tests -q -k "log or hooks or mcp"` -> PASS; `python3 scripts/sync.py --validate` -> exit 0, keine neuen Warnungen (Acceptance 2 des Issues).
- [ ] Step 3: Commits je Punkt: `fix: print sync warnings once on terminal (#1086)`, `fix: split unchanged from skipped counter (#1086)`, `fix: derive hooks config text from provider (#1086)`, `fix: use project-relative MCP config label (#1086)`, ggf. `fix: name all sharers in context cap message (#1086)`

### Task 12: #1086 g + h — Tier-Mapping und `priority`-Tiebreak

**Klasse S je Punkt. Rolle:** `developer`. **PR C-1.**
**Files:** Modify `config/tier-presets.yaml` (g, :32-48 u.a.); Modify `config/role-defaults.yaml` (h); Modify die Stelle, die Routing-Überlappungen auswertet (**nicht lokalisiert**, A6); Create `tests/test_tier_presets_max.py`, `tests/test_routing_priority.py`.
**Interfaces (g):** Consumes `tier-presets.yaml` `Normal.providers.<P>.tiers`. Produces: Test `test_max_not_equal_powerful_when_ultra_defined`.

(g) Entscheidungsabhängig, **N1**: Das Issue fragt: "Decide whether roles with tier `max` should migrate to `ultra`." Bis zur Entscheidung nur der entscheidungsfreie Teil: Test, der den Ist-Zustand dokumentiert (xfail) — Assertion: für jeden Provider in Preset `Normal` mit `ultra` gilt `tiers["max"] != tiers["powerful"]` (Ist: verletzt für Claude :46-47 und Gemini :54-56). Umsetzung je nach N1: (Option 1, empfohlen) `Claude.max = claude-fable-5-1`? **nein**: das macht `max == ultra`; Empfehlung N1 siehe unten.

(h) `priority`: neues optionales Feld `routing.priority: <int>` (höher gewinnt) in `config/role-defaults.yaml`; Auflösung: bei Keyword-Überlappung zweier Rollen entscheidet höherer `priority`, bei Gleichstand weiter "detected only". Schema-Pfad für `role-defaults` (falls es ein Schema gibt, **nicht verifiziert**) ergänzen.

- [ ] Step 1 (Test h, fail): zwei Fake-Rollen mit Keyword `refactoring`, `priority` 10 vs 0 -> Resolver liefert Rolle mit 10; ohne `priority` unverändert (Rückwärtskompatibilität).
- [ ] Step 2: -> FAIL; Step 3: Implementierung am lokalisierten Detektor; `python3 scripts/sync.py --validate` -> exit 0.
- [ ] Step 4 (g, nach N1): Test grün machen, Preset-Werte ändern, `python3 scripts/sync.py` + `--validate`; betroffene Agent-Dateien (`principal-developer` laut Issue) rendern anders -> Diff reviewen.
- [ ] Step 5: Commits `feat: add routing priority tiebreak to role defaults (#1086)`, `fix: separate max and powerful tier models (#1086)`

### Task 13: #1000 — Checkpoint-Tracking B+C umsetzen

**Klasse M. Voraussetzung: Task 0b APPROVED. Rolle:** `developer`. **PR C-4.**
**Files:** Modify `scripts/lib/progress_paths.py` (`resolve_progress_paths` :180-237, `ProgressPathFinding` :49-54); Modify `scripts/lib/checkpoint.py` (Schreibpfad, Datei nicht gelesen); Modify `snippets/orchestrator/checkpointing.md` (Absatz zu `.meta-viz/...` :2, :28-31, Prozessregel C); Create `tests/test_checkpoint_tracking.py`.
**Interfaces:** Consumes `resolve_progress_paths(project_root, config=None) -> ResolvedProgressPaths`. Produces: neue Findings mit Code `progress.checkpoint-dir-ignored` (Level `warning`), keine Exception; Regressionsfall "untracked/missing Checkpoint-Referenz".

- [ ] Step 1 (Test, fail): tmp-Git-Repo mit `.gitignore` `.meta-viz/`; `resolve_progress_paths(root)` -> `any(f.code == "progress.checkpoint-dir-ignored" for f in result.findings)`; mit `progress: {checkpoint-dir: docs/checkpoints}` (nicht ignoriert) -> kein Finding; ohne `.git` -> kein Finding, keine Exception. Plan-Referenz-Test: Datei `plan.md` zitiert `.meta-viz/checkpoint-x.json` -> Validator meldet Fehler (Oberfläche aus Spec).
- [ ] Step 2: -> FAIL; Step 3: implementieren (`git check-ignore -q <dir>/__probe__`, fail-soft, Timeout); Snippet-Text ergänzen (ephemer vs. tracked; Regel C: Umsetzungsstand im selben PR).
- [ ] Step 4: pytest -> PASS; `python3 scripts/sync.py --validate` -> exit 0 (diese Repo-Config hat `.meta-viz/` ignoriert; Finding ist Warnung -> **neue Warnung** auf diesem Repo möglich: Spec legt fest, ob Opt-out via `progress.dir` nötig).
- [ ] Step 5: Commit `feat: warn when checkpoint dir is gitignored (#1000)`; `docs: document checkpoint persistence rules (#1000)`

### Task 14: #1189 — admin-server Tmp-Sink-Pin (Referenz, nicht neu geplant)

**Klasse M. Rolle:** laut Plan. **PR C-3.**
Ausführung exakt nach `docs/plans/2026-11-09-1189-tmp-sink-pin-plan.md` (`status: APPROVED`, Spec APPROVED 2026-11-09, 16 Tasks in 2 Einheiten). Dieser Plan fügt hinzu:
- **Freshness-Pflicht:** Base des Plans war `main @ 7e52f571`; vor Start gegen `origin/main a3d65da4` re-verifizieren (Zeilenanker `admin-server.py:311`, :650, :659, `config.py:888-937`, `tmp_paths.py:298` neu prüfen). Nicht verifiziert in W.
- **Reihenfolge:** nach PR C-1 (`config.py` wird in Task 2/5 berührt).
- **Kommentar des Issues (2026-11-08):** Pin bricht auch jeden Kindprozess eines laufenden Servers (`_run` :1369, Consistency-Check :1749, Viz/MCP :6032/:6038 laut Issue). Prüfen, ob der APPROVED-Plan diese Aufrufstellen abdeckt (Spec Revision 4 ist laut Plan "RVW"-gereviewt); falls nicht: Lücke als Rückfrage an den User, nicht still erweitern.
- Commit-Subjects: laut bestehendem Plan.

### Task 15: #1086i — `context.py`-Split (Referenz, eigener Plan, zuletzt)

`docs/superpowers/plans/2026-11-11-phase-c-1086i-context-split.md` (anderer Worker, Klasse L, Entscheidung 6). Reihenfolge-Pflicht: läuft **nach** PR C-1, C-2 (`context.py` wird in Tasks 7/8 geändert), C-3, C-4 und nach dem Task-11-Punkt 1086f-Entscheid; Tests vorher grün, kein Verhaltenswechsel. Dieser Plan dupliziert nichts davon.

---

## Offene Entscheidungen (neu)

1. **N1 — #1086g Tier `max` vs `powerful` (und `ultra`):** (Empfehlung) Rollen mit Tier `max` bleiben `max`; `max` bekommt in `Normal` pro Provider ein **stärkeres** Modell als `powerful` und `ultra` bleibt die höchste Stufe: Claude `max` zwischen Opus und Fable gibt es laut `tier-presets.yaml` nicht — daher Option (a) `max` -> `claude-fable-5-1`, `ultra` entfällt als Alias in `Normal.Claude` (Wert gleich `max`); (b) Rollen `max` -> `ultra` migrieren, `max` bleibt = `powerful`; (c) Ist-Zustand dokumentieren, Issue mit Entscheidungskommentar schließen. Bis zur Wahl: Task 12 Step 4 ausgesetzt.
2. **N2 — #1085a `hooks-auto-enable`:** (Empfehlung) kein Auto-Enable (ein Guard-Hook ändert Laufzeitverhalten); stattdessen im Tool-Regeltext dokumentieren, wie die Hooks aktiviert werden; (b) Option `hooks-auto-enable: true` (Opt-in); (c) Auto-Enable immer. Bis dahin ist #1085a nicht eingeplant (Acceptance erlaubt "documented reason").
3. **N3 — Flag-Name #1085b:** (Empfehlung) nur `--fail-on-p0` (neu); `--strict` bleibt `--doctor`-exklusiv (`sync.py:122-131`), weicht vom Wortlaut der Issue-Acceptance ("`sync.py --strict`") ab; (b) `--strict` zusätzlich als Alias außerhalb von `--doctor` erlauben (bricht `_validate_doctor_flags`-Vertrag/Tests).
4. **N4 — Umfang #1086 a-f:** Entscheidung 6 nennt nur g, h, i. (Empfehlung) a-e jetzt (Task 11), f zurückstellen (Auto-Migration schreibt Nutzerdateien); (b) a-f alle jetzt; (c) a-f schließen mit "documented decision" ohne Code.

## Nicht verifiziert

- Ich konnte keinen Code ausführen und kein `grep`/`glob` benutzen (Suchwerkzeug nicht ausführbar); alle Aussagen stammen aus Einzel-Reads. Symbole mit "nicht lokalisiert" müssen beim Ausführen per Suche gefunden werden.
- Nicht gelesen: `cli_commands.py` Validate-Summary-Stelle, Aufrufer von `detect_shadowed_provider_roots`, `_config_rel_label`, Keyword-Überlappungs-Detektor (#1086h), `init_claude_personal` (#1086f), `context_budget.py` (#1086e/#1180), `templates/context/agents-managed.md`, `config/context-anchors.yaml`, `checkpoint.py`, CI-Workflow-Datei(en), `tests/test_sync_end_checks.py`, `tests/test_context_compact_mode.py`.
- F4/F7 (#1155) offen; F10-Gesamtzahl 19 aus Issue, nur 1 Stelle lokalisiert.
- Unbekannt: ob `jsonschema` in CI installiert ist (Task 2 behandelt beide Fälle), ob die CI-Umgebung P0 erzeugt.
- Teststände (Baseline grün/rot) und Zeilenanker für `origin/main a3d65da4` nur punktuell geprüft; `check_plan_refs.py` fehlt in W.
- Aufwand: Referenz auf `effort-estimator` (Textverweis), keine eigene Schätzung.

## Frische-Check-Referenzen

- Issues: #1141, #1142, #1085, #1086, #1155, #1195, #1208, #1189, #1182, #1183, #1180, #1000, #1072, #1091, #1186, #739, #977
- docs/plans/2026-11-09-1189-tmp-sink-pin-plan.md
- docs/specs/2026-11-08-1189-tmp-sink-pin-vs-system-temp-spec.md
- docs/superpowers/plans/2026-11-11-phase-c-1086i-context-split.md
- docs/specs/2026-11-11-phase-c-sync-config-spec.md
- docs/specs/2026-11-11-1000-checkpoint-tracking-spec.md
- scripts/lib/sync_pipeline.py: _sync_stage_auto_commit_allowlist, _prune_managed_sync_backups, _managed_dirs_for_prune, SYNC_BACKUP_MAX_PER_SOURCE, SYNC_BACKUP_MAX_AGE_DAYS
- scripts/lib/cli_commands.py
- scripts/sync.py: _validate_doctor_flags, _build_arg_parser, --prune-backups, --check
- scripts/lib/log.py: SyncLog, warn, skip, write
- scripts/lib/gitignore.py: detect_shadowed_provider_roots
- scripts/lib/hooks.py: _strict_enabled
- scripts/lib/mcp_provider_config.py: _config_rel_label
- scripts/lib/generated_file_drift.py: select_prunable_sync_backups, prune_sync_backups, backup_drifted_files, capture_generated_file_hashes, _iter_managed_files
- scripts/lib/config.py
- scripts/lib/context.py: build_gate_card, _extract_rule_section, compact_embedded_rule, sync_compact_reference_skills, _build_managed_block
- scripts/lib/context_profile.py: context_profile_log_lines
- scripts/lib/consistency/context_budget.py
- scripts/lib/consistency/active_set_refs.py: check_dangling_mention
- scripts/lib/progress_paths.py: resolve_progress_paths, ProgressPathFinding, DEFAULT_CHECKPOINT_DIR, DEFAULT_PROGRESS_DIR
- scripts/lib/checkpoint.py
- scripts/lib/deactivation.py
- scripts/lib/frontmatter.py
- scripts/lib/io.py: write_atomic
- scripts/lib/pipelines.py
- scripts/topology-probe.py: _run
- scripts/admin-server.py
- config/project-config.schema.json
- config/tier-presets.yaml
- config/role-defaults.yaml
- config/context-anchors.yaml
- config/ai-providers.yaml
- rules/1-generic/use-orchestrator.md
- rules/1-generic/branch-guard.md
- rules/1-generic/repo-containment.md
- rules/1-generic/a2a-delegation-gates.md
- snippets/orchestrator/checkpointing.md
- templates/context/agents-managed.md
- AGENTS.md
- tests/test_sync_end_checks.py
- tests/test_context_compact_mode.py::test_committed_agents_md_equals_configured_mode_render
- tests/test_auto_commit_invalid_sync.py, tests/test_config_unknown_keys.py, tests/test_fail_on_p0.py, tests/test_sync_backup_retention.py, tests/test_sync_log_output.py, tests/test_gate_card_modes.py, tests/test_compact_rule_fallback.py, tests/test_rule_doc_pointers.py, tests/test_check_context_drift.py, tests/test_tier_presets_max.py, tests/test_routing_priority.py, tests/test_checkpoint_tracking.py, tests/test_subprocess_encoding.py

## Self-Review

- Issues der Phase C je genau einmal abgedeckt: 1141 (T2), 1142 (T1), 1085 (T3, T4; a offen N2), 1086 (T11, T12, i = T15/eigener Plan, f zurückgestellt N4), 1155 (T4 F5-Flag, T5 F10/F4/F7), 1195 (T6), 1208 (T10), 1189 (T14 Referenz), 1182 (T7), 1183 (T8), 1180 (T9), 1000 (T0b, T13).
- Keine TBD/TODO-Platzhalter; Unbekanntes ist als "nicht lokalisiert/nicht verifiziert" markiert und in "Nicht verifiziert" gelistet.
- Signaturen mit Evidenz aus W: `build_gate_card` (context.py:2170), `_extract_rule_section` (:2141), `select_prunable_sync_backups` (generated_file_drift.py:147), `backup_drifted_files` (:462), `detect_shadowed_provider_roots` (gitignore.py:457), `SyncLog.warn/skip/error/write` (log.py:39/70/59/113), `resolve_progress_paths` (progress_paths.py:180), `_sync_stage_auto_commit_allowlist` (sync_pipeline.py:1893).
- Jeder Task mappt auf die Rolle `developer` (Specs: `senior-developer`/`requirements`); M-Tasks haben Spec-Gate Task 0/0b; Parallel-Gruppen: PR C-1 (Tasks 1-6, 11, 12) sequentiell wegen `log.py`/`config.py`/`cli_commands.py`/`sync_pipeline.py`-Überlappung.
- Offene Entscheidungen N1-N4 blockieren nur Task 12 Step 4, #1085a und #1086f.
