# Test-Suite

> Zwei Test-Ebenen: die pytest-Suite (`tests/test_*.py`) prüft Sync-Logik,
> Templates und Runtime-Verhalten; das Szenario-Harness
> (`tests/scenarios/run.sh`) synct reale Consumer-Configs in frische
> Temp-Verzeichnisse. Diese Datei beschreibt, wie beide lokal und in CI
> laufen — und an welchen Stellen Worker-Begrenzung Pflicht ist.

## Lokal ausführen

```bash
scripts/ci-local.sh          # smoke: Venv in .tmp/ci-venv + sync.py --validate
scripts/ci-local.sh full     # zusätzlich pytest -n 2 --dist loadfile (wie CI)
PYTHONNOUSERSITE=1 python3 -m pytest -q -n 2 --dist loadfile   # manuell, CI-Flags ohne --run-slow
python3 -m pytest -q -n 0 tests/test_sync_validation_gate.py   # ein Modul seriell
```

`--dist loadfile` hält ein Test-Modul bei genau einem Worker. CI nutzt `-n 2`;
lokal gilt `-n 2` als Standard, `-n 8` nur als Obergrenze auf geteilten Hosts.
`PYTHONNOUSERSITE=1` blendet User-site-Pakete aus, damit lokal dieselben
Abhängigkeiten wie in CI (`tests/requirements.txt`) greifen; `ci-local.sh`
setzt es und nutzt ein frisches Venv.

`--validate` regeneriert das Projekt nicht — die `N action(s)` seiner Ausgabe
zählen den Sync in das Test-Repo —, schreibt aber `sync.log` im Projekt-Root
(gitignored); Details: `docs/api/cli-reference.md`, Abschnitt
„The SUMMARY `action(s)` counter and `sync.log`".

## Worker-Cap: niemals `-n auto`

**Niemals `-n auto` — auf keinem Host.**

Grund: Jede Worker-Kopie startet ihre eigenen `sync.py`-Subprozesse (Fixtures,
`--validate`, `--check`). `-n auto` skaliert mit der Kernzahl des Hosts und
fächert damit beliebig viele parallele `sync.py`-Läufe auf — `sync.py
--validate` fährt repo-weit die komplette Consistency-Suite, entsprechend
teuer. Die Folge sind Timeout-Flakes und ein überlasteter Host, nicht mehr
Durchsatz. CI nutzt bewusst `-n 2` (Runner-Größe wird als 2-Kern angenommen).

## Subprozess-lastige Module: `-n 0`

Module, die `sync.py` wiederholt per Subprozess treiben, laufen **nie** in den
parallelen Shards, sondern seriell (`-n 0`). Die maßgebliche Mitglieder-Quelle
sind die drei `env:`-Gruppen `SUBPROCESS_SHARD_1`, `SUBPROCESS_SHARD_2` und
`SUBPROCESS_SHARD_3` in `.github/workflows/orchestration-test.yml`; die
`test`-Shards bauen aus der Vereinigung ihre `--ignore=<file>`-Argumente.
Aktuell sind es 19 Module mit 563 Tests in drei disjunkten Gruppen
(93 / 204 / 266 Tests).

Die Gruppen sind modul-disjunkt, und der `test`-Job prüft das bei jedem Lauf:
Vereinigung exakt 19 Dateien, keine Datei in zwei Gruppen, jede Datei existiert
— sonst bricht der Job laut ab. Die 3.12-Legs fahren diese statischen Gruppen
(gemessen 178 / 179 / 139 s, max/median 1,01).

