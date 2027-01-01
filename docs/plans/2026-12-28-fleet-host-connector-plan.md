---
spec-id: SPEC-fleet-host-connector
pipeline_stages:
  implement: 1
---
# Fleet Host-Connector Implementation Plan

> Status: APPROVED (2027-01-01)
> Datum: 2027-01-01 · ersetzt den Stand vom 2026-12-28 (WP0 bis WP6)

## Gate

**Spec und Plan sind freigegeben (2027-01-01). Etappe 1A beginnt erst auf ausdrückliches Go des Nutzers.**

- E-1 bis E-14, N-1 bis N-7, D-1 bis D-4 sowie O-3 und O-4 sind entschieden (2027-01-01).
- Bei `python3 scripts/sync.py --validate-spec-plan` sind die Warnungen zur Datei `…-decisions.md` ein Fehlalarm.
- Vor Etappe 1A: Spec, ADR-0023, Entscheidungsstand, Audit, Live-Ansicht-Spec und dieser Plan sind als eigener Doku-PR in `main`, mit Zeilen in `docs/INDEX.md`.
- Schritt im selben Doku-PR: In `docs/plans/2026-12-28-hermes-plugin-hardening-demo-plan.md:6` den toten Verweis `fleet-host-connector-umsetzungsplan-v1.0.md` durch den Pfad dieses Plans ersetzen (Audit F-02).
- Index-Prüfung immer mit `python3 scripts/doc-index-check.py --index docs/INDEX.md`.

**Goal:** Stufe 1: Ein Dienst je Host verbindet die gelisteten Repos lesend mit dem Fleet-Server, mit einem Host-Credential, Admin-Endpunkten, Gruppierung nach Besitzer, Organisation und Server und lesender Diagnose (IC-1 bis IC-15, AC-01 bis AC-48).

**Architecture:** `FleetClient` bekommt `host_managed` und `instance_id`; Repo-Dateien werden nur über `fleet_repo_io.py` gelesen. Der Server bekommt `fleet_hosts.py` (Zugänge in `hosts.json`) und `fleet_admin.py` (Routen), alles additiv; gemeinsame Symbole ziehen nach `fleet_common.py`. Ein Supervisor meldet die Repo-Liste über `/v1/host/repos` und betreibt je freigegebenem Repo eine Client-Instanz. Das vorhandene Fleet-Image wird wiederverwendet.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest, Docker Compose.

**Spec:** docs/specs/2026-12-28-fleet-host-connector-spec.md

## Global Constraints

- Python 3.9, nur Stdlib und PyYAML. Neue Module unter 600 Zeilen. `fleet-server.py` und `fleet_client.py` wachsen nur um Verdrahtung.
- Nach jedem Merge ist der Server rückwärtskompatibel: bestehende `tests/test_fleet_*.py` bleiben ohne geänderte Assertions grün (Ausnahme: Aufzählungen der Kommandos und Routen).
- Ohne `host_managed` bleibt der Client bis auf die 401-Regel unverändert (AC-23).
- `fleet_client.py` wird unter Windows importiert: `fleet_repo_io.py` importiert kein `fcntl`, POSIX-Flags per `getattr`.
- Im Connector nie `load_config`/`load_fleet_settings` auf ein gelistetes Repo.
- Kein Klartext-Token in Dateien, Logs, Audit oder Testfixtures außer synthetischen `amf_`-Werten.
- Tests immer als `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest <Datei> -q`. Keine Worktrees.
- Code, Commits, Logzeilen englisch. Interne Doku deutsch. Symbole gelten vor Zeilennummern.
- Implementierungs-, Review- und Commit-Loops laufen über den `orchestrator`. Commits, Push und PR macht `git`.

## File Structure

| Datei | Zweck | Etappe |
|---|---|---|
| Create `scripts/lib/fleet_repo_io.py` | Lesen im Repo (IC-5) | 1A |
| Modify `scripts/lib/fleet_client.py` | `host_managed`, Zustände, Header, Status-Felder (IC-4) | 1A, 1F |
| Create `scripts/lib/fleet_common.py` | Aus `fleet-server.py` verschobene Fehlerklassen, Principal, Prüf- und Zeithelfer | 1B |
| Create `scripts/lib/fleet_admin.py` | Admin-Routen, Rate-Limit (IC-10) | 1B, 1C |
| Create `scripts/lib/fleet_hosts.py` | `hosts.json`, Host-Auth, Freigaben (IC-8, IC-9) | 1C |
| Modify `scripts/fleet-server.py` | Verdrahtung, Widerruf wirkt sofort, Zeilenfelder | 1B, 1C, 1D |
| Modify `scripts/lib/fleet_protocol.py` | Audit-Ereignisse, Status-Felder, Schema Host-Route, `get-diagnostics` | 1B, 1C, 1D, 1F |
| Modify `docs/ui/fleet-ui.html` | Gruppierung, Hosts-Bereich, Diagnose | 1D, 1F |
| Create `scripts/lib/fleet_connector.py`, `scripts/fleet-connector.py` | Dienst und CLI (IC-1 bis IC-3, IC-6) | 1E |
| Create `scripts/lib/fleet_diagnostics.py` | Diagnose (IC-12) | 1F |
| Create `tests/test_fleet_repo_io.py`, `test_fleet_client_host.py`, `test_fleet_admin.py`, `test_fleet_hosts.py`, `test_fleet_connector.py`, `test_fleet_diagnostics.py` | Tests | 1A–1F |
| Create `deploy/fleet/docker-compose.connector.yml` | Container (IC-7) | 1G |
| Modify `docker-compose.fleet.yml` | `cap_drop` für den Server | 1G |
| Modify `docs/specs/2026-10-23-fleet-server-spec.md` | Errata zur Basis-Spec | 1A, 1B, 1C |
| Create `docs/howto/fleet-connector.md`; Modify `docs/howto/fleet-server.md` | Betrieb, Migration | 1G |
| Modify `docs/api/fleet-api-reference.md` | neue Routen | je Server-Etappe |
| Modify `CHANGELOG.md` | `[Unreleased]` | 1A–1F |
| Create `docs/analysis/2027-01-01-fleet-host-connector-pilot.md` | Pilot und Messwerte | 1G |

**Bewusst weggelassen:** eigenes Image, Reload der Repo-Liste, Log-Puffer, CLI für Hosts (Admin-Endpunkte genügen), gebündelter Host-Poll (ein Poll je Repo reicht bis 256 Instanzen), Windows-Unterstützung.

## Etappen

Jede Etappe ist genau ein PR auf eigenem Feature-Branch, in dieser Reihenfolge.

| Etappe | Branch | Tasks | Hängt ab von | ACs | Grund für den Schnitt |
|---|---|---|---|---|---|
| 1A Client-Kern | `feat/fleet-client-host-managed` | 1–4 | Doku-PR | 05, 15, 23, 26, 28 (Client) | Sicherheitsgrenze im Bestandscode |
| 1B Admin live | `feat/fleet-admin-live` | 5–6 | 1A | 27, 32–35 | neue Angriffsfläche, eigenes Security-Review |
| 1C Host-Credential | `feat/fleet-host-credential` | 7–9 | 1B | 28–31, 32–35 (Host-Routen), 37, 38, 47, 48 | Authentisierung, eigenes Security-Review |
| 1D Gruppierung | `feat/fleet-grouping` | 10–11 | 1C | 39 | Protokollfelder und UI |
| 1E Dienst | `feat/fleet-connector` | 12–16 | 1A, 1C, 1D | 01–04, 06–14, 16–19, 22, 24, 25, 36, 40, 44–47 | nur neuer Code |
| 1F Diagnose | `feat/fleet-diagnostics` | 17–18 | 1E | 41–43 | einzeln zurücknehmbar |
| 1G Auslieferung | `feat/fleet-connector-container` | 19–21 | 1F | 20, 21, 40 | braucht echten Host |

**PR-Abnahme je Etappe:** die Verifikationen der Tasks und alle `tests/test_fleet_*.py` grün; `tests/test_fleet_client.py` ohne Diff; bei Server-Etappen API-Referenz nachgeführt. **Rollback:** Revert in umgekehrter Reihenfolge. Nach Revert von 1C bleibt `hosts.json` liegen und wird ignoriert (IC-13).

Dienst und Server einer Etappe sind einzeln harmlos: Vor 1E nutzt niemand die Host-Route; ohne Write-Token sind die Admin-Endpunkte aus.

### Vor Stufe 3 (nicht Teil von Stufe 1)

| Task | Branch | Wann |
|---|---|---|
| 22 F-16 Fehlerausgabe | `fix/fleet-sync-error-output` | Pflicht vor Stufe 3 |
| 23 F-17 `command_id` bei 504 | `fix/fleet-timeout-command-id` | Pflicht vor Stufe 3 |

### Spätere Stufen (nur Rahmen)

Vor jeder dieser Stufen ist die Spec zu ergänzen und neu freizugeben.

