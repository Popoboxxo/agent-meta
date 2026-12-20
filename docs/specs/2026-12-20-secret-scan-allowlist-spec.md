# Konfigurierbare Secret-Scan-Allowlists (`security.secret-scan-allow`) — Spec

> Status: APPROVED (2026-12-20, user decision)
> `spec-id: SPEC-secret-scan-allowlist`
> Datum: 2026-12-20 · Rev. 1 (Ersterstellung; alle `datei:zeile`-Anker im Worktree
> `feat/secret-scan-allow`, Basis `28ccbbfe`).
> **Entscheidungsquelle:** Nutzerfreigabe 2026-12-20 (Konfigurationsform, Pragma-Idee,
> keine Default-Ausnahmen, Zähl-/Log-Pflicht, Validierungsumfang). Die Pragma-Feinheiten
> (D3) hat der Planner nach der STOP-Bedingung „restriktivste explizite Deutung" festgelegt.
> **Klasse:** **M** — 1 neues Stdlib-Modul, 2 geänderte Module, 4 Testmodule, Doku/CHANGELOG.
> **Rev. 2 (2026-12-20, Review-Auflagen F-01/F-02/F-03):** Drei Sicherheits-/Robustheits-
> Auflagen aus dem Security-Review sind eingearbeitet und schärfen drei Details:
> **F-01** Inline-Pragmas wirken nur in Pfaden, die mindestens ein `paths`-Glob deckt
> (`pragmas_in_scope`); sie können den deklarierten Bereich nie erweitern. **F-02** Das
> Datei-Pragma wird aus dem **gestagten** Blob gelesen (`git show :<pfad>`), nicht aus dem
> Arbeitsbaum; jeder Lesefehler bedeutet „kein Pragma". **F-03** Das Glob-Matching ist
> memoisierte dynamische Programmierung (`**`-Kollaps, linear in Segmente × Pfadtiefe) statt
> exponentieller Rekursion. Folgen: die Zähl-Reihenfolge ist `file-pragma → line-pragma →
> path → pattern` (Exit-Code-Semantik unverändert), IC-2 exportiert zusätzlich
> `pragmas_in_scope(rel_path, rules) -> bool` und `file_pragma_in_head(text) -> bool`, und
> AC-5/AC-6 gelten innerhalb des deklarierten Bereichs.
> **Vorgänger:** `docs/specs/2026-12-07-secret-scan-modes-spec.md` (Modi `commit|manual|off`,
> Issue #1482) und `docs/specs/2026-10-11-context-profiles-spec.md` (Credential-Erkennung).
> **Diese Spec enthält keinen Produktivcode** — nur Signaturen, Kontrakte, Regeln, ACs.

## Problem

Der Scanner (`scripts/lib/secrets.py::scan_for_secrets`, `:82`) ist heute auf zwei Wegen
konservativ **und** zugleich unkorrigierbar:

1. **Unterdrückung nur global und unsichtbar.** Die einzige Milderung ist `_SAFE_PATTERNS`
   (`scripts/lib/secrets.py:38-48`) — eine Framework-Konstante. Ein Projekt, dessen
   Fixtures oder Beispiel-Konfigurationen absichtlich token-förmige Werte enthalten, kann
   nur `auto_commit.secret_scan_mode: off` wählen (verliert damit den Scan vollständig,
   `scripts/lib/secret_scan.py:37`) oder `git commit --no-verify` benutzen
   (`scripts/lib/secret_scan.py:25-27`, dokumentierte Convention-Grenze).
2. **Kein Projekt-Kanal für Ausnahmen.** `security.secret-patterns` erweitert nur die
   Erkennung (`_load_project_patterns`, `scripts/lib/secrets.py:58`), nie die Unterdrückung.
   Für `--scan-staged` (`scripts/lib/cli_commands.py:615`,
   `handle_scan_staged`) ist der einzige Hebel heute „Scan aus".

**Folge.** Projekte mit legitimen synthetischen Werten (Test-Fixtures, Demo-Konfigurationen,
Doku-Beispiele) stehen vor der Wahl „falsch-positiver Block bei jedem Commit" oder „Gate
abschalten". Beides ist schlechter als eine **enge, deklarierte, gezählte** Ausnahme.

**Warum jetzt.** Der Hook ist seit #1482 im Repo aktiv
(`.meta-config/project.yaml:363`, `auto_commit.secret_scan_mode: commit`). Jede künftige
Doku- oder Fixture-Änderung mit token-förmigem Beispiel trifft das Gate ohne Ausweg.

## Ziel

1. **Z1 — Deklarierte Pfad-Ausnahmen:** `security.secret-scan-allow.paths` (Glob-Liste,
   projektrelativ) unterdrückt Funde in genau diesen Pfaden.
2. **Z2 — Deklarierte Wert-Ausnahmen:** `security.secret-scan-allow.patterns`
   (Regex-Allowlist) unterdrückt Funde, deren **Trefferwert** vollständig matcht — und nur
   innerhalb der dort zusätzlich **Pflicht**-`paths` des Eintrags.
3. **Z3 — Inline-Pragma:** `# secret-scan: allow` (zeilenweit) und
   `# secret-scan: allow-file` (dateiweit, nur im Dateikopf) — restriktivste Deutung, D3.
4. **Z4 — Sichtbarkeit statt Stille:** jeder unterdrückte Fund wird **gezählt** und als
   INFO-Zeile protokolliert; Unterdrückung blockiert nie, verändert aber auch nie den
   Exit-Code nach oben.
5. **Z5 — Fail-closed:** fehlende, unlesbare oder ungültige Allowlist-Konfiguration
   unterdrückt **nichts** (Scan verhält sich wie heute), statt zu crashen oder still zu
   überspringen.
6. **Z6 — Prüfbarkeit:** `--validate` prüft Typen, Glob-Form, `**`-Missbrauch, Regex-
   Kompilierbarkeit, Wertnähe der Regexe, Pflicht-`reason`, unbekannte Keys und
   Selbstschutz-Probes als **ERROR** (Exit ≠ 0).
7. **Z7 — Keine Default-Ausnahmen:** kein eingebauter Tests-/Docs-Bypass, kein
   `**`-Alles-Erlauben, kein globaler Regex ohne Pfadbindung. `_SAFE_PATTERNS` bleibt
   unverändert.

## Nicht-Ziele

- **N1 — Keine Implementierung.** Diese Spec enthält Signaturen/Kontrakte/Regeln, keinen
  Produktivcode.
- **N2 — Keine Änderung an `_SAFE_PATTERNS`** (`scripts/lib/secrets.py:38-48`) und keine
  Änderung der Detektionsmuster `_SECRET_PATTERNS` (`:15-35`).
- **N3 — Keine Änderung am Hook-Vertrag** aus #1482 (`HOOK_MARKER`,
  `install_commit_hook`, `scripts/lib/secret_scan.py:43,312`). Der Hook ruft weiterhin
  unverändert `python3 scripts/sync.py --scan-staged`.
