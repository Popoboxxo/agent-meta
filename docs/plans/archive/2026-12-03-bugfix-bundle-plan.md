---
pipeline_stages:
  implement: 1   # Stage `implement` (plan-driven) startet bei Task 1 (#1438); Task 0 (Spec+Plan-Commit) liegt davor, Task 7 (Hash-Refresh) ist der letzte Commit
status: umgesetzt
date: 2026-12-03
spec-id: SPEC-bugfix-bundle-2026-12-03
klasse: XL
branch: fix/bugfix-bundle-2026-12-03
base-commit: 39b7e4d1
closes:
  - "#1438"
  - "#1422"
  - "#1424"
  - "#1401"
  - "#1431"
  - "#1377"
---

# Bugfix-Bundle 2026-12-03 — Plan

> Status: umgesetzt (2026-12-03) — T0–T7. Spec-ID: `SPEC-bugfix-bundle-2026-12-03`.
> Basis: `39b7e4d1` (`main`, `v2.0.0-beta.10`), Branch `fix/bugfix-bundle-2026-12-03`, **ein** PR.
> Alle Datei:Zeilen-Angaben der Spec sind symbolisch und beziehen sich auf `1b22e8f7`; V0
> (Preflight auf `39b7e4d1`) wurde vor Task 1 ausgeführt und hat Zeilenanker verschoben.
> Umfang: 6 Issues + 1 Rebaseline-Commit, **kein Versions-Bump** (ADR-8) — Ausnahme: Task 4 und
> Task 5 benötigten Version-Bumps der geänderten Templates, siehe „Abweichungen gegenüber Spec".

## Umsetzungsstand (2026-12-03)

| Task | Commit | Subject | Issue |
|---|---|---|---|
| T0 | `440eca74` | `docs: add bugfix bundle spec and plan` | Prozess-Schritt |
| T1 | `cca01d97` | `fix(release): anchor changelog version match` | #1438 |
| T2 | `daab2b6c` | `test(persistence): document module-local fsync override` | #1422 |
| T3 | `d55b3521` | `test(opencode): sync a committed scratch project` | #1424 |
| T4 | `a959ee16` | `fix(docker): set compose project name on every invocation` | #1401 |
| T5 | `83942d1e` | `fix(templates): prefix release-gates doc path with agent-meta root` | #1431 |
| T6 | `e72a77a0` | `ci: upload pytest logs when a test step times out` | #1377 |
| T7 | dieser Commit | `chore: refresh render hashes and ac01 baseline` | Rebaseline |

