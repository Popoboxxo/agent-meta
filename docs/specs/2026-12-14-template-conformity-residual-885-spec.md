# Framework-Konformitäts-Audit der Templates — Rest-Scope (#885) — Spec

> Status: PROPOSED (2026-12-14) — noch keine Freigabe; Review über `reflection_pairs.concept-specify-loop`.
> Rev. 1 (2026-12-14): Ersterstellung. Alle `datei:zeile`-Anker in dieser Session am Arbeitsbaum geprüft;
> jede Zahl ist im Anhang A als **gemessen**, **abgeleitet** oder **nicht gemessen** markiert.
> Diese Spec enthält keinen Produktivcode; die Umsetzung folgt einem Plan, der diesen `spec-id` referenziert.
> **Issue:** #885 (offen, 3 Kommentare).
> **Basis:** `agent-meta` v2.0.0-beta.16 (`README.md:3`), Arbeitsbaum 2026-12-14.
> **Klassifikation:** **L (Bounded)** — 22 handgeschriebene Dateien (14 bestehend + 8 neu) in **fünf**
> Scheiben S1–S5. Das liegt um zwei Dateien über der 676-Skala „L = 9–20", begründet durch drei reine
> Ein-Zeilen-Doku-Nachträge (Fachgegenstand = Checks, nicht Systemdesign) — deshalb bleibt es bei
> `concept-specifier`, kein Wechsel zu `concept-architect`. Keine Template-Inhaltsänderung aus
> Stilgründen, keine neue Provider-Allowlist.
> **Trace-Anker:** `spec-id: SPEC-template-conformity-residual-885`
> **Ownership:** Diese Datei ist der einzige Schreibzugriff auf ihren Inhalt. Die `docs/INDEX.md`-Zeile
> für **diese Spec** ist der erste Auslieferungsschritt (Ziel: `## specs (141)` → 142, Einordnung am
> Ende der `### 2026-12`-Gruppe, Kopfzeile `Stand:` neu zählen lassen) und wird **bewusst nicht hier**
> eingetragen: die Zähler (`doc-index.stale-count`) kommen aus `check_doc_index_for_project`, nicht aus
> einer Schätzung. S5 ergänzt dort nur, was der Check für `docs/audits/` verlangt.

## Problem

#885 ist als **manueller Template-Audit** eröffnet worden. Der Audit existiert heute nicht mehr als
Dokument, sondern als **Tooling, verteilt auf fünf Runner**: `scripts/consistency-check.py` (37
Aufrufstellen, gemessen), `scripts/lib/sync_pipeline.py:2604-2620` (Sync-End-Checks, report-only),
`scripts/lib/cli_commands.py` (`_run_consistency_checks:165-236`, Lädt den Runner per `importlib`),
`scripts/lib/doctor.py:525-528` (vier Projekt-Zustands-Checks, **keine** Template-Konformität) und
`pytest`-Guards — plus die Rolle `agents/1-generic/template-auditor.md`.

Damit ist die Frage nicht mehr „auditieren oder nicht", sondern: **deckt das Tooling die vier
Audit-Dimensionen ab, und kann es überhaupt rot werden?** Genau dort liegen acht belegte Lücken. Drei
davon sind nicht „fehlt", sondern **still**: ein Check, der nie rot werden kann (Gap 1), ein Check, der
nur unter pytest läuft und in Sync/CLI unsichtbar ist (Gap 3), und eine Rollen-Doku, die ein falsches
Sicherheitsnetz beschreibt (Gap 4). Ein grüner Lauf ist heute an diesen drei Stellen **kein Beweis**.

