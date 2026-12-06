---
pipeline_stages:
  implement: 3   # Stage `implement` (plan-driven) -> Step 3 (check implementation); Tasks 3/5/7 sind Implementierungs-Tasks
status: geplant
date: 2026-12-06
rev: 1
spec-id: SPEC-specpath-and-digest-2026-12-06
klasse: M (8 Dateien)
base-commit: 2c595183
branches:
  - fix/specpath-digest-2026-12-06
closes:
  - "#1406"
  - "#1425"
refs:
  - "#1186"
  - "#1375"
  - "#1180"
---

# Spec-Pfad-Sichtbarkeit + Digest-Konsolidierung (2026-12-06) — Implementation Plan

> Status: **geplant**, Rev. 1. Spec `APPROVED` Rev. 1.2.
> **Ein PR**: `fix/specpath-digest-2026-12-06`. Kein Rebaseline.
> **Reihenfolge im Batch:** PR-2, **vor** PR-4 (PR-4 rebased darauf).

**Goal:** Ein seed-unabhängiger Check meldet Spec-Dokumente in Legacy-Ablagen,
wenn der Spec/Plan-Workflow aus ist — sichtbar im Sync **und** in
`sync.py --validate`, gegen das **Projekt** (nicht den Framework-Checkout);
und die doppelte Fixture-Digest-Prüfung wird auf einen Test reduziert, ohne die
stille AC-T4-Abschaltung zu riskieren.

**Architecture:** Neue reine Funktion
`check_spec_plan_locations(project_root, config, *, agent_meta_root)` in
`scripts/lib/consistency/spec_plan.py`, **nicht** an
`resolve_spec_plan_bundle(...)["consistency-noop"]` gebunden, aber selbst
gegated auf `consistency-noop is False`. Sie wird aus `run_checks`
(`scripts/consistency-check.py`) aufgerufen, dessen Signatur dafür um
`project_root`/`config` erweitert wird; `_handle_validate` reicht
`ctx.project_root`/`ctx.config` durch. Der Sync schreibt zusätzlich eine
Sichtbarkeitszeile. Die Digest-Konsolidierung führt
`test_fixture_tree_digests_consistent` in
`test_ac_t4_fixtures_unchanged` zusammen und pinnt die
Importierbarkeits-Invariante.

**Tech Stack:** Python 3.9-kompatibel; stdlib `pathlib`; pytest.

**Spec:** docs/specs/2026-12-06-specpath-and-digest-spec.md

## Global Constraints

- **Die Falle aus `docs/superpowers/specs/2026-09-13-spec-plan-workflow-design.md:719-741`:**
  `run_checks` bekommt heute `agent_meta_root` als `root`. Im Submodul-Layout
  ist das `<project>/.agent-meta`. Der Check **muss** das Projekt-Root separat
  erhalten — sonst ist er im Konsumentenprojekt lautlos leer.
- In agent-meta selbst sind `agent_meta_root == project_root`
  (`scripts/lib/config.py:1819`) ⇒ ein Test nur im eigenen Repo maskiert den
  Fehler. Deshalb zwingend Task 4 (Layout-Test mit zwei Wurzeln).
- Finding-ID: `spec_plan_legacy_location` (Snake-Case wie `spec_plan_legacy`
  `:298`).
- **Kein Rename** von `test_ac_t4_fixtures_unchanged`
  (Detector-Eintrag `scripts/lib/rebaseline.py:270` bleibt sonst irreführend).
- **Kein** `{{#unless ...}}`-Block in `rules/1-generic/use-orchestrator.md`
  (neun gepinnte Renders → Rebaseline; Spec D-1).
- `_fixture_tree_sha256`, `_FIXTURE_TREES`, `_fixture_digest_report` bleiben
  unverändert (Vertrag mit `scripts/lib/rebaseline.py:364`).
- Kein `isolation: "worktree"`.

## File Structure

- **Modify:** `scripts/lib/consistency/spec_plan.py` — `LEGACY_SPEC_DIRS`,
  `check_spec_plan_locations`; `check_spec_plan_workflow` unverändert.
