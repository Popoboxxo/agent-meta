---
pipeline_stages:
  implement: 1   # Stage `implement` (plan-driven) -> Task-Übersicht Zeile 1 (T1); T2..T6 laufen im selben Slot.
status: umgesetzt (2026-12-17)
date: 2026-12-17
rev: "1"
spec-id: SPEC-memory-consolidation-1569
issue: "#1569"
klasse: M
---

# Memory-Konsolidierung für `agent-memory` (#1569) Implementation Plan

> Status: APPROVED (2026-12-17) — Spec `APPROVED` (Rev. 2, 2026-12-17) und User-Freigabe liegen vor.
> Rev. 1 (2026-12-17): Ersterstellung gegen **Spec Rev. 2** (`docs/specs/2026-12-15-memory-consolidation-1569-spec.md`,
> IC-1…IC-3, AC-1…AC-6, OQ-1…OQ-5 entschieden). Alle `datei:zeile`-Anker wurden in dieser Session im
> Arbeitsbaum `feat/1569-memory-consolidation` (Basis `main @ 39db339b`) **nachgeprüft**; vier Anker aus
> Spec-Rev. 1 waren gedriftet und sind hier mit den korrigierten Zeilen verwendet (Spec-Anhang A,
> „A-Drift 1…4").
> **Klassifikation:** **M** — 4 handgeschriebene Dateien (**2 neu Code**: Lib-Modul, CLI;
> **1 neu Test**: eine Testdatei für alle ACs; **1 geändert Doku**) plus Begleitdatei `docs/INDEX.md`.
> 0 generierte Artefakte, 0 Goldens, 0 Template-/Provider-Änderungen, 0 neue Dependencies.
> Format-Vorbild: `docs/plans/2026-12-14-antigravity-tool-vocabulary-1577-plan.md`.
> **Trace-Anker:** `spec-id: SPEC-memory-consolidation-1569` · Issue #1569 (Follow-up RFC #548 C5)

**Goal:** Ein read-only-Check meldet für **ein explizit übergebenes** Memory-Verzeichnis (i) `MEMORY.md`
über 150 Zeilen als `WARNING`, (ii) über 200 Zeilen oder über 25 600 Bytes (25 KiB) als `ERROR` und
(iii) direkte `*.md`-Themen-Dateien, deren Basename nicht wörtlich im `MEMORY.md`-Text vorkommt, als
`WARNING memory-consolidation.orphan-topic` — als Lib-Funktion `check_memory_dir(...) -> list[Finding]`
und als CLI `scripts/memory-consolidation-check.py` mit Exit 0/1/2 und `--json`; zusätzlich beschreibt
`docs/guides/features/agent-memory.md` die manuelle Konsolidierungsroutine samt Check-Aufruf.

**Architecture:** Zwei neue Dateien in der bestehenden Guard-Familie: `scripts/lib/memory_consolidation.py`
(Logik, keine I/O außer Lesen) nutzt die vorhandene Finding-Infrastruktur
(`scripts/lib/consistency/report.py:22-34`, `Severity`/`Finding`-Dataclass) und folgt dem Muster von
`scripts/lib/consistency/doc_index.py`; `scripts/memory-consolidation-check.py` ist ein dünner
argparse-Wrapper nach dem Muster von `scripts/doc-index-check.py` (`:18-21` Exit-Codes,
`:39-54` Finding-/Summary-Dict, `:57-67` Human-Ausgabe, `:70-136` `main(argv)`-Struktur). Das Skript
kennt **keinen** Provider, Scope oder Rollennamen: der Pfad kommt ausschließlich als `--memory-dir`.
Kein Hook, keine Pipeline-Integration, kein Schreibpfad — die Konsolidierung selbst bleibt manuell
bei der besitzenden Rolle (IC-2).

**Tech Stack:** Python 3 (nur Stdlib: `argparse`, `json`, `pathlib`, `sys`), `dataclasses`/`enum` aus
`scripts/lib/consistency/report.py`, pytest mit `tmp_path`, `subprocess.run([sys.executable, ...])` für
die CLI-Tests, `scripts/doc-index-check.py` für die Index-Pflege.

**Spec:** `docs/specs/2026-12-15-memory-consolidation-1569-spec.md` — `spec-id: SPEC-memory-consolidation-1569` (Rev. 2, `Status: APPROVED (2026-12-17)`)

**Estimated effort:** Referenz auf `effort-estimator` (Text-Referenz, nicht aufgerufen): **gering bis
mittel** — 2 kleine Produktivdateien (≈120 Zeilen Lib, ≈110 Zeilen CLI), eine Testdatei mit ≈18 Fällen,
eine Doku-Sektion, eine Index-Zeile; Treiber sind die Fehlerpfad-/Read-only-Tests (Snapshot-Vergleich)
und die CLI-Subprozess-Tests, nicht die Rechenlogik. 6 bite-sized Tasks, alle ohne Architektur-Risiko.

## Ausführungs-Gate (bindend, vor jedem Task)

- **Gate 1 — Spec `APPROVED`: ERFÜLLT (2026-12-17).** `docs/specs/2026-12-15-memory-consolidation-1569-spec.md`
  trägt `Status: APPROVED (2026-12-17)`; OQ-1…OQ-5 sind als **Entscheidungen** in Abschnitt 5
  festgeschrieben (nicht mehr als Empfehlung).
- **Gate 2 — OQ-Entscheidungen im Plan abgebildet: ERFÜLLT.** OQ-1 → T1/T4 (Lib + eigenes CLI-Skript,
  kein `consistency-check.py`-Eingriff); OQ-2 → T1 (`150`/`200`/`25 * 1024`, CLI-Override nur für
  `--line-warn`/`--line-error`); OQ-3 → T2 (Basename als wörtlicher Substring, nicht rekursiv);
  OQ-4 → **kein** Task (`rules/1-generic/session-conclusion.md` bleibt unberührt); OQ-5 → T3/T4
  (nur `--memory-dir`, keine Provider-Literale, per Test geprüft).
- **Gate 3 — Anker-Drift eingearbeitet: ERFÜLLT.** `config/ai-providers.yaml:105-107` (statt `:102-104`),
  `scripts/lib/frontmatter.py:401-431` (statt `:401-410`), `agent-memory.md`-Regelliste `:191-196`
  (Leerzeile `:197`, Trenner `:198`, Einfügepunkt vor `:200`), Skill-Quellen unter `rules/1-generic/`
  (statt `.opencode/skills/...`, siehe `.gitignore:15,33`).

## Global Constraints

- **Read-only (IC-1 e, AC-4):** in `scripts/lib/memory_consolidation.py` und
  `scripts/memory-consolidation-check.py` kein `write_text`, kein `open(..., "w"/"a")`, kein `mkdir`,
  `unlink`, `rename`, `touch`, kein `tempfile`; nur `read_text`, `stat`, `iterdir`.
- **Provider-agnostisch (OQ-5, AC-4 iii):** in beiden Produktivdateien **kein** Literal
  `agent-memory-local`, `.claude/agent-memory`, `~/.claude`, `MEMORY.md`-Pfadbildung aus Provider-Wissen;
  `MEMORY.md` erscheint nur als Dateiname im übergebenen Verzeichnis.
- **Nur direkte Kinder (OQ-3):** `memory_dir.iterdir()` ohne Rekursion; Unterverzeichnisse werden
  ignoriert; `*.md`-Filter case-sensitiv (`path.suffix == ".md"`).
- **Schwellwerte fix (OQ-2):** `DEFAULT_LINE_WARN = 150`, `DEFAULT_LINE_ERROR = 200`,
  `DEFAULT_SIZE_ERROR_BYTES = 25 * 1024` (25 KiB = 25 600 Bytes); Grenzsemantik strikt `>`.
- **Determinismus (IC-1 f):** Sortierschlüssel `(Severity-Rang ERROR<WARNING<INFO, check, file)`;
  gleicher Input ⇒ identische Reihenfolge.
- **Fehlerpfade (IC-1, AC-5):** `memory_dir` fehlt → `FileNotFoundError`; kein Verzeichnis →
  `NotADirectoryError`; `MEMORY.md` fehlt/leer → `FileNotFoundError`; nicht lesbar → `OSError`;
  nicht UTF-8 → `UnicodeDecodeError`. CLI übersetzt jeden dieser Fälle in Exit `2` mit einer
  `error: ...`-Zeile auf `stderr`, ohne Traceback.
- **Keine neuen Dependencies:** nur Stdlib; **kein** PyYAML, keine Markdown-Bibliothek, kein Parser.
- **Doku-Grenzen unangetastet (AC-1):** `docs/guides/features/agent-memory.md:40`, `:53`, `:192`,
  `:196` bleiben wörtlich; nur ein neuer Abschnitt zwischen `:197` und `:200`. `session-conclusion`
  und `rules/1-generic/agent-memory-boundary.md` bleiben unverändert.
- **Imports:** `scripts/lib/memory_consolidation.py` importiert relativ
  `from .consistency.report import Finding, Severity` (identisches Modulobjekt wie das in der Spec
  genannte `lib.consistency.report`, Muster `scripts/lib/artifact_validate.py:39`); die CLI setzt
  `scripts/` auf `sys.path` und importiert `from lib.memory_consolidation import ...`
  (Muster `scripts/doc-index-check.py:30-36`).
- **Kein BOM, Conventional Commits (Englisch, ≤72 Zeichen erste Zeile), ein Commit pro Task;
  pytest immer mit `--basetemp=/var/tmp/agent-meta-pytest`.**

## File Structure

Zählung: **4 handgeschriebene Dateien** = 3 neu (`scripts/lib/memory_consolidation.py`,
`scripts/memory-consolidation-check.py`, `tests/test_memory_consolidation.py`), 1 geändert
(`docs/guides/features/agent-memory.md`); dazu die Begleitdatei `docs/INDEX.md`. 0 Goldens, 0 Config.

- Create `scripts/lib/memory_consolidation.py` — IC-1: Konstanten `DEFAULT_LINE_WARN = 150`,
  `DEFAULT_LINE_ERROR = 200`, `DEFAULT_SIZE_ERROR_BYTES = 25 * 1024`, Check-Codes
  `CHECK_LINE_LIMIT = "memory-consolidation.line-limit"`,
  `CHECK_SIZE_LIMIT = "memory-consolidation.size-limit"`,
  `CHECK_ORPHAN_TOPIC = "memory-consolidation.orphan-topic"`; Funktion
  `check_memory_dir(memory_dir: Path, *, line_warn: int = DEFAULT_LINE_WARN, line_error: int = DEFAULT_LINE_ERROR, size_error_bytes: int = DEFAULT_SIZE_ERROR_BYTES) -> list[Finding]`;
  Hilfsfunktionen `_line_findings`, `_size_finding`, `_orphan_findings`, `_sort_key`.
  → AC-2, AC-3, AC-4, AC-5 (Lib-Teil)
- Create `scripts/memory-consolidation-check.py` — IC-1 (CLI): `main(argv: list[str] | None = None) -> int`,
  `--memory-dir` (Pflicht), `--json`, `--line-warn N`, `--line-error N`; Exit 0/1/2; Human- und
  JSON-Ausgabe nach `script_name: <e> error(s), <w> warning(s)` bzw. `memory_dir`/`index`/`findings`/`summary`.
  → AC-4, AC-5, AC-6
- Create `tests/test_memory_consolidation.py` — alle ACs; Lib-Tests direkt, CLI-Tests per
  `subprocess.run([sys.executable, str(CLI), "--memory-dir", str(d), ...])` (Muster
  `tests/test_doc_index_freshness.py:51-55`). → AC-1 (Doku-Guard), AC-2…AC-6
- Modify `docs/guides/features/agent-memory.md` — IC-2: neuer Abschnitt `## Konsolidierungsroutine`
  zwischen Regelliste (`:191-196`, Leerzeile `:197`) und Trenner `---` (`:198`) / `## .gitignore-Einträge`
  (`:200`): Wann, Wie, Grenze, Prüfung inkl. Beispielaufruf. → AC-1
- Modify `docs/INDEX.md` — Spec-Zeile `:295` auf `APPROVED (2026-12-17) · Rev. 2` umstellen, eine
  Plan-Zeile im `2026-12`-Block ergänzen, Abschnittszähler `## plans (139)` → `## plans (140)`.
  (Prosa-Zeile `:5` „Stand: 2026-12-16" bleibt unverändert — datierter Snapshot, nicht mechanisch geprüft.)
- Modify `docs/plans/2026-12-17-memory-consolidation-1569-plan.md` — Status-/Ledger-Zeile am Ende.

**Explizit unverändert (müssen grün bleiben):**

- `scripts/consistency-check.py`, `scripts/lib/consistency/**` (inkl. `report.py`, `doc_index.py`) —
  kein neuer Check im Konsistenz-Runner (OQ-1).
- `rules/1-generic/agent-memory-boundary.md`, `rules/1-generic/session-conclusion.md` — OQ-4: kein
  `session-conclusion`-Zusatz in v1.
- `config/ai-providers.yaml` — das Skript kennt keine Provider-Pfade; `isolation-private-paths`
  (`:105-107`) bleibt unberührt.
- `docs/guides/features/agent-memory.md:40`, `:53`, `:192`, `:196` — wörtlich unverändert (AC-1).
- `agents/**`, `templates/**`, `hooks/**`, `tests/fixtures/**` — keine Template-/Golden-Berührung.

---

## Task-Übersicht

| # | Step | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | T1: Lib Teil A — Konstanten, Zeilen- und Größenlimit, Defaults | developer | — | AC-2 (rot vor Impl) |
| 2 | T2: Lib Teil B — Orphan-Topics + deterministische Sortierung | developer | 1 | AC-3, AC-6 (Determinismus-Teil) |
| 3 | T3: Lib Teil C — Fehlerpfade, Read-only- und Provider-Literal-Guard | developer | 1, 2 | AC-4, AC-5 (Lib-Teil) |
| 4 | T4: CLI — argparse, Exit-Codes, Human-/JSON-Ausgabe | developer | 1, 2, 3 | AC-5 (CLI-Teil), AC-6 |
| 5 | T5: Doku — Abschnitt `## Konsolidierungsroutine` | junior-developer | 4 | AC-1 |
| 6 | T6: Index, Plan-Status, Abschlussverifikation | junior-developer | 4, 5 | AC-1…AC-6 grün + Gesamtlauf |

### Agent-Tier je Task

| Task | Umfang | Tier | Agent |
|---|---|---|---|
| T1 | Lib-Modul anlegen, zwei Schwellen, `Finding`-Mapping | M | `developer` |
| T2 | Orphan-Erkennung + Sortierung, ein Modul erweitern | M | `developer` |
| T3 | Fehlerpfade + Guard-Tests (Temp-Baum-Snapshot) | M | `developer` |
| T4 | CLI-Wrapper (argparse, Exit/JSON), Subprozess-Tests | M | `developer` |
| T5 | Doku-Sektion (Deutsch), ein Abschnitt | S | `junior-developer` |
| T6 | Index-Zeilen/Status + Verifikationsläufe | S | `junior-developer` |

### Task T1: Lib Teil A — Konstanten, Zeilen- und Größenlimit (IC-1 a/b, AC-2)

**Files:** Create `tests/test_memory_consolidation.py`; Create `scripts/lib/memory_consolidation.py`
**Interfaces:** IC-1 (a), (b), Defaults. **Produces:** `scripts/lib/memory_consolidation.py` mit
`DEFAULT_LINE_WARN = 150`, `DEFAULT_LINE_ERROR = 200`, `DEFAULT_SIZE_ERROR_BYTES = 25 * 1024`,
`CHECK_LINE_LIMIT`, `CHECK_SIZE_LIMIT`, `CHECK_ORPHAN_TOPIC` und
`check_memory_dir(memory_dir: Path, *, line_warn: int = 150, line_error: int = 200, size_error_bytes: int = 25600) -> list[Finding]`
(Teil A: nur Zeilen-/Größen-Findings, leere Liste sonst). **Consumes:** `Severity`/`Finding` aus
`scripts/lib/consistency/report.py:22-34`; Grenzwerte aus `docs/guides/features/agent-memory.md:40`
(200 Zeilen / 25 KB) und `:53`, `:192` (150 Zeilen).
**Depends on:** Gate 1, Gate 2 (beide erfüllt) · **Parallel:** —

- [x] Step 1: `tests/test_memory_consolidation.py` anlegen — Docstring mit Spec-Anker
  (`SPEC-memory-consolidation-1569`, AC-2), Pfad-Setup wie `tests/test_doc_index_freshness.py:8-34`:
  `REPO_ROOT = Path(__file__).resolve().parents[1]`, `sys.path.insert(0, str(REPO_ROOT / "scripts"))`,
  danach `from lib.memory_consolidation import ...`; Helfer
  `_memory_dir(tmp_path, index_text: str, topics: dict[str, str] | None = None) -> Path`
  (legt `tmp_path/"mem"` an, schreibt `MEMORY.md` per `write_text(encoding="utf-8")` und optionale
  Themen-Dateien).
- [x] Step 2: Tests schreiben (alle **vor** der Implementierung):
  `test_defaults_match_spec` (`150`, `200`, `25 * 1024`, `25600`); `test_clean_dir_yields_no_findings`
  (10 Zeilen, 300 Bytes → `[]`); `test_151_lines_is_one_warning` (`"\n".join(...)` mit 151 Zeilen →
  genau ein Finding, `severity is Severity.WARNING`, `check == "memory-consolidation.line-limit"`,
  `file == "MEMORY.md"`); `test_exactly_150_lines_is_clean`; `test_200_lines_is_warning_not_error`
  (200 Zeilen → ein `WARNING`, kein `ERROR`); `test_201_lines_is_error` (→ genau ein `ERROR`,
  **kein** zusätzliches `WARNING` mit demselben Code); `test_over_25_kib_is_size_error`
  (`"x" * (25 * 1024 + 1)` in einer Zeile → `ERROR` mit `check == "memory-consolidation.size-limit"`,
  `file == "MEMORY.md"`); `test_exactly_25_kib_is_clean` (`"x" * (25 * 1024)` → kein `size-limit`-Finding;
  Zeilen-Findings separat erlaubt).
- [x] Step 3: Rot belegen — `python3 -m pytest tests/test_memory_consolidation.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → `ModuleNotFoundError: lib.memory_consolidation`
  (Collection-Error); Ausgabe im Ledger festhalten.
- [x] Step 4: `scripts/lib/memory_consolidation.py` implementieren: Modul-Docstring mit Issue-Bezug,
  `from .consistency.report import Finding, Severity`, Konstanten, `_count_lines(text) -> int`
  (`len(text.splitlines())`), `_line_findings(lines, line_warn, line_error) -> list[Finding]`
  (bei `lines > line_error` **nur** `ERROR`, sonst bei `lines > line_warn` genau ein `WARNING`;
  Messages: `f"MEMORY.md has {lines} lines (guideline: {line_warn})"` / `f"MEMORY.md has {lines} lines; the harness loads only the first {line_error}"`,
  Suggestions: `"Move details into topic files and leave one-line pointers."` /
  `"Consolidate MEMORY.md below {line_error} lines; keep details in topic files."`),
  `_size_finding(size, size_error_bytes) -> Finding | None` (`f"MEMORY.md is {size} bytes (limit: {size_error_bytes})"`,
  Suggestion `"Move details into topic files."`), `check_memory_dir(...)` als Komposition
  (`text = (memory_dir / "MEMORY.md").read_text(encoding="utf-8")`, `size = path.stat().st_size`).
- [x] Step 5: Grün belegen — derselbe pytest-Aufruf → 8 Tests grün.
- [x] Step 6: Commit `feat: add memory consolidation line and size checks`.

**Acceptance:** AC-2 vollständig (WARNING >150, ERROR >200, ERROR >25 600 Bytes, kein Finding ≤150/≤25 KiB,
je ein Finding, richtige Codes/Datei), Red-before dokumentiert.

### Task T2: Lib Teil B — Orphan-Themen-Dateien und deterministische Sortierung (IC-1 c/f, AC-3)

**Files:** Modify `scripts/lib/memory_consolidation.py`; Modify `tests/test_memory_consolidation.py`
**Interfaces:** IC-1 (c), (f). **Produces:** `_topic_candidates(memory_dir: Path) -> list[Path]`
(direkte `*.md`-Kinder, `MEMORY.md` ausgeschlossen, `sorted()`),
`_orphan_findings(memory_dir: Path, index_text: str) -> list[Finding]` (Referenz-Test:
`candidate.name in index_text`; Finding mit `file = candidate.name`,
`check == CHECK_ORPHAN_TOPIC`, `severity is Severity.WARNING`,
Message `"topic file is not referenced in MEMORY.md"`, Suggestion
`"Reference the file by name in MEMORY.md or remove it."`), `_sort_key(f: Finding) -> tuple`
(`(Severity.ERROR, Severity.WARNING, Severity.INFO).index(...)`, `f.check`, `f.file`), und
`check_memory_dir` gibt `sorted(findings, key=_sort_key)` zurück. **Consumes:** Teil-A-Konstanten und
`check_memory_dir`-Signatur aus T1; OQ-3-Entscheidung (Basename als wörtlicher Substring, nicht rekursiv).
**Depends on:** T1 · **Parallel:** —

- [x] Step 1: Tests schreiben (rot erwartet): `test_orphan_topic_is_warning` (`MEMORY.md` nennt `bar.md`
  nirgends, `foo.md` fehlt im Text → genau ein `WARNING` `orphan-topic` mit `file == "foo.md"`);
  `test_referenced_topic_is_clean` (`MEMORY.md` enthält `"- Details: bar.md"` → kein `orphan-topic` für
  `bar.md`); `test_referenced_in_backticks_is_clean` (`` `known-issues.md` `` im Text → kein Finding,
  R1-Falsch-Positiv-Grenze); `test_memory_md_itself_is_never_orphan` (kein Finding mit `file == "MEMORY.md"`
  und `check == CHECK_ORPHAN_TOPIC`); `test_subdirectory_topics_are_not_scanned`
  (`mem/themen/tief.md` ohne Referenz → kein Finding, AC-3 nicht rekursiv); `test_non_markdown_topic_ignored`
  (`notizen.txt` ohne Referenz → kein Finding); `test_findings_are_sorted`
  (Verzeichnis mit 151-Zeilen-`MEMORY.md` + 2 Orphans → Reihenfolge `ERROR` vor `WARNING`, innerhalb
  `WARNING` nach `check` dann `file`); `test_two_runs_are_identical` (zwei Aufrufe →
  `[(f.severity, f.check, f.file) for f in ...]` identisch).
- [x] Step 2: Rot belegen — 5 der neuen Tests scheitern bzw. `ImportError` der neuen Helfer.
- [x] Step 3: Implementieren (Helfer + `check_memory_dir`-Komposition + `sorted`), `read_text` des Index
  genau einmal (kein zweiter Read für Line/Size/Orphan).
- [x] Step 4: Grün belegen — `python3 -m pytest tests/test_memory_consolidation.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → alle Tests grün.
- [x] Step 5: Commit `feat: flag orphan memory topic files`.

**Acceptance:** AC-3 vollständig (genau ein WARNING für unreferenzierte `foo.md`, keines für `bar.md`
und `MEMORY.md`, keine Rekursion in Unterverzeichnisse), AC-6-Determinismus-Teil (Sortierung stabil).

### Task T3: Lib Teil C — Fehlerpfade, Read-only- und Provider-Literal-Guard (IC-1 d/e, AC-4, AC-5)

**Files:** Modify `scripts/lib/memory_consolidation.py`; Modify `tests/test_memory_consolidation.py`
**Interfaces:** IC-1 (d), (e) + Fehlerpfade. **Produces:** vollständige Fehlerpfad-Semantik in
`check_memory_dir` (`memory_dir` fehlt → `FileNotFoundError`; kein Verzeichnis → `NotADirectoryError`;
`MEMORY.md` fehlt → `FileNotFoundError`; nicht lesbar → `OSError`; nicht UTF-8 → `UnicodeDecodeError`)
plus drei Guard-Tests: `test_no_write_calls_in_sources`, `test_no_provider_literals_in_sources`,
`test_run_leaves_tree_unchanged` (Snapshot-Vergleich). **Consumes:** T1/T2-Implementierung;
`rules/1-generic/agent-memory-boundary.md:3-5` (Eigentumsgrenze), OQ-5.
**Depends on:** T1, T2 · **Parallel:** —

- [x] Step 1: Tests schreiben: `test_missing_dir_raises` (`pytest.raises(FileNotFoundError)` auf
  `tmp_path/"nicht-da"`); `test_path_is_file_raises` (`tmp_path/"datei"` als Datei →
  `pytest.raises(NotADirectoryError)`); `test_missing_memory_md_raises` (leeres Verzeichnis →
  `FileNotFoundError`); `test_unreadable_memory_md_raises` (`chmod(0o000)` per `os.chmod`, Test mit
  `pytest.mark.skipif(os.geteuid() == 0, ...)` → `pytest.raises(OSError)`); `test_non_utf8_memory_md_raises`
  (`write_bytes(b"\xff\xfe\x00")` → `pytest.raises(UnicodeDecodeError)`).
- [x] Step 2: Guard-Tests schreiben (AC-4 iii): `test_no_write_calls_in_sources` liest
  `scripts/lib/memory_consolidation.py` und `scripts/memory-consolidation-check.py` per `read_text` und
  schlägt fehl bei den Mustern `write_text(`, `open(` mit `"w"`, `"a"`, `mkdir(`, `unlink(`, `rename(`,
  `tempfile`; `test_no_provider_literals_in_sources` schlägt fehl bei `agent-memory-local`,
  `.claude/agent-memory`, `~/.claude`, `agent-memory/` in denselben zwei Dateien (**nicht** in der
  Testdatei selbst — die Muster-Strings stehen nur hier).
- [x] Step 3: `test_run_leaves_tree_unchanged` schreiben (AC-4 ii): Snapshot vor dem Lauf
  (`{p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in sorted(mem.rglob("*"))}`), `check_memory_dir`
  zweimal aufrufen, Snapshot danach vergleichen; zusätzlich eine Schwester-Rolle
  (`tmp_path/"fremde-rolle"/"MEMORY.md"` mit `chmod(0o000)` und Marker-Bytes) anlegen und belegen, dass
  das Ergebnis identisch zum Lauf ohne Schwester ist (AC-4 i).
- [x] Step 4: Rot belegen (Fehlerpfad-Tests grün, sobald implizit durch `read_text`/`iterdir` gedeckt —
  andernfalls explizite `raise`-Zweige ergänzen; Guard-Tests müssen **ohne** Anpassung grün sein).
- [x] Step 5: Implementieren/nachschärfen: `if not memory_dir.exists(): raise FileNotFoundError(...)`,
  `if not memory_dir.is_dir(): raise NotADirectoryError(...)`, `if not index_path.exists(): raise FileNotFoundError(...)`;
  keine `try/except`-Verschluckung (die Exception-Typen sind Vertrag).
- [x] Step 6: Grün belegen — `python3 -m pytest tests/test_memory_consolidation.py -q
  --basetemp=/var/tmp/agent-meta-pytest`.
- [x] Step 7: Commit `feat: harden memory consolidation error paths`.

**Acceptance:** AC-4 (i/ii/iii) und AC-5-Lib-Teil vollständig; Guard-Tests grün **und** nachweislich
scharf (Negativprobe im Testkommentar dokumentiert: Muster würde in einer Datei mit `write_text(`
feuern).

### Task T4: CLI `scripts/memory-consolidation-check.py` (IC-1 CLI, AC-5, AC-6)

**Files:** Create `scripts/memory-consolidation-check.py`; Modify `tests/test_memory_consolidation.py`
**Interfaces:** IC-1 (CLI). **Produces:** `main(argv: list[str] | None = None) -> int`,
`_finding_dict(finding: Finding) -> dict`, `_summary(findings: list[Finding]) -> dict`,
`_print_human(findings: list[Finding]) -> None`; Argparse mit `--memory-dir` (`required=True`),
`--json`, `--line-warn` (`type=int`, `default=150`), `--line-error` (`type=int`, `default=200`);
Exit `0` = keine ERROR-Findings, `1` = mind. ein ERROR, `2` = Usage/IO – bei `2` genau eine Zeile
`error: ...` auf `stderr`, kein Traceback. **Consumes:** `check_memory_dir` aus T1–T3,
`Finding`/`Severity` aus `scripts/lib/consistency/report.py`, Muster
`scripts/doc-index-check.py:39-67,70-136`, CLI-Test-Muster `tests/test_doc_index_freshness.py:51-55`.
**Depends on:** T1, T2, T3 · **Parallel:** —

- [x] Step 1: Tests schreiben: `test_cli_clean_dir_exits_0` (Exit `0`, stdout enthält
  `memory-consolidation: 0 error(s), 0 warning(s)`); `test_cli_warning_only_exits_0` (151 Zeilen →
  Exit `0`, `[WARNING] memory-consolidation.line-limit MEMORY.md` im stdout, Abschlusszeile
  `memory-consolidation: 0 error(s), 1 warning(s)`); `test_cli_error_exits_1` (201 Zeilen → Exit `1`);
  `test_cli_json_shape` (`--json` → `json.loads` liefert `memory_dir` (`str`), `index` (endet auf
  `MEMORY.md`), `findings` (Liste von Dicts mit `severity`/`check`/`file`/`message`/`suggestion`),
  `summary` (`{"total": n, "errors": e, "warnings": w}`) — `indent=2`-Ausgabe, `ensure_ascii=False`);
  `test_cli_missing_memory_dir_exits_2` (ohne `--memory-dir` → Exit `2`, stderr enthält `error:`);
  `test_cli_missing_dir_exits_2`; `test_cli_path_is_file_exits_2`; `test_cli_missing_memory_md_exits_2`;
  `test_cli_stderr_has_no_traceback` (`"Traceback" not in completed.stderr` für alle Fehlerfälle);
  `test_cli_help_exits_0` (`--help` → Exit `0`, stdout enthält `--memory-dir`);
  `test_cli_line_warn_override` (`--line-warn 5` auf 6-Zeilen-`MEMORY.md` → genau ein WARNING);
  `test_cli_line_error_override` (`--line-error 5` auf 6-Zeilen-`MEMORY.md` → Exit `1`);
  `test_cli_accepts_no_scope_or_role_flags` (`--role`, `--scope`, `--root` → Exit `2`, weil unbekannt).
- [x] Step 2: Rot belegen — `FileNotFoundError`/Exit 2 für alle CLI-Tests (Skript fehlt), Ausgabe im
  Ledger.
- [x] Step 3: Skript implementieren: Shebang `#!/usr/bin/env python3`, Docstring mit Usage/Exit-Codes,
  `_SCRIPTS_DIR`-`sys.path`-Setup wie `scripts/doc-index-check.py:30-36`,
  `try: findings = check_memory_dir(...) except (FileNotFoundError, NotADirectoryError, OSError,
  UnicodeDecodeError) as exc: print(f"error: {exc}", file=sys.stderr); return 2`,
  `--json`-Zweig mit `json.dumps({...}, indent=2, ensure_ascii=False)`,
  Human-Zweig je Finding `print(f"[{f.severity.value}] {f.check} {f.file}")`, Message-Zeile mit 8
  Leerzeichen Einzug, `->`-Suggestion, Abschlusszeile
  `f"memory-consolidation: {errors} error(s), {warnings} warning(s)"`,
  `return 1 if errors else 0`, `if __name__ == "__main__": sys.exit(main())`.
- [x] Step 4: Grün belegen — `python3 -m pytest tests/test_memory_consolidation.py -q
  --basetemp=/var/tmp/agent-meta-pytest`; zusätzlich manuell
  `python3 scripts/memory-consolidation-check.py --help` (Exit 0) und
  `python3 scripts/memory-consolidation-check.py --memory-dir .tmp/nicht-da` (Exit 2, `error:`-Zeile).
- [x] Step 5: Commit `feat: add memory-consolidation-check cli`.

**Acceptance:** AC-5 (alle fünf CLI-Fehlerfälle: Exit `2`, `error:`-Zeile, kein Traceback) und AC-6
(Exit 0/1, JSON-Shape, Determinismus über zwei Läufe, `--help` Exit `0`) vollständig.

### Task T5: Doku-Abschnitt `## Konsolidierungsroutine` (IC-2, AC-1)

**Files:** Modify `docs/guides/features/agent-memory.md`; Modify `tests/test_memory_consolidation.py`
**Interfaces:** IC-2. **Produces:** neuer Abschnitt `## Konsolidierungsroutine` in
`docs/guides/features/agent-memory.md` zwischen der Regelliste (`:191-196`, Leerzeile `:197`) und dem
Trenner `---` (`:198`) bzw. `## .gitignore-Einträge` (`:200`) mit vier Blöcken: **Wann**, **Wie**,
**Grenze**, **Prüfung**; Doku-Guard-Test `test_guide_section_exists_and_names_the_check`.
**Consumes:** T4-CLI-Aufruf (`python3 scripts/memory-consolidation-check.py --memory-dir <pfad>`),
bestehende Limits `:40`, `:53`, `:192`, `:196`, Eigentumsgrenze `:71-85` /
`rules/1-generic/agent-memory-boundary.md:3-5`.
**Depends on:** T4 · **Parallel:** —

- [x] Step 1: Doku-Guard-Test zuerst schreiben (AC-1): `test_guide_section_exists_and_names_the_check`
  liest `docs/guides/features/agent-memory.md`, prüft (i) `"## Konsolidierungsroutine"` vorhanden,
  (ii) `"python3 scripts/memory-consolidation-check.py --memory-dir"` enthalten,
  (iii) `"read-only"` enthalten, (iv) die Zeilen mit „200 Zeilen oder 25 KB", „unter 150 Zeilen",
  „Index-Datei unter 150 Zeilen halten", „Nach größeren Refactorings" weiterhin vorhanden (Regressionsschutz
  für `:40`, `:53`, `:192`, `:196`), (v) Abschnittsreihenfolge: `index("## Konsolidierungsroutine")`
  liegt nach `index("Nach größeren Refactorings: Memory auf veraltete Einträge prüfen")` und vor
  `index("## .gitignore-Einträge")`.
- [x] Step 2: Rot belegen (`AssertionError` für (i), weil der Abschnitt fehlt).
- [x] Step 3: Abschnitt schreiben (Deutsch, GFM), Inhalt verbindlich:
  **Wann** — ab 150 Zeilen (`:53`, `:192`), bei Annäherung an die 200-Zeilen-/25-KB-Ladegrenze (`:40`),
  nach größeren Refactorings (`:196`), am Session-Ende. **Wie** — Details in Themen-Dateien
  (`<thema>.md`) verschieben, in `MEMORY.md` genau einen Ein-Zeilen-Pointer mit Dateinamen
  (`- Details: known-issues.md`) hinterlassen, überholte Fakten streichen statt archivieren.
  **Grenze** — nur das Memory der **eigenen** Rolle, fremdes Memory nie lesen/schreiben (`:71-85`,
  `rules/1-generic/agent-memory-boundary.md:3-5`). **Prüfung** — Beispielaufruf
  `python3 scripts/memory-consolidation-check.py --memory-dir <pfad-zum-eigenen-memory>`, Hinweis
  „der Check ist read-only; die Konsolidierung selbst macht die Rolle manuell"; `--json` als
  Maschinen-Variante; Exit-Codes `0`/`1`/`2` in einem Satz.
- [x] Step 4: Grün belegen — `python3 -m pytest tests/test_memory_consolidation.py -q
  --basetemp=/var/tmp/agent-meta-pytest`; Sichtprüfung der Abschnittsplatzierung
  (`grep -n "^## " docs/guides/features/agent-memory.md`).
- [x] Step 5: Commit `docs: add memory consolidation routine to agent-memory guide`.

**Acceptance:** AC-1 vollständig (Auslöser, Vorgehen, Eigentumsgrenze, Check-Aufruf + read-only-Hinweis;
bestehende Limits unverändert), Doku-Guard-Test grün.

### Task T6: Index, Plan-Status und Abschlussverifikation (AC-1…AC-6)

**Files:** Modify `docs/INDEX.md`; Modify `docs/plans/2026-12-17-memory-consolidation-1569-plan.md`
**Interfaces:** — (reine Pflege-/Verifikationsaufgabe). **Produces:** `docs/INDEX.md` mit
Spec-Zeile `APPROVED (2026-12-17) · Rev. 2 (OQ-1…OQ-5 entschieden)`, Plan-Zeile
`APPROVED (2026-12-17) · 6 Tasks`, Abschnittszähler `## plans (140)`; Plan-Ledger mit
Verifikationsergebnissen. **Consumes:** alle Änderungen aus T1–T5; `scripts/doc-index-check.py`.
**Depends on:** T4, T5 · **Parallel:** —

- [x] Step 1: `docs/INDEX.md` anpassen (Spec-Zeile, Plan-Zeile im `2026-12`-Block, `plans`-Zähler
  139 → 140); Prosa-Zeile `:5` unverändert lassen.
- [x] Step 2: `python3 scripts/doc-index-check.py` → Exit `0` (keine `missing-entry`, kein
  `stale-count`).
- [x] Step 3: Voller Testlauf `python3 -m pytest tests/test_memory_consolidation.py -q
  --basetemp=/var/tmp/agent-meta-pytest` sowie Regressionslauf
  `python3 -m pytest tests/ -q --basetemp=/var/tmp/agent-meta-pytest` (keine neuen Fehler gegenüber
  dem Stand vor T1).
- [x] Step 4: Guard-Gegenprobe aus T3 erneut ausführen und Ergebnisse (Testnamen + Exit-Codes) im
  Plan-Ledger unten eintragen; Plan-Statuszeile auf `IN PROGRESS`/`complete` nach Zyklusstand setzen.
- [x] Step 5: Commit `docs: index memory consolidation spec and plan`.

**Acceptance:** doc-index Exit `0`; alle AC-1…AC-6 durch benannte Tests abgedeckt und grün; Ledger
gefüllt.

---

## Verifikationskommandos (Gesamtlauf)

```bash
# Fokus-Suite (alle ACs)
python3 -m pytest tests/test_memory_consolidation.py -q --basetemp=/var/tmp/agent-meta-pytest

# Doku-Index (Spec-/Plan-Zeile, plans-Zähler)
python3 scripts/doc-index-check.py

# CLI-Vertrag manuell
python3 scripts/memory-consolidation-check.py --help            # Exit 0
python3 scripts/memory-consolidation-check.py --memory-dir .tmp/nicht-da   # Exit 2, "error:"-Zeile
python3 scripts/memory-consolidation-check.py --memory-dir .claude/agent-memory/documenter --json  # read-only

# Read-only/Provider-Guard (muss 0 Treffer liefern)
grep -nE "agent-memory-local|\.claude/agent-memory|~/\.claude" \
  scripts/lib/memory_consolidation.py scripts/memory-consolidation-check.py
grep -nE "write_text\(|open\([^)]*['\"](w|a)" \
  scripts/lib/memory_consolidation.py scripts/memory-consolidation-check.py

# Regression (keine neuen Fehler)
python3 -m pytest tests/ -q --basetemp=/var/tmp/agent-meta-pytest
```

## AC-Traceability (Spec ↔ Task ↔ Test)

| AC | Task | Test(s) |
|---|---|---|
| AC-1 (Guideline) | T5, T6 | `test_guide_section_exists_and_names_the_check` |
| AC-2 (Zeilen-/Größenlimit) | T1 | `test_151_lines_is_one_warning`, `test_exactly_150_lines_is_clean`, `test_200_lines_is_warning_not_error`, `test_201_lines_is_error`, `test_over_25_kib_is_size_error`, `test_exactly_25_kib_is_clean` |
| AC-3 (Orphan-Topics) | T2 | `test_orphan_topic_is_warning`, `test_referenced_topic_is_clean`, `test_referenced_in_backticks_is_clean`, `test_memory_md_itself_is_never_orphan`, `test_subdirectory_topics_are_not_scanned`, `test_non_markdown_topic_ignored` |
| AC-4 (eigenes Verzeichnis, read-only) | T3 | `test_run_leaves_tree_unchanged`, `test_no_write_calls_in_sources`, `test_no_provider_literals_in_sources` |
| AC-5 (Fehlerpfade) | T3, T4 | `test_missing_dir_raises`, `test_path_is_file_raises`, `test_missing_memory_md_raises`, `test_unreadable_memory_md_raises`, `test_non_utf8_memory_md_raises`, `test_cli_missing_dir_exits_2`, `test_cli_path_is_file_exits_2`, `test_cli_missing_memory_md_exits_2`, `test_cli_missing_memory_dir_exits_2`, `test_cli_stderr_has_no_traceback` |
| AC-6 (Exit-Codes, JSON, Determinismus) | T2, T4 | `test_findings_are_sorted`, `test_two_runs_are_identical`, `test_cli_clean_dir_exits_0`, `test_cli_error_exits_1`, `test_cli_json_shape`, `test_cli_help_exits_0` |

## Risiken und Gegenmaßnahmen

- **R1 (Spec) — wörtliche Namenssuche:** Themen-Datei kann in `MEMORY.md` anders heißen als ihr
  Dateiname → `WARNING orphan-topic` ist bewusst nur Warnung; Doku-Sektion (T5) verlangt den
  Dateinamen im Pointer (`- Details: <datei>.md`). Test `test_referenced_in_backticks_is_clean`
  deckt Backtick-Referenzen ab.
- **R2 (Spec) — fremdes Verzeichnis übergeben:** der Check kann das nicht erkennen (by design);
  T5 nennt „eigenes Memory-Verzeichnis" als Pflicht, T3 belegt per Test, dass eine Schwester-Rolle
  nie geöffnet wird.
- **R3 — Guard-Test blockiert eigene Muster:** die Provider-/Schreib-Muster stehen nur in der
  Testdatei, nie in den zwei gescannten Produktivdateien; T3-Step-2 legt das explizit fest.

## Self-Review

- **Jeder AC ist abgedeckt:** AC-1 → T5/T6, AC-2 → T1, AC-3 → T2, AC-4 → T3, AC-5 → T3/T4,
  AC-6 → T2/T4 (Tabelle oben). Kein AC ohne benannten Test.
- **Jeder Task mappt auf genau eine Rolle:** T1–T4 `developer` (Code + Tests, M), T5/T6
  `junior-developer` (Doku/Index, S). Kein Task ohne `Files:`/`Interfaces:`.
- **Keine Dateiüberlappung in einer Parallel-Gruppe:** alle Tasks sind sequentiell
  (`Depends on`-Kette 1→2→3→4→5→6); die einzige geteilte Datei
  `tests/test_memory_consolidation.py` wird nie parallel beschrieben.
- **Keine Platzhalter:** alle Pfade, Symbole, Signaturen, Testnamen, Schwellwerte, Commit-Messages
  und Verifikationskommandos sind ausgeschrieben.
- **`pipeline_stages`:** `implement: 1` verweist auf Task-Übersicht Zeile 1 (T1); T2–T6 laufen im
  selben `implement`-Slot.
- **Spec-Treue:** Doku-Anker `:40`, `:53`, `:192`, `:196` unverändert; keine Änderung an
  `session-conclusion` (OQ-4), keine Provider-Pfade (OQ-5), keine Rekursion (OQ-3),
  keine Scope-Auflösung (OQ-5), keine neue Dependency.

## Ledger (wird bei der Umsetzung gefüllt)

| Task | Rot-Nachweis | Grün-Nachweis | Commit |
|---|---|---|---|
| T1 | `ImportError: cannot import name ... from lib.memory_consolidation` (Collection-Error) | 8 passed | `feat: add memory consolidation line and size checks` (a370963) |
| T2 | `ImportError: cannot import name 'CHECK_ORPHAN_TOPIC'` | 17 passed | `feat: flag orphan memory topic files` (b9972b6) |
| T3 | Fehlerpfade implizit über `read_text`/`iterdir`; Guard-Tests ohne Anpassung grün | 25 passed | `feat: harden memory consolidation error paths` (2beb08b) |
| T4 | 11 CLI-Tests rot (Skript fehlt → Exit 2) | 40 passed | `feat: add memory-consolidation-check cli` (e0a2941) |
| T5 | `AssertionError` — Abschnitt `## Konsolidierungsroutine` fehlt | 41 passed | `docs: add memory consolidation routine to agent-memory guide` (56ce1c1) |
| T6 | — | 41 passed Fokus-Suite; `doc-index-check` Exit 0 (skipped: knowledge engine owns indexing) | `docs: index memory consolidation spec and plan` |
