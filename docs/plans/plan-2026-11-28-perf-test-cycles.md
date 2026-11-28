# Testzyklen verkürzen (Perf-PR) Implementation Plan
> Status: geplant

**Goal:** Testzyklus (AC-01, Sync, Szenarien) spürbar verkürzen ohne Ausgabe-Änderung (Hash-Identität): zentraler CSafeLoader (C1), ein LRU-Parse-Cache (C2), Detector-Dedup (C4), fsync-Opt-out nur für Tests (C5), Doku + Mess-Gate.
**Architecture:** `scripts/lib/io.py` erhält `yaml_safe_load`, `_SAFE_LOADER`, `_parse_yaml_cached` (LRU 128, Key `(resolved path, mtime_ns, size, ino, ctime_ns)`), `invalidate_yaml_cache`, `_clear_yaml_cache`, `_yaml_cache_masters`; alle 25 `safe_load`-Stellen in 18 `scripts/lib`-Dateien (ausser `yaml_patch`/`yaml_roundtrip`) wechseln auf `io.yaml_safe_load`. `write_atomic` bekommt den `AGENT_META_FSYNC=0`-Opt-out inkl. Warn-once. `sync.py` bleibt unverändert.
**Tech Stack:** Python (Stdlib + PyYAML, ADR 0001 unverändert), pytest, Markdown/YAML, GitHub Actions.
**Spec:** docs/specs/2026-11-28-perf-test-cycles-spec.md (spec-id: SPEC-perf-test-cycles, Rev. 6, Status APPROVED, User-Freigabe 2026-11-28)

## Global Constraints
- Strikt SEQUENTIELL T1 -> T9, keine `parallel_group`. Start erst nach Abschluss Phase 3, auf eigenem Branch von `origin/main` (`feat/perf-test-cycles`); kein gemeinsamer Working Tree mit anderen Features.
- Pro Task: Implementierung (`developer`) -> Review (`code-reviewer`) -> Findings behoben -> Commit durch `git`-Agent mit expliziten Pfaden; erst dann nächster Task. Secret-Scan vor Commit durch Caller.
- Commit-Footer verbatim (je Zeile genau einmal):
  `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`
  `Claude-Session: https://claude.ai/code/session_018trxpqxTcNsJF7Zt9HuCpZ`
- Commits: Conventional, Englisch, <=72 Zeichen, Imperativ, kein BOM.
- Testbefehl (Schema): `TMPDIR=/var/tmp/hermes/pytest-agent-meta rtk bypass python3 -m pytest <Dateien> --basetemp=/var/tmp/hermes/pytest-agent-meta/perf`. KEINE parallelen pytest-Läufe (gemeinsame basetemp), kein `-n`/xdist, kein Gesamtlauf; pro Task nur die genannten Testdateien (Ausnahmen laut Spec: Hash-Gate, T9-Messung).
- **Hash-Gate (AC 12) ab T2 nach JEDEM Task** (T2-T8): `tests/test_ac01_render_identity.py::test_ac01_render_identical_to_manifest` grün, `tests/fixtures/ac01-baseline/hashes.json` unverändert. **Kein AC-01-Hash-Rebaseline.** Drift -> STOP, Caller informieren, nicht weiterarbeiten.
- Keine neue Dependency, kein ADR-Eingriff, keine Änderung an Render-Logik/Template-Inhalten, `scripts/sync.py` unverändert, `yaml_patch.py`/`yaml_roundtrip.py` bleiben unangetastet, `scripts/*.py` ausserhalb `lib` nicht umstellen (Ausnahme: nur `io.invalidate_yaml_cache`-Aufrufe in `admin-server.py`, T3).
- Rebaseline-Pipeline-Garantie (`rebaseline_pipeline.py`) nicht abschwächen.
- Scratch/Messdaten/Baseline-Skripte nur in `.tmp/perf/` (Repo-Containment); Generierte Dateien nie von Hand editieren (Quelle ändern, `python3 scripts/sync.py`).
- Kein Worktree-Isolation. Keine harten Zeit-Assertions im Repo.

## Risiken / Assumptions
- R2: C2 (Cache) ist wirkungsärmster Hebel und erster Streichkandidat bei Komplexitätsdruck (Minimalvariante = nur C1).
- R3: Cache-Staleness (In-place-Writer) -> T3-Inventar + `invalidate_yaml_cache` Pflicht.
- Assumption: Zeilennummern der Spec (io.py 60/152/228/397, admin-server 5664/5784/5813/5832, cli_commands 292/1308/1344) sind Orientierung; vor Edit per Grep gegen den aktuellen Stand prüfen (verschieben sich nach Phase 3).
- Assumption: Phase 3 ist gemergt, `origin/main` enthält sie; Baseline = `git merge-base HEAD origin/main`.
- Assumption: PyYAML mit libyaml verfügbar; sonst greift Fallback `SafeLoader` (AC 2).

