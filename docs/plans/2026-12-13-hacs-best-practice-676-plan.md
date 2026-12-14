# HACS-Best-Practice-Lücken (#676) Implementation Plan

> Status: APPROVED (2026-12-13) — Freigabe durch den User erteilt (User-Entscheidung 2026-12-13).
> Rev. 2 (2026-12-13): Faktenprüfung eingearbeitet — mypy statt pyright, Brand-Assets als Pflicht, `hacs.json`-Semantik, `icons.json`-Struktur.
> Rev.: 2 (2026-12-13) · Issue: #676 · Klassifikation: **L (Bounded)** = 3 PR-Scheiben à **M**
> Basis: `agent-meta` v2.0.0-beta.17 (`VERSION:1`, `README.md:3`); Arbeitsbaum-Stand 2026-12-13.
> Ein Basis-Commit-SHA ist aus dieser Plan-Runtime nicht ermittelbar (keine Git-Werkzeuge); alle
> Zeilenanker dieses Plans wurden am Arbeitsbaum gegengelesen.

**Goal:** Die acht HACS-Best-Practice-Lücken aus #676 in den bestehenden Stack einziehen — `runtime_data` als
Primärmuster mit `hass.data` als Cross-Entry-Index, IQS-Abdeckungsmatrix, Brand-Assets + Publish-Pfad,
`EntityCategory`/`icons.json`, gestaffelte Harness-Wahl, ausführbares Lint und Repairs außerhalb der
Migration — rein als additiv gepinnte Textänderung in Rule, fünf `hacs-*`-Agenten und einem Template.

**Architecture:** `rules/2-platform/hacs-integration-development.md` bleibt die einzige Regel-Wahrheit
(Single Source, gerendert als lazy Skill `integration-development`); die fünf `agents/2-platform/hacs-*.md`
tragen je eine Always-on-Zeile mit Verweis auf den Skill (kein Volltext-Duplikat, R5);
`templates/docs/RELEASE_PROCESS.hacs.md` trägt die Publish-Checkliste. `platform-configs/hacs.defaults.yaml`
und alle `scripts/lib/`-Registrierungen bleiben unverändert (D3/IC-6) — es entsteht **kein** neuer
Platzhalter. Regressionsschutz sind Marker-/Zähl-Pins in `tests/test_platform_hacs_preset.py` und additive
Tokens im Szenario `49-hacs-entity-naming`.

**Tech Stack:** Markdown/YAML (Regel-, Agenten- und Template-Text), pytest (bestehende Suite, Tier-2-Muster),
Bash-Szenario-Asserts, `sync.py` (dry-run/validate), `doc-index-check`.

**Spec:** `docs/specs/2026-12-13-hacs-best-practice-676-spec.md` — `spec-id: SPEC-hacs-best-practice-676`

## Ausführungs-Gate (bindend, vor jedem Task)

- **Gate 1 — Spec-Approval:** Gate 1 ist erfüllt — die Spec trägt `Status: APPROVED` (2026-12-13,
  User-Entscheidung); die Fakten-Vorbehalts-Tabelle bleibt als historischer Nachweis.
- **Gate 2 — Fakten-Vorbehalte:** Kein Task behandelt eine offene HA/HACS-Fremdaussage als verifiziert.
  Die Spec führt Q1–Q10; jeder betroffene Task trägt seine Faktenprüfung als **Vorbedingung**:
  | Vorbehalt | Vorbedingung für Task | Default, falls die Prüfung nicht stattfindet |
  |---|---|---|
  | Q1 (IQS-Regelnamen/Stufen) | verifiziert (2026-12-13, Spec Anhang A/B) — Vorbedingung P3-T2 | Regelzeilen nur im verifizierten 54er-Satz (20/10/21/3), keine Zeile „unverifiziert"; `(Freigabe-Vorbehalt)` nur für Zeilen ohne Framework-Abdeckung |
  | Q2 (`pyright` vs. `mypy --strict`) | verifiziert (mypy) — Vorbedingung P3-T3/P3-T5 | `CODE_CONVENTIONS+` bleibt unverändert (nennt bereits `mypy --strict`) |
  | Q3 (Brand-Assets Pflicht) | verifiziert (Pflicht für die HACS-Action) — Vorbedingung P2-T2, P2-T3, P2-T4 | zwei Wege: lokales `brand/icon.png` (ab HA 2026.3 vorrangig) oder brands-Repo-Listung; `custom_integrations/` legacy |
  | Q4 (`hacs.json`-Key-Semantik) | P2-T2 | Keys als „optional, projektabhängig" ohne Werteempfehlung |
  | Q5 (`IssueError`) | P3-T4 | nur mit Marker `(unverifiziert)`, nie als Pflicht |
  | Q6 (`icons.json`-Keypfad) | verifiziert (2026-12-13, Spec Anhang B/S8) — Vorbedingung P1-T3 erledigt | Struktur `default`/`state`/`range` belegt; kein `(Freigabe-Vorbehalt)` am Block |
  | Q7 (Harness-Version/`asyncio_mode`) | P3-T3, P3-T5 | Harness ohne Versionspin, keine Dep-Pflicht |
  | Q8/Q9/Q10 (DoD-Kategorie, `LINT_COMMAND`, Key-Kombination) | — (kein Task) | außerhalb dieses Slices; AC-10 prüft die Abwesenheit |
- **Gate 3 — Kein Doppelaufwand:** Der Rest-Scope der Spec ist bindend. Bereits umgesetzt und **nicht**
  erneut zu schreiben: `_attr_has_entity_name`/`_attr_translation_key`/Literal-Verbot,
  `suggested_object_id`-Pinning, `strings.json`-Master + `translations/*.json`, Repair-Issue im
  Migrations-Fehlerpfad. Kein Task fasst diese Bereiche inhaltlich an.

## Global Constraints

- **Text-only:** keine Änderung an `scripts/lib/`, `config/project-config.schema.json`,
  `config/rules-presets.yaml`, `platform-configs/hacs.defaults.yaml` (D3/IC-6, AC-10).
- **Kein neuer Platzhalter** `{{LINT_COMMAND}}` und kein neuer `platform.hacs.*`-Key; die Rule behält
  H1 `# HACS Integration Development`, kein Frontmatter und genau die fünf `{{platform.hacs.*}}`-Platzhalter
  (`tests/test_platform_hacs_preset.py:488-497`).
- **Geschützte Abschnitte, byte-gleich:** `## Release-Naming-Best-Practice` (`:402-425`, 6-Zeilen-Pin
  `:547-561`), Migrations-Rezept-Code-Fence, `## Test-Trick: pytest ohne Home-Assistant-Installation`
  (`:580-626`, `_FAKE_MODULES` bleibt genau 1×).
- **Reviewer-Struktur:** Gates 1–11 (`:17-27`) behalten Nummer und Inhalt; neue Gate-Zeilen ausschließlich
  **nach** `:27`; F1–F6 (`:29-36`) unverändert; die F4-Zeile bleibt genau 1× (`:1098-1104`).
- **Jede neue Aussage bekommt genau einen Marker** in `tests/test_platform_hacs_preset.py` (D7); Szenario-49-
  Tokens nur additiv, die bestehenden Token-Listen (`:28`, `:34`) und der AST-Check (`:38-101`) bleiben wörtlich.
- **Vorbehalts-Marker sind Pflichttext:** `(Freigabe-Vorbehalt)` für nicht abgedeckte IQS-Zeilen,
  `(unverifiziert)` für `IssueError`. Kein Satz macht daraus eine Pflicht. Der `icons.json`-Block trägt seit
  der Q6-Verifikation (2026-12-13, Spec Anhang B/S8) keinen Vorbehalts-Marker mehr.
- **Ein Commit pro Task**, Conventional Commits, Englisch, erste Zeile ≤ 72 Zeichen; Tests grün vor dem Commit.
- Nach jeder Textänderung `python3 scripts/sync.py --dry-run` fehlerfrei; vor dem Task-Commit
  `python3 scripts/sync.py --validate`.
- pytest mit `--basetemp=/var/tmp/agent-meta-pytest`; Szenarien mit `SCENARIO_PROFILE=dev`.
- Ein Branch je PR-Scheibe: `feat/hacs-best-practice-676-pr1`, `-pr2`, `-pr3` (Branch-Guard).
- Keine Worktree-Isolation; alle Änderungen im Projektverzeichnis.

## File Structure

