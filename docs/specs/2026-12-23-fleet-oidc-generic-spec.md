# Fleet-Server: generisches OIDC, Browser-Login, Image-Publish — Spec

> Status: APPROVED (2026-12-23, mit Änderung: Abmelden beendet auch die IdP-Sitzung)
> Datum: 2026-12-23 · Klasse: Architectural (öffentlicher Contract, Deployment, CI)
> Trace-Anker: spec-id: SPEC-fleet-oidc-generic

## Problem

OIDC-Bearer-JWT für `/api/*` existiert (#1518), ist aber auf Zitadel zugeschnitten, hat keinen Browser-Login, läuft nicht im Container und wurde nie gegen einen echten IdP abgenommen. Ein Release veröffentlicht kein Image.

## Ziel

- Jeder OIDC-Provider, der RS256-signierte JWTs mit `iss`, `aud`, `exp`, `iat` liefert, ist allein per Konfiguration nutzbar (Zitadel, Keycloak, Authentik, Entra ID, Okta Custom Authorization Server, Dex).
- Browser-Login über oauth2-proxy.
- Abmelden in der Fleet-UI beendet Proxy- und IdP-Sitzung (OIDC RP-Initiated Logout 1.0).
- `ghcr.io`-Image bei jedem `v*`-Tag.
- Bestehende Configs und Token-Betrieb verhalten sich unverändert (Ausnahmen: Abschnitt Verhaltensänderungen).

## Nicht-Ziele

- Opaque Access-Tokens / Token-Introspection (RFC 7662).
- ES256, PS256, EdDSA, HMAC. RS256 ist für jeden OP verpflichtend anzubieten (OIDC Discovery 1.0 §3, `id_token_signing_alg_values_supported`).
- Natives Login im Server, Vertrauen in Identitäts-Header.
- Entra Groups-Overage (>200 Gruppen, `_claim_names`): App Roles verwenden.
- Multi-Tenant mit Issuer-Template (Entra `common`), mehrere Issuer gleichzeitig.
- Front-/Back-Channel-Logout (eine Abmeldung beim IdP beendet die Proxy-Sitzung nicht), Token-Revocation (ein ID-Token bleibt bis `exp` gültig).
- arm64, Lockout nach Fehlversuchen (#1691, bewusst nicht umgesetzt).

## Ist-Befund: Zitadel-Kopplungen und generische Lücken

| Stelle | Befund |
|---|---|
| `scripts/lib/fleet_auth.py:51-54,241,255,330,499,582` | Default `role_claim` ist `urn:zitadel:iam:org:project:roles` |
| `scripts/lib/fleet_auth.py:334` | `role_claim` nur Top-Level; Keycloak `realm_access.roles` / `resource_access.<client>.roles` nicht erreichbar |
| `scripts/lib/fleet_auth.py:212,249` | genau eine `audience` |
| `scripts/lib/fleet_auth.py:306-307` | `kid` zwingend, auch bei Ein-Key-JWKS |
| `scripts/lib/fleet_auth.py:394` | Redirects (auch auf `http://`) werden gefolgt, Antwortgröße unbegrenzt |
| `scripts/lib/fleet_auth.py:475-478` | Discovery ohne `issuer` wird akzeptiert (Discovery §4.3 verlangt Gleichheit) |
| `scripts/lib/fleet_auth.py:146` | keine Mindest-Schlüssellänge (RFC 7518 §3.3: mindestens 2048 Bit) |
| `scripts/lib/fleet_auth.py:1`, `config/project-config.schema.json:2940,2945,2947`, `docs/howto/fleet-server.md:495,538-612` | Zitadel-Texte |
| `scripts/lib/config.py:1598` | Warnung kennt `audience` nur als String |
| `scripts/fleet-server.py:871` | Audit-Zeile je erfolgreichem Request (5-s-Polling) |
| `scripts/fleet-server.py:1084-1085,1132` | Limit 8 gleichzeitige Verbindungen je Nicht-Loopback-IP; ein Proxy in eigenem Netz-Namespace würde alle Instanzen drosseln |
| `tests/_fleet_auth_helpers.py:25`, Szenario `111-fleet-oidc-auth` | nur Zitadel-Claimform, 512-Bit-Key |

## Entwurf

### Konfiguration (abwärtskompatibel)

```yaml
auth:
  oidc:
    enabled: true
    issuer: "https://idp.example/realms/ops"
    audience: ["agent-meta-fleet"]          # String oder Liste; ein Treffer genügt
    role_claim: ["realm_access", "roles"]   # String = ein Top-Level-Key (literal), Liste = Pfad
    role_map: {ops-admins: fleet-admin}
    jwks_uri: ""                            # optional, sonst Discovery
    leeway_seconds: 30
    jwks_ttl_seconds: 300                   # Untergrenze 5 s (kleinere Werte werden angehoben)
    end_session_endpoint: ""                # optional, sonst Discovery
    post_logout_redirect_uri: "https://fleet.example:7430/logged-out"  # beim IdP registriert; leer: IdP zeigt eigene Seite
  break_glass_token: false
```

Ein String wird nie an `.`, `:` oder `/` zerlegt: `urn:zitadel:...` und `https://example.com/roles` bleiben literale Keys. Default von `role_claim` bleibt der Zitadel-Wert.

Claim-Wert: Liste von Strings, Map (Keys = Rollen) oder einzelner String.

### Provider-Matrix

| Provider | Issuer | `role_claim` | Hinweis | Beleg |
|---|---|---|---|---|
| Zitadel | Instanz-URL | `urn:zitadel:iam:org:project:roles` | Rollen im ID-Token aktivieren; API-Clients: Access-Token-Typ JWT | zitadel.com/docs/apis/openidoauth/claims |
| Keycloak | `https://host/realms/<realm>` | `["realm_access","roles"]` | Rollen-Mapper ins ID-Token; API-Clients: Audience-Mapper | Live-Abnahme (Doku-Abschnitt nicht belegt) |
| Authentik | `https://host/application/o/<slug>/` | `groups` | Signing Key wählen, sonst HS256 und damit abgelehnt | docs.goauthentik.io/add-secure-apps/providers/oauth2 |
| Entra ID | `https://login.microsoftonline.com/<tenant>/v2.0` | `roles` | App Roles; `aud` = Client-ID; v1-Tokens haben anderen Issuer; `email` nicht garantiert | learn.microsoft.com, id-token- und access-token-claims-reference |
| Okta | `https://<org>/oauth2/<server-id>` | `groups` | Tokens des Org-Servers sind nicht für eigene Validierung gedacht | developer.okta.com/docs/concepts/auth-servers |
| Dex | Dex-URL | `groups` | Scope `groups`; keine Rollen; Gruppen hängen vom Connector ab | dexidp.io/docs/configuration/custom-scopes-claims-clients |

Logout-Registrierung je Provider (`post_logout_redirect_uri` muss exakt registriert sein, RP-Initiated Logout §3):

| Provider | Endpoint laut Discovery/Doku | Beleg |
|---|---|---|
| Zitadel | `/oidc/v1/end_session`; URI in der Console registrieren | zitadel.com/docs/apis/openidoauth/endpoints |
| Keycloak | `/realms/<realm>/protocol/openid-connect/logout`; "Valid post logout redirect URIs" | keycloak.org/securing-apps/oidc-layers (Endpoint); Feldname per Live-Abnahme |
| Entra ID | `/oauth2/v2.0/logout`; URI muss eine registrierte Redirect-URI sein; ggf. Kontoauswahl | learn.microsoft.com, v2-protocols-oidc |
| Authentik | `/application/o/<slug>/end-session/` | docs.goauthentik.io (Redirect-Parameter nicht belegt) |
| Okta | laut Discovery | nicht geprüft |
| Dex | kein `end_session_endpoint` (v2.44.0): nur Proxy-Abmeldung | github.com/dexidp/dex, `server/handlers.go` |

### Token-Validierung

1. `alg == RS256`, vor jeder Schlüsselwahl; `crit` abgelehnt.
2. `kid`: Treffer im JWKS; ohne `kid` nur, wenn genau ein nutzbarer Schlüssel existiert.
3. Schlüssel: `kty=RSA`, `use`/`alg`/`key_ops` kompatibel, Modulus mindestens 2048 Bit.
4. `iss` gleich `issuer` (nur abschließender Slash toleriert), `aud` enthält eine konfigurierte Audience, `exp`, `iat`, `nbf` mit Leeway.
5. Nicht-JWT: `invalid_token` mit Hinweis "opaque tokens are not supported".
6. ID- und Access-Tokens werden beide akzeptiert, wenn `aud` passt (oauth2-proxy sendet das ID-Token). Trennung nach RFC 8725 §3.12 erfolgt nur über `aud` und Rollen-Claim; wer strikt trennen will, konfiguriert getrennte Client-IDs und nur eine davon.

### JWKS und Rotation

- `jwks_ttl_seconds` wird eingehalten: Schlüssel werden nach Ablauf der TTL neu geladen. Untergrenze 5 s; kleinere Werte werden auf 5 s angehoben.
- Unbekannte `kid`: ein erzwungener Refresh, gedrosselt (bestehend).
- Fetch-Fehler oder unbrauchbare Antwort: letzter gültiger Stand bleibt in Benutzung, neuer Versuch nach 5 s. Ein JWKS-Dokument ohne Schlüssel gilt als unbrauchbar und ersetzt den Stand nicht.
- HTTPS-only inklusive Redirects, maximal 1 MiB.

### Browser-Login

```
Browser / Instanz --TLS--> Caddy
   /v1/*, /healthz, Requests mit "Authorization: Bearer" --> fleet-server 127.0.0.1:7430
   alles andere                                          --> oauth2-proxy 127.0.0.1:4180 --> fleet-server
```

- Alle drei Dienste teilen einen Netz-Namespace: Fleet bindet Loopback (kein internes TLS, kein Per-IP-Limit). Caddy liefert dafür Slowloris-Timeouts.
- oauth2-proxy: `--provider=oidc`, `--pass-authorization-header` (ID-Token), PKCE `S256`, `--api-route=^/api/` (401 statt Redirect), `--cookie-samesite=lax`, `--cookie-refresh` kleiner als Token-Laufzeit, `offline_access`.
- Der Server prüft die Signatur selbst und wertet keine `X-Forwarded-*`-/`X-Auth-*`-Header aus.
- Maschinen-Clients und Break-Glass mit Bearer-Header umgehen den Proxy und werden vom Server geprüft.

### CSRF

`POST /api/*`: `403 cross_origin`, wenn `Sec-Fetch-Site` vorhanden und nicht `same-origin`/`none`, oder `Origin` vorhanden und sein Host ungleich `Host`. Clients ohne diese Header (CLI, curl) sind unverändert. Zusätzlich SameSite=Lax. Write-Token und Nonce bleiben.

### UI

Beim Laden ein `GET /api/instances` ohne `Authorization`. Antwort 2xx: Proxy-Modus (kein Token nötig, Link "Abmelden" auf `/logout`). Sonst Token-Modus wie heute. 401 im Proxy-Modus: "Sitzung abgelaufen, Seite neu laden". CSP-Hash im Meta-Tag wird nachgeführt.

### Logout

1. UI-Link `GET /logout` (läuft durch oauth2-proxy; ohne Sitzung erst Login, damit ein `id_token` vorliegt).
2. Server antwortet `302` auf `/oauth2/sign_out?rd=<url-kodiert: end_session_endpoint?id_token_hint={id_token}&post_logout_redirect_uri=...>`.
3. oauth2-proxy (v7.15.6, `SignOut`) ersetzt `{id_token}` aus der Sitzung, löscht sein Cookie und leitet zum IdP weiter.
4. Der IdP beendet seine Sitzung und leitet auf `GET /logged-out` (ohne Anmeldung erreichbar, Caddy direkt an den Server). Eine Rückfrage des IdP ist zulässig (§2).

- `end_session_endpoint`: Config vor Discovery; nur `https://`; Discovery-Fehler verhindert den Start nicht.
- Ohne `end_session_endpoint`: `302` auf `/oauth2/sign_out?rd=%2Flogged-out`; die Seite sagt, dass die IdP-Sitzung weiterbestehen kann; der Start loggt das.
- `--whitelist-domain` muss den IdP-Host (inklusive Port) enthalten, sonst verwirft oauth2-proxy `rd` still und die IdP-Sitzung bleibt.
- Front-Channel statt `--backend-logout-url`: nur der Browser trägt das Sitzungs-Cookie des IdP.
- `client_id`, `state`, `logout_hint` werden nicht gesendet (optional).
- Token-Modus: unverändert, kein Link.

### Audit

`auth_oidc ok`: jeder POST; GET höchstens eine Zeile je Subject-Hash und Level in 15 Minuten. Ablehnungen unverändert.

### Admin-Token

Code-Default `break_glass_token: true` bleibt. Die ausgelieferte OIDC-Beispielkonfiguration setzt `false` erst nach bestandener Abnahme (Runbook). Notfall: auf `true` setzen, neu starten.

### Container und Release

- Image installiert PyYAML 6.0.3 hash-gepinnt. `CMD` bleibt (ein festes `--config` würde Starts ohne Datei brechen); das OIDC-Compose übergibt `--config /config/fleet.yaml`.
- Publish-Job in `release-gate.yml`, `needs: release-gate`, nur `refs/tags/v*`: Build, Smoke-Test, Trivy (HIGH/CRITICAL mit verfügbarem Fix blockieren), Push nach `ghcr.io/<owner>/agent-meta-fleet` mit SBOM, Provenance `mode=max`, OCI-Labels, Tag `<version>`; `latest` nur ohne Prerelease. Nur `linux/amd64`, Actions per SHA.

## Interface Contracts

| Datei:Symbol | Signatur | Fehlerpfad |
|---|---|---|
| `fleet_auth.OidcValidator.__init__` | `audience: str \| Sequence[str]`, `role_claim: str \| Sequence[str]`, `current: Callable[[], Mapping] \| None = None` | `ValueError` bei leerem Wert |
| `fleet_auth.OidcValidator.roles` | `roles(claims, role_claim) -> set[str]` | fehlender Pfad: leere Menge, damit 403 |
| `fleet_auth.auth_config_from_mapping` | akzeptiert String oder nichtleere String-Liste | `config_invalid` |
| `fleet_auth._http_fetch` | `(uri, timeout) -> bytes` | `invalid_token`; beim Start `jwks_unavailable`/`config_invalid` |
| `fleet_auth.logout_location` | `(end_session_endpoint: str, post_logout_redirect_uri: str) -> str` | leerer Endpoint: nur Proxy-Abmeldung |
| `fleet_auth.OidcValidator.end_session_endpoint` | Attribut `str`, `""` wenn keiner | nicht-`https://` in der Config: `config_invalid` |
| `fleet-server` `GET /logout`, `GET /logged-out` | `302` bzw. `200`, ohne eigene Authentifizierung | ohne OIDC: `404` |
| `fleet-server.reject_cross_origin` | `(headers) -> None` | `_HttpError("cross_origin", ..., 403)` |

## Datenfluss

Login: Browser → Caddy → oauth2-proxy → IdP (Code + PKCE) → Cookie → `/api/*` → oauth2-proxy hängt `Authorization: Bearer <ID-Token>` an → Server: Signatur, Claims, Rolle → Antwort.

## Verhaltensänderungen

- RSA-Schlüssel unter 2048 Bit werden abgelehnt.
- Discovery-Dokument ohne `issuer` bricht den Start ab.
- `jwks_ttl_seconds` wird eingehalten: Schlüssel werden nach Ablauf der TTL neu geladen (Untergrenze 5 s).
- Cross-Origin-Browser-POSTs werden abgelehnt.
- Weniger `auth_oidc ok`-Zeilen.

## Risiko: eigene RS256-Prüfung

- Nur Public-Key-Verifikation: kein Geheimnis, daher keine Timing-/Schlüsselabfluss-Fläche.
- Vergleich des vollständigen erwarteten Blocks (kein Parsen des Paddings) schließt Bleichenbacher-Fälschungen bei kleinem `e` konstruktiv aus.
- Nicht extern auditiert; Header-/Claim-Verarbeitung ist ebenfalls Eigenbau und trägt das größere Risiko. Keine Wartung durch Dritte bei neuen JWT-Angriffsklassen.
- Gegenmaßnahmen: Negativtests, Gegenprüfung mit OpenSSL-Signaturen, 2048-Bit-Minimum. Alternative (`cryptography`) bräuchte eine neue ADR-Ausnahme zu `docs/adr/0001`.

## Acceptance Criteria

1. Claim-Fixtures für Zitadel, Keycloak (realm und client), Authentik, Entra, Okta, Dex und einen URL-namespaced Claim ergeben mit reiner Konfiguration die erwartete Stufe 1/2/3; fehlende Rolle ergibt 403.
2. Bestehende Configs (String-`audience`, String-`role_claim`, Default) verhalten sich unverändert; Szenario 111 bleibt grün.
3. `audience`-Liste: ein Treffer genügt, kein Treffer ergibt `jwt_audience_mismatch`.
4. `jwks_ttl_seconds` wird eingehalten: Schlüssel werden nach Ablauf der TTL neu geladen; bei Fetch-Fehler bleibt der letzte gültige Stand nutzbar.
5. `http://`-Redirect, Antwort über 1 MiB und Discovery ohne/mit fremdem `issuer` werden abgelehnt.
6. Token ohne `kid` nur bei genau einem Schlüssel; Schlüssel unter 2048 Bit abgelehnt; OpenSSL-signiertes Token wird akzeptiert, verändertes abgelehnt.
7. Cross-Origin-POST ergibt 403 `cross_origin`; same-origin und headerloser POST funktionieren.
8. UI: mit Proxy-Sitzung ohne Token-Eingabe nutzbar; ohne Proxy unverändert; CSP-Test grün.
9. 100 GETs desselben Subjects erzeugen eine `auth_oidc ok`-Zeile; jeder POST eine eigene.
10. Image startet mit `--config` und OIDC; `/healthz` 200; Build bleibt reproduzierbar.
11. Publish-Job läuft nur bei `v*`-Tags nach grünem Gate und liefert Image mit SBOM, Provenance, Labels.
12. Live-Abnahme mit Zitadel **und** Keycloak bestanden: Login, drei Rollen, Ablehnung ohne Rolle, Write mit Write-Token und Nonce, Ablauf/Refresh nach Token-Laufzeit, Schlüsselrotation, CSRF, Maschinen-Token, `break_glass_token: false`. Beide nur per Konfiguration verschieden. Entra, Okta, Authentik, Dex sind nur durch Fixtures belegt und werden so dokumentiert.
13. Abmelden: `/logout` leitet mit `id_token_hint` und `post_logout_redirect_uri` über oauth2-proxy zum `end_session_endpoint` (Config vor Discovery); ohne Endpoint nur Proxy-Abmeldung mit Hinweisseite. Live mit Zitadel und Keycloak: danach verlangt ein neuer Zugriff wieder Zugangsdaten.

## Entscheidungen (2026-12-23) und Risiken

1. Nur RS256.
2. Keine Introspection opaker Tokens.
3. Default von `role_claim` bleibt der Zitadel-Wert.
4. Live-Abnahme mit Zitadel und Keycloak.
5. Image-Scan blockiert bei HIGH/CRITICAL mit verfügbarem Fix.
6. Abmelden beendet auch die IdP-Sitzung (Nutzerentscheidung: "logoff bei fleet ui soll auch idengjvy Provider abmelden").

Risiken: Refresh ohne neues ID-Token (OIDC Core §12.2 erlaubt das) führt nach Ablauf zu 401 und Neu-Login; große Cookies (viele Gruppen) brauchen ggf. Redis als Session-Store. Beides ist Teil der Live-Abnahme.
Logout: das ID-Token steht als `id_token_hint` in der URL (standardkonform, landet ggf. in IdP-Logs); sehr große Tokens können URL-Limits reißen; ein fremder Link auf `/logout` kann eine Abmeldung erzwingen (akzeptiert, nur Belästigung).
