"""OIDC bearer-JWT authentication for the fleet server (issue #1518).

Works with any OIDC provider that issues RS256-signed JWTs; providers differ in
configuration only.

Stdlib only: RS256 verification is RSASSA-PKCS1-v1_5 over
``pow(signature, e, n)`` with the ``n``/``e`` numbers of the matching JWKS key;
no third-party JWT or crypto library is imported (AC-30 keeps the fleet code
on the Python 3.9 stdlib floor).

Security rules implemented here:

* only ``RS256`` is accepted -- ``alg: none`` and symmetric algorithms are
  rejected *before* any key lookup (algorithm confusion);
* the ``kid`` must resolve to an RSA signing key; on a miss the injected
  refresh callable is invoked exactly once, then the token is rejected; a
  token without ``kid`` is accepted only when exactly one key is usable;
* RSA keys below 2048 bits are rejected (RFC 7518, section 3.3);
* ``exp``/``iat``/``iss``/``aud`` are mandatory, ``nbf`` is checked when
  present, all time checks use a small leeway for clock skew;
* every failure maps to one of the stable codes ``invalid_token``,
  ``jwt_expired``, ``jwt_issuer_mismatch`` or ``jwt_audience_mismatch``.

Nothing in this module logs or returns the raw token; ``OidcValidator.access``
returns only the mapped role names and the numeric access level, so audit
callers can record an outcome without a claims dump.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import http.client
import json
import math
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

# -- stable error codes (issue #1518, section 3.3) -------------------------

ERROR_INVALID_TOKEN = "invalid_token"
ERROR_JWT_EXPIRED = "jwt_expired"
ERROR_JWT_ISSUER_MISMATCH = "jwt_issuer_mismatch"
ERROR_JWT_AUDIENCE_MISMATCH = "jwt_audience_mismatch"
ERROR_INSUFFICIENT_ROLE = "insufficient_role"
ERROR_CONFIG_INVALID = "config_invalid"
ERROR_JWKS_UNAVAILABLE = "jwks_unavailable"

#: Default role claim (Zitadel project roles). It is a *role-keyed* map
#: (``{"fleet-admin": {...}}``); collecting its values instead of its keys
#: silently yields an empty role set (documented 403 trap, issue #1518 §8).
DEFAULT_ROLE_CLAIM = "urn:zitadel:iam:org:project:roles"

#: Role ladder: viewer < operator < admin, mapped to access levels 1/2/3.
ROLE_LEVELS: dict[str, int] = {
    "fleet-viewer": 1,
    "fleet-operator": 2,
    "fleet-admin": 3,
}

#: Level names accepted after the optional ``fleet-`` prefix is stripped.
_LEVEL_NAMES: dict[str, int] = {"viewer": 1, "operator": 2, "admin": 3}

#: Identity map used when no ``role_map`` is configured.
DEFAULT_ROLE_MAP: dict[str, str] = {name: name for name in ROLE_LEVELS}

#: ASN.1 DigestInfo prefix for RSASSA-PKCS1-v1_5 with SHA-256 (RFC 8017).
_SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")
_DISCOVERY_PATH = "/.well-known/openid-configuration"
_REQUIRED_CLAIMS = ("exp", "iat", "iss", "aud")

#: Minimum seconds between two unknown-kid JWKS refreshes. One verify performs
#: at most one refresh (AC 5); the monotonic cooldown additionally caps how
#: often a forged token with a random kid can trigger a network fetch.
MIN_REFRESH_INTERVAL = 5.0

#: Minimum RSA modulus size for RS256 (RFC 7518, section 3.3).
MIN_RSA_BITS = 2048

#: Upper bound for one discovery/JWKS response body.
MAX_DOCUMENT_BYTES = 1 << 20


class FleetAuthError(ValueError):
    """OIDC/authorization failure carrying a stable ``code``."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class Access:
    """Result of mapping a token's project roles onto the fleet ladder."""

    level: int
    roles: tuple[str, ...]


# -- JWT primitives -------------------------------------------------------


def _b64url_decode(value: Any) -> bytes:
    """Strictly decode one unpadded base64url JWT segment."""
    if not isinstance(value, str) or not value:
        raise FleetAuthError(ERROR_INVALID_TOKEN, "empty JWT segment")
    padding = "=" * (-len(value) % 4)
    try:
        return base64.b64decode(value + padding, altchars=b"-_", validate=True)
    except (binascii.Error, ValueError) as exc:
        raise FleetAuthError(
            ERROR_INVALID_TOKEN, "JWT segment is not base64url") from exc


