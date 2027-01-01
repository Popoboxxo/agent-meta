# Fleet Host-Connector — Spec

> Status: APPROVED (2027-01-01)
> Datum: 2026-12-28 · Neufassung: 2027-01-01 (Entscheidungen E-1 bis E-14 eingearbeitet)
> Trace-Anker: `spec-id: SPEC-fleet-host-connector`
> Grundlage: `docs/analysis/2026-12-31-fleet-host-connector-audit.md` (Befunde F-01 bis F-43)
> Basis-Spec: `docs/specs/2026-10-23-fleet-server-spec.md` (Rev. 1.8). Ihre Verträge gelten weiter, soweit IC-8 bis IC-11 sie nicht ergänzen.
> Weitere Dokumente: `docs/adr/0023-fleet-host-connector.md`, `docs/plans/2026-12-28-fleet-host-connector-decisions.md`, `docs/specs/2027-01-01-fleet-pixel-office-spec.md`
> Codestand der Zeilenangaben: `origin/main` = `9f610243`. Symbole sind maßgeblich, Zeilen nur Orientierung.

## Entscheidungsstand

E-1 bis E-14, N-1 bis N-7, die Ableitungen D-1 bis D-4 sowie O-3 und O-4 sind am 2027-01-01 entschieden (Entscheidungsdatei, Abschnitte 3 und 4; O-4 ändert D-3). „(N-x)“, „(D-x)“ und „(O-x)“ verweisen darauf. „(Setzung)“ markiert Festlegungen des Autors, die der Nutzer nicht einzeln entschieden hat.

## Problem

Ein Host mit mehreren agent-meta-Repos braucht heute je Repo einen laufenden Admin-Server, damit der Fleet-Client läuft (`scripts/admin-server.py:9494`, `_maybe_create_fleet_client`). Typisch sind mehr als 10 Repos je Host im Heimnetz.

Inventar, Health, Log-Abruf, Config-Änderung und Sync-Anstoß kann der Fleet-Server bereits. Neu sind:

- ein Prozess und ein Zugang je Host statt N Admin-Servern und N Tokens,
- Betrieb ohne laufende Admin-UI,
- Zugänge ausstellen und widerrufen ohne Serverstopp (heute nur offline, `scripts/fleet-server.py:1373`),
- Ansicht nach Besitzer, Organisation und Server,
- eine lesende Diagnose je Repo.

Ein gemeinsamer Prozess ändert die Vertrauenslage: Daten aller Repos und der Host-Zugang liegen beieinander.

## Ziel

Je Host ein Dienst (**Host-Connector**), der die ausdrücklich gelisteten Repos ausgehend mit dem Fleet-Server verbindet.

Stufe 1 liefert Lesen und Diagnose:

1. Ein Host-Credential je Host. Jedes gelistete Repo erscheint nach Freigabe als eigene Instanz (`inst_…`).
2. Inventar, Health, `get-logs`, `get-config` und `get-diagnostics` am Dashboard, gruppiert nach Besitzer, Organisation und Server.
3. Admin-Endpunkte zum Ausstellen, Freigeben, Rotieren und Widerrufen im laufenden Betrieb.
4. Server und Protokoll werden nur additiv geändert. Bestehende Clients laufen unverändert.
5. Der Connector startet keinen Subprozess, führt keinen Repo-Code aus und ändert keine Datei in einem Repo.

### Stufen

Diese Folge ersetzt den früheren Phasenplan (E-13). Jede Fähigkeit gehört zu genau einer Stufe.

| Stufe | Fähigkeit | Voraussetzungen |
|---|---|---|
| 1 | Linux: Dienst mit Repo-Liste, Host-Credential, Admin-Endpunkte, Gruppierung, Inventar, Health, `get-logs`, `get-config`, Diagnose | additive Server- und Protokolländerung |
| 2 | Lesender Betrieb unter Windows/macOS mit Docker Desktop | Pilot: Bind-Mounts, Dateirechte, Verzeichnis-Lock |
| 3 | `validate` (führt Repo-Code aus), nur mit Schreibfreigabe | F-16 behoben, F-17 behoben, Lockdatei in `sync.py`, repo-gebundene Handler, Layout-Prüfung |
| 4 | `put-config`, `trigger-sync run`, `refresh-models` | Stufe 3, `git` im Image, UID des Repo-Eigentümers, Write-Token Pflicht |
| 5 | Rechte je Besitzer/Organisation am Hub | eigene Spec-Ergänzung |

#### Stufen 2 bis 5 auf Vertragsebene

Vor jeder dieser Stufen ist diese Spec zu ergänzen und neu freizugeben.

**Stufe 2.** Gleiches Image, gleiche Config. Offen ist, welche Dateirechte Bind-Mounts unter Docker Desktop zeigen. Zeigen sie Group- oder Other-Bits, lehnt `read_secret_file` die Token-Datei ab (`scripts/lib/fleet_protocol.py:141`).

**Stufe 3.** `validate` ist das vorhandene `trigger-sync` mit `mode: validate` und durchläuft alle Schreib-Gates (E-3). Keine Protokolländerung.

- Schreibfreigabe braucht beide Seiten (E-6): Connector-Config `write: true` je Repo (in Stufe 1 `unknown_key`) **und** `fleet.allow-remote-write: true` im Repo. `enabled: true` ist dafür nicht nötig und bleibt Sache des Admin-Clients (D-2). `_load_write_allowed` verlangt heute beides (`scripts/lib/fleet_client.py:539`) und ist für `host_managed` anzupassen.
- Write-Token ist ab hier Pflicht, weil `validate` ein Schreibkommando ist (D-1, ergänzt E-14). Heute prüft der Server ihn nur, wenn er konfiguriert ist (`scripts/fleet-server.py:1773`).
- Das prozessweite Gate (`FLEET_WRITE_GATE`, `scripts/lib/fleet_client.py:86`, genommen `:580`) trifft schon `validate`: ein Schreib-Gate je Repo plus Obergrenze je Host.
- Audit: Der Akteur (bei OIDC mit gekürztem Subject-Hash) steht am Kommando. Heute ist er fest `dashboard` (`scripts/fleet-server.py:992-994`, F-15).
- `validate` ist nicht lesend (F-10): Es schreibt `sync-status.json` und kann mit `test-repo.path` einen vollen Sync in diesen Pfad ausführen (`scripts/lib/cli_commands.py:158`). Der Connector schließt den Testrepo-Sync aus.
- Layout: erst `scripts/sync.py`, dann `.agent-meta/scripts/sync.py` (wie `resolve_asset`, `scripts/admin-server.py:365`).
- Handler an ein Repo binden: Heute nutzen die Schreib-Handler Klassenattribute von `AdminRequestHandler` für genau ein Repo. Der Connector importiert den Admin-Server nicht mit N Wurzeln.
- Lockdatei im Repo, genommen in `sync.py` selbst (Vorbild `flock`, `scripts/fleet-server.py:1395`). D11 der Basis-Spec ist zu ändern.

**Stufe 4.** Schreib-Gates und `put-config`-Vertrag: Basis-Spec IC-14 und IC-15. Write-Token Pflicht (E-14). Die lokale Schreibfreigabe ist nie vom Hub änderbar. Das Gate je Repo kommt aus Stufe 3. Ein Sync braucht `git`, `safe.directory` nur für gelistete Pfade, Netz-Egress und den vollen Repo-Mount mit `.git`.

**Stufe 5.** Rechte je Besitzer/Organisation existieren heute nicht (`scripts/lib/fleet_auth.py:66`). In Stufe 1 sind `owner`/`org` nur Anzeige und Gruppierung, keine Berechtigung. Stufe 5 darf Rechte **nicht** auf gemeldete `owner`/`org` stützen: Sie stammen aus dem Git-Remote (vom Repo steuerbar) oder aus der Host-Config (Selbstauskunft des Hosts). Die Zuordnung für Rechte wird am Server von einem Admin geführt, je (`host_id`, `repo_key`) (Setzung; Form in der Stufe-5-Ergänzung).

## Nicht-Ziele

| Nicht-Ziel | Grund |
|---|---|
| Zentraler `sync.py`-Ersatz oder freie Shell-Kommandos | bricht das Pinning je Repo |
| Live-Ansicht („Pixel-Büro“) | eigene Spec (E-9) |
| mTLS, CA-Prüfung, Device-Attestation | E-4: Zertifikats-Pin wie heute |
| Token je Repo im Connector | E-5: ein Host-Credential |
| Eigener Log-Ringpuffer, zentrale Log-Ablage | E-11; spätere Option (K3) |
| Trennung der Repos gegeneinander | E-2: ein Connector für alle, akzeptiertes Risiko |
| Rechte je Besitzer/Organisation | Stufe 5 |
| Änderung der Repo-Liste im laufenden Betrieb | Neustart genügt |
| Client-Hook im Admin-Server entfernen | E-1: bleibt vorerst |

## Interface Contracts

Stufe 1. Die Nummern IC-n gelten nur für diese Spec; Verweise auf die Basis-Spec sind benannt.

### IC-1 CLI `scripts/fleet-connector.py` (neu)

```text
python3 scripts/fleet-connector.py run    --config <datei> --state-dir <verzeichnis>
python3 scripts/fleet-connector.py health --state-dir <verzeichnis>
```

| Fall | Verhalten |
|---|---|
| `run` | Vordergrund, Logs auf stdout/stderr, keine PID-Datei, kein eingehender Port |
| Config ungültig | Exit 2, eine Zeile `ERROR: <datei>: <code>: <text>` je Befund. Keine Verbindung, kein Thread, keine Datei. |
| Config nicht als YAML parsebar (`config_unreadable`) | `<text>` ist ein fester Text, ergänzt nur um die Zeilennummer (`problem_mark.line + 1`, falls vorhanden). Die Meldung der Exception wird nie ausgegeben oder verkettet: Die PyYAML-Meldung kann eine Quelltextzeile enthalten, z. B. `hub.url` mit Zugangsdaten. |
| `hub.url` ungültig | `<text>` ist ein fester Text je Code, nie die Meldung von `_parse_url`: Sie enthält die rohe URL (`scripts/lib/fleet_client.py:190`) und damit mögliche Zugangsdaten. Jede Exception aus `_parse_url` zählt als `invalid_url` und wird weder ausgegeben noch verkettet, nicht nur `FleetConfigError`: `urlsplit` (`:183`) wirft selbst `ValueError` außerhalb jeder Behandlung, und dessen Meldung kann die `netloc` samt Zugangsdaten nennen. Kein Traceback. |
| `--state-dir` fehlt, nicht beschreibbar oder Group-/Other-Bits | Exit 2, `state_dir_insecure` |
| `--state-dir` in einem `repos[].path` (nach `realpath`) | Exit 2, `state_dir_in_repo` |
| Zweiter Prozess auf demselben State-Verzeichnis (`flock`) | Exit 2, `state_dir_in_use` |
| SIGTERM oder SIGINT | alle Clients mit `request_stop` signalisieren, dann mit **einer** Frist von 5 s joinen. Exit 0 innerhalb von 10 s. Kein `deregister`. |
| Fehler eines Repos | kein Prozessende (IC-3) |
| Hub antwortet nicht (Verbindung offen, keine Antwort) | kein Einfluss auf Exit 0 in 10 s und auf `health.json`: `host_request` läuft im Daemon-Thread (IC-3) |

Logik in `scripts/lib/fleet_connector.py`. Neue Module bleiben unter 600 Zeilen und laufen mit Python 3.9.

```python
class FleetConnector:
    def __init__(self, config: ConnectorConfig, state_dir: Path, *,
                 check_interval: float | None = None,   # default: hub.heartbeat-interval
                 heartbeat_wait: float | None = None,   # FleetClient.wait_interval
                 stagger: float = 1.0,
                 health_interval: float = 10.0) -> None: ...
    def run(self, stop: threading.Event) -> None: ...
```

Die Zeitwerte sind nur im Code setzbar (Tests).

### IC-2 Config-Datei (neu, YAML)

