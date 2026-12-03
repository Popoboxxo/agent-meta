# Bugfix-Bundle 2026-12-03 — Spec

> Status: APPROVED (2026-12-03)

> **Revision:** 1.4 (2026-12-03) — Status APPROVED; Q1/Q5 entschieden.
> **Betroffener Bereich:** Release-Helper (`scripts/lib/auto_github_release.py`), Agent-Templates und
> Standalone-Renderer (`agents/1-generic/release.md`, `scripts/lib/standalone.py`), Release-Gate-Hooks
> (`hooks/1-generic/pre-release-check.sh`, `hooks/1-generic/release-gates/*.sh`) samt versionierter
> Deploy-Kopien (`.agents/hooks/**`), Test-Infrastruktur (`tests/conftest.py`,
> `tests/test_opencode_positions.py`, `tests/test_persistence_atomicity.py`, `tests/README.md`,
> `tests/fixtures/slimming-golden/{release,docker}.md`), Docker-Rollen
> (`agents/1-generic/docker.md`, `standalone/agents/docker.md`, `agents/2-platform/sharkord-docker.md`,
> `templates/configs/agent-meta.config.example.yaml`), CI (`.github/workflows/orchestration-test.yml`),
> versionierte Hash-/Manifest-Dateien (`.meta-config/context-hashes.json`,
> `.meta-config/generated-file-hashes.json`, `tests/fixtures/ac01-baseline/hashes.json`).
> **Umfang:** 6 Issues (`#1438`, `#1422`, `#1424`, `#1401`, `#1431`, `#1377`) in **einem** PR auf
> `fix/bugfix-bundle-2026-12-03`. Nichts anderes.
> **Kein Versions-Bump:** `VERSION`, `.meta-config/project.yaml` (`agent-meta-version`) und
> `CHANGELOG.md` bleiben in diesem PR unberührt (ADR-8, Präzedenz Bugfix-Welle 3).
> **Belege:** Alle Datei:Zeilen-Angaben sind **symbolisch** und beziehen sich auf den lokalen
> Arbeitsbaum `1b22e8f7` (Pre-Merge-Head des Release-PR #1439), **nicht** auf die Basis
> `39b7e4d1` (`main`, `v2.0.0-beta.10`). Vor dem ersten Commit ist auf `39b7e4d1` auszuchecken und
> **jede** Zeilenangabe und jeder Repro-Befund neu zu verifizieren (V0).
> **Nicht in diesem Dokument:** Implementierung, Testcode, Plan (`docs/plans/…`), Issue-Änderungen,
> Commits, PR-Body, Freigabe, der Versions-Bump (Folge-PR, ADR-8), Scope-B-Issues (`#1428`, `#1430`,
> `#1201`, `#1374`) und die bereits erledigten Issues (`#1418`, `#1395`, `#1261`, `#1414`, `#1176`).

## Änderungslog

| Rev. | Datum | Änderung | Grund |
|---|---|---|---|
| 1.0 | 2026-12-03 | Erstfassung: 6 Issues, 31 ACs, 5 offene Fragen, Fix-Topologie statt Komponentendesign. | Verifikationsrunde 2026-12-03 (code-evidence). |
| 1.1 | 2026-12-03 | F-1…F-15: Platzhalter-Allowlist (AC-1431.4), versionierte Deploy-Kopien, Runtime-Meldung (AC-1431.7), Pflicht-Überschriften, Ist/Delta, `_reference-agent.md`, #1377-Timeout, L-Split, `--check`/Hash-Gates, `<project>`-Slug, Mutationsbelege, `render_harness`, AC-Zahl, Pfad-Allowlist, Standalone-Scope. | concept-reviewer, Runde 1. |
| 1.2 | 2026-12-03 | F-16…F-23: **kein Versions-Bump** (ADR-8, Welle-3-Präzedenz) und alle abhängigen Stellen (Commit-Liste, AC-1431.3, V2, Dateizahl, L-Split, R8/R9) korrigiert; Hash-/Manifest-Dateien als Option (a) in Shortlist, Zählung und Allowlist (F-16); #1424-Vakuum mechanisch behoben (Baseline-Commit + `--untracked-files=all`, neue Mutation) (F-18); #1377-Summenbudget (F-19); AC-1431.8 als Prozess-AC markiert (F-20); `_make_project`/`_run_sync` als einzige Quelle (F-21); Hook-`# version:`-Konvention + `check_stale_deployed_hooks` statt `test_hook_drift.py` (F-22); „14 geprüft / 13 geändert“ in der Shortlist (F-23). | concept-reviewer, Runde 2. |
| 1.3 | 2026-12-03 | F-24…F-28: AC-1431.6 filtert Dry-Run-Pfade per `git check-ignore` auf versionierte Ziele und V2 nennt die erwarteten gitignorierten Schreibziele (F-24); Timeout-Budget konsistent 15 + 35 + 10 = 60 < 65 plus Workflow-Kommentar-Update (F-25/F-28); `.meta-config/rebaseline-log.jsonl` als Datei 31 aufgenommen (F-26); AC-01-Writer auf `rebaseline_pipeline.step_ac01` korrigiert (F-27); drei Resthinweise als V2-/AC-Klarstellungen (`--check`-Baseline vor der ersten Änderung, Fenced-Block-Methode für AC-1431.1, `<project>` = `tmp_path/Claude`). Dateizahl 31. | concept-reviewer, Runde 3. |
| 1.4 | 2026-12-03 | Status APPROVED; Q5 = Closes für alle sechs; Q1 bestätigt (kein Split). | User-Freigabe 2026-12-03. |

## Problem

Sechs unabhängige, je einzeln kleine Defekte blockieren Release-Sicherheit, Test-Aussagekraft und
Konsumenten-Korrektheit. Alle sechs wurden in einer Read-only-Runde am Arbeitsbaum als weiterhin
reproduzierbar gemeldet (Code-Evidenz, keine roten Testläufe); mehrere Befunde weichen von dieser
Meldung ab und sind in `## Risiken` R3/R5 ausdrücklich als **unverifiziert** geführt.

- **#1438 — falsche Release-Notes.** `extract_changelog_notes` sucht die Version unverankert per
  `re.search` in jeder `## `-Zeile und bricht beim ersten Treffer ab
  (`scripts/lib/auto_github_release.py:169-172`). Für `2.0.0` trifft das zuerst
  `## [2.0.0-beta.10]`, für `2.0.0-beta.1` ebenfalls `## [2.0.0-beta.10]`.
- **#1431 — toter Doku-Pfad in Konsumentenprojekten.** Templates und Gate-Hooks nennen
  `docs/RELEASE_GATES.md` ohne Submodul-Präfix; im Konsumenten liegt die Datei unter
  `.agent-meta/docs/RELEASE_GATES.md`. `scripts/lib/standalone.py::_standalone_variables`
  (`standalone.py:385-427`) kennt `AGENT_META_REL_PATH` nicht.
- **#1424 — Test schreibt in den Repo-Root und prüft vakuum.** `tests/test_opencode_positions.py::_run_sync`
  (`:730-738`, benutzt `:760/:766/:775`) startet `sync.py` mit `cwd=_REPO_ROOT`; zusätzlich ist der
  Diff-Assert konstant leer, weil `_tracked_diff` (`:719-727`) `--untracked-files=no` nutzt und das
  Scratch-Projekt nie einen Baseline-Commit hat (`_scratch` `:163`: nur `git init`).
- **#1422 — vier Atomicity-Tests sind vakuum.** `tests/conftest.py:108` setzt global
  `AGENT_META_FSYNC=0`; `io.py:256-262` deaktiviert fsync nur bei exakt `0`, der Monkeypatch auf
  `os.fsync` greift dann nie.
- **#1401 — Compose-Kollisionen.** Docker-Rollen und Beispiel-Config rufen `docker compose` ohne
  `-p`/`name:` auf (u. a. `agents/1-generic/docker.md:36-41`,
  `agents/2-platform/sharkord-docker.md:70-78`,
  `templates/configs/agent-meta.config.example.yaml:139-140`).
- **#1377 — kein Log bei CI-Abbruch.** Der Job `test` (`orchestration-test.yml:213-220`,
  `timeout-minutes: 45`) lädt nichts hoch; der einzige `actions/upload-artifact`-Step sitzt im Job
  `refresh-durations` (`:534-539`) ohne `if: always()`.

