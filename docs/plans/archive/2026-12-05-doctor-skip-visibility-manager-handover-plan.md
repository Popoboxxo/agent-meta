---
pipeline_stages:
  implement: 2   # Stage `implement` (plan-driven) -> Schritt 2 = Task 2 (doctor.py Skip-Detail, Agent: developer)
status: umgesetzt (PR #1469 offen, Merge ausstehend)
date: 2026-12-05
rev: 2
spec-id: SPEC-doctor-skip-visibility-manager-handover-2026-12-05
klasse: L — Bounded (22 Dateien, zwei Dateien über der L-Obergrenze, akzeptiert, ADR-8)
base-commit: abb08593
branch: fix/hygiene-1461-doctor-skips-2026-12-05
closes:
  - "#1461"
---

# Doctor-Skip-Sichtbarkeit & Manager-Clean-Handover (#1461) — Implementation Plan

> Status: **umgesetzt — PR #1469 offen, Merge ausstehend** (2026-12-05). Spec `APPROVED`
> Rev. 1.6. **Ein PR, 22 modifizierte Dateien**, zwei Rebaseline-Zyklen (der 2. nach der
> §10b/§10c/§10d-Korrektur), `Closes #1461`.
> **Größenabweichung ausdrücklich akzeptiert (Q3/ADR-8):** 22 Dateien liegen **zwei Dateien
> über** der Obergrenze des L-Bands (9–20) und damit über dem, was ein einzelner Bounded PR
> üblicherweise trägt. Kein Split,
> weil (a) Skip-Sichtbarkeit und Manager-Vertrag eine Funktion sind (der Vertrag ordnet ein,
> was die Sichtbarkeit liefert), (b) die Hälften keinen unabhängigen Auslieferungswert haben,
> (c) 15 der 22 Dateien **kein neues Verhalten** tragen (Hashes, Goldens, Standalone,
> Versionspins, Assertions, Rebaseline-Logblock) und (d) kein öffentliches Schema bricht
> (`doctor-findings-v1` wird additiv erweitert). Die Klasse bleibt **L**, die Abweichung ist
> hier und im PR-Body benannt — keine stille Umklassifizierung. **Kein XL-Umzug:** eine Datei
> über der L-Obergrenze bleibt L, solange sie kein strukturell brechendes Contract-Change ist.
> **Kein Repo-Bump:** `VERSION` und `CHANGELOG.md` bleiben unberührt. Das Manager-Template
> erhält den **Major-Bump `1.28.4 → 2.0.0`** (§10c/§10d sind verbindliche Abschnitte,
> `conventions` Hard Invariant 2) und nach der DoD-Korrektur den **Patch-Bump `2.0.0 → 2.0.1`**
> (Rev. 1.6; `frontmatter.version-bump` verlangt eine Erhöhung gegenüber `HEAD`).

**Goal:** Ein übersprungener **ERROR**-Check darf nicht mehr unsichtbar sein: Text-Summary und
JSON nennen Anzahl, Gründe und Severity-Verteilung der Skips (`skipped_detail`,
`skipped_by_severity`, gepolsterte Skip-Zeilen), **ohne** den Exit-Code zu verändern (Q1).
Zusätzlich erhält der Manager einen Clean-Handover-Vertrag (`§10c` Gate-Reihenfolge +
Clean-Definition, `§10d` Triage/Evidenz/Upstream), `§10b` wird semantisch korrigiert und der
Optimizer-Abschnitt zu `§10e`.

**Architecture:** Zwei additive Schichten auf bestehender Datenlage.
(1) `DoctorReport.skipped_detail` als kanonisches Tupel aus `SkippedCheck` (issue_id, reason,
severity, severity_source, provider), befüllt an den fünf bestehenden Add-Stellen in
`_run_entry`/`run_doctor` mit „erster Treffer gewinnt"; `skipped` bleibt die Projektion
`tuple(sorted((issue_id, reason)))` und damit byte-kompatibel. (2) Ausgabe additiv: zwei neue
`summary`-Schlüssel im JSON, ein gepolstertes `skipped <s> (ERROR a, WARNING b, INFO c)`-Segment
plus je eine Skip-Zeile im Text. Der Exit bleibt ausschließlich `report.findings`-getrieben;
der einzige Opt-in ist `--doctor --strict-skips`, der `detector-unavailable`-Findings von INFO
auf WARNING hebt, sodass die bestehende `--strict`-Regel greift. Manager: unbedingt gerenderte
Abschnitte `§10c`/`§10d`, Optimizer → `§10e`, §10b ≤ 16 Zeilen, keine neuen Provider-Literale.

**Tech Stack:** Python 3.9 (Stdlib, `dataclasses`), pytest, YAML-Registry
(`config/known-issues.yaml`, byte-gleich), Markdown-Templates, `scripts/sync.py`
(`--doctor`, `--check`, `--validate`, `--render-standalone --check`),
`scripts/rebaseline.py`, `scripts/measure_context_repin.py`, `scripts/consistency-check.py`.

**Spec:** docs/specs/2026-12-05-doctor-skip-visibility-manager-handover-spec.md

**Spec-ID (Trace-Anker):** `SPEC-doctor-skip-visibility-manager-handover-2026-12-05`

**Estimated effort:** `effort-estimator` (Textverweis, keine eigene Schätzung) — L, 22 Dateien
(zwei über der L-Obergrenze), aber nur vier Verhaltensflächen (`doctor.py`, `sync.py`,
`cli_commands.py`, Manager-Template); der Rest ist
Pin-Nachzug. Der kritische Pfad ist Task 6 (Rebaseline + Budget-Re-Pin + Digest-Literale), nicht
die Code-Änderung.

**Assumptions:**
1. V0 reproduziert **8** Skips (3 `ERROR`, 3 `WARNING`, 2 `INFO`), alle `reason == "predicate"`,
   `severity_source == "registry"`; Zeilendrift der `- id:`-Anker ist irrelevant (die ID ist der
   Anker).
2. `DoctorReport(findings, (), 1, "9.9.9")` und `dataclasses.replace(report, findings=…)` bleiben
   gültig, weil `skipped_detail` als **letztes** Feld mit Default `()` angehängt wird.
3. `--strict`-Exit 1 stammt heute ausschließlich aus den 2 WARNING-Findings; die 8 Skips tragen
   nichts dazu bei (AC-5).
4. `scripts/rebaseline.py` deckt die Hash-Manifeste und `standalone/` ab
   (`CLASS_ALLOWLIST`, `:178-189`); `tests/fixtures/slimming-golden/**` ist report-only (PinSpec
   `SG`), `test_context_budgets.py` wird über `measure_context_repin.py` gepflegt,
   `_GOLDEN_CORPUS_SHA256`/`_FIXTURE_TREES` sind Hand-Pins (Wert berechnen, nicht raten).
5. `meta-optimizer` ist in diesem Repo inaktiv (`.meta-config/project.yaml:95-118`); der
   gerenderte Manager enthält deshalb **keine** Optimizer-Sektion — AC-19(b) wird über Template
   plus synthetischen Render geprüft, nicht über diesen Repo-Render.
6. pytest-Basetemp: `.tmp/` ist der konfigurierte tmp-sink (`project.yaml:397-400`,
   gitignored `.gitignore:34`). Gates laufen mit `--basetemp=.tmp/pytest-hygiene-1461`. **Nicht**
   `/tmp` (dort ist der Speicher ein volles tmpfs) und **nicht** `/var/tmp`, sofern es nicht die
   konfigurierte `temp-root` ist; `conftest.py:3-17` warnt bei In-Repo-Basetemp nur (allowed).

**Re-planning:** Nach Task 2 prüfen, ob die Mengen-Invariante hält (`len(skipped_detail) ==
len(skipped) == len({(s.issue_id, s.reason) for s in skipped_detail})`). Nach Task 3 prüfen, ob
der Exit ohne Flag exakt wie V0 ist.
Nach Task 5 prüfen, ob §10b ≤ 16 Zeilen und die Provider-Literal-Baseline bei 8 liegt. Nach
Task 6 prüfen, ob `git status --porcelain` **genau** die 22 Pfade zeigt (Mengengleichheit).

## Global Constraints

- **Scope geschlossen:** genau die 22 Dateien der Spec-Dateiliste. Keine 23. Datei; `VERSION`,
  `CHANGELOG.md`, `config/known-issues.yaml`, `agents/1-generic/meta-doctor.md`,
  `config/project-config.schema.json` bleiben byte-gleich (AC-12-Scope, Nicht-Ziele).
- **Skips sind exit-neutral (Q1):** `_doctor_exit_code` bleibt zeichengleich; **kein**
  `skipped`-Term, **kein** `strict_fails`-Feld, kein Finding pro Skip (AC-6/AC-11).
- **JSON additiv (Q2):** bestehende `summary`-Schlüssel unverändert, `summary.skipped` bleibt
  `[{issue_id, reason}]`, `schema` bleibt `"doctor-findings-v1"`, Top-Level bleibt
  `{"findings","summary"}` (AC-10).
- **Kein Schema-/Config-Key** für den Opt-in (Q6): `--strict-skips` ist ein CLI-Flag mit
  Default **False**.
- **Zwei Rebaseline-Zyklen** über `scripts/rebaseline.py` (Zyklus 1 = Erststand, Zyklus 2 = nach der §10b/§10c/§10d-Korrektur; nicht mehr); Hand-Pins nur für
  `_GOLDEN_CORPUS_SHA256`, `_FIXTURE_TREES` und die `_IST_*`-Budgetwerte (gemessen über
  `measure_context_repin.py`, nie extrapoliert).
- **Historie bleibt Historie:** datierte Rebaseline-Logblöcke, die `## 10c. Optimizer-…` nennen,
  werden nicht umgeschrieben (AC-20); es kommt **ein neuer** Logblock hinzu.
- **TDD-Reihenfolge:** je Task Test/Beobachtung zuerst rot, dann implementieren, dann grün, dann
  Commit. Rot-Beleg im Task protokollieren.
- **Gates:** pytest immer mit `--basetemp=.tmp/pytest-hygiene-1461` (nie `/tmp`, nie
  `/var/tmp`); `sync.py --check` und `--render-standalone --check` in Task 6/7; `--validate`
  vor und nach dem Rebaseline identisch (AC-15); `consistency-check.py --changed` 0 Findings.
- **Zwischenstand:** nach Task 5 sind Golden-/Hash-Pins bis Task 6 absichtlich rot
  (`--check` Exit ≠ 0). **Nicht pushen**, bevor Task 7 grün ist.
- **Review:** ein `code-reviewer`-Lauf, `validator`-DoD; Findings blockieren.
- **Secret-Scan vor dem Commit:** `scripts/lib/secrets.py::scan_for_secrets` gegen den staged
  Diff; ein Finding blockiert.
- **Merge:** echter Merge-Commit (`gh pr merge --merge`), nur bei grüner CI; kein Squash/Rebase/
  Force. Push/Branch = `git`-Rolle. Kein `isolation: "worktree"`.

## File Structure (Ownership, 22 Dateien)

```
Doctor-Kern (T2)
  scripts/lib/doctor.py                          Modify  SkippedCheck, detail, report-Feld, report_to_dict, Docstring
  scripts/lib/doctor_formats.py                  Modify  Skip-Format-Helfer (SkippedCheck, Buckets, Skip-Zeilen)
  tests/test_doctor_runner.py                    Modify  skip_detail-Fälle; INFO-Pins :205/:514 bleiben INFO
  tests/test_doctor_fixtures.py                  Modify  AC-38-Matrix um neue summary-Felder
CLI + Text (T3)
  scripts/sync.py                                Modify  --strict-skips Parser + Stray-Flag-Prüfung
  scripts/lib/cli_commands.py                    Modify  _print_doctor_text, args.strict_skips, unavailable→WARNING
  tests/test_doctor_cli.py                       Modify  Summary/JSON/Text/Exit/Flag
Doku (T4)
  docs/api/cli-reference.md                      Modify  --doctor-Abschnitt :158-191
Manager (T5)
  agents/1-generic/agent-meta-manager.md         Modify  §10b-Fix, §10c, §10d, Optimizer→§10e, 2.0.0
  tests/test_meta_doctor_role.py                 Modify  §10b-Länge/Provider-Baseline, §10c/§10d-Assertions
  tests/test_meta_optimizer_role.py              Modify  _OPTIMIZER_HEADING :338, Version :790, Testname :788
  tests/test_test_environments_manager_recipe.py Modify  Versionspin :29, Testname :28
  tests/test_release_checklist_texts.py           Modify  Versionspin :39
Rebaseline (T6)
  tests/fixtures/slimming-golden/agent-meta-manager.md  Modify  Tool (Golden)
  .meta-config/generated-file-hashes.json        Modify  Tool (3 Manager-Keys)
  tests/fixtures/ac01-baseline/hashes.json       Modify  Tool (9 Manager-Keys)
  tests/test_project_context_injection_render.py Modify  Hand-Pin _GOLDEN_CORPUS_SHA256 (:950)
  tests/test_opencode_v2_surface.py              Modify  Hand-Pin _FIXTURE_TREES (:5616-5620)
  standalone/agents/agent-meta-manager.md        Modify  Tool (Standalone)
  .meta-config/rebaseline-log.jsonl              Modify  Tool (Helper schreibt)
  tests/test_context_budgets.py                  Modify  _IST_FULL/_IST_COMPACT + neuer Re-Pin-Kommentar
  tests/test_ac01_render_identity.py             Modify  neuer Logblock mit §10e
```

Die Provider-Renders (`.claude/`, `.opencode/`, `.gemini/`, …) sind **generiert und
gitignoriert** (`.gitignore:13,15,35`) — nie committen, nie in `git status` erwarten (AC-22a).

## Übersicht

| # | Step | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | V0: Baseline, 8 Skips, §10-Nummerierung, Versionspins, Suite-Baseline | developer | — | V0-Protokoll (10 Schritte) |
| 2 | `doctor.py`: `SkippedCheck` + `detail` + `report_to_dict` | developer | 1 | AC-1/.2/.3/.10/.11/.12 |
| 3 | `cli_commands.py` + `sync.py`: Text-Format + `--strict-skips` + Exit-Neutralität | developer | 2 | AC-4/.5/.6/.7/.8/.9 |
| 4 | `docs/api/cli-reference.md`: Vertragsdoku | developer | 3 | AC-14 |
| 5 | Manager: §10b-Fix, §10c, §10d, Optimizer→§10e, 2.0.0 | developer | 4 | AC-16/.17/.18/.19/.20/.21 |
| 6 | Rebaseline-Zyklus: Hashes, Golden, Standalone, Digests, Budgets, Log | developer | 5 | AC-22/.23/.24 |
| 7 | Gates, Review, Secret-Scan, Commit, PR, CI, Merge | tester | 6 | AC-13/.15/.25/.26 |

---

### Task 1: V0 — Baseline, 8 Skips, §10-Nummerierung, Versionspins, Suite-Baseline

**Files:** Read-only; Protokoll im PR-Body.
**Agent:** developer
**Depends on:** —

**Interfaces:** Produces: V0-Protokoll mit Kopfzeile, Skip-Tabelle, Nummerierungs-/Versions-
Befund, Suite-Baseline, leerer `git status`-Baseline. Consumes: `sync.py --doctor/--check/
--validate/--render-standalone --check`, `measure_context_repin.py`, `grep`, `pytest`.

- [ ] Step 1: `git rev-parse HEAD` → gegen `abb08593` vergleichen; Abweichung als Drift notieren.
- [ ] Step 2: `python3 scripts/sync.py --doctor` — Kopfzeile **wörtlich** kopieren
      (erwartet `… | errors 0 | warnings 2 | infos 64 | … | skipped 8`).
- [ ] Step 3: `python3 scripts/sync.py --doctor --json` → `summary.skipped` zählen (8, alle
      `predicate`); die 8 IDs gegen `config/known-issues.yaml` auflösen (erwartet 3 ERROR /
      3 WARNING / 2 INFO). Zeilendrift 6–8 ist erwartet; die **ID** ist der Anker.
- [ ] Step 4: `grep -n "10c\.\|10d\.\|10e\." agents/1-generic/agent-meta-manager.md` und
      `grep -n "_OPTIMIZER_HEADING" tests/test_meta_optimizer_role.py` — bestätigt
      `§10c` = Optimizer (Kollision), `§10d`/`§10e` frei.
- [ ] Step 5: `grep -rn "1\.28\.4" tests/ agents/1-generic/agent-meta-manager.md` — erwartet
      Template + 3 Testpins (`test_test_environments_manager_recipe.py:29`,
      `test_meta_optimizer_role.py:790`, `test_release_checklist_texts.py:39`).
- [ ] Step 6: `python3 scripts/sync.py --check` und
      `python3 scripts/sync.py --render-standalone --check` als Vorher-Baseline (Exit 0).
- [ ] Step 7: `python3 scripts/measure_context_repin.py --profile full` **und**
      `--profile compact` als Budget-Baseline (nur lesen; `--profile` allein, kein `both`).
- [ ] Step 8: `python3 scripts/sync.py --validate` — Exit-Code und Findings **wörtlich** notieren
      (das ist die AC-15-Referenz vor und nach dem Rebaseline).
- [ ] Step 9: `python -m pytest -q --basetemp=.tmp/pytest-hygiene-1461` — Menge der
      fehlgeschlagenen Node-IDs wörtlich notieren (AC-26-Bezug; im Regelfall leer).
- [ ] Step 10: `rtk git status --porcelain` — leere Baseline notieren (AC-22a ist eine
      Mengengleichheit gegen die 22 Pfade).

**Akzeptanz:** V0-Protokoll vollständig; 8 Skips mit 3/3/2 bestätigt; keine Dateiänderung,
kein Commit.

---

### Task 2: `doctor.py` — `SkippedCheck`, kanonisches `detail`, additive JSON-Felder

**Files:** Modify `scripts/lib/doctor.py`, `scripts/lib/doctor_formats.py`,
`tests/test_doctor_runner.py`, `tests/test_doctor_fixtures.py`.
**Agent:** developer
**Depends on:** 1

**Interfaces:** Produces (IC-A1/A3):
`@dataclass(frozen=True) SkippedCheck(issue_id: str, reason: str, severity: str,
severity_source: str, provider: str)`;
`DoctorReport.skipped_detail: tuple[SkippedCheck, ...] = ()` als **letztes** Feld hinter `mode`;
`_run_entry(entry, base, findings, skipped, detail) -> None`;
`report_to_dict` → `summary.skipped_detail` (5 Felder) + `summary.skipped_by_severity`
(3 Buckets). `skipped` bleibt die Projektion
`tuple(sorted((s.issue_id, s.reason) for s in skipped_detail))`.
Consumes: `load_known_issues`, `_invalid_finding`, `_unavailable_finding`, `_effective_severity`
(nicht verwendet), `run_doctor` (`:266`, `:292-293`).

- [ ] Step 1: Tests (rot) in `tests/test_doctor_runner.py`:
      `test_skipped_detail_carries_severity_and_source` (registry-Fälle: 3 ERROR/3 WARNING/2 INFO;
      `severity_source == "registry"`), `test_skipped_detail_first_hit_wins` (doppelte
      `(id, reason)`-Paare ⇒ genau ein Eintrag), `test_unavailable_skip_is_runtime_info`
      (`severity="INFO"`, `severity_source="runtime"`), `test_skipped_is_a_projection_of_detail`
      (Mengen-Invariante, AC-2). In `tests/test_doctor_fixtures.py`: AC-38-Matrix um
      `skipped_detail`/`skipped_by_severity` erweitern (Health-Mode trägt `[]` und Nullen).
- [ ] Step 2: Rot-Beleg: `python -m pytest -q tests/test_doctor_runner.py
      tests/test_doctor_fixtures.py --basetemp=.tmp/pytest-hygiene-1461` (Attribut fehlt).
- [ ] Step 3: Implementieren: `SkippedCheck`; in `run_doctor` `detail: dict[tuple[str, str],
      SkippedCheck]` anlegen und an `_run_entry` durchreichen; **alle fünf** Add-Stellen schreiben
      `detail.setdefault((issue_id, reason), SkippedCheck(issue_id=…, reason=…, severity=…,
      severity_source=…, provider=…))`:
      `:228` `predicate` (registry-Severity), `:231` `detector-unavailable` (INFO, runtime),
      `:240` „nicht angewandt" (registry), `:266` `registry-invalid` (ERROR, runtime, nur wenn
      `f.issue_id`), `:293` `fixed-in` (registry). Abschließend
      `skipped = tuple(sorted((s.issue_id, s.reason) for s in skipped_detail))` und
      `skipped_detail = tuple(sorted(detail.values(), key=lambda s: (s.issue_id, s.reason)))`.
      **Kein** `strict_fails`; **keine** Änderung an `_unavailable_finding` (bleibt INFO).
