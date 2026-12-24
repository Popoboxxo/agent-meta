# Fleet-Server: Betrieb und Anbindung

> **Zweck:** Diese Howto beschreibt den Betrieb von `scripts/fleet-server.py` (Instanz-Registry,
> Enrollment, Rotation, Widerruf, TLS/Pinning) und die Anbindung von Instanzen (Consumer-Repos).
> **Geltungsbereich:** Fleet-Server F1 (Read-Pfad: Heartbeat, `get-logs`, `get-config`) und
> F2 Phase 3 (Schreibpfad `trigger-sync`), F2 Phase 4 (Remote-Config-Edit `put-config`) und
> die optionale OIDC-Authentifizierung des `/api/*`-Pfads (Issue #1518).
> **Datenquelle:** Verifiziert gegen den Code von `scripts/fleet-server.py` (`NonceStore`,
> `check_write_gates`, `build_parser()`), `scripts/lib/fleet_protocol.py`,
> `scripts/lib/fleet_client.py` (`_handle_write_command`, `FLEET_WRITE_GATE`),
> `scripts/lib/redaction.py`, `scripts/lib/fleet_auth.py` und die Specs
> `docs/specs/2026-10-23-fleet-server-spec.md` (SPEC-FLEET-SERVER-2026-10-23), Abschnitte
> IC-1, IC-6, IC-10, IC-11, IC-12, IC-14, R-5, R-6, R-10, R-12, R-13, R-16, AC-37, AC-39,
> AC-46, AC-52, AC-55.
> **Stand:** 2026-12-10 (Phase 4 + OIDC-Auth #1518).

---

## 1. Überblick und Abgrenzung

Der Fleet-Server ist eine **zentrale Instanz-Registry**: mehrere Repos (Instanzen) verbinden sich
**ausgehend** (Push/Phone-Home) zu einem selbst betriebenen Server und melden Status. Der Server
öffnet nie eine Verbindung zur Instanz.

**Nicht** gemeint ist die „Review-Agent-Fleet" aus #528–#531 (R-12): das ist das Spawnen von
Review-Subagenten durch die Eltern-Session innerhalb **eines** Repos. Der Fleet-Server überwacht
**mehrere** Repos über HTTP(S) und hat damit nichts zu tun — keine gemeinsamen Tokens, keine
gemeinsame Konfiguration, keine gemeinsamen Dateien. Zur Trennung im Testbaum heißen die
Testdateien deshalb `test_fleet_*.py` (nicht `test_review_fleet.py`).

Grundregeln:

- Kein CLI-Flag nimmt jemals einen **Token-Wert** entgegen. Tokens werden ausschließlich in die
  mit `--out` benannte Datei geschrieben (Modus `0600` ab Erzeugung) und nie auf stdout ausgegeben.
- Der Server-State liegt in `--state-dir` (Default `~/.agent-meta-fleet`, wird mit `0700` angelegt).
- Exit-Codes der CLI: `0` ok, `1` Bedien-/Zustandsfehler, `2` Sicherheits-Refusal (z. B. State-Dir
  mit Group-/Other-Bits, Nicht-Loopback-Bind ohne TLS).

---

## 2. Server starten

> **Vor dem ersten Start:** Instanz-Tokens (`issue-token`) werden bei **gestopptem** Server
> ausgestellt — die Registry wird ausschließlich beim `serve`-Start geladen (Details in
> Abschnitt 3.1). Wer dieses Kapitel vor Kapitel 3 liest, muss den Server für Schritt 3.1 einmal
> stoppen und danach neu starten.

### 2.1 Loopback, plain HTTP (lokaler Test, Reverse-Proxy-Betrieb)

```bash
python3 scripts/fleet-server.py serve --host 127.0.0.1 --port 7430
```

Ausgabe: `fleet server listening on http://127.0.0.1:7430 (state-dir …)`.

Plain HTTP ist **nur** auf Loopback-Adressen (`127.0.0.1`, `localhost`, `::1`) zulässig. Das ist die
Topologie für den Reverse-Proxy: der Proxy terminiert TLS und spricht intern mit dem Fleet-Server.

### 2.2 TLS direkt binden

```bash
python3 scripts/fleet-server.py serve \
  --host 0.0.0.0 \
  --port 7430 \
  --tls-cert /etc/fleet/fleet-cert.pem \
  --tls-key  /etc/fleet/fleet-key.pem
```

- Fail closed: ein Nicht-Loopback-Host ohne `--tls-cert`/`--tls-key` endet mit Exit `2` und
  `refusing to bind on non-loopback host without TLS (--tls-cert/--tls-key)`, **bevor** ein Socket
  gebunden wird. Ein Ladefehler des Zertifikats endet ebenfalls mit Exit `2`.
- Mit TLS gibt das Startbanner zusätzlich `fingerprint: sha256:…` aus (DER-SHA-256 des ersten
  Zertifikats der Datei) — genau der Wert, den Instanzen pinnen.
- Mindest-TLS-Version ist TLS 1.2.

### 2.3 Reverse-Proxy-Topologie

Übliche Variante: Caddy/nginx/HAProxy auf Port 443, Fleet-Server auf `127.0.0.1:7430`.

```nginx
server {
    listen 443 ssl;
    server_name fleet.example.org;

    ssl_certificate     /etc/fleet/fleet-cert.pem;
    ssl_certificate_key /etc/fleet/fleet-key.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;

    # Slowloris-Schutz, siehe Abschnitt 7
    client_header_timeout 10s;
    client_body_timeout   10s;
    limit_conn_zone $binary_remote_addr zone=fleetperip:10m;
    limit_conn fleetperip 16;

    location / {
        proxy_pass         http://127.0.0.1:7430;
        # Long-Poll hält bis 25 s; Proxy-Idle-Timeout muss darüber liegen.
        proxy_read_timeout 60s;
        proxy_set_header   Host $host;
        proxy_set_header   X-Forwarded-For $remote_addr;
    }
}
```

Wichtig für beide Proxy-Varianten: Instanzen pinnen das **Proxy**-Zertifikat, nicht das des
Fleet-Servers. Der Fingerprint wird daher aus der Zertifikatsdatei **auf dem Proxy-Host** berechnet.

### 2.4 Zertifikat erzeugen und Fingerprint berechnen

Selbstsigniertes Zertifikat für den Fleet-vHost (OpenSSL ≥ 1.1.1):

```bash
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
  -keyout fleet-key.pem -out fleet-cert.pem -days 3650 \
  -subj "/CN=fleet.example.org" \
  -addext "subjectAltName=DNS:fleet.example.org"
chmod 600 fleet-key.pem
```

Fingerprint **immer aus der Zertifikatsdatei auf dem (Proxy-)Host** berechnen — nie über das Netz
abrufen:

```bash
openssl x509 -in fleet-cert.pem -noout -fingerprint -sha256
# SHA256 Fingerprint=AA:BB:CC:…:99
openssl x509 -in fleet-cert.pem -noout -fingerprint -sha256 | sed 's/^.*=//'
# AA:BB:CC:…:99
```

Alternativ liefert `issue-token --tls-cert <cert.pem>` denselben Fingerprint direkt mit (siehe
Abschnitt 3.1); der Wert wird dabei ebenfalls aus der Datei berechnet.

Der Pin-Wert für die Instanz ist `sha256:` gefolgt von 64 Hex-Zeichen. Groß-/Kleinschreibung und
`:`-Trenner werden beim Laden normalisiert, d. h. sowohl `sha256:AA:BB:…` (OpenSSL-Ausgabe) als
auch `sha256:aabb…` sind gültig.

### 2.5 `openssl s_client` ist als Trust-Nachweis unzulässig

**Warnung:** `openssl s_client` (bzw. jeder Fingerprint-Abruf über die Leitung, `curl -k`,
`openssl s_client -connect … | openssl x509 -fingerprint`) ist **Trust-on-first-use (TOFU)** und
für die Etablierung des Pins **ausdrücklich nicht zulässig**. Ein solcher Abruf liefert genau den
Fingerprint des Peers, mit dem man gerade spricht — also auch den eines Angreifers im Netz. Der
Pin muss out-of-band aus der Zertifikatsdatei auf dem Host stammen und über einen vertrauenswürdigen
Kanal (Passwortmanager, `scp`, signierte Mail) zur Instanz gelangen. `openssl s_client` darf
allenfalls zur Fehlersuche (Debugging) verwendet werden, nie zur Festlegung des Pins.

---

## 3. Enrollment Schritt für Schritt

Zustandsmaschine serverseitig: `issued` → (Enroll vor Deadline) → `active` → bei Rotation
`active+pending` → `active`; `revoked` ist terminal (Tombstone).

### 3.1 Token ausstellen (auf dem Server-Host)

```bash
# Nur bei gestopptem Server ausführen — siehe Reihenfolge-Hinweis unten
python3 scripts/fleet-server.py issue-token \
  --name ha-go-gauge \
  --out ./.tmp/ha-go-gauge.token \
  --tls-cert /etc/fleet/fleet-cert.pem \
  --enroll-hours 24
```

- `--name` ist der Anzeigename in der Registry (Pflicht, nicht leer, kein Namenskonflikt mit einer
  bestehenden Instanz).
- `--out` muss in einem **existierenden** Verzeichnis liegen; eine vorhandene Datei wird nicht
  überschrieben (`out_exists`, Exit `1`).
- `--enroll-hours` (Default `24`) setzt die Enroll-Deadline.
- `--tls-cert` ist optional; gesetzt, wird der Fingerprint aus dieser Datei berechnet und
  mit ausgegeben (Reverse-Proxy: Datei des Proxys auf dem Proxy-Host).
- Ausgabe: `instance_id`, `enroll_deadline`, `token_file`, ggf. `fingerprint`.

Die Datei enthält den Token und hat ab Erzeugung Modus `0600`.

> **Reihenfolge: Token vor dem Serverstart.** `issue-token`, `rotate-token` und `revoke` sind
> **Offline**-Kommandos. Die Registry wird ausschließlich beim `serve`-Start von Platte geladen und
> danach aus dem Speicher persistiert (gedrosselt, siehe Abschnitt 9). Ein Aufruf gegen ein laufendes
> `--state-dir` wird entweder mit `serve_running` abgelehnt (PID-Datei im selben PID-Namespace
> sichtbar) oder — in getrennten Container-/PID-Namespaces, z. B. `docker compose run` — er schreibt
> in die Datei, die der laufende Server beim nächsten Flush überschreibt: der neue Eintrag ist dann
> weg, ohne Fehlermeldung. Immer: Server stoppen → Token ausstellen → Server starten.

```bash
# 1. Server stoppen
systemctl stop agent-meta-fleet        # bzw. docker compose … stop fleet-server

# 2. Token offline ausstellen (gleiches --state-dir wie der Server)
python3 scripts/fleet-server.py issue-token \
  --name ha-go-gauge \
  --out ./.tmp/ha-go-gauge.token \
  --tls-cert /etc/fleet/fleet-cert.pem \
  --enroll-hours 24

# 3. Server neu starten — erst jetzt lädt er die neue Registry
systemctl start agent-meta-fleet
```

Wird der Token trotzdem gegen einen laufenden Server ausgestellt, ist er erst nach einem
**Neustart** des Servers sichtbar — und auch dann nur, wenn zwischen Ausstellung und dem nächsten
Flush des laufenden Servers kein Überschreiben stattgefunden hat. Verlässlich ist nur die Reihenfolge
oben.

### 3.2 Übergabe out-of-band

Token-Datei über einen vertrauenswürdigen Kanal auf den Instanz-Host bringen (nicht per Chat, nicht
per Commit, nicht per Mail-Anhang an einen Verteiler). Empfohlene Ablage **außerhalb** des Repos:

```bash
install -d -m 700 ~/.config/agent-meta/fleet
scp server:ha-go-gauge.token ~/.config/agent-meta/fleet/ha-go-gauge.token
chmod 600 ~/.config/agent-meta/fleet/ha-go-gauge.token
```

Der Fingerprint ist **nicht geheim** und wird über denselben Kanal mitgeteilt.

### 3.3 Instanz-Konfiguration (`.meta-config/project.yaml`)

```yaml
fleet:
  enabled: true
  url: https://fleet.example.org
  token-file: ~/.config/agent-meta/fleet/ha-go-gauge.token
  cert-fingerprint: "sha256:AA:BB:CC:…:99"
  allow-remote-write: false
  heartbeat-interval: 30
```

| Key | Typ / Default | Regel |
|---|---|---|
| `fleet.enabled` | bool, `false` | Opt-in. `false` oder fehlender Block → kein Fleet-Client. |
| `fleet.url` | string, Pflicht bei `enabled` | `https://host[:port]`; `http://` nur bei Loopback-Host. Kein Pfad/Query/Fragment. |
| `fleet.token-file` | string, **Pflicht** | Relativ zum Projekt-Root oder absolut, `~` wird expandiert. POSIX: keine Group-/Other-Bits, sonst fail closed (`insecure_token_file`). |
| `fleet.cert-fingerprint` | string oder Liste (1–2), Pflicht bei `https` | `sha256:` + 64 Hex; Liste für Zertifikatswechsel (Abschnitt 6). |
| `fleet.allow-remote-write` | bool, `false` | Instanzseitiges, autoritatives Gate für Schreibkommandos. Wird **pro Schreibkommando** neu von Platte gelesen (Abschnitt „Schreibpfad"); unlesbare/fehlende Konfiguration = `false`. |
| `fleet.heartbeat-interval` | int Sekunden, `30` | Bereich 10–300; außerhalb → Client startet nicht. |

Einen Key `fleet.token` gibt es **nicht**. Unbekannte Keys unter `fleet` erzeugen nur eine Warnung.

**Nur Token-Datei, keine Umgebungsvariable, keine URL:** der Client liest den Token ausschließlich
aus `fleet.token-file` (`0600`) und schickt ihn als `Authorization: Bearer`-Header.
`AGENT_META_FLEET_TOKEN` wird **nicht** mehr gelesen (auch nicht als Fallback); der Admin-Server
entfernt die Variable beim Start aus der eigenen Prozessumgebung, damit kein Kindprozess sie erbt,
und quittiert das mit einer Deprecation-Warnung. Ein `fleet`-Block ohne `token-file` schaltet Fleet
fail closed mit `token_missing` ab. Env-Variablen leaken in Kindprozesse,
`/proc/<pid>/environ`, Logs und CI-Artefakte; eine Datei mit `0600` lässt sich gezielt
schützen, rotieren (mtime-Erkennung) und prüfen.

Fehlt die konfigurierte Token-Datei oder ist sie leer, bleibt Fleet inert (`token_missing`, kein
Request verlässt die Instanz). Das Startbanner meldet dann **nicht** `Fleet: enabled`, sondern
`Fleet: inert — no readable token at <pfad>`; zusätzlich erscheint genau eine Warnung auf stderr und
eine Zeile `token_missing` im Instanz-Audit (`.meta-viz/fleet-audit.log`) — nicht eine pro
Poll-Zyklus. Sobald die Datei auftaucht, aktiviert sich der Client ohne Neustart; fällt sie erneut
weg, wird wieder genau einmal gewarnt.

### 3.4 Enroll und erster Heartbeat

Der Fleet-Client startet mit dem Admin-Server der Instanz:

```bash
python3 scripts/admin-server.py start
# oder im Vordergrund: python3 scripts/admin-server.py
```

Ablauf beim Start: Pin-Prüfung gegen `fleet.cert-fingerprint` (vor dem ersten Request-Byte) →
`POST /v1/enroll` → Server prüft Token-Hash, Zustand `issued` und Deadline → `active`; danach
Heartbeats im konfigurierten Intervall. Ein erneutes Enroll im Zustand `active` ist idempotent
(gleiche `instance_id`); der Name bleibt serverseitig autoritativ (Abweichung → `name_mismatch`).

Status prüfen (auf dem Server-Host):

```bash
python3 scripts/fleet-server.py list            # Tabelle NAME/STATE/LIVENESS/VERSION/PROVIDERS/HEALTH
python3 scripts/fleet-server.py list --json     # maschinenlesbar, ASCII-escaped
```

`list` maskiert instanzgelieferte Strings (Steuerzeichen werden als `\xNN` dargestellt), damit
keine ANSI-Injection ins Terminal gelangt.

`VERSION unknown`: der Client liest die Version aus Dateien — `agent-meta-version` (Repo-Root),
`.agent-meta/VERSION`, `VERSION` — **nicht** aus dem Key `agent-meta-version` in
`.meta-config/project.yaml`. Ein handgebauter/minimaler Client ohne diese Dateien meldet deshalb
`VERSION unknown` und (ohne `.meta-viz/sync-status.json`) `HEALTH degraded`; ein regulär gesynctes
Consumer-Repo hat `.agent-meta/VERSION` und meldet die echte Version.

**Pin vs. Wahrheit (Issue #1390):** die `VERSION` des Checkouts ist die einzige Quelle der
Wahrheit für die deployte Version. Der Key `agent-meta-version` in `.meta-config/project.yaml` ist
nur eine optionale Erwartung/ein Pin. Weichen beide voneinander ab, gibt `sync.py` eine
**Warnung** aus, die den Pin-Wert, die Checkout-Version und die betroffene Datei nennt — der Wert
wird **nie** automatisch korrigiert (auch nicht im Dry-Run, dort erscheint die Warnung ebenfalls).
Auflösung durch den Operator: Pin auf die Checkout-Version setzen. Den Key zu **entfernen** ist
kein dauerhafter Zustand: der Auto-Fill desselben Sync-Laufs materialisiert
`agent-meta-version` aus `VERSION` neu (`fill_defaults`,
`scripts/lib/config.py`) — die Warnung nennt diesen Weg deshalb nicht.

---

## 4. Token-Rotation

```bash
# Standard: 24 h Grace, alter und neuer Token sind parallel gültig
python3 scripts/fleet-server.py rotate-token \
  --instance <instance_id> --out ./.tmp/ha-go-gauge-new.token

# Kompromittierungsfall: alter Hash wird sofort ersetzt
python3 scripts/fleet-server.py rotate-token \
  --instance <instance_id> --out ./.tmp/ha-go-gauge-new.token --immediate
```

- `--grace-hours` (Default `24`) und `--immediate` schließen sich gegenseitig aus.
- `rotate-token` ist wie `issue-token` ein **Offline**-Kommando: Server vorher stoppen und danach
  neu starten, sonst überschreibt der laufende Server den neuen Eintrag (Abschnitt 3.1).
- Der neue Token wird nur nach `--out` geschrieben (Datei darf nicht existieren, `0600`).
- Mit Grace: der erste Request mit dem neuen Token schaltet `token_hash` um; der alte Token ist ab
  dann `401`. Läuft die Grace ohne Nutzung ab, wird der alte Hash verworfen, der neue bleibt gültig
  — die Instanz ist bis zur Übergabe nicht authentisiert.
- Instanzseitig: neue Token-Datei über die alte schreiben (z. B. `mv`, damit die Datei atomar
  ersetzt wird und `0600` erhalten bleibt). Der Client erkennt die mtime-Änderung beim nächsten
  Request und verwendet den neuen Token; ein Neustart ist nicht nötig.

---

## 5. Widerruf

### 5.1 Serverseitig

```bash
python3 scripts/fleet-server.py revoke --instance <instance_id>
```

Der Eintrag wird `revoked` (`revoked_by: "server"`), die Hashes werden gelöscht; der Eintrag bleibt
als Tombstone erhalten. Auch `revoke` ist ein Offline-Kommando: Server zuerst stoppen, danach neu
starten (Abschnitt 3.1). Der nächste Request der Instanz erhält `403 instance_revoked`; der Client
schreibt `.meta-viz/fleet-state.json` (Kill-Switch) und stoppt.

### 5.2 Instanzseitig

- **Sauber:** in `.meta-config/project.yaml` `fleet.enabled: false` setzen. Der Client sendet
  spätestens nach einem Heartbeat-Intervall `POST /v1/deregister`, der Server setzt `revoked`
  (`revoked_by: "instance"`). Kein Neustart notwendig.
- **Hart:** Token-Datei löschen. Der Client stoppt lokal (`token_missing`), der Server sieht die
  Instanz nach Ablauf der Liveness-Frist als `offline` (kein `revoked`).

Eine Reaktivierung erfolgt **immer** über ein neues `issue-token` (neue `instance_id`); ein
widerrufener Eintrag wird nicht wiederbelebt.

---

## 6. Zertifikatswechsel und Auto-Renewal (R-13)

Der Pin gilt dem **Leaf-DER** des Zertifikats. Jede automatische Erneuerung (Let's Encrypt, certbot,
Caddy-Auto-HTTPS) erzeugt ein neues Leaf und damit einen neuen Fingerprint. Bis der neue Pin verteilt
ist, melden **alle** Instanzen `pin_mismatch` und werden `offline`.

**Empfehlung:** für den Fleet-vHost ein **eigenes, langlebiges selbstsigniertes Zertifikat** ohne
Auto-Renewal verwenden (Abschnitt 2.4), getrennt vom übrigen Web-Zertifikat der Maschine. Der
Wechsel erfolgt dann geplant.

**Geplanter Wechsel über die Zwei-Einträge-Liste:**

1. Neues Zertifikat **vorab** erzeugen, ohne es zu deployen.
2. Fingerprint des neuen Zertifikats aus der Datei berechnen:
   `openssl x509 -in fleet-cert-new.pem -noout -fingerprint -sha256`.
3. Auf **allen** Instanzen `fleet.cert-fingerprint` als Liste mit **altem + neuem** Pin eintragen
   (maximal zwei Einträge) und ausrollen:

   ```yaml
   fleet:
     cert-fingerprint:
       - "sha256:AA:BB:CC:…:99"   # alt
       - "sha256:11:22:33:…:FF"   # neu
   ```

4. Erst danach das neue Zertifikat deployen (Server oder Proxy neu laden).
5. Nach der Umstellung auf allen Instanzen den alten Eintrag entfernen (zurück auf einen Pin).

Wird Auto-Renewal trotzdem genutzt, ist dieser Ablauf bei **jeder** Erneuerung fällig — deshalb ist
das eigene langlebige Zertifikat die empfohlene Variante. Fingerprints stammen immer aus der Datei
auf dem Host, nie aus einem Netzabruf (Abschnitt 2.5).

---

## 7. Slowloris-Schutz bei Loopback-Bind

Der Server hat eine absolute Deadline von 10 s pro Verbindung für Request-Zeile, Header und Body und
schließt danach ohne Antwort. Zusätzlich begrenzt er Pre-Auth-Verbindungen je Quell-IP — **Loopback-
Peers sind davon ausgenommen**, weil im Reverse-Proxy-Betrieb alle Instanzen als `127.0.0.1`
erscheinen. Der Slowloris-Schutz liegt in dieser Topologie also beim **Proxy**:

- `client_header_timeout` / `client_body_timeout` klein halten (z. B. 10 s, siehe nginx-Beispiel).
- Verbindungen je Quell-IP begrenzen (`limit_conn`, z. B. 16).
- `proxy_read_timeout` **über** 25 s setzen (Long-Poll hält bis 25 s), z. B. 60 s.
- Nur der Proxy darf `127.0.0.1:7430` erreichen; der Port bleibt nach außen geschlossen.

Ohne Proxy (direkter TLS-Bind auf einer öffentlichen Adresse) greifen die Pre-Auth-Limits des
Servers selbst (8 Verbindungen je Quell-IP vor der Authentisierung, darüber hinaus wird geschlossen).

---

## 8. Betrieb im Repo: `.meta-viz/` und Sync-Herkunft

**`.meta-viz/` (R-5):** Der Instanz-Client schreibt Laufzeitzustand — u. a.
`.meta-viz/fleet-state.json` (Kill-Switch nach Widerruf) und Audit-Zeilen. Diese Inhalte sind
redigiert und tokenfrei, gehören aber nicht in die Versionskontrolle. In agent-meta selbst ist
`.meta-viz/` bereits gitignored; in **Consumer-Projekten ist das nicht verifiziert**. Prüfe deshalb
im Ziel-Repo:

```bash
grep -qxF '.meta-viz/' .gitignore || echo '.meta-viz/' >> .gitignore
git check-ignore -v .meta-viz/fleet-state.json
```

`git check-ignore` muss die Datei als ignoriert melden, bevor der Fleet-Client läuft.

`.meta-viz/fleet-audit.log` entsteht erst beim ersten Ereignis (`pin_mismatch`, `auth_failed`,
`revoke`, `deregister`, `config_invalid`) — ein gesunder Enroll-/Heartbeat-/Poll-Zyklus schreibt
nichts. Eine fehlende Audit-Datei ist daher **kein** Beleg für einen nicht laufenden Client;
dafür `list`/`/api/instances` (Liveness) verwenden.

**Sync-Herkunft (R-6):** `.meta-viz/sync-status.json` (Feld `last_run_timestamp`,
`last_run_exit_code`, `last_run_summary`) wird **nur** von Syncs geschrieben, die der Admin-Server
ausführt. Ein `python3 scripts/sync.py` auf der Kommandozeile erscheint dort **nicht** — das Dashboard
zeigt dann einen älteren Stand bzw. leitet den „letzten Sync" ersatzweise aus der `sync.log`-mtime ab
(ohne Exit-Code, Health dadurch `degraded` statt `ok`). Das Feld `source` in der Statusansicht macht
die Herkunft sichtbar; ein fehlender Eintrag ist kein Fehler, sondern eine CLI-Ausführung.

---

## 9. Agent- und Testbetrieb mit `--state-dir`

Agent- und Testläufe dürfen **nicht** in `~/.agent-meta-fleet` schreiben (R-10): der Default liegt
außerhalb des Repos, das Repo-Containment greift nur für Agent-Tool-Calls. Immer `--state-dir` unter
`.tmp/` verwenden (das Verzeichnis ist gitignored):

```bash
# 1. Token für eine Testinstanz ausstellen — VOR dem Serverstart
python3 scripts/fleet-server.py issue-token \
  --state-dir .tmp/fleet-state --name demo --out .tmp/demo.token

# 2. Server mit eigenem State-Verzeichnis und eigenem Port starten
python3 scripts/fleet-server.py serve \
  --state-dir .tmp/fleet-state --port 7431

# 3. Registry des Testlaufs ansehen (liest den Live-Speicher des Prozesses)
python3 scripts/fleet-server.py list --state-dir .tmp/fleet-state --json
```

Hinweise:

- `--state-dir` gilt für **jedes** Subkommando (`serve`, `issue-token`, `rotate-token`, `revoke`,
  `list`); alle müssen dasselbe Verzeichnis verwenden, sonst sehen sie unterschiedliche Registries.
- `<state-dir>/registry.json` wird nur gedrosselt geschrieben: Heartbeat-Updates werden gebündelt,
  ein Flush erfolgt höchstens einmal pro `FLUSH_INTERVAL` (60 s) und beim Beenden. Die Datei kann
  daher bis zu ein Flush-Intervall hinter `/api/instances` zurückliegen; `list` liest den
  Live-Speicher und ist nicht betroffen. Skripte, die auf die Datei zugreifen, müssen diese
  Verzögerung einkalkulieren.
- Das Verzeichnis wird mit `0700` angelegt. Existiert es bereits mit Group-/Other-Bits, endet der
  Aufruf mit Exit `2` und dem Hinweis `chmod 700 <dir>`.
- Pro State-Dir darf nur **ein** `serve` laufen; ein zweiter Start endet mit `serve_running`
  (Exit `1`). PID-Datei und Admin-Token liegen im State-Dir.
- `SIGTERM` (z. B. `docker stop`) beendet den Server wie `Ctrl-C`: Registry-Flush, PID-Datei weg.
  Eine liegengebliebene PID-Datei mit der eigenen PID (Container-Neustart: wieder PID 1) gilt als
  veraltet. Die Sperre erkennt damit auch keinen Zweitprozess mit gleicher PID aus einem anderen
  PID-Namespace.
- Das Fleet-Admin-Token für das Dashboard kommt aus `--admin-token-file` oder
  `<state-dir>/admin.token`; fehlt beides, wird `<state-dir>/admin.token` beim ersten `serve`
  mit `0600` erzeugt. Eine Umgebungsvariable wird **nicht** gelesen. `serve` gibt nur den Pfad
  aus, nie den Wert. Ein explizit gesetztes `--admin-token-file` ist **autoritativ**: fehlt die
  Datei oder ist sie leer, endet `serve` mit Exit `1` (`admin_token_file_unusable`) — es gibt
  keinen Rückfall auf `<state-dir>/admin.token` und keine Erzeugung.

---

## 10. Troubleshooting nach Fehlercodes

Serverantworten haben die Form `{"error": {"code": "…", "message": "…"}}`.

| Code | HTTP | Bedeutung / Ursache | Abhilfe |
|---|---|---|---|
| `invalid_token` | 401 | Token unbekannt, vertauscht oder nach Rotation veraltet; oder Admin-Token am `/v1/*`-Pfad verwendet (und umgekehrt). | Token-Datei prüfen (`0600`), Rotation abwarten bzw. neu ausstellen; Pfad/Token-Typ trennen (Instanz-Token nur `/v1/*`, Admin-Token nur `/api/*`). |
| `instance_revoked` | 403 | Eintrag ist `revoked` (Tombstone, server- oder instanzseitig). | Neues `issue-token` (neue Instance-ID), Instanz-Config anpassen. |
| `enroll_expired` | 403 | Enroll-Deadline überschritten; Zustand `expired`. | Neues `issue-token` ausstellen. |
| `tls_required` | — (Client) | `fleet.url` mit `http://` auf einen Nicht-Loopback-Host; Client startet nicht. | Auf `https://` umstellen und Pin setzen. |
| `fingerprint_required` | — (Client) | `https://` ohne `fleet.cert-fingerprint`. | Pin aus der Zertifikatsdatei auf dem Host eintragen (Abschnitt 2.4). |
| `insecure_token_file` | — (Client) | Token-Datei hat Group-/Other-Bits (POSIX); fail closed. | `chmod 600 <token-file>`. |
| `pin_mismatch` | — (Client) | Peer-Zertifikat passt zu keinem Pin-Eintrag: Zertifikat erneuert/getauscht oder falscher Pin. | Fingerprint auf dem Host neu berechnen und per Zwei-Einträge-Liste verteilen (Abschnitt 6). |
| `busy` | 503 | Verbindungslimit (288) bzw. kein freier Poll-Slot erreicht. | Backoff und erneut versuchen; Instanzenzahl/Verbindungsverhalten prüfen. |
| `queue_full` | 503 | Kommando-Queue der Instanz (16 Einträge) ist voll. | Warten, bis Kommandos abgearbeitet oder `expired` sind. |
| `command_timeout` | 504 | Dashboard wartet 20 s auf ein Ergebnis; das Kommando läuft weiter. | Ergebnis über `GET /api/commands/<id>` abfragen. |
| `not_enrolled` | 409 | Kommando an eine Instanz, die noch nicht `active` ist. | Enroll abwarten (Abschnitt 3.4). |
| `instance_offline` | 409 | Liveness `offline` (kein Heartbeat seit > 10 × Intervall). | Admin-Server der Instanz starten, Netz/Proxy prüfen, `list` auf `LIVENESS` ansehen. |
| `unknown_command` | 400 | Kommandotyp unbekannt (`put-config` ist ab Phase 4 bekannt). | Typ korrigieren; Schreibtypen: `trigger-sync`, `put-config`. |
| `write_reauth_required` | 401 | Schreibkommando ohne/mit falschem `X-Fleet-Write-Token`, obwohl der Server mit `--write-token-file` läuft. | Write-Token im Dashboard eintragen bzw. Datei und Header vergleichen. |
| `write_disabled` | 403 | Instanz meldet `allow_remote_write: false` (Default, fail closed bei unlesbarer Config). | `fleet.allow-remote-write: true` setzen; danach ein Heartbeat-Intervall abwarten (Abschnitt „Schreibpfad"). |
| `confirmation_required` | 428 | Schreibkommando ohne gültigen `confirm_nonce`; Body enthält einen neuen Nonce, `expires_in` 60 s. | Kommando mit dem Nonce aus derselben Antwort wiederholen; Nonce ist einmalig und an Instanz/Typ/Args gebunden. |
| `insufficient_role` | 403 | Gültiges OIDC-JWT, aber die Rolle reicht für die Aktion nicht (Lesen: Level ≥ 1, Kommandos lesen: ≥ 2, Kommandos schreiben: ≥ 3) oder sie vergibt gar keine Fleet-Rolle. | Rolle im IdP zuweisen bzw. `auth.oidc.role_map` prüfen (Abschnitt 12). |
| `jwt_expired` | 401 | `exp` des JWT überschritten (inkl. Leeway). | Token erneuern; Uhrzeit/Leeway prüfen. |
| `jwt_issuer_mismatch` | 401 | `iss` im JWT passt nicht zu `auth.oidc.issuer`. | Issuer in Config und IdP angleichen (Discovery-URL). |
| `jwt_audience_mismatch` | 401 | `auth.oidc.audience` fehlt im `aud` des JWT. | `auth.oidc.audience` um den `aud`-Wert des Tokens ergänzen (Liste erlaubt, ein Treffer genügt). |

Zusätzliche CLI-Fehler (Exit `1`, kein HTTP):

| Code | Bedeutung | Abhilfe |
|---|---|---|
| `out_exists` | `--out` zeigt auf eine existierende Datei. | Anderen Pfad wählen oder Datei bewusst entfernen. |
| `out_dir_missing` | Zielverzeichnis von `--out` existiert nicht. | `mkdir -p` vorher. |
| `serve_running` | Für dieses `--state-dir` läuft bereits ein Server. | Laufenden Prozess beenden oder anderes State-Dir. |
| `name_conflict` | `issue-token --name` kollidiert mit einer bestehenden Instanz. | Anderen Namen wählen. |
| `invalid_certificate` | `--tls-cert` nicht lesbar / kein PEM-Zertifikat. | Pfad und Datei prüfen. |
| `state_dir_invalid` | `--state-dir` existiert, ist aber kein Verzeichnis. | Pfad korrigieren. |

Sicherheits-Refusals (Exit `2`): State-Dir mit Group-/Other-Bits, Nicht-Loopback-Bind ohne TLS,
nicht ladbares Zertifikat/Key.

---

## 11. CLI-Referenz (verifiziert gegen `build_parser()`)

```text
python3 scripts/fleet-server.py serve [--state-dir PATH] [--host 127.0.0.1] [--port 7430]
        [--tls-cert PATH --tls-key PATH] [--admin-token-file PATH] [--write-token-file PATH]
        [--config PATH]
python3 scripts/fleet-server.py issue-token --name NAME --out PATH [--state-dir PATH]
        [--enroll-hours 24] [--tls-cert PATH]
python3 scripts/fleet-server.py rotate-token --instance ID --out PATH [--state-dir PATH]
        [--grace-hours 24 | --immediate]
python3 scripts/fleet-server.py revoke --instance ID [--state-dir PATH]
python3 scripts/fleet-server.py list [--state-dir PATH] [--json]
```

- `--write-token-file` gehört zum Schreibpfad (Abschnitt „Schreibpfad"); ohne die Datei
  akzeptiert der Server Schreibkommandos ohne Write-Token.
- `--config` liest ausschließlich den `auth`-Block (`auth.oidc.*`, `auth.break_glass_token`)
  aus einer Projekt-Config; ohne das Flag bleibt OIDC aus und das Verhalten ist exakt das
  bisherige (Abschnitt 12).
- Default-Port `7430`, Default-State-Dir `~/.agent-meta-fleet`, Default-Enroll-Fenster und
  Default-Grace je `24` Stunden.
- Kein Flag akzeptiert einen Token-Wert; Tokens existieren nur in Dateien (`0600`).

---

## 12. OIDC-Authentifizierung (provider-neutral, optional)

> **Zweck:** Wie der Fleet-Server statt des statischen Admin-Tokens OIDC-Bearer-JWTs
> akzeptiert und wie ein Browser-Login über oauth2-proxy vorgeschaltet wird (Issue #1518,
> SPEC-fleet-oidc-generic). Jeder OIDC-Provider, der RS256-signierte JWTs mit `iss`, `aud`,
> `exp`, `iat` ausstellt, ist allein über die Konfiguration nutzbar.
> **Geltungsbereich:** `scripts/fleet-server.py` (`/api/*`, `/logout`, `/logged-out`). Die
> Admin-UI (`scripts/admin-server.py`) bleibt unverändert token-basiert.
> **Datenquelle:** `scripts/lib/fleet_auth.py`, `FleetHandler._api_principal`, `serve --config`,
> `deploy/fleet/`.
> **Stand:** 2026-12-24.

### 12.1 Konfiguration

`auth.oidc.enabled: false` (oder kein `auth`-Block) bedeutet: unverändertes Verhalten,
das Admin-Token ist der einzige `/api/*`-Zugang. Aktiviert wird OIDC so:

```yaml
auth:
  oidc:
    enabled: true
    issuer: "https://idp.example/realms/ops"          # exakt der iss-Claim (abschließender Slash toleriert)
    audience: ["agent-meta-fleet"]                    # String oder Liste; ein Treffer genügt
    role_claim: ["realm_access", "roles"]             # String = ein Top-Level-Key, Liste = Pfad
    role_map: {ops-admins: fleet-admin, ops-operators: fleet-operator, ops-viewers: fleet-viewer}
    # jwks_uri: "https://idp.example/keys"            # optional, sonst Discovery
    leeway_seconds: 30
    jwks_ttl_seconds: 300                             # Untergrenze 5 s
    # end_session_endpoint: "https://idp.example/logout"               # optional, sonst Discovery
    # post_logout_redirect_uri: "https://fleet.example:7430/logged-out" # beim IdP registrieren
  break_glass_token: true                             # Default: Admin-Token bleibt gültig
```

Start: `python3 scripts/fleet-server.py serve --config .meta-config/project.yaml …`

| Schlüssel | Typ | Default | Bedeutung |
|---|---|---|---|
| `issuer` | String | — (Pflicht) | erwarteter `iss`; Discovery unter `<issuer>/.well-known/openid-configuration`, dessen `issuer` gleich sein muss |
| `audience` | String oder nichtleere Liste | — (Pflicht) | `aud` des Tokens muss mindestens einen dieser Werte enthalten |
| `role_claim` | String oder Liste von Strings | `urn:zitadel:iam:org:project:roles` | String = ein literaler Key (ein `urn:…`- oder URL-Name wird nie zerlegt). Liste = Pfad durch verschachtelte Objekte |
| `role_map` | Map | leer | Allowlist: IdP-Rolle → `fleet-viewer`, `fleet-operator` oder `fleet-admin` |
| `jwks_uri` | String | aus Discovery | optional |
| `leeway_seconds` | Ganzzahl | 30 | Toleranz für `exp`, `iat`, `nbf` |
| `jwks_ttl_seconds` | Ganzzahl ≥ 0 | 300 | Lebensdauer des Schlüssel-Caches; Werte unter 5 werden auf **5 s** angehoben |
| `end_session_endpoint` | `https://`-URL | aus Discovery | Logout-Endpunkt des IdP; der konfigurierte Wert hat Vorrang |
| `post_logout_redirect_uri` | String | leer | muss beim IdP exakt registriert sein; leer: der IdP zeigt seine eigene Seite |
| `break_glass_token` (oberste Ebene) | Bool | `true` | siehe 12.6 |

Claim-Werte für Rollen: Liste von Strings, Map (Keys = Rollen) oder einzelner String.

- `jwks_uri` fehlt → der Server liest die Discovery und übernimmt `jwks_uri` (Issuer-Abgleich
  inklusive; fehlt `issuer` im Dokument oder weicht er ab, bricht der Start mit `config_invalid` ab).
- Ein nicht erreichbarer JWKS-Endpunkt beim Start bricht den Start ab (`jwks_unavailable`,
  fail closed).
- `sync.py --validate` warnt, wenn `enabled: true` ohne `issuer` oder `audience` gesetzt ist;
  der Server verweigert in dem Fall den Start (Exit `1`).
- Ein Logout-Endpunkt, der nicht `https://` ist, bricht den Start mit `config_invalid` ab. Schlägt
  dagegen nur die Discovery des Logout-Endpunkts fehl, startet der Server und protokolliert eine
  Warnung; die Abmeldung wirkt dann nur am Proxy (12.5).

### 12.2 Provider-Matrix

Die Provider unterscheiden sich nur in `issuer`, `role_claim` und Rollen-Mapping. Keiner
braucht eine Code-Änderung.

| Provider | `issuer` | `role_claim` | Hinweise | Status |
|---|---|---|---|---|
| Zitadel | Instanz-URL | `urn:zitadel:iam:org:project:roles` (Default) | Rollen ins ID-Token aktivieren; API-Clients: Access-Token-Typ JWT | Live-Abnahme ausstehend |
| Keycloak | `https://<host>/realms/<realm>` | Realm-Rollen: `["realm_access", "roles"]`; Client-Rollen: `["resource_access", "<client-id>", "roles"]` | Rollen-Mapper ins ID-Token; API-Clients: Audience-Mapper | Live-Abnahme ausstehend |
| Authentik | `https://<host>/application/o/<slug>/` | `groups` | Signing Key wählen, sonst HS256 (wird abgelehnt) | nur Fixture-Tests |
| Entra ID | `https://login.microsoftonline.com/<tenant>/v2.0` | `roles` (App Roles) | `aud` = Client-ID; v1-Tokens haben einen anderen Issuer (abgelehnt); `email` nicht garantiert; Groups-Overage (> 200 Gruppen) nicht unterstützt, App Roles verwenden | nur Fixture-Tests |
| Okta | `https://<org>/oauth2/<server-id>` | `groups` | Custom Authorization Server verwenden; Tokens des Org-Servers sind nicht für die eigene Validierung gedacht | nur Fixture-Tests |
| Dex | Dex-URL | `groups` (Scope `groups`) | keine Rollen-Claims außer Gruppen; Gruppen hängen vom Connector ab | nur Fixture-Tests |

Fixture-Tests: `tests/test_fleet_oidc_providers.py` (Claim-Formen je Provider, siehe 12.10).

Nicht unterstützt: opake Access-Tokens (Token-Introspection), andere Signaturverfahren als RS256
(ES256, PS256, EdDSA, HMAC), Multi-Tenant-Issuer (Entra `common`), mehrere Issuer gleichzeitig.

### 12.3 Token-Prüfung

1. `alg` muss `RS256` sein; `crit` wird abgelehnt.
2. `kid` muss im JWKS vorkommen. Ohne `kid` wird nur akzeptiert, wenn genau ein nutzbarer
   Schlüssel existiert.
3. Schlüssel: `kty=RSA`, Modulus mindestens **2048 Bit** (kürzere Schlüssel werden abgelehnt).
4. `iss` gleich `issuer` (abschließender Slash toleriert), `aud` enthält eine konfigurierte
   Audience, `exp`, `iat`, `nbf` mit `leeway_seconds`.
5. Kein JWT (z. B. opakes Token) → `401 invalid_token` mit dem Hinweis
   `opaque tokens are not supported`.
6. ID- und Access-Tokens werden beide akzeptiert, wenn `aud` passt (oauth2-proxy sendet das
   ID-Token). Wer ID- und Access-Token strikt trennen will, konfiguriert getrennte Client-IDs und
   nur eine davon als Audience.

Rollen: die Claim-Werte werden über `role_map` gemappt. Ein leerer Rollensatz ergibt
`403 insufficient_role`.

| Code | HTTP | Auslöser |
|---|---|---|
| `invalid_token` | 401 | kein JWT, unbekannte `kid`, Signatur ungültig, Schlüssel zu kurz |
| `jwt_expired` | 401 | `exp` überschritten (außerhalb des Leeway) |
| `jwt_issuer_mismatch` | 401 | `iss` ungleich `issuer` |
| `jwt_audience_mismatch` | 401 | keine konfigurierte Audience im `aud` |
| `insufficient_role` | 403 | Token gültig, aber keine gemappte Rolle |

### 12.4 JWKS und Schlüsselrotation

- Schlüssel kommen von `jwks_uri` oder aus der Discovery. Nur HTTPS, auch über Redirects; eine
  Antwort ist auf 1 MiB begrenzt.
- `jwks_ttl_seconds` wird eingehalten: Schlüssel werden nach Ablauf der TTL neu geladen
  (Untergrenze 5 s).
- Eine unbekannte `kid` löst einen erzwungenen Refresh aus, höchstens einmal je 5 s. Neue
  Signaturschlüssel sind damit ohne Neustart nutzbar.
- Schlägt ein Refresh fehl oder ist die Antwort unbrauchbar, bleibt der zuletzt geladene
  Schlüsselsatz in Benutzung; der nächste Versuch erfolgt nach 5 s. Ein leeres JWKS-Dokument gilt
  als unbrauchbar und ersetzt den bestehenden Stand nicht.
- Beim Start ohne erreichbaren JWKS-Endpunkt bricht der Start ab (siehe 12.1).

### 12.5 Browser-Login über oauth2-proxy

Der Browser-Login ist ein optionaler Vorbau. Der Fleet-Server selbst bietet keinen Login-Dialog
und vertraut keinen Identitäts-Headern.

```
Browser / Instanz --TLS--> Caddy
   /v1/*, /healthz, /logged-out, Requests mit "Authorization: Bearer" --> fleet-server 127.0.0.1:7430
   alles andere                                                       --> oauth2-proxy 127.0.0.1:4180 --> fleet-server
```

Die Dateien liegen in `deploy/fleet/`: `docker-compose.oidc.yml` (drei Dienste),
`Caddyfile`, `fleet.yaml.example`, `oauth2-proxy.env.example`.

- Caddy lauscht im Netz-Namespace auf `8443` (Port `7430` belegt der Fleet-Server); Compose
  veröffentlicht ihn als Host-Port `7430` (`7430:8443`). Die externen URLs bleiben bei `:7430`.
- Alle drei Dienste teilen einen Netz-Namespace (`network_mode: service:proxy`). Der Server bindet
  nur Loopback, daher gibt es kein internes TLS und kein Per-IP-Limit für den Proxy. Caddy liefert
  die Slowloris-Timeouts.
- oauth2-proxy: Provider `oidc`, Authorization-Header wird weitergereicht (ID-Token), PKCE `S256`,
  `--api-route=^/api/` (401 statt Redirect für API-Aufrufe), `--cookie-samesite=lax`,
  `--cookie-refresh` kleiner als die Token-Laufzeit, Scope `offline_access`.
- Der Server prüft die Signatur selbst und wertet keine `X-Forwarded-*`- oder `X-Auth-*`-Header
  aus.
- Maschinen-Clients und Break-Glass mit Bearer-Header umgehen den Proxy und werden vom Server
  geprüft.

**Einrichtung:**

1. `cp fleet.yaml.example fleet.yaml && cp oauth2-proxy.env.example oauth2-proxy.env`
2. `oauth2-proxy.env` ausfüllen: Issuer-URL, Client-ID, Client-Secret, Cookie-Secret,
   Redirect-URL (`https://<host>:7430/oauth2/callback`, Standardpfad von oauth2-proxy).
   `OAUTH2_PROXY_WHITELIST_DOMAINS` enthält den IdP-Host **mit Port**, falls einer nötig ist.
3. Beim IdP registrieren: Redirect-URI `https://<host>:7430/oauth2/callback` und Post-Logout-
   Redirect-URI `https://<host>:7430/logged-out` (muss zu `post_logout_redirect_uri` passen).
4. `certs/tls.crt` und `certs/tls.key` für Caddy bereitlegen.
5. `write.token` (Schreibtoken, optional) für UID 10001 anlegen. Die Datei darf keine
   Group-/Other-Bits haben (Modus `0400`), sonst verweigert der Server den Start.
6. `docker compose -f deploy/fleet/docker-compose.oidc.yml up -d`

**Anforderungen an vorgeschaltete Proxys:**

- Der `Host`-Header muss unverändert inklusive Port durchgereicht werden (z. B. `fleet.example:7430`).
  Die CSRF-Prüfung vergleicht den Host des `Origin`-Headers mit `Host`; ein Proxy, der den Port
  entfernt, lässt Browser-POSTs mit `403 cross_origin` scheitern.
- Caddy reicht `Host` standardmäßig unverändert weiter.

### 12.6 Abmelden (RP-Initiated Logout)

Der Link "Abmelden" in der Fleet-UI beendet die Proxy-Sitzung und, sofern konfiguriert, die
Sitzung beim IdP:

1. Browser → `GET /logout` (läuft durch oauth2-proxy; ohne Sitzung erst Login, damit ein
   ID-Token vorliegt).
2. Der Server antwortet mit `302` auf `/oauth2/sign_out?rd=…`. Ziel ist der
   `end_session_endpoint` mit `id_token_hint` und `post_logout_redirect_uri`.
3. oauth2-proxy ersetzt `{id_token}`, löscht sein Cookie und leitet zum IdP weiter.
4. Der IdP beendet seine Sitzung und leitet auf `GET /logged-out` (ohne Anmeldung erreichbar).
   Eine Rückfrage des IdP ist zulässig.

Ohne `end_session_endpoint` (weder konfiguriert noch per Discovery ermittelbar) endet nur die
Proxy-Sitzung; `/logged-out` weist darauf hin, dass die IdP-Sitzung bestehen bleiben kann. Der
Start protokolliert `OIDC logout: proxy session only (no end_session_endpoint)`.

Angemeldete Nutzer ohne Rolle sehen den Link "Abmelden" ebenfalls; ihre Datenabfragen liefern
`403`.

Voraussetzungen:

- `post_logout_redirect_uri` muss beim IdP exakt registriert sein.
- `OAUTH2_PROXY_WHITELIST_DOMAINS` muss den IdP-Host inklusive Port enthalten. Sonst verwirft
  oauth2-proxy das Ziel stillschweigend, und die IdP-Sitzung bleibt bestehen.

Registrierung je Provider (RP-Initiated Logout 1.0):

| Provider | Logout-Endpunkt | Registrierung |
|---|---|---|
| Zitadel | `/oidc/v1/end_session` | Post-Logout-URI in der Console eintragen |
| Keycloak | `/realms/<realm>/protocol/openid-connect/logout` | "Valid post logout redirect URIs" |
| Entra ID | `/oauth2/v2.0/logout` | URI muss eine registrierte Redirect-URI sein; ggf. Kontoauswahl |
| Authentik | `/application/o/<slug>/end-session/` | Redirect-Parameter in der Praxis noch nicht geprüft |
| Okta | laut Discovery | nicht geprüft |
| Dex | kein `end_session_endpoint` (geprüfte Version) | nur Proxy-Abmeldung |

Grenzen:

- Kein Front-Channel-/Back-Channel-Logout: Eine Abmeldung am IdP beendet die Proxy-Sitzung nicht.
- Ein ID-Token bleibt bis zu seinem `exp` gültig (keine Token-Revocation).
- Das ID-Token steht als `id_token_hint` in der URL. Es kann in IdP-Logs landen, und sehr große
  Tokens können URL-Längenlimits überschreiten.
- Ein fremder Link auf `/logout` kann eine Abmeldung erzwingen. Das ist akzeptiert.

### 12.7 Audit

- Jeder abgelehnte OIDC-Versuch landet als `auth_oidc` mit `outcome=denied`, `actor=oidc` und
  Fehlercode.
- Erfolgreiche Zugriffe landen als `auth_oidc` mit `outcome=ok`: jeder `POST` schreibt eine Zeile;
  `GET` höchstens eine Zeile je Subject-Hash und Rollenstufe in 15 Minuten.
- Nur `outcome`, Rolle, Level und ein gekürzter `sub`-Hash bzw. der Fehlercode. **Kein Token, kein
  Claims-Dump.**

### 12.8 Break-Glass-Runbook

- `break_glass_token: true` (Default): das statische `admin.token` bleibt zusätzlich gültig
  (Notfallzugang, Level 3). `false` deaktiviert es, sobald OIDC aktiv ist.
- **Nach bestandener Abnahme:** `break_glass_token: false` in `fleet.yaml` setzen und den
  Server neu starten. Danach liefert das Admin-Token `401`, OIDC funktioniert weiter.
- **Notfall:** auf `true` setzen und neu starten. Das Admin-Token ist danach wieder gültig.

### 12.9 TLS-Trust für den IdP

Die JWKS- und Discovery-Abfragen verifizieren das IdP-Zertifikat. Bei einer Kette aus einer
lokalen CA wird die CA über `SSL_CERT_FILE` (oder `SSL_CERT_DIR`) bekannt gemacht:
`SSL_CERT_FILE=/etc/fleet/idp-ca.pem python3 scripts/fleet-server.py serve …`.
Die Verifikation wird niemals im Code abgeschaltet.

Für oauth2-proxy mit privater CA ist die Option `--provider-ca-file` vorgesehen. Sie ist im
Compose-Beispiel nicht gesetzt und im Repo nicht verifiziert.

### 12.10 Container und Release

- Image: `ghcr.io/<owner>/agent-meta-fleet:<version>`. Der Job `publish-image` in
  `release-gate.yml` läuft nur für `v*`-Tags nach dem Release-Gate. Er baut für `linux/amd64`,
  prüft mit Smoke-Test und Trivy (HIGH/CRITICAL mit verfügbarem Fix blockieren) und pusht mit SBOM,
  Provenance (`mode=max`) und OCI-Labels. `latest` setzt der Job nur für Versionen ohne Prerelease.
- Das Image installiert PyYAML 6.0.3 hash-gepinnt (`requirements-fleet.txt`). `serve --config`
  braucht es.
- Der `CMD` startet ohne Konfigurationsdatei. Das OIDC-Compose übergibt
  `--config /config/fleet.yaml`.
- Der erste Publish-Lauf auf einem `v*`-Tag ist noch nicht beobachtet. Die Paket-Sichtbarkeit ist
  dann zu setzen.

### 12.11 Teststand und Abnahme

- Automatisiert: `tests/test_fleet_auth.py` (RS256, `kid`, Claims, Rollen, JWKS, Discovery, Logout-
  Ziel), `tests/test_fleet_oidc.py` (Server-Pfad), `tests/test_fleet_oidc_providers.py` (Claim-
  Formen von Zitadel, Keycloak, Authentik, Entra, Okta, Dex und einem URL-Claim),
  `tests/test_fleet_server.py` (`/logout`, `/logged-out`, CSRF), `tests/test_fleet_container.py`
  und `tests/test_fleet_release_workflow.py`.
- Live-Abnahme mit Zitadel und Keycloak ist noch ausstehend (Login, drei Rollen, Ablehnung ohne
  Rolle, Write mit Write-Token, Token-Ablauf und Refresh, Schlüsselrotation, CSRF, Maschinen-Token,
  `break_glass_token: false`, Logout). Entra, Okta, Authentik und Dex sind nur durch Fixtures belegt.
  Der Abnahmebericht folgt separat.

---

## Schreibpfad (Phase 3: Remote-Sync)

> **Zweck:** Wie ein Schreibkommando (`trigger-sync`) vom Dashboard bis zum `sync.py`-Lauf kommt,
> welche Gates greifen und wie der Betrieb abgesichert wird.
> **Geltungsbereich:** Phase 3 (`trigger-sync`); `put-config` (Phase 4) steht im Abschnitt
> „Schreibpfad (Phase 4: Remote-Config-Edit)".
> **Datenquelle:** `check_write_gates`/`NonceStore` in `scripts/fleet-server.py`,
> `_handle_write_command`/`FLEET_WRITE_GATE` in `scripts/lib/fleet_client.py`,
> `_fleet_trigger_sync_handler` in `scripts/admin-server.py`, Spec IC-14.
> **Stand:** 2026-11-30.

Der Read-Pfad bleibt unverändert: `get-logs`, `get-config`, Heartbeat und Poll werden **nicht**
durch ein Gate behindert. Schreibkommandos durchlaufen zwei unabhängige, hintereinanderliegende
Autorisierungsebenen — der Server prüft Zugriff und Bestätigung, die Instanz entscheidet
**autoritativ** über die Ausführung.

### Schreibfreigabe instanzseitig (`fleet.allow-remote-write`)

```yaml
fleet:
  enabled: true
  allow-remote-write: true    # Default: false
```

- Default ist `false`: eine frisch enrollte Instanz lehnt jedes Schreibkommando ab.
- Der Wert wird **pro Schreibkommando** neu aus `.meta-config/project.yaml` gelesen, nicht aus dem
  Heartbeat-Cache und nicht beim Start. Eine Änderung wirkt daher ohne Neustart des Admin-Servers
  innerhalb eines Heartbeat-Intervalls (≤ 30 s bei Default) — das nächste Kommando sieht sie sofort,
  das Dashboard spätestens mit dem nächsten Heartbeat (`allow_remote_write` im Status).
- **Fail closed (AC-46):** unlesbare Datei, Parse-Fehler, fehlender `fleet`-Block oder fehlendes
  `enabled: true` bedeuten `false`. Ein kaputtes `project.yaml` schaltet Schreibzugriff also ab,
  nie ein.
- Die Instanz antwortet auf ein abgelehntes Kommando mit dem Ack `rejected` und
  `error.code = "remote_write_disabled"`; ein `sync.py`-Subprozess startet in diesem Fall nicht,
  und das Instanz-Audit (`.meta-viz/fleet-audit.log`) erhält `write_gate_denied`.

### Write-Token am Server (optional, empfohlen)

Ohne Write-Token genügt das Fleet-Admin-Token, um einen Sync auszulösen. Für eine zweite,
getrennte Freigabe („wer darf schreiben") startet man den Server mit einer Token-Datei:

```bash
umask 077; openssl rand -base64 32 > ~/.agent-meta-fleet/write.token
python3 scripts/fleet-server.py serve \
  --state-dir ~/.agent-meta-fleet --port 7430 --write-token-file ~/.agent-meta-fleet/write.token
```

- Die Datei muss **existieren** (sonst Exit `1`, `write token file not found`) und die
  Berechtigungsprüfung von `read_secret_file` bestehen — Group-/Other-Bits oder leere Datei führen zu
  Exit `2` bzw. Exit `1`. Es gibt **keine** automatische Erzeugung; der Operator legt sie an.
- Das Dashboard sendet den Wert im Header `X-Fleet-Write-Token` (Feld „Write-Token (optional)",
  nur im JS-Speicher des Tabs, kein `sessionStorage`/`localStorage`). Fehlt oder passt der Header
  nicht → `401 write_reauth_required`
  (Vergleich mit `hmac.compare_digest`, nie `==`).
- Nur Schreibkommandos sind betroffen: `get-logs`/`get-config` bleiben ohne Write-Token erreichbar.
- Prüfreihenfolge ist bindend: Write-Token → `allow-remote-write` → Liveness → Nonce.

### Bestätigung per Nonce

Ein Schreibkommando ist zweistufig. Der erste `POST /api/instances/<id>/commands` **ohne**
`confirm_nonce` wird mit `428 confirmation_required` beantwortet; der Body enthält einen frischen
`confirm_nonce` und `expires_in` (Sekunden):

```json
{
  "error": {"code": "confirmation_required", "message": "confirm the write command with confirm_nonce"},
  "confirm_nonce": "<einmalig>",
  "expires_in": 60
}
```

- Der Nonce ist **einmalig** und 60 s gültig; er ist an Instanz, Kommandotyp und die kanonisierten
  `args` gebunden. Andere `args`, andere Instanz oder eine zweite Verwendung → erneut `428` mit
  neuem Nonce.
- Jeder `consume` **verbrennt** den Nonce, auch wenn die Bindung nicht passt — ein abgefangener
  Nonce ist damit nicht mit anderen Argumenten wiederverwendbar.
- Der Nonce wird nur im Speicher gehalten (max. 1024 Einträge, älteste fliegen raus) und nie
  geloggt; das Server-Audit verzeichnet `confirm_issued` und `confirm_used`.
- Ein Dialog im Dashboard ist Komfort, **kein** Sicherheitsmerkmal: die Bestätigung erzwingt der
  Server.

### Busy-Verhalten (ein Fleet-Write gleichzeitig)

Die Instanz hält für die Dauer eines Schreibkommandos ein modulweites Semaphor
(`FLEET_WRITE_GATE`, ein Platz). Ein zweites Schreibkommando, das währenddessen eintrifft, wird mit
`rejected`/`error.code = "busy"` beantwortet — und zwar bis der Terminal-Ack des laufenden
Kommandos versendet ist, nicht nur bis die Queue leer ist. Das Gate wird auch bei Ausnahme oder
fehlgeschlagenem Ack freigegeben.

**Nicht** abgedeckt (bewusst, akzeptiertes Risiko R-16 / PA-8): Admin-UI-Sync und
`sync.py`-Kommandozeilenlauf teilen dieses Gate **nicht**. Sie können sich mit einem Fleet-Sync
überlappen, und der Fleet-Worker erkennt oder blockiert sie nicht. Praktische Regel:

- **Keinen Remote-Sync auslösen, während lokal ein Sync läuft** (Dashboard-Sync-Knopf, laufender
  `sync.py`-Prozess, Update-Vorgang).
- Besteht der Verdacht auf eine Überschneidung (z. B. unerwartet viele Konflikte oder halb
  geschriebene Dateien), den Zustand mit einem reinen Prüflauf kontrollieren:
  `trigger-sync` mit `{"mode": "validate"}` schreibt nichts.
- `SyncExecutor`, die Admin-Routen und das Verhalten eines lokalen Syncs bleiben unverändert (D11);
  es gibt kein `sync already running` mehr als Fleet-Antwort.

### HTTP-Antworten des Schreibpfads

| Situation | HTTP | Code / Body |
|---|---|---|
| Write-Token gesetzt, Header fehlt/falsch | `401` | `write_reauth_required` |
| Instanz meldet `allow_remote_write: false` | `403` | `write_disabled` |
| Instanz `offline`/`never` | `409` | `instance_offline` |
| kein/ungültiger/verbrauchter `confirm_nonce` | `428` | `confirmation_required` + `confirm_nonce`, `expires_in` |
| Kommando angenommen, läuft noch | `202` | Kommandozustand `accepted` |
| Terminalzustand erreicht (auch `rejected`) | `200` | Kommandozustand mit `result`/`error` |
| Queue der Instanz voll (16) | `503` | `queue_full` |
| 20 s ohne `accepted`/Terminalzustand | `504` | `command_timeout` (Kommando läuft weiter, `GET /api/commands/<id>` fragen) |
| unbekannte Instanz-ID | `404` | `unknown_route` (**nicht** `unknown_instance`) |

Instanzseitige Ack-Codes (im `rejected`/`error`-Ack, nicht als HTTP-Code):
`remote_write_disabled`, `busy`, `duplicate_command`, `invalid_args`, `internal_error`.
`duplicate_command` schützt gegen Doppelzustellung derselben `command_id`; `invalid_args` gegen
falsche `args` (z. B. `mode` ≠ `validate`/`run`). Ein `rejected` erreicht das Dashboard als
**HTTP 200** mit `state: "rejected"` — der Server hat das Kommando korrekt zugestellt, die Instanz
hat es fachlich abgelehnt.

### Reverse-Proxy: Write-Token nicht ins Log (AC-55 / RVW-6)

**Pflicht:** Der Reverse-Proxy darf `X-Fleet-Write-Token` **nicht im Klartext** protokollieren —
genauso wie `Authorization`. Zwei zulässige Wege: den Header aus dem Access-Log entfernen oder den
Wert maskieren. Ein Access-Log mit dem Header-Wert ist ein vollwertiger Schreibzugang.

- **nginx:** `log_format` listet nur die gewünschten Variablen; `X-Fleet-Write-Token` (Variable
  `$http_x_fleet_write_token`) **nicht** aufnehmen und keinen Format-String verwenden, der alle
  Request-Header ausgibt.
- **Caddy** (loggt Header strukturiert): Header im Log-Filter löschen, z. B.
  `log { format filter { request>headers>X-Fleet-Write-Token delete } }`.
- **Apache:** eigenes `LogFormat` ohne den Header; das Default-`combined` enthält keine
  Request-Header, ein `%{X-Fleet-Write-Token}i` im Format schon.
- Zusätzlich gilt: Request-Bodies nicht loggen (der Header steht dort nicht, wohl aber
  `confirm_nonce` im Body) und Fehler-Logs des Proxys auf Header-Dumps prüfen.
- Serverseitig sind die Log-Pfade bereits redigiert: `redact_text` maskiert
  `X-Fleet-Write-Token: <wert>` und `x-fleet-write-token=<wert>`, der `tail` eines Sync-Ergebnisses
  läuft durch dieselbe Funktion. Das entbindet den Proxy nicht von der Pflicht oben — der sieht den
  Header vor jeder Redaktion.

### Rollback

1. In `.meta-config/project.yaml` der Instanz `fleet.allow-remote-write: false` setzen (oder den
   Wert entfernen). Wirkt ohne Neustart ab dem nächsten Schreibkommando.
2. Optional zusätzlich am Server `--write-token-file` weglassen bzw. den Server ohne diese Datei
   neu starten — dann greift nur noch das Admin-Token.
3. Kontrolle: ein `trigger-sync` mit `{"mode": "validate"}` muss jetzt `403 write_disabled`
   liefern; ein laufender Sync wird durch den Rollback **nicht** abgebrochen.

Ein Rollback der gesamten Funktion erfolgt instanzseitig über `fleet.enabled: false`
(Abschnitt 5.2); das entfernt die Instanz aus der Fleet, statt nur Schreiben zu sperren.

### Beispiel: Remote-Sync-Lauf

Voraussetzungen: Server mit Write-Token, Instanz `active` mit `allow-remote-write: true`, eine
Wegwerf-Umgebung unter `.tmp/` (Abschnitt 9). Das Zielprojekt hat `fleet.token-file` auf
`.tmp/fleet-demo/inst.token` und `fleet.url: http://127.0.0.1:7430` gesetzt (Loopback erlaubt
`http://`).

```bash
# 1. Wegwerf-State und Tokens (Server vorher gestoppt lassen)
python3 scripts/fleet-server.py issue-token --state-dir .tmp/fleet-demo \
  --name demo --out .tmp/fleet-demo/inst.token
umask 077; openssl rand -base64 32 > .tmp/fleet-demo/write.token

# 2. Server mit Write-Token starten
python3 scripts/fleet-server.py serve --state-dir .tmp/fleet-demo \
  --port 7430 --write-token-file .tmp/fleet-demo/write.token

# 3. Admin-Token für das Dashboard: Pfad steht im Startbanner des Servers.
#    Den Wert nur in die Dashboard-Maske eintragen, nie ausgeben oder teilen.

# 4. Instanz: Admin-Server im Zielprojekt starten, damit Heartbeats laufen
python3 scripts/admin-server.py start

# 5. Schreibkommando ohne Nonce -> 428, Nonce aus der Antwort entnehmen
curl -sS -X POST http://127.0.0.1:7430/api/instances/<instance_id>/commands \
  -H "Authorization: Bearer $(cat .tmp/fleet-demo/admin.token)" \
  -H "X-Fleet-Write-Token: $(cat .tmp/fleet-demo/write.token)" \
  -H "Content-Type: application/json" \
  -d '{"type": "trigger-sync", "args": {"mode": "validate"}}'

# 6. Dasselbe Kommando mit confirm_nonce -> 202 (accepted) oder direkt 200
curl -sS -X POST http://127.0.0.1:7430/api/instances/<instance_id>/commands \
  -H "Authorization: Bearer $(cat .tmp/fleet-demo/admin.token)" \
  -H "X-Fleet-Write-Token: $(cat .tmp/fleet-demo/write.token)" \
  -H "Content-Type: application/json" \
  -d '{"type": "trigger-sync", "args": {"mode": "validate"}, "confirm_nonce": "<nonce>"}'

# 7. Bei 202 den Zustand abfragen (alle 2 s, bis Terminalzustand)
curl -sS http://127.0.0.1:7430/api/commands/<command_id> \
  -H "Authorization: Bearer $(cat .tmp/fleet-demo/admin.token)"
```

Erwartetes Ergebnis: `state: "ok"`, `result.exit_code: 0` und
`result.tail` mit höchstens 50 redigierten Zeilen der `sync.py`-Ausgabe. `{"mode": "run"}` führt
statt des Prüflaufs einen echten Sync aus (gleicher Ablauf, gleiche Gates).

Gegenproben:

| Probe | Erwartung |
|---|---|
| Schritt 6 mit demselben Nonce wiederholen | `428 confirmation_required` (Nonce verbrannt) |
| `X-Fleet-Write-Token` weglassen | `401 write_reauth_required` |
| `.meta-config/project.yaml` unlesbar machen (`chmod 000`) | nächster Lauf `rejected`/`remote_write_disabled`, kein `sync.py`-Subprozess, Instanz-Audit `write_gate_denied` |
| zweites Schreibkommando parallel | `rejected`/`busy` |
| unbekannte Instanz-ID | `404 unknown_route` |
| Instanz auf `allow-remote-write: false` | `403 write_disabled` |

Befunde und Audit-Zeilen beider Seiten (Server `<state-dir>/audit.log`, Instanz
`.meta-viz/fleet-audit.log`) beim Verifikationslauf in diesen Abschnitt übernehmen — der
End-to-End-Nachweis gehört zum Phase-3-Exit.

**Weiterführend:** `put-config` (Remote-Config-Edit) nutzt denselben Gate- und Nonce-Pfad, siehe
Abschnitt „Schreibpfad (Phase 4: Remote-Config-Edit)".

### Verifikationslauf Phase 3 (2026-11-30)

Aufgezeichnet am 2026-11-30 zwischen `17:06Z` und `17:09Z` (Commit-Stand dieser Branch,
`feat/fleet-server-f2`). Loopback-only, kein TLS, jeglicher State unter `.tmp/f2-v1/`; Tokens und
Nonces sind hier durch `<redacted>` ersetzt, Instanz-IDs durch `<instance_id>`.

**Statische Nachweise** (alle Kommandos aus der Repo-Wurzel):

| Kommando | Ergebnis |
|---|---|
| `grep -c 'FLEET_WRITE_GATE.acquire(blocking=False)' scripts/lib/fleet_client.py` | `1` (Zeile 505, Poll-Thread) |
| `grep -c 'FLEET_WRITE_GATE.release()' scripts/lib/fleet_client.py` | `2` (Zeile 514 Worker-`finally`, Zeile 549 Enqueue-Fehlerpfad) |
| `grep -c expires_at scripts/lib/fleet_client.py` | `0` — kein Ablaufvergleich im Client |
| `grep -c '^FLEET_WRITE_GATE' scripts/lib/fleet_client.py` | `1` (modulweite Definition, Zeile 65) |
| `grep -c 'Semaphore(1)' scripts/lib/fleet_client.py` | `1` (kein Instanz-Attribut) |
| `grep -c _RUN_GATE scripts/admin-server.py` | `0` (D11) |
| `grep -c 'sync already running' scripts/admin-server.py` | `0` (D11) |
| `grep -cE 'innerHTML\|outerHTML\|insertAdjacentHTML' docs/ui/fleet-ui.html` | `0` |
| `grep -c 'x-fleet-write-token' scripts/lib/redaction.py` | `1` Muster (AC-55) |
| `grep -c unknown_instance scripts/fleet-server.py` | `2` — siehe Abweichung unten |
| `wc -l` | `fleet_client.py` 785, `fleet-server.py` 1433, `redaction.py` 153, `fleet_protocol.py` 350 |

Token-Vergleiche: `grep -nE '(write_token|nonce|provided|expected).*(==|!=)|(==|!=).*(write_token|nonce|provided|expected)'`
liefert in `scripts/fleet-server.py` **0** und in `scripts/lib/fleet_protocol.py` **0** Treffer
(Vergleiche laufen ausschließlich über `hmac.compare_digest`).
`_fleet_enabled`/`self._allow_remote_write` im Gate-Pfad: **0** Code-Treffer in
`_load_write_allowed` und `_handle_write_command`; die einzigen Nennungen stehen im Docstring von
`_load_write_allowed` (`fleet_client.py:465-466`) und erklären, **warum** die gecachten Werte dort
bewusst nicht verwendet werden.

**Fehlercode-Gegenprobe** (`.tmp/f2-v1/error_codes.py`, echter `serve`-Subprozess auf freiem Port,
State `.tmp/f2-v1/state`, Write-Token `0600`, eine Instanz `online` mit `allow_remote_write: true`,
eine zweite `online` mit `false`; 15 Prüfungen, 0 Fehlschläge):

| Anfrage | Beobachtung |
|---|---|
| `POST /api/instances/ffffffffffffffff/commands` (`trigger-sync`, gültiger Write-Token) | `404`, Code `unknown_route` (**nicht** `unknown_instance`) |
| gültige Instanz, **ohne** `X-Fleet-Write-Token` | `401 write_reauth_required` |
| gültige Instanz, Write-Token, **ohne** `confirm_nonce` | `428 confirmation_required`, `confirm_nonce` vorhanden, `expires_in: 60` |
| falscher `confirm_nonce` | `428 confirmation_required` |
| gültiger `confirm_nonce` | Nonce verbraucht, Kommando eingereiht; ohne pollende Instanz endet der Dashboard-Wait nach 20 s mit `504 command_timeout` (Audit-Eintrag `confirm_used`) |
| derselbe `confirm_nonce` erneut | `428 confirmation_required` (Nonce verbrannt) |
| Instanz mit `allow_remote_write: false` | `403 write_disabled` (vor der Nonce-Prüfung) |
| `get-logs` ohne Write-Token | nicht gegatet (`504 command_timeout`, kein `401`) |

Beide Seiten protokollierten die Ablehnungen — Server-Audit (`<state-dir>/audit.log`):

```json
{"ts": "2026-11-30T17:08:12Z", "side": "server", "event": "write_gate_denied", "outcome": "denied", "instance_id": "<instance_id>", "command_id": null, "command": "trigger-sync", "actor": "dashboard", "detail": "write_reauth_required"}
{"ts": "2026-11-30T17:08:32Z", "side": "server", "event": "write_gate_denied", "outcome": "denied", "instance_id": "<instance_id>", "command_id": null, "command": "trigger-sync", "actor": "dashboard", "detail": "write_disabled"}
```

**Fail-closed-Gegenprobe** (`.tmp/f2-v1/fail_closed.py`, echter `FleetClient` mit gestubbtem
`_post_ack`, Wegwerf-Projekt unter `.tmp/f2-v1/fail-closed/project`, keine Netzwerkthreads;
14 Prüfungen, 0 Fehlschläge):

| Konfiguration | Ergebnis |
|---|---|
| `project.yaml` = `not: [valid` (Parse-Fehler) | `rejected` / `remote_write_disabled` |
| Top-Level-Liste statt Mapping | `rejected` / `remote_write_disabled` |
| kein `fleet`-Block | `rejected` / `remote_write_disabled` |
| `fleet.enabled: true`, `allow-remote-write: false` | `rejected` / `remote_write_disabled` |
| `allow-remote-write: 'yes'` (kein Bool) | `rejected` / `remote_write_disabled` |
| `project.yaml` fehlt | `rejected` / `remote_write_disabled` |

In allen sechs Fällen wurde der Write-Handler **nie** aufgerufen (`calls=0`), und das Instanz-Audit
`.meta-viz/fleet-audit.log` enthielt sechs `write_gate_denied`-Zeilen mit
`detail: "remote_write_disabled"` (`ts` des Laufs: `2026-11-30T17:08:53Z`).

Flag-Flip ohne Neustart: derselbe Client, `allow-remote-write` von `true` auf `false` und zurück
umgeschrieben — erster Lauf `accepted` → Worker-Ack `ok` (`exit_code: 0`) → nach dem Zurückschreiben
`rejected`/`remote_write_disabled`; das Busy-Gate war nach dem Terminal-Ack wieder frei
(kein Leck).

**Konfigurations- und Workflow-Prüfung:**

- `python3 scripts/sync.py --validate` → Exit `0`.
- `python3 scripts/sync.py --validate-spec-plan` → Exit `0`, Meldung
  `validate-spec-plan: no spec/plan-workflow findings — nothing to check`; keine Findings der
  Severity `ERROR` für Spec und Plan.

**Abweichung (dokumentiert, nicht blockierend):** Die Plan-Vorgabe „`unknown_instance` in
`scripts/fleet-server.py` → 0 Treffer" ist wörtlich **nicht** erfüllt — es gibt zwei Treffer:
`fleet-server.py:74` (Eintrag in der `ERROR_STATUS`-Tabelle, kein Raise) und
`fleet-server.py:383` (`_entry_locked`, genutzt von den instanzseitigen `/v1/*`-Routen). Der
Schreibpfad selbst antwortet über `_instance_row` (`fleet-server.py:781`) mit `unknown_route`/`404`;
das ist oben live belegt. Die Prüfung ist damit auf Verhaltensebene erfüllt, auf Grep-Ebene nicht.

**Nicht Teil dieses Laufs:** die Ausführung der Suiten F2-T1/T2/T3
(`tests/test_fleet_write_server.py`, `tests/test_fleet_write.py`, `tests/test_fleet_write_gate.py`
plus `tests/test_python_compat_consistency.py`); sie laufen zentral und seriell. Erst mit 6/6 grünen
Suiten ist der Phase-3-Exit vollständig.

Reproduktion: `.tmp/f2-v1/error_codes.py` und `.tmp/f2-v1/fail_closed.py` (Scratch, nicht
eingecheckt; beide Exit `0`).

---

## Schreibpfad (Phase 4: Remote-Config-Edit)

> **Zweck:** Wie `.meta-config/project.yaml` einer Instanz per `put-config` aus dem Dashboard
> geändert wird, was erlaubt ist, wie Kommentare behandelt werden und wie man zurückrollt.
> **Datenquelle:** `REMOTE_WRITE_ALLOWLIST`, `REMOTE_NEVER_WRITABLE`, `validate_put_config_args`,
> `apply_config_ops` in `scripts/lib/fleet_client.py`; `_fleet_put_config_handler`,
> `_validate_project_document` in `scripts/admin-server.py`; Spec IC-7, IC-15, D12, O-F3, R-15,
> R-17.
> **Stand:** 2026-11-30.

`put-config` durchläuft dieselbe Gate-Kette wie `trigger-sync` (Write-Token, `allow-remote-write`,
Liveness, Bestätigungs-Nonce; Abschnitt „Schreibpfad (Phase 3: Remote-Sync)"). Dieser Abschnitt
beschreibt nur, was hinzukommt.

### Ablauf

1. **`get-config`** (`{"key": "project"}`) liefert die redigierte Config und `sha256` — der Hash
   der Datei auf der Instanz. Dieser Wert ist die `base_sha256` des Schreibens.
2. **Ops zusammenstellen:** `{"op": "set", "path": "a.b", "value": …}` oder
   `{"op": "delete", "path": "a.b"}`; Pfade sind punktgetrennte einfache Schlüssel
   (`[A-Za-z0-9_-]`), höchstens **20 Ops** je Kommando. Ops werden der Reihe nach angewandt.
3. **Bestätigung:** `POST /api/instances/<id>/commands` mit
   `{"type": "put-config", "args": {"key": "project", "base_sha256": "<hex>", "ops": [...]}}`
   liefert `428 confirmation_required` mit `confirm_nonce`; Wiederholung mit dem Nonce.
   Im Dashboard übernimmt das der Dialog „Config bearbeiten"; das Ergebnis erscheint im
   Ausgabefeld des Panels „Remote-Sync".
4. **Instanz:** prüft `base_sha256` (Konstantzeitvergleich), wendet die Ops auf eine Kopie an,
   validiert das Gesamtdokument und schreibt `project.yaml` mit Modus `0600` und einem Backup.

`args` enthalten genau die Schlüssel `key` (immer `"project"`), `base_sha256` (64 Hex, klein) und
`ops`. Die Prüfreihenfolge ist: Form, dann Pfade, dann Werte.

### Erlaubte und gesperrte Pfade

**Default-Allowlist** (`REMOTE_WRITE_ALLOWLIST`, ein Eintrag erlaubt ihn und alle Unterpfade):

`dod-preset`, `rules-preset`, `conventions-preset`, `tier-preset`, `speech-mode`,
`max-parallel-agents`, `ai-providers`, `platforms`, `roles`, `model-overrides`.

**Sperrliste** (`REMOTE_NEVER_WRITABLE`, 11 Schlüssel, gewinnt immer — auch über eine erweiterte
Allowlist): `fleet`, `admin-ui`, `hooks`, `repo_containment`, `variables`, `mcp-servers`,
`mcp-registry`, `plugins`, `environments`, `allow-committed-secrets`, `provider-isolation`.
Damit kann das Gate (`fleet.allow-remote-write`) nicht remote geöffnet und `admin-ui.token`
weder gelesen noch geschrieben werden.

**Wirksame Schnittmenge:** Zusätzlich zur Allowlist gilt dieselbe Abschnittsprüfung wie in der
Admin-UI (`PROJECT_WRITABLE_SECTIONS`). `max-parallel-agents` steht in der Allowlist, ist in
dieser Menge aber nicht enthalten und daher remote **weder setz- noch löschbar** (O-F3); ein
Versuch endet nach `accepted` mit `error/invalid_config`. Löschungen ganzer Abschnitte werden
gegen dieselbe Menge geprüft.

**Werte:** Werte von `ai-providers` und `model-overrides` werden wie in der Admin-UI nicht
inhaltlich validiert (R-15). Ein gültiger Write verändert damit persistierte Agent-Konfiguration
ohne Wertvalidierung und ohne zweite Freigabe (RVW-9).

**Redaktionsmarker:** Werte, die `[REDACTED]` oder irgendeine Folge `***` enthalten (auch
verschachtelt), werden mit `rejected/redacted_value` abgelehnt — sonst würde ein aus `get-config`
zurückgespielter, geschwärzter Wert das Original überschreiben. Der Dialog blockiert clientseitig nur
`[REDACTED]`; `***` lehnt erst die Instanz ab.

### Validierung auf dem zusammengeführten Dokument

Die Instanz validiert das Dokument **nach** Anwenden der Ops (bestehend + neu) mit denselben sechs
Prüfungen wie `PUT /api/config/project` der Admin-UI (AC-53): Schreibbarkeit der Abschnitte,
`provider-options`, `context-profile` und `provider-overrides`, `commit`, Test-Umgebungen. Ein
Verstoß ergibt `error/invalid_config`; die Datei bleibt unverändert. Ein `set` unterhalb eines
bestehenden, aber leeren Abschnitts (Wert `null`) legt das Mapping an — ein leerer Abschnitt
verhält sich für `set` wie ein fehlender. `error/invalid_args` ergibt dagegen ein `delete` auf
einen nicht vorhandenen Pfad (auch durch einen `null`-Abschnitt hindurch) sowie jeder Pfad über
einen Nicht-Mapping-Knoten (String, Liste).

### Kommentare (D12, R-17)

`put-config` schreibt immer mit Round-Trip-Guard: Vor Backup und Schreiben wird der Text auf
Kommentar- und Schlüsselreihenfolge-Verlust geprüft, **auch** wenn der Segment-Patch gelingt
(`lib.yaml_patch.patch_top_level`). Der Patch rendert geänderte Top-Level-Abschnitte neu; dabei
gehen eingerückte und Inline-Kommentare dieses Abschnitts verloren.

`error/comments_lost` bedeutet: Das Schreiben würde Kommentare verlieren oder die
Schlüsselreihenfolge ändern. Das tritt auf, wenn

- die Datei nicht patchbar ist (Anker/Alias, Multi-Dokument, Tabs, Self-Check-Mismatch) **und**
  Kommentare enthält (oder sich die Schlüsselreihenfolge ändern würde) — eine nicht patchbare
  Datei **ohne** Kommentare wird per Vollausgabe geschrieben (Anker werden umbenannt, z. B.
  `&id001`) und gelingt, oder
- ein Kommentar **innerhalb** eines geänderten Top-Level-Abschnitts steht (Inline oder
  eingerückt), ein kommentierter Abschnitt gelöscht wird oder sich die Schlüsselreihenfolge ändert.

Erhalten bleiben nur Kommentare in Spalte 0 oberhalb eines Schlüssels sowie alle Kommentare
unveränderter Abschnitte. Bei `comments_lost` bleibt die Datei unverändert, es entsteht **kein
Backup**, und es gibt **kein Remote-Opt-in** (es wird nie ein verlustbehaftetes Schreiben angeboten; die Meldung ist
fest und benennt die Fälle: "Write refused: it would drop comments or change key order (file with comments not patchable, comment in a changed section, or commented section deleted). Edit locally.").

**Abhilfe:** Datei vor Ort manuell bearbeiten oder die Kommentare bewusst entfernen.

### Ergebnis und Fehlercodes

Ok-Result ausschließlich `{"backup": "<basename>"}`. `backup` ist ein **Basename**, kein Pfad
(`project.yaml.bak.<UTC-Zeitstempel>`), oder `null`. Ein `set` auf den bereits vorhandenen Wert
ist ein No-op und liefert trotzdem `ok` mit Backup. Das Backup wird mit Modus `0600` angelegt (R-20, umask-unabhängig).

| Code | Zustand | Ursache |
|---|---|---|
| `invalid_args` | `rejected` vor `accepted` | Form (Keys, `key` ≠ `project`, kein 64-Hex, > 20 Ops, Pfad ungültig) |
| `path_not_writable` | `rejected` vor `accepted` | Pfad nicht in der Allowlist oder gesperrt |
| `redacted_value` | `rejected` vor `accepted` | Wert enthält Redaktionsmarker |
| `base_hash_mismatch` | `error` nach `accepted` | Datei hat sich seit `get-config` geändert; neu lesen |
| `invalid_args` | `error` nach `accepted` | `apply_config_ops` scheitert: `delete` auf fehlenden Pfad oder durch einen `null`-Abschnitt, Pfad über einen Nicht-Mapping-Knoten (`set` legt fehlende **und** leere Abschnitte an) |
| `invalid_config` | `error` nach `accepted` | Validierung des Gesamtdokuments |
| `comments_lost` | `error` nach `accepted` | Schreiben würde Kommentare verlieren oder Reihenfolge ändern (siehe oben) |
| `internal_error` | `error` nach `accepted` | unerwarteter Fehler, Details nur im Server-Log |

Der Fleet-Server selbst liefert zusätzlich `404 unknown_route` (**nicht** `unknown_instance`) bei
unbekannter Instanz-ID.

### Backup-Wiederherstellung

1. `backup` aus dem Ack notieren (Basename, z. B. `project.yaml.bak.20261130_171500_UTC`).
2. Die Datei liegt **neben** `.meta-config/project.yaml`, im selben Verzeichnis.
3. Zurückkopieren: `cp .meta-config/<backup> .meta-config/project.yaml`
4. Rechte setzen: `chmod 600 .meta-config/project.yaml`
5. Kontrolle: `python3 scripts/sync.py --validate`.

Es werden höchstens 5 Backups gehalten (`ConfigManager`, älteste fallen weg).

### Beispiel: Remote-Config-Edit

Aufgezeichnet am 2026-11-30 (Verifikationslauf F2-V2). Echter `FleetClient` mit dem echten
Handler `_fleet_put_config_handler` aus `scripts/admin-server.py` auf einem Wegwerf-Projekt unter
`.tmp/f2-v2/proj` (`allow-remote-write: true`, kein Netzwerk, `_post_ack` abgefangen; Scratch-Skript
`.tmp/f2-v2/e2e.py`, nicht eingecheckt, 14 Prüfungen, 0 Fehlschläge). Der Browser-Dialog
„Config bearbeiten" wurde in einem separaten Browser-Smoke bedient (siehe unten).

| Lauf | Ops | Beobachtung |
|---|---|---|
| 1. kommentarfreie `project.yaml` | `set dod-preset rapid-prototyping` | Erst-Ack `accepted`, Terminal-Ack `ok` mit `result.backup` = `project.yaml.bak.<UTC-Zeitstempel>` (nur Basename); Datei Modus `0600`; neuer Wert in der Datei |
| Wiederherstellung | `cp .meta-config/<backup> .meta-config/project.yaml`, `chmod 600` | Datei-SHA-256 identisch mit dem Stand vor dem Lauf |
| 2. **patchbare** kommentierte Datei (Kommentare in Spalte 0 über Top-Level-Schlüsseln) | `set model-overrides.developer y` | Terminal-Ack `ok`; Ergebnis byte-identisch zum Original mit genau der einen geänderten Zeile (alle Kommentare und die Schlüsselreihenfolge erhalten, AC-45); Modus `0600` |
| Gegenprobe gesperrter Pfad | `set fleet.enabled false` | `rejected` / `path_not_writable`; Datei unverändert, kein Backup |
| 3. **nicht patchbare** Datei (Anker/Alias plus Kommentar) | `set dod-preset rapid-prototyping` | Terminal-Ack `error` / `comments_lost` (Meldung im Lauf noch der alte Text `project.yaml is not patchable without losing comments; edit the file locally`; seither der Text aus dem Abschnitt „Schreibpfad (Phase 4)" oben, der die Fälle benennt); `config_file_sha256` vor und nach dem Lauf identisch, kein Backup |

Hinweis zum Wegwerf-Projekt: der Schreibvorgang gibt auf stderr Schema-Warnungen
(`'project' is a required property` u. ä.) aus, weil die Fixture-Datei bewusst minimal ist; sie
brechen das Schreiben nicht ab.

**Statische Nachweise** (AC-53, IC-15; Kommandos aus der Repo-Wurzel):

| Prüfung | Ergebnis |
|---|---|
| `grep -n _validate_project_document scripts/admin-server.py` | 3 Treffer: Definition, Aufruf in `_route_put_config`, Aufruf im Fleet-Handler |
| Rumpf von `_validate_project_document` | genau die sechs Aufrufe `_assert_project_update_writable`, `_validate_project_provider_options`, `_guard_context_profile_write` (2x), `_guard_commit_write`, `_guard_test_environments_config`; kein `_guard_model_block_write` |
| `_guard_model_block_write` im Fleet-Handler | 0 (einziger Aufruf in `_write_project_section`) |
| `_guard_commit_write(` / `_guard_test_environments_config(` in `_route_put_config` | je 0 |
| `REMOTE_NEVER_WRITABLE` | genau die 11 Schlüssel aus IC-15 |
| `roundtrip_guard=True` | 1 Aufruf (in `_fleet_put_config_handler`) |
| `allow_lossy` im Fleet-Handler-Code / in `fleet_client.py` | 0 Treffer in beiden, auch im Docstring des Handlers |
| Zeilen | `fleet_client.py` 873 (Grenze 900), `fleet-server.py` 1442 (1500), `redaction.py` 153 (250), `fleet_protocol.py` 350 (350), `fleet-ui.html` 1474 |

**Browser-Smoke (2026-11-30):** Der Dashboard-Dialog „Config bearbeiten" wurde im Browser gegen
einen echten Server bedient: 5 Szenarien PASS (Screenshots unter `.tmp/smoke/`, nicht
eingecheckt). Nach einem fehlgeschlagenen `get-config` leert sich der Editor selbst (Hash,
Op-Zeilen und „Absenden" verschwinden, nur die Fehlermeldung bleibt), damit kein veralteter
`base_sha256` abgesendet werden kann. Im Smoke hatte das Backup noch Modus `0664` (umask); seither
legt `ConfigManager._backup` Backups mit `0600` an (R-20, umask-unabhängig, siehe Spec-Errata).

**Nicht Teil dieser Läufe:** die Varianten `instance_offline` und widerrufene Instanz (`revoked`)
wurden im Browser nicht getestet; die Dialoglogik dafür ist nur durch Tests
(`tests/test_fleet_put_config*.py`) belegt.

### Restrisiken und Betriebshinweise

- **Paralleler Sync (R-16):** Der Fleet-Write und ein lokaler Admin-UI-Write sind nicht
  gegeneinander gesperrt (D11).
- **Restfenster (PA-5):** Zwischen Hash-Prüfung (`base_sha256`) und Schreiben gibt es keine
  Dateisperre. Admin-UI-Schreibzugriffe sind nicht über `base_sha256` abgesichert; ein in diesem
  Fenster überschriebener Stand ist über das Backup wiederherstellbar.
- **Timeout ≠ nicht ausgeführt (RVW-10):** At-most-once gilt für die Zustellung, nicht für die
  Wirkung. Ein `command_timeout` nach `accepted` heißt „Zustand unbekannt"; vor einer Wiederholung
  `get-config` neu lesen bzw. `GET /api/commands/<id>` abfragen.
- **Write-Token im Proxy-Log (RVW-6, AC-55):** Der Reverse-Proxy darf `X-Fleet-Write-Token` nicht
  im Klartext protokollieren oder muss ihn maskieren (Abschnitt „Reverse-Proxy: Write-Token nicht
  ins Log").
- **Dateirechte (R-20, RVW-8):** Backups (`*.bak.*`) werden mit `0600` angelegt (umask-unabhängig);
  die kurzlebige `.tmp`-Datei vor `os.replace` erbt die umask, das Ergebnis wird auf `0600` gesetzt.
  Ältere Backups können weiterhin lockerere Rechte haben; Verzeichnis `.meta-config/` schützen.
- **Kein Inhalts-Fingerabdruck im Audit (R-19, RVW-7):** Geänderte Keys sind nur über die max. 5
  Backups rekonstruierbar.
- **Dashboard (R-18, RVW-11):** CSP mit `'unsafe-inline'` bleibt ein Restrisiko. Das
  Write-Token liegt nur im JS-Speicher des Tabs (kein `sessionStorage`/`localStorage`,
  Audit #1593); ein Reload verwirft es.

### Rollback

Wie Phase 3: `fleet.allow-remote-write: false` in `.meta-config/project.yaml` der Instanz setzen
(wirkt ab dem nächsten Schreibkommando; das Gate selbst ist remote nicht änderbar). Einzelne
Änderungen über die Backup-Wiederherstellung oben zurücknehmen.

---

## Container-Deployment

Der Server läuft als einzelner Container. Das Image enthält nur die Python-Stdlib
(`scripts/fleet-server.py` importiert ausschließlich `lib.fleet_protocol` und
`lib.redaction`) — **kein PyYAML**, kein `pip install`. PyYAML ist nur für die
Client-Seite (`sync.py`, CLI-Helfer) nötig.

### Image bauen (reproduzierbar)

Das Basis-Image ist im `Dockerfile` per OCI-Index-Digest gepinnt
(`python:3.12-slim@sha256:…`), der Tag bleibt nur zur Lesbarkeit stehen. Der
Build setzt `SOURCE_DATE_EPOCH` auf das Datum des letzten Commits — ein fester
Input, damit derselbe Tree dieselbe Image-ID erzeugt. Der exakte, verifizierte
Befehl (Docker-Format-Tar mit zurückgeschriebenen Timestamps, danach laden):

```bash
SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)"
docker buildx build --no-cache --platform linux/amd64 --provenance=false \
  --build-arg SOURCE_DATE_EPOCH="$SOURCE_DATE_EPOCH" \
  --output type=docker,dest=/tmp/fleet-image.tar,rewrite-timestamp=true,unpack=false,name=agent-meta-fleet:local \
  --iidfile /tmp/fleet-image.iid .
docker load -i /tmp/fleet-image.tar
```

`--load` ist bewusst NICHT im Einsatz: BuildKit stempelt Verzeichnis-mtimes mit
der Wanduhr, und `--load` lässt sich nicht mit `rewrite-timestamp` kombinieren
(Unpack-Konflikt). `--provenance=false` ist ebenfalls Pflicht — Attestierungen
machen die `--iidfile` instabil. Ein Cache ist im Normalmodus erlaubt; die
Verifikation baut mit `--no-cache`.

`scripts/build-fleet-image.sh` führt genau diesen Build aus, löst
`SOURCE_DATE_EPOCH` aus `git log -1 --format=%ct` auf, lädt den Tar und gibt
Epoch, Image-ID und den exakten Befehl aus. `FLEET_IMAGE_TAG` überschreibt den
lokalen Tag; gepusht wird nichts.

Zwei-Build-Verifikation: `scripts/build-fleet-image.sh --verify-reproducible`
baut zweimal mit `--no-cache` in getrennte Tars/`--iidfile`s, vergleicht die
iidfile-IDs und bricht bei Abweichung mit beiden IDs und Exit-Code ≠ 0 ab. Der
Image-**ID** (iidfile/Config-Digest) ist der Reproduzierbarkeits-Check — nie
Tar-Checksums, nie der Tag. Unter dem containerd Image Store meldet
`docker image inspect .Id` den Manifest-Digest; vergleiche den iidfile/Config-
Digest (oder `.Id`) konsistent, mische beide nie und vergleiche nie
Tar-Checksums (der Wrapper-Tar ist nicht-deterministisch, der Image-Payload ist
identisch).

Der Build-Context bleibt minimal: `.dockerignore` schließt `.git`,
`**/__pycache__`, `**/*.pyc`, `**/*.pyo`, `**/certs`, `**/*.env` und
`**/*.token` aus. `PYTHONDONTWRITEBYTECODE=1` verhindert `.pyc`-Artefakte im
Image; Zertifikate und Tokens werden nie mitgebaut (keine Secrets im Image).

### `docker run` mit Volume und Zertifikaten

```bash
mkdir -p ./certs ./fleet-data && chmod 700 ./fleet-data
# tls.crt/tls.key nach ./certs legen (PEM, Key 0600)

docker run -d --name fleet-server \
  -p 7430:7430 \
  -v "$PWD/fleet-data:/data" \
  -v "$PWD/certs:/certs:ro" \
  --read-only --tmpfs /tmp \
  --security-opt no-new-privileges:true \
  agent-meta-fleet:local
```

Das Image bringt ein benanntes Volume `/data` mit (`VOLUME ["/data"]`); ohne `-v`
legt Docker ein anonymes Volume an — für Neustarts lieber ein benanntes Volume
oder ein Bind-Mount verwenden. Beim ersten Start legt der Server
`/data/admin.token` (`0600`) an und gibt nur den Pfad aus; ab dann gilt dieser
Datei-Token. Den Wert holt man mit
`docker exec fleet-server cat /data/admin.token`.

### Compose

```bash
docker compose -f docker-compose.fleet.yml up -d --build
```

Enthalten sind `read_only: true`, `tmpfs: /tmp`, `no-new-privileges`, das Volume
`fleet-data:/data` und der Read-only-Mount `./certs:/certs:ro`. Die Compose-Datei
setzt **keine** Token-Umgebungsvariable.

### Token-Behandlung

- **Niemals im Image backen, nie über die Umgebung, nie über die URL.** Der
  Admin-Token ist die Datei `/data/admin.token` auf dem State-Volume (`0600`); er
  wird beim ersten Start erzeugt oder vor dem Start dort abgelegt. Ausgegeben wird
  nur der Pfad.
- **Eigenen Token vorgeben (optional):** vor dem ersten Start eine `0600`-Datei als
  `/data/admin.token` im Volume anlegen, z. B.
  `docker compose -f docker-compose.fleet.yml run --rm --entrypoint sh fleet-server \`
  `-c 'umask 077; cat > /data/admin.token' < ~/.secrets/fleet-admin.token`.
  Alternativ ohne Volume-Schreibzugriff: einen Mount auf `/run/secrets/admin.token`
  legen und den Container mit `--admin-token-file /run/secrets/admin.token` starten
  (überschreibt das `CMD`).
- **Reines `docker run` ohne Token-Mount: kein Fehler.** Dann legt der Server beim
  ersten Start `/data/admin.token` mit `0600` an und gibt den Pfad auf stdout aus;
  ab dann gilt dieser Datei-Token.
- Instanz-Tokens werden im Container gegen dasselbe State-Volume erzeugt —
  **immer mit `--state-dir /data`**, sonst schreibt die CLI nach ihrem Default
  `~/.agent-meta-fleet` (im Container) und die Instanz landet in einem Registry, das
  der laufende Server nie liest.
- **Erst Token, dann Server.** Ein `run`/`exec` gegen einen **laufenden** Container ist
  wirkungslos: der Server hat `registry.json` beim Start geladen und schreibt danach seinen
  Speicherzustand zurück (Flush alle 60 s und beim Beenden), also wird der neue Eintrag beim
  nächsten Flush überschrieben. Die `serve_running`-Sperre hilft hier nicht — `docker compose
  run`/`exec` laufen in einem eigenen PID-Namespace und sehen die PID-Datei des Servers nicht.
- **Offline-Fall (empfohlen): Container stoppen → Token ausstellen → Container starten.**

  ```bash
  docker compose -f docker-compose.fleet.yml stop fleet-server

  docker compose -f docker-compose.fleet.yml run --rm --entrypoint python3 fleet-server \
    scripts/fleet-server.py issue-token --name my-repo --out /data/my-repo.token \
    --state-dir /data

  docker compose -f docker-compose.fleet.yml start fleet-server
  docker compose -f docker-compose.fleet.yml exec fleet-server cat /data/my-repo.token
  ```

  `docker compose run` nutzt dasselbe Volume `fleet-data` wie der Server. Bei reinem `docker run`
  stattdessen dasselbe Verzeichnis des Servers bind-mounten:

  ```bash
  docker run --rm -v "$PWD/fleet-data:/data" --entrypoint python3 agent-meta-fleet:local \
    scripts/fleet-server.py issue-token --name my-repo --out /data/my-repo.token \
    --state-dir /data
  ```

  `--out` liegt bewusst unter `/data`: der Rootfs ist read-only, und nur `/data`
  überlebt den Container.
- **Neustart-Fall:** Wird ein Token doch gegen den laufenden Container ausgestellt, ist es erst
  nach `docker compose -f docker-compose.fleet.yml restart fleet-server` sichtbar — und nur, wenn
  der alte Prozess vorher gestoppt wurde (sonst kann sein Flush den Eintrag überschreiben).
  `exec`/`run` allein genügt nie.

### Read-only Rootfs

Der Container läuft mit `read_only: true`; einzig beschreibbar sind `/data` (State)
und `/tmp` (tmpfs, u. a. für `tempfile`). `PYTHONDONTWRITEBYTECODE=1` verhindert
`__pycache__`-Schreibversuche im App-Verzeichnis, `PYTHONUNBUFFERED=1` sorgt für
direkte Log-Ausgabe.

**Wichtig:** Das State-Dir muss `0700` haben und dem Container-User (`uid 10001`)
gehören — der Server verweigert group-/other-zugängliche State-Dirs (Exit `2`).
Das Image legt `/data` deshalb mit `0700` an; bei Bind-Mounts vorher
`chown 10001:10001` und `chmod 700` setzen.

### Healthcheck

Das Image definiert einen `HEALTHCHECK` gegen das tokenfreie `GET /healthz`
(`{"status":"ok"}`): zuerst `https://127.0.0.1:7430/healthz` mit unverifiziertem
SSL-Context, danach Fallback auf `http` — passend für beide TLS-Varianten.
Intervall 30 s, Timeout 5 s, 3 Retries, `--start-period=10s`.

### TLS-Entscheidung

**Default: TLS terminiert im Container.** `CMD` bindet `0.0.0.0` und übergibt
`--tls-cert /certs/tls.crt --tls-key /certs/tls.key` (Read-only-Mount). Der Server
verweigert einen Nicht-Loopback-Bind ohne TLS mit Exit `2` — bewusst fail-closed,
damit ein vergessener Cert-Mount nicht still als Klartext-Endpunkt endet.

**Alternative (nicht Default): Reverse-Proxy im selben Network-Namespace**, z. B.
Sidecar, der TLS terminiert und den Server auf `127.0.0.1` bindet. Dafür muss `CMD`
überschrieben werden (`--host 127.0.0.1` ohne `--tls-*`) — **`--state-dir /data`
muss dabei erhalten bleiben**, sonst schreibt der Server in `~/.agent-meta-fleet`
im read-only Rootfs und startet nicht. Der Proxy muss im selben
Pod/Container-Namespace laufen. **Caveat:** Ein `-p 7430:7430` von außen auf einen
Loopback-Bind funktioniert nicht, und ohne TLS im Container ist die Strecke
Proxy → Server unverschlüsselt; nur in einer vertrauenswürdigen, isolierten
Netzwerkzone zulässig.

### Fail-closed ohne Zertifikate

Fehlt `/certs/tls.crt` bzw. `/certs/tls.key`, bricht der Start mit
`refusing to bind on non-loopback host without TLS` bzw. `cannot load TLS
certificate/key` und Exit-Code `2` ab. Der Container bleibt dann in
`Restarting`/`unhealthy` — das ist gewollt und kein Deployment-Fehler, sondern der
Hinweis auf den fehlenden Cert-Mount.
