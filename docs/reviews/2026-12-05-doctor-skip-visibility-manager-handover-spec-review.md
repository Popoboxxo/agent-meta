# Review — Doctor-Skip-Sichtbarkeit & Manager-Clean-Handover (#1461) — Spec, Runde 1

> **Reviewed artefact:** `docs/specs/2026-12-05-doctor-skip-visibility-manager-handover-spec.md` (Status: Entwurf, Rev. 1.0)
> **Reviewer:** concept-reviewer
> **Datum:** 2026-12-05
> **Basis:** Arbeitsbaum über `abb08593` (read-only geprüft; V0-Basislinie des Auftrags übernommen, Zeilenanker lokal nachgemessen)
> **Verdict:** CHANGES_REQUESTED (0 critical, 8 major, 16 minor, 2 info)

## Scope

Geprüft gegen den Quellbaum: Vollständigkeit, Logik, ungeprüfte Annahmen,
Alternativen, Risiken, Machbarkeit, Konsistenz — plus Pflichtsektionen
(`rules/1-generic/spec-plan-workflow.md:64-75`), Trace-Anker, Approval-Marker und
No-Placeholder-Regel. Kein Testlauf (keine Ausführung in dieser Session).

**Unabhängig nachgemessen (nicht aus der Spec übernommen):**

- `scripts/lib/doctor.py`: `CHECK_DETECTOR_UNAVAILABLE:52`, `DoctorReport:91-98`,
  `_unavailable_finding:190-196` (INFO, `severity_registry="INFO"`),
  `_run_entry:225-240` (Skip-Adds `:228`, `:231`, `:240`), `run_doctor:254-300`
  (Registry-Invalid-Skips `:266`, `fixed-in` `:292-293`, Sortierung `:298`),
  `report_to_dict:527-560` (`summary.skipped:553`), `print_doctor_json:563-567`.
- `scripts/lib/cli_commands.py`: `_doctor_exit_code:1688-1699`,
  `_doctor_apply_strict:1702-1711`, `_print_doctor_text:1714-1730`,
  `_handle_doctor:1733-1779` (JSON-Aufruf `:1776`, Exit `:1779`).
- `scripts/lib/doctor_detectors.py:67-73` (`notify`), `:329-334`
  (`notify=False` bei fehlender Ziel-Datei).
- `config/known-issues.yaml`: IDs lokal bei `:105/:121/:205/:219/:262/:420/:477/:547`
  (V0-Basis `:111/:127/:211/:226/:269/:428/:483/:554`), Severities `3× ERROR,
  3× WARNING, 2× INFO` bestätigt; `_SEVERITIES` in
  `scripts/lib/doctor_registry.py:18,346`; `fix-owner`-Enum `:352-353`
  (`agent-meta-manager|framework-issue|project-config|agent-meta`,
  `known-issues.yaml:40`).
- Tests: `tests/test_doctor_cli.py:143-144,201-213,348,356-369`;
  `tests/test_doctor_runner.py:105,196,205,514,618-626,813,922`;
  `tests/test_doctor_fixtures.py:288`; `tests/test_meta_doctor_role.py:220-274`;
  `tests/test_meta_optimizer_role.py:338,506-554,788-790`;
  `tests/test_test_environments_manager_recipe.py:28-29`;
  `tests/test_release_checklist_texts.py:37-39`; `tests/test_context_budgets.py:46-48,70-90`;
  `tests/test_opencode_v2_surface.py:5616-5620`; `tests/test_project_context_injection_render.py:950,997`.
- Manager-Template `agents/1-generic/agent-meta-manager.md`: Version `:3`,
  §6 `:147-149`, Gate-Liste `:304-309`, §10b `:313-319` (`:315` enthält
  bereits `--doctor --json`, `:318` `--strict`), Optimizer-Block
  `{{#if ROLE_META_OPTIMIZER_ACTIVE}}` `:321-358`, §11 `:362`,
  Submodule-Schutz `:26,37,40,619,649`.
- Renders/Artefakte: `.claude/agents/agent-meta-manager.md` vorhanden, aber
  ohne Optimizer-Sektion (nur `:296`, `:314`) — `meta-optimizer` ist in
  `.meta-config/project.yaml:95-118` nicht aktiv. `.gitignore:13,15,35` ignoriert
  `.gemini/`, `.opencode/`, `/.claude/*`. `.meta-config/generated-file-hashes.json`
  führt genau drei Manager-Renders (`:28,187,335`); `tests/fixtures/ac01-baseline/hashes.json`
  führt neun (`:4,193,294,442,629,756,856,993,1121`).
