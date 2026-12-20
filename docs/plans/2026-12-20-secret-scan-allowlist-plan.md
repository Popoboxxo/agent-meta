---
plan-id: secret-scan-allowlist
pipeline_stages:
  implement: 1
---
# Secret-Scan-Allowlists (`security.secret-scan-allow`) Implementation Plan

**Spec:** docs/specs/2026-12-20-secret-scan-allowlist-spec.md

> Status: APPROVED (2026-12-20, user decision)
> Rev.: 1 · Datum: 2026-12-20 · Basis `28ccbbfe` · Branch `feat/secret-scan-allow`
> **Trace-Anker:** `spec-id: SPEC-secret-scan-allowlist`
> **Rev. 2 (2026-12-20, Review-Auflagen F-01/F-02/F-03):** Pragma-Scope an `paths` gebunden,
> Datei-Pragma liest den Index-Blob, Glob-Matching memoisiert (DP) — Details in der Spec,
> Abschnitt „Rev. 2".
> Klasse: **M** — 6 Tasks, streng sequenziell, 1 Task je Commit
> **Format-Vorbild:** `docs/plans/2026-12-07-secret-scan-modes-plan.md`

**Goal:** Der Commit-Scanner bekommt einen engen, deklarierten Ausnahmekanal: `security.secret-scan-allow` mit Pfad-Globs und pfadgebundenen Regex-Allowlists sowie ein Inline-Pragma (`# secret-scan: allow` zeilenweit, `# secret-scan: allow-file` im Dateikopf). Unterdrückte Funde werden gezählt und als INFO protokolliert, blockieren nie, und `--validate` macht jede ungültige, zu breite oder selbstschutzverletzende Konfiguration zum harten Fehler. Ohne Konfiguration ändert sich nichts.

**Architecture:** `scripts/lib/secrets.py` erhält eine Treffer-API (`find_secret_matches` → `SecretMatch(label, value, start, end)`), auf der das bestehende `scan_for_secrets` als unveränderter Wrapper liegt — eine Muster-Iteration, keine zweite Wahrheit. Ein neues Stdlib-Modul `scripts/lib/secret_scan_allow.py` kapselt Config-Lesen (nur Basis-`project.yaml`, `lib.io.load_yaml_file`, kein `sys.exit`), Normalisierung/Validierung (`AllowRules`), Glob-/Regex-Matching und die zwei Pragma-Prädikate. `cli_commands.handle_scan_staged` wertet die Regeln in fester Reihenfolge aus (file-pragma → line-pragma → path → pattern, Rev. 2) und druckt eine Zählerzeile; `_handle_validate` hängt die Validierung neben den bestehenden `secret_scan`-Block. Kein Schema-Eintrag, kein Hook-Eingriff.

**Tech Stack:** Python 3.9 (Stdlib only: `re`, `fnmatch`, `pathlib`), PyYAML über `lib.io`, pytest, `scripts/sync.py --validate`, `scripts/consistency-check.py`, `scripts/doc-index-check.py`, Markdown.

## Global Constraints