```yaml
version: 1
hub:
  url: https://<HUB-HOST>:7430
  cert-fingerprint: "sha256:<64 hex>"
  heartbeat-interval: 30
host:
  name: host-a
  token-file: /tokens/host.token
  # Vorgaben für alle Repos, optional. Sie verdecken den Git-Remote aller Repos:
  # owner verdeckt owner und org, org allein nur org. Ein owner am
  # Eintrag verdrängt auch die org von hier (IC-15).
  # owner: firma-a     # oberster Namensraum: Person oder Firma/Organisation
  # org: team-a        # optionale Untergruppe
repos:
  - name: repo-a
    path: /repos/repo-a
  - name: repo-b
    path: /repos/repo-b
    owner: firma-b     # schlägt Host-Vorgabe und Git-Remote
    org: team-b
```

| Feld | Regel | Fehlercode |
|---|---|---|
| Datei | lesbar, gültiges YAML, Mapping; nach `realpath` außerhalb jedes `repos[].path` | `config_unreadable`, `config_in_repo` |
| `version` | genau `1` | `config_version` |
| Struktur | `hub`, `host` Mappings, `repos` Liste von Mappings | `invalid_type` |
| `hub.url` | Regeln von `fleet.url` (Basis-Spec IC-1), `fleet_client._parse_url`; `http` nur bei Loopback | `invalid_url`, `tls_required` |
| `hub.cert-fingerprint` | Pflicht bei `https`, 1–2 Werte, `_parse_fingerprints` (E-4) | `fingerprint_required`, `invalid_fingerprint` |
| `hub.heartbeat-interval` | int 10–300, Default 30 | `invalid_interval` |
| `host.name` | Pflicht, `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$` | `invalid_name` |
| `host.token-file` | Pflicht, absolut, nach `realpath` außerhalb jedes Repos | `invalid_path`, `token_file_in_repo` |
| `owner`, `org` | optional, je Host als Vorgabe und je Repo; `owner` = oberster Namensraum, `org` = Untergruppe (N-5); Muster wie `host.name`; gewinnen gegen den Git-Remote, ein gesetzter `owner` verdrängt auch dessen `org`; ein `owner` am Eintrag verdrängt auch `host.org` (N-2, N-6, N-7, IC-15) | `invalid_name` |
| `repos` | 1–64 Einträge (D-3) | `repos_empty`, `too_many_repos` |
| `repos[].name` | Muster wie `host.name`, eindeutig. Teil der Instanz-Identität (IC-11). | `invalid_name`, `duplicate_name` |
| `repos[].path` | absolut, nach `realpath` eindeutig. Kein Wurzel-Scan. | `invalid_path`, `duplicate_path` |
| unbekannter Schlüssel | auf jeder Ebene ein Fehler | `unknown_key` |

Eine fehlende, leere oder unsichere Token-Datei ist kein Config-Fehler: Der Connector bleibt inert (IC-3). `realpath` dient nur den Prüfungen; gelesen wird der konfigurierte Pfad, damit ein Symlink als `insecure_token_file` auffällt. Kein Token kommt aus Umgebungsvariablen, URL oder Config-Inhalt.

### IC-3 Host-Kanal und Aufsicht je Repo (`scripts/lib/fleet_connector.py`)

Je Durchlauf (alle `check_interval`):

1. Jedes Repo lokal prüfen (Tabelle unten).
2. `POST /v1/host/repos` mit Namen und Prüfcodes (IC-9).
3. Für jedes `approved` ohne lokalen Fehler genau einen `FleetClient` mit der gemeldeten `instance_id` betreiben. `pending`, `revoked` und `rejected` bekommen keinen Client.

| Prüfung (erster Treffer) | Zugriff | Code | Läuft kein Client | Läuft ein Client |
|---|---|---|---|---|
| Pfad fehlt oder kein Verzeichnis | `os.stat(root)` | `repo_missing` | nicht starten | stoppen |
| nicht lesbar | `PermissionError` oder `os.access(root, R_OK\|X_OK)` | `repo_unreadable` | nicht starten | stoppen |
| `.meta-config/project.yaml` fehlt, ist Link oder nicht parsebar | `read_repo_file`, `read_repo_yaml` (IC-5) | `config_unreadable` | nicht starten | weiterlaufen |
| `fleet.enabled: true` im Repo | gelesenes Mapping | `repo_client_conflict` | nicht starten | stoppen |
| Verzeichnis-Lock nicht erhältlich | `flock` auf `os.open(root, O_RDONLY\|O_DIRECTORY)` | `repo_in_use` | nicht starten | entfällt |

**Layout-Hinweis (F-29).** Bei jedem Durchlauf zusätzlich `lstat`: `.agent-meta` ist ein Symlink oder `.git` ist eine Datei (Worktree, Submodul-Checkout). Beide zeigen aus dem Mount heraus und sind nicht unterstützt. Code `layout_unsupported`, ohne Sperrwirkung für das Lesen: Der Client läuft, der Code steht in `health.json` und in der Host-Ansicht. Trifft zugleich eine Prüfung aus der Tabelle zu, gilt deren Code.

Regeln:

- Stoppen heißt `request_stop()` ohne `deregister`. Jeder Start erzeugt eine **neue** Instanz, erst nachdem alle Threads der alten beendet sind (`start()` setzt das Stopp-Signal zurück, `scripts/lib/fleet_client.py:316`).
- Das `flock` wird vor dem Erzeugen genommen und nach Ende der Threads freigegeben.
- State je Instanz: `<state-dir>/repos/<instance_id>/` (0700). Eine neue Freigabe nach Widerruf hat eine neue `instance_id` und damit ein leeres State-Verzeichnis.
- Der Host-Kanal ist ein eigener `FleetClient` (`host_managed`, Wurzel und State `<state-dir>/hub/`), der nie gestartet wird. Ausgewertet wird `HostReply` (IC-4), nie ein Meldungstext.
- `status` 401 (Zustand `paused`): alle Repo-Clients stoppen; `host_request` sendet erst wieder nach geänderter Token-Datei (Regel in IC-4).
- `status` 403 mit `host_revoked`/`enroll_expired`: alle Repo-Clients stoppen. `revoked` ist ein Endzustand des Objekts. Die Aufsicht merkt die mtime **vor** jedem `host_request`. Weicht sie nach `revoked` davon ab, wird der Host-Client neu angelegt (`starting`).
- `status` 404 mit `unknown_route`: Hub-Code `server_unsupported` (alter Server), Wiederholung mit Backoff.
- `<state-dir>/hub/` entsteht beim Erzeugen des Host-Clients (IC-4). Er wird nie gestartet, und `start()` wäre heute die einzige Stelle mit `mkdir` (`scripts/lib/fleet_client.py:309`): Ohne Verzeichnis gehen seine Audit-Zeilen still verloren (`AuditLog.append` wirft nie, `scripts/lib/fleet_protocol.py:317-326`).
- `status` 2xx und ein Repo-Client eines `approved`-Repos steht auf `paused`: `request_stop()` und, erst nachdem alle seine Threads beendet sind, ein neuer `FleetClient` mit gemeldeter `instance_id`, höchstens einmal je Repo und Durchlauf (also nie schneller als `check_interval`), gestaffelt wie jeder Start. Anlass: Nach Server-Rollback und erneutem Upgrade bliebe die 401-Pause sonst bestehen, weil sich die Token-Datei nicht ändert. Widerrufene oder nicht gebundene Instanzen erhalten 403, nicht 401, und sind nicht betroffen.
- Jeder andere Status (0 bei Netz/Pin, 400, 409, 429, 5xx, 403/404 mit anderem Code): laufende Clients bleiben, Wiederholung mit Backoff.
- `host_request` läuft in einem eigenen Daemon-Thread; der Hauptablauf wartet nur auf das Stopp-Signal und schreibt `health.json`. Ein nicht antwortender Hub verzögert weder Exit noch `health.json` (AC-17).
- Clients starten im Abstand von 1 s. Der Server erlaubt 8 unauthentisierte Verbindungen je Quell-IP (`scripts/fleet-server.py:1295`).
- Ein unerwarteter Fehler in einem Repo wird dort gefangen (`internal_error`); die übrigen laufen weiter.
- Geloggt werden nur Änderungen von Zustand oder Code.

**Beide Wege für dasselbe Repo (E-1).** Admin-Client und Connector nutzen verschiedene Zugänge und würden zwei Instanzen erzeugen. Deshalb startet der Connector bei `fleet.enabled: true` keinen Client (`repo_client_conflict`); der Code steht in der Host-Ansicht des Hubs. Der Admin-Client startet nur bei `enabled: true` (`scripts/lib/fleet_client.py:159`). `fleet.allow-remote-write` allein startet ihn nicht.

### IC-4 Änderungen an `scripts/lib/fleet_client.py`

```python
class FleetClient:
    def __init__(self, root: Path, settings: FleetSettings, *,
                 write_handlers: Mapping[str, WriteHandler] | None = None,
                 audit: fleet_protocol.AuditLog | None = None,
                 state_dir: Path | None = None,        # default: <root>/.meta-viz
                 host_managed: bool = False,
                 instance_id: str | None = None,       # sent as X-Fleet-Instance
                 status_extra: Mapping[str, str] | None = None,  # owner, org, host, repo
                 wait_interval: float | None = None) -> None: ...
    def request_stop(self) -> None: ...                # never blocks
    def join(self, deadline: float) -> bool: ...       # True if no thread is alive
    def connection_status(self) -> dict[str, str | None]: ...  # state, last_ok
    def host_request(self, body: Mapping[str, Any]) -> HostReply: ...  # POST /v1/host/repos

@dataclass(frozen=True)
class HostReply:
    status: int                      # HTTP status; 0 = no response
    code: str                        # error.code, or token_missing, insecure_token_file,
                                     # token_unreadable, paused, network, pin_mismatch
    data: Mapping[str, Any] | None   # parsed body
```

- `settings.token_file` ist im Connector die Host-Token-Datei. `load_fleet_settings` wird nicht aufgerufen; `allow_remote_write` ist `False`.
- `host_managed=True` ohne `state_dir` oder mit `write_handlers` löst `ValueError` aus.
- Mit `host_managed=True` legt schon der Konstruktor `state_dir` mit 0700 an.
- `REVOKED_CODES` bekommt `host_revoked`.
- `stop()` bleibt unverändert (1 s je Thread, für viele Clients ungeeignet).

Zustände: `starting`, `connected` (2xx), `retrying` (Netz-, Pin-, HTTP-Fehler), `inert` (Token-Datei fehlt, leer, unsicher, nicht lesbar), `paused` (401), `revoked` (403 mit Code aus `REVOKED_CODES`, Endzustand). `paused` und `revoked` setzt jeder Thread, die übrigen nur der Heartbeat-Thread. Solange die 401-Pause gilt, setzt `_check_pause` bei jedem Aufruf erneut `paused`: Ein gleichzeitig laufender Request des anderen Threads (2xx oder Fehler) kann den Zustand sonst mit `connected` oder `retrying` überschreiben, und der Neustart aus IC-3 bliebe aus. `last_ok` ist die Zeit des letzten `/v1/heartbeat` mit 2xx.

**Host-Kanal.** `host_request` wirft keine Transportfehler, setzt nicht das Stopp-Signal und schreibt keinen Widerrufsstatus. Weil dort keine Threads laufen, setzt es Zustand und `last_ok` selbst: 2xx → `connected` und `last_ok` = jetzt; Token-Fehler → `inert`; 401 → `paused`; 403 `host_revoked`/`enroll_expired` → `revoked`; alles andere → `retrying`.

**401-Pause (alle Clients, auch ohne `host_managed`; Fehlerbehebung).** Heute merkt `_pause()` die mtime zum Zeitpunkt der Antwort (`scripts/lib/fleet_client.py:449-453`) und `_check_pause` wartet auf eine neuere (`:443-448`). Wird die Token-Datei während eines Requests ersetzt und nutzt ein anderer Client das neue Token zuerst, verwirft der Server das alte (`scripts/fleet-server.py:230-235`); der 401 pausiert dann auf der mtime der neuen Datei dauerhaft. Neu: Der Client merkt je Request die mtime, die er **vor** dem Lesen des gesendeten Tokens sah. Bei 401 und inzwischen anderer mtime: keine Pause, der Request wird sofort einmal mit dem neuen Token wiederholt. Sonst Pause, bis die mtime von der gemerkten abweicht.

