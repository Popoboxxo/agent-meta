# Review — Doctor-Skip-Sichtbarkeit & Manager-Clean-Handover (#1461) — Spec, Runde 2

> **Reviewed artefact:** `docs/specs/2026-12-05-doctor-skip-visibility-manager-handover-spec.md` (Status: Entwurf, Rev. 1.1)
> **Reviewer:** concept-reviewer
> **Datum:** 2026-12-05
> **Basis:** Arbeitsbaum über `abb08593` (read-only; Zeilenanker lokal gegengeprüft)
> **Verdict:** CHANGES_REQUESTED (0 critical, 2 major, 3 minor, 1 info)

## Scope

Runde 2 prüft **nur die Deltas** gegen die Findings der Runde 1
(M1–M8, m1–m16, i1–i2) sowie drei neu eingeführte Behauptungen: Dateizahl
(21) und Klassifikation, AC-Zahl (25), Ausführbarkeit aller genannten
Kommandos. Kein Testlauf.

## Delta-Abnahme Runde 1

| Finding | Stand | Beleg in Rev. 1.1 |
|---|---|---|
| **M1** kanonisches `skipped_detail` | **behoben** | `:178-198`: `detail: dict[(issue_id, reason)]`, `setdefault` (erster Treffer), sortiertes Tupel `:182`, `skipped` als Projektion `:186-188`, Provider-Semantik `:183-185`; AC-A2 als **Mengen**-Gleichheit `:358-362`; fünf Add-Stellen inkl. `_run_entry`-Signatur `:193-195` |
| **M2** `notify`-Unterscheidung | **behoben** | `SkippedCheck.strict_fails` `:174`, Herleitung `=notify` `:327`, `notify=False`-Stellen `doctor_detectors.py:334,359,487,490` (alle vier verifiziert), Triage geteilt `:292-293`, AC-A6 `:373-378` |
| **M3** AC-B4 | **behoben** | `:417-422`: (a) Repo-Render ohne Optimizer-Sektion, (b) Template + synthetischer Render → `§10e`; Repo-Inaktivität `:119-121` deckt sich mit `.claude/agents/agent-meta-manager.md` (nur `:296`,`:314`) |
| **M4** AC-B7 versionierte Flächen | **teilweise** | Provider-Renders als gitignoriert deklariert `:442-443`, `rebaseline-log.jsonl` ergänzt `:441` (howto `docs/howto/rebaseline.md:117`: tracked) — aber „die **einzigen** geänderten versionierten Artefakte" bleibt falsch, siehe **R2-2** |
| **M5** `--profile` | **behoben** | AC-B8 `:444-448`, V0-7 `:518-519`; `measure_context_repin.py:32` (`full|compact`) korrekt benutzt |
| **M6** Major-Bump | **behoben** | `:23-25`, IC-B3 `:317`, ADR-4 `:582`, AC-B6 `:429-433`; Testnamen `:432-433`; R8 `:550-553` (kein `based-on` im Repo — bestätigt) |
| **M7** F7-Argumentation | **behoben** (mit Folgefehler R2-1) | `:11-18` argumentiert additiv/schema-stabil, ADR-7 `:585`; **aber** Satz „Die Dateizahl (21) bleibt L" |
| **M8** `--validate` | **behoben** | AC-A13 `:400-402`, AC-B12 `:462-464`, V0-8 `:520` |
| m1–m16, i1–i2 | **behoben** | m1 `:104-107`; m2 `:594` (`scripts/lib/consistency/spec_plan.py:409-431`, `:423` verifiziert); m4 `:395,457`; m5 `:203-206,315-316`; m6 `:196-199,222`; m7 `:193-195,332`; m8 `:241-247,366-367`; m9 `:44-53`; m10 `:114-116,311-314,412-416`; m11 `:458-461`; m12 `:432-433`; m13 `:434-443,536-542` (PR-B Position 13); m14 `:297-305`; m15 `:154-158`; m16 `:263-266`; i1 `:58,509-511`; i2 `:526-529` |
| AC-Zahl | **korrekt** | A13 + B12 = 25 (`:352-464`), Header `:8` |
| Kommandos ausführbar | **ja** | `--validate` (`sync.py:352ff`), `--check`, `--render-standalone --check` (`:505-509`), `measure_context_repin --profile full|compact`, alle 15 genannten Testdateien existieren |

## Findings

### R2-1 — MAJOR — 21 Dateien sind nach der Master-Rule XL, nicht L