Zählung: **17 Scheiben-Zeilen über 10 eindeutige Dateien**. Die Spec schätzt „14–16 Dateien (PR 1 ≈ 5,
PR 2 ≈ 5, PR 3 ≈ 6)"; die Abweichung ist genau eine Zeile: `agents/2-platform/hacs-developer.md` wird
zusätzlich in PR 2 geführt, weil AC-3 (`brand/` im Architektur-Baum) sonst in keinem PR erreichbar wäre
(die Spec listet den Agenten nur in PR 1, der `brand/`-Text entsteht aber erst in PR 2).

**PR 1 — Architektur-Wahrheit + i18n-Rest (5 Zeilen)**

- Modify `rules/2-platform/hacs-integration-development.md` — IC-1: zwei Regelzeilen (`runtime_data`
  typisiert, `hass.data[DOMAIN]` als Cross-Entry-Index) statt der alten Entry-Registry-Zeile `:87`;
  Debugging-Punkt 7 (`:647`) nennt beide Muster. IC-3.3/3.4: `_attr_entity_category`-Regelzeile in der
  Namenslokalisierungs-Tabelle (`:157-159`) und `icons.json`-Skelett nach dem `strings.json`-Block. → AC-1, AC-6
- Modify `agents/2-platform/hacs-developer.md` — IC-5.1: `runtime_data` als Primärmuster an `:50`, `:91`, `:102`
  (Wortlaut identisch zu IC-1). → AC-2
- Modify `agents/2-platform/hacs-code-reviewer.md` — IC-5.3: Gate 9 um `runtime_data` ergänzt; neue Gate-Zeile
  für `EntityCategory` nach `:27`. → AC-2, AC-6
- Modify `tests/test_platform_hacs_preset.py` — IC-7: additive Marker-Pins in einer neuen Klasse
  `TestTier2HacsBestPractice676` (Muster `TestTier2ReleaseNamingBlock`, `:537-586`). → AC-1, AC-2, AC-6, AC-11
- Modify `tests/scenarios/asserts/49-hacs-entity-naming.sh` — IC-7: additive Tokens in der Skill-Token-Schleife
  (`:28`). → AC-12

**PR 2 — Brand-Assets + Publish (6 Zeilen)**

- Modify `rules/2-platform/hacs-integration-development.md` — IC-2: Workflow-Schritt 4 (`:36-37`) nennt
  Brand-Assets; Meta-Dateien-Skelett (`:427-461`) erhält `brand/icon.png`; `hacs.json`-Fence (`:434-440`)
  erhält die freigegebenen optionalen Keys; neuer Unterabschnitt „Publish-Checkliste" nach `:425`. → AC-3, AC-4
- Modify `agents/2-platform/hacs-developer.md` — IC-5.2: Architektur-Baum (`:62-81`) enthält `brand/` und
  `icons.json`; Meta-Dateien-Zeile (`:49`) nennt `brand/`. → AC-3
- Modify `agents/2-platform/hacs-release.md` — IC-5.5: eine Zeile in `## HACS Release-Regeln` (`:13-20`) mit
  Verweis auf die Skill-Publish-Checkliste. → AC-4
- Modify `agents/2-platform/hacs-devops-engineer.md` — IC-5.5: eine Zeile in `## HACS CI-Pflichten` (`:13-19`),
  die `brand/icon.png` und „echtes Release statt Tag" als CI-Prüfpunkt führt. → AC-3, AC-4
- Modify `templates/docs/RELEASE_PROCESS.hacs.md` — IC-8: Pre-Release-Checkliste (`:62-68`) erhält ausführbares
  Lint-Kommando und `brand/icon.png`-Zeile; `:52-60` und alle Platzhalter bleiben unverändert. → AC-12
- Modify `tests/test_platform_hacs_preset.py` — IC-7: Marker-Pins für PR 2 in derselben neuen Klasse. Der
  Marker `brand/icon.png` wird hier und nicht im Szenario gepinnt, weil die Spec `49-hacs-entity-naming.sh`
  nur in PR 1 und PR 3 führt (siehe O-2). → AC-3, AC-4, AC-11

**PR 3 — IQS-Matrix + Testharness + Lint + Repairs (6 Zeilen)**

- Modify `rules/2-platform/hacs-integration-development.md` — IC-3.1/3.2: neuer Abschnitt
  `## Integration Quality Scale — Abdeckung` zwischen `:105` und `:107`; IC-4: Harness-Entscheidungstabelle im
  Test-Abschnitt, `lint`-Job im CI-Fence, `pyproject.toml`-Snippet, neuer Abschnitt „Repairs und
  Issue-Registry" nach `:400`. → AC-5, AC-7, AC-8, AC-9
- Modify `agents/2-platform/hacs-tester.md` — IC-5.4: Harness-Zeile in `## HACS Test-Strategie` (`:17`);
  Migrationsmatrix (`:24-39`) unverändert. → AC-7
- Modify `agents/2-platform/hacs-devops-engineer.md` — IC-5.5: Lint-Job als CI-Pflicht neben `:15-16`. → AC-8
- Modify `tests/test_platform_hacs_preset.py` — IC-7: Marker-Pins für PR 3 inkl. IQS-Tabellen-Parser und
  `yaml.safe_load`-Job-Assert. → AC-5, AC-7, AC-8, AC-9, AC-10, AC-11
- Modify `tests/scenarios/asserts/49-hacs-entity-naming.sh` — IC-7: additive Tokens für Harness/Lint/Repairs. → AC-12
- Modify `docs/INDEX.md` — R7/AC-12: Zeilen für Spec und Plan in `## specs` (`:235-248`-Muster) und
  `## plans` (`:81-111`-Muster). → AC-12

**Bewusst unverändert:** `platform-configs/hacs.defaults.yaml`, `config/project-config.schema.json`,
`scripts/lib/platform.py`, `scripts/lib/config.py`, `scripts/lib/consistency/placeholders.py`,
`config/rules-presets.yaml`, `tests/test_platform_hacs_preset.py:378-399`, `:1098-1104`.

---
pipeline_stages:
  implement: 1
---

Stage-Zuordnung: `implement` startet bei `P1-T1`; alle weiteren Tasks laufen im selben Implement-Slot,
sequenziell je PR-Scheibe (die Reihenfolge steht in `Depends on:` und in der Ownership-Disziplin der
Self-Review). Der Agent-Tier je Task steht in der Tabelle „Agent-Tier je Task".

## Agent-Tier je Task

| Task | Umfang | Tier | Agent |
|---|---|---|---|
| P1-T1 | neue Tier-2-Klasse, ~20 Marker-Asserts | M | `developer` |
| P1-T2 | zwei Regelzeilen + Debugging-Punkt in 651-Zeilen-Rule | M | `developer` |
| P1-T3 | Regelzeile + `icons.json`-Skelett (Q6 verifiziert) | M | `developer` |
| P1-T4 | drei Always-on-Zeilen in zwei Agenten | M | `developer` |
| P1-T5 | Slice-Verifikation, Statuszeile | S | `junior-developer` |
| P2-T1 | Marker-Pins PR 2 | M | `developer` |
| P2-T2 | vier Teilkontrakte mit Q3/Q4-Vorbehalt | L | `senior-developer` |
| P2-T3 | Architektur-Baum-Zeilen | S | `junior-developer` |
| P2-T4 | je eine Agenten-Zeile in zwei Dateien | S | `junior-developer` |
| P2-T5 | zwei Checklisten-Zeilen im Template | S | `junior-developer` |
| P2-T6 | Slice-Verifikation, Statuszeile | S | `junior-developer` |
| P3-T1 | Marker-Pins PR 3 inkl. Tabellen-Parser und YAML-Assert | L | `senior-developer` |
| P3-T2 | IQS-Matrix mit Fundstellen und Vorbehalten (Q1) | L | `senior-developer` |
| P3-T3 | Harness-Tabelle, CI-Lint-Job, `pyproject`-Snippet | M | `developer` |
| P3-T4 | Repairs-Abschnitt mit `IssueError`-Vorbehalt (Q5) | M | `developer` |
| P3-T5 | je eine Agenten-Zeile in zwei Dateien | S | `junior-developer` |
| P3-T6 | additive Tokens, zwei Index-Zeilen, Abschlussverifikation | S | `junior-developer` |

---

### Task P1-T1: Marker-Pins für PR 1 (Red-Phase)