`host_managed=True` bedeutet:

| Punkt | Verhalten | Befund |
|---|---|---|
| Aktivierung | Connector-Config aktiviert (E-6). Kein `/v1/deregister` wegen der Repo-Config (heute `:462`, `:521`). | F-25 |
| Modellkatalog | `model_catalog` entfällt. Kein Runtime-Probe, keine URL aus dem Repo, kein Abruf von models.dev. | F-33 |
| Config lesen | Safe-YAML über IC-5. **Nie `load_config` auf eine Repo-Config.** | F-33 |
| Schreibwege | `allow_remote_write` immer `false`, kein Thread `fleet-write` | F-24 |
| Dateizugriff | im Repo ausschließlich über IC-5 | F-34 |
| Repo-Werte | `project.name`, `project.prefix`, `ai-providers` nur als Strings | — |
| Extremwerte | Kein Wert aus einer Repo-Datei bricht den Heartbeat ab. Jede Exception beim Lesen oder Umwandeln zählt als nicht vorhanden, auch `RecursionError` (tief verschachteltes `sync-status.json`; heute fängt `read_last_sync` nur `OSError` und `ValueError`, `scripts/lib/fleet_client.py:745-746`) und `OverflowError` (Zeitstempel am Rand des Wertebereichs `:782`, mtime `:756`). `exit_code` außerhalb von 32 Bit mit Vorzeichen wird `null`. Einzelne Surrogates in Strings des Status ersetzt der Client. Für alle Antworten, auch das `get-config`-Ergebnis, kodiert der Server in `_reply` mit `.encode("utf-8", "replace")` (`ensure_ascii=False` bleibt). Heute kodiert er strikt (`scripts/fleet-server.py:1076-1077`): Ein Surrogate, vom Client als `\udxxx`-Escape gesendet, lässt die ganze Antwort scheitern, etwa die Instanzliste. | — |
| Token nicht lesbar | `OSError` ergibt `inert` (`token_unreadable`) | — |

Warum kein `load_config`: Bei einem `family:`-Block startet es `git rev-parse` in einem vom Repo bestimmten Verzeichnis (`scripts/lib/family.py:156`), kann mit `sys.exit` enden und setzt prozessweiten Zustand. Ohne `host_managed` bleibt der Client bis auf die 401-Regel unverändert.

### IC-5 Lesen im Repo: `scripts/lib/fleet_repo_io.py` (neu)

```python
@dataclass(frozen=True)
class RepoFile:
    data: bytes
    mtime: float   # from the same fstat as the checks

def read_repo_file(root: Path, relative: str, *, tail_bytes: int | None = None) -> RepoFile | None: ...
def read_repo_yaml(data: bytes) -> Mapping[str, Any] | None: ...
```

Öffnen (Vorbild `read_secret_file`): `root` mit `O_DIRECTORY`; jede Zwischenkomponente mit `O_DIRECTORY|O_NOFOLLOW` und `dir_fd`; die Datei mit `O_NOFOLLOW|O_NONBLOCK`; `fstat` auf diesem Deskriptor (reguläre Datei, `st_nlink == 1`). Ohne `tail_bytes` höchstens 1 MiB, sonst die letzten `tail_bytes` Bytes; `0` liefert nur `mtime`.

`None` bei fehlender Datei, Symlink in irgendeiner Komponente, Nicht-Datei, Hardlink, Überschreiten des Limits und jedem `OSError`. Der Grund wird einmal je Pfad geloggt, ohne Inhalt. Text wird mit `errors="replace"` dekodiert; jeder Parserfehler zählt als nicht vorhanden.

`read_repo_yaml` prüft vor dem Konstruieren die Parser-Ereignisse und liefert `None` bei Alias, mehr als 32 Ebenen, mehr als 20 000 Knoten, typisierbarem Skalar über 4096 Zeichen (PyYAML wandelt `1:1:1:…` quadratisch in eine Zahl; gemessen 320 KB etwa 9 s), Parserfehler oder Wurzel ungleich Mapping. Danach `yaml.safe_load`.

| Zugriff (`host_managed`) | Ziel | Zweck |
|---|---|---|
| `stat`, `access`, `flock` | `root` | IC-3 |
| `lstat` | `.agent-meta`, `.git` | IC-3, IC-12 |
| Datei bis 1 MiB | `.git/config` | `owner`/`org` (IC-15); nur die geprüften Labels verlassen den Prozess |
| Datei bis 1 MiB | `.meta-config/project.yaml` | IC-3, Status, `get-config`, Diagnose |
| Tail 64 KiB | `sync.log`, `.meta-viz/admin-server.log` | `get-logs` |
| `tail_bytes=0` | `sync.log`, `.meta-viz/admin-server.log`, `scripts/sync.py`, `.agent-meta/scripts/sync.py` | `last_sync`-Fallback, Diagnose |
| Datei bis 1 MiB | `.meta-viz/sync-status.json`, `agent-meta-version`, `.agent-meta/VERSION`, `VERSION` | Status, Diagnose |

`get-logs` liest nur diese Dateien, ohne eigenen Puffer (E-11). `get-config` liefert `sha256` und Inhalt aus denselben Bytes; nicht lesbar ergibt `error/internal_error`. Allowlist und Redaktion bleiben (Basis-Spec IC-3).

### IC-6 Lokaler Zustand und Healthcheck

`run` schreibt mindestens alle 10 s atomar `<state-dir>/health.json` (0600):

```json
{"written_at": "2027-01-01T12:00:00Z", "heartbeat_interval": 30,
 "hub": {"state": "connected", "code": null, "last_ok": "2027-01-01T11:59:40Z"},
 "repos": {"repo-a": {"state": "connected", "code": null, "last_ok": "2027-01-01T11:59:41Z",
                      "instance_id": "inst_0000000000000000"}}}
```

Repo-Zeile, erste zutreffende:

| Lage | `state` | `code` |
|---|---|---|
| Client läuft und ist `inert` | `inert` | `token_missing`, `insecure_token_file`, `token_unreadable` |
| Client läuft, `project.yaml` nicht lesbar | aus `connection_status` | `config_unreadable` |
| Client läuft | aus `connection_status` | `null`, bei Layout-Hinweis `layout_unsupported` |
| Lokale Prüfung schlägt fehl | `error` | IC-3-Code |
| Hub meldet `revoked` | `revoked` | `null` |
| Hub meldet `pending` | `pending` | `null` |
| Hub meldet `rejected` (IC-9) | `error` | `repo_limit` |
| noch nicht geprüft oder gestartet | `starting` | `null` |

`hub.state` und `hub.last_ok` kommen aus `connection_status()` des Host-Clients (IC-4): `starting`, `connected`, `retrying` (auch `server_unsupported`), `inert` (Token-Datei), `paused`, `revoked`. Das Schreiben von `health.json` hängt nicht am Hub: `host_request` läuft im eigenen Daemon-Thread (IC-3).

`health` endet mit Exit 0, wenn die Datei höchstens 60 s alt ist und `hub.last_ok` höchstens 2,5 × `heartbeat_interval` alt ist; sonst Exit 1. Einzelne Repos, auch `pending`, machen den Container nicht ungesund.

### IC-7 Container (`deploy/fleet/docker-compose.connector.yml`, neu)

- Kein neues Image; das Fleet-Image enthält `scripts/`. Compose überschreibt `command` und `healthcheck`.
- `read_only: true`, `tmpfs: /tmp`, `no-new-privileges`, `cap_drop: [ALL]`, keine `ports`, kein `docker.sock`.
- `cap_drop: [ALL]` fehlt heute auch beim Server (`docker-compose.fleet.yml`, F-23) und wird dort mit ergänzt.
- `user: "<uid>:<gid>"`: liest die Repos; ihr gehören Token-Datei (0600) und State-Verzeichnis (0700).
- Je Repo ein Bind-Mount nur lesend mit `create_host_path: false`; Token-Verzeichnis und Config nur lesend. Nur `/data` (State) ist beschreibbar; das Image deklariert `VOLUME ["/data"]`.
- `stop_grace_period: 20s`, `mem_limit: 512m`, `restart: unless-stopped`, Healthcheck mit `start_period: 90s` (Entwurfswerte).

Fehlt beim Start eine Mount-Quelle, startet der Container nicht. Nachträglich angelegte oder ersetzte Verzeichnisse erscheinen erst nach dem Neuerzeugen.

### IC-8 Host-Credential: Datenmodell und Lebenszyklus (Server)

Neu: `scripts/lib/fleet_hosts.py` und `<state-dir>/hosts.json` (0600, atomar wie die Registry). Eine eigene Datei, weil die Registry nur `instances` zurückschreibt (`scripts/fleet-server.py:335`): Ein älterer Server würde einen neuen Schlüssel beim Speichern verlieren. `hosts.json` ignoriert er.

```json
{"schema": "fleet-hosts-v1", "hosts": {"host_0000000000000000": {
  "name": "host-a", "state": "active",
  "token_hash": "sha256:<64 hex>", "pending_token_hash": null, "pending_until": null,
  "issued_at": "…", "enroll_deadline": "…", "enrolled_at": "…",
  "revoked_at": null, "revoked_by": null,
  "last_seen": "…", "session": "<16 hex>", "past_sessions": [], "conflict_at": null,
  "reported_name": "host-a",
  "repos": {"repo-a": {"state": "approved", "code": null, "first_seen": "…"}}}}}
```

Registry-Eintrag einer Host-Instanz: die bisherigen Felder plus `host_id` und `repo_key`; `token_hash: null`, `enroll_deadline: null`, `name: "<host>/<repo>"`. Ein älterer Server bewahrt die Zusatzfelder, kann die Instanz aber nicht authentisieren (leerer Hash, `scripts/lib/fleet_protocol.py:74`).

| Vorgang | Regel |
|---|---|
| Ausstellen | Admin über IC-10. `new_token()` (Präfix `amf_`, damit die vorhandene Redaktion greift, `scripts/lib/redaction.py:97`). Gespeichert wird nur der Hash. Zustand `issued`, Deadline 24 h. `name` eindeutig unter Hosts, die weder `revoked` noch `expired` sind (O-4). |
| Erstnutzung | erster gültiger `POST /v1/host/repos` → `active`. Nach der Deadline `expired`. |
| Abgelaufener Host | Endzustand wie `revoked`: Er zählt nicht gegen die 64 Hosts und gibt seinen Namen frei (O-4). `rotate` → 403 `enroll_expired` (wie bei Instanzen, `scripts/fleet-server.py:294`). Er hat nie Repos gemeldet, also weder Repo-Einträge noch Instanzen. Abläufe werden vor dem Zählen und vor der Namensprüfung angewandt. Ein neuer Host gleichen Namens hat eine neue `host_id` und ein neues Token; das alte Token bleibt an den alten Eintrag gebunden (403 `enroll_expired`, nach dessen Löschen 401) und erreicht den neuen Host nie (IC-9). |
| Scope | nur `/v1/*`: die Host-Route und die Instanz-Routen der **eigenen** freigegebenen Instanzen. Kein `/api/*`, kein `/v1/deregister`. |
| Ablage am Host | eine Datei 0600 außerhalb der Repos |
| Rotation | wie Basis-Spec IC-10: Grace-Fenster oder `immediate`; erste Nutzung des neuen Tokens verwirft den alten. Mehrere Clients teilen die Datei, deshalb die 401-Regel aus IC-4. Bei verlorenem Credential: sofort `immediate` rotieren, nicht widerrufen. |
| Ein Request, zu viele Namen | mehr als 64 Einträge in einem `POST /v1/host/repos` → 400 `schema_invalid` (IC-9) |
| Widerruf ganzer Host | Host `revoked` (Tombstone mit Hash); alle seine Instanzen `revoked`. Neuer Zugang ist ein neuer `host_id` mit neuen Freigaben. |
| Widerruf eines Repos | Instanz `revoked`, `repos[name].state = "revoked"`. Der Host meldet den Namen weiter und bleibt `revoked`, bis ein Admin neu freigibt (neue `instance_id`). |
| Repo aus der Config entfernt | kein Widerruf, Instanz `offline`; wieder eingetragen → dieselbe Instanz |
| Obergrenzen | 64 Repos je Host (gezählt werden nicht widerrufene Einträge), 64 Hosts, die weder `revoked` noch `expired` sind (D-3, geändert durch O-4); höchstens 256 Host-Einträge in `hosts.json` (O-4); 256 nicht widerrufene Instanzen in der Registry (`scripts/fleet-server.py:61`), insgesamt höchstens 1024 Einträge (Tombstones eingeschlossen) |

