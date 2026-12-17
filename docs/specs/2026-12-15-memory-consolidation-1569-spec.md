# Memory-Konsolidierung für `agent-memory` (#1569) — Spec

> Status: APPROVED (2026-12-17) — Freigabe durch den User erteilt; **OQ-1 bis OQ-5 sind entschieden** (Abschnitt 5). Umsetzung freigegeben; der Plan liegt unter `docs/plans/2026-12-17-memory-consolidation-1569-plan.md`.
> `spec-id: SPEC-memory-consolidation-1569`
> Datum: 2026-12-15 · Rev. 2 (2026-12-17): Approval; OQ-1…OQ-5 von Empfehlung auf **Entscheidung** umgestellt (Abschnitt 5). Alle `datei:zeile`-Anker gegen den Arbeitsbaum `feat/1569-memory-consolidation` (Basis `main @ 39db339b`) nachgeprüft; vier Anker waren gedriftet und sind in Abschnitt 1.1, IC-3 und Anhang A korrigiert (A-Drift 1…4 unten in Anhang A).
> Rev. 1 (2026-12-15): Ersterstellung; alle `datei:zeile`-Anker in der Erstellungs-Session gegen `main @ 2bf7cafa` gelesen, Belegtabelle Anhang A.
> **Concept:** entfällt (kein Concept; Issue #1569 mit Proposal und Acceptance-Kriterien reicht für M-Klasse).
> **Issue-Bezug:** #1569 (Label `improvement`, 0 Kommentare, offen; Follow-up aus RFC #548 Punkt C5).
> **Format-Vorbilder:** `docs/specs/2026-12-14-project-roles-958-spec.md`, `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md`.
> **Klassifikation:** **M** — 1 neues Lib-Modul, 1 neues CLI-Skript, 1 neue Testdatei, 1 Doku-Abschnitt in `docs/guides/features/agent-memory.md`; ca. 4–5 Dateien, keine generierten Artefakte, keine Framework-Templates.
> **Diese Spec enthält keinen Produktivcode** — nur Verträge, Signaturen, Datenformen, Dateilisten, ACs.

## 1. Problem / Ziel / Nicht-Ziele

### 1.1 Problem

Agent-Memory ist rollenlokaler Zustand (`agent-memory`/`agent-memory-local`), den die Doku unter 150 Zeilen halten will, während der Harness genau **die ersten 200 Zeilen oder 25 KB** von `MEMORY.md` lädt (`docs/guides/features/agent-memory.md:40`, `:53`, `:192`). Es existiert **kein Code-Pfad**, der `MEMORY.md` inhaltlich liest, prüft oder schreibt: `grep -rn "MEMORY\.md" scripts/` ergibt 0 Treffer; vorhanden sind nur die `memory:`-Injektion ins Agenten-Frontmatter (`scripts/lib/frontmatter.py:401-431`), die Scope-Validierung `{"project","local","user",""}` (`scripts/lib/consistency/frontmatter.py:15`), die Provider-Isolation (`config/ai-providers.yaml:105-107`) und der `.gitignore`-Keep für Projekt-Memory (`scripts/lib/gitignore.py:249-252`). Der Index wächst also bis zur Kürzung durch den Harness, veraltete Fakten werden nie aufgeräumt, und es gibt keine Routine, die das am Session-Ende sichtbar macht.

### 1.2 Ziel

1. **Doku-Guideline (IC-2):** `docs/guides/features/agent-memory.md` beschreibt in einer neuen Sektion, **wann** und **wie** konsolidiert wird (Details in Themen-Dateien, Ein-Zeilen-Pointer in `MEMORY.md`, überholte Fakten streichen, nur eigene Rolle).
2. **Read-only-Check (IC-1):** ein kleines Skript mit Lib-Modul und Tests, das für **ein explizit übergebenes Memory-Verzeichnis** Zeilen-/Größenlimit von `MEMORY.md` und verwaiste Themen-Dateien meldet — ohne Schreibzugriff und ohne Enumeration anderer Rollen.
3. **Konventionstreue:** gleiche CLI- und Finding-Konventionen wie die bestehenden kleinen Guards (`scripts/doc-index-check.py`, `scripts/lib/consistency/report.py`).

### 1.3 Nicht-Ziele

- **Keine automatischen Schreiboperationen:** der Check liest nur; keine Konsolidierung, kein Archivieren, kein Umbenennen, kein Erzeugen von Dateien.
- **Keine Cross-Role-Zugriffe:** kein Repo-Scan über mehrere Rollen, keine Rollen-Enumeration, kein Lesen fremden Memorys — auch nicht im selben Provider (`rules/1-generic/agent-memory-boundary.md:3,5`).
- **Kein Hook, kein Automatik-Lauf, keine Pipeline-Integration:** der Check wird am Session-Ende von der besitzenden Rolle selbst aufgerufen.
- **Keine Änderung an `knowledge/sources/`** und keinen anderen Doku-Dateien außer dem genannten Abschnitt.
- **Kein Provider-Hardcoding:** das Skript kennt keine Provider-Pfade (`.claude/agent-memory/...`), keinen Scope und kein `memory:`-Feld; der Pfad kommt als Argument.
- **Keine Änderung an `session-conclusion`** in v1 (optionale Issue-Teilforderung; siehe OQ-4).
- **Keine Änderung der bestehenden Limits in der Doku** (150 Zeilen Guideline, 200 Zeilen/25 KB Harness-Load bleiben unverändert).

## 2. Interface Contracts

### IC-1 — Read-only-Check (Lib-Modul + CLI)

- **Dateien:** neu `scripts/lib/memory_consolidation.py` (Logik), neu `scripts/memory-consolidation-check.py` (CLI, Muster `scripts/doc-index-check.py:70-136`), neu `tests/test_memory_consolidation.py` (pytest mit `tmp_path`, Muster `tests/test_consistency_temp_literals.py:1-59`).
- **Symbol/Signatur (`scripts/lib/memory_consolidation.py`):**

```python
from pathlib import Path
from lib.consistency.report import Finding  # scripts/lib/consistency/report.py:22-34

DEFAULT_LINE_WARN = 150          # Doku-Guideline: agent-memory.md:53, :192
DEFAULT_LINE_ERROR = 200         # Harness-Load-Limit: agent-memory.md:40
DEFAULT_SIZE_ERROR_BYTES = 25 * 1024  # "25 KB" (agent-memory.md:40), Interpretation 25 KiB

def check_memory_dir(
    memory_dir: Path,
    *,
    line_warn: int = DEFAULT_LINE_WARN,
    line_error: int = DEFAULT_LINE_ERROR,
    size_error_bytes: int = DEFAULT_SIZE_ERROR_BYTES,
) -> list[Finding]: ...
```

- **Regeln (nur direkte Kinder von `memory_dir`, nicht rekursiv):**
  - **(a) Zeilenlimit:** `MEMORY.md` zeilenweise lesen (UTF-8); `lines > line_warn` → `Finding(Severity.WARNING, check="memory-consolidation.line-limit", file="MEMORY.md", ...)`; `lines > line_error` → `Severity.ERROR` mit demselben `check`-Code.
  - **(b) Größenlimit:** `MEMORY.md`-Größe in Bytes `> size_error_bytes` → `Finding(Severity.ERROR, check="memory-consolidation.size-limit", file="MEMORY.md", ...)`.
  - **(c) Verwaiste Themen-Dateien:** Kandidaten sind alle direkten `*.md`-Dateien in `memory_dir` außer `MEMORY.md`. Eine Kandidatin heißt **referenziert**, wenn ihr Dateiname (Basename, z. B. `known-issues.md`) als wörtlicher Teilstring im Text von `MEMORY.md` vorkommt. Nicht referenzierte Kandidatin → `Finding(Severity.WARNING, check="memory-consolidation.orphan-topic", file=<basename>, ...)`.
  - **(d) Nur eigenes Verzeichnis:** die Funktion liest ausschließlich `memory_dir/MEMORY.md` und listet ausschließlich `memory_dir` (direkte `*.md`-Kinder). Keine Rollen-Namen, keine Suche nach Eltern-/Nachbarverzeichnissen, kein `.claude/agent-memory`-Literal, keine Provider-Konfiguration.
  - **(e) Read-only:** ausschließlich Lesezugriffe (`read_text`/`stat`/`iterdir`); keine Datei-, Verzeichnis- oder Temp-Schreiboperation.
  - **(f) Deterministische Ausgabe:** Findings sortiert nach `(severity-absteigend, check, file)`; bei leerem Befund leere Liste.
- **Fehlerpfade der Funktion:** `memory_dir` existiert nicht → `FileNotFoundError`; `memory_dir` ist kein Verzeichnis → `NotADirectoryError`; `MEMORY.md` fehlt (auch leeres Verzeichnis) → `FileNotFoundError`; `MEMORY.md` nicht lesbar → `OSError`; `MEMORY.md` nicht UTF-8 → `UnicodeDecodeError`.
- **CLI `scripts/memory-consolidation-check.py`:**
  - Aufruf: `python3 scripts/memory-consolidation-check.py --memory-dir PATH [--json]`; `--help` liefert Usage und Exit 0.
  - `--memory-dir` ist **Pflicht** (kein Default); nur dieser eine Pfad-Eingang — keine `--role`, kein `--scope`, kein `--root`.
  - Optionale Überschreibungen `--line-warn N` (Default 150), `--line-error N` (Default 200) nur für Tests/Aufrufer; Defaults aus IC-1.
  - **Exit-Codes (Muster `scripts/doc-index-check.py:18-21`):** `0` = keine ERROR-Findings (WARNINGS erlaubt); `1` = mindestens ein ERROR-Finding; `2` = Usage-/IO-Fehler (fehlendes `--memory-dir`, Verzeichnis fehlt/kein Verzeichnis/nicht lesbar, `MEMORY.md` fehlt oder nicht lesbar). Bei Exit 2 eine Zeile `error: ...` auf `stderr`, kein Traceback.
  - **Human-Ausgabe** (Muster `scripts/doc-index-check.py:57-67`): je Finding `[<SEVERITY>] <check> <file>` plus Message und `->`-Suggestion; Abschlusszeile `memory-consolidation: <e> error(s), <w> warning(s)`.
  - **`--json`-Ausgabe:** ein JSON-Objekt mit `memory_dir` (str), `index` (Pfad zu `MEMORY.md`), `findings` (Liste `{severity, check, file, message, suggestion}`) und `summary` (`{total, errors, warnings}`); `indent=2`, `ensure_ascii=False` (Muster `scripts/doc-index-check.py:39-54,121-127`).

### IC-2 — Doku-Guideline „Konsolidierungsroutine"

- **Datei:** `docs/guides/features/agent-memory.md` — neuer Abschnitt `## Konsolidierungsroutine`, eingefügt nach der Regelliste von `## Memory-Datei-Struktur empfehlen` (Regelliste endet `:196`, Leerzeile `:197`) und vor dem Trenner `---` (`:198`) bzw. `## .gitignore-Einträge` (ab `:200`). Sprache: Deutsch (Dokumentsprache).
- **Pflichtinhalte des Abschnitts:**
  1. **Wann:** ab Erreichen der 150-Zeilen-Guideline (`:53`, `:192`), vor der Harness-Kürzung bei 200 Zeilen/25 KB (`:40`), nach größeren Refactorings (`:196`) und am Session-Ende.
  2. **Wie:** dauerhafte Details in Themen-Dateien (`<thema>.md`) verschieben; in `MEMORY.md` einen Ein-Zeilen-Pointer mit Dateinamen (z. B. `- Details: known-issues.md`) hinterlassen; überholte Fakten streichen statt archivieren.
  3. **Grenze:** nur das Memory der **eigenen** Rolle; niemals fremdes Memory lesen oder schreiben (`:71-85`, `rules/1-generic/agent-memory-boundary.md:3-5`).
  4. **Prüfung:** Verweis auf den Check mit Beispielaufruf `python3 scripts/memory-consolidation-check.py --memory-dir <pfad-zum-eigenen-memory>` und Hinweis, dass der Check read-only ist und die Konsolidierung manuell durch die Rolle erfolgt.
- **Nicht ändern:** die bestehenden Regeln unter `:191-196` und die Limits `:40`, `:53`, `:192` bleiben wörtlich erhalten.

### IC-3 — `session-conclusion`-Zusatz (nicht in v1, siehe OQ-4)

Kein Vertrag in dieser Spec. OQ-4 ist entschieden: **kein `session-conclusion`-Zusatz in v1**, eigenes Follow-up. Die Quelle der Session-Abschluss-Regel ist `rules/1-generic/session-conclusion.md:1-3` (3 Zeilen, nur `documenter`-Delegation); `.opencode/skills/session-conclusion/SKILL.md` ist der generierte Wrapper (`.opencode/` ist per `.gitignore:33` nicht getrackt, im Arbeitsbaum daher nicht vorhanden). Eine spätere Ergänzung wird als eigene Spec-Rev. mit eigenem IC nachgezogen.

## 3. Datenfluss

```
Session-Ende (Rolle, manuell)
  └─ Rolle kennt ihr eigenes Memory-Verzeichnis (z. B. Scope project/local/user)
       └─ python3 scripts/memory-consolidation-check.py --memory-dir <eigenes-dir> [--json]
            ├─ liest <dir>/MEMORY.md (Zeilen, Bytes, Text)            [read-only]
            ├─ listet <dir>/*.md (ohne MEMORY.md)                     [read-only]
            └─ gibt Findings + Summary aus, Exit 0/1/2
       └─ Rolle liest Report
            └─ Rolle konsolidiert MANUELL nach Guideline (IC-2):
                 Details -> Themen-Dateien, Ein-Zeilen-Pointer, überholte Fakten streichen
  Keine Automatik, kein Hook, kein Schreiben durch den Check.
```

Inputs: ein Verzeichnispfad. Transformation: Zeilen-/Byte-Zählung, Dateinamen-Abgleich gegen `MEMORY.md`-Text. Outputs: `list[Finding]` bzw. CLI-Ausgabe/Exit-Code. Persistenz: keine (der Check schreibt nichts; die Konsolidierung ist ein manueller Edit durch die Rolle).

## 4. Acceptance Criteria

- **AC-1 (Guideline):** Gegeben `docs/guides/features/agent-memory.md`, wenn der neue Abschnitt `## Konsolidierungsroutine` zwischen `:197` und `:200` gelesen wird, dann nennt er (i) den Auslöser (150 Zeilen / Nähe zum 200-Zeilen- bzw. 25-KB-Limit / nach Refactorings / Session-Ende), (ii) das Vorgehen (Themen-Datei, Ein-Zeilen-Pointer mit Dateiname, überholte Fakten streichen), (iii) die Eigentumsgrenze (nur eigene Rolle) und (iv) den Check-Aufruf mit `--memory-dir` sowie den Hinweis „read-only, manuelle Konsolidierung". Die bestehenden Zeilen `:40`, `:53`, `:192`, `:196` sind unverändert.
- **AC-2 (Zeilen-/Größenlimit):** Gegeben ein Verzeichnis mit `MEMORY.md` über 150 Zeilen, wenn `check_memory_dir` läuft, dann enthält das Ergebnis genau ein `WARNING` mit `check == "memory-consolidation.line-limit"` und `file == "MEMORY.md"`; bei über 200 Zeilen ist dasselbe Finding `ERROR`; bei über 25·1024 Bytes entsteht zusätzlich `ERROR` mit `check == "memory-consolidation.size-limit"`. Bei ≤150 Zeilen und ≤25 KiB entsteht kein solches Finding.
- **AC-3 (Verwaiste Themen-Dateien):** Gegeben `memory_dir` mit `foo.md` (in `MEMORY.md` nicht genannt), `bar.md` (in `MEMORY.md` als `bar.md` genannt) und `MEMORY.md`, wenn der Check läuft, dann entsteht genau ein `WARNING` mit `check == "memory-consolidation.orphan-topic"` und `file == "foo.md"`; `bar.md` und `MEMORY.md` erzeugen kein `orphan-topic`-Finding. Unterverzeichnisse werden nicht rekursiv geprüft.
- **AC-4 (Nur eigenes Verzeichnis, read-only):** Gegeben ein `memory_dir` mit einer Schwester-Rolle daneben (`../fremde-rolle/MEMORY.md`), wenn der Check auf `memory_dir` läuft, dann (i) wird die Schwester-Datei nie geöffnet (Test: unlesbare Schwester-Datei verändert das Ergebnis nicht), (ii) bleibt der gesamte Verzeichnisbaum byte- und mtime-identisch (Snapshot vor/nach), und (iii) enthält weder `scripts/lib/memory_consolidation.py` noch `scripts/memory-consolidation-check.py` ein Provider-Pfad-Literal (`.claude/agent-memory`, `agent-memory-local`, `~/.claude`) oder Schreibaufrufe (`write_text`, `open(..., "w")`, `mkdir`, `unlink`, `rename`) — per Test geprüft.
- **AC-5 (Fehlerpfade):** Gegeben (i) fehlendes `--memory-dir`, (ii) nicht existierendes Verzeichnis, (iii) Pfad ist eine Datei, (iv) leeres Verzeichnis / fehlende `MEMORY.md`, (v) nicht lesbare `MEMORY.md`, wenn das CLI läuft, dann Exit-Code `2` mit einer `error:`-Zeile auf `stderr` und ohne Traceback; die Bibliotheksfunktion wirft jeweils `FileNotFoundError` / `NotADirectoryError` / `OSError`.
- **AC-6 (Exit-Codes, JSON, Determinismus):** Gegeben ein sauberes `memory_dir`, wenn das CLI läuft, dann Exit `0` und Abschlusszeile `memory-consolidation: 0 error(s), 0 warning(s)`; mit mindestens einem ERROR-Finding Exit `1`; `--json` gibt gültiges JSON mit `memory_dir`, `index`, `findings`, `summary` aus; zwei Läufe auf demselben Verzeichnis liefern identische Findings-Reihenfolge; `--help` endet mit Exit `0`.

## 5. Entscheidungen (OQ-1…OQ-5, verbindlich am 2026-12-17)

Alle fünf Fragen sind durch den User entschieden. Die Entscheidungen sind bindend für den Plan
(`docs/plans/2026-12-17-memory-consolidation-1569-plan.md`); die früheren Empfehlungen sind
wörtlich übernommen und als Entscheidung bestätigt.

- **OQ-1 — Integrationspunkt: ENTSCHIEDEN — eigenständiges Skript + Lib-Modul.**
  Neu: `scripts/memory-consolidation-check.py` (CLI) + `scripts/lib/memory_consolidation.py` (Logik).
  Kein Check in `scripts/consistency-check.py`, kein reiner Skill-Aufruf. Begründung:
  `consistency-check.py` prüft Repo-Dateien und kennt `--root`/`changed-files`; `.claude/agent-memory-local/` ist gitignored lokaler Zustand, `user`-Memory liegt außerhalb des Repos, und ein repo-weiter Check über alle Rollen würde `agent-memory-boundary` verletzen (`rules/1-generic/agent-memory-boundary.md:3,5`). Ein Skill-Aufruf allein wäre nicht testbar.
- **OQ-2 — Schwellwerte: ENTSCHIEDEN — `WARNING` > 150 Zeilen; `ERROR` > 200 Zeilen oder > 25·1024 Bytes; „KB" = KiB (25 600 Bytes).**
  `DEFAULT_LINE_WARN = 150` (`docs/guides/features/agent-memory.md:53,192`),
  `DEFAULT_LINE_ERROR = 200` und `DEFAULT_SIZE_ERROR_BYTES = 25 * 1024 = 25 600`
  (`:40`). CLI-Überschreibungen `--line-warn`/`--line-error` nur für Tests/Aufrufer; die Byte-Grenze ist
  bewusst nicht per CLI überschreibbar (Tests skalieren über die Zeilen-Grenzen). Begründung: die Doku nennt 150 explizit als Ziel und 200/25 KB als harte Ladegrenze; eine zweistufige Meldung macht beides sichtbar.
- **OQ-3 — Definition „orphan topic file": ENTSCHIEDEN — direkte `*.md`-Datei in `memory_dir` außer `MEMORY.md`, deren Basename nicht als wörtlicher Teilstring im Text von `MEMORY.md` vorkommt; nicht rekursiv.**
  Deterministisch, ohne Markdown-Parser, deckt genau das Ein-Zeilen-Pointer-Muster aus dem Issue ab und
  schließt False Positives bei ausführlicher Pfadangabe (`known-issues.md` auch in Backticks) ein.
- **OQ-4 — `session-conclusion`-Zusatz: ENTSCHIEDEN — nicht in v1, eigenes Follow-up.**
  `.opencode/skills/session-conclusion/SKILL.md` (generierter Wrapper; Quelle
  `rules/1-generic/session-conclusion.md:1-3`) delegiert nur an `documenter`; ein Memory-Größen-Report
  müsste in der Verantwortung der besitzenden Rolle ankommen, was über die reine Skill-Ergänzung
  hinausgeht und nicht im Acceptance-Kern des Issues steht. IC-3 bleibt vertragslos.
- **OQ-5 — Scopes/Provider: ENTSCHIEDEN — ausschließlich explizites `--memory-dir`-Argument, provider-agnostisch, keine Scope-Auflösung im Skript.**
  Memory-Pfade sind pro Provider/Scope verschieden (`docs/guides/features/agent-memory.md:24-31`,
  `config/ai-providers.yaml:105-107`); eine Pfadauflösung im Skript wäre Provider-Wissen und würde
  `provider-agnostic` sowie die Eigentumsgrenze angreifen.

## 6. Risiken

- **R1 — Falsch-Positive bei Pointer-Format:** eine Themen-Datei kann in `MEMORY.md` anders genannt werden als ihr Dateiname; die wörtliche Namenssuche meldet sie dann als verwaist → akzeptiert als `WARNING`, im Report mit Vorschlag „Dateinamen in MEMORY.md referenzieren" (`IC-1`).
- **R2 — Scope-Verwechslung beim Aufruf:** die Rolle übergibt versehentlich ein fremdes Verzeichnis; der Check kann das nicht technisch unterscheiden (keine Rollen-Kenntnis by design) → Guideline nennt Pflicht „eigenes Memory-Verzeichnis" (IC-2).

## 7. Trace-Anker

`spec-id: SPEC-memory-consolidation-1569` · Issue #1569 (Follow-up RFC #548 C5).

### Anhang A — Belegtabelle (Rev. 2: nachgeprüft im Arbeitsbaum `feat/1569-memory-consolidation`, Basis `main @ 39db339b`; Rev. 1 las gegen `main @ 2bf7cafa`)

| Anker | Beleg |
|---|---|
| `docs/guides/features/agent-memory.md:40` | „lädt die **ersten 200 Zeilen oder 25 KB** von `MEMORY.md`" (Rev. 2: unverändert) |
| `docs/guides/features/agent-memory.md:53` | „Halte MEMORY.md unter 150 Zeilen — lagere Details in separate Themen-Dateien aus." (unverändert) |
| `docs/guides/features/agent-memory.md:71-85` | Ownership-Grenze (nur eigene Rolle, Isolation) (unverändert) |
| `docs/guides/features/agent-memory.md:168-197` | Abschnitt „Memory-Datei-Struktur empfehlen"; Regelliste `:191-196`, Leerzeile `:197`, Trenner `---` `:198` — **A-Drift 3** |
| `docs/guides/features/agent-memory.md:192` | „Index-Datei unter 150 Zeilen halten (200 Zeilen werden geladen, Puffer lassen)" (unverändert) |
| `docs/guides/features/agent-memory.md:196` | „Nach größeren Refactorings: Memory auf veraltete Einträge prüfen" (unverändert) |
| `docs/guides/features/agent-memory.md:200` | Beginn `## .gitignore-Einträge` (Einfügepunkt IC-2, unverändert) |
| `rules/1-generic/agent-memory-boundary.md:3,5` | „rollenlokaler Zustand, kein Analyse-Subjekt" / „Nur Memory der EIGENEN Rolle" (unverändert) |
| `rules/1-generic/agent-memory-boundary.md` (statt `.opencode/skills/agent-memory-boundary/SKILL.md:8,10`) | **A-Drift 4a:** `.opencode/` ist per `.gitignore:15,33` nicht getrackt und im Arbeitsbaum nicht vorhanden; die getrackte Quelle der Skill-Regel ist `rules/1-generic/agent-memory-boundary.md:1-15` |
| `rules/1-generic/session-conclusion.md:1-3` (statt `.opencode/skills/session-conclusion/SKILL.md:1-8`) | **A-Drift 4b:** getrackte Quelle der Session-Abschluss-Regel, 3 Zeilen, nur `documenter`-Delegation |
| `scripts/doc-index-check.py:18-21,39-54,57-67,70-136` | Exit-Codes, Finding-Dict/Summary, Human-Ausgabe, argparse-Muster |
| `scripts/lib/consistency/report.py:22-34` | `Severity` (ERROR/WARNING/INFO) und `Finding`-Dataclass |
| `scripts/lib/consistency/frontmatter.py:15` | `_VALID_MEMORY_SCOPES = {"project", "local", "user", ""}` |
| `scripts/lib/frontmatter.py:401-431` | `inject_memory_field` (einziger Memory-Codepfad: Frontmatter-Injektion); **A-Drift 1:** Rev. 1 nannte `:401-410`, die Funktion endet bei `:431` (nächste `def` `:433`) |
| `config/ai-providers.yaml:105-107` | `isolation-private-paths`: `.claude/agent-memory/`, `.claude/agent-memory-local/` (Block `:105-109`); **A-Drift 2:** Rev. 1 nannte `:102-104`, dort stehen die Kommentarzeilen |
| `scripts/lib/gitignore.py:249-252` | `AGENT_MEMORY_KEEP_PATH = ".claude/agent-memory/"` (Kommentar `:249-251`, Konstante `:252`; unverändert) |
| `scripts/` Grep `MEMORY\.md` | 0 Treffer (kein Code liest/schreibt/validiert `MEMORY.md`; Rev. 2 erneut geprüft) |
| `tests/test_consistency_temp_literals.py:1-59` | pytest-Muster mit `tmp_path` und `sys.path`-Setup (Setup `:14-25`; unverändert) |
| `tests/test_doc_index_freshness.py:1-70` | **zusätzlicher Beleg (Rev. 2):** CLI-Test-Muster `_run_cli` per `subprocess.run([sys.executable, str(CLI), ...])` (`:51-55`) — Vorlage für die CLI-Tests des Checks |
| GitHub Issue #1569 (REST, 2026-12-15) | Titel, Label `improvement`, 0 Kommentare, Proposal + Acceptance wörtlich |