## Ziel

Jeder der sechs Defekte ist mit einer minimalen, lokal begründeten Änderung behoben, durch
mindestens ein AC mit beobachtbarem Ergebnis abgesichert und einzeln revertierbar. Kein neuer
gemeinsamer Abstraktionslayer, keine öffentliche Schnittstelle, kein Datenmodell, **kein
Versions-Bump**.

## Nicht-Ziele

- **Versions-Bump** (`VERSION`, `agent-meta-version`, CHANGELOG-Release-Eintrag): Folge-PR (ADR-8).
- **#1428** (Gate-Konsumenten lesen provider-weiten Tier): 11–13 Dateien, Gate-Enforcement,
  Isolation, Permission-Deny → eigener PR/Epic, hohes Risiko.
- **#1430** (Gemini-CLI-Hooks-Pfad): kollidiert mit #1428 auf `scripts/lib/hooks.py` und
  `scripts/lib/hook_plugins.py` → eigener PR nach der #1428-Entscheidung.
- **#1201** (Issue-Label-Namespace): entscheidungs-gebunden (ADR vor Code).
- **#1418, #1395, #1261, #1414:** am HEAD behoben → nur Issue-Hygiene.
- **#1176:** Text vorhanden; Abnahme braucht Live-E2E → kein Code-Fix.
- **#1374:** 20+ Dateien, Multi-Finding-P2 → kein kleiner sicherer Fix.
- **Alles `blocked`**, sowie Refactorings/Formatierung außerhalb der Shortlist.

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

### IC-1438 — `scripts/lib/auto_github_release.py::extract_changelog_notes`

```python
def extract_changelog_notes(changelog_text: str, version: str) -> str | None
```

- Signatur/Rückgabetyp/Semantik unverändert (`None` = nicht vorhanden, leerer Body = `None`).
- **Form A (bracketed):** `^## \[<version>\]`, danach optional Leerraum und Rest (` - datum`,
  ` (datum)`); nach der Klammer kein Versions-Fortsetzungszeichen (`-`, `.`, alphanumerisch).
- **Form B (unbracketed, bleibt gültig):** `^## <version>` mit Wortgrenze — Leerraum + `-`/`—`/`(`
  oder Zeilenende (`## 2.0.0-beta.10 - 2026-12-03`, `## 2.0.0-beta.10`).
- `re.escape(version)` bleibt; `^` ist Zeilenanker (`re.MULTILINE`).
- **Fehlerpfad:** kein Treffer → `None`; mehrere exakte Treffer → der erste (bestehendes `break`).
- **Nicht Teil des Vertrags:** Body-Extraktion, `## [Unreleased]`, Datums-Parsing.

### IC-1431 — `scripts/lib/standalone.py::_standalone_variables`

```python
def _standalone_variables(agent_meta_root: Path) -> dict
```

- Neuer Key `variables["AGENT_META_REL_PATH"] = ""`, unbedingt gesetzt (ADR-1). Ein
  Standalone-Persona hat keinen agent-meta-Baum; der leere Präfix hält den Satz projekt-relativ.
- **Fehlerpfad:** fehlt der Key, rendert `render_standalone_agent` den Safety-Net-Text
  `[AGENT_META_REL_PATH — not available outside a full agent-meta install]` (AC-1431.3). Kein
  `setdefault`.

### IC-1431 — Template-Ist, Delta und Hook-Texte

**Ist-Zustand (verifiziert in `1b22e8f7`):**

- `agents/1-generic/release.md:47` liest `… before any tag/release is pushed. See ` +
  `` `docs/RELEASE_GATES.md` `` + ` for the` — **kein** Platzhalter.
- `tests/fixtures/slimming-golden/release.md:46` ist der 1-generic-Render davon (Frontmatter
  `generated-from: 1-generic/release.md@1.13.1`, `:15`).
- `standalone/agents/release.md:32` enthält denselben Text (98 versionierte Persona-Dateien, alle
  mit `v2.0.0-beta.10` in Zeile 3 — `grep` 2026-12-03: 98 Treffer).
- `agents/1-generic/_reference-agent.md` **existiert** (Snippet-Block-Template), enthält aber keinen
  `RELEASE_GATES`-Verweis; `agents/1-generic/orchestrator.md` ebenso wenig. Beide nur bei V0-Treffer
  im Scope.
- Hook-Referenzen: Kommentare in `pre-release-check.sh:15,37,95`, `release-gates/*.sh:8` bzw. `:9`,
  `docker-image-scan.sh:38`; `pre-release-check.sh:181` ist ein **Laufzeit-`echo`**.

**Delta:**

- `agents/1-generic/release.md:47` → `See {{AGENT_META_REL_PATH}}docs/RELEASE_GATES.md for the`;
  den Platzhalter setzt `scripts/lib/config.py:2308-2318` (leer bei Selbst-Render, `.agent-meta/`
  bei Submodul, `<rel>/` sonst).
- Golden `slimming-golden/release.md` und `standalone/agents/release.md`: **byte-identisch**
  (Präfix leer, F-15/F-17).

### IC-1431 — Bekannte Sync-Platzhalter (Allowlist)

| Platzhalter | Substitutionsstelle |
|---|---|
| `{{AGENT_META_PROVIDER}}` | `hooks.py::sync_hooks` (`hooks.py:620`), `hook_plugins.py::sync_release_gates` (`:107`) |
| `{{AGENT_META_HOOK_AGENT_ID}}` | `hooks.py:625-627` |
| `{{AGENT_META_HOOK_ROLE_FIELD}}` | `hooks.py:631-633` |
| `{{RELEASE_GATE_ENABLED_DEFAULT}}` | `hook_plugins.py:114-117`; Quellen `scenario-suite.sh:27`, `artifact-freshness.sh:34`, `docker-image-scan.sh:33`, `action-pin-validation.sh:32` |

- **ADR-2:** Hook-Texte bekommen **keinen** `{{AGENT_META_REL_PATH}}`-Platzhalter (kein Renderer
  ersetzt ihn; er würde roh deployen). Stattdessen eine Formulierung, die agent-meta-Checkout **und**
  `.agent-meta/docs/RELEASE_GATES.md` nennt.
- **Fehlerpfad:** jedes `{{…}}`-Token außerhalb der Tabelle in Quelle oder Deploy-Kopie (AC-1431.4).

