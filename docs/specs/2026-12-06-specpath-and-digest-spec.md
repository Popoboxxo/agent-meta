# Spec-Pfad sichtbar machen (deaktivierter Workflow) + Digest-Test-Konsolidierung — Spec

> Status: APPROVED (2026-12-06)
> **Rev. 1.2 (2026-12-06):** Runde 2 — APPROVED, keine Änderung nötig.
> **Rev. 1.1 (2026-12-06):** Review-Runde 1 eingearbeitet — 2 Blocker
> (Integrationspunkt erreichte das Konsumentenprojekt nicht; Fund-Bedingung und
> AC-1406.4 widersprachen sich), 6 Major (u. a. „Testname ist ein Vertrag" war
> falsch), 6 Minor (u. a. Finding-ID-Stil), 6 Faktenfehler.
> **Issues:** #1406 (Spec-Pfad nicht deklariert/validiert bei deaktiviertem
> Workflow), #1425 (doppelte Fixture-Digest-Prüfung).
> **Batch:** 2026-12-06, PR-2 von 4.
> **spec-id:** `SPEC-specpath-and-digest-2026-12-06`
> **Basis:** `main` @ `2c595183d0675e47ad09d8c0e88be3207a055163`.

**Warum #1406 und #1425 in einem PR:** beide sind „ein Detektor meldet dasselbe
zweimal bzw. gar nicht" — Test-/Konsistenzthema ohne Produktionsverhalten,
zusammen ~8 Dateien (M).

**Bewusster Scope-Schnitt (D-1):** der im Issue als Option C genannte Hinweis in
den **gerenderten Kontextdateien** entfällt. `rules/1-generic/use-orchestrator.md`
rendert in **neun** Provider-Kontexte, die im AC-01-Manifest gepinnt sind
(`tests/fixtures/ac01-baseline/hashes.json:167` Claude-Rules, `:181`
`Claude/CLAUDE.md`, `:282` Codex, `:420` Continue, `:535` Copilot, `:743`
Gemini, `:843` KimiCode, `:968` Mammouth, `:1096` Opencode, `:1224` ZCode) —
ein einziges Byte dort bewegt `hashes.json` **und** `_FIXTURE_TREES["ac01-baseline"]`
(`tests/test_opencode_v2_surface.py:5625`) und damit einen Rebaseline, der mit
jedem anderen PR dieses Batches kollidiert. Das Issue erlaubt ausdrücklich
„… oder das bewusst dokumentierte Gegenteil"; AC-1406.8 hält es fest.

## Problem

### #1406 — kanonischer Spec-Pfad ist unsichtbar, wenn der Workflow aus ist

Die Aspekt-Tabelle (Seed-Präzedenz `config/spec-plan-groups.yaml:8-13`):

| Aspekt | Beleg | Verhalten bei `seed=false` |
|---|---|---|
| `scaffold` | `config/spec-plan-groups.yaml:25-29`, `scripts/lib/spec_plan_scaffold.py:59-60` | `log.skip("spec-plan-workflow", "disabled")`, kein `docs/specs` |
| `consistency-noop` | `scripts/lib/consistency/spec_plan.py:178-180` | `check_spec_plan_workflow` → `[]` |
| `rules-channel` | `config/rules-presets.yaml:223-235` | fünf Regeln nicht ausgeliefert |
| `template-conditional` | `config/spec-plan-groups.yaml:30-34`, `scripts/lib/config.py:3320-3324` | `SPEC_PLAN_WORKFLOW_ENABLED=false` |

Der Default `docs/specs` existiert nur als Code-Konstante
(`scripts/lib/artifact_scaffold.py:33-35`). Ein Agent, der eine Spec schreiben
will, sieht den Pfad nirgends — nicht im Kontext, nicht im Sync-Output (nur
`[SKIP]`), nicht als Finding.

**Zwei Issue-Aussagen sind am HEAD überholt:**

1. Das Issue sagt, im gepinnten `2.0.0-beta.9` gebe es keine
   `artifact-locations`-Matrix. Am HEAD gibt es sie
   (`config/artifact-locations-presets.yaml`,
   `scripts/lib/consistency/artifact_locations.py:430-462`).