Die 3.9-Legs schneiden stattdessen den ganzen Pool (19 Subprozess- plus 9
TOML-Module, dedupliziert) per `--splitting-algorithm=least_duration` gegen
`.test_durations-3.9`, sobald die Datei eingecheckt ist; sonst läuft die
statische Gruppe plus der TOML-Satz als eigener Step auf Shard 2. Grund: 3.9
ist der langsamere Endpunkt und ein einzelnes Modul kann die Hälfte der Arbeit
tragen (`test_cli_smoke_multi_provider.py`: 584 s von 1297 s auf Run
48491984461, gegen 681 / 246 / 261 s vor der Neugewichtung, max/median 2,61).
Ein modul-atomarer Schnitt kann damit `max/median <= 1,3` nicht erreichen;
pytest-split schneidet Items, ein Modul kann auf 3.9 also über Shards liegen
und seine modul-scoped Fixtures werden je Shard neu instanziiert — derselbe
akzeptierte Preis wie beim Count-Split des Rests.

`.test_durations-3.9` ist bewusst **pool-scoped** (nur die 26 Module oben) und
wird nur vom `subprocess-shard`-Job gelesen, nicht vom `test`-Rest-Split. Sie
wird per `workflow_dispatch` mit `scope=subprocess-39` erzeugt (Job
`refresh-durations`, ~20 min statt einer vollen 3.9-Suite) und als Artefakt
`test-durations-39` hochgeladen, dann committet. `scope=full` erzeugt weiter
`.test_durations` für den 3.12-Rest-Split. 3.12 wird im selben Lauf
mitgemessen und muss `max/median <= 1,3` bleiben.

Aufnahmekriterium: das Modul startet `sync.py` mehr als einmal pro Modul-Lauf
(Fixture-Sync plus Test-Syncs) oder es ruft den repo-weiten `--validate`-Pfad.
Beispiele: `tests/test_provider_matrix_sync.py` (mehrfacher `sync.py`-Lauf) und
`tests/test_sync_validation_gate.py` (`--validate`). Der Eintrag gehört in
dieselbe Änderung wie das Modul, damit Count-Shards und `subprocess-shard` nicht
auseinanderlaufen.

## AC-26 allowlist

`AC-26` friert den Property-Baum von `config/project-config.schema.json` ein:
das ORCHESTRATOR-TOPOLOGY-Gate meldet jede neu hinzugekommene Property als
Drift (`tests/test_orchestrator_topology_docs.py`, Block
`_AC26_ALLOWED_NEW_PROPERTY_PREFIXES`).

Ein Eintrag dort ist nur richtig, wenn die neue Sektion eine **bewusst
separate Config-Welle** ist und nicht Teil des Topology-Gates — nicht als
Abkürzung für „Test ist rot". Begründung als Präfix + Issue-Nummer + ein Satz,
warum die Sektion eigenständig ist, und zwar an beiden Stellen: im
Tupel-Kommentar und im Kommentar über dem Golden-Doku-Block.

Aktuell gespiegelt:

- #783: the configurable merge policy (`git.merge-policy`,
  `git.merge-enforcement`, `git.provider-overrides`) is a standalone git config
  wave, not the topology gate.
- #1523: the plugin lifecycle config (`plugins-profile` selector plus the
  framework-only `lifecycle:` installer surface) is a standalone plugin config
  wave, not the topology gate.

Der Gate bleibt scharf: alles außerhalb der Allowlist ist weiterhin AC-26-Drift
und läuft über die Golden-Baseline bzw. `_SCHEMA_BASELINE_COMMIT` — nie über
einen zusätzlichen Allowlist-Eintrag.

## Shard-Balance

Die `test`-Shards sind **kein** reiner Count-Split. 17 Dateien sind
setup-dominiert: ihre Repo-Copy-/Render-Fixtures sind modul-scoped, pytest
rechnet ihr Setup also dem ersten Test zu, der sie instanziiert. Die gemessenen
40–260 s gelten pro Fixture-Instanziierung (pro Modul), nicht pro Test; die
Platzierungsgewichte sind pro Datei. Ein reiner Count-Split verteilt diese
Dateien unregelmäßig, und genau das hat die Shard-Laufzeiten auseinandergezogen
(gemessen 1007/501/102 s auf 3.9 und 1000/887/89 s auf 3.12, kritischer Pfad
vorher der serielle Subprozess-Job mit 1864 s).