**Files:** Modify `tests/test_platform_hacs_preset.py`; Modify `tests/scenarios/asserts/49-hacs-entity-naming.sh`
**Interfaces:** IC-7. Produces: neue Klasse `TestTier2HacsBestPractice676` im Modul `tests/test_platform_hacs_preset.py`
mit den Tests `test_req534_tier2_rule_architektur_names_runtime_data_and_index`,
`test_req534_tier2_rule_drops_entry_registry_wording`,
`test_req534_tier2_rule_debugging_point7_names_both_patterns`,
`test_req534_tier2_rule_has_entity_category_rule_row`,
`test_req534_tier2_rule_has_icons_json_skeleton`,
`test_req534_tier2_developer_anchor_names_runtime_data`,
`test_req534_tier2_reviewer_gate9_names_runtime_data`,
`test_req534_tier2_reviewer_has_entity_category_gate`;
Consumes: Modul-Globals `_HACS_RULE`, `_HACS_CODE_REVIEWER`, `_HACS_DEVELOPER`, `_REPO_ROOT`; Muster
`TestTier2ReleaseNamingBlock` (`:537-586`) und Abschnitts-Cut `section.split("\n## ", 1)[0]` (`:552-553`).
**Depends on:** Gate 1 (Spec APPROVED) · **Parallel:** —

- [ ] Step 1: `test_req534_tier2_rule_architektur_names_runtime_data_and_index` schreiben: der Abschnitt
      `## Eiserne Regeln`/`### Architektur` enthält `runtime_data`, `ConfigEntry[` und eine zweite Regelzeile mit
      `hass.data` **und** dem Wort `Index`.
- [ ] Step 2: `test_req534_tier2_rule_drops_entry_registry_wording` als Negativ-Assert schreiben: die Zeile
      beginnt nicht mehr mit `| Entry-Registry in`.
- [ ] Step 3: `test_req534_tier2_rule_debugging_point7_names_both_patterns` schreiben: Debugging-Punkt 7
      (`## Debugging-Checkliste`) nennt `runtime_data` **und** `hass.data`.
- [ ] Step 4: `test_req534_tier2_rule_has_entity_category_rule_row` schreiben: die Namenslokalisierungs-Tabelle
      enthält `_attr_entity_category` sowie `config` und `diagnostic`.
- [ ] Step 5: `test_req534_tier2_rule_has_icons_json_skeleton` schreiben: nach dem `translations`-Skelett steht
      ein `icons.json`-Block mit `entity.<platform.` und `"default"`; der Test pinnt seit der Q6-Verifikation,
      dass kein `(Freigabe-Vorbehalt)` mehr am Block steht (erledigt, Spec Anhang B/S8).
- [ ] Step 6: `test_req534_tier2_developer_anchor_names_runtime_data` und
      `test_req534_tier2_reviewer_gate9_names_runtime_data` schreiben: je Datei `runtime_data` ≥ 1×, Gate-9-Zeile
      enthält `runtime_data`; `test_req534_tier2_reviewer_has_entity_category_gate` prüft eine Gate-Zeile mit
      `_attr_entity_category` **nach** der Gate-11-Zeile und unveränderte Gate-Nummern 1–11.
- [ ] Step 7: In `tests/scenarios/asserts/49-hacs-entity-naming.sh` den Token `runtime_data` additiv in die
      bestehende Skill-Token-Schleife (`:28`) aufnehmen; `:34` und den AST-Block (`:38-101`) nicht anfassen.
- [ ] Step 8: `python3 -m pytest tests/test_platform_hacs_preset.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → rot (die acht neuen Tests scheitern, die Bestandspins bleiben grün); `SCENARIO_PROFILE=dev
      tests/scenarios/run.sh 49` → rot am neuen Token.
- [ ] Step 9: Commit `test: pin hacs architecture and entity-category contracts`.

**Acceptance:** AC-1 (Negativ-Assert), AC-2, AC-6 (Testanteil), AC-11, AC-12 (Szenario-Red-Beleg).

### Task P1-T2: `runtime_data` als Primärmuster in der Rule (IC-1)

**Files:** Modify `rules/2-platform/hacs-integration-development.md`
**Interfaces:** IC-1. Produces: zwei Regelzeilen im Tabellenformat
`| Regel | Begründung | Fehlerklasse bei Verstoß |` — (1) „Entry-Daten pro Entry in `entry.runtime_data`
(typisiert: `type MyConfigEntry = ConfigEntry[MyData]`)", Fehlerklasse „untypisierter Zugriff,
`AttributeError`/`None` nach Reload"; (2) „`hass.data[DOMAIN]` nur als Cross-Entry-Registry/Services-Index",
Fehlerklasse „Services finden keine Daten, wenn der Index fehlt"; Debugging-Punkt 7 (`:647`) nennt beide.
Consumes: bestehende Tabelle in `### Architektur` (`:83-89`), Regelzeilen-Format der Nachbarabschnitte.
**Depends on:** P1-T1 · **Parallel:** —

- [ ] Step 1: Regelzeile `:87` durch die zwei Zeilen aus IC-1 ersetzen; Nachbarzeilen der Tabelle unverändert.
- [ ] Step 2: Debugging-Punkt 7 (`:647`) auf beide Muster umschreiben; `hass.data` erscheint nicht mehr als
      einzige Antwort.
- [ ] Step 3: `python3 -m pytest tests/test_platform_hacs_preset.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → `test_req534_tier2_rule_architektur_names_runtime_data_and_index`, `..._drops_entry_registry_wording`,
      `..._debugging_point7_names_both_patterns` grün, Bestandspins (`:547-561`, `:488-497`) grün.
- [ ] Step 4: `python3 scripts/sync.py --dry-run` fehlerfrei.
- [ ] Step 5: Commit `docs: teach runtime_data as primary entry storage`.

**Acceptance:** AC-1.

### Task P1-T3: `EntityCategory` + `icons.json` in der Rule (IC-3.3/3.4)

**Files:** Modify `rules/2-platform/hacs-integration-development.md`
**Interfaces:** IC-3.3/3.4. Produces: neue Regelzeile in der Namenslokalisierungs-Tabelle (`:157-159`) —
`_attr_entity_category` für `config`/`diagnostic`-Entities, Fehlerklasse „Konfig-/Diagnosewerte erscheinen als
normale Entities, IQS-Silber-Regel `entity-category` verfehlt"; Mini-Skelett `icons.json` direkt nach dem
`strings.json`/`translations`-Block mit `entity.<platform>.<translation_key>.default`, Wert als
`"default": "mdi:..."` — Keypfad verifiziert (Q6, Spec Anhang B/S8). Consumes: Tabelle `:157-159`,
`strings.json`-Skelett `:493-546`; Faktenprüfung Q6 abgeschlossen.
**Depends on:** P1-T2 · **Parallel:** PG-P1-A (mit P1-T4)

- [ ] Step 1: Vorbedingung Q6 — **erledigt (2026-12-13, Spec Anhang B/S8):** Keypfad
      `entity.<platform>.<translation_key>` mit Pflicht-`default`, optional `state`/`range`; der Block bleibt
      strukturell und trägt keinen Vorbehalts-Marker.
- [ ] Step 2: `_attr_entity_category`-Regelzeile ergänzen; die sechs bestehenden Naming-Zeilen unverändert.
- [ ] Step 3: `icons.json`-Skelett als eigener Unterabschnitt nach dem `translations`-Block einfügen; der
      `strings.json`-Fence bleibt byte-gleich.
- [ ] Step 4: `python3 -m pytest tests/test_platform_hacs_preset.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → `..._has_entity_category_rule_row`, `..._has_icons_json_skeleton` grün.
- [ ] Step 5: `python3 scripts/sync.py --dry-run` fehlerfrei.
- [ ] Step 6: Commit `docs: document entity category and icons.json`.

**Acceptance:** AC-6 (Rule-Anteil).

### Task P1-T4: Always-on-Anker in `hacs-developer` und `hacs-code-reviewer` (IC-5.1/5.3)

**Files:** Modify `agents/2-platform/hacs-developer.md`; Modify `agents/2-platform/hacs-code-reviewer.md`
**Interfaces:** IC-5.1/5.3. Produces: in `hacs-developer.md` `runtime_data` als Primärmuster an `:50`
(Setup-Architektur-Zeile), `:91` (eiserne Architektur-Regel) und `:102` (Debugging) — Wortlaut identisch zu
IC-1, je mit Verweis „Details: Skill `integration-development`"; in `hacs-code-reviewer.md` Gate 9 (`:25`) um
`runtime_data` ergänzt und eine neue Gate-Zeile `_attr_entity_category` (`config`/`diagnostic`) nach `:27`.
Consumes: finale Formulierung aus P1-T2/P1-T3; Gate-Tabelle `:15-27`; F1–F6 `:29-36`.
**Depends on:** P1-T2 · **Parallel:** PG-P1-A (mit P1-T3)

- [ ] Step 1: `hacs-developer.md:50`, `:91`, `:102` auf `runtime_data`-Primärmuster + Index-Zusatz umstellen
      (eine Zeile je Fundstelle, kein Volltext-Duplikat).