## File Structure
- Modify: scripts/lib/io.py — Loader, Cache, Invalidierung, fsync-Opt-out
- Modify: scripts/lib/{config,frontmatter,sync_pipeline,artifact_validate}.py (G1); scripts/lib/consistency/{commands,context_budget,frontmatter,surface_content}.py (G2); scripts/lib/{doctor,doctor_detectors,doctor_registry}.py (G3); scripts/lib/{meta_optimizer,context_report,commands,repo_containment,artifact_locations,artifact_migration}.py (G4)
- Modify: scripts/lib/reflection.py (`copy=True`), ggf. scripts/lib/providers.py:470, scripts/admin-server.py (nur `invalidate_yaml_cache`-Aufrufe), weitere In-place-Writer laut T3-Inventar
- Modify: scripts/lib/rebaseline.py (`impact_report` Memo)
- Modify: tests/conftest.py (autouse Cache-Reset, `_FSYNC_WARNED`-Reset, `AGENT_META_FSYNC`-`setdefault`), tests/scenarios/run.sh, .github/workflows/orchestration-test.yml
- Create: tests/test_yaml_loader_parity.py (T1, T2, T4-T6), tests/test_yaml_parse_cache.py (T3), tests/test_rebaseline_impact_dedup.py (T7), tests/test_fsync_optout.py (T8)
- Modify/Create (Doku, T9): `docs/guides/test-repo-validation.md` (Ablageort OF-F, nach Prüfung; Alternativen `docs/testing/manual-test-scenarios.md`, `docs/test-validation-checklist.md`), docs/REQUIREMENTS.md, ggf. CHANGELOG.md
- Messdaten/Skripte (nicht committed ausser PR-Anhang): `.tmp/perf/`

---
pipeline_stages:
  implement: 1
---

## Umsetzungsstand (Ledger)
- [x] T1 io.py Loader + `yaml_safe_load` + Fehler-Inventar + AST-Guard (AC 1-4 Kern)
- [x] T2 G1-Umstellung + Hash-Gate (AC 3, 4, 12)
- [x] T3 C2 Cache + Reset-Fixture + Mutationsprüfung + Invalidierung + In-place-Inventar (AC 5-7)
- [x] T4 G2-Umstellung
- [x] T5 G3-Umstellung
- [x] T6 G4-Umstellung + finale Allowlist
- [x] T7 C4 Detector-Dedup (AC 13)
- [x] T8 C5 fsync-Opt-out + stderr-Inventar + CI-Timing-Step (AC 9, 10, 16)
- [ ] T9 Doku + Mess-Gate (AC 1, 5, 8, 9, 11, 14, 15)

### Task 1: io.py Loader, `yaml_safe_load`, Fehler-Inventar, AST-Guard
**Rolle:** developer (Review: code-reviewer)
**Depends on:** — (Branch von `origin/main` nach Phase 3 angelegt)
**Files:** Modify scripts/lib/io.py (Z. 76/197 auf `yaml_safe_load`); Create tests/test_yaml_loader_parity.py; Modify bestehende Tests mit vollem YAML-Fehlertext-Assert (Inventar)
**Interfaces:**
- Produces: `io._SAFE_LOADER = getattr(_yaml, "CSafeLoader", _yaml.SafeLoader)`; `io.yaml_safe_load(stream) -> Any` (ohne PyYAML: `SyncError("PyYAML not installed — install it with: pip install pyyaml")`); AST-Guard-Test (`Attribute(attr="safe_load")`, Basis `yaml`/`_yaml`, nicht `yaml_safe_load`, nicht Kommentare) mit VOLLER Start-Allowlist aller noch nicht umgestellten Dateien.
- Consumes: bestehende `_YAML_AVAILABLE`-Prüfungen in `_load_yaml_or_json`/`load_yaml_file` (unverändert, `yaml_safe_load` erst danach), `_yaml_error_location`.
**AC:** AC 1 (`io._SAFE_LOADER is yaml.CSafeLoader` bei libyaml), AC 2 (`monkeypatch.setattr(io, "_SAFE_LOADER", yaml.SafeLoader)` + Fake-Modul ohne `CSafeLoader`, kein `importlib.reload`), AC 3 Kern für `io.py` (Typ `yaml.YAMLError`, `problem_mark.line/.column`), AC 4 Korpus-Vergleich (CSafeLoader vs SafeLoader `==` oder gleicher Exception-Typ; Korpus = getrackte `*.yaml/*.yml` + Frontmatter-Blöcke aus `agents/**`, `snippets/**`, `rules/**`, `commands/**`, `skills/**`, gleicher Splitter wie `frontmatter.py`), AST-Guard grün mit Start-Allowlist.
- [x] Step 1 (Inventar, Pflicht): Loader-Inventar mit Zeile/Spalte erstellen. (a) Grep `scripts/lib` auf alle 25 `safe_load`-Aufrufstellen (Datei:Zeile:Spalte, Gruppe G1-G4, Ausnahmen `yaml_patch`/`yaml_roundtrip`, Kommentar-Treffer `io.py:171`, `roles.py:38`) gegen Spec-Liste abgleichen. (b) Tests grep'en, die vollen YAML-Fehlertext asserten (`"could not find expected"`, `"found character"`, `"while scanning"`, `"^"`). (c) Fehlerfall-Korpus (alle absichtlich invaliden Fixtures + Fehlerfall-Tests): je Fall `(line, col)` unter SafeLoader und CSafeLoader messen; Regel (1) identisch -> Assert `(line X, col Y)` bleibt; Regel (2) abweichend -> dokumentierte Ausnahme (Fall, SafeLoader-Wert, CSafeLoader-Wert), Test asserted nur Praefix `Invalid YAML in '<path>'` + `yaml.YAMLError`. Keine Positions-Normalisierung im Produktionscode. Inventartabelle als `.tmp/perf/t1-loader-inventory.md` (PR-Anhang).
- [x] Step 2: Tests schreiben (rot): AC 1, 2, 3, 4, AST-Guard (volle Start-Allowlist); Zyklus-Prüfung (`io` importiert keines der Zielmodule)
- [x] Step 3: `_SAFE_LOADER` + `yaml_safe_load` in `io.py` implementieren; `io.py:76/197` umstellen; bestehende Fehlertext-Tests laut Inventar auf Praefix/Location normalisieren (nur Test-Anpassung)
- [x] Step 4: Test (pass)
- Testbefehl: `TMPDIR=/var/tmp/hermes/pytest-agent-meta rtk bypass python3 -m pytest tests/test_yaml_loader_parity.py tests/test_io_loaders.py tests/test_io_robustness.py --basetemp=/var/tmp/hermes/pytest-agent-meta/perf` (plus im Inventar-Step 1b identifizierte angepasste Testdateien)
- [ ] Step 5: code-reviewer-Review, Findings beheben
- [x] Step 6: Commit `perf: add central CSafeLoader yaml_safe_load in io` (git-Agent, explizite Pfade, Footer verbatim)