- **N4 — Keine Stale-Erkennung:** ein Pfad-Muster, das aktuell auf keine Datei matcht, wird
  nicht gemeldet (kostet einen Repo-Scan; widerspricht dem Fail-closed-Anspruch nicht).
- **N5 — Keine Pro-Pattern-Ausnahme ohne Pfad:** ein Regex-Eintrag ohne `paths` ist ein
  **Fehler**, keine globale Ausnahme.
- **N6 — Keine Schema-Aufnahme in `config/project-config.schema.json`.** Bewusste
  Entscheidung **D1**: `security` ist heute kein Schema-Property (Wurzel erlaubt unbekannte
  Keys, `config/project-config.schema.json:4097`; `security.secret-patterns` ist ebenfalls
  nur Code-gelesen, `scripts/lib/secrets.py:58-79`). Ein Schema-Eintrag würde den
  Topologie-Gate-Golden (`tests/test_orchestrator_topology_docs.py:1476`,
  `tests/fixtures/topology-golden/schema-property-paths.json`) und die AC-26-Allowlist
  (`tests/test_orchestrator_topology_docs.py:1193`) berühren — Scope ohne Sicherheitsgewinn.
- **N7 — Keine Auswertung von `project.yaml.local`.** Bewusste Entscheidung **D4**: die
  Allowlist wird ausschließlich aus der Basis-`.meta-config/project.yaml` gelesen; ein
  Overlay kann sie weder erweitern (kein ungeprüftes Widening) noch einschränken.
- **N8 — Keine Änderung an `scan_for_secrets`-Semantik** für bestehende Aufrufer
  (`scripts/lib/io.py:745`, `scripts/lib/meta_optimizer.py:443`,
  `scripts/lib/mcp_provider_config.py:860`).

## Config-Schema (exakt)