### IC-1431 — Hook-Header-Version (F-22)

- Jeder inhaltlich geänderte Hook erhöht sein `# version:` um eine Patch-Stufe
  (Präzedenz: `docs/specs/2026-10-29-bugfix-wave-3-spec.md:244-249`, AC-A.8 — „`# version:` … →
  …, `VERSION` unverändert“).
- Ist-Stände (`:3`): `pre-release-check.sh` 3.1.0 → **3.1.1**; `scenario-suite.sh` 1.0.0 → **1.0.1**;
  `artifact-freshness.sh` 1.2.0 → **1.2.1**; `docker-image-scan.sh` 1.2.0 → **1.2.1**;
  `action-pin-validation.sh` 1.1.0 → **1.1.1**.
- Die Deploy-Kopien unter `.agents/hooks/**` tragen denselben Header (Sync-Kopie).
- **Fehlerpfad:** geänderter Hook ohne Versionserhöhung → AC-1431.9.

### IC-1431 — Runtime-Meldung `pre-release-check.sh:181`

- **Ist:** `echo "       Remediation: re-run sync.py in the project root to regenerate the checksum manifest for built-in gates; for project-owned gates see docs/RELEASE_GATES.md."`
- **Soll:** derselbe Satz, Doku-Verweis nennt beide Orte, kein Platzhalter, kein im Konsumenten
  falscher Einzelpfad; Handlungsanweisung unverändert.
- **Fehlerpfad:** nur `docs/RELEASE_GATES.md` → AC-1431.7.

### IC-1424 — `tests/test_opencode_positions.py`

- **Einzige Quelle (F-21):** Projekt-Builder `tests/test_ac01_render_identity.py::_make_project(root, provider)`
  (`:1292-1309`), Runner `render_harness._run_sync(project: Path, *extra: str)`
  (`test_ac01_render_identity.py:1285-1289`), in der Testdatei bereits als `render_harness`
  importiert (`:60`) und benutzt (`:432`). Der lokale Wrapper `_run_sync(*args)` (`:730-738`) und die
  lokale Builder-Kopie `_scratch` (`:131-164`) werden für diesen Test **nicht** weiterverwendet und
  nicht dupliziert.
- **Baseline-Commit (F-18):** Nach dem ersten Sync wird das Scratch-Projekt committet:
  `git add -A && git -c user.email=test@example.com -c user.name=test commit -m baseline`. Ohne
  Commit ist jeder Diff-Assert konstant leer (`_make_project:1306` macht nur `git init`).
- **Diff-Assert (F-18):** `_tracked_diff(project)` nutzt `git status --porcelain --untracked-files=all`
  (statt `--untracked-files=no`, `:721`), damit neue Dateien sichtbar sind.
- `_tracked_hashes(project: Path)` (`:711-716`) hasht relativ zu `project`.
- **Ablauf:** `_make_project(tmp_path, "Claude")` → Baseline-Commit → Hash-/Status-Snapshot →
  `render_harness._run_sync(project, "--init")` (zweiter Lauf) → Snapshot-Vergleich →
  `render_harness._run_sync(project, "--check")` (Exit 0).
- **`<project>` in den ACs (Resthinweis Runde 3):** `_make_project(root, provider)` legt das Projekt
  unter `root / provider` an (`:1293`), also ist `<project>` = **`tmp_path/Claude`**, nicht
  `tmp_path`.
- **Fehlerpfad:** `project_root == _REPO_ROOT` → AC-1424.1/.2 rot. `--check` vor dem ersten
  `--init` → nicht-null Exit (unverifiziert, V0 bestätigt).

### IC-1422 — Test-Fixture

```python
@pytest.fixture(autouse=True)
def _fsync_enabled(monkeypatch) -> None: ...   # setzt AGENT_META_FSYNC=1
```

- Autouse-Fixture auf Modulebene von `tests/test_persistence_atomicity.py` (existiert in
  `1b22e8f7`, `:30-33`; AC-1422.0 entscheidet, ob Code zu ändern ist).
- `tests/conftest.py:108` bleibt unverändert.
- **Fehlerpfad:** Fixture fehlt/wirkt nicht → `DID NOT RAISE OSError`.

### IC-1401 — Compose-Aufrufe (Text-Contract)

- Jede ausführbare Compose-Zeile in den vier Quelldateien trägt `-p <project>`.
- **`<project>`-Ableitung (F-10, ADR-6):** `project.name` aus `.meta-config/project.yaml`,
  kleingeschrieben, `.`/Leerzeichen → `-`, alle Zeichen außerhalb `[a-z0-9_-]` entfernt,
  `-`-Folgen kollabiert, führende Nicht-Alphanumerik entfernt, auf 63 Zeichen gekürzt; leer →
  Verzeichnis-Basename; Kollisionsprüfung mit `docker compose ls`.
- Compose-Datei-Vorlagen: `name: <project>` im Top-Level (nicht die Agent-Frontmatter-Zeile).
- Beispiel-Config: `DEV_STACK_START`/`DEV_STACK_RELOAD` (`:139-140`) mit `-p <project>` + Kommentar.
- **Fehlerpfad:** Aufruf ohne `-p` in einer Code-Zeile → AC-1401.3.

### IC-1377 — Workflow-Steps

- Log-Datei je Leg: `$RUNNER_TEMP/pytest-${{ matrix.python-version }}-${{ matrix.shard }}.log`.
- Jeder pytest-Step: `2>&1 | tee <logfile>`, `shell: bash` (Pipefail-Semantik).
- **Timeout-Budget (F-19/F-25/F-28):** Der Job `test` hat **zwei** sequenzielle pytest-Steps
  (`:366-369` Heavy-Slice, `:379-393` Remainder). Regel:
  `Σ Step-Timeouts + Puffer (10 min) < Job-Timeout`. Konkret: Job `timeout-minutes: 65`,
  Heavy-Slice `15`, Remainder **`35`** (Σ = 50, + 10 = **60 < 65**).
- **Workflow-Kommentar mitziehen (F-28):** `orchestration-test.yml:45-53` dokumentiert das Budget
  (`test` und `subprocess-shard`: 45; gemeinsame 30 m 20 s-Messung). Der Kommentar wird auf
  „`test`: 65 (zwei sequenzielle pytest-Steps), `subprocess-shard`: 45 (ein Step)“ geändert.
  **Asymmetrie-Begründung im Kommentar:** nur `test` führt zwei pytest-Steps hintereinander aus
  (Heavy-Slice + Remainder, `:366-369` / `:379-393`); `subprocess-shard` läuft genau einen
  pytest-Aufruf (`:467`) und eine gruppenleere Validierung (`:478`), braucht also kein zusätzliches
  Budget. Ohne Kommentar-Update wäre die Doku nach dem PR falsch.
- **Warum kein `test-logs`-Job:** Bei Erreichen des **Job**-Timeouts laufen `if: always()`-Steps
  nicht mehr; ein `needs: test`/`if: always()`-Aggregator kann ein nie hochgeladenes Log nicht
  retten. Das Step-Timeout ist die wirksame Grenze (ADR-7, Restrisiko R7).
- Upload-Step im Job `test`: `actions/upload-artifact@v7`, `if: always()`,
  `name: pytest-log-${{ matrix.python-version }}-${{ matrix.shard }}`,
  `path: ${{ runner.temp }}/pytest-*.log`, `if-no-files-found: warn`, `retention-days: 7`.
