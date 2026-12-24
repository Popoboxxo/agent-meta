---
pipeline_stages:
  implement: 1
---
# Fleet-OIDC generisch Implementation Plan

> Status: APPROVED (2026-12-23) · Umsetzungsstand: 2026-12-24 (Tasks 1–13 und 15 umgesetzt, Task 12 Schritt 4 und Task 14 offen; Task 13 Schritt 5 wartet auf den Commit)

**Goal:** Fleet-Server mit jedem standardkonformen OIDC-Provider, Browser-Login über oauth2-proxy, veröffentlichtes Image.
**Architecture:** Server validiert JWTs selbst; Caddy und oauth2-proxy teilen dessen Netz-Namespace; Provider-Unterschiede nur in der Config.
**Tech Stack:** Python 3.9+ Stdlib und PyYAML, pytest, Docker Compose, oauth2-proxy v7.15.6, Caddy 2, GitHub Actions.
**Spec:** `docs/specs/2026-12-23-fleet-oidc-generic-spec.md` (spec-id: SPEC-fleet-oidc-generic)

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- Vor P1: `feat/model-library` ist abgeschlossen; neuer Branch je Phase von `main`. Spec und Plan liegen nach Freigabe unter `docs/specs/2026-12-23-fleet-oidc-generic-spec.md` und `docs/plans/2026-12-23-fleet-oidc-generic-plan.md`; `docs/INDEX.md` führt beide.
- Keine neue Python-Abhängigkeit außer PyYAML. Code und Commits Englisch.
- Zeilennummern in der Spec gelten für den Stand 2026-12-23.
- "Test (fail)" heißt: den genannten Test anlegen und das Scheitern beobachten.

## File Structure

