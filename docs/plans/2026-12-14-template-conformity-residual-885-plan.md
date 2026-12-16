# Framework-Konformitäts-Audit der Templates — Rest-Scope (#885) Implementation Plan

> Status: APPROVED (2026-12-16) — Freigabe durch den User (Welle B); Spec APPROVED (2026-12-16).
> Rev. 1 (2026-12-14): Ersterstellung; Task-Schnitt gegen die Spec (8 ICs, 15 ACs, D1–D9) gelegt.
> Rev.: 1 · Issue: #885 · Datum: 2026-12-14
> Klassifikation: **L** — 22 handgeschriebene Dateien (14 bestehend + 8 neu) in **fünf** Scheiben:
> S1 3 · S2 4 · S3 3 · S4 4 · S5 12 Datei-Berührungen (26) → **19 Tasks** (3+4+3+4+5).
> Basis: `agent-meta` v2.0.0-beta.16 (`README.md:3`), Arbeitsbaum 2026-12-14.
> Diese Plan-Runtime hat keine Shell: alle `datei:zeile`-Anker stammen aus Spec-Anhang A und wurden
> hier nur stichprobenartig per Read/Grep bestätigt (`test_template_rubric_lint.py:22,71,309-311`,
> `test_meta_doctor_role.py:224,284`, `provider_literals.py:66,77,79,93`); `docs/audits/` existiert
> nicht, die acht neuen Dateien existieren nicht. Keine Zahl dieses Plans ist hier neu gemessen.
> **Trace-Anker:** `spec-id: SPEC-template-conformity-residual-885`

**Goal:** Die acht belegten Lücken G1–G8 des #885-Rest-Scopes so schließen, dass **jeder**
Konformitäts-Check rotfähig ist und in **beiden** Kontexten läuft (Runner + pytest): Rubrik mit
gemessener, nur schrumpfender Baseline (G1), projekt-relative Symbol-Indexierung (G2), Provider-Literal
im Runner plus mechanischer Paritäts-Guard (G3), Größen-Schwellen als Check statt Prosa (G5), Audit-Lauf
nachweisbar über `docs/audits/` plus Kind `template` (G6), Rolle ohne falsches Sicherheitsnetz (G4) und
ein Assert statt totem Deckel (G7). G8 wird ausschließlich über den Close-Kommentar geschlossen — dieser
Plan enthält ihn nicht.

**Architecture:** Drei neue Consistency-Module (`template_rubric`, `template_size`,
`template_audit_evidence`) neben `provider_literals`; ein neuer Leaf-Helper `corpus_digest` in
`scripts/lib/discovery.py`; Registrierung aller neuen Checks im root-Block von
`scripts/consistency-check.py` (nicht im `--changed`-Per-Datei-Block, weil alle drei selbst über
`iter_role_templates` laufen). Gating kommt aus Daten, nicht aus Testcode: Rubrik-Baseline als YAML,
`RUNTIME_EXEMPT` als begründete Tabelle, Größen-Trefferzahl als Literal-Pin. Der Sync-End-Pfad
(`sync_pipeline.py:2604-2620`) bleibt report-only und wird **nicht** erweitert.

**Tech Stack:** Python 3 (Stdlib: `pathlib`, `hashlib`, `ast`, `re`, `dataclasses`), PyYAML (einzige
dokumentierte Runtime-Ausnahme), pytest, `scripts/consistency-check.py`, `scripts/sync.py --validate`,
`scripts/doc-index-check.py`, Markdown/YAML.

**Spec:** `docs/specs/2026-12-14-template-conformity-residual-885-spec.md` —
`spec-id: SPEC-template-conformity-residual-885`

## Ausführungs-Gate (bindend, vor jedem Task)

- **Gate 1 — Spec + Plan `APPROVED`: erfüllt (2026-12-16).** Die Spec und dieser Plan tragen
  `Status: APPROVED (2026-12-16)`; die User-Freigabe für #885 liegt vor (Welle B, 2026-12-15/16).
  Damit ist beidseitiges `APPROVED` gegeben und Tasks dürfen starten.
- **Gate 2 — Q2/Q3 sind ungemessene Zahlen: OFFEN, blockiert S3 und S4.** **Freigabe erteilt; Messung erfolgt in S1-T3.** Die Größe der
  Rubrik-Baseline (`>300 Zeilen`/`>20 KB`-Trefferzahl, Anhang A M7/M8, Q2/Q3) ist **nicht** gemessen;
  Anhang A M7 führt wörtlich „nicht gemessen". Vor S3-T2 (Trefferzahl-Pin) und vor S4-T2
  (Baseline-Datei) werden die Werte **gemessen und gepinnt, nicht geschätzt** — Messschritt ist
  `S1-T3`, die Pins entstehen in `S3-T2` (Größe) und `S4-T2`/`S4-T4` (Rubrik). Eine Zahl aus diesem Plan
  ist keine Messung.
- **Gate 3 — Q1 ist *kein* Gate dieses Plans.** Die Frage, was F-02/F-03 im Issue-Verlauf genau waren
  (im Issue nicht lesbar, kein `gh`), betrifft ausschließlich den **Close-Kommentar** (D9), nicht die
  Umsetzung. Kein Task hängt von Q1 ab; der Plan behauptet an keiner Stelle eine F-Nummer, sondern nur
  verifizierte Check-Zustände. Die Zuordnung F-Nr → Guard macht ein Mensch beim Schließen.

## Global Constraints

- **Provider-agnostisch:** kein `if provider ==`-Vergleich, keine provider-spezifische Verzweigung; alle
  Checks lesen ausschließlich `config/`-Daten (Spec N10, `provider-agnostic`-Skill).
- **Keine Template-Inhaltsänderung aus Stilgründen (N3):** nur `agents/1-generic/template-auditor.md`
  wird geändert (Gegenstand von G4/G5); jeder andere Template-Text bleibt byte-gleich.
- **Keine neue Provider-Allowlist (N4):** kein Eintrag in `provider_literal_allow` kommt hinzu, keiner
  entfällt; `agents/1-generic/mammouth-expert.md` bleibt toleriert, der strukturelle Umzug (F-06) ist
  ausdrücklich nicht Teil dieses Plans.
- **Keine Rubrik-Erweiterung (N5):** `RULES` bleibt bei `("R1","R2","R4","R5","R9","R11")`, Schwellen
  (160 Zeichen, 7 Bullets, 5 % DE-Marker) unverändert; geändert wird nur das **Gating**.
- **Kein neuer Severity-GAU (N8):** Größe und Audit-Nachweis sind WARNING; `context.over-hard-cap`
  bleibt in Phase 0 WARNING — kein Task plant es als ERROR oder in einem Gate ein. Ausnahme ist allein
  die absichtlich scharf werdende Rubrik (D1).
- **`context_size.py` unberührt (N9):** die 250-Zeilen-Grenze der Kontext-Datei ist ein anderes Objekt.
- **Fail-closed statt still:** fehlende/unlesbare Baseline → `templates.rubric-baseline-missing`
  (ERROR), nie „alles toleriert"; tote Exempt-/Baseline-Zeile → rot; unlesbare Datei → eigenes Finding,
  kein `continue`.