- [ ] Step 4: `report_to_dict` additiv: `summary["skipped_detail"]` (fünf Felder je Objekt) und
      `summary["skipped_by_severity"] = {"ERROR": n, "WARNING": n, "INFO": n}`; `summary.skipped`
      unverändert (`:553`); `schema` unverändert; `print_doctor_json`-Docstring ergänzen, dass der
      Rückgabewert **keine** Exit-Quelle ist (Aufrufer verwirft ihn).
- [ ] Step 5: Grün: dieselbe Zielmenge; zusätzlich
      `python3 scripts/sync.py --doctor --json | python3 -c "…"` → 8 Objekte, `skipped_by_severity
      == {"ERROR": 3, "WARNING": 3, "INFO": 2}` (AC-1/.3). `git diff` auf
      `scripts/lib/doctor.py` zeigt keine Änderung an `_effective_severity`/`_doctor_apply_strict`.
- [ ] Step 6: Secret-Scan; Commit
      `feat(doctor): expose skipped-check severity in the report`.

**Akzeptanz:** AC-1/.2/.3/.10/.11/.12 grün; `DoctorReport(findings, (), 1, "9.9.9")` konstruiert
weiter; `summary.total` bleibt 66; 0 zusätzliche Findings.

---

### Task 3: `cli_commands.py` + `sync.py` — Text-Format, `--strict-skips`, Exit-Neutralität