2. Ihr Legacy-Wächter `artifact-locations.legacy-write` (`:365-386`) deckt den
   Befund **nicht** ab: er meldet nur **neue** Inhalte außerhalb der
   Sync-Baseline (`:369-376`, Baseline aus `.meta-config/artifact-locations.resolved.json`,
   `:138-156`). Bestehende Dateien sind in der Baseline und damit stumm — genau
   der gemeldete Fall.

Was am Code fehlt:

- **Kein Check „Specs liegen in einer fremden Ablage".** Der
  `check_artifact_locations`-Satz (`:452-461`) prüft Template-Literale,
  Inline-Promises, fehlende Klassen-Verzeichnisse (`missing-dir`, `:339-359`),
  Alias-Divergenz und Legacy-**Writes** — keiner vergleicht vorhandene
  Spec-Dokumente gegen den kanonischen Pfad.
- **`missing-dir` ist stumm, wenn die Matrix aus ist** (`:447-448`), und läuft
  ohnehin nur für `mode: files` (`:341-346`); der Scaffold für
  `specs`/`plans`/`spikes` ist zusätzlich seed-gated
  (`scripts/lib/artifact_scaffold.py:120-127`).
- **`sync.py --validate` hat den Check nicht**, weil der einzige Spec-Check
  `check_spec_plan_workflow` seed-gated ist
  (`scripts/lib/consistency/spec_plan.py:178-180`,
  `scripts/lib/spec_plan_validate.py:85-90`, `scripts/sync.py:447`).

### #1425 — derselbe Fixture-Digest wird zweimal geprüft

| Test | Zeile | Verhalten |
|---|---|---|
| `test_ac_t4_fixtures_unchanged` | `tests/test_opencode_v2_surface.py:5646-5664` | eigene Mismatch-Liste, Meldung nennt **kein** `scripts/rebaseline.py` |
| `test_fixture_tree_digests_consistent` | `:5686-5695` | dieselben drei Digests über `_fixture_digest_report` (`:5667-5683`) **plus** Namensmenge (`:5689-5691`) |
| `test_fixture_digest_mismatch_message_names_rebaseline` | `:5698-5710` | prüft `_fixture_digest_report` **direkt**, nicht den Konsolidierungs-Test — bleibt |

Ein Drift erzeugt heute **zwei** Fehlschläge unterschiedlicher Qualität.

**Korrigiert (Review R1): der Testname ist KEIN Vertrag.**
`scripts/lib/rebaseline.py:461-462` behandelt `AC-T4` als Sonderfall und
wertet ihn **in-process** über `_ac_t4_status` (`:367-384`) aus;
`_load_fixture_digester` (`:339-364`) lädt aus dem Testmodul nur
`_fixture_tree_sha256` und `_FIXTURE_TREES` (`:364`). Der Detector-Node-ID in
`PinSpec("AC-T4", …, ("tests/test_opencode_v2_surface.py::test_ac_t4_fixtures_unchanged",), "auto")`
(`:270`) wird für AC-T4 **nie** an `_detector_cmd` (`:426-439`) gereicht und
nie ausgeführt. Kein Test pinnt diesen String
(`tests/test_rebaseline_helper.py:287-305` prüft nur Klassen/Pfade/Aktionen;
`tests/test_rebaseline_impact_dedup.py:84` filtert AC-T4 aus dem
Detector-Set).

**Der echte, unverhandelbare Vertrag ist ein anderer:** das Modul
`tests/test_opencode_v2_surface.py` muss importierbar bleiben und
`_fixture_tree_sha256` sowie `_FIXTURE_TREES` weiterhin exportieren. Bricht
der Import, fängt `_ac_t4_status` jede Exception und liefert `"n/a"`
(`:371-374`) — und `"n/a"` ist **kein** Drift (`impact_report` `:476-478`,
`check_only_drift`). Ein kaputter Umbau deaktiviert die AC-T4-Erkennung
still, mit grünem `--check-only`. Deshalb AC-1425.6.