def _json_object(raw: Any, what: str) -> dict[str, Any]:
    """Decode bytes/str (or pass a mapping through) as a JSON object."""
    if isinstance(raw, Mapping):
        return dict(raw)
    try:
        if isinstance(raw, (bytes, bytearray)):
            raw = bytes(raw).decode("utf-8")
        value = json.loads(raw)
    except (UnicodeDecodeError, TypeError, ValueError) as exc:
        raise FleetAuthError(
            ERROR_INVALID_TOKEN, f"{what} is not valid JSON") from exc
    if not isinstance(value, dict):
        raise FleetAuthError(ERROR_INVALID_TOKEN, f"{what} is not a JSON object")
    return value


def _is_number(value: Any) -> bool:
    """True for a finite JSON number (``bool`` is not a number)."""
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _claim_value(claims: Mapping[str, Any], claim: str | Sequence[str]) -> Any:
    """Resolve a claim: a string is one literal key, a sequence walks objects."""
    value: Any = claims
    for part in (claim,) if isinstance(claim, str) else claim:
        if not isinstance(value, Mapping):
            return None
        value = value.get(part)
    return value


def _normalize_issuer(value: str) -> str:
    """Compare issuers without a trailing slash (the only tolerated drift)."""
    return str(value).strip().rstrip("/")


def _rsa_numbers(key: Mapping[str, Any]) -> tuple[int, int]:
    """Return validated ``(n, e)`` from one JWKS RSA key entry."""
    try:
        modulus = int.from_bytes(_b64url_decode(key.get("n")), "big")
        exponent = int.from_bytes(_b64url_decode(key.get("e")), "big")
    except (TypeError, FleetAuthError) as exc:
        raise FleetAuthError(
            ERROR_INVALID_TOKEN, "JWKS RSA key has no usable n/e") from exc
    if modulus <= 0 or exponent < 3 or exponent % 2 == 0:
        raise FleetAuthError(ERROR_INVALID_TOKEN, "JWKS RSA key is invalid")
    if modulus.bit_length() < MIN_RSA_BITS:
        raise FleetAuthError(ERROR_INVALID_TOKEN,
                             f"JWKS RSA key is shorter than {MIN_RSA_BITS} bits")
    return modulus, exponent


def _select_key(jwks: Any, kid: str | None) -> Mapping[str, Any] | None:
    """Return the first usable key with ``kid``; without one, the only key."""
    keys = jwks.get("keys") if isinstance(jwks, Mapping) else None
    if not isinstance(keys, list):
        raise FleetAuthError(ERROR_INVALID_TOKEN, "JWKS document has no keys")
    usable = []
    for key in keys:
        if not isinstance(key, Mapping):
            continue
        if kid is not None and key.get("kid") != kid:
            continue
        if key.get("kty") != "RSA":
            continue
        if key.get("use") not in (None, "sig"):
            continue
        if key.get("alg") not in (None, "RS256"):
            continue  # a key pinned to another algorithm is not usable for RS256
        key_ops = key.get("key_ops")
        if isinstance(key_ops, list) and "verify" not in key_ops:
            continue
        usable.append(key)
    if not usable or (kid is None and len(usable) > 1):
        return None
    return usable[0]


def _verify_rs256(signing_input: bytes, signature: bytes,
                  key: Mapping[str, Any]) -> None:
    """Verify RSASSA-PKCS1-v1_5 / SHA-256; raise ``invalid_token`` on mismatch."""
    modulus, exponent = _rsa_numbers(key)
    size = (modulus.bit_length() + 7) // 8
    if len(signature) != size:
        raise FleetAuthError(ERROR_INVALID_TOKEN, "signature length mismatch")
    digest_info = _SHA256_DIGEST_INFO + hashlib.sha256(signing_input).digest()
    expected = (b"\x00\x01" + b"\xff" * (size - len(digest_info) - 3)
                + b"\x00" + digest_info)
    recovered = pow(int.from_bytes(signature, "big"), exponent, modulus)
    actual = recovered.to_bytes(size, "big")
    if not hmac.compare_digest(actual, expected):
        raise FleetAuthError(ERROR_INVALID_TOKEN, "signature verification failed")