**Grenze 64 Repos je Host (O-3).** Zuerst werden nicht mehr gemeldete `pending`-Einträge gelöscht. Dann werden unbekannte Namen in Request-Reihenfolge als `pending` angelegt, solange weniger als 64 nicht widerrufene Einträge bestehen. Jeder weitere unbekannte Name wird nicht angelegt und allein abgelehnt (`repo_limit`, IC-9); der Request bleibt 200, alle anderen Repos laufen normal weiter. Einen Platz schafft der Admin, indem er einen alten Namen widerruft (`repos/revoke`); der nächste Durchlauf legt den neuen Namen dann an. Die Grenze gilt auch bei der Freigabe: `repos/approve` eines widerrufenen Eintrags bei 64 nicht widerrufenen ergibt für diesen Namen `repo_limit` in `results`.

**Löschen von Host-Einträgen (O-4).** Wird beim Ausstellen die Grenze von 256 Einträgen erreicht, löscht der Server die ältesten `revoked`- oder `expired`-Einträge, bis der neue hineinpasst; maßgeblich ist der Zeitpunkt des Widerrufs oder Ablaufs (Setzung). Gelöscht wird erst, wenn Name und 64er-Grenze geprüft sind. Löschen und neuer Eintrag werden in einem Schreibvorgang gespeichert; scheitert er, wird beides zurückgenommen (500 `storage_error`). Da höchstens 64 Hosts weder `revoked` noch `expired` sind, gibt es immer Löschbare. Vor dem Löschen eines Eintrags sind alle seine Instanzen in der Registry widerrufen **und gespeichert**; schlägt das fehl, wird nichts gelöscht und das Ausstellen endet mit 500 `storage_error`. Die widerrufenen Instanzen bleiben nach ihrer eigenen Regel (1024) bestehen; ihre Zeile zeigt `host: null`. Ein Token eines gelöschten Hosts erhält 401 `invalid_token` statt 403.

**256er-Grenze.** Heute zählen Tombstones mit (`scripts/fleet-server.py:187`) und nichts wird gelöscht. Neu zählen beim Ausstellen und Freigeben nur Einträge, die weder `revoked` noch `expired` sind: für widerrufene Host-Instanzen (D-4; der Widerruf steht auch in `hosts.json`) und für Einträge mit eigenem Token (N-4). Neu: Beim Widerruf wird der letzte Statusbericht (`status`) auf `null` gesetzt; `state: revoked` und Token-Hash bleiben, der Client erhält weiter 403. Die Registry fasst höchstens 1024 Einträge insgesamt; wird diese Grenze beim Ausstellen oder Freigeben erreicht, löscht der Server die ältesten widerrufenen oder abgelaufenen Einträge. Nach dem Löschen erhält ein Client mit eigenem Token 401 (Pause) statt 403, eine Host-Instanz 403 `instance_not_bound`. `fleet-instances-v1` `maxItems` steigt von 256 auf 1024. 64 Hosts mit je 64 Repos sind nicht erreichbar: Die 256 gelten für alle zusammen.

**Schreiblast.** `last_seen` in `hosts.json` wird wie Heartbeats höchstens alle 60 s persistiert (`scripts/fleet-server.py:333`); Zustandswechsel und eine neue `session` sofort.

**Repo-Beitritt (N-1: Host meldet, Admin gibt frei).** Der Host meldet Namen; unbekannte werden `pending` in `hosts.json`, **nicht** in der Registry. Erst die Freigabe (IC-10, auch mehrere in einem Aufruf) legt die Instanz an. So legt ein gestohlener Zugang keine Instanzen an. Nicht mehr gemeldete `pending`-Einträge werden gelöscht.

`fleet-server.py rotate-token` lehnt Host-Instanzen mit `host_managed_instance` ab. Für Host-Instanzen über `/api/instances/<id>/…`: `rotate` → 409 `host_managed_instance`; `revoke` wirkt wie `repos/revoke` (beide Dateien). `revoke` wirkt sonst wie bisher. `list` wird strikt lesend, weil es neben dem laufenden Server läuft: Heute prüft `cmd_list` kein `serve.lock` (`scripts/fleet-server.py:1552-1554`), `Registry.__init__` entfernt Temp-Dateien (`:173`) und `instances_view` kann beim Ablaufen speichern und auditieren (`:451-452`). Neu: `list` öffnet die Registry ohne Aufräumen, Speichern, Audit und Abgleich; Abläufe gelten nur in der Ausgabe. Offline funktioniert `list` auch ohne vorhandenes State-Verzeichnis, ohne es anzulegen (`Registry.__init__` ruft sonst `ensure_state_dir`). Ein vorhandenes State-Verzeichnis mit Group- oder Other-Bits lehnt `list` weiter mit Exit 2 ab (heute `scripts/fleet-server.py:128-131`): Nur das Anlegen entfällt, nicht die Prüfung.

### IC-9 Wire-Protokoll für Hosts

Neue Route, Auth `Authorization: Bearer <Host-Token>`:

```text
POST /v1/host/repos
{"schema": "fleet-host-repos-v1", "host": "host-a", "session": "<16 hex>",
 "repos": [{"name": "repo-a", "code": null}]}
→ 200 {"server_time": "…", "repos": [{"name": "repo-a", "state": "approved", "instance_id": "inst_…"}]}
```

Request: `code` ist `null` oder ein IC-3-Code. Höchstens 64 Einträge, Namen nach dem Muster aus IC-2; doppelte Namen → 400 `schema_invalid`.

Antwort: `state` ist `pending`, `approved`, `revoked` oder `rejected` (Setzung). `rejected` trägt `code: "repo_limit"` und keine `instance_id`: Der Name ist unbekannt und der Host hat schon 64 nicht widerrufene Einträge (IC-8, O-3). Er wird nicht gespeichert und erscheint deshalb nicht in der Host-Ansicht, sondern in `health.json` (IC-6).

```json
{"name": "repo-neu", "state": "rejected", "code": "repo_limit"}
```

Instanz-Routen (`enroll`, `heartbeat`, `poll`, `ack`): Host-Token plus Header `X-Fleet-Instance: inst_…`.

| Prüfung | Antwort |
|---|---|
| Token passt zu keinem Host | 401 `invalid_token` |
| Host widerrufen oder abgelaufen | 403 `host_revoked` / `enroll_expired` |
| Instanz unbekannt oder gehört nicht zu diesem Host | 403 `instance_not_bound` (eine Antwort für beides) |
| Instanz widerrufen | 403 `instance_revoked` |

Ohne den Header gilt der bisherige Weg mit Instanz-Token. Die Host-Identität kommt ausschließlich aus dem Token, nie aus dem Body. Ein Host kann deshalb weder fremde Instanzen benutzen noch unter fremdem Server-Namen erscheinen. Erfolgreiche Host-Anfragen rufen `auth_ok` wie Instanz-Anfragen (Pre-Auth-Zähler).

**Doppelte Nutzung eines Host-Credentials.** `session` ist je Prozessstart zufällig. Taucht eine bereits abgelöste `session` erneut auf (A, B, A), setzt der Server `conflict_at`, auditiert `host_conflict` und zeigt die Warnung an Host und Zeilen. Gemerkt werden die letzten 4. Ein normaler Neustart löst nichts aus. Gesperrt wird nicht automatisch. Gelöscht werden `conflict_at` und `past_sessions`, sobald das alte Token ungültig ist (erste Nutzung des neuen, Ablauf der Grace-Zeit oder `immediate`).

### IC-10 Admin-Endpunkte (`scripts/lib/fleet_admin.py`, neu)

`RegistryError`, `_HttpError`, `_Principal`, `reject_cross_origin`, `write_token_matches`, `_iso_from_epoch` und `_parse_iso` ziehen aus `fleet-server.py` nach `scripts/lib/fleet_common.py` (neu, nur Stdlib). `fleet-server.py` importiert sie unter gleichem Namen; `fleet_admin.py` und `fleet_hosts.py` importieren nie das Servermodul.

| Methode, Pfad | Body | Antwort |
|---|---|---|
| `GET /api/hosts` | — | Hosts mit Repos, Zuständen, Codes, Konflikt; nie Token oder Hash |
| `POST /api/hosts` | `{name, enroll_hours?}` | 201 `{host_id, token, enroll_deadline, fingerprint?}` |
| `POST /api/hosts/<id>/rotate` | `{immediate?, grace_hours?}` | `{token}` |
| `POST /api/hosts/<id>/revoke` | `{}` | `{state: "revoked"}` |
| `POST /api/hosts/<id>/repos/approve` | `{names: [...]}` | `{results: [{name, instance_id \| error}]}` |
| `POST /api/hosts/<id>/repos/revoke` | `{names: [...]}` | wie oben; bei `pending` ist das die Ablehnung |
| `POST /api/instances` | `{name, enroll_hours?}` | 201 `{instance_id, token, enroll_deadline}` |
| `POST /api/instances/<id>/rotate` | `{immediate?, grace_hours?}` | `{token}` |
| `POST /api/instances/<id>/revoke` | `{}` | `{state: "revoked"}` |

Für Host-Instanzen über `/api/instances/<id>/…`: `rotate` → 409 `host_managed_instance`; `revoke` wirkt wie `repos/revoke` (beide Dateien).

HTTP-Status der neuen und erstmals über HTTP erreichbaren Codes. Jeder steht in `ERROR_STATUS`, sonst antwortet der Server mit 400 (`scripts/fleet-server.py:96-104`, `:731`):

| Code | Status |
|---|---|
| `invalid_arguments`, `name_invalid` | 400 |
| `admin_disabled`, `host_revoked`, `instance_not_bound` | 403 |
| `unknown_host` (unbekannte `host_id`) | 404 |
| `name_conflict`, `registry_full` (auch die Grenze von 64 Hosts, die weder `revoked` noch `expired` sind), `host_managed_instance` | 409 |
| `unsupported_media_type` | 415 |
| `rate_limited` | 429 |
| `storage_error` | 500 |

In den Sammelrouten stehen Fehler je Name in `results`, die Antwort ist 200. `/v1/deregister` mit Host-Token und Instanz-Header → 409 `host_managed_instance`.

Schutz:

| Punkt | Regel |
|---|---|
| Authentisierung | `_api_principal` wie bisher; Level 3 (Admin) auch für `GET /api/hosts` |
| Zweiter Faktor | jeder `POST` braucht `X-Fleet-Write-Token`; ohne konfiguriertes Write-Token antworten alle `POST` mit 403 `admin_disabled` (N-3) |
| CSRF / Origin | `reject_cross_origin` gilt schon für jeden `POST /api/*` (`scripts/fleet-server.py:813`); zusätzlich `Content-Type: application/json`, sonst 415 |
| Einmalanzeige | Klartext nur in dieser Antwort (`Cache-Control: no-store` setzt `_reply` immer). UI hält ihn nur im Speicher und löscht ihn beim Verlassen. Antwort verloren → rotieren. |
| Eingaben | `enroll_hours` und `grace_hours`: int 1–168, Default 24. `name`: bei `POST /api/hosts` Muster `host.name` (IC-2), bei `POST /api/instances` 1–100 Zeichen. Verstoß → 400 `invalid_arguments`. |
| Rate-Limit | 30 ändernde Admin-Aufrufe je 60 s serverweit (Entwurfswert), dann 429 `rate_limited`. Gezählt wird vor der Write-Token-Prüfung, also auch jeder Fehlversuch. Die `revoke`-Routen weist das Limit nie ab. Eine Sammelfreigabe zählt als einer. Rest: Über `revoke` bleibt das Raten ungebremst; das Write-Token muss zufällig erzeugt sein. |
| Audit | Ereignisse `issue`, `rotate_start`, `revoke`, `host_issue`, `host_rotate`, `host_revoke`, `host_delete` (automatisches Löschen nach IC-8, O-4; `actor` `server`), `host_repo_pending`, `host_repo_approve`, `host_repo_revoke`, `host_conflict`, `admin_denied`; `actor` und bei OIDC der gekürzte Subject-Hash im `detail`, auch beim Widerruf; nie Token |
| Audit-Flut | Das Log behält nach der Rotation nur die letzten 1000 Zeilen (`scripts/lib/fleet_protocol.py:298-299`). Vom Host auslösbare Ereignisse sind deshalb begrenzt: `host_repo_pending` höchstens eine Zeile je Host in 60 s (Fenster wie `_AGGREGATE_WINDOW`) (Setzung); `host_conflict` nur, wenn `conflict_at` neu gesetzt wird; `enroll` für Host-Instanzen nur beim ersten Mal (heute bei jedem Aufruf, `scripts/fleet-server.py:260`). Rest: Über viele Stunden kann ein gestohlenes Host-Token ältere Zeilen trotzdem verdrängen. |
| Gleichzeitigkeit | Änderungen laufen im Serverprozess unter einem gemeinsamen Lock und speichern vor der Antwort. `issue-token`, `rotate-token` und `revoke` der Offline-CLI verlangen weiter einen gestoppten Server (`serve.lock`); `list` nicht (IC-8). |
| Speicherfehler | Ausstellen, Rotieren, Freigeben: Änderung zurücknehmen, 500, kein Token. Widerruf: bleibt im Speicher wirksam, Antwort 500 `storage_error`; eine Wiederholung speichert erneut (heute kehrt `revoke` bei `revoked` ohne Speichern zurück, `scripts/fleet-server.py:319-322`). Bis ein Speichern gelingt, geht der Widerruf bei einem Neustart verloren. |
| Dateireihenfolge | Widerruf: erst `hosts.json`, dann Registry. Freigabe: erst Registry, dann `hosts.json`. Abgleich beim Laden je (`host_id`, `repo_key`): Gibt es eine nicht widerrufene Instanz, zählt nur sie, ältere widerrufene bleiben unbeachtet. Steht `hosts.json` auf `revoked` (Host oder Repo), wird diese Instanz widerrufen, sonst wird der Eintrag `approved`. Gibt es nur widerrufene Instanzen, wird ein `approved`-Eintrag `revoked`; `pending` bleibt. Gibt es gar keine Instanz (etwa Registry aus älterem Stand zurückgespielt), wird ein `approved`-Eintrag `pending` und braucht eine neue Freigabe (Setzung, abgeleitet aus N-1); `revoked` bleibt. |
| Akteur und Reihenfolge | `Registry.issue` und `rotate` schreiben heute fest `actor="cli"` und auditieren `ok` vor dem Speichern (`scripts/fleet-server.py:204-206`, `:304-307`). `revoke` nimmt nur den Akteur und schreibt kein `detail` (`:310`, `:326`). Neu: Akteur und `detail` (Subject-Hash) als Parameter aller ändernden Methoden einschließlich `revoke`, `revoke_instance` und der Host-Methoden; Audit `ok` erst nach dem Speichern. |

**Wirkung eines Widerrufs auf laufende Verbindungen.** Wirksam machen und persistieren, dann (auch bei Speicherfehler) die Kommando-Queue der Instanz verwerfen und ihren offenen Long-Poll mit 204 beenden. Der nächste Request erhält 403. Das gilt auch für `/v1/deregister`. Alle Widerrufswege im laufenden Server gehen dafür über `FleetHTTPServer.revoke_instance(instance_id, by)`. Der Broker sperrt die widerrufene `instance_id` für die Laufzeit des Prozesses: Er nimmt für sie nichts mehr an (403 `instance_revoked`) und stellt nichts mehr zu. Ohne Sperre kann ein gleichzeitig abgesetztes Kommando, dessen Zustandsprüfung vor dem Widerruf lag, danach eingereiht und von einem schon authentisierten Poll abgeholt werden. IDs werden nie wiederverwendet. Verworfene Kommandos (`queued`, `delivered`) werden `expired`; das heißt **Ergebnis unbekannt**, nicht „nicht ausgeführt“ (ein `delivered`-Kommando kann beim Client schon laufen). So endet ein wartender Dashboard-Aufruf sofort; `accepted` bleibt und endet wie bisher mit `command_timeout`. Neue Kommandos an widerrufene Instanzen werden mit 403 `instance_revoked` abgelehnt. Heute prüft der Lesepfad den Zustand nicht (`scripts/fleet-server.py:984-990`). Das wirkt schon jetzt: `/v1/deregister` widerruft im laufenden Server (`:786-788`), und solange die Liveness nicht `offline` ist, wird ein Lesekommando noch eingereiht.

**#1718** (Helfer für Token-Ausgabe und Anbindung, laut Audit offen) kann auf diesen Endpunkten aufsetzen; die Endpunkte ersetzen den Serverstopp, nicht den Helfer.

### IC-11 Status-Felder, Identität, Gruppierung

Additive, optionale Felder in `fleet-status-v1` (Strings, maxLength 64): `owner`, `org`, `host`, `repo`. Ein älterer Server ignoriert sie (`_validate` prüft nur bekannte Eigenschaften, `scripts/lib/fleet_protocol.py:276`).

**Identität.** Eine Host-Instanz ist `(host_id, repo_key)`; `repo_key` ist `repos[].name`. Dasselbe Repo auf zwei Servern ergibt zwei Instanzen und keinen Konflikt. `project.name` bleibt reine Anzeige. Umbenennen eines Eintrags ist eine neue Identität (`pending`).

**`name_mismatch`** (E-12):

- Host-Instanz: wahr, wenn `status.host` vom Host-Namen des Credentials oder `status.repo` vom `repo_key` abweicht. `status.name` wird nicht verglichen.
- Instanz mit eigenem Token: unverändert.
- Auch `Registry.enroll` vergleicht heute `name` mit dem gemeldeten Namen (`scripts/fleet-server.py:249-250`). Für Host-Instanzen entfällt dieser Vergleich, sonst steht bei jedem Start `name_mismatch` im Audit.

**Echte Konflikte** bleiben: doppelter Name in einer Config (Startfehler), doppelter Pfad, zwei Connectoren auf demselben Verzeichnis (`repo_in_use`, nur auf demselben Host), zwei Nutzer eines Host-Credentials (`host_conflict`), Admin-Client und Connector für ein Repo (`repo_client_conflict`), zwei Hosts gleichen Namens, die weder `revoked` noch `expired` sind (bei Ausstellung abgelehnt).

**API.** Jede Zeile in `fleet-instances-v1` bekommt zusätzlich `host` (`{id, name, conflict}` oder `null`) und `repo` (`repo_key` oder `null`). Ist der Host-Eintrag gelöscht (IC-8), ist `host` `null`.

**UI (`docs/ui/fleet-ui.html`).**

- Instanzliste gruppiert Besitzer → Organisation → Server → Repo (N-5). Ein fehlender `owner` erscheint als „ohne Angabe“. Die Ebene Organisation ist optional: Ohne `org` entfällt sie (Besitzer → Server → Repo), auch neben Repos desselben Besitzers mit `org`. Server ist `host.name`, ersatzweise „ohne Angabe“.
- Bereich „Hosts“: Zugang ausstellen (Einmalanzeige), Repos gesammelt freigeben, widerrufen, Prüfcodes und Konfliktwarnung. Nutzt das vorhandene Write-Token-Feld. Nach 403 `insufficient_role` auf `GET /api/hosts` wird die Abfrage nicht wiederholt, bis ein neues Token gespeichert wird; sonst füllt jeder Poll von Nicht-Admins das Audit.
- Detailansicht: Button „Diagnose“, nur bei Host-Instanzen.

`owner`/`org` stammen aus Connector-Config oder Git-Remote (IC-15), sind Selbstauskunft und keine Berechtigung. Sie sind nie Teil von Identität, Freigabe, Rechten oder Pfaden. Die Herkunft (Config oder Remote) wird nicht mitgemeldet, weil keine Entscheidung davon abhängt (Setzung).

### IC-12 Diagnose-Kommando `get-diagnostics`

Neues **Lesekommando**: in `READ_COMMANDS` und im `fleet-command-v1`-Enum. Rolle Operator, kein Write-Token, keine Nonce, `args` leer. Logik in `scripts/lib/fleet_diagnostics.py`; Handler nur für `host_managed`. Der Admin-Client quittiert `rejected/unknown_command`.

| `id` | Prüfung | mögliche Codes |
|---|---|---|
| `repo_dir` | Verzeichnis vorhanden und lesbar | `repo_missing`, `repo_unreadable` |
| `project_config` | `project.yaml` lesbar und parsebar (IC-5) | `config_unreadable` |
| `project_fields` | `project.name` String, `ai-providers` Liste von Strings | `fields_missing` |
| `sync_entry` | `scripts/sync.py` oder `.agent-meta/scripts/sync.py` als Datei vorhanden; `.agent-meta` kein Link, `.git` keine Datei | `agent_meta_missing`, `layout_unsupported` |
| `version` | eine der drei Versionsdateien | `version_unknown` |
| `last_sync` | `sync-status.json`, sonst mtime von `sync.log` | `no_sync_record`, `last_sync_failed` |
| `log_sources` | welche Logquellen lesbar sind | `no_logs` |
| `fleet_block` | Zustimmung `allow-remote-write` (ja/nein), Admin-Client aktiviert | `repo_client_conflict` |

Ergebnis:

```json
{"schema": "fleet-diagnostics-v1", "checked_at": "…", "overall": "warn",
 "checks": [{"id": "version", "status": "warn", "code": "version_unknown", "detail": "no version file"}]}
```

`status`: `ok`, `warn`, `fail`, `skip`; `overall` ist das Schlechteste ohne `skip`. `fail` bei `repo_*`, `config_unreadable`, `agent_meta_missing`, `layout_unsupported`, `last_sync_failed`, sonst `warn`.

**Grenzen.** Höchstens 32 Prüfungen, `detail` ≤ 200 Zeichen, Ergebnis ≤ 16 KiB. `detail` ist ein fester Text, ergänzt höchstens um Version oder Exit-Code, nie um Dateiinhalt. Die Diagnose ersetzt `validate` nicht: keine Schema-Validierung, keine Drift-Prüfung generierter Dateien, keine Aussage, ob ein Sync gelingen würde. Sie läuft nur für eine verbundene Instanz; lokale Fehler ohne Client stehen als Code in der Host-Ansicht.

**Kein Repo-Code, kein Schreiben:**

1. Das Modul importiert weder `subprocess`, `importlib`, `runpy` noch `load_config`; kein `eval`/`exec`.
2. Dateien ausschließlich über IC-5; `sync.py` wird nur auf Existenz geprüft (`tail_bytes=0`).
3. Der Handler öffnet keine Datei zum Schreiben, auch nicht im State-Verzeichnis.
4. Der Repo-Mount ist nur lesend.

Nachweis: AC-42.

### IC-13 Kompatibilität und Migration

| Kombination | Verhalten |
|---|---|
| alter Client → neuer Server | unverändert; eigene Tokens gelten dauerhaft |
| Connector → alter Server | 404 auf der Host-Route, `server_unsupported`, keine Instanz |
| neuer Server, Rollback auf alten | Registry lädt (`fleet-registry-v1`); Host-Instanzen erscheinen `offline`; `hosts.json` bleibt liegen und gilt nach dem nächsten Upgrade wieder; pausierte Repo-Clients starten dann ohne Eingriff neu (IC-3). Der alte Server zählt Tombstones mit und meldet ab 256 Einträgen `registry_full`. |
| `get-diagnostics` an alten Client | `rejected/unknown_command`; die UI bietet den Button dort nicht an |
| alter Server mit neuen Status-Feldern | Felder werden gespeichert und ignoriert |

Jede Etappe hält den Server rückwärtskompatibel.