## Ziel

**#1406**

1. Ein Check meldet Spec-Dokumente in bekannten Legacy-Ablagen, wenn der
   Workflow **aus** ist und der kanonische Pfad ein anderer ist — sichtbar im
   Konsumentenprojekt über `sync.py --validate` **und** im Sync-Output.
2. Der Sync nennt den kanonischen Pfad immer, auch ohne Legacy-Dateien.
3. Bei aktivem Workflow ändert sich **nichts**.
4. Der Check läuft gegen das **Projekt**, nicht gegen den Framework-Checkout.

**#1425**

5. Genau **ein** Test prüft die drei `_FIXTURE_TREES`-Digests, über
   `_fixture_digest_report`, mit der `rebaseline.py`-Meldung.
6. Die Fixture-Namensmengen-Prüfung bleibt.
7. AC-T4 bleibt nachweislich **aktiv** (`"ok"`, nicht `"n/a"`).

## Nicht-Ziele

- D-1: kein `{{#unless ...}}`-Hinweis in `rules/1-generic/use-orchestrator.md`
  (Begründung oben; Kosten: neun gepinnte Renders).
- Keine Änderung der Seed-/Aspekt-Auflösung
  (`scripts/lib/dod.py:276-306`).
- Keine automatische Migration/Verschiebung bestehender Dateien.
- Kein Seed-unabhängiges Scaffold von `docs/specs` (Issue-Option B, dort
  verworfen).
- Keine Änderung an `rapid-prototyping` (`config/dod-presets.yaml:56-71`).
- Keine Änderung an `_FIXTURE_TREES`, den Fixture-Bäumen,
  `scripts/lib/rebaseline.py`, `scripts/lib/rebaseline_pipeline.py` oder
  `_fixture_digest_report`.
- Keine Änderung an `check_spec_plan_workflow`-Semantik.
- Kein Rename von `test_ac_t4_fixtures_unchanged` (Hygiene, kein Vertrag —
  siehe Korrektur oben; der Name bleibt, damit der Detector-Eintrag `:270`
  nicht falsch wird).

## Interface Contracts

### Neu: `check_spec_plan_locations` in `scripts/lib/consistency/spec_plan.py`

```python
LEGACY_SPEC_DIRS: tuple[str, ...] = (
    "docs/superpowers/specs", "docs/specifications", "docs/design",
)

def check_spec_plan_locations(
    project_root: Path,
    config: dict | None = None,
    *,
    agent_meta_root: Path | None = None,
) -> list[Finding]: ...
```

- **Bedingung (Review B2, korrigiert):** der Check meldet nur, wenn der
  aufgelöste Seed **`false`** ist —
  `resolve_spec_plan_bundle(config, agent_meta_root)["consistency-noop"] is False`.
  Das ist genau der Zustand, den das Issue beschreibt, und es hält AC-1406.4
  einlösbar. Ist die Seed-Auflösung nicht möglich (kein `agent_meta_root`,
  keine Config), gilt **fail-closed im Sinne des Issues**: kein Finding
  (kein Rauschen ohne belegten Zustand), aber die Sichtbarkeitszeile aus
  AC-1406.3 bleibt.
- Kanonischer Pfad: `config["spec-plan-workflow"]["paths"]["specs"]`, Default
  `docs/specs` — dieselbe Auflösung wie `scripts/lib/config.py:3318`.
- Ein `Finding` pro Legacy-Kandidat mit `count > 0`:
  - `Severity.WARNING`
  - `check == "spec_plan_legacy_location"` (Snake-Case wie
    `spec_plan_legacy` `:298`, `spec_plan_no_placeholder` `:388` — Review M1)
  - `file` = Legacy-Pfad (projekt-relativ, `_rel`-Form `:342-346`)
  - `message` = `"<n> spec document(s) in '<legacy>'; canonical is '<canonical>'"`
  - `suggestion` wörtlich:
    `"set spec-plan-workflow.paths.specs: <canonical> or migrate the files; legacy locations are never adopted automatically"`