**Files:** Modify `scripts/sync.py`, `scripts/lib/cli_commands.py`, `tests/test_doctor_cli.py`.
**Agent:** developer
**Depends on:** 2

**Interfaces:** Produces (IC-A2/A4/A5): `_print_doctor_text` Kopfzeile mit
`| skipped <s> (ERROR a, WARNING b, INFO c)` und je eine Zeile
`  skipped <SEVERITY:7> <issue_id> (<reason>)` (Severity absteigend, dann `issue_id`);
`--doctor --strict-skips` (bool, Default False) als `parser.add_argument` in `scripts/sync.py`
(Stray-Flag-Prüfung in `_validate_doctor_flags`); Anwendung auf
`_unavailable_finding` (INFO → WARNING, `severity_registry` bleibt `""`).
`_doctor_exit_code` **unverändert**. Consumes: `report.skipped_detail` (T2),
`_doctor_apply_strict`, `args.strict` (`:1751`).

- [ ] Step 1: Tests (rot) in `tests/test_doctor_cli.py`: `test_header_reports_skip_severity_mix`
      (AC-4 exakte Zeile), `test_skip_lines_are_sorted_and_padded` (8 Zeilen, 7-Zeichen-Padding,
      drei benannte ERROR-IDs), `test_skips_do_not_change_exit_code` (AC-6: drei ERROR-Skips,
      kein Finding ⇒ `0` für `strict=True/False`), `test_detector_unavailable_stays_info`
      (AC-7), „`test_strict_skips_opt_in_raises_unavailable`" (AC-8: mit Flag WARNING + `--strict`
      ⇒ 1, ohne `--strict` ⇒ 0), `test_registry_invalid_unchanged` (AC-9: 0/2, auch mit Flag).