- **Fehlerpfad:** fehlt Pipefail → `tee` maskiert Fehler (AC-1377.2).

### IC-Bump — kein Versions-Bump (F-17, ADR-8)

- `VERSION`, `.meta-config/project.yaml` → `agent-meta-version`, `CHANGELOG.md`: **unberührt**.
  Präzedenz: `docs/specs/2026-10-29-bugfix-wave-3-spec.md:249` („`VERSION` unverändert“) und
  `:244-249` (nur Hook-`# version:`-Patches); Rebaseline „höchstens einmal je PR, auf frischem
  `main`“ (`:86`, `:250`).
- **Konsequenz:** `standalone/agents/**` (98 versionierte Dateien, Zeile 3 mit `v2.0.0-beta.10`)
  bleiben unverändert; Template-Verbesserungen erreichen Konsumenten beim nächsten Sync, die
  Standalone-Personas erst mit dem nächsten Release-Pin.
- **Alternative (nicht Default, dokumentiert):** eigener Folge-PR „release bump“ mit
  `VERSION` + `agent-meta-version` + CHANGELOG + **98** `standalone/agents/*.md` (Zeile 3) + Golden-
  Versions-Pins; eigenständig reviewbar, aber ~100 Dateien Rauschen.

## Datenfluss

```
#1438  CHANGELOG.md ──read──> extract_changelog_notes(text, version) ──> notes|None ──> gh release create --notes
#1431  project.yaml(rel) ──> config.build_variables(AGENT_META_REL_PATH) ──> Template-Substitution
       ──> <provider>/agents/release.md            (generiert, gitignored)
       standalone: agent_meta_root ──> _standalone_variables("") ──> standalone/agents/*.md (versioniert, unverändert)
       hooks: hooks/1-generic/** ──copy, Allowlist-Platzhalter──> .agents/hooks/** (versioniert)
#1424  tmp_path ──> _make_project ──> git commit baseline ──> _run_sync(--init) ──> status/hash-Vergleich
#1422  conftest(default 0) ──> Modul-Fixture(set 1) ──> io.write_atomic liest Env je Aufruf ──> os.fsync real
#1401  Template-Text ──> gerenderte Rolle ──> `docker compose -p <project> …`
#1377  pytest-stdout/stderr ──tee──> $RUNNER_TEMP/*.log ──if: always() (nach Step-Timeout)──> Artifact
Sync/Nebeneffekt: .meta-config/context-hashes.json + .meta-config/generated-file-hashes.json
Rebaseline-Pipeline (step_ac01/append_log): tests/fixtures/ac01-baseline/hashes.json,
.meta-config/rebaseline-log.jsonl
```

## Acceptance Criteria (nummeriert, testbar)

**33 gezählte ACs** (7 + 8 + 4 + 5 + 5 + 4) plus **1 Prozess-AC** (AC-1431.8, nicht gezählt).
Alle laufen auf `39b7e4d1` + Branch; das jeweilige `pytest -q <datei>` ist der minimale Gate.

### #1438

- **AC-1438.1** Given `## [2.0.0-beta.10] - …` (zuerst) und `## [2.0.0] - …`, When
  `extract_changelog_notes(text, "2.0.0")` läuft, Then kommt der `2.0.0`-Body, nicht `beta.10`.
- **AC-1438.2** Given `## [2.0.0-beta.10]` vor `## [2.0.0-beta.1]`, When `…(text, "2.0.0-beta.1")`
  läuft, Then kommt der `beta.1`-Body.
- **AC-1438.3** Given `Some text ## [2.0.0] - …` (nicht am Zeilenanfang), Then ist das Ergebnis
  `None`, wenn kein weiterer Treffer existiert.
- **AC-1438.4** Given `## [2.0.0] - 2026-12-03` als erster exakter Treffer, Then endet der Body vor
  der nächsten `## `-Zeile und ist getrimmt.
- **AC-1438.5** Given `## 2.0.0-beta.10 - 2026-12-03`, Then wird der Eintrag weiterhin gefunden.
- **AC-1438.6** Given eine Version ohne Treffer, Then `None`.
- **AC-1438.7** Given der Branch, When `python -m pytest -q tests/test_auto_github_release_hook.py`
  läuft, Then grün mit neuen parametrisierten Fällen für AC-1438.1/.2/.3.

### #1431

