# Approval-Delegation für Spec/Plan-Status (`spec-plan-workflow.approval`) — Spec

> Status: APPROVED (2026-12-09)
> **Revision:** 3 (2026-12-09) — zweite Fix-Runde nach Re-Review (Runde 2)
> **Issue:** #1337 (+ Issue-Kommentar 2026-11-23, Approve-Relay-Beobachtung)
> **spec-id:** SPEC-approval-delegation-2026-12-09
> **Basis:** Soll-Basis `origin/main` @ `9e3d41b6`. Verifiziert am Arbeitsbaum 2026-12-09
> (Branch `feat/orchestrator-model-routing` @ `f124ccdd`, nicht `main`) — Zeilennummern
> können auf `origin/main` abweichen.
> **Klassifikation:** L (~20 Dateien, L-Obergrenze) / **Architectural** (F7: öffentlicher
> Config-Contract, Schema betroffen, Sicherheits-/Convention-Grenze).
> **Batch:** Config & Prozess 2026-12-09.

## Revisions-Log

| Rev | Datum | Änderung |
|---|---|---|
| 1 | 2026-12-09 | Erstdraft (Review-Basis). |
| 2 | 2026-12-09 | Review #1337 eingearbeitet (5 major, 5 minor). Major: M1 Render-Identität — Delegationstext nur im `delegated`-Zweig; M2 Datumsvalidierung via `datetime.date.fromisoformat`; M3 Writer-Guard nutzt exakt das Validator-Prädikat und erzwingt Einzeiligkeit; M4 Approve-Akteure `concept-reviewer` und `validator` in IC-4; M5 Provenienz an die aktuelle APPROVED-Statuszeile gebunden, Writer-Cleanup bei Nicht-APPROVED, Datum gegen Statusdatum. Minor: m6 `--strict`-Exit-Code, m7 CLI-Exit 2 vs. Library-Refusal, m8 drei IC-2-Fehlermeldungen, m9 nur ein neuer Placeholder, m10 `null` fail-closed. |
| 3 | 2026-12-09 | Zweite Fix-Runde: IC-6-Regeln 3–5 gaten sich (max. ein Finding pro Dokument, AC-1337-11); `PROVENANCE_LINE_RE` mit `(?m)` und zeilenweisem Match-Scope; Check verlangt im delegated-Modus eine datierte APPROVED-Statuszeile; Writer-Cleanup und Check ignorieren Provenienz-Beispiele in Fenced-Code-Blöcken; AC-1337-4 nennt die erwarteten Substrings je Datei. |

## Problem / Ziel / Nicht-Ziele

### Problem (verifiziert am Arbeitsbaum `f124ccdd`)

`Status: APPROVED` ist heute faktisch user-gesetzt; Agenten sollen es nicht setzen.