### Task 2: G1-Umstellung + Hash-Gate
**Rolle:** developer (Review: code-reviewer)
**Depends on:** T1
**Files:** Modify scripts/lib/config.py:609, scripts/lib/frontmatter.py:72/107/541, scripts/lib/sync_pipeline.py:427, scripts/lib/artifact_validate.py:215; Modify tests/test_yaml_loader_parity.py (Allowlist ohne G1, parametrisierte Fehlerparität je Aufrufstelle)
**Interfaces:**
- Produces: G1-Stellen (6 Aufrufstellen in config/frontmatter/sync_pipeline/artifact_validate; die 2 in `io.py` waren T1) nutzen `io.yaml_safe_load`; Allowlist = Start-Allowlist minus G1. `yaml`-Import bleibt für `yaml.YAMLError`-Fangklauseln.
- Consumes: `io.yaml_safe_load` aus T1; lazy-Importer behalten lazy Import.
**AC:** AC 3 je Aufrufstelle G1 (parametrisierter Test, Verhalten der Aufrufstelle unverändert), AC 4 AST-Guard mit geschrumpfter Allowlist, **AC 12 Hash-Gate grün**.
- [x] Step 1: Parametrisierte Fehlerparitäts-Tests je G1-Stelle + geschrumpfte Allowlist schreiben (rot)
- [x] Step 2: G1 umstellen; Zyklus-Check (kein Rück-Import)
- [x] Step 3: Test (pass)
- Testbefehl: `TMPDIR=/var/tmp/hermes/pytest-agent-meta rtk bypass python3 -m pytest tests/test_yaml_loader_parity.py tests/test_frontmatter_parity.py tests/test_frontmatter_canonical.py tests/test_frontmatter_collision_warning.py --basetemp=/var/tmp/hermes/pytest-agent-meta/perf`
- [x] Step 4 (Hash-Gate, nach Step 3, separat, nie parallel): `TMPDIR=/var/tmp/hermes/pytest-agent-meta rtk bypass python3 -m pytest tests/test_ac01_render_identity.py -k test_ac01_render_identical_to_manifest --basetemp=/var/tmp/hermes/pytest-agent-meta/perf`; `hashes.json` unverändert (`git diff --stat` leer). Drift -> STOP.
- [ ] Step 5: code-reviewer-Review, Findings beheben (danach Hash-Gate erneut, falls Code geändert)
- [x] Step 6: Commit `perf: use yaml_safe_load in core loaders` (git-Agent)