- Werkzeuge: `scripts/measure_context_repin.py:32,140-145` (`PROFILES=("full","compact")`);
  `scripts/sync.py:383` (`--profile` inkl. `both`, nur dort);
  `scripts/lib/rebaseline.py:178-189,260-290` (`CLASS_ALLOWLIST`, PinSpec `SG` = report-only),
  `scripts/lib/rebaseline_pipeline.py:310-331` (Log-Append).
- Validator: `scripts/lib/consistency/spec_plan.py:31-35` (Pflichtsektionen),
  `:409-431` (`_check_traceability`), `:51` (`_SPEC_RE`).

**Nicht geprüft:** Testläufe, Issue #1461, CI-Policy fremder Konsumenten.

## Was trägt

- Defekt-Diagnose A ist am Code belegt und vollständig: Skip-Tupel ohne Severity,
  Exit ausschließlich aus `findings`, Synthese-Finding hart INFO. Das
  „errors 0 trotz 3 übersprungener ERROR-Checks" ist real.
- Die Zeilen-/ID-Anker sind (bis auf eine Ausnahme, i1) korrekt; die
  V0-Basis und der lokale Baum sind getrennt ausgewiesen — vorbildlich.
- Die Zwei-Klassen-Trennung `predicate` (nicht anwendbar, nicht failing) /
  `detector-unavailable` (Umgebung, WARNING/strict) / `registry-invalid`
  (Reparatur) ist fachlich richtig und als Nicht-Ziel sauber abgesichert (AC-A5).
- Additive `summary`-Felder ohne Schema-Versionswechsel sind konsistent mit der
  Repo-Regel für additive Contract-Änderungen (`agents/1-generic/se-interface-mgr.md:103`).
- Die Dataclass-Erweiterung am Ende mit Default erhält die positionale
  Konstruktion (`tests/test_doctor_cli.py:143-144`) und `dataclasses.replace`
  in `cli_commands.py:1711`.

## Findings

### M1 — MAJOR — `skipped_detail`-Kardinalität ist undefiniert; AC-A2-Invariante bricht in Provider-Fällen

**Spec:** `:152-167` (IC-A1), `:192-196` (IC-A3), `:321-323` (AC-A2).

`report.skipped` ist heute eine **Menge** (`skipped = set()` in `doctor.py:266`,
Ausgabe `tuple(sorted(skipped))` `:298`); `skipped_detail` soll laut IC-A1 an
*jeder* Add-Stelle *zusätzlich* ein `SkippedCheck` schreiben. In `_run_entry`
laufen die Adds aber in einer Provider-Schleife (`doctor.py:217-240`): ein
provider-abhängiger Eintrag kann für Provider A Treffer liefern und für
Provider B `DetectorSkipped`/`DetectorUnavailable` werfen, und `DetectorSkipped`
kann pro Prädikat-Kombination erneut feuern. Dann enthält `skipped_detail`
mehrere Einträge zu demselben `(issue_id, reason)` (ggf. mit wechselndem
`provider`), während `skipped` dedupliziert — `sum(skipped_by_severity) ==
len(summary.skipped) == len(summary.skipped_detail)` (AC-A2) ist damit nicht
allgemein haltbar. Zusätzlich ist die Reihenfolge von `skipped_detail` nicht
festgelegt (die Text-Ausgabe sortiert separat, AC-A3), sodass AC-A8
(byte-identisch) nur zufällig trägt.

