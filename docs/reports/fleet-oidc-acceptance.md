# Fleet-Server OIDC — Abnahmebericht (task-14)

> Status: unvollständig (Keycloak bestanden, Zitadel offen)
> Datum: 2026-12-24 · Spec: [SPEC-fleet-oidc-generic](../specs/2026-12-23-fleet-oidc-generic-spec.md), AC 12 und 13
> Stand: Branch `feat/fleet-oidc`, Commit `062c7dab`, Image lokal gebaut mit `scripts/build-fleet-image.sh`

## Ergebnis

- Keycloak 26.3: Punkte 1 bis 10 bestanden, ohne W1 und W2; einzige Abweichung am Deployment ist W3 (lokale CA).
- D1, D2 und D3 aus dem Lauf auf `1ac2c72d` sind behoben (beobachtet, unten).
- Zitadel: alle 10 Punkte OPEN (Instanz und Secrets fehlen). AC 12 ist damit nur für Keycloak belegt.
- `break_glass_token: false` im Deployment noch nicht setzen; Lockout-Punkt in #1691 nicht schließen.

## Umgebung

- Keycloak 26.3, Caddy (`caddy:2-alpine`), oauth2-proxy `v7.15.6` und fleet-server im eigenen Compose-Projekt `fleetacc1691r2`; TLS aus neuer Wegwerf-CA; alle Secrets neu erzeugt.
- `deploy/fleet/docker-compose.oidc.yml` und `Caddyfile` wie ausgeliefert (Caddyfile byte-identisch kopiert, Port `7430:8443` auf allen Adressen).
- Einzige Abweichung am Deployment: W3 (CA-Datei in fleet-server und oauth2-proxy, `SSL_CERT_FILE`). W1 und W2 entfallen.
- Testgerüst: Keycloak-Dienst und festes Subnetz im Override.

## Punkte (Keycloak)

| # | Punkt | Ergebnis | Beobachtung |
|---|---|---|---|
| 1 | Start, `OIDC enabled`, Discovery, JWKS, Healthcheck | PASS | `up -d` ohne W1/W2; Log `OIDC enabled`, Healthcheck `healthy`, `/healthz` über Caddy 200; kein `Errno 98`, keine `Bad request`-Zeilen. Solange Keycloak noch nicht erreichbar war, Neustarts mit `jwks_unavailable` (H8). |
| 2 | Login je Rolle, ohne Rolle 403 | PASS | viewer, operator, admin: `/api/instances` 200 (12 Instanzen). Ohne Rolle: 403 `insufficient_role`, UI-Hinweis, "Abmelden" sichtbar. viewer: `get-logs` und `trigger-sync` 403. |
| 3 | `get-logs`, `trigger-sync` (Stub-Handler) | PASS | operator: `get-logs` 200, auch in der UI sichtbar; `trigger-sync` 403. admin: ohne Write-Token 401, mit Token 428 mit Nonce, mit Nonce 200 `ok`. Write per API, nicht per UI-Klick. `sync.py` lief nicht. |
| 4 | Ablauf und Refresh | PASS | Token-Laufzeit 300 s. Aktive Sitzung 200 bei t+200/270/345/400 s; unbenutzte Sitzung 200 bei t+400 s; oauth2-proxy protokolliert `Refreshing session`. |
| 5 | Schlüsselrotation | PASS | Neuer Browser-Login 200; altes Token nach 40 s 401 `unknown kid`; neues Token 200. Ein direkt nach der ersten Rotation ausgestelltes Token erhielt 401 (H1). |
| 6 | CSRF | PASS | POST mit gültigem Cookie: fremder `Origin` 403 `cross_origin`; eigener oder fehlender `Origin` 200. |
| 7 | Maschinen-Token | PASS | Client Credentials, Rolle operator: GET 200, `get-logs` 200, `trigger-sync` 403; verfälschte Signatur 401. |
| 8 | Instanzen über Caddy, mehr als 8 Verbindungen | PASS | 12 Instanzen online (echter `FleetClient`, Zertifikats-Pinning, Stub-Handler), 12 bis 13 gleichzeitige Verbindungen; 12 parallele `get-logs` alle 200; nach Server-Neustarts wieder 12 online. |
| 9 | `break_glass_token` | PASS | `true`: Admin-Token 200, OIDC 200. `false` (nach `compose restart`): Admin-Token 401, OIDC 200, Log `break-glass token disabled`. |
| 10 | Abmelden | PASS | Frische, lang laufende und erst nach Token-Ablauf (t+740 s) wieder geöffnete Sitzung: "Abmelden" führt mit `id_token_hint` und `post_logout_redirect_uri` über Keycloak auf `/logged-out`; `GET /api/instances` 401; `/` verlangt wieder Benutzername und Passwort. |

Zitadel: alle 10 Punkte OPEN.

## Frühere Befunde

| ID | Status | Beobachtung auf `062c7dab` |
|---|---|---|
| D1 Portkonflikt | behoben | Stack startet wie ausgeliefert (`7430:8443`), kein `Errno 98`. |
| D2 Healthcheck-Fehlerzeilen | behoben | Compose-Healthcheck `healthy`, keine `Bad request`-Zeilen. |
| D3 Neustartschleife | behoben | `stop` (Exit 0) + `start`, `restart`, `kill` (SIGKILL) + `start`, `up --force-recreate`: jeweils `healthy`, kein `serve_running`, 0 automatische Neustarts. |

State-Dir-Lock: bei laufendem Server wurden `issue-token` und ein zweites `serve` auf demselben Volume (`compose run`) mit `serve_running` abgewiesen; nach `stop` funktionierte `issue-token` (12 Tokens).

Neue Defekte: keine.

## Hinweise (kein Abnahmefehler)

- H1 (erneut beobachtet): Ein Token mit neuem `kid` direkt nach der Rotation erhielt 401; in einem zweiten Lauf mit 8 s Abstand sofort 200. Passt zur Drosselung des erzwungenen Refresh (höchstens einmal je 5 s).
- H2: Im Proxy-Modus bleibt das Feld "Fleet-Admin-Token" sichtbar; ohne Rolle steht in der Tabelle "Kein Token gesetzt.".
- H3: viewer erhält beim Laden 403 auf `GET /api/model-catalog` (Konsolenfehler). Der 403 auf `/` bei allen Rollen ist die Sign-in-Seite von oauth2-proxy.
- H4: `/logged-out` nennt auch nach erfolgreicher IdP-Abmeldung, dass die IdP-Sitzung weiterbestehen kann.
- H5: `SSL_CERT_FILE` hat in fleet-server und oauth2-proxy funktioniert.
- H8: Ist der IdP beim Start nicht erreichbar, beenden sich fleet-server (`jwks_unavailable`) und oauth2-proxy und werden neu gestartet, bis die Discovery gelingt (hier 11 Neustarts des fleet-server während des Keycloak-Starts).

## Nicht geprüft

- Zitadel: alle Punkte offen.
- Entra ID, Okta, Authentik, Dex: nicht live getestet; nur durch Fixtures belegt.
- Client-Rollen bei Keycloak, Browser-Zertifikatsvertrauen (Zertifikatsfehler im headless Chromium ignoriert), sehr große Cookies und Tokens.
- `docker-compose.fleet.yml` (TLS im Container, Image-Default-Healthcheck).
- Veröffentlichtes Image und Publish-Job (kein Push).
- Barrierefreiheit und visuelle Regression (nicht Teil von task-14).