- [ ] Step 2: Rot-Beleg: `python -m pytest -q tests/test_doctor_cli.py
      --basetemp=.tmp/pytest-hygiene-1461` (Kopfzeile ohne Severity-Segment, Flag unbekannt).
- [ ] Step 3: `_print_doctor_text`: Kopfzeile um
      `" | skipped {} (ERROR {}, WARNING {}, INFO {})"` erweitern (immer, auch bei 0); nach den
      Finding-Blöcken die Skip-Zeilen ausgeben, Fallback bei fehlendem `skipped_detail` auf
      `skipped <s> (ERROR 0, WARNING 0, INFO 0)`; Kommentar „a run that skipped an
      ERROR-severity check may not read as unqualified clean". **Kein** `strict`-Zusatz.
- [ ] Step 4: Flag: `--strict-skips` in `scripts/sync.py` neben `--strict` registrieren (nur mit
      `--doctor` gültig, Muster der bestehenden doctor-only Flags, inkl. Stray-Check in
      `_validate_doctor_flags`); bei gesetztem Flag `_doctor_apply_strict`
      **nach** dem Lauf die `doctor.detector-unavailable`-Findings auf `Severity.WARNING` heben
      (`severity_registry` bleibt `""`), sodass die bestehende `--strict`-Regel greift.
      `_doctor_exit_code` **nicht** anfassen.