Ort: `.meta-config/project.yaml`, Wurzelblock `security`, Unterschlüssel
`secret-scan-allow` (Bindestrich-Schreibweise, konsistent zu `secret-patterns` und
`allow-committed-secrets`).

```yaml
security:
  secret-scan-allow:
    paths:                      # optional, Liste von Glob-Strings (POSIX, projektrelativ)
      - "tests/fixtures/**/*.yaml"
      - "docs/guides/examples/*.md"
    patterns:                   # optional, Liste von Einträgen; jeder Eintrag ist Pflicht-gebunden
      - regex: "^sk-test-[0-9a-f]{8}$"   # Pflicht: voller Trefferwert (fullmatch)
        paths:                           # Pflicht: nicht-leer, Glob-Semantik wie oben
          - "tests/fixtures/**"
        reason: "synthetischer Fixture-Token, kein echtes Credential"   # Pflicht
      - regex: "^gh[pousr]_0{36}$"
        paths:
          - "docs/guides/examples/*.md"
        reason: "Nullen-Platzhalter in der Doku"
```

Feldregeln:

| Feld | Typ | Pflicht | Regel |
|---|---|---|---|
| `security` | Mapping | nein | vorhanden, aber kein Mapping ⇒ ERROR (V1) |
| `secret-scan-allow` | Mapping | nein | vorhanden, aber kein Mapping ⇒ ERROR (V2); nur die Keys `paths`, `patterns` |
| `paths` | Liste von Strings | nein | jedes Element nach Glob-Regel (V3) |
| `patterns` | Liste von Mappings | nein | jeder Eintrag: genau `regex`, `paths`, `reason` (V4) |
| `patterns[].regex` | String | ja | kompiliert, `fullmatch("")` matcht nicht, ≥1 Literalzeichen |
| `patterns[].paths` | Liste von Strings | ja | nicht leer, Glob-Regel (V3) |
| `patterns[].reason` | String | ja | nach `strip()` nicht leer |

Leerer Block (`secret-scan-allow: {}`) oder beide Listen leer ⇒ WARNING (V6), kein Fehler.

## Interface Contracts

### IC-1 — Treffer-API (`scripts/lib/secrets.py`)

```python
class SecretMatch(NamedTuple):
    label: str          # z. B. "AWS access key ID" (bestehende Labels)
    value: str          # match.group(0)
    start: int          # Offset im gescannten Text
    end: int            # Offset im gescannten Text (exklusiv)

def find_secret_matches(content: str, config: dict | None = None) -> list[SecretMatch]
def scan_for_secrets(content: str, config: dict | None = None) -> list[str]   # unverändert
```

- `find_secret_matches` liefert **alle** unsicheren Treffer, gefiltert durch `_is_safe(value)`
  (`scripts/lib/secrets.py:51`). Die Reihenfolge ist **muster-major**: erst alle Treffer von
  `_SECRET_PATTERNS[0]`, dann `[1]`, danach die `security.secret-patterns`-Einträge in
  Config-Reihenfolge. Dadurch entspricht die deduplizierte Label-Reihenfolge exakt der
  heutigen Ausgabe.
- `scan_for_secrets` wird zum Wrapper: erster Treffer je Muster, Reihenfolge und Labels
  identisch zu heute (N8). Es gibt genau **eine** Implementierung der Muster-Iteration.
- `_SAFE_PATTERNS` und `_SECRET_PATTERNS` bleiben byte-gleich.

### IC-2 — Allowlist-Modul (`scripts/lib/secret_scan_allow.py`, neu)

```python
ALLOW_KEY: tuple[str, str] = ("security", "secret-scan-allow")
PRAGMA_LINE = "secret-scan: allow"
PRAGMA_FILE = "secret-scan: allow-file"
PROTECTED_PATHS: tuple[str, ...] = (
    ".meta-config/project.yaml",
    ".meta-config/project.yaml.local",
    "scripts/lib/secrets.py",
    "scripts/lib/secret_scan.py",
    "scripts/lib/secret_scan_allow.py",
)

def load_allow_config(project_root: Path | None) -> dict
def normalize_allow_config(config: dict | None) -> AllowRules
def allow_config_violations(config: dict | None) -> list[str]
def allow_config_warnings(config: dict | None) -> list[str]
def path_allowed(rel_path: str, rules: AllowRules) -> str | None
def value_allowed(rel_path: str, value: str, rules: AllowRules) -> str | None
def line_pragma_allows(added_line: str, match_end: int) -> bool
def file_pragma_allows(project_root: Path | None, rel_path: str) -> bool
# Rev. 2 (F-01/F-02): Pragma-Scope und reiner Kopf-Parser
def pragmas_in_scope(rel_path: str, rules: AllowRules) -> bool
def file_pragma_in_head(text: str) -> bool
```