- Kein Fund, wenn `legacy == canonical` oder `count == 0`.
- **Fail-soft:** nicht lesbares Verzeichnis, `config=None`, fehlender Block →
  kein `raise`, bestmöglich `[]`. Nur `.md` zählen, keine Inhaltsanalyse.
- `_rel` und `_glob` (`:312-319`) werden wiederverwendet, nicht neu gebaut.

### Geändert: `scripts/consistency-check.py` — **Signatur erweitert** (Review B1)

```python
def run_checks(
    root: Path,
    changed_only: bool = False,
    specific_file: Path | None = None,
    include_temp_literals: bool = True,
    *,
    project_root: Path | None = None,
    config: dict | None = None,
) -> list[Finding]: ...
```

- `root` bleibt der **Framework**-Baum (das ist, was alle bestehenden Checks
  erwarten; `check_artifact_locations(_AGENT_META_ROOT, root, project_config)`
  `:276` macht es heute schon zweistufig).
- Neu: `if project_root is not None: findings += check_spec_plan_locations(project_root, config, agent_meta_root=root)`
  direkt nach `check_artifact_locations` (`:276`).
- Ohne `project_root` (Standalone-CLI `python3 scripts/consistency-check.py`,
  `:356`) läuft der Check **nicht** — es gibt dann kein Konsumentenprojekt.

### Geändert: `scripts/lib/cli_commands.py` — `_handle_validate` (Review B1)

- `_run_consistency_checks(agent_meta_root)` (`:1849`, Definition `:163-187`)
  bekommt zwei zusätzliche Keyword-Parameter `project_root` und `config` und
  reicht sie an `module.run_checks(agent_meta_root, …, project_root=…, config=…)`
  (`:184-185`) weiter.
- Der Aufruf in `_handle_validate` übergibt `ctx.project_root` und
  `ctx.config`.
- **Warum das der richtige Ort ist:** `run_checks` bekam bisher nur
  `agent_meta_root`; im Submodul-Layout ist das `<project>/.agent-meta`, nicht
  das Projekt. Genau diese Falle ist im Repo dokumentiert
  (`docs/superpowers/specs/2026-09-13-spec-plan-workflow-design.md:719-741`,
  `:721-725` nennt `cli_commands.py` als Quelle des falschen Wurzelverzeichnisses).
- **Selbsttest-Falle:** in agent-meta selbst sind `agent_meta_root` und
  `project_root` identisch (`scripts/lib/config.py:1819`), deshalb maskiert ein
  Test im eigenen Repo den Fehler. AC-1406.9 verlangt deshalb einen
  Layout-Test mit **verschiedenen** Wurzeln.

### Geändert: `scripts/lib/sync_pipeline.py`

- In `_sync_stage_knowledge_and_isolation` (`:1936`, Aufrufstelle `:1950` —
  Symbolname korrigiert, Review M2) wird nach dem Scaffold-Aufruf **immer**
  `log.note("spec-plan-workflow", f"canonical specs dir is {canonical}")`
  geschrieben (`scripts/lib/log.py:87`), und bei vorhandenen Legacy-Dateien
  zusätzlich **eine `log.warn`-Zeile je Kandidat** (Review M5; `log.warn`
  dedupliziert nur byte-identische Meldungen, `:51-53`).
- Die Funktion nutzt `check_spec_plan_locations`, keinen zweiten Zähler.
- Der bestehende `[SKIP]`-Pfad (`scripts/lib/spec_plan_scaffold.py:59-60`)
  bleibt unverändert.

### Geändert: `tests/test_opencode_v2_surface.py`

- `test_ac_t4_fixtures_unchanged` (`:5646-5664`) wird der **einzige**
  Digest-Test: Namensmengen-Assertion aus `:5689-5691` wandert hinein, der
  Digest-Vergleich läuft über `_fixture_digest_report` (`:5667-5683`).