def _validate_claims(claims: Mapping[str, Any], issuer: str,
                     accepted: tuple[str, ...], leeway: int, now: float) -> None:
    """Enforce required claims, issuer, audience and the time window."""
    for name in _REQUIRED_CLAIMS:
        if name not in claims:
            raise FleetAuthError(ERROR_INVALID_TOKEN, f"missing claim {name}")
    if not isinstance(claims["iss"], str) or not claims["iss"]:
        raise FleetAuthError(ERROR_INVALID_TOKEN, "claim iss is not a string")
    aud = claims["aud"]
    if isinstance(aud, str):
        audiences = [aud]
    elif isinstance(aud, list):
        audiences = [item for item in aud if isinstance(item, str)]
    else:
        raise FleetAuthError(ERROR_INVALID_TOKEN, "claim aud is not a string or list")
    if not _is_number(claims["exp"]) or not _is_number(claims["iat"]):
        raise FleetAuthError(ERROR_INVALID_TOKEN, "claims exp/iat are not numbers")
    if claims["exp"] + leeway < now:
        raise FleetAuthError(ERROR_JWT_EXPIRED, "token has expired")
    if _normalize_issuer(claims["iss"]) != _normalize_issuer(issuer):
        raise FleetAuthError(ERROR_JWT_ISSUER_MISMATCH,
                             "token issuer does not match auth.oidc.issuer")
    if not set(accepted) & set(audiences):
        raise FleetAuthError(ERROR_JWT_AUDIENCE_MISMATCH,
                             "token audience does not match auth.oidc.audience")
    nbf = claims.get("nbf")
    if nbf is not None:
        if not _is_number(nbf):
            raise FleetAuthError(ERROR_INVALID_TOKEN, "claim nbf is not a number")
        if nbf > now + leeway:
            raise FleetAuthError(ERROR_INVALID_TOKEN, "token is not valid yet")
    if claims["iat"] > now + leeway:
        raise FleetAuthError(ERROR_INVALID_TOKEN, "token was issued in the future")


# -- validator ------------------------------------------------------------