**Vorschlag:** Einen kanonischen Konstruktor definieren: `dict[(issue_id, reason)]
→ SkippedCheck` (erster Treffer gewinnt, `provider` dort best-effort), daraus
`tuple(sorted(..., key=(issue_id, reason)))`; `skipped` bleibt die Projektion
auf `(issue_id, reason)`. Invariante als *Mengen*-Gleichheit formulieren und die
Provider-Semantik („Skip gilt für mindestens einen Provider") in IC-A1 explizit
festhalten.

### M2 — MAJOR — `notify=False` und `notify=True` sind im Skip-Detail nicht unterscheidbar, die Triage-Zeile ist dadurch falsch

**Spec:** `:171-178` (IC-A2), `:189` (`skipped_by_severity`), `:267` (§10d-Zeile
`Skip detector-unavailable`), `:293-294` (Datenfluss).

IC-A2 hält ausdrücklich fest, dass `notify=False` finding-frei bleibt, weil
„Umgebung kann die Prüfung nicht ausführen, das ist erwartbar" (`_run_entry`
`doctor.py:230-234`; Belegfall `doctor_detectors.py:334`). Beide Fälle landen
aber mit `reason="detector-unavailable"` und `severity_registry="WARNING"` im
`skipped_detail` und im Bucket `WARNING`. Die Triage-Zeile „`--strict` bricht —
bewusst quittieren" gilt nur für `notify=True`; für `notify=False` bricht
`--strict` **nicht**. Der Manager kann die beiden Fälle aus `skipped_detail`
allein nicht trennen (nur über die Existenz eines Findings mit
`check == doctor.detector-unavailable`, was nirgends spezifiziert ist). Damit
reproduziert die neue Manager-Triage genau die Vermischung, die die Spec auf
der Doctor-Seite behebt.

**Vorschlag:** Entweder ein Feld (`notify: bool` bzw. `strict_fails: bool`) in
`SkippedCheck`/`summary.skipped_detail` aufnehmen, oder in IC-B2/IC-B1 festschreiben:
„Skip `detector-unavailable` ist nur dann strict-failing, wenn ein Finding
`doctor.detector-unavailable` mit derselben `issue_id` existiert", und die
Triage-Zeile entsprechend zweiteilen.

### M3 — MAJOR — AC-B4 prüft `§10e` an einem Render, der keine Optimizer-Sektion enthält

**Spec:** `:376-378` (AC-B4).