- `test_fixture_tree_digests_consistent` (`:5686-5695`) entfällt.
- `_fixture_tree_sha256` (`:5631-5643`), `_fixture_digest_report` (`:5667-5683`)
  und `test_fixture_digest_mismatch_message_names_rebaseline` (`:5698-5710`)
  bleiben unverändert.
- **Kein** „do not rename because rebaseline.py pins it"-Kommentar — das wäre
  eine falsche Zusicherung (siehe Korrektur im Problem-Abschnitt).

## Datenfluss

```
sync.py --validate
  └─ _handle_validate(ctx)                       [ctx.project_root, ctx.config]
       └─ _run_consistency_checks(agent_meta_root, project_root=…, config=…)
            └─ run_checks(agent_meta_root, project_root=…, config=…)
                 ├─ check_artifact_locations(agent_meta_root, root, config)   [unverändert]
                 └─ check_spec_plan_locations(project_root, config, agent_meta_root=agent_meta_root)
                      ├─ seed == false ?  nein → []        [Wächter]
                      └─ ja → zählt *.md je LEGACY_SPEC_DIRS
                           └─ Finding(WARNING, spec_plan_legacy_location, file=legacy)

sync (plain)
  └─ _sync_stage_knowledge_and_isolation
       ├─ scaffold_spec_plan_dirs(...)            [unverändert]
       ├─ log.note(canonical specs dir)           [immer]
       └─ log.warn(je Legacy-Kandidat mit Treffern)

tests/test_opencode_v2_surface.py
  └─ test_ac_t4_fixtures_unchanged              [einziger Digest-Test]
       ├─ set(_FIXTURE_TREES) == {drei Namen}
       └─ _fixture_digest_report(...) == []      [Meldung nennt scripts/rebaseline.py]
```

## Acceptance Criteria

**#1406**

1. **AC-1406.1:** Ein Projekt mit aufgelöstem Seed `false` und ≥1 `.md` in
   `docs/superpowers/specs` erzeugt beim Sync **eine WARN-Zeile je
   Legacy-Kandidat mit Treffern** (nicht global genau eine), jeweils mit
   Anzahl, Legacy-Pfad, kanonischem Pfad und dem Snippet
   `spec-plan-workflow.paths.specs: <canonical>`.
2. **AC-1406.2:** `python3 scripts/sync.py --validate` meldet denselben
   Zustand als Finding (`spec_plan_legacy_location`, WARNING, `file` =
   Legacy-Pfad) — im **Konsumentenlayout** (Submodul), nicht nur im
   Framework-Checkout.
3. **AC-1406.3:** Ein Projekt mit 0 Legacy-Dateien erzeugt **kein** Finding,
   aber weiterhin die Sichtbarkeitszeile mit dem kanonischen Pfad
   (`log.note`, nicht `log.warn`).
4. **AC-1406.4:** Bei aufgelöstem Seed `true` entstehen **0** Findings aus
   `check_spec_plan_locations` — auch dann, wenn `docs/superpowers/specs`
   gefüllt ist. (Das ist der Regressionsschutz für agent-meta selbst:
   `.meta-config/project.yaml:57-58` setzt `enabled: true`, `paths.legacy`
   nennt `docs/superpowers/specs` (`:63-65`), und dort liegen 13 `.md`.)
5. **AC-1406.5:** Der Check ist fail-soft: `config=None`, fehlender Block und
   ein nicht lesbares Verzeichnis liefern `[]` ohne Exception. Der
   Unlesbarkeits-Test **monkeypatcht** `Path.iterdir`/`Path.glob` auf
   `PermissionError` (Review m6 — `chmod 000` ist unter Root-CI wirkungslos und
   `glob` liefert bei fehlender Lesbarkeit leer statt zu werfen).
6. **AC-1406.6:** Ist `paths.specs` explizit auf einen der Legacy-Pfade
   gesetzt, entsteht kein Fund (Idempotenz).
7. **AC-1406.7:** `pytest tests/test_spec_plan_migration.py
   tests/test_spec_plan_enabled_render_paths.py
   tests/test_consistency_artifact_locations.py` bleibt ohne Änderung grün.