- [ ] Step 2: `hacs-code-reviewer.md` Gate 9 um `runtime_data` ergänzen; neue Gate-Zeile direkt nach Gate 11
      einfügen, Gates 1–11 und F1–F6 byte-gleich lassen.
- [ ] Step 3: `python3 -m pytest tests/test_platform_hacs_preset.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → `..._developer_anchor_names_runtime_data`, `..._reviewer_gate9_names_runtime_data`,
      `..._reviewer_has_entity_category_gate`, `..._reviewer_f4_requires_await_for_migration` (`:1098`) grün.
- [ ] Step 4: `python3 scripts/sync.py --dry-run` fehlerfrei.
- [ ] Step 5: Commit `docs: align hacs agents with runtime_data and entity category`.

**Acceptance:** AC-2, AC-6 (Reviewer-Anteil).

### Task P1-T5: PR-1-Abschluss (Verifikation)

**Files:** Modify `docs/plans/2026-12-13-hacs-best-practice-676-plan.md`
**Interfaces:** Produces: Status-/Fortschrittszeile für PR 1 im Plan; Consumes: alle PR-1-Tasks.
**Depends on:** P1-T3, P1-T4 · **Parallel:** —

- [ ] Step 1: `python3 -m pytest tests/test_platform_hacs_preset.py tests/test_platform_defaults_yaml.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 2: `python3 scripts/sync.py --dry-run` und `python3 scripts/sync.py --validate` → rc 0.
- [ ] Step 3: `SCENARIO_PROFILE=dev tests/scenarios/run.sh 49` → `ASSERT OK (49-hacs-entity-naming)`.
- [ ] Step 4: Plan-Status auf `PR 1 complete` setzen; Commit `docs: close plan slice 1 for hacs best practices`.

**Acceptance:** AC-11, AC-12 (Szenario), AC-10 (Regressionslauf ohne Config-Änderung).

### Task P2-T1: Marker-Pins für PR 2 (Red-Phase)

**Files:** Modify `tests/test_platform_hacs_preset.py`
**Interfaces:** IC-7. Produces: Tests `test_req534_tier2_rule_workflow_step4_names_brand_assets`,
`test_req534_tier2_rule_meta_skeleton_has_brand_dir`,
`test_req534_tier2_rule_hacs_json_lists_approved_optional_keys`,
`test_req534_tier2_rule_keeps_iot_class_manifest_only_sentence`,
`test_req534_tier2_rule_has_publish_checklist`,
`test_req534_tier2_developer_tree_has_brand_and_icons`,
`test_req534_tier2_release_agent_references_publish_checklist`,
`test_req534_tier2_release_process_checklist_has_executable_lint`. Consumes: Abschnitts-Cut-Muster
(`:552-553`), `hacs.json`-Fence-Extraktion per Regex, `_HACS_RELEASE_PROCESS`-Pfad über `_REPO_ROOT`.
**Depends on:** P1-T5 · **Parallel:** —

- [ ] Step 1: `..._workflow_step4_names_brand_assets` und `..._meta_skeleton_has_brand_dir` schreiben:
      `brand/icon.png` im Workflow-Schritt 4 und im Meta-Dateien-Skelett.
- [ ] Step 2: `..._hacs_json_lists_approved_optional_keys` schreiben: der `hacs.json`-Fence enthält weiterhin
      `name`, `render_readme`, `homeassistant` **und** mindestens einen freigegebenen Issue-Key
      (`hide_default_branch`, `zip_release`, `filename`, `country`, `persistent_directory`, Mindest-`hacs`-Version).
- [ ] Step 3: `..._keeps_iot_class_manifest_only_sentence` schreiben: der Satz „`iot_class` gehört **nur** ins
      `manifest.json`" bleibt wörtlich vorhanden; `..._has_publish_checklist` prüft die Marker `description`,
      `topics`, `my.home-assistant.io`, `brand/icon.png`.
- [ ] Step 4: `..._developer_tree_has_brand_and_icons` (Architektur-Baum `:62-81`) und
      `..._release_agent_references_publish_checklist` schreiben.
- [ ] Step 5: `..._release_process_checklist_has_executable_lint` schreiben: `templates/docs/RELEASE_PROCESS.hacs.md`
      enthält in `## 5. Pre-Release-Checkliste` ein Zeilenpaar `ruff check` + `mypy --strict` und eine
      `brand/icon.png`-Zeile; die Aussage „NICHT aus `hacs.json`" (`:54-55`) bleibt enthalten.
- [ ] Step 6: `python3 -m pytest tests/test_platform_hacs_preset.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → acht neue Tests rot, Bestandspins grün.
- [ ] Step 7: Commit `test: pin hacs brand asset and publish contracts`.

**Acceptance:** AC-3, AC-4 (Testanteil), AC-11.

### Task P2-T2: Brand-Assets, `hacs.json`-Optionen und Publish-Checkliste in der Rule (IC-2)

**Files:** Modify `rules/2-platform/hacs-integration-development.md`
**Interfaces:** IC-2. Produces: (1) Workflow-Schritt 4 (`:36-37`) nennt „Brand-Assets (`brand/icon.png`)" als
Meta-Datei von Tag 1; (2) Skelett (`:427-461`) erhält einen Verzeichnis-Block
`custom_components/<domain>/brand/icon.png`; (3) `hacs.json`-Fence (`:434-440`) erhält die optionalen Keys mit
dem Hinweis „optional, projektabhängig" (`name` Pflicht, `homeassistant` Minimalversion unverändert);
(4) neuer Unterabschnitt „Publish-Checkliste" nach `:425` mit Repo-Description, Topics,
`my.home-assistant.io`-Badge, echtem Release, `brand/icon.png`, `iot_class` **nicht** in `hacs.json`.
Consumes: `## Release-Naming-Best-Practice` bleibt als Abschnittsgrenze unberührt; `manifest.json`-Fence `:446-458`.
**Depends on:** P2-T1 · **Parallel:** —

- [ ] Step 1: Vorbedingung Faktenprüfung Q4 (menschliche Freigabe der Key-Semantik); Q3 ist verifiziert
      (Brand-Assets sind Pflicht für die HACS-Action); Keys als „optional, siehe HACS-Doku" ohne Werteempfehlung.
- [ ] Step 2: Workflow-Schritt 4 und Skelett um `brand/icon.png` erweitern.
- [ ] Step 3: `hacs.json`-Fence um die freigegebenen Keys erweitern; `name` bleibt Pflichtzeile,
      `render_readme`/`homeassistant` bleiben; kein Key wird als Pflicht dargestellt.
- [ ] Step 4: Unterabschnitt „Publish-Checkliste" einfügen — ausschließlich nach `:425`, damit der
      Release-Naming-Abschnitt und der 6-Zeilen-Pin unberührt bleiben.
- [ ] Step 5: `python3 -m pytest tests/test_platform_hacs_preset.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → fünf Rule-Tests grün, `test_req534_tier2_rule_has_release_naming_section_with_six_rules` (`:547`) grün.
- [ ] Step 6: `python3 scripts/sync.py --dry-run` fehlerfrei.
- [ ] Step 7: Commit `docs: add brand assets and publish checklist`.

**Acceptance:** AC-3 (Rule-Anteil), AC-4.

### Task P2-T3: `brand/` und `icons.json` im Architektur-Baum (IC-5.2)

**Files:** Modify `agents/2-platform/hacs-developer.md`
**Interfaces:** IC-5.2. Produces: `## HACS Architecture` (`:62-81`) führt
`custom_components/<domain>/brand/icon.png` und `icons.json` neben `strings.json`/`translations/`; die
Meta-Dateien-Zeile (`:49`) nennt `brand/` (eine Zeile, Verweis auf den Skill). Consumes: Wortlaut aus P2-T2.
**Depends on:** P2-T2 · **Parallel:** PG-P2-A (mit P2-T4, P2-T5)