### Task 3: C2 Parse-Cache, Reset-Fixture, Mutationsprüfung, Invalidierung, In-place-Inventar
**Rolle:** developer (Review: code-reviewer, Fokus Staleness/Mutation)
**Depends on:** T2
**Files:** Modify scripts/lib/io.py (`_YAML_CACHE`/`load_yaml_cached` ersetzen, `_load_yaml_or_json`, `load_yaml_file(copy=True)`, `write_atomic` ruft `invalidate_yaml_cache`); Modify scripts/lib/reflection.py:60 (`copy=True`); ggf. scripts/lib/providers.py:470; Modify scripts/admin-server.py (nur Helper-Aufrufe nach In-place-Writes, Z. ~5664/5784 und weitere laut Inventar); ggf. weitere In-place-Writer (`bootstrap.py:315`, `context.py:1373`, `admin-server.py` pricing_path Z. ~5024/5242/5270); Modify tests/conftest.py; Create tests/test_yaml_parse_cache.py
**Interfaces:**
- Produces: `io._parse_yaml_cached(path) -> Any` (LRU `_YAML_PARSE_CACHE`, OrderedDict, Obergrenze 128, Key `(str(path.resolve()), st_mtime_ns, st_size, st_ino, st_ctime_ns)`; `OSError` beim stat -> direkter Parse; Parse-Fehler/fehlende Datei nicht gecacht); `_YAML_CACHE_EXCLUDE_BASENAMES = frozenset({"secrets.local.yaml"})` (Parse je Aufruf, kein Eintrag); `io.invalidate_yaml_cache(path: Path | str) -> None` (idempotent, wirft nie); `io._clear_yaml_cache()`; `io._yaml_cache_masters()`; `load_yaml_file(..., copy: bool = True)`; `_load_yaml_or_json` gibt `copy.deepcopy(master)` zurück; `load_yaml_cached` = `load_yaml_file(..., copy=False)` (Signatur erhalten); `_YAML_CACHE` entfernt. Leeres Dokument: Master `None`, `load_yaml_file` -> neues `{}`/`default`.
- Consumes: `io.yaml_safe_load` (T1); autouse-Fixture ruft `io._clear_yaml_cache()` vor jedem Test.
**AC:** AC 5 (je Loader 5 Aufrufe -> 1 Parse via Zähler auf `io.yaml_safe_load`; gleiche für `dod.py` spec-plan-groups/dod-presets, `registry_query.py` plugin-catalog, `rules.py` rules-presets, `providers.py` ai-providers), AC 6a-d (deepcopy, `load_yaml_cached`-Identität bei nicht leerem Dokument, Fehlertext-Parität je Loader-Pfad, Master unverändert nach In-Process-Sync-Lauf mit 2-Provider-Fixture, kein `subprocess` auf `sync.py`; `reflection.py:60` liefert Kopie), AC 7 (Änderung mtime/size; gleiche Größe + erzwungene gleiche `mtime_ns` via `write_atomic`; In-place-Write + Re-Read MIT Helper; `write_atomic` interne Invalidierung; POST/GET `ai-providers`/`tier-presets` im admin-server-Handler; `secrets.local.yaml` 2 Parses/kein Eintrag; Cache zu Testbeginn leer; >128 Dateien -> Verdrängung ohne Fehler; Name `_YAML_CACHE` per AST/Grep nicht mehr vorhanden; Handler rufen Helper = Spy-Test), Hash-Gate AC 12.
- [x] Step 1 (Pflicht-Inventar, vor Code): (a) Mutationsprüfung der 7 `load_yaml_cached`-Stellen (`delegation_syntax.py:186/196/219/235`, `pipelines.py:142`, `reflection.py:60`, `providers.py:470`) inkl. **`cli_commands.py:292/1308/1344`** (Capabilities-Weitergabe an Merge-Funktionen) auf Mutation prüfen; bei Befund `providers.py:470` auf `copy=True`. Ergebnis als Tabelle. (b) **Sammelaufgabe In-place-Writer-Inventar:** Grep `scripts/` auf direkte Überschreibstellen (`write_text`, `.open("w")`, `open(..., "w")` ohne `write_atomic`), je Treffer klassifizieren: wird die Datei im selben Prozess über `_load_yaml_or_json`/`load_yaml_file`/`load_yaml_cached` gelesen? ja -> `io.invalidate_yaml_cache(path)` nach dem Schreiben; nein -> notiert (Kandidaten laut Spec: admin-server 5664/5784 belegt, pricing_path, `bootstrap.py:315`, `context.py:1373`, `mcp.py:275` = secrets, ausgeschlossen). Tabelle als `.tmp/perf/t3-inplace-writers.md` (PR-Anhang). (c) Dokumente/Pfade zählen, die je Prozess in den Cache gehen (Baseline für AC 5 Gate-Bericht).
- [x] Step 2: Tests schreiben (rot): AC 5, 6, 7, Handler-Spy-Test, Name-Guard `_YAML_CACHE`; autouse-Fixture in `tests/conftest.py` (`io._clear_yaml_cache()` je Test)
- [x] Step 3: Implementieren (`io.py`, `reflection.py:60`, ggf. `providers.py:470`, Helper-Aufrufe in admin-server und weiteren Treffern des Inventars)
- [x] Step 4: Test (pass)
- Testbefehl: `TMPDIR=/var/tmp/hermes/pytest-agent-meta rtk bypass python3 -m pytest tests/test_yaml_parse_cache.py tests/test_io_loaders.py tests/test_io_robustness.py tests/test_delegation_syntax.py tests/test_admin_server.py --basetemp=/var/tmp/hermes/pytest-agent-meta/perf` (plus Testdateien der im Inventar angepassten Module)
- [x] Step 5 (Hash-Gate AC 12, separat): `test_ac01_render_identical_to_manifest` grün, `hashes.json` unverändert; Drift -> STOP
- [x] Step 6: code-reviewer-Review, Findings beheben (Hash-Gate wiederholen bei Codeänderung)
- [ ] Step 7 — partial: Gate-Bericht vorhanden, offene Punkte siehe Step 2-4; AC 11 Entscheidung beim Caller: Commit `perf: add single LRU parse cache with invalidation` (git-Agent; Pfade explizit inkl. conftest und admin-server)