**Spec:** `:18` („Die Dateizahl (21) bleibt L"), `:22` („21 gesamt, je ≤ 20"), `:502`
(„PR-A 6 + PR-B 15 = 21; jeder PR ≤ 20. **Kein XL**"), ADR-7 `:585`.

`rules/1-generic/spec-plan-workflow.md:29-34` bildet die Klasse auf die
**Dateimenge der Anfrage** ab: M 3–8, L **9–20**, XL **>20**. 21 Dateien sind
damit XL → Architectural mit „vorgelagertem Systemdesign". Die Klassifikation
ist nicht per PR definiert; die Spec hat in Rev. 1.0 selbst die *gemeinsame*
Menge (damals 17) als Begründung für den Split herangezogen (`:8` Rev. 1.0).
Die Aussage „21 bleibt L" ist damit eine Regelverletzung, nicht eine Auslegung.
Dass der Mehr-Zuwachs (4 Dateien) aus den Review-Fixes stammt, ändert die
Schwelle nicht.

**Vorschlag (eine Datei reicht):** `tests/test_template_slimming_equivalence.py`
aus PR-B streichen (Position 15) — die dortigen `§10c`-Nennungen
(`:82,94,104`) sind historische Rebaseline-Logblöcke und dürfen unverändert
bleiben (siehe R2-3); die Datei hat keinen funktionalen Pin auf den Manager.
Dann PR-B 14, gesamt 20 → L hält, ADR-7/Header bleiben unverändert gültig.
Alternative: XL akzeptieren und ein vorgelagertes Systemdesign in die Pipeline
aufnehmen — für diesen Change unverhältnismäßig. Keine dritte Variante
(„per PR zählen"), die Regel kennt sie nicht.

### R2-2 — MAJOR — AC-B7 behauptet weiterhin, die Liste sei die *einzige* Änderung „versionierter Artefakte"

**Spec:** `:434-443` (AC-B7).

Der Fix aus M4 hat die *falschen* Einträge (Provider-Renders) entfernt, aber die
Aussage nicht auf die tatsächlich beobachtete Menge eingegrenzt: `git status --short`
zeigt auf dem PR-B-Branch **alle 15** Positionen der Dateiliste, also zusätzlich
das Template, sechs Testdateien mit Pins/Assertions (`test_meta_optimizer_role.py`,
`test_test_environments_manager_recipe.py`, `test_release_checklist_texts.py`,
`test_meta_doctor_role.py`, `test_context_budgets.py`, `test_ac01_render_identity.py`)
und die beiden Literal-Dateien. Diese sind ebenfalls versioniert. „Then … die
einzigen geänderten versionierten Artefakte sind: [7 Gruppen]" ist damit als
wörtliche Assertion nicht erfüllbar — und AC-B7 ist das zentrale
Rebaseline-Gate.

**Vorschlag:** AC-B7 in zwei Sätze teilen:
(a) `sync.py --check` Exit 0, und `git status --short` enthält **genau** die
Pfade der Dateiliste §PR-B;
(b) unter den **generierten/rebaselineten** Flächen ändern sich ausschließlich
die sieben genannten Gruppen. Provider-Renders bleiben „generiert, gitignoriert,
nicht committet" (Text unverändert übernehmen).

### R2-3 — MINOR — AC-B5 schreibt historische Rebaseline-Logs um

**Spec:** `:423-428` (AC-B5), `:499-500` (PR-B Positionen 14/15).

Die `§10c`-Nennungen in `tests/test_context_budgets.py:70-83,457-469`,
`tests/test_ac01_render_identity.py:191,208,215` und
`tests/test_template_slimming_equivalence.py:82,94,104` sind **datierte
Rebaseline-Logblöcke** („Task 30 (2e.4): the manager template gains the section
`## 10c. Optimizer-…`"). Ein Ersetzen durch „§10e" behauptet, der Abschnitt sei
damals als §10e eingeführt worden — falsche Historie. In
`test_context_budgets.py` kommt hinzu, dass der neue Re-Pin einen **neuen**
Kommentarblock braucht, nicht eine Umschreibung des alten.

**Vorschlag:** AC-B5 auf **aktuellen** Zustand begrenzen:
`_OPTIMIZER_HEADING` (`:338`) und die Assertions-/Docstring-Texte in
`tests/test_meta_optimizer_role.py` (`:506,516,521,527,547,551,626`) auf `§10e`.
Für die Logblöcke: unverändert lassen; in `tests/test_ac01_render_identity.py`
**einen neuen** Logblock für diese Rebaseline mit korrekter Nummerierung
anhängen (Konvention `conventions`, AC-01-Rebaseline). Damit entfällt Position 15
und R2-1 ist mit erledigt.

### R2-4 — MINOR — `SkippedCheck.severity` ist als „effektiver Bucket" fehldefiniert

**Spec:** `:172` (Feldkommentar), `:222` (`skipped_by_severity` über `s.severity`),
`:331` (registry-invalid → `severity=ERROR`), AC-A3 `:363-364`.

Der Wert ist je Grund etwas anderes: bei `predicate`/`fixed-in` die
**Registry-Deklaration** (kein Treffer, also keine effektive Severity —
`_effective_severity` braucht einen `Hit`), bei `registry-invalid` hart `ERROR`,
obwohl das zugehörige Finding ohne `--strict` WARNING ist, bei
`detector-unavailable` die Laufzeit-WARNING. Ein Umsetzer, der „effektiver
Bucket" wörtlich nimmt, könnte den ADR-11-Cap (`_effective_severity`,
`doctor.py:163-168`) anwenden und `context-hard-cap-truncation` als WARNING
zählen — AC-A3 (`ERROR: 3`) würde rot. Der Datenfluss `:326-332` ist korrekt,
der Feldkommentar nicht.

**Vorschlag:** Kommentar ersetzen durch „Severity-Klasse des Skips:
Registry-Deklaration (`severity_source="registry"`) bzw. Laufzeit-Severity
(`"runtime"`); **kein** `_effective_severity`-Cap". Ein Satz in IC-A3 genügt.

### R2-5 — MINOR — `strict_fails=False` für `registry-invalid`, obwohl `--strict` mit 2 endet

**Spec:** `:174` („nur detector-unavailable mit notify=True"), `:331`
(`registry-invalid → strict_fails=False`), Clean-Definition `:275-277`.

Ein Manager, der `strict_fails` als „bricht `--strict`" liest (so verwendet es
§10d `:292-293`), schließt bei einem `registry-invalid`-Skip auf „strict ist
grün" — tatsächlich liefert `_doctor_exit_code` unter `--strict` **2**
(`cli_commands.py:1693-1694`). Die separate Triage-Zeile `:294` fängt das
fachlich ab, der Feldname verspricht aber mehr als er hält.

**Vorschlag:** In IC-A1/IC-A3 präzisieren: „`strict_fails` = *dieser Skip*
erzeugt ein strict-failendes Finding (nur `detector-unavailable`/`notify=True`);
Exit 2 über `registry-invalid` ist **nicht** Teil des Flags." Alternativ Feld
`adds_strict_failure_finding` nennen.

### R2-6 — INFO — ADR-6 verweist auf „AC-26", die es in dieser Spec nicht gibt

**Spec:** `:584`. Die Dokumentationspflicht beim Re-Pin stammt aus einer älteren
Spec (Rev. 1.0 hatte denselben Verweis). Entweder als „AC-B8 (Delta-Liste im
Re-Pin-Kommentar)" formulieren oder die Fremd-AC-Nummer als Zitat kennzeichnen.

## Verdict

**CHANGES_REQUESTED.** Die acht Major-Findings der Runde 1 sind inhaltlich
abgearbeitet: `skipped_detail` ist kanonisch und invariantentauglich,
`strict_fails` trennt die beiden `detector-unavailable`-Klassen, die drei
nicht prüfbaren ACs sind geteilt bzw. umformuliert, der Major-Bump ist
konventionskonform, F7 ist argumentiert und `--validate` ist als Gate in beiden
PRs verankert. Alle genannten Kommandos sind ausführbar, die 25 ACs sind
zählbar und überwiegend falsifizierbar.

Blockierend sind nur noch zwei Punkte, beide mechanisch behebbar:
**R2-1** — 21 Dateien sind nach der Master-Rule XL; entweder eine Datei
streichen (empfohlen: die kommentar-only `test_template_slimming_equivalence.py`,
Position 15) → 20 Dateien, oder Architectural mit Systemdesign akzeptieren.
**R2-2** — AC-B7 muss zwischen „alle geänderten Pfade" und „generierte/
rebaselinete Flächen" trennen, sonst ist die AC als `git status`-Assertion
falsch.

Mit diesen zwei Änderungen plus den drei Minors (R2-3 bis R2-5) ist die Spec in
Runde 3 approvbar; R2-3 löst dabei R2-1 gleich mit.

**Nächster Schritt:** Rev. 1.2 → Runde 3 (nur R2-1/R2-2 + R2-3-Nebenwirkung)
→ `Status: APPROVED` → Plan.