- [ ] Step 1: Architektur-Baum um `brand/icon.png` und `icons.json` ergänzen; bestehende Baumzeilen unverändert.
- [ ] Step 2: Meta-Dateien-Zeile `:49` um `brand/` ergänzen, ohne den `hacs.json`-Pflicht-Hinweis zu verändern.
- [ ] Step 3: `python3 -m pytest tests/test_platform_hacs_preset.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → `..._developer_tree_has_brand_and_icons` grün.
- [ ] Step 4: `python3 scripts/sync.py --dry-run` fehlerfrei; Commit `docs: show brand assets in hacs developer tree`.

**Acceptance:** AC-3 (Agenten-Anteil).

### Task P2-T4: Publish-Anker in `hacs-release` und `hacs-devops-engineer` (IC-5.5)

**Files:** Modify `agents/2-platform/hacs-release.md`; Modify `agents/2-platform/hacs-devops-engineer.md`
**Interfaces:** IC-5.5. Produces: in `hacs-release.md` (`## HACS Release-Regeln`, `:13-20`) eine Zeile mit
Verweis auf die Skill-Publish-Checkliste (Description, Topics, Badge, echtes Release); in
`hacs-devops-engineer.md` (`## HACS CI-Pflichten`, `:13-19`) eine Zeile, die `brand/icon.png` und „echtes
GitHub Release statt Tag" als Release-Voraussetzung führt. Consumes: Publish-Checkliste aus P2-T2.
**Depends on:** P2-T2 · **Parallel:** PG-P2-A (mit P2-T3, P2-T5)

- [ ] Step 1: `hacs-release.md` um die Publish-Verweiszeile ergänzen; die sechs Release-Naming-Zeilen (`:24-27`)
      und der 49-Sh-Marker `Umbenennung`/`💥` bleiben unverändert.
- [ ] Step 2: `hacs-devops-engineer.md` um die Release-Voraussetzungszeile ergänzen; `:15-18` unverändert.
- [ ] Step 3: `python3 -m pytest tests/test_platform_hacs_preset.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → `..._release_agent_references_publish_checklist` grün.
- [ ] Step 4: `python3 scripts/sync.py --dry-run` fehlerfrei; Commit `docs: reference publish checklist from hacs agents`.

**Acceptance:** AC-4 (Agenten-Anteil), AC-3 (CI-Prüfpunkt).

### Task P2-T5: Publish-Checkliste im Release-Template (IC-8)

**Files:** Modify `templates/docs/RELEASE_PROCESS.hacs.md`
**Interfaces:** IC-8. Produces: in `## 5. Pre-Release-Checkliste` (`:62-68`) wird „Linting ohne Fehler" zum
ausführbaren Kommando `ruff check . && mypy --strict`; zusätzliche Zeile „`brand/icon.png` vorhanden". Unverändert:
`## 4. HACS-Versions-Erkennung` (`:52-60`) inklusive „**NICHT** aus `hacs.json`" und die Platzhalter
`{{VERSION_FILE}}`, `{{VERSION_FIELD}}`, `{{CHANGELOG_FORMAT}}`, `{{VERSIONING}}`.
Consumes: Lint-Kommandowortlaut aus dem CI-Snippet (P3-T3 wird nachgezogen, siehe Risiko R-4).
**Depends on:** P2-T2 · **Parallel:** PG-P2-A (mit P2-T3, P2-T4)

- [ ] Step 1: Checklistenzeile `Linting ohne Fehler` durch das ausführbare Kommando ersetzen.
- [ ] Step 2: Zeile `brand/icon.png` vorhanden ergänzen; keine neuen Platzhalter einführen.
- [ ] Step 3: `python3 -m pytest tests/test_platform_hacs_preset.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → `..._release_process_checklist_has_executable_lint` grün.
- [ ] Step 4: `python3 scripts/sync.py --validate` rc 0 (Template-Variablen unverändert).
- [ ] Step 5: Commit `docs: make hacs release checklist executable`.

**Acceptance:** AC-12 (Template-Anteil).

### Task P2-T6: PR-2-Abschluss (Verifikation)

**PR 2 Status (2026-12-14):** PR 2 implementiert — P2-T1…P2-T5 abgeschlossen; 111 Tests grün in den fünf P2-Suites; Szenario 49 PASS; `sync.py --dry-run` rc 0, `--validate` rc 0; Version-Pins rebaselined (`hacs-developer.md` 1.3.5 → 2.1.0, `hacs-devops-engineer.md` 1.0.5 → 1.1.0, `hacs-release.md` 1.2.0 → 1.3.0, Test-Env-Baseline 2/30 Keys: `hacs/developer`, `hacs/devops-engineer`); Commit nicht ausgeführt.

**Files:** Modify `docs/plans/2026-12-13-hacs-best-practice-676-plan.md`
**Interfaces:** Produces: Statuszeile `PR 2 complete`; Consumes: alle PR-2-Tasks.
**Depends on:** P2-T3, P2-T4, P2-T5 · **Parallel:** —

- [ ] Step 1: `python3 -m pytest tests/test_platform_hacs_preset.py tests/test_platform_defaults_yaml.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 2: `python3 scripts/sync.py --dry-run` und `python3 scripts/sync.py --validate` → rc 0.
- [ ] Step 3: Plan-Status setzen; Commit `docs: close plan slice 2 for hacs best practices`.

**Acceptance:** AC-3, AC-4, AC-11, AC-12 (Validierung).

### Task P3-T1: Marker-Pins für PR 3 inkl. Tabellen- und YAML-Assert (Red-Phase)

**Files:** Modify `tests/test_platform_hacs_preset.py`
**Interfaces:** IC-7. Produces: Tests `test_req534_tier2_rule_has_iqs_matrix_with_sources`,
`test_req534_tier2_rule_harness_decision_table`,
`test_req534_tier2_rule_keeps_fake_module_section`,
`test_req534_tier2_validate_workflow_has_lint_job`,
`test_req534_tier2_rule_has_repairs_section`,
`test_req534_tier2_rule_never_requires_issue_error`,
`test_req534_tier2_tester_harness_line`,
`test_req534_tier2_devops_lint_obligation`. Consumes: `yaml.safe_load`-Fence-Muster der bestehenden
Fence-Tests (`:661-670`), Zähl-Muster des 6-Row-Pins (`:555-561`), `_FAKE_MODULES`-Zählung über die Rule.
**Depends on:** P2-T6 · **Parallel:** —

- [ ] Step 1: `..._has_iqs_matrix_with_sources` schreiben: Kopfzeile `| IQS-Regel |`, ≥ 7 Datenzeilen; jede
      Zeile mit `abgedeckt` hat eine nichtleere Fundstelle (`:NN` oder `Datei:NN`), jede Zeile ohne Fundstelle
      trägt `(Freigabe-Vorbehalt)`; die Regeln `config-flow`, `entity-unique-id`, `has-entity-name`,
      `runtime-data`, `test-before-configure`, `unique-config-entry` kommen vor.
- [ ] Step 2: `..._harness_decision_table` (Marker `pytest-homeassistant-custom-component`, `MockConfigEntry`,
      `enable_custom_integrations`, `asyncio_mode`) und `..._keeps_fake_module_section` (`## Test-Trick`
      existiert, `_FAKE_MODULES` genau 1×) schreiben.
- [ ] Step 3: `..._validate_workflow_has_lint_job` schreiben: der `validate.yml`-Fence wird per Regex
      extrahiert und mit `yaml.safe_load` geparst; die Jobs `validate-hacs` (`hacs/action`),
      `validate-hassfest` (`hassfest`) existieren unverändert und ein dritter Job enthält `ruff check`;
      der `pyproject`-Snippet enthält `[tool.ruff]` und `[tool.mypy]` (mit `strict`).
- [ ] Step 4: `..._has_repairs_section` schreiben: Marker `ir.async_create_issue`, `translation_key`,
      `issues`, `ir.async_delete_issue`; `..._never_requires_issue_error` prüft per Regex, dass jede
      `IssueError`-Nennung `(unverifiziert)` trägt und kein Satz `MUSS` mit `IssueError` kombiniert.
- [ ] Step 5: `..._tester_harness_line` und `..._devops_lint_obligation` schreiben (je eine Zeile mit
      Harness- bzw. Lint-Verweis in `hacs-tester.md`/`hacs-devops-engineer.md`).