Zusätzlich ist die Issue-Baseline **beta.1 / 87 generic + 18 platform** überholt: gemessen sind **18**
Dateien in `agents/2-platform` (2026-12-14, Anhang A M3) und **98** Templates in `agents/1-generic`
(gemessen am selben Tag in der #820-Spec, `…-domain-subfolders-820-spec.md:657`); die Zahl 87 ist damit
keine Messung mehr, sondern Issue-Historie. Wer #885 heute schließt, muss das im Text richtigstellen —
sonst konserviert der Close-Kommentar eine falsche Zahl.

### Lücken gegen den gemessenen Stand (alle acht in dieser Session geprüft)

| # | Lücke | Fundstelle (geprüft) | Befund |
|---|---|---|---|
| **G1** | Rubrik-Lint kann nie rot werden | `tests/test_template_rubric_lint.py:71` (`ALLOWLIST` = leere Sets), `:303-326` (`xfail(strict=False)` für jedes Paar außerhalb der Allowlist — die Allowlist ist leer, also ist **jedes** der 6×98 = 588 parametrierten Paare xfail) | Die sechs Regelkörper sind **implementiert** (`:126-211`). Ein xfail auf einen bestandenen Test ist „erwarteter Fehlschlag, der nicht eintrat" — bei `strict=False` **kein** Testfehler. Der Lint meldet damit weder Bestand noch Regression. `test_allowlist_keys_cover_all_rules` (`:290`) prüft nur, dass die *Schlüssel* existieren. |
| **G2** | F-11 ungefixt, kein Dot-Dir-Test | `scripts/lib/file_affinity.py:442` — `any(part.startswith(".") for part in path.parts[:-1])`; `path` ist absolut (`:436` `self.project_root.rglob(...)`), `parts[:-1]` enthält daher die **Dateisystem-Vorfahren** | Liegt der Checkout selbst unter einem Dot-Verzeichnis (z. B. `~/.cache/…`, `/home/x/.local/src/…`), wird **jede** Projektdatei übersprungen: der Symbol-Index bleibt leer, `symbol_resolution` liefert nichts, Affinity degradiert **still** auf „keine Kopplung". Dieselbe Bauform steht für `_INDEX_SKIP_DIRS` (`:440`): ein Vorfahre namens `external`/`venv` hätte denselben Effekt. `tests/test_file_affinity.py` hat **0** Treffer für `dot`/`hidden`/`_iter_project_files` (gemessen) — der Fehler ist ungetestet. |
| **G3** | `templates.provider-literal` läuft **nicht** im CLI-Checker | `scripts/lib/consistency/provider_literals.py:34,66` (Check existiert, Severity ERROR seit IC-15 Nr. 23); Import-Block `scripts/consistency-check.py:46-90` enthält `temp_literals` (`:86`), aber **kein** `provider_literals`; auch `sync_pipeline.py:2604-2620` listet ihn nicht | Der Check läuft **ausschließlich** unter pytest (`tests/test_template_integrity_checks.py:140`, `tests/test_consistency_scanners_nested.py:106`). `sync.py --validate`, `--check` und `consistency-check.py` melden nichts. Ein Provider-Leak landet also grün im Sync. |
| **G4** | `template-auditor.md` §4 beschreibt **veraltete** Guard-Lücken | `agents/1-generic/template-auditor.md:82-86` behauptet drei Lücken: (i) `_SCOPE_GLOBS` prüfe nur 1-generic und lasse die Plattform-Schicht ungeprüft, (ii) `_HANDOFF_RE` erfasse keine deutschen Imperative, (iii) Pfeil-Listen seien per Whitelist automatisch erlaubt | Alle drei sind **falsch**: `_SCOPE_GLOBS` enthält `agents/2-platform/*.md` **und** `rules/2-platform/*.md` (`tests/test_no_role_routes_in_templates.py:71-77`); `_HANDOFF_RE` wird aus `config/active-set-references.yaml:14-29` gebaut (`:124-144`, `:244`) und enthält `delegier\w*`, `beauftrag\w*`, `übergib`, `weise … an` — genau die vier angeblich unerfassten; Pfeil-Listen werden erkannt (`:112`, `:1031 test_list_arrow_route_without_question_mark_is_flagged`). Die Rolle lehrt damit einen **falschen** Grund, den Guard zu misstrauen — und verschweigt die **echten** Grenzen (report-only, fail-soft, Exit-Code-Semantik, G3). |
| **G5** | „`>300 Zeilen / >20 KB`" existiert nur als Prosa | `agents/1-generic/template-auditor.md:78` (§3.9 Prüfschwelle P3) | Kein Check prüft Template-Größe. Der einzige Größen-Guard ist `scripts/lib/consistency/context_size.py:24` (`DEFAULT_MAX_LINES = 250`) — der gilt für die **Kontext-Datei** (`CLAUDE.md`/`AGENTS.md`), nicht für Agent-Templates. Kein `grep`-Treffer für `max_lines`/`MAX_LINES` außerhalb von `context_size*`/Tests. |
| **G6** | Kein Ort/Nachweis für „Audit ist gelaufen" | `docs/audits/` existiert als Verzeichnis **nicht** (0 Treffer), obwohl die Klasse `audits` deklariert ist: `scripts/lib/artifact_locations.py:176` (`docs/audits`, Namensform `{kind}-{date}-{slug}.md`), `:177` erlaubte Kinds = `security, dependency, a11y, lifecycle, prompt, ai-security`; Schema-Enum `config/project-config.schema.json:4310`; `ALL_KINDS` = **20** Werte (`:93-98`), **ohne** `template` | Der Ort ist also nicht „frei", sondern **geschlossen typisiert**: ein Template-Audit kann heute nicht regelkonform abgelegt werden. Es gibt keinen Check, der Abwesenheit oder Veraltung eines Audit-Nachweises meldet. Die Rolle schreibt Findings nur in den Rückgabeblock (`template-auditor.md:124-138`), nicht in ein Artefakt. |
| **G7** | Widerspruch: 0-Assert vs. Baseline 8 | `tests/test_template_integrity_checks.py:221-223` (`assert check_provider_literal(ROOT) == []`, repo-weit) gegen `tests/test_meta_doctor_role.py:224` (`_MANAGER_PROVIDER_LITERAL_BASELINE = 8`) und `:282-284` (`len(hits) <= 8`) | `agent-meta-manager.md` ist **nicht** allowlisted (bewusst, `config/active-set-references.yaml:46-47`: „hits stay visible as warnings"). Allowlistete Dateien werden komplett übersprungen (`provider_literals.py:79-80`), d. h. der repo-weite 0-Assert ist nur erfüllbar, wenn auch der Manager 0 Treffer hat — dann ist `0 <= 8` **immer wahr**. Der „Baseline 8"-Deckel ist ein toter Ratchet **mit falschem Kommentar** (`:283`). Er dokumentiert einen Zustand, den der Nachbartest verbietet. |
| **G8** | Issue-Kommentar (2026-11-11) nennt F-02/F-03 offen, der Code zeigt sie behoben | Issue-Text ist in dieser Rolle **nicht lesbar** (kein `gh`); belegbar ist nur die Code-Seite: die Guards, die G4 als fehlend behauptet, existieren | Kein Code-Fix möglich. Der Drift zwischen Issue-Text und Code ist die **achte** Lücke und wird ausschließlich über den Close-Kommentar (Abschnitt „Close-Strategie") geschlossen. Ob die Nummern F-02/F-03 genau diese Guards meinen, bleibt **offen** (Q1). |

### Warum das zusammen ein Problem ist (und nicht acht Einzelfälle)

Ein Audit, dessen Ergebnis nicht aufbewahrt wird (G6), dessen Schweigen nicht von Zustimmung zu
unterscheiden ist (G1, G3), dessen Beschreibung veraltet ist (G4) und dessen Schwellen nur in Prosa
existieren (G5), sieht in jedem CI-Lauf grün aus — unabhängig vom Zustand der Templates. Die
Kosten liegen nicht im Fix, sondern in der **Beweislast**: #885 kann heute nicht geschlossen werden,
weil niemand sagen kann, *welcher* Check welche Dimension abdeckt.

## Ziel

1. **Jeder Konformitäts-Check ist rotfähig** — kein `xfail(strict=False)` mehr auf implementierten
   Regeln; eine Baseline ersetzt den leeren Allowlist, sie ist nur schrumpfbar und als Zahl gepinnt.
2. **Ein Check, den pytest kennt, kennt auch die CLI** — `templates.provider-literal` läuft im Runner
   (`consistency-check.py`), und ein **Paritäts-Guard** verhindert den nächsten stillen Ausfall.
3. **Die dokumentierten Schwellen sind Checks** — 300 Zeilen / 20 KB werden gemessen, nicht behauptet.
4. **Der Audit-Lauf ist nachweisbar** — `docs/audits/` mit einem eigenen Kind, ein Korpus-Digest und
   zwei Checks, die Abwesenheit und Veraltung melden.
5. **Die Rolle beschreibt den echten Guard-Stand** — §4 nennt die gemessene Restmenge und die echten
   Grenzen (report-only, fail-soft, Runner-Abdeckung); eine Abdeckungsmatrix ist an genau einer Stelle
   gepflegt und verlinkt.
6. **Der tote Ratchet fällt** — ein Assert, eine Wahrheit, kein Deckel, der nie greifen kann.
7. **#885 wird danach schließbar** — als „durch Tooling ersetzt" mit benennbaren Check-IDs, plus einem
   Folge-Issue für die einzige Dimension, die Tooling nicht ersetzt (Präzision, Dimension C).

## Nicht-Ziele

- **N1 — Keine Implementierung.** Diese Spec enthält Signaturen, Kontrakte, Dateilisten; keinen Code.
- **N2 — Keine Neuauflage eines manuellen Voll-Audits.** Kein „Template für Template durchlesen";
  der Audit wird durch Checks **ersetzt**, nicht wiederholt. Die einzige manuelle Leistung ist der
  erste Nachweis-Datensatz (S5), der den Zustand zum Umsetzungszeitpunkt dokumentiert.
- **N3 — Keine Template-Inhaltsänderung aus Stilgründen.** Kein Umformulieren, kein Kürzen, kein
  Umschreiben von Rollentexten. Berührt werden nur `agents/1-generic/template-auditor.md` (§2/§3.9/§4,
  weil es der Gegenstand von G4/G5 ist) und `config/active-set-references.yaml` (nur Kommentar, G3/F-06).
- **N4 — Keine neue Provider-Allowlist.** Insbesondere **kein** neuer Eintrag in
  `provider_literal_allow`; der bestehende Eintrag `agents/1-generic/mammouth-expert.md` (F-06) wird
  **nicht** entfernt und **nicht** erweitert, sondern mit Begründung versehen und gegen „tote Einträge"
  geprüft (IC-3). Der strukturelle Umzug dieser Rolle ist ein eigener Slice (Q6).
- **N5 — Keine Rubrik-Erweiterung.** Die sechs Regeln R1/R2/R4/R5/R9/R11 bleiben in Inhalt und
  Schwelle unverändert; geändert wird ausschließlich ihr **Gating**. Neue Regeln sind Dimension C → N6.
- **N6 — Dimension C (Präzision) wird nicht gelöst.** Wortschärfe, Redundanz-Seman­tik jenseits der
  sechs Regeln, Abschnittsreihenfolge, „sagt der Text dasselbe wie die Config" — das bleibt offen und
  geht als eigenes Issue weiter (siehe Close-Strategie).
- **N7 — Keine Registrierung aller 17 runner-fremden Module.** IC-4 macht die Lücke **sichtbar**
  (Exempt-Tabelle mit Begründung), es registriert nur `provider_literals` (Q5).
- **N8 — Kein neuer Severity-GAU.** Größe und Audit-Nachweis sind WARNING (D2, D5), nicht ERROR; kein
  Bestand wird durch diese Spec über Nacht rot (Ausnahme: die absichtlich neu scharfe Rubrik, D1).
- **N9 — Keine Änderung an `context_size.py`.** Die 250-Zeilen-Grenze der Kontext-Datei ist ein
  anderes Objekt und bleibt unberührt.
- **N10 — Keine Provider-Sonderpfade.** Alle Änderungen sind provider-agnostisch (`if provider == …`
  kommt nicht vor); die Checks lesen ausschließlich `config/`-Daten.

## Interface Contracts

Alle Kontrakte sind **Datei:Symbol**-Kontrakte mit Signatur und Fehlerpfad. Neue Check-IDs sind als
**neu** markiert (kein bestehender ID wird umbenannt). `Finding` ist
`Finding(severity: Severity, check: str, file: str, message: str, suggestion: str = "")`
(`scripts/lib/consistency/report.py:29-34`).

### IC-1 — Rubrik-Gating: red-capable mit schrumpfender Baseline (G1)

- **Dateien:** `tests/test_template_rubric_lint.py` (Umbau), `scripts/lib/consistency/template_rubric.py`
  **neu**, `config/template-rubric-baseline.yaml` **neu**, `scripts/consistency-check.py` (Registrierung),
  `docs/guides/features/consistency-check.md` (ID-Tabelle).
- **Warum ein Modul:** Der Rubrik-Körper ist heute reine Testlogik (`:126-211`). Solange er nur in
  pytest lebt, ist er per Konstruktion unsichtbar für Sync/CLI — dieselbe Bauform wie G3. Der Umbau
  zieht die Regeln in ein Consistency-Modul und lässt den Test die **Gating-Mechanik** prüfen.
- **Kontrakt (neues Modul):**

  ```python
  # scripts/lib/consistency/template_rubric.py
  RULES = ("R1", "R2", "R4", "R5", "R9", "R11")          # unverändert gegenüber :22

  @dataclass(frozen=True)
  class RubricViolation:
      rule: str          # "R1" …
      role: str          # Dateistem
      message: str       # Klartext aus check_<rule>

  def measure_violations(agent_meta_root: Path) -> list[RubricViolation]: ...
  def load_baseline(agent_meta_root: Path) -> frozenset[tuple[str, str]]: ...
  def check_template_rubric(agent_meta_root: Path) -> list[Finding]: ...
  ```

  Die sechs Regelkörper (`check_r1` … `check_r11`) wandern **unverändert** aus dem Test in das Modul;
  der Test importiert sie und behält seine 18 Unit-Tests (`:227-297`).
- **Baseline-Datei** (`config/template-rubric-baseline.yaml`) — Datenkontrakt:

  ```yaml
  # Gemessen, nicht erfunden: erzeugt von `python3 scripts/lib/consistency/template_rubric.py --write`.
  # Nur schrumpfen. Jede Vergrößerung ist eine Review-Entscheidung (Pin im Test).
  schema: 1
  measured: "2026-12-14"          # Datum des Generator-Laufs
  templates: 98                   # Anzahl gescannter Templates beim Lauf
  entries:
    - {rule: R4, role: developer}  # (rule, role) = tolerierte Bestandsverletzung
  ```

  `--write` ist der **einzige** Schreibpfad (`if __name__ == "__main__"` im Modul, kein separates
  Skript): er misst `measure_violations()`, schreibt sortiert und deterministisch, und verweigert den
  Lauf, wenn die entstehende Datei **kleiner** wäre als die vorhandene (`BaselineShrinkRefused`,
  rc 2) — Verkleinern ist Handarbeit mit Diff, Vergrößern nur über den Generator.
- **Gating-Regel in `check_template_rubric`:** Paar in `load_baseline` → `Finding(INFO, "templates.rubric",
  …)`; Paar **nicht** in Baseline → `Finding(ERROR, "templates.rubric", …)` mit `rule`/`role` im Text.
  Fehlende/unlesbare Baseline-Datei → **eine** `Finding(ERROR, "templates.rubric-baseline-missing", …)`
  (**neu**), nie „alles toleriert" (fail-closed).
- **Rotfähigkeit (der Kern von G1):** in `tests/test_template_rubric_lint.py` entfällt
  `xfail(strict=False)` vollständig. Der parametrisierte Lauf wird zu: Paar in Baseline → `pytest.skip`
  mit Grund `baseline`; sonst `assert findings == []`. Damit gilt: **jede nicht gebaselinete Verletzung
  ist rot, und eine neue Verletzung kann nicht mehr „erwartet fehlschlagen"**.
- **Ratchet-Pin:** `test_baseline_only_shrinks` pinnt `len(entries)` als Literal (Wert = Messung des
  Generator-Laufs in S4). Der Pin darf nur **sinken**; ein Anstieg erfordert eine Änderung an genau
  dieser Zeile und ist im Diff sichtbar. Zusätzlich `test_baseline_entries_are_real`: jede
  Baseline-Zeile muss in `measure_violations()` vorkommen (sonst ist sie tote Toleranz → rot).
- **Fehlerpfade:** Baseline-Datei fehlt → `templates.rubric-baseline-missing` (ERROR); Baseline
  enthält eine Zeile, die keine Verletzung mehr ist → `test_baseline_entries_are_real` rot
  (Verkleinerung erzwungen); `--write` gegen eine größere bestehende Datei → rc 2, kein Schreiben.
- **Nicht-Kontrakt:** die sechs Regelschwellen (160 Zeichen, 7 Bullets, 5 % DE-Marker …) ändern sich
  nicht; `RULES` bleibt bei sechs Einträgen.

### IC-2 — F-11: Dot-Dir-Entscheidung projekt-relativ (G2)

- **Datei:** `scripts/lib/file_affinity.py`, `_ProjectContext._iter_project_files` (`:434-449`).
- **Kontrakt:** die Skip-Entscheidung wird aus **projekt-relativen** Teilen gebildet:

  ```python
  def _iter_project_files(self, suffix: str) -> Iterable[Path]:
      for path in self.project_root.rglob(f"*{suffix}"):
          if not path.is_file():
              continue
          rel = self._relative_path(path)          # None = außerhalb der Wurzel → skip
          if rel is None:
              continue
          parts = rel.split("/")[:-1]              # Verzeichnisteile, projekt-relativ
          if set(parts) & _INDEX_SKIP_DIRS:
              continue
          if any(part.startswith(".") for part in parts):
              continue
          ...
  ```

- **Invariante (unverändert für heutige Aufrufer):** für einen Checkout ohne Dot-Vorfahren ist das
  Ergebnis **mengengleich** zu heute; `_relative_path` (`:451-456`) liefert bereits `None` für Pfade
  außerhalb der Wurzel, das wird zur zweiten Skip-Bedingung (statt eines impliziten `parts`-Zufalls).
- **Fehlerpfade:** `path.is_file()` wirft bei kaputtem Symlink `OSError` → unverändert weiterreichen
  wie heute (der Aufrufer `_build_symbol_index` (`:412-432`) fängt nichts; ein Fehler ist laut, nicht
  still — gewollt). Kein Wechsel auf `os.walk`.
- **Test-Kontrakt:** `tests/test_file_affinity.py` erhält zwei Tests (Namen sind Vertrag):
  `test_dot_directory_in_project_is_skipped` (Fixture: `<root>/.hidden/pkg.py`**wird nicht** indexiert)
  und `test_dot_directory_above_project_does_not_skip_everything` (Fixture: Projektwurzel liegt unter
  `tmp_path / ".dotparent" / "proj"`; `_iter_project_files(".py")` liefert **> 0** Treffer und der
  Symbol-Index ist nicht leer). Der zweite Test ist ohne den Fix rot (**rote Vorlage**, siehe AC-1).

### IC-3 — `templates.provider-literal` in den Runner + kein toter Allowlist-Eintrag (G3, F-06)

- **Dateien:** `scripts/consistency-check.py` (Import-Block `:46-90`, Aufrufstelle bei `:307-314`),
  `config/active-set-references.yaml` (nur Kommentar, `:38-48`), `tests/test_template_integrity_checks.py`.
- **Kontrakt Registrierung:**

  ```python
  from lib.consistency.provider_literals import check_provider_literal   # neuer Import
  ...
  findings += check_provider_literal(_AGENT_META_ROOT)                   # neben check_repo_containment_templates (:310)
  ```

  Placement wie `check_repo_containment_templates`: **root-basiert, nicht per-Datei**, weil der Check
  selbst über `iter_role_templates` läuft (`provider_literals.py:77`). Er darf deshalb **nicht** in den
  `--changed`-Per-Datei-Block, sondern in den root-Block — sonst wäre er bei Einzeldatei-Läufen unsichtbar.
- **Semantik unverändert:** ERROR bleibt ERROR (`provider_literals.py:93`); die Exit-Code-Wirkung
  entsteht über den bestehenden Runner (`consistency-check.py` rc 1 bei ERROR, `sync.py --validate` rc 1).
  Der Sync-End-Pfad (`sync_pipeline.py:2604-2620`) wird **nicht** erweitert — dort ist alles report-only
  (Doku-Klärung in IC-7), und ein zweiter Lauf desselben Checks wäre eine Doppelquelle.
- **Kontrakt „kein toter Allowlist-Eintrag" (F-06-Beleg, neue ID):**
  `templates.provider-literal-allow-dead` (**neu**, WARNING) in `provider_literals.py`: jeder Eintrag in
  `provider_literal_allow`, der auf **keine** existierende Datei matcht (glob gegen
  `iter_role_templates(include_reserved=True)`), wird gemeldet. Begründung: G7 zeigt, dass die
  Allowlist bereits als *Deckel-Ersatz* missbraucht wurde; ein toter Eintrag ist eine unsichtbare
  Ausnahme. **Keine** Neueinträge in diesem Slice (N4).
- **Kommentar-Kontrakt:** der Eintrag `agents/1-generic/mammouth-expert.md` (`:41`) bekommt eine
  **eigene** Begründungszeile (die vorhandene Zeile `:39` „Provider experts document one provider by
  design" begründet `agent-meta-*-expert.md` in 2-platform, nicht eine Rolle im Provider-agnostischen
  Layer) plus F-06-Referenz. F-06 selbst bleibt offen (Q6).
- **Fehlerpfade:** `provider_literal_allow` fehlt/kein Mapping → bestehendes Verhalten (`:68-69`
  `or {}`), kein Crash; ein Eintrag, der auf eine Datei mit Literal *außerhalb* des Scopes zeigt →
  `templates.provider-literal-allow-dead` (WARNING), weil er nichts mehr bewirkt.

### IC-4 — Runner-Paritäts-Guard (G3 mechanisch, verhindert Rückfall)

- **Datei:** `tests/test_consistency_runner_parity.py` **neu**.
- **Kontrakt:** Der Test arbeitet **auf AST-Ebene** (kein Import der Module, keine Ausführung):

  1. Sammle alle Module `scripts/lib/consistency/*.py` (ohne `__init__.py`, `report.py`), die
     mindestens eine Top-Level-`def check_*` haben. → **gemessen 49 Module, 89 Funktionen** (Anhang A M2).
  2. Sammle die von den Runnern referenzierten Modulnamen: statische Imports in
     `scripts/consistency-check.py`, `scripts/lib/sync_pipeline.py`, `scripts/lib/cli_commands.py`.
  3. Für jedes Modul aus (1): registriert **oder** in `RUNTIME_EXEMPT` — ein dict
     `{module_name: reason}`, `reason` nicht leer, jede Zeile mit einem Satz Begründung
     (z. B. `"hook_drift": "läuft im Hook-Kontext (sync hook install), nicht im Datei-Runner"`).
  4. `assert not unregistered and not missing`, mit den Namen in der Fehlermeldung.

- **Gemessener Ausgangspunkt:** **17** Module in keinem der drei Runner (Anhang A M4). Sie werden in
  `RUNTIME_EXEMPT` **triagiert** (Begründung je Zeile), **nicht** registriert (N7) — Ausnahme:
  `provider_literals` (IC-3), das dadurch aus der Exempt-Liste fällt.
- **Rotfähigkeit:** der Test ist ohne IC-3 rot (`provider_literals` unregistriert **und** nicht
  exempt) — das ist die rote Vorlage für AC-5.
- **Fehlerpfade:** ein Runner, der nicht lesbar/parsebar ist → `AssertionError` mit Dateiname (kein
  `skip`); ein Exempt-Eintrag für ein nicht existierendes Modul → rot (keine tote Ausnahme). Damit
  gehorcht die Exempt-Liste derselben Regel wie die Rubrik-Baseline (IC-1).
- **Grenze:** der Test beweist **Referenz**, nicht **Ausführung** — ein registrierter Check kann in
  einem unerreichten Zweig stehen. Das ist bewusst: die Alternative (Instrumentierung jedes Runners)
  wäre eine Laufzeit-Injektion und damit ein größerer Eingriff als der Nutzen (R3).

### IC-5 — Größen-/Zeilen-Check als Check (G5)

- **Dateien:** `scripts/lib/consistency/template_size.py` **neu**, `scripts/consistency-check.py`
  (Registrierung im root-Block), `tests/test_template_integrity_checks.py` (Tests ergänzt).
- **Kontrakt:**

  ```python
  MAX_TEMPLATE_LINES = 300      # Schwelle aus agents/1-generic/template-auditor.md:78
  MAX_TEMPLATE_BYTES = 20 * 1024

  def check_template_size(agent_meta_root: Path) -> list[Finding]: ...
  ```

  Scan-Menge ist **ausschließlich** `iter_role_templates(root, include_reserved=True)` (dieselbe
  Discovery-Wahrheit wie `provider_literals.py:77`; kein eigener Glob — #1573/#820-Lehre).
- **Findings:**

  | ID | Severity | Bedingung | Nachricht |
  |---|---|---|---|
  | `templates.size-lines` (**neu**) | WARNING | `len(lines) > 300` | `"…<role>.md: <n> lines (soft cap 300) — Progressive-Disclosure-Kandidat"` |
  | `templates.size-bytes` (**neu**) | WARNING | `st_size > 20480` | `"…<role>.md: <n> bytes (soft cap 20480)"` |

  Beide sind **WARNING** (D2): sie sind Hinweise auf Kompaktheit, kein Konformitätsbruch; `--strict`
  macht sie zum Fehler, wenn ein Projekt das will (bestehende Semantik, `consistency-check.py:425-428`).
- **Ratchet:** `tests/test_template_integrity_checks.py` pinnt die **Anzahl** der Treffer auf dem echten
  Repo als Literal (`assert len(findings) == <gemessen in S3>`), plus zwei Fixture-Tests
  (301 Zeilen → 1 Finding; 300 → 0; 20481 Bytes → 1; 20480 → 0). Die Zahl wird beim Umsetzen gemessen
  und eingetragen — diese Spec nennt sie **nicht** (Q3/Tabelle A M7).
- **Fehlerpfade:** unlesbare Datei (`OSError`) → **eine** `Finding(WARNING, "templates.size-unreadable",
  …)` (**neu**) statt stillem `continue`; ein Template ohne Zeilen (leer) → kein Finding.
- **Abgrenzung:** `context_size.py` (Kontext-Datei, 250 Zeilen) bleibt unberührt (N9); die Zeilen der
  Rolle selbst (`template-auditor.md`, 174 Zeilen) liegen unter der Schwelle.

### IC-6 — Audit-Lauf-Nachweis: `docs/audits/` + Kind `template` + Digest-Checks (G6)

- **Dateien:** `scripts/lib/artifact_locations.py` (`:93-98` `ALL_KINDS`, `:175-178` `ClassSpec` für
  `audits`), `config/project-config.schema.json:4310` (Enum), `scripts/lib/discovery.py`
  (`corpus_digest`), `scripts/lib/consistency/template_audit_evidence.py` **neu**,
  `scripts/consistency-check.py` (Registrierung), `docs/audits/template-<datum>-<slug>.md` **neu**
  (erster Nachweis, S5).
- **Kontrakt Kind:** `audits`-Kinds werden um `"template"` erweitert — an **drei** Stellen im selben
  Commit, sonst driftet Schema gegen Code (Muster der Vier-Stellen-Registrierung aus
  `…hacs-best-practice-676-spec.md` IC-6):
  1. `scripts/lib/artifact_locations.py:94-98` → `ALL_KINDS` += `"template"` (20 → **21** Werte),
  2. `scripts/lib/artifact_locations.py:176-178` → Kind-Tupel der Klasse `audits` += `"template"`,
  3. `config/project-config.schema.json:4310` → Enum += `"template"`.
  `len(CLASS_REGISTRY) == 23` (gepinnt in `tests/test_artifact_locations_resolver.py:53`,
  `tests/test_artifact_locations_scenario.py:197`) bleibt **unverändert** — es kommt ein Kind, keine
  Klasse. `validate_kind("template", "audits")` → `"template"` (`artifact_locations.py:292-301`).
- **Kontrakt Digest:**

  ```python
  # scripts/lib/discovery.py
  def corpus_digest(agent_meta_root: Path) -> tuple[str, int, int]:
      """(sha256, template_count, role_count) über die sortierten rel_source der Discovery."""
  ```

  Digest über **Namen**, nicht über Inhalte (Q4/D5): er beantwortet „hat jemand diesen Korpus
  angeschaut?", nicht „ist der Text unverändert". Inhaltsgleichheit ist Sache der Tests.
- **Schreibpfad-Kontrakt (bindend, sonst rot):** `agents/1-generic/template-auditor.md` darf den
  Ablageort **nicht** als Literal nennen. `docs/audits` steht in `_FRAMEWORK_PATH_LITERALS`
  (`scripts/lib/consistency/artifact_locations.py:92-96`) und wird in **Schreibposition** als ERROR
  `artifact-locations.literal-path` gemeldet (`:279-284`; Schreib-Cues u. a. `schreibe`, `output file:`,
  `artifacts:`, `→`, Fenster 80 Zeichen, `:63-80`). Der Rollentext nennt deshalb ausschließlich
  `{{ARTIFACT_AUDITS_DIR}}` (registriert: `scripts/lib/consistency/placeholders.py:213`,
  Fallback `scripts/lib/standalone.py:360`) plus `(kind: template)` — Muster der vier bestehenden
  Audit-Rollen, z. B. `agents/1-generic/security-auditor.md:223`. Dateiname im Matrix-Format:
  `template-{date}-{slug}.md` (= `{kind}-{date}-{slug}.md` mit Kind `template`).
- **Nachweis-Format** (im Audit-Dokument, maschinenlesbar, HTML-Kommentar wie
  `tests/test_template_rubric_lint.py:38`-Muster):

  ```markdown
  <!-- template-audit: corpus=sha256:<64 hex> templates=<n> roles=<n> date=<YYYY-MM-DD> auditor=template-auditor -->
  ```

- **Kontrakt Check** (`scripts/lib/consistency/template_audit_evidence.py`):

  | ID | Severity | Bedingung |
  |---|---|---|
  | `templates.audit-evidence-missing` (**neu**) | WARNING | keine Datei `docs/audits/template-*.md` mit gültigem `template-audit`-Block |
  | `templates.audit-evidence-stale` (**neu**) | WARNING | jüngster Block hat `corpus` ≠ `corpus_digest()` |
  | `templates.audit-evidence-unreadable` (**neu**) | WARNING | Block vorhanden, aber nicht parsebar / `templates`/`roles` fehlen |

  Mehrere Nachweise: der **jüngste mit gültigem Block** (max `date`) entscheidet; ältere werden nicht
  gemeldet (Historie ist erlaubt, Abwesenheit nicht).
- **Semantik:** WARNING, nicht ERROR (N8) — eine Inventar-Änderung (neue Rolle) macht den Nachweis
  **stale**, und das darf den Sync nicht blockieren, aber es soll sichtbar sein. `--strict` macht es
  zum Fehler.
- **Fehlerpfade:** `docs/audits/` fehlt → `…evidence-missing` (nicht Crash); unlesbare Datei →
  `…unreadable`; die Klasse `audits` bleibt deklariert, auch wenn das Verzeichnis in einem
  Konsumentenprojekt fehlt (Auflösung über `resolve_artifact_locations`, `artifact_locations.py:642-646`).
- **Doku-Index:** `docs/audits/` ist eine **indexierte** Klasse — die S5-Umsetzung muss die
  `docs/INDEX.md`-Politik beachten (`doc-index-check`, `check_doc_index_for_project`,
  `consistency-check.py:369`); ob eine eigene `## audits`-Sektion nötig ist, entscheidet der
  `doc-index-check`-Lauf, nicht diese Spec (Q7).

### IC-7 — `template-auditor.md` auf Guard-Stand + Abdeckungsmatrix an einer Stelle (G4, G5, G6)

- **Dateien:** `agents/1-generic/template-auditor.md` (§2 `:54-64`, §3.9 `:78`, §4 `:80-101`),
  `tests/test_template_auditor_role.py` **neu**, `docs/guides/features/consistency-check.md`
  (`## Checks im Detail` `:97-101` ff.).
- **Kontrakt §4 (Doku):** der Absatz „Der Repo-Guard … hat **bekannte Lücken**" (`:82-86`) wird durch
  die **gemessene** Restmenge ersetzt. Pflichtinhalt (jeder Punkt ist eine Zeile mit Beleg):
  1. **Scope ist vollständig:** `_SCOPE_GLOBS` (`tests/test_no_role_routes_in_templates.py:71-77`)
     umfasst `agents/1-generic`, `rules/1-generic`, `snippets/**`, `agents/2-platform`,
     `rules/2-platform` — **kein** „Plattform ungeprüft"-Satz mehr.
  2. **Dispatch-Phrasen kommen aus der Config:** `config/active-set-references.yaml:14-29` (en + de,
     inkl. `delegier\w*`, `beauftrag\w*`, `übergib`, `weise … an`); ein neuer Imperativ ist ein
     **Config-Eintrag**, keine Teständerung.
  3. **Echte Grenzen (statt der falschen):** (a) der Guard prüft **Text**, nicht Semantik — eine
     indirekte Route über „siehe Skill X, dort delegiert Y" ist unsichtbar; (b) der Sync-End-Pfad ist
     **report-only und fail-soft** (`sync_pipeline.py:2530-2562`: ERROR landet im `sync.log`, rc bleibt
     0; `--check` exitet 1 auf ERROR, `:2534-2535`); (c) ein Check, den nur pytest kennt, ist im Sync
     unsichtbar — **dieser** Fall ist mit IC-3/IC-4 geschlossen und ab jetzt durch IC-4 mechanisch
     verhindert; (d) `RUNTIME_EXEMPT`-Module (IC-4) laufen bewusst nur in Tests.
  4. **Verweis statt Duplikat:** die Abdeckungsmatrix steht in `docs/guides/features/consistency-check.md`;
     die Rolle verlinkt sie (eine Wahrheit, kein zweiter Text).
- **Kontrakt §3.9 (G5):** „`>300 Zeilen oder >20 KB`" wird zu einem Verweis auf die Checks
  `templates.size-lines` / `templates.size-bytes` (IC-5) mit dem Zusatz „Schwelle dort, nicht hier" —
  die Zahl bleibt im Rollentext nur als Kurzform mit Klammerverweis.
- **Kontrakt §2 (G6):** die Gate-Liste (`:56-61`) nennt zusätzlich `python3 scripts/consistency-check.py`
  (schon vorhanden, `:59`) **und** den Nachweis-Ort in Platzhalterform: „Ergebnis nach
  `{{ARTIFACT_AUDITS_DIR}}/template-<YYYY-MM-DD>-<topic>.md` (kind: template), inklusive
  `template-audit`-Block (IC-6)". Kein Pfad-Literal (§ „Schreibpfad-Kontrakt" in IC-6).
- **Kontrakt §6 (G6, Report-Satz):** der heutige Satz `:120-122` („Roh-Command-Output, Diffs und Logs …
  werden als `.meta-viz/`-Artefakt referenziert") wird auf die kanonische Drei-Partie-Form der vier
  bestehenden Audit-Rollen gebracht: Report → `{{ARTIFACT_AUDITS_DIR}}/template-<YYYY-MM-DD>-<topic>.md`
  `(kind: template)`, „return path only", Roh-Evidenz → `{{TMP_SINK_PATH}}/`. Damit ist der Nachweis-Ort
  **einmal** im Text (nicht in §2 und §6 verschieden) und die Rolle folgt demselben Muster wie
  `security-auditor.md:223` / `prompt-governor.md:106`.
- **Kontrakt Doku-Matrix** (`docs/guides/features/consistency-check.md`): die Tabelle
  `| Check-ID | Severity | Was geprüft wird |` (`:101`) erhält eine Spalte **`Läuft in`** mit Werten
  aus {`Runner`, `Sync-Ende`, `pytest`, `Hook`} und die vier Zeilen der neuen IDs
  (`templates.size-lines`, `templates.size-bytes`, `templates.audit-evidence-*`,
  `templates.rubric`, `templates.provider-literal`, `templates.provider-literal-allow-dead`).
- **Test-Kontrakt** (`tests/test_template_auditor_role.py` **neu**, reine Textprüfung):
  1. Negativ: die Datei enthält **nicht** `"Plattform-Schicht ist ungeprüft"` / `"_HANDOFF_RE` erfasst
     keine deutschen Imperative"` / `"Whitelist automatisch erlaubt"` (die drei widerlegten Sätze).
  2. Positiv: jede der vier deutschen Dispatch-Phrasen aus `config/active-set-references.yaml:19-29`
     ist in §4 erwähnt (`delegier`, `beauftrag`, `übergib`, `weise`).
  3. Positiv: §4 nennt `report-only`, `fail-soft` und `RUNTIME_EXEMPT`.
  4. Positiv: §3.9 nennt beide Größen-Check-IDs; §6 nennt `{{ARTIFACT_AUDITS_DIR}}` **und**
     `kind: template`; `docs/audits` kommt im Rollentext **nicht** als Literal in Schreibposition vor
     (Nachweis: `check_artifact_locations` liefert für diese Datei kein `artifact-locations.literal-path`).
  5. Kopplung: jede in der Rolle genannte Check-ID (`re`-Muster `[a-z-]+\.[a-z-]+`, gefiltert gegen eine
     Positivliste der Runner-IDs) existiert als Konstante in `scripts/lib/consistency/` **oder** in der
     Doku-Tabelle — keine erfundene ID in der Rolle.
- **Fehlerpfade:** ein Rollentext, der wieder einen falschen Lückensatz behauptet → Test rot; eine
  ID, die kein Modul kennt → Test rot; eine neue Config-Phrase ohne Erwähnung → **kein** Testfehler
  (die Phrase wirkt im Guard, nicht in der Rolle).

### IC-8 — Baseline-Widerspruch auflösen: ein Assert, eine Wahrheit (G7)

- **Datei:** `tests/test_meta_doctor_role.py:220-224, 277-284`.
- **Kontrakt:** die Konstante `_MANAGER_PROVIDER_LITERAL_BASELINE` (`:224`) wird **gelöscht**;
  `test_manager_version_bumped_and_no_new_provider_literal` behält die Versionsprüfung (`:279-281`)
  und endet mit

  ```python
  hits = [f for f in check_provider_literal(REPO_ROOT) if "agent-meta-manager" in str(f.file)]
  assert hits == [], hits          # exakt 0 — identisch mit test_provider_literal_real_repo_clean
  ```

  Begründung der Entscheidung: die beiden Tests **messen dieselbe Sache** (der Manager ist nicht
  allowlisted, `provider_literals.py:79-80`), also ist die schwächere Bedingung kein Ratchet, sondern
  eine Nullaussage. Ein geteilter Zustand mit zwei Ceilings ist genau die Doppelquelle, die G7 erzeugt.
- **Entscheidungs-Rückfall (dokumentiert, kein Freifahrtschein):** ergibt die Messung beim Umsetzen
  **≠ 0**, ist der Befund „Dead Ratchet" falsch (dann ist `test_provider_literal_real_repo_clean`
  der Fehler) → die Umsetzung **stoppt**, der Plan wird mit dem gemessenen Wert (R2) neu bewertet;
  es wird **nicht** stillschweigend ein neuer Deckel gesetzt.
- **Fehlerpfade:** ein neuer Provider-Literal im Manager macht **genau einen** Test rot (vorher: keiner
  von beiden, solange ≤ 8) — das ist der Zweck.

## Abdeckungsmatrix (4 Dimensionen × Tooling × Status)

Bezugsgröße: Arbeitsbaum 2026-12-14. „Status" = Abdeckung durch **vorhandenes** Tooling **vor** dieser
Spec; die Spalte „Nach dieser Spec" nennt die Scheibe, die eine Lücke schließt.

| Dim | Inhalt | Tooling (belegt) | Läuft in | Status vorher | Nachher |
|---|---|---|---|---|---|
| **A** | Implizite Delegation / Rollen-Routing | `tests/test_no_role_routes_in_templates.py` (Scope `:71-77` = 5 Globs inkl. 2-platform; `_HANDOFF_RE` aus Config `:124-144`; Negativ-Anker `:839`), `active-set.dangling-dispatch` (**ERROR**, `active_set_refs.py:5,51`), `handoff.target-role-missing` (**ERROR**, `handoff_contracts.py:99`), `active-set.unknown-role`, `routing.keyword-overlap` | pytest + Sync-Ende (report-only) | **abgedeckt** | unverändert; Doku korrigiert (S5) |
| **B** | Provider-Leaks in generischen Templates | `templates.provider-literal` (**ERROR**, `provider_literals.py:34,66`), `temp-literal.*` (registriert, `consistency-check.py:319`), Allowlist mit 4 Einträgen (`active-set-references.yaml:40-45`) | **nur pytest** → nach S2: Runner | **teilweise** (Runner-Parität fehlt = G3; F-06 toleriert) | **abgedeckt** außer F-06 (bewusst, Q6) |
| **C** | Präzision (Wortschärfe, Redundanz, Abschnittsdisziplin) | Rubrik R1/R2/R4/R5/R9/R11 (`tests/test_template_rubric_lint.py:126-211`) mit leerem Allowlist + `xfail(strict=False)` (`:71`, `:303-326`); Duplikat-Ratchet `MAX_DUPLICATE_LINES = 17` / `MAX_DUPLICATE_OCCURRENCES = 172` (`tests/test_template_line_duplication.py:38-50`) | pytest | **überwiegend fehlt** (G1: nicht rotfähig; Text-Präzision jenseits der 6 Regeln ungeprüft) | **teilweise**: Rotfähigkeit (S4), Rest → Folge-Issue (N6) |
| **D** | Kompression / Progressive Disclosure | `MAX_DUPLICATE_LINES/OCCURRENCES` (s. o.), `context.{over-hard-cap, over-soft-cap, near-hard-cap, agent-description-budget}` (`sync_pipeline.py:2604-2614`), `model-routing.prompt-budget` (`model_routing.py`), `context_file.max_lines = 250` (`context_size.py:24`, **anderes Objekt**) | pytest + Sync-Ende | **abgedeckt** (G5: 300/20 KB nur Prosa) | **abgedeckt** + Größen-Check (S3) |

**Lesart:** A und D sind abgedeckt, B ist ein Runner-Loch, C ist das einzige Feld, das auch nach dieser
Spec offen bleibt — und deshalb nicht „mitgeschlossen" werden darf.

**Präzisierung zu D (gemessen, `scripts/lib/consistency/context_caps.py:34-61`):** die vier Budget-Checks
**detektieren** zuverlässig, aber drei von ihnen werden in Phase 0 als WARNING emittiert
(`SPEC_SEVERITY` sagt für `context.over-hard-cap` ERROR, `PHASE1_PROMOTED` enthält ihn nicht). „Abgedeckt"
heißt in dieser Matrix daher **Detektion**, nicht **hartes Gate** — der Close-Kommentar darf es nicht als
rotes Gate verkaufen (R6-Analogie). Eine Eskalation ist nicht Teil dieser Spec (N8), aber benannt.

## Datenfluss

```
agents/1-generic/**/*.md  ──iter_role_templates()──┐   (eine Discovery-Wahrheit, discovery.py)
agents/2-platform/*.md ────────────────────────────┤
config/ai-providers.yaml ──── Provider-Literale ───┤
config/template-rubric-baseline.yaml ─ Baseline ───┤
                                                   ▼
                                    Consistency-Module (scripts/lib/consistency/)
                                    ├─ template_rubric.py       → templates.rubric / -baseline-missing   (neu)
                                    ├─ template_size.py         → templates.size-lines / -bytes           (neu)
                                    ├─ template_audit_evidence.py → templates.audit-evidence-*            (neu)
                                    ├─ provider_literals.py     → templates.provider-literal / -allow-dead
                                    └─ (28 bestehende Module)
                                                   │
                    ┌──────────────────────────────┼───────────────────────────────┐
                    ▼                              ▼                               ▼
       consistency-check.py (Runner)      sync_pipeline.py:2604-2620       pytest-Guards
       rc 1 bei ERROR; --strict           report-only, fail-soft            (Rotfähigkeit, ACs)
       = sync.py --validate/--check       rc 0 (ERROR → sync.log)
                    │
                    ▼
       docs/audits/template-<datum>-<slug>.md   ← Audit-Nachweis (Mensch: template-auditor)
       <!-- template-audit: corpus=sha256:… templates=98 roles=97 date=… -->
                    │
                    └──► corpus_digest() vergleicht Inventar → templates.audit-evidence-stale
```

| Stufe | Eingang | Transformation | Ausgang | Fehlerpfad |
|---|---|---|---|---|
| 1 Discovery | `agents/**` | `iter_role_templates`, `corpus_digest` | Rollen + Digest | `DiscoveryError` (laut, nicht still) |
| 2 Prüfung | Templates + Configs | Consistency-Module | `Finding`-Liste | Modul-Exception → Runner bricht ab (laut) |
| 3 Runner | Findings | `consistency-check.py` / `sync_pipeline` | rc + Report / `sync.log` | ERROR → rc 1 (Runner) bzw. `--check` rc 1 |
| 4 Nachweis | Audit-Lauf | `template-auditor.md` §2/§6 | `docs/audits/template-*.md` | fehlt → WARNING |
| 5 Rückkopplung | Nachweis + Inventar | `corpus_digest`-Vergleich | `templates.audit-evidence-stale` | WARNING, `--strict` → rc 1 |

## Optionen (bewertet)

### (a) Rubrik-Lint: sofort scharf vs. batchweise (G1)

| Variante | Pro | Contra | Bewertung |
|---|---|---|---|
| **(a1) `strict=True` sofort, ohne Baseline** | ein Zeile-Fix, maximale Schärfe | die sechs Regeln sind **implementiert**; bei leerem Allowlist werden 588 Paare zu XPASS → 588 Fehlschläge auf einen Schlag; niemand kann daraus ableiten, was zu tun ist; Drift-Gefahr („rot, dann `-W ignore`") | **abgelehnt** |
| **(a2) `strict=True` + gemessene Baseline-Datei + Schrumpf-Ratchet** | rotfähig **ab Tag 1** für jede neue Verletzung; Bestand wird nicht versteckt, sondern **gezählt** und gepinnt; Generator macht die Zahl reproduzierbar; Reviewer sieht jede Vergrößerung im Diff | ein Generator-Lauf + eine Daten-Datei mehr; die Baseline-Zahl ist eine Messung, kein Entwurf (darf nicht geraten werden) | **gewählt** (D1) |
| **(a3) batchweise: Allowlist pro Batch füllen, xfail behalten** | kein Rot-Schock | genau der heutige Zustand mit Etikett; ein implementierter Check bleibt beliebig lange blind; #885 wäre nicht schließbar | **abgelehnt** |

### (b) Größen-Grenze: WARNING vs. ERROR (G5)

| Variante | Pro | Contra | Bewertung |
|---|---|---|---|
| **(b1) WARNING mit gepinnter Trefferzahl** | kein Bestand wird über Nacht rot; `--strict` als Eskalation vorhanden; Pin verhindert schleichende Aufweichung | Projekte, die nie `--strict` fahren, sehen nur Warnungen | **gewählt** (D2) |
| (b2) ERROR sofort | erzwingt Progressive Disclosure | 300 Zeilen ist eine **Heuristik** aus einer Rollen-Prosa, nicht aus einem ADR; ein ERROR würde bestehende Rollen ohne Beschluss blockieren | **abgelehnt** (kann später per neuer Entscheidung kommen, Q3) |
| (b3) Nur Prosa (Status quo) | null Aufwand | G5 bleibt; der Rollentext behauptet eine Prüfung, die es nicht gibt | **abgelehnt** |

### (c) Audit-Nachweis: Check vs. Doku-Konvention (G6)

| Variante | Pro | Contra | Bewertung |
|---|---|---|---|
| (c1) reine Doku-Konvention („nach `docs/audits/` schreiben") | null Code | nicht prüfbar; genau der heutige Zustand mit anderem Wortlaut; G6 bleibt | **abgelehnt als alleinige Lösung** |
| **(c2) Ort + Kind + zwei WARNING-Checks über einen Inventar-Digest** | Abwesenheit und Veraltung sind sichtbar; Digest über **Namen** bleibt stabil bei Textänderungen; Nachweis bleibt ein Mensch-Artefakt (kein LLM im Gate) | drei Registrierungsstellen (Kind), ein Digest-Helper, WARNING-Rauschen nach jeder Inventaränderung | **gewählt** (D5) |
| (c3) Nachweis als **ERROR**-Gate | maximaler Zwang | jede neue Rolle würde den Sync blockieren, bis jemand auditiert — Kopplung von Inventar-Änderung und Audit-Termin | **abgelehnt** (N8) |
| (c4) Ablage in `docs/analysis/` (Kind `analysis`, kein Enum-Eingriff) | keine Schema-/Enum-Änderung | semantisch falsch (ein Audit ist kein Analyse-Dokument); die Klasse `audits` bliebe unbenutzbar | **abgelehnt** (D5-Nebenentscheidung) |

### (d) Runner-Parität: Modul- vs. Funktions-Ebene

| Variante | Pro | Contra | Bewertung |
|---|---|---|---|
| **(d1) Modul-Ebene + begründete Exempt-Tabelle** | 49 Module, ~17 Exempt-Zeilen; fängt G3 exakt; billig zu reviewen; kein Import/keine Ausführung im Test | ein Modul mit 8 Funktionen, von denen 1 registriert ist, gilt als „registriert" (Grobkorn) | **gewählt** (D4) |
| (d2) Funktions-Ebene (89 `check_*`) | präzise | ~30 Ausnahmen, davon viele reine Helfer (`check_duplicate_role_stems` in `check_discovery`, `se_cascade.check_*` mit Inventar-Argument) → die Exempt-Liste wäre größer als der Nutzen und würde selbst zur Wartungslast | **abgelehnt** |
| (d3) Laufzeit-Instrumentierung (Runner zählt ausgeführte Checks) | beweist **Ausführung** | Eingriff in beide Runner + Sync-Pfad; Verhalten (report-only, fail-soft) müsste mitgeändert werden — größer als der Nutzen | **abgelehnt** (R3) |

## Entscheidungen (ADR-Kurzform)

| ID | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| **D1** | G1: implementierte Regeln, leerer Allowlist, `strict=False` | Rubrik wird **Check** (`templates.rubric`) + **Baseline-Datei** + Schrumpf-Pin; `xfail` entfällt (Option a2) | Ab Tag 1 rotfähig für neue Verletzungen; Bestand ist gezählt statt versteckt; Generator (`--write`) ist der einzige Vergrößerungspfad |
| **D2** | G5: 300/20 KB nur Prosa | Größe wird **WARNING**-Check mit gepinnter Trefferzahl (Option b1) | Kein Bestand blockiert; Eskalation über `--strict`; ERROR bleibt eine spätere, begründete Entscheidung (Q3) |
| **D3** | G3: Check existiert, läuft nur in pytest | `templates.provider-literal` wird im **Runner** registriert (root-Block, nicht per-Datei) | Sync/CLI sehen Provider-Leaks; Sync-Ende bleibt report-only (keine Doppelquelle) |
| **D4** | G3 mechanisch: niemand merkt den nächsten Ausfall | **Modul-Paritäts-Guard** mit begründeter Exempt-Tabelle (Option d1) | 17 Module werden einmalig triagiert; ein künftiger Check kann nicht mehr unbemerkt pytest-only bleiben |
| **D5** | G6: `docs/audits/` fehlt, Kind `template` existiert nicht | Ort `docs/audits` (bestehende Klasse) + Kind `template` (3 Registrierungsstellen) + zwei WARNING-Checks über **Inventar**-Digest (Option c2) | Nachweis wird prüfbar, ohne dass Inhaltsänderungen ihn entwerten; `CLASS_REGISTRY` bleibt bei 23 |
| **D6** | G7: `<= 8` gegen `== 0` | Deckel **löschen**, exakt 0 asserten, Rückfallpfad dokumentiert (IC-8) | Ein Assert, eine Wahrheit; ein neuer Literal macht genau einen Test rot |
| **D7** | G4: drei widerlegte Lückensätze in der Rolle | §4 wird auf **gemessenen** Stand ersetzt (Scope vollständig, Phrasen aus Config, echte Grenzen: report-only/fail-soft/exempt) + Matrix in der Doku, Rolle verlinkt (IC-7) | Die Rolle lehrt kein falsches Misstrauen mehr; die Matrix hat genau eine Heimat |
| **D8** | F-06 + G7 zeigen Allowlist-Missbrauch | **Keine** neue Allowlist; Eintrag `mammouth-expert` bekommt eigene Begründung; neuer Check `templates.provider-literal-allow-dead` (WARNING) | Tote Ausnahmen werden sichtbar; der strukturelle Umzug von F-06 bleibt offen (Q6, eigenes Issue) |
| **D9** | G8: Issue-Text driftet gegen Code | Kein Code-Fix; der **Close-Kommentar** trägt die Korrektur (gemessene Zahlen + Check-IDs) | #885 wird „durch Tooling ersetzt" geschlossen, nicht durch ein neues Audit |

## Umsetzungs-Schnitt S1–S5

Reihenfolge begründet: S1 räumt die zwei Defekte ab, die **falsches Grün** erzeugen können (F-11 still,
Deckel tot) und keine neue Schnittstelle brauchen. S2 macht das größte Loch sichtbar (G3) und nagelt es
mechanisch fest (G3-Rückfall). S3 und S4 sind die zwei „Prosa wird Check"-Scheiben (G5, G1), S3 zuerst,
weil es ohne Generator und ohne Datenformat auskommt. S5 ist die Nachweis-/Doku-Scheibe (G6, G4) und
setzt voraus, dass alle Check-IDs existieren, die sie dokumentiert.

**Gesamt: L — 22 handgeschriebene Dateien (14 bestehend + 8 neu)**, in fünf Scheiben mit 26
Datei-Berührungen (3+4+3+4+12; `scripts/consistency-check.py` 4×,
`tests/test_template_integrity_checks.py` 2×). **0 generierte Artefakte, 0 Template-Inhaltsänderungen
außer `template-auditor.md`.**

### S1 (S, 3 Dateien) — Falsches Grün abstellen (IC-2, IC-8)

1. `scripts/lib/file_affinity.py` — IC-2 (`_iter_project_files` projekt-relativ, `_relative_path`-Skip)
2. `tests/test_file_affinity.py` — IC-2 (zwei neue Tests, der zweite ist die rote Vorlage)
3. `tests/test_meta_doctor_role.py` — IC-8 (Konstante löschen, `== 0`, Kommentar `:283` entfernen)

### S2 (M, 4 Dateien) — Provider-Literal in den Runner + Paritäts-Guard (IC-3, IC-4)

1. `scripts/consistency-check.py` — IC-3 (Import + Aufruf im root-Block, neben `:310`)
2. `tests/test_consistency_runner_parity.py` **neu** — IC-4 (AST-Guard, `RUNTIME_EXEMPT` mit 17
   triagierten Zeilen; `provider_literals` fällt durch 1. heraus)
3. `tests/test_template_integrity_checks.py` — IC-3 (`templates.provider-literal-allow-dead`-Tests:
   lebender Eintrag → 0, toter Eintrag → 1 WARNING)
4. `config/active-set-references.yaml` — IC-3 (eigene Begründungszeile am `mammouth-expert`-Eintrag
   + F-06-Verweis; **kein** neuer Eintrag)

### S3 (M, 3 Dateien) — Größe wird gemessen (IC-5)

1. `scripts/lib/consistency/template_size.py` **neu** — IC-5 (`MAX_TEMPLATE_LINES`, `MAX_TEMPLATE_BYTES`,
   `check_template_size`, `templates.size-unreadable`)
2. `scripts/consistency-check.py` — IC-5 (Registrierung im root-Block)
3. `tests/test_template_integrity_checks.py` — IC-5 (zwei Schwellen-Fixtures + Trefferzahl-Pin, Zahl in
   dieser Scheibe **gemessen**)

### S4 (M, 4 Dateien) — Rubrik rotfähig (IC-1)

1. `scripts/lib/consistency/template_rubric.py` **neu** — IC-1 (Regeln unverändert übernommen,
   `measure_violations`, `load_baseline`, `check_template_rubric`, `--write` mit `BaselineShrinkRefused`)
2. `config/template-rubric-baseline.yaml` **neu** — IC-1 (Generator-Lauf; `measured`, `templates`,
   sortierte `entries`)
3. `scripts/consistency-check.py` — IC-1 (Registrierung; `templates.rubric` + `-baseline-missing`)
4. `tests/test_template_rubric_lint.py` — IC-1 (Regel-Unit-Tests bleiben, `xfail` entfällt,
   `test_baseline_only_shrinks`, `test_baseline_entries_are_real`, `test_baseline_can_fail`)

### S5 (L, 12 Dateien) — Audit-Nachweis + Rolle + Doku (IC-6, IC-7, IC-1-Doku)

1. `scripts/lib/artifact_locations.py` — IC-6 (`ALL_KINDS` 20→21, `audits`-Kinds + `template`)
2. `config/project-config.schema.json` — IC-6 (Enum `:4310` + `"template"`)
3. `scripts/lib/discovery.py` — IC-6 (`corpus_digest`, stdlib `hashlib`, leaf-Modul bleibt leaf)
4. `scripts/lib/consistency/template_audit_evidence.py` **neu** — IC-6 (drei IDs, jüngster gültiger Block)
5. `scripts/consistency-check.py` — IC-6 (Registrierung)
6. `tests/test_template_audit_evidence.py` **neu** — IC-6 (missing/stale/unreadable/mehrere Blöcke;
   `validate_kind("template","audits")`; `len(CLASS_REGISTRY) == 23` bleibt)
7. `agents/1-generic/template-auditor.md` — IC-7 (§2 Nachweis-Ort in Platzhalterform, §3.9
   Check-Verweis, **§4 ersetzt**, §6 kanonischer Report-Satz mit `kind: template`)
8. `tests/test_template_auditor_role.py` **neu** — IC-7 (fünf Textkontrakte)
9. `docs/audits/template-2026-12-14-885-residual.md` **neu** — IC-6 (erster Nachweis: Ergebnis eines
   echten `template-auditor`-Laufs zum Umsetzungszeitpunkt, `template-audit`-Block mit gemessenem Digest)
10. `docs/guides/features/consistency-check.md` — IC-7 (Spalte `Läuft in`, sechs neue IDs)
11. `docs/INDEX.md` — nur was der `doc-index-check` für `docs/audits/` verlangt (Sektion/Zähler); die
    `specs`-Zeile **dieser Spec** gehört zur Spec-Auslieferung, nicht zu S5
12. `CHANGELOG.md` — Fähigkeit (Rubrik rotfähig, Runner-Parität, Größen-Check, Audit-Nachweis)

## Acceptance Criteria

Jedes AC nennt die ICs, die es beobachtet, und ist ohne Netz und ohne Git-Schreibzugriff prüfbar.
„Rot-Beweis" = der Test ist **vor** der zugehörigen Änderung nachweislich rot (Reihenfolge im Plan).

1. **AC-1 (IC-2 — Dot-Vorfahre bricht die Indexierung nicht):** *Given* ein Fixture-Projekt unter
   `tmp_path/".dotparent"/proj` mit zwei `.py`-Dateien, *when* `_iter_project_files(".py")` läuft,
   *then* werden **beide** Dateien geliefert (vor dem Fix: 0). Rot-Beweis.
   Prüfung: `python3 -m pytest tests/test_file_affinity.py -q -k dot_directory`.
2. **AC-2 (IC-2 — Dot-Verzeichnis **im** Projekt bleibt ausgeschlossen):** *Given* `proj/.hidden/pkg.py`
   und `proj/pkg.py`, *when* der Symbol-Index gebaut wird, *then* ist `pkg` indexiert und die Datei
   unter `.hidden/` nicht; `_INDEX_SKIP_DIRS`-Ausschluss (`external/`, `venv/`) verhält sich gleich.
   Prüfung: dito, `-k skip`.
3. **AC-3 (IC-8 — eine Wahrheit, kein toter Deckel):** *Given* `tests/test_meta_doctor_role.py`,
   *when* die Datei gelesen wird, *then* existiert `_MANAGER_PROVIDER_LITERAL_BASELINE` **nicht** mehr
   (`grep -c` = 0), die Assertion lautet `assert hits == []`, und
   `python3 -m pytest tests/test_meta_doctor_role.py tests/test_template_integrity_checks.py -q` ist grün.
   Ist die Messung ≠ 0, greift IC-8-Rückfall (Plan-Stopp).
4. **AC-4 (IC-3 — Provider-Literal über die CLI sichtbar):** *Given* ein Fixture-Root mit
   `config/ai-providers.yaml` und `agents/1-generic/a.md` = `Read .acme/rules` (Muster aus
   `tests/test_template_integrity_checks.py:156-162`), *when*
   `python3 scripts/consistency-check.py --root <fixture> --json` läuft, *then* enthält der Report ein
   Finding `templates.provider-literal` mit Severity ERROR und rc ist 1; auf dem echten Repo ist rc 0
   (heute gemessen: `check_provider_literal(ROOT) == []`, `:223`). Rot-Beweis (vor IC-3: kein Finding, rc 0).
5. **AC-5 (IC-4 — Paritäts-Guard fängt den Rückfall):** *Given*
   `tests/test_consistency_runner_parity.py`, *when* der IC-3-Import temporär entfernt wird, *then* ist
   der Test rot mit `provider_literals` in der Meldung; *when* `RUNTIME_EXEMPT` einen Eintrag ohne
   Begründung oder für ein nicht existierendes Modul enthält, *then* rot. Prüfung: der Test selbst
   (Rot-Beweis dokumentiert im Plan), `python3 -m pytest tests/test_consistency_runner_parity.py -q`.
6. **AC-6 (IC-4 — Exempt-Tabelle vollständig):** *Given* die 49 Check-Module, *when* der Guard läuft,
   *then* gilt für jedes Modul: registriert **oder** exempt mit nicht-leerer Begründung; die Zahl der
   Exempt-Zeilen ist gepinnt auf **16** (M4 nennt 17 Module in keinem Runner; `provider_literals` fällt
   durch IC-3 heraus). Der Pin wird in S2 gegen die dann tatsächlich gemessene Zahl gesetzt — weicht sie
   von 16 ab, ist M4 zu korrigieren, nicht der Pin.
7. **AC-7 (IC-5 — Größe ist ein Check, nicht Prosa):** *Given* drei Fixtures (300 Zeilen, 301 Zeilen,
   20 481 Bytes), *when* `check_template_size` läuft, *then* 0 / 1×`templates.size-lines` /
   1×`templates.size-bytes`, jeweils Severity WARNING; auf dem echten Repo ist die Trefferzahl auf den
   in S3 gemessenen Wert gepinnt.
8. **AC-8 (IC-1 — die Rubrik kann rot werden):** *Given* ein Fixture-Template mit 161-Zeichen-
   `description` (Regel R1) und ohne Baseline-Eintrag, *when* der parametrisierte Lauf startet, *then*
   **scheitert** der Test (kein `skip`, kein `xfail`); derselbe Fall **mit** Baseline-Eintrag wird
   `skip(baseline)`. Prüfung: `python3 -m pytest tests/test_template_rubric_lint.py -q`, inkl.
   `test_baseline_can_fail`. Rot-Beweis.
9. **AC-9 (IC-1 — Baseline ist gemessen, schrumpfbar, fail-closed):** *Given*
   `config/template-rubric-baseline.yaml`, *when* geprüft wird, *then* enthält sie `schema: 1`,
   `measured`, `templates: 98` (gemessen, Anhang A M1) und je Eintrag `rule`+`role`; jede Zeile
   erscheint in `measure_violations()`; `len(entries)` ist als Literal gepinnt und **gleich** der
   Anzahl in der Datei (jede Vergrößerung ist damit eine Diff-Zeile im Test); fehlt die Datei, meldet
   der Runner `templates.rubric-baseline-missing` (ERROR).
   Prüfung: `python3 -m pytest tests/test_template_rubric_lint.py -q`,
   `python3 scripts/consistency-check.py --json`.
10. **AC-10 (IC-1 — Rubrik ist im Runner):** *Given* `python3 scripts/consistency-check.py --json` auf
    dem echten Repo, *when* der Report gruppiert wird, *then* existiert die Check-Familie
    `templates.rubric` (INFO-Einträge für Baseline-Paare) und **kein** ERROR dieser Familie; eine
    neu eingefügte, nicht gebaselinete Verletzung im Fixture erzeugt ERROR und rc 1. Prüfung: dito.
11. **AC-11 (IC-6 — Audit-Nachweis ist prüfbar):** *Given* drei Zustände (kein `template-*`-Dokument /
    Dokument mit veraltetem `corpus` / Dokument mit aktuellem `corpus`), *when* der Evidence-Check läuft,
    *then* `templates.audit-evidence-missing` / `-stale` / 0 Findings; jeweils Severity WARNING.
    Prüfung: `python3 -m pytest tests/test_template_audit_evidence.py -q`.
12. **AC-12 (IC-6 — Kind `template` ist registriert, Klasse unverändert):** *Given* `ALL_KINDS`,
    *when* gezählt wird, *then* 21 Werte inkl. `template`; `validate_kind("template", "audits")` liefert
    `"template"`, `validate_kind("template", "reviews")` wirft; `len(CLASS_REGISTRY) == 23` bleibt; das
    Schema validiert eine Config mit `classes.audits.defaults.kind: template` und lehnt es ohne den
    Enum-Eintrag ab; `doc-index-check` (via `sync.py --validate`) ist für `docs/audits/` grün.
    Prüfung: `python3 -m pytest tests/test_artifact_locations_*.py tests/test_template_audit_evidence.py -q`.
13. **AC-13 (IC-7 — die Rolle behauptet keine falsche Lücke):** *Given*
    `agents/1-generic/template-auditor.md`, *when* der Text geprüft wird, *then* enthält er **nicht** die
    drei widerlegten Sätze (Negativ-Asserts), enthält aber `report-only`, `fail-soft`, `RUNTIME_EXEMPT`,
    `{{ARTIFACT_AUDITS_DIR}}`, `kind: template`, beide Größen-Check-IDs und die vier deutschen
    Dispatch-Phrasen (`delegier`, `beauftrag`, `übergib`, `weise`); jede in der Rolle genannte Check-ID
    existiert in Code oder Doku-Tabelle; `check_artifact_locations` meldet für diese Datei **kein**
    `artifact-locations.literal-path`. Prüfung: `python3 -m pytest tests/test_template_auditor_role.py -q`.
14. **AC-14 (IC-7 — Matrix hat genau eine Heimat):** *Given*
    `docs/guides/features/consistency-check.md`, *when* die Tabelle `## Checks im Detail` geparst wird,
    *then* hat sie die Spalte `Läuft in` mit Werten aus {`Runner`, `Sync-Ende`, `pytest`, `Hook`} und
    enthält die sechs IDs `templates.rubric`, `templates.size-lines`, `templates.size-bytes`,
    `templates.audit-evidence-missing`, `templates.audit-evidence-stale`,
    `templates.provider-literal-allow-dead`; `agents/1-generic/template-auditor.md` enthält **keine**
    eigene Kopie der Matrix (nur den Verweis). Prüfung: `test_template_auditor_role.py` + `grep`.
15. **AC-15 (Gesamtzustand nach S5):** *Given* den Arbeitsbaum nach S5, *when*
    `python3 scripts/sync.py --validate` läuft, *then* rc 0; `python3 scripts/consistency-check.py
    --strict` ist grün (der frische Audit-Nachweis aus S5.9 ist nicht stale); `python3 -m pytest
    tests/test_template_*.py tests/test_consistency_runner_parity.py tests/test_template_auditor_role.py
    -q` ist grün; `docs/INDEX.md` enthält genau eine Zeile für diese Spec und der `specs`-Zähler ist
    konsistent.

## Offene Fragen + Risiken

### Offene Fragen (jeweils mit Default)

| ID | Frage | Default / Antwort |
|---|---|---|
| **Q1** | Was genau sind F-02/F-03 im Issue-Verlauf, und sind sie wirklich behoben? | In dieser Rolle **nicht lesbar** (kein `gh`). Default: der Close-Kommentar behauptet **keine** F-Nummern, sondern nur verifizierte Check-Zustände; die Zuordnung F-Nr → Guard macht ein Mensch beim Schließen (Prüfschritt im Plan). |
| **Q2** | Wie groß ist die Rubrik-Baseline (Anzahl tolerierter (rule, role)-Paare)? | **Nicht gemessen** (kein Bash/pytest in dieser Rolle). Default: S4 generiert sie, `templates: 98` ist gemessen, die Zahl der Einträge wird in S4 gemessen und gepinnt. Erwartung: deutlich > 0, weil R2/R4 kanonische Abschnitte verlangen, die nicht jede Rolle trägt. |
| **Q3** | Wie viele Templates liegen über 300 Zeilen / 20 KB? | **Nicht gemessen**. Default: S3 misst und pinnt; ist die Zahl 0, bleibt der Check trotzdem (Regressionsschutz) und eine spätere ERROR-Eskalation ist billig. |
| **Q4** | Digest über Inhalte oder über das Inventar? | **Entschieden (D5):** nur **Inventar** (sortierte `rel_source` + Zählwerte). Grund: Inhalts-Digest würde jeden Template-Edit zum „stale Audit" machen und die Warnung wertlos. |
| **Q5** | Sollen die 16 verbleibenden runner-fremden Module registriert werden? | Nein in diesem Slice (N7). Sie bekommen eine Exempt-Zeile mit Begründung; eine Registrierung ist je Modul eine eigene Entscheidung (Hook-Kontext, Admin-UI-Kontext, SE-Kontext). |
| **Q6** | Wird F-06 (`agents/1-generic/mammouth-expert.md` im generischen Layer) in diesem Slice behoben? | Nein (N4/D8). Der Eintrag bekommt eine eigene Begründung + Dead-Allowlist-Check; der Umzug/Abbau ist ein eigener Slice (Template-Inventar + Pins + Goldens). |
| **Q7** | Braucht `docs/audits/` eine eigene `## audits`-Sektion in `docs/INDEX.md`? | Offen; entscheidet der `doc-index-check` (`check_doc_index_for_project`) beim ersten Dokument. Default: der Check entscheidet, nicht diese Spec. |
| **Q8** | Soll `templates.rubric` dauerhaft INFO-Findings für jedes Baseline-Paar melden (98 Dateien × 6 Regeln = Rauschen im Report)? | Default: **eine** INFO-Zeile je Regel mit Zähler (`"R4: 37 baseline-tolerated roles"`) statt einer Zeile je Paar — Determinismus und Report-Lesbarkeit; endgültige Form beim Umsetzen (AC-10 prüft die Familie, nicht die Anzahl). |

### Risiken

- **R1 (Rot-Schock in S4):** mit `strict=True` und unvollständiger Baseline wären es bis zu 588
  XPASS-Fehler. Minderung: der Generator-Lauf ist **Schritt 1** von S4 (Baseline vor Testumbau), und
  `test_baseline_entries_are_real` erzwingt, dass Baseline und Messung deckungsgleich sind.
- **R2 (G7 könnte falsch diagnostiziert sein):** wenn der Manager doch > 0 Treffer hat, ist nicht der
  Deckel tot, sondern der 0-Assert falsch. Minderung: IC-8-Rückfall — Implementierung stoppt, Plan wird
  mit Messwert neu bewertet; **kein** stiller neuer Deckel.
- **R3 (Paritäts-Guard als Prozessbremse):** ein neuer Check in einem Hook-Modul wäre sofort „rot", bis
  jemand eine Exempt-Zeile schreibt. Minderung: die Exempt-Zeile ist eine Zeile mit Begründung, kein
  Umbau; die Alternative (d3) wäre teurer. Bewusst akzeptiert.
- **R4 (WARNING-Rauschen nach Inventaränderung):** jede neue Rolle macht den Audit-Nachweis `stale`.
  Minderung: WARNING statt ERROR (D5), `--strict` nur wo gewollt; die Doku nennt die Konsequenz
  ausdrücklich (IC-7).
- **R5 (Schema-Enum ist ausgelieferte Schnittstelle):** `config/project-config.schema.json` geht an
  Konsumentenprojekte. Die Änderung ist **additiv** (ein Enum-Wert), bricht keine bestehende Config;
  `tests/test_artifact_locations_schema.py` (jsonschema) muss grün bleiben.
- **R6 (Close-Kommentar mit falscher Zahl):** die Issue-Baseline „87 generic" ist überholt. Minderung:
  der Entwurf nennt ausschließlich gemessene Zahlen (98 / 18, Anhang A M1/M3) und markiert die
  Baseline als überholt.
- **R7 (Doku-Drift der Check-Liste):** die Tabelle in `docs/guides/features/consistency-check.md` ist
  heute von **keinem** Test gepinnt (0 Treffer für den Dateinamen in `tests/`). Minderung: AC-14 pinnt
  die sechs neuen IDs; eine vollständige Doc↔Code-Parität bleibt offen (Kandidat für Dimension C).
- **R8 (Drei von acht Lücken sind Doku):** die Gefahr ist, dass G4/G8 als „erledigt" gelten, sobald der
  Text umformuliert ist. Minderung: AC-13 prüft den **Text gegen die Config** (Phrasen, IDs), AC-15
  prüft den Gesamtzustand; der Close-Kommentar nennt Check-IDs, nicht Absichten.
- **R9 (Literal-Pfad-Falle in der eigenen Änderung):** `docs/audits` ist ein Write-Position-Literal
  (`artifact_locations.py:92-96`); ein naiver Satz „schreibe nach `docs/audits/…`" macht die Datei, die
  den Audit dokumentiert, sofort rot. Minderung: IC-6/IC-7 schreiben `{{ARTIFACT_AUDITS_DIR}}` vor,
  AC-13 prüft, dass `check_artifact_locations` für die Datei kein `literal-path` meldet.

## Close-Strategie für #885

**Schließbar nach S1–S5 (als „durch Tooling ersetzt"):**

| Teil von #885 | Warum schließbar | Beleg nach Umsetzung |
|---|---|---|
| Dimension **A** (implizite Delegation) | vollständig durch Guard + zwei ERROR-Checks abgedeckt, inkl. 2-platform und deutscher Phrasen | `tests/test_no_role_routes_in_templates.py`, `active-set.dangling-dispatch`, `handoff.target-role-missing` |
| Dimension **D** (Kompression) | Duplikat-Ratchet + vier Budget-Checks + neuer Größen-Check | `MAX_DUPLICATE_LINES`/`MAX_DUPLICATE_OCCURRENCES`, `context.{over-hard-cap,over-soft-cap,near-hard-cap,agent-description-budget}`, `model-routing.prompt-budget`, `templates.size-lines`/`-bytes` |
| Dimension **B** (Provider-Leaks) | Check läuft jetzt im Runner **und** in pytest; Allowlist gegen tote Einträge geprüft | `templates.provider-literal`, `templates.provider-literal-allow-dead` |
| Rubrik (Teil von **C**) | rotfähig, Baseline gemessen, nur schrumpfbar | `templates.rubric`, `config/template-rubric-baseline.yaml`, `test_baseline_can_fail` |
| Nachweisbarkeit des Audits | Ort + Kind + zwei Checks; der nächste Audit ist ein Auftrag, kein Ritual | `docs/audits/template-*.md`, `templates.audit-evidence-missing`/`-stale` |
| Rolle als Sicherheitsnetz | §4 beschreibt den gemessenen Stand statt dreier widerlegter Lücken | `tests/test_template_auditor_role.py` |

**Läuft als neues Issue weiter (nicht mitgeschlossen):**

1. **„Template-Präzision (Dimension C, Rest)"** — Wortschärfe/Redundanz jenseits der sechs Rubrik-Regeln,
   Abschnittsreihenfolge, „Text sagt dasselbe wie Config", vollständige Doc↔Code-Parität der
   Check-Tabelle (R7). Kein Tooling vorhanden; braucht eigene Regeln (Rubrik R12+ oder LLM-unterstützter
   Lauf mit definierter Ausgabe).
2. **F-06** (`agents/1-generic/mammouth-expert.md` im generischen Layer) — strukturelle Bereinigung
   (Umzug in `2-platform` auf `provider-expert`-Basis, Pins, Goldens), bewusst aus N4 ausgeklammert.
3. **F-07…** (falls der Issue-Verlauf weitere offene F-Nummern führt) — Zuordnung beim Schließen
   anhand Q1; jede, die nicht durch einen der oben genannten Checks abgedeckt ist, wandert in (1).

**Entwurf für den Close-Kommentar** (erst nach S1–S5 einstellen; Zahlen gemessen 2026-12-14):

> Dieser Audit ist nicht mehr als Dokument nötig — er ist Tooling geworden, und das Tooling ist jetzt
> selbst prüfbar. Abgedeckt und **rotfähig**: implizite Delegation über
> `tests/test_no_role_routes_in_templates.py` (Scope inkl. `agents/2-platform` und `rules/2-platform`,
> deutsche Dispatch-Phrasen aus `config/active-set-references.yaml`) plus `active-set.dangling-dispatch`
> und `handoff.target-role-missing` (beide ERROR); Kompression über `tests/test_template_line_duplication.py`
> (17 / 172), `context.{over-hard-cap,over-soft-cap,near-hard-cap,agent-description-budget}`
> (Detektion; `over-hard-cap` läuft in Phase 0 als WARNING),
> `model-routing.prompt-budget` und neu `templates.size-lines` / `templates.size-bytes` (300 Zeilen / 20 KB,
> bisher nur Prosa in `template-auditor.md`). Provider-Leaks sind nicht mehr pytest-only:
> `templates.provider-literal` läuft im Runner (`consistency-check.py`), `templates.provider-literal-allow-dead`
> prüft die Allowlist auf tote Ausnahmen, und `tests/test_consistency_runner_parity.py` verhindert den
> nächsten stillen Ausfall. Die Rubrik prüft nicht mehr ins Leere: `templates.rubric` läuft gegen die
> gemessene, nur schrumpfende `config/template-rubric-baseline.yaml` (`xfail(strict=False)` ist entfernt).
> Der Audit-Lauf selbst ist nachweisbar: `docs/audits/template-<datum>-*.md` mit Inventar-Digest, geprüft
> durch `templates.audit-evidence-missing` / `-stale`. Offen bleibt allein Dimension „Präzision"
> (Wortschärfe/Redundanz jenseits der sechs Rubrik-Regeln) — dafür ist ein Folge-Issue angelegt; die
> Baseline dieses Issues („beta.1 / 87 generic + 18 platform") ist überholt (gemessen: 98 Templates in
> `agents/1-generic`, 18 in `agents/2-platform`).

## Anhang A — Messungen und Anker (Arbeitsbaum 2026-12-14)

| ID | Größe | Wert | Methode / Quelle |
|---|---|---|---|
| M1 | Templates in `agents/1-generic` | **98** (+3 `_`-Dateien) | gemessen 2026-12-14 in `docs/specs/2026-12-13-domain-subfolders-820-spec.md:649-657` (AC-1, gleicher Tag) — in dieser Rolle **nicht** neu gezählt (kein Bash) |
| M2 | Check-Module / `def check_*` in `scripts/lib/consistency` | **49 Module** (51 `.py` minus `__init__.py`, `report.py`) / **89 Funktionen** | gemessen: `grep -c '^def check_'` = 89; Verzeichnis-Listing = 51 Dateien |
| M3 | Templates in `agents/2-platform` | **18** Dateien (19 `name:`-Treffer, weil `sharkord-docker.md:107` ein zweites Frontmatter einbettet) | gemessen: `grep '^name: ' agents/2-platform` |
| M4 | Module in **keinem** Runner | **17** (gemessen durch Abgleich der 49 Module gegen die Importe in `consistency-check.py:46-90`, `sync_pipeline.py:2604-2620`, `cli_commands.py:891,1039`): `checkpoint_tracking, dispatch_tool_contract, foreign_frontmatter_keys, hook_drift, hook_known_tool_names, hook_target, ledger_drift, mcp_tool_domains, orchestrator_strict, provider_literals, runtime_gate_status, se_cascade, shared_skills, surface_content, surface_profiles, surface_tool_names, surface_verification` | hergeleitet (Abgleich), nicht durch Ausführung bestätigt |
| M5 | Aufrufstellen in `consistency-check.py` | **37** | gemessen: `grep -c 'check_[a-z_]*('` |
| M6 | Rubrik-Parameter | **588** = 6 Regeln (`:22`) × 98 Templates | abgeleitet aus M1 und `RULES` |
| M7 | Templates > 300 Zeilen bzw. > 20 KB | **nicht gemessen** | kein Bash/pytest in dieser Rolle; S3/S4 messen und pinnen |
| M8 | Rubrik-Baseline-Größe | **nicht gemessen** | s. Q2 |
| M9 | `ALL_KINDS` / `CLASS_REGISTRY` | **20** / **23** (Klasse 23 gepinnt in `tests/test_artifact_locations_resolver.py:53`) | gemessen: `artifact_locations.py:93-98`, `:164-166` |
| M10 | Duplikat-Ratchets | **17** Zeilen / **172** Vorkommen | gemessen: `tests/test_template_line_duplication.py:38,50` |
| M11 | Allowlist `provider_literal_allow` | **4** Einträge, keine Neuzugänge in dieser Spec | gemessen: `config/active-set-references.yaml:40-45` |

Anker-Referenz: siehe Abschnitt „Trace-Anker" am Dokumentende.

## Trace-Anker

- `spec-id: SPEC-template-conformity-residual-885`
- Datei: `docs/specs/2026-12-14-template-conformity-residual-885-spec.md`
- Issue: **#885** (Rest-Scope; Close erst nach S1–S5). Verwandt: #820 (Discovery-Wahrheit, `spec-id:
  SPEC-domain-subfolders-820`), #267 (Closing-Summary-Vertrag), #1186 (Artefakt-Matrix),
  #1573/#820-IC-8 (Scanner-Scope), #1155 (Exit-Code-Politik `--check`).
- Ein Plan referenziert `**Spec:** docs/specs/2026-12-14-template-conformity-residual-885-spec.md` und
  diesen `spec-id`; die Umsetzung startet erst mit `Status: APPROVED` im Header dieser Datei.