- **Modify:** `scripts/consistency-check.py` — `run_checks`-Signatur +
  Einbau neben `check_artifact_locations` (`:276`).
- **Modify:** `scripts/lib/cli_commands.py` — `_run_consistency_checks`
  bekommt `project_root`/`config`; `_handle_validate` übergibt sie.
- **Modify:** `scripts/lib/sync_pipeline.py` —
  `_sync_stage_knowledge_and_isolation` (`:1936`) schreibt die
  Sichtbarkeitszeile.
- **Modify:** `tests/test_opencode_v2_surface.py` — Konsolidierung der zwei
  Digest-Tests.
- **Create:** `tests/test_spec_plan_locations.py` — Check-Vertrag, Layout-Test.
- **Modify:** `docs/guides/features/commands.md` — Präzedenz + bewusstes
  Gegenteil zu Issue-Option C.

---

### Task 1: Konsolidierung der Digest-Tests (Refactor, Bestandssuite als Beweis)

**Files:** Modify: `tests/test_opencode_v2_surface.py`
**Interfaces:** Consumes: `_fixture_tree_sha256` (`:5631`),
`_fixture_digest_report` (`:5667`), `_FIXTURE_TREES` (`:5624`).
Produces: `test_ac_t4_fixtures_unchanged` als **einziger** Digest-Test.

- [ ] Step 1: Baseline: `python3 -m pytest
  tests/test_opencode_v2_surface.py tests/test_rebaseline_helper.py
  tests/test_rebaseline_impact_dedup.py -q` ⇒ grün, Ausgabe notieren.
- [ ] Step 2: `test_ac_t4_fixtures_unchanged` (`:5646-5664`) umschreiben:
  Namensmengen-Assertion aus `:5689-5691` übernehmen, dann
  `problems = _fixture_digest_report(_REPO_ROOT / "tests" / "fixtures",
  _FIXTURE_TREES)`; `assert problems == [], "\n".join(problems)`.
- [ ] Step 3: `test_fixture_tree_digests_consistent` (`:5686-5695`) löschen.
- [ ] Step 4: Docstring ergänzen: „Name kept as hygiene; `AC-T4` is evaluated
  in-process (`scripts/lib/rebaseline.py:461-462`), so this name is not a pin
  — but do not rename it, the detector entry at `:270` would become
  misleading."
- [ ] Step 5: Test schreiben, der Drift **durch den konsolidierten Test**
  treibt: `monkeypatch` setzt `_FIXTURE_TREES["compact-golden"]` auf einen
  falschen Literal-Wert, dann `with pytest.raises(AssertionError, match=
  "scripts/rebaseline.py")`: `test_ac_t4_fixtures_unchanged()`.
- [ ] Step 6: Test schreiben, der die Namensmenge beweist: zusätzlicher
  Eintrag in `_FIXTURE_TREES` ⇒ `test_ac_t4_fixtures_unchanged` schlägt fehl.
- [ ] Step 7: Test schreiben (AC-1425.6): `from lib.rebaseline import
  _ac_t4_status`; `assert _ac_t4_status(_REPO_ROOT) == "ok"` —
  **nicht** `"n/a"` (die stille Abschaltung).
- [ ] Step 8: `python3 -m pytest tests/test_opencode_v2_surface.py -q` ⇒ grün.
- [ ] Step 9: Commit `test: consolidate fixture digest checks (#1425)`.

### Task 2: Check-Vertrag als Test (fail)

**Files:** Create: `tests/test_spec_plan_locations.py`
**Interfaces:** Consumes: `check_spec_plan_locations` (existiert noch nicht).
Produces: sieben Vertragsfälle.

- [ ] Step 1: Fixture `_project(tmp_path)` legt `.meta-config/project.yaml`
  und Verzeichnisse an.