- [ ] Step 6: `python3 -m pytest tests/test_platform_hacs_preset.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → acht neue Tests rot.
- [ ] Step 7: Commit `test: pin hacs iqs harness lint and repairs contracts`.

**Acceptance:** AC-5, AC-7, AC-8, AC-9 (Testanteil), AC-11.

### Task P3-T2: IQS-Abdeckungsmatrix in der Rule (IC-3.1/3.2)

**Files:** Modify `rules/2-platform/hacs-integration-development.md`
**Interfaces:** IC-3.1/3.2. Produces: neuer Abschnitt `## Integration Quality Scale — Abdeckung` zwischen
`## Eiserne Regeln` (endet `:105`) und `## Sprache, Namen & Identität` (`:107`), Tabelle
`| IQS-Regel | Stufe | Status im Framework | Fundstelle |` über den **54 verifizierten IQS-Regeln**
(Q1, Spec Anhang A/B); Status `abgedeckt` nennt je eine bestehende
Fundstelle derselben Datei (`### Flows` `:91-97`, Entities `:78`, `:157-159`, IC-1-Zeilen aus P1-T2,
`async_set_unique_id` in `agents/2-platform/hacs-developer.md:51`), Status `nicht abgedeckt` trägt wörtlich
`(Freigabe-Vorbehalt)` und keine Fundstelle (mind. `strict-typing`, `async-dependency`, `inject-websession`,
`devices`, `diagnostics`, `test-coverage > 95 %`); Pflicht-Regeln sind mind. `config-flow`,
`entity-unique-id`, `has-entity-name`, `entity-translations`, `runtime-data`, `test-before-configure`,
`unique-config-entry`; die Stufen-Zuordnung ist **verifiziert** (Q1): 54 Regeln = 20 Bronze / 10 Silver /
21 Gold / 3 Platinum — `entity-translations` = Gold, `test-coverage` = Silver mit **Review**-Prüfung
(kein Maschinen-Gate), `strict-typing` = Platinum mit `mypy`/`.strict-typing`/`py.typed`.
Consumes: bestehende Abschnittsüberschriften der Datei; Vorbedingung Faktenprüfung Q1.
**Depends on:** P3-T1 · **Parallel:** —

- [ ] Step 1: Vorbedingung Faktenprüfung Q1 ist erfüllt (verifiziert 2026-12-13, Spec Anhang A/B): 54 Regeln =
      20 Bronze / 10 Silver / 21 Gold / 3 Platinum; `entity-translations` = Gold, `test-coverage` = Silver mit
      **Review**-Prüfung (kein Maschinen-Gate), `strict-typing` = Platinum mit `mypy`/`.strict-typing`/`py.typed`.
      Der Marker `(Freigabe-Vorbehalt)` gilt nur noch für Zeilen, deren Abdeckung im Framework fehlt.
- [ ] Step 2: Abschnitt mit Tabellenkopf und ≥ 7 Datenzeilen einfügen; jede `abgedeckt`-Zeile erhält eine
      Fundstelle im selben Satzformat `:NN`.
- [ ] Step 3: Einleitungssatz: die Matrix **referenziert** bestehende Gates und dupliziert sie nicht; kein
      DoD-Flag, kein Gate (D1).
- [ ] Step 4: `python3 -m pytest tests/test_platform_hacs_preset.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → `..._has_iqs_matrix_with_sources` grün; `:547` (6-Row-Pin) und `:488-497` grün.
- [ ] Step 5: `python3 scripts/sync.py --dry-run` fehlerfrei; Commit `docs: add integration quality scale coverage matrix`.

**Acceptance:** AC-5.

### Task P3-T3: Harness-Entscheidungstabelle, Lint-Job und `pyproject`-Snippet (IC-4.1–4.3)

**Files:** Modify `rules/2-platform/hacs-integration-development.md`
**Interfaces:** IC-4.1–4.3. Produces: (1) dreizeilige Harness-Tabelle (`HA-freie Logik` → Fake-Package,
`Config-Flow / Migration / Repairs` → `pytest-homeassistant-custom-component` mit `MockConfigEntry`,
`enable_custom_integrations`, `asyncio_mode = auto`, `E2E` → Dev-Instanz) im Test-Abschnitt, ohne den
Fake-Package-Fence (`:586-614`) zu ersetzen; (2) dritter CI-Job `lint` mit `ruff check .`,
`ruff format --check .`, `mypy --strict` im `validate.yml`-Fence (`:548-576`), die Jobs `validate-hacs` und
`validate-hassfest` byte-gleich; (3) `pyproject.toml`-Snippet mit `[tool.ruff]` (`line-length`,
`target-version`) und `[tool.mypy]` (`strict = true` für `custom_components/<domain>`), ohne Versionspins.
Consumes: Vorbedingung Faktenprüfung Q7 (Harness-Version); Q2 ist verifiziert (`mypy --strict`).
**Depends on:** P3-T2 · **Parallel:** —

- [ ] Step 1: Harness-Tabelle als Zeile 1 über dem bestehenden Fake-Package-Text verankern; der Code-Fence
      bleibt byte-gleich.
- [ ] Step 2: `lint`-Job in den CI-Fence einfügen; bestehende Job-Inhalte nicht umformulieren.
- [ ] Step 3: `pyproject.toml`-Snippet als eigenen Textblock ergänzen; keine Versionspins.
- [ ] Step 4: `python3 -m pytest tests/test_platform_hacs_preset.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → `..._harness_decision_table`, `..._keeps_fake_module_section`, `..._validate_workflow_has_lint_job` grün.
- [ ] Step 5: `python3 scripts/sync.py --dry-run` fehlerfrei; Commit `docs: document pytest harness and executable lint`.

**Acceptance:** AC-7 (Rule-Anteil), AC-8 (Rule-Anteil).

### Task P3-T4: Repairs-Abschnitt und `IssueError`-Vorbehalt (IC-4.4/4.5)

**Files:** Modify `rules/2-platform/hacs-integration-development.md`
**Interfaces:** IC-4.4/4.5. Produces: neuer Abschnitt „Repairs und Issue-Registry" nach den Rezept-Regeln
(nach `:400`, vor `## Release-Naming-Best-Practice` `:402`) mit `ir.async_create_issue(...)` und
Pflicht-`translation_key`, `issues`-Block im `strings.json`-Skelett, `ir.async_delete_issue(...)` im
Erfolgspfad, Abgrenzung „Repair-Issue (nicht fixable, User-Aktion)" vs. „Log-Warnung", Verweis auf den
bestehenden Migrations-Fehlerpfad (`:218`) statt Duplikat; jede `IssueError`-Nennung mit `(unverifiziert)`.
Consumes: Migrations-Fehlerpfad `:218`, `:327-343`; Vorbedingung Faktenprüfung Q5.
**Depends on:** P3-T3 · **Parallel:** PG-P3-A (mit P3-T5)

- [ ] Step 1: Vorbedingung Faktenprüfung Q5; ohne Freigabe bleibt `IssueError` auf `(unverifiziert)` und
      `ir.async_create_issue` das Muster.
- [ ] Step 2: Abschnitt einfügen (Position nach `:400`, vor `:402`); Verweis statt Duplikat des
      Migrations-Fehlerpfads.
- [ ] Step 3: `issues`-Block im `strings.json`-Skelett ergänzen, ohne `:493-546` inhaltlich umzubauen.
- [ ] Step 4: `python3 -m pytest tests/test_platform_hacs_preset.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → `..._has_repairs_section`, `..._never_requires_issue_error` grün; der Migrations-Pin (`:1012-1074`) grün.
- [ ] Step 5: `python3 scripts/sync.py --dry-run` fehlerfrei; Commit `docs: document repairs outside the migration path`.

**Acceptance:** AC-9 (Rule-Anteil).

### Task P3-T5: Harness- und Lint-Anker in `hacs-tester` und `hacs-devops-engineer` (IC-5.4/5.5)

**Files:** Modify `agents/2-platform/hacs-tester.md`; Modify `agents/2-platform/hacs-devops-engineer.md`
**Interfaces:** IC-5.4/5.5. Produces: in `hacs-tester.md` (`## HACS Test-Strategie`, `:13-20`) eine Zeile
„Flows/Migration/Repairs: `pytest-homeassistant-custom-component`" mit Verweis auf den Skill; die
Migrationsmatrix (`:24-39`) bleibt unverändert. In `hacs-devops-engineer.md` (`## HACS CI-Pflichten`,
`:13-19`) eine Zeile „Lint-Job (`ruff`, `mypy --strict`) ist CI-Pflicht". Consumes: Wortlaut aus P3-T3.
**Depends on:** P3-T3 · **Parallel:** PG-P3-A (mit P3-T4)

- [ ] Step 1: `hacs-tester.md` Harness-Zeile ergänzen; der bestehende Fake-Package-Satz (`:17`) bleibt
      gültig und wird nicht ersetzt.