**Kein Mischbetrieb je Repo.** `fleet.enabled` steht in `project.yaml` und reist mit dem Repo (`load_config` liest kein lokales Overlay). Ein Admin-Client auf Server A und ein Connector auf Server B für dasselbe Repo schließen sich deshalb aus: Mit `enabled: true` startet kein Connector, ohne den Wert kein Admin-Client.

**Folgen von N-3.** Sobald der Server ein Write-Token hat, brauchen auch alle heutigen Schreibkommandos an Admin-Clients den Header `X-Fleet-Write-Token` (`scripts/fleet-server.py:1773`). Für Hosts gibt es keine CLI: Ohne Write-Token ist der Connector nicht nutzbar.

Migration je Host: (1) Server aktualisieren, Write-Token konfigurieren. (2) Host-Credential ausstellen. (3) Je Repo **erst den Admin-Server stoppen, dann `fleet.enabled` entfernen** — ein laufender Client meldet sich sonst ab (`scripts/lib/fleet_client.py:513`). (4) Connector starten, Repos freigeben. (5) Alte Instanzen über IC-10 widerrufen. Die neue Instanz hat eine neue `instance_id`; Verlauf wird nicht übernommen. Bis Schritt (5) belegt jedes Repo zwei der 256 Plätze, deshalb Host für Host migrieren.

Bekannte Einschränkungen: `last_sync` kann nach CLI-Syncs veraltet sein (F-21). Jede Zertifikatserneuerung ohne zweiten Pin trennt alle Repos. `health` und `get-config` weichen vom Admin-Client ab, wenn die Config syntaktisch gültig, aber inhaltlich ungültig ist. Eine `project.yaml` mit Aliasen oder über den Grenzen aus IC-5 gilt als `config_unreadable`.

### IC-14 Fehlertabelle

| Fall | Wirkung | Sichtbar als |
|---|---|---|
| Config oder State-Verzeichnis ungültig | Exit 2 | stderr mit Code |
| Repo-Prüfung schlägt fehl | nur dieses Repo (IC-3) | `health.json`, Log, Host-Ansicht |
| Token-Datei fehlt, unsicher, nicht lesbar | kein Request, alle Repos inert | `hub.state: inert` |
| 401, Token-Datei unverändert | Pause bis zur Änderung der Token-Datei; im Connector startet ein pausierter Repo-Client neu, sobald der Host-Kanal 2xx liefert (IC-3) | `paused` |
| 401, Token-Datei inzwischen ersetzt | sofort einmal mit neuem Token wiederholen | — |
| Widerruf nicht speicherbar | wirksam im Speicher, 500 `storage_error` | Antwort, stderr |
| Host widerrufen | alle Clients stoppen | `hub.state: revoked` |
| Repo widerrufen | nur dieser Client stoppt | `revoked` |
| Mehr als 64 Repo-Einträge je Host | nur der neue Name wird abgelehnt, die anderen laufen weiter | `error`/`repo_limit` in `health.json` |
| Hub nicht erreichbar, 5xx, Pin-Fehler | Backoff 5 s bis 300 s, laufende Clients bleiben | `retrying` |
| Alter Server | keine Instanz | `server_unsupported` |
| Registry voll bei Freigabe | Freigabe je Name mit `registry_full` | Antwort, Audit |
| Lesefehler im Betrieb | Feld leer oder `unknown` | Health-Gründe, Diagnose |
| Remote fehlt oder ist nicht verwertbar (IC-15) | Feld fehlt im Status; `remote_labels` erzeugt keinen Code und kein Log außer der einmaligen Pfadmeldung aus IC-5 (ohne Inhalt); Eintrag läuft | ohne `owner`: „ohne Angabe“; ohne `org`: Ebene entfällt (IC-11) |

### IC-15 `owner`/`org` aus dem Git-Remote (`scripts/lib/fleet_connector.py`)

```python
def remote_labels(root: Path) -> dict[str, str]: ...
# Keys: subset of {"owner", "org"}. Never raises, never returns URL parts other than these two.
# Logs nothing itself; only read_repo_file may log the path once, without content (IC-5).
```

**Bedeutung (N-5),** gleich für Config und Remote: `owner` ist der oberste Namensraum (Person oder Firma/Organisation), `org` eine optionale Untergruppe. Eine Host-Vorgabe gilt für alle Repos: `host.owner` verdeckt `owner` und `org` des Remotes, `host.org` allein nur dessen `org`. Ein `owner` am Eintrag verdrängt auch `host.org` (N-7).

**Vorrang** (N-2, N-6, N-7):

1. Config-Wert je Feld: `owner` = `repos[].owner` → `host.owner` → nicht gesetzt. `org` = `repos[].org` → `host.org` → nicht gesetzt; `host.org` entfällt, wenn der Eintrag einen eigenen `owner` setzt. Ein Eintrag nur mit `org` übernimmt `owner` wie bisher (Host-Vorgabe, sonst Remote).
2. Ist ein Config-`owner` gesetzt (Eintrag oder Host-Vorgabe), liefert der Remote nichts: `org` ist der Config-`org` oder leer.
3. Ohne Config-`owner` kommt `owner` aus dem Remote; `org` aus der Config, sonst aus dem Remote.

| Config-`owner` (nach 1) | Config-`org` (nach 1) | `owner` im Status | `org` im Status |
|---|---|---|---|
| gesetzt | gesetzt | Config | Config |
| gesetzt | nicht gesetzt | Config | leer |
| nicht gesetzt | gesetzt | Remote | Config |
| nicht gesetzt | nicht gesetzt | Remote | Remote |

Aufruf: `{**({} if "owner" in config_labels else remote_labels(root)), **config_labels}`, `config_labels` enthält nur die nach Regel 1 gesetzten Felder. Das Ergebnis geht als Teil von `status_extra` an den `FleetClient`; ein leeres Feld wird weggelassen, nicht als `""` gesendet. Gelesen wird beim Erzeugen eines Clients; ein geänderter Remote wirkt nach dessen Neustart (Setzung).

**Welcher Remote, wie gelesen** („nur `origin`“ ist entschieden, N-5; der Rest ist Setzung):

| Punkt | Regel |
|---|---|
| Remote | nur `origin`, Schlüssel `url`; `pushurl` und andere Remotes zählen nicht |
| Quelle | nur `read_repo_file(root, ".git/config")` (IC-5), ohne `git` und ohne Subprozess |
| Parser | vorhandene `_ini_sections` und `_GIT_REMOTE_SECTION_RE` (`scripts/lib/variables.py:1558`, `:1530`); bei mehreren `url`-Zeilen gilt die letzte (bekannte Abweichung von Git, das die erste nutzt; kein neuer Parser). `_git_remote_url` (`:1588`) wird nicht genutzt: Es folgt Links und `gitdir:`-Zeigern ohne Größenlimit. |
| `include`, `includeIf` | werden nicht verfolgt |
| `url.*.insteadOf` | wird nicht angewendet; ein Alias wie `gh:a/b` ergibt leer. Globale und System-Config werden nicht gelesen. |
| `.git` ist Datei (Worktree, Submodul) | nicht gefolgt, leer (passt zu `layout_unsupported`, IC-3) |
| `.git` oder `.git/config` ist Link, Hardlink, Nicht-Datei, über 1 MiB | leer (IC-5) |

`_ini_sections` ist ein vereinfachter Leser: `[Remote "origin"]` in anderer Großschreibung oder ein Kommentar nach dem Sektionskopf werden nicht erkannt; die Folge ist nur ein falsches oder leeres Label.

**Parsen.** Vorhandenes `parse_remote_url` (`scripts/lib/issue_adapters.py:670`), offline. Seine Fehlermeldung enthält die rohe URL (`:645-655`); `remote_labels` fängt deshalb jede Exception und verwirft sie ohne `str()`, Log oder Verkettung. `parse_repo_slug` (`variables.py:1534`) ist ungeeignet: Es verliert Gruppen und macht aus `https://host/repo` den Host zum Besitzer.

| URL-Form | `owner` | `org` |
|---|---|---|
| `https://h/a/repo(.git)`, `ssh://git@h[:port]/a/repo`, `git@h:a/repo` (auch `http`, `git`) | `a` | leer |
| verschachtelt `…/a/b/repo` oder `…/a/b/c/repo` | `a` | `b`; tiefere Ebenen entfallen (Setzung) |
| lokaler Pfad, `file://`, relativer Pfad, `h:a/repo` ohne Benutzer, Alias, nur ein Pfadsegment | leer | leer |

**Grenze Pfadpräfixe.** Präfixe des Git-Servers zählen als Gruppen: `ssh://nas/volume1/git/repo` ergibt `volume1`/`git`, ebenso rutschen `/scm/…` (Bitbucket) und `v3/…` (Azure DevOps über SSH) in `owner`. Ein Repo `.github` oder ein Pfad mit `~user` verfehlt das Namensmuster und bleibt leer. Ausweg in allen Fällen: `owner` (bei Bedarf mit `org`) in der Config setzen; `org` allein ersetzt nur die Organisation.

**Prüfung des Werts.** Der Remote ist vom Repo steuerbar. Beide Felder bleiben leer, wenn einer dieser Punkte zutrifft:

1. URL länger als 2048 Zeichen oder enthält `?` oder `#`.
2. Ein Segment von `project_id` (dekodiert, einschließlich Repo-Name) passt nicht per `fullmatch` auf das Muster von `host.name` (IC-2). Das schließt `@`, `:`, `%`, Leerzeichen, Steuerzeichen und damit auch Bruchstücke eines Passworts mit `/` aus.
3. `redact_text` (`scripts/lib/redaction.py:134`) verändert ein Segment (bekannte Token-Formate als Pfadsegment).

Aus der URL verlassen nur `owner` und `org` die Funktion, nie Benutzer, Passwort, Host, Port oder die URL selbst (F-36). Das gilt für alles, was aus dem IC-15-Pfad in Status, Logs, Audit, `health.json`, Diagnose und Fehlermeldungen gelangt.

**Restrisiko außerhalb von IC-15.** Steht eine URL mit Zugangsdaten in einem Repo-Log, geht sie über `get-logs` nur durch `redact_text`. Dessen URL-Muster greift nur bei `user:pass@` (`scripts/lib/redaction.py:67`), und es kennt `glpat-` nicht: `https://token@host` geht ungeschwärzt hinaus (Audit F-36). Ein zusätzliches Muster in `redaction.py` wäre ein möglicher getrennter Schritt, nicht Teil von Stufe 1.

## Datenfluss

```text
Admin (UI) ──> /api/hosts: ausstellen, freigeben, widerrufen ──> hosts.json, registry.json, audit.log
Connector-Config ──> Aufsicht ──> POST /v1/host/repos (Host-Token) ──> Zustände, instance_ids
                                   └─> je freigegebenem Repo ein FleetClient (host_managed)
Repo (nur lesend) ──> read_repo_file ──> Status, get-logs, get-config, get-diagnostics
.git/config ──> read_repo_file ──> remote_labels ──┐
Connector-Config (owner, org; Vorrang IC-15) ──────┴─> status_extra ──> Status ──> Gruppierung
Token-Datei ────────> read_secret_file ──> gepinnte TLS-Verbindung ausgehend ──> Fleet-Server
State-Verzeichnis <── Audit, Widerrufsstatus, health.json
```

In den Repos wird nichts geschrieben.

## Threat Model

### Vertrauenszonen

| Zone | Vertrauen |
|---|---|
| Host und Betreiber (Config, Compose, Token-Datei) | vertrauenswürdig |
| Connector-Container | vertrauenswürdig, solange er nur eigenen Code ausführt |
| Repo-Inhalt | nicht vertrauenswürdig, reine Daten |
| Fleet-Server (Hub) | teilweise: darf in Stufe 1 lesen und diagnostizieren |
| Menschen am Dashboard | Rollen global, nicht je Repo |

### Bedrohungen in Stufe 1