### Task 4: G2-Umstellung (Konsistenz-Checks)
**Rolle:** developer (Review: code-reviewer)
**Depends on:** T3
**Files:** Modify scripts/lib/consistency/commands.py:183, scripts/lib/consistency/context_budget.py:111, scripts/lib/consistency/frontmatter.py:251, scripts/lib/consistency/surface_content.py:25; Modify tests/test_yaml_loader_parity.py
**Interfaces:**
- Produces: G2 (4 Stellen) nutzen `io.yaml_safe_load`; Allowlist minus G2. `consistency/commands.py:184` fängt weiter breit `Exception`; lazy Importe bleiben lazy.
- Consumes: `io.yaml_safe_load`.
**AC:** AC 3 (parametrisiert je Aufrufstelle G2), AC 4 AST-Guard geschrumpft, Gruppen-Suites `consistency/*` unverändert grün, AC 12 Hash-Gate.
- [x] Step 1: Parametrisierte Parität je G2-Stelle + geschrumpfte Allowlist (rot)
- [x] Step 2: G2 umstellen
- [x] Step 3: Test (pass)
- Testbefehl: `TMPDIR=/var/tmp/hermes/pytest-agent-meta rtk bypass python3 -m pytest tests/test_yaml_loader_parity.py tests/test_context_budgets.py --basetemp=/var/tmp/hermes/pytest-agent-meta/perf` (plus die vorhandenen `consistency`-Testdateien zu `commands`/`frontmatter`/`surface_content`, per Glob `tests/test_consistency*` ermitteln)
- [x] Step 4 (Hash-Gate AC 12): wie T2 Step 4; Drift -> STOP
- [x] Step 5: code-reviewer-Review, Findings beheben
- [x] Step 6: Commit `perf: use yaml_safe_load in consistency checks` (git-Agent)

### Task 5: G3-Umstellung (Doctor)
**Rolle:** developer (Review: code-reviewer)
**Depends on:** T4
**Files:** Modify scripts/lib/doctor.py:103, scripts/lib/doctor_detectors.py:320/549, scripts/lib/doctor_registry.py:423/426; Modify tests/test_yaml_loader_parity.py
**Interfaces:**
- Produces: G3 (5 Stellen) nutzen `io.yaml_safe_load` (kein Cache für `doctor_registry`); Allowlist minus G3; `doctor.py:105` fängt Tupel unverändert.
- Consumes: `io.yaml_safe_load`.
**AC:** AC 3 (parametrisiert je Aufrufstelle G3), AC 4 AST-Guard geschrumpft, Gruppen-Suite `doctor*` unverändert grün, AC 12 Hash-Gate.
- [x] Step 1: Parametrisierte Parität je G3-Stelle + geschrumpfte Allowlist (rot)
- [x] Step 2: G3 umstellen
- [x] Step 3: Test (pass)
- Testbefehl: `TMPDIR=/var/tmp/hermes/pytest-agent-meta rtk bypass python3 -m pytest tests/test_yaml_loader_parity.py tests/test_doctor_cli.py tests/test_doctor_runner.py tests/test_doctor_fixtures.py --basetemp=/var/tmp/hermes/pytest-agent-meta/perf` (plus weitere `tests/test_doctor*`, per Glob)
- [x] Step 4 (Hash-Gate AC 12): wie T2 Step 4; Drift -> STOP
- [ ] Step 5: code-reviewer-Review, Findings beheben
- [x] Step 6: Commit `perf: use yaml_safe_load in doctor modules` (git-Agent)

### Task 6: G4-Umstellung + finale Allowlist
**Rolle:** developer (Review: code-reviewer)
**Depends on:** T5
**Files:** Modify scripts/lib/meta_optimizer.py:345/2060, scripts/lib/context_report.py:314/318 (`str`-Eingabe), scripts/lib/commands.py:51, scripts/lib/repo_containment.py:317, scripts/lib/artifact_locations.py:354, scripts/lib/artifact_migration.py:378; Modify tests/test_yaml_loader_parity.py
**Interfaces:**
- Produces: G4 (8 Stellen) nutzen `io.yaml_safe_load`; **finale Allowlist `{yaml_patch, yaml_roundtrip}`** (ggf. Definitionsstelle in `io.py`); Reihenfolge innerhalb G4 nach Ermessen (Modul-Reihenfolge laut Spec offen), Einzel-Revertierbarkeit beachten. Alle 25 Stellen in 18 Dateien erledigt (Zählprüfung).
- Consumes: `io.yaml_safe_load`.
**AC:** AC 3 (parametrisiert je Aufrufstelle G4), AC 4 (AST-Guard finale Allowlist, keine weiteren Treffer in `scripts/lib/**/*.py`), `meta_optimizer*` unverändert grün, AC 12 Hash-Gate.
- [x] Step 1: Parametrisierte Parität je G4-Stelle + finale Allowlist (rot)
- [x] Step 2: G4 umstellen
- [x] Step 3: Test (pass)
- Testbefehl: `TMPDIR=/var/tmp/hermes/pytest-agent-meta rtk bypass python3 -m pytest tests/test_yaml_loader_parity.py tests/test_meta_optimizer_credentials.py tests/test_meta_optimizer_fanout.py tests/test_meta_optimizer_inactive_scope.py tests/test_meta_optimizer_applier.py tests/test_meta_optimizer_refill.py tests/test_meta_optimizer_role.py tests/test_meta_optimizer_runner.py tests/test_meta_optimizer_marks.py --basetemp=/var/tmp/hermes/pytest-agent-meta/perf` (plus Testdateien zu `context_report`/`commands`/`repo_containment`/`artifact_locations`/`artifact_migration`, per Glob)
- [x] Step 4 (Hash-Gate AC 12): wie T2 Step 4; Drift -> STOP
- [x] Step 5: code-reviewer-Review, Findings beheben
- [x] Step 6: Commit `perf: use yaml_safe_load in remaining lib modules` (git-Agent)

