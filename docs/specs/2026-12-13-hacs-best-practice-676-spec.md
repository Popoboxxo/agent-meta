# HACS-Best-Practice-Lücken schließen (#676) — Spec

> Status: APPROVED (2026-12-13) — Freigabe durch den User erteilt (User-Entscheidung 2026-12-13).
> Rev. 2 (2026-12-13): Faktenprüfung Q1–Q4/Q6 gegen HA/HACS-Primärquellen; 22 Korrekturen eingearbeitet
> (Quellenregister Anhang A, Vorbehalte-Status Anhang B).
> **Issue:** #676 (offen, 2026-09-05, Labels `documentation`, `enhancement`, 0 Kommentare)
> **Verwandt:** #1106 (Migrations-/Registry-Härtung, gleiche Zieldatei), #1102 (`await`/Repair-Issue im Migrationsrezept), #675 (Vorarbeit), #763/#766 (Entity-Naming, bereits umgesetzt), #728/#729 (Vorarbeit), #534 (HACS-Platform-Preset), #1314 (Doku-Index-Politik)
> **Basis:** `agent-meta` v2.0.0-beta.17 (`README.md:3`); Arbeitsbaum-Stand 2026-12-13, Zeilenanker in dieser Spec selbst geprüft
> **Klassifikation:** **L (9–20 Dateien) → Bounded**, Review-Loop über `reflection_pairs.concept-specify-loop`
> **Dateischätzung:** 14–16 Dateien (PR 1 ≈ 5, PR 2 ≈ 5, PR 3 ≈ 6)
> **Trace-Anker:** `spec-id: SPEC-hacs-best-practice-676`

## Problem

Das Issue #676 sammelt acht Lücken zwischen dem, was der HACS-Best-Practice-Stack von agent-meta
(`rules/2-platform/hacs-integration-development.md` = 651 Zeilen, fünf `agents/2-platform/hacs-*.md`,
`platform-configs/hacs.defaults.yaml`) lehrt, und dem heutigen Home-Assistant-/HACS-Standard.
Der Stack ist überwiegend aktuell (Entity-Naming, Rename-Migration, Release-Naming, Flows,
Datenschutz sind belegt und getestet) — es fehlen aber ganze Themenblöcke: Integration Quality
Scale, lokale Brand-Assets, `ConfigEntry.runtime_data`, `icons.json`/`EntityCategory`,
`pytest-homeassistant-custom-component`, Lint/Typing, HACS-Publish-Details und Repairs außerhalb
des Migrationskontexts.

Zusätzlich ist eine bestehende **eiserne Regel falsch gelehrt**: `rules/2-platform/hacs-integration-development.md:87`
(deklariert `:83-89`) macht `hass.data[DOMAIN][entry_id]` zur Architekturregel. Seit HA
`ConfigEntry.runtime_data` bereitstellt und die IQS-`strict-typing`-Stufe einen typisierten
`ConfigEntry[MyData]` verlangt, ist das als *alleinige* Regel veraltet — `hass.data` bleibt
gerechtfertigt, aber nur noch als Cross-Entry-Registry/Services-Index.

### Issue-Claims gegen den heutigen Stand (Zeilen selbst geprüft)