| Bedrohung | Wirkung | Gegenmaßnahme / Rest |
|---|---|---|
| Host-Token gestohlen | Angreifer kann sich als alle freigegebenen Repos dieses Hosts ausgeben, falsche Status melden, deren Kommandos abholen, weitere Namen als `pending` anlegen | keine anderen Hosts, kein `/api/*`; Rotation, Widerruf, Freigabepflicht, `host_conflict` (erkennt nur Nutzung der Host-Route mit eigener `session`) |
| Host gibt sich als anderer aus | nicht möglich: Identität kommt aus dem Token (IC-9) | `owner`/`org`, `project.name` sind frei wählbare Anzeige |
| Repo fälscht `owner`/`org` über seinen Remote | erscheint in einer fremden Gruppe | nur Anzeige; Config überschreibt; Identität, Freigabe und Rechte bleiben unberührt (IC-15) |
| Zugangsdaten in der Remote-URL (F-36) | Leck an Hub, Logs oder Dashboard | IC-15, AC-46 decken nur den IC-15-Pfad. Rest: Ein unbekanntes Geheimnisformat als Pfadsegment, das dem Namensmuster genügt, erschiene als Label. `https://token@host` und `glpat-` in Repo-Logs gehen über `get-logs` ungeschwärzt hinaus (IC-15). |
| Admin-Token gestohlen | mit Write-Token zusätzlich: Zugänge ausstellen und alles widerrufen | Write-Token Pflicht (N-3), Rate-Limit, Audit |
| CSRF auf Admin-Endpunkte (Proxy-Sitzung) | fremde Seite löst Aktion aus | Origin-Prüfung, JSON-Pflicht, Write-Token-Header |
| Übernommener Hub | liest erlaubte Config-Felder, geschwärzte Logs, Diagnose aller Repos | kein Schreiben, kein Ausführen |
| Bösartiges Repo in Stufe 1 | Links, Hardlinks, FIFOs, große Dateien, YAML-Bomben | IC-5; kein Repo-Code läuft |
| Schwachstelle im Connector | Host-Token und alle Mounts | `read_only`, `cap_drop`, Nur-Lese-Mounts |

### Akzeptiertes Risiko (E-2, vom Nutzer entschieden)

**Ein Connector bedient alle Repos.** Sobald Repo-Code ausgeführt wird (ab Stufe 3), erreicht ein bösartiges Repo alle anderen gemounteten Repos und das Host-Credential desselben Containers (F-32). Ein Leck betrifft damit den ganzen Host.

Härtungsvorschläge für die Stufe-3-Ergänzung. Sie ändern die Entscheidung nicht und sind **nicht entschieden**:

| Vorschlag | Nutzen | Grenze |
|---|---|---|
| Landlock-Beschränkung des `sync.py`-Kindprozesses auf sein Repo (ohne Privilegien) | Token und fremde Repos unlesbar | Linux ≥ 5.13; Verhalten im Container zu prüfen |
| Bereinigte Umgebung und keine geerbten Deskriptoren im Kindprozess | kein Zufallsleck | schützt nicht vor Dateizugriff |
| `write: true` je Repo, Default aus | nur bewusst gewählte Repos führen Code aus | ein freigegebenes Repo reicht |

### Restrisiken

- Log-Redaktion arbeitet nur mit Mustern (Basis-Spec R-3).
- Speicher und CPU sind gemeinsam; ein Abbruch trifft alle Repos.
- Antworten des Hubs werden ohne Größenlimit gelesen (`scripts/lib/fleet_client.py:409`).
- `.meta-config/project.yaml.local` wird nicht gelesen.

## Acceptance Criteria

„Testserver“ ist `fleet-server.py` auf Loopback mit Write-Token. Zeitwerte setzen Tests über IC-1. Rechte-Tests werden als root übersprungen. Dateien: `tests/test_fleet_connector.py` (C), `tests/test_fleet_client_host.py` (K), `tests/test_fleet_admin.py` (A), `tests/test_fleet_hosts.py` (H), `tests/test_fleet_diagnostics.py` (D).

| Nr. | Given / When / Then | Test |
|---|---|---|
| AC-01 | Je eine ungültige Config pro Zeile in IC-2, darunter `write: true`. `run` → Exit 2, genau dieser Code, keine Verbindung, keine State-Datei. `hub.url` mit `user:geheim@` oder `geheim@`, auch in Formen, bei denen `urlsplit` selbst wirft (`https://geheim@[x`, `netloc` mit einem Zeichen, das NFKC zu `/` oder `@` zerlegt) → `invalid_url`; weder `geheim` noch die URL stehen in stdout oder stderr, kein Traceback. Defekte YAML mit Zugangsdaten in der fehlerhaften Zeile → `config_unreadable` mit Zeilennummer; weder Geheimnis noch Zeileninhalt stehen in stdout oder stderr. | C `test_ac01_config_validation` |
| AC-02 | State-Verzeichnis mit Group-Bits, in einem Repo, belegt → `state_dir_insecure`, `state_dir_in_repo`, `state_dir_in_use`. | C `test_ac02_state_dir` |
| AC-03 | Zwei gelistete, ein ungelistetes Repo, gelistete freigegeben → beide `online` innerhalb von zwei Intervallen plus Staffel plus 5 s, gemessen ab der Antwort der Freigabe bei laufendem Connector; das dritte erscheint nie. | C `test_ac03_only_listed_repos_online` |
| AC-04 | Repo mit `family:`-Block und Runtime-Probe-Kommando. Heartbeat, `get-logs`, `get-config`, `get-diagnostics` → null Aufrufe von `subprocess.Popen`. | C `test_ac04_no_subprocess` |
| AC-05 | Dasselbe Repo. Heartbeat → kein `model_catalog`, kein `urlopen`. | K `test_ac05_no_model_catalog_egress` |
| AC-06 | Datei-Hashes und mtimes eines Repos vor und nach einem Lauf mit allen Lesekommandos gleich. | C `test_ac06_repo_unchanged` |
| AC-07 | `sync.log` als Link auf die Token-Datei. `get-logs` → `lines` leer, Token in keinem Body. | C `test_ac07_symlink_to_token_file` |
| AC-08 | Je Datei aus IC-5 Symlink, Hardlink, FIFO, Verzeichnis; verlinktes `.meta-viz`/`.meta-config`; Datei über 1 MiB; Gerätedatei. Kein Zielinhalt geht raus, nichts blockiert. | C `test_ac08_containment_matrix` |
| AC-09 | Repo ohne `fleet`-Block oder `enabled: false`, auch zur Laufzeit → Instanz bleibt aktiv, kein `/v1/deregister`. | C `test_ac09_no_self_deregister` |
| AC-10 | Repo mit `fleet.enabled: true` → `repo_client_conflict`, kein Instanz-Request, Code in `GET /api/hosts`. Zur Laufzeit → Stopp innerhalb eines Intervalls. | C `test_ac10_repo_client_conflict` |
| AC-11 | Zweiter Connector mit demselben Repo → `repo_in_use`, nichts für dieses Repo. | C `test_ac11_repo_lock` |
| AC-12 | Logs, geheimnisartiger Wert, ohne Status- und Versionsdatei → letzte geschwärzte Zeilen, redigierte Config, `sha256` der Bytes, `sync-log-mtime`, `unknown`. | C `test_ac12_read_results` |
| AC-13 | Fünf Repos: fehlend, unlesbar, kaputtes YAML, injizierte Exception, gut → das gute `online`, die anderen mit Code; reparierte starten ohne Neustart. Repo mit `.git`-Datei oder verlinktem `.agent-meta` → `online` mit `layout_unsupported`. | C `test_ac13_error_isolation` |
| AC-14 | `allow-remote-write: true`, `enabled: false` → Status gültig, `allow_remote_write: false`, `host`, `repo` aus der Config, `owner`, `org` nach dem Vorrang aus IC-15. | C `test_ac14_status_schema` |
| AC-15 | `trigger-sync`, `put-config`, `refresh-models` → `rejected/unknown_command`, kein `fleet-write`; `ValueError` laut IC-4. | K `test_ac15_write_commands_rejected` |
| AC-16 | Zwei Repos; A über die Admin-Route widerrufen, Server läuft → A `revoked` ohne neuen Client und ohne Wiederholungslog, B bleibt `online`; nach neuer Freigabe neue `instance_id` und `online`. | C `test_ac16_revoke_one_repo` |
| AC-17 | Zehn Repos im Long-Poll, SIGTERM → alle signalisiert vor dem ersten Join, Exit 0 in 10 s, kein `deregister`. Hub nimmt die Verbindung an, antwortet aber nicht → trotzdem Exit 0 in 10 s und aktuelle `health.json`. | C `test_ac17_stop` |
| AC-18 | Fünf Repos → mindestens 1 s zwischen zwei Client-Starts. | C `test_ac18_staggered_start` |
| AC-19 | Fehlende, alte, frische Datei ohne und mit `hub.last_ok` → Exit 1, 1, 1, 0; Datei 0600 mit Feldern aus IC-6. | C `test_ac19_health_exit_codes` |
| AC-20 | Nur Image-Dateien (`scripts/`, `docs/ui/fleet-ui.html`) → `run` ohne Importfehler, Host-Route erreicht. | C `test_ac20_image_layout` |
| AC-21 | Compose-Datei erfüllt jede Eigenschaft aus IC-7. | C `test_ac21_compose_hardening` |
| AC-22 | 401, Pin-Fehler, Widerruf → kein Token in Logs, Audit, `health.json`. | C `test_ac22_no_token_in_output` |
| AC-23 | `tests/test_fleet_client.py` bleibt ohne geänderte Assertions grün. | Bestand |
| AC-24 | YAML-Alias-Bombe und 10 000 Ebenen → `config_unreadable` in einem Durchlauf; drittes Repo `online`; Bombe zur Laufzeit → Health `error`. `sync-status.json` mit 100 000 Ebenen, mit Zeitstempel `0001-01-01T00:00:00+01:00`, mit `exit_code` aus 5000 Ziffern, mit einzelnem Surrogate in `summary`, und `sync.log` mit extremer mtime → der Heartbeat wird angenommen, das Repo bleibt `online`, `GET /api/instances` antwortet 200. | C `test_ac24_yaml_bombs` |
| AC-25 | Token-Datei fehlt, Group-Bits, Modus 0000 → `hub.state: inert` mit passendem Code, kein Request. | C `test_ac25_token_states` |
| AC-26 | Inhaltlich ungültige `project.yaml` → Health `ok`, `get-config` liefert Rohwerte redigiert. | K `test_ac26_semantically_invalid_config` |
| AC-27 | Widerruf per Admin-Route. (a) Offener Poll ohne Kommando → Poll endet mit 204 innerhalb 2 s. (b) `queued`-Kommando ohne offenen Poll → Queue leer, Kommando `expired`. Danach in beiden Fällen: nächster Request 403, neues Kommando 403. (c) Nach dem Widerruf lehnt der Broker `enqueue` für die ID ab, und ein vor dem Widerruf authentisierter Poll bekommt nichts. | A `test_ac27_live_revoke` |
| AC-28 | Host ausstellen, erste Nutzung → `active`; Rotation mit Grace: beide gültig, nach erster Nutzung nur der neue; abgelaufen → `enroll_expired`; Host-Widerruf → alle Instanzen `revoked`, 403 `host_revoked`. Host-Kanal und zwei Repo-Clients an einer Token-Datei: Ein Request geht mit dem alten Token ab, die Datei wird ersetzt, ein anderer Client nutzt das neue zuerst, dann trifft der erste ein (401) → sofortige Wiederholung, kein Client bleibt `paused`. Besteht die 401-Pause und endet ein gleichzeitig laufender Request mit 2xx oder Fehler, ist der Zustand nach dem nächsten Aufruf wieder `paused`. | H `test_ac28_*`; K `test_ac28_rotation_overlap` |
| AC-29 | Host A mit `instance_id` von Host B, mit unbekannter ID → beide 403 `instance_not_bound`; Instanz-Token auf der Host-Route und Host-Token ohne Header → 401. Die Status entsprechen der Tabelle in IC-10. | H `test_ac29_binding` |
| AC-30 | Neue Namen → `pending`, Registry unverändert; Sammelfreigabe legt Instanzen an; 65 Einträge in einem Request → 400 `schema_invalid`; volle Registry → `registry_full` je Name; widerrufene und abgelaufene Einträge zählen nicht mit (N-4); Ablehnung → `revoked`. | H `test_ac30_*` |
| AC-31 | 20 parallele Freigaben und Widerrufe → beide Dateien konsistent nach Neustart; Schreibfehler beim Ausstellen → 500, kein Token, Zustand unverändert; beim Widerruf → 500, Widerruf wirkt, Wiederholung speichert; Registry mit Host-Instanzen lädt im Bestandscode ohne `hosts.json`, Host-Token 401; `list` neben laufendem Server ändert keine Datei im State-Verzeichnis; `list` ohne State-Verzeichnis legt keines an; `list` auf ein State-Verzeichnis mit Group-Bits → Exit 2; `approved` in `hosts.json` ohne Instanz in der Registry → nach Neustart `pending`, erneute Freigabe möglich; widerrufen, neu freigeben, Server-Neustart → neue Instanz bleibt `active`. | H `test_ac31_*` |
| AC-32 | Viewer/Operator → 403; ohne Write-Token-Header 401; Server ohne Write-Token 403 `admin_disabled`; fremder Origin 403; falscher Content-Type 415. | A `test_ac32_admin_auth` |
| AC-33 | Token steht genau in der Ausstell-Antwort (`no-store`), nicht in `GET /api/hosts`, `hosts.json`, Registry oder Audit. | A `test_ac33_one_time_secret` |
| AC-34 | 31. ändernder Aufruf in 60 s → 429, Fehlversuche mit falschem Write-Token zählen mit; `revoke` mit gültigem Write-Token geht trotzdem durch. | A `test_ac34_rate_limit` |
| AC-35 | Jede Admin-Aktion und Ablehnung erzeugt eine Audit-Zeile mit Akteur; bei OIDC steht der gekürzte Subject-Hash im `detail`, auch bei jedem Widerrufsweg. Wechselnde Repo-Namen, A/B/A-Sessions und wiederholtes Enroll eines Hosts erzeugen in 60 s höchstens je eine Zeile `host_repo_pending` und `host_conflict` und keine weitere `enroll`-Zeile. | A `test_ac35_admin_audit`; H `test_ac35_host_audit_bounds` |
| AC-36 | Bestehende Fleet-Suiten gegen den neuen Server grün; Connector gegen Server ohne Host-Route → `server_unsupported`, kein Absturz. Rollback und Upgrade: 404 auf der Host-Route und 401 auf den Instanz-Routen → Repo `paused`; danach 2xx → Repo `connected` und `online`, ohne Connector-Neustart und ohne neue Token-Datei; bei anhaltendem 401 höchstens ein neuer Client je Repo und Durchlauf. | C `test_ac36_old_server`, `test_ac36_rollback_upgrade`; Bestand |
| AC-37 | Zwei Hosts mit gleichem Eintrag und `project.name` → zwei Instanzen, `name_mismatch` falsch; abweichendes `host.name` → wahr. | H `test_ac37_identity` |
| AC-38 | Session A, B, A auf einem Credential → `conflict_at` und Audit; A dann B (Neustart) → kein Konflikt. | H `test_ac38_host_conflict` |
| AC-39 | `fleet-instances-v1` enthält `host`, `repo`; UI gruppiert Besitzer → Organisation → Server; fehlender `owner` → „ohne Angabe“; leere `org` → keine Ebene (Besitzer → Server → Repo), auch bei gemischten Repos mit und ohne `org` unter einem Besitzer; Text nur über `textContent`. Die Gruppierung ist eine reine Funktion, die der UI-Test mit `node` ausführt; ein Textvergleich des Quelltexts genügt nicht. | H `test_ac39_grouping`; UI-Test |
| AC-40 | 20 Repos, Intervall 30 s, Staffel 1 s: alle `online` in 60 s ab Connector-Start mit bereits freigegebenen Repos; höchstens 20 offene Polls; je Intervall 20 Heartbeats und 1 Host-Anfrage; ein Repo defekt → 19 bleiben `online`; Hub-Neustart → alle 20 in 5 min, ab Erreichbarkeit des Hubs, wieder `online`; Connector unter 200 MB RSS; zweiter Connector mit eigenem Credential und eigenen Kopien (auch auf demselben Pilot-Host) mit 20 Repos → 40 `online`, `GET /api/instances` unter 1 s. | Pilot (Messbericht); Kernfälle C `test_ac40_scale` mit kurzen Zeiten |
| AC-41 | Je Zeile aus IC-12 ein Repo → Schema `fleet-diagnostics-v1`, Status, Codes, `overall`, Grenzen. | D `test_ac41_checks` |
| AC-42 | Diagnose auf einem Repo, dessen `sync.py` eine Markerdatei schriebe: kein Marker, kein `Popen`, kein Modul aus dem Repo in `sys.modules`, kein `open` zum Schreiben, Repo- und State-Baum unverändert; Quelltext importiert keines der Module aus IC-12. | D `test_ac42_no_exec_no_write` |
| AC-43 | Admin-Client → `unknown_command`; Operator darf, Viewer nicht; kein Write-Token, keine Nonce; offline → 409. | D `test_ac43_compat_and_roles` |
| AC-44 | Repo mit Admin-Client und eigenem Token → Migration nach IC-13 ergibt eine neue Host-Instanz, alte Instanz per Route widerrufen. | C `test_ac44_migration` |
| AC-45 | Je eine Zeile aus beiden Tabellen in IC-15 als `.git/config`, dazu: kein `origin`, URL nur per `include`, `insteadOf`-Alias, `.git` als Datei, `.git` und `.git/config` als Link, Datei über 1 MiB, Segment mit 65 Zeichen → `remote_labels` liefert genau die Werte der Tabelle bzw. `{}`; kein `Popen`; `remote_labels` erzeugt keinen Code, der Eintrag läuft (`.git` als Datei behält `layout_unsupported` aus IC-3). Vorrang (IC-15), Remote jeweils `…/a/b/repo`: ohne Config-Werte → `a`, `b`; nur `repos[].org` bzw. nur `host.org` → `a` und Config-`org`; nur `repos[].owner` bzw. nur `host.owner` → Config-`owner`, `org` fehlt (`b` erscheint nicht); `owner` und `org` aus der Config → beide Config-Werte; `repos[].owner` schlägt `host.owner`, `repos[].org` schlägt `host.org`; `host.owner` mit `repos[].org` → beide gesetzten Werte; `repos[].owner` mit `host.org` (auch zusammen mit `host.owner`) → Eintrags-`owner`, `org` fehlt (N-7); `repos[].owner` und `repos[].org` mit Host-Vorgaben → beide Eintrags-Werte; ohne Wert fehlt das Feld im Status. | C `test_ac45_remote_labels` |
| AC-46 | Remote-URL mit synthetischem Geheimnis als `user:geheim@`, als `geheim@`, im Passwort mit `/`, `?`, `#` und als Token bekannten Formats im Pfadsegment → die Zeichenfolge und die URL stehen in keinem Request-Body, Log, stderr, `health.json`, Audit und keiner Exception. `health.json` existiert dabei (fehlende Datei = Fehlschlag). | C `test_ac46_remote_credentials_never_leave` |
| AC-47 | Host mit 64 nicht widerrufenen Repo-Einträgen meldet einen neuen Namen statt eines der alten (Umbenennung) → 200; nur der neue hat `rejected`/`repo_limit` ohne `instance_id`, er steht nicht in `hosts.json`, `health.json` zeigt `error`/`repo_limit`, die anderen bleiben `online`. Nach Widerruf des alten Namens ist der neue im nächsten Durchlauf `pending`. Bei 64 nicht widerrufenen ergibt `repos/approve` eines widerrufenen Eintrags `repo_limit`. | H `test_ac47_repo_limit`; C `test_ac47_repo_limit_health` |
| AC-48 | 64 Hosts, davon einer abgelaufen → Ausstellen gelingt, auch mit dessen Namen; altes Token → 403 `enroll_expired`, `rotate` des abgelaufenen → 403. Bei 256 Einträgen in `hosts.json` löscht das Ausstellen den ältesten `revoked`/`expired`-Eintrag (höchstens 256 bleiben, nie ein anderer); je gelöschtem Eintrag eine Audit-Zeile `host_delete`; dessen Token → 401, seine Instanzen bleiben `revoked` mit `host: null`. Scheitert das Speichern des Instanz-Widerrufs → 500 `storage_error`, nichts gelöscht, kein Token. | H `test_ac48_expired_hosts` |

