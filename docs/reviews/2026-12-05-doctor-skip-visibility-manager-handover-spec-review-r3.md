# Review — Doctor-Skip-Sichtbarkeit & Manager-Clean-Handover (#1461) — Spec, Runde 3 (FINAL)

> **Reviewed artefact:** `docs/specs/2026-12-05-doctor-skip-visibility-manager-handover-spec.md` (Status: Entwurf, Rev. 1.2)
> **Reviewer:** concept-reviewer
> **Datum:** 2026-12-05
> **Basis:** Arbeitsbaum über `abb08593` (read-only)
> **Verdict:** APPROVED (0 critical, 0 major, 0 blocking minor, 2 editorial nits)

## Scope

Runde 3 prüft ausschließlich die zwei Blocker aus Runde 2 (R2-1, R2-2) und die
vier Minors (R2-3…R2-6) sowie die drei Zusatzbehauptungen des Auftrags
(Dateizahl, AC-Zahl, keine nicht-ausführbaren Kommandos). Kein Testlauf.

## Delta-Abnahme

### R2-1 — Dateizahl im L-Band: **behoben**

- `:22` „PR-A **6** und PR-B **14** modifizierte Dateien = **20** gesamt (L-Band 9–20)";
  `:8`, `:18`, `:568-570` stimmen überein; PR-B-Liste `:539-559` ist mit **14**
  Nummern vollständig durchgezählt.
- Run-only-Liste separat und ausdrücklich nicht zählend `:561-566`
  (u. a. `test_template_slimming_equivalence.py` — nur AC-B10-Ausführung,
  `:514-515`).
- Master-Rule-Schwelle `rules/1-generic/spec-plan-workflow.md:29-34`
  (L = 9–20): **20 ≤ 20** → **L hält**, ADR-7 `:659` bleibt gültig.
- **V0-Schritt 10** (`:591-593`) notiert `git status --porcelain` als **leere**
  Baseline vor dem ersten Commit — der Bezugspunkt für die Mengengleichheit in
  AC-B7 (a) ist damit definiert.

### R2-2 — AC-B7 zweigeteilt: **behoben**

- **(a)** `:467-487`: erschöpfende Liste, abgezählt **14 Pfade**, deckungsgleich
  mit der PR-B-Dateiliste (Template, 5 Testmodule, `slimming-golden`,
  `test_context_budgets`, `generated-file-hashes`, `ac01-baseline`,
  `test_project_context_injection_render`, `test_opencode_v2_surface`,
  `standalone`, `rebaseline-log`, `test_ac01_render_identity`). Assertion ist
  jetzt `git status --porcelain`-**Mengengleichheit** (keine zusätzliche, keine
  fehlende Zeile) plus `sync.py --check` Exit 0 — beobachtbar und falsifizierbar.
- **(b)** `:489-500`: die sieben regenerierten Gruppen (3 + 9 Manager-Keys,
  `standalone`, `slimming-golden`, `_GOLDEN_CORPUS_SHA256`, `_FIXTURE_TREES`,
  `rebaseline-log.jsonl`) sind als **Teilmenge** formuliert; die Restmenge ist
  korrekt abgezählt („die übrigen **sieben** Pfade": Template + 5 Testmodule +
  neuer Logblock) — 7 + 7 = 14, arithmetisch konsistent.
- Provider-Renders (`:485-487`, `:367`) bleiben „generiert, gitignoriert, nicht
  committet" — deckt sich mit `.gitignore:13,15,35`.

### R2-3 — Historie bleibt Historie: **behoben**

- IC-B3 `:336-343` und AC-B5 `:449-458` grenzen die Umnummerierung auf den
  **aktuellen** Zustand (`_OPTIMIZER_HEADING :338` + Assertions/Docstrings
  `:506,516,521,527,547,551,626` in `test_meta_optimizer_role.py`) ein.
- Die datierten Logblöcke (`test_context_budgets.py:70-83,457-469`,
  `test_ac01_render_identity.py:191,208,215`,
  `test_template_slimming_equivalence.py:82,94,104`) bleiben ausdrücklich
  unverändert; in `test_ac01_render_identity.py` kommt **ein neuer** Logblock
  hinzu (PR-B Position 14, `:558-559`), in `test_context_budgets.py` ein
  **neuer** Re-Pin-Kommentar (Position 7, `:550-551`). R6 `:617-621` sagt
  dasselbe.