### Task 7: C4 Detector-Dedup (`impact_report`)
**Rolle:** developer (Review: code-reviewer)
**Depends on:** T6
**Files:** Modify scripts/lib/rebaseline.py (`impact_report` ~:406, Memo je eindeutigem Detector); Create tests/test_rebaseline_impact_dedup.py
**Interfaces:**
- Produces: Runner-Aufrufe == Anzahl eindeutiger Detectors (mind. 2 weniger als Pins: `TG` Z. 290/296, `H1`/`H2` Z. 302/308; `CE` 319/320 ist KEIN Duplikat); `PinStatus`-Liste/Reihenfolge/Semantik unverändert, jeder Pin wird bewertet (rot geteilter Detector -> alle zugehörigen Pins "betroffen").
- Consumes: `PINS`, bestehender Runner-Parameter.
**AC:** AC 13 (Fake-Runner-Zähler, keine Zeit-Assertion; `PinStatus`-Liste identisch zu vorher); `tests/test_rebaseline_helper.py` und `test_rebaseline_pipeline*` grün OHNE Anpassung; Wall-Vergleich mit echtem Runner nur im Gate-Bericht (T9); AC 12 Hash-Gate.
- [x] Step 1: Tests schreiben (rot): Zählertest, Statusgleichheit, roter geteilter Detector
- [x] Step 2: Memo in `impact_report` implementieren
- [x] Step 3: Test (pass)
- Testbefehl: `TMPDIR=/var/tmp/hermes/pytest-agent-meta rtk bypass python3 -m pytest tests/test_rebaseline_impact_dedup.py tests/test_rebaseline_helper.py tests/test_rebaseline_pipeline*.py --basetemp=/var/tmp/hermes/pytest-agent-meta/perf`
- [x] Step 4 (Hash-Gate AC 12): wie T2 Step 4; Drift -> STOP
- [x] Step 5: code-reviewer-Review, Findings beheben
- [x] Step 6: Commit `perf: dedupe detector runs in rebaseline impact report` (git-Agent)

