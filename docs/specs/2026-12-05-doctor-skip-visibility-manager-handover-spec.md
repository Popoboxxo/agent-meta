# Doctor-Skip-Sichtbarkeit & Manager-Clean-Handover (#1461) — Spec

> Status: APPROVED (2026-12-05)

> **Revision:** 1.6 (2026-12-05) — Faktenkorrektur des implementierten Änderungssatzes:
> **22 modifizierte Dateien** (nicht 21). Neu in der Dateiliste ist `scripts/lib/doctor_formats.py`
> — der Skip-Format-Helfer (`SkippedCheck`, `skipped_by_severity`, die Skip-Zeilen), den T2 nutzt;
> er trägt Verhalten und fehlte in Rev. 1.5. `tests/test_context_budgets.py` (Position 13, AC-23)
> bleibt als modifizierte Datei enthalten. `tests/test_doctor_fixtures.py` (AC-38-Matrix) und
> `tests/test_meta_doctor_role.py` (§10b/§10c/§10d-Pins) bleiben modifiziert.
> **Klassifikation:** **L — Bounded**, **ein** PR. **Größenabweichung ausdrücklich akzeptiert:**
> **22 modifizierte Dateien** liegen **zwei Dateien über** der Obergrenze des L-Bands (9–20,
> Master-Rule `spec-plan-workflow.md:29-34`) und damit über dem, was ein einzelner Bounded PR
> üblicherweise trägt. Der Schnitt in zwei PRs wurde **verworfen** (Q3): eine kohärente Änderung,
> deren Hälften keinen unabhängigen Wert haben, und **kein** Bruch eines öffentlichen Schemas.
> Deshalb **kein** stiller XL-Umzug: die Spec bleibt **L**, die Abweichung steht hier und in ADR-8.
> **Warum die Größe fachlich vertretbar ist (F7):** `doctor-findings-v1` wird **additiv und
> schema-stabil** erweitert (kein Feld entfernt, `schema` unverändert; Rückwärtskompatibilität
> durch AC-9/AC-11 belegt). F7 zielt auf brechende oder strukturelle Contract-Änderungen; die
> liegen nicht vor. Die Dateizahl entsteht fast vollständig aus **Pin-Nachzug** (Hashes, Golden,
> Standalone, Versionspins), nicht aus neuem Verhalten.
> **Betroffener Bereich:** Doctor-Runner/-Ausgabe (`scripts/lib/doctor.py`,
> `scripts/lib/doctor_formats.py`, `scripts/lib/cli_commands.py`, `scripts/sync.py` — Parser-Heimat
> des Flags, `docs/api/cli-reference.md`) und das Manager-Template
> (`agents/1-generic/agent-meta-manager.md`) mit seinen abgeleiteten versionierten Flächen.
> **Umfang:** **22 modifizierte Dateien**, ein PR. Zusätzlich werden Tests **ausgeführt**, ohne
> geändert zu werden — die Run-Liste steht am Ende der Dateiliste und zählt nicht in die 22.
> **Versionsbump:** Repo-`VERSION`/`CHANGELOG.md` unberührt. Das Manager-Template erhält einen
> **Major-Bump `1.28.4 → 2.0.0`** (Erststand), weil §10c/§10d **verbindliche** Abschnitte sind
> (`conventions` Hard Invariant 2: „Major: new mandatory section"); die DoD-Korrektur dieses
> Vertrags ist der **Patch-Bump `2.0.0 → 2.0.1`** (Rev. 1.6; der `frontmatter.version-bump`-Check
> verlangt eine Erhöhung gegenüber `HEAD`).
> **Belege:** Repo-Messung über `abb08593` (V0-Basis) plus lokale Gegenprobe; jede
> Datei:Zeilen-Angabe vor dem ersten Commit neu verifizieren (V0).
> **Nicht in diesem Dokument:** Implementierung, Testcode, Plan (`docs/plans/…`),
> Issue-Änderungen, Commits, Freigabe.

## Änderungslog

| Rev. | Datum | Änderung | Grund |
|---|---|---|---|
| 1.0 | 2026-12-05 | Erstfassung: 2 Defekte, 23 ACs, 2-PR-Split, 6 offene Fragen, 6 ADRs. | Messung über `abb08593` + Issue #1461. |
| 1.1 | 2026-12-05 | M1–M8, m1–m16, i1–i2: kanonisches `skipped_detail`, `severity_source`, geteilte Render-AC, versionierte Rebaseline-Flächen, `--profile`-Fix, Major-Bump, F7-Argument, `--validate`-Gates. | Review Runde 1. |
| 1.2 | 2026-12-05 | R2-1…R2-6: 21 → 20 Dateien, AC-B7 zweigeteilt, Rebaseline-Logs bleiben historisch, `severity`/`strict_fails` präzisiert. | Review Runde 2. |
| 1.3 | 2026-12-05 | **Nutzerentscheidungen, bindend.** **Q1 = NEIN:** Skips ändern **nie** den Exit-Code — `strict_fails` aus `SkippedCheck`/JSON/Triage entfernt, alle skip-failenden ACs gestrichen. **Q2 = ja:** additive JSON-Felder, kein Finding pro Skip. **Q3 = EIN PR:** 20 Dateien als ausdrücklich akzeptierte Größenabweichung dokumentiert (ADR-8), kein stiller XL-Umzug. **Q4 = Spec-Default:** §10c/§10d, Optimizer → §10e. **Q5 = Re-Pin:** `full` + `compact` nach Messung. **Q6 = Übergangsfenster:** Default unverändert (`detector-unavailable` bleibt INFO, `--strict` bricht nie), Opt-in-Flag `--doctor --strict-skips` schaltet die künftig strenge Semantik frei; Deprecation-Notiz „wird in der nächsten Minor zum Default". Status → APPROVED. ACs 25 → **26**, ein PR. | Nutzerfreigabe 2026-12-05. |
| 1.4 | 2026-12-05 | Faktenkorrektur: `_unavailable_finding` (`doctor.py:190-196`) setzt `severity_registry="INFO"` (nicht `""`); IC-A2, AC-7 und die `severity_source`/`severity_registry`-Beispiele korrigiert, Skip-Severity-Klasse default `INFO`. Flag-Heimat explizit `scripts/sync.py:375-379` (Parser) + `docs/api/cli-reference.md`-Zeile (`check_sync_cli_docs`, `docs.py:9-44`). `scripts/sync.py` in die Dateiliste aufgenommen, `tests/test_doctor_fixtures.py` → run-only: **Gesamtzahl bleibt 20**. | Messbefund (Review) + `docs.cli_reference`-Gate. |
| 1.5 | 2026-12-05 | **Faktenkorrektur Ist-Messung: 21 modifizierte Dateien** (nicht 20). `tests/test_doctor_fixtures.py` (AC-38-Matrix, Skip-Detail) wandert von der Run-Liste in die Dateiliste (+1); `tests/test_meta_doctor_role.py` (§10b/§10c/§10d-Pins) war bereits Position 11 und bleibt modifiziert; `tests/test_doctor_health.py` braucht **keine** Änderung (bleibt run-only). AC-22(a)/(b) auf **21 Pfade** bzw. „übrige 14 Pfade", Deviationstext auf **eine Datei über** der L-Obergrenze (9–20). Status bleibt APPROVED, Klasse bleibt **L**. | Messbefund der Implementierung. |
| 1.6 | 2026-12-05 | **Faktenkorrektur Ist-Messung: 22 modifizierte Dateien** (nicht 21). `scripts/lib/doctor_formats.py` (Skip-Format-Helfer: `SkippedCheck`, `skipped_by_severity`, Text-/JSON-Zeilen) kommt als Verhaltensdatei hinzu; `tests/test_context_budgets.py` (AC-23, Position 13) bleibt modifiziert. AC-22(a)/(b) auf **22 Pfade** bzw. „übrige 15 Pfade"; Deviationstext auf **zwei Dateien über** der L-Obergrenze (9–20). ADR-8, R7 und Q3 entsprechend. Klasse bleibt **L**, Status bleibt APPROVED. | Messbefund der Implementierung. |

## Problem

Zwei unabhängige Defekte, beide konsumentensichtbar: der Doctor **verschweigt übersprungene
Prüfungen**, und der Manager **kennt keinen sauberen Übergabevertrag**, der sie einordnen würde.

### Ausgangslage (gemessen, wörtliches Format)

`python3 scripts/sync.py --doctor` → Exit 0, Kopfzeile nach dem realen Muster
(`cli_commands.py:1719-1723`):

```
Doctor: 66 finding(s) | errors 0 | warnings 2 | infos 64 | registry v1 | agent-meta <VERSION> | skipped 8
```

`--doctor --strict` → Exit 1 **nur** wegen der 2 WARNING-Findings. `--json` → `summary.errors = 0`,
`summary.skipped` = 8 `(issue_id, reason)`-Einträge, **alle** mit `reason = predicate`.

Die 8 übersprungenen Prüfungen mit ihrer Registry-Severity. **Die ID ist der stabile Anker**;
die `- id:`-Zeile liegt lokal 6–8 Zeilen früher als in der V0-Basis:

| `issue_id` | Severity | `- id:` (V0-Basis) | lokal |
|---|---|---|---|
| `context-hard-cap-truncation` | **ERROR** | `config/known-issues.yaml:111` | `:105` |
| `dispatch-depth-missing` | **ERROR** | `:269` | `:262` |
| `orchestrator-missing-subagent-allowlist` | **ERROR** | `:226` | `:219` |
| `context-soft-cap-bytes` | WARNING | `:127` | `:121` |
| `legacy-artifact-present` | WARNING | `:483` | `:477` |
| `rules-file-wrong-suffix` | WARNING | `:211` | `:205` |
| `read-only-not-enforced` | INFO | `:428` | `:420` |
| `repo-containment-block-missing` | INFO | `:554` | `:547` |

Summe: **3 ERROR**, **3 WARNING**, **2 INFO**.

### Defekt A — ein übersprungener ERROR-Check ist unsichtbar

`scripts/lib/doctor.py`:

- `_run_entry` (`:225-240`): `DetectorSkipped` → `skipped.add((id,"predicate"))`, **kein
  Finding** (`:228`); `DetectorUnavailable` → Skip **plus** Finding nur bei `exc.notify`
  (`:230-234`), hart auf `Severity.INFO` mit `severity_registry="INFO"`
  (`_unavailable_finding`, `:190-196`).
- `run_doctor` ergänzt `registry-invalid` (`:266`) und `fixed-in` (`:292-293`); nicht angewandte
  Einträge am Ende von `_run_entry` (`:239-240`). Insgesamt **fünf** Add-Stellen.
- `skipped` ist eine **Menge** (`skipped = set()`, `:266`) aus nackten
  `(issue_id, reason)`-Tupeln **ohne Severity** (`DoctorReport.skipped`, `:91-98`; Ausgabe
  `tuple(sorted(skipped))`, `:298`).
- Der Exit-Code leitet sich ausschließlich aus `report.findings` ab
  (`cli_commands.py:1688-1699`, Aufruf `:1779`).
- `print_doctor_json` (`doctor.py:563-567`) gibt „1 if an effective ERROR exists" zurück — eine
  zweite, strict-blinde Berechnung; der einzige Aufrufer verwirft sie
  (`cli_commands.py:1776`).
- JSON: `summary.skipped` steht außerhalb von `findings` (`doctor.py:553`), ohne Severity.

Damit kann ein Lauf „errors 0" behaupten und drei übersprungene **ERROR**-Prüfungen
verschweigen — derzeit der Fall. Das ist ein **Sichtbarkeits**defekt, kein Exit-Code-Defekt:
nach Q1 soll der Exit-Code unverändert bleiben.

### Defekt B — der Manager hat keinen Clean-Handover-Vertrag

`agents/1-generic/agent-meta-manager.md`:

- Die **Gate-Liste** (`:304-309`) nennt nur `--check`, `--audit-config`, `--validate`;
  `--doctor` kommt nur in `§10b` vor (`:315`, `:318`), nicht als Handover-Gate.
- `§10b` (`:313-319`) **vermischt** in `:318` jeden Skip mit einem Registry-Fehler:
  „`doctor.registry-invalid` (skipped registry entry)". `predicate` (nicht anwendbar) und
  `detector-unavailable` (Umgebung) sind fachlich falsch einsortiert.
- Es fehlen Triage-Tabelle, Evidenzregel (`file:line`/Kommandoausgabe) und definierter
  Upstream-Pfad; der einzige Weg ist der generische `§6`-Verweis auf `meta-feedback`
  (`:147-149`).
- Bindende Randbedingungen: `§10b`-Body **≤ 16 Zeilen** (`tests/test_meta_doctor_role.py:274`,
  heute 5) und `_MANAGER_PROVIDER_LITERAL_BASELINE = 8` (`:224`) — keine zusätzlichen
  Provider-Literale.

Submodule-Schutz ist hartkodiert (`:26,37,40,619,649`), der Optimizer-Block steht in
`{{#if ROLE_META_OPTIMIZER_ACTIVE}}` (`:321-358`). `meta-optimizer` ist in diesem Repo **nicht**
aktiv (`.meta-config/project.yaml:95-118`), der gerenderte Manager enthält deshalb **keine**
Optimizer-Sektion.

### Nicht-Ziel (ausdrücklich)

`predicate` bedeutet **nicht anwendbar** und darf **nicht** zum Fehler werden: ein Projekt ohne
`context_soft_cap_bytes` hat keinen Defekt. **Kein** Skip — gleich welcher Severity — ändert
den Exit-Code (Q1). Die einzige Ausnahme ist der **opt-in**-Flag aus Q6.

## Ziel

1. **Sichtbarkeit ohne Verhaltensänderung:** Text-Summary und JSON nennen Anzahl, Gründe und die
   Severity-Verteilung der Skips. `summary.total`, `summary.errors` und der Exit-Code bleiben
   unverändert; `detector-unavailable` bleibt **INFO** und bricht `--strict` **nie**.
2. **Opt-in-Übergangsfenster:** `--doctor --strict-skips` schaltet die künftig strenge Semantik
   frei (runtime-Skips INFO → WARNING, damit `--strict` → Exit 1). Default aus; Deprecation-Notiz
   „wird in der nächsten Minor zum Default".
3. **Manager-Clean-Handover:** Gate-Reihenfolge inkl. `--doctor --strict`, korrigierte
   `§10b`-Semantik, Triage-Tabelle ohne „strict bricht"-Zeile, Evidenzregel, Upstream-Pfad.
4. **Ein** PR, ein Rebaseline-Zyklus, `Closes #1461`.

## Nicht-Ziele

- **Kein Skip als Exit-Quelle (Q1).** Default- und `--strict`-Exit bleiben ausschließlich von
  `report.findings` bestimmt — auch für übersprungene **ERROR**-Checks.
- **Keine Registry-Änderung:** `config/known-issues.yaml` bleibt byte-gleich.
- **Keine Änderung an `doctor.registry-invalid`** (Severity, Exit 2 unter `--strict`).
- **Kein neues Top-Level-JSON-Feld:** der Objektvertrag bleibt `{"findings","summary"}`
  (`tests/test_doctor_cli.py:362`).
- **Kein Change an `_doctor_exit_code`** (Matrix unverändert). Der Opt-in-Flag wirkt über die
  Severity eines Findings, nicht über einen neuen Term in der Matrix.
- **Kein Projekt-Config-Key für den Opt-in** (Q6): ein Schema-Change plus
  Konsumenten-Migration wäre für ein Übergangsfenster unverhältnismäßig.
- **Kein Umbau des Optimizer-Vertrags** (`§10c` → `§10e`, Text unverändert).
- **Produzentendoku `meta-doctor.md:101-104`** bleibt unberührt (würde einen dritten
  Rebaseline-Zyklus für die Rolle `meta-doctor` eröffnen); Contract-Quelle bleibt
  `docs/api/cli-reference.md` + `doctor.py` (AC-14).
- **Kein Renderer-Umbau aus #1429/#1464** — fremde Wellen.

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

`doctor-findings-v1` wird **additiv** erweitert (Schema-Version bleibt, kein Feld entfernt).

### IC-A1 — `scripts/lib/doctor.py`: kanonisches Skip-Detail (ohne `strict_fails`)

```python
@dataclass(frozen=True)
class SkippedCheck:
    issue_id: str
    reason: str            # predicate | fixed-in | detector-unavailable | registry-invalid
    severity: str          # Skip-Severity-KLASSE: Registry-Deklaration bzw. Laufzeit-Wert
    severity_source: str   # "registry" (Registry-Eintrag) | "runtime" (Synthese-Check)
    provider: str          # bester bekannter Provider; "" = provider-unabhängig
```

- **`severity`** ist die Severity-Klasse **dieses Skips** — bei `severity_source="registry"` die
  Registry-Deklaration (`entry["severity"]`, z. B. `context-hard-cap-truncation` → `"ERROR"`),
  bei `"runtime"` der Laufzeit-Wert. Konkret heute: `detector-unavailable` → **`"INFO"`** (der
  Synthese-Check übergibt `Severity.INFO` als Registry-Wert, `doctor.py:190-196`),
  `registry-invalid` → `"ERROR"`. **Kein** `_effective_severity` (`doctor.py:163-168`): jener
  Cap braucht einen `Hit`, ein Skip hat keinen.
- **`severity` ist rein informativ und hat keine Exit-Wirkung** (Q1). Es gibt **kein**
  `strict_fails`-Feld (Rev. 1.3 entfernt es).
- **Kanonischer Konstruktor:** in `run_doctor` ein `detail: dict[tuple[str, str], SkippedCheck]`,
  das an `_run_entry` durchgereicht wird. Jede der fünf Add-Stellen schreibt
  `detail.setdefault((issue_id, reason), SkippedCheck(...))` — **erster Treffer gewinnt**,
  `provider` dort best-effort. Ausgabe:
  `DoctorReport.skipped_detail = tuple(sorted(detail.values(), key=lambda s: (s.issue_id, s.reason)))`.
- **Provider-Semantik:** ein Skip gilt für **mindestens einen** Provider (den ersten, für den er
  beobachtet wurde); bewusst **kein** Provider-Matrix-Eintrag.
- `skipped` bleibt **exakt** `tuple[tuple[str, str], ...]` und ist die Projektion
  `tuple(sorted((s.issue_id, s.reason) for s in skipped_detail))`
  (`tests/test_doctor_cli.py:348`).
- `DoctorReport` erhält **ein neues Feld am Ende** mit Default
  `skipped_detail: tuple[SkippedCheck, ...] = ()` (hinter `mode`, `doctor.py:91-98`), damit
  `DoctorReport(tuple(findings), (), 1, "9.9.9")` (`tests/test_doctor_cli.py:143-144`) und
  `dataclasses.replace` (`cli_commands.py:1711`) unverändert funktionieren.
- Signatur: `_run_entry(entry, base, findings, skipped, detail) -> None`; die fünf Stellen sind
  `:228` (`predicate`), `:231` (`detector-unavailable`), `:240` (nicht angewandt), `:266`
  (`registry-invalid`), `:293` (`fixed-in`).
- **Fehlerpfad:** keine `unknown`-Kategorie — Registry-Severities sind auf
  `{ERROR, WARNING, INFO}` validiert (`doctor_registry.py:18,346`), und defekte Registry-Dateien
  erzeugen keine ID-tragenden Skips (`doctor.py:266` filtert `if f.issue_id`).

### IC-A2 — `_unavailable_finding`: bleibt INFO (Q1/Q6)

- Severity bleibt **`Severity.INFO`**; `severity_registry` bleibt **`"INFO"`** — genau der Wert,
  den `_unavailable_finding` heute übergibt (`doctor.py:190-196`: `severity_registry="INFO"`).
  Der Check ist zwar kein Registry-Eintrag, aber das Feld ist als „Severity-Herkunft dieses
  Findings" belegt und **nicht** leer; die Abgrenzung „synthetisch" leistet
  `severity_source="runtime"` im Skip-Detail (IC-A1), nicht ein leerer Registry-String.
- Nur `notify=True` erzeugt das Finding; `notify=False`-Fälle
  (`doctor_detectors.py:334,359,487,490`) bleiben finding-frei.
- **Skip-Detail dazu:** `severity="INFO"`, `severity_source="runtime"` — die Klasse ist per
  Default `INFO`.
- **Mit `--strict-skips`:** dasselbe Finding wird **nur für Anzeige und `--strict`** auf
  `Severity.WARNING` gehoben; `severity_registry` bleibt `"INFO"` (die Registry-Aussage ändert
  sich nicht, nur die effektive Stufe). `--strict` → Exit 1; ohne `--strict` bleibt der Exit 0.
  Ohne den Flag ändert sich **nichts**.
- **Fehlerpfad:** unverändert — Finding nur bei `notify=True`.

### IC-A3 — `report_to_dict` (additiv, Q2)

Bestehende Schlüssel unverändert. **Neu in `summary`:**

```python
"skipped_detail": [{"issue_id": s.issue_id, "reason": s.reason, "severity": s.severity,
                    "severity_source": s.severity_source, "provider": s.provider}
                   for s in report.skipped_detail],
"skipped_by_severity": {"ERROR": n, "WARNING": n, "INFO": n},   # über s.severity
```

- `summary.skipped` bleibt `[{"issue_id": i, "reason": r} for i, r in report.skipped]`
  (`doctor.py:553`), **ohne** Zusatzfelder.
- `skipped_by_severity` hat **genau drei** Buckets; Summe = `len(summary.skipped_detail)`.
- `schema` bleibt `"doctor-findings-v1"`; Health-Mode trägt `[]` und Nullwerte.
- **Fehlerpfad:** leeres `skipped_detail` ⇒ `[]`/Nullen, keine Key-Fehler.

### IC-A4 — `_print_doctor_text` (Format gepolstert)

Kopfzeile (eine Zeile):

```
Doctor: <n> finding(s) | errors <e> | warnings <w> | infos <i> | registry v<v> | agent-meta <ver> | skipped <s> (ERROR <a>, WARNING <b>, INFO <c>)
```

Danach, **nach** den Finding-Blöcken, je Skip eine Zeile mit auf 7 Zeichen gepolsterter
Severity (wie `f"{f.severity.value:<7}"` in `:1727`):

```
  skipped ERROR   context-hard-cap-truncation (predicate)
```

- Das Segment `skipped <s> (…)` erscheint **immer**, auch bei `s = 0`.
- Kein `strict`-Zusatz (Q1: Skips sind nicht strict-relevant).
- Kommentar im Code: „a run that skipped an ERROR-severity check may not read as unqualified
  clean" — Sichtbarkeit, nicht Exit.
- **Fehlerpfad:** fehlt `skipped_detail`, fällt die Anzeige auf
  `skipped <s> (ERROR 0, WARNING 0, INFO 0)` zurück statt zu crashen.

### IC-A5 — `cli_commands.py`: Exit-Code und Opt-in-Flag (Q1/Q6)

**`_doctor_exit_code` bleibt zeichengleich** (`:1688-1699`):

```python
if strict and any(f.check == CHECK_REGISTRY_INVALID for f in report.findings): return 2
if any(f.severity is Severity.ERROR for f in report.findings): return 1
if strict and any(f.severity is Severity.WARNING for f in report.findings): return 1
return 0
```

- **Kein** `skipped`-Term, **kein** `skipped_detail`-Term. Skips sind exit-neutral (Q1).
- **Neues Flag `--doctor --strict-skips`** (bool, Default **False**):
  - Ohne Flag: `_unavailable_finding` bleibt INFO (IC-A2) → `--strict` unverändert.
  - Mit Flag: genau diese Findings werden auf `WARNING` gehoben; damit greift die bestehende
    `--strict`-Regel (`:1697-1698`) automatisch. Der Flag allein (ohne `--strict`) ändert den
    Exit **nicht**.
  - Der Flag ist die **einzige** Stelle, an der ein Skip den Exit beeinflussen kann — und nur
    über `detector-unavailable`/`notify=True`, nie über `predicate`/`fixed-in`.
  - **Parser-Heimat: `scripts/sync.py`** — `parser.add_argument("--strict-skips", …)`
    (`:375-379`, direkt neben `--strict` `:371`); die Stray-Flag-Prüfung ergänzt den Eintrag in
    `_validate_doctor_flags` (`:152-153`, `:158`). `cli_commands.py` liest nur
    `args.strict_skips` (wie `args.strict` in `:1751`). Kein Projekt-Config-Key, kein
    Schema-Change.
  - **Doku-Pflicht:** `check_sync_cli_docs` (`scripts/lib/consistency/docs.py:9-44`) meldet jeden
    `parser.add_argument`-Flag, der in `docs/api/cli-reference.md` nicht in Backticks steht, als
    `ERROR docs.cli_reference`; der Flag braucht dort **eine** Zeile (AC-14).
- **`print_doctor_json`** (`doctor.py:563-567`) bleibt unverändert; sein Rückgabewert ist
  **bewusst keine Exit-Quelle** (der Aufrufer verwirft ihn, `:1776`) — Docstring-Satz ergänzen,
  damit kein künftiger Aufrufer eine zweite, strict-blinde Matrix etabliert.

### IC-B1 — `agents/1-generic/agent-meta-manager.md` §10c (Clean Handover, verbindlich)

Unbedingt gerenderter Abschnitt (nicht in `{{#if …}}`), direkt nach `§10b`:

- **Gate-Reihenfolge:** 1. `--validate`, 2. `--check`, 3. `--doctor --json [--strict]`, 4. Triage.
  `--doctor --strict` ist das **Handover-Gate** (Exit 0 oder jede Abweichung ist benannt).
- **Clean-Definition:** „clean" nur, wenn (a) `summary.skipped` leer ist **oder** (b) jeder Skip
  namentlich mit Grund und Severity genannt und als „nicht anwendbar" bzw. „Umgebungsgrenze"
  eingeordnet ist. „errors 0" allein ist **keine** Clean-Aussage.
- **Pflichtangaben:** `findings.total/errors/warnings/infos`, `skipped` +
  `skipped_by_severity`, die Skip-IDs.
- **Klarstellung (Q1):** ein Skip ändert den Exit-Code **nicht**; die Severity im Skip-Detail ist
  Information, kein Gate.

### IC-B2 — §10d (Triage & Upstream)

- **Triage-Tabelle** (sieben Zeilen, **keine** „strict bricht"-Zeile):

  | Fall | Aktion |
  |---|---|
  | Finding ERROR | blockiert; fix vor dem Handover (§3/§8, Bestätigung) |
  | Finding WARNING | bewerten: fix jetzt oder dokumentiert akzeptieren |
  | Finding INFO | zur Kenntnis nehmen |
  | Skip `predicate`, ERROR-Severity | entscheiden: Prädikat/Capability korrigieren **oder** als „nicht anwendbar" dokumentieren — nie stillschweigend |
  | Skip `predicate`, WARNING/INFO | als „nicht anwendbar" nennen, keine Aktion |
  | Skip `detector-unavailable` | Umgebungsgrenze nennen — **kein** Exit-Effekt; nur mit `--strict-skips` + `--strict` wäre er es (Opt-in) |
  | Skip `registry-invalid` | Reparatur nur durch §3/§8, sonst melden |

- **Opt-in dokumentieren:** `--doctor --strict-skips` ist **aus**; er hebt runtime-Skips auf
  WARNING, sodass `--strict` → 1. Deprecation-Notiz im Template: „wird in der nächsten Minor zum
  Default; bis dahin opt-in".
- **Evidenzregel:** jede Aussage trägt `file:line` oder die wörtliche Kommandoausgabe.
- **Upstream-Pfad (alle vier `fix_owner`-Werte):**

  | `fix_owner` | Weg |
  |---|---|
  | `framework-issue`, `agent-meta` | `meta-feedback` (§6) → GitHub-Issue; `--out`-JSON als `ARTIFACTS` |
  | `agent-meta-manager` | Manager repariert selbst (§3/§8, Bestätigung) — kein Upstream |
  | `project-config` | Projekt-Änderung durch den Manager (§5/§8), kein Upstream |

  (Enum-Beleg: `config/known-issues.yaml:40`, `scripts/lib/doctor_registry.py:352-353`.)
- **Fehlerpfad:** fehlt `--out`, wird die Kommandoausgabe zitiert.

### IC-B3 — Nummerierung, Version, Randbedingungen

- `§10c` (bisher Optimizer) → **`§10e`**, Text unverändert.
- `§10b` behält seine Kopfzeile (Anker `tests/test_meta_doctor_role.py:232`) und bleibt
  **≤ 16 Zeilen** (`:274`); der korrigierte Bullet ist **eine** Zeile mit den vier
  Skip-Gründen. Keine neuen Provider-Literale (`_MANAGER_PROVIDER_LITERAL_BASELINE = 8`, `:224`).
- `§10b` dokumentiert `severity_source="runtime"` als „synthetischer Check" (bei
  `severity_registry == "INFO"` laut IC-A2) und dass Skips exit-neutral sind.
- Version `1.28.4` → **`2.0.0`**.
- **Historie bleibt Historie:** datierte Rebaseline-Logblöcke, die `## 10c. Optimizer-…` nennen
  (`tests/test_context_budgets.py:70-83,457-469`,
  `tests/test_ac01_render_identity.py:191,208,215`,
  `tests/test_template_slimming_equivalence.py:82,94,104`), werden **nicht** umgeschrieben. Für
  die neue Rebaseline kommt in `tests/test_ac01_render_identity.py` **ein neuer** Logblock und in
  `tests/test_context_budgets.py` ein **neuer** Re-Pin-Kommentar hinzu.

## Datenfluss

```
# Doctor
config/known-issues.yaml (severity je Eintrag)
  → run_doctor: detail: dict[(id, reason)] → SkippedCheck
      _run_entry:
        DetectorSkipped        → (id,"predicate")            severity=registry, source=registry
        DetectorUnavailable    → (id,"detector-unavailable") severity=INFO,     source=runtime
                                                    (+ INFO-Finding severity_registry="INFO",
                                                     wenn notify; mit --strict-skips: WARNING)
        nicht angewandt        → (id,"predicate")            severity=registry, source=registry
      run_doctor:
        registry-invalid       → (id,"registry-invalid")     severity=ERROR,    source=runtime
        fixed-in               → (id,"fixed-in")             severity=registry, source=registry
  → SkippedCheck-Tupel sortiert (issue_id, reason); skipped = Projektion
  → DoctorReport(findings, skipped, …, skipped_detail)
  → report_to_dict → summary.skipped (unverändert) + skipped_detail (5 Felder) + skipped_by_severity (3 Buckets)
  → _print_doctor_text → Kopfzeile + je Skip eine gepolsterte Zeile
  → _doctor_exit_code (unverändert) → 0 | 1 | 2      [Skips zählen nicht]
      nur --strict-skips hebt runtime-Findings auf WARNING → --strict kann 1 werden

# Manager
agents/1-generic/agent-meta-manager.md (Version 2.0.0)
  → sync.py → Provider-Renders (generiert, GITIGNORIERT)
  → versioniert: .meta-config/generated-file-hashes.json, tests/fixtures/ac01-baseline/hashes.json,
     standalone/agents/agent-meta-manager.md, tests/fixtures/slimming-golden/agent-meta-manager.md,
     _GOLDEN_CORPUS_SHA256, _FIXTURE_TREES, .meta-config/rebaseline-log.jsonl
  → context_report.measure_artifacts → _IST_FULL (--profile full) / _IST_COMPACT (--profile compact)
```

## Acceptance Criteria (nummeriert, testbar)

Ein PR; alle ACs laufen auf dem Branch gegen den Basis-Commit.

### Doctor-Skip-Sichtbarkeit

- **AC-1** Given `sync.py --doctor --json` auf diesem Repo, When `summary.skipped_detail` gelesen
  wird, Then sind es **8** Objekte mit je **genau** den Schlüsseln
  `{issue_id, reason, severity, severity_source, provider}` — **kein** `strict_fails` —, alle mit
  `reason == "predicate"`, `severity_source == "registry"`.
- **AC-2** *(Mengen-Invariante)* Given derselbe Lauf, Then gilt
  `{(s.issue_id, s.reason) for s in skipped_detail} == set(summary.skipped-Paare)`,
  `sum(skipped_by_severity.values()) == len(skipped_detail) == len(set(...))`, und
  `skipped_detail` ist aufsteigend nach `(issue_id, reason)` sortiert.
- **AC-3** Given derselbe Lauf, When `summary.skipped_by_severity` geprüft wird, Then ist es exakt
  `{"ERROR": 3, "WARNING": 3, "INFO": 2}`.
- **AC-4** Given derselbe Lauf, When die Text-Ausgabe geprüft wird, Then endet die Kopfzeile auf
  `| skipped 8 (ERROR 3, WARNING 3, INFO 2)` und es folgen 8 Zeilen
  `  skipped <SEVERITY:7> <issue_id> (predicate)`, sortiert Severity absteigend, dann `issue_id`;
  die drei ERROR-Zeilen sind `context-hard-cap-truncation`, `dispatch-depth-missing`,
  `orchestrator-missing-subagent-allowlist`.
- **AC-5** *(Q1 — Exit nur aus Findings)* Given derselbe Lauf, When der Exit-Code geprüft wird,
  Then ist er **0** ohne und **1** mit `--strict` — und die Ursache ist ausschließlich die 2
  WARNING-**Findings**, nicht die 8 Skips.
- **AC-6** *(Q1 — Skips brechen nichts)* Given ein Fixture-Report, dessen einziger Inhalt drei
  Skips mit `severity="ERROR"` und **kein** Finding ist, When `_doctor_exit_code(report, strict)`
  für `True` und `False` läuft, Then ist das Ergebnis **0** — für beide.
- **AC-7** *(Q1/Q6 — `detector-unavailable` bleibt INFO)* Given ein Report mit genau einem
  `doctor.detector-unavailable`-Finding aus `_unavailable_finding`, When geprüft wird, Then ist
  `severity is Severity.INFO`, `severity_registry == "INFO"` (der heutige Wert,
  `doctor.py:190-196`), Exit **0** ohne und **0** mit `--strict`; der Skip trägt
  `severity="INFO"`, `severity_source="runtime"` (Default-Klasse = INFO).
- **AC-8** *(Opt-in `--strict-skips`)* Given derselbe Report, When `--doctor --strict-skips`
  läuft, Then ist das Finding `Severity.WARNING` (bei unverändertem `severity_registry == "INFO"`)
  und `--strict` liefert **1**; ohne `--strict` bleibt der Exit **0**. Ohne den Flag ändert sich
  nichts (AC-7). Der Parser akzeptiert den Flag nur zusammen mit `--doctor`
  (`scripts/sync.py:152-153,158`, Muster der bestehenden `--doctor`-only-Flags).
- **AC-9** *(registry-invalid unverändert)* Given ein `doctor.registry-invalid`-Finding, Then 0
  ohne und **2** mit `--strict` (`tests/test_doctor_cli.py:201-213` bleibt grün) — auch mit
  `--strict-skips`.
- **AC-10** *(JSON-Vertrag)* Given derselbe Lauf, Then `set(data) == {"findings","summary"}`,
  `set(summary)` enthält die bisherigen Schlüssel plus `skipped_detail` und
  `skipped_by_severity`, `summary.skipped` enthält **nur** `{issue_id, reason}`, und zwei Läufe
  sind byte-identisch (`tests/test_doctor_cli.py:356-369` erweitert).
- **AC-11** *(keine Finding-Inflation)* Given derselbe Lauf, Then `summary.total == 66` und **0**
  zusätzliche Findings für Skips.
- **AC-12** *(Rückwärtskompatibilität)* Given `DoctorReport(findings, (), 1, "9.9.9")`, Then
  funktioniert es unverändert; `run_doctor`/`report_to_dict` behalten ihre Signaturen.
- **AC-13** Given der Branch, When
  `python -m pytest -q tests/test_doctor_cli.py tests/test_doctor_runner.py
  tests/test_doctor_health.py tests/test_doctor_fixtures.py tests/test_known_issues_registry.py`
  läuft, Then grün — inklusive der beiden ehemaligen INFO-Pins
  (`tests/test_doctor_runner.py:205`, `:514`), die **INFO bleiben**.
- **AC-14** Given `docs/api/cli-reference.md:158-191`, When der Abschnitt gelesen wird, Then
  dokumentiert er `summary.skipped_detail` (fünf Felder), `summary.skipped_by_severity` (drei
  Buckets), das gepolsterte Textformat, **eine Tabellenzeile/Cell für `--strict-skips`**
  (Default aus, Wirkung, Deprecation-Notiz „next minor") und dass `doctor.detector-unavailable`
  ohne den Flag `INFO` mit `severity_registry == "INFO"` bleibt. Zusätzlich: When
  `python3 consistency-check.py` läuft, Then meldet `check_sync_cli_docs`
  (`scripts/lib/consistency/docs.py:9-44`) **kein** `docs.cli_reference`-Finding für den neuen
  Flag.
- **AC-15** Given der Branch, When `python3 scripts/sync.py --validate` läuft, Then Exit 0 bzw.
  die in V0 wörtlich notierte, **unveränderte** Baseline — vor und nach dem Rebaseline.

### Manager-Clean-Handover + Rebaseline

- **AC-16** Given `agents/1-generic/agent-meta-manager.md`, When der Rohtext geprüft wird, Then
  existiert `§10c` mit der Gate-Reihenfolge `--validate` → `--check` → `--doctor --json
  [--strict]` → Triage, der Clean-Definition und der Klarstellung „Skips sind exit-neutral".
- **AC-17** Given `§10d`, When der Text geprüft wird, Then enthält er die sieben Triage-Zeilen aus
  IC-B2 (**keine** „strict bricht"-Zeile, aber die Opt-in-Zeile), die `--strict-skips`-Notiz mit
  Deprecation-Hinweis, die Evidenzregel und die `fix_owner`-Tabelle mit **allen vier** Werten.
- **AC-18** Given `§10b`, When geprüft wird, Then steht dort nicht mehr „skipped registry entry";
  die vier Skip-Gründe sind in **einer** Zeile getrennt benannt,
  `severity_source == "runtime"` ist als „synthetisch" dokumentiert (`severity_registry == "INFO"`
  gemäß IC-A2), und der Body bleibt **≤ 16 Zeilen**
  (`tests/test_meta_doctor_role.py:274`); `check_provider_literal` bleibt bei 8 (`:224`).
- **AC-19** *(Render, geteilt)* (a) Der Render dieses Repos
  (`.claude/agents/agent-meta-manager.md`, `meta-optimizer` inaktiv) enthält `§10c`/`§10d`
  **unbedingt** und **keine** Optimizer-Sektion. (b) Das Template und ein synthetischer Render mit
  aktiver `meta-optimizer`-Rolle nennen die Optimizer-Sektion `§10e`
  (`tests/test_meta_optimizer_role.py:338`).
- **AC-20** *(Nummerierung, nur aktueller Zustand)* Given `tests/test_meta_optimizer_role.py`,
  Then ist `_OPTIMIZER_HEADING` (`:338`) auf `## 10e. …` umgestellt und die
  Assertions-/Docstring-Texte (`:506,516,521,527,547,551,626`) nennen den neuen Abschnitt. Die
  datierten Logblöcke (`test_context_budgets.py:70-83,457-469`,
  `test_ac01_render_identity.py:191,208,215`,
  `test_template_slimming_equivalence.py:82,94,104`) bleiben **unverändert**; in
  `test_ac01_render_identity.py` kommt **ein neuer** Logblock hinzu.
- **AC-21** *(Version)* Given das Manager-Frontmatter und die drei Pins
  (`tests/test_test_environments_manager_recipe.py:29`,
  `tests/test_meta_optimizer_role.py:790`, `tests/test_release_checklist_texts.py:39`), Then steht
  überall **`2.0.1`** (Rev. 1.6: DoD-Korrektur des 2.0.0-Vertrags, Patch-Bump — der
  `frontmatter.version-bump`-Check verlangt für jede geänderte Agent-Datei eine Erhöhung gegenüber
  `HEAD`); die Testnamen `test_version_is_1_28_1` (`:28`) und
  `test_manager_version_bumped_to_1_28_1` (`:788`) sind auf `…_2_0_1` umbenannt. Der Major-Sprung
  `1.28.4 → 2.0.0` bleibt als Erststand dokumentiert; 2.0.1 trägt dieselben verbindlichen
  §10c/§10d-Abschnitte mit korrigiertem Text.
- **AC-22** *(Rebaseline, zweigeteilt)* Given der Branch, When `python3 scripts/sync.py --check`
  und `git status --porcelain` geprüft werden, Then gilt:
  **(a) Erschöpfende Pfadmenge** — `git status --porcelain` enthält **genau** die 22 Pfade der
  Dateiliste (Mengengleichheit, keine zusätzliche, keine fehlende Zeile), `sync.py --check` ist
  Exit 0. Die Provider-Renders (`.claude/`, `.opencode/`, `.gemini/`, …) sind **generiert und
  gitignoriert** (`.gitignore:13,15,35`), erscheinen dort **nicht** und werden **nicht**
  committet.
  **(b) Regenerierte Teilmenge** — innerhalb der 22 ändern sich generierte/gemessene Artefakte
  ausschließlich in diesen sieben Gruppen: 3 Manager-Keys in
  `.meta-config/generated-file-hashes.json`, 9 Manager-Keys in
  `tests/fixtures/ac01-baseline/hashes.json`, `standalone/agents/agent-meta-manager.md`,
  `tests/fixtures/slimming-golden/agent-meta-manager.md`, `_GOLDEN_CORPUS_SHA256`
  (`tests/test_project_context_injection_render.py:950`), `_FIXTURE_TREES`
  (`tests/test_opencode_v2_surface.py:5616-5620`), `.meta-config/rebaseline-log.jsonl`.
  Die übrigen **15** Pfade sind Quell-/Teständerungen (u. a. `scripts/lib/doctor_formats.py` und
  `tests/test_context_budgets.py`).
- **AC-23** *(Context-Budget)* Given der Branch, When
  `python3 scripts/measure_context_repin.py --profile full` bzw. `--profile compact` läuft, Then
  sind `_IST_FULL` bzw. `_IST_COMPACT` aus dem **gemessenen** Ist neu gepinnt (kein
  extrapolierter Wert), und `python -m pytest -q tests/test_context_budgets.py` ist für beide
  Profile grün.
- **AC-24** *(Standalone)* Given der Branch, When
  `python3 scripts/sync.py --render-standalone --check` läuft, Then Exit 0.
- **AC-25** Given der Branch, When
  `python -m pytest -q tests/test_meta_doctor_role.py tests/test_meta_optimizer_role.py
  tests/test_test_environments_manager_recipe.py tests/test_release_checklist_texts.py
  tests/test_context_budgets.py tests/test_ac01_render_identity.py
  tests/test_template_slimming_equivalence.py tests/test_project_context_injection_render.py
  tests/test_standalone_export_in_sync.py tests/test_opencode_v2_surface.py` läuft, Then grün;
  `tests/test_template_slimming_equivalence.py` wird **ausgeführt, nicht geändert**.
- **AC-26** *(Vollsuite, falsifizierbar)* Given der Branch, When `python -m pytest -q` läuft, Then
  ist die Menge der fehlgeschlagenen Node-IDs **gleich** der in V0 wörtlich notierten
  Vorher-Menge (im Regelfall leer). Jede neue Rotstelle bricht die AC.

## Dateiliste

Ein PR, **22 modifizierte Dateien** (die Nummern 1–21 bleiben stabil, Position 22 ist neu):

1. `scripts/lib/doctor.py` — `SkippedCheck` (ohne `strict_fails`), kanonisches `detail`-Mapping,
   `DoctorReport.skipped_detail`, fünf Add-Stellen, `report_to_dict` additiv,
   `print_doctor_json`-Docstring (IC-A1…A3/A5).
2. `scripts/sync.py` — `parser.add_argument("--strict-skips", …)` (`:375-379`) und die
   Stray-Flag-Prüfung (`:152-153`, `:158`); Hilfe-Text mit Deprecation-Notiz.
3. `scripts/lib/cli_commands.py` — `_print_doctor_text` (IC-A4), Anwendung von
   `args.strict_skips` auf `_unavailable_finding` (IC-A5); `_doctor_exit_code` **unverändert**.
4. `tests/test_doctor_runner.py` — `skipped_detail`-Fälle; die INFO-Pins (`:205`, `:514`)
   **bleiben INFO**, plus Opt-in-Fälle.
5. `tests/test_doctor_cli.py` — Summary-/JSON-/Text-/Exit-/Flag-Assertions (AC-2…AC-5, AC-8,
   AC-10).
6. `docs/api/cli-reference.md` — `--doctor`-Abschnitt (`:158-191`) inkl. der
   `--strict-skips`-Zeile (Pflicht: `check_sync_cli_docs`).
7. `agents/1-generic/agent-meta-manager.md` — §10b-Fix (≤16 Zeilen), §10c, §10d,
   §10e-Umnummerierung, Version **2.0.0**.
8. `tests/test_meta_optimizer_role.py` — `_OPTIMIZER_HEADING` (`:338`), aktuelle Referenzen,
   Versionspin (`:790`), Testname (`:788`).
9. `tests/test_test_environments_manager_recipe.py` — Versionspin (`:29`), Testname (`:28`).
10. `tests/test_release_checklist_texts.py` — Versionspin (`:39`).
11. `tests/test_meta_doctor_role.py` — §10b-Längenpin/Provider-Literal-Baseline, neue
    §10c/§10d-Assertions.
12. `tests/fixtures/slimming-golden/agent-meta-manager.md` — Rebaseline.
13. `tests/test_context_budgets.py` — `_IST_FULL`/`_IST_COMPACT` Re-Pin + **neuer**
    Re-Pin-Kommentar (alte Logblöcke bleiben).
14. `.meta-config/generated-file-hashes.json` — 3 Manager-Keys.
15. `tests/fixtures/ac01-baseline/hashes.json` — 9 Manager-Keys.
16. `tests/test_project_context_injection_render.py` — `_GOLDEN_CORPUS_SHA256`.
17. `tests/test_opencode_v2_surface.py` — `_FIXTURE_TREES`.
18. `standalone/agents/agent-meta-manager.md` — Standalone-Rebaseline.
19. `.meta-config/rebaseline-log.jsonl` — vom Rebaseline-Helper geschrieben.
20. `tests/test_ac01_render_identity.py` — **neuer** Rebaseline-Logblock mit `§10e`
    (historische Blöcke `:191,208,215` bleiben).
21. `tests/test_doctor_fixtures.py` — **AC-38-Matrix um Skip-Detail-Fälle erweitert**
    (`skipped_detail`/`skipped_by_severity`, Sortierung, Severity-Verteilung). Rev. 1.4 hatte die
    Datei als run-only geführt; sie trägt jetzt Assertions und ist damit modifiziert.
22. `scripts/lib/doctor_formats.py` — **Skip-Format-Helfer** (Rev. 1.6): `SkippedCheck`,
    `SKIP_SEVERITY_BUCKETS`, der Severity-Summary-Block und die Skip-Zeilen für Text und JSON
    (IC-A1/A3/A4). Verhaltensragend, deshalb keine reine Pin-Datei.

**Tests to run (not modified) — zählen nicht in die 22:**
`tests/test_doctor_health.py` (**keine Änderung nötig**, wird nur ausgeführt),
`tests/test_known_issues_registry.py`, `tests/test_template_slimming_equivalence.py`.

**Größenabweichung (Q3, akzeptiert):** **22 modifizierte Dateien** liegen **zwei Dateien über** der
Obergrenze des L-Bands (9–20) und damit über dem, was ein einzelner Bounded PR üblicherweise trägt.
Sie werden **nicht** in zwei PRs geschnitten, weil (a) die Änderung eine kohärente Funktion ist
(Skip-Sichtbarkeit + der Manager-Vertrag, der sie einordnet), (b) die Hälften keinen unabhängigen
Auslieferungswert haben (Sichtbarkeit ohne Vertrag ist folgenlos; der Vertrag ohne Sichtbarkeit
nennt nichts), (c) **15 der 22** Dateien **kein neues Verhalten** tragen (Pin-Nachzug,
Versionspins, Assertions, Rebaseline-Logblock) und (d) **kein** öffentliches Schema bricht. Die
Klasse bleibt **L** — es gibt **keine stille Umklassifizierung**: die Abweichung ist hier, in ADR-8
und R7 ausdrücklich benannt.

**Zähl-Nachweis (Rev. 1.6):** Gegenüber Rev. 1.5 kommt `scripts/lib/doctor_formats.py` hinzu
(Skip-Format-Helfer, IC-A1/A3/A4 — er trug schon Skip-Detail und Buckets, war aber nicht gelistet);
`tests/test_context_budgets.py` bleibt als Position 13 enthalten (AC-23, gemessener Re-Pin).
`tests/test_doctor_fixtures.py` (Position 21) und `tests/test_meta_doctor_role.py` (Position 11,
§10b/§10c/§10d-Pins) bleiben modifiziert; `tests/test_doctor_health.py` bleibt
„ausführen, nicht modifiziert". 21 + 1 = **22**.

## V0 — Preflight

1. `git rev-parse HEAD` gegen `abb08593` prüfen; Abweichung als Drift in den PR-Body.
2. `sync.py --doctor` → Kopfzeile **wörtlich** notieren; `--doctor --json` →
   `summary.skipped` zählen (erwartet 8, alle `predicate`).
3. Die 8 Skip-IDs gegen `config/known-issues.yaml` auflösen (erwartet 3/3/2). **Zeilen-Drift
   6–8**: lokal `:105/:121/:205/:219/:262/:420/:477/:547` statt
   `:111/:127/:211/:226/:269/:428/:483/:554` — die ID ist der stabile Anker.
4. `grep -n "10c\.\|10d\.\|10e\." agents/1-generic/agent-meta-manager.md` und
   `grep -n "_OPTIMIZER_HEADING" tests/test_meta_optimizer_role.py` — Kollisionsfreiheit (heute:
   §10c = Optimizer).
5. `grep -rn "1\.28\.4" tests/ agents/1-generic/agent-meta-manager.md` — alle Versionspins
   (erwartet 3 Tests + Template + Golden).
6. `python3 scripts/sync.py --check` und `--render-standalone --check` als Vorher-Baseline.
7. `python3 scripts/measure_context_repin.py --profile full` **und** `--profile compact` als
   Budget-Baseline (nur lesen; `both` gibt es dort nicht).
8. `python3 scripts/sync.py --validate` als Baseline (Exit-Code + Findings wörtlich).
9. `python -m pytest -q` als Vollsuite-Baseline; die Menge der fehlgeschlagenen Node-IDs wörtlich
   notieren (Bezug AC-26).
10. `git status --porcelain` **vor** dem ersten Commit als leere Baseline notieren — AC-22 (a) ist
    eine Mengengleichheit gegen die 22 Pfade.

## Risiken

- **R1 — Opt-in-Flag als halber Vertrag.** `--strict-skips` ist aus; eine CI, die ihn nicht
  setzt, sieht die künftig strenge Semantik nie. Das ist gewollt (Q6), aber der Deprecation-Hinweis
  muss in `cli-reference` **und** im Manager stehen (AC-14/AC-17), sonst verpufft das
  Übergangsfenster.
- **R2 — JSON-Kompatibilität.** Neue `summary`-Schlüssel sind additiv; strikte
  Gleichheitsprüfer auf `summary` brechen. Die Repo-Seite (`test_doctor_cli.py:363-364`) prüft
  Teilmengen. Mitigation: AC-10.
- **R3 — Budget-Wachstum.** Zwei verbindliche Manager-Abschnitte wachsen in jede Harness-Roster
  und jede Always-Loaded-Menge; die 4-KB-Toleranz (`test_context_budgets.py:46-48`) kann reißen.
  Mitigation: AC-23 (gemessener Re-Pin beider Profile, Delta-Liste im Kommentar).
- **R4 — Rebaseline-Flächen.** `scripts/lib/rebaseline.py` deckt nur die Hash-Manifeste ab
  (`CLASS_ALLOWLIST`, `:178-189`); `tests/fixtures/slimming-golden/**` ist **report-only**
  (PinSpec `SG`), `test_context_budgets.py` und
  `tests/test_project_context_injection_render.py` werden manuell bzw. über
  `measure_context_repin.py` gepflegt. Der Helper schreibt `.meta-config/rebaseline-log.jsonl`
  (`rebaseline_pipeline.py:310-331`). Mitigation: AC-22 listet beide Gruppen getrennt.
- **R5 — Falsches „clean" weiterhin möglich.** Wer nur `summary.errors` liest, kann Skips
  übersehen. Mitigation: AC-16/AC-17 machen die qualifizierte Aussage zur Manager-Pflicht; die
  Text-Summary nennt sie immer. Vollständig verhindern lässt es sich nicht.
- **R6 — Abschnitts-Umnummerierung.** `§10c` → `§10e` berührt das Template, einen funktionalen Pin
  (`:338`) und aktuelle Assertions-Texte; die datierten Logblöcke bleiben. Mitigation: AC-20,
  V0-4.
- **R7 — Größenabweichung.** Ein einzelner 22-Dateien-PR liegt **zwei Dateien über** dem L-Rand; ein
  Review kann ihn als faktisches XL lesen. Mitigation: ADR-8 begründet es explizit, und 15 der 22
  Dateien sind Pin-/Assertion-Nachzug.

## Offene Fragen (entschieden, Q1–Q6)

- **Q1 — Sollen Skips den Exit-Code beeinflussen?**
  *Entschieden:* **NEIN** (Nutzerentscheidung 2026-12-05). Nur Sichtbarkeit; der Opt-in-Flag ist
  die einzige Ausnahme. Konsequenz: `strict_fails` entfernt, AC-6/AC-7 pinnen die Neutralität.
- **Q2 — Additive JSON-Felder oder ein Finding pro Skip?**
  *Entschieden:* **additiv** (`skipped_detail`, `skipped_by_severity`), kein Finding pro Skip
  (AC-11 hält 66).
- **Q3 — Ein PR oder zwei?**
  *Entschieden:* **ein** PR, **22** Dateien (gemessener Ist-Stand, Rev. 1.6; die Entscheidung
  selbst lautete „ein PR"), **akzeptierte Größenabweichung** zwei Dateien über der L-Obergrenze
  (ADR-8).
- **Q4 — Wohin die neuen Manager-Abschnitte?**
  *Entschieden:* `§10c`/`§10d` nach `§10b`, Optimizer → `§10e` (AC-20).
- **Q5 — Budget: re-pinnen oder kürzen?**
  *Entschieden:* gemessen re-pinnen, `full` und `compact` getrennt (AC-23).
- **Q6 — `--strict`-Rollout: sofort oder Opt-in?**
  *Entschieden:* **Übergangsfenster.** Default unverändert (`detector-unavailable` = INFO,
  nie strict-failing); Opt-in **`--doctor --strict-skips`**, Default **aus**, hebt runtime-Skips
  auf WARNING, sodass `--strict` → Exit 1. Grund für den CLI-Flag statt Projekt-Key: ein Config-Key
  bräuchte einen Schema-Change und eine Konsumenten-Migration, der Flag nicht
  (AC-8/AC-14/AC-17).

## ADRs (Entscheidungen dieses Specs)

| ADR | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| **ADR-1** | #1461 | Skips sind **exit-neutral** (Q1); `severity` ist Information, `strict_fails` existiert nicht | Kein Projekt bricht wegen fehlender Capability; Übersicht ohne Verhaltenswechsel (R5) |
| **ADR-2** | #1461 | Skip-Metadaten additiv in `summary`; `skipped` als Projektion, `skipped_detail` kanonisch je `(issue_id, reason)` | Mengen-Invariante haltbar, keine Finding-Inflation (R2) |
| **ADR-3** | #1461 | `_doctor_exit_code` bleibt unangetastet; `print_doctor_json`-Rückgabe ist keine Exit-Quelle | Eine Exit-Quelle, kein zweiter Matrixpfad |
| **ADR-4** | #1461 | §10c/§10d sind **verbindlich** → Manager-**Major-Bump `1.28.4 → 2.0.0`**; Optimizer → `§10e` | Konventionskonform; drei Versionspins + zwei Testnamen wandern |
| **ADR-5** | #1461 | Übergangsfenster über **CLI-Flag** `--doctor --strict-skips` (Default aus, Parser `scripts/sync.py:375-379`, Doku-Pflicht `check_sync_cli_docs`) statt Projekt-Config-Key | Kein Schema-Change, keine Migration; Deprecation-Notiz „next minor" (R1) |
| **ADR-6** | #1461 | Budgets werden gemessen neu gepinnt, nicht gekürzt | Ceilings wachsen; Delta-Liste im Re-Pin-Kommentar (AC-23) |
| **ADR-7** | #1461 | F7 nicht ausgelöst: `doctor-findings-v1` wird additiv und schema-stabil erweitert (AC-10/AC-12) | L bleibt L; kein vorgelagertes Systemdesign |
| **ADR-8** | #1461 | **Ein** PR mit **22** Dateien; Größenabweichung **zwei Dateien über** der L-Obergrenze **akzeptiert**, nicht umklassifiziert | Kohärente Funktion, 15 Pin-/Assertion-Dateien, kein Schema-Bruch; ein Rebaseline-Zyklus (R7) |

## Trace-Anker

`spec-id: SPEC-doctor-skip-visibility-manager-handover-2026-12-05`

Der Plan trägt als Trace-Verweis einen reinen Pfad:
`**Spec:** docs/specs/2026-12-05-doctor-skip-visibility-manager-handover-spec.md` (der Validator
prüft `(project_root / ref).exists()` in
`scripts/lib/consistency/spec_plan.py:409-431`, u. a. `:423`).