- Master-Rule `rules/1-generic/spec-plan-workflow.md:19-20` („explizite Freigabe abwarten"),
  `:54-62` (Approval-Gate, Convention boundary), `:78` (Approval-Marker).
- Orchestrator-Template `agents/1-generic/orchestrator.md:31` (Phasen), `:53` („approve
  (Gate vor Implementierung)"), `:64` (Gate außerhalb der Pipeline).
- Approve-Stages: `config/role-defaults.yaml:2934-2938` (Agent `concept-reviewer`,
  `requires_approval: true`, Task-Text „explizite Nutzerfreigabe"); ebenso
  `:2763-2770` (feature-lifecycle, Agent `validator`).
- Planner-Precondition: `agents/1-generic/planner.md:28` (Plan nur gegen APPROVED-Spec).
- Specifier/Reviewer: `agents/1-generic/concept-specifier.md:68-69`,
  `agents/1-generic/concept-reviewer.md:106`, `:109-114`.
- **Drift gegenüber dem Issue-Body:** Der Issue beruft sich auf den Wortlaut „only the user
  approves"; wörtlich steht das nicht (mehr) im Repo. Die Substanz (Freigabe durch den
  Nutzer) ist belegt, z. B. `config/role-defaults.yaml:2936` und die Golden-Fixtures
  `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.claude.md:160`.
  Zusätzlich hat `concept-reviewer.md:53/113-114` heute schon die Rolle, nach `APPROVED`
  die Pipeline fortzusetzen.
- **Der Status ist bereits maschinell schreibbar:** `scripts/lib/plan_ledger.py:190-197`
  (`set_plan_status`) und der CLI-Handler `:222-275` erlauben
  `sync.py --update-plan-ledger <plan> --status "APPROVED ..."` (Argumente
  `scripts/sync.py:551-569`). Die Regel „nur der User approved" ist damit heute reine
  Konvention gegen akzidentellen Missbrauch, nicht gegen den dokumentierten Writer.
- **Der Writer ist heute nicht äquivalent zum Validator:** `_STATUS_LINE_RE`
  (`plan_ledger.py:37`) ersetzt den Status verbatim (`:154-167`), während `_APPROVED_RE`
  (`scripts/lib/consistency/spec_plan.py:100-102`) Bold und Zeilenposition akzeptiert.
  `--status "**APPROVED**"` oder ein eingebetteter Zeilenumbruch erzeugen so einen
  APPROVED-Marker, den der Guard nicht sieht.
- Der Validator prüft nur die **Anwesenheit** des Markers:
  `scripts/lib/consistency/spec_plan.py:98-102` (`_APPROVED_RE`), `:568-600`
  (`_check_approval_markers`, ERROR wenn Plan Tasks hat und Spec nicht APPROVED).
- Der Issue-Kommentar (2026-11-23) belegt: Auto-Mode-Classifier blockte zwei
  Approve-Relays (`Undermining Oversight`); ein direkter Dispatch Main Chat →
  `concept-specifier` ging durch. Das ist Harness-Verhalten außerhalb dieses Repos.

### Ziel

Ein per Projekt konfigurierbarer Modus, der die **Konvention** (Regeln/Templates/Writer)
steuert, mit dem heutigen Verhalten als Default:

- `user-only` (Default): Agenten setzen `APPROVED` nicht; der Default-Render bleibt
  byte-identisch zu heute.
- `delegated`: Ein Agent darf `APPROVED` setzen **nur** auf explizite Nutzeranweisung in
  der aktuellen Session und **muss** eine Provenienz-Zeile direkt unter der Statuszeile
  schreiben.

### Nicht-Ziele

1. Kein Versuch, den Claude-Code-Classifier zu umgehen oder abzuschalten (Issue-Grenze).
2. Kein Default `delegated`; kein Wechsel ohne expliziten Projekt-Config-Eintrag.
3. Keine Self-Approval: keine Freigabe aus einem Agenten-Report oder einer relayten
   Nachricht ohne Nutzerursprung. Auch eine Harness-Freigabe der Stage
   (`requires_approval: true`) ist keine Nutzeranweisung, den Dokument-Status zu setzen.
4. Keine Abschwächung des Gates für Projekte, die `user-only` behalten (byte-identische
   Render-Ausgabe).
5. Keine neuen Approve-Pfade (a)/(b)/(d) aus dem Issue-Kommentar (`/approve`-Command,
   Main-Chat-Direktpfad, Bash-lose Cleanups) — eigene Folge-Issues.
6. Keine Änderung der Stage-Semantik: Ausführung verlangt weiterhin `Status: APPROVED`
   im Dokument.

## Interface Contracts

### IC-1 Schema (`config/project-config.schema.json`)

Innerhalb des geschlossenen `spec-plan-workflow`-Objekts (`:2567-2725`,
`additionalProperties: false` `:2724`) als Geschwister von `recovery`/`ledger-drift`
(dort `:2708-2722`):

```json
"approval": {
  "type": "object",
  "description": "Who may set 'Status: APPROVED' on a spec/plan. Default user-only = today's behaviour. 'delegated' lets an agent set it only on an explicit user instruction in the current session and requires the provenance line 'approved-by: user-instruction <YYYY-MM-DD>' directly below the status.",
  "properties": {
    "mode": {
      "type": "string",
      "enum": ["user-only", "delegated"],
      "default": "user-only"
    }
  },
  "additionalProperties": false
}
```

Das Schema bleibt warn-only (jsonschema-Pfad); der Hard-Exit liegt in IC-2.

### IC-2 Hard-Validator (`scripts/lib/config.py`)

Neues Modul `scripts/lib/approval.py` (Single Source, siehe ADR-1):

```python
VALID_MODES = frozenset({"user-only", "delegated"})
DEFAULT_MODE = "user-only"

def resolve_approval_mode(block: dict | None) -> str:
    """Non-exiting read path for the `spec-plan-workflow` mapping.
    Returns 'delegated' only for exactly that value, otherwise 'user-only'
    (fail-closed against typos, None and wrong types)."""
```

In `config.py`:

```python
from .approval import VALID_MODES

def _validate_spec_plan_approval(config: dict, config_path: Path) -> None:
    """Hard-validate spec-plan-workflow.approval.
    Runs regardless of spec-plan-workflow.enabled (structure checks always run).
    Mirrors _validate_subagent_permissions (config.py:1483-1516): this is the
    ONLY hard-exit place; every read path uses resolve_approval_mode()."""
```

Aufruf in `_validate_config` direkt nach `_validate_subagent_permissions`
(`config.py:937`), vor `validate_test_environments` (`:938`). Regeln:

| Eingabe | Ausgabe | Exit |
|---|---|---|
| `approval` fehlt oder `approval: {}` | Default `user-only` | 0 |
| `approval: null` (oder Skalar/Liste) | `ERROR: <config_path>: 'spec-plan-workflow.approval' must be a mapping, got NoneType.` | 1 |
| unbekannter Sub-Key (z. B. `auto`) | `ERROR: <config_path>: unknown key 'spec-plan-workflow.approval.auto'. Allowed keys: ['mode'].` | 1 |
| `mode` vorhanden, aber nicht in `VALID_MODES` — inkl. `null`, `true`, `auto` | `ERROR: <config_path>: invalid spec-plan-workflow.approval.mode 'auto'. Valid values are: ['delegated', 'user-only'].` (`{mode!r}`) | 1 |

`mode: null` wird bewusst abgelehnt (nicht übersprungen wie `_validate_subagent_permissions`
bei `None`, `config.py:1508-1509`): sonst könnte `None` in den Render gelangen (m10).
Ein `null`-Wert ist ein Konfigurationsfehler, kein Default.

### IC-3 Template-Variablen (`scripts/lib/config.py:3298`, SPEC_PLAN-Block `:3320-3328`)

```python
approval_mode = resolve_approval_mode(sp_block)
variables["SPEC_PLAN_APPROVAL_DELEGATED"] = (
    "true" if approval_mode == "delegated" else "false"
)
```

Genau **ein** neuer Placeholder: `SPEC_PLAN_APPROVAL_DELEGATED` (m9; kein
`SPEC_PLAN_APPROVAL_MODE` ohne Konsumenten). Registrierung als Conditional
(`{{#if SPEC_PLAN_APPROVAL_DELEGATED}}`):

- `scripts/lib/variables.py:706` (Set ergänzen, neben `SPEC_PLAN_WORKFLOW_ENABLED`),
- `scripts/lib/standalone.py:131` `_CONDITIONAL_FALSE_FLAGS` (Eintrag `"false"` neben
  `SPEC_PLAN_WORKFLOW_ENABLED` `:173`),
- `scripts/lib/consistency/placeholders.py:119` (Whitelist neben den SPEC_PLAN-Einträgen).

### IC-4 Regel-/Template-Texte (Contract, nicht Prosa)

Alle Ergänzungen sind `{{#if SPEC_PLAN_APPROVAL_DELEGATED}} … {{/if}}` **ohne
`{{else}}`**, ohne Providernamen, ohne `if provider ==`. Der `user-only`-Zweig ist
überall **unverändert**: der Block wird im Default vollständig entfernt
(`strip_inactive_conditional_blocks`, `scripts/lib/rules.py:681`) → byte-identische
Render-Ausgabe, kein Golden-Churn (M1, siehe AC-1337-17).

| Datei:Stelle | user-only (Default) | delegated (Ergänzung) |
|---|---|---|
| `rules/1-generic/spec-plan-workflow.md:54-62` | unverändert | „Ist `approval.mode: delegated`, darf ein Agent `Status: APPROVED` nur auf explizite Nutzeranweisung in der aktuellen Session setzen und schreibt unmittelbar darunter `> approved-by: user-instruction <YYYY-MM-DD>` (Datum aus dem Status). Die Harness-Freigabe der Stage (`requires_approval`) ist keine solche Nutzeranweisung." |
| `rules/1-generic/spec-plan-workflow.md:78` | unverändert | „Bei Agenten-Setzung ist die Provenienz-Zeile Pflicht; ein Review-Verdict `APPROVED` ist kein Dokument-Status." |
| `agents/1-generic/orchestrator.md:53-64` | unverändert | „Delegierte Freigabe: nur mit wörtlicher Nutzeranweisung; die Stage-Freigabe genügt nicht; Provenienz-Zeile ist Pflicht." |
| `agents/1-generic/concept-specifier.md:68-69` | unverändert | „Bei `approval.mode: delegated` darfst du `Status: APPROVED` nur auf explizite Nutzeranweisung setzen und schreibst die Provenienz-Zeile." |
| `agents/1-generic/concept-reviewer.md:53,106,109-114` | unverändert | „Dein Review-Verdict (`APPROVED`) ist kein Dokument-Status. In der Approve-Stage setzt du `Status: APPROVED` nur auf explizite Nutzeranweisung und schreibst die Provenienz-Zeile." |
| `agents/1-generic/validator.md:82-88,116` | unverändert | „`VERDICT: APPROVED` ist kein Dokument-Status. In der Approve-Stage (`role-defaults.yaml:2763-2770`) setzt du `Status: APPROVED` nur auf explizite Nutzeranweisung und schreibst die Provenienz-Zeile." |
| `rules/1-generic/plan-ledger.md:36-41` | unverändert | „`--status APPROVED*` nur mit `--approved-by user-instruction` und datiertem Status; bei Nicht-APPROVED-Status entfernt der Writer die Provenienz-Zeile." |
| `agents/1-generic/planner.md:28` | unverändert | unverändert (Precondition bleibt) |

Begründung der zwei neuen Zeilen (M4): `concept-reviewer` (`role-defaults.yaml:2934-2938`)
und `validator` (`:2763-2770`) führen die Approve-Stages aus und können Dokumente direkt
editieren; der Writer-Guard (IC-5) deckt nur `--update-plan-ledger` ab. Die Konventionstexte
sind dort die einzige Kontrolle, deshalb tragen beide Templates die Regel explizit.

### IC-5 Writer-Guard (`scripts/lib/plan_ledger.py`)

Gemeinsames Prädikat in `scripts/lib/approval.py` (M3, ADR-1):

```python
# Exakt das Muster des Validators (heute spec_plan.py:100-102); wird dorthin
# als _APPROVED_RE importiert/aliasiert, damit beide Seiten nie divergieren.
APPROVED_STATUS_RE = re.compile(r"(?im)^[ \t]*>?[ \t]*\**Status:\**[ \t]*\**APPROVED\b")

def is_approved_status(status: str) -> bool:
    """True iff the line the writer would produce ('> Status: ' + status)
    matches APPROVED_STATUS_RE."""
    return bool(APPROVED_STATUS_RE.search("> Status: " + status))
```

Signaturen:

```python
def set_plan_status(
    plan_path: Path, status: str, *, dry_run: bool = False,
    approved_by: str | None = None, approval_mode: str = DEFAULT_MODE,
) -> LedgerWriteResult: ...

def update_plan_ledger(
    plan_path: Path, updates, status: str | None = None, *, dry_run: bool = False,
    approved_by: str | None = None, approval_mode: str = DEFAULT_MODE,
) -> LedgerWriteResult: ...
```

Semantik: Die Prüfung läuft **vor jeder Mutation** (also auch vor Checkbox-Updates).
Ein Refusal schreibt nichts: Datei unverändert, `ok=False`,
`reason="approval-refused: <detail>"`, `tasks_updated=()`, `checkboxes_toggled=0`,
`status=None`. Auswertungsreihenfolge: Einzeilen-Check → APPROVED-Erkennung →
Modus/Provenienz.

| # | Eingabe | `approval_mode` | Ergebnis |
|---|---|---|---|
| 1 | Status ohne Zeilenumbruch, nicht APPROVED, `approved_by=None` | beliebig | wie heute (Status/Checkboxen) |
| 2 | nicht APPROVED, `approved_by` gesetzt | beliebig | Refusal `approved-by requires an APPROVED status` |
| 3 | `status.splitlines() != [status]` (jeder Zeilenumbruch, auch trailing) | beliebig | Refusal `status must be a single line` |
| 4 | APPROVED (Validatorsicht), `approved_by=None` | `user-only` | Refusal `refusing to set an APPROVED status: approval is user-only (spec-plan-workflow.approval.mode)` |
| 5 | APPROVED, `approved_by=None` | `delegated` | Refusal `delegated approval requires --approved-by user-instruction` |
| 6 | APPROVED, `approved_by="user-instruction"` | `user-only` | Refusal wie #4 (keine Delegation konfiguriert) |
| 7 | APPROVED, `approved_by` anderer Wert | `delegated` | Refusal `approved-by must be exactly 'user-instruction'` |
| 8 | APPROVED, `approved_by="user-instruction"`, Status ohne gültiges ISO-Datum | `delegated` | Refusal `delegated approval requires a dated status 'APPROVED (<YYYY-MM-DD>)'` |
| 9 | APPROVED, datiert, `approved_by="user-instruction"` | `delegated` | schreibt Status **und** genau eine Zeile `> approved-by: user-instruction <Datum>` direkt darunter (Datum = Statusdatum) |
| 10 | Nicht-APPROVED-Status | beliebig | Status wird geschrieben, alle `approved-by`-Zeilen außerhalb von Fenced-Blöcken werden entfernt |
| 11 | `status=None` (nur Checkboxen) | beliebig | Header unverändert, keine Provenienz-Änderung |

Details:

- **APPROVED-Erkennung = Validatorsicht** (M3): `is_approved_status` probt die Zeile, die
  der Writer erzeugt. `**APPROVED**`, ` Approved ` und `APPROVED (Datum)` sind damit
  APPROVED; ein mehrzeiliger Status ist schon durch #3 ausgeschlossen.
- **Datum** (M5/ADR-2): `status_date(status)` liefert das erste gültige ISO-Datum der
  Statuszeile (`datetime.date.fromisoformat`), sonst `None`. Der Writer erfindet nie ein
  Datum und nutzt keine Uhr.
- **Provenienz-Schreiben** (M5): vor dem Einfügen werden alle Zeilen, die
  `PROVENANCE_LINE_RE` außerhalb von Fenced-Code-Blöcken matchen
  (`provenance_line_numbers`, IC-6), entfernt; dann wird genau eine Zeile direkt nach
  der geschriebenen Statuszeile eingefügt. Post-Condition: genau ein Match außerhalb
  von Fences, direkt darunter, Datum == Statusdatum. Ein zweiter Lauf mit gleichen
  Argumenten ändert die Datei nicht (idempotent).
- **Cleanup** (M5): bei #10 werden alle Provenienz-Zeilen außerhalb von
  Fenced-Code-Blöcken entfernt. Post-Condition: kein `approved-by`-Match außerhalb von
  Fences mehr. Beispielzeilen in Fenced-Blöcken (z. B. ein Plan, der diese Spec
  zitiert) bleiben unangetastet. Grenze: eine Inline-Beispielzeile außerhalb eines
  Fences, die selbst mit `approved-by:` beginnt, wird weiterhin entfernt (Convention
  boundary).

CLI (`scripts/sync.py:566-569`, neben `--status`): neues
`--approved-by` mit `choices=["user-instruction"]`, `default=None`, Help verweist auf
`approval.mode: delegated` und die datierte Statusform. Argparse-`choices` → Exit 2 bei
ungültigem Wert (m7).

Der Handler `handle_update_plan_ledger` (`plan_ledger.py:222-275`) liest
`approval_mode = resolve_approval_mode((ctx.config or {}).get("spec-plan-workflow"))`
(`ctx.config` gesetzt in `cli_commands.py:871`, Config geladen `:727`) und reicht
`approved_by`/`approval_mode` an `update_plan_ledger` durch. Der bestehende Exit-Code-Pfad
`:272` (`ok=False` → 1) bleibt; `:243-249` bleibt für fehlende Argumente.

**Grenze (ehrlich):** Das Flag ist vom Agenten setzbar. Der Guard verhindert den
*akzidentellen* Weg über den dokumentierten Writer, nicht eine direkte Edit-Aktion
(IC-4-Akteure) oder eine bewusste Fälschung. Das ist genau die Definition einer Convention
boundary (`rules/1-generic/branch-guard.md:5-8`, `spec-plan-workflow.md:56-57`).

### IC-6 Konsistenz-Check (`scripts/lib/consistency/spec_plan.py`)

In `scripts/lib/approval.py`:

```python
# (?m): '^' ankert pro Zeile. Konsumenten werten zeilenweise aus
# (text.splitlines()), nie den Gesamttext per search()/findall().
PROVENANCE_LINE_RE = re.compile(r"(?im)^[ \t]*>?[ \t]*\**approved-by:")
# PROVENANCE_RE wird ausschließlich per fullmatch auf EINE Zeile angewendet.
PROVENANCE_RE = re.compile(
    r"(?i)^[ \t]*>?[ \t]*\**approved-by:\**[ \t]*user-instruction[ \t]+"
    r"(\d{4}-\d{2}-\d{2})[ \t]*$"
)

def is_valid_iso_date(value: str) -> bool: ...   # date.fromisoformat, ValueError -> False
def status_date(status_line: str) -> str | None: ...
def provenance_line_numbers(text: str) -> list[int]:
    """0-based line indices matching PROVENANCE_LINE_RE, evaluated per line
    via text.splitlines(); lines inside fenced code blocks (a fence line's
    stripped form starts with ``` or ~~~) are excluded. Single source for
    the writer cleanup (IC-5) and the consistency check (rules 2-3)."""
```

In `spec_plan.py` (`_APPROVED_RE = APPROVED_STATUS_RE` als Alias, Kommentar `:98-99`
bleibt):

```python
def _check_approval_provenance(
    project_root: Path, docs: list[Path], texts: dict[Path, str],
    findings: list[Finding], approval_mode: str,
) -> None:
    """In 'delegated' mode only: every APPROVED spec/plan needs exactly one
    well-formed provenance line directly below its APPROVED status line, and
    no other 'approved-by' line anywhere outside fenced code blocks.
    Sev.WARNING, never ERROR.

    WARNING, not ERROR, because a direct user edit is legitimate and
    indistinguishable from an agent edit; the check audits the trail, it
    cannot prove who wrote the marker.
    """
```

Aufruf in `check_spec_plan_workflow` (`:162-218`) neben `_check_approval_markers`
(`:212`), mit `specs + plans` als `docs` und
`resolve_approval_mode(block)` (`block` aus `:191-193`, Config `:180-181`). Dank
#832-INV-1 ist `spec-plan-workflow.approval` nie overlay-änderbar, also Basisdatei ==
effektive Config (Invariante aus #832; im Arbeitsbaum nicht verifizierbar, da #832 nicht
umgesetzt ist).

Prüfvertrag pro Dokument (M2/M5):

1. Gate: nur `approval_mode == "delegated"`; sonst keine Findings.
2. `approved = APPROVED_STATUS_RE.search(text)`; `prov = provenance_line_numbers(text)`
   (zeilenweise, Fenced-Blöcke ausgenommen; `(?m)` macht `^` zeilenankerbasiert).
3. Erwartete Anzahl Provenienz-Zeilen: genau 1 wenn `approved`, sonst 0. Abweichung →
   WARNING `spec_plan_approval_provenance` („expected N, found M").
4. Nur wenn Regel 3 keinen WARNING erzeugte und `approved`: die erste nicht-leere Zeile
   **nach dem Zeilenende** der APPROVED-Statuszeile (nicht ab dem `APPROVED`-Token)
   muss `PROVENANCE_RE` per `fullmatch` erfüllen; sonst WARNING.
5. Nur wenn Regeln 3–4 keinen WARNING erzeugten und `approved`: das Provenienz-Datum
   muss ein echter Kalendertag sein (`is_valid_iso_date`), die APPROVED-Statuszeile
   muss selbst ein gültiges ISO-Datum tragen (`status_date(...) is not None`), und
   beide müssen identisch sein. Sonst WARNING.
6. Pro Dokument maximal ein Finding: Regeln laufen in der Reihenfolge 3 → 4 → 5, die
   erste fehlschlagende Regel gewinnt. Damit liefert eine APPROVED-Spec ohne
   Provenienz genau ein WARNING aus Regel 3 („expected 1, found 0"), Regel 4 meldet
   dann nicht zusätzlich (AC-1337-11).
7. Nie ERROR; der Exit-Code bleibt im Default-Modus 0. Unter `--strict` kann eine
   WARNING zu Exit 1 führen (`scripts/consistency-check.py:404-405`, m6).

### IC-7 Doku

- `rules/1-generic/spec-plan-workflow.md` (IC-4) enthält die kurze Grenze: Der
  Claude-Code-Classifier liegt außerhalb des Repos; `delegated` ändert nur die Konvention.
- `docs/providers/multi-provider.md` (Claude-Abschnitt): Nutzer-Freigabepfad
  (`/permissions` → „Recently blocked" → `r`) als Betriebshinweis.
- `docs/INDEX.md`: kein neuer Eintrag nötig, wenn nur bestehende Dateien geändert werden.

### IC-8 Tests / Fixture-Allowlist

- `tests/test_orchestrator_topology_docs.py:1163-1179`
  (`_AC26_ALLOWED_NEW_PROPERTY_PREFIXES`): Eintrag
  `"spec-plan-workflow.approval",  # #1337: approval delegation` ergänzen. Ohne ihn
  schlägt `test_schema_has_no_new_properties` (`:1343-1372`) fehl, weil das neue
  Schema-Property als AC-26-Drift gilt. Die Fixture
  `tests/fixtures/topology-golden/schema-property-paths.json` wird **nicht** rebaselined
  (sie ist an `_SCHEMA_BASELINE_COMMIT` gebunden).
- Bestehende Suiten erweitern, keine neuen Fixtures: `tests/test_plan_ledger_writer.py`
  (Writer-Refusals/Provenienz inkl. Fenced-Block-Cleanup),
  `tests/test_spec_plan_consistency.py` (Provenienz-Check inkl. Mehrzeilen-Dokument und
  Fenced-Block-Beispiel), `tests/test_spec_plan_config_schema.py` (Schema akzeptiert
  `approval`, analog zum bestehenden `recovery`/`ledger-drift`-Fall `:141-156`).

## Datenfluss

```
.meta-config/project.yaml
  spec-plan-workflow.approval.mode
    ──► _validate_spec_plan_approval (IC-2, Hard-Exit)
    ──► resolve_approval_mode (non-exiting, fail-closed → user-only)
          ├─► _build_dod_variables → SPEC_PLAN_APPROVAL_DELEGATED (IC-3)
          │     └─► Rule-/Template-Render (IC-4): delegated = Textblock, sonst gestrippt
          ├─► handle_update_plan_ledger → update_plan_ledger (IC-5)
          └─► check_spec_plan_workflow → _check_approval_provenance (IC-6)

Nutzeranweisung (Chat) ──► Approve-Stage-Agent (concept-reviewer | validator)
  ├─► delegated: direkter Dokument-Edit: Status + Provenienz-Zeile
  └─► optional Writer: --status "APPROVED (<Datum>)" --approved-by user-instruction

Validator liest Spec/Plan ──► Provenienz-Check (nur delegated, WARNING)
Writer-Refusal ──► ok=False ──► Handler Exit 1 (Datei unverändert)
```

## Acceptance Criteria

1. **AC-1337-1 (Default unverändert):** Given kein `approval`-Block, When Sync, Then ist
   `SPEC_PLAN_APPROVAL_DELEGATED == "false"` und die gerenderten Rules/Templates sind
   byte-identisch zu vorher (Slimming-/Topology-Goldens unverändert).
2. **AC-1337-2 (Enum-Validierung):** Given `approval: {mode: auto}`, When
   `sync.py --validate`, Then Exit 1 mit Meldung, die den Key und
   `['delegated', 'user-only']` nennt.
3. **AC-1337-3 (Unbekannter Sub-Key):** Given `approval: {auto: true}`, When
   `sync.py --validate`, Then Exit 1 aus `_validate_spec_plan_approval` mit Meldung, die
   `spec-plan-workflow.approval.auto` und `Allowed keys: ['mode']` nennt (nicht nur die
   warn-only Schema-Meldung aus `config.py:942-992`).
4. **AC-1337-4 (Delegated-Render, je Datei):** Given `approval.mode: delegated`, When
   Rule/Template rendern, Then `SPEC_PLAN_APPROVAL_DELEGATED == "true"` und jede Datei
   enthält die folgenden IC-4-Anker wörtlich (Substring-Assertion je Datei):
   `spec-plan-workflow.md` (Approval-Gate): „nur auf explizite Nutzeranweisung" und
   „approved-by: user-instruction"; `spec-plan-workflow.md` (Approval-Marker):
   „Provenienz-Zeile ist Pflicht" (dort bewusst ohne „nur auf explizite
   Nutzeranweisung"); `orchestrator.md`: „wörtlicher Nutzeranweisung" und
   „Provenienz-Zeile ist Pflicht"; `concept-specifier.md`: „nur auf explizite
   Nutzeranweisung" und „Provenienz-Zeile"; `concept-reviewer.md`: „nur auf explizite
   Nutzeranweisung" und „kein Dokument-Status"; `validator.md`: „nur auf explizite
   Nutzeranweisung" und „kein Dokument-Status"; `plan-ledger.md`:
   „--approved-by user-instruction"; `planner.md`: unverändert (kein Delegationstext,
   byte-identisch).
5. **AC-1337-5 (User-only-Render):** Given `approval.mode: user-only` (explizit oder
   fehlend), Then enthält der Render keinen Delegationstext und ist byte-identisch zu
   AC-1337-1.
6. **AC-1337-6 (Writer user-only):** Given `approval_mode="user-only"`, When
   `sync.py --update-plan-ledger p.md --status "APPROVED (2026-12-09)"`, Then Exit 1,
   Datei unverändert.
7. **AC-1337-7 (Writer delegated ohne Provenienz):** Given `delegated`, When
   `--status "APPROVED (2026-12-09)"` ohne `--approved-by`, Then Exit 1, Datei
   unverändert. Ebenso: `--approved-by user-instruction` ohne APPROVED-Status → Exit 1.
8. **AC-1337-8 (Writer delegated mit Provenienz):** Given `delegated` und
   `--status "APPROVED (2026-12-09)" --approved-by user-instruction`, Then enthält die
   Plan-Datei `Status: APPROVED (2026-12-09)` gefolgt von genau einer Zeile
   `> approved-by: user-instruction 2026-12-09`; ein zweiter Lauf erzeugt keine zweite
   Zeile und keine Dateiänderung.
9. **AC-1337-9 (Writer user-only mit Provenienz):** Given `user-only` und
   `--approved-by user-instruction`, Then Exit 1, Datei unverändert.
10. **AC-1337-10 (Ungültige Provenienz):** Given `--approved-by orchestrator`, Then
    argparse-Exit 2 (CLI, `choices`); Library-Aufruf: `ok=False` mit
    `approval-refused: approved-by must be exactly 'user-instruction'`, Handler Exit 1
    (m7).
11. **AC-1337-11 (Konsistenz-Warnung):** Given `delegated` und eine APPROVED-Spec ohne
    Provenienz, When `--validate`, Then genau ein WARNING `spec_plan_approval_provenance`,
    kein ERROR; Exit-Code 0 im Default-Modus (unter `--strict` kann er 1 sein,
    `consistency-check.py:404-405`).
12. **AC-1337-12 (Konsistenz user-only):** Given `user-only` und APPROVED ohne
    Provenienz, Then kein Finding.
13. **AC-1337-13 (Provenienz-Format und Datumsbindung):** Given `Status: APPROVED` mit
    direkt folgender Zeile `> approved-by: user-instruction 2026-13-99`, Then WARNING
    (kein gültiges Kalenderdatum); Given `Status: APPROVED` (ohne Datum) mit
    `> approved-by: user-instruction 2026-12-09`, Then WARNING (Statuszeile ohne
    ISO-Datum); Given `Status: APPROVED (2026-12-09)` mit
    `> approved-by: user-instruction 2026-12-09`, Then kein Finding.
14. **AC-1337-14 (Provider-agnostisch):** `grep -rn "provider ==" agents/1-generic
    rules/1-generic` liefert keinen neuen Treffer; kein Providername in den geänderten
    1-generic-Dateien.
15. **AC-1337-15 (Gate bleibt):** Given ein Plan mit Tasks und eine Spec ohne APPROVED,
    When `--validate`, Then unverändert ERROR `spec_plan_approval_marker`
    (`spec_plan.py:591-600`).
16. **AC-1337-16 (Kein Overlay-Bypass):** Given #832 ist umgesetzt und ein Overlay setzt
    `spec-plan-workflow.approval.mode: delegated`, Then Exit 1 durch das Overlay-Gate
    (Cross-Spec-Invariante).
17. **AC-1337-17 (Golden-/Fixture-Strategie):** Kein Default-Golden-Churn; das neue
    Schema-Property wird ausschließlich über die AC-26-Allowlist
    (`test_orchestrator_topology_docs.py:1163-1179`) erlaubt, nicht durch
    Fixture-Rebaseline. Jeder unerklärte Default-Render-Diff ist ein Fehler; ein
    Rebaseline braucht explizites Nutzer-OK (`scripts/lib/rebaseline.py`).
18. **AC-1337-18 (Mehrzeiliger Status):** Given `--status $'draft\n> Status: APPROVED'`,
    When Writer, Then Exit 1, Datei unverändert, kein APPROVED-Marker entsteht
    (`status.splitlines() != [status]`).
19. **AC-1337-19 (Writer-/Validator-Äquivalenz):** Given `user-only` und
    `--status "**APPROVED**"`, Then Exit 1 (Guard erkennt es wie `_APPROVED_RE`). Für
    jeden Status `s` mit `s.splitlines() == [s]` gilt
    `is_approved_status(s) == bool(_APPROVED_RE.search("> Status: " + s))` (Korpus-Test
    in `tests/test_plan_ledger_writer.py`).
20. **AC-1337-20 (Provenienz-Bindung):** Given `delegated`, `Status: APPROVED (2026-12-09)`
    und eine korrekt geformte, aber durch Leerzeile/Abschnitt getrennte Provenienz-Zeile,
    Then WARNING; direkt darunter → kein Finding. Eine alte Zeile weiter unten erfüllt den
    Check nicht (M5).
21. **AC-1337-21 (Provenienz-Cleanup):** Given ein Dokument mit Provenienz-Zeile, When
    der Writer einen Nicht-APPROVED-Status schreibt, Then existiert danach keine
    `approved-by`-Zeile; ein Checkbox-only-Update (`status=None`) lässt den Header
    unverändert. Given zusätzlich ein Fenced-Code-Block mit einer zitierten
    `approved-by:`-Beispielzeile, Then bleibt die Beispielzeile erhalten (nur die
    echte Provenienz außerhalb des Fences wird entfernt).
22. **AC-1337-22 (Config-None fail-closed):** Given `approval: {mode: null}`, Then Exit 1
    (IC-2); Given `approval: null`, Then Exit 1 (Mapping-Meldung); Given fehlend oder
    `{}`, Then Default `user-only` und `SPEC_PLAN_APPROVAL_DELEGATED == "false"` (m10).
23. **AC-1337-23 (Approve-Akteure):** Given `delegated`, When `concept-reviewer`- und
    `validator`-Template rendern, Then enthalten sie „Verdict ist kein Dokument-Status"
    und die Nutzeranweisungs-/Provenienzregel; Given `user-only`, Then byte-identisch zu
    vorher (M4).
24. **AC-1337-24 (Provenienz-Match-Scope):** Given `delegated` und ein mehrzeiliges
    Dokument, in dem die einzige Provenienz-Zeile nicht in Zeile 1 steht, Then findet
    `provenance_line_numbers` sie (Unit-Test in `tests/test_spec_plan_consistency.py`);
    kein falsches „expected 1, found 0".

## Offene Fragen + Risiken

| # | Frage | Default bis zur Entscheidung |
|---|---|---|
| OQ-1 | Key-Form `approval: {mode}` vs. flach `approval-mode`? | **Nested** `approval.mode` (erweiterbar, Issue-Vorschlag). |
| OQ-2 | Provenienz auch in Specs (nicht nur Plänen)? | **Ja**, gleiche Zeilenform direkt unter `Status`; Check prüft Specs + Pläne. |
| OQ-3 | Soll der Konsistenz-Check ERROR statt WARNING sein? | **WARNING** (direkte User-Edits sind nicht unterscheidbar). |
| OQ-4 | Sollen (a)/(b)/(d) aus dem Issue-Kommentar in diesen Slice? | **Nein**, Folge-Issues; hier nur Config + Konvention + Writer-Guard. |
| OQ-5 | Braucht `user-only` einen zusätzlichen Schutz gegen direkte Edits? | **Nein**; Convention boundary, nicht Security boundary (Issue-Grenze, `spec-plan-workflow.md:56-57`). |
| OQ-6 | Wird `--approved-by` im Plan-Ledger-Format dokumentiert? | **Ja**, `rules/1-generic/plan-ledger.md` und `--update-plan-ledger`-Help (`sync.py:566-569`). |
| OQ-7 | Datierten Status im delegated-Modus verlangen? | **Ja** (ADR-2): deterministisch, kein erfundenes Datum; Format ist die dokumentierte Form `APPROVED (Datum)`. |

| # | Risiko | Gegenmaßnahme |
|---|---|---|
| R-1 | Delegation wird zum Default gekippt (z. B. per lokalem Overlay oder Preset). | Schema-Default `user-only`; kein Preset setzt den Key; #832 sperrt `spec-plan-workflow.approval`; AC-1337-16. |
| R-2 | Provenienz wird gefälscht (Agent schreibt die Zeile selbst) oder ein Approve-Akteur editiert direkt. | Sie ist Audit-Trail, kein Beweis; der Check (IC-6) warnt nur, der Writer-Guard deckt nur `--update-plan-ledger`. Konventionstexte in beiden Akteuren (IC-4). Direkte Edits bleiben möglich (Convention boundary). |
| R-3 | Claude-Code-Classifier blockt weiterhin trotz `delegated`. | Im Issue und in der Rule dokumentierte Grenze; Doku des `/permissions`-Pfads (IC-7). |
| R-4 | Golden-/Pin-Churn durch neue Variable in vielen Templates. | Text nur im delegated-Zweig (`{{#if}}` ohne else) → Default byte-identisch; Schema-Pfad über Allowlist (IC-8). |
| R-5 | `concept-reviewer` setzt `APPROVED` als Review-Verdikt mit Status-Marker? | Review-Verdikt (APPROVED/CHANGES_REQUESTED) ≠ Dokument-Status; IC-4 trennt beides, der Check warnt bei fehlender Provenienz. |
| R-6 | Validator-Loader liest Basis, Sync liest effektiv. | #832-INV-1: `spec-plan-workflow.approval` ist vom Overlay ausgeschlossen. |
| R-7 | Bold-Statuszeile (`**Status:** APPROVED`) wird vom Writer nicht aktualisiert → zwei Marker. | Bestehende Writer-Grenze (`_STATUS_LINE_RE`, `plan_ledger.py:37`); der Guard bleibt fail-closed, der Check warnt, Bereinigung manuell. |
| R-8 | Datums-Akzeptanz variiert mit der Python-Version. | Nur exakt `\d{4}-\d{2}-\d{2}` wird an `date.fromisoformat` übergeben; Muster ist bereits im Repo (`doctor_registry.py:365`). |

### ADR (Kurzform)

| ADR | Kontext | Entscheidung | Konsequenz |
|---|---|---|---|
| ADR-1 | Drei Konsumenten brauchen dasselbe APPROVED-Prädikat | Neues Modul `scripts/lib/approval.py` als Single Source (Regex, Mode-Resolver, Datums-Helper) | Kein Duplikat, Äquivalenz per Konstruktion; ein neues Modul |
| ADR-2 | Der Writer braucht ein Datum für die Provenienz | Datum ausschließlich aus dem Status; delegated + `--approved-by` verlangt datierten Status | Deterministisch, keine Uhr-Abhängigkeit; Nutzer schreibt das Datum in den Status |
| ADR-3 | Der Check kann nicht beweisen, wer schrieb | Provenienz nur direkt unter der APPROVED-Zeile, WARNING-only | Legitime direkte User-Edits werden nicht bestraft; stale Zeilen werden erkannt |
| ADR-4 | Der Default-Render darf sich nicht ändern | Delegationstext nur im delegated-Zweig, `{{#if}}` ohne else | Byte-identischer Default, kein Golden-Churn; Schema-Pfad-Fixture braucht Allowlist |

## Trace-Anker

spec-id: SPEC-approval-delegation-2026-12-09