- `load_allow_config` liest `<git-toplevel>/.meta-config/project.yaml` über
  `lib.io.load_yaml_file(..., on_error="default", default={})` (kein `load_config`, kein
  `sys.exit`, kein Logging). Nicht lesbar/nicht vorhanden ⇒ `{}` (fail-closed).
- `AllowRules` ist ein unveränderliches Datenobjekt (Path-Muster + validierte
  Pattern-Einträge) und enthält **nur** Einträge, die die Validierung passiert haben.
  `normalize_allow_config` gibt **leere** Regeln zurück, sobald `allow_config_violations`
  für dieselbe Config nicht leer ist (V5: kein Teil-Erfolg).
- `path_allowed`/`value_allowed` geben den Anwendungsgrund zurück (`"path"` bzw.
  `"pattern"`) oder `None`.
- `load_allow_config` und `file_pragma_allows` machen Datei-I/O (letzteres liest den gestagten
  Blob, Rev. 2/F-02); alle übrigen Funktionen sind rein. Keine Funktion wirft; ohne
  Projekt-Checkout entfällt die Datei-Pragma-Prüfung (`project_root=None` ⇒ `False`).

### IC-3 — Scan-Verdrahtung (`scripts/lib/cli_commands.py::handle_scan_staged`)

- Signatur und Exit-Codes bleiben: `handle_scan_staged() -> int`, `0` = sauber,
  `1` = mindestens ein blockierender Fund.
- Je `(rel_path, new_lineno, added)` werden `find_secret_matches(added)` ausgewertet.
  Unterdrückung in dieser Reihenfolge (erster Treffer gewinnt, nur für die Zählung):
  `file-pragma` → `line-pragma` → `path` → `pattern` (Rev. 2; die Pragma-Formen zuerst, damit
  ein im deklarierten Bereich zusätzlich dokumentierter Treffer als Pragma zählt). Beide
  Pragma-Prüfungen sind an `pragmas_in_scope(rel_path, rules)` gebunden (Rev. 2, F-01).
- Blockierend ist ein Fund, für den keine Regel greift. Anzeige bleibt
  `"{rel_path}:{new_lineno}: {labels}"` mit **deduplizierten** Labels je Zeile; die
  Label-Reihenfolge folgt `find_secret_matches` und ist damit identisch zu heute (IC-1).
- Nach dem Lauf genau **eine** INFO-Zeile, nur wenn `suppressed > 0`:
  `secret-scan: {n} finding(s) suppressed by security.secret-scan-allow (path={a}, pattern={b}, pragma={c})`.
  Es werden **nie** Trefferwerte und **nie** Dateiinhalte ausgegeben.
- Ohne Allowlist-Konfiguration ist der Output byte-gleich zu heute (N8).

### IC-4 — Validierungs-Verdrahtung (`_handle_validate`)

- Neuer Block direkt nach dem `secret_scan`-Block (`scripts/lib/cli_commands.py:2260`):
  jede `allow_config_violations`-Zeile ⇒ `_audit_error("security", ...)` und
  `consistency_errors += 1`; jede `allow_config_warnings`-Zeile ⇒
  `log.warning("config-audit [WARN] security: ...")`.
- Kein Block, keine Ausgabe (kein Rauschen für Projekte ohne Allowlist).
- Keine harte Prüfung in `load_config`: ein ungültiger Allowlist-Block darf einen normalen
  Sync nicht abbrechen (er unterdrückt dort ohnehin nichts, Z5).

## Verhalten (Semantik)

### Glob-Regel (Pfad-Muster)

- Pfade sind **projektrelative POSIX-Pfade** ohne führenden `/`; verglichen wird der Pfad
  aus dem Diff (`+++ b/<path>`), nie ein absoluter Pfad.
- Segmentschnitt: das Muster wird an `/` geteilt; `**` ist **nur als vollständiges Segment**
  zulässig und matcht null oder mehr Segmente; innerhalb eines Segments gilt
  `fnmatch.fnmatchcase` (`*`, `?`, `[abc]`) und matcht **kein** `/`.
- Case-sensitiv (POSIX), keine Backslashes, kein `..`-Segment, kein `:`.