| # | Claim aus #676 | Fundstelle heute | Befund | Status |
|---|---|---|---|---|
| 1 | IQS (Bronze/Silver/Gold/Platinum) wird nirgends referenziert; sieben Regeln fehlen | `rules/2-platform/hacs-integration-development.md` (kein IQS-Abschnitt, kein Vorkommen von „IQS"/„Integration Quality Scale"); einzige Nennung repo-weit: `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:129` (zitiert nur das Issue) | Regel-Datei enthält keine IQS-Zeile, keine Regelnamen, keine Abdeckungsmatrix | **offen** |
| 2 | Brand-Assets fehlen; HACS verlangt lokales `custom_components/<domain>/brand/` | `rules/2-platform/hacs-integration-development.md:24-56` (7-Schritte-Workflow, Schritt 4 `:36-37` nennt „Meta-Dateien und CI", kein `brand/`), `:427-461` (Meta-Dateien-Skelett: `hacs.json`, `manifest.json` — kein `brand/`); repo-weit 0 Treffer für `brand/` | Workflow und Skelett kennen keine Brand-Assets; kein Verzeichnis-Eintrag im Architektur-Baum (`agents/2-platform/hacs-developer.md:62-81` endet bei `<plattform>.py`) | **offen** |
| 3 | `ConfigEntry.runtime_data` fehlt; `hass.data` wird als DIE Architekturregel gelehrt | `rules/2-platform/hacs-integration-development.md:83-89` (Regelzeile `:87`), Debugging-Punkt 7 `:647`; `agents/2-platform/hacs-developer.md:50`, `:91`, `:102`; `agents/2-platform/hacs-code-reviewer.md:25` (Gate 9) | `runtime_data` repo-weit nur in `docs/plans/systemaudit-umsetzungsplan-2026-11-25.md:198` (Planungsnotiz) — in Rule und Agenten 0 Treffer; die typlose `hass.data`-Variante ist die einzige dokumentierte | **offen** |
| 4 | Entity-Naming/i18n unvollständig (`has_entity_name`, `translation_key`, `EntityCategory`, `icons.json`) | `rules/2-platform/hacs-integration-development.md:141-171` (Pinning + Namenslokalisierung), `:157-159` (Verb-Tabelle), `:493-546` (`strings.json`-Master + `translations/de.json`, `entity.<platform>.<key>.name` `:544-546`); `agents/2-platform/hacs-code-reviewer.md:27` (Gate 11), `:31-33` (F1-F3) | `_attr_has_entity_name`/`_attr_translation_key` und das Literal-Verbot sind umgesetzt (Vorarbeit #763/#766) und getestet. **Offen:** `icons.json` → 0 Treffer repo-weit; `EntityCategory` → 0 Treffer; `entity_category` existiert nur als Feld-Erhalt-Assertion im Migrationsrezept (`:216`, `:314`) | **teilweise umgesetzt — Rest-Scope unten** |
| 5 | `pytest-homeassistant-custom-component` als Community-Standard-Harness fehlt | `rules/2-platform/hacs-integration-development.md:580-626` („Test-Trick": Fake-Packages in `sys.modules`, Code-Fence `:586-614`); `agents/2-platform/hacs-tester.md:17` („Fake-Package") | `pytest-homeassistant-custom-component` repo-weit 0 Treffer; der Stub-Trick ist die einzige dokumentierte Testform, keine Abgrenzung „wann echte `hass`-Fixture nötig ist" | **offen** |
| 6 | Lint/Typing fehlt (HA-Core: `ruff` + `pyright`) | `platform-configs/hacs.defaults.yaml:79-80` (`TEST_COMMANDS`, `CODE_CONVENTIONS+: "Python, ruff, mypy --strict"` — nur Konventions-String, kein ausführbares Kommando); CI-Skelett `rules/2-platform/hacs-integration-development.md:548-576` (nur `hacs/action` + `hassfest`) | `LINT_COMMAND` repo-weit 0 Treffer; `ruff`/`pyright`/`yamllint`/`pre-commit` in `rules/2-platform/` 0 Treffer; kein Lint-Job, kein `pyproject.toml`-Snippet; der Konventions-String nennt bereits `mypy --strict` und deckt die IQS-`strict-typing`-Anforderung ab — es fehlt allein das ausführbare Kommando (Q2 verifiziert) | **offen** |
| 7 | HACS-Publish-Details fehlen (Repo-Description/Topics, weitere `hacs.json`-Keys, Badge, Checkliste) | `rules/2-platform/hacs-integration-development.md:432-442` (`hacs.json`-Skelett mit genau `name`, `render_readme`, `homeassistant`), `:402-425` (Release-Naming, 6 Regeln) | Geprüfte Issue-Keywords (`hide_default_branch`, `zip_release`, `persistent_directory`, `my.home-assistant.io`) → 0 Treffer repo-weit; keine Publish-Checkliste, kein Badge, keine Topic-/Description-Pflicht | **offen** |
| 8 | Repairs/Issues-Framework fehlt als moderne Fehlermeldung | `rules/2-platform/hacs-integration-development.md:189-221` (Migrations-Rezept mit Repair-Issue-Regel `:218`), `:223-346` (Code: `blocked` `:292`, `async_create_issue` `:327-337`, Cleanup `:342-343`), `:348-400` (Rezept-Regeln `:369-387`) | Repairs sind **nur** im Entity-Migrationskontext dokumentiert; `IssueError` repo-weit 0 Treffer; kein Abschnitt „Repair-Issue beim Setup/Coordinator-Fehler", keine `issues`-Sektion im `strings.json`-Skelett (`:498-520`) | **teilweise umgesetzt — Rest-Scope unten** |

### Rest-Scope für die „teilweise"-Gaps (damit der Plan keinen Doppelaufwand erzeugt)

**Gap 4 (Entity-Naming) — bereits erledigt, nicht erneut umsetzen:**
`_attr_has_entity_name = True`, `_attr_translation_key`, das harte Literal-Verbot
(`rules/...:157-159`), `suggested_object_id`-Pinning (`:109-143`), `strings.json` als englischer
Master und abgeleitete `translations/*.json` (`:493-546`, gepinnt in
`tests/scenarios/asserts/49-hacs-entity-naming.sh:28,103-109` und
`tests/test_platform_hacs_preset.py:108-109`).

**Gap 4 — Rest-Scope in dieser Spec (nur zwei Punkte):**
1. `EntityCategory`: neue Regelzeile + Reviewer-Prüfpunkt (`config`/`diagnostic` für Konfig- und
   Zustandssensoren statt „normale" Entities).
2. `icons.json`: Skelett + Mapping-Regel (`translation_key` ↔ `icons.json`-Eintrag), damit
   Icon-Übersetzungen nicht erfunden werden.

**Gap 8 (Repairs) — bereits erledigt, nicht erneut umsetzen:**
Repair-Issue im Migrations-Fehlerpfad (Regel `:218`, Code `:327-343`, Regeln `:369-387`,
Verhalten gepinnt in `tests/test_platform_hacs_preset.py:922-937,1012-1028,1064-1074`).

**Gap 8 — Rest-Scope in dieser Spec (nur zwei Punkte):**
1. Repairs **außerhalb** der Migration (Setup-/Coordinator-/Auth-Fehler): Abschnitt mit
   `ir.async_create_issue` + `translation_key` + `issues`-Block in `strings.json` +
   `ir.async_delete_issue` im Erfolgspfad.
2. `IssueError` als moderne Fehlermeldung — **nur als Vorbehalt** (Q5), weil Klasse/Importpfad
   unverifiziert ist; keine Pflichtformulierung.

### Was am Stack fehlt (Kurzform)

- Keine Abdeckungsmatrix gegen IQS: der Agent weiß nicht, welche IQS-Stufe das Framework stützt.
- Kein Brand-Asset-Schritt: ohne Brand-Asset bricht die HACS-Action ab (`exit(1)`); lokal gewinnt ab
  HA 2026.3 `custom_components/<domain>/brand/`.
- `hass.data` als Dogma: widerspricht `runtime_data` und der IQS-`strict-typing`-Stufe.
- Kein Icon-/Entity-Category-Muster: `icons.json` und `EntityCategory` unbekannt.
- Nur ein Testharness (Stub): Flows/Migration/Repairs sind damit nicht ehrlich testbar.
- Kein ausführbares Lint: der Konventions-String (`mypy --strict`) ist nicht ausführbar.
- Kein Publish-Pfad: `hacs.json`-Optionen, Topics/Description, Badge, Checkliste fehlen.
- Repairs nur im Migrationskontext: der häufigste Fehlerpfad (Setup) hat kein Muster.

## Ziel

1. **IQS sichtbar:** die Regel-Datei enthält eine Abdeckungsmatrix (IQS-Regel → Status →
   Fundstelle), die bestehende Gates referenziert statt sie zu duplizieren; nicht abgedeckte
   Regeln sind ausdrücklich als Lücke markiert.
2. **Brand-Assets im Workflow:** Workflow-Schritt 4 und das Meta-Dateien-Skelett nennen
   `custom_components/<domain>/brand/` mit `icon.png`; der Architektur-Baum der Agenten zeigt es.
3. **Architektur-Wahrheit:** `runtime_data` (typisiert) ist das Primärmuster, `hass.data[DOMAIN]`
   bleibt als Cross-Entry-Registry/Services-Index — mit Entscheidungskriterium statt Dogma;
   Rule, `hacs-developer` und `hacs-code-reviewer` (Gate 9) sagen dasselbe.
4. **i18n-Rest:** `EntityCategory` und `icons.json` sind als Regel + Skelett dokumentiert.
5. **Testharness-Wahl:** eine Drei-Zeilen-Entscheidungstabelle (HA-freie Logik → Fake-Package,
   Flow/Migration/Repairs → `pytest-homeassistant-custom-component`, E2E → Dev-Instanz), ohne
   den bestehenden Stub-Trick zu entwerten.
6. **Lint/Typing:** CI-Snippet mit ausführbarem Lint-Job (`ruff`, `mypy --strict`) und
   `pyproject.toml`-Konfigurationsblock; verifiziert ist `mypy --strict` (IQS `strict-typing`),
   `pyright` ist nicht belegt.
7. **Publish-Pfad:** `hacs.json`-Optionen (als optionale Keys), Repo-Description/Topics, Badge und
   eine Publish-Checkliste — in der Rule **und** in `templates/docs/RELEASE_PROCESS.hacs.md`.
8. **Repairs vollständig:** Repairs-Muster für Setup-Fehler; `IssueError` nur mit Vorbehalt.
9. **Regressionsschutz:** alle neuen Aussagen sind über Marker-Tests und das Szenario
   `49-hacs-entity-naming` gepinnt; die bestehenden Pins (5 `platform.hacs`-Keys, 6
   Release-Naming-Zeilen, 49-Token) bleiben unverändert grün.

## Nicht-Ziele

- Keine Implementierung von Integrationscode; keine Änderung an Fremd-Repos (Referenz-Integration,
  `home-assistant/core`, `hacs/integration`, brands-Repo).
- Keine Änderung am #1106-Scope (Registry-Migration, Orphan-Cleanup, `.storage`-Recovery,
  `statistics_meta`) — gleiche Datei, aber getrennte Scheiben (R1).
- Kein neuer Platzhalter `{{LINT_COMMAND}}` und kein neuer `platform.hacs.*`-Key in diesem Slice
  (Entscheidung D3); falls später doch, nur mit Schema-Eintrag, Cascade-Allowlist, Fallback und
  Placeholder-Registrierung (IC-6).
- Kein neues DoD-Flag / keine neue `dod-presets.yaml`-Kategorie für IQS (D1).
- Keine `hass.data`-Verbannung, kein Migrationszwang für Bestands-Integrationen (D2).
- Keine Aussage über **offene** externe Fakten als „verifiziert": `IssueError` (Q5) und die
  Harness-Details (Q7) bleiben Vorbehalte; Q1–Q4 sind verifiziert (Quellenregister Anhang A,
  Vorbehalte-Status Anhang B).
- Keine Änderung an Release-Naming-Abschnitt-Inhalt (6-Zeilen-Pin), keine Änderung am
  Migrationsrezept-Code-Fence.
- Keine Implementierung durch diese Spec.

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

Alle ICs sind **Dokument-/Daten-Kontrakte** (Regel- und Template-Text, Preset-YAML, Test-Marker);
es gibt keinen neuen Python-Code in `scripts/lib/`, außer dem in IC-6 ausdrücklich ausgeschlossenen
Fall.

### IC-1: `rules/2-platform/hacs-integration-development.md` — Architektur/runtime_data (Gap 3)

- **Fundstellen:** `## Eiserne Regeln` → `### Architektur` (`:83-89`, Regelzeile `:87`),
  Debugging-Checkliste Punkt 7 (`:647`).
- **Kontrakt:** die Regelzeile „Entry-Registry in `hass.data[DOMAIN][entry_id]`" wird durch **zwei**
  Regelzeilen im selben Tabellenformat (`| Regel | Begründung | Fehlerklasse bei Verstoß |`) ersetzt:
  1. „Entry-Daten pro Entry in `entry.runtime_data` (typisiert: `type MyConfigEntry = ConfigEntry[MyData]`)"
     — Begründung: typsicherer Zugriff, IQS `strict-typing`; Fehlerklasse: untypisierter Zugriff,
     AttributeError/`None` nach Reload.
  2. „`hass.data[DOMAIN]` nur als Cross-Entry-Registry/Services-Index (z. B. `hass.data[DOMAIN][entry_id]`
     oder Menge aller Entries)" — Begründung: Services/Diagnostics brauchen Zugriff über Entries
     hinweg; Fehlerklasse: Services finden keine Daten, wenn der Index fehlt.
- **Konsistenzpflicht:** Debugging-Punkt 7 (`:647`) nennt beide Muster; `hass.data` erscheint dort
  nicht mehr als einzige Antwort.
- **Fehlerpfade:** kein Laufzeitfehler. Verstoß gegen den Kontrakt = widersprüchliche Regel
  (Regelzeile ohne Debugging-Pendant) → AC-1/AC-2 rot.
- **Grenze:** keine Aussage „`hass.data` ist verboten"; Bestands-Integrationen bleiben regelkonform.

### IC-2: `rules/2-platform/hacs-integration-development.md` — Brand-Assets + `hacs.json` + Publish (Gaps 2, 7)

- **Fundstellen:** Workflow-Schritt 4 (`:36-37`), Meta-Dateien-Skelett (`:427-461`, `hacs.json`-Fence
  `:434-440`, `manifest.json`-Fence `:446-458`), neuer Unterabschnitt nach
  `## Release-Naming-Best-Practice` (`:402-425`).
- **Kontrakt:**
  1. Schritt 4 nennt zusätzlich „Brand-Assets (`brand/icon.png`)" als Meta-Datei von Tag 1.
  2. Das Skelett erhält einen Verzeichnis-Block `custom_components/<domain>/brand/icon.png`
     (mindestens `icon.png`; weitere Assets optional).
  3. Der `hacs.json`-Fence (`:434-440`) wird um die im Issue genannten optionalen Keys erweitert —
     `hide_default_branch`, `zip_release`/`filename`, `country`, `persistent_directory`,
     Mindest-`hacs`-Version — **nur** mit dem Hinweis „optional, projektabhängig"; `name` bleibt
     Pflicht, `homeassistant` bleibt Minimalversion.
  4. Neuer Unterabschnitt „Publish-Checkliste": Repo-Description gesetzt, Topics gesetzt,
     `my.home-assistant.io`-Badge, Release vorhanden (nicht nur Tag), `brand/icon.png` vorhanden,
     `iot_class` **nicht** in `hacs.json`.
- **Fehlerpfade:** fehlendes Brand-Asset → die HACS-Action bricht ab (`exit(1)`); unbekannter/ungültiger
  `hacs.json`-Key → HACS-Validierung schlägt fehl (Q4 verifiziert: `name` Pflicht, alle weiteren Keys
  siehe Publish-Checkliste, Anhang A S11/S15); `iot_class` in
  `hacs.json` bleibt hartes Verbot (`:460`).
- **Grenze:** keine Werteempfehlung für die optionalen Keys; kein Verweis auf das brands-Repo als
  **einzigen** Weg (Q3: lokales `brand/` ab HA 2026.3 vorrangig).

### IC-3: `rules/2-platform/hacs-integration-development.md` — IQS-Matrix + i18n-Rest (Gaps 1, 4)

- **Fundstellen:** neuer Abschnitt `## Integration Quality Scale — Abdeckung` (Position: nach
  `## Eiserne Regeln`, vor `## Sprache, Namen & Identität`, also zwischen `:105` und `:107`);
  Namenslokalisierungs-Tabelle (`:157-159`); `strings.json`-Skelett (`:493-546`).
- **Kontrakt:**
  1. **IQS-Matrix** als Tabelle `| IQS-Regel | Stufe | Status im Framework | Fundstelle |`.
     Jede Zeile mit Status `abgedeckt` nennt eine bestehende Fundstelle derselben Datei
     (z. B. `config-flow` → `### Flows` `:91-97`; `entity-unique-id` → Entities `:78`;
     `has-entity-name` → `:157-159`; `runtime-data` → IC-1; `unique-config-entry` →
     `async_set_unique_id` (`agents/2-platform/hacs-developer.md:51`)).
     Jede Zeile mit Status `nicht abgedeckt` trägt wörtlich den Marker `(Freigabe-Vorbehalt)`
     und **keine** Fundstelle (betrifft mind. `strict-typing`, `async-dependency`,
     `inject-websession`, `devices`, `diagnostics`, `test-coverage > 95 %`).
  2. Jede IQS-Regelzeile trägt ihre Stufe (`Bronze`/`Silver`/`Gold`/`Platinum`); die Zuordnung ist
     **verifiziert** (Q1, Anhang A S1/S2/S4–S7): 54 Regeln — 20 Bronze / 10 Silver / 21 Gold /
     3 Platinum. `runtime-data` = Bronze; `config-entry-unloading` = Silver; `entity-translations` =
     **Gold** (nicht Bronze); `devices`, `diagnostics` = Gold; `strict-typing`, `async-dependency`,
     `inject-websession` = Platinum; `test-coverage` (> 95 %) = Silver, **Prüfung im Review**, kein
     Maschinen-Gate. Die Regel-Liste des Issues ist damit **nicht** abschließend — maßgeblich sind
     die 54 verifizierten Regeln.
  3. Neue Regelzeile in der Namenslokalisierungs-Tabelle: `_attr_entity_category` für
     `config`/`diagnostic`-Entities (Fehlerklasse: Konfig-/Diagnosewerte erscheinen als
     normale Entities, IQS-Silber-Regel `entity-category` verfehlt).
  4. Neues Mini-Skelett `icons.json` direkt nach dem `strings.json`/`translations`-Block:
     Keypfad **verifiziert** (Q6, S8) —
     `{"entity": {"<platform>": {"<translation_key>": {"default": "mdi:…", "state": {…}, "range": {"min": …, "max": …}}}}}`;
     `default` ist Pflicht, `state` optional, `range` ausschließlich für numerische Entities;
     Werte als Platzhalter-Farbe (`"default": "mdi:..."`).
- **Fehlerpfade:** IQS-Zeile mit Status `abgedeckt`, aber ohne Fundstelle → AC-5 rot (Matrix
  behauptet Abdeckung ohne Beleg); Regelzeile für `EntityCategory` ohne Reviewer-Pendant → AC-6 rot.
- **Grenze:** keine neue Regel-Datei, kein DoD-Flag, kein Gate (D1).

### IC-4: `rules/2-platform/hacs-integration-development.md` — Testharness + Lint + Repairs (Gaps 5, 6, 8-Rest)

- **Fundstellen:** `## Test-Trick: pytest ohne Home-Assistant-Installation` (`:580-626`,
  Code-Fence `:586-614`), `### .github/workflows/validate.yml` (`:548-576`), neuer Abschnitt
  „Repairs und Issue-Registry" (Position: nach den Rezept-Regeln des Migrationsabschnitts, also
  nach `:400`, vor `## Release-Naming-Best-Practice` `:402`).
- **Kontrakt:**
  1. **Harness-Entscheidungstabelle** (3 Zeilen): `HA-freie Logik` → Fake-Package (`sys.modules`,
     bestehender Text bleibt unverändert) · `Config-Flow / Migration / Repairs` →
     `pytest-homeassistant-custom-component` (echte `hass`-Fixture, `MockConfigEntry`,
     `enable_custom_integrations`, `asyncio_mode = auto`) · `E2E` → Dev-Instanz.
     Der bestehende Fake-Package-Abschnitt wird **nicht** ersetzt, sondern als Zeile 1 verankert.
  2. **Lint-Job** im CI-Fence: dritter Job `lint` mit `ruff check .`, `ruff format --check .`,
     `mypy --strict`; die bestehenden Jobs `validate-hacs` (`hacs/action`) und `validate-hassfest`
     (`hassfest`) bleiben byte-gleich.
  3. **`pyproject.toml`-Snippet** als Textblock: `[tool.ruff]` (line-length, target-version) und
     `[tool.mypy]` (`strict = true` für `custom_components/<domain>`), ohne Versionspins.
  4. **Repairs-Abschnitt:** `ir.async_create_issue(...)` mit Pflicht-`translation_key`, `issues`-Block
     im `strings.json`-Skelett, `ir.async_delete_issue(...)` im Erfolgspfad,
     Abgrenzung „Repair-Issue (nicht fixable, User-Aktion)" vs. „Log-Warnung",
     Verweis auf den bestehenden Migrations-Fehlerpfad (`:218`) statt Duplikat.
  5. `IssueError` darf nur mit dem wörtlichen Marker `(unverifiziert)` genannt werden — nie als
     Pflicht oder als empfohlener Ersatz für `async_create_issue`.
- **Fehlerpfade:** fehlendes `translation_key` → HA meldet fehlende Übersetzung; `is_fixable=True`
  ohne `fix_flow` → UI-Fehler; Lint-Job ohne `ruff`-Pin → CI bricht bei Tool-Update (bewusst
  akzeptiert, kein Pin in diesem Slice); `IssueError` als Pflicht formuliert → AC-9 rot.

### IC-5: `agents/2-platform/hacs-*.md` — Always-on-Anker (5 Dateien)

- **Fundstellen:** `hacs-developer.md:49` (Meta-Dateien-Zeile), `:50` (Setup-Architektur:
  `hass.data[DOMAIN][entry_id]`), `:62-81` (Architektur-Baum, Ende bei `<plattform>.py` `:79`),
  `:85-93` (eiserne Regeln, Architektur-Zeile `:91`), `:95-103` (Debugging, `:102`);
  `hacs-code-reviewer.md:13` (Gate-Überschrift), `:17-27` (Gates 1-11, Gate 9 `:25`),
  `:29-36` (F1-F6); `hacs-tester.md:13-22` (Test-Strategie), `:24-39` (Migrationsmatrix);
  `hacs-devops-engineer.md:13-19` (CI-Pflichten); `hacs-release.md:13-27` (Release-Regeln).
- **Kontrakt:** jeder neue Regelpunkt erscheint als **eine** Zeile mit Verweis auf die Rule
  („Details: Skill `integration-development`"), nie als Volltext-Duplikat:
  1. `hacs-developer.md:50` und `:91` und `:102`: `runtime_data` als Primärmuster, `hass.data` als
     Index (Wortlaut muss zu IC-1 passen).
  2. `hacs-developer.md:49` und Architektur-Baum: `brand/`-Verzeichnis + `icons.json`.
  3. `hacs-code-reviewer.md`: Gate 9 (Store/Coordinator) um `runtime_data` ergänzt; neue
     Gate-Zeilen für `EntityCategory` und Brand-Asset (`brand/icon.png` vorhanden), als Tabellenzeilen
     nach Gate 11 (`:27`) — F1-F6 (`:29-36`) bleiben in Nummerierung und Inhalt unverändert.
  4. `hacs-tester.md:17`: Harness-Zeile („Flows/Migration/Repairs: `pytest-homeassistant-custom-component`");
     die Migrationsmatrix `:28-39` bleibt unverändert.
  5. `hacs-devops-engineer.md:15-16`: Lint-Job als CI-Pflicht ergänzt; `hacs-release.md:17`:
     Publish-Checklisten-Verweis ergänzt.
- **Fehlerpfade:** Divergenz Rule ↔ Agent (z. B. Agent sagt weiter „Entry-Registry in `hass.data`"
  als einzige Regel) → AC-2 rot; doppelte Volltexte blähen den Always-on-Kontext (R5).

### IC-6: Preset-/Variablen-Kontrakt (Gap 6, Entscheidung D3)

- **Fundstellen:** `platform-configs/hacs.defaults.yaml:73-80` (Cascade-Block; `CODE_CONVENTIONS+`
  `:80`); `scripts/lib/platform.py:329-334` (`_CASCADED_VARIABLE_FIELDS`, kuratierte Allowlist);
  `scripts/lib/config.py:266-292` (`_VARIABLE_FALLBACKS`); `scripts/lib/consistency/placeholders.py:12-70`
  (`_BUILTIN_VARS`); `config/project-config.schema.json:223-361` (`variables` inkl.
  `additionalProperties` `:353-360`).
- **Kontrakt (dieser Slice):**
  1. **Kein neuer Platzhalter.** `LINT_COMMAND` wird nicht eingeführt; Lint-Kommandos stehen im
     Skill/CI-Snippet (IC-4). Damit bleiben `_CASCADED_VARIABLE_FIELDS`,
     `_VARIABLE_FALLBACKS`, `_BUILTIN_VARS` und das Schema unverändert.
  2. `platform-configs/hacs.defaults.yaml` behält genau die fünf `platform.hacs.*`-Keys
     (`custom_components_path`, `dev_instance_url`, `integration_repo_url`, `reference_repo_url`,
     `project_skills`) und die fünf Variablen (`PLATFORM`, `RUNTIME`, `PROJECT_LANGUAGES`,
     `TEST_COMMANDS`, `CODE_CONVENTIONS+`).
  3. `CODE_CONVENTIONS+` (`:80`) bleibt **unverändert**: er nennt bereits `mypy --strict`, und Q2
     ist verifiziert (`pyright` ist nicht belegt).
  4. **Falls D3 gekippt wird** (Variable `LINT_COMMAND` beschlossen), ist die Registrierung an
     genau vier Stellen Pflicht und Teil desselben PRs: Schema-Property im `variables`-Block
     (`:223-361`), Eintrag in `_CASCADED_VARIABLE_FIELDS` (`platform.py:329-334`), Fallback `""`
     in `_VARIABLE_FALLBACKS` (`config.py:266-292`), Name in `_BUILTIN_VARS`
     (`placeholders.py:12-70`) — plus Wert im `variables:`-Block von `hacs.defaults.yaml`.
- **Fehlerpfade:** unregistrierter Platzhalter → `sync.py --validate` meldet die unbekannte Variable;
  fehlender Fallback → Regex-Leak `{{LINT_COMMAND}}` in gerenderten Dateien (Muster #733/#1517);
  fehlende Cascade-Allowlist → Plattform-Default wird **still** nicht angewendet.

### IC-7: Test-Kontrakt — `tests/test_platform_hacs_preset.py` + `tests/scenarios/asserts/49-hacs-entity-naming.sh`

- **Fundstellen (Pins, die nicht brechen dürfen):** `tests/test_platform_hacs_preset.py:378-399`
  (genau fünf `platform.hacs`-Keys), `:490-497` (H1, kein Frontmatter, fünf Platzhalter),
  `:547-577` (Release-Naming-Abschnitt: genau 6 Regelzeilen, `:561`), `:596-621`
  (Release-Naming-Anker in Agenten), `:1098-1104` (genau eine F4-Zeile);
  `tests/scenarios/asserts/49-hacs-entity-naming.sh:27-36` (Token-Schleifen),
  `:38-101` (AST-Check des Rezepts), `:111-132` (Reviewer-/Release-/Tester-Marker).
- **Kontrakt:** additive Tier-2-Tests in derselben Klasse (`TestTier2ReleaseNamingBlock`-Muster)
  pinnen die neuen Marker als `assert marker in skill_text`:
  `runtime_data`, `brand/icon.png`, `pytest-homeassistant-custom-component`, `MockConfigEntry`,
  `enable_custom_integrations`, `asyncio_mode`, `ruff check`, `mypy`, `ir.async_create_issue`,
  `_attr_entity_category`, `icons.json`; für Gap 7 der freigegebene Key (Default:
  `hide_default_branch`) — bei D3-Ablehnung entfällt dieser Marker.
- **Nicht-Kontrakt:** die neuen Regelzeilen landen **nicht** im Release-Naming-Abschnitt (6-Zeilen-Pin)
  und erzeugen **keine** neuen `platform.hacs.*`-Keys (5-Key-Pin).
- **Szenario 49:** Token-Listen `:28` und `:34` bleiben wörtlich; Erweiterung nur additiv
  (`runtime_data`, `brand/icon.png` als zusätzliche Tokens).
- **Fehlerpfade:** fehlender Marker → Test rot; Einfügen in den falschen Abschnitt → Zählpin rot;
  neuer `platform.hacs`-Key → 5-Key-Pin rot.

### IC-8: `templates/docs/RELEASE_PROCESS.hacs.md` — Publish-Checkliste

- **Fundstellen:** `:52-60` (HACS-Versions-Erkennung), `:62-68` (Pre-Release-Checkliste).
- **Kontrakt:** die Checkliste erhält zwei Zeilen — „Linting ohne Fehler" wird zum ausführbaren
  Kommando (`ruff check . && mypy --strict`, Wortlaut wie IC-4) und „`brand/icon.png` vorhanden"; die
  Aussage „HACS liest die Version **nicht** aus `hacs.json`" (`:54-60`) bleibt unverändert.
  Platzhalter (`{{VERSION_FILE}}`, `{{VERSION_FIELD}}`, `{{CHANGELOG_FORMAT}}`, `{{VERSIONING}}`)
  bleiben unverändert und unverdrahtet.
- **Fehlerpfade:** neue Zeile ohne ausführbares Kommando → AC-12 rot (Checkliste bleibt Prosa);
  neuer Platzhalter in dieser Datei → `sync.py --validate` (Template-Variablen) rot.

## Datenfluss

```
Regel-/Template-Quellen (Single Source)
  rules/2-platform/hacs-integration-development.md   ← Regel-Wahrheit (Gaps 1-8)
  agents/2-platform/hacs-{developer,code-reviewer,tester,devops-engineer,release}.md
      ← Always-on-Anker, je 1 Zeile mit Verweis auf die Rule (IC-5)
  templates/docs/RELEASE_PROCESS.hacs.md             ← Publish-Checkliste (IC-8)
  platform-configs/hacs.defaults.yaml                ← Plattform-Cascade (IC-6, unverändert)
        │
        │  sync.py
        │   platform.load_platform_config()            platform.py
        │   build_variables() + apply_platform_variable_cascade()
        │                                             config.py / platform.py:329-334
        │   substitute_platform()                      platform.py
        ▼
Konsumentenprojekt (platforms: [hacs])
  .claude/skills/integration-development/SKILL.md     (lazy-Preset: Body lazy, Description always-on)
  .claude/agents/{developer,code-reviewer,tester,devops-engineer,release}.md
  docs/RELEASE_PROCESS.md
        │
        ▼
Entwicklungsfluss der Integration
  Schritt 2 Konzept → Schritt 4 Build inkl. brand/ + CI-Lint
  → Tests (Fake-Package für Logik, pytest-HA für Flow/Migration/Repairs)
  → Release-Dreiklang → HACS-Update-Test + Orphan-Cleanup (Schritt 7, unverändert)

Regressionspfad
  tests/test_platform_hacs_preset.py   (Tier 2 Markers + Pins 5-Keys / 6-Rows)
  tests/scenarios/asserts/49-hacs-entity-naming.sh
    ← run.sh 49: sync in tmp-Projekt, dann Assert (run.sh:14-21)
```

## Optionen (bewertet)

### (a) Wo lebt IQS?

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(a1) Eigene Regel-Datei `rules/2-platform/hacs-iqs.md`** | eigene Lazy-Ladung, klare Trennung | braucht neuen `rules-presets.yaml`-Eintrag (`integration-development`-Muster `config/rules-presets.yaml:233-237`), neuer Platform-Prefix, zweite Skill-Datei; die Matrix würde bestehende Gates **duplizieren** statt referenzieren (zwei Wahrheiten) | **abgelehnt** |
| **(a2) Abschnitt in der bestehenden Rule (Referenz-Matrix)** | eine Wahrheit, referenziert bestehende Zeilen, keine Preset-/Prefix-Änderung, testbar über Marker | Rule wächst (heute 651 Zeilen) → Skill-Body länger (lazy, also nicht always-on) | **empfohlen** (D1) |
| **(a3) Optionale DoD-Kategorie (`dod-presets.yaml` + Schema + Resolver)** | IQS wird erzwingbar | neuer DoD-Key, `config/dod-presets.yaml`, Schema, Resolver, Tests — L-Umfang; die IQS-Regelnamen sind zwar verifiziert (Q1), ein Gate bleibt aber eigener Scope (Q8) | **zurückgestellt** (Q8) |

### (b) Lint: neue Variable vs. Konventions-String vs. festes HACS-Kommando

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(b1) Neue Variable `LINT_COMMAND`** (Schema + Cascade + Fallback + `_BUILTIN_VARS` + Defaults) | Agenten können das Projektkommando ausführen; symmetrisch zu `TEST_COMMANDS` | fünf Framework-Stellen (`config/project-config.schema.json:223-361`, `platform.py:329-334`, `config.py:266-292`, `placeholders.py:12-70`, `hacs.defaults.yaml`), kuratierte Allowlist war bewusst v1/YAGNI (`platform.py:319-328`), Setup-Wizard-Prompt, Leak-Risiko bei fehlendem Fallback | **zurückgestellt** (Q9) |
| **(b2) Nur Konventions-String (`CODE_CONVENTIONS+`)** — Status quo | null Aufwand | nicht ausführbar; Agent/CI kann Lint nicht fahren; der Typer bleibt ein Konventions-String ohne Kommando | **abgelehnt als alleinige Lösung** |
| **(b3) Feste HACS-Kommandos in Skill + CI-Snippet** | plattformdeterminiert (HA-Core nutzt `ruff`, IQS-`strict-typing` verlangt `mypy --strict`), sofort ausführbar, keine Schema-/Placeholder-Änderung, `pyproject.toml`-Snippet dokumentiert die Konfig | Projekte mit anderem Toolchain müssen Skill-Override oder eigene CI nutzen | **empfohlen** (D3) |

### (c) `runtime_data` als Ersatz vs. beide Muster

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(c1) `runtime_data` ersetzt `hass.data`** | ein Muster, IQS-konform, einfachste Regel | Services/Diagnostics über Entries hinweg brauchen weiter einen Index; bestehende Integrationen würden „regelwidrig"; bricht #1106-nahe Tests nicht, aber die Lehre | **abgelehnt** |
| **(c2) Beide Muster mit Entscheidungskriterium** | korrekt für Bestand und Neubau; IQS-`runtime-data` erfüllt; `hass.data` behält seinen legitimen Platz | zwei Muster = mehr Regeltext; Autoren müssen wählen | **empfohlen** (D2) |
| **(c3) Nur `hass.data` (Status quo)** | null Aufwand | widerspricht `runtime_data` und `strict-typing`; Issue-Kern | **abgelehnt** |

### (d) pytest-Harness als Default vs. dokumentierte Alternative

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(d1) Harness als Default (Fake-Package ersetzen)** | echte `hass`-Fixture, Migration/Repairs ehrlich testbar | schwere Deps, `custom_components/__init__.py`/`sys.path`-Fallen, `asyncio_mode`-Konflikte; bricht die bestehende HA-freie Logik-Test-Doktrin (Schritt 3 des Workflows) | **abgelehnt als Default** |
| **(d2) Harness als dokumentierte Alternative, gestaffelt nach Testart** | bestehender Stub bleibt gültig (Tests bleiben grün), Flows/Migration/Repairs bekommen den richtigen Harness, keine Dep-Pflicht | zwei Harnesses im Projekt; Auswahlentscheidung muss dokumentiert sein (genau das leistet die Tabelle) | **empfohlen** (D4) |
| **(d3) Nur Stub (Status quo)** | null Aufwand | Migration/Repair-Tests bleiben Mock-Theater; #1102-Lehre (MagicMock verschluckt fehlendes `await`, Regel `:389-391`) zeigt die Grenze | **abgelehnt** |

**Empfehlung:** (a2) + (b3) + (c2) + (d2), aufbauend auf additiven, marker-gepinnten Textänderungen;
keine neuen Dateien außer den Test-Ergänzungen.

## Entscheidungen (ADR-Kurzform)

| ID | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| **D1** | IQS ist nirgends referenziert (Gap 1); Regelnamen und Stufen sind verifiziert (Q1: 54 Regeln) | IQS wird **Abschnitt** der bestehenden Rule (a2), als Abdeckungsmatrix mit Status + Fundstelle; kein DoD-Flag, keine eigene Datei | Eine Wahrheit, kein Preset-Eintrag; nicht abgedeckte Regeln bleiben sichtbar als Lücke; Gate-Fähigkeit bleibt eigener Slice (Q8) |
| **D2** | `hass.data`-Dogma (`:87`) vs. `runtime_data` + IQS `strict-typing` (Gap 3) | `runtime_data` = Primärmuster, `hass.data[DOMAIN]` = Cross-Entry-Index (c2); Rule-Zeile, Debugging-Punkt 7, `hacs-developer:50/91/102` und Reviewer-Gate 9 gleichlautend | Kein Verbot, kein Migrationszwang; Reviewer prüft künftig „typisierter Entry vorhanden oder begründete Ausnahme" |
| **D3** | Lint fehlt (Gap 6); `mypy`-String ohne ausführbares Kommando | Kein `LINT_COMMAND` in diesem Slice (b3); Kommandos in Skill-CI + `pyproject`-Snippet; `CODE_CONVENTIONS+` bleibt unverändert (Q2 verifiziert: `mypy --strict`) | Fünf Framework-Dateien bleiben unangetastet; Lint ist ausführbar dokumentiert; Variable bleibt Follow-up (Q9) |
| **D4** | Testharness nur Stub (Gap 5) | Gestaffelte Harness-Wahl (d2): Fake-Package für HA-freie Logik, `pytest-homeassistant-custom-component` für Flow/Migration/Repairs, E2E auf Dev-Instanz | Bestehende Tests bleiben unverändert gültig; neue Integrationen haben ein ehrliches Muster; keine Dep-Pflicht im Framework |
| **D5** | Brand-Assets + Publish fehlen (Gaps 2, 7) | Beides in die bestehende Rule (Workflow-Schritt 4, Skelett, neuer Publish-Abschnitt) **und** in `templates/docs/RELEASE_PROCESS.hacs.md` | Keine neue Datei, keine neuen `platform.hacs`-Keys; Publish wird Teil des Release-Prozesses statt Fußnote |
| **D6** | Repairs nur im Migrationskontext (Gap 8-Rest) | Neuer Abschnitt „Repairs und Issue-Registry" nach dem Migrations-Rezept, mit Verweis statt Duplikat; `IssueError` nur mit `(unverifiziert)` | Kein Doppeltext zum Migrations-Fehlerpfad; `IssueError` bleibt Vorbehalt (Q5) |
| **D7** | Alle Änderungen sind Text in gepinnten Dateien | Jede neue Aussage bekommt genau einen Marker in `tests/test_platform_hacs_preset.py`; Szenario-49-Tokens nur additiv | Textänderungen sind regressionsgesichert; Einfügen in falsche Abschnitte fällt sofort auf (R2) |

## Umsetzungs-Schnitt (PR-Split)

**PR 1 (M, 5 Dateien): Architektur-Wahrheit + i18n-Rest**
`rules/2-platform/hacs-integration-development.md` (IC-1, IC-3-Namenslokalisierung),
`agents/2-platform/hacs-developer.md` (IC-5), `agents/2-platform/hacs-code-reviewer.md` (IC-5),
`tests/test_platform_hacs_preset.py` (IC-7, additiv), `tests/scenarios/asserts/49-hacs-entity-naming.sh`
(IC-7, additive Tokens). Reihenfolge: erst PR 1, weil #1106-Nacharbeiten dieselben Abschnitte berühren (R1).

**PR 2 (M, 5 Dateien): Brand-Assets + Publish**
`rules/2-platform/hacs-integration-development.md` (IC-2), `agents/2-platform/hacs-release.md`,
`agents/2-platform/hacs-devops-engineer.md` (IC-5), `templates/docs/RELEASE_PROCESS.hacs.md` (IC-8),
`tests/test_platform_hacs_preset.py` (IC-7). Keine Änderung an `hacs.defaults.yaml` (D5/IC-6).

**PR 3 (M, 6 Dateien): IQS-Matrix + Testharness + Lint + Repairs**
`rules/2-platform/hacs-integration-development.md` (IC-3, IC-4), `agents/2-platform/hacs-tester.md`
(IC-5), `agents/2-platform/hacs-devops-engineer.md` (Lint-Zeile, IC-5),
`tests/test_platform_hacs_preset.py`, `tests/scenarios/asserts/49-hacs-entity-naming.sh`,
`docs/INDEX.md` (Index-Zeile der Spec, `docs/INDEX.md:235-248`-Muster).

Gesamt: **L (Bounded, 14–16 Dateien inkl. Test-Ergänzungen)**; jedes PR einzeln **M**.
Kein PR fasst `scripts/lib/` an (D3); kein PR ändert die fünf `platform.hacs`-Keys.

## Acceptance Criteria (nummeriert, testbar)

Jedes AC nennt den Interface Contract, den es beobachtet (Pflicht: jedes AC mappt auf mindestens
einen IC). Prüfkommandos sind ohne Git-Zugriff formulierbar.

1. **AC-1 (IC-1, runtime_data-Regel):** *Given* `rules/2-platform/hacs-integration-development.md`,
   *when* der Architektur-Abschnitt (`:83` ff.) gelesen wird, *then* enthält er eine Regelzeile mit
   `runtime_data` und `ConfigEntry[` und eine zweite mit `hass.data` **und** dem Wort `Index`
   (Cross-Entry); der alte Regelzellen-Anfang „Entry-Registry in" steht nach der Änderung **nicht**
   mehr (Negativ-Assert auf den exakten alten Anfang `| Entry-Registry in`).
   Prüfung: `grep -n "runtime_data" rules/2-platform/hacs-integration-development.md` ≥ 1,
   `grep -c "hass.data" …` ≥ 1, Negativ-Pattern `0`.
2. **AC-2 (IC-1 + IC-5, Rule ↔ Agenten konsistent):** *Given* `agents/2-platform/hacs-developer.md`
   und `agents/2-platform/hacs-code-reviewer.md`, *when* geprüft wird, *then* enthält jede der
   beiden Dateien `runtime_data` ≥ 1× und keine Datei lehrt `hass.data` ohne den Index-Zusatz;
   Gate 9 in `hacs-code-reviewer.md:25` nennt `runtime_data`. Prüfung:
   `grep -c "runtime_data" agents/2-platform/hacs-developer.md agents/2-platform/hacs-code-reviewer.md`.
3. **AC-3 (IC-2, Brand-Assets):** *Given* die Rule, *when* Workflow-Schritt 4 und das
   Meta-Dateien-Skelett gelesen werden, *then* nennt beide `brand/icon.png`, und der
   Architektur-Baum in `agents/2-platform/hacs-developer.md:62-81` enthält `brand/`.
   Prüfung: `grep -n "brand/icon.png"` in Rule und Agent ≥ 1 je Datei.
4. **AC-4 (IC-2, `hacs.json` + Publish):** *Given* den `hacs.json`-Fence (`:434-440`),
   *when* die Keys extrahiert werden, *then* enthält er mindestens einen der freigegebenen
   Issue-Keys (`hide_default_branch`, `zip_release`, `filename`, `country`, `persistent_directory`,
   Mindest-`hacs`-Version) **und** weiterhin `name`, `render_readme`, `homeassistant`; der Satz
   `iot_class` gehört **nur** ins `manifest.json` (`:460`) bleibt wörtlich vorhanden; die neue
   Publish-Checkliste enthält `topics`/`description`/Badge-Marker.
   Prüfung: `grep -c "iot_class" rules/…` unverändert, Marker-Asserts in `tests/test_platform_hacs_preset.py`.
5. **AC-5 (IC-3, IQS-Matrix vollständig):** *Given* den neuen IQS-Abschnitt, *when* die Tabelle
   geparst wird, *then* hat sie die Kopfzeile `| IQS-Regel |` und ≥ 7 Datenzeilen; jede Zeile mit
   `abgedeckt` hat eine nichtleere Fundstelle (Datei:Zeile oder `:NN`), jede Zeile ohne Fundstelle
   trägt `(Freigabe-Vorbehalt)`; die Regeln `config-flow`, `entity-unique-id`, `has-entity-name`,
   `runtime-data`, `test-before-configure`, `unique-config-entry` kommen vor.
   Prüfung: Tabellen-Parser-Test in `tests/test_platform_hacs_preset.py` (Zeilen zählen wie der
   6-Row-Pin `:555-561`).
6. **AC-6 (IC-3 + IC-5, EntityCategory + icons.json):** *Given* Rule und Reviewer, *when* geprüft
   wird, *then* enthält die Namenslokalisierungs-Tabelle `_attr_entity_category` mit
   `config`/`diagnostic`, `hacs-code-reviewer.md` hat eine Gate-Zeile dazu, und direkt nach dem
   `translations`-Skelett steht ein `icons.json`-Block mit `entity.<platform>.<key>`.
   Prüfung: Marker-Asserts (`_attr_entity_category`, `icons.json`) in Test + Reviewer-Gate-Zähler
   (Gates 1-11 unverändert, neue Zeilen **nach** `:27`).
7. **AC-7 (IC-4, Harness gestaffelt):** *Given* den Test-Abschnitt, *when* gelesen, *then* nennt er
   `pytest-homeassistant-custom-component`, `MockConfigEntry`, `enable_custom_integrations` und
   `asyncio_mode`; der bestehende Fake-Package-Fence (`:586-614`) ist unverändert (Marker
   `_FAKE_MODULES` vorhanden, Abschnitt „Test-Trick" existiert weiter).
   Prüfung: Marker-Asserts; `grep -c "_FAKE_MODULES"` == 1.
8. **AC-8 (IC-4, Lint-Job):** *Given* das CI-Snippet (`:548-576`), *when* der YAML-Block geparst
   wird, *then* existieren die Jobs `validate-hacs` (`hacs/action`) und `validate-hassfest`
   (`hassfest`) unverändert **und** ein dritter Job mit `ruff check`; zusätzlich enthält der
   `pyproject`-Snippet `[tool.ruff]` und `[tool.mypy]`.
   Prüfung: Fence per Regex extrahieren, `yaml.safe_load`, Job-Namen asserten (Muster der
   bestehenden Fence-Tests `:661-670`).
9. **AC-9 (IC-4, Repairs + IssueError-Vorbehalt):** *Given* den Repairs-Abschnitt, *when* gelesen,
   *then* nennt er `ir.async_create_issue`, `translation_key`, `issues`-Block in `strings.json` und
   `ir.async_delete_issue`; jede `IssueError`-Nennung trägt den Marker `(unverifiziert)` und keine
   Zeile macht `IssueError` zur Pflicht (Negativ-Assert: kein `MUSS.*IssueError`-Satz).
   Prüfung: Marker-Asserts + Regex-Negativ.
10. **AC-10 (IC-6, keine neue Variable):** *Given* den Slice, *when* `grep -R "LINT_COMMAND"`
    über `rules/ agents/ platform-configs/ config/` läuft, *then* 0 Treffer; `_CASCADED_VARIABLE_FIELDS`
    (`platform.py:329-334`), `_VARIABLE_FALLBACKS` (`config.py:266-292`) und `_BUILTIN_VARS`
    (`placeholders.py:12-70`) sind unverändert; `platform-configs/hacs.defaults.yaml` hat genau fünf
    `platform.hacs`-Keys. Prüfung: `python3 -m pytest tests/test_platform_defaults_yaml.py
    tests/test_platform_hacs_preset.py -q` grün (Pins `:378-399`), Grep-Zähler 0.
11. **AC-11 (IC-7, Marker + Bestandspins):** *Given* `tests/test_platform_hacs_preset.py`,
    *when* die Suite läuft, *then* sind die bestehenden Pins unverändert grün — genau 6
    Release-Naming-Zeilen (`:561`), genau 5 `platform.hacs`-Keys (`:391`), genau eine F4-Zeile
    (`:1102`) — und die neuen Marker-Asserts laufen. Prüfung:
    `python3 -m pytest tests/test_platform_hacs_preset.py -q`.
12. **AC-12 (IC-7 + IC-8, Szenario + Doku):** *Given* ein frischer Sync, *when*
    `tests/scenarios/run.sh 49` läuft, *then* endet es mit `ASSERT OK (49-hacs-entity-naming)`;
    `templates/docs/RELEASE_PROCESS.hacs.md` enthält in der Pre-Release-Checkliste ein ausführbares
    Lint-Kommando und die `brand/icon.png`-Zeile; `python3 scripts/sync.py --validate` ist grün und
    `docs/INDEX.md` enthält eine `specs/2026-12-13-hacs-best-practice-676-spec.md`-Zeile
    (doc-index-check).

## Offene Fragen + Risiken

### Offene Fragen (jeweils mit Default)

| ID | Frage | Default |
|---|---|---|
| **Q1** | Sind die im Issue zitierten IQS-Regelnamen und Stufen (Bronze/Silver/Gold/Platinum) aktuell und richtig zugeordnet? | **verifiziert (2026-12-13, S1, S2, S4–S7):** 54 Regeln — 20 Bronze / 10 Silver / 21 Gold / 3 Platinum; `entity-translations` = **Gold** (nicht Bronze); `test-coverage` (> 95 %) = Silver, **Prüfung im Review**, kein Maschinen-Gate; `runtime-data` = Bronze; `config-entry-unloading` = Silver; `devices`, `diagnostics` = Gold; `strict-typing`, `async-dependency`, `inject-websession` = Platinum. Die Issue-Liste ist damit nicht abschließend (Anhang A/B) |
| **Q2** | `pyright` (HA-Core/IQS `strict-typing`) vs. `mypy --strict` (`hacs.defaults.yaml:80`): welcher Typer ist verbindlich? | **verifiziert:** `mypy --strict` (IQS `strict-typing`), `pyright` ist nicht belegt; Rule/Lint-Job nutzen `mypy --strict`, `CODE_CONVENTIONS+` bleibt unverändert |
| **Q3** | Sind Brand-Assets Pflicht, und welcher Weg gilt (lokal vs. brands-Repo)? | **verifiziert:** Brand-Assets sind **Pflicht für die HACS-Action** (`exit(1)` bei Fehlen); zwei Wege: `custom_components/<domain>/brand/icon.png` **oder** Listung im brands-Repo; lokal ab HA 2026.3 vorrangig, `custom_integrations/` im brands-Repo ist legacy. HACS prüft **nur Existenz**; 256×256/512×512-PNG ist brands-Repo-Spezifikation, kein HACS-Check |
| **Q4** | Semantik der `hacs.json`-Keys (`hide_default_branch`, `zip_release`/`filename`, `country`, `persistent_directory`, Mindest-`hacs`-Version). | **verifiziert (2026-12-13, S11–S15):** `name` **Pflicht**; `render_readme` **nur schema-akzeptiert, undokumentiert**; `country` **String oder Array** (Doku widersprüchlich); `zip_release` **nur mit `filename`**; `persistent_directory` nur für Integrations; Description + Topics **Pflicht**; `my.home-assistant.io`-Badge **Komfort**; Releases: `publish/integration/` „preferred but not required" vs. `publish/include/` „at least one release" — beide nebeneinander nennen |
| **Q5** | Existiert `IssueError` in der aktuellen HA-Version als öffentliche Klasse, und ab welcher Version? | Nur mit `(unverifiziert)` nennen; Repairs-Muster bleibt `ir.async_create_issue` (belegt im Repo `:327-343`) |
| **Q6** | Keypfad in `icons.json`: `entity.<platform>.<key>.default` (oder `.state`, oder Attribute)? | **verifiziert (2026-12-13, S8):** `{"entity": {"<platform>": {"<translation_key>": {"default": "mdi:…", "state": {…}, "range": {"min": …, "max": …}}}}}` — `default` Pflicht, `state` optional, `range` nur numerisch |
| **Q7** | `pytest-homeassistant-custom-component`: Version, `custom_components/__init__.py`-Notwendigkeit, `asyncio_mode`-Kollisionen mit Projekt-Plugins? | Harness ohne Versionspin dokumentieren; keine Pflicht-Dependency im Framework |
| **Q8** | Soll IQS später eine DoD-Kategorie/Gate werden (neue `dod-presets.yaml`-Kategorie)? | Nicht in diesem Slice; Follow-up-Issue nach Q1-Verifikation |
| **Q9** | Wird `LINT_COMMAND` als echte Variable gebraucht (zweites HACS-Projekt mit anderem Toolchain)? | Nein in diesem Slice (b3); Follow-up mit der Vier-Stellen-Registrierung aus IC-6 |
| **Q10** | Dürfen die Issue-Keys in `hacs.json` überhaupt alle gemeinsam gesetzt werden (Validierungsregeln)? | Nur die freigegebenen Keys; bei Unklarheit einzelne Keys weglassen statt raten |

### Risiken

- **R1 (Dateikollision mit #1106):** dieselbe Zieldatei, dieselben Abschnitte (Entities, Migration,
  Release). Minderung: PR 1 zuerst, Migrationsrezept-Fence und Release-Naming-Abschnitt nicht
  anfassen; #1106-Nacharbeiten nach PR 1 rebasen.
- **R2 (Pin-Kollision):** drei harte Pins (5 `platform.hacs`-Keys `:391`, 6 Release-Naming-Zeilen
  `:561`, 49-Token/AST `:28-101`) brechen bei Textänderungen an der falschen Stelle. Minderung:
  AC-4/AC-11/AC-12 prüfen genau das; neue Abschnitte außerhalb dieser Bereiche platzieren.
- **R3 (Dogmen-Widerstand):** Gap 3 widerspricht der bisherigen „eisernen Regel"; Autoren und
  Reviewer, die `hass.data` gewohnt sind, könnten die neue Zeile als Rückschritt lesen. Minderung:
  beide Muster mit Kriterium (D2), kein Verbot, Reviewer-Gate nur als Prüfpunkt.
- **R4 (unverifizierte externe Fakten):** Q5 und Q7 sind weiterhin offene Issue-Behauptungen; Q1–Q4 sind
  verifiziert (Anhang A/B), Q6 ebenfalls. Wenn eine der offenen Aussagen falsch ist, muss die Rule nachgezogen werden. Minderung: Vorbehalt-Marker im Text, keine harten Gates,
  Checkliste statt Zwang — Korrektur ist eine Textänderung, kein Umbau.
- **R5 (Kontext-Budget):** die Rule wächst über 651 Zeilen; im `lazy`-Preset ist nur die
  SKILL.md-Description always-on (`config/rules-presets.yaml:233-237`), der Body wird geladen —
  dennoch Skill-Größe nach PR 3 messen; keine Volltext-Duplikate in Agenten (IC-5).
- **R6 (Doppelaufwand Gap 4/8):** ohne den expliziten Rest-Scope würden Plan-Tasks das bereits
  umgesetzte Naming erneut schreiben und das Migrations-Repair-Issue duplizieren. Minderung:
  Rest-Scope-Tabelle oben ist bindend; AC-6/AC-9 prüfen nur die zwei Rest-Punkte je Gap.
- **R7 (Doku-Index):** neue Spec-Seite ohne `docs/INDEX.md`-Zeile → `doc-index-check` meldet
  `unlisted-dir`/fehlende Zeile (#1314-Politik). Minderung: AC-12 verlangt die Index-Zeile im PR 3.

## Trace-Anker

- `spec-id: SPEC-hacs-best-practice-676`
- Issue #676. Verwandt: #1106, #1102, #675, #763/#766, #728/#729, #534, #1314.
- Plan muss `**Spec:** docs/specs/2026-12-13-hacs-best-practice-676-spec.md` und diesen `spec-id`
  referenzieren.

## Anhang A — Quellenregister (Abruf durchgängig 2026-12-13)

| ID | URL |
|---|---|
| S1 | https://contributors.home-assistant.io/core/quality-scale/rules/ |
| S2 | https://contributors.home-assistant.io/core/quality-scale/ |
| S3 | https://contributors.home-assistant.io/core/quality-scale/rules/brands/ |
| S4 | https://contributors.home-assistant.io/core/quality-scale/rules/test-coverage/ |
| S5 | https://contributors.home-assistant.io/core/quality-scale/rules/strict-typing/ |
| S6 | https://contributors.home-assistant.io/core/quality-scale/rules/entity-translations/ |
| S7 | https://contributors.home-assistant.io/core/quality-scale/rules/runtime-data/ |
| S8 | https://contributors.home-assistant.io/core/quality-scale/rules/icon-translations/ |
| S9 | https://contributors.home-assistant.io/core/quality-scale/rules/repair-issues/ |
| S10 | https://contributors.home-assistant.io/blog/2026/02/24/brands-proxy-api/ |
| S11 | https://hacs.xyz/docs/publish/integration/ |
| S12 | https://hacs.xyz/docs/publish/start/ |
| S13 | https://hacs.xyz/docs/publish/include/ |
| S14 | https://raw.githubusercontent.com/home-assistant/brands/master/README.md |
| S15 | hacs/integration (HEAD): `custom_components/hacs/validate/*.py`, `utils/validate.py` |
| S16 | https://contributors.home-assistant.io/core/integrations/file-structure/ |

Hinweis: `developers.home-assistant.io/docs/core/integration-quality-scale/*` leitet auf `contributors.home-assistant.io` um — letztere Domain ist kanonisch.

## Anhang B — Vorbehalte-Status

| Frage | Status zum 2026-12-13 | Beleg |
|---|---|---|
| Q1 IQS-Regeln/Stufen | verifiziert | S1, S2, S4–S7 |
| Q2 Typer | verifiziert — **mypy**, nicht pyright | S5 |
| Q3 Brand-Assets | verifiziert — Pflicht, zwei Wege, lokal ab HA 2026.3 vorrangig, `custom_integrations/` legacy | S3, S10, S11, S14, S15 |
| Q4 `hacs.json`/Publish | verifiziert; ein dokumentierter Widerspruch bei Releases | S11, S12, S13, S15 |
| Q5 `IssueError` | **offen (UNVERIFIABLE)** — belegt ist `ir.async_create_issue` | S9 |
| Q6 `icons.json`-Keypfad | verifiziert | S8 |
| Q7 Harness-Details (`asyncio_mode`) | offen | — |
| Q8–Q10 | offen (unberührt) | — |

Summe: 5 verifiziert (Q1, Q2, Q3, Q4, Q6), 5 offen (Q5, Q7, Q8–Q10).

## Anhang C — Trace
`spec-id: SPEC-hacs-best-practice-676` — Plan-Referenz: `docs/plans/2026-12-13-hacs-best-practice-676-plan.md`.