### R2-4 — `severity` als Skip-Klasse ohne Cap: **behoben**

- `:175` + `:181-187`: bei `severity_source="registry"` die
  Registry-Deklaration, bei `"runtime"` der Laufzeit-Wert; der
  `_effective_severity`-Cap (`doctor.py:163-168`) ist ausdrücklich **nicht**
  anzuwenden, mit der AC-A3-Folge (`ERROR: 3`) als Begründung. IC-A3 `:244-245`
  wiederholt es an der Zählstelle. Damit ist die Fehlinterpretation, die AC-A3
  hätte rot machen können, ausgeschlossen.

### R2-5 — `strict_fails` präzisiert: **behoben**

- `:177` + `:188-192`: „dieser Skip erzeugt ein Finding, das unter `--strict`
  den Exit auf 1 hebt"; Exit **2** über `registry-invalid`
  (`cli_commands.py:1693-1694`) ist ausdrücklich **nicht** Teil des Flags;
  `strict_fails=False` heißt **nicht** „strict ist grün". IC-B3 `:332-334`
  schreibt die Lesart in §10b fest — die falsche Manager-Folgerung ist damit
  vertraglich ausgeschlossen.

### R2-6 — ADR-6: **behoben**

- `:658` nennt **AC-B8** („Delta-Liste im Re-Pin-Kommentar") statt der
  Fremd-Nummer AC-26.

### Zusatzbehauptungen

- **25 ACs:** A13 (`:380-428`) + B12 (`:432-522`) = 25; Header `:8` stimmt.
- **Keine neuen Widersprüche** in den geprüften Deltas; die
  Mengen-/Teilmengen-Arithmetik in AC-B7 (a)/(b) ist konsistent (14 = 7 + 7).
- **Keine nicht-ausführbaren Kommandos:** `--validate`, `--check`,
  `--render-standalone --check`, `measure_context_repin.py --profile full|compact`
  (`:501-505`, `scripts/measure_context_repin.py:32`), `git status --porcelain`,
  `pytest`-Aufrufe — alle Flags existieren (`scripts/sync.py:352,368,505`;
  `scripts/measure_context_repin.py:140-145`).

## Residuale redaktionelle Nits (nicht blockierend)

1. **Q3 `:638`** sagt weiter „zwei (A 6, **B 15**)" — Header und Dateiliste
   sagen B 14. Reine Zahl im Trade-off-Text; in Rev. 1.3 oder im Plan
   mitziehen.
2. **AC-B7 (b) `:496-500`** klassifiziert `tests/test_context_budgets.py`
   (den `_IST_FULL`/`_IST_COMPACT`-Re-Pin aus AC-B8) als „Quell-/Teständerung…
   keine Rebaseline-Artefakte", während R4 `:607-613` dieselbe Fläche
   ausdrücklich als „Rebaseline-Fläche (manuell bzw. über
   `measure_context_repin.py`)" führt. Präziser: „hand-gepflegte Re-Pin-Fläche,
   nicht helper-generiert". Die bindende Hälfte (a) ist davon unberührt; die
   Zählung 7 + 7 bleibt korrekt.

## Verdict

**APPROVED.** Die beiden Blocker aus Runde 2 sind geschlossen: die
Dateimenge liegt mit 20 (6 + 14) im L-Band der Master-Rule und ist in einer
separaten, nicht zählenden Run-Liste sauber getrennt; AC-B7 trennt jetzt die
erschöpfende `git status`-Mengengleichheit aller 14 Pfade von der
Teilmengen-Aussage über regenerierte Flächen und benennt Provider-Renders als
generiert/gitignoriert. Die vier Minors sind eingearbeitet (Historie bleibt
Historie, Skip-Severity ohne Cap, präzisiertes `strict_fails`, ADR-6 → AC-B8),
der V0-Preflight enthält die leere `git status`-Baseline, die 25 ACs sind
falsifizierbar und alle Kommandos ausführbar. Die zwei verbleibenden Punkte
sind redaktionell (Q3-Zahl, Klassifikationswortlaut in AC-B7 (b)) und
blockieren nicht.

**Nächster Schritt:** `Status: APPROVED` (Datum) setzen → Plan nach
`writing-plans` → `quality_pipelines.concept-driven-dev` (approve → plan).