| Stufe | Ziel | Voraussetzungen | Ausstiegskriterien |
|---|---|---|---|
| 2 | Lesend unter Docker Desktop | Stufe 1 in Betrieb | Dateirechte und `flock` belegt |
| 3 | `validate` mit Schreibfreigabe | Task 22 und 23, Lockdatei in `sync.py`, repo-gebundene Handler, Schreib-Gate je Repo | beide Zustimmungen, Write-Token Pflicht, kein Testrepo-Sync, Akteur am Kommando-Audit, Härtungsvorschläge bewertet |
| 4 | `put-config`, `trigger-sync run`, `refresh-models` | Stufe 3, `git` im Image | Lock je Repo belegt |
| 5 | Rechte je Besitzer/Organisation | Stufe 1 | spezifiziert und getestet; Rechte stützen sich auf eine Admin-Zuordnung am Server, nie auf gemeldete `owner`/`org` |

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  A["1A: 1-4"] --> B["1B: 5-6"] --> C["1C: 7-9"] --> D["1D: 10-11"] --> E["1E: 12-16"] --> F["1F: 17-18"] --> G["1G: 19-21"]
  G --> T22["22 F-16"] --> T23["23 F-17"]
  T24["24 v15 superseded"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1 bis task-21 nacheinander | — | gemeinsame Dateien (`fleet-server.py`, `fleet_client.py`, `fleet_protocol.py`) | 1 |
| 2 | task-22, danach task-23 | — | beide ändern `fleet-server.py` | 1 |
| 3 | task-24 | — | anderer Branch | 1 |

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P1 | PR-1 (1A) | task-1, task-2, task-3, task-4 | PR-Abnahme (oben) |
| P2 | PR-2 (1B) | task-5, task-6 | PR-Abnahme, Security-Review |
| P3 | PR-3 (1C) | task-7, task-8, task-9 | PR-Abnahme, Security-Review |
| P4 | PR-4 (1D) | task-10, task-11 | PR-Abnahme, UI im Browser geprüft |
| P5 | PR-5 (1E) | task-12, task-13, task-14, task-15, task-16 | PR-Abnahme |
| P6 | PR-6 (1F) | task-17, task-18 | PR-Abnahme |
| P7 | PR-7 (1G) | task-19, task-20, task-21 | PR-Abnahme, Pilotbericht |
| P8, P9 | PR-8, PR-9 | task-22, task-23 | Verifikation des Tasks grün |
| P10 | Commit auf `docs/fleet-v15-design` | task-24 | Statuszeile belegt |

## Task-Übersicht

| # | Task | Agent | Größe | Phase | Depends on | Commit |
|---|---|---|---|---|---|---|
| 1 | Repo-Dateien ohne Links lesen | developer | M | P1 | — | `feat(fleet): read repo files without following links` |
| 2 | YAML mit Grenzen | developer | S | P1 | 1 | `feat(fleet): add bounded yaml reader for repo configs` |
| 3 | Client: State-Dir, Stopp, Zustände | senior-developer | M | P1 | 2 | `feat(fleet): add state dir, stop split and status to client` |
| 4 | Client: `host_managed` | senior-developer | L | P1 | 3 | `feat(fleet): add host-managed read-only client mode` |
| 5 | Widerruf wirkt sofort | senior-developer | S | P2 | 4 | `fix(fleet): stop commands and polls on revocation` |
| 6 | Admin-Endpunkte für Instanzen | senior-developer | L | P2 | 5 | `feat(fleet): add live admin endpoints for instance tokens` |
| 7 | Host-Speicher | senior-developer | M | P3 | 6 | `feat(fleet): add host credential store` |
| 8 | Host-Route und Host-Auth | senior-developer | L | P3 | 7 | `feat(fleet): authenticate hosts and bind their instances` |
| 9 | Admin-Endpunkte für Hosts | senior-developer | M | P3 | 8 | `feat(fleet): add host issue, approve and revoke endpoints` |
| 10 | Status- und Zeilenfelder | developer | S | P4 | 9 | `feat(fleet): report owner, org, host and repo` |
| 11 | UI: Gruppierung und Hosts | developer | M | P4 | 10 | `feat(fleet): group dashboard by owner, org and server` |
| 12 | Connector-Config und CLI | developer | M | P5 | 11 | `feat(fleet): add connector config loader and cli` |
| 13 | Aufsicht und Host-Kanal | senior-developer | L | P5 | 12 | `feat(fleet): supervise one client per approved repo` |
| 14 | Prüfungen je Repo und Remote-Labels | senior-developer | L | P5 | 13 | `feat(fleet): isolate per-repo failures in connector` |
| 15 | Kommando `health` | developer | S | P5 | 14 | `feat(fleet): add connector health check` |
| 16 | Nachweise | tester | M | P5 | 15 | `test(fleet): prove connector stays read-only` |
| 17 | Diagnose-Kommando | senior-developer | M | P6 | 16 | `feat(fleet): add read-only diagnostics command` |
| 18 | Diagnose in der UI | developer | S | P6 | 17 | `feat(fleet): show diagnostics in dashboard` |
| 19 | Compose und Image-Layout | developer | S | P7 | 18 | `feat(fleet): add hardened connector compose file` |
| 20 | Howto und Index | documenter | S | P7 | 19 | `docs(fleet): add host connector howto` |
| 21 | Pilot und Messwerte | tester | M | P7 | 20 | `docs(fleet): record connector pilot results` |
| 22 | F-16 Fehlerausgabe | developer | S | P8 | 21 | `fix(fleet): keep sync output in failed write acks` |
| 23 | F-17 `command_id` bei 504 | developer | S | P9 | 22 | `fix(fleet): return command id with command timeout` |
| 24 | v15 als ersetzt kennzeichnen | documenter | S | P10 | Doku-PR | `docs(fleet): mark v15 draft as superseded` |

Für alle Tasks: `Parallel with: —`, `Conflicts with: —`, `Review-Findings: —`.

## Etappe 1A

### Task 1: Repo-Dateien ohne Links lesen

**Agent:** developer
**Files:**
- Create: `scripts/lib/fleet_repo_io.py` — IC-5
- Create: `tests/test_fleet_repo_io.py`
**Interfaces:** IC-5. **Produces:** `RepoFile(data, mtime)`, `read_repo_file(root, relative, *, tail_bytes=None)`. **Consumes:** Öffnungsmuster von `fleet_protocol.read_secret_file`.
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_repo_io.py -q` → grün

- [ ] Step 1: Test schreiben.

```python
def test_read_repo_file_rejects_links_special_files_and_oversize(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    secret = tmp_path / "secret"
    secret.write_text("s", encoding="utf-8")
    (repo / "sym").symlink_to(secret)
    os.link(secret, repo / "hard")
    os.mkfifo(repo / "fifo")
    (repo / "dir").mkdir()
    (repo / "linkdir").symlink_to(tmp_path)
    (repo / "big").write_bytes(b"x" * (fleet_repo_io.MAX_REPO_FILE_BYTES + 1))
    for name in ("sym", "hard", "fifo", "dir", "linkdir/secret", "big", "missing"):
        assert fleet_repo_io.read_repo_file(repo, name) is None, name
    assert fleet_repo_io.read_repo_file(Path("/dev"), "null") is None
    assert fleet_repo_io.read_repo_file(repo, "big", tail_bytes=4).data == b"xxxx"
    assert fleet_repo_io.read_repo_file(repo, "big", tail_bytes=0).data == b""
```

- [ ] Step 2: Erwartet `ModuleNotFoundError`.
- [ ] Step 3: Implementieren. `relative` kommt nur aus Konstanten im Code.

```python
MAX_REPO_FILE_BYTES = 1 << 20
_DIR = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_FILE = os.O_RDONLY | _NOFOLLOW | getattr(os, "O_NONBLOCK", 0)

def read_repo_file(root, relative, *, tail_bytes=None):
    *parents, leaf = relative.split("/")
    fds = []
    try:
        fds.append(os.open(os.fspath(root), _DIR))
        for part in parents:
            fds.append(os.open(part, _DIR | _NOFOLLOW, dir_fd=fds[-1]))
        fds.append(os.open(leaf, _FILE, dir_fd=fds[-1]))
        info = os.fstat(fds[-1])
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            return _reject(root, relative, "not a plain file")
        if tail_bytes is None:
            want = MAX_REPO_FILE_BYTES + 1
        else:
            want = tail_bytes
            os.lseek(fds[-1], max(0, info.st_size - tail_bytes), os.SEEK_SET)
        data = bytearray()
        while len(data) < want:
            chunk = os.read(fds[-1], min(65536, want - len(data)))
            if not chunk:
                break
            data += chunk
        if tail_bytes is None and len(data) > MAX_REPO_FILE_BYTES:
            return _reject(root, relative, "too large")
        return RepoFile(bytes(data), info.st_mtime)
    except FileNotFoundError:
        return None
    except OSError as exc:
        return _reject(root, relative, type(exc).__name__)
    finally:
        for fd in reversed(fds):
            os.close(fd)
```

`_reject` schreibt je Pfad einmal `fleet: <pfad> ignored (<grund>)` nach stderr und gibt `None` zurück.

- [ ] Step 4: Test grün.
- [ ] Step 5: Commit.

### Task 2: YAML mit Grenzen

**Agent:** developer
**Files:**
- Modify: `scripts/lib/fleet_repo_io.py` — `read_repo_yaml`
- Modify: `tests/test_fleet_repo_io.py`
**Interfaces:** IC-5. **Produces:** `read_repo_yaml(data: bytes) -> Mapping | None`. **Consumes:** PyYAML-Ereignisse.
**Depends on:** task-1
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_repo_io.py -q` → grün

- [ ] Step 1: Test schreiben.

```python
@pytest.mark.parametrize("doc", [
    "a: &x [1]\nb: *x\n", "a: &x {k: 1}\nb: {<<: *x}\n",
    "a: " + "[" * 10000 + "]" * 10000, "a: [" + "1," * 20001 + "]",
    "- list\n", "a: [", "d: 2020-13-45\n",
    "a: 1" + ":1" * 3000, "a: !!int '1" + ":1" * 3000 + "'",
])
def test_read_repo_yaml_rejects(doc):
    assert fleet_repo_io.read_repo_yaml(doc.encode()) is None

def test_read_repo_yaml_accepts_plain_mapping():
    assert fleet_repo_io.read_repo_yaml(b"project: {name: a}\nx: null\n") == {
        "project": {"name": "a"}, "x": None}
    assert fleet_repo_io.read_repo_yaml(b"a: '" + b"x" * 5000 + b"'") == {"a": "x" * 5000}
```

- [ ] Step 2: Erwartet `AttributeError`.
- [ ] Step 3: Implementieren.

```python
MAX_YAML_DEPTH, MAX_YAML_NODES, MAX_TYPED_SCALAR = 32, 20_000, 4096

def read_repo_yaml(data):
    text = data.decode("utf-8", "replace")
    depth = nodes = 0
    try:
        for event in yaml.parse(text, Loader=yaml.SafeLoader):
            if isinstance(event, yaml.AliasEvent):
                return None
            if isinstance(event, (yaml.MappingStartEvent, yaml.SequenceStartEvent)):
                depth += 1
                nodes += 1
            elif isinstance(event, (yaml.MappingEndEvent, yaml.SequenceEndEvent)):
                depth -= 1
            elif isinstance(event, yaml.ScalarEvent):
                nodes += 1
                # "1:1:1..." becomes an int in quadratic time; untagged quoted/block text stays str
                if len(event.value) > MAX_TYPED_SCALAR and (event.tag or not event.style):
                    return None
            if depth > MAX_YAML_DEPTH or nodes > MAX_YAML_NODES:
                return None
        value = yaml.safe_load(text)
    except Exception:  # parser errors, RecursionError, bad scalar values
        return None
    return value if isinstance(value, Mapping) else None
```

- [ ] Step 4: Test grün.
- [ ] Step 5: Commit.

### Task 3: Client: State-Dir, Stopp, Zustände

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/fleet_client.py` — `FleetClient.__init__`, `start`, Loops, `_call`, `_write_state`, `_revoked_since`
- Create: `tests/test_fleet_client_host.py`
**Interfaces:** IC-4. **Produces:** `state_dir`, `wait_interval`, `request_stop()`, `join(deadline)`, `connection_status()` (Zustand und `last_ok`). **Consumes:** —
**Depends on:** task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_client_host.py tests/test_fleet_client.py tests/test_fleet_write.py tests/test_fleet_write_gate.py -q` → grün

- [ ] Step 1: Tests: `test_state_dir_holds_state_and_audit` (403 `instance_revoked`, Datei im State-Dir, kein `.meta-viz` im Repo), `test_request_stop_then_join`, `test_connection_status` (200 → `connected`/`last_ok`, 500 → `retrying`, ohne Token `inert`, 401 `paused`, 403 `revoked`; nach 401 ein von außen gesetztes `connected` → nächster `_check_pause` setzt wieder `paused`). Helfer aus `test_fleet_client` importieren.
- [ ] Step 2: Erwartet `TypeError` für `state_dir`.
- [ ] Step 3: Implementieren.

```python
self.state_dir = Path(state_dir) if state_dir is not None else self.root / ".meta-viz"
self._state, self._last_ok = "starting", None

def request_stop(self) -> None:
    self._stop.set()

def join(self, deadline: float) -> bool:
    with self._lock:
        threads = list(self._threads)
    for thread in threads:
        if thread is not threading.current_thread():
            thread.join(max(0.0, deadline - time.monotonic()))
    return not any(thread.is_alive() for thread in threads)

def connection_status(self) -> dict[str, str | None]:
    return {"state": self._state, "last_ok": self._last_ok}

def _set_state(self, state: str) -> None:
    with self._lock:  # both loops write; "revoked" must not be overwritten
        if self._state != "revoked":
            self._state = state
```

`mkdir`, Temp-Aufräumen, Audit, `_write_state` und `_revoked_since` nutzen `state_dir`. `revoked` und `paused` setzt `_call`, die übrigen Zustände nur der Heartbeat-Loop. Beide Loops nutzen `wait_interval`, falls gesetzt. `stop()` bleibt. `_check_pause` ruft vor jedem `_Halt("paused")` erneut `_set_state("paused")` (IC-4): Der andere Thread kann den Zustand inzwischen überschrieben haben.

- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

### Task 4: Client: `host_managed`

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/fleet_client.py` — Konstruktor, `_request`, Status, Lesekommandos, Token, `_call`/`_pause`/`_check_pause`
- Modify: `tests/test_fleet_client_host.py`
- Modify: `docs/specs/2026-10-23-fleet-server-spec.md` — Errata zu IC-4: die 401-Pause beschreibt die Basis-Spec ohne Wiederholung; nur dieser Abschnitt
- Modify: `CHANGELOG.md`
**Interfaces:** IC-4, IC-5. **Produces:** `host_managed`, `instance_id`, `status_extra`, `host_request(body) -> HostReply(status, code, data)`, 401-Regel, `REVOKED_CODES` mit `host_revoked`, `token_state()` mit `token_unreadable`. **Consumes:** Task 1–3.
**Depends on:** task-3
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_client_host.py tests/test_fleet_client.py -q` → grün

- [ ] Step 1: Tests für AC-05, AC-15, AC-26 auf Client-Ebene; Header `X-Fleet-Instance` nur mit `instance_id`; `host_request` sendet an `/v1/host/repos`; kein `/v1/deregister` bei Runtime-Disable; Token-Modus 0000 → `inert`. `host_request` setzt Zustand und `last_ok` je Fall aus IC-4, liefert `status`/`code` (404 `unknown_route`, 403 `host_revoked`) und stoppt nichts. Der Fake-Server aus `test_fleet_client` bedient nur eine Verbindung nach der anderen (`tests/test_fleet_client.py:164-177`); ein gehaltener Request blockiert dort alle weiteren. `test_fleet_client_host.py` bekommt deshalb einen eigenen `ThreadingHTTPServer` (Stdlib), dessen ersten Request ein `threading.Event` mit Frist anhält. Extremwerte (IC-4): `build_status` eines `host_managed`-Clients mit den `sync-status.json`-Fällen aus AC-24 liefert einen gültigen Status. Audit: `host_request` mit fehlender Token-Datei und noch nicht vorhandenem `state_dir` → Verzeichnis 0700 und Audit-Zeile darin. `test_ac28_rotation_overlap`: drei Clients an einer Token-Datei, Fake-Server hält den ersten Request, Datei wird ersetzt, zweiter Client nutzt das neue Token, erster bekommt 401 → sofortige Wiederholung mit 2xx, kein `paused`. Zusätzlich: Datei während des Requests ersetzt, neues Token ebenfalls ungültig → genau zwei Requests, dann `paused`; unveränderte Datei → genau einer.
- [ ] Step 2: Erwartet `TypeError` für `host_managed`.
- [ ] Step 3: Implementieren.

```python
if host_managed and state_dir is None:
    raise ValueError("host_managed requires state_dir")
if host_managed and write_handlers is not None:
    raise ValueError("host_managed clients are read-only")
if host_managed:  # the host client is never started, so start() cannot create it
    Path(state_dir).mkdir(parents=True, exist_ok=True, mode=0o700)

def _repo_config(self) -> Mapping[str, Any] | None:
    if not self.host_managed:
        return _config(self.root)
    found = fleet_repo_io.read_repo_file(self.root, "/".join(CONFIG_RELATIVE_PATH))
    return None if found is None else fleet_repo_io.read_repo_yaml(found.data)
```

401-Regel (IC-4, alle Clients):

```python
# in _call
sent = self._token_mtime()          # before _request reads the token
status, data = ...
if status == 401:
    if retry and self._token_mtime() != sent:
        return self._call(method, path, body, retry=False)
    self._pause(sent)
    raise _Halt("paused")
```

`_pause(sent)` merkt `sent` (`None` → `0.0`) statt der mtime zum Antwortzeitpunkt; `_check_pause` hält, solange die mtime `None` oder gleich der gemerkten ist.

Errata-Schritt (vor dem PR-Merge): Basis-Spec IC-4 um die Wiederholung bei geänderter Token-Datei ergänzen, weil dort nur die Pause ohne Wiederholung steht. Kein anderer Abschnitt der Basis-Spec wird geändert.

| Stelle | Verhalten (nur `host_managed`) |
|---|---|
| `_heartbeat_loop` | kein `_fleet_enabled`-Deregister |
| `build_status` | `_repo_config()`, Strings, `allow_remote_write: False`, kein `model_catalog`, `status_extra` angehängt |
| `read_last_sync`, `tail_log`, `_version` | Parameter `contained=True`, Lesen über `read_repo_file` |
| Extremwerte (IC-4) | mit `contained=True` zählt jede Exception beim Parsen und Umwandeln als nicht vorhanden (`RecursionError`, `OverflowError`); `exit_code` außerhalb 32 Bit → `null`; Strings im Status über `s.encode("utf-8", "replace").decode()`; andere Antworten wie das `get-config`-Ergebnis deckt `_reply` am Server (Task 8) |
| `_handle_get_config` | einmal lesen, `sha256` und Parse aus denselben Bytes |
| `_token`, `token_state` | `OSError` → `inert` / `token_unreadable` |

- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

## Etappe 1B

### Task 5: Widerruf wirkt sofort

**Agent:** senior-developer
**Files:**
- Modify: `scripts/fleet-server.py` — `FleetHandler._command`, `FleetHandler._v1` (`/v1/deregister`), `CommandBroker`, `FleetHTTPServer`
- Create: `tests/test_fleet_admin.py`
**Interfaces:** IC-10. **Produces:** `CommandBroker.drop(instance_id)`, `FleetHTTPServer.abort_poll(instance_id)`, `Registry.revoke(instance_id, by, detail="")`, `FleetHTTPServer.revoke_instance(instance_id, by, detail="")`, 403 `instance_revoked` für Kommandos. **Consumes:** `Registry.revoke`, `PollTicket.abort`, `CommandBroker.wake`.
**Depends on:** task-4
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_admin.py tests/test_fleet_server.py tests/test_fleet_write_server.py -q` → grün

- [ ] Step 1: `test_ac27_live_revoke`, Widerruf über `server.revoke_instance` im laufenden Server, zwei Fälle: (a) offener Poll ohne Kommando → 204 innerhalb 2 s; (b) `queued`-Kommando ohne offenen Poll → Queue leer, Kommando `expired`. Danach je: nächster Request 403, neues Kommando 403. Zusätzlich: `delivered`-Kommando → `expired`; Speicherfehler beim Widerruf → `drop` und `abort_poll` wirken trotzdem. Dritter Fall: Widerruf über `/v1/deregister`, danach Lesekommando bei noch nicht `offline` → 403. Vierter Fall (Wettlauf, ohne Threads): nach `drop` wirft `broker.enqueue` `instance_revoked`, und `broker.next_for` liefert für die ID sofort `[]`. `detail` steht in der `revoke`-Audit-Zeile.
- [ ] Step 2: Erwartet `AttributeError` für `revoke_instance`; nach `/v1/deregister` wird das Lesekommando noch eingereiht.
- [ ] Step 3: `drop` leert die Queue, setzt `queued`- und `delivered`-Kommandos der Instanz auf `expired` (`updated_at`, `_finished`) und weckt den Broker; `accepted` bleibt. `drop` merkt die ID außerdem in einem Set: `enqueue` wirft dafür `RegistryError("instance_revoked")`, `next_for` liefert `[]` (IC-10; schließt den Wettlauf zwischen Prüfung und Enqueue). `abort_poll` setzt `ticket.abort` und weckt den Broker. `_command` prüft `row["state"] == "revoked"` nur im Lesezweig. Schreibkommandos lehnt schon `check_write_gates` ab (`scripts/fleet-server.py:1781-1789`); eine frühere Prüfung ließe die Audit-Zeile `write_gate_denied` aus, die `tests/test_fleet_write_server.py` (`test_write_gate_denied_put_config_revoked`) erwartet. `/v1/deregister` ruft `revoke_instance` statt `registry.revoke`:

```python
def revoke_instance(self, instance_id: str, by: str, detail: str = "") -> None:
    known = True
    try:
        self.registry.revoke(instance_id, by, detail)
    except RegistryError as exc:
        known = exc.code != "unknown_instance"  # never remember made-up ids
        raise
    finally:  # a failed save still revokes in memory
        if known:
            self.broker.drop(instance_id)
            self.abort_poll(instance_id)
```

- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

### Task 6: Admin-Endpunkte für Instanzen

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/fleet_common.py` — `RegistryError`, `_HttpError`, `_Principal` (mit Subject-Hash, Default leer), `reject_cross_origin`, `write_token_matches`, `_iso_from_epoch`, `_parse_iso`; importiert nur die Stdlib
- Create: `scripts/lib/fleet_admin.py` — Routen, Schutz, Rate-Limit
- Modify: `scripts/fleet-server.py` — Symbole aus `fleet_common` unter gleichem Namen importieren (Definitionen entfallen), `_api` delegiert, `ERROR_STATUS`, `_api_principal` füllt den Subject-Hash, `Registry.issue/rotate/revoke` (Akteur, Audit nach Speichern, Speicherfehler)
- Modify: `scripts/lib/fleet_protocol.py` — `AUDIT_EVENTS`
- Modify: `docs/specs/2026-10-23-fleet-server-spec.md` — Errata: Live-Ausstellung ist kein Nicht-Ziel mehr (IC-8, R-11)
- Modify: `tests/test_fleet_admin.py`, `docs/api/fleet-api-reference.md`, `CHANGELOG.md`
**Interfaces:** IC-10. **Produces:** `POST /api/instances`, `/rotate`, `/revoke`; Eingabegrenzen; Fehlercodes `admin_disabled` (403), `rate_limited` (429), `unsupported_media_type` (415), `storage_error` (500). **Consumes:** `Registry.issue/rotate`, `fleet_common`, `FleetHTTPServer.revoke_instance` (Task 5).
**Depends on:** task-5
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_admin.py tests/test_fleet_server.py tests/test_fleet_oidc.py tests/test_fleet_write_server.py -q` → grün

- [ ] Step 1: Zuerst die Symbole nach `fleet_common.py` verschieben, ohne Verhaltensänderung; `tests/test_fleet_*.py` bleiben grün. `fleet_admin` und später `fleet_hosts` importieren sie von dort, nie aus `fleet-server.py` (zweite Klassen finge `_dispatch` nicht: 500 statt 403/409). Dann Tests: `test_ac27_live_revoke` zusätzlich über die Admin-Route (sie ruft `revoke_instance`), `test_ac32_admin_auth`, `test_ac33_one_time_secret`, `test_ac34_rate_limit`, `test_ac35_admin_audit` für die Instanz-Routen, plus Schreibfehler → 500 ohne Token und ohne Eintrag; Schreibfehler beim Widerruf → 500 `storage_error`, Widerruf wirkt, Wiederholung speichert; Akteur im Audit und bei OIDC der Subject-Hash im `detail`, auch beim Widerruf; Status je Code nach der Tabelle in IC-10 (`name_conflict`, `registry_full` 409 in `ERROR_STATUS`); Grenzen für `enroll_hours`/`grace_hours`.
- [ ] Step 2: Erwartet 404 `unknown_route`.
- [ ] Step 3: Gate-Reihenfolge: Origin (vorhanden) → Principal Level 3 → `admin_disabled` → Rate-Limit zählen (429, außer `revoke`) → Write-Token → Content-Type → Aktion. Persistieren vor der Antwort, bei Fehler zurücknehmen, außer beim Widerruf.
- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

## Etappe 1C

### Task 7: Host-Speicher

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/fleet_hosts.py` — `HostStore`
- Modify: `scripts/fleet-server.py` — `Registry`: Host-Instanzen anlegen, `rotate` lehnt sie ab, 256er-Grenze ohne `revoked`/`expired` (N-4), Widerruf setzt den letzten Statusbericht (`status`) auf `null` (`state: revoked` und Token-Hash bleiben, 403), Obergrenze 1024 Einträge mit Löschen der ältesten widerrufenen oder abgelaufenen Einträge (Host-Einträge: 256, in `HostStore`, IC-8, O-4), `cmd_list` strikt lesend
- Modify: `scripts/lib/fleet_protocol.py` — `fleet-instances-v1` `maxItems` von 256 auf 1024
- Modify: `docs/api/fleet-api-reference.md` — `maxItems` und Zählregel
- Modify: `docs/specs/2026-10-23-fleet-server-spec.md` — Errata: Zählweise der 256er-Grenze (IC-8, N-4), Schema `fleet-instances-v1` `maxItems` 1024, zusätzliche Status-Felder ohne `fleet-status-v2` (O-F5)
- Create: `tests/test_fleet_hosts.py`
**Interfaces:** IC-8. **Produces:** `HostStore.issue/authenticate/rotate/revoke/report/approve/revoke_repos`, `Registry.add_host_instance(host_id, repo_key, name)`. Alle ändernden Methoden nehmen Akteur und `detail` entgegen (IC-10); `revoke` und `revoke_repos` nehmen `revoke_instance` (Default `Registry.revoke`) und widerrufen auch nach einem Speicherfehler alle betroffenen Instanzen, dann erst der Fehler. **Consumes:** `hash_token`, `new_token`, `create_private_file`, `fleet_common` (`RegistryError`, `_iso_from_epoch`, `_parse_iso`), Registry-Lock.
**Depends on:** task-6
**Parallel with:** —
**Conflicts with:** —
**Phase:** P3
**PR:** PR-3
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_hosts.py -q -k "ac28 or ac30 or ac31 or ac35 or ac47 or ac48"` → grün

- [ ] Step 1: Nur Speicher-Ebene (`test_ac28_store`, `test_ac30_store`, `test_ac31_store`; HTTP-Teile in Task 8 und 9): Lebenszyklus, Freigabe, Obergrenzen (64 Repos je Host: gezählt werden nicht widerrufene Einträge), widerrufene Einträge zählen nicht, Grenze 1024 Einträge mit Löschen der ältesten widerrufenen oder abgelaufenen Einträge, Widerruf setzt den letzten Statusbericht (`status: null`; `state: revoked` und Token-Hash bleiben, 403), Neustart, Absturz zwischen beiden Dateien, Speicherfehler beim Widerruf, widerrufen → neu freigeben → Server-Neustart → neue Instanz bleibt `active`, `last_seen` höchstens alle 60 s, Bestandscode ohne `hosts.json`, `list` neben laufendem Server ändert keine Datei, `list` ohne State-Verzeichnis legt keines an, `list` auf ein State-Verzeichnis mit Group-Bits → Exit 2; `approved` ohne jede Instanz → nach dem Laden `pending`; wechselnde Namen erzeugen in 60 s eine Zeile `host_repo_pending`. Dazu `test_ac47_repo_limit` (nur der neue Name `rejected`/`repo_limit` und nicht gespeichert; nach Widerruf des alten `pending`; `approve` eines widerrufenen bei 64 → `repo_limit`) und `test_ac48_expired_hosts` (abgelaufene Hosts zählen nicht und geben den Namen frei, `rotate` → `enroll_expired`; bei 256 Einträgen Löschen der ältesten `revoked`/`expired`, vorher Instanzen widerrufen und gespeichert; Speicherfehler → nichts gelöscht, kein Token; Audit `host_delete`).
- [ ] Step 2: Erwartet Import-Fehler.
- [ ] Step 3: `HostStore` teilt das Lock der Registry; Schreiben atomar wie `Registry._write_atomic`; Reihenfolge bei Freigabe: Registry, dann `hosts.json`, bei Widerruf umgekehrt; beim Laden abgleichen je (`host_id`, `repo_key`): Gibt es eine nicht widerrufene Instanz, zählt nur sie, ältere widerrufene bleiben unbeachtet. Steht `hosts.json` auf `revoked` (Host oder Repo), wird diese Instanz widerrufen, sonst wird der Eintrag `approved`. Gibt es nur widerrufene Instanzen, wird ein `approved`-Eintrag `revoked`; `pending` bleibt. Gibt es keine Instanz, wird `approved` zu `pending` (IC-10). `Registry(read_only=True)` für `list`: kein Aufräumen, Speichern, Audit, Abgleich und kein Anlegen des Verzeichnisses; ein vorhandenes mit Group-/Other-Bits wird weiter abgelehnt (`SecurityRefusal`, wie `ensure_state_dir`).
- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

### Task 8: Host-Route und Host-Auth

**Agent:** senior-developer
**Files:**
- Modify: `scripts/fleet-server.py` — `_v1`, `_instance`, `_row_locked` (`name_mismatch`), `Registry.enroll` (kein Namensvergleich für Host-Instanzen; Audit nur beim ersten Enroll), `ERROR_STATUS` um `instance_not_bound`, `host_revoked` (403) und `host_managed_instance` (409), `FleetHandler._reply` kodiert mit `.encode("utf-8", "replace")` (IC-4)
- Modify: `scripts/lib/fleet_hosts.py` — Session-Konflikt
- Modify: `scripts/lib/fleet_protocol.py` — Schema `fleet-host-repos-v1`
- Modify: `tests/test_fleet_hosts.py`, `tests/test_fleet_server.py`, `docs/api/fleet-api-reference.md`
**Interfaces:** IC-9, IC-11. **Produces:** `POST /v1/host/repos`, Header `X-Fleet-Instance`, Codes `instance_not_bound`, `host_revoked`. **Consumes:** Task 7, `auth_ok`.
**Depends on:** task-7
**Parallel with:** —
**Conflicts with:** —
**Phase:** P3
**PR:** PR-3
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_hosts.py tests/test_fleet_server.py -q -k "ac28 or ac29 or ac31 or ac35 or ac37 or ac38 or ac47 or server"` → grün

- [ ] Step 1: `test_ac29_binding`, `test_ac37_identity` (auch: Enroll ohne `name_mismatch` im Audit), `test_ac38_host_conflict` (`conflict_at` und `past_sessions` bleiben bis zur Ungültigkeit des alten Tokens, dann gelöscht), HTTP-Teile `test_ac28_http` (`enroll_expired`, `host_revoked`) und `test_ac31_http` (Host-Token ohne `hosts.json` → 401); doppelte Namen und 65 Einträge → 400; HTTP-Teil `test_ac47_repo_limit` (200, Antwort-`state` `rejected` mit `code: repo_limit`, ohne `instance_id`); 403 für `instance_not_bound` und `host_revoked` (nicht 400); `/v1/deregister` mit Host-Token → 409; `test_ac35_host_audit_bounds`: wiederholtes Enroll und A/B/A-Sessions erzeugen keine weiteren Audit-Zeilen (AC-35). In `tests/test_fleet_server.py` `test_reply_lone_surrogate`: `get-config`-Ergebnis mit einzelnem Surrogate → `GET /api/commands/<id>` antwortet 200.
- [ ] Step 2: Erwartet 404.
- [ ] Step 3: Host-Pfad nur bei Header oder Host-Route; sonst unverändert. Eine Antwort für unbekannte und fremde Instanz. `/v1/deregister` für Hosts ablehnen.
- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

### Task 9: Admin-Endpunkte für Hosts

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/fleet_admin.py` — Host-Routen
- Modify: `scripts/fleet-server.py` — `ERROR_STATUS` um `unknown_host` (404) ergänzen (übrige Codes: Task 6 und 8)
- Modify: `tests/test_fleet_admin.py`, `tests/test_fleet_hosts.py`, `docs/api/fleet-api-reference.md`, `CHANGELOG.md`
**Interfaces:** IC-10. **Produces:** `GET/POST /api/hosts…`. **Consumes:** Task 5–8.
**Depends on:** task-8
**Parallel with:** —
**Conflicts with:** —
**Phase:** P3
**PR:** PR-3
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_admin.py tests/test_fleet_hosts.py -q` → grün

- [ ] Step 1: AC-32 bis AC-35 auf die Host-Routen erweitern; Sammelfreigabe (`test_ac30_http`); HTTP-Teil von `test_ac48_expired_hosts` (Ausstellen über `POST /api/hosts`; gelöschter Host fehlt in `GET /api/hosts`, sein Token → 401; `host: null` prüft Task 10); Host-Widerruf bricht alle Polls ab; Namensmuster bei `POST /api/hosts`; `test_host_instance_via_instance_routes`: `POST /api/instances/<id>/rotate` auf eine Host-Instanz → 409 `host_managed_instance`; `POST /api/instances/<id>/revoke` wirkt wie `repos/revoke` in beiden Dateien.
- [ ] Step 2: Erwartet 404.
- [ ] Step 3: Routen in `fleet_admin.py`, gleiche Gates; jeder Widerruf (`hosts/<id>/revoke`, `repos/revoke`, `instances/<id>/revoke` auf eine Host-Instanz) übergibt `server.revoke_instance` an `HostStore`.
- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

## Etappe 1D

### Task 10: Status- und Zeilenfelder

**Agent:** developer
**Files:**
- Modify: `scripts/lib/fleet_protocol.py` — `owner`, `org`, `host`, `repo` in `fleet-status-v1`
- Modify: `scripts/fleet-server.py` — `_row_locked`: `host`, `repo`
- Modify: `tests/test_fleet_hosts.py`, `docs/api/fleet-api-reference.md`
**Interfaces:** IC-11. **Produces:** additive Felder. **Consumes:** `HostStore`.
**Depends on:** task-9
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-4
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_hosts.py tests/test_fleet_protocol.py tests/test_fleet_server.py -q` → grün

- [ ] Step 1: `test_ac39_grouping` (API-Teil), Längen- und Typfehler, Status ohne Felder gültig, Zeile einer Instanz mit gelöschtem Host → `host: null` (AC-48).
- [ ] Step 2: Erwartet `KeyError: 'host'`.
- [ ] Step 3: Felder ergänzen.
- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

### Task 11: UI: Gruppierung und Hosts

**Agent:** developer
**Files:**
- Modify: `docs/ui/fleet-ui.html` — `renderTable` gruppiert, Bereich Hosts
- Modify: `tests/test_ui_1592_fleet_dashboard.py` — UI-Prüfungen, Gruppierfunktion mit `node` ausführen; `CHANGELOG.md`
**Interfaces:** IC-10, IC-11. **Produces:** Gruppen Besitzer → Organisation (nur mit `org`) → Server; Ausstellen, Freigeben, Widerrufen. **Consumes:** Task 9, 10; vorhandene `apiRequest`, Write-Token-Feld.
**Depends on:** task-10
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-4
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_ui_1592_fleet_dashboard.py -q` → grün, dazu manueller Durchlauf im Browser

- [ ] Step 1: Tests: Die Gruppierung ist eine reine Funktion `groupInstances(rows)` ohne DOM; der Test schneidet sie aus der Seite und führt sie mit `node` aus (Muster `tests/test_local_model_routing_admin_ui.py`, `NODE`). Fälle: Gruppierschlüssel; `org` leer → keine Ebene (Besitzer → Server → Repo); `owner` leer → „ohne Angabe“; gemischte Repos mit und ohne `org` unter einem Besitzer. Als Quelltextprüfung: keine `innerHTML`-Zuweisung, Token nicht in Storage, nach 403 `insufficient_role` kein erneutes `GET /api/hosts` bis zum neuen Token (IC-11). Ein ohne `node` übersprungener Lauf zählt nicht als Nachweis.
- [ ] Step 2: Erwartet rot.
- [ ] Step 3: Implementieren; Token-Einmalanzeige beim Verlassen leeren; Widerruf mit Bestätigungsdialog nach vorhandenem Muster.
- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

## Etappe 1E

### Task 12: Connector-Config und CLI

**Agent:** developer
**Files:**
- Create: `scripts/lib/fleet_connector.py` — Config-Teil
- Create: `scripts/fleet-connector.py` — CLI
- Create: `tests/test_fleet_connector.py`
**Interfaces:** IC-1, IC-2. **Produces:** `RepoEntry(name, root, owner, org)` (`owner`/`org` nur aus der Config: Repo-Wert vor Host-Vorgabe, sonst `None`; setzt der Eintrag `owner`, gilt für `org` nur der Eintrags-Wert, nie `host.org` (N-7, IC-15 Regel 1); den Remote ergänzt Task 14), `ConnectorConfig(url, host, port, use_tls, fingerprints, heartbeat_interval, host_name, token_file, repos)`, `load_connector_config(path)`, `main(argv)`, `_NAME_RE` (Namensmuster aus IC-2, von Task 14 genutzt). **Consumes:** `fleet_client._parse_url/_parse_fingerprints/_parse_interval`.
**Depends on:** task-11
**Parallel with:** —
**Conflicts with:** —
**Phase:** P5
**PR:** PR-5
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_connector.py -q -k ac01` → grün

- [ ] Step 1: `test_ac01_config_validation`, ein Fall je Zeile aus IC-2, dazu `hub.url` mit Zugangsdaten, auch in den Formen aus AC-01, bei denen `urlsplit` selbst wirft (weder Geheimnis noch URL in stdout/stderr, kein Traceback), und defekte YAML mit Zugangsdaten in der fehlerhaften Zeile (`config_unreadable`; weder Geheimnis noch Zeileninhalt in stdout/stderr).
- [ ] Step 2: Erwartet Import-Fehler.
- [ ] Step 3: Befunde sammeln; bei `hub.url` nur Code und festen Text ausgeben, die Meldung von `_parse_url` verwerfen (sie enthält die rohe URL, `fleet_client.py:190`) und den Aufruf mit `except Exception` umschließen, `from None` (`urlsplit` in `:183` wirft selbst `ValueError`); bei YAML-Fehlern (`config_unreadable`) nur Code, festen Text und Zeilennummer (`problem_mark.line + 1`, falls vorhanden) ausgeben, die Meldung der Exception nie ausgeben oder verketten (`from None`); Pfade per `realpath` prüfen, `token_file` unaufgelöst behalten; `CLI` setzt `sys.path` wie `fleet-server.py`.
- [ ] Step 4: Test grün.
- [ ] Step 5: Commit.

### Task 13: Aufsicht und Host-Kanal

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/fleet_connector.py`, `scripts/fleet-connector.py`, `tests/test_fleet_connector.py`
**Interfaces:** IC-1, IC-3, IC-4, IC-6. **Produces:** `FleetConnector(...)`, `run(stop)`, `lock_directory(path)`, Host-Client samt Neuanlage, atomar geschriebene `health.json` mit `hub`-Block und Basis-Repo-Zeilen (`_row(repo)`: Client läuft, `revoked`, `pending`, `rejected` → `error`/`repo_limit`, `starting`). **Consumes:** `FleetClient.host_request` (`HostReply`), `connection_status`, Testserver mit Admin-Routen.
**Depends on:** task-12
**Parallel with:** —
**Conflicts with:** —
**Phase:** P5
**PR:** PR-5
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_connector.py -q -k "ac02 or ac03 or ac17 or ac18 or ac36 or ac47"` → grün (`ac36` schließt `test_ac36_rollback_upgrade` ein)

- [ ] Step 1: Fixture `hub` (Server mit Write-Token, Host ausgestellt, Helfer `approve_all`); AC-02, 03, 17, 18, 36; `test_ac47_repo_limit_health` (kein Client für den abgelehnten Namen, `health.json` `error`/`repo_limit`, die anderen bleiben `connected`; nach Widerruf des alten Namens und Freigabe des neuen startet dessen Client ohne Connector-Neustart); Host widerrufen, dann neues Credential in die Token-Datei → neuer Host-Client, ohne Neustart. AC-17 erweitert: Hub nimmt die Verbindung an, antwortet aber nicht → Exit 0 in 10 s und aktuelle `health.json`. `test_ac36_rollback_upgrade`: Testserver antwortet auf der Host-Route 404 und auf Instanz-Routen 401 (Handler gepatcht) → Repo `paused`; danach wieder normal → Repo `connected` und am Hub `online`, ohne Connector-Neustart und ohne neue Token-Datei. Bleibt das 401 bei 2xx der Host-Route bestehen → höchstens ein neuer Client je Repo und Durchlauf, nie zwei gleichzeitig je Repo. AC-03 misst ab der Antwort der Freigabe, Zeitgrenze zwei Intervalle plus Staffel plus 5 s; der erste Durchlauf läuft sofort beim Start.
- [ ] Step 2: Erwartet `ImportError: FleetConnector`.
- [ ] Step 3: State-Verzeichnis prüfen und sperren vor dem ersten Thread. Host-Client mit State `<state-dir>/hub/` (legt der Konstruktor an, Task 4), nie gestartet. Die Aufsicht merkt die mtime **vor** jedem `host_request`; weicht sie nach `revoked` davon ab, wird der Host-Client neu angelegt. `host_request` läuft in einem eigenen Daemon-Thread; der Hauptablauf wartet nur auf das Stopp-Signal und schreibt `health.json` (IC-6: alle `health_interval`, Temp-Datei 0600 plus `os.replace`; `OSError` loggen, nicht beenden). Schleife: prüfen → melden → Clients angleichen; bei 2xx des Host-Kanals jeden Repo-Client im Zustand `paused` mit `request_stop()` stoppen und, sobald `join(time.monotonic())` wahr ist, neu erzeugen (höchstens einmal je Repo und Durchlauf, IC-3); Start gestaffelt; im `finally` alle signalisieren, dann mit 5 s Frist joinen. State je `instance_id`.
- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

### Task 14: Prüfungen je Repo und Remote-Labels

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/fleet_connector.py` — Prüfungen, `remote_labels`, `status_extra` mit Vorrang aus IC-15 (Config-`owner` verdrängt auch die Remote-`org`, ein Eintrags-`owner` auch `host.org`)
- Modify: `tests/test_fleet_connector.py`
**Interfaces:** IC-3, IC-6, IC-14, IC-15. **Produces:** `_check(repo) -> str | None`, `_row(repo)` mit der vollständigen Zeilentabelle aus IC-6 (zusätzlich `inert`-Codes, `config_unreadable`, `layout_unsupported`, `error` mit IC-3-Code), `remote_labels(root) -> dict[str, str]`. **Consumes:** `read_repo_file`, `read_repo_yaml`, `variables._ini_sections`, `variables._GIT_REMOTE_SECTION_RE`, `issue_adapters.parse_remote_url`, `redaction.redact_text` (nur lesend genutzt, keine Änderung dort).
**Depends on:** task-13
**Parallel with:** —
**Conflicts with:** —
**Phase:** P5
**PR:** PR-5
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_connector.py -q -k "ac09 or ac10 or ac11 or ac13 or ac14 or ac16 or ac24 or ac25 or ac45 or ac46"` → grün

- [ ] Step 1: Tests je AC, dazu der Layout-Hinweis aus AC-13 (`.git`-Datei, verlinktes `.agent-meta`; Client läuft, Code `layout_unsupported`). `test_ac45_remote_labels` (parametrisiert über die URL- und Segmentfälle aus IC-15; dazu die Vorrangfälle aus AC-45 gegen den Remote `…/a/b/repo`: kein Config-Wert; nur `org` je aus Eintrag und Host; nur `owner` je aus Eintrag und Host, `org` fehlt; beide; Eintrag schlägt Host je Feld; `host.owner` mit `repos[].org` → beide; `repos[].owner` mit `host.org`, auch zusätzlich mit `host.owner` → `org` fehlt (N-7)) und `test_ac46_remote_credentials_never_leave` (Bodies, `capsys`, `health.json`, Audit; `health.json` muss existieren). AC-24 mit den `sync-status.json`-Fällen und der extremen mtime wird ebenfalls hier getestet. In AC-45 behält `.git` als Datei `layout_unsupported`; `remote_labels` selbst erzeugt keinen Code. `BACKOFF_MIN/MAX`, `POLL_WAIT` patchen.
- [ ] Step 2: Erwartet: `repo_client_conflict` fehlt, `remote_labels` fehlt.
- [ ] Step 3: Implementieren.

```python
def _check(repo):
    try:
        info = os.stat(repo.entry.root)
    except PermissionError:
        return "repo_unreadable"
    except OSError:
        return "repo_missing"
    if not stat.S_ISDIR(info.st_mode):
        return "repo_missing"
    if not os.access(repo.entry.root, os.R_OK | os.X_OK):
        return "repo_unreadable"
    found = read_repo_file(repo.entry.root, ".meta-config/project.yaml")
    config = None if found is None else read_repo_yaml(found.data)
    if config is None:
        return "config_unreadable"
    block = config.get("fleet")
    if isinstance(block, Mapping) and block.get("enabled") is True:
        return "repo_client_conflict"
    return None
```

Der Layout-Hinweis (IC-3) ist ein eigener `lstat`-Test ohne Sperrwirkung, nicht Teil von `_check`. Je Repo in `try/except Exception` (`internal_error`). Lock vor `start()`, Freigabe erst wenn `join` wahr ist; schlägt der Start fehl, Lock sofort schließen.

Remote-Labels (IC-15); selbst nichts loggen (nur die einmalige Pfadmeldung aus IC-5, ohne Inhalt), die Fehlermeldung von `parse_remote_url` enthält die rohe URL. `_NAME_RE` ist das Namensmuster aus IC-2 (Task 12):

```python
def remote_labels(root):
    try:
        found = read_repo_file(root, ".git/config")
        if found is None:
            return {}
        url = ""
        for section, values in _ini_sections(found.data.decode("utf-8", "replace")).items():
            match = _GIT_REMOTE_SECTION_RE.match(f"[{section}]")
            if match and match.group(1) == "origin":
                url = values.get("url", "")
        if not url or len(url) > 2048 or "?" in url or "#" in url:
            return {}
        segments = unquote(parse_remote_url(url).project_id).split("/")
        if not all(_NAME_RE.fullmatch(s) and redact_text(s) == s for s in segments):
            return {}
        labels = {"owner": segments[0]}
        if len(segments) > 2:
            labels["org"] = segments[1]
        return labels
    except Exception:  # the parser message carries the raw URL: drop it unread
        return {}
```

Beim Erzeugen des Clients (Vorrang aus IC-15; `entry.owner`/`entry.org` enthalten laut Task 12 schon das Ergebnis von IC-15 Regel 1, einschließlich N-7): `config_labels = {k: v for k, v in (("owner", entry.owner), ("org", entry.org)) if v}` und `status_extra = {**({} if entry.owner else remote_labels(root)), **config_labels, "host": host_name, "repo": entry.name}`.

- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

### Task 15: Kommando health

**Agent:** developer
**Files:**
- Modify: `scripts/lib/fleet_connector.py`, `scripts/fleet-connector.py`, `tests/test_fleet_connector.py`, `CHANGELOG.md`
**Interfaces:** IC-6. **Produces:** `health_exit_code(state_dir, now=None) -> int`. **Consumes:** `health.json` aus Task 13 und 14.
**Depends on:** task-14
**Parallel with:** —
**Conflicts with:** —
**Phase:** P5
**PR:** PR-5
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_connector.py -q -k "ac19 or ac22"` → grün

- [ ] Step 1: AC-19, AC-22.
- [ ] Step 2: Erwartet `ImportError: health_exit_code`.
- [ ] Step 3: `health_exit_code` nach IC-6; jeder Lesefehler ergibt 1.
- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

### Task 16: Nachweise

**Agent:** tester
**Files:**
- Modify: `tests/test_fleet_connector.py` — AC-04, 06, 07, 08, 12, 40, 44
**Interfaces:** IC-5, IC-13. **Produces:** Testnachweis. **Consumes:** Fixture `hub`, `broker.enqueue`.
**Depends on:** task-15
**Parallel with:** —
**Conflicts with:** —
**Phase:** P5
**PR:** PR-5
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_connector.py tests/test_fleet_repo_io.py tests/test_fleet_client_host.py -q` → grün

- [ ] Step 1: Tests. AC-04 mit Gegenprobe: `load_config` und `_catalog_summary` zeichnen mit `family:`-Block bzw. Runtime-Probe je einen Aufruf auf, der Connector keinen. AC-04 und AC-06 hier ohne `get-diagnostics` (kommt mit Task 17). AC-08 jeder Fall mit eigener Frist. AC-40 mit 20 Repos und kurzen Zeiten. AC-44 Migration.
- [ ] Step 2: Rote Fälle gehen an Task 4 bis 14 zurück.
- [ ] Step 3: Commit.

## Etappe 1F

### Task 17: Diagnose-Kommando

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/fleet_diagnostics.py` — `run_diagnostics(root) -> dict`
- Modify: `scripts/lib/fleet_protocol.py` — `READ_COMMANDS`, Command-Enum
- Modify: `scripts/lib/fleet_client.py` — Handler nur `host_managed`
- Create: `tests/test_fleet_diagnostics.py`
- Modify: `tests/test_fleet_connector.py` — AC-04 und AC-06 um `get-diagnostics` erweitern
- Modify: `docs/api/fleet-api-reference.md`, `CHANGELOG.md`
**Interfaces:** IC-12. **Produces:** `get-diagnostics`, `fleet-diagnostics-v1`. **Consumes:** IC-5, `read_last_sync(contained=True)`.
**Depends on:** task-16
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6
**PR:** PR-6
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_diagnostics.py tests/test_fleet_connector.py tests/test_fleet_protocol.py tests/test_fleet_server.py tests/test_fleet_client.py -q` → grün

- [ ] Step 1: `test_ac41_checks`, `test_ac42_no_exec_no_write`, `test_ac43_compat_and_roles`; `test_ac04_no_subprocess` und `test_ac06_repo_unchanged` um `get-diagnostics` erweitern.
- [ ] Step 2: Erwartet `unknown_command`.
- [ ] Step 3: Reine Funktion über IC-5, feste Detail-Texte; `fleet_client` importiert `fleet_diagnostics` lokal im Handler (Importzyklus: `fleet_diagnostics` nutzt `read_last_sync` aus `fleet_client`); in `test_ac42` zusätzlich AST-Prüfung der Importe.
- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

### Task 18: Diagnose in der UI

**Agent:** developer
**Files:**
- Modify: `docs/ui/fleet-ui.html`, `tests/test_ui_1592_fleet_dashboard.py`
**Interfaces:** IC-11, IC-12. **Produces:** Button und Ergebnisliste. **Consumes:** vorhandener Kommando-Ablauf wie `get-config`.
**Depends on:** task-17
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6
**PR:** PR-6
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_ui_1592_fleet_dashboard.py -q` → grün

- [ ] Step 1: Test: Button nur bei `row.host`, Ausgabe über `textContent`.
- [ ] Step 2: Erwartet rot.
- [ ] Step 3: Implementieren.
- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

## Etappe 1G

### Task 19: Compose und Image-Layout

**Agent:** developer
**Files:**
- Create: `deploy/fleet/docker-compose.connector.yml`
- Modify: `docker-compose.fleet.yml` — `cap_drop: ["ALL"]` für den Server (F-23)
- Modify: `tests/test_fleet_connector.py` — AC-20, AC-21, `cap_drop` in beiden Compose-Dateien
**Interfaces:** IC-7, IC-10. **Produces:** Dienst `fleet-connector`; in beiden Compose-Dateien ein Kommentar zum Write-Token des Servers: Ohne `--write-token-file` sind die Admin-Endpunkte aus (N-3) und der Connector ist nicht nutzbar; in `docker-compose.fleet.yml` mit Beispiel für `command:` (das `CMD` im `Dockerfile` setzt die Option nicht; Datei 0600 für UID 10001 unter `/data`). Nur Kommentar, das Server-Kommando bleibt. **Consumes:** `Dockerfile` unverändert.
**Depends on:** task-18
**Parallel with:** —
**Conflicts with:** —
**Phase:** P7
**PR:** PR-7
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_connector.py -q -k "ac20 or ac21"` → grün

- [ ] Step 1: Tests.
- [ ] Step 2: Erwartet `FileNotFoundError`.
- [ ] Step 3: Implementieren.

```yaml
services:
  fleet-connector:
    build: ../..
    image: agent-meta-fleet:local
    restart: unless-stopped
    user: "${CONNECTOR_UID:?set CONNECTOR_UID}:${CONNECTOR_GID:?set CONNECTOR_GID}"
    command: ["python3", "scripts/fleet-connector.py", "run", "--config", "/config/connector.yaml", "--state-dir", "/data"]
    read_only: true
    tmpfs: ["/tmp"]
    security_opt: ["no-new-privileges:true"]
    cap_drop: ["ALL"]
    stop_grace_period: 20s
    mem_limit: 512m
    healthcheck:
      test: ["CMD", "python3", "scripts/fleet-connector.py", "health", "--state-dir", "/data"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 90s
    volumes:
      - {type: bind, source: "${CONNECTOR_CONFIG:?}", target: /config/connector.yaml, read_only: true, bind: {create_host_path: false}}
      - {type: bind, source: "${CONNECTOR_TOKEN_DIR:?}", target: /tokens, read_only: true, bind: {create_host_path: false}}
      - {type: bind, source: "${CONNECTOR_STATE_DIR:?}", target: /data, bind: {create_host_path: false}}
      - {type: bind, source: "${REPO_A_PATH:?}", target: /repos/repo-a, read_only: true, bind: {create_host_path: false}}
```

- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

### Task 20: Howto und Index

**Agent:** documenter
**Files:**
- Create: `docs/howto/fleet-connector.md`
- Modify: `docs/howto/fleet-server.md` — Write-Token, Admin-Endpunkte, Querverweis
- Modify: `docs/INDEX.md`
**Interfaces:** IC-2, IC-7, IC-10, IC-13, IC-15. **Produces:** Anleitung. **Consumes:** Compose, CLI, UI.
**Depends on:** task-19
**Parallel with:** —
**Conflicts with:** —
**Phase:** P7
**PR:** PR-7
**Review-Findings:** —
**Verification:** `python3 scripts/doc-index-check.py --index docs/INDEX.md` → kein neuer Befund

- [ ] Step 1: Voraussetzungen, Host-Credential, Config, Start, Freigabe, Zustände und Codes; Herkunft von `owner`/`org` (Git-Remote `origin`, Config gewinnt, IC-15) und Bedeutung (`owner` oberster Namensraum, `org` optionale Untergruppe; eine Host-Vorgabe verdeckt den Remote aller Repos; ein gesetzter `owner` verdrängt auch die Remote-`org`, ein `owner` am Eintrag auch `host.org`); Grenze Pfadpräfixe (NAS-Pfad, `/scm/…`, Azure `v3/`, `.github`, `~user`) mit Ausweg „`owner` (bei Bedarf mit `org`) in der Config setzen“.
- [ ] Step 2: Migration nach IC-13; erst Admin-Server stoppen, dann `fleet.enabled` entfernen.
- [ ] Step 3: Grenzen (256 Instanzen, kein Mischbetrieb je Repo, Write-Token) und akzeptiertes Risiko (ein Connector für alle). Verlust des Host-Credentials: sofort `immediate` rotieren, nicht widerrufen.
- [ ] Step 4: Index-Prüfung.
- [ ] Step 5: Commit.

### Task 21: Pilot und Messwerte

**Agent:** tester
**Files:**
- Create: `docs/analysis/2027-01-01-fleet-host-connector-pilot.md`
- Modify: `docs/INDEX.md`
**Interfaces:** IC-7, IC-14, AC-40. **Produces:** Bericht ohne Hostnamen. **Consumes:** Linux-Host mit Docker, Test-Fleet-Server, zwei Test-Repos (stellt der Nutzer).
**Depends on:** task-20
**Parallel with:** —
**Conflicts with:** —
**Phase:** P7
**PR:** PR-7
**Review-Findings:** —
**Verification:** Pilotbericht nennt je Schritt 1 bis 7 das Ergebnis (`verified: <befehl> → <ergebnis>`)

- [ ] Step 1: Start nach Howto (ein Test-Repo mit Git-Remote `origin`, eines mit Config-Override `owner`/`org`), beide Repos freigeben, online, Gruppierung, Diagnose.
- [ ] Step 2: Token-Rechte (eigene UID, fremde UID, Group-Bit), State-Verzeichnis 0750 → Exit 2.
- [ ] Step 3: `repo_in_use` mit zweitem Connector; `create_host_path: false`.
- [ ] Step 4: Symlink `sync.log` auf die Token-Datei → `get-logs` leer.
- [ ] Step 5: `strace -f -e trace=execve,execveat` über zwei Intervalle mit `get-logs`, `get-config`, Diagnose → kein `execve`; Repo-Hashes gleich.
- [ ] Step 6: Messwerte nach AC-40. Für mehr als 10 Repos werden die zwei Test-Repos auf 20 Verzeichnisse kopiert. Der „zweite Host“ ist ein zweiter Connector auf demselben Pilot-Host mit eigenem Credential, eigenem State-Verzeichnis und 20 eigenen Kopien.
- [ ] Step 7: Widerruf und Rotation am laufenden System, `docker compose stop` in 10 s. Bericht, Commit.

## Vor Stufe 3

### Task 22: F-16 Fehlerausgabe

**Agent:** developer
**Files:**
- Modify: `scripts/lib/fleet_client.py` — `_write_result` behält `result` bei `error`
- Modify: `scripts/fleet-server.py` — `CommandBroker.ack` speichert es
- Modify: `tests/test_fleet_write.py`, `tests/test_fleet_server.py`, `docs/api/fleet-api-reference.md`, `CHANGELOG.md`
**Interfaces:** `fleet-ack-v1`. **Produces:** `tail`, `exit_code` bei Fehler. **Consumes:** `_fleet_trigger_sync_handler`.
**Depends on:** task-21
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8
**PR:** PR-8
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_write.py tests/test_fleet_server.py -q` → grün

- [ ] Step 1: `test_error_ack_keeps_result`, `test_broker_stores_result_on_error`.
- [ ] Step 2: Erwartet `KeyError: 'result'`.
- [ ] Step 3: Implementieren.
- [ ] Step 4: Tests grün.
- [ ] Step 5: Commit.

### Task 23: F-17 command_id bei 504

**Agent:** developer
**Files:**
- Modify: `scripts/fleet-server.py` — `FleetHandler._command`
- Modify: `tests/test_fleet_server.py`, `docs/api/fleet-api-reference.md`, `CHANGELOG.md`
**Interfaces:** `504 command_timeout`. **Produces:** `command_id` im Body. **Consumes:** `CommandBroker.enqueue`.
**Depends on:** task-22
**Parallel with:** —
**Conflicts with:** —
**Phase:** P9
**PR:** PR-9
**Review-Findings:** —
**Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fleet_server.py -q` → grün

- [ ] Step 1: `test_command_timeout_returns_command_id`.
- [ ] Step 2: Erwartet `KeyError`.
- [ ] Step 3: 504-Body ergänzen; Meldungstext bleibt wörtlich (`tests/test_ui_server_batch_1593_1594.py` sucht ihn).
- [ ] Step 4: Test grün.
- [ ] Step 5: Commit.

## Doku-Schritt

### Task 24: v15 als ersetzt kennzeichnen

**Agent:** documenter
**Files:**
- Modify: `docs/specs/2026-11-22-fleet-v15-design.md` (nur auf Branch `docs/fleet-v15-design`) — Kopfzeile
**Interfaces:** —. **Produces:** Statuszeile „Ersetzt durch SPEC-fleet-host-connector; übernommene Teile siehe Entscheidungsstand Abschnitt 3“. **Consumes:** Doku-PR.
**Depends on:** Doku-PR
**Parallel with:** —
**Conflicts with:** —
**Phase:** P10
**PR:** kein PR nach `main`; Commit auf dem Branch durch `git`
**Review-Findings:** —
**Verification:** `git show docs/fleet-v15-design:docs/specs/2026-11-22-fleet-v15-design.md` zeigt die Zeile

- [ ] Step 1: Nach dem Merge des Doku-PR die Zeile ergänzen, sonst nichts ändern.

## AC-Abdeckung

| Task | ACs |
|---|---|
| 1, 2 | Bausteine für 08, 24 |
| 3, 4 | 05, 15, 23, 26, 28 (Client-Überlappung) |
| 5 | 27 |
| 6 | 27 (Admin-Route), 32, 33, 34, 35 |
| 7 | 28, 30, 31, 47, 48 (Speicher); 35 (`host_repo_pending`) |
| 8 | 29, 37, 38; 28, 31, 47 (HTTP); 35 (`host_conflict`, `enroll`) |
| 9 | 30, 48 (HTTP), 32–35 (Host-Routen) |
| 10, 11 | 39; 48 (`host: null`, Task 10) |
| 12 | 01 |
| 13 | 02, 03, 17, 18, 36 (inkl. `health.json` nach IC-6), 47 (`health.json`) |
| 14 | 09, 10, 11, 13, 14, 16, 24, 25, 45, 46 |
| 15 | 19, 22 |
| 16 | 04, 06, 07, 08, 12, 40, 44 |
| 17, 18 | 41, 42, 43; 04 und 06 um `get-diagnostics` erweitert (17) |
| 19 | 20, 21 |
| 21 | 40 (Messwerte) |

## Entscheidungen (2027-01-01)

| Nr. | Wahl | Umsetzung |
|---|---|---|
| N-1 | Host meldet, Admin gibt frei | Task 7 bis 9, 11 |
| N-2 | Git-Remote, Connector-Config gewinnt | Task 12, 14 (IC-15) |
| N-3 | Admin-Rolle plus Write-Token | Task 6, 9 |
| N-4 | widerrufene und abgelaufene Einträge zählen nicht; ab 1024 Einträgen werden die ältesten davon gelöscht | Task 7 |
| N-5 | Besitzer oben: `owner` oberster Namensraum, `org` optionale Untergruppe, leere Ebene ausgeblendet; nur `origin`; Host-Vorgabe verdeckt den Remote | Task 11, 14, 20 (IC-11, IC-15) |
| N-6 | Config-`owner` (Eintrag oder Host-Vorgabe) verdrängt auch die `org` aus dem Remote | Task 14, 20 (IC-15, AC-45) |
| N-7 | `owner` am Eintrag verdrängt auch `host.org` | Task 12, 14, 20 (IC-15, AC-45) |
| D-1, D-2 | bestätigt | Stufe 3 |
| D-3, D-4 | bestätigt; D-3 geändert durch O-4 | Task 7, 12 |
| O-3 | Nur den neuen Repo-Eintrag ablehnen (`repo_limit`) | Task 7, 8, 13 (AC-47) |
| O-4 | Abgelaufene Hosts zählen nicht und geben den Namen frei; ab 256 Host-Einträgen löschen | Task 7, 9, 10 (AC-48) |

## Risiken

| Risiko | Minderung |
|---|---|
| Server-Änderung bricht bestehende Clients | additiv, eigene PRs, Bestandstests unverändert |
| Fehler in Host-Auth gibt fremde Instanzen frei | AC-29, Security-Review in 1C |
| Admin-Endpunkte als neue Angriffsfläche | ohne Write-Token aus, Security-Review in 1B |
| `hosts.json` und Registry laufen auseinander | Abgleich beim Laden je (`host_id`, `repo_key`): Widerruf in `hosts.json` gilt (Regel wie IC-10, AC-31) |
| Ein Lesepfad im Repo folgt Links | ein Modul als Zugang, AC-08, Review in 1A |
| Zeitabhängige Tests wackeln | Zeitwerte aus IC-1, Backoff gepatcht, Warten mit Frist |
| `flock`, UID oder Mounts weichen ab | Pilot vor Merge von PR-7; Abweichung geht an die Spec |

## Live-Verifikation

Jeder Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>`. Ein angenommenes „grün“ zählt nicht.

## Self-Review

- AC-01 bis AC-48 sind in der Tabelle zugeordnet.
- Alle Stufe-1-Tasks laufen nacheinander.
- `implement: 1` ist die Schritt-Nummer der Stage `implement` (keine Anzahl der Etappen).

## Trace-Anker

`spec-id: SPEC-fleet-host-connector`