- **Kein Schema-Eintrag** (D1): `config/project-config.schema.json` bleibt unverändert, damit der Topologie-Golden (`tests/fixtures/topology-golden/schema-property-paths.json`) und die AC-26-Allowlist (`tests/test_orchestrator_topology_docs.py:1193`) nicht angefasst werden. Validierung lebt in Python.
- **`_SAFE_PATTERNS` und `_SECRET_PATTERNS` byte-gleich** (`scripts/lib/secrets.py:15-48`). Die Allowlist greift **nach** `_is_safe`.
- **`scan_for_secrets`-Semantik unverändert:** dieselben Labels, dieselbe Reihenfolge, ein Label je Muster. Bestehende Aufrufer (`scripts/lib/io.py:745`, `scripts/lib/meta_optimizer.py:443`, `scripts/lib/mcp_provider_config.py:860`) bleiben unberührt.
- **Hook-Vertrag unverändert** (#1482): `HOOK_MARKER`, `install_commit_hook`, `SCAN_COMMAND` und der Aufruf `python3 scripts/sync.py --scan-staged` werden nicht geändert.
- **Fail-closed:** unlesbare oder ungültige Config ⇒ keine Unterdrückung, kein Traceback. `load_config` bleibt frei von harten Allowlist-Prüfungen (ein normaler Sync darf nicht abbrechen).
- **Keine Default-Ausnahme:** kein Tests-/Docs-/Fixture-Bypass, `**` nur als ganzes Segment, kein Regex-Eintrag ohne `paths`.
- **Nur Basis-Config** (D4): `project.yaml.local` wird von der Allowlist **nicht** gelesen.
- **Keine Geheimnis-Leaks:** Ausgaben nennen Zähler und Regelart, nie Trefferwerte oder Dateiinhalte.
- **Python 3.9-kompatibel, keine neuen Dependencies.**
- **Testdateien enthalten keine echten Credentials:** synthetische Werte werden zur Laufzeit konkateniert (Muster aus `docs/plans/2026-12-07-secret-scan-modes-plan.md:34-36`), damit der eigene `pre-commit`-Hook grün bleibt.
- **TDD und Konventionen:** rot vor grün, ein Commit je Task, Conventional Commits, Englisch, erste Zeile ≤ 72 Zeichen, kein UTF-8-BOM.
- **Doku-Index:** beide neuen Seiten stehen in `docs/INDEX.md` (Task 5).

## File Structure

- Create: `scripts/lib/secret_scan_allow.py` — Allowlist-Modul: Config-Lesen, `AllowRules`, Glob-/Regex-Matching, Pragma-Prädikate, Validierung (Tasks 2, 3).
- Create: `tests/test_secret_scan_matches.py` — Treffer-API und Regressionsschutz für `scan_for_secrets` (Task 1).
- Create: `tests/test_secret_scan_allow_engine.py` — Glob-, Regex- und Pragma-Semantik (Task 2).
- Create: `tests/test_secret_scan_allow_config.py` — Normalisierung und alle Validierungsregeln (Task 3).
- Create: `tests/test_scan_staged_allowlist.py` — Ende-zu-Ende gegen ein Temp-Git-Repo (Task 4).
- Modify: `scripts/lib/secrets.py` — `SecretMatch` + `find_secret_matches`, `scan_for_secrets` als Wrapper (Task 1).
- Modify: `scripts/lib/cli_commands.py` — `handle_scan_staged` (Task 4) und `--validate`-Wiring (Task 3).
- Modify: `docs/api/cli-reference.md` — Abschnitt `--scan-staged`: Allowlist, Pragma, Zählerzeile (Task 5).
- Modify: `docs/guides/framework-reference.md` — `security.secret-scan-allow`-Block, Geltungsbereich, Grenzen (Task 5).
- Modify: `templates/configs/project.yaml.example` — kommentierter `security.secret-scan-allow`-Block (Task 5).
- Modify: `howto/configs/project.yaml.example` — identischer Block wie im Template (Task 5).
- Modify: `CHANGELOG.md` — Eintrag unter `## [Unreleased]` → `### Added` (Task 5).
- Modify: `docs/INDEX.md` — Zeilen für Spec und Plan sind in der Planungsrunde bereits eingetragen; Task 5 zieht nur noch Statuszellen nach (Task 5).
- Verify-only: `scripts/sync.py`, `scripts/consistency-check.py`, `scripts/doc-index-check.py` (Task 6; keine Änderung geplant).

## Task-Übersicht

| # | Task | Agent | Depends on | ACs |
|---|---|---|---|---|
| 1 | Treffer-API in `secrets.py` | developer | — | AC-11, AC-12 |
| 2 | Allowlist-Modul: Matching und Pragma | senior-developer | 1 | AC-2, AC-3, AC-4, AC-5, AC-6, AC-7 |
| 3 | Validierung und `--validate`-Wiring | senior-developer | 2 | AC-9, AC-10 |
| 4 | `--scan-staged`-Verdrahtung und Zählung | developer | 3 | AC-1, AC-2, AC-7, AC-8, AC-13 |
| 5 | Doku, Beispiel-Configs, CHANGELOG, Index | technical-writer | 4 | AC-14, AC-15, AC-16 |
| 6 | Verifikation und Abnahme-Evidenz | validator | 5 | AC-14 |

### Task 1: Treffer-API in `secrets.py`

**Files:**
- Modify: `scripts/lib/secrets.py`
- Create: `tests/test_secret_scan_matches.py`

**Interfaces:** Produces `SecretMatch(label: str, value: str, start: int, end: int)` und `find_secret_matches(content: str, config: dict | None = None) -> list[SecretMatch]`. Consumes `_SECRET_PATTERNS` (`:15`), `_SAFE_PATTERNS` (`:38`), `_load_project_patterns` (`:58`). `scan_for_secrets(content, config=None) -> list[str]` behält Signatur und Ergebnis (IC-1).

**Agent:** developer

**Depends on:** none

- [ ] Step 1: Test schreiben (rot): `test_task_1_find_secret_matches_returns_all_occurrences` (zwei Treffer eines Musters ⇒ zwei `SecretMatch`-Einträge mit korrekten Offsets), `test_task_1_scan_for_secrets_labels_unchanged` (Fixture-Liste identisch zu `28ccbbfe`), `test_task_1_safe_values_still_filtered`.
- [ ] Step 2: Implementieren: `SecretMatch` + `find_secret_matches` als alleinige Muster-Iteration; `scan_for_secrets` daraus ableiten (erster Treffer je Muster, Reihenfolge erhalten).
- [ ] Step 3: Test (grün) für `tests/test_secret_scan_matches.py` plus Regressionslauf `tests/test_secrets_and_isolation.py`, `tests/test_scan_staged.py`, `tests/test_meta_optimizer_credentials.py`, `tests/test_runtime_config_readers.py`.
- [ ] Step 4: commit — `feat: expose all secret matches with offsets`.

### Task 2: Allowlist-Modul: Matching und Pragma

**Files:**
- Create: `scripts/lib/secret_scan_allow.py`
- Create: `tests/test_secret_scan_allow_engine.py`

**Interfaces:** Produces `ALLOW_KEY`, `PRAGMA_LINE`, `PRAGMA_FILE`, `PROTECTED_PATHS`, `AllowRules`, `load_allow_config(project_root: Path | None) -> dict`, `normalize_allow_config(config) -> AllowRules`, `path_allowed(rel_path: str, rules) -> str | None`, `value_allowed(rel_path: str, value: str, rules) -> str | None`, `line_pragma_allows(added_line: str, match_end: int) -> bool`, `file_pragma_allows(project_root: Path | None, rel_path: str) -> bool` (IC-2). Consumes `lib.io.load_yaml_file` (`on_error="default"`), `fnmatch.fnmatchcase`, `re.fullmatch`.

**Agent:** senior-developer

**Depends on:** task-1

- [ ] Step 1: Test schreiben (rot): `test_task_2_glob_double_star_segment` (Fälle 4 der Test-Matrix), `test_task_2_path_binding_wins_over_pattern` (Fall 3/AC-3), `test_task_2_regex_fullmatch_only` (Fälle 7/8), `test_task_2_line_pragma_trailing_only` (Fälle 14/15), `test_task_2_file_pragma_head_only` (Fälle 16/17/18), `test_task_2_unreadable_config_yields_empty_rules` (Fall 21).
- [ ] Step 2: Implementieren: Segment-Matcher (`**` nur als volles Segment, `fnmatch` je Segment), `AllowRules` als unveränderliches Datenobjekt, `load_allow_config` über `git rev-parse --show-toplevel` mit Fallback auf `cwd` und fail-closed, Pragma-Regexe (case-sensitiv, Kopf-Regel Zeile 1/2).
- [ ] Step 3: Test (grün) für `tests/test_secret_scan_allow_engine.py`; keine Netzwerk-/Repo-Abhängigkeit außer `tmp_path`.
- [ ] Step 4: commit — `feat: add secret scan allowlist matching engine`.

### Task 3: Validierung und `--validate`-Wiring

**Files:**
- Modify: `scripts/lib/secret_scan_allow.py`
- Modify: `scripts/lib/cli_commands.py`
- Create: `tests/test_secret_scan_allow_config.py`

**Interfaces:** Produces `allow_config_violations(config) -> list[str]` (ERROR-Texte, Präfix `security.secret-scan-allow.`) und `allow_config_warnings(config) -> list[str]` (IC-2, Regeln V1–V7). Consumes `_audit_error` und `log.warning("config-audit [WARN] security: ...")` im Muster von `scripts/lib/cli_commands.py:2257-2266`.

**Agent:** senior-developer

**Depends on:** task-2

- [ ] Step 1: Test schreiben (rot): `test_task_3_rejects_broad_paths` (Fälle 5/6), `test_task_3_rejects_bad_regex` (Fälle 9/10), `test_task_3_requires_entry_paths_and_reason` (Fälle 11/12), `test_task_3_rejects_unknown_keys` (Fall 13), `test_task_3_protects_scanner_sources` (Fall 20), `test_task_3_empty_block_warns` (Fall 22), `test_task_3_validate_exit_code_nonzero` (Subprozess gegen Fixture-Projekt).
- [ ] Step 2: Implementieren: alle Regeln V1–V7 inklusive Selbstschutz-Probe gegen `PROTECTED_PATHS`; Teil-Erfolg ausgeschlossen (V5).
- [ ] Step 3: Implementieren: Wiring in `_handle_validate` direkt nach dem `secret_scan`-Block; kein Output ohne Block.
- [ ] Step 4: Test (grün) für `tests/test_secret_scan_allow_config.py` und `tests/test_secret_scan_modes.py` (unverändert grün).
- [ ] Step 5: commit — `feat: validate secret scan allowlist config`.

### Task 4: `--scan-staged`-Verdrahtung und Zählung

**Files:**
- Modify: `scripts/lib/cli_commands.py`
- Create: `tests/test_scan_staged_allowlist.py`

**Interfaces:** `handle_scan_staged() -> int` behält Signatur und Exit-Codes; Auswertungsreihenfolge `file-pragma → line-pragma → path → pattern` (Rev. 2, F-01: Pragma-Prüfungen nur bei `pragmas_in_scope`); eine INFO-Zählerzeile (IC-3). Consumes `find_secret_matches` (Task 1) und `load_allow_config`/`normalize_allow_config`/`path_allowed`/`value_allowed`/`line_pragma_allows`/`file_pragma_allows`/`pragmas_in_scope` (Task 2).

**Agent:** developer

**Depends on:** task-3

- [ ] Step 1: Test schreiben (rot): `test_task_4_clean_repo_output_unchanged` (AC-1, Fixture-Repo ohne Allowlist), `test_task_4_path_allowlist_unblocks` (AC-2), `test_task_4_outside_path_still_blocks` (AC-3), `test_task_4_suppressed_counter_counts_hits` (AC-7), `test_task_4_counter_line_has_no_values` (AC-8), `test_task_4_invalid_config_fails_closed` (AC-9/AC-13).
- [ ] Step 2: Implementieren: Regelauswertung je Treffer, Label-Dedupe je Zeile für die Anzeige, Zähler je Regelart, Zählerzeile genau einmal.
- [ ] Step 3: Test (grün) für `tests/test_scan_staged_allowlist.py` und erneut `tests/test_scan_staged.py`.
- [ ] Step 4: commit — `feat: honor secret scan allowlist in staged scan`.

### Task 5: Doku, Beispiel-Configs, CHANGELOG, Index

**Files:**
- Modify: `docs/api/cli-reference.md`
- Modify: `docs/guides/framework-reference.md`
- Modify: `templates/configs/project.yaml.example`
- Modify: `howto/configs/project.yaml.example`
- Modify: `CHANGELOG.md`
- Modify: `docs/INDEX.md`

**Interfaces:** Der Beispiel-Block in beiden Configs ist textgleich (AC-15); die Doku nennt den Geltungsbereich „nur Commit-Pfad, nicht die Sync-Schreibprüfung" (R6) und die zwei Pragma-Formen (D3). Consumes die finale Signatur aus Task 4.

**Agent:** technical-writer

**Depends on:** task-4

- [ ] Step 1: `docs/api/cli-reference.md`: Zeile `--scan-staged` (`:63`) um Allowlist, Pragma und Zählerzeile ergänzen.
- [ ] Step 2: `docs/guides/framework-reference.md`: `security.secret-scan-allow` mit Schema, Semantik, Grenzen (Convention Boundary, kein Overlay, kein JSON-Pragma).
- [ ] Step 3: `templates/configs/project.yaml.example` und `howto/configs/project.yaml.example`: identischer kommentierter Block mit `paths`-, `patterns`- und `reason`-Beispiel.
- [ ] Step 4: `CHANGELOG.md` unter `## [Unreleased]` → `### Added`: Allowlist, Pragma, Validierung, Geltungsbereich.
- [ ] Step 5: `docs/INDEX.md`: Statuszellen beider Seite prüfen und bei Statuswechsel nachziehen (Zeilen existieren bereits aus der Planungsrunde).
- [ ] Step 6: Test (grün): `python3 scripts/doc-index-check.py --index docs/INDEX.md` und `python3 scripts/consistency-check.py`.
- [ ] Step 7: commit — `docs: document secret scan allowlist`.

### Task 6: Verifikation und Abnahme-Evidenz

**Files:**
- Modify: `docs/plans/2026-12-20-secret-scan-allowlist-plan.md`

**Interfaces:** Consumes alle vorherigen Tasks; produziert die Ledger-Checkboxen und die Befehlsausgaben als Abnahme-Evidenz im Plan (kein separates Artefakt).

**Agent:** validator

**Depends on:** task-5

- [ ] Step 1: `python3 scripts/sync.py --validate` ⇒ Exit 0.
- [ ] Step 2: `python3 scripts/consistency-check.py` ⇒ 0 Fehler (Delta gegenüber `28ccbbfe`).
- [ ] Step 3: `python3 scripts/doc-index-check.py --index docs/INDEX.md` ⇒ 0 Fehler.
- [ ] Step 4: `python3 -m pytest tests/test_secret_scan_matches.py tests/test_secret_scan_allow_engine.py tests/test_secret_scan_allow_config.py tests/test_scan_staged_allowlist.py tests/test_scan_staged.py tests/test_secrets_and_isolation.py` ⇒ grün.
- [ ] Step 5: Ledger-Checkboxen dieses Plans abhaken und AC-1…AC-16 der Evidenz zuordnen (Verifikations-Task `task-6` ohne eigenen Testfall).

## Verifikation

| Prüfung | Befehl | Erwartung |
|---|---|---|
| Sync-Validierung | `python3 scripts/sync.py --validate` | Exit 0 |
| Konsistenz | `python3 scripts/consistency-check.py` | 0 Fehler |
| Doku-Index | `python3 scripts/doc-index-check.py --index docs/INDEX.md` | 0 Fehler |
| Neue Tests | `python3 -m pytest tests/test_secret_scan_*.py tests/test_scan_staged*.py` | grün |
| Regressionsschutz | `python3 -m pytest tests/test_secrets_and_isolation.py tests/test_meta_optimizer_credentials.py` | grün |
| Eigenes Gate | `python3 scripts/sync.py --scan-staged` nach dem Stagen der Doku-Dateien | Exit 0 |

## Self-Review

- Jeder Task hat genau eine Rolle und eine messbare Abnahme (Testdatei, Befehl, Exit-Code).
- `Files:`/`Interfaces:` sind vollständig; `cli_commands.py` wird von Task 3 und Task 4 berührt und ist deshalb strikt sequenziell (`Depends on` erzwingt die Reihenfolge).
- `pipeline_stages: implement: 1` zeigt auf Task 1; dessen Agent `developer` steht in `allowed_agents`
  (`config/role-defaults.yaml:2804-2814`). Weitere `plan-driven`-Stages hat `feature-lifecycle` nicht.
- Keine Datei-Überlappung in einer Welle: alle Tasks laufen sequenziell, Barrieren sind trivial erfüllt.
- Kein Task ändert `_SAFE_PATTERNS`, `_SECRET_PATTERNS`, den Hook-Vertrag oder das JSON-Schema.
- Jede Testdatei nennt die Aufgabennummer im Testnamen (`test_task_<n>_...`) — Traceability-Gate erfüllt.
- Keine Platzhalter, keine offenen „später"-Felder: alle Signaturen und Regeln stehen in der Spec.

## Trace-Anker

- Spec-ID: `SPEC-secret-scan-allowlist`
- Spec: `docs/specs/2026-12-20-secret-scan-allowlist-spec.md`
- Vorgänger-Plan: `docs/plans/2026-12-07-secret-scan-modes-plan.md` (#1482)
- Code-Anker: `scripts/lib/secrets.py:15-48,82` · `scripts/lib/cli_commands.py:574,615-650,2257-2266` ·
  `scripts/lib/secret_scan.py:37-46` · `config/role-defaults.yaml:2804-2814`
- Tests: `tests/test_secret_scan_matches.py`, `tests/test_secret_scan_allow_engine.py`,
  `tests/test_secret_scan_allow_config.py`, `tests/test_scan_staged_allowlist.py`