- [ ] Step 5: Grün: Zielmenge + `tests/test_doctor_runner.py`; `python3 scripts/sync.py --doctor`
      (Exit wie V0), `--doctor --strict` (Exit 1, Ursache nur die 2 WARNING-Findings, AC-5),
      `--doctor --strict --strict-skips` (Exit 1, AC-8).
- [ ] Step 6: Secret-Scan; Commit
      `feat(doctor): print skip severity and add the strict-skips opt-in`.

**Akzeptanz:** AC-4/.5/.6/.7/.8/.9 grün; Exit ohne Flag exakt wie V0.

---

### Task 4: `docs/api/cli-reference.md` — Vertragsdoku

**Files:** Modify `docs/api/cli-reference.md` (`:158-191`).
**Agent:** developer
**Depends on:** 3

**Interfaces:** Produces: dokumentierter Vertrag für `summary.skipped_detail` (5 Felder),
`summary.skipped_by_severity` (3 Buckets), das gepolsterte Textformat, `--strict-skips`
(Default aus, Wirkung, Deprecation-Notiz „next minor") und `detector-unavailable` = INFO ohne
Flag. Consumes: tatsächliches Ausgabeformat aus Task 2/3.

- [ ] Step 1: Rot-Beleg: `grep -c "skipped_detail\|strict-skips" docs/api/cli-reference.md` → 0.
- [ ] Step 2: Abschnitt ergänzen: Skip-Sichtbarkeit ohne Exit-Wirkung (Q1), JSON-Beispiel,
      Textformat-Beispiel (Kopfzeile + eine Skip-Zeile), Flag-Tabelle mit `--strict-skips`
      (Default `false`, hebt runtime-Skips auf WARNING, Deprecation „wird in der nächsten Minor
      zum Default"), Hinweis `schema` bleibt `doctor-findings-v1`.
- [ ] Step 3: Grün: `grep -c` > 0; die genannten Feldnamen stimmen mit
      `report_to_dict` aus Task 2 überein (`severity_source`, `provider`).
- [ ] Step 4: Secret-Scan; Commit `docs(cli): document skip detail and the strict-skips flag`.

**Akzeptanz:** AC-14 grün.

---

### Task 5: Manager — §10b-Fix, §10c, §10d, Optimizer→§10e, Version 2.0.0

**Files:** Modify `agents/1-generic/agent-meta-manager.md`, `tests/test_meta_doctor_role.py`,
`tests/test_meta_optimizer_role.py`, `tests/test_test_environments_manager_recipe.py`,
`tests/test_release_checklist_texts.py`.
**Agent:** developer
**Depends on:** 4

**Interfaces:** Produces (IC-B1/B2/B3): `§10c` Clean Handover (Gate-Reihenfolge `--validate` →
`--check` → `--doctor --json [--strict]` → Triage; Clean-Definition; Pflichtangaben
`findings.total/errors/warnings/infos`, `skipped`, `skipped_by_severity`, Skip-IDs; Klarstellung
„Skips sind exit-neutral"); `§10d` Triage & Upstream (sieben Zeilen, Opt-in-Notiz, Evidenzregel,
`fix_owner`-Tabelle mit allen vier Werten); Optimizer `§10c` → `§10e` (Text unverändert);
`§10b` ≤ 16 Zeilen mit korrigierter Skip-Semantik; Version `2.0.0`.
Consumes: `config/known-issues.yaml:40` (`fix_owner`-Enum), `doctor_registry.py:352-353`.

- [ ] Step 1: Tests (rot): `tests/test_meta_doctor_role.py` — §10c/§10d existieren unbedingt
      (nicht in `{{#if}}`), Gate-Reihenfolge, sieben Triage-Zeilen, vier `fix_owner`-Werte;
      §10b-Body ≤ 16 Zeilen (`:274`) und Provider-Literal-Baseline 8 (`:224`) bleiben.
      `tests/test_meta_optimizer_role.py` — `_OPTIMIZER_HEADING` (`:338`) auf
      `## 10e. Optimizer-Vorschläge anwenden (Advisory Mode)`; Versionspin `:790` und Testname
      `:788` auf `_2_0_0`. `tests/test_test_environments_manager_recipe.py` — Versionspin `:29`,
      Testname `:28`. `tests/test_release_checklist_texts.py` — Versionspin `:39`.
- [ ] Step 2: Rot-Beleg: die vier Testdateien
      (`--basetemp=.tmp/pytest-hygiene-1461`) — §10c/§10d fehlen, Version ist `1.28.4`.
- [ ] Step 3: Template: `version: "2.0.0"`; §10b-Bullet `:318` ersetzen durch **eine** Zeile mit
      den vier Skip-Gründen (`predicate`, `detector-unavailable`, `fixed-in`,
      `registry-invalid`), der Aussage `severity_registry == ""` = synthetischer Check und
      „Skips sind exit-neutral"; `§10c`/`§10d` unbedingt nach §10b einfügen; den bisherigen
      Optimizer-Abschnitt auf `## 10e. …` umnummerieren, **Text unverändert**.
- [ ] Step 4: Tests anpassen: `_OPTIMIZER_HEADING` + aktuelle Assertions-/Docstring-Texte
      (`:506,516,521,527,547,551,626`); Versionspins/-namen in den drei Dateien. **Nicht**
      anfassen: datierte Logblöcke in `test_context_budgets.py`/`test_ac01_render_identity.py`/
      `test_template_slimming_equivalence.py` (AC-20).
- [ ] Step 5: Grün: die vier Testdateien; `python3 scripts/sync.py --check` — **erwartet rot**
      (Golden/Hashes bis Task 6); `§10b`-Zeilenzahl per `sed -n` gegenprüfen.
- [ ] Step 6: Secret-Scan; Commit
      `feat(manager): add the clean-handover contract and bump to 2.0.0`.

**Akzeptanz:** AC-16/.17/.18/.20/.21 grün; AC-19(a) dokumentiert (Repo-Render ohne
Optimizer-Sektion), AC-19(b) über Template + synthetischen Render in Task 7 geprüft.

---

### Task 6: Rebaseline-Zyklus — Hashes, Golden, Standalone, Digests, Budgets, Log

**Files:** Modify `tests/fixtures/slimming-golden/agent-meta-manager.md`,
`.meta-config/generated-file-hashes.json`, `tests/fixtures/ac01-baseline/hashes.json`,
`tests/test_project_context_injection_render.py`, `tests/test_opencode_v2_surface.py`,
`standalone/agents/agent-meta-manager.md`, `.meta-config/rebaseline-log.jsonl`,
`tests/test_context_budgets.py`, `tests/test_ac01_render_identity.py`.
**Agent:** developer
**Depends on:** 5

**Interfaces:** Produces: konsistente Pin-Artefakte für Manager `2.0.0` — 3 Manager-Keys in
`generated-file-hashes.json`, 9 in `ac01-baseline/hashes.json`, Golden, Standalone,
`_GOLDEN_CORPUS_SHA256`, `_FIXTURE_TREES`, ein neuer Rebaseline-Logblock, gemessene
`_IST_FULL`/`_IST_COMPACT`. Consumes: `scripts/rebaseline.py`
(`--check-only`/`--reason`, `CLASS_ALLOWLIST`), `scripts/measure_context_repin.py --profile`,
Modul-Helfer für die zwei Digest-Literale.

- [ ] Step 1: Rot-Belege: `python3 scripts/sync.py --check` (Exit ≠ 0, Manager-Drift bzw.
      Hash-Manifest); `python3 scripts/sync.py --render-standalone --check` (≠ 0);
      `python -m pytest -q tests/test_ac01_render_identity.py
      tests/test_project_context_injection_render.py tests/test_opencode_v2_surface.py
      --basetemp=.tmp/pytest-hygiene-1461` (Digest-Rot).
- [ ] Step 2: `python3 scripts/rebaseline.py --check-only --reason "#1461 manager 2.0.0"` —
      Diff-Gate lesen: erwartet 3 + 9 Manager-Keys, Golden, Standalone, Log; jede andere Datei
      ⇒ STOP.
- [ ] Step 3: `python3 scripts/rebaseline.py --reason "#1461: add clean-handover contract and
      bump manager to 2.0.0"` — Exit 0; danach `rtk git status --porcelain` prüfen (22-Pfad-
      Menge, AC-22a). `.meta-config/rebaseline-log.jsonl` wird vom Helper geschrieben und ist
      Teil der 22.
- [ ] Step 4: Hand-Pins berechnen, nicht raten: `_GOLDEN_CORPUS_SHA256`
      (`test_project_context_injection_render.py:950`, Modul-Helfer) und `_FIXTURE_TREES`
      (`test_opencode_v2_surface.py:5616-5620`); nur die Literale ersetzen.
- [ ] Step 5: Budgets messen und neu pinnen: `python3 scripts/measure_context_repin.py
      --profile full` und `--profile compact`; die ausgegebenen Blöcke in
      `tests/test_context_budgets.py` einsetzen (`_IST_FULL` bzw. `_IST_COMPACT`) und **einen
      neuen** Re-Pin-Kommentar mit Delta-Liste ergänzen (alte Logblöcke bleiben, AC-20).
- [ ] Step 6: In `tests/test_ac01_render_identity.py` **einen neuen** Logblock mit `§10e`
      ergänzen; die historischen Blöcke `:191,208,215` unverändert lassen.
- [ ] Step 7: Grün: `sync.py --check` Exit 0; `--render-standalone --check` Exit 0;
      `pytest -q tests/test_context_budgets.py tests/test_ac01_render_identity.py
      tests/test_template_slimming_equivalence.py tests/test_project_context_injection_render.py
      tests/test_standalone_export_in_sync.py tests/test_opencode_v2_surface.py
      --basetemp=.tmp/pytest-hygiene-1461`.
- [ ] Step 8: Secret-Scan; Commit
      `chore: rebaseline the manager render, hashes and budgets`.

**Akzeptanz:** AC-22/.23/.24 grün; `git status --porcelain` zeigt **genau** die 22 Pfade;
Provider-Renders erscheinen nicht.

---

### Task 7: Gates, Review, Secret-Scan, Commit, PR, CI, Merge

**Files:** Read-only; PR-Anlage.
**Agent:** tester (Gates), `code-reviewer`, `validator`, `git` (Push/Merge)
**Depends on:** 6

**Interfaces:** Produces: grüner PR gegen `main`, gemergt als Merge-Commit, `Closes #1461`.
Consumes: Branch `fix/hygiene-1461-doctor-skips-2026-12-05`.

- [ ] Step 1: AC-15: `python3 scripts/sync.py --validate` → Exit-Code und Findings **wörtlich
      identisch** zu V0 (vor und nach dem Rebaseline).
- [ ] Step 2: AC-13: `python -m pytest -q tests/test_doctor_cli.py tests/test_doctor_runner.py
      tests/test_doctor_health.py tests/test_doctor_fixtures.py
      tests/test_known_issues_registry.py --basetemp=.tmp/pytest-hygiene-1461` — grün, die zwei
      ehemaligen INFO-Pins (`test_doctor_runner.py:205`, `:514`) bleiben INFO.
- [ ] Step 3: AC-25: `python -m pytest -q tests/test_meta_doctor_role.py
      tests/test_meta_optimizer_role.py tests/test_test_environments_manager_recipe.py
      tests/test_release_checklist_texts.py tests/test_context_budgets.py
      tests/test_ac01_render_identity.py tests/test_template_slimming_equivalence.py
      tests/test_project_context_injection_render.py tests/test_standalone_export_in_sync.py
      tests/test_opencode_v2_surface.py --basetemp=.tmp/pytest-hygiene-1461` — grün
      (`test_template_slimming_equivalence.py` wird **ausgeführt, nicht geändert**).
- [ ] Step 4: AC-26: `python -m pytest -q --basetemp=.tmp/pytest-hygiene-1461` — die Menge der
      fehlgeschlagenen Node-IDs ist **gleich** der V0-Menge (im Regelfall leer).
- [ ] Step 5: AC-22a/AC-12: `rtk git status --porcelain` → Mengengleichheit mit den 22 Pfaden
      (keine zusätzliche, keine fehlende Zeile); `python3 scripts/consistency-check.py --changed`
      → Exit 0, 0 Findings.
- [ ] Step 6: `code-reviewer`-Lauf + `validator`-DoD; Findings beheben oder als Blocker melden.
- [ ] Step 7: Secret-Scan (`scripts/lib/secrets.py::scan_for_secrets`) gegen den staged Diff.
- [ ] Step 8: Commit
      `feat(doctor): surface skipped checks and add the manager handover contract`
      (enthält alle 22 Dateien; Body nennt `Closes #1461`, die Größenabweichung und AC-22a).
- [ ] Step 9: Push `git push -u origin fix/hygiene-1461-doctor-skips-2026-12-05`; PR
      `gh pr create --base main --head fix/hygiene-1461-doctor-skips-2026-12-05`; Body:
      Zusammenfassung, `**Spec:** docs/specs/2026-12-05-doctor-skip-visibility-manager-handover-spec.md`,
      Plan-Pfad, `Closes #1461`, **22-Dateien-Abweichung (zwei Dateien über dem L-Band) mit
      ADR-8-Begründung**, V0-Kopfzeile,
      AC-22a-Mengengleichheit, Hinweis „Skips sind exit-neutral; `--strict-skips` ist opt-in und
      deprecated in der nächsten Minor".
- [ ] Step 10: CI abwarten; **rot ⇒ genau ein Fix-Versuch**, danach STOP + Meldung.
- [ ] Step 11: `gh pr merge --merge`; `main` grün verifizieren
      (`gh run list --branch main --limit 1`).

**Akzeptanz:** AC-13/.15/.25/.26 grün; 22-Pfad-Menge exakt; PR gemergt als echter Merge-Commit;
#1461 geschlossen.

---

## Tests to run (not modified) — zählen nicht in die 22

Diese Dateien werden **ausgeführt**, aber **nicht geändert** (Spec §Dateiliste):

| Test | Warum ausgeführt | Gate |
|---|---|---|
| `tests/test_doctor_health.py` | Health-Mode muss `[]`/Nullen tragen (IC-A3) | T7 Step 2 (AC-13) |
| `tests/test_known_issues_registry.py` | Registry bleibt byte-gleich, Severities 3/3/2 | T7 Step 2 (AC-13) |
| `tests/test_template_slimming_equivalence.py` | Golden-Äquivalenz über alle Rollen, historische Logblöcke | T6 Step 7 / T7 Step 3 (AC-25) |

Zusätzlich read-only aufgerufen (kein Test, keine Dateiänderung): `scripts/sync.py --check`,
`--render-standalone --check`, `--validate`, `--doctor [--json|--strict|--strict-skips]`,
`scripts/consistency-check.py --changed`, `scripts/measure_context_repin.py --profile full|compact`,
`scripts/rebaseline.py --check-only`.

## Gates (Kurzmatrix)

| Gate | Kommando | Erwartet |
|---|---|---|
| Doctor-Unit | `pytest -q tests/test_doctor_{cli,runner,health,fixtures}.py tests/test_known_issues_registry.py --basetemp=.tmp/pytest-hygiene-1461` | grün (AC-13) |
| Manager-Pins | `pytest -q tests/test_meta_doctor_role.py tests/test_meta_optimizer_role.py tests/test_test_environments_manager_recipe.py tests/test_release_checklist_texts.py --basetemp=.tmp/pytest-hygiene-1461` | grün (AC-18/.20/.21) |
| Render-Sync | `python3 scripts/sync.py --check` | Exit 0, kein Manager-Drift (AC-22) |
| Standalone | `python3 scripts/sync.py --render-standalone --check` | Exit 0 (AC-24) |
| Validate | `python3 scripts/sync.py --validate` | identisch zu V0 (AC-15) |
| Consistency | `python3 scripts/consistency-check.py --changed` | Exit 0, 0 Findings |
| Budgets | `pytest -q tests/test_context_budgets.py --basetemp=.tmp/pytest-hygiene-1461` | grün, beide Profile (AC-23) |
| Vollsuite | `pytest -q --basetemp=.tmp/pytest-hygiene-1461` | Fehlermenge == V0 (AC-26) |

**Basetemp-Regel:** immer `--basetemp=.tmp/pytest-hygiene-1461`. **Niemals `/tmp`** (voller
tmpfs), **niemals** ein Pfad außerhalb der konfigurierten `temp-root`, sofern nicht `.tmp`.
`.tmp/` ist der tmp-sink (`project.yaml:397-400`) und gitignored (`.gitignore:34`).

## Risiken / Abbruch-Trigger

| Trigger | Aktion |
|---|---|
| V0 zeigt nicht 8 Skips / nicht 3/3/2 | STOP, Messung im PR-Body korrigieren (Drift) |
| `_doctor_exit_code` müsste geändert werden | STOP — Q1 verbietet es; Ursache klären |
| Ein Skip erzeugt ein Finding | STOP (AC-11: `summary.total` bleibt 66) |
| `--check`-Diff enthält eine 22. Datei | STOP; Scope-Verletzung (AC-22a) |
| Rebaseline-Helper verweigert `slimming-golden` | Golden per `--expect` freigeben, **nicht** breit |
| `§10b` > 16 Zeilen | STOP, Bullet kürzen (AC-18) |
| Budget-Ceiling reißt trotz Re-Pin | STOP (R3), Delta im Kommentar prüfen |
| CI nach einem Fix-Versuch rot | STOP, Logs melden |
| Secret-Scan-Finding | Commit blockiert, manuelle Klärung |

Akzeptierte Grenzen: R1 (`--strict-skips` bleibt aus, bis die nächste Minor ihn zum Default
macht — Deprecation-Notiz in Doku **und** Manager ist Pflicht), R5 (wer nur `summary.errors`
liest, kann Skips übersehen — die Text-Summary nennt sie immer), R7 (22-Dateien-PR, zwei Dateien
über dem L-Rand, ADR-8).

## Self-Review

- **AC-Abdeckung (26):** AC-1/.2/.3/.10/.11/.12 → T2; AC-4/.5/.6/.7/.8/.9 → T3; AC-14 → T4;
  AC-16/.17/.18/.19/.20/.21 → T5; AC-22/.23/.24 → T6; AC-13/.15/.25/.26 → T7. Jedes AC hat
  einen Task und einen benannten Test bzw. ein benanntes Kommando.
- **Rollen:** T1–T6 `developer` (in `allowed_agents` der `implement`-Stage), T7 `tester` (Gate)
  + `code-reviewer`/`validator` (Review). Kein Task ohne Agent.
- **Ownership:** 22 Dateien, jede genau einem Task zugeordnet; keine Datei in zwei Tasks, keine
  Parallelgruppe. Die drei „Tests to run (not modified)"-Dateien sind explizit ausgenommen.
- **Interfaces:** jeder Task nennt Produces/Consumes mit Datei, Symbol, Signatur; keine leeren
  `Interfaces:`-Blöcke.
- **Rot-Belege:** T2 Step 2, T3 Step 2, T4 Step 1, T5 Step 2, T6 Step 1 beobachten je einen
  echten Fehlschlag vor der Änderung.
- **Keine Platzhalter:** jede Datei, jedes Symbol, jede Commit-Message ausgeschrieben.
- **`pipeline_stages`:** `implement: 2` ist **int** (`pipelines.parse_plan_ref` castet `int(v)`)
  und verweist auf Task 2 (`developer`).
- **Größenabweichung:** 22 Dateien, zwei über der L-Obergrenze; im Kopf, in den Global
  Constraints und im PR-Body benannt (ADR-8), nicht stillschweigend umklassifiziert.
- **Traceability:** `**Spec:**`-Pfad (Validator prüft `(project_root / ref).exists()`,
  `consistency/spec_plan.py:409-431`) + `spec-id` im Frontmatter und im Kopf.

## Umsetzungsstand

- [x] **PR #1469** — `fix/hygiene-1461-doctor-skips-2026-12-05`, 22 Dateien (T1–T7) — **offen, nicht gemergt**
  - [x] T1 V0-Protokoll (8 Skips, §10-Nummerierung, Versionspins, Suite-Baseline)
  - [x] T2 `doctor.py`/`doctor_formats.py` Skip-Detail + additive JSON-Felder (AC-1/2/3/10/11/12)
  - [x] T3 `cli_commands.py` Text-Format + `--strict-skips` (AC-4–AC-9)
  - [x] T4 `docs/api/cli-reference.md` (AC-14)
  - [x] T5 Manager §10b-Fix + §10c/§10d + §10e + 2.0.0, DoD-Korrektur 2.0.1 (AC-16–AC-21)
  - [x] T6 Rebaseline-Zyklus (2. Zyklus nach der §10b/§10c/§10d-Korrektur, manager 2.0.1) + Budget-Re-Pin (AC-22/23/24)
  - [x] T7 Gates + Review + Secret-Scan + PR + Merge (`Closes #1461`) — PR #1469 offen, Merge steht aus

**Bekannte Rotstelle (vorbestehend, nicht durch #1461 verursacht):**
`tests/test_ac_b14_dry_run_writes_nothing` ist auch auf dem Basis-Commit rot; sie gehört nicht zur
Fehlermenge dieses PRs und wird im PR-Body als V0-Baseline geführt (AC-26 vergleicht gegen die
V0-Menge).

**Nachbesserung Rev. 1.6 (DoD-Fix, Patch-Bump 2.0.0 → 2.0.1):** §10b nennt die vier Skip-Gründe und `severity_source="runtime"`;
§10c trägt die Gate-Reihenfolge (`--validate` → `--check` → `--doctor --json [--strict]` → Triage)
und die Evidenzregel, §10d die 7-Zeilen-Triage, die `--strict-skips`-Deprecation und die
`fix_owner`-Tabelle; `_IST_FULL`/`_IST_COMPACT` sind gemessen neu gepinnt; Golden, Standalone,
Hash-Manifeste, `_FIXTURE_TREES`, `_GOLDEN_CORPUS_SHA256` und der Rebaseline-Log-Eintrag folgen
dem neuen Manager-Body (22 Dateien, zwei über dem L-Band, ADR-8).

## Trace

| Feld | Wert |
|---|---|
| Spec | docs/specs/2026-12-05-doctor-skip-visibility-manager-handover-spec.md (Rev. 1.6, APPROVED) |
| Spec-ID | `SPEC-doctor-skip-visibility-manager-handover-2026-12-05` |
| Plan | docs/plans/2026-12-05-doctor-skip-visibility-manager-handover-plan.md |
| Basis | `abb08593` (V0-Basis); Branch von `origin/main` |
| Issue → PR | #1461 → ein PR (`Closes #1461`) |
| Dateien | 22 modifiziert (+3 ausgeführt, nicht geändert) |
| Klasse | L — Bounded; 22 Dateien, zwei über der L-Obergrenze, Abweichung akzeptiert (ADR-8) |
| Kein Diff | `VERSION`, `CHANGELOG.md`, `config/known-issues.yaml`, `agents/1-generic/meta-doctor.md`, `config/project-config.schema.json` |
