# Doc-Index-Freshness als Framework-Konvention + wiederverwendbarer Guard (#1314) — Spec

> Status: APPROVED (2026-12-08)
> Issue: [#1314](https://github.com/Popoboxxo/agent-meta/issues/1314) (offen) · Präzedenz: PR [#1481](https://github.com/Popoboxxo/agent-meta/pull/1481) (docs/INDEX-Pflege, 2026-12-06)
> Basis: `main` `032bdf9b` (dieser Checkout: Branch `feat/orchestrator-model-routing`; vor dem ersten Commit gegen den PR-Basis-Commit neu verifizieren)
> Klassifikation: **L / Bounded** (9–11 Dateien über alle Slices); Kern-Guard-Slice **M**. Kein Schema-/Datenmodell-Eingriff, keine neue öffentliche Laufzeit-Schnittstelle.
> Autor: Orchestrator (Phase 1) · Review: ausstehend
> Nicht in diesem Dokument: Implementierung, Testcode, Plan, Commits, Branch.

## Problem / Ziel / Nicht-Ziele

### Problem

Die Regel „jede Seite in `docs/<dir>/` muss aus einem Index erreichbar sein" existiert heute nur als ad-hoc-pytest-Datei in einem Konsumentenprojekt. Im Framework gibt es keine Regel, keinen testbaren Guard und keine Deklaration, welche Verzeichnisse überhaupt indexpflichtig sind. Gleichzeitig driften die vorhandenen Indizes messbar.

### Ist-Stand (am Code verifiziert, 2026-12-08)

| Issue-Aussage | Heute | Beleg |
|---|---|---|
| „Nichts in agent-meta states the rule, ships a test template" | reproduziert | `rules/1-generic/` hat 26 Regel-Dateien, keine `doc-index-freshness` |
| „`find docs -name index.md` returns nothing" | **teilweise stale:** per-Verzeichnis-`index.md` gibt es nicht, aber der zentrale Index `docs/INDEX.md` existiert (Grossschreibung; `find -name index.md` ist case-sensitiv) und ist als `fallback-index` konfiguriert | `docs/INDEX.md:1-9`; `.meta-config/project.yaml:70-72` |
| „`docs/plans` hat 63 Seiten, `docs/specs` 50, `docs/concepts` 12, `docs/reviews` 13" | **stale:** real sind `docs/plans` 102 Verzeichniseinträge, `docs/specs` 121 (120 `.md`), `docs/concepts` 18 (38 rekursive `.md`), `docs/reviews` 27. Der Index selbst ist ebenfalls stale: `specs (105)`, `reviews (15)`, `plans (105)`; `concepts (37)` ist fast korrekt | Verzeichnis-Reads; `docs/INDEX.md:63,195,330,337,427` |
| „only index-related check is `docs.py::check_readme_docs_index()` (hardcoded `docs/api/` → README, run from `scripts/consistency-check.py:254` against `_AGENT_META_ROOT`)" | reproduziert, **Zeile stale:** Funktionsstand `docs.py:100-122`, Aufruf `consistency-check.py:303` | s. links |
| „`config/project-config.schema.json` already has index-adjacent surfaces" | reproduziert | `spec-plan-workflow.index.{mode,fallback-index}` `:2618-2636`; `knowledge-engine.okf.auto-index` `:2418` |
| „ReqogniLoom-Guard deckt nur plans/features, CI-verdrahtet" | **nicht verifizierbar hier** (externes Repo) | — |
| „live proof: docs/concepts/memory-provider-abstraction.md ohne index.md, CI blieb grün" | **nicht verifizierbar hier** (Datei existiert nicht in diesem Repo) | — |
| Fehlende Erreichbarkeit / doppelte Guards pro Projekt | reproduziert (kein Guard; zentrale Index-Pflege ist manuell, #1481) | s. o. |

**Konkrete Drift heute (Dogfood-Beleg):** `docs/specs` hat 120 Markdown-Dateien, der Index führt die Sektion `specs` mit 105 Zeilen; `docs/reviews` hat 26 Markdown-Dateien gegen `reviews (15)`; die Sektion `### 2026-12` der Pläne listet 3 Zeilen (`docs/INDEX.md:69-71`), während `docs/plans` 22 `2026-12-*`-Dateien enthält. `concepts` ist dagegen fast aktuell (Index 37 vs. 38 rekursive `.md`). Der Index behauptet den Stand 2026-12-06 mit 480 Markdown-Dateien (`docs/INDEX.md:5`).

### Ziel

1. Eine deklarative Konvention: für jedes Top-Level-Verzeichnis unter `docs/` gilt genau eine Politik — `indexed` (jede Seite muss verlinkt sein), `aggregate` (Verzeichnis einmal mit korrekter Anzahl gelistet), `exempt` (begründet). Ein neues Verzeichnis ohne Eintrag ist ein Fehler.
2. Ein Guard, der diese Politik mechanisch prüft, einmal implementiert und sowohl im Framework (`--validate`) als auch für Konsumenten (CLI im Submodul) nutzbar ist.
3. Respekt vor der bestehenden Config: `index.mode: off` → Skip; Knowledge-Engine besitzt den Index (`auto-index: true`) → Skip, sofern kein Index explizit angegeben wird.
4. Dogfood in agent-meta: Drift sichtbar machen (WARNING), dann per `--fix`/manueller Pflege beheben und auf ERROR stellen.

### Nicht-Ziele

- Kein Docs-Site-Generator und keine Migration von Seiteninhalten.
- Keine Änderung am ReqogniLoom-Guard (externes Repo).
- Kein neuer Config-Key: die Politik lebt im Guard-Modul, nicht im Projekt-Schema (das bestehende `index`-Surface wird nur gelesen).
- Kein Erzwingen von per-Verzeichnis-`index.md`: der zentrale `INDEX.md` bleibt der agent-meta-Weg; per-Verzeichnis-Indizes werden unterstützt, wenn vorhanden.

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

### IC-1314-1 — `scripts/lib/consistency/doc_index.py` (neu; Kern)

```python
INDEX_POLICY: dict[str, str] = {
    # "indexed" | "aggregate:<reason>" | "exempt:<reason>"
}

def check_doc_index(
    project_root: Path,
    *,
    index_path: Path | None = None,
    policy: Mapping[str, str] | None = None,
    legacy_patterns: Sequence[str] = (),
) -> list[Finding]
```

- Scannt `<project_root>/docs/*/` (nur Top-Level) und `docs/*.md` (Root-Seiten). `policy=None` → `INDEX_POLICY` (kein mutables Default-Argument).
- **Rekursion (für `indexed` und `aggregate` gleich):** alle `*.md` unterhalb des Verzeichnisses, rekursiv, ohne `index.md`/`INDEX.md`. Damit ist `concepts` (Index 37) gegen 38 rekursive Seiten nur 1 Abweichung, nicht 20.
- Index-Auflösung je Verzeichnis: `<dir>/index.md`, sonst der zentrale Index (`index_path`). Bei `aggregate` zählt nur der zentrale Index. Ist keiner vorhanden → Finding `doc-index.missing-index` (ERROR).
- Link-Erkennung: Markdown-Links `[text](target)`; `target` wird gegen das Verzeichnis des Index-Files normalisiert (`posixpath.normpath`, Anker `#…` entfernt, `%20` nicht dekodiert). **Kein Substring-Match** auf Seitennamen.
- `index.md`/`INDEX.md` sind selbst keine zu indexierenden Seiten.
- `aggregate`: Die Sektion braucht eine Zeile mit Link auf `<dir>/` und eine Zahl; die Zahl muss der Anzahl rekursiver `*.md` unter dem Verzeichnis entsprechen (Index-Dateien ausgenommen). Akzeptierte Formen: Heading `## <dir> (<n>)` **oder** Tabellenzeile, deren erste Zelle ein Link auf `<dir>/` ist und deren zweite Zelle die Zahl `<n>` enthält (z. B. `| [spikes/](spikes/) | 4 | … |`). Andere Zahlen in der Zeile (Titel, Datum) zählen nicht.
- Root-Seiten `docs/*.md`: eigene Politik `ROOT_FILES_POLICY = "indexed"`; jede Root-Seite (außer `INDEX.md`) muss im Root-Abschnitt des Index verlinkt sein.
- Fehlerpfade: nicht lesbarer Index → 1 Finding `doc-index.unreadable-index` (ERROR), kein Crash; fehlende `docs/` → `[]`; leeres Verzeichnis (nur `.gitkeep`) → kein Finding; Pfad, der auf einen `legacy[]`/`unmanaged[]`-Pattern passt, wird übersprungen (Matching wie `artifact_locations._matches_any`, Wiederverwendung statt Duplikat).

Findings (Check-IDs, Präfix `doc-index.`):

| ID | Severity | Bedingung |
|---|---|---|
| `doc-index.missing-entry` | ERROR | Seite in `indexed`-Verzeichnis nicht verlinkt |
| `doc-index.unlisted-dir` | ERROR | Top-Level-Verzeichnis mit `*.md`, aber ohne Politik-Eintrag |
| `doc-index.missing-index` | ERROR | weder per-Verzeichnis- noch zentraler Index vorhanden |
| `doc-index.dangling-entry` | WARNING | Index-Link zeigt auf nicht existierende Datei |
| `doc-index.stale-count` | WARNING | `aggregate`-Zahl ≠ reale Anzahl |
| `doc-index.unreadable-index` | ERROR | Index nicht lesbar |

### IC-1314-2 — `scripts/doc-index-check.py` (neues CLI, Konsumenten-Einstieg)

```text
python3 scripts/doc-index-check.py [--root PATH] [--index PATH] [--json] [--fix [--write]]
```

- Exit 0 = keine ERRORs (WARNINGs erlaubt), 1 = mindestens ein ERROR (einschließlich `doc-index.unreadable-index`), 2 = Nutzungs-/CLI-Fehler (ungültige Argumente, `--index`-Pfad nicht lesbar, `--root` fehlt).
- `--index PATH` überschreibt jede Config und jeden Selbst-Skip (expliziter Wille des Users).
- `--fix` ohne `--write`: druckt die fehlenden Zeilen (dry-run). `--fix --write`: ergänzt sie in der Zieldatei; idempotent (zweiter Lauf ändert nichts); fügt nur Zeilen hinzu, löscht nie. **Fix-Bereich: ausschließlich `doc-index.missing-entry`** (nicht `stale-count`, nicht `dangling-entry`).
- Titel/Status/Datum werden aus dem Dateikopf gelesen (erste `#`-Zeile; optional `> Status:`; Datum aus Dateinamen `YYYY-MM-DD`), Fallback `—`.

### IC-1314-3 — Config-Selbst-Skip (bestehendes Surface, keine neuen Keys)

Gelesen aus `.meta-config/project.yaml` (`load_yaml_file`, Fehler → Defaults):

| Zustand | Verhalten |
|---|---|
| `--index` explizit | immer prüfen |
| `spec-plan-workflow.index.mode: off` | Skip, INFO-Zeile `doc-index: skipped (index mode off)` |
| `mode: knowledge-engine` **und** `knowledge-engine.okf.auto-index: true` | Skip, INFO-Zeile `doc-index: skipped (knowledge engine owns indexing)` |
| `mode: knowledge-engine` **und** `auto-index: false` | prüfen gegen `fallback-index` (Default `docs/INDEX.md`) |
| `mode: file-index` | prüfen gegen `fallback-index` |
| Config fehlt/unlesbar | prüfen gegen Default-Index (fail-open zur Prüfung, nicht zum Skip) |

### IC-1314-4 — `rules/1-generic/doc-index-freshness.md` (neue Lazy-Rule)

- Enthält die Politik-Tabelle (Verzeichnis → `indexed|aggregate:<Grund>|exempt:<Grund>`), die Begründung für Aggregate-/Exempt-Verzeichnisse und den Verweis auf das CLI.
- **Kanal-Registrierung:** `channel: skill` ist keine Eigenschaft der Rule-Datei, sondern des `lazy:`-Eintrags in `config/rules-presets.yaml` (`channel: skill`, `skill-description`) und der Pointer-Tabelle in `rules/1-generic/use-lazy-rules.md` (handgepflegt, `:5-29`). Beide Dateien gehören zum Slice.
- Ein Meta-Test parst die Tabelle aus der Rule und vergleicht sie mit `INDEX_POLICY` (eine Quelle, zwei Darstellungen; Abweichung = Test rot).

### IC-1314-5 — Verdrahtung `scripts/consistency-check.py`

- Neuer Aufruf `findings += check_doc_index(root, index_path=resolved_index, legacy_patterns=matrix.legacy + matrix.unmanaged)` im globalen Block (nach `check_readme_docs_index`, `:303`).
- Erste Einführung WARNING-only für agent-meta (Report-Modus: ERRORs werden als WARNING ausgegeben und im Text als `[report-only]` markiert), damit der Build nicht sofort rot wird; Umschalten auf ERROR nach dem Backfill (eigener PR).
- `check_readme_docs_index` bleibt unverändert bestehen (Abgrenzung: dort geht es um README-Links, hier um `docs/INDEX.md`).

## Datenfluss

```
project.yaml (spec-plan-workflow.index.*, knowledge-engine.okf.auto-index)
  → resolve index mode        [off | knowledge-engine | file-index]
  → Skip ODER Zieldatei: per-dir index.md > zentraler INDEX

docs/*/ (Top-Level) + docs/*.md
  → INDEX_POLICY[dir]  [indexed | aggregate | exempt | fehlt]
  → Markdown-Links des Index parsen → normalisieren → Menge verlinkter Ziele
  → indexed:  jede Seite in der Menge?   sonst doc-index.missing-entry
  → aggregate: Link <dir>/ + Zahl == count(md)? sonst stale-count / missing-entry
  → fehlt in POLICY und hat *.md: doc-index.unlisted-dir
  → legacy[]/unmanaged[]-Pattern: überspringen

--fix: fehlende Zeilen aus Dateikopf erzeugen → dry-run | --write
```

## Acceptance Criteria (nummeriert, testbar)

- **AC-1314.1** Given `rules/1-generic/doc-index-freshness.md`, When der Meta-Test die Politik-Tabelle parst, Then ist sie identisch zu `INDEX_POLICY` im Guard-Modul (Format `indexed` / `aggregate:<Grund>` / `exempt:<Grund>`), jede Aggregate-/Exempt-Zeile trägt einen nicht-leeren Grund, und `config/rules-presets.yaml` (`lazy:`-Block) sowie `rules/1-generic/use-lazy-rules.md` enthalten den Rule-Eintrag.
- **AC-1314.2** Given ein Fixture-Projekt mit `docs/concepts/a.md` und einem `docs/INDEX.md` ohne Link auf `a.md`, When `check_doc_index` läuft, Then genau ein `doc-index.missing-entry` (ERROR) für `docs/concepts/a.md`.
- **AC-1314.3** Given ein Fixture mit `docs/brandneu/x.md` (kein Politik-Eintrag), Then genau ein `doc-index.unlisted-dir` (ERROR).
- **AC-1314.4** Given `aggregate`-Verzeichnis `docs/spikes` mit 3 `*.md`, Index-Zeile `[spikes/](spikes/) | 3`, Then 0 Findings; bei Index-Zahl 2 → genau ein `doc-index.stale-count` (WARNING).
- **AC-1314.5** Given ein Index-Link auf `docs/plans/entfernt.md`, das nicht existiert, Then genau ein `doc-index.dangling-entry` (WARNING).
- **AC-1314.6** Given `docs/runbooks/.gitkeep` (keine `.md`), When der Check läuft, Then 0 Findings für dieses Verzeichnis.
- **AC-1314.7** Given ein Pfad, der auf `legacy[]` (z. B. `docs/plans/audit-*.md`) passt, Then kein `missing-entry` für die Datei.
- **AC-1314.8** Given Config-Varianten, When das CLI läuft, Then: `mode: off` → Exit 0 + Skip-Zeile; `knowledge-engine` + `auto-index: true` → Skip; `knowledge-engine` + `auto-index: false` → prüft `fallback-index`; `file-index` → prüft `fallback-index`; `--index` explizit → prüft immer; fehlende Config → prüft Default, kein Crash. Der Skip-Fall wird separat assertiert (Exit 0 + Skip-Zeile), nicht über erwartete Findings.
- **AC-1314.9** Given `docs/plans/index.md` und ein zentraler Index, When geprüft wird, Then gilt der per-Verzeichnis-Index für `plans` (zentraler Index für andere Verzeichnisse), und `index.md` selbst ist keine indexpflichtige Seite.
- **AC-1314.10** Given ein zentraler Index, in dem `concepts/a.md` nur als Prosa (`a.md` in einem Satz, kein Link) vorkommt, Then bleibt es bei `missing-entry` (kein Substring-Match).
- **AC-1314.11** (Dogfood) Given den Branch, When `python3 scripts/doc-index-check.py --index docs/INDEX.md` läuft (expliziter Index überschreibt den Selbst-Skip), Then erscheinen die aktuelle Drift als Findings mit den realen Zählungen für `specs`, `reviews` und `plans` (Zahlen im PR belegt), und der Exit-Code ist 1 (ERRORs) bzw. 0 im `[report-only]`-Modus der Verdrahtung.
- **AC-1314.12** Given den Backfill-PR, When der Check auf ERROR gestellt läuft, Then 0 `doc-index.missing-entry` und 0 `doc-index.unlisted-dir`; `docs/INDEX.md` nennt einen neuen Stand mit Datum.
- **AC-1314.13** Given `--fix` gegen ein Fixture, When zweimal `--fix --write` läuft, Then ist die zweite Ausführung ein No-op (idempotent) und nur die Index-Datei geändert.
- **AC-1314.14** Given der Branch, When `python3 scripts/sync.py --validate` läuft, Then grün, und `docs.readme_index` ist weiterhin aktiv.
- **AC-1314.15** Given `python -m pytest -q tests/test_doc_index_freshness.py tests/test_doc_index_policy_doc.py`, Then grün.
- **AC-1314.16** Given `docs/hook-latency-baseline.md` (Root-Seite) ohne Index-Link, Then genau ein `doc-index.missing-entry`; mit Link im Root-Abschnitt → 0.
- **AC-1314.17** Given ein `aggregate:<Grund>`-Verzeichnis mit Heading-Form `## spikes (4)` und eines mit Tabellenzeile, Then werden beide Formen erkannt und falsche Zahlen als `doc-index.stale-count` gemeldet.

## Offene Fragen + Risiken

**Offene Fragen (mit Default):**

- **Q1 (Indexform):** per-Verzeichnis `index.md` oder zentraler `INDEX.md`? **Default:** zentral bleibt der agent-meta-Weg; per-Verzeichnis wird unterstützt und gewinnt lokal (AC-1314.9). So funktionieren beide Konsumentenformen.
- **Q2 (Dogfood-Ziel):** alle Verzeichnisse voll indexieren oder Aggregate-Modell beibehalten? **Default:** Aggregate-Modell bleibt für Massenverzeichnisse (`superpowers`, `architecture`, `ui`, …), weil #1481 zeigt, dass vollständige Einzelindexierung Pflegekosten erzeugt; `plans`, `specs`, `concepts`, `reviews`, `api`, `adr`, `analysis`, `guides` bleiben voll indexiert.
- **Q3 (ERROR-Zeitpunkt):** sofort ERROR oder erst WARNING? **Default:** ein Release Zyklus `[report-only]`, dann ERROR nach Backfill (AC-1314.11/12). Grund: #1314 selbst sagt „report, not block, on first introduction".
- **Q4 (Fix-Modus):** im Scope? **Default:** ja, aber separater Slice (AC-1314.13), weil er den Backfill mechanisiert.

**Risiken:**

- **R1 INDEX-Pflege-Kosten:** vollständige Einzelindexierung großer Verzeichnisse veraltet schnell. Mitigation: Aggregate-Politik + Guard, der Drift sofort zeigt.
- **R2 Falsche Link-Auflösung:** verschiedene Index-Stile (`analysis/x.md` vs `./x.md` vs `/docs/x.md`). Mitigation: Normalisierung relativ zum Index-Verzeichnis, Fixtures für alle Formen, kein Substring-Match (AC-1314.10).
- **R3 Config-Overreach:** Selbst-Skip könnte den Guard in agent-meta dauerhaft abschalten (mode ist heute `knowledge-engine` + `auto-index: true`). Mitigation: AC-1314.11 fordert den Dogfood-Lauf mit expliziter Option; die Deviation wird im Regel-Dokument begründet, und `--index` erzwingt immer.
- **R4 Scope-Creep:** `--fix` und Backfill können groß werden. Mitigation: drei Slices (Guard → Backfill/ERROR → `--fix`).

## 6. Slices und PR-Split

| Slice | Inhalt | Klasse |
|---|---|---|
| **1** | Rule + `doc_index.py` + CLI + `--validate`-Verdrahtung (report-only) + Tests | **M / Bounded** (6-7 Dateien) |
| **2** | Dogfood-Backfill `docs/INDEX.md` + Umschalten ERROR | **M / Bounded** (2-3 Dateien) |
| **3** | `--fix` (dry-run/write) + Tests | **S / Bounded** (2 Dateien) |

## Trace-Anker: spec-id: SPEC-doc-index-freshness-1314