### Wert-Regel (Regex)

- Der Vergleich läuft gegen den **Trefferwert** (`SecretMatch.value`) mit
  `re.fullmatch`, nie gegen die Zeile und nie gegen die Datei.
- Ein Eintrag gilt nur für Pfade seiner eigenen `paths`-Liste.
- Kein `re.IGNORECASE`-Default; Flags müssen im Muster stehen.

### Pragma (Entscheidung D3, restriktivste Deutung)

| Form | Ort | Wirkung |
|---|---|---|
| `# secret-scan: allow` | **trailing** Kommentar auf genau der Zeile des Funds | unterdrückt alle Funde dieser Zeile |
| `# secret-scan: allow-file` | Zeile 1, oder Zeile 2 wenn Zeile 1 mit `#!` beginnt | unterdrückt alle Funde der Datei |

- Beide Token sind **case-sensitiv** und werden nur erkannt, wenn `#` am Zeilenanfang
  (nur Whitespace davor) oder nach Whitespace steht; nach dem Token ist freier Text
  erlaubt und wird ignoriert.
- Ein **alleinstehendes** `# secret-scan: allow` (eigene Zeile, nicht trailing) unterdrückt
  **nichts**. Es gibt keine „nächste Zeile"-Wirkung. Mechanisch: `line_pragma_allows` liefert
  nur `True`, wenn der Pragma-Text **hinter** dem Trefferende beginnt (`pragma_start > match_end`).
- Ein `# secret-scan: allow-file` außerhalb von Zeile 1/2 unterdrückt **nichts**.
- Zeilen-Pragmas werden aus der **gestagten** Zeile gelesen: ein Pragma, das nicht Teil des
  gestagten Diffs ist, wirkt nicht (fail-closed). Beide Pragma-Formen wirken ausschließlich in
  Pfaden, die ein `paths`-Glob deckt (Rev. 2, F-01). Das Datei-Pragma wird aus dem gestagten
  Blob gelesen (`git show :<pfad>`, Rev. 2, F-02); unlesbar ⇒ keine Wirkung.
- Erkennung ist **textuell**, nicht sprachbewusst: ein Token in einem String-Literal wirkt
  wie ein Kommentar (dokumentiertes Restrisiko R2). JSON kennt keine Kommentare — dort ist
  die Pfad-Allowlist der einzige Weg.

### Zählung

- `suppressed` zählt **Treffer**, nicht Zeilen: zwei Treffer eines Musters in einer Zeile
  ergeben `2`.
- Unterdrückte Treffer beeinflussen den Exit-Code nicht; ein Lauf mit ausschließlich
  unterdrückten Treffern endet mit `0` und der bestehenden Erfolgszeile.

## Validierungsregeln (`--validate`)