- **Eine Discovery-Wahrheit:** jeder neue Scanner nutzt `iter_role_templates(root,
  include_reserved=True)`; kein eigener Rollen-Glob (#1573/#820-Lehre).
- **Schreibposition ohne Pfad-Literal:** `docs/audits` steht in `_FRAMEWORK_PATH_LITERALS`
  (`artifact_locations.py:92-96`) — Rollentext nennt ausschließlich `{{ARTIFACT_AUDITS_DIR}}` plus
  `(kind: template)`.
- **Ein Commit pro Task**, Conventional Commits, Englisch, erste Zeile ≤ 72 Zeichen, kein BOM; pytest mit
  `--basetemp=/var/tmp/agent-meta-pytest`.
- **Ownership:** `scripts/consistency-check.py` wird von fünf Tasks berührt (S2-T1, S2-T3, S3-T3, S4-T3,
  S5-T2), `tests/test_template_integrity_checks.py` von zwei (S2-T3, S3-T1/S3-T2) — beide Dateien sind
  damit **nie** parallel; Parallel-Gruppen nur bei disjunkter Dateiliste.
- **Kein `gh`, kein Push, kein PR, kein Close** im Rahmen dieses Plans; der Close-Kommentar ist ein
  Mensch-Schritt nach S5 (Spec „Close-Strategie", D9).

## File Structure

Zählung nach Spec: **22 Dateien** = 14 bestehend + 8 neu, in 26 Datei-Berührungen
(S1 3 · S2 4 · S3 3 · S4 4 · S5 12); `scripts/consistency-check.py` 4×,
`tests/test_template_integrity_checks.py` 2× (Spec `:553-556`). Der Plan berührt zusätzlich
`scripts/lib/consistency/provider_literals.py` (IC-3 verlangt dort den Allowlist-Dead-Check, die
Spec-Dateiliste führt die Datei nicht) — als **23. Datei** und **27. Datei-Berührung**, begründet in
der Self-Review; die 22 Dateien der Spec bleiben vollständig abgedeckt und erscheinen je in mindestens
einem `Files:`-Block.

**S1 — Falsches Grün abstellen (3)**

- Modify `scripts/lib/file_affinity.py` — IC-2: `_iter_project_files` entscheidet über
  **projekt-relative** Teile, `_relative_path`-`None` wird zweite Skip-Bedingung. → AC-1, AC-2
- Modify `tests/test_file_affinity.py` — IC-2: `test_dot_directory_above_project_does_not_skip_everything`
  (rote Vorlage), `test_dot_directory_in_project_is_skipped`. → AC-1, AC-2
- Modify `tests/test_meta_doctor_role.py` — IC-8: `_MANAGER_PROVIDER_LITERAL_BASELINE` (`:224`) löschen,
  `assert hits == []`, falschen Kommentar (`:283`) ersetzen. → AC-3

**S2 — Provider-Literal in den Runner + Paritäts-Guard (4)**

- Modify `scripts/consistency-check.py` — IC-3: Import `check_provider_literal` + Aufruf im root-Block
  neben `check_repo_containment_templates` (`:310`), **nicht** im Per-Datei-Block. → AC-4
- Create `tests/test_consistency_runner_parity.py` — IC-4: AST-Guard über 49 Module, `RUNTIME_EXEMPT`
  mit begründeten Zeilen, Pin auf die Exempt-Anzahl. → AC-5, AC-6
- Modify `tests/test_template_integrity_checks.py` — IC-3: Tests für
  `templates.provider-literal-allow-dead` (lebend → 0, tot → 1 WARNING, fehlende Allowlist → 0).
  → AC-4, AC-15
- Modify `config/active-set-references.yaml` — IC-3: eigene Begründungszeile am
  `mammouth-expert`-Eintrag (`:41`) plus F-06-Verweis; **kein** neuer Eintrag (N4). → AC-4, AC-15

**S3 — Größe wird gemessen (3)**

- Create `scripts/lib/consistency/template_size.py` — IC-5: `MAX_TEMPLATE_LINES = 300`,
  `MAX_TEMPLATE_BYTES = 20 * 1024`, `check_template_size`, `templates.size-unreadable`. → AC-7
- Modify `tests/test_template_integrity_checks.py` — IC-5: vier Schwellen-Fixtures (300/301 Zeilen,
  20480/20481 Bytes) plus Trefferzahl-Pin auf dem Bestand (Zahl aus `S1-T3`). → AC-7
- Modify `scripts/consistency-check.py` — IC-5: Registrierung im root-Block, `--strict`-Beleg.
  → AC-7

**S4 — Rubrik rotfähig (4)**

- Create `scripts/lib/consistency/template_rubric.py` — IC-1: sechs Regelkörper unverändert,
  `measure_violations`, `load_baseline`, `check_template_rubric`, `--write` mit
  `BaselineShrinkRefused`. → AC-8, AC-9, AC-10
- Create `config/template-rubric-baseline.yaml` — IC-1: `schema: 1`, `measured`, `templates: 98`,
  sortierte `entries` (Generator-Lauf). → AC-9
- Modify `scripts/consistency-check.py` — IC-1: Registrierung `templates.rubric` +
  `templates.rubric-baseline-missing`. → AC-9, AC-10
- Modify `tests/test_template_rubric_lint.py` — IC-1: `xfail(strict=False)` (`:71`, `:303-326`) entfällt,
  `skip(baseline)` statt xfail, `test_baseline_only_shrinks`, `test_baseline_entries_are_real`,
  `test_baseline_can_fail`. → AC-8, AC-9, AC-10

**S5 — Audit-Nachweis + Rolle + Doku (12)**

- Modify `scripts/lib/artifact_locations.py` — IC-6: `ALL_KINDS` 20 → 21 (`:93-98`), Kind-Tupel der
  Klasse `audits` += `template` (`:175-178`). → AC-12
- Modify `config/project-config.schema.json` — IC-6: Enum (`:4310`) += `"template"`. → AC-12
- Modify `scripts/lib/discovery.py` — IC-6: `corpus_digest(root) -> tuple[str, int, int]` (Leaf-Modul
  bleibt leaf). → AC-11
- Create `scripts/lib/consistency/template_audit_evidence.py` — IC-6: `templates.audit-evidence-missing`,
  `-stale`, `-unreadable` (alle WARNING), jüngster gültiger Block entscheidet. → AC-11
- Modify `scripts/consistency-check.py` — IC-6: Registrierung im root-Block. → AC-11
- Create `tests/test_template_audit_evidence.py` — IC-6: missing/stale/unreadable, mehrere Blöcke,
  `validate_kind("template","audits")`, `len(CLASS_REGISTRY) == 23`, Schema-Fall. → AC-11, AC-12
- Modify `agents/1-generic/template-auditor.md` — IC-7: §2 Nachweis-Ort in Platzhalterform, §3.9
  Check-Verweis, **§4 ersetzt**, §6 kanonischer Report-Satz mit `kind: template`. → AC-13, AC-14
- Create `tests/test_template_auditor_role.py` — IC-7: fünf Textkontrakte (Negativ-Asserts, Phrasen,
  Grenzen, Platzhalter, ID-Kopplung). → AC-13, AC-14
- Create `docs/audits/template-2026-12-14-885-residual.md` — IC-6: erster Nachweis mit
  `template-audit`-Block und gemessenem Digest. → AC-11, AC-15
- Modify `docs/guides/features/consistency-check.md` — IC-7: Spalte `Läuft in` plus sechs neue IDs
  (`:97-101` ff.). → AC-14
- Modify `docs/INDEX.md` — IC-6: nur was `doc-index-check` für `docs/audits/` verlangt (Sektion/Zähler);
  die `specs`-Zeile dieser Spec/ dieses Plans gehört zur Spec-Auslieferung, nicht zu S5. → AC-15
- Modify `CHANGELOG.md` — Fähigkeit: Rubrik rotfähig, Runner-Parität, Größen-Check, Audit-Nachweis.
  → AC-15

---
pipeline_stages:
  implement: 1
---

Stage-Zuordnung: `implement` startet bei `S1-T1`; alle 19 Tasks laufen im selben Implement-Slot,
sequenziell je Scheibe in der Reihenfolge der `Depends on:`-Kette. Der Agent-Tier je Task steht in der
Tabelle „Agent-Tier je Task".

## Agent-Tier je Task

| Task | Umfang | Tier | Agent |
|---|---|---|---|
| S1-T1 | `_iter_project_files` projekt-relativ + zwei Regressionstests | M | `developer` |
| S1-T2 | toten Deckel entfernen, `== 0` asserten | S | `junior-developer` |
| S1-T3 | Gate-2-Messung Q2/Q3 (read-only, keine Datei) | S | `junior-developer` |
| S2-T1 | Runner-Registrierung Provider-Literal + CLI-Rot-Beleg | M | `developer` |
| S2-T2 | AST-Paritäts-Guard + 16-Zeilen-Exempt-Tabelle | L | `senior-developer` |
| S2-T3 | Allowlist-Dead-Check + Registrierung + Tests | M | `developer` |
| S2-T4 | Allowlist-Begründung F-06 (eine Kommentarzeile) | S | `junior-developer` |
| S3-T1 | `template_size.py` + Schwellen-/Fehler-Fixtures | M | `developer` |
| S3-T2 | Trefferzahl-Pin auf dem Bestand | S | `junior-developer` |
| S3-T3 | Runner-Registrierung + `--strict`-Beleg | S | `junior-developer` |
| S4-T1 | `template_rubric.py` inkl. `--write` und `BaselineShrinkRefused` | L | `senior-developer` |
| S4-T2 | Baseline generieren und pinnen | M | `developer` |
| S4-T3 | Runner-Registrierung `templates.rubric` + fail-closed-Fall | S | `junior-developer` |
| S4-T4 | Testumbau: xfail raus, Ratchet-Pins rein | L | `senior-developer` |
| S5-T1 | Kind `template` an drei Registrierungsstellen | M | `developer` |
| S5-T2 | `corpus_digest` + Evidence-Modul + Registrierung + Tests | L | `senior-developer` |
| S5-T3 | `template-auditor.md` §2/§3.9/§4/§6 + Rollen-Texttest | L | `senior-developer` |
| S5-T4 | Doku-Matrix `Läuft in` + CHANGELOG | M | `developer` |
| S5-T5 | erster Audit-Nachweis + `docs/INDEX.md` + Abschlusslauf | M | `developer` |

---

### Task S1-T1: Dot-Vorfahre bricht die Symbol-Indexierung nicht (IC-2)

**Files:** Modify `scripts/lib/file_affinity.py`; Modify `tests/test_file_affinity.py`
**Interfaces:** IC-2. **Produces:** `_iter_project_files(self, suffix)` bildet die Skip-Menge aus
`rel = self._relative_path(path)` → `parts = rel.split("/")[:-1]`; `rel is None` wird zweite
Skip-Bedingung; Dot-Check und `_INDEX_SKIP_DIRS`-Schnitt laufen auf projekt-relativen Teilen.
**Consumes:** `_relative_path` (`:451-456`) unverändert, `_build_symbol_index` (`:412-432`) unverändert.
**Depends on:** Gate 1 · **Parallel:** PG-S1-A (mit S1-T2, S1-T3)

- [ ] Step 1: In `tests/test_file_affinity.py` **rot** schreiben:
  `test_dot_directory_above_project_does_not_skip_everything` — Fixture-Wurzel `tmp_path/".dotparent"/proj`
  mit zwei `.py`-Dateien, `_iter_project_files(".py")` liefert **> 0** Treffer und der Symbol-Index ist
  nicht leer (heute: 0) — plus `test_dot_directory_in_project_is_skipped` — `proj/.hidden/pkg.py` wird
  nicht indexiert, `proj/pkg.py` wird indexiert, `_INDEX_SKIP_DIRS`-Verhalten (`external/`, `venv/`)
  bleibt gleich.
- [ ] Step 2: `_iter_project_files` gemäß IC-2 umbauen; `rglob`-Schleife, `is_file()`-Vorprüfung und
  `OSError`-Weitergabe unverändert lassen (kein `os.walk`, kein `try`-Schlucken).
- [ ] Step 3: Invariante belegen — für den Repo-Checkout ohne Dot-Vorfahren ist die Treffermenge
  **mengengleich** zu vorher (Assertion im Test: gleiche Anzahl Symbol-Einträge aus zwei Läufen).
- [ ] Step 4: `python3 -m pytest tests/test_file_affinity.py -q --basetemp=/var/tmp/agent-meta-pytest`
  → grün; `python3 -m pytest tests/test_file_affinity.py -q -k dot_directory` → grün.
- [ ] Step 5: Commit `fix: keep symbol index when the checkout lives under a dot directory`.

**Acceptance:** AC-1 (Dot-Vorfahre: beide Dateien geliefert, rot vor dem Fix), AC-2 (Dot-Verzeichnis
**im** Projekt bleibt ausgeschlossen, `_INDEX_SKIP_DIRS` unverändert).

### Task S1-T2: Toter Ratchet fällt — ein Assert, eine Wahrheit (IC-8)

**Files:** Modify `tests/test_meta_doctor_role.py`
**Interfaces:** IC-8. **Produces:** `_MANAGER_PROVIDER_LITERAL_BASELINE` (`:224`) existiert nicht mehr;
`test_manager_version_bumped_and_no_new_provider_literal` behält die Versionsprüfung (`:279-281`) und
endet mit `hits = [f for f in check_provider_literal(REPO_ROOT) if "agent-meta-manager" in str(f.file)]`
sowie `assert hits == [], hits`; der Kommentar an `:283` wird durch diese Sollaussage ersetzt.
**Consumes:** `check_provider_literal` (unverändert), `tests/test_template_integrity_checks.py:221-223`
als zweite Messung derselben Sache.
**Depends on:** Gate 1 · **Parallel:** PG-S1-A (mit S1-T1, S1-T3)

- [ ] Step 1: **Messung zuerst:** `python3 -m pytest tests/test_template_integrity_checks.py -q -k
  provider_literal` und `python3 -m pytest tests/test_meta_doctor_role.py -q` — Trefferzahl des Managers
  festhalten. Ist sie **≠ 0**, stoppt der Task: Rückfall nach IC-8 (dann ist der 0-Assert der Fehler,
  nicht der Deckel) und der Plan wird mit dem Messwert neu bewertet — **kein** stiller neuer Deckel (R2).
- [ ] Step 2: Konstante löschen, Assertion auf `== []` umstellen, den Kommentar „Baseline 8" durch die
  Begründung „exakt 0, identisch mit dem repo-weiten Assert" ersetzen.
- [ ] Step 3: `python3 -m pytest tests/test_meta_doctor_role.py tests/test_template_integrity_checks.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 4: `grep -c "_MANAGER_PROVIDER_LITERAL_BASELINE" tests/test_meta_doctor_role.py` → `0`.
- [ ] Step 5: Commit `test: drop dead provider literal ceiling in meta doctor role test`.

**Acceptance:** AC-3 (Konstante weg, `assert hits == []`, beide Testdateien grün; Messwert ≠ 0 hätte den
Task gestoppt).

### Task S1-T3: Gate-2-Messung — Rubrik-Baseline und Größen-Treffer (Q2, Q3)

**Files:** keine Dateiänderung (read-only Messung); die Zahlen werden in `S3-T2`, `S4-T2` und `S4-T4`
gepinnt und im Task-Bericht protokolliert.
**Interfaces:** Gate 2, Q2, Q3, Anhang A M4/M7/M8. **Produces:** vier Zahlen mit Datum und Kommando:
(a) Anzahl tolerierter `(rule, role)`-Paare gesamt, (b) dieselbe Zahl je Regel, (c) Anzahl Templates über
300 Zeilen, (d) Anzahl Templates über 20480 Bytes, plus Gegenprüfung der Exempt-Modulzahl aus M4.
**Consumes:** den heutigen Testbestand (`ALLOWLIST` leer, `:71`; xfail-Pfad `:303-326`) — es wird nichts
geändert.
**Depends on:** Gate 1 · **Parallel:** PG-S1-A (mit S1-T1, S1-T2)

- [ ] Step 1: Q2 messen — `python3 -m pytest tests/test_template_rubric_lint.py -q -rxX
  --basetemp=/var/tmp/agent-meta-pytest`; die Zusammenfassung nennt `xfailed` (=
  Bestandsverletzungen) und `xpassed` (= konforme Paare). Summe und je Regel mit `-k R1`, `-k R2`,
  `-k R4`, `-k R5`, `-k R9`, `-k R11` wiederholen; Plausibilitätsprobe: beide Summen zusammen ergeben
  588 (M6).
- [ ] Step 2: Q3 messen — Zeilen und Bytes je Template aus `agents/1-generic/**` und
  `agents/2-platform/*.md` zählen, mit den Schwellen 300 Zeilen / 20480 Bytes; Ergebnis als
  `role: lines / bytes` für die Trefferliste, nicht als Summe.
- [ ] Step 3: M4 gegenprüfen — die 49 Check-Module gegen die statischen Importe in
  `scripts/consistency-check.py`, `scripts/lib/sync_pipeline.py` und
  `scripts/lib/cli_commands.py` abgleichen und die Anzahl Module ohne Runner bestätigen; erwartet 17,
  nach `S2-T1` 16.
- [ ] Step 4: Alle Werte in den Task-Bericht schreiben (Kommando, Datum, Zahl). Ohne diese Zahlen starten
  `S3-T2` und `S4-T2` **nicht** (Gate 2).

**Acceptance:** AC-7 (Pin-Grundlage für die Trefferzahl), AC-9 (gemessene Baseline-Größe statt Schätzung),
AC-6 (Exempt-Anzahl als Messung; der Pin selbst entsteht in S2-T2).

### Task S2-T1: `templates.provider-literal` läuft im Runner (IC-3)

**Files:** Modify `scripts/consistency-check.py`
**Interfaces:** IC-3. **Produces:** `from lib.consistency.provider_literals import check_provider_literal`
im Import-Block (`:46-90`); `findings += check_provider_literal(_AGENT_META_ROOT)` im **root-Block**
neben `check_repo_containment_templates` (`:310`) — nicht im `--changed`-Per-Datei-Block, weil der Check
selbst über `iter_role_templates` läuft. Severity bleibt ERROR, Exit-Code-Wirkung entsteht über den
bestehenden Runner (rc 1 bei ERROR, `sync.py --validate` rc 1).
**Consumes:** `provider_literals.py:66,77,79,80,93` unverändert; `sync_pipeline.py:2604-2620` wird
**nicht** erweitert (keine Doppelquelle).
**Depends on:** Gate 1 · **Parallel:** —

- [ ] Step 1: **Rot-Beleg:** Fixture-Root mit `config/ai-providers.yaml` und `agents/1-generic/a.md` =
  `Read .acme/rules` (Muster `tests/test_template_integrity_checks.py:156-162`);
  `python3 scripts/consistency-check.py --root <fixture> --json` zeigt heute **kein** Finding und rc 0.
- [ ] Step 2: Import und Aufrufstelle ergänzen; Reihenfolge der übrigen 37 Aufrufe (M5) unverändert.
- [ ] Step 3: Fixture-Lauf wiederholen — Report enthält `templates.provider-literal` mit Severity ERROR,
  rc 1.
- [ ] Step 4: Bestandslauf `python3 scripts/consistency-check.py --json` — rc 0 und **0** Treffer dieser
  ID (Spec `:223`); jede Abweichung wird gezählt und berichtet, **nicht** per Allowlist stillgelegt (N4).
- [ ] Step 5: `python3 scripts/sync.py --validate` rc 0; `python3 -m pytest
  tests/test_template_integrity_checks.py tests/test_consistency_scanners_nested.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 6: Commit `feat: run provider literal check in the consistency runner`.

**Acceptance:** AC-4 (Fixture: ERROR-Finding + rc 1; Bestand: rc 0).

### Task S2-T2: Runner-Paritäts-Guard auf AST-Ebene (IC-4)

**Files:** Create `tests/test_consistency_runner_parity.py`
**Interfaces:** IC-4. **Produces:** Sammlung aller `scripts/lib/consistency/*.py` (ohne `__init__.py`,
`report.py`) mit mindestens einer Top-Level-`def check_*` (49 Module, 89 Funktionen, M2); Sammlung der
statisch referenzierten Modulnamen aus `scripts/consistency-check.py`, `scripts/lib/sync_pipeline.py`,
`scripts/lib/cli_commands.py`; `RUNTIME_EXEMPT: dict[str, str]` mit **16** Zeilen (M4 −
`provider_literals`), je Zeile ein Begründungssatz; `assert not unregistered and not missing` mit den
Namen in der Meldung. Kein Import der Module, keine Ausführung.
**Consumes:** die Registrierung aus S2-T1 (ohne sie ist der Test rot); M4-Liste aus `S1-T3`.
**Depends on:** S2-T1, S1-T3 · **Parallel:** —

- [ ] Step 1: **Rot-Beleg** erzeugen: Test schreiben und gegen den Arbeitsbaum laufen lassen, in dem die
  S2-T1-Zeile temporär entfernt ist (nicht committen) — die Meldung nennt `provider_literals`; danach die
  Zeile wiederherstellen.
- [ ] Step 2: Exempt-Tabelle triagieren — die 16 Module aus M4 (Hook-Kontext, Admin-Kontext,
  SE-Kontext) mit je einem Satz Begründung; kein leerer `reason`, kein Eintrag für ein nicht
  existierendes Modul.
- [ ] Step 3: Negativ-Asserts: Exempt-Eintrag ohne Begründung → rot; Exempt-Eintrag für unbekanntes
  Modul → rot; unlesbarer/nicht parsebarer Runner → `AssertionError` mit Dateiname (kein `skip`).
- [ ] Step 4: Pin `assert len(RUNTIME_EXEMPT) == <Zahl aus S1-T3>` setzen — M4 nennt 16; weicht die
  Messung ab, wird M4 korrigiert, nicht der Pin (AC-6).
- [ ] Step 5: `python3 -m pytest tests/test_consistency_runner_parity.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/consistency-check.py` rc 0.
- [ ] Step 6: Commit `test: guard consistency runner module parity`.

**Acceptance:** AC-5 (ohne den Import rot mit `provider_literals`, Begründungs-/Existenzfehler rot),
AC-6 (49 Module vollständig abgedeckt, Exempt-Zahl gepinnt).

### Task S2-T3: Allowlist gegen tote Einträge prüfen (IC-3, F-06-Beleg)

**Files:** Modify `scripts/lib/consistency/provider_literals.py` (Zusatzberührung, Spec-Dateiliste führt
die Datei nicht, IC-3 verlangt den Check dort — siehe Self-Review); Modify
`tests/test_template_integrity_checks.py`; Modify `scripts/consistency-check.py`
**Interfaces:** IC-3/F-06. **Produces:** neue ID `templates.provider-literal-allow-dead` (WARNING) plus
Funktion, die jeden `provider_literal_allow`-Eintrag meldet, der auf **keine** existierende Datei aus
`iter_role_templates(include_reserved=True)` matcht; Registrierung im root-Block. Keine Neueinträge in
der Allowlist (N4).
**Consumes:** `check_provider_literal` (`:66-96`) und `_allowed` (`:62`) unverändert; Allowlist mit 4
Einträgen (`config/active-set-references.yaml:40-45`, M11); `iter_role_templates` (`:77`).
**Depends on:** S2-T1 · **Parallel:** PG-S2-A (mit S2-T4)

- [ ] Step 1: In `tests/test_template_integrity_checks.py` **rot** schreiben: lebender Eintrag
  (`agents/1-generic/mammouth-expert.md`) → 0 Findings dieser ID; toter Eintrag
  (`agents/1-generic/not-there.md`) → genau 1 WARNING mit Pattern im Text; `provider_literal_allow`
  fehlt → 0 Findings, kein Crash (das `or {}`-Verhalten `:68-69` bleibt).
- [ ] Step 2: Bestandsmessung — wie viele der vier Einträge sind lebend? Erwartet 4 lebend / 0 tot; Wert
  in den Task-Bericht.
- [ ] Step 3: Funktion implementieren und im Runner registrieren (zweite Berührung derselben Datei aus
  S2-T1); `check_provider_literal` bleibt unverändert.
- [ ] Step 4: `python3 -m pytest tests/test_template_integrity_checks.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/consistency-check.py --json` → rc 0,
  die neue ID höchstens als WARNING.
- [ ] Step 5: Commit `feat: report dead provider literal allowlist entries`.

**Acceptance:** AC-4 (Familie B bleibt vollständig: Literal-Fund und Allowlist-Hygiene), AC-15
(`--strict`-Lauf ohne neue ERROR). D8 hat in der Spec kein eigenes AC — die Abdeckungslücke ist im
Self-Review ausgewiesen.

### Task S2-T4: Allowlist-Eintrag `mammouth-expert` begründen (IC-3, N4)

**Files:** Modify `config/active-set-references.yaml`
**Interfaces:** IC-3 (Kommentar-Kontrakt), D8/N4. **Produces:** eigene Begründungszeile am Eintrag
`agents/1-generic/mammouth-expert.md` (`:41`) mit F-06-Verweis; die vorhandene Zeile `:39` bleibt als
Begründung der `2-platform`-Experten unverändert; Anzahl der Einträge bleibt 4.
**Consumes:** nichts aus dem Code; die Zeile ist reine YAML-Kommentar-Doku.
**Depends on:** Gate 1 · **Parallel:** PG-S2-A (mit S2-T3)

- [ ] Step 1: Prüfen, dass `:41` heute keine eigene Begründung trägt und `:39` nur
  `agent-meta-*-expert.md` in `2-platform` begründet.
- [ ] Step 2: Begründungszeile plus F-06-Verweis ergänzen; kein Eintrag kommt hinzu, keiner entfällt.
- [ ] Step 3: `python3 -m pytest tests/test_meta_doctor_role.py tests/test_template_integrity_checks.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --validate` rc 0 (YAML bleibt
  parsebar).
- [ ] Step 4: Commit `docs: justify mammouth expert provider literal allowlist entry`.

**Acceptance:** AC-4 (Allowlist-Semantik unverändert, Provider-Literal-Familie unberührt), AC-15
(Bestand bleibt rc 0).

### Task S3-T1: `template_size.py` — Größe wird geprüft (IC-5)

**Files:** Create `scripts/lib/consistency/template_size.py`; Modify
`tests/test_template_integrity_checks.py`
**Interfaces:** IC-5. **Produces:** `MAX_TEMPLATE_LINES = 300`, `MAX_TEMPLATE_BYTES = 20 * 1024`,
`check_template_size(agent_meta_root: Path) -> list[Finding]`; IDs `templates.size-lines` (WARNING, `> 300`
Zeilen), `templates.size-bytes` (WARNING, `> 20480` Bytes), `templates.size-unreadable` (WARNING, bei
`OSError` statt stillem `continue`). Scan-Menge ausschließlich `iter_role_templates(root,
include_reserved=True)`; Schwellen-Kommentar zitiert `agents/1-generic/template-auditor.md:78`.
**Consumes:** `iter_role_templates` (`scripts/lib/discovery.py`); `Finding`/`Severity` aus
`scripts/lib/consistency/report.py:29-34`; `context_size.py` bleibt unberührt (N9).
**Depends on:** S1-T3 (Gate 2), S2-T2 (neues Modul muss paritätisch registriert werden) ·
**Parallel:** —

- [ ] Step 1: In `tests/test_template_integrity_checks.py` **rot** schreiben: 300 Zeilen → 0 Findings,
  301 Zeilen → genau 1 × `templates.size-lines`; 20480 Bytes → 0, 20481 Bytes → genau 1 ×
  `templates.size-bytes`; leeres Template → 0; unlesbare Datei → `templates.size-unreadable` (WARNING)
  statt Ausnahme; alle Findings tragen Severity WARNING.
- [ ] Step 2: Modul implementieren (Konstanten, Schleife über `iter_role_templates`, `stat().st_size`,
  `read_text`-Zeilenzahl, Meldung nennt Rolle und Wert).
- [ ] Step 3: `python3 -m pytest tests/test_template_integrity_checks.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 4: `python3 -c "from scripts.lib.consistency.template_size import check_template_size,
  MAX_TEMPLATE_LINES, MAX_TEMPLATE_BYTES"` importfehlerfrei.
- [ ] Step 5: Commit `feat: check template size against the documented soft caps`.

**Acceptance:** AC-7 (drei Fixtures, alle WARNING, kein stilles Überspringen).

### Task S3-T2: Trefferzahl auf dem Bestand pinnen (IC-5, Gate 2)

**Files:** Modify `tests/test_template_integrity_checks.py`
**Interfaces:** IC-5. **Produces:** `test_template_size_real_repo_count` mit
`assert len(check_template_size(ROOT)) == <in S1-T3 gemessene Zahl>` und getrennter Auszählung je ID;
die Zahl darf nur sinken (Vergrößerung ist eine Diff-Zeile).
**Consumes:** `check_template_size` aus S3-T1; Messwert aus `S1-T3`; M7 ist der Grund, warum die Zahl
hier steht und nicht in der Spec.
**Depends on:** S3-T1 · **Parallel:** PG-S3-A (mit S3-T3)

- [ ] Step 1: Messung wiederholen (Schutz gegen Drift zwischen S1-T3 und hier) und mit S1-T3 vergleichen;
  Abweichung wird berichtet und die neue Zahl verwendet.
- [ ] Step 2: Pin-Test **rot** schreiben: bewusst falsche Zahl eintragen, Lauf zeigt die tatsächliche
  Zahl in der Fehlermeldung.
- [ ] Step 3: Pin auf die gemessene Zahl setzen, getrennte Zählung für `size-lines` und `size-bytes`.
- [ ] Step 4: `python3 -m pytest tests/test_template_integrity_checks.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/consistency-check.py` → rc 0 (WARNING
  allein kippt den Exit-Code nicht).
- [ ] Step 5: Commit `test: pin measured template size findings`.

**Acceptance:** AC-7 (Bestandstrefferzahl gepinnt, WARNING bleibt rc-neutral).

### Task S3-T3: Größen-Check im Runner registrieren (IC-5)

**Files:** Modify `scripts/consistency-check.py`
**Interfaces:** IC-5 (Registrierung), bestehende `--strict`-Semantik (`:425-428`). **Produces:** Import
`check_template_size` plus Aufruf im **root-Block**; WARNING wird mit `--strict` zum Fehler, ohne
`--strict` bleibt rc 0.
**Consumes:** Modul aus S3-T1; keine Änderung an `context_size.py` (N9).
**Depends on:** S3-T1 · **Parallel:** PG-S3-A (mit S3-T2)

- [ ] Step 1: **Rot-Beleg:** `python3 scripts/consistency-check.py --json` zeigt heute keine ID der
  Familie `templates.size-*`.
- [ ] Step 2: Import und Aufruf im root-Block ergänzen; der Per-Datei-Block bleibt unverändert.
- [ ] Step 3: `python3 scripts/consistency-check.py --json` → Familie erscheint, rc 0;
  `python3 scripts/consistency-check.py --strict` → rc 0, solange kein Bestandstreffer als Fehler
  gewertet werden soll: Treffer bleiben WARNING, geprüft wird nur, dass `--strict` die Severity-Semantik
  nicht verändert.
- [ ] Step 4: `python3 scripts/sync.py --validate` rc 0.
- [ ] Step 5: Commit `feat: register template size check in the consistency runner`.

**Acceptance:** AC-7 (Check ist im Runner sichtbar, WARNING/`--strict`-Verhalten unverändert).

### Task S4-T1: Rubrik wird ein Consistency-Modul (IC-1)

**Files:** Create `scripts/lib/consistency/template_rubric.py`
**Interfaces:** IC-1. **Produces:** `RULES = ("R1","R2","R4","R5","R9","R11")`;
`@dataclass(frozen=True) class RubricViolation(rule, role, message)`;
`measure_violations(root) -> list[RubricViolation]`; `load_baseline(root) -> frozenset[tuple[str,str]]`;
`check_template_rubric(root) -> list[Finding]` (Paar in Baseline → INFO `templates.rubric`, sonst ERROR
`templates.rubric`; fehlende Baseline → **eine** ERROR `templates.rubric-baseline-missing`);
`--write` nur unter `if __name__ == "__main__"`, sortiert/deterministisch, verweigert Verkleinerung mit
`BaselineShrinkRefused` und rc 2. Die sechs Regelkörper wandern **unverändert** aus
`tests/test_template_rubric_lint.py:126-211`.
**Consumes:** `iter_role_templates`; `Finding`/`Severity`; Regel-Schwellen unverändert (N5).
**Depends on:** S1-T3 (Gate 2), S3-T1 (Modulmuster/Registrierungsreihenfolge) · **Parallel:** —

- [ ] Step 1: **Rot-Beleg:** `python3 -c "from scripts.lib.consistency.template_rubric import
  measure_violations"` schlägt fehl (Modul existiert nicht); parallel bestätigen, dass
  `tests/test_template_rubric_lint.py` unverändert grün/xfail läuft (Bestand wird nicht angefasst).
- [ ] Step 2: Regelkörper 1:1 übernehmen (keine Umformulierung, keine Schwellenänderung), Datentypen und
  drei Funktionen ergänzen.
- [ ] Step 3: Gating implementieren — Baseline-Treffer → INFO, sonst ERROR; fehlende/unlesbare Baseline →
  genau ein `templates.rubric-baseline-missing` (fail-closed).
- [ ] Step 4: `--write` implementieren: misst, schreibt sortiert, verweigert Verkleinerung gegenüber der
  vorhandenen Datei (`BaselineShrinkRefused`, rc 2, kein Schreiben).
- [ ] Step 5: `python3 -c "from scripts.lib.consistency.template_rubric import RULES,
  measure_violations, load_baseline, check_template_rubric"` importfehlerfrei; Modul-Docstring nennt
  G1 und D1.
- [ ] Step 6: Commit `feat: move template rubric rules into a consistency module`.

**Acceptance:** AC-8 (Grundlage: Regeln sind außerhalb von pytest ausführbar), AC-9 (fail-closed-Pfad und
`--write`-Verweigerung), AC-10 (Modul ist registrierbar). Der Rot-Beweis der Scharfschaltung selbst
entsteht in S4-T4.

### Task S4-T2: Rubrik-Baseline generieren und pinnen (IC-1, Gate 2)

**Files:** Create `config/template-rubric-baseline.yaml`
**Interfaces:** IC-1 (Datenkontrakt). **Produces:** Datei mit `schema: 1`, `measured: "2026-12-14"`,
`templates: 98` (M1), sortierte `entries` (`{rule: R4, role: developer}`-Form), erzeugt durch
`python3 scripts/lib/consistency/template_rubric.py --write`.
**Consumes:** Modul aus S4-T1; Messwert aus `S1-T3` (Q2) als Gegenprobe — die Datei enthält die Messung,
nicht die Schätzung.
**Depends on:** S4-T1, S1-T3 · **Parallel:** —

- [ ] Step 1: Generator-Lauf ausführen; Anzahl der erzeugten `entries` mit dem S1-T3-Wert vergleichen und
  die Abweichung (falls vorhanden) im Bericht begründen.
- [ ] Step 2: Datei prüfen: deterministische Sortierung (zweiter Lauf erzeugt byte-identische Datei),
  `templates: 98`, `measured`-Datum gesetzt, nur `rule`/`role` je Eintrag.
- [ ] Step 3: Verkleinerungs-Schutz belegen: eine manuell gekürzte Kopie gegen `--write` laufen lassen →
  `BaselineShrinkRefused`, rc 2, Original unverändert.
- [ ] Step 4: `python3 -c "from scripts.lib.consistency.template_rubric import load_baseline;
  print(len(load_baseline(Path('.'))))"` liefert die Anzahl der Einträge.
- [ ] Step 5: Commit `feat: add measured template rubric baseline`.

**Acceptance:** AC-9 (Datei enthält `schema`, `measured`, `templates: 98`, je Eintrag `rule`+`role`;
Verkleinerung nur mit Diff, Vergrößerung nur über den Generator).

### Task S4-T3: `templates.rubric` im Runner, fail-closed sichtbar (IC-1)

**Files:** Modify `scripts/consistency-check.py`
**Interfaces:** IC-1 (Registrierung, Gating). **Produces:** Import `check_template_rubric` plus Aufruf im
**root-Block**; Fehlerpfad `templates.rubric-baseline-missing` (ERROR) erscheint im Report, wenn die
Baseline-Datei fehlt.
**Consumes:** Modul aus S4-T1, Baseline aus S4-T2.
**Depends on:** S4-T1, S4-T2 · **Parallel:** PG-S4-A (mit S4-T4)

- [ ] Step 1: **Rot-Beleg:** `python3 scripts/consistency-check.py --json` zeigt heute keine Familie
  `templates.rubric`.
- [ ] Step 2: Registrierung ergänzen; Reihenfolge der übrigen Aufrufe unverändert.
- [ ] Step 3: Bestandslauf — Familie `templates.rubric` vorhanden, **kein** ERROR dieser Familie (die
  Baseline deckt den Bestand), rc 0.
- [ ] Step 4: Fail-closed belegen: Baseline-Datei temporär umbenennen → genau ein
  `templates.rubric-baseline-missing` (ERROR), rc 1; Datei zurückbenennen.
- [ ] Step 5: `python3 scripts/sync.py --validate` rc 0; Commit
  `feat: run template rubric check in the consistency runner`.

**Acceptance:** AC-10 (Familie im Report, kein Bestands-ERROR, fehlende Baseline → ERROR + rc 1),
AC-9 (fail-closed im Runner belegt).

### Task S4-T4: `xfail(strict=False)` entfernen, Ratchet-Pins setzen (IC-1)

**Files:** Modify `tests/test_template_rubric_lint.py`
**Interfaces:** IC-1 (Rotfähigkeit). **Produces:** die 18 Regel-Unit-Tests (`:227-297`) bleiben und
importieren die Funktionen aus dem Modul; der parametrisierte Lauf (`:303-326`) wird zu
„Paar in Baseline → `pytest.skip("baseline")`, sonst `assert findings == []`"; `ALLOWLIST` (`:71`)
entfällt; neu `test_baseline_only_shrinks` (Pin = Anzahl aus S4-T2), `test_baseline_entries_are_real`
(jede Baseline-Zeile kommt in `measure_violations()` vor), `test_baseline_can_fail` (161-Zeichen-
`description` ohne Baseline-Eintrag → Fehlschlag, mit Eintrag → skip).
**Consumes:** Modul S4-T1, Baseline S4-T2, Registrierung S4-T3 (für die Report-Sicht).
**Depends on:** S4-T2, S4-T3 · **Parallel:** PG-S4-A (mit S4-T3)

- [ ] Step 1: `test_baseline_can_fail` **rot** schreiben (Fixture-Verletzung ohne Baseline-Eintrag muss
  fehlschlagen; mit `xfail(strict=False)` wäre sie heute grün) — das ist der Rot-Beweis für AC-8.
- [ ] Step 2: Parametrisierung umbauen: `xfail`/`pytest.xfail` vollständig entfernen, Baseline-Treffer
  `pytest.skip`, sonst harte Assertion; `ALLOWLIST` und `test_allowlist_keys_cover_all_rules` (`:290`)
  entfallen bzw. werden auf die Baseline umgestellt.
- [ ] Step 3: `test_baseline_only_shrinks` und `test_baseline_entries_are_real` ergänzen; Pin-Zahl aus
  S4-T2 eintragen, Pin darf nur sinken.
- [ ] Step 4: `python3 -m pytest tests/test_template_rubric_lint.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `grep -c "xfail" tests/test_template_rubric_lint.py`
  → `0`; `python3 -m pytest tests/test_template_rubric_lint.py -q -k baseline_can_fail` → grün.
- [ ] Step 5: `python3 scripts/consistency-check.py --strict` → rc 0 (Baseline deckt den Bestand).
- [ ] Step 6: Commit `test: make the template rubric lint fail-capable`.

**Acceptance:** AC-8 (nicht gebaselinete Verletzung scheitert, gebaselinete wird `skip(baseline)`),
AC-9 (`test_baseline_entries_are_real`, Pin nur schrumpfbar), AC-10 (kein ERROR der Familie auf dem
Bestand).

### Task S5-T1: Kind `template` an drei Registrierungsstellen (IC-6)

**Files:** Modify `scripts/lib/artifact_locations.py`; Modify `config/project-config.schema.json`
**Interfaces:** IC-6. **Produces:** `ALL_KINDS` (`:93-98`) 20 → **21** inkl. `"template"`; Kind-Tupel der
Klasse `audits` (`:175-178`) += `"template"`; Enum in `config/project-config.schema.json:4310` +=
`"template"`; `validate_kind("template","audits")` → `"template"`, `validate_kind("template","reviews")`
wirft; `len(CLASS_REGISTRY) == 23` bleibt unverändert (Kind, keine Klasse).
**Consumes:** `ClassSpec`-Form (`artifact_locations.py:175-178`), Namensform `{kind}-{date}-{slug}.md`
(`:176`).
**Depends on:** Gate 1 · **Parallel:** —

- [ ] Step 1: **Rot-Beleg:** `python3 -c "from scripts.lib.artifact_locations import validate_kind;
  validate_kind('template','audits')"` wirft heute; `ALL_KINDS` enthält `template` nicht.
- [ ] Step 2: Die drei Stellen im selben Commit ändern (Code-Kinds, Klassen-Kinds, Schema-Enum).
- [ ] Step 3: Gegenprobe: `python3 -c "... len(ALL_KINDS), len(CLASS_REGISTRY)"` → `21`, `23`;
  `python3 -m pytest tests/test_artifact_locations_resolver.py tests/test_artifact_locations_scenario.py
  tests/test_artifact_locations_schema.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 4: Schema-Gegenprobe (Testanteil folgt in S5-T2): eine Config mit
  `classes.audits.defaults.kind: template` validiert; ohne den Enum-Eintrag schlägt sie fehl.
- [ ] Step 5: Commit `feat: add template kind to the audit artifact class`.

**Acceptance:** AC-12 (21 Werte, `validate_kind`-Matrix, `CLASS_REGISTRY` bleibt 23, Schema additiv).

### Task S5-T2: Audit-Nachweis prüfbar machen (IC-6)

**Files:** Modify `scripts/lib/discovery.py`; Create `scripts/lib/consistency/template_audit_evidence.py`;
Modify `scripts/consistency-check.py`; Create `tests/test_template_audit_evidence.py`
**Interfaces:** IC-6. **Produces:** `corpus_digest(agent_meta_root: Path) -> tuple[str, int, int]`
(sha256 über sortierte `rel_source` plus Template- und Rollenzahl, nur Inventar — Q4/D5); Modul mit
`templates.audit-evidence-missing` (WARNING, kein gültiger `template-audit`-Block),
`templates.audit-evidence-stale` (WARNING, jüngster Block ≠ `corpus_digest()`),
`templates.audit-evidence-unreadable` (WARNING, Block nicht parsebar / `templates`/`roles` fehlen);
jüngster gültiger Block (max `date`) entscheidet, ältere werden nicht gemeldet; Registrierung im
root-Block.
**Consumes:** `iter_role_templates` (Discovery), `hashlib` (Stdlib), Kind `template` aus S5-T1,
Nachweisformat `<!-- template-audit: corpus=sha256:<64 hex> templates=<n> roles=<n> date=<YYYY-MM-DD>
auditor=template-auditor -->`.
**Depends on:** S5-T1 · **Parallel:** —

- [ ] Step 1: In `tests/test_template_audit_evidence.py` **rot** schreiben: kein `template-*`-Dokument →
  genau ein `-missing`; Dokument mit veraltetem `corpus` → genau ein `-stale`; aktueller `corpus` → 0
  Findings; zwei Dokumente (alt/neu) → nur der jüngste entscheidet; kaputter Block → `-unreadable`;
  fehlendes `docs/audits/`-Verzeichnis → `-missing`, kein Crash; alle drei WARNING; `validate_kind`-Matrix
  und `len(CLASS_REGISTRY) == 23` als Assertion.
- [ ] Step 2: `corpus_digest` in `scripts/lib/discovery.py` implementieren (Leaf-Modul bleibt leaf, nur
  `hashlib` als Stdlib-Import), Determinismus über zwei Läufe belegen.
- [ ] Step 3: Modul `template_audit_evidence.py` implementieren (Datei-Glob `docs/audits/template-*.md`,
  Block-Parser, jüngster Datensatz, drei IDs) und im Runner registrieren.
- [ ] Step 4: `python3 -m pytest tests/test_template_audit_evidence.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/consistency-check.py --json` → rc 0, die
  drei IDs höchstens als WARNING.
- [ ] Step 5: `python3 -m pytest tests/test_artifact_locations_resolver.py
  tests/test_artifact_locations_scenario.py tests/test_artifact_locations_schema.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün (`CLASS_REGISTRY` bleibt 23).
- [ ] Step 6: Commit `feat: check template audit evidence against a corpus digest`.

**Acceptance:** AC-11 (missing/stale/aktuell mit je einem erwarteten Ergebnis, WARNING),
AC-12 (Testanteil: `validate_kind`, Klasse unverändert 23).

### Task S5-T3: `template-auditor.md` auf den gemessenen Guard-Stand (IC-7)

**Files:** Modify `agents/1-generic/template-auditor.md`; Create `tests/test_template_auditor_role.py`
**Interfaces:** IC-7. **Produces:** §2 Gate-Liste nennt `python3 scripts/consistency-check.py` und den
Nachweis-Ort als `{{ARTIFACT_AUDITS_DIR}}/template-<YYYY-MM-DD>-<topic>.md` (kind: template) mit
`template-audit`-Block; §3.9 verweist auf `templates.size-lines`/`-bytes` („Schwelle dort, nicht hier");
§4 ersetzt die drei widerlegten Lückensätze durch die gemessene Restmenge (Scope vollständig, Phrasen aus
`config/active-set-references.yaml:14-29`, echte Grenzen: Text-statt-Semantik, report-only/fail-soft,
`RUNTIME_EXEMPT`); §6 bringt den kanonischen Drei-Partie-Report-Satz (Muster
`security-auditor.md:223`). Verweis statt Matrix-Kopie.
**Consumes:** Check-IDs aus S2-T3, S3-T1, S4-T1, S5-T2; `{{ARTIFACT_AUDITS_DIR}}` (Fallback
`standalone.py:360`); Muster der vier bestehenden Audit-Rollen.
**Depends on:** S5-T1, S5-T2 · **Parallel:** PG-S5-A (mit S5-T4)

- [ ] Step 1: In `tests/test_template_auditor_role.py` **rot** schreiben (reine Textprüfung):
  Negativ-Asserts gegen die drei widerlegten Sätze; Positiv-Asserts für `report-only`, `fail-soft`,
  `RUNTIME_EXEMPT`, beide Größen-Check-IDs, `{{ARTIFACT_AUDITS_DIR}}`, `kind: template` und die vier
  deutschen Dispatch-Phrasen (`delegier`, `beauftrag`, `übergib`, `weise`); Kopplung jeder genannten
  Check-ID gegen `scripts/lib/consistency/` oder die Doku-Tabelle.
- [ ] Step 2: §4 vollständig ersetzen (§-Struktur und Nachbarabschnitte unverändert), §3.9 auf den
  Check-Verweis umstellen, §2 und §6 gemäß Kontrakt ergänzen.
- [ ] Step 3: Literal-Pfad prüfen: `docs/audits` kommt im Rollentext **nicht** in Schreibposition vor;
  Beleg über `check_artifact_locations` (kein `artifact-locations.literal-path` für diese Datei).
- [ ] Step 4: `python3 -m pytest tests/test_template_auditor_role.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --validate` rc 0.
- [ ] Step 5: Commit `docs: align template auditor role with the measured guard state`.

**Acceptance:** AC-13 (keine falsche Lücke, alle Pflichtbegriffe, ID-Kopplung, kein Literal-Pfad),
AC-14 (Rolle enthält nur den Verweis, keine Matrix-Kopie).

### Task S5-T4: Abdeckungsmatrix mit Spalte `Läuft in` (IC-7, AC-14)

**Files:** Modify `docs/guides/features/consistency-check.md`; Modify `CHANGELOG.md`
**Interfaces:** IC-7 (Doku-Matrix), D1–D8. **Produces:** Tabelle `## Checks im Detail` (`:97-101` ff.)
mit zusätzlicher Spalte `Läuft in` (Werte {`Runner`, `Sync-Ende`, `pytest`, `Hook`}) und den sechs IDs
`templates.rubric`, `templates.size-lines`, `templates.size-bytes`,
`templates.audit-evidence-missing`, `templates.audit-evidence-stale`,
`templates.provider-literal-allow-dead`; `CHANGELOG.md`-Eintrag „Fähigkeit: Template-Konformität ist
rotfähig und nachweisbar".
**Consumes:** finale Check-IDs und deren Lauf-Kontext aus S2 bis S5.
**Depends on:** S5-T2, S4-T1 · **Parallel:** PG-S5-A (mit S5-T3)

- [ ] Step 1: Bestehende Tabelle und `help-id`/Format-Konventionen der Datei lesen; die sechs Zeilen und
  die Spalte ergänzen, ohne bestehende Zeilen umzuschreiben.
- [ ] Step 2: Für jede Zeile den Lauf-Kontext belegen (`Runner` = `consistency-check.py`, `Sync-Ende` =
  `sync_pipeline.py:2604-2620`, `pytest` = Testdatei, `Hook` = Hook-Kontext) — der Wert stammt aus dem
  Code, nicht aus der Spec-Prosa.
- [ ] Step 3: `CHANGELOG.md` um einen Eintrag ergänzen; Rubrik-Rotfähigkeit, Runner-Parität,
  Größen-Check, Audit-Nachweis je in einem Halbsatz.
- [ ] Step 4: `python3 scripts/doc-index-check.py --index docs/INDEX.md` → keine neuen Findings für
  `docs/guides/`.
- [ ] Step 5: Commit `docs: document where each template check runs`.

**Acceptance:** AC-14 (Spalte `Läuft in` mit erlaubten Werten, alle sechs IDs vorhanden, genau eine
Heimat).

### Task S5-T5: Erster Audit-Nachweis, Doku-Index, Abschlusslauf (IC-6, AC-15)

**Files:** Create `docs/audits/template-2026-12-14-885-residual.md`; Modify `docs/INDEX.md`
**Interfaces:** IC-6 (Nachweis), AC-15. **Produces:** Audit-Dokument mit maschinenlesbarem Block
`<!-- template-audit: corpus=sha256:<64 hex> templates=98 roles=<gemessen> date=2026-12-14
auditor=template-auditor -->` und dem Ergebnis eines echten `template-auditor`-Laufs zum
Umsetzungszeitpunkt (Dimensionsstatus A–D, offene Dimension C); `docs/INDEX.md` nur mit dem, was
`doc-index-check` für `docs/audits/` verlangt (Sektion und/oder Zähler laut Check-Output).
**Consumes:** `corpus_digest` (S5-T2), Rollentext S5-T3, alle Check-IDs aus S2–S4.
**Depends on:** S5-T3, S5-T4 · **Parallel:** —

- [ ] Step 1: Rollenlauf `template-auditor` gemäß neuem §2 ausführen (Gate-Liste inkl.
  `python3 scripts/consistency-check.py`); Ergebnis in den Drei-Partie-Report übertragen.
- [ ] Step 2: `corpus_digest` messen und den Block mit `templates`/`roles`/`date` füllen; Digest **nicht**
  schätzen.
- [ ] Step 3: `python3 scripts/consistency-check.py --json` → `templates.audit-evidence-missing` und
  `-stale` verschwinden; `python3 scripts/consistency-check.py --strict` → rc 0.
- [ ] Step 4: `python3 scripts/doc-index-check.py --index docs/INDEX.md` ausführen und **nur** die daraus
  folgenden `docs/audits`-Zeilen/Sektion in `docs/INDEX.md` ergänzen (Q7 entscheidet der Check, nicht der
  Plan); `specs`-Zeile dieser Spec/ dieses Plans bleibt der Spec-Auslieferung vorbehalten.
- [ ] Step 5: Abschlusslauf — `python3 scripts/sync.py --validate` rc 0;
  `python3 scripts/consistency-check.py --strict` rc 0; `python3 -m pytest tests/test_template_*.py
  tests/test_consistency_runner_parity.py tests/test_template_auditor_role.py tests/test_file_affinity.py
  tests/test_meta_doctor_role.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 6: Commit `docs: record the first template audit evidence`.

**Acceptance:** AC-15 (`--validate` rc 0, `--strict` grün mit frischem Nachweis, Testsuite grün,
`docs/INDEX.md` konsistent), AC-11 (Nachweis ist nicht stale).

## Verifikations-Kommandos je Scheibe

Grundlauf je Scheibe: `python3 scripts/consistency-check.py` · `python3 scripts/sync.py --validate` ·
`python3 scripts/doc-index-check.py --index docs/INDEX.md`.

- **S1:** `python3 -m pytest tests/test_file_affinity.py tests/test_meta_doctor_role.py
  tests/test_template_integrity_checks.py -q --basetemp=/var/tmp/agent-meta-pytest` · Gate-2-Messung:
  `python3 -m pytest tests/test_template_rubric_lint.py -q -rxX --basetemp=/var/tmp/agent-meta-pytest`
- **S2:** `python3 -m pytest tests/test_consistency_runner_parity.py tests/test_template_integrity_checks.py
  tests/test_consistency_scanners_nested.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
  `python3 scripts/consistency-check.py --json`
- **S3:** `python3 -m pytest tests/test_template_integrity_checks.py -q
  --basetemp=/var/tmp/agent-meta-pytest` · `python3 scripts/consistency-check.py --json` (Familie
  `templates.size-*`, rc 0)
- **S4:** `python3 -m pytest tests/test_template_rubric_lint.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
  `python3 scripts/consistency-check.py --strict` (rc 0) · `grep -c xfail
  tests/test_template_rubric_lint.py` = 0
- **S5:** `python3 -m pytest tests/test_template_audit_evidence.py tests/test_template_auditor_role.py
  tests/test_artifact_locations_resolver.py tests/test_artifact_locations_scenario.py
  tests/test_artifact_locations_schema.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
  `python3 scripts/doc-index-check.py --index docs/INDEX.md`

## Risiko- und Blast-Radius

- **R-1 (Rubrik-Scharfschaltung macht die Suite rot — gewollt):** mit `strict=True` und unvollständiger
  Baseline wären bis zu 588 Paare rot (R1 der Spec). Minderung: Baseline wird in `S4-T2` **vor** dem
  Testumbau (`S4-T4`) generiert, `test_baseline_entries_are_real` erzwingt Deckungsgleichheit, der Pin
  darf nur sinken.
- **R-2 (`templates.provider-literal` im Runner erzeugt neue Findings auf dem Bestand):** die Menge ist
  vor der Registrierung zu messen (`S2-T1` Step 4, erwartet 0 nach Spec `:223`). Minderung: Messung vor
  und nach der Registrierung, Abweichung wird berichtet; **kein** Allowlist-Ausbau als Reaktion (N4).
- **R-3 (Kind-Enum ist ausgelieferte Schnittstelle):** `config/project-config.schema.json` geht an
  Konsumentenprojekte; die Klasse `audits` ist **geschlossen typisiert** (Spec-Nebenbefund zu G6), die
  Änderung ist rein additiv (ein Enum-Wert, drei Stellen im selben Commit). Minderung: `S5-T1` ändert
  Code und Schema gemeinsam, `S5-T2` belegt `len(CLASS_REGISTRY) == 23` und den jsonschema-Test.
- **R-4 (`context.over-hard-cap` emittiert in Phase 0 nur WARNING):** die Dimension D ist **Detektion**,
  kein hartes Gate (`context_caps.py:34-61`); Minderung: kein Task ändert die Severity, der Close-Text
  darf es nicht als rotes Gate verkaufen (N8). Der Plan plant keinen ERROR für `context.*`.
- **R-5 (`tests/test_meta_doctor_role.py:224` `BASELINE = 8` gegen den repo-weiten 0-Assert):** ist G7
  falsch diagnostiziert, ist der 0-Assert der Fehler (R2). Minderung: `S1-T2` misst **vor** dem Löschen
  und stoppt bei ≠ 0; kein stiller neuer Deckel.
- **R-6 (`tests/test_template_rubric_lint.py:71,303-326` `xfail(strict=False)`):** ein implementierter
  Check, der nie rot werden kann. Minderung: `xfail` wird vollständig entfernt (`S4-T4`, `grep -c` = 0);
  der Zwischenzustand nach `S4-T2` (Baseline existiert, Test noch xfail) ist unkritisch, weil außer
  `S4-T4` keine Zeile der Testdatei angefasst wird.
- **R-7 (Literal-Pfad-Falle in der eigenen Änderung):** `docs/audits` ist ein Write-Position-Literal
  (`artifact_locations.py:92-96`). Minderung: `{{ARTIFACT_AUDITS_DIR}}` plus `(kind: template)` im
  Rollentext, AC-13 prüft `check_artifact_locations` gegen die geänderte Datei.
- **R-8 (`RUNTIME_EXEMPT` als Prozessbremse):** ein neuer Check in einem Hook-Modul ist sofort rot, bis
  eine Exempt-Zeile existiert (Spec-R3). Bewusst akzeptiert; die Zeile ist eine Zeile mit Begründung.
- **R-9 (Doku-Drift der Check-Tabelle):** die Tabelle in `docs/guides/features/consistency-check.md` ist
  heute von keinem Test gepinnt (Spec-R7). Minderung: AC-14 pinnt die sechs neuen IDs; die vollständige
  Doc↔Code-Parität bleibt offen (Dimension C, Folge-Issue).
- **R-10 (Ownership auf zwei Dateien):** `scripts/consistency-check.py` fünf Berührungen
  (S2-T1, S2-T3, S3-T3, S4-T3, S5-T2), `tests/test_template_integrity_checks.py` zwei (S2-T3, S3-T1/S3-T2).
  Minderung: beide Dateien sind aus jeder Parallel-Gruppe ausgenommen.
- **R-11 (Blast Radius „grüner Sync als Beweis"):** der Sync-End-Pfad bleibt report-only und fail-soft
  (`sync_pipeline.py:2530-2562`); kein Task ändert daran etwas, damit kein Bestand über Nacht rot wird
  (N8). `sync.py --validate` bleibt der maßgebliche Exit-Code-Pfad.

## Offene Punkte

**Vor der Umsetzung zu entscheiden bzw. zu bestätigen**

1. **Q1 — F-02/F-03 nicht lesbar:** betrifft nur den Close-Kommentar (Gate 3, kein Umsetzungs-Gate). Der
   Plan behauptet keine F-Nummer; die Zuordnung F-Nr → Guard macht ein Mensch beim Schließen. Wer den
   Kommentar schreibt, muss vorher den Issue-Verlauf lesen können.
2. **Q5 — keine Registrierung der 16 runner-fremden Module:** bestätigt durch N7; sie bekommen eine
   Exempt-Zeile mit Begründung (`S2-T2`). Eine spätere Registrierung ist je Modul eine eigene Entscheidung.
3. **Q6 — F-06 bleibt offen:** der Eintrag `agents/1-generic/mammouth-expert.md` wird begründet, nicht
   verschoben (N4/D8, `S2-T4`); der strukturelle Umzug ist ein eigener Slice.
4. **Q7 — `## audits`-Sektion in `docs/INDEX.md`:** offen bis zum ersten Dokument; entscheidet
   `doc-index-check` in `S5-T5`, nicht dieser Plan.
5. **Q8 — Form der INFO-Zeilen für Baseline-Paare:** Default ist **eine** INFO-Zeile je Regel mit
   Zähler statt einer Zeile je Paar (`S4-T1`/`S4-T3`); AC-10 prüft die Familie, nicht die Anzahl.

**Während der Umsetzung zu messen (nicht zu schätzen)**

6. **Q2 — Rubrik-Baseline-Größe:** Messung in `S1-T3`, Pin in `S4-T2`/`S4-T4`. Erwartung deutlich > 0
   (R2/R4 verlangen kanonische Abschnitte); Anhang A M8 führt sie als „nicht gemessen".
7. **Q3 — Trefferzahl über 300 Zeilen / 20 KB:** Messung in `S1-T3`, Pin in `S3-T2`. Ist die Zahl 0,
   bleibt der Check als Regressionsschutz (Default aus Q3).
8. **M4-Gegenprüfung — Exempt-Modulzahl:** Erwartung 17 vor `S2-T1`, 16 danach; weicht die Messung ab,
   wird M4 korrigiert, nicht der Pin (AC-6). Zusätzlich in `S2-T3`: wie viele der vier
   Allowlist-Einträge sind lebend.

**Entschieden (referenziert, nicht erneut zu klären):** Q4 = Digest über das Inventar, nicht über Inhalte
(D5) · N5 = keine Rubrik-Erweiterung · N6 = Dimension C geht als eigenes Issue weiter · N8 = kein neuer
Severity-GAU · N9 = `context_size.py` unberührt.

## Nicht-Ziele

- **Kein manuelles Voll-Audit der 98 Templates** (N2): der Audit wird durch Checks **ersetzt**, nicht
  wiederholt; die einzige manuelle Leistung ist der erste Nachweis-Datensatz in `S5-T5`.
- **Keine Template-Inhaltsänderungen aus Stilgründen** (N3): nur `agents/1-generic/template-auditor.md`
  (Gegenstand von G4/G5); kein Umformulieren, Kürzen oder Umschreiben anderer Rollentexte.
- **Keine neuen Provider-Allowlists ohne Beleg** (N4): kein Eintrag kommt hinzu; `mammouth-expert` bleibt
  mit Begründung, F-06 wird nicht mitgelöst.
- **Kein Audit-Nachweis als Prosa** (D5): der Nachweis ist ein Dokument mit maschinenlesbarem
  `template-audit`-Block; Abwesenheit und Veraltung sind WARNING-Checks, keine Konvention.
- **Keine Rubrik-Erweiterung und keine Dimension-C-Lösung** (N5, N6): Wortschärfe/Redundanz jenseits der
  sechs Regeln, Abschnittsreihenfolge und vollständige Doc↔Code-Parität bleiben offen.
- **Kein Ausbau des Sync-End-Pfads** (IC-3): `sync_pipeline.py:2604-2620` bleibt report-only; keine
  Doppelquelle für bereits registrierte Checks.
- **Keine Implementierung durch diesen Plan:** er ändert außer sich selbst keine Datei; kein Commit, kein
  Push, kein PR, kein `gh`, kein Issue-Close im Rahmen der Planerstellung.

## Self-Review (Spec ↔ Task ↔ Acceptance)

| AC | IC | Task(s) | Nachweis |
|---|---|---|---|
| AC-1 | IC-2 | S1-T1 | `test_dot_directory_above_project_does_not_skip_everything` (> 0 statt 0, rote Vorlage) |
| AC-2 | IC-2 | S1-T1 | `test_dot_directory_in_project_is_skipped` (`.hidden/pkg.py` raus, `pkg.py` drin, `_INDEX_SKIP_DIRS` gleich) |
| AC-3 | IC-8 | S1-T2 | Konstante weg, `assert hits == []`, `grep -c` = 0, beide Testdateien grün |
| AC-4 | IC-3 | S2-T1, S2-T3, S2-T4 | Fixture: ERROR + rc 1; Bestand: rc 0; Allowlist-Hygiene; Begründung ohne Neueintrag |
| AC-5 | IC-4 | S2-T2 | Rot-Lauf ohne Registrierung, Meldung nennt `provider_literals`; Begründungs-/Existenzfehler rot |
| AC-6 | IC-4 | S2-T2, S1-T3 | 49 Module abgedeckt, Exempt-Anzahl gepinnt (16 aus M4, Messung in S1-T3) |
| AC-7 | IC-5 | S3-T1, S3-T2, S3-T3 | 300/301 Zeilen, 20480/20481 Bytes, `size-unreadable`, Trefferzahl-Pin, Runner-Familie |
| AC-8 | IC-1 | S4-T1, S4-T4 | `test_baseline_can_fail` (Verletzung ohne Baseline-Eintrag scheitert), `grep -c xfail` = 0 |
| AC-9 | IC-1 | S4-T1, S4-T2, S4-T4 | `schema`/`measured`/`templates: 98`/`entries`; `entries_are_real`; `--baseline-missing` ERROR |
| AC-10 | IC-1 | S4-T3, S4-T4 | Familie `templates.rubric` im Report, kein Bestands-ERROR, fehlende Baseline → rc 1 |
| AC-11 | IC-6 | S5-T2, S5-T5 | missing/stale/aktuell; frischer Nachweis macht `-stale` still |
| AC-12 | IC-6 | S5-T1, S5-T2 | `ALL_KINDS` = 21, `validate_kind`-Matrix, `CLASS_REGISTRY` = 23, Schema-Fall |
| AC-13 | IC-7 | S5-T3 | Negativ-/Positiv-Asserts, vier deutsche Phrasen, ID-Kopplung, kein `literal-path` |
| AC-14 | IC-7 | S5-T3, S5-T4 | Spalte `Läuft in` mit sechs IDs in der Doku; Rolle enthält nur den Verweis |
| AC-15 | alle | S2-T4, S5-T5 | `--validate` rc 0, `--strict` grün, Testsuite grün, `docs/INDEX.md` konsistent |

**Datei-Abdeckung (22/22).** S1: `scripts/lib/file_affinity.py` (S1-T1), `tests/test_file_affinity.py`
(S1-T1), `tests/test_meta_doctor_role.py` (S1-T2). S2: `scripts/consistency-check.py` (S2-T1),
`tests/test_consistency_runner_parity.py` (S2-T2), `tests/test_template_integrity_checks.py` (S2-T3),
`config/active-set-references.yaml` (S2-T4). S3: `scripts/lib/consistency/template_size.py` (S3-T1),
`tests/test_template_integrity_checks.py` (S3-T2), `scripts/consistency-check.py` (S3-T3).
S4: `scripts/lib/consistency/template_rubric.py` (S4-T1), `config/template-rubric-baseline.yaml`
(S4-T2), `scripts/consistency-check.py` (S4-T3), `tests/test_template_rubric_lint.py` (S4-T4).
S5: `scripts/lib/artifact_locations.py` (S5-T1), `config/project-config.schema.json` (S5-T1),
`scripts/lib/discovery.py` (S5-T2), `scripts/lib/consistency/template_audit_evidence.py` (S5-T2),
`tests/test_template_audit_evidence.py` (S5-T2), `scripts/consistency-check.py` (S5-T2),
`agents/1-generic/template-auditor.md` (S5-T3), `tests/test_template_auditor_role.py` (S5-T3),
`docs/guides/features/consistency-check.md` (S5-T4), `CHANGELOG.md` (S5-T4),
`docs/audits/template-2026-12-14-885-residual.md` (S5-T5), `docs/INDEX.md` (S5-T5).

**Ownership-Disziplin.** Parallel-Gruppen nur bei disjunkter Dateiliste: **PG-S1-A** {S1-T1, S1-T2,
S1-T3}, **PG-S2-A** {S2-T3, S2-T4}, **PG-S3-A** {S3-T2, S3-T3}, **PG-S4-A** {S4-T3, S4-T4},
**PG-S5-A** {S5-T3, S5-T4} → **5 Gruppen, 11 Tasks**; die übrigen 8 Tasks laufen sequenziell.
`scripts/consistency-check.py` ist in keiner Gruppe (fünf Berührungen), `tests/test_template_integrity_checks.py`
in keiner Gruppe (zwei Berührungen).

**Korrekturen an der Spec (transparent, ohne die 22er-Zählung zu verändern).**
1. IC-3 verlangt den neuen Check `templates.provider-literal-allow-dead` **in
   `scripts/lib/consistency/provider_literals.py`**; die S2-Dateiliste der Spec nennt die Datei nicht
   (Spec `:564-572`). Der Plan führt sie als Zusatzberührung in `S2-T3` und zählt daher **27**
   Datei-Berührungen (26 nach Spec + 1), bei unverändert **22** Dateien.
2. `scripts/consistency-check.py` wird dadurch **fünfmal** berührt (Spec nennt 4×) — in der
   Ownership-Regel und in R-10 ausgewiesen.
3. D8 (Allowlist-Dead-Check) hat in der Spec **kein eigenes AC**; der Plan bindet ihn an AC-4 und AC-15
   und vermerkt die Lücke hier statt ein AC zu erfinden.
4. Die Messung der Rubrik-Verletzungen läuft über die pytest-Zusammenfassung (`xfailed`/`xpassed`), weil
   der xfail-Pfad in `:303-326` **innerhalb** des Testkörpers gesetzt wird; `--runxfail` wäre dafür kein
   verlässlicher Zähler. Das ist eine Präzisierung des Messkommandos, keine Kontraktänderung.

**Verbleibende Vorbehalte.** Gate 1 (Spec und Plan `APPROVED`) und Gate 2 (Q2/Q3 gemessen) sind
**offen**; `S1-T1` ist erst nach Gate 1 startfähig, `S3-T2` und `S4-T2` erst nach Gate 2. Gate 3 (Q1)
ist bewusst kein Gate. Kein Task fasst `scripts/lib/consistency/context_size.py`, die vier
Allowlist-Einträge oder einen fremden Rollentext an.