Deshalb:

- `HEAVY_FIXTURE_SHARD_1`, `HEAVY_FIXTURE_SHARD_2` und `HEAVY_FIXTURE_SHARD_3`
  (env im Workflow) platzieren diese 17 Dateien explizit und disjunkt. Jeder
  `test`-Shard fährt zuerst seinen Heavy-Slice, danach den Rest.
- Der Rest — alle übrigen Dateien — wird weiterhin per Testanzahl aufgeteilt
  (`--splits 3`); die 36 explizit platzierten Dateien (19 Subprozess + 17
  Heavy-Fixture) werden dort per `--ignore` ausgeschlossen.
- `.test_durations` liegt in der Repo-Wurzel und versorgt
  `--splitting-algorithm least_duration` mit den Gewichten für den Rest-Split.
  Baseline-Stand: **2026-12-10**, vollständiges Artefakt des
  `refresh-durations`-Laufs (13 298 Einträge, längster 45,25 s). Sie ist ein
  Messartefakt, kein handgepflegter Inhalt; Tests ohne Eintrag erhalten die
  Durchschnittsdauer der bekannten Einträge.
- Auffrischen: `orchestration-test.yml` per `workflow_dispatch` starten. Der
  Job `refresh-durations` fährt die volle Suite mit `--store-durations
  --clean-durations`, lädt `.test_durations` als Artefakt hoch; das Artefakt
  wird über die Datei committet. `--clean-durations` entfernt Einträge für
  nicht mehr vorhandene Tests, damit die Datei nicht über die Jahre
  veraltet. Nach jeder Änderung der Suite-Größe (Testdateien dazu/entfernt)
  erneut erzeugen. Integritäts-Guards: `tests/test_test_durations_baseline.py`
  (valides JSON, endliche positive Dauern, keine Einträge für gelöschte
  Testdateien, Producer-Vertrag).
- Fehlt die Datei, schneidet der Rest-Split nach Testanzahl. Kaputtes JSON
  validiert der `test`-Job vor dem Split, meldet es per Notice und fällt
  ebenfalls auf den Count-Split zurück (kein stiller pytest-split-Crash).

## Slow-Tier: `--run-slow`

Tests mit **gemessener** Laufzeit über 60 s können als `slow` markiert werden.
Der Standardlauf überspringt sie (Skip, kein Deselect — die Sammelzahl bleibt
sichtbar), `--run-slow` hebt den Skip auf. `-m slow` allein hebt ihn **nicht**
auf: `--run-slow` ist der einzige Schalter. CI übergibt `--run-slow` an jeden
pytest-Aufruf, kein CI-Job verliert Slow-Tests (Guard:
`tests/test_slow_tier.py`).

Auswahlregel: nur **gemessene** Dauern > 60 s, nie geschätzt. Die Registry ist
mit der Messung vom 2026-12-26 befüllt (vier Tests aus den expliziten
CI-Slices, 77–86 s, seriell mit `--durations=0`, CPython 3.13; Inventar in
`tests/slow_tier.py`). Ein gemessener Knoten, dessen Zeit reines modul-scoped
Fixture-Setup ist (40–260 s pro Modul, dem ersten Test des Moduls zugerechnet),
bleibt außen vor: sein Skip spart nichts, weil die übrigen Tests des Moduls das
Fixture weiterhin bauen. Module außerhalb der expliziten CI-Slices bleiben
unregistriert (`tests/test_slow_tier.py` erzwingt das).
`.test_durations` ist dafür **keine** Quelle: im CI wird sie nur für den
Rest-Split gelesen (Heavy-Fixture- und Subprozess-Module sind dort per
`--ignore` ausgeschlossen), ihr größter Eintrag der Baseline 2026-12-10 ist
45,25 s.

Registrierung in `tests/slow_tier.py`:

- `SLOW_TEST_NODEIDS`: Modulpfad (`tests/test_x.py`), Test-ID
  (`tests/test_x.py::test_y`, matcht alle Parametrisierungen dieses Tests)
  oder vollständige exakte Nodeid (`tests/test_x.py::test_y[case-1]`). Ein
  Teil-Präfix in eine Parametrisierung hinein (`tests/test_x.py::test_y[case`)
  wird nicht unterstützt.
- `SLOW_TIER_INVENTORY`: `(Test-ID, gemessene Sekunden, Lauf-Referenz)`,
  1:1 zum Registry-Eintrag.

Erweitern: eine begrenzte Auswahl mit `--durations=0` messen, dann
Registry-Eintrag **und** Inventar-Zeile in derselben Änderung ergänzen und die
Messung im PR belegen. `.test_durations` bleibt davon getrennt und wird hier
nicht neu erzeugt.

Lokale Aufrufe mit explizitem `tests/`-Pfad, weil die Option in
`tests/conftest.py` registriert ist:

```bash
python3 -m pytest tests/ -q                 # Fast-Tier: Slow-Tests skip
python3 -m pytest tests/ -q --run-slow      # alles
python3 -m pytest tests/test_x.py -q        # gezielte Datei
```

## Keine volle Suite lokal

Die komplette Suite dauert lokal rund 50 Minuten (Erfahrungswert auf diesem
Host, keine CI-Zahl) und lastet den geteilten Host stark aus. Lokal deshalb
gezielt einzelne Module/Dateien ausführen; die volle Suite ist Aufgabe der
CI-Shards.

## Performance-Zyklen: Testlauf-Kosten senken

Hintergrund (PERF-001): Der Hauptteil der Testlaufzeit ist YAML-Parsing und
`fsync`, nicht Python-Logik. Vier Maßnahmen sind umgesetzt; die Regeln dazu
sind für alle Test- und Lib-Änderungen verbindlich.

### Aktueller Stand

- **Loader:** Alle Datei-Parses in `scripts/**/*.py` laufen über
  `io.yaml_safe_load` (`CSafeLoader`, Fallback `SafeLoader`). Direktes
  `yaml.safe_load` ist per AST-Guard-Test
  (`tests/test_yaml_loader_parity.py`) auf eine Ausnahmeliste begrenzt: die
  String-/Substring-Parser in `admin-server.py` (per Marker
  `yaml-substring-parser:` an der Aufrufzeile annotiert) und die
  Round-Trip-Module `lib/yaml_patch.py`/`lib/yaml_roundtrip.py`. Der Guard
  scannt seit #1361 auch `scripts/*.py` außerhalb von `lib/`.
- **Parse-Cache:** Ein prozesslokaler LRU-Cache (128 Einträge) sitzt unter
  `_load_yaml_or_json`, `load_yaml_file` und `load_yaml_cached`. Schlüssel:
  aufgelöster Pfad + `mtime_ns` + Größe + Inode + `ctime_ns`; Rückgabe ist
  per Default eine Deep-Copy. `secrets.local.yaml` wird nie gecacht.
- **Detector-Dedup:** `rebaseline.impact_report` startet je eindeutigem
  Detector nur einen Runner-Aufruf.
- **fsync-Opt-out:** `AGENT_META_FSYNC=0` (exakter Wert) überspringt `fsync`
  in `io.write_atomic`; die Atomarität (Temp-Datei + `os.replace`) bleibt.
  `tests/conftest.py` setzt per `setdefault` den Wert `0`, ein explizit
  exportierter Wert gewinnt; `tests/scenarios/run.sh` verhält sich ebenso.
  **Nur für Tests**: Produktions- und Sync-Läufe nutzen immer `fsync`.
  Einmal je Prozess erscheint `[perf] fsync disabled via AGENT_META_FSYNC=0`
  auf stderr (Tests mit `capsys`/`capfd`-Assertions auf stderr dürfen davon
  nicht abhängen; Fixture setzt `_FSYNC_WARNED` zurück).