- Modify: `scripts/lib/fleet_auth.py` — Claim-Pfad, Audiences, JWKS, Schlüsselprüfung
- Modify: `scripts/lib/config.py` — Warnung akzeptiert Audience-Liste
- Modify: `config/project-config.schema.json` — `audience`, `role_claim`, neutrale Texte
- Modify: `scripts/fleet-server.py` — CSRF-Prüfung, Audit-Drosselung
- Modify: `docs/ui/fleet-ui.html` — Proxy-Modus
- Modify: `tests/_fleet_auth_helpers.py`, `tests/test_fleet_auth.py`, `tests/test_fleet_oidc.py`, `tests/test_fleet_server.py`, `tests/test_fleet_container.py`, `tests/test_ui_1592_fleet_dashboard.py`
- Create: `tests/test_fleet_oidc_providers.py` — Provider-Fixtures
- Create: `requirements-fleet.txt`; Modify: `Dockerfile`
- Create: `deploy/fleet/docker-compose.oidc.yml`, `deploy/fleet/Caddyfile`, `deploy/fleet/fleet.yaml.example`, `deploy/fleet/oauth2-proxy.env.example`
- Modify: `.github/workflows/release-gate.yml`; Create: `tests/test_fleet_release_workflow.py`
- Modify: `docs/howto/fleet-server.md`, `docs/api/fleet-api-reference.md`, `CHANGELOG.md`, `docs/INDEX.md`
- Create: `docs/reports/fleet-oidc-acceptance.md`

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1: task-1, task-10"] --> W2["Welle 2: task-2"]
  W2 --> W3["Welle 3: task-3, task-4"] --> W4["Welle 4: task-5"] --> W5["Welle 5: task-6"]
  W5 --> W6["Welle 6: task-7, task-9"] --> W7["Welle 7: task-8"]
  W7 --> W8["Welle 8: task-15"] --> W9["Welle 9: task-11"] --> W10["Welle 10: task-12"]
  W10 --> W11["Welle 11: task-13"] --> W12["Welle 12: task-14"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1, task-10 | task-1, task-10 | — | 2 |
| 2 | task-2 | — | — | 1 |
| 3 | task-3, task-4 | task-3, task-4 | — | 2 |
| 4 | task-5 | — | — | 1 |
| 5 | task-6 | — | — | 1 |
| 6 | task-7, task-9 | task-7, task-9 | — | 2 |
| 7 | task-8 | — | — | 1 |
| 8 | task-15 | — | — | 1 |
| 9 | task-11 | — | — | 1 |
| 10 | task-12 | — | — | 1 |
| 11 | task-13 | — | — | 1 |
| 12 | task-14 | — | — | 1 |

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P1 | PR-1 | task-1, task-2, task-3, task-4, task-5, task-6 | alle `success`, `pytest tests/test_fleet_*.py` grün, Security-Review |
| P2 | PR-2 | task-7, task-8, task-9, task-15 | alle `success`, Security-Review CSRF/UI/Logout |
| P3 | PR-3 | task-10, task-11, task-12 | alle `success`, Image-Smoke beobachtet |
| P4 | PR-4 | task-13, task-14 | Abnahmebericht vollständig |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Claim-Pfad und Provider-Fixtures | senior-developer | P1 | — | task-10 | — | `feat: support nested role claim paths for fleet OIDC` |
| 2 | Audience-Liste | developer | P1 | task-1 | — | — | `feat: accept multiple OIDC audiences` |
| 3 | Schema und Sync-Warnung | developer | P1 | task-2 | task-4 | — | `feat: extend auth.oidc schema for generic providers` |
| 4 | JWKS-TTL | senior-developer | P1 | task-2 | task-3 | — | `fix: honour jwks_ttl_seconds and keep stale keys on fetch errors` |
| 5 | Fetch- und Discovery-Härtung | developer | P1 | task-4 | — | — | `fix: harden OIDC discovery and JWKS fetching` |
| 6 | kid und Schlüssellänge | senior-developer | P1 | task-5 | — | — | `fix: require 2048-bit RSA keys, allow kid-less single-key JWKS` |
| 7 | CSRF-Prüfung | senior-developer | P2 | task-6 | task-9 | — | `feat: reject cross-origin POSTs on the fleet API` |
| 8 | Audit-Drosselung | developer | P2 | task-7 | — | — | `fix: throttle successful OIDC audit records` |
| 9 | UI Proxy-Modus | developer | P2 | task-6 | task-7 | — | `feat: support proxy sessions in the fleet dashboard` |
| 10 | PyYAML im Image | docker | P3 | — | task-1 | — | `fix: ship PyYAML in the fleet image` |
| 11 | OIDC-Compose | docker | P3 | task-9, task-10, task-15 | — | — | `feat: add oauth2-proxy deployment for the fleet server` |
| 12 | Image-Publish | devops-engineer | P3 | task-11 | — | — | `ci: publish the fleet image on version tags` |
| 13 | Doku | technical-writer | P4 | task-8, task-12, task-15 | — | — | `docs: describe provider-neutral fleet OIDC` |
| 14 | Live-Abnahme | e2e-tester | P4 | task-13 | — | — | `docs: record fleet OIDC acceptance` |
| 15 | RP-Initiated Logout | senior-developer | P2 | task-8 | — | — | `feat: end the IdP session on fleet logout` |

### Task task-1: Claim-Pfad und Provider-Fixtures
**Agent:** senior-developer
**Files:**
- Modify: scripts/lib/fleet_auth.py — Claim-Pfad
- Create: tests/test_fleet_oidc_providers.py — Fixtures je Provider
**Interfaces:** Spec "Konfiguration". **Produces:** `fleet_auth._claim_value(claims, claim) -> Any`, `OidcConfig.role_claim: Union[str, tuple]`. **Consumes:** `tests/_fleet_auth_helpers.claims`.

Test:

```python
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _fleet_auth_helpers import claims  # noqa: E402
from lib import fleet_auth  # noqa: E402

ADMIN = {"ops": "fleet-admin"}
CASES = [
    ("zitadel", "urn:zitadel:iam:org:project:roles",
     {"urn:zitadel:iam:org:project:roles": {"ops": {"1": "x"}}}),
    ("keycloak-realm", ["realm_access", "roles"], {"realm_access": {"roles": ["ops"]}}),
    ("keycloak-client", ["resource_access", "fleet.ui", "roles"],
     {"resource_access": {"fleet.ui": {"roles": ["ops"]}}}),
    ("authentik", "groups", {"groups": ["ops", "other"]}),
    ("entra", "roles", {"roles": ["ops"]}),
    ("okta", "groups", {"groups": ["Everyone", "ops"]}),
    ("dex", "groups", {"groups": ["ops"]}),
    ("namespaced", "https://example.com/roles", {"https://example.com/roles": ["ops"]}),
]


@pytest.mark.parametrize("name,role_claim,extra", CASES, ids=[c[0] for c in CASES])
def test_provider_claim_shapes(name, role_claim, extra):
    config = fleet_auth.auth_config_from_mapping(
        {"oidc": {"role_claim": role_claim, "role_map": ADMIN}})
    validator = fleet_auth.OidcValidator(
        "https://idp.test", "agent-meta-fleet", {"keys": []},
        role_claim=config.oidc.role_claim, role_map=config.oidc.role_map)
    assert validator.access_level(claims(**extra)) == 3
    assert validator.access_level(claims()) == 0


@pytest.mark.parametrize("bad", [[], [""], [1], {"a": "b"}, 5])
def test_invalid_role_claim_is_config_error(bad):
    with pytest.raises(fleet_auth.FleetAuthError):
        fleet_auth.auth_config_from_mapping({"oidc": {"role_claim": bad}})
```

Implementierung:

```python
def _claim_value(claims, claim):
    """A string is one literal key; a sequence walks nested objects."""
    value = claims
    for part in (claim,) if isinstance(claim, str) else claim:
        if not isinstance(value, Mapping):
            return None
        value = value.get(part)
    return value


def _require_claim(value):
    if value is None:
        return DEFAULT_ROLE_CLAIM
    if isinstance(value, str):
        return value.strip() or DEFAULT_ROLE_CLAIM
    if isinstance(value, list) and value and all(isinstance(p, str) and p for p in value):
        return tuple(value)
    raise FleetAuthError(ERROR_CONFIG_INVALID,
                         "auth.oidc.role_claim must be a string or a list of strings")
```

In `roles()` ersetzt `value = _claim_value(claims, role_claim)` das `claims.get`; in `auth_config_from_mapping` ersetzt `role_claim=_require_claim(raw_oidc.get("role_claim"))` den bisherigen Ausdruck.

**Depends on:** —
**Parallel with:** task-10
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `pytest tests/test_fleet_oidc_providers.py tests/test_fleet_auth.py -q` → vorher FAIL bei keycloak-realm, nachher PASS
- [x] Step 1: Test schreiben (fail)
- [x] Step 2: implementieren
- [x] Step 3: Test (pass)
- [x] Step 4: Live-Verifikation ausführen
- [x] Step 5: commit

### Task task-2: Audience-Liste
**Agent:** developer
**Files:**
- Modify: scripts/lib/fleet_auth.py — mehrere Audiences
- Modify: tests/test_fleet_oidc_providers.py — Tests
**Interfaces:** Spec AC 3. **Produces:** `OidcValidator(issuer, audience: Union[str, Sequence[str]], ...)`, `OidcConfig.audience: Union[str, tuple]`. **Consumes:** `_validate_claims`.

Test (anhängen):

```python
from _fleet_auth_helpers import NOW, make_jwks, make_jwt  # noqa: E402


@pytest.mark.parametrize("aud,ok", [("web", True), (["api", "x"], True), ("x", False)])
def test_audience_list(aud, ok):
    validator = fleet_auth.OidcValidator(
        "https://idp.test", ["web", "api"], make_jwks(), clock=lambda: NOW)
    token = make_jwt(claims(aud=aud))
    if ok:
        validator.verify(token)
    else:
        with pytest.raises(fleet_auth.FleetAuthError) as err:
            validator.verify(token)
        assert err.value.code == "jwt_audience_mismatch"
```

Implementierung: Konstruktor setzt `self._audiences = (audience,) if isinstance(audience, str) else tuple(audience)` und wirft `ValueError`, wenn leer oder ein Eintrag kein nichtleerer String ist. `_validate_claims(claims, issuer, accepted: tuple, leeway, now)` prüft `if not set(accepted) & set(audiences)`. Die Config-Prüfung nutzt für `audience` dieselbe String-oder-Liste-Regel wie `_require_claim` (Leerwert `""`); `build_oidc_validator` lehnt leer weiter mit `config_invalid` ab.

**Depends on:** task-1
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `pytest tests/test_fleet_oidc_providers.py tests/test_fleet_oidc.py tests/test_fleet_auth.py -q` → vorher FAIL, nachher PASS
- [x] Step 1: Test schreiben (fail)
- [x] Step 2: implementieren
- [x] Step 3: Test (pass)
- [x] Step 4: Live-Verifikation ausführen
- [x] Step 5: commit

### Task task-3: Schema und Sync-Warnung
**Agent:** developer
**Files:**
- Modify: config/project-config.schema.json — `audience`, `role_claim` als String oder Liste
- Modify: scripts/lib/config.py — `_validate_fleet_auth`
- Modify: tests/test_fleet_oidc_providers.py — Tests
**Interfaces:** Spec "Konfiguration". **Produces:** Schema akzeptiert beide Formen. **Consumes:** task-2.

Test (anhängen):

```python
from lib.config import _validate_fleet_auth  # noqa: E402


def test_sync_warning_accepts_audience_list(capsys):
    _validate_fleet_auth({"auth": {"oidc": {
        "enabled": True, "issuer": "https://idp.test", "audience": ["a", "b"]}}}, Path("p.yaml"))
    assert capsys.readouterr().err == ""
```

Schema für beide Felder (`description`, bei `role_claim` auch `default`, bleiben erhalten, Texte ohne Zitadel-Exklusivität):

```json
"anyOf": [{"type": "string"}, {"type": "array", "minItems": 1, "items": {"type": "string", "minLength": 1}}]
```

In `_validate_fleet_auth` gilt `audience` als vorhanden, wenn nichtleerer String oder nichtleere Liste.

**Depends on:** task-2
**Parallel with:** task-4
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `pytest tests/test_fleet_oidc_providers.py -q && python3 scripts/sync.py --validate` → vorher FAIL (Warnung), nachher PASS und Exit 0
- [x] Step 1: Test schreiben (fail)
- [x] Step 2: implementieren
- [x] Step 3: Test (pass)
- [x] Step 4: Live-Verifikation ausführen
- [x] Step 5: commit

### Task task-4: JWKS-TTL
**Agent:** senior-developer
**Files:**
- Modify: scripts/lib/fleet_auth.py — TTL und stale-if-error
- Modify: tests/test_fleet_auth.py — Tests
**Interfaces:** Spec AC 4. **Produces:** `OidcValidator(..., current: Optional[Callable[[], Mapping]] = None)`. **Consumes:** `JwksCache.get`.

Anforderung: `jwks_ttl_seconds` wird eingehalten; Schlüssel werden nach Ablauf der TTL neu geladen (Untergrenze 5 s). Fetch- oder Parse-Fehler lassen den letzten gültigen Schlüsselsatz in Benutzung; der nächste Versuch erfolgt nach `MIN_REFRESH_INTERVAL` (5 s). Ein Schlüsselsatz ohne Schlüssel gilt als unbrauchbar.

Test: Die Tests in `tests/test_fleet_auth.py` decken Neuladen nach TTL und den Erhalt des letzten Stands bei Fehlern ab. Testdetails sind Teil des Testcodes und werden hier nicht wiederholt.

Implementierung: `OidcValidator.verify` liest den Schlüsselsatz über den optionalen `current`-Callback, `JwksCache.get` hält den Stand bei Fehlern und setzt den Zeitpunkt des nächsten Versuchs. Maßgeblich ist der Code in `scripts/lib/fleet_auth.py`.

**Depends on:** task-2
**Parallel with:** task-3
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `pytest tests/test_fleet_auth.py tests/test_fleet_oidc.py -q` → PASS
- [x] Step 1: Test schreiben (fail)
- [x] Step 2: implementieren
- [x] Step 3: Test (pass)
- [x] Step 4: Live-Verifikation ausführen
- [x] Step 5: commit

### Task task-5: Fetch- und Discovery-Härtung
**Agent:** developer
**Files:**
- Modify: scripts/lib/fleet_auth.py — Redirect, Größe, Issuer
- Modify: tests/test_fleet_auth.py — Tests
**Interfaces:** Spec AC 5. **Produces:** `_HttpsOnlyRedirect`, `MAX_DOCUMENT_BYTES = 1 << 20`. **Consumes:** `discover_jwks_uri`.

Test:

```python
def test_redirect_to_http_is_refused():
    handler = fleet_auth._HttpsOnlyRedirect()
    request = urllib.request.Request("https://idp.test/keys")
    with pytest.raises(urllib.error.URLError):
        handler.redirect_request(request, None, 302, "Found", {}, "http://idp.test/keys")


def test_discovery_without_issuer_is_rejected():
    with pytest.raises(fleet_auth.FleetAuthError):
        fleet_auth.discover_jwks_uri("https://idp.test", fetch=CountingFetch(
            {"jwks_uri": "https://idp.test/keys"}))


def test_oversized_document_is_rejected(monkeypatch):
    class Opener:
        def open(self, request, timeout):
            return io.BytesIO(b"x" * (fleet_auth.MAX_DOCUMENT_BYTES + 1))

    monkeypatch.setattr(fleet_auth.urllib.request, "build_opener", lambda *a: Opener())
    with pytest.raises(fleet_auth.FleetAuthError):
        fleet_auth._http_fetch("https://idp.test/keys", 1.0)
```

Implementierung:

```python
class _HttpsOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise urllib.error.URLError("redirect to non-https URI refused")
        return super().redirect_request(req, fp, code, msg, headers, newurl)
```

`_http_fetch` nutzt `urllib.request.build_opener(_HttpsOnlyRedirect).open(request, timeout=timeout)`, liest `MAX_DOCUMENT_BYTES + 1` Bytes und wirft bei Überlänge `FleetAuthError(ERROR_INVALID_TOKEN, ...)`. Discovery-Bedingung: `if not isinstance(advertised, str) or _normalize_issuer(advertised) != _normalize_issuer(base)`. In `verify` lautet die Meldung bei falscher Segmentzahl `token is not a JWT (opaque tokens are not supported)`.

**Depends on:** task-4
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `pytest tests/test_fleet_auth.py tests/test_fleet_oidc.py -q` → vorher FAIL, nachher PASS
- [x] Step 1: Test schreiben (fail)
- [x] Step 2: implementieren
- [x] Step 3: Test (pass)
- [x] Step 4: Live-Verifikation ausführen
- [x] Step 5: commit

### Task task-6: kid und Schlüssellänge
**Agent:** senior-developer
**Files:**
- Modify: scripts/lib/fleet_auth.py — `_select_key`, `_rsa_numbers`, Docstring
- Modify: tests/_fleet_auth_helpers.py — `generate_rsa_key(bits=2048)` als Default
- Modify: tests/test_fleet_auth.py — Tests, kid-Pflicht-Test anpassen
**Interfaces:** Spec AC 6. **Produces:** `_select_key(jwks, kid: Optional[str])`, `MIN_RSA_BITS = 2048`. **Consumes:** Testhelfer.

Test:

```python
def test_kidless_token_needs_exactly_one_key():
    token = make_jwt(claims(), kid=None)
    _validator(make_jwks(jwk())).verify(token)
    with pytest.raises(fleet_auth.FleetAuthError):
        _validator(make_jwks(jwk(), jwk(OTHER_KEY, kid="b"))).verify(token)


def test_small_rsa_key_is_rejected():
    small = generate_rsa_key(bits=1024, seed=7)
    with pytest.raises(fleet_auth.FleetAuthError):
        _validator(make_jwks(jwk(small))).verify(make_jwt(claims(), small))


def test_openssl_signature_is_accepted(tmp_path):
    openssl = shutil.which("openssl")
    if openssl is None:
        pytest.skip("openssl is not installed")
    pem, data, sig = tmp_path / "k.pem", tmp_path / "d", tmp_path / "s"
    run = functools.partial(subprocess.run, check=True, capture_output=True, timeout=120)
    run([openssl, "genrsa", "-out", str(pem), "2048"])
    out = run([openssl, "rsa", "-in", str(pem), "-noout", "-modulus"]).stdout.decode()
    key = {"n": int(out.strip().split("=")[1], 16), "e": 65537}
    head_body = make_jwt(claims()).rsplit(".", 1)[0]
    data.write_bytes(head_body.encode())
    run([openssl, "dgst", "-sha256", "-sign", str(pem), "-out", str(sig), str(data)])
    validator = _validator(make_jwks(jwk(key)))
    validator.verify(head_body + "." + b64url(sig.read_bytes()))
    with pytest.raises(fleet_auth.FleetAuthError):
        validator.verify(head_body + "x." + b64url(sig.read_bytes()))
```

Implementierung: `_select_key` sammelt alle nutzbaren Schlüssel (bestehende Filter); mit `kid` zählt der erste Treffer, ohne `kid` nur eine Liste der Länge 1. `verify` lässt `kid is None` zu und lehnt andere Nicht-Strings oder Leerstrings ab; Refresh nur bei vorhandener `kid`. `_rsa_numbers` lehnt `modulus.bit_length() < MIN_RSA_BITS` ab. Modul-Docstring nennt "any OIDC provider".

**Depends on:** task-5
**Parallel with:** —
**Conflicts with:** —
**Phase:** P1
**PR:** PR-1
**Review-Findings:** —
**Verification:** `pytest tests/test_fleet_auth.py tests/test_fleet_oidc.py tests/test_fleet_oidc_providers.py -q` → vorher FAIL, nachher PASS
- [x] Step 1: Test schreiben (fail)
- [x] Step 2: implementieren
- [x] Step 3: Test (pass)
- [x] Step 4: Live-Verifikation ausführen
- [x] Step 5: commit

### Task task-7: CSRF-Prüfung
**Agent:** senior-developer
**Files:**
- Modify: scripts/fleet-server.py — `reject_cross_origin`, `ERROR_STATUS`
- Modify: tests/test_fleet_server.py — Tests
**Interfaces:** Spec "CSRF". **Produces:** `reject_cross_origin(headers: Mapping[str, str]) -> None`. **Consumes:** `_HttpError`, `FleetHandler._api`.

Test:

```python
@pytest.mark.parametrize("headers,blocked", [
    ({"Sec-Fetch-Site": "cross-site"}, True),
    ({"Sec-Fetch-Site": "same-site"}, True),
    ({"Origin": "https://evil.example"}, True),
    ({"Sec-Fetch-Site": "same-origin"}, False),
    ({}, False),
])
def test_cross_origin_post_is_refused(tmp_path, headers, blocked):
    with _running_server(tmp_path) as (server, token):
        status, _, body = _http(server, "POST", "/api/instances/x/commands",
                                token=token, body={"type": "get-logs"}, headers=headers)
    assert (status == 403 and b"cross_origin" in body) is blocked
```

Implementierung:

```python
def reject_cross_origin(headers):
    """CSRF guard for cookie-authenticated proxies; non-browser clients send neither."""
    site = headers.get("Sec-Fetch-Site")
    origin = headers.get("Origin")
    if site not in (None, "same-origin", "none") or (
            origin is not None and urlsplit(origin).netloc != headers.get("Host", "")):
        raise _HttpError("cross_origin", "cross-origin request refused", 403)
```

Aufruf am Anfang von `_api`, wenn `method == "POST"`; `"cross_origin": 403` in `ERROR_STATUS`.

**Depends on:** task-6
**Parallel with:** task-9
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `pytest tests/test_fleet_server.py tests/test_fleet_write_server.py -q` → vorher FAIL, nachher PASS
- [x] Step 1: Test schreiben (fail)
- [x] Step 2: implementieren
- [x] Step 3: Test (pass)
- [x] Step 4: Live-Verifikation ausführen
- [x] Step 5: commit

### Task task-8: Audit-Drosselung
**Agent:** developer
**Files:**
- Modify: scripts/fleet-server.py — Drosselung
- Modify: tests/test_fleet_oidc.py — Test
**Interfaces:** Spec "Audit". **Produces:** `FleetHTTPServer.audit_ok_due(key: str) -> bool`, `AUDIT_OK_INTERVAL = 900`. **Consumes:** `_api_principal`.

Test: im Stil von `test_audit_has_no_token_and_no_claims` denselben Server mit Admin-JWT starten, 5 mal `GET /api/instances` und 2 mal `POST /api/instances/x/commands` mit `{"type": "get-logs"}` senden und im Audit-Log genau 3 Zeilen mit `"event": "auth_oidc"` und `"outcome": "ok"` zählen.

Implementierung: in `FleetHTTPServer.__init__` `self._audit_ok: dict[str, float] = {}` und Lock; `audit_ok_due(key)` gibt `True` zurück, wenn der Schlüssel fehlt oder älter als `AUDIT_OK_INTERVAL` ist, merkt `time.monotonic()` und leert das Dict bei mehr als 1024 Einträgen. In `_api_principal`: `if self.command == "POST" or server.audit_ok_due(f"{subject_hash}:{access.level}")` vor dem `ok`-Append.

**Depends on:** task-7
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `pytest tests/test_fleet_oidc.py -q` → vorher FAIL (7 Zeilen), nachher PASS
- [x] Step 1: Test schreiben (fail)
- [x] Step 2: implementieren
- [x] Step 3: Test (pass)
- [x] Step 4: Live-Verifikation ausführen
- [x] Step 5: commit

### Task task-9: UI Proxy-Modus
**Agent:** developer
**Files:**
- Modify: docs/ui/fleet-ui.html — Proxy-Modus, Abmelden, CSP-Hash
- Modify: tests/test_ui_1592_fleet_dashboard.py — Test
**Interfaces:** Spec "UI". **Produces:** JS `proxyMode`, Element `#logout-link`. **Consumes:** `apiRequest`, `refreshInstances`, `loadModelCatalogs`.

Test:

```python
def test_fleet_ui_supports_proxy_sessions():
    html = (Path(__file__).resolve().parent.parent / "docs/ui/fleet-ui.html").read_text(encoding="utf-8")
    assert 'href="/logout"' in html
    assert "var proxyMode = false;" in html
    assert html.count("!getToken() && !proxyMode") == 2
    assert 'if (getToken()) { headers["Authorization"]' in html
```

Implementierung:

```javascript
var proxyMode = false;

function authHeaders() {
  var headers = { "Accept": "application/json" };
  if (getToken()) { headers["Authorization"] = "Bearer " + getToken(); }
  return headers;
}

// am Skriptende, nach renderNoToken():
apiRequest("/api/instances", "GET").then(function (res) {
  if (!res.ok || getToken()) { return; }
  proxyMode = true;
  document.getElementById("logout-link").hidden = false;
  setStatus("Angemeldet über Single Sign-on.", "ok");
  refreshInstances();
  loadModelCatalogs();
});
```

Beide Guards in `refreshInstances` und `loadModelCatalogs` werden `!getToken() && !proxyMode`. In `failureText` kommt vor der bisherigen 401-Meldung: `if (res.status === 401 && proxyMode && !getToken()) { return "401: Sitzung abgelaufen. Seite neu laden."; }`. Link in `.token-stack`: `<a id="logout-link" href="/logout" hidden>Abmelden</a>`. Danach den neuen `sha256-`-Wert des Inline-Skripts in das CSP-Meta-Tag eintragen.

**Depends on:** task-6
**Parallel with:** task-7
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `pytest tests/test_ui_1592_fleet_dashboard.py tests/test_ui_security_csp_1593_1594.py tests/test_fleet_server.py -q` → vorher FAIL, nachher PASS
- [x] Step 1: Test schreiben (fail)
- [x] Step 2: implementieren
- [x] Step 3: Test (pass)
- [x] Step 4: Seite lokal mit Admin-Token im Browser prüfen (Token-Modus unverändert, keine CSP-Fehler in der Konsole)
- [x] Step 5: commit

### Task task-10: PyYAML im Image
**Agent:** docker
**Files:**
- Create: requirements-fleet.txt — Hash-Pin
- Modify: Dockerfile — Installation, Kommentar
- Modify: tests/test_fleet_container.py — Contract
**Interfaces:** Spec AC 10. **Produces:** Image mit `import yaml`. **Consumes:** bestehendes Dockerfile.

Test: in `test_dockerfile_contract` die Zeile `assert "pip install" not in dockerfile` ersetzen durch:

```python
    assert "--require-hashes" in dockerfile and "requirements-fleet.txt" in dockerfile
    pin = (_PROJECT_ROOT / "requirements-fleet.txt").read_text(encoding="utf-8")
    assert "PyYAML==6.0.3" in pin and "--hash=sha256:" in pin
```

`requirements-fleet.txt`:

```
PyYAML==6.0.3 --hash=sha256:ba1cc08a7ccde2d2ec775841541641e4548226580ab850948cbfda66a1befcdc
```

Dockerfile nach `WORKDIR /app`:

```dockerfile
COPY requirements-fleet.txt /tmp/requirements-fleet.txt
RUN pip install --no-cache-dir --no-compile --require-hashes --only-binary=:all: \
    -r /tmp/requirements-fleet.txt && rm /tmp/requirements-fleet.txt
```

**Depends on:** —
**Parallel with:** task-1
**Conflicts with:** —
**Phase:** P3
**PR:** PR-3
**Review-Findings:** —
**Verification:** `sh scripts/build-fleet-image.sh --verify-reproducible && docker run --rm --entrypoint python3 agent-meta-fleet:local -c "import yaml"` → vorher ModuleNotFoundError, nachher Exit 0 und identische Image-IDs
- [x] Step 1: Test schreiben (fail)
- [x] Step 2: implementieren
- [x] Step 3: Test (pass)
- [x] Step 4: Live-Verifikation ausführen
- [x] Step 5: commit

### Task task-11: OIDC-Compose
**Agent:** docker
**Files:**
- Create: deploy/fleet/docker-compose.oidc.yml — drei Dienste
- Create: deploy/fleet/Caddyfile — Routing
- Create: deploy/fleet/fleet.yaml.example — auth-Block
- Create: deploy/fleet/oauth2-proxy.env.example — Variablennamen ohne Werte
- Modify: tests/test_fleet_container.py — Contract
**Interfaces:** Spec "Browser-Login". **Produces:** startfähiges Deployment. **Consumes:** task-9, task-10.

Test:

```python
def test_oidc_deployment_contract() -> None:
    base = _PROJECT_ROOT / "deploy" / "fleet"
    compose = (base / "docker-compose.oidc.yml").read_text(encoding="utf-8")
    assert compose.count('network_mode: "service:proxy"') == 2
    assert "--pass-authorization-header=true" in compose
    assert "--write-token-file" in compose and "/config/fleet.yaml" in compose
    caddy = (base / "Caddyfile").read_text(encoding="utf-8")
    assert "header Authorization Bearer*" in caddy and "/v1/* /healthz /logged-out" in caddy
    env = (base / "oauth2-proxy.env.example").read_text(encoding="utf-8")
    assert "OAUTH2_PROXY_WHITELIST_DOMAINS=" in env
    import yaml
    from lib.fleet_auth import auth_config_from_project
    example = yaml.safe_load((base / "fleet.yaml.example").read_text(encoding="utf-8"))
    assert auth_config_from_project(example).oidc.enabled
```

`docker-compose.oidc.yml`:

```yaml
services:
  proxy:
    image: caddy:2-alpine
    restart: unless-stopped
    ports: ["7430:7430"]
    volumes: ["./Caddyfile:/etc/caddy/Caddyfile:ro", "./certs:/certs:ro"]
  fleet-server:
    image: ${FLEET_IMAGE:-agent-meta-fleet:local}
    restart: unless-stopped
    network_mode: "service:proxy"
    read_only: true
    tmpfs: [/tmp]
    security_opt: ["no-new-privileges:true"]
    volumes: ["fleet-data:/data", "./fleet.yaml:/config/fleet.yaml:ro", "./write.token:/run/secrets/write.token:ro"]
    command: ["python3", "scripts/fleet-server.py", "serve", "--host", "127.0.0.1", "--port", "7430",
              "--state-dir", "/data", "--config", "/config/fleet.yaml",
              "--write-token-file", "/run/secrets/write.token"]
  oauth2-proxy:
    image: quay.io/oauth2-proxy/oauth2-proxy:v7.15.6
    restart: unless-stopped
    network_mode: "service:proxy"
    env_file: [oauth2-proxy.env]
    command:
      - --provider=oidc
      - --http-address=127.0.0.1:4180
      - --upstream=http://127.0.0.1:7430
      - --pass-authorization-header=true
      - --code-challenge-method=S256
      - --api-route=^/api/
      - --cookie-secure=true
      - --cookie-samesite=lax
      - --cookie-refresh=4m
      - --cookie-expire=8h
      - --scope=openid profile email offline_access
      - --email-domain=*
      - --reverse-proxy=true
volumes:
  fleet-data:
```

`Caddyfile`:

```
{
	auto_https off
	servers {
		timeouts {
			read_header 10s
			read_body 30s
		}
	}
}
https://:7430 {
	tls /certs/tls.crt /certs/tls.key
	@direct path /v1/* /healthz /logged-out
	@bearer header Authorization Bearer*
	handle @direct {
		reverse_proxy 127.0.0.1:7430
	}
	handle @bearer {
		reverse_proxy 127.0.0.1:7430
	}
	handle {
		reverse_proxy 127.0.0.1:4180
	}
}
```

`oauth2-proxy.env.example`:

```
OAUTH2_PROXY_OIDC_ISSUER_URL=
OAUTH2_PROXY_CLIENT_ID=
OAUTH2_PROXY_CLIENT_SECRET=
OAUTH2_PROXY_COOKIE_SECRET=
OAUTH2_PROXY_REDIRECT_URL=
# IdP host[:port]; without it sign_out silently drops the IdP logout redirect
OAUTH2_PROXY_WHITELIST_DOMAINS=
```

`fleet.yaml.example`:

```yaml
auth:
  oidc:
    enabled: true
    issuer: "https://idp.example"
    audience: "agent-meta-fleet"
    post_logout_redirect_uri: "https://fleet.example:7430/logged-out"  # register at the IdP
    role_claim: "roles"
    role_map: {fleet-admin: fleet-admin, fleet-operator: fleet-operator, fleet-viewer: fleet-viewer}
  break_glass_token: true   # set to false after acceptance
```

Die Dateien `fleet.yaml`, `oauth2-proxy.env`, `write.token` sind Betreiberdateien. `write.token` muss für UID 10001 lesbar und ohne Group-/Other-Bits sein; Kommentar im Compose dazu.

**Depends on:** task-9, task-10, task-15
**Parallel with:** —
**Conflicts with:** —
**Phase:** P3
**PR:** PR-3
**Review-Findings:** —
**Verification:** `pytest tests/test_fleet_container.py -q && docker compose -f deploy/fleet/docker-compose.oidc.yml config -q` → vorher FAIL, nachher PASS und Exit 0 (mit lokal kopierten Beispieldateien)
- [x] Step 1: Test schreiben (fail)
- [x] Step 2: implementieren
- [x] Step 3: Test (pass)
- [x] Step 4: Live-Verifikation ausführen
- [x] Step 5: commit

### Task task-12: Image-Publish
**Agent:** devops-engineer
**Files:**
- Modify: .github/workflows/release-gate.yml — Job `publish-image`
- Create: tests/test_fleet_release_workflow.py — Contract
**Interfaces:** Spec AC 11. **Produces:** `ghcr.io/<owner>/agent-meta-fleet:<version>`. **Consumes:** Job `release-gate`, `Dockerfile`.

Test:

```python
import re
from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parent.parent / ".github/workflows/release-gate.yml"


def test_publish_job_is_gated_pinned_and_attested():
    job = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["publish-image"]
    assert job["needs"] == "release-gate"
    assert job["if"] == "startsWith(github.ref, 'refs/tags/v')"
    assert job["permissions"] == {"contents": "read", "packages": "write"}
    for step in job["steps"]:
        if "uses" in step:
            assert re.search(r"@[0-9a-f]{40}$", step["uses"])
    push = job["steps"][-1]["with"]
    assert push["push"] is True and push["sbom"] is True
    assert push["provenance"] == "mode=max" and push["platforms"] == "linux/amd64"
```

Job (unter `jobs:`):

```yaml
  publish-image:
    needs: release-gate
    if: startsWith(github.ref, 'refs/tags/v')
    runs-on: ubuntu-latest
    timeout-minutes: 20
    permissions:
      contents: read
      packages: write
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - uses: docker/setup-buildx-action@f87e5991a6d7451dcb8d9637bfbc97413f497069 # v4.4.1
      - id: meta
        uses: docker/metadata-action@dc802804100637a589fabce1cb79ff13a1411302 # v6.2.0
        with:
          images: ghcr.io/${{ github.repository_owner }}/agent-meta-fleet
          tags: type=semver,pattern={{version}}
      - uses: docker/build-push-action@c3c9e263c25d99ce0380d002d59b67737d91b0dc # v7.4.0
        with:
          context: .
          load: true
          tags: fleet:scan
      - name: Smoke test
        run: |
          docker run --rm --entrypoint python3 fleet:scan -c "import yaml"
          docker run -d --name smoke fleet:scan \
            python3 scripts/fleet-server.py serve --host 127.0.0.1 --state-dir /data
          for i in $(seq 30); do
            docker exec smoke python3 -c "import urllib.request as u; u.urlopen('http://127.0.0.1:7430/healthz')" && exit 0
            sleep 1
          done
          docker logs smoke
          exit 1
      - uses: aquasecurity/trivy-action@ed142fd0673e97e23eac54620cfb913e5ce36c25 # v0.36.0
        with:
          image-ref: fleet:scan
          severity: HIGH,CRITICAL
          ignore-unfixed: true
          exit-code: '1'
      - uses: docker/login-action@8aa5831fb8d48d8f76594c7ddde61ae58019f550 # v4.8.0
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}
      - uses: docker/build-push-action@c3c9e263c25d99ce0380d002d59b67737d91b0dc # v7.4.0
        with:
          context: .
          platforms: linux/amd64
          push: true
          sbom: true
          provenance: mode=max
          tags: ${{ steps.meta.outputs.tags }}
          labels: ${{ steps.meta.outputs.labels }}
```

`latest` setzt `metadata-action` bei semver ohne Prerelease selbst.

**Depends on:** task-11
**Parallel with:** —
**Conflicts with:** —
**Phase:** P3
**PR:** PR-3
**Review-Findings:** —
**Verification:** `pytest tests/test_fleet_release_workflow.py -q` → vorher FAIL (KeyError), nachher PASS
- [x] Step 1: Test schreiben (fail)
- [x] Step 2: implementieren
- [x] Step 3: Test (pass)
- [ ] Step 4: beim ersten `v*`-Tag den Job beobachten und `docker buildx imagetools inspect` auf SBOM/Provenance prüfen; Paket-Sichtbarkeit setzen
- [x] Step 5: commit

### Task task-13: Doku
**Agent:** technical-writer
**Files:**
- Modify: docs/howto/fleet-server.md — Abschnitt 12 provider-neutral, Deployment, Image
- Modify: docs/api/fleet-api-reference.md — OIDC, `cross_origin`
- Modify: CHANGELOG.md — Eintrag mit den fünf Verhaltensänderungen der Spec
- Modify: docs/INDEX.md — Index-Zeilen
**Interfaces:** Spec "Provider-Matrix". **Produces:** Anleitung je Provider inklusive Audit-Drosselung, Logout (Registrierung der `post_logout_redirect_uri` je Provider, `OAUTH2_PROXY_WHITELIST_DOMAINS`, Grenzen ohne `end_session_endpoint` und ohne Back-Channel), Opaque-Token-Grenze, `SSL_CERT_FILE` und `--provider-ca-file` für private CA, Runbook "Break-Glass abschalten". **Consumes:** task-8, task-12, task-15.

**Depends on:** task-8, task-12, task-15
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-4
**Review-Findings:** —
**Verification:** `grep -c -E 'Keycloak|Authentik|Entra|Okta|Dex' docs/howto/fleet-server.md && python3 scripts/sync.py --validate` → vorher 0, nachher mindestens 5 und Exit 0
- [x] Step 1: grep ausführen (0 Treffer)
- [x] Step 2: Doku schreiben
- [x] Step 3: grep und validate
- [x] Step 4: Links und `doc-index-freshness` prüfen
- [ ] Step 5: commit

### Task task-14: Live-Abnahme
**Agent:** e2e-tester
**Files:**
- Create: docs/reports/fleet-oidc-acceptance.md — Protokoll
- Modify: docs/INDEX.md — Index-Zeile
**Interfaces:** Spec AC 12, 13. **Produces:** Bericht mit Ergebnis je Punkt und Provider. **Consumes:** task-13; Zitadel-Instanz und Keycloak-Container (Start mit TLS aus lokaler CA), Client-Secrets vom Nutzer.

Je Provider, nur `fleet.yaml` und `oauth2-proxy.env` verschieden:

1. Start: Log `OIDC enabled`, Discovery und JWKS erreichbar.
2. Browser-Login je Rolle viewer, operator, admin; Nutzer ohne Rolle erhält 403.
3. `get-logs` als operator; `trigger-sync` als operator 403, als admin mit Write-Token und Nonce 200/202.
4. Nach Ablauf der ID-Token-Laufzeit weiter bedienbar (Refresh) oder sauberer Neu-Login.
5. Signaturschlüssel rotieren: neuer Login funktioniert; der Schlüsselsatz wird gemäß `jwks_ttl_seconds` neu geladen.
6. `curl -X POST` mit fremdem `Origin` und gültigem Cookie: 403 `cross_origin`.
7. Maschinen-Token (Client Credentials, JWT) direkt per Bearer: erwartete Stufe.
8. Instanz enrollt und pollt über Caddy (`/v1`), mehr als 8 gleichzeitige Verbindungen ohne Abbruch.
9. `break_glass_token: false`: Admin-Token 401, OIDC funktioniert; zurück auf `true`: Admin-Token 200.

10. Abmelden: "Abmelden" in der UI führt über den IdP auf `/logged-out` (registrierte `post_logout_redirect_uri`); `/` verlangt danach wieder Zugangsdaten (nicht nur Klick); `GET /api/instances` ohne Login 401. Auch nach abgelaufener ID-Token-Laufzeit prüfen.

Nach Bestehen: `break_glass_token: false` im Deployment setzen; `git` Agent schließt den Lockout-Punkt in #1691 mit dem Kommentar "Deliberately not implemented: tokens are 256-bit, login throttling is the identity provider's job (fleet spec, threat model)." Fehlschläge werden als Befund mit Ursache protokolliert, nicht übersprungen.

**Depends on:** task-13
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-4
**Review-Findings:** —
**Verification:** `grep -c 'PASS' docs/reports/fleet-oidc-acceptance.md` → vorher Datei fehlt, nachher 20 (10 Punkte, 2 Provider)
- [ ] Step 1: Berichtsgerüst mit 20 offenen Punkten anlegen
- [ ] Step 2: Deployment je Provider starten
- [ ] Step 3: Punkte durchführen
- [ ] Step 4: Ergebnisse und "Nicht geprüft" (Entra, Okta, Authentik, Dex live) eintragen
- [ ] Step 5: commit

### Task task-15: RP-Initiated Logout
**Agent:** senior-developer
**Files:**
- Modify: scripts/lib/fleet_auth.py — Config-Keys, Discovery, `logout_location`
- Modify: scripts/fleet-server.py — `GET /logout`, `GET /logged-out`, Start-Log
- Modify: config/project-config.schema.json — `end_session_endpoint`, `post_logout_redirect_uri` (Strings)
- Modify: tests/test_fleet_auth.py, tests/test_fleet_server.py — Tests
**Interfaces:** Spec "Logout", AC 13. **Produces:** `logout_location(end_session_endpoint: str, post_logout_redirect_uri: str) -> str`, `OidcValidator.end_session_endpoint: str`, `OidcConfig.end_session_endpoint: str`, `OidcConfig.post_logout_redirect_uri: str`. **Consumes:** task-5 Discovery-Prüfung, task-8.

Test (`tests/test_fleet_auth.py`; `CountingFetch`, `jwk`, `make_jwks` wie in den bestehenden Tests):

```python
def test_logout_location():
    location = fleet_auth.logout_location("https://idp.test/logout", "https://fleet.test/logged-out")
    assert location.startswith("/oauth2/sign_out?rd=")
    target = urllib.parse.unquote(location.split("rd=", 1)[1])
    assert target == ("https://idp.test/logout?id_token_hint={id_token}"
                      "&post_logout_redirect_uri=https%3A%2F%2Ffleet.test%2Flogged-out")
    assert fleet_auth.logout_location("", "x") == "/oauth2/sign_out?rd=%2Flogged-out"


@pytest.mark.parametrize("configured,advertised,expected", [
    ("", "https://idp.test/end", "https://idp.test/end"),
    ("https://other.test/end", "https://idp.test/end", "https://other.test/end"),
    ("", None, ""),
    ("", "http://idp.test/end", ""),
])
def test_end_session_endpoint_resolution(configured, advertised, expected):
    document = {"issuer": "https://idp.test", "jwks_uri": "https://idp.test/keys"}
    if advertised:
        document["end_session_endpoint"] = advertised

    def fetch(uri, timeout):
        body = document if uri.endswith("openid-configuration") else make_jwks(jwk())
        return json.dumps(body).encode()

    config = fleet_auth.auth_config_from_mapping({"oidc": {
        "enabled": True, "issuer": "https://idp.test", "audience": "a",
        "end_session_endpoint": configured}})
    assert fleet_auth.build_oidc_validator(config, fetch=fetch).end_session_endpoint == expected
```

Test (`tests/test_fleet_server.py`): Server mit OIDC-Validator wie in `tests/test_fleet_oidc.py` starten; per `http.client` (folgt keinen Redirects) liefert `GET /logout` 302 mit `Location` gleich `logout_location(...)`, `GET /logged-out` 200; ohne OIDC beide 404.

Implementierung `scripts/lib/fleet_auth.py` (Import `from urllib.parse import quote, urlencode`):

```python
def logout_location(end_session_endpoint, post_logout_redirect_uri):
    """RP-initiated logout via oauth2-proxy, which substitutes {id_token}."""
    if not end_session_endpoint:
        return "/oauth2/sign_out?rd=%2Flogged-out"
    query = "id_token_hint={id_token}"
    if post_logout_redirect_uri:
        query += "&" + urlencode({"post_logout_redirect_uri": post_logout_redirect_uri})
    separator = "&" if "?" in end_session_endpoint else "?"
    return "/oauth2/sign_out?rd=" + quote(end_session_endpoint + separator + query, safe="")
```

Beide Keys in `allowed`, `OidcConfig` (`_require_str`) und Schema aufnehmen. `discover_jwks_uri` in `_discovery_document(issuer, timeout, fetch) -> dict` (inklusive Issuer-Prüfung) und den `jwks_uri`-Zugriff teilen. `build_oidc_validator`: konfigurierter Endpoint durch `_require_https_uri`; sonst `end_session_endpoint` aus dem Discovery-Dokument, nur wenn `https://`-String. Bei gesetztem `jwks_uri` wird Discovery dafür versucht und jeder Fehler (`FleetAuthError`, `OSError`, `ValueError`) ergibt `""`. Ergebnis als `validator.end_session_endpoint` setzen (Klassenattribut-Default `""`); `OidcValidator.post_logout_redirect_uri` analog.

Implementierung `scripts/fleet-server.py`: in `_route` vor dem 404 für `method == "GET"` und gesetztem `self.server.oidc_validator`: `/logout` antwortet 302 mit `Location: logout_location(...)` (`_reply` setzt `no-store` bereits); `/logged-out` antwortet 200 `text/html` ohne Skript: "Abgemeldet. Die Sitzung beim Identity-Provider kann weiterbestehen, wenn er keine Abmeldung unterstützt." plus Link auf `/`. Beim Start zusätzlich `OIDC logout: <endpoint>` bzw. `OIDC logout: proxy session only (no end_session_endpoint)` ausgeben.

**Depends on:** task-8
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** PR-2
**Review-Findings:** —
**Verification:** `pytest tests/test_fleet_auth.py tests/test_fleet_server.py tests/test_fleet_oidc.py -q && python3 scripts/sync.py --validate` → vorher FAIL, nachher PASS und Exit 0
- [x] Step 1: Test schreiben (fail)
- [x] Step 2: implementieren
- [x] Step 3: Test (pass)
- [x] Step 4: Live-Verifikation ausführen
- [x] Step 5: commit

## Live-Verifikation

Task-14 ist die Abnahme. Vor jedem PR zusätzlich: `pytest tests/test_fleet_*.py tests/test_ui_*.py -q` und `python3 scripts/sync.py --validate`.

## Self-Review

| AC | Task |
|---|---|
| 1, 2 | task-1 |
| 3 | task-2, task-3 |
| 4 | task-4 |
| 5 | task-5 |
| 6 | task-6 |
| 7 | task-7 |
| 8 | task-9 |
| 9 | task-8 |
| 10 | task-10, task-11 |
| 11 | task-12 |
| 12 | task-14 |
| 13 | task-15, task-9, task-11, task-14 |

Nicht ausgeführt: kein Testcode wurde gelaufen; `check_plan_scope.py`/`check_plan_refs.py` wurden nicht aufgerufen. Task-8 (Test) und task-13 sind als Vorgabe statt als fertiger Text beschrieben.