- [ ] Step 2: `hacs-devops-engineer.md` Lint-Pflichtzeile ergänzen; `:15-18` unverändert.
- [ ] Step 3: `python3 -m pytest tests/test_platform_hacs_preset.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → `..._tester_harness_line`, `..._devops_lint_obligation` grün; 49-Assert-Marker `Pflicht-Testmatrix`
      (`49-…sh:131`) bleibt grün.
- [ ] Step 4: `python3 scripts/sync.py --dry-run` fehlerfrei; Commit `docs: anchor harness and lint duties in hacs agents`.

**Acceptance:** AC-7 (Agenten-Anteil), AC-8 (Agenten-Anteil).

### Task P3-T6: Szenario-Tokens, Doku-Index und Abschlussverifikation

**PR 3 Status (2026-12-14):** PR 3 implementiert — P3-T1…P3-T5 abgeschlossen; 119 Tests grün in den fünf
P3-Suites; Szenario 49 PASS; `sync.py --dry-run` rc 0, `--validate` rc 0; Baseline-Capture 2 Keys
(`hacs/tester`, `hacs/devops-engineer`); Index-Zeilen 2 ergänzt (#820-Paar, #676/#783 waren bereits indiziert);
Commit nicht ausgeführt.

**Files:** Modify `tests/scenarios/asserts/49-hacs-entity-naming.sh`; Modify `docs/INDEX.md`;
Modify `docs/plans/2026-12-13-hacs-best-practice-676-plan.md`
**Interfaces:** IC-7 (Szenario-Tokens), R7/AC-12 (Index). Produces: additive Tokens
`pytest-homeassistant-custom-component`, `MockConfigEntry`, `ruff check`, `mypy`, `ir.async_create_issue`
in der Skill-Token-Schleife; je eine Index-Zeile für die Spec (`## specs`, `:237-267`-Muster) und diesen Plan
(`## plans`, `:81-111`-Muster) mit Status `APPROVED (2026-12-13)`; Plan-Status `PR 3 complete`. Consumes: alle
vorherigen Tasks.
**Depends on:** P3-T4, P3-T5 · **Parallel:** —

- [ ] Step 1: Fünf Tokens additiv in `49-hacs-entity-naming.sh:28` aufnehmen; `:34`, den AST-Block und die
      Reviewer-/Release-/Tester-Marker (`:111-132`) nicht verändern.
- [ ] Step 2: `docs/INDEX.md` um die Spec-Zeile und die Plan-Zeile ergänzen (alphabetische Einordnung,
      Datum 2026-12-13).
- [ ] Step 3: `SCENARIO_PROFILE=dev tests/scenarios/run.sh 49` → `ASSERT OK (49-hacs-entity-naming)`.
- [ ] Step 4: `python3 scripts/doc-index-check.py --index docs/INDEX.md` → keine `doc-index.missing-entry`-Findings
      für Spec und Plan.
- [ ] Step 5: `python3 scripts/sync.py --dry-run` und `python3 scripts/sync.py --validate` → rc 0;
      `grep -R "LINT_COMMAND" rules/ agents/ platform-configs/ config/` → 0 Treffer (AC-10).
- [ ] Step 6: `python3 -m pytest tests/test_platform_hacs_preset.py tests/test_platform_defaults_yaml.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün inkl. 5-Key-Pin (`:378-399`), 6-Row-Pin (`:547-561`),
      F4-Pin (`:1098-1104`).
- [ ] Step 7: Plan-Status `complete`; Commit `docs: index hacs best practice spec and plan`.

**Acceptance:** AC-10, AC-12, AC-11 (Abschlusslauf).

## Verifikations-Kommandos je PR-Scheibe

**PR 1** (`feat/hacs-best-practice-676-pr1`):
`python3 -m pytest tests/test_platform_hacs_preset.py tests/test_platform_defaults_yaml.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
`python3 scripts/sync.py --dry-run` · `python3 scripts/sync.py --validate` ·
`SCENARIO_PROFILE=dev tests/scenarios/run.sh 49` ·
`grep -c "runtime_data" rules/2-platform/hacs-integration-development.md agents/2-platform/hacs-developer.md agents/2-platform/hacs-code-reviewer.md`

**PR 2** (`feat/hacs-best-practice-676-pr2`): dieselben vier Läufe plus
`grep -n "brand/icon.png" rules/2-platform/hacs-integration-development.md agents/2-platform/hacs-developer.md agents/2-platform/hacs-release.md agents/2-platform/hacs-devops-engineer.md templates/docs/RELEASE_PROCESS.hacs.md` ·
`grep -c "iot_class" rules/2-platform/hacs-integration-development.md` (unveränderter Zähler)

**PR 3** (`feat/hacs-best-practice-676-pr3`): dieselben vier Läufe plus
`python3 scripts/doc-index-check.py --index docs/INDEX.md` ·
`grep -R "LINT_COMMAND" rules/ agents/ platform-configs/ config/` (0 Treffer) ·
`grep -c "hass.data" rules/2-platform/hacs-integration-development.md` (≥ 1, AC-1)

## Risiko- und Blast-Radius

- **R-1 (Pin-Baselines):** Die einzigen Baselines sind die Zähl-/Marker-Pins in
  `tests/test_platform_hacs_preset.py` (5 `platform.hacs`-Keys `:378-399`, 6 Release-Naming-Zeilen `:547-561`,
  eine F4-Zeile `:1098-1104`, `_FAKE_MODULES` 1×) und das Szenario `49-hacs-entity-naming` (Token-Listen
  `:28`/`:34`, AST-Check `:38-101`). Ein Golden-Hash-Fixture für den HACS-Skill existiert nicht; die Rule wird
  über Marker gepinnt. Minderung: neue Abschnitte ausschließlich außerhalb `:402-425` und `:580-626`,
  Szenario-Änderungen nur additiv, jede Scheibe endet mit dem vollen Regressionslauf.