| ID | Regel | Severity |
|---|---|---|
| V1 | `security` vorhanden, aber kein Mapping | ERROR |
| V2 | `secret-scan-allow` vorhanden, aber kein Mapping; unbekannter Key im Block | ERROR |
| V3 | `paths`-Element: kein String, leer, absolut, `..`, `\`, `:`, Whitespace, `**` in einem Teilsegment, kein Literalzeichen (`**`, `*`, `**/**`) | ERROR |
| V3b | ein `paths`-Muster matcht einen Eintrag aus `PROTECTED_PATHS` (Selbstschutz) | ERROR |
| V4 | `patterns`-Eintrag: kein Mapping, unbekannter Key, `regex` fehlt/kein String/leer, `re.error`, `fullmatch("")` matcht, kein Literalzeichen, `paths` fehlt/leer/ungültig, `reason` fehlt/leer | ERROR |
| V5 | blockierender Fehler in einem Eintrag ⇒ der **ganze** Block ist ungültig (kein Teil-Erfolg, fail-closed) | ERROR |
| V6 | `secret-scan-allow` vorhanden, aber ohne wirksame Einträge | WARNING |
| V7 | Allowlist konfiguriert, `auto_commit.secret_scan_mode: off` (Allowlist wirkungslos für den Auto-Pfad) | WARNING |

`--validate` gibt bei ERROR mindestens eine Zeile mit dem Pfadpräfix
`security.secret-scan-allow.` aus und endet mit Exit ≠ 0 (bestehender `_audit_error`-Pfad).

## Sicherheits-Constraints

- **S1 — Convention, nicht Security Boundary.** Die Allowlist ist so umgehbar wie der Hook
  (`git commit --no-verify`, `AGENT_META_SECRET_SCAN_SKIP=1`,
  `scripts/lib/secret_scan.py:25-27,288`). Sie ist eine Governance-/Rauschbremse, keine
  Zugriffskontrolle.
- **S2 — Keine Default-Ausnahme.** Kein eingebauter Tests-/Docs-/Fixture-Bypass; jede
  Ausnahme steht explizit in der Projekt-Config (Z7).
- **S3 — Kein Alles-Erlauben.** `**` nur als ganzes Segment; ein Muster ohne Literalzeichen
  ist ungültig; ein Muster, das `PROTECTED_PATHS` matcht, ist ungültig (Scanner-Quellen und
  die Config selbst sind nicht ausnehmbar).
- **S4 — Kein globaler Regex.** Jeder Regex-Eintrag braucht eigene `paths` (N5) und einen
  `reason` (Audit-Spur).
- **S5 — Sichtbarkeit.** Unterdrückung ist immer gezählt und als INFO-Zeile sichtbar; sie
  ist nie still (Z4).
- **S6 — Fail-closed.** Unlesbare/ungültige Config ⇒ keine Unterdrückung; unbekannte
  Praktiken (Pragma an falscher Stelle, Datei unlesbar) ⇒ keine Unterdrückung (Z5, R1).
- **S7 — Keine Geheimnis-Leaks im Log.** Ausgaben nennen Zähler und Regelart, nie
  Trefferwerte oder Dateiinhalte (IC-3).
- **S8 — Detektion unverändert.** `_SAFE_PATTERNS`/`_SECRET_PATTERNS` byte-gleich (N2);
  die Allowlist greift **nach** `_is_safe`.

## Datenfluss

```
git commit
  └─ .git/hooks/pre-commit            (managed, #1482)
       └─ python3 scripts/sync.py --scan-staged
            └─ cli_commands.handle_scan_staged()
                 1. git diff --cached -U0 --diff-filter=ACMR      → (path, lineno, added_line)
                 2. project_root = git rev-parse --show-toplevel   → secret_scan_allow.load_allow_config()
                 3. rules = normalize_allow_config(config)         → leer bei Fehler (fail-closed)
                 4. je Zeile: find_secret_matches(added_line)
                       ├─ pragmas_in_scope(path)?               → sonst keine Pragma-Wirkung
                       ├─ file_pragma_allows(root, path)        → suppressed(pragma) [Index-Blob]
                       ├─ line_pragma_allows(added_line, end)   → suppressed(pragma)
                       ├─ path_allowed(path)                    → suppressed(path)
                       ├─ value_allowed(path, match.value)      → suppressed(pattern)
                       └─ sonst                                 → blocking finding
                 5. Ausgabe: blockierende Funde + eine INFO-Zählerzeile
                 6. Exit: 0 (nichts blockierend) | 1 (mindestens ein blockierender Fund)
```

`--validate` nutzt dieselbe Normalisierung (`normalize_allow_config`), aber ausschließlich
`allow_config_violations`/`allow_config_warnings` — kein Scan, kein Schreiben.

## Acceptance Criteria

- **AC-1** Ohne `security.secret-scan-allow` ist der Output von `--scan-staged` und der
  Exit-Code byte-/wertgleich zu `28ccbbfe` (Regressionstest mit Fixture-Repo).
- **AC-2** Ein Fund in einem von `paths` gematchten Pfad blockiert nicht; Exit `0`, wenn
  kein weiterer Fund vorliegt; Zählerzeile nennt `path=1`.
- **AC-3** Ein Fund außerhalb der gematchten Pfade blockiert weiterhin (Exit `1`), auch wenn
  `patterns` denselben Wert erlauben würde (Pfadbindung ist bindend).
- **AC-4** Ein `patterns`-Eintrag unterdrückt nur bei `fullmatch` des Trefferwerts; ein
  Präfix-/Teiltreffer unterdrückt nicht.
- **AC-5** Trailing `# secret-scan: allow` auf der Fundzeile unterdrückt diese Zeile; das
  gleiche Pragma als alleinstehende Zeile unterdrückt nichts.
- **AC-6** `# secret-scan: allow-file` in Zeile 1 (bzw. Zeile 2 nach Shebang) unterdrückt
  alle Funde der Datei; dasselbe Token in Zeile 3 unterdrückt nichts.
- **AC-7** Zählung ist treffer-, nicht zeilenbasiert: zwei Treffer eines Musters in einer
  Zeile ergeben `suppressed=2`.
- **AC-8** Die INFO-Zählerzeile erscheint genau einmal und enthält keine Trefferwerte.
- **AC-9** Ungültige Config (kein Mapping, `**`, nicht kompilierbarer Regex, `fullmatch("")`,
  fehlende `paths`/`reason`, unbekannter Key) ⇒ `--validate` Exit ≠ 0 mit Präfix
  `security.secret-scan-allow.`; `--scan-staged` unterdrückt in diesem Fall **nichts**
  (Exit `1` bei Fund).
- **AC-10** Ein `paths`-Muster, das `.meta-config/project.yaml` oder `scripts/lib/secrets.py`
  matcht, ist ein Validierungsfehler (Selbstschutz, S3).
- **AC-11** `_SAFE_PATTERNS` und `_SECRET_PATTERNS` sind unverändert; `scan_for_secrets`
  liefert für die bestehenden Fixtures dieselben Listen wie zuvor.
- **AC-12** `find_secret_matches` liefert alle Treffer mit korrekten Offsets; `scan_for_secrets`
  bleibt der deduplizierte Wrapper (ein Label je Muster).
- **AC-13** Unlesbare `.meta-config/project.yaml` ⇒ Scan blockiert wie heute (fail-closed),
  kein Traceback.
- **AC-14** `python3 scripts/sync.py --validate`, `python3 scripts/consistency-check.py` und
  `python3 scripts/doc-index-check.py --index docs/INDEX.md` enden im Umsetzungs-PR mit `0`
  Fehlern; `pytest` für die vier neuen Testmodule ist grün.
- **AC-15** Beide vollen Beispiel-Configs (`templates/configs/project.yaml.example`,
  `howto/configs/project.yaml.example`) tragen denselben kommentierten
  `security.secret-scan-allow`-Block.
- **AC-16** Der Auto-Commit-Pfad dieses Repos bleibt funktionsfähig: die neuen Doku- und
  Testdateien passieren den eigenen `pre-commit`-Hook (keine token-förmigen Literale in den
  neuen Dateien).

## Test-Matrix

| # | Fall | Eingabe | Erwartung |
|---|---|---|---|
| 1 | Kein Block | Config ohne `security` | Output/Exit wie heute, keine Zählerzeile |
| 2 | Pfad-Treffer | `paths: ["docs/examples/*.md"]`, Fund in `docs/examples/a.md` | Exit 0, `path=1` |
| 3 | Pfad-Miss | gleicher Block, Fund in `docs/other.md` | Exit 1 |
| 4 | `**`-Segment | `paths: ["tests/fixtures/**/*.yaml"]` | matcht `tests/fixtures/a/b.yaml` und `tests/fixtures/x.yaml` |
| 5 | `**` in Teilsegment | `paths: ["tests/**x.yaml"]` | Validierungs-ERROR |
| 6 | Alles-Muster | `paths: ["**"]`, `["*"]`, `["**/**"]` | Validierungs-ERROR |
| 7 | Regex-Volltreffer | `regex: "^sk-test-[0-9a-f]{8}$"`, Wert gleich dem Muster | Exit 0, `pattern=1` |
| 8 | Regex-Teiltreffer | `regex: "^prefix"`, Wert länger | Exit 1 |
| 9 | Regex kompiliert nicht | `regex: "("` | Validierungs-ERROR |
| 10 | Regex matcht leer | `regex: ".*"` | Validierungs-ERROR |
| 11 | Pfad-Pflicht | Eintrag ohne `paths` | Validierungs-ERROR |
| 12 | Reason-Pflicht | Eintrag ohne/mit leerem `reason` | Validierungs-ERROR |
| 13 | Unbekannter Key | `patterns[0].note` | Validierungs-ERROR |
| 14 | Zeilen-Pragma trailing | Pragma am Zeilenende | Exit 0, `pragma=1` |
| 15 | Zeilen-Pragma alleinstehend | Pragma auf eigener Zeile | Exit 1 |
| 16 | Datei-Pragma Zeile 1 | `# secret-scan: allow-file` | Exit 0, `pragma=n` |
| 17 | Datei-Pragma Zeile 3 | Token in Zeile 3 | Exit 1 |
| 18 | Shebang + Datei-Pragma | Zeile 1 `#!`, Zeile 2 Token | Exit 0 |
| 19 | Zählung | 2 Treffer in einer Zeile | `suppressed=2` |
| 20 | Selbstschutz | `paths: [".meta-config/project.yaml"]` | Validierungs-ERROR |
| 21 | Fail-closed Config | unlesbare YAML | Exit 1, kein Traceback |
| 22 | Leerer Block | `secret-scan-allow: {}` | WARNING, keine Unterdrückung |
| 23 | `_is_safe`-Vorrang | Wert mit `example` | wie heute unterdrückt, ohne Allowlist |