**Modul-lokale Erzwingung:** `tests/test_persistence_atomicity.py` setzt per
autouse-Fixture `AGENT_META_FSYNC=1` und überschreibt damit den globalen
Default `0`; die dortigen Crash-Tests simulieren einen `os.fsync`-Fehler und
brauchen den echten `fsync`-Aufruf, sonst gibt es nichts zu werfen (`DID NOT
RAISE OSError`, Issue #1422). `tests/conftest.py` bleibt unverändert.

### Regeln für Schreiber und Loader

- **YAML nur via `io.yaml_safe_load`:** Jeder Datei-Parse geht über den
  zentralen Loader. Direktes `yaml.safe_load` ist ausschließlich erlaubt für
  die mit `yaml-substring-parser:` annotierten String-/Substring-Parser und
  die Round-Trip-Module `lib/yaml_patch.py`/`lib/yaml_roundtrip.py`; der
  AST-Guard (`tests/test_yaml_loader_parity.py`) erzwingt das.
- **In-place-Schreiber:** Wer eine YAML-Datei ohne `io.write_atomic` schreibt
  (`open(..., "w")`, `write_text`, Archiv-Restore) und sie im selben Prozess
  über die Loader liest, ruft danach `io.invalidate_yaml_cache(path)` auf.
  `write_atomic` tut das selbst. Hintergrund: mtime/ctime zweier Schreibzugriffe
  im selben Kernel-Tick sind nicht unterscheidbar.
- **`load_yaml_cached`:** liefert den Master ohne Kopie, Ergebnis ist
  read-only. Mutation per Test (Master-Unverändert-Test) abgesichert.
- **Loader-Parität:** `CSafeLoader` und `SafeLoader` müssen für gültige
  Dokumente `==` liefern (Korpus-Test). Bei Fehlern gleicher Typ
  (`yaml.YAMLError`), aber Zeile/Spalte in `problem_mark` können abweichen.
  Tests asserten deshalb nur das Präfix `Invalid YAML in '<path>'` plus den
  Typ, nicht den vollen libyaml-/PyYAML-Fehlertext. Ausnahmen mit abweichenden
  Positionen sind im Inventar dokumentiert (`.tmp/perf/t1-loader-inventory.md`,
  PR-Anhang). Keine Positions-Normalisierung im Produktionscode.
- **Test-Reset:** `yaml_cache._testing.clear_cache()` läuft per autouse-Fixture
  in `tests/conftest.py` je Test; eigene Fixtures, die Dateien verändern,
  dürfen sich nicht auf Cache-Zustand anderer Tests verlassen. Die Test-Hooks
  (`_testing.stats`, `_testing.snapshot_masters`, `_testing.cache_masters()`)
  liegen ausschließlich im `lib.yaml_cache`-Modul — `lib.io` re-exportiert sie
  absichtlich nicht (Issue #1360).

### Welches Testset für welche Änderung

Immer unter `/var/tmp` als basetemp, nie parallel zu anderen pytest-Läufen:

```bash
TMPDIR=/var/tmp/<user>/pytest-agent-meta python3 -m pytest <Dateien> \
  --basetemp=/var/tmp/<user>/pytest-agent-meta/<name>
```

### Parallel-Lauf-Vorprüfung

Vor jedem Lauf prüfen, ob noch ein pytest-Lauf aktiv ist:

```bash
pgrep -x pytest  && echo "pytest läuft bereits — warten" || echo "frei"
```

`pgrep -x` matcht nur den exakten Prozessnamen `pytest`, also genau den
laufenden Testprozess. `ps aux | grep pytest` trifft dagegen auch fremde
Sessions und Container (der String steht in deren Kommandozeile) und den
`grep`-Prozess selbst — falsch-positive Treffer, die einen freien Host als
belegt melden. Läufe via `python3 -m pytest` erscheinen unter dem
Interpreter-Namen `python3`; dort zusätzlich `pgrep -af 'm pytest'` prüfen.

| Änderungstyp | Minimales Testset |
|--------------|-------------------|
| `scripts/lib/io.py` (Loader, Cache, `write_atomic`) | `test_yaml_loader_parity.py`, `test_yaml_parse_cache.py`, `test_fsync_optout.py`, `test_io_loaders.py`, `test_io_robustness.py` |
| Anderes `scripts/lib`-Modul mit YAML-Lesezugriff | dessen eigene `test_<modul>*.py` + `test_yaml_loader_parity.py` (AST-Guard) |
| Agent-/Rule-Template, Rendering | `test_ac01_render_identity.py` (Hash-Gate, `hashes.json` unverändert), `test_context_budgets.py` |
| Provider-Surface (OpenCode u. a.) | `test_opencode_v2_surface.py` + betroffene `test_<provider>*.py` |
| `rebaseline_helper` / Detectors | `test_rebaseline_helper.py`, `test_rebaseline_impact_dedup.py` |
| Admin-Server-Schreibpfade | betroffene `test_admin_*.py` + `test_yaml_parse_cache.py` (Invalidierung) |
| Szenario-Katalog, Sync-Pipeline | `bash tests/scenarios/run.sh 01` (+ `71` bei Multi-Provider) |

Die volle Suite bleibt Aufgabe der CI-Shards (siehe oben).

### Messprozedur (Mess-Gate)

Gate-Berichte sind Verhältnisse zur im selben Lauf neu gemessenen Baseline,
keine festen Sekundenwerte; es gibt kein Zeit-Assert im Repo.

1. Baseline = `git merge-base HEAD origin/main`, per `git archive` in ein
   separates Verzeichnis unter `.tmp/` entpackt (Arbeitsbaum bleibt
   unberührt).
2. Ein Messskript für beide Seiten: CPU = user+sys **inklusive Kindprozesse**
   (`resource.getrusage(RUSAGE_CHILDREN)` vor/nach), Wall getrennt.
3. Szenarien (`01-minimal-claude`, `71-check-idempotency-all-providers`):
   Metrik = `sync.py`-Lauf in frischem Projektverzeichnis (nicht `run.sh`;
   dessen Dev-Profil addiert ~50 s Consistency-Scan, und 71 enthält dort
   einen zweiten Idempotenz-Lauf);
   n >= 5 nach verworfenem Warm-up, Modi verschachtelt, Median/p95/min-max.
   Module (`ac01_render_identity`, `context_budgets`, `opencode_v2_surface`):
   n = 3 mit `AGENT_META_FSYNC=0`; CPU und Wall getrennt berichten; der schlechteste Nachher-Lauf zählt.
   Die Auslegung von AC 11 (Wall vs. CPU) ist noch nicht bestätigt; der
   Bericht liefert nur die Tabelle, kein Urteil.
4. Nie parallel zu anderen pytest-/Messläufen (`pgrep -x pytest` vor dem Start,
   siehe „Parallel-Lauf-Vorprüfung"); Load-Average vor und nach dem
   Lauf notieren (Host-Last verzerrt Wall stärker als CPU).
5. Subprozess-Tests mit explizitem `env={...}` erben `AGENT_META_FSYNC=0`
   nicht; Modul-Verhältnisse fallen dort schwächer aus.

### CI und fsync

`orchestration-test.yml` (alle Jobs) und `validate.yml` (Job `scenarios`) setzen
`AGENT_META_FSYNC: "1"` (default-sicher; `tests/scenarios/run.sh` würde sonst
auf `0` defaulten). `orchestration-test.yml` misst im Step „Measure fsync latency"
(50 Calls, Job `test`, vier Legs) die Runner-Latenz (Job-Summary, kein Gate).

Messgrundlage: main-Run `46184274426` (SHA `5cc66d1d`), Median **0,18–0,28 ms**
über die vier `test`-Legs. Das liegt deutlich unter der ~5-ms-Regel, also bleibt
`1` für **alle** Testjobs — kein per-Job-Splitting auf Szenario 01 + `ac01`.
Nur ein Median >= ca. 5 ms würde die Variable auf Job-Ebene verschieben und `1`
allein im Job für Szenario 01 + `ac01` lassen.

### Folge-Issues (nicht Teil dieses Zyklus)

1. `.test_durations`: vollständige CI-Baseline ist eingecheckt (#1362);
   verbleibend ist die periodische Auffrischung per `refresh-durations` nach
   Suite-Änderungen (Doku oben).
2. Slow-Tier: Mechanik umgesetzt (`tests/slow_tier.py`, `--run-slow`, #1362);
   offen bleiben Multi-Provider-Szenarien (71, 107) in den Nightly und
   Messungen, die weitere Tests über die 60-s-Schwelle heben.
3. Parallele Szenario-Matrix, nur falls nötig.
4. `artifact_locations._iter_files`-Pruning: erledigt (#1362) — `os.walk`
   pruned `_SKIP_DIRS` während des Laufs; gemessen 38,4 s -> 0,35 s für den
   vollen Projekt-Walk (Median n=5, 272k Dateien in `.tmp/`). Der AST-Parse-Cache
   (`python_compat`, `temp_literals`) wurde gemessen und **nicht** gemerged
   (Netto-Regression, siehe Issue #1362).
5. `io.py` ist über dem 600-Zeilen-Limit: Cache nach `lib/yaml_cache.py`
   auslagern (Re-Export aus `io`).
6. Read-only-View für `load_provider_capabilities` statt Deep-Copy.

## Zentrale Timeouts

`tests/timeouts.py` bündelt die Subprozess-Timeouts (Hang-Guard, keine
Performance-Zusicherung):

| Konstante | Default | Override |
|-----------|---------|----------|
| `SYNC_TIMEOUT` | 180 s | `AGENT_META_SYNC_TIMEOUT` |
| `SYNC_VALIDATE_TIMEOUT` | 180 s (fällt auf `SYNC_TIMEOUT` zurück) | `AGENT_META_SYNC_VALIDATE_TIMEOUT` |
| `SCRIPT_TIMEOUT` | 60 s | `AGENT_META_SCRIPT_TIMEOUT` |
| `SLOW_TIMEOUT` | 900 s (langlaufende Helper-CLIs der `meta_optimizer`-Familie, Laufzeit > `SYNC_TIMEOUT`) | `AGENT_META_SLOW_TIMEOUT` |

`SYNC_VALIDATE_TIMEOUT=180` gilt für den repo-weiten `sync.py --validate`-Lauf.
Ein nicht-ganzzahliger, leerer oder nicht-positiver Env-Wert fällt auf den
Default zurück; der Import wirft nie. Neue Subprozess-Tests importieren die
Konstanten, statt eigene Timeouts zu setzen.

## CI-Job-Timeouts

Jeder CI-Job trägt `timeout-minutes` (AC2 von #945) — manuelle Prüfung, kein
automatisierter Test; nach jedem neuen Job erneut ausführen (erwartet 9 Zeilen):

```bash
python3 -c "import re,pathlib; [print(f'{p.name}: {b[0]} -> timeout-minutes: {b[1]}') for p in map(pathlib.Path,['.github/workflows/orchestration-test.yml','.github/workflows/validate.yml','.github/workflows/scorecard.yml']) for b in re.findall(r'(?m)^  ([a-z0-9_-]+):\n(?:    .*\n)*?    timeout-minutes: (\d+)',p.read_text().split('jobs:',1)[1])]"
```

Weitere Heavy-Module nutzen noch modul-lokale Obergrenzen; Vereinheitlichung
ist ein Follow-up.

## Szenario-Harness sharden

```bash
bash tests/scenarios/run.sh --list                                  # nur Namen ausgeben
SCENARIO_SHARD=2 SCENARIO_TOTAL=4 bash tests/scenarios/run.sh       # Shard 2 von 4
```

`SCENARIO_SHARD` und `SCENARIO_TOTAL` müssen zusammen gesetzt werden
(1-basiert, `SCENARIO_SHARD <= SCENARIO_TOTAL`). `--list` wendet dieselbe
Auswahl an, ohne ein Szenario zu syncen — damit ist Shard-Abdeckung ohne Lauf
prüfbar. Inhaltliche Abdeckung je Szenario: `tests/scenarios/registry.md`.

## CI-Jobs

| Workflow / Job | Was läuft | Parallelität |
|----------------|-----------|--------------|
| `orchestration-test.yml` → `changes` | Docs-only-PR-Filter (`run_tests`); ein manueller Dispatch schaltet die Suiten ab, damit nur `refresh-durations` läuft | – |
| `orchestration-test.yml` → `test` | Erst der Heavy-Fixture-Slice des Shards (5 / 4 / 8 explizit platzierte, setup-dominierte Dateien, 121 / 101 / 224 Tests), dann der Rest der Suite ohne die 36 explizit platzierten Dateien; Python 3.12 auf allen drei Shards, Python 3.9 nur auf Shard 1, Timeout 45 min. Der Rest wird per `--splitting-algorithm=least_duration` gegen `.test_durations` geschnitten, sobald die Datei existiert, sonst per Count-Split | `-n 2 --dist loadfile`, Rest zusätzlich `--splits 3` |
| `orchestration-test.yml` → `subprocess-shard` | 3.12: `SUBPROCESS_SHARD_1..3` (5 / 6 / 8 Module, 93 / 204 / 266 Tests) statisch. 3.9: derselbe Pool plus `TOML_BOUNDARY_MODULES` (26 Module), per `least_duration` gegen `.test_durations-3.9` geschnitten; ohne Baseline statische Gruppe + TOML-Satz (ehemals `compat-311`, u. a. `test_provider_matrix_sync.py`, `test_sync_validation_gate.py`) auf Shard 2. Timeout 45 min | `-n 0` |
| `orchestration-test.yml` → `refresh-durations` | Nur bei `workflow_dispatch`: `scope=full` (Default) fährt die komplette Suite auf 3.12 mit `--store-durations --clean-durations` nach `.test_durations`; `scope=subprocess-39` fährt den 26-Modul-Pool auf 3.9 nach `.test_durations-3.9`. Beide laden ein Artefakt hoch (kein Push, Workflow bleibt auf `contents: read`) | `-n 2 --dist loadfile` (full) / `-n 0` (Pool) |
| `validate.yml` → `changes` | Pfad-Filter `run_scenarios`: Scenarios werden für PRs übersprungen, die nur `docs/`, `tests/` (außer `tests/scenarios/`), `.github/` oder `*.md` anfassen | – |
| `validate.yml` → `scenarios` | `tests/scenarios/run.sh` in 4 Shards | kein pytest |
| `validate.yml` → `validate` | Sync-Output erzeugen, Drift-Gate, `--validate`, Frontmatter-Lint | kein pytest |

Damit sind die Endpunkte 3.9 und 3.12 abgedeckt: 3.12 vollständig (drei
Count-/Durations-Shards, Heavy-Slices und Subprozess-Gruppen), 3.9 vollständig
für die laufzeitkritischen Subprozess-Gruppen plus einen Test-Shard und die
TOML-Grenze. Python 3.11 hat keine eigene Job-Meile mehr: `tomllib` ab 3.11
wird durch 3.12 abgedeckt, `tomli` darunter durch 3.9.

`sync.py --validate` läuft bewusst in **beiden** Workflows: hier im
`test`-Job auf 3.9 und 3.12 (gemessen 12–38 s pro Aufruf, deckt das
Cross-Version-Delta ab), in `validate.yml` auf 3.11 zusammen mit Drift-Gate und
Frontmatter-Lint (gemessen 55 s für den kompletten Job). Keine der beiden
Kopien wird entfernt — die Zusatzkosten sind vernachlässigbar, der
Cross-Version-Nutzen ist real.