- [ ] Step 2: Fälle: (a) Seed `false` + 1 `.md` in `docs/superpowers/specs`
  ⇒ 1 Finding `spec_plan_legacy_location` mit `detail` Anzahl + kanonischem
  Pfad; (b) Seed `false` + 0 Legacy-Dateien ⇒ `[]`; (c) Seed `true` +
  gefüllter Legacy-Pfad ⇒ `[]`; (d) `paths.specs == docs/superpowers/specs`
  ⇒ `[]`; (e) `config=None` ⇒ `[]` ohne Raise; (f) `Path.iterdir` per
  `monkeypatch` auf `PermissionError` ⇒ `[]` ohne Raise; (g) zwei gefüllte
  Kandidaten ⇒ 2 Findings.
- [ ] Step 3: `python3 -m pytest tests/test_spec_plan_locations.py -q` ⇒ rot.
- [ ] Step 4: Commit `test: pin spec-plan legacy location check (#1406)`.

### Task 3: Check implementieren (pass)

**Files:** Modify: `scripts/lib/consistency/spec_plan.py`
**Interfaces:** Consumes: `resolve_spec_plan_bundle` (Seed),
`Finding`/`Severity` (`:24`), `_rel` (`:342`), `_glob` (`:312`).
Produces: `LEGACY_SPEC_DIRS`, `check_spec_plan_locations`.

- [ ] Step 1: `LEGACY_SPEC_DIRS = ("docs/superpowers/specs",
  "docs/specifications", "docs/design")` mit Kommentar „framework-owned
  conventions; deliberately NOT read from `artifact-locations.legacy[]`".
- [ ] Step 2: Funktion: Seed über `resolve_spec_plan_bundle(config,
  agent_meta_root)["consistency-noop"]`; ist er `True` (Workflow aktiv) ⇒
  `[]`. Fehlt `agent_meta_root` oder `config`, ⇒ `[]` (fail-closed im Sinne
  des Issues).
- [ ] Step 3: Kanonischer Pfad `config["spec-plan-workflow"]["paths"]["specs"]`
  Default `docs/specs`; je Kandidat `.md` zählen (nur Top-Level, wie der
  Bestands-Scanner via `_glob`); `legacy == canonical` oder `count == 0` ⇒
  kein Finding.
- [ ] Step 4: Finding mit `check="spec_plan_legacy_location"`, WARNING,
  `file=<legacy>`, `message` nennt Anzahl + kanonisch, `suggestion` mit
  `spec-plan-workflow.paths.specs: <canonical>`.
- [ ] Step 5: `python3 -m pytest tests/test_spec_plan_locations.py -q` ⇒ grün.
- [ ] Step 6: Commit `feat: detect spec docs in legacy locations (#1406)`.

### Task 4: Projektwurzel bis `run_checks` durchreichen + Layout-Test

**Files:** Modify: `scripts/consistency-check.py`,
`scripts/lib/cli_commands.py`, `tests/test_spec_plan_locations.py`
**Interfaces:** Consumes: `check_spec_plan_locations` (Task 3).
Produces: `run_checks(..., *, project_root=None, config=None)`;
`_run_consistency_checks(agent_meta_root, *, project_root=None, config=None)`.

- [ ] Step 1: **Test zuerst** (Layout-Beweis, AC-1406.9): zwei verschiedene
  `tmp_path`-Bäume; `<framework>/scripts/consistency-check.py` als Kopie
  nicht nötig — `run_checks` per `importlib` laden, `<project>` mit
  `docs/superpowers/specs/x.md` und Seed `false`; Assertion: das Finding
  erscheint. Gegenprobe: **ohne** `project_root` erscheint es nicht.
- [ ] Step 2: `python3 -m pytest tests/test_spec_plan_locations.py -q` ⇒ rot.
- [ ] Step 3: `run_checks`-Signatur um die zwei Keyword-Parameter erweitern;
  nach `check_artifact_locations` (`:276`):
  `if project_root is not None: findings += check_spec_plan_locations(
  project_root, config, agent_meta_root=root)`.
- [ ] Step 4: `_run_consistency_checks` (`:163-187`) bekommt dieselben
  Keyword-Parameter und reicht sie an `module.run_checks` (`:184-185`) weiter.
- [ ] Step 5: `_handle_validate` (`:1849`) übergibt `ctx.project_root`,
  `ctx.config`.