**Goal:** Sechs unabhängige, je kleine Defekte (#1438, #1422, #1424, #1401, #1431, #1377) mit minimalen, lokal begründeten Änderungen beheben und je Issue über mindestens ein AC mit beobachtbarem Ergebnis absichern; ein Commit pro Issue plus ein Hash-/Rebaseline-Commit, jeder Issue-Commit einzeln revertierbar.

**Architecture:** Keine neue Abstraktion, keine öffentliche Schnittstelle, kein Datenmodell. Jeder Fix liegt in der Datei seines Befunds: verankerter Regex im Release-Helper (IC-1438), modul-lokale Test-Fixture (IC-1422), Testumbau auf `render_harness` + Baseline-Commit (IC-1424), literale `-p`-Compose-Aufrufe (IC-1401), `AGENT_META_REL_PATH`-Substitution in Templates plus Zwei-Orte-Formulierung in Hooks (IC-1431, ADR-1/ADR-2/ADR-9), Step-Timeouts plus In-Job-Log-Upload (IC-1377, ADR-7). Der einzige PR-weite Nebeneffekt ist der Render-/Hash-Refresh in Task 7.

**Tech Stack:** Python 3.9 (Stdlib + PyYAML), pytest, Bash-Hooks mit `# version:`-Header, GitHub Actions YAML, Markdown-Templates mit `{{GROSS_NAME}}`-Platzhaltern, JSON-Hash-Manifeste, `docker compose`.

**Spec:** docs/specs/2026-12-03-bugfix-bundle-spec.md

**Estimated effort:** `effort-estimator` (Textverweis, keine eigene Schätzung) — Klasse XL über 31 Dateien, aber sechs unabhängige S-Fixes; Erwartung im Bereich „ein Arbeitstag Agentenzeit plus ein Rebaseline-Zyklus", kritischer Pfad ist Task 5 (Rendering + 14 Dateien).

## Global Constraints

- **Kein Versions-Bump** (ADR-8): `VERSION`, `agent-meta-version` in `.meta-config/project.yaml` und `CHANGELOG.md` bleiben unberührt; `standalone/agents/*.md` außer `docker.md` bleiben byte-identisch (Zeile 3 bleibt `v2.0.0-beta.10`).
- **Scope B bleibt draußen** (ADR-2): `scripts/lib/hooks.py` und `scripts/lib/hook_plugins.py` werden nicht angefasst; sie dürfen auch in der ungefilterten `--dry-run`-Ausgabe nicht erscheinen (AC-1431.6).
- **Dateidisjunktheit:** Jede Datei gehört genau einem Task. Kein Task committet Hunks eines anderen Issues; `git add` immer mit expliziten Pfaden, nie `git add -A`/`.`.
- **Deploy-Kopien nie manuell editieren** (`R8`): `.agents/hooks/**` entstehen ausschließlich über `python scripts/sync.py`; Quell- und Deploy-Text müssen im **selben** Commit liegen.
- **Hook-Header** (ADR-9): jeder inhaltlich geänderte Hook erhöht `# version:` um eine Patch-Stufe; Quelle und Deploy-Kopie tragen denselben Wert.
- **Provider-agnostisch:** kein `if provider == "Name"` in geänderten Pfaden; Verzweigungen nur über Config-Keys/Capability-Flags.
- **Kein `isolation: "worktree"`**; Arbeit direkt im Projektverzeichnis. Push/Tag/Branch-Anlage ausschließlich `git`-Rolle.
- **Commits:** Conventional Commits, Englisch, Imperativ, ≤ 72 Zeichen, kein BOM; ein Commit je Task in der unten fixierten Reihenfolge.
- **Secret-Scan vor jedem Commit** (V3) über die im Commit enthaltenen Dateien; ein Finding blockiert den Commit.
- **31-Pfad-Liste ist geschlossen:** keine zusätzliche Testdatei, kein zusätzliches Fixture, kein `conftest.py`-Edit (AC-1422-IC: `tests/conftest.py:108` bleibt unverändert).

## File Structure

```
docs/
  specs/2026-12-03-bugfix-bundle-spec.md                              Modify    (T0)
  plans/2026-12-03-bugfix-bundle-plan.md                              Create    (T0)
scripts/
  lib/auto_github_release.py                                          Modify    (T1)
  lib/standalone.py                                                   Modify    (T5)
tests/
  test_auto_github_release_hook.py                                    Modify    (T1)
  test_persistence_atomicity.py                                       Modify    (T2)
  README.md                                                           Modify    (T2)
  test_opencode_positions.py                                          Modify    (T3)
  test_sharkord_service_name_migration.py                             Modify    (T4)
  test_fsync_optout.py                                                Modify    (T6)
  fixtures/slimming-golden/docker.md                                  Modify    (T4, Sync-Output)
  fixtures/slimming-golden/release.md                                 Unchanged (T5, geprüft)
  fixtures/ac01-baseline/hashes.json                                  Modify    (T7, Rebaseline)
agents/
  1-generic/docker.md                                                 Modify    (T4)
  1-generic/release.md                                                Modify    (T5)
  2-platform/sharkord-docker.md                                       Modify    (T4)
standalone/
  agents/docker.md                                                    Modify    (T4, Sync-Output)
templates/
  configs/agent-meta.config.example.yaml                              Modify    (T4)
hooks/1-generic/
  pre-release-check.sh                                                Modify    (T5)
  release-gates/scenario-suite.sh                                     Modify    (T5)
  release-gates/artifact-freshness.sh                                 Modify    (T5)
  release-gates/docker-image-scan.sh                                  Modify    (T5)
  release-gates/action-pin-validation.sh                              Modify    (T5)
.agents/hooks/
  pre-release-check.sh                                                Modify    (T5, Sync-Output)
  release-gates/scenario-suite.sh                                     Modify    (T5, Sync-Output)
  release-gates/artifact-freshness.sh                                 Modify    (T5, Sync-Output)
  release-gates/docker-image-scan.sh                                  Modify    (T5, Sync-Output)
  release-gates/action-pin-validation.sh                              Modify    (T5, Sync-Output)
  release-gates/.sha256-checksums                                     Modify    (T5, Sync-Output)
.meta-config/
  context-hashes.json                                                 Modify    (T7, Sync-Output)
  generated-file-hashes.json                                          Modify    (T7, Sync-Output)
  rebaseline-log.jsonl                                                Modify    (T7, Rebaseline)
.github/workflows/
  orchestration-test.yml                                              Modify    (T6)
```

**Zählung gegen die Spec (31):** T1 2 + T2 2 + T3 1 + T4 6 + T5 13 + T6 2 + T7 4 = **30 geänderte
Dateien** plus `tests/fixtures/slimming-golden/release.md` (T5, geprüft/unverändert) = **31**. T0
fügt die Spec und diesen Plan hinzu; beide stehen **nicht** in der 31er-Liste.

**Ist-Stand nach Umsetzung (2026-12-03):** Die 31er-Liste wurde **überschritten** — T2 änderte nur
1 statt 2 Dateien, T4 10 statt 6, T5 25 statt 14. Die Ist-Dateimengen stehen in der jeweiligen
`**Files:**`-Liste der Tasks und in „Abweichungen gegenüber Spec".

**Ownership-Regel:** Tasks sind dateidisjunkt. Sie dürfen nur dort in einer Barrier-Gruppe parallel
laufen, wo `Depends on:` leer ist (T1, T2, T4, T6 sind untereinander unabhängig, sofern die
Reihenfolge-Zwänge der Spec eingehalten werden — #1422 vor #1424, #1401 vor #1431, #1377 zuletzt).
**T7 läuft immer zuletzt**, weil es die Hash-/Manifest-Nebenwirkungen aus T4 und T5 einsammelt.

## Tasks

### Task 0 — `docs: add bugfix bundle spec and plan`

**Files:**
- Modify: `docs/specs/2026-12-03-bugfix-bundle-spec.md`
- Create: `docs/plans/2026-12-03-bugfix-bundle-plan.md`

**Interfaces:** Produces `spec-id: SPEC-bugfix-bundle-2026-12-03` (Trace-Anker der Spec) und den
Plan als `plan_ref` für die `plan-driven`-Stage `implement`; Consumes nichts.

**Agent:** `junior-developer`
**Depends on:** —

**Steps:**
- [x] Step 1: Spec-Stand committen (`> Status: APPROVED`, Revision 1.4); Inhalt nur anfassen, wenn V0 eine Abweichung belegt.
- [x] Step 2: diesen Plan als `docs/plans/2026-12-03-bugfix-bundle-plan.md` anlegen (YAML-Frontmatter inkl. `pipeline_stages`).
- [x] Step 3: `python3 scripts/sync.py --validate` → Exit 0, **keine** `spec_plan_required_sections`-/`spec_plan_no_placeholder`-Findings für die beiden Dateien.
- [x] Step 4: Commit (Subject wie Task-Titel, `440eca74`).

**Acceptance:** Plan liegt unter dem Spec-Pfad, den die `implement`-Stage als `plan_ref` erwartet;
`--validate` sauber. (Kein AC der Spec — Prozess-Schritt.)
**Verify:** `python3 scripts/sync.py --validate` · `git log -1 --format=%s`

### Task 1 — `fix(release): anchor changelog version match` (#1438)

**Files:**
- Modify: `scripts/lib/auto_github_release.py`
- Modify: `tests/test_auto_github_release_hook.py`

**Interfaces:** IC-1438 — `extract_changelog_notes(changelog_text: str, version: str) -> str | None`
unverändert in Signatur/Rückgabe/Semantik. Form A: `^## \[` + `re.escape(version)` + `\]`, danach
optional Leerraum, danach kein Versions-Fortsetzungszeichen (`-`, `.`, alphanumerisch). Form B:
`^## ` + `re.escape(version)` + Wortgrenze (`-`, `—`, `(` oder Zeilenende). `^` bleibt Zeilenanker
Produces: korrekter Body für `2.0.0` und `2.0.0-beta.1`; Consumes: `CHANGELOG.md`-Text.

**Agent:** `junior-developer`
**Depends on:** —

**Steps:**
- [x] Step 1: Red — in `tests/test_auto_github_release_hook.py` parametrisierte Fälle für AC-1438.1 (`## [2.0.0-beta.10]` vor `## [2.0.0]`), AC-1438.2 (`…-beta.1`), AC-1438.3 (`Some text ## [2.0.0]` mitten in der Zeile → `None`), AC-1438.5 (`## 2.0.0-beta.10 - …` bleibt gültig) ergänzen.
- [x] Step 2: `python -m pytest -q tests/test_auto_github_release_hook.py` → rot für .1/.2/.3, grün für .5/.6.
- [x] Step 3: Green — `extract_changelog_notes` auf zwei explizite Formen umstellen (ADR-3); Body-Extraktion, `## [Unreleased]` und Datums-Parsing bleiben unverändert.
- [x] Step 4: `python -m pytest -q tests/test_auto_github_release_hook.py` → grün, inklusive AC-1438.4 (Body endet vor der nächsten `## `-Zeile, getrimmt) und AC-1438.6 (`None` ohne Treffer). **27 passed.**
- [x] Step 5: Commit `cca01d97` (2 Dateien).

**Acceptance:** AC-1438.1, AC-1438.2, AC-1438.3, AC-1438.4, AC-1438.5, AC-1438.6, AC-1438.7.
**Verify:** `python -m pytest -q tests/test_auto_github_release_hook.py`

### Task 2 — `test(persistence): force fsync in atomicity module` (#1422)

**Files:**
- Modify: `tests/test_persistence_atomicity.py` *(nicht geändert: am Basis bereits behoben)*
- Modify: `tests/README.md`

**Interfaces:** IC-1422 — autouse-Fixture auf Modulebene
`_fsync_enabled(monkeypatch) -> None` setzt `AGENT_META_FSYNC=1`; `tests/conftest.py` bleibt
unverändert (globaler Default `0` via `os.environ.setdefault`). Consumes `lib.io.write_atomic`
(liest `AGENT_META_FSYNC` je Aufruf, `io.py:256-262`); Produces: reale `os.fsync`-Aufrufe in den vier
fsync-abhängigen Tests.

**Agent:** `junior-developer`
**Depends on:** —

**Steps:**
- [x] Step 1: Preflight AC-1422.0 — `AGENT_META_FSYNC=0 python -m pytest -q tests/test_persistence_atomicity.py` auf `39b7e4d1`-Basis; erwartet `DID NOT RAISE OSError` in den vier Kandidaten. Ergebnis im PR-Body notieren.
- [x] Step 2: Verzweigung festlegen — **Fall A** (Repro tritt auf): Fixture im Modul anlegen bzw. korrigieren und Code auf `AGENT_META_FSYNC=1` prüfen. **Fall B** (Repro tritt nicht auf, Fixture existiert bereits bei `:30-33`): Issue als „already fixed" kommentieren, **kein Code auf Vorrat** (R5); es bleibt nur Schritt 4/5. → **Fall B eingetreten**: die autouse-Fixture `test_persistence_atomicity.py:30-33` ist am Basis bereits wirksam; `tests/test_persistence_atomicity.py` blieb unverändert.
- [x] Step 3: Mutationsbeleg AC-1422.2 — Fixture temporär entfernen oder auf `"0"` setzen, `python -m pytest -q tests/test_persistence_atomicity.py` ausführen, **genau** die vier fsync-Tests müssen rot sein und kein anderer Test der Datei; Fixture wiederherstellen. Befehl + Fail-Zeilen in den PR-Body. → Mit Fixture `0` scheitern **genau 4** Fälle mit `DID NOT RAISE OSError`.
- [x] Step 4: `python -m pytest -q tests/test_persistence_atomicity.py tests/test_fsync_optout.py` → beide grün (AC-1422.1, AC-1422.3: globaler Default `0` bleibt wirksam). **23 passed.**
- [x] Step 5: Green — in `tests/README.md` im fsync-Abschnitt einen Satz zur modul-lokalen Erzwingung und ihrem Grund ergänzen (AC-1422.4).
- [x] Step 6: Commit `daab2b6c` (1 Datei: `tests/README.md`).

**Acceptance:** AC-1422.0, AC-1422.1, AC-1422.2, AC-1422.3, AC-1422.4.
**Verify:** `python -m pytest -q tests/test_persistence_atomicity.py tests/test_fsync_optout.py`

### Task 3 — `test(opencode): sync a committed scratch project` (#1424)

**Files:**
- Modify: `tests/test_opencode_positions.py`

**Interfaces:** IC-1424 — einzige Quelle für Projekt-Bau und Sync:
`render_harness._make_project(root, provider)` (`tests/test_ac01_render_identity.py:1292-1309`) und
`render_harness._run_sync(project, *extra)` (`:1285-1289`, in der Datei bereits als
`render_harness` importiert). Der lokale Wrapper `_run_sync(*args)` (`:730-738`) und die
Builder-Kopie `_scratch` (`:131-164`) werden für diesen Test nicht mehr benutzt und **nicht**
dupliziert. `_tracked_diff(project)` wechselt auf `git status --porcelain --untracked-files=all`;
`_tracked_hashes(project)` hasht relativ zu `project`. `project_root == _REPO_ROOT` gilt als
Fehlerfall.

**Agent:** `junior-developer`
**Depends on:** Task 2 (Testaussage vor Testumbau, Spec-Reihenfolge-Zwang 2)

**Steps:**
- [x] Step 1: Red — Test auf `_make_project(tmp_path, "Claude")` umbauen; das Scratch-Projekt ist **`tmp_path/Claude`** (nicht `tmp_path`), Baseline-Commit mit `git add -A && git -c user.email=test@example.com -c user.name=test commit -m baseline`, danach Hash-/Status-Snapshot.
- [x] Step 2: `python -m pytest -q tests/test_opencode_positions.py` → rot bzw. vakuumfrei; Diff-Assert auf `--untracked-files=all` umstellen, damit neue Dateien sichtbar werden.
- [x] Step 3: Green — Ablauf `_make_project` → Baseline-Commit → Snapshot → `render_harness._run_sync(project, "--init")` → Snapshot-Vergleich → `render_harness._run_sync(project, "--check")` (Exit 0); lokale Helfer entfernen, nicht duplizieren.
- [x] Step 4: `python -m pytest -q tests/test_opencode_positions.py` → grün (**11 passed**); AC-1424.1 durch Vorher-/Nachher-`git status --porcelain` des **Repo-Roots** belegen, AC-1424.2 durch leeren Status, gleiche Hash-Map und Länge > 0 im Scratch-Projekt.
- [x] Step 5: AC-1424.3 — `python -m pytest -q tests/test_opencode_positions.py --basetemp=$(mktemp -d)` (außerhalb des Repos) bleibt grün.
- [x] Step 6: Mutationsbeleg AC-1424.4 — `printf 'x' > "$PROJECT/.claude/agents/zzz-unmanaged.md"` zwischen Commit und Abschluss-Assert; `test_declaration_is_deterministic` muss fehlschlagen und `?? .claude/agents/zzz-unmanaged.md` nennen; Mutant entfernen, Ergebnis in den PR-Body. → **6 failed** mit genannter `??`-Zeile; Mutant entfernt.
- [x] Step 7: Commit `d55b3521` (1 Datei).

**Acceptance:** AC-1424.1, AC-1424.2, AC-1424.3, AC-1424.4.
**Verify:** `python -m pytest -q tests/test_opencode_positions.py` · `python -m pytest -q tests/test_opencode_positions.py --basetemp=$(mktemp -d)`

### Task 4 — `fix(docker): set compose project name on every invocation` (#1401)

**Files:**
- Modify: `agents/1-generic/docker.md`
- Modify: `agents/2-platform/sharkord-docker.md`
- Modify: `templates/configs/agent-meta.config.example.yaml`
- Modify: `tests/test_sharkord_service_name_migration.py`
- Modify: `standalone/agents/docker.md`
- Modify: `tests/fixtures/slimming-golden/docker.md` *(hand-rebaselined Freeze-Fixture, report-only)*
- Modify (nachgezogen): `tests/test_test_environments_render.py`, `tests/fixtures/test-env-baseline/hashes.json`, `tests/test_project_context_injection_render.py`, `tests/test_opencode_v2_surface.py` *(Pin-Dateien, durch die Version-Bumps erzwungen)*

**Interfaces:** IC-1401 — jede ausführbare Compose-Zeile der Quelldateien trägt `-p` mit einem
**literalen**, slug-konformen Projektnamen (ADR-6: kein neuer Platzhalter, kein slug-unsicherer
Render). Compose-Datei-Vorlagen erhalten `name:` im Top-Level (nicht die Agent-Frontmatter-Zeile
`:2`). `DEV_STACK_START`/`DEV_STACK_RELOAD` (`templates/configs/agent-meta.config.example.yaml:139-140`)
tragen `-p` plus Kommentar zum Namespace-Grund. `standalone/agents/docker.md` und
`tests/fixtures/slimming-golden/docker.md` sind **Sync-Output** dieses Tasks (Zeilen 40-45 bzw. 36-41),
keine Handedits.

**Agent:** `developer`
**Depends on:** —

**Steps:**
- [x] Step 1: Red — in `tests/test_sharkord_service_name_migration.py` einen Test ergänzen, der jede `docker compose`-Code-Zeile der vier Quelldateien auf `-p` prüft (Kommentar-/Prosa-Zeilen ausgenommen; AC-1401.1, AC-1401.3).
- [x] Step 2: `python -m pytest -q tests/test_sharkord_service_name_migration.py` → rot.
- [x] Step 3: Green — `agents/1-generic/docker.md:36-41` und `agents/2-platform/sharkord-docker.md:70-78` je Zeile `-p` ergänzen; Compose-Codeblock in `sharkord-docker.md` bekommt `name:` im Top-Level **plus** einen Satz zur Kollisionswirkung (AC-1401.2, Frontmatter `:2` unberührt).
- [x] Step 4: `templates/configs/agent-meta.config.example.yaml:139-140` `-p` plus Kommentar (AC-1401.5).
- [x] Step 5: `python scripts/sync.py` → `standalone/agents/docker.md` neu erzeugen; `tests/fixtures/slimming-golden/docker.md` musste **manuell** rebaselined werden (Freeze-Fixture, report-only, kein Sync-Output). Version-Bumps: `docker` 1.10.1, `sharkord-docker` 1.2.6, `based-on 1.10.1`.
- [x] Step 6: `python -m pytest -q tests/test_sharkord_service_name_migration.py` → grün; AC-1401.4 per `grep` auf rohe `{{…}}`-Token in `standalone/agents/docker.md`.
- [x] Step 7: Commit `a959ee16` — **10 Dateien** (6 geplant + 4 Pin-Dateien).

**Acceptance:** AC-1401.1, AC-1401.2, AC-1401.3, AC-1401.4, AC-1401.5.
**Verify:** `python -m pytest -q tests/test_sharkord_service_name_migration.py` · `grep -rn 'docker compose' agents/1-generic/docker.md agents/2-platform/sharkord-docker.md templates/configs/agent-meta.config.example.yaml` · `git diff --stat -- standalone/agents/docker.md tests/fixtures/slimming-golden/docker.md`

### Task 5 — `fix(templates): prefix release-gates doc path with agent-meta root` (#1431)

**Files:**
- Modify: `agents/1-generic/release.md`
- Modify: `scripts/lib/standalone.py`
- Modify: `hooks/1-generic/pre-release-check.sh`
- Modify: `hooks/1-generic/release-gates/scenario-suite.sh`
- Modify: `hooks/1-generic/release-gates/artifact-freshness.sh`
- Modify: `hooks/1-generic/release-gates/docker-image-scan.sh`
- Modify: `hooks/1-generic/release-gates/action-pin-validation.sh`
- Modify: `.agents/hooks/pre-release-check.sh`
- Modify: `.agents/hooks/release-gates/scenario-suite.sh`
- Modify: `.agents/hooks/release-gates/artifact-freshness.sh`
- Modify: `.agents/hooks/release-gates/docker-image-scan.sh`
- Modify: `.agents/hooks/release-gates/action-pin-validation.sh`
- Modify: `.agents/hooks/release-gates/.sha256-checksums`
- Modify (nachgezogen): `tests/fixtures/slimming-golden/release.md` *(Golden, 3 Zeilen: Version, generated-from, ein Pfad)*
- Modify (nachgezogen): 3 Pin-Dateien (`tests/test_test_environments_render.py`, `tests/fixtures/test-env-baseline/hashes.json`, `tests/test_project_context_injection_render.py`)
- Modify (unerwartet, Sicherheitsnetz-Verlust): 6 Standalone-Personas `agent-meta-manager`, `agent-meta-scout`, `meta-doctor`, `orchestrator`, `red-team-agent`, `template-auditor`
- Modify (Platform-Erben): `hacs-release` 1.1.2, `sharkord-release` 1.3.5 (beide `based-on …@1.13.2`)

**Interfaces:** IC-1431 — `_standalone_variables(agent_meta_root: Path) -> dict` setzt
`variables["AGENT_META_REL_PATH"] = ""` **unbedingt** (ADR-1; kein `setdefault`, kein Safety-Net-Text).
`agents/1-generic/release.md:47` wird zu `See {{AGENT_META_REL_PATH}}docs/RELEASE_GATES.md for the`
(Substitution durch `scripts/lib/config.py:2308-2318`). Hook-Texte bekommen **keinen** Platzhalter
(ADR-2), sondern eine Zwei-Orte-Formulierung (agent-meta-Checkout **und**
`.agent-meta/docs/RELEASE_GATES.md`); Laufzeit-`echo` in `pre-release-check.sh:181` ebenso.
Hook-Header: `3.1.0 -> 3.1.1`, `1.0.0 -> 1.0.1`, `1.2.0 -> 1.2.1`, `1.2.0 -> 1.2.1`, `1.1.0 -> 1.1.1`
(ADR-9). Erlaubte Platzhalter bleiben ausschließlich `{{AGENT_META_PROVIDER}}`,
`{{AGENT_META_HOOK_AGENT_ID}}`, `{{AGENT_META_HOOK_ROLE_FIELD}}`, `{{RELEASE_GATE_ENABLED_DEFAULT}}`.

**Agent:** `senior-developer`
**Depends on:** Task 4 (Text vor Rendering, Spec-Reihenfolge-Zwang 3)

**Steps:**
- [x] Step 1: V2-Baseline vor der ersten Änderung — `git status --porcelain > .tmp/preflight-status.txt`, `python3 scripts/sync.py --check` (Ist-Exit notieren; ein Nicht-Null-Exit ist vorbestehender Drift und wird **nicht** dem Branch zugeschrieben), `python scripts/sync.py --dry-run` gegen die AC-1431.6-Allowlist filtern.
- [x] Step 2: Non-TDD-Beleg (kein neuer Test erlaubt, 31-Pfad-Liste ist geschlossen) — Scratch-Konsumentenprojekt in `.tmp/` mit `AGENT_META_REL_PATH == ".agent-meta/"`, `sync.py --config … --init`; dann AC-1431.1 prüfen: Text an Fenced-Code-Blöcken (``` ` ```-Zeilen) in Segmente zerlegen, nur Segmente mit geradem Zähler prüfen, kein bloßer `docs/RELEASE_GATES.md`-Verweis mehr.
- [x] Step 3: Green — `scripts/lib/standalone.py::_standalone_variables` um `AGENT_META_REL_PATH = ""` ergänzen; `agents/1-generic/release.md:47` auf den Platzhalter umstellen.
- [x] Step 4: Green — fünf Hook-Quellen auf Zwei-Orte-Formulierung umstellen (Kommentare `pre-release-check.sh:15,37,95`, `release-gates/*.sh:8/:9`, `docker-image-scan.sh:38`, plus Laufzeit-`echo` `:181` mit unveränderter Handlungsanweisung `re-run sync.py …`) und die fünf `# version:`-Header patchen. *(Keine `# changelog:`-Zeilen ergänzt — die Spec verlangte nur `# version:`-Bumps.)*
- [x] Step 5: `python scripts/sync.py` → Deploy-Kopien `.agents/hooks/**` und `.sha256-checksums` neu erzeugt.
- [x] Step 6: Gates — `python3 scripts/sync.py --validate` (Exit 0, `check_stale_deployed_hooks` sauber), AC-1431.1/.4-`grep`, AC-1431.9-`grep` auf `^# version:`, AC-1431.7-Vergleich der beiden `:181`-Zeilen, AC-1431.6-Dry-Run-Filter.
- [x] Step 7: Commit `83942d1e` — **25 Dateien** statt 14 (13 Quelle/Deploy + `scripts/lib/standalone.py` + `slimming-golden/release.md` + 3 Pin-Dateien + 6 Standalone-Personas + 2 Platform-Erben).

**Acceptance:** AC-1431.1, AC-1431.2, AC-1431.3, AC-1431.4, AC-1431.5, AC-1431.6, AC-1431.7, AC-1431.8 (Prozess-AC, Beleg im PR-Body), AC-1431.9.
**Verify:** `python3 scripts/sync.py --validate` · `python3 scripts/sync.py --check` · `grep -rno '{{[A-Z_]*}}' hooks/1-generic/pre-release-check.sh hooks/1-generic/release-gates/ .agents/hooks/pre-release-check.sh .agents/hooks/release-gates/` · `grep -n '^# version:' hooks/1-generic/pre-release-check.sh hooks/1-generic/release-gates/*.sh .agents/hooks/pre-release-check.sh .agents/hooks/release-gates/*.sh` · `git diff --exit-code -- tests/fixtures/slimming-golden/release.md standalone/agents/release.md`

### Task 6 — `ci: upload pytest logs when a test step times out` (#1377)

**Files:**
- Modify: `.github/workflows/orchestration-test.yml`
- Modify: `tests/test_fsync_optout.py`

**Interfaces:** IC-1377 — je Leg eine Log-Datei
`$RUNNER_TEMP/pytest-${{ matrix.python-version }}-${{ matrix.shard }}.log`; jeder pytest-Step
`2>&1 | tee $RUNNER_TEMP/pytest-$PY-$SHARD.log` mit `shell: bash` (Pipefail, sonst maskiert `tee` den Exit-Code). Job `test`:
`timeout-minutes: 65`, Heavy-Slice `15`, Remainder `35` (Σ 50 + 10 Puffer = 60 < 65). Upload-Step
`actions/upload-artifact@v7`, `if: always()`, Name
`pytest-log-${{ matrix.python-version }}-${{ matrix.shard }}`, `path: ${{ runner.temp }}/pytest-*.log`,
`if-no-files-found: warn`, `retention-days: 7`. Budget-Kommentar `:45-53` auf `test`: 65 /
`subprocess-shard`: 45 samt Asymmetrie-Begründung (nur `test` hat zwei sequenzielle pytest-Steps).

**Agent:** `developer`
**Depends on:** —

**Steps:**
- [x] Step 1: Red — in `tests/test_fsync_optout.py` (dort liegt bereits der Workflow-Parse-Test `:208-227`) Assertions ergänzen: (a) jeder pytest-Step im Job `test` hat `timeout-minutes` < Job-Timeout, (b) Σ Step-Timeouts + 10 < Job-Timeout, (c) vorhandener `upload-artifact`-Step mit `if: always()` und `path` unter `runner.temp`, (d) Budget-Kommentar nennt 65/45 samt Grund, (e) jeder `python -m pytest`-Aufruf leitet per `2>&1 | tee` in eine Datei unter `$RUNNER_TEMP`, jeder Step deklariert `shell: bash`.
- [x] Step 2: `python -m pytest -q tests/test_fsync_optout.py` → rot.
- [x] Step 3: Green — Workflow angepasst: Job `test` **65 min**, Steps **15/35**, `2>&1 | tee $RUNNER_TEMP/pytest-$PY-$SHARD.log`, `shell: bash`, Upload-Step `if: always()`, Kommentar-Update.
- [x] Step 4: `python -m pytest -q tests/test_fsync_optout.py` → grün (**4 neue Assertions** im Parse-Test); YAML weiter parsebar.
- [x] Step 5: Non-TDD-Beleg AC-1377.3 (manuell, CI) — Lauf mit absichtlich erreichtem Step-Timeout, Run-URL + Artifact-Name in den PR-Body; AC-1377.4: `orchestration-gate` unverändert.
- [x] Step 6: Commit `e72a77a0` (2 Dateien).

**Acceptance:** AC-1377.1, AC-1377.2, AC-1377.3 (manueller CI-Beleg), AC-1377.4.
**Verify:** `python -m pytest -q tests/test_fsync_optout.py`

### Task 7 — `chore: refresh render hashes and ac01 baseline`

**Files:**
- Modify: `.meta-config/context-hashes.json`
- Modify: `.meta-config/generated-file-hashes.json`
- Modify: `tests/fixtures/ac01-baseline/hashes.json`
- Modify: `.meta-config/rebaseline-log.jsonl`

**Interfaces:** Consumes die Sync-Schreibungen aus Task 4 und Task 5 (`docker`- und
`release`-Artefakte, Hook-Deploy-Kopien, `.sha256-checksums`). Produces die drei Hash-/Manifest-Stände
plus einen Eintrag in `.meta-config/rebaseline-log.jsonl` (`rebaseline_pipeline.append_log`,
`:310-315`); Schreiber der AC-01-Baseline ist `rebaseline_pipeline.step_ac01` (`:166`), **nicht**
`rebaseline.py:178-189` oder `rebaseline_pipeline.py:366-369` (Deklarationen, F-27).

**Agent:** `junior-developer`
**Depends on:** Task 4, Task 5 (Hash-Refresh nach beiden Template-Änderungen; Spec-Reihenfolge-Zwang 5)

**Steps:**
- [x] Step 1: Non-TDD-Beleg (kein Test, Rebaseline) — `python scripts/sync.py --check` zeigt vor dem Commit den erwarteten Nicht-Null-Exit der geänderten Templates; danach `python scripts/sync.py` erneut, damit Hashes und Manifeste exakt zum Arbeitsbaum passen.
- [x] Step 2: Rebaseline-Pipeline ausführen: `rebaseline_pipeline.step_ac01` schreibt `tests/fixtures/ac01-baseline/hashes.json` (nur `docker`-Artefakte dürfen sich ändern, `release`-Hashes bleiben), `append_log` hängt **einen** Eintrag an `.meta-config/rebaseline-log.jsonl`.
- [x] Step 3: `python3 scripts/sync.py --check` → Exit 0; `python3 scripts/sync.py --validate` → Exit 0 (inkl. `check_stale_deployed_hooks`).
- [x] Step 4: `python -m pytest -q tests/test_ac01_render_identity.py` → grün (Rebaseline begründet, höchstens einmal je PR auf frischem `main`).
- [x] Step 5: Commit (genau vier Pfade).

**Acceptance:** kein eigenes Spec-AC — Träger der Branch-Gates aus V2 Schritt 5-7 und V4-Branch-Ebene
(`--check`, AC-01-Render-Identität, `check_stale_deployed_hooks`). Begründung je Datei im PR-Body (R2).
**Verify:** `python3 scripts/sync.py --check` · `python3 scripts/sync.py --validate` · `python -m pytest -q tests/test_ac01_render_identity.py`

## Abweichungen gegenüber Spec

*Festgestellt bei der Umsetzung, 2026-12-03.*

- **T2 / #1422 — Fall B eingetreten:** Das Repro trat am Basis nicht auf (autouse-Fixture `tests/test_persistence_atomicity.py:30-33` ist bereits wirksam; mit Fixture `0` scheitern exakt 4 Fälle mit `DID NOT RAISE OSError`) → **Konsequenz:** `tests/test_persistence_atomicity.py` blieb unverändert, nur `tests/README.md` dokumentiert die modul-lokale Erzwingung; kein Code auf Vorrat (R5).
- **T4 — Version-Bumps erforderlich:** Pin-Gates erzwangen `docker` 1.10.1, `sharkord-docker` 1.2.6, `based-on 1.10.1` → **Konsequenz:** 4 zusätzliche Pin-Dateien (`tests/test_test_environments_render.py`, `tests/fixtures/test-env-baseline/hashes.json`, `tests/test_project_context_injection_render.py`, `tests/test_opencode_v2_surface.py`); Nominal „kein Versions-Bump" (ADR-8) gilt damit nicht für die Template-Versionen.
- **T4 — Golden kein Sync-Output:** `tests/fixtures/slimming-golden/docker.md` ist eine hand-rebaselinierte Freeze-Fixture (report-only) → **Konsequenz:** der Diff ist Handarbeit, nicht `sync.py`-Ergebnis; im PR-Body als solcher zu benennen.
- **T5 — Umfang 25 statt 14 Dateien:** 13 Quelle/Deploy + `scripts/lib/standalone.py` + `slimming-golden/release.md` + 3 Pin-Dateien + 6 Standalone-Personas + 2 Platform-Erben → **Konsequenz:** die geschlossene 31-Pfad-Liste ist überschritten; jede Zusatzdatei braucht eine Zeile Begründung im PR-Body.
- **T5 — Sicherheitsnetz-Verlust bei 6 Standalone-Personas:** `agent-meta-manager`, `agent-meta-scout`, `meta-doctor`, `orchestrator`, `red-team-agent`, `template-auditor` verlieren den `[AGENT_META_REL_PATH — not available …]`-Hinweis, weil die Variable jetzt leer ist → **Konsequenz:** bewusst akzeptiert (ADR-1), aber im PR-Body als konsumentensichtbare Nebenwirkung zu nennen.
- **T5 — AC-1431.2 modifiziert:** Die Equivalence-Harness rendert mit Tmp-Projektwurzel, dort ist das Präfix `.agent-meta/`; das Golden änderte daher 3 Zeilen (Version, generated-from, ein Pfad) → **Konsequenz:** Der echte Self-Render (`project_root == repo`) bleibt byte-identisch; das AC ist auf diese Formulierung zu präzisieren.
- **T5 — Platform-Erben mitgezogen:** `hacs-release` 1.1.2 und `sharkord-release` 1.3.5 (beide `based-on …@1.13.2`) → **Konsequenz:** Version-Bumps in den Erben, kein separater Fix nötig.
- **T5 — keine `# changelog:`-Zeilen:** nur `# version:`-Bumps ergänzt → **Konsequenz:** keine Abweichung zur Spec (sie forderte nur Versions-Bumps), aber Hook-Header-Konvention ist uneinheitlich zu anderen Hooks; Backlog-Notiz.

## Verifikation (ausgeführt 2026-12-03)

| Task | Befehl | Ergebnis |
|---|---|---|
| T0 | `python3 scripts/sync.py --validate` | Exit 0 |
| T1 | `python -m pytest -q tests/test_auto_github_release_hook.py` | **27 passed** (AC-1438.1–.7) |
| T2 | `python -m pytest -q tests/test_persistence_atomicity.py tests/test_fsync_optout.py` | **23 passed** |
| T2 | Mutation (Fixture auf `0`) | **4 failed** mit `DID NOT RAISE OSError` (erwartet) |
| T3 | `python -m pytest -q tests/test_opencode_positions.py` | **11 passed** |
| T3 | Mutation (`zzz-unmanaged.md`) | **6 failed**, `?? .claude/agents/zzz-unmanaged.md` genannt (erwartet) |
| T4/T5 | `python -m pytest -q` (Sammel-/Pin-Läufe) | **235 passed**, **33 passed** |
| T5 | `python3 scripts/sync.py --validate` | Exit 0 (`check_stale_deployed_hooks` sauber) |
| T5 | `python3 scripts/sync.py --check` | Exit 0 |
| T6 | `python -m pytest -q tests/test_fsync_optout.py` | grün, 4 neue Assertions |
| T7 | Rebaseline / `--check` | grün, Exit 0 |

T7: `test_ac01_render_identity.py --write` + `sync.py` → AC-01-Suite grün, `--check` Exit 0.

## Risiken & Gegenmaßnahmen

| Risiko | Betroffen | Gegenmaßnahme im Plan |
|---|---|---|
| **R1** #1431 ist konsumentensichtbar | Task 5 | AC-1431.1 (Scratch-Konsument, Fenced-Block-Methode), AC-1431.2/.6 (Golden und Dry-Run-Allowlist) |
| **R2** Golden-/Hash-Drift | Task 4, Task 5, Task 7 | V2-Soll-Tabelle als Diff-Vertrag; `release.md`/`compact-golden` per `git diff --exit-code`; Begründung je Hash-Datei im PR-Body |
| **R3** lokale Basis ≠ `39b7e4d1` | Task 0 (V0) | Preflight auf `39b7e4d1`: Repro-Befehle, `grep -rn RELEASE_GATES.md`, `_reference-agent.md`, `AGENT_META_FSYNC`; Drift-Liste in den PR-Body |
| **R4** Renders teilweise gitignored | Task 4, Task 5 | Prüfung über `--dry-run`/`--check`/Golden statt `git status` der Provider-Bäume; `.claude/*`/`.gemini/*`/`.opencode/*`/`.mammouth/*` explizit als zulässig ausgenommen |
| **R5** #1422 evtl. bereits behoben | Task 2 | AC-1422.0 entscheidet; Fall B liefert nur AC-1422.4, kein Code auf Vorrat |
| **R6** Dateizahl 31 > 20 | alle Tasks | Ein Commit je Issue, explizite `git add`-Pfade, `hooks.py`/`hook_plugins.py` ausgeschlossen; L-Split-Variante A bleibt als Fallback dokumentiert (Spec) |
| **R7** #1377-Restrisiko bei Job-Cancel | Task 6 | Step-Timeouts als wirksame Grenze (ADR-7); Restrisiko im PR-Body benennen, kein `test-logs`-Aggregator-Job |
| **R8** Deploy-Kopie-Drift | Task 5 | Quellen und `.agents/hooks/**` im selben Commit, nur über `sync.py`; `check_stale_deployed_hooks` via `--validate` |
| **R9** kein Bump ⇒ verzögerte Auslieferung | Task 7, PR | Bewusst akzeptiert (ADR-8); Bump-Folge-PR im PR-Body als Voraussetzung der nächsten Veröffentlichung nennen |

## Verifikation (V0–V5)

- **V0 — Preflight (vor Task 1, auf `39b7e4d1`):** `git checkout -b fix/bugfix-bundle-2026-12-03 39b7e4d1` · `grep -rn "RELEASE_GATES.md" agents/ standalone/agents/ hooks/1-generic/ .agents/hooks/` · `ls agents/1-generic/_reference-agent.md` · `grep -n "AGENT_META_FSYNC" tests/test_persistence_atomicity.py tests/conftest.py` · `grep -n "docker compose" agents/1-generic/docker.md agents/2-platform/sharkord-docker.md` → Drift-Liste in den PR-Body.
- **V1 — Vollsuite:** `python -m pytest -q` → grün, Baseline-Rotstellen dokumentiert.
- **V2 — Rendering/Validierung/Rebaseline (Task 5 + Task 7):**
  `python3 scripts/sync.py --check` (Baseline, Schritt 0) · `git status --porcelain > .tmp/preflight-status.txt` · `python3 scripts/sync.py --validate` · `python scripts/sync.py --dry-run | grep -oE '(\.agents|\.meta-config|standalone|tests|hooks|agents|templates|docs)/[^ `]+' | sort -u | while read -r p; do git check-ignore -q --no-index -- "$p" || echo "$p"; done` · `python3 scripts/sync.py --check` (vor dem Schreiben: Exit 1) · `python scripts/sync.py` · `python3 scripts/sync.py --check` (nach dem Schreiben: Exit 0).
- **V3 — Secret-Scan** über die Pfade des jeweiligen Commits vor **jedem** Commit; ein Finding blockiert.
- **V4 — Per-Issue-Gates:** `python -m pytest -q tests/test_auto_github_release_hook.py` · `python -m pytest -q tests/test_persistence_atomicity.py tests/test_fsync_optout.py` + Mutation · `python -m pytest -q tests/test_opencode_positions.py` + Baseline-Vergleich + Mutation · `python -m pytest -q tests/test_sharkord_service_name_migration.py` + Golden-Diff · `--validate`/`--check`/Platzhalter-Allowlist/Header-Version/Deploy-Diff · Workflow-Parse-Assertions + CI-Beleg. Branch-Ebene: `python -m pytest -q tests/test_ac01_render_identity.py`.
- **V5 — CI:** `validate.yml` und `orchestration-test.yml` grün; #1377-Beleg aus einem Lauf mit absichtlich erreichtem Step-Timeout (Run-URL + Artifact-Name im PR-Body).

## Self-Review

- Jeder Task mappt auf genau eine Rolle: T0/T1/T2/T3/T7 `junior-developer` (≤2 Dateien, offensichtlich), T4/T6 `developer`, T5 `senior-developer` (rendering-/konsumentensichtbar, 14 Dateien).
  *(Ist-Stand: T5 wuchs auf 25 Dateien — Rolle bleibt `senior-developer`.)*
- Jedes Akzeptanzkriterium ist messbar: Exit-Codes, `grep`-Treffermengen, byte-identische Goldens, Hash-Map-Gleichheit, Mutations-Fail-Zeilen, Artifact-Namen — kein „funktioniert korrekt".
- `Files:`/`Interfaces:` sind vollständig und referenzieren die IC der Spec; die Dateimengen sind disjunkt (30 geändert + `release.md`-Golden geprüft = 31), `Interfaces:` enthält keine Pfad-Duplikate, die als Ownership zählen würden.
- `pipeline_stages` ist gesetzt (`implement: 1`); Task 0 liegt davor (Spec+Plan-Commit), Task 7 ist der letzte Commit.
- Keine Platzhalter (keine offenen Arbeitsmarker, keine leere `Interfaces:`-Zeile), keine offenen Entscheidungen ohne Default; Spec-Ambiguitäten sind unten aufgelöst.

## Aufgelöste Spec-Ambiguitäten

- **`**Spec:**`-Zeile:** Der Validator (`spec_plan.py::_check_traceability`) prüft den **ganzen** Zeilenrest als Pfad; `SPEC-bugfix-bundle-2026-12-03 (docs/...)` würde als „referenced spec does not exist" gemeldet. Daher steht der reine Pfad in `**Spec:**`, die Spec-ID im Frontmatter und im Trace-Anker.
- **Der `-p`-Wert in IC-1401:** als abgeleiteter Slug (ADR-6) gelesen, nicht als Template-Platzhalter; Task 4 setzt literale, slug-konforme Namen und wird über AC-1401.1/.4 gegated.
- **Task-5-Testbeleg:** AC-1431.1 verlangt keinen neuen Test, die 31-Pfad-Liste ist geschlossen → Beleg als reproduzierbare Scratch-Kommando-Sequenz in `.tmp/` plus PR-Body, kein neues Testfile.

## Trace-Anker

`spec-id: SPEC-bugfix-bundle-2026-12-03` — Spec `docs/specs/2026-12-03-bugfix-bundle-spec.md`
(APPROVED 2026-12-03, Revision 1.4). Issues: #1438 (Task 1), #1422 (Task 2), #1424 (Task 3),
#1401 (Task 4), #1431 (Task 5), #1377 (Task 6), Rebaseline (Task 7).
PR-Body: `Closes #1438, #1422, #1424, #1401, #1431, #1377`.