class OidcValidator:
    """RS256 JWT validator with kid lookup and a rate-limited JWKS refresh.

    ``jwks`` is a JWKS document (``{"keys": [...]}``). ``refresh`` is an
    optional zero-argument callable returning a fresh JWKS document; it is
    called at most once per :meth:`verify` when the token's ``kid`` is unknown
    (key rotation without a server restart, AC 5), and at most once per
    ``min_refresh_interval`` seconds (monotonic clock) across verifies so an
    unknown-kid flood cannot amplify into one network fetch per token.
    ``current`` is an optional callable returning the key set to use for this
    verify (:meth:`JwksCache.get`), so keys the IdP removed expire with the TTL.
    """

    #: Logout targets, set by :func:`build_oidc_validator`; ``""`` means none.
    end_session_error: str = ""  # why discovery gave no logout endpoint
    end_session_endpoint: str = ""
    post_logout_redirect_uri: str = ""

    def __init__(self, issuer: str, audience: str | Sequence[str],
                 jwks: Mapping[str, Any], leeway: int = 30, *,
                 role_claim: str | Sequence[str] = DEFAULT_ROLE_CLAIM,
                 role_map: Mapping[str, str] | None = None,
                 clock: Callable[[], float] = time.time,
                 refresh: Callable[[], Mapping[str, Any]] | None = None,
                 current: Callable[[], Mapping[str, Any]] | None = None,
                 monotonic: Callable[[], float] = time.monotonic,
                 min_refresh_interval: float = MIN_REFRESH_INTERVAL) -> None:
        if not isinstance(issuer, str) or not issuer.strip():
            raise ValueError("issuer is required")
        audiences = (audience,) if isinstance(audience, str) else tuple(audience or ())
        if not audiences or not all(
                isinstance(item, str) and item.strip() for item in audiences):
            raise ValueError("audience is required")
        self._issuer = issuer.strip()
        self._audiences = tuple(item.strip() for item in audiences)
        self._jwks = jwks
        self._leeway = max(0, int(leeway))
        self._role_claim = role_claim or DEFAULT_ROLE_CLAIM
        self._role_map = dict(DEFAULT_ROLE_MAP if role_map is None else role_map)
        self._clock = clock
        self._refresh = refresh
        self._current = current
        self._monotonic = monotonic
        self._min_refresh_interval = max(0.0, float(min_refresh_interval))
        self._last_refresh: float | None = None
        self._refresh_lock = threading.Lock()

    def _refresh_once(self, kid: str) -> Mapping[str, Any] | None:
        """Refresh the key set once, honouring the monotonic cooldown.

        Inside the cooldown the cached key set is consulted again and the
        token is rejected by the caller without any network fetch; the
        cooldown timestamp is taken *before* the refresh so a failing or slow
        refresh cannot be retried in a tight loop either.
        """
        with self._refresh_lock:
            now = self._monotonic()
            if (self._last_refresh is not None
                    and now - self._last_refresh < self._min_refresh_interval):
                # Never fall back to keys ``current`` has already dropped.
                return _select_key(
                    self._current() if self._current else self._jwks, kid)
            self._last_refresh = now
            try:
                refreshed = self._refresh()
            except FleetAuthError:
                raise
            except Exception as exc:  # noqa: BLE001 - fail closed, never a 500
                raise FleetAuthError(
                    ERROR_INVALID_TOKEN, f"JWKS refresh failed: {exc}") from exc
            if isinstance(refreshed, Mapping):
                self._jwks = refreshed
            return _select_key(self._jwks, kid)

    def verify(self, token: str) -> dict[str, Any]:
        """Return the verified claims or raise :class:`FleetAuthError`."""
        if not isinstance(token, str) or not token:
            raise FleetAuthError(ERROR_INVALID_TOKEN, "missing bearer token")
        parts = token.split(".")
        if len(parts) != 3 or not all(parts):
            raise FleetAuthError(
                ERROR_INVALID_TOKEN,
                "token is not a JWT (opaque tokens are not supported)")
        header = _json_object(_b64url_decode(parts[0]), "JWT header")
        algorithm = header.get("alg")
        if algorithm != "RS256":
            # Rejected before key lookup: alg none/HS* can never select a key.
            raise FleetAuthError(ERROR_INVALID_TOKEN,
                                 f"unsupported JWT algorithm {algorithm!r}")
        if "crit" in header:
            raise FleetAuthError(ERROR_INVALID_TOKEN,
                                 "unsupported critical JWT header")
        kid = header.get("kid")
        if kid is not None and (not isinstance(kid, str) or not kid):
            raise FleetAuthError(ERROR_INVALID_TOKEN, "JWT header has an invalid kid")
        # Local: concurrent verifies must not mix key documents.
        jwks = self._current() if self._current else self._jwks
        key = _select_key(jwks, kid)
        if key is None and kid is not None and self._refresh is not None:
            key = self._refresh_once(kid)
        if key is None:
            raise FleetAuthError(
                ERROR_INVALID_TOKEN,
                "unknown kid" if kid is not None
                else "JWT has no kid and the JWKS has no single usable key")
        signature = _b64url_decode(parts[2])
        signing_input = f"{parts[0]}.{parts[1]}"
        try:
            signing_bytes = signing_input.encode("ascii")
        except UnicodeEncodeError as exc:
            # A non-ASCII token is never a JWT; translate the codec error into
            # the module's error contract instead of leaking a traceback
            # (issue #1593).
            raise FleetAuthError(ERROR_INVALID_TOKEN, "token is not a JWT") from exc
        _verify_rs256(signing_bytes, signature, key)
        claims = _json_object(_b64url_decode(parts[1]), "JWT payload")
        _validate_claims(claims, self._issuer, self._audiences,
                         self._leeway, self._clock())
        return claims

    @staticmethod
    def roles(claims: Mapping[str, Any],
              role_claim: str | Sequence[str] = DEFAULT_ROLE_CLAIM) -> set[str]:
        """Extract role *names* from a role-keyed map, list or string claim."""
        if not isinstance(claims, Mapping):
            return set()
        value = _claim_value(claims, role_claim)
        if isinstance(value, Mapping):
            return {str(name) for name in value}  # Zitadel: keys are the roles
        if isinstance(value, str):
            return {value} if value else set()
        if isinstance(value, (list, tuple)):
            return {item for item in value if isinstance(item, str) and item}
        return set()

    def access(self, claims: Mapping[str, Any]) -> Access:
        """Map the token's roles through ``role_map`` onto the ladder.

        An explicit ``role_map`` is an allowlist: a role it does not name
        grants nothing (fail closed). Unknown mapped roles keep level 0.
        """
        raw = self.roles(claims, self._role_claim)
        mapped = tuple(sorted({self._role_map[name]
                               for name in raw if name in self._role_map}))
        level = max((_role_level(name) for name in mapped), default=0)
        return Access(level=level, roles=mapped)

    def access_level(self, claims: Mapping[str, Any]) -> int:
        """Convenience wrapper returning only the numeric access level."""
        return self.access(claims).level