## Risiken

- **R1 — Echte Geheimnisse werden verdeckt.** Eine zu breite Pfad-Ausnahme kann einen echten
  Fund verstecken. Milderung: S2/S3/S4 (keine Defaults, Pfadbindung, Selbstschutz), Zähler-
  zeile (S5), `reason` als Audit-Spur, Review-Pflicht für Config-Änderungen. Restrisiko
  bleibt: falsch gewählte Pfade sind ein Governance-Fehler, kein technischer.
- **R2 — Textuelle Pragma-Erkennung.** Ein Token in einem String-Literal wirkt wie ein
  Kommentar; ein bewusst gesetztes Pragma ist nicht von einem versehentlichen zu
  unterscheiden. Milderung: Datei-Pragma nur im Kopf, Zählung sichtbar, dokumentierte
  Grenze (S1).
- **R3 — Divergenz zweier Matcher.** Glob-Logik (`**`-Segmente) und Pfad-Normalisierung
  könnten von bestehenden Mustern (`artifact_locations.matches_any`) abweichen. Milderung:
  genau ein Modul, Tabellen-Tests (Fälle 2–6), dokumentierte Semantik.
- **R4 — Performance.** Das Datei-Pragma liest die Datei je Pfad einmal. Milderung: Cache je
  Pfad innerhalb eines Scans; nur bei konfigurierter Allowlist.