### Task 8: C5 fsync-Opt-out + stderr-Inventar + CI-Timing-Step
**Rolle:** developer (Review: code-reviewer, Fokus Produktionsdefault + Test-Validität)
**Depends on:** T7
**Files:** Modify scripts/lib/io.py (`write_atomic` Z. ~397, Docstring, `_FSYNC_WARNED`); Modify tests/conftest.py (`pytest_configure` `os.environ.setdefault("AGENT_META_FSYNC", "0")`, autouse-Reset `_FSYNC_WARNED=False`); Modify tests/scenarios/run.sh (`: "${AGENT_META_FSYNC:=0}"`); Modify .github/workflows/orchestration-test.yml (Timing-Step; bis Messwert exportieren alle CI-Jobs `AGENT_META_FSYNC=1`); Create tests/test_fsync_optout.py; Modify Testdateien mit exakten stderr-Asserts laut Inventar
**Interfaces:**
- Produces: nur exakter Wert `0` deaktiviert `os.fsync` (Aufrufzeit-Lesung, `os.replace` bleibt); genau eine stderr-Zeile `[perf] fsync disabled via AGENT_META_FSYNC=0` je Prozess; Guard-Test (AST/Token: `AGENT_META_FSYNC` in `scripts/**/*.py` nur `scripts/lib/io.py`; Text-Allowlist über `git ls-files`: `tests/**`, `tests/scenarios/run.sh`, `.github/workflows/*`, `docs/**`; Treffer in `sync.py`, Config, Release-Pfaden, Wurzel-`CHANGELOG.md`/`README.md` schlägt fehl).
- Consumes: `write_atomic` (T3: ruft bereits `invalidate_yaml_cache`).
**AC:** AC 9 Unit-Teil (`os.fsync` gepatcht: ohne Env und `=1` Aufruf je `write_atomic`; `=0` kein Aufruf), AC 10 (keine `[perf]`-Zeile bei unset/`=1`; genau eine bei `=0` auch bei mehreren Writes; Allowlist-Guard), AC 16 Anteil CI (Timing-Step im Workflow, mind. ein Job exportiert `AGENT_META_FSYNC=1`; Regel: Median < ~5 ms -> alle Testjobs `=1`), AC 12 Hash-Gate.
- [x] Step 1 (Pflicht-Inventar): **stderr/capsys-Inventar** — Grep Tests auf (a) Subprozess-stderr (`stderr ==`, `capture_output` + Vergleich, Szenario-Erwartungsdateien in `tests/scenarios/`), (b) In-Process (`capsys`, `capfd`, `readouterr`, `err ==`; Spec-Ist-Stand 343 Treffer in 40 Testdateien, Grep jetzt wiederholen und tatsächliche Zahl dokumentieren). Je exakten Vergleich: `[perf]`-Zeile filtern oder auf "enthält" umstellen. Zusätzlich Zahl der Subprozess-Tests mit explizitem `env={...}` ohne `os.environ` (Spec ca. 81 in 25 Dateien) für den Gate-Bericht erfassen. Tabelle als `.tmp/perf/t8-stderr-inventory.md`.
- [x] Step 2: Tests schreiben (rot): `tests/test_fsync_optout.py` (AC 9, 10, Guard); autouse-Fixture `_FSYNC_WARNED`-Reset in `tests/conftest.py` (N3)
- [x] Step 3: `write_atomic` (Gate, Warn-once, Docstring: Durability Default, Opt-out nur Tests, Atomarität bleibt) implementieren; conftest `setdefault`, `run.sh`; Workflow: Timing-Step (N `os.fsync` im Runner-basetemp, Job-Log/Summary, kein Gate), alle CI-Jobs `AGENT_META_FSYNC=1` bis Messwert vorliegt; stderr-Test-Anpassungen laut Inventar
- [x] Step 4: Test (pass)
- Testbefehl: `TMPDIR=/var/tmp/hermes/pytest-agent-meta rtk bypass python3 -m pytest tests/test_fsync_optout.py tests/test_io_loaders.py tests/test_io_robustness.py --basetemp=/var/tmp/hermes/pytest-agent-meta/perf` (plus alle im Inventar Step 1 angepassten Testdateien; Ausnahme: Workflow-YAML mit `python3 -c 'import yaml; yaml.safe_load(open(...))'`-Parse-Check)
- [x] Step 5 (Hash-Gate AC 12): Szenarien/AC-01 mit `AGENT_META_FSYNC=0` UND einmal mit `AGENT_META_FSYNC=1`: `test_ac01_render_identical_to_manifest` grün, `hashes.json` unverändert; Drift -> STOP
- [x] Step 6: code-reviewer-Review, Findings beheben
- [ ] Step 7 — partial: Gate-Bericht vorhanden, offene Punkte siehe Step 2-4; AC 11 Entscheidung beim Caller: Commit `perf: add test-only fsync opt-out and CI timing step` (git-Agent; Pfade explizit)