8. **AC-1406.8:** Die Doku nennt die Präzedenz
   `spec-plan-workflow.paths.specs` > Default `docs/specs`, sagt, dass
   Legacy-Ablagen **nicht** automatisch übernommen werden, und hält das
   bewusste Gegenteil zu Issue-Option C fest (kein Hinweis in gerenderten
   Kontextdateien, Begründung: neun gepinnte Provider-Renders). Zielort:
   `docs/guides/features/commands.md`, **nach** dem schließenden `---` des
   `## Verfügbare Framework-Commands`-Blocks — der Test schneidet an der
   ersten `\n---\n` (`tests/test_commands_docs_consistency.py:60-61`), eine
   Einfügung davor leert den geprüften Bereich und macht ihn rot (Review m5).
9. **AC-1406.9 (Layout-Beweis):** Ein Test setzt `agent_meta_root` und
   `project_root` auf **verschiedene** `tmp_path`-Bäume, legt
   `<project>/docs/superpowers/specs/x.md` an und prüft, dass
   `run_checks(agent_meta_root, project_root=project, config=...)` das Finding
   liefert. Ohne diesen Test ist der Blocker aus Runde 1 unsichtbar.

**#1425**

10. **AC-1425.1 (Rewrite der Review-M3-kritisierten AC):** Genau eine
    Testfunktion vergleicht `_FIXTURE_TREES` gegen die Fixture-Bäume, **und**
    diese Funktion ist `test_ac_t4_fixtures_unchanged` **und** sie ruft
    `_fixture_digest_report` auf. Nachgewiesen per AST/Quelltext-Assertion
    (die Funktion referenziert `_fixture_digest_report` und `set(_FIXTURE_TREES)`),
    nicht per `grep`-Zähler — der Zähler steht schon heute auf 1
    (`tests/test_opencode_v2_surface.py:5655`) und hat null Trennschärfe.
11. **AC-1425.2 (Review-M4-konform):** Ein Test treibt den Drift **durch den
    konsolidierten Test selbst**: er ersetzt `_FIXTURE_TREES` per
    `monkeypatch` durch einen falschen Literal-Wert und prüft, dass der
    Fehlschlag von `test_ac_t4_fixtures_unchanged` den String
    `scripts/rebaseline.py` enthält (`pytest.raises(AssertionError, match=…)`
    bzw. direkter Aufruf der Funktion). Der bestehende
    `test_fixture_digest_mismatch_message_names_rebaseline` (`:5698-5710`)
    bleibt, deckt aber nur den Report-Helper — er kann eine Rückkehr zur
    eigenen Mismatch-Liste nicht verhindern.
12. **AC-1425.3:** Die Namensmenge wird weiterhin geprüft: ein zusätzlicher
    Eintrag in `_FIXTURE_TREES` lässt `test_ac_t4_fixtures_unchanged`
    fehlschlagen.
13. **AC-1425.4:** `test_fixture_tree_digests_consistent` existiert nicht mehr;
    der Name kommt in ausführbarem Code, Tests und Doku dieser PR nicht mehr
    vor. Historische, datierte Dokumente bleiben unverändert — vollständig:
    `docs/specs/2026-12-04-bugfix-wave-2-spec.md:370`,
    `docs/plans/2026-12-04-bugfix-wave-2b-1201-plan.md:435`,
    `docs/specs/2026-12-05-opencode-v2-frontmatter-spec.md:425`,
    `docs/plans/2026-12-05-opencode-v2-frontmatter-plan.md:712`,
    `docs/plans/2026-12-04-framework-hygiene-wave-plan.md:597`,
    **`docs/plans/2026-11-30-harness-compat-wave-plan.md:424`** und
    `:443` (Review m4).
14. **AC-1425.5:** `pytest tests/test_opencode_v2_surface.py
    tests/test_rebaseline_helper.py tests/test_rebaseline_impact_dedup.py`
    grün; `python3 scripts/rebaseline.py --check-only` listet `AC-T4`.