def _role_level(role: str) -> int:
    """Return 1/2/3 for a ladder name (``fleet-`` prefix optional), else 0."""
    name = str(role).strip().lower()
    if name.startswith("fleet-"):
        name = name[len("fleet-"):]
    return _LEVEL_NAMES.get(name, 0)


# -- JWKS retrieval -------------------------------------------------------


def _require_https_uri(value: str, name: str) -> str:
    """Return ``value`` stripped when it is an ``https://`` URI.

    The JWKS endpoint delivers the IdP's signing keys; a plaintext ``http://``
    transport would silently break the trust chain, so it is rejected at
    config/build time. TLS verification itself is never disabled.
    """
    uri = value.strip()
    if not uri.lower().startswith("https://"):
        raise FleetAuthError(
            ERROR_CONFIG_INVALID,
            f"{name} must be an https:// URI, got {value!r}")
    return uri


class _HttpsOnlyRedirect(urllib.request.HTTPRedirectHandler):
    """Follow redirects, but never onto a plaintext transport."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise urllib.error.URLError("redirect to a non-https URI refused")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _http_fetch(uri: str, timeout: float) -> bytes:
    """GET ``uri`` and return the body; failures become ``invalid_token``.

    TLS verification stays on. A private CA is trusted the standard way via
    ``SSL_CERT_FILE``/``SSL_CERT_DIR`` -- never by disabling verification.
    """
    request = urllib.request.Request(uri, headers={"Accept": "application/json"})
    try:
        opener = urllib.request.build_opener(_HttpsOnlyRedirect)
        with opener.open(request, timeout=timeout) as response:
            body = response.read(MAX_DOCUMENT_BYTES + 1)
        if len(body) > MAX_DOCUMENT_BYTES:
            raise ValueError(f"response exceeds {MAX_DOCUMENT_BYTES} bytes")
        return body
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise FleetAuthError(ERROR_INVALID_TOKEN,
                             f"cannot fetch {uri}: {exc}") from exc


def _parse_jwks(raw: Any) -> dict[str, Any]:
    """Normalize a JWKS response (bytes/str/dict) to a non-empty document."""
    if isinstance(raw, (bytes, bytearray)):
        try:
            raw = bytes(raw).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise FleetAuthError(ERROR_INVALID_TOKEN,
                                 "JWKS response is not UTF-8") from exc
    if isinstance(raw, str):
        raw = _json_object(raw.encode("utf-8"), "JWKS document")
    if not isinstance(raw, Mapping):
        raise FleetAuthError(ERROR_INVALID_TOKEN, "JWKS document is not an object")
    keys = raw.get("keys")
    if not isinstance(keys, list) or not keys:
        raise FleetAuthError(ERROR_INVALID_TOKEN, "JWKS document has no keys")
    return dict(raw)


class JwksCache:
    """Thread-safe JWKS cache with a TTL and forced refresh.

    ``fetch(uri, timeout) -> bytes`` is injectable for tests; the default
    performs an HTTPS GET with certificate verification enabled. ``force``
    bypasses the TTL but never ``min_refresh_interval``: a forced call inside
    the cooldown returns the cached document without a network fetch.

    Once keys were loaded, a failing or unusable response keeps them in use
    and is retried after ``min_refresh_interval``.
    """

    def __init__(self, uri: str, ttl: int = 300, timeout: float = 5.0, *,
                 fetch: Callable[[str, float], Any] | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 min_refresh_interval: float = MIN_REFRESH_INTERVAL) -> None:
        if not isinstance(uri, str) or not uri.strip():
            raise ValueError("JWKS uri is required")
        self._uri = _require_https_uri(uri, "JWKS uri")
        self._timeout = max(0.1, float(timeout))
        self._fetch = fetch or _http_fetch
        self._clock = clock
        self._min_refresh_interval = max(0.0, float(min_refresh_interval))
        self._ttl = max(self._min_refresh_interval, int(ttl))
        self._lock = threading.Lock()
        self._jwks: dict[str, Any] | None = None
        self._fetched_at: float | None = None

    def get(self, force: bool = False) -> dict[str, Any]:
        """Return cached keys, refetching after the TTL or when ``force``."""
        # With keys loaded, only a forced call waits for a running fetch.
        if not self._lock.acquire(blocking=force or self._jwks is None):
            return self._jwks
        try:
            now = self._clock()
            if self._jwks is not None and self._fetched_at is not None:
                age = now - self._fetched_at
                if not force and age < self._ttl:
                    return self._jwks
                if force and age < self._min_refresh_interval:
                    return self._jwks
            try:
                document = _parse_jwks(self._fetch(self._uri, self._timeout))
            except (OSError, ValueError) as exc:  # includes FleetAuthError
                if self._jwks is not None:
                    if not force:
                        # Fresh clock: a timed-out fetch must not eat the cooldown.
                        self._fetched_at = (self._clock() - self._ttl
                                            + self._min_refresh_interval)
                    return self._jwks
                if isinstance(exc, FleetAuthError):
                    raise
                raise FleetAuthError(
                    ERROR_INVALID_TOKEN,
                    f"cannot fetch {self._uri}: {exc}") from exc
            self._jwks, self._fetched_at = document, now
            return document
        finally:
            self._lock.release()


def _discovery_document(issuer: str, timeout: float,
                        fetch: Callable[[str, float], Any] | None) -> dict[str, Any]:
    """Load ``<issuer>/.well-known/openid-configuration`` and check its issuer."""
    if not isinstance(issuer, str) or not issuer.strip():
        raise FleetAuthError(ERROR_CONFIG_INVALID, "issuer is required")
    base = _require_https_uri(issuer, "issuer").rstrip("/")
    raw = (fetch or _http_fetch)(base + _DISCOVERY_PATH, timeout)
    document = _json_object(raw, "OIDC discovery document")
    advertised = document.get("issuer")
    if not isinstance(advertised, str) or \
            _normalize_issuer(advertised) != _normalize_issuer(base):
        raise FleetAuthError(
            ERROR_CONFIG_INVALID,
            f"discovery issuer {advertised!r} does not match {issuer!r}")
    return document


def _document_jwks_uri(document: Mapping[str, Any]) -> str:
    jwks_uri = document.get("jwks_uri")
    if not isinstance(jwks_uri, str) or not jwks_uri.strip():
        raise FleetAuthError(ERROR_CONFIG_INVALID,
                             "discovery document has no jwks_uri")
    return _require_https_uri(jwks_uri, "discovery jwks_uri")


def discover_jwks_uri(issuer: str, timeout: float = 5.0, *,
                      fetch: Callable[[str, float], Any] | None = None) -> str:
    """Resolve ``jwks_uri`` from ``<issuer>/.well-known/openid-configuration``."""
    return _document_jwks_uri(_discovery_document(issuer, timeout, fetch))


def logout_location(end_session_endpoint: str, post_logout_redirect_uri: str) -> str:
    """RP-initiated logout via oauth2-proxy, which substitutes ``{id_token}``."""
    if not end_session_endpoint:
        return "/oauth2/sign_out?rd=%2Flogged-out"
    query = "id_token_hint={id_token}"
    if post_logout_redirect_uri:
        query += "&" + urlencode({"post_logout_redirect_uri": post_logout_redirect_uri})
    separator = "&" if "?" in end_session_endpoint else "?"
    return "/oauth2/sign_out?rd=" + quote(end_session_endpoint + separator + query, safe="")


# -- configuration --------------------------------------------------------


@dataclass(frozen=True)
class OidcConfig:
    """Validated ``auth.oidc`` block (defaults: disabled, today's behaviour)."""

    enabled: bool = False
    issuer: str = ""
    audience: str | tuple[str, ...] = ""
    jwks_uri: str = ""
    role_claim: str | tuple[str, ...] = DEFAULT_ROLE_CLAIM
    role_map: Mapping[str, str] = field(
        default_factory=lambda: dict(DEFAULT_ROLE_MAP))
    leeway_seconds: int = 30
    jwks_ttl_seconds: int = 300
    end_session_endpoint: str = ""
    post_logout_redirect_uri: str = ""


@dataclass(frozen=True)
class AuthConfig:
    """Validated top-level ``auth`` block for the fleet server."""

    oidc: OidcConfig = field(default_factory=OidcConfig)
    break_glass_token: bool = True


def _require_bool(value: Any, name: str, fallback: bool) -> bool:
    if value is None:
        return fallback
    if not isinstance(value, bool):
        raise FleetAuthError(ERROR_CONFIG_INVALID, f"{name} must be a boolean")
    return value


def _require_non_negative_int(value: Any, name: str, fallback: int) -> int:
    if value is None:
        return fallback
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise FleetAuthError(
            ERROR_CONFIG_INVALID, f"{name} must be a non-negative integer")
    return value


def _require_str(value: Any, name: str, fallback: str = "") -> str:
    if value is None:
        return fallback
    if not isinstance(value, str):
        raise FleetAuthError(ERROR_CONFIG_INVALID, f"{name} must be a string")
    return value.strip()


def _require_str_or_list(value: Any, name: str) -> str | tuple[str, ...]:
    """Validate a string (``""`` when absent) or a non-empty list of strings."""
    if value is None or isinstance(value, str):
        return _require_str(value, name)
    if isinstance(value, list) and value and all(
            isinstance(item, str) and item.strip() for item in value):
        return tuple(value)
    raise FleetAuthError(
        ERROR_CONFIG_INVALID,
        f"{name} must be a string or a non-empty list of strings")


def auth_config_from_mapping(auth: Any) -> AuthConfig:
    """Validate one ``auth`` mapping (or ``None``) into :class:`AuthConfig`."""
    if auth is None:
        return AuthConfig()
    if not isinstance(auth, Mapping):
        raise FleetAuthError(ERROR_CONFIG_INVALID, "auth must be a mapping")
    unknown = set(auth) - {"oidc", "break_glass_token"}
    if unknown:
        raise FleetAuthError(
            ERROR_CONFIG_INVALID,
            "auth has unknown key(s): " + ", ".join(sorted(str(k) for k in unknown)))
    raw_oidc = auth.get("oidc")
    if raw_oidc is not None and not isinstance(raw_oidc, Mapping):
        raise FleetAuthError(ERROR_CONFIG_INVALID, "auth.oidc must be a mapping")
    raw_oidc = raw_oidc or {}
    allowed = {"enabled", "issuer", "audience", "jwks_uri", "role_claim",
               "role_map", "leeway_seconds", "jwks_ttl_seconds",
               "end_session_endpoint", "post_logout_redirect_uri"}
    unknown = set(raw_oidc) - allowed
    if unknown:
        raise FleetAuthError(
            ERROR_CONFIG_INVALID,
            "auth.oidc has unknown key(s): "
            + ", ".join(sorted(str(k) for k in unknown)))
    raw_map = raw_oidc.get("role_map")
    if raw_map is None:
        role_map = dict(DEFAULT_ROLE_MAP)
    elif isinstance(raw_map, Mapping):
        role_map = {}
        for idp_role, fleet_role in raw_map.items():
            if not isinstance(idp_role, str) or not idp_role \
                    or not isinstance(fleet_role, str) or not fleet_role:
                raise FleetAuthError(
                    ERROR_CONFIG_INVALID,
                    "auth.oidc.role_map must map non-empty strings to strings")
            role_map[idp_role] = fleet_role
    else:
        raise FleetAuthError(
            ERROR_CONFIG_INVALID, "auth.oidc.role_map must be a mapping")
    oidc = OidcConfig(
        enabled=_require_bool(raw_oidc.get("enabled"), "auth.oidc.enabled", False),
        issuer=_require_str(raw_oidc.get("issuer"), "auth.oidc.issuer"),
        audience=_require_str_or_list(
            raw_oidc.get("audience"), "auth.oidc.audience"),
        jwks_uri=_require_str(raw_oidc.get("jwks_uri"), "auth.oidc.jwks_uri"),
        role_claim=_require_str_or_list(
            raw_oidc.get("role_claim"), "auth.oidc.role_claim") or DEFAULT_ROLE_CLAIM,
        role_map=role_map,
        leeway_seconds=_require_non_negative_int(
            raw_oidc.get("leeway_seconds"), "auth.oidc.leeway_seconds", 30),
        jwks_ttl_seconds=_require_non_negative_int(
            raw_oidc.get("jwks_ttl_seconds"), "auth.oidc.jwks_ttl_seconds", 300),
        end_session_endpoint=_require_str(
            raw_oidc.get("end_session_endpoint"), "auth.oidc.end_session_endpoint"),
        post_logout_redirect_uri=_require_str(
            raw_oidc.get("post_logout_redirect_uri"),
            "auth.oidc.post_logout_redirect_uri"),
    )
    return AuthConfig(
        oidc=oidc,
        break_glass_token=_require_bool(
            auth.get("break_glass_token"), "auth.break_glass_token", True),
    )


def auth_config_from_project(config: Any) -> AuthConfig:
    """Return the ``auth`` block of a project config (absent = disabled)."""
    if not isinstance(config, Mapping):
        return AuthConfig()
    return auth_config_from_mapping(config.get("auth"))


def load_auth_config(path: Any) -> AuthConfig:
    """Read a project YAML config and return its validated ``auth`` block."""
    # Local import: the module stays stdlib-only until a caller loads a file.
    from .yaml_cache import SyncError, load_yaml_file

    config_path = path if isinstance(path, Path) else Path(path)
    # load_yaml_file treats a missing file as a default, but a missing config
    # is an error here: check before loading so it still raises.
    if not config_path.exists():
        raise FleetAuthError(ERROR_CONFIG_INVALID,
                             f"cannot read {config_path}: file does not exist")
    try:
        data = load_yaml_file(config_path, on_error="raise")
    except SyncError as exc:
        raise FleetAuthError(ERROR_CONFIG_INVALID, str(exc)) from exc
    return auth_config_from_project(data)


def build_oidc_validator(config: AuthConfig, *,
                         fetch: Callable[[str, float], Any] | None = None,
                         timeout: float = 5.0) -> OidcValidator | None:
    """Build the validator for an enabled config; ``None`` when disabled.

    Resolves the JWKS URI (``auth.oidc.jwks_uri`` or OIDC discovery), loads the
    key set once and wires the rate-limited forced refresh into the validator.
    Issuer and JWKS URI must be ``https://`` (rejected here at build time).
    The logout endpoint is optional: config wins over discovery, and a failing
    discovery never prevents the start when ``jwks_uri`` is configured.
    Raises :class:`FleetAuthError` on incomplete config or unreachable JWKS.
    """
    oidc = config.oidc
    if not oidc.enabled:
        return None
    if not oidc.issuer:
        raise FleetAuthError(ERROR_CONFIG_INVALID,
                             "auth.oidc.enabled requires auth.oidc.issuer")
    if not oidc.audience:
        raise FleetAuthError(ERROR_CONFIG_INVALID,
                             "auth.oidc.enabled requires auth.oidc.audience")
    issuer = _require_https_uri(oidc.issuer, "auth.oidc.issuer")
    end_session = oidc.end_session_endpoint and _require_https_uri(
        oidc.end_session_endpoint, "auth.oidc.end_session_endpoint")
    document: Mapping[str, Any] | None = None
    try:
        if oidc.jwks_uri:
            jwks_uri = _require_https_uri(oidc.jwks_uri, "auth.oidc.jwks_uri")
        else:
            document = _discovery_document(issuer, timeout, fetch)
            jwks_uri = _document_jwks_uri(document)
    except (OSError, ValueError) as exc:  # includes FleetAuthError
        if isinstance(exc, FleetAuthError) and exc.code == ERROR_CONFIG_INVALID:
            raise
        raise FleetAuthError(ERROR_JWKS_UNAVAILABLE,
                             f"OIDC discovery failed: {exc}") from exc
    cache = JwksCache(jwks_uri, ttl=oidc.jwks_ttl_seconds, timeout=timeout,
                      fetch=fetch)
    try:
        keys = cache.get()
    except FleetAuthError as exc:
        raise FleetAuthError(ERROR_JWKS_UNAVAILABLE,
                             f"cannot load JWKS from {jwks_uri}: {exc}") from exc
    end_session_error = ""
    if not end_session:
        try:
            if document is None:
                document = _discovery_document(issuer, timeout, fetch)
            advertised = document.get("end_session_endpoint")
            if advertised is not None:
                end_session = _require_https_uri(
                    str(advertised), "end_session_endpoint")
        except (OSError, ValueError) as exc:  # includes FleetAuthError
            end_session, end_session_error = "", str(exc)
    validator = OidcValidator(
        issuer, oidc.audience, keys,
        leeway=oidc.leeway_seconds, role_claim=oidc.role_claim,
        role_map=oidc.role_map, refresh=lambda: cache.get(force=True),
        current=cache.get)
    validator.end_session_endpoint = end_session
    validator.end_session_error = end_session_error
    validator.post_logout_redirect_uri = oidc.post_logout_redirect_uri
    return validator