- **R5 — JSON ohne Kommentare.** Dort bleibt nur die Pfad-Allowlist. Dokumentiert, kein
  Workaround (bewusste Grenze).
- **R6 — Reichweite über `--scan-staged` hinaus.** Andere Aufrufer von `scan_for_secrets`
  (`io.py`, `meta_optimizer`, `mcp_provider_config`) bleiben unverändert; die Allowlist gilt
  nur für den Commit-Pfad. Wird in der Doku explizit gesagt, damit niemand eine Wirkung auf
  die Sync-Schreibprüfung erwartet.

## Offene Fragen

Keine blockierenden Fragen. Die Auslegungen, die die Nutzerentscheidung offen ließ, sind
hier entschieden und begründet:

- **D1 (Schema):** kein JSON-Schema-Eintrag, Validierung ausschließlich in Python (N6).
- **D2 (Stale-Erkennung):** keine Prüfung „Pfad-Muster matcht keine Datei" — sie kostet
  einen Repo-Scan und ändert das Fail-closed-Verhalten nicht (N4).
- **D3 (Pragma):** `allow` = zeilenweit/trailing, `allow-file` = dateiweit/Kopf; das bare
  Pragma auf eigener Zeile wirkt nicht (restriktivste Deutung der Vorgabe „line- or
  file-wide").
- **D4 (Overlay):** `project.yaml.local` wird nicht gelesen (N7).

## Trace-Anker

- Spec-ID: `SPEC-secret-scan-allowlist`
- Vorgänger-Spec: `docs/specs/2026-12-07-secret-scan-modes-spec.md` (Modi, Hook)
- Issue-Bezug: #1482 (Hook), #831 (`--scan-staged` liest den gestagten Diff), #694
  (Commit-Authority, Scanner-Aufruf), #1593 (`security`-Block wird nie hart abgebrochen)
- Code-Anker: `scripts/lib/secrets.py:15-35,38-48,51,58,82` ·
  `scripts/lib/secret_scan.py:37-46,125-148,312` ·
  `scripts/lib/cli_commands.py:574,615-650,2257-2266` ·
  `scripts/lib/io.py:745` · `scripts/lib/meta_optimizer.py:443` ·
  `scripts/lib/mcp_provider_config.py:860` ·
  `config/project-config.schema.json:4097`
- Plan: `docs/plans/2026-12-20-secret-scan-allowlist-plan.md`
- Tests (geplant): `tests/test_secret_scan_matches.py`,
  `tests/test_secret_scan_allow_config.py`, `tests/test_secret_scan_allow_engine.py`,
  `tests/test_scan_staged_allowlist.py`