15. **AC-1425.6 (Review MAJOR-2):** Der AC-T4-Pin ist nach dem Umbau
    nachweislich **aktiv**: `_ac_t4_status(<repo root>) == "ok"` (nicht
    `"n/a"`), vor und nach der Konsolidierung. Begründung: `_ac_t4_status`
    fängt jede Import-Exception und liefert `"n/a"` (`scripts/lib/rebaseline.py:371-374`),
    und `"n/a"` gilt nicht als Drift (`:476-478`) — ein kaputter Umbau des
    ~5800-Zeilen-Testmoduls (es importiert zusätzlich `tests.changelog_sections`,
    `:342-344`) würde die AC-T4-Erkennung still abschalten, mit grünem
    `--check-only`. AC-1425.5 allein erkennt das nicht.
16. **AC-1425.7 (Sequenz-Vertrag, Review MAJOR-6):** PR-4 darf seinen
    Rebaseline erst auf einem Branch ausführen, der auf **post-PR-2 `main`**
    rebased ist — nicht bloß „nach PR-2 gemergt". Grund: der Preflight von
    `scripts/lib/rebaseline_pipeline.py:96-116`, `:133-135` ist **zeilenweise**
    auf `tests/test_opencode_v2_surface.py`; jede geänderte Zeile, die nicht
    `_TREES_ENTRY_RE` (`"tree": "digest",`) entspricht, markiert die Datei als
    dirty und bricht mit Exit 2 ab. PR-2s umgeschriebene Test-Bodies sind
    genau solche Zeilen.

## Offene Fragen + Risiken

**Q1 — Legacy-Kandidatenliste hardcoden oder konfigurierbar?**
Default: hardcoden (`LEGACY_SPEC_DIRS`). Ein weiterer Kandidat sollte **nicht**
aus `artifact-locations.legacy[]` kommen: diese Liste ist framework-owned und
bereits für `legacy-write` zuständig
(`config/artifact-locations-presets.yaml:154-166`); zwei Konsumenten mit
verschiedener Semantik laden zum Drift ein. `docs/specifications/` und
`docs/design/` sind im Repo leer (verifiziert), erzeugen also kein Rauschen.

**Q2 — WARNING oder INFO?**
Default: WARNING, aber **nur bei Seed `false`** (AC-1406.4). Damit sieht kein
Projekt mit aktivem Workflow eine neue Warnung; das Issue verlangt Sichtbarkeit
genau für den deaktivierten Fall.

**Q3 — Doppelte Meldung (Sync-WARN + Validate-Finding)?**
Ja, gewollt (AC-1406.1/2). Minderung: identischer Wortlaut.

**Q4 — Ist „deaktiviert" `enabled: false` oder der aufgelöste Seed?**
Default: der aufgelöste Seed
(`resolve_spec_plan_bundle(...)["consistency-noop"]`), weil das die wirksame
Bedingung ist (`config/spec-plan-groups.yaml:8-13`: explizites `enabled` > DoD
`spec-plan-required` > `false`). Wichtig für den Selbsttest: agent-meta setzt
`enabled: true` (`.meta-config/project.yaml:57-58`) und ist damit **nicht**
betroffen.

**R1 — Bestehende Spec-Findings bleiben unverändert.** Der Check ist additiv.
Minderung: AC-1406.7.

**R2 — `check_spec_plan_locations` läuft in jedem `--validate`.** Kosten: drei
`glob`-Aufrufe, nur `.md`-Zählung.

**R3 — `_AC_T3`-Meta-Tests.** `_AC_T3_SURFACE_IDS` (`:5716-5720`) nennt keinen
der beiden Digest-Tests — das Entfernen bricht die Namens-Traceability nicht.

**R4 — Konflikt mit dem Rebaseline.** Siehe AC-1425.7: „merged, then rebase",
nicht nur Merge-Reihenfolge.

**R5 — `docs/guides/features/commands.md`.** Die neue Sektion gehört **nach**
das schließende `---` (AC-1406.8); Tests schneiden an der ersten `\n---\n`
(`tests/test_commands_docs_consistency.py:60-61`).