### Task 9: Doku + Mess-Gate
**Rolle:** developer (Review: code-reviewer; Messung läuft als Gate-Bericht, keine pytest-Assertion)
**Depends on:** T8
**Files:** Modify docs/guides/test-repo-validation.md (Ablageort nach Prüfung vorhandener Dokus entscheiden: Kandidaten `docs/guides/test-repo-validation.md`, `docs/testing/manual-test-scenarios.md`, `docs/test-validation-checklist.md`; kein `CONTRIBUTING.md`); Modify docs/REQUIREMENTS.md, ggf. CHANGELOG.md; Create (nicht committen, PR-Anhang) `.tmp/perf/` Messskripte + Rohdaten + Gate-Bericht `.tmp/perf/gate-report.md`
**Interfaces:**
- Produces: Doku mit `refresh-durations`, basetemp-Empfehlung `/var/tmp`, Tabelle Änderungstyp -> minimales Testset (>= 5 Zeilen), Hinweis `AGENT_META_FSYNC=0` (nur Tests), Folge-Issues (`_iter_files`-Pruning/AST-Cache, `.test_durations`/slow-Tier, parallele Matrix C3, `scripts/*.py`-Umstellung); Gate-Bericht (AC 1, 5, 8, 9, 11, 13-Wall).
- Consumes: alles aus T1-T8.
**AC:** AC 14 (Doku-Inhalte, `python3 scripts/sync.py --validate` grün), AC 15 (keine neuen Failures vs. Baseline; keine neuen Imports ausser Stdlib/PyYAML), Mess-Gate-Berichtsteile (siehe Messprotokoll).
- [x] Step 1 (Baseline einrichten): Baseline = `git merge-base HEAD origin/main`; Baseline-Checkout/-Skripte nur in `.tmp/perf/` (Repo-Containment), kein Eingriff in den Arbeitsbaum; EIN Messskript für Baseline und Nachher (CPU = user+sys inklusive Kindprozessen via `resource.getrusage(RUSAGE_CHILDREN)` vor/nach oder `/usr/bin/time`). **Nie parallel zu anderen pytest-Läufen oder Messungen** (R7, Host-Last).
- [ ] Step 2 — partial: Messung n=5 sync-only (nicht run.sh, 71 ohne Idempotenz-Zweitlauf), p95 nicht berechnet; Bericht in .tmp/perf/t9/gate-report.md (Szenarien-Messung): Szenario `01-minimal-claude` und `71-check-idempotency-all-providers`, **n >= 5** nach Warm-up (Runde 0 verworfen), verschachtelte Modi Baseline/Nachher, Median/p95/min-max, CPU und Wall getrennt. Gates: AC 8 Median-CPU >= -70 % (01 und 71, auch ohne Opt-out); AC 9 Wall-Median 01 mit `AGENT_META_FSYNC=0` >= -85 % ggü. Baseline mit fsync. Zusätzlich Bericht: Parse-Anzahl je Datei-Dokument <= 1 (AC 5), Trefferquote über 71 (Richtwert >= 90 %), Anzahl verschiedener Cache-Pfade je Prozess und LRU-Verdrängungen (Begründung 128), Parse-Zeit `ai-providers.yaml` (Richtwert 94 -> ca. 6 ms).
- [ ] Step 3 — partial: n=3 gemessen, AC-11-Auslegung (Wall vs. CPU) wartet auf User-Bestätigung (Modul-Messung): `tests/test_ac01_render_identity.py`, `tests/test_context_budgets.py`, `tests/test_opencode_v2_surface.py` je **n=3**, mit `AGENT_META_FSYNC=0`, Baseline und Nachher, Median + min-max; Gate AC 11: Median >= -80 %, der **schlechteste** Nachher-Lauf zählt. Baseline-Gesamtdauer ca. 78 min (3 x (466+862+239) s) — einplanen, Läufe strikt sequentiell, nie parallel zu anderen pytest-Läufen. Ohne Opt-out nur CPU-Verhältnis je Modul als Richtwert (kein Gate); Vermerk: Subprozess-Tests mit explizitem `env=` erben den Opt-out nicht (Zahl aus T8), Modul-Verhältnisse können deshalb schwächer ausfallen.
- [ ] Step 4 — partial: nur AC-01-Hash-Test (FSYNC=1/0, hashes.json unverändert); NICHT gemessen: 9-Provider-SHA Baseline vs HEAD, Szenario-Bytediff, impact_report-Wall mit echtem Runner (Identität): AC 12 final — SHA-256 aller gerenderten Dateien aller 9 Provider vor/nach identisch (Vorher = Merge-Base-Baseline), Szenarien 01/71 byte-identisch ausser Zeitstempel/Pfade in `sync.log`, `artifact-locations.resolved.json`. `impact_report`-Wall mit echtem Runner vor/nach (nur Bericht, AC 13).
- [x] Step 5 (CI, AC 16): Messgrundlage main-Run `46184274426` (SHA `5cc66d1d`), Step „Measure fsync latency" (50 Calls je gemessenem Job): Median **0,18–0,28 ms** über die vier `test`-Legs. Aktivierungsregel angewandt: Median < ~5 ms -> `AGENT_META_FSYNC=1` global über das Top-Level-`env` in `.github/workflows/orchestration-test.yml` (kein per-Job-Splitting auf 01 + ac01; `validate.yml`/`scenarios` bleibt `1`). Messwert, Run-ID und SHA stehen in Workflow-Kommentar und `tests/README.md` („CI und fsync").
- [x] Step 6: Doku schreiben/ergänzen (Ablageort per User-Entscheidung: `tests/README.md`), `python3 scripts/sync.py --validate` (nach Doku; generierte Dateien nie von Hand)
- [ ] Step 7 — partial: Gate-Bericht vorhanden, offene Punkte siehe Step 2-4; AC 11 Entscheidung beim Caller: Gate-Bericht + Rohdaten + Skripte als PR-Anhang bereitstellen; Verfehlt ein Gate -> STOP, Caller entscheidet (R2: Cache-Streichung als Minimalvariante prüfen)
- [x] Step 8: code-reviewer-Review, Findings beheben — Verdict `APPROVED_WITH_RECOMMENDATIONS`, keine Blocker; die Findings sind im Follow-up-Commit auf PR #1365 behoben
- [x] Step 9: Commit `docs: document perf test cycles and fsync opt-out` (git-Agent; nur Doku-Pfade, `.tmp/` nicht) — Commit `c82e4247` (bereits auf main via Merge `5cc66d1d`); das fsync-Addendum folgte als `ef4171b5` (`ci: finalize always-on fsync ...`)

## Self-Review
- Jeder Task mappt auf genau eine Rolle (`developer`; Review `code-reviewer`; Commit `git`); Akzeptanzkriterien sind messbar (Zähler, Hash-Gleichheit, Verhältnisse im Gate-Bericht).
- Alle Tasks strikt sequentiell, keine Dateiüberlappung durch Parallelität; `tests/test_yaml_loader_parity.py` wird sequentiell von T1, T2, T4-T6 erweitert.
- `pipeline_stages` deckt die `plan-driven`-Stage `implement` ab (T1).
- Hash-Gate AC 12 läuft nach jedem Task ab T2; AC 1-16 abgedeckt (AC 14-16 in T8/T9).
- Annahmen, die bei Verfehlen Schritte invalidieren: Phase 3 gemergt (Baseline), libyaml vorhanden, Zeilennummern.
- Re-Planning: nach T3 (Cache-Komplexität, Streichentscheidung R2) und nach T6 (alle Loader umgestellt) Annahmen/Reihenfolge prüfen; Plan nicht als eingefroren behandeln.
- Aufwand: effort-estimator (Textreferenz, keine eigene Schätzung); Messlast T9 ca. 78 min Baseline-Module + Nachher-Läufe.