AC-B4 verlangt vom Render („z. B. `.claude/agents/agent-meta-manager.md`"), dass
„die Optimizer-Sektion heißt `§10e`". In diesem Repo ist `meta-optimizer` nicht
aktiv (`.meta-config/project.yaml:95-118`), der gerenderte Manager enthält
deshalb **keine** Optimizer-Sektion (nur `:296` §10, `:314` §10b; kein `10c`).
Die zweite AC-Hälfte ist am genannten Artefakt nicht prüfbar bzw. läuft ins
Leere; die erste Hälfte (§10c/§10d unbedingt) ist prüfbar.

**Vorschlag:** AC-B4 teilen: (a) Render dieses Repos enthält `§10c`/`§10d` und
**kein** `10c. Optimizer`; (b) `§10e` wird am Template bzw. an einem
synthetischen Render mit aktiver `meta-optimizer`-Rolle geprüft
(`tests/test_meta_optimizer_role.py` arbeitet template-seitig, `:338`/`:512`).

### M4 — MAJOR — AC-B7 nennt gitignorierte Provider-Renders als „versionierte Artefakte"

**Spec:** `:385-392` (AC-B7), `:475-477` (R4).

`.claude/agents/agent-meta-manager.md` und die übrigen Provider-Renders sind
generierte, **ignorierte** Dateien (`.gitignore:13,15,35`; nur
`.meta-config/generated-file-hashes.json` und `tests/fixtures/ac01-baseline/hashes.json`
sind versioniert und enthalten die Hashes: 3 aktive Provider bzw. 9 Matrix-Provider).
Die AC behauptet, diese Renders seien „die einzigen geänderten versionierten
Artefakte" — `git status` wird sie nie zeigen; ein Umsetzer könnte sie per
`git add -f` in den Commit zwingen. Dieselbe Fehlannahme trägt R4 („Manager-Renders
in 9 Providern") für dieses Repo, in dem nur 3 Provider aktiv sind.

**Vorschlag:** AC-B7 auf die tatsächlich versionierten Flächen umschreiben:
`.meta-config/generated-file-hashes.json` (3 Manager-Keys), `tests/fixtures/ac01-baseline/hashes.json`
(9 Matrix-Keys), `standalone/agents/agent-meta-manager.md`,
`tests/fixtures/slimming-golden/agent-meta-manager.md`, `_GOLDEN_CORPUS_SHA256`,
`_FIXTURE_TREES`, `.meta-config/rebaseline-log.jsonl` (siehe m13). Provider-Renders
als „generiert, nicht versioniert" ausweisen.

### M5 — MAJOR — AC-B8/V0-7 rufen `measure_context_repin.py --profile both` auf; `both` existiert dort nicht

**Spec:** `:393-397` (AC-B8), `:457-458` (V0 Schritt 7).

`scripts/measure_context_repin.py` akzeptiert nur `full|compact`
(`PROFILES = ("full", "compact")`, `:32`, `argparse choices` `:140-145`);
`--profile both` gibt es nur in `scripts/sync.py:383` bzw.
`lib/context_report.py:391`. Der AC-Befehl endet mit argparse-Fehler (Exit 2),
die AC ist damit nicht ausführbar.

**Vorschlag:** AC-B8 in zwei Läufe fassen (`--profile full` und
`--profile compact`, jeweils gegen `_IST_FULL`/`_IST_COMPACT`) und den
`both`-Aufruf aus V0 Schritt 7 streichen oder auf `sync.py --profile both`
(andere Semantik) umstellen.

### M6 — MAJOR — Versionssprung 1.29.0 widerspricht der Repo-Konvention (neue **Pflicht**-Sektion = Major)

**Spec:** `:15-16`, `:284`, `:381-384` (AC-B6).

Der `conventions`-Skill (Hard Invariant 2) bindet den Sprung an die Art der
Änderung: „Major (`X.0.0`): … new mandatory section", „Minor (`x.Y.0`): new
optional section". IC-B1/AC-B1 machen §10c zum **verbindlichen** Abschnitt
(„Gate-Reihenfolge (verbindlich)", „Pflichtangaben", „unbedingt gerendert") —
also Major (`1.28.4 → 2.0.0`). Kein Test fängt die falsche Stufe
(`frontmatter.version-bump` prüft nur „gebumpt"), der Fehler bliebe still.

**Vorschlag:** Entweder §10c/§10d als optional deklarieren (dann ist 1.29.0
korrekt, die ACs müssen „optional" sagen) oder auf `2.0.0` gehen und die drei
Versionspins entsprechend anpassen. Die Entscheidung in ADR-4 aufnehmen.

### M7 — MAJOR — „Keine öffentliche Schnittstelle" ist als Begründung gegen XL nicht haltbar

**Spec:** `:6-9` (Klassifikation), `:440-441` („Kein XL-Zuschnitt (keine
öffentliche Schnittstelle, kein Schema, kein Datenmodell)").

Die Spec erweitert `doctor-findings-v1`, das in `config/role-defaults.yaml:287`
als `output_contract` der Rolle `meta-doctor` deklariert, in
`docs/api/cli-reference.md:158-178` öffentlich dokumentiert und von
`agent-meta-manager` (§10b) konsumiert wird; zusätzlich ändert sie das
CI-sichtbare `--strict`-Verhalten für alle Konsumenten (R1). Das ist genau das
F7-Kriterium „öffentliche Schnittstellen/Contracts sind betroffen"
(`rules/1-generic/spec-plan-workflow.md:43-52`). Die pauschale Verneinung ist
durch den eigenen Inhalt widerlegt.

**Vorschlag:** Die XL-Abgrenzung argumentativ führen („additive, schema-stabile
Erweiterung eines dokumentierten JSON-Contracts; kein Schema-File, kein
Datenmodell, Rückwärtskompatibilität durch AC-A8/A10 belegt → F7 nicht
ausgelöst") oder die Klassifikation auf Architectural prüfen. Die Dateizahl
(17) bleibt L; die Begründung ist der Angelpunkt.

### M8 — MAJOR — `sync.py --validate` fehlt als Gate in beiden PRs

**Spec:** `:356-361` (AC-A11), `:400-407` (AC-B10/B11), V0 `:443-458`.

Kein AC und kein V0-Schritt führt `python3 scripts/sync.py --validate` aus —
obwohl genau dort Frontmatter/Version, Platzhalter, Cross-Referenzen und die
Handoff-/Consistency-Checks laufen (AGENTS.md „Test: `python3 scripts/sync.py
--validate`") und PR-B ein Template mit neuen Abschnitten plus Versionsbump
ändert. `--check` (Drift) und pytest ersetzen das nicht.

**Vorschlag:** Je PR eine AC ergänzen: `python3 scripts/sync.py --validate`
→ Exit 0 (bzw. dokumentierte, unveränderte Baseline-Findings) auf dem
PR-Branch; in PR-B zusätzlich nach dem Rebaseline.

### m1 — MINOR — „0 Treffer im Template" ist falsch

**Spec:** `:89`. `agents/1-generic/agent-meta-manager.md:315` enthält
`sync.py --doctor --json`, `:318` enthält `--strict`. Gemeint ist die
Gate-Liste `:304-309`; die Aussage muss auf „in der Gate-Liste" eingegrenzt
werden, sonst ist der Beleg angreifbar.

### m2 — MINOR — Trace-Anker nennt einen nicht existierenden Modulpfad

**Spec:** `:531-534` zitiert `spec_plan.py:409-431`. Der Check liegt in
`scripts/lib/consistency/spec_plan.py:409-431` (Zeilen stimmen exakt, u. a.
`:423` `(project_root / ref).exists()`); ein Modul `scripts/lib/spec_plan.py`
existiert nicht. Pfad korrigieren.

### m3 — MINOR — Umnummerierungs-Pins unvollständig enumeriert; stale `§10c`-Kommentare in nicht gelisteten Dateien

**Spec:** `:278-284` (IC-B3), `:379-380` (AC-B5). `tests/test_meta_optimizer_role.py:338`
ist der einzige funktionale Pin (bestätigt); `:516` ist eine **Assertion-Message**
(Test bleibt auch ohne Änderung grün). Weitere §10c-Referenzen stehen in
`:506,521,527,547,551,626` sowie als Kommentare in `tests/test_context_budgets.py:71,81,90,457,462,469`,
`tests/test_ac01_render_identity.py:191,208,215` und
`tests/test_template_slimming_equivalence.py:82,94,104`. Nach der Umnummerierung
bezeichnen sie den falschen Abschnitt. `test_ac01_render_identity.py` und
`test_template_slimming_equivalence.py` stehen nicht in der PR-B-Dateiliste.

**Vorschlag:** Die Kommentarstellen entweder in PR-B aufnehmen (Dateizahl
bleibt ≤ 20) oder ausdrücklich als „bleiben bewusst, bezeichnen den historischen
Stand" kennzeichnen.

### m4 — MINOR — AC-A11/AC-B10 lassen drei einschlägige Tests aus

`tests/test_project_context_injection_render.py` (pinned `_GOLDEN_CORPUS_SHA256:950`,
das AC-B7 ändern verlangt), `tests/test_template_slimming_equivalence.py`
(vergleicht das Golden, das AC-B7 rebaselined) und `tests/test_doctor_fixtures.py`
(AC-38-Matrix des Doctors, u. a. `:288`) fehlen in den Gate-Listen. AC-B11
(Vollsuite) fängt sie, die gezielten Gates sollten sie dennoch nennen.

### m5 — MINOR — `severity_registry="WARNING"` für einen synthetischen Check widerspricht IC-A1

**Spec:** `:148` (`severity_registry: "" = unbekannt (synthetisch/nicht
auflösbar)`) vs. `:171-172` (`_unavailable_finding` … `severity_registry` von
`"INFO"` auf `"WARNING"`), AC-A6 `:335-339`. `doctor.detector-unavailable` ist
laut eigener Analyse (`:78-79`) **kein** Registry-Eintrag; §10b liest
`severity_registry` als „registry default" (`agent-meta-manager.md:317`) und
bekommt für einen synthetischen Check eine Registry-Aussage vorgespiegelt.
Entweder Feld für Synthese-Findings auf `""` (konsistent mit IC-A1) oder das
Feld in §10b/IC explizit als „Severity-Herkunft, nicht zwingend Registry"
umdefinieren.

### m6 — MINOR — `unknown`-Bucket ist unerreichbar, der Fehlerpfad dazu fiktiv

**Spec:** `:165-167`, `:189`. Registry-Severities sind auf
`{ERROR, WARNING, INFO}` validiert (`doctor_registry.py:18,346`), und bei
Registry-Ladefehler entstehen gar keine ID-tragenden Skips
(`doctor.py:133` liefert `issue_id=""`, `:266` filtert `if f.issue_id`).
`severity_registry == ""` kann daher nicht auftreten; `unknown` ist toter
Zweig. Entweder Bucket streichen oder den (dann zu definierenden) Pfad
benennen, der `""` erzeugt.

### m7 — MINOR — `fixed-in` fehlt im Datenfluss; `_run_entry`-Signatur unbenannt

**Spec:** `:288-300` listet `predicate`, `detector-unavailable` und
„nicht angewandt", aber nicht `fixed-in`, obwohl `run_doctor` genau diesen Skip
erzeugt (`doctor.py:292-293`, Grund in `:70`). Außerdem liegen drei der fünf
Add-Stellen in `_run_entry`; IC-A1 nennt nur „Befüllung in `run_doctor`".
Signatur (`_run_entry(..., skipped, skipped_detail)`) und die fünfte Stelle
explizit aufführen.

### m8 — MINOR — IC-A4-Beispiel und AC-A3-Format widersprechen sich

**Spec:** `:214` (`skipped ERROR   <id> (predicate)`, gepolstert) vs. `:325-326`
(`skipped <SEVERITY> <issue_id> (predicate)`, ein Leerzeichen). Eine wörtliche
Assertion nach AC-A3 schlägt gegen das IC-A4-Format fehl. Ein Format festlegen
(mit/ohne Padding) und das andere anpassen.

### m9 — MINOR — Ausgangslage-Kopfzeile ist nicht wörtlich

**Spec:** `:36-37` zitiert `… | registry v1 | skipped 8`, das reale Format ist
`… | registry v{} | agent-meta {} | skipped {}` (`cli_commands.py:1719-1723`).
Da die Spec sonst „wörtlich" verlangt (V0 Schritt 2), sollte das Zitat
vollständig sein.

### m10 — MINOR — §10b-Längenpin (`≤ 16` Zeilen) ist nicht benannt

`tests/test_meta_doctor_role.py:274` begrenzt den §10b-Body auf 16 Zeilen
(heute 5). AC-B3 verlangt dort vier getrennt benannte Skip-Gründe; der Pin ist
eine bindende Randbedingung und muss in IC-B3/AC-B3 stehen (oder die AC muss
sagen, dass der Pin angepasst wird). Ebenso `_MANAGER_PROVIDER_LITERAL_BASELINE = 8`
(`:224`): die neuen Abschnitte dürfen keine zusätzlichen Provider-Literale
enthalten.

### m11 — MINOR — AC-B11 ist nicht falsifizierbar

**Spec:** `:406-407` „Baseline-Rotstellen sind dokumentiert" nennt weder Liste
noch Kriterium. Entweder die erwarteten Rotstellen vor dem PR messen und
auflisten oder auf „Vollsuite grün" reduzieren.

### m12 — MINOR — Zwei Testnamen bleiben nach dem Bump falsch

`tests/test_test_environments_manager_recipe.py:28` (`test_version_is_1_28_1`)
und `tests/test_meta_optimizer_role.py:788` (`test_manager_version_bumped_to_1_28_1`)
benennen die alte Version. In PR-B mit umbenennen, sonst dokumentiert der
Testname eine falsche Aussage.

### m13 — MINOR — R4-Mitigation ist für drei Flächen falsch; `rebaseline-log.jsonl` fehlt in der Dateiliste

**Spec:** `:475-477` („Rebaseline nur über `scripts/rebaseline.py`"), `:423-438`
(PR-B-Liste, 12 Dateien).

`CLASS_ALLOWLIST` (`scripts/lib/rebaseline.py:178-189`) enthält weder
`tests/fixtures/slimming-golden/**` (PinSpec `SG` ist `report-only`, `:273-278`)
noch `tests/test_context_budgets.py` noch `tests/test_project_context_injection_render.py`;
diese drei Flächen werden manuell bzw. über `measure_context_repin.py` gepflegt.
Zusätzlich schreibt der Helper bei Änderungen `.meta-config/rebaseline-log.jsonl`
(`rebaseline_pipeline.py:310-331`), das in der Dateiliste fehlt → PR-B hat 13,
nicht 12 Dateien (Gesamt 18, weiterhin ≤ 20).

### m14 — MINOR — IC-B2 nennt nur zwei der vier `fix-owner`-Werte

**Spec:** `:272-274`. Gültig sind `agent-meta-manager|framework-issue|project-config|agent-meta`
(`known-issues.yaml:40`, `doctor_registry.py:352-353`). `agent-meta-manager`
(15 Einträge) fehlt in der Aufteilung „upstream vs. bleibt beim Manager".
Vier Werte vollständig zuordnen.

### m15 — MINOR — Produzentendoku `meta-doctor` bleibt stale bzw. ist nicht abgegrenzt

`agents/1-generic/meta-doctor.md:101-104` enumeriert die `summary`-Felder
(inkl. `skipped`, ohne `skipped_detail`/`skipped_by_severity`). Nach PR-A ist die
Produzentenbeschreibung des Contracts unvollständig. Entweder eine Zeile in
PR-A ergänzen (dann Folgerebases für Standalone/Golden/Renders) oder in den
Nicht-Zielen mit Begründung abgrenzen.

### m16 — MINOR — `print_doctor_json` ist nicht adressiert (kein Widerspruch, aber eine zweite Exit-Quelle im Modul)

**Spec:** `:225-238` (IC-A5). `print_doctor_json` (`doctor.py:563-567`) gibt
laut Docstring „exit code 1 if an effective ERROR exists" zurück — auf
`summary.errors` beschränkt, ohne `strict`. Der einzige Aufruf verwirft den
Rückgabewert (`cli_commands.py:1776`), der Prozess-Exit kommt aus
`_doctor_exit_code` (`:1779`). Es gibt also **keinen** Verhaltenswiderspruch,
aber die Spec sollte einen Satz ergänzen, dass dieser Rückgabewert bewusst
keine Exit-Quelle ist (sonst entsteht bei künftigen Aufrufern eine divergierende
zweite Matrix, z. B. `detector-unavailable` → `print_doctor_json` 0 vs.
strict-Exit 1).

### i1 — INFO — Anker-Delta ist 6–8, nicht 6–7 Zeilen

**Spec:** `:44`, `:449-451`. `read-only-not-enforced` liegt lokal bei `:420`
statt `:428` (8 Zeilen), die übrigen bei 6–7. Da die ID der stabile Anker ist
(richtig entschieden), nur die Spanne korrigieren.

### i2 — INFO — Kein CI-Job dieses Repos nutzt `--doctor --strict`

`.github/workflows/` referenziert nur die Doctor-Tests. R1 („Konsument wird
rot") ist damit rein extern — die Risikoeinschätzung ist korrekt, der
Repo-eigene Blast-Radius ist null.

## Pflicht-Checks (Spec-Review-Modus)

| Check | Ergebnis |
|---|---|
| Pflichtsektionen (`Problem`, `Ziel`, `Nicht-Ziele`, `Interface Contracts`, `Datenfluss`, `Acceptance Criteria`, `Offene Fragen`, `Trace-Anker`) | **grün** (alle vorhanden, `spec_plan.py:31-35`) |
| Trace-Anker `spec-id: SPEC-<slug>` | **grün** (`:529`), Pfadangabe im Validator-Zitat falsch (m2) |
| Approval-Marker `Status: Entwurf` | **grün** (`:3`), konsistent zum Review-Stand |
| No-Placeholder in Pflichtsektionen | **grün** (keine `TODO`/`TBD`/`<...>`/`{{...}}` in Pflichtsektionen) |
| Falsifizierbarkeit der ACs | **rot**: AC-B4 (M3), AC-B7 (M4), AC-B8 (M5), AC-B11 (m11) |

## Verdict

**CHANGES_REQUESTED** — Die Diagnose und die Grundarchitektur (sichtbar, aber
nicht failing für `predicate`; WARNING für `detector-unavailable`; additive
JSON-Felder; Manager-Handover) sind tragfähig und gut belegt. Blockierend sind
acht belegte Punkte: die undefinierte `skipped_detail`-Kardinalität (M1), die
fehlende `notify`-Unterscheidung in der neuen Triage (M2), drei nicht
ausführbare/nicht falsifizierbare ACs (M3, M4, M5), der Konventionsverstoß beim
Versionssprung (M6), die unhaltbare XL-Verneinung (M7) und das fehlende
`--validate`-Gate (M8). Nach Korrektur dieser Punkte und der Minors ist die
Spec approvbar; eine zweite Runde prüft dann schwerpunktmäßig genau diese
Änderungen.

**Nächster Schritt:** Autor überarbeitet (Rev. 1.1) → Runde 2 (Critic) →
`Status: APPROVED` → Plan.