- [ ] Step 6: `python3 -m pytest tests/test_spec_plan_locations.py
  tests/test_spec_plan_migration.py -q` ⇒ grün.
- [ ] Step 7: Commit `fix: pass project root to the consistency runner (#1406)`.

### Task 5: Sync-Sichtbarkeit + Doku

**Files:** Modify: `scripts/lib/sync_pipeline.py`,
`docs/guides/features/commands.md`
**Interfaces:** Consumes: `check_spec_plan_locations` (Task 3),
`log.note`/`log.warn` (`scripts/lib/log.py:87`/`:41`).
Produces: Sichtbarkeitszeile im Sync; Doku-Absatz.

- [ ] Step 1: In `_sync_stage_knowledge_and_isolation` (`:1936`) nach dem
  Scaffold-Aufruf (`:1950`): kanonischen Pfad per `log.note` **immer**
  schreiben; bei Treffern je Kandidat **eine** `log.warn`-Zeile.
- [ ] Step 2: `python3 scripts/sync.py --check` ⇒ Exit 0 (agent-meta hat
  `enabled: true`, also 0 Warnungen — bestätigt AC-1406.4 am eigenen Repo).
- [ ] Step 3: `docs/guides/features/commands.md` — Absatz **nach** dem
  schließenden `---` des `## Verfügbare Framework-Commands`-Blocks
  (`tests/test_commands_docs_consistency.py:60-61` schneidet dort): Präzedenz
  `spec-plan-workflow.paths.specs` > `docs/specs`; Legacy wird **nicht**
  automatisch übernommen; bewusstes Gegenteil zu Issue-Option C (kein Hinweis
  in gerenderten Kontextdateien, Grund: neun gepinnte Provider-Renders).
- [ ] Step 4: `python3 -m pytest tests/test_commands_docs_consistency.py -q`
  ⇒ grün.
- [ ] Step 5: Commit `docs: document spec-path precedence (#1406)`.

### Task 6: Abschluss und Gate-Beweis

**Files:** keine (Verifikation)
**Interfaces:** Consumes: alles. Produces: PR-Evidenz.

- [ ] Step 1: `python3 scripts/sync.py --check` ⇒ Exit 0.
- [ ] Step 2: `python3 scripts/sync.py --validate` ⇒ Exit 0.
- [ ] Step 3: `python3 -m pytest tests/test_spec_plan_locations.py
  tests/test_opencode_v2_surface.py tests/test_rebaseline_helper.py
  tests/test_spec_plan_migration.py tests/test_spec_plan_enabled_render_paths.py
  tests/test_consistency_artifact_locations.py
  tests/test_commands_docs_consistency.py -q` ⇒ grün.
- [ ] Step 4: `grep -c "_FIXTURE_TREES.items()" tests/test_opencode_v2_surface.py`
  ⇒ 1; `grep -rn "test_fixture_tree_digests_consistent" tests/ scripts/ docs/api/`
  ⇒ 0 (nur datierte `docs/specs/`/`docs/plans/`-Historie).
- [ ] Step 5: PR-Body mit `Closes #1406`, `Closes #1425`, Deviation-Absatz
  (Scope-Schnitt D-1: kein Kontextdatei-Hinweis).

## Self-Review

- **AC-Abdeckung:** AC-1406.1 → Task 5; .2 → Task 4; .3 → Task 3 (c)/Task 5
  Step 2; .4 → Task 3 Step 2 + Task 5 Step 2; .5 → Task 2 (e)/(f); .6 → Task 2
  (d); .7 → Task 6 Step 3; .8 → Task 5 Step 3; .9 → Task 4 Step 1.
  AC-1425.1-.7 → Task 1 Step 2-7 + Task 6 Step 4.
- **Jeder Task hat einen Test**; Task 1/3/5 messen gegen neu geschriebene
  bzw. bestehende Tests.
- **Traceability:** `SPEC-specpath-and-digest-2026-12-06` ↔ Tasks 1-6 ↔ ACs.
- **Kein Placeholder.**

## Trace-Anker

spec-id: SPEC-specpath-and-digest-2026-12-06