**R6 — AC-1406.2 hängt an einer Signaturänderung von `run_checks`.** Der
Standalone-CLI-Aufruf (`scripts/consistency-check.py:356`) bleibt ohne
`project_root` und damit ohne den neuen Check — bewusst, weil es dort kein
Konsumentenprojekt gibt. Minderung: AC-1406.9 prüft den neuen Pfad direkt.

## Trace-Anker

- `spec-id: SPEC-specpath-and-digest-2026-12-06`
- Issues #1406, #1425. Verwandt: #1186, #1375, #1314, #1180, #1200.
- Plan muss `**Spec:** docs/specs/2026-12-06-specpath-and-digest-spec.md` und
  diesen `spec-id` referenzieren.

## Quellen (am HEAD `2c595183` gelesen)

- `.meta-config/project.yaml:57-81` (`spec-plan-workflow`, `:63-65` legacy).
- `config/spec-plan-groups.yaml:8-13`, `:25-29`, `:30-34`, `:35-39`, `:60-64`.
- `config/rules-presets.yaml:197-218`, `:223-239`.
- `config/dod-presets.yaml:6-8`, `:56-71`.
- `config/artifact-locations-presets.yaml:13-25`, `:154-175`.
- `scripts/lib/spec_plan_scaffold.py:16-27`, `:50-60`.
- `scripts/lib/artifact_scaffold.py:33-35`, `:101-136`.
- `scripts/lib/consistency/spec_plan.py:31-39` (Pflichtsektionen), `:90-103`,
  `:153-210` (`:178-180` Seed-Noop), `:268-319` (`_collect_artifacts`,
  `_glob`), `:342-346` (`_rel`), `:349-393`, `:396-449`.
  Finding-ID-Stil: `:298`, `:367`, `:388`, `:415`, `:427`, `:443`, `:465`,
  `:514`, `:535`, `:552`, `:590`.
- `scripts/lib/consistency/artifact_locations.py:46-49`, `:138-156`,
  `:339-359`, `:365-386`, `:430-462` (`:447-448`).
- `scripts/lib/artifact_locations.py:658`, `:787-788`, `:813-816`.
- `scripts/consistency-check.py:184-187` (`run_checks`-Aufruf), `:191-205`,
  `:272-276`, `:356`.
- `scripts/lib/cli_commands.py:163-187` (`_run_consistency_checks`),
  `:1826-1853` (`_handle_validate`).
- `scripts/lib/spec_plan_validate.py:73-96`; `scripts/sync.py:447`, `:992-995`.
- `scripts/lib/config.py:1819` (self-hosting root), `:3316-3324`.
- `scripts/lib/sync_pipeline.py:160-162`, `:1936`, `:1949-1961`.
- `scripts/lib/log.py:41`, `:51-53`, `:59`, `:74`, `:83`, `:87`.
- `tests/test_opencode_v2_surface.py:5624-5628`, `:5631-5643`, `:5646-5664`,
  `:5655`, `:5667-5683`, `:5686-5695`, `:5698-5710`, `:5716-5720`.
- `tests/fixtures/ac01-baseline/hashes.json:167`, `:181`, `:282`, `:420`,
  `:535`, `:743`, `:843`, `:968`, `:1096`, `:1224`.
- `scripts/lib/rebaseline.py:260-290` (`:267-272`, `:270`), `:339-364`
  (`:364`), `:367-384` (`:371-374`), `:426-439`, `:449-479` (`:461-462`,
  `:476-478`).
- `scripts/lib/rebaseline_pipeline.py:96-116`, `:133-135`, `:243-261`.
- `tests/test_rebaseline_helper.py:287-305`;
  `tests/test_rebaseline_impact_dedup.py:84`.
- `tests/test_spec_plan_migration.py:9,23,34`;
  `tests/test_spec_plan_enabled_render_paths.py:43,48,105`.
- `tests/test_commands_docs_consistency.py:55-66`.
- `docs/superpowers/specs/2026-09-13-spec-plan-workflow-design.md:719-741`.
- `docs/plans/2026-11-30-harness-compat-wave-plan.md:424`, `:443`.