- **R-2 (Kollision mit #1106):** #1106 bearbeitet dieselbe Zieldatei in Entities-, Migrations- und
  Release-Abschnitten. Minderung: PR 1 zuerst (Architektur/i18n), Migrations-Rezept-Fence und
  Release-Naming-Abschnitt werden in keiner Scheibe berührt; #1106-Nacharbeiten rebasen nach PR 1.
- **R-3 (Dogmen-Widerstand):** Die neue `runtime_data`-Regel widerspricht der bisherigen „eisernen Regel" und
  berührt `hacs-code-reviewer` Gate 9, dessen aktueller Text `.storage` als Quelle der Wahrheit führt.
  Minderung: beide Muster mit Entscheidungskriterium (D2), kein Verbot, Gate 9 wird **ergänzt** (Runtime-Daten
  vs. `.storage`-Persistenz), nicht ersetzt; P1-T4 prüft, dass Gates 1–11 und F1–F6 unverändert bleiben.
- **R-4 (Wortlaut-Drift `ruff`/`mypy --strict`):** P2-T5 (Template) nennt das Lint-Kommando, das P3-T3 (CI-Snippet)
  erst später im Detail festlegt. Minderung: `ruff check . && mypy --strict` ist als gemeinsamer Wortlaut in IC-4.2/IC-8
  vorgegeben; P3-T1 pinnt beide Stellen, P3-T6 prüft die Konsistenz im Abschlusslauf.
- **R-5 (Kontext-Budget):** Die Rule wächst über 651 Zeilen; im `lazy`-Preset ist nur die SKILL.md-Description
  always-on. Minderung: Agenten erhalten je genau eine Zeile mit Verweis (IC-5), keine Volltext-Duplikate;
  PR 3 schließt mit einer Größennotiz im Planstatus.
- **R-6 (Doppelaufwand Gap 4/8):** Ohne Rest-Scope-Bindung würde Naming-Migration und das Migrations-Repair-Issue
  erneut geschrieben. Minderung: Gate 3, und P1-T3/P3-T4 adressieren nur `EntityCategory`/`icons.json` bzw.
  Repairs **außerhalb** der Migration.
- **R-7 (Doku-Index):** Die neue Spec-/Plan-Seite ohne `docs/INDEX.md`-Zeile erzeugt
  `doc-index.missing-entry`. Minderung: P3-T6 Schritt 2/4.

## Offene Punkte (aus Spec Q1–Q10)

1. **Q1 — IQS-Regelnamen und Stufen** sind verifiziert (2026-12-13): 54 Regeln — 20 Bronze / 10 Silver /
   21 Gold / 3 Platinum; `entity-translations` = **Gold** (nicht Bronze), `runtime-data` = Bronze,
   `config-entry-unloading` = Silver, `devices`/`diagnostics` = Gold,
   `strict-typing`/`async-dependency`/`inject-websession` = Platinum, `test-coverage` (> 95 %) = Silver mit
   **Prüfung im Review** (kein Maschinen-Gate). P3-T2 stützt die Matrix damit auf Quellen statt auf
   Vorbehalte (Spec Anhang A/B). Ein Follow-up-Issue (Q8) bleibt optional.
2. **Q2 — `pyright` vs. `mypy --strict`:** verifiziert ist `mypy --strict` (`pyright` ist nicht belegt).
   `CODE_CONVENTIONS+` (`platform-configs/hacs.defaults.yaml:80`) nennt bereits `mypy --strict` und bleibt
   unverändert (AC-10 prüft die Unverändertheit); kein eigener PR nötig.
3. **Q3 — Brand-Assets sind Pflicht:** verifiziert — die HACS-Action bricht ohne Brand-Asset mit `exit(1)` ab;
   zwei Wege: lokales `custom_components/<domain>/brand/icon.png` (ab HA 2026.3 vorrangig) **oder** Listung im
   brands-Repo (`custom_integrations/` dort ist legacy). HACS prüft nur die Existenz (P2-T2/P2-T3/P2-T4).
4. **Q4 — `hacs.json`-Key-Semantik:** verifiziert (2026-12-13) — `name` ist **Pflicht**; `render_readme` ist
   **nur schema-akzeptiert und undokumentiert**; `country` akzeptiert **String oder Array** (Doku
   widersprüchlich); `zip_release` **nur mit `filename`**; `persistent_directory` nur für Integrations;
   Description + Topics sind **Pflicht**; `my.home-assistant.io`-Badge ist **Komfort**; Releases:
   `publish/integration/` sagt „preferred but not required", `publish/include/` sagt „at least one release"
   (beide nebeneinander nennen, P2-T2).
5. **Q5 — `IssueError`:** nur mit `(unverifiziert)`, nie Pflicht oder Ersatz für `async_create_issue` (P3-T4,
   Negativ-Assert in P3-T1).
6. **Q6 — `icons.json`-Keypfad:** verifiziert (2026-12-13, Spec Anhang B/S8) — `entity.<platform>.<translation_key>`
   mit Pflicht-`default`, optional `state`/`range`; kein Vorbehalts-Marker am Block (P1-T3 erledigt).
7. **Q7 — Harness-Version und `asyncio_mode`:** `pytest-homeassistant-custom-component` ohne Versionspin
   dokumentiert, keine Pflicht-Dependency im Framework; `asyncio_mode = auto` als Empfehlung (P3-T3/P3-T5).
8. **Q8 — IQS als DoD-Kategorie:** kein `dod-presets.yaml`-Eintrag, kein neues DoD-Flag in diesem Slice (D1);
   Follow-up nach Q1-Verifikation (Q1 ist verifiziert, Spec Anhang B).
9. **Q9 — `LINT_COMMAND` als Variable:** nicht eingeführt (D3/IC-6); die Vier-Stellen-Registrierung
   (`config/project-config.schema.json`, `platform.py:329-334`, `config.py:266-292`,
   `placeholders.py:12-70`) bleibt ein separates Follow-up.
10. **Q10 — Kombinierbarkeit der Issue-Keys in `hacs.json`:** nur die freigegebenen Keys, bei Unklarheit
    einzelne Keys weglassen statt raten; die Entscheidung trifft die Faktenprüfung vor P2-T2.
11. **O-1 (Ableitung, freigabepflichtig):** Die Spec führt `agents/2-platform/hacs-devops-engineer.md` in PR 2,
    ohne dort einen IC-5-Unterpunkt zu benennen. P2-T4 leitet die Zeile aus IC-5 Satz 1 („jeder neue Regelpunkt
    als eine Zeile mit Verweis") plus dem IC-2-Fehlerpfad „fehlendes Icon → Integration erscheint ohne Icon" ab.
    Wird die Ableitung abgelehnt, entfällt die devops-Zeile in PR 2 und die Datei wird nur in PR 3 (Lint) berührt.
12. **O-2 (Zählabweichung):** Die Spec schätzt „14–16 Dateien"; dieser Plan führt 17 Scheiben-Zeilen über
    10 eindeutige Dateien, weil `hacs-developer.md` für AC-3 zusätzlich in PR 2 liegt. Kein inhaltlicher
    Zusatz-Scope.

## Nicht-Ziele

- Keine Implementierung durch diesen Plan: keine Integrations-, Template- oder Testdatei wird hier geändert.
- Keine Änderung am #1106-Scope (Registry-Migration, Orphan-Cleanup, `.storage`-Recovery, `statistics_meta`).
- Keine Änderung an `platform-configs/hacs.defaults.yaml`, `scripts/lib/`-Registrierungen oder am Schema.
- Keine neuen `platform.hacs.*`-Keys, kein neues DoD-Flag, keine neue Regel-Datei, kein neuer Platzhalter.
- Keine Commits, kein Push, kein PR im Rahmen der Planerstellung.

## Self-Review (Spec ↔ Task ↔ Pin)

| AC | IC | Task(s) | Pin / Nachweis |
|---|---|---|---|
| AC-1 | IC-1 | P1-T1, P1-T2 | `test_req534_tier2_rule_architektur_names_runtime_data_and_index`, `..._drops_entry_registry_wording`, `..._debugging_point7_names_both_patterns` |
| AC-2 | IC-1, IC-5 | P1-T1, P1-T4 | `..._developer_anchor_names_runtime_data`, `..._reviewer_gate9_names_runtime_data` |
| AC-3 | IC-2, IC-5 | P2-T1, P2-T2, P2-T3, P2-T4 | `..._workflow_step4_names_brand_assets`, `..._meta_skeleton_has_brand_dir`, `..._developer_tree_has_brand_and_icons` |
| AC-4 | IC-2 | P2-T1, P2-T2, P2-T4 | `..._hacs_json_lists_approved_optional_keys`, `..._keeps_iot_class_manifest_only_sentence`, `..._has_publish_checklist` |
| AC-5 | IC-3 | P3-T1, P3-T2 | `..._has_iqs_matrix_with_sources` (Kopfzeile + ≥ 7 Zeilen + Fundstelle/Vorbehalt) |
| AC-6 | IC-3, IC-5 | P1-T1, P1-T3, P1-T4 | `..._has_entity_category_rule_row`, `..._has_icons_json_skeleton`, `..._reviewer_has_entity_category_gate` |
| AC-7 | IC-4 | P3-T1, P3-T3, P3-T5 | `..._harness_decision_table`, `..._keeps_fake_module_section`, `..._tester_harness_line` |
| AC-8 | IC-4 | P3-T1, P3-T3, P3-T5 | `..._validate_workflow_has_lint_job` (yaml-Assert), `..._devops_lint_obligation` |
| AC-9 | IC-4 | P3-T1, P3-T4 | `..._has_repairs_section`, `..._never_requires_issue_error` |
| AC-10 | IC-6 | P3-T6 | `grep -R "LINT_COMMAND"` = 0; `tests/test_platform_defaults_yaml.py` + 5-Key-Pin grün |
| AC-11 | IC-7 | P1-T1, P1-T5, P2-T6, P3-T6 | 6-Row-Pin `:547-561`, 5-Key-Pin `:378-399`, F4-Pin `:1098-1104` unverändert grün |
| AC-12 | IC-7, IC-8 | P1-T5, P2-T5, P3-T6 | `SCENARIO_PROFILE=dev tests/scenarios/run.sh 49`, `..._release_process_checklist_has_executable_lint`, `doc-index-check` |

**Datei-Abdeckung:** alle 10 eindeutigen Dateien der Map kommen in mindestens einem `Files:`-Block vor —
`rules/2-platform/hacs-integration-development.md` (P1-T2, P1-T3, P2-T2, P3-T2, P3-T3, P3-T4),
`agents/2-platform/hacs-developer.md` (P1-T4, P2-T3), `agents/2-platform/hacs-code-reviewer.md` (P1-T4),
`agents/2-platform/hacs-release.md` (P2-T4), `agents/2-platform/hacs-devops-engineer.md` (P2-T4, P3-T5),
`agents/2-platform/hacs-tester.md` (P3-T5), `templates/docs/RELEASE_PROCESS.hacs.md` (P2-T5),
`tests/test_platform_hacs_preset.py` (P1-T1, P2-T1, P3-T1),
`tests/scenarios/asserts/49-hacs-entity-naming.sh` (P1-T1, P3-T6), `docs/INDEX.md` (P3-T6).

**Ownership-Disziplin:** Die Rule-Datei ist strikt sequenziell (P1-T2 → P1-T3 → P2-T2 → P3-T2 → P3-T3 → P3-T4);
die Test-Datei gehört je Scheibe genau einem Task (Red-Phase), spätere Tasks editieren sie nicht.
Parallel-Gruppen nur bei disjunkter Datei-Ownership: PG-P1-A {P1-T3, P1-T4}, PG-P2-A {P2-T3, P2-T4, P2-T5},
PG-P3-A {P3-T4, P3-T5}.

**Verbleibende Risiken:** R-4 (Wortlaut `ruff`/`mypy --strict` zwischen Template und CI-Snippet) wird erst im
Abschlusslauf von PR 3 geschlossen; O-1 (devops-Zeile in PR 2) ist freigabepflichtig.