- **AC-1431.1** Given ein Konsumenten-Scratch-Projekt mit `AGENT_META_REL_PATH == ".agent-meta/"`,
  When `sync.py --config … --init` läuft, Then enthält `<provider>/agents/release.md` außerhalb von
  Code-Blöcken keinen bloßen `docs/RELEASE_GATES.md`-Verweis, sondern `.agent-meta/docs/RELEASE_GATES.md`.
  **Methode (Resthinweis Runde 3):** „außerhalb von Code-Blöcken“ = der Text wird an
  Fenced-Code-Blöcken (` ``` `-Zeilen) in Segmente zerlegt; nur Segmente mit geradem Zähler (außerhalb)
  werden geprüft. Kein Hand-Urteil, kein Zeilen-Scan über Backtick-Inline-Code.
- **AC-1431.2** Given der Selbst-Render, When `sync.py` läuft, Then ist
  `tests/fixtures/slimming-golden/release.md` byte-identisch (`git diff --exit-code -- …`).
- **AC-1431.3** Given `standalone/agents/release.md` nach `sync.py`, Then enthält sie weder den
  Safety-Net-Text noch ein rohes `{{…}}`-Token **und** ist byte-identisch zum Stand vor dem Fix (kein
  Bump ⇒ Zeile 3 bleibt `v2.0.0-beta.10`).
- **AC-1431.4** Given die fünf Hook-Quellen und fünf Deploy-Kopien, When
  `grep -rno '{{[A-Z_]*}}' hooks/1-generic/pre-release-check.sh hooks/1-generic/release-gates/ .agents/hooks/pre-release-check.sh .agents/hooks/release-gates/`
  läuft, Then gehört jeder Treffer zur Menge {`{{AGENT_META_PROVIDER}}`, `{{AGENT_META_HOOK_AGENT_ID}}`,
  `{{AGENT_META_HOOK_ROLE_FIELD}}`, `{{RELEASE_GATE_ENABLED_DEFAULT}}`}; kein Treffer ist
  `{{AGENT_META_REL_PATH}}`.
- **AC-1431.5** Given der Branch, When `python3 scripts/sync.py --validate` läuft, Then Exit 0 ohne
  `spec_plan`-/`placeholder`-Findings für die geänderten Templates.
- **AC-1431.6** Given der Branch, When `python scripts/sync.py --dry-run` läuft, Then ist die Menge
  der **versionierten** „would write“-Pfade eine **Teilmenge** der Allowlist
  {`standalone/agents/docker.md`, `.agents/hooks/pre-release-check.sh`,
  `.agents/hooks/release-gates/{scenario-suite,artifact-freshness,docker-image-scan,action-pin-validation}.sh`,
  `.agents/hooks/release-gates/.sha256-checksums`, `.meta-config/context-hashes.json`,
  `.meta-config/generated-file-hashes.json`}. Die erwarteten **gitignorierten** Schreibziele
  (`.claude/agents/docker.md`, `.claude/agents/release.md`, `.claude/hooks/pre-release-check.sh`,
  `.claude/hooks/release-gates/*.sh`, analog für `.gemini/`, `.opencode/`, `.mammouth/`) sind
  zulässig und werden **nicht** gegengeprüft (F-24). Filterkommando:

  ```
  python scripts/sync.py --dry-run \
    | grep -oE '(\.agents|\.meta-config|standalone|tests|hooks|agents|templates|docs)/[^ `]+' \
    | sort -u \
    | while read -r p; do git check-ignore -q --no-index -- "$p" || echo "$p"; done
  ```

  Die Ausgabe (nur nicht-ignorierte Pfade) muss Teilmenge der Allowlist sein; jeder Pfad außerhalb
  ist ein Finding. Zusätzlich darf kein Scope-B-Pfad (`scripts/lib/hooks.py`,
  `scripts/lib/hook_plugins.py`) in der **ungefilterten** Dry-Run-Ausgabe erscheinen. Die Prüfung
  nutzt die vor dem Lauf aufgezeichnete `git status --porcelain`-Baseline, damit
  Fremd-Verschmutzung nicht als Regress zählt.
- **AC-1431.7** Given `pre-release-check.sh:181` und `.agents/hooks/pre-release-check.sh:181`, When
  beide gelesen werden, Then nennen sie beide Orte, enthalten keinen Platzhalter und keinen
  alleinigen `docs/RELEASE_GATES.md`-Verweis; `re-run sync.py …` bleibt wörtlich.
- **AC-1431.8** *(Prozess-AC, nicht gezählt)* Die V2-Schritte 0–3 (Check-Baseline, Status-Baseline,
  Dry-Run gegen die Allowlist) sind vor dem ersten Schreib-Sync ausgeführt und ihr Ergebnis steht im
  PR-Body.
- **AC-1431.9** Given die fünf geänderten Hook-Quellen, When `grep -n '^# version:'` läuft, Then hat
  jede Datei genau die in IC-1431/Header-Version genannte Patch-Stufe und die Deploy-Kopie trägt
  denselben Wert.

### #1424

- **AC-1424.1** Given eine vor dem Lauf aufgezeichnete `git status --porcelain`-Baseline des
  **Repo-Roots**, When `python -m pytest -q tests/test_opencode_positions.py` läuft, Then ist der
  Nachher-Stand identisch zur Baseline.
- **AC-1424.2** Given das Scratch-Projekt mit Baseline-Commit, When der zweite Sync läuft, Then ist
  `git -C <project> status --porcelain --untracked-files=all` leer, die Hash-Map vor/nach gleich
  **und** ihre Länge > 0 (Vakuum ausgeschlossen).
- **AC-1424.3** Given `--basetemp` außerhalb des Repos, When die Datei läuft, Then bleibt sie grün.
- **AC-1424.4** Given das committete Scratch-Projekt, When zwischen Commit und Abschluss-Assert
  `printf 'x' > <project>/.claude/agents/zzz-unmanaged.md` angelegt wird, Then schlägt
  `test_declaration_is_deterministic` fehl und die Fehlermeldung nennt
  `?? .claude/agents/zzz-unmanaged.md`. Das ist ein **manueller Mutationsbeleg** (Befehl +
  Fail-Zeile im PR-Body, analog AC-1422.2); der Sync löscht fremde Dateien nicht, der Mutant wird
  also nicht repariert.

### #1422

- **AC-1422.0** Given `39b7e4d1`, When der Preflight die vier fsync-Tests mit
  `AGENT_META_FSYNC=0` ausführt, Then `DID NOT RAISE OSError`; andernfalls Issue als „already fixed“
  schließen und nur AC-1422.4 liefern.
- **AC-1422.1** Given der Branch, When `python -m pytest -q tests/test_persistence_atomicity.py`
  läuft, Then alle Tests grün, insbesondere die vier fsync-abhängigen (Kandidaten:
  `test_write_atomic_leaves_original_untouched_on_crash`, `…_on_replace_failure`,
  `test_project_yaml_comment_writer_is_atomic`, `test_version_bookkeeping_write_is_atomic`; exakte
  Menge per AC-1422.0).
- **AC-1422.2** Given der Branch, When die Modul-Fixture temporär entfernt/auf `0` gesetzt wird,
  Then schlagen **genau** diese vier fehl und kein anderer Test der Datei; danach wiederherstellen.
  Mutations-Ergebnis (Befehl + Fail-Zeilen) im PR-Body.
- **AC-1422.3** Given der globale Default, When `python -m pytest -q tests/test_fsync_optout.py`
  läuft, Then grün.
- **AC-1422.4** Given `tests/README.md`, When der fsync-Abschnitt gelesen wird, Then steht dort ein
  Satz zur modul-lokalen Erzwingung und ihrem Grund.

### #1401

- **AC-1401.1** Given die vier Quelldateien, When `grep -rn 'docker compose' …` läuft, Then trägt
  jede ausführbare Code-Zeile `-p <project>`; keine ist ein Aufruf ohne `-p`.
- **AC-1401.2** Given der Compose-Datei-Codeblock in `agents/2-platform/sharkord-docker.md`, Then
  enthält sein Top-Level `name: <project>` und ein Satz erklärt die Kollisionswirkung; die
  Frontmatter-Zeile `name:` (`:2`) ist **nicht** Gegenstand.
- **AC-1401.3** Given der Branch, When
  `python -m pytest -q tests/test_sharkord_service_name_migration.py` läuft, Then prüft der neue Test
  jede `docker compose`-Code-Zeile der vier Dateien auf `-p` und ist grün.
- **AC-1401.4** Given `standalone/agents/docker.md` nach `sync.py`, Then tragen die Compose-Zeilen
  `-p <project>` und kein rohes `{{…}}`-Token.
- **AC-1401.5** Given `templates/configs/agent-meta.config.example.yaml`, Then nennen
  `DEV_STACK_START`/`DEV_STACK_RELOAD` `-p <project>` und ein Kommentar den Namespace-Grund.

### #1377

- **AC-1377.1** Given `.github/workflows/orchestration-test.yml`, When ein Test die Datei parst,
  Then gilt für den Job `test`: (a) jeder pytest-Step hat `timeout-minutes` < Job-`timeout-minutes`;
  (b) `Σ Step-Timeouts + 10 min Puffer < Job-timeout-minutes` (Ist-Soll: 15 + 35 + 10 = 60 < 65); (c)
  mindestens ein `actions/upload-artifact`-Step mit `if: always()` und `path` unter `runner.temp`;
  (d) der Budget-Kommentar `:45-53` nennt `test`: 65 und `subprocess-shard`: 45 samt
  Asymmetrie-Grund.
- **AC-1377.2** Given derselbe Job, Then leitet jeder `python -m pytest`-Aufruf seine Ausgabe per
  `2>&1 | tee` in eine Datei unter `$RUNNER_TEMP`, und jeder Step deklariert `shell: bash`.
- **AC-1377.3** Given ein Lauf, in dem ein pytest-Step sein Step-Timeout erreicht, When der Lauf
  endet, Then existiert `pytest-log-<py>-<shard>` mit dem bis dahin erzeugten Output (
  **manueller CI-Beleg**: Run-URL + Artifact-Name im PR-Body).
- **AC-1377.4** Given derselbe Lauf, Then ändert das Artifact den Gate-Job `orchestration-gate`
  nicht.

## Trace-Anker

`spec-id: SPEC-bugfix-bundle-2026-12-03`

Der Plan referenziert diesen Wert als `**Spec:** SPEC-bugfix-bundle-2026-12-03`.

## Systemdesign / Fix-Topologie

**XL / Architectural** — Dateizahl **31** (> 20) und vier Oberflächen (Release/Scripts,
Hooks+Templates, Tests/CI, Config-Doku). Der Architektur-Impact bleibt absichtlich minimal: sechs
unabhängige Fixes, keine gemeinsame Abstraktion, keine öffentliche Schnittstelle, kein Datenmodell,
**kein Bump**. Dieses Kapitel ist eine Fix-Topologie, kein Komponenten-Redesign.

### Unabhängigkeitsmatrix

Legende: `—` = keine gemeinsame Datei.

| Issue | #1438 | #1422 | #1424 | #1401 | #1431 | #1377 |
|---|---|---|---|---|---|---|
| **#1438** | — | — | — | — | — | — |
| **#1422** | — | — | — | — | — | — |
| **#1424** | — | — | — | — | — | — |
| **#1401** | — | — | — | — | — | — |
| **#1431** | — | — | — | — | — | — |
| **#1377** | — | — | — | — | — | — |

Gemeinsame, nicht konkurrierende Berührungspunkte:

| Datei | Issues | Regel |
|---|---|---|
| `tests/fixtures/slimming-golden/release.md` | #1431 | Erwartet unverändert (AC-1431.2). |
| `tests/fixtures/slimming-golden/docker.md` | #1401 | Erwartet geändert (`:40-45`). |
| `.agents/hooks/release-gates/.sha256-checksums` | #1431 | Vom Sync neu erzeugt. |
| `.meta-config/context-hashes.json`, `.meta-config/generated-file-hashes.json` | #1401, #1431 | Sync-Nebeneffekt, ein Commit (Hash-Refresh-Commit). |
| `tests/fixtures/ac01-baseline/hashes.json` | #1401 | Rebaseline-Helfer (`rebaseline_pipeline.step_ac01`, `:166`), ein Commit. |
| `.meta-config/rebaseline-log.jsonl` | #1401 (Nebeneffekt) | `append_log` (`rebaseline_pipeline.py:310-315`), ein Commit; nicht gitignored. |
| `scripts/lib/hooks.py`, `scripts/lib/hook_plugins.py` | **nur Scope B** | Unberührt (ADR-2). |
| `agents/1-generic/_reference-agent.md`, `orchestrator.md` | #1431 (potenziell) | Nur bei V0-Treffer. |
| `tests/README.md` | #1422 | Ein Absatz. |

### Reihenfolge-Zwänge

1. **#1438 zuerst** (release-kritisch).
2. **#1422 vor #1424** (Testaussage vor Testumbau).
3. **#1401 vor #1431** (Text vor Rendering, eindeutige Render-Diffs).
4. **#1377 zuletzt** (CI-only).
5. **Hash-Refresh-Commit nach #1401 + #1431**, weil beide Templates ändern; ein einziger
   Hash-/Manifest-Commit hält den Rebaseline-Beleg zusammen (Welle-3-Regel „höchstens einmal je PR“).

### Commit-Regel

Ein Commit pro Issue, self-contained und revertibel; kein Commit enthält Hunks zweier Issues. Ein
zusätzlicher Commit `chore: refresh render hashes and ac01 baseline` trägt die drei Hash-/Manifest-
Dateien und das Rebaseline-Log (31). `git revert <sha>` eines Issue-Commits lässt die Suite grün
(geprüft für #1438, #1424, #1377; #1431 nur mit seinen Deploy-/Golden-Hunks).

### Alternative: L-Split (F-8, ohne Bump neu gerechnet)

- **Variante A (empfohlen):** PR-1a = #1438, #1422, #1424, #1401, #1377 → 13 Issue-Dateien, aber die
  Hash-/Log-Dateien werden von PR-1a geschrieben: 13 + 3 + 1 = **17**. PR-1b = #1431 → 14
  (13 geändert + `release.md`-Golden geprüft) + 3 Hash-Dateien + 1 Log erneut = **18**. Gesamt 35
  Datei-Berührungen, aber je PR konsistent und unabhängig revertierbar.
- **Variante B:** #1401 zu #1431 → PR-1a = 2 + 2 + 1 + 2 = 7 + 3 + 1 = **11**; PR-1b = 6 + 14 = 20 +
  3 + 1 = **24**. PR-1b wird damit grenzwertig.
- **Nicht zulässig:** PR-1a ohne Hash-Refresh mergen (dann ist `--check`/AC-01 in PR-1a rot).

## Shortlist

Dateizahl: **31** = 27 Issue-Dateien + 3 Hash-/Manifest-Dateien + 1 Rebaseline-Log. Arithmetik:
2 + 2 + 1 + 6 + 14 + 2 = 27; + 3 + 1 = 31. Kein Bump ⇒ keine `VERSION`/CHANGELOG-/`standalone`-Zeile-3-Welle.

| Issue | Root Cause (symbolisch) | Dateien | Risiko | Test / Gate | Verifikationskommando |
|---|---|---|---|---|---|
| **#1438** | `extract_changelog_notes`: unverankertes `re.search` + `break` (`:169-172`) | 2 | niedrig | Datei-Test | `python -m pytest -q tests/test_auto_github_release_hook.py` |
| **#1422** | `conftest.py:108` vs. `io.py:256-262` | 2 | niedrig | Datei-Test + Mutation | `python -m pytest -q tests/test_persistence_atomicity.py tests/test_fsync_optout.py` |
| **#1424** | `cwd=_REPO_ROOT` + vakuumer Diff (`:719-727`, `:730-738`) | 1 | niedrig | Datei + Baseline-Vergleich | `python -m pytest -q tests/test_opencode_positions.py` |
| **#1401** | fehlendes `-p`/`name:` | 6 | niedrig | Test + Golden-Diff | `python -m pytest -q tests/test_sharkord_service_name_migration.py` |
| **#1431** | hartkodierter Pfad; `_standalone_variables` ohne `AGENT_META_REL_PATH` | **14 geprüft / 13 geändert** (Golden `release.md` geprüft, unverändert) | mittel | `--validate`, `--check`, Allowlist, Deploy-Diff | `python3 scripts/sync.py --validate && python3 scripts/sync.py --check` |
| **#1377** | Job `test` ohne Log-Upload; Upload nur in `refresh-durations` (`:534-539`) | 2 | niedrig | Parse-Test + CI-Beleg | `python -m pytest -q tests/test_fsync_optout.py` |
| **Hash-Refresh** | Sync-/Rebaseline-Nebeneffekt aus #1401/#1431 | 3 | niedrig | `--check`, AC-01 | `python3 scripts/sync.py --check` |

### Dateiliste (31, explizit)

1. `scripts/lib/auto_github_release.py`
2. `tests/test_auto_github_release_hook.py`
3. `tests/test_persistence_atomicity.py`
4. `tests/README.md`
5. `tests/test_opencode_positions.py`
6. `agents/1-generic/docker.md`
7. `standalone/agents/docker.md`
8. `agents/2-platform/sharkord-docker.md`
9. `templates/configs/agent-meta.config.example.yaml`
10. `tests/fixtures/slimming-golden/docker.md`
11. `tests/test_sharkord_service_name_migration.py`
12. `agents/1-generic/release.md`
13. `scripts/lib/standalone.py`
14. `hooks/1-generic/pre-release-check.sh`
15. `hooks/1-generic/release-gates/scenario-suite.sh`
16. `hooks/1-generic/release-gates/artifact-freshness.sh`
17. `hooks/1-generic/release-gates/docker-image-scan.sh`
18. `hooks/1-generic/release-gates/action-pin-validation.sh`
19. `.agents/hooks/pre-release-check.sh`
20. `.agents/hooks/release-gates/scenario-suite.sh`
21. `.agents/hooks/release-gates/artifact-freshness.sh`
22. `.agents/hooks/release-gates/docker-image-scan.sh`
23. `.agents/hooks/release-gates/action-pin-validation.sh`
24. `.agents/hooks/release-gates/.sha256-checksums`
25. `tests/fixtures/slimming-golden/release.md` (geprüft, unverändert)
26. `.github/workflows/orchestration-test.yml`
27. `tests/test_fsync_optout.py`
28. `.meta-config/context-hashes.json`
29. `.meta-config/generated-file-hashes.json`
30. `tests/fixtures/ac01-baseline/hashes.json`
31. `.meta-config/rebaseline-log.jsonl`

## PR-/Commit-Struktur

- **Branch:** `fix/bugfix-bundle-2026-12-03`, ein PR gegen `main` (`39b7e4d1`).
- **Commit-Reihenfolge** (Conventional Commits, Englisch, Imperativ, ≤72 Zeichen, kein BOM):
  1. `fix(release): anchor changelog version match` — #1438
  2. `test(persistence): force fsync in atomicity module` — #1422
  3. `test(opencode): sync a committed scratch project` — #1424
  4. `fix(docker): set compose project name on every invocation` — #1401
  5. `fix(templates): prefix release-gates doc path with agent-meta root` — #1431
  6. `ci: upload pytest logs when a test step times out` — #1377
  7. `chore: refresh render hashes and ac01 baseline` — Dateien 28–31 (inkl. Rebaseline-Log)
- **Kein Bump-Commit.** `VERSION`, `agent-meta-version`, CHANGELOG bleiben unberührt (ADR-8); der
  Bump ist ein separater Folge-PR (Alternative in IC-Bump).
- **PR-Body:** `Closes #1438, #1422, #1424, #1401, #1431, #1377` — alle sechs Issues schließen mit
  dem Merge (Q5, entschieden 2026-12-03). Enthält
  Preflight-Drift, Mutationsbelege #1422/#1424, CI-Beleg #1377, `symbolic evidence`-Hinweis,
  Rebaseline-Begründung für Datei 30.

## Verifikationsplan

**V0 — Preflight (auf `39b7e4d1`, vor dem ersten Commit).**
`git checkout -b fix/bugfix-bundle-2026-12-03 39b7e4d1`; Repro-Befehle der Shortlist; Zeilenangaben
prüfen, insbesondere `grep -rn "RELEASE_GATES.md" agents/ standalone/agents/ hooks/1-generic/ .agents/hooks/`,
`ls agents/1-generic/_reference-agent.md`, `grep -n "AGENT_META_FSYNC" tests/test_persistence_atomicity.py`.
Ergebnis als Drift-Liste in den PR-Body.

**V1 — Vollsuite.** `python -m pytest -q`. Gate: grün, keine neuen Warnungen; Baseline-Rotstellen
dokumentiert.

**V2 — Rendering/Validierung/Rebaseline.** Reihenfolge:
0. **`--check`-Baseline vor der ersten Änderung** (Resthinweis Runde 3): `python3 scripts/sync.py --check`
   auf unverändertem `39b7e4d1`. Ein nicht-null Exit ist vorbestehender Render-Drift, wird als
   Baseline notiert und **nicht** dem Branch zugeschrieben; der Nachher-Exit 0 (Schritt 6) zählt nur
   gegen diese Baseline.
1. `git status --porcelain > .tmp/preflight-status.txt` (Baseline, AC-1431.8).
2. `python3 scripts/sync.py --validate` (Exit 0).
3. `python scripts/sync.py --dry-run` → Filter AC-1431.6 (`git check-ignore`) gegen die Baseline.
4. `python3 scripts/sync.py --check` **vor** dem Schreiben: erwartet Exit 1 (Templates geändert).
5. `python scripts/sync.py` → schreibt versioniert `standalone/agents/docker.md`, `.agents/hooks/**`,
   `.sha256-checksums`, `.meta-config/context-hashes.json`, `.meta-config/generated-file-hashes.json`;
   **gitignoriert** zusätzlich `.claude/agents/docker.md`, `.claude/agents/release.md`,
   `.claude/hooks/pre-release-check.sh`, `.claude/hooks/release-gates/*.sh` (analog `.gemini/`,
   `.opencode/`, `.mammouth/`). Diese Ziele sind zulässig und nicht Teil der Allowlist (F-24).
6. `python scripts/sync.py --check` **nach** dem Schreiben: Exit 0 (bzw. Baseline-Stand).
7. Rebaseline-Pipeline: `rebaseline_pipeline.step_ac01` (`:166`) schreibt
   `tests/fixtures/ac01-baseline/hashes.json`; `append_log` (`:310-315`) hängt
   `.meta-config/rebaseline-log.jsonl` an. `rebaseline.py:178-189` (`CLASS_ALLOWLIST`) und
   `rebaseline_pipeline.py:366-369` (`_HASH_FILES`) sind **Deklarationen**, keine Writer (F-27).
   `python tests/test_ac01_render_identity.py --write` nur mit dokumentierter Begründung
   (Welle-3-Regel: höchstens einmal je PR, auf frischem `main`).

Erwartete Änderungen:

| Artefakt | Erwartung | Schreiber |
|---|---|---|
| `slimming-golden/release.md` | **unverändert** | Sync (Selbst-Render, Präfix leer) |
| `slimming-golden/docker.md` | **geändert** (`:40-45`) | Sync |
| `standalone/agents/release.md` | **unverändert** (kein Bump, Präfix leer) | Sync |
| `standalone/agents/docker.md` | **geändert** (Compose-Zeilen) | Sync |
| `.agents/hooks/pre-release-check.sh`, 4 × `release-gates/*.sh` | geändert, byte-identisch zur Quelle modulo Allowlist-Platzhalter | Sync |
| `.agents/hooks/release-gates/.sha256-checksums` | neu erzeugt | Sync |
| `.meta-config/context-hashes.json` | **geändert** | Sync |
| `.meta-config/generated-file-hashes.json` | **geändert** | Sync |
| `tests/fixtures/ac01-baseline/hashes.json` | **geändert** nur für `docker`-Artefakte (`release`-Hashes bleiben) | `rebaseline_pipeline.step_ac01` (`:166`) |
| `.meta-config/rebaseline-log.jsonl` | **ein Eintrag angehängt** | `rebaseline_pipeline.append_log` (`:310-315`) |
| `compact-golden/**` | unverändert | — |
| `standalone/agents/*.md` außer `docker.md` | unverändert (kein Bump) | — |

**V3 — Secret-Scan vor jedem Commit** über die im Commit enthaltenen Dateien; Finding blockiert.

**V4 — Per-Issue-Gates.**

| Issue | Gate |
|---|---|
| #1438 | `tests/test_auto_github_release_hook.py` |
| #1422 | `tests/test_persistence_atomicity.py` + `test_fsync_optout.py` + Mutation |
| #1424 | `tests/test_opencode_positions.py` + Baseline-Vergleich + Mutation |
| #1401 | `tests/test_sharkord_service_name_migration.py` + Golden-Diff |
| #1431 | `--validate`, `--check` (vor/nach), Platzhalter-Allowlist, Header-Version, Deploy-Diff, `check_stale_deployed_hooks` |
| #1377 | Workflow-Parse-Assertions + manueller CI-Beleg |

Branch-Ebene: `python -m pytest -q tests/test_ac01_render_identity.py` (grün nach begründeter
Rebaseline; ohne Rebaseline ist ein Diff nur zulässig, wenn er in der V2-Tabelle steht) und
`check_stale_deployed_hooks` (`scripts/lib/consistency/hook_drift.py:29`) über `sync.py --validate`
bzw. `--doctor` — **nicht** `tests/test_hook_drift.py`, das den Helfer nur synthetisch prüft (F-22).

**V5 — CI.** `validate.yml` und `orchestration-test.yml` grün; #1377-Beleg aus einem Lauf mit
absichtlich erreichtem Step-Timeout.

## Risiken

- **R1 — #1431 ist konsumentensichtbar.** Falscher Präfix wäre in allen Rollen sichtbar. Mitigation:
  AC-1431.1/.2/.6.
- **R2 — Golden-/Hash-Drift.** `slimming-golden/docker.md`, `ac01-baseline`, beide
  `.meta-config/*-hashes.json` ändern sich; `release.md` und `compact-golden` dürfen es nicht.
  Mitigation: V2-Tabelle als Soll-Diff, Begründung pro Datei im PR-Body.
- **R3 — lokale Basis ≠ `39b7e4d1`.** Belege stammen aus `1b22e8f7`. Drei Abweichungen:
  (a) `agents/1-generic/_reference-agent.md` **existiert** (Snippet-Block-Template), ohne
  `RELEASE_GATES`-Verweis; (b) `orchestrator.md` ebenso ohne; (c)
  `scripts/lib/consistency/spec_plan.py:51/330` klassifiziert `*-spec.md` als **Spec** (nicht als
  Plan). Mitigation: V0.
- **R4 — Renders teilweise gitignored.** `.claude/*`, `.gemini/`, `.opencode/`, `.mammouth/` sind
  ausgeschlossen (`.gitignore:13-15,35`); **nicht** ignoriert und damit im Diff sind
  `.agents/hooks/**`, `standalone/agents/**` und die Goldens. Prüfung von #1431/#1401 über
  `--dry-run`/`--check`/Golden, nicht über `git status` der Provider-Bäume.
- **R5 — #1422 könnte bereits behoben sein.** Autouse-Fixture existiert (`:30-33`); AC-1422.0
  entscheidet. Kein Code „auf Vorrat“.
- **R6 — Dateizahl 31 > 20.** L-Split (Variante A/B); ein Commit pro Issue; `hooks.py`/
  `hook_plugins.py` bleiben ausgeschlossen.
- **R7 — #1377-Restrisiko.** Job-Level-Cancel (`cancel-in-progress`) oder harter Runner-Abbruch
  beendet den Job vor dem `if: always()`-Upload; Step-Timeouts decken nur den Timeout-Fall.
- **R8 — Deploy-Kopie-Drift.** Werden `.agents/hooks/**` nicht im selben Commit wie die Quelle neu
  erzeugt, laufen Quell- und Deploy-Text auseinander. Erkennung: `check_stale_deployed_hooks`
  (`scripts/lib/consistency/hook_drift.py:29`) über `sync.py --validate`/`--doctor` und der
  Deploy-Diff in V2 Schritt 4/5 — **nicht** `tests/test_hook_drift.py`, das den Helfer nur mit
  synthetischen Verzeichnissen testet. Kein manuelles Editieren der Deploy-Kopien.
- **R9 — kein Bump ⇒ verzögerte Auslieferung.** Template-/Hook-Verbesserungen erreichen
  Konsumentenprojekte erst beim nächsten Sync und die Standalone-Personas erst mit dem nächsten
  Release-Pin (Zeile 3 bleibt `v2.0.0-beta.10`). Bewusst akzeptiert (ADR-8, Welle-3-Präzedenz);
  der Bump-Folge-PR ist Voraussetzung für die nächste Veröffentlichung.

## Offene Fragen

- **Q1 — #1431 in diesem PR oder als PR-1b splitten?** — **entschieden 2026-12-03: kein Split,
  #1431 bleibt in diesem PR** (31 Dateien, ein Rebaseline-Zyklus).
- **Q2 — `AGENT_META_FSYNC`: pro Modul erzwingen oder global auf `1`?**
  *Empfehlung:* pro Modul (REQ-PERF-02, `tests/README.md:137-142`).
- **Q3 — Reihenfolge #1430 vs. #1428.** *Empfehlung:* #1428 zuerst, #1430 danach.
- **Q4 — #1201: Legacy-Key streichen oder migrieren?** *Empfehlung:* streichen, Achsen behalten;
  ADR vor Code.
- **Q5 — Issue-Closing-Policy.** — **entschieden 2026-12-03: `Closes` für alle sechs**
  (`Closes #1438, #1422, #1424, #1401, #1431, #1377`); die Issues schließen mit dem Merge.

## ADRs (Entscheidungen dieses Specs)

| ADR | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| **ADR-1** | #1431, Standalone | `AGENT_META_REL_PATH = ""` | Kein Safety-Net-Text; Satz projekt-relativ. |
| **ADR-2** | #1431, Hooks | Kein Platzhalter, Zwei-Orte-Formulierung | `hooks.py`/`hook_plugins.py` unberührt, dateidisjunkt zu #1428/#1430. |
| **ADR-3** | #1438, Matcher | Zwei explizite Formen | Unbracketed bleibt gültig; Präfix-Kollisionen ausgeschlossen. |
| **ADR-4** | #1422, Env | Modul-lokale Autouse-Fixture | Globaler Default und CI-Zusagen bleiben. |
| **ADR-5** | #1424, Testziel | `_make_project` + `render_harness._run_sync`, Baseline-Commit, `--untracked-files=all` | Diff-Assert nicht mehr vakuum; lokale Wrapper entfallen. |
| **ADR-6** | #1401, Compose | Literal `-p <project>` mit Slug-Regel | Kein neuer Platzhalter, kein slug-unsicherer Render. |
| **ADR-7** | #1377, Timeout | Step-Timeouts 15/35 im 65-min-Job (15+35+10=60<65) + In-Job-Upload | Timeout erzeugt Artifact; Job-Cancel bleibt Restrisiko (R7). |
| **ADR-8** | Version | **Kein Bump in diesem PR** (Welle-3-Präzedenz: `VERSION` unverändert) | 98 `standalone`-Dateien bleiben unberührt; Auslieferung erst beim nächsten Release (R9); Bump als Folge-PR. |
| **ADR-9** | Hook-Header | Inhaltlich geänderte Hooks: `# version:` Patch+1 (AC-A.8-Präzedenz) | Fünf Header-Bumps; Deploy-Kopien identisch. |