## Offene Fragen + Risiken

### Offene Fragen

| Nr. | Frage | Wo |
|---|---|---|
| O-2 | Dateirechte und `flock` unter Docker Desktop | Pilot Stufe 2 |

O-3 und O-4 sind entschieden (IC-8, IC-9, AC-47, AC-48).

### Risiken und Abhängigkeiten

- Stufe 1 ändert den Server an Authentisierung und Token-Speicher. Deshalb eigene Etappen mit Review (Plan).
- F-16 (keine Ausgabe bei fehlgeschlagenem Sync) und F-17 (`command_id` fehlt bei 504) werden vor Stufe 3 behoben, nicht in Stufe 1.
- 256 Plätze für nicht widerrufene Instanzen: bei mehr als 10 Repos je Host reicht das für etwa 20 Hosts. Widerrufene Einträge bleiben in `registry.json` und in der Instanzliste, bis die Grenze von 1024 Einträgen erreicht ist; dann löscht der Server die ältesten widerrufenen oder abgelaufenen Einträge (N-4).
- `scripts/fleet-server.py` und `scripts/lib/fleet_client.py` sind groß; neuer Code gehört in die neuen Module.
- Laut Vorfassung dieser Spec am 2027-01-01 mit Schnipseln bestätigt (Python 3.13, PyYAML 6.0.3): Prozessstart durch den Runtime-Probe, `git rev-parse` in `load_config`, YAML-Grenzen, Import von `fleet_client` nur mit Image-Dateien. Die neuen Server-Verträge sind gelesen, nicht ausgeführt.

### Rückverfolgung der Befunde

| Befund | Umgang |
|---|---|
| F-01, F-02, F-03, F-05 bis F-08 | Dokumentaufbau, Stufentabelle, Entscheidungsdatei |
| F-04 | `repo` = Instanz `inst_…`, „Hub“ = Fleet-Server |
| F-09, F-10, F-11 | Stufe 3 |
| F-12 | Threat Model |
| F-13 | IC-2 (E-4) |
| F-14 | IC-11, AC-37 (E-12) |
| F-15 | IC-10 Audit; Akteur an Kommandos: Stufe 3 |
| F-16, F-17 | vor Stufe 3 |
| F-18 | IC-10 (E-7) |
| F-19, F-20 | Stufe 4 |
| F-21 | IC-13 |
| F-22 | Pixel-Spec |
| F-23, F-26 | IC-7; Stufe 4 |
| F-29 | IC-3 Layout-Hinweis, AC-13 |
| F-24, F-28, F-30 | IC-4, Stufen 3 und 4 |
| F-25 | IC-4, AC-09 |
| F-27 | IC-12 (`sync_entry`), Stufe 3 |
| F-31 | IC-3, AC-10, AC-11 |
| F-32 | Threat Model, akzeptiertes Risiko (E-2) |
| F-33, F-34 | IC-4, IC-5, AC-04, AC-05, AC-07, AC-08 |
| F-35 | Threat Model, Stufe 4 |
| F-36 | IC-15, AC-46: Der IC-15-Pfad meldet keine Git-URL, nur geprüfte `owner`/`org`; Rest in Repo-Logs siehe IC-15 |
| F-37 | IC-11, IC-15 (Gruppierung), Stufe 5 (Rechte) |
| F-38 | Nonce-Bindung an `instance_id`, keine Neuentwicklung |
| F-39, F-40 | E-1, E-8 |
| F-41 | IC-3, IC-14, AC-13, AC-17, AC-18, AC-40 |
| F-42 | IC-8, IC-13, AC-31, AC-36 |
| F-43 | Acceptance Criteria |

## Trace-Anker

`spec-id: SPEC-fleet-host-connector`

Der Plan referenziert diesen Wert. Er umfasst Stufe 1 (IC-1 bis IC-15, AC-01 bis AC-48). Die Stufen 2 bis 5 brauchen vorher eine Ergänzung dieser Spec.
