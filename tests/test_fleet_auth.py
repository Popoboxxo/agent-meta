"""Unit tests for ``scripts/lib/fleet_auth.py`` (issue #1518).

Covers the RS256 validator (algorithm confusion, signature, kid refresh,
claims/time window), the role ladder incl. the Zitadel role-keyed claim shape,
the JWKS cache TTL/force semantics, OIDC discovery and the ``auth`` config
loader (incl. the ``--validate`` warning contract, AC 7).

No live IdP and no third-party crypto library: keys and tokens come from
``tests/_fleet_auth_helpers.py``.
"""

from __future__ import annotations

import http.client
import io
import json
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import fleet_auth  # noqa: E402

from tests._fleet_auth_helpers import (  # noqa: E402
    AUDIENCE,
    ISSUER,
    NOW,
    OTHER_KEY,
    ROLE_CLAIM,
    CountingFetch,
    b64url,
    claims,
    generate_rsa_key,
    jwk,
    make_jwks,
    make_jwt,
    role_claims,
)


# --------------------------------------------------------------------------- #
# Helpers                                                                     #
# --------------------------------------------------------------------------- #


class Clock:
    """Controllable clock for the validator/cache (no sleeping)."""

    def __init__(self, value: float = NOW) -> None:
        self.value = value

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


def _validator(jwks: Any = None, **kwargs: Any) -> fleet_auth.OidcValidator:
    kwargs.setdefault("clock", Clock())
    return fleet_auth.OidcValidator(
        ISSUER, AUDIENCE, make_jwks() if jwks is None else jwks, **kwargs)


def _code(exc_info: Any) -> str:
    return exc_info.value.code


# --------------------------------------------------------------------------- #
# Validator: happy path and algorithm confusion                               #
# --------------------------------------------------------------------------- #


def test_valid_token_returns_claims() -> None:
    payload = claims()
    assert _validator().verify(make_jwt(payload)) == payload

    # A role claim is a normal claim and does not disturb verification.
    with_roles = role_claims("fleet-viewer")
    assert _validator().verify(make_jwt(with_roles)) == with_roles


@pytest.mark.parametrize("alg", ["none", "HS256", "RS512", "rs256", ""])
def test_non_rs256_algorithms_are_rejected_before_key_lookup(alg: str) -> None:
    token = make_jwt(claims(), alg=alg)
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator().verify(token)
    assert _code(exc_info) == "invalid_token"


def test_alg_none_is_rejected_even_with_a_key():
    token = make_jwt(claims(), alg="none")
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator().verify(token)
    assert _code(exc_info) == "invalid_token"
    assert "algorithm" in str(exc_info.value)


def test_bad_signature_is_rejected() -> None:
    token = make_jwt(claims(), key=OTHER_KEY)  # same kid, wrong private key
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator().verify(token)
    assert _code(exc_info) == "invalid_token"
    assert "signature" in str(exc_info.value)


def test_critical_header_is_rejected() -> None:
    token = make_jwt(claims(), header={"crit": ["exp"]})
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator().verify(token)
    assert _code(exc_info) == "invalid_token"


@pytest.mark.parametrize("token", [
    "", "abc", "a.b.c", "..", "eyJhbGciOiJSUzI1NiJ9.payload.sig",
])
def test_malformed_tokens_are_rejected(token: str) -> None:
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator().verify(token)
    assert _code(exc_info) == "invalid_token"


@pytest.mark.parametrize("header_extra", [{"kid": ""}, {"kid": 7}])
def test_invalid_kid_is_rejected(header_extra: dict) -> None:
    token = make_jwt(claims(), header=header_extra)
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator().verify(token)
    assert _code(exc_info) == "invalid_token"
    assert "kid" in str(exc_info.value)


def test_kidless_token_needs_exactly_one_usable_key() -> None:
    token = make_jwt(claims(), kid=None)
    assert _validator().verify(token)["sub"] == "user-42"
    unusable = jwk(OTHER_KEY, kid="enc", use="enc")
    assert _validator(make_jwks(unusable, jwk())).verify(token)

    calls: list[int] = []
    ambiguous = _validator(make_jwks(jwk(), jwk(OTHER_KEY, kid="b")),
                           refresh=lambda: calls.append(1) or make_jwks())
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        ambiguous.verify(token)
    assert _code(exc_info) == "invalid_token"
    assert calls == []  # only an unknown kid justifies a forced refresh


def test_small_rsa_key_is_rejected() -> None:
    small = generate_rsa_key(bits=1024, seed=7)
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator(make_jwks(jwk(small))).verify(make_jwt(claims(), small))
    assert _code(exc_info) == "invalid_token"
    assert "2048" in str(exc_info.value)


def test_openssl_signature_is_accepted(tmp_path: Path) -> None:
    """Cross-check the own RS256 code against an independent implementation."""
    openssl = shutil.which("openssl")
    if openssl is None:
        pytest.skip("openssl is not installed")

    def run(*args: Any) -> str:
        return subprocess.run([openssl, *map(str, args)], check=True, timeout=120,
                              capture_output=True, text=True).stdout

    pem, data, sig = tmp_path / "k.pem", tmp_path / "data", tmp_path / "sig"
    run("genrsa", "-out", pem, "2048")
    modulus = run("rsa", "-in", pem, "-noout", "-modulus").strip().split("=")[1]
    signing_input = make_jwt(claims()).rsplit(".", 1)[0]
    data.write_bytes(signing_input.encode())
    run("dgst", "-sha256", "-sign", pem, "-out", sig, data)

    validator = _validator(make_jwks(jwk({"n": int(modulus, 16), "e": 65537})))
    signature = b64url(sig.read_bytes())
    assert validator.verify(f"{signing_input}.{signature}") == claims()
    head, _ = signing_input.split(".")
    forged = make_jwt(claims(sub="someone-else")).split(".")[1]
    with pytest.raises(fleet_auth.FleetAuthError, match="signature"):
        validator.verify(f"{head}.{forged}.{signature}")


def test_non_integer_signature_bytes_rejected() -> None:
    token = make_jwt(claims())
    head, payload, _ = token.split(".")
    truncated = f"{head}.{payload}.{b64url(b'short')}"
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator().verify(truncated)
    assert _code(exc_info) == "invalid_token"


# --------------------------------------------------------------------------- #
# Validator: claims and time window                                           #
# --------------------------------------------------------------------------- #


def test_expired_token_has_distinct_code() -> None:
    token = make_jwt(claims(exp=NOW - 300))
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator().verify(token)
    assert _code(exc_info) == "jwt_expired"


def test_expired_within_leeway_is_accepted() -> None:
    token = make_jwt(claims(exp=NOW - 10))
    assert _validator(leeway=30).verify(token)["exp"] == NOW - 10
    with pytest.raises(fleet_auth.FleetAuthError):
        _validator(leeway=5).verify(token)


def test_wrong_issuer_has_distinct_code() -> None:
    token = make_jwt(claims(iss="https://evil.test"))
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator().verify(token)
    assert _code(exc_info) == "jwt_issuer_mismatch"


def test_trailing_slash_issuer_drift_is_tolerated() -> None:
    assert _validator().verify(make_jwt(claims(iss=ISSUER + "/")))["iss"]


def test_wrong_audience_has_distinct_code() -> None:
    token = make_jwt(claims(aud="another-client"))
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator().verify(token)
    assert _code(exc_info) == "jwt_audience_mismatch"


def test_audience_list_is_supported() -> None:
    token = make_jwt(claims(aud=["other", AUDIENCE]))
    assert _validator().verify(token)["aud"] == ["other", AUDIENCE]


@pytest.mark.parametrize("name", ["exp", "iat", "iss", "aud"])
def test_required_claims_are_enforced(name: str) -> None:
    token = make_jwt(claims(**{name: None}))
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator().verify(token)
    assert _code(exc_info) == "invalid_token"
    assert name in str(exc_info.value)


@pytest.mark.parametrize("value", ["300", True, None, float("nan")])
def test_non_numeric_exp_is_rejected(value: Any) -> None:
    token = make_jwt(claims(exp=value))
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator().verify(token)
    assert _code(exc_info) == "invalid_token"


def test_nbf_and_iat_future_are_rejected_but_leeway_applies() -> None:
    future = NOW + 120
    for token in (make_jwt(claims(nbf=future)), make_jwt(claims(iat=future))):
        with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
            _validator().verify(token)
        assert _code(exc_info) == "invalid_token"
        assert _validator(leeway=300).verify(token)


# --------------------------------------------------------------------------- #
# Validator: kid refresh (AC 5)                                               #
# --------------------------------------------------------------------------- #


def test_unknown_kid_refreshes_exactly_once_then_rejects() -> None:
    calls: list[int] = []

    def refresh() -> dict:
        calls.append(1)
        return make_jwks()  # unchanged key set

    monotonic = Clock(0.0)
    validator = _validator(refresh=refresh, monotonic=monotonic)
    token = make_jwt(claims(), kid="rotated-kid")
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        validator.verify(token)
    assert _code(exc_info) == "invalid_token"
    assert len(calls) == 1

    # Inside the refresh cooldown the unknown kid is rejected from cache,
    # without a second network fetch (unknown-kid flood protection).
    with pytest.raises(fleet_auth.FleetAuthError):
        validator.verify(token)
    assert len(calls) == 1

    # After the cooldown a verify is a new one-shot attempt: one more refresh, no loop.
    monotonic.advance(fleet_auth.MIN_REFRESH_INTERVAL + 1)
    with pytest.raises(fleet_auth.FleetAuthError):
        validator.verify(token)
    assert len(calls) == 2


def test_unknown_kid_refresh_accepts_a_rotated_key() -> None:
    refreshed = {"document": make_jwks()}
    calls: list[int] = []
    monotonic = Clock(0.0)

    def refresh() -> dict:
        calls.append(1)
        return refreshed["document"]

    validator = _validator(refresh=refresh, monotonic=monotonic)
    rotated = make_jwt(claims(), key=OTHER_KEY, kid="rotated-kid")
    with pytest.raises(fleet_auth.FleetAuthError):
        validator.verify(rotated)
    assert len(calls) == 1

    refreshed["document"] = make_jwks(jwk(OTHER_KEY, kid="rotated-kid"))
    monotonic.advance(fleet_auth.MIN_REFRESH_INTERVAL + 1)
    assert validator.verify(rotated)["sub"] == "user-42"
    assert len(calls) == 2


def test_unknown_kid_without_refresh_rejects() -> None:
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator().verify(make_jwt(claims(), kid="other-kid"))
    assert _code(exc_info) == "invalid_token"
    assert "kid" in str(exc_info.value)


def test_key_pinned_to_other_algorithm_is_not_used() -> None:
    jwks = make_jwks(jwk(alg="RS512"))
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator(jwks).verify(make_jwt(claims()))
    assert _code(exc_info) == "invalid_token"


# --------------------------------------------------------------------------- #
# Roles and access ladder                                                    #
# --------------------------------------------------------------------------- #


def test_roles_reads_the_keys_of_the_zitadel_role_map() -> None:
    assert fleet_auth.OidcValidator.roles(role_claims("fleet-admin")) == {"fleet-admin"}


def test_roles_accepts_a_list_shape_too() -> None:
    assert fleet_auth.OidcValidator.roles(claims(**{ROLE_CLAIM: ["a", "b", 3]})) == {"a", "b"}
    assert fleet_auth.OidcValidator.roles(claims(**{ROLE_CLAIM: "solo"})) == {"solo"}


@pytest.mark.parametrize("value", [None, 7, {"not-a-map": 1}])
def test_roles_tolerates_foreign_claim_shapes(value: Any) -> None:
    if isinstance(value, dict):
        assert fleet_auth.OidcValidator.roles(claims(**{ROLE_CLAIM: value})) == {"not-a-map"}
    else:
        assert fleet_auth.OidcValidator.roles(claims(**{ROLE_CLAIM: value})) == set()


@pytest.mark.parametrize("roles,level", [
    (("fleet-viewer",), 1),
    (("fleet-operator",), 2),
    (("fleet-admin",), 3),
    (("fleet-viewer", "fleet-admin"), 3),
    (("unknown-role",), 0),
    ((), 0),
])
def test_access_level_ladder(roles: tuple, level: int) -> None:
    assert _validator().access_level(role_claims(*roles)) == level


def test_role_map_is_an_allowlist_and_maps_names() -> None:
    validator = _validator(role_map={"idp-admin": "fleet-admin",
                                     "idp-reader": "viewer"})
    assert validator.access_level(role_claims("idp-admin")) == 3
    assert validator.access_level(role_claims("idp-reader")) == 1
    # Unmapped IdP roles grant nothing, even if they look like ladder names.
    assert validator.access_level(role_claims("fleet-admin")) == 0


def test_no_role_claim_means_no_access() -> None:
    assert _validator().access_level(claims()) == 0


# --------------------------------------------------------------------------- #
# JWKS cache                                                                 #
# --------------------------------------------------------------------------- #


def test_jwks_cache_requires_https_uri() -> None:
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth.JwksCache("http://idp.test/keys", fetch=CountingFetch(make_jwks()))
    assert _code(exc_info) == "config_invalid"


def test_jwks_cache_forced_refresh_respects_the_minimum_interval() -> None:
    clock = Clock(0.0)
    fetch = CountingFetch(make_jwks())
    cache = fleet_auth.JwksCache("https://idp.test/keys", fetch=fetch, clock=clock)
    cache.get()
    cache.get(force=True)  # inside the cooldown: cached
    assert len(fetch.calls) == 1
    clock.advance(fleet_auth.MIN_REFRESH_INTERVAL)
    cache.get(force=True)
    assert len(fetch.calls) == 2


def test_jwks_cache_ttl_and_force_refresh() -> None:
    clock = Clock(0.0)
    fetch = CountingFetch(make_jwks())
    cache = fleet_auth.JwksCache("https://idp.test/keys", ttl=300,
                                 fetch=fetch, clock=clock)
    first = cache.get()
    assert cache.get() is first  # cached within the TTL
    assert len(fetch.calls) == 1
    clock.advance(301)
    cache.get()
    assert len(fetch.calls) == 2
    cache.get(force=True)  # forced fetch inside the cooldown: cached, no fetch
    assert len(fetch.calls) == 2
    clock.advance(fleet_auth.MIN_REFRESH_INTERVAL + 1)
    cache.get(force=True)
    assert len(fetch.calls) == 3
    assert fetch.calls[0] == ("https://idp.test/keys", 5.0)


def test_jwks_cache_zero_ttl_always_fetches() -> None:
    fetch = CountingFetch(make_jwks())
    cache = fleet_auth.JwksCache("https://idp.test/keys", ttl=0, fetch=fetch,
                                 min_refresh_interval=0)
    cache.get()
    cache.get()
    assert len(fetch.calls) == 2


def test_jwks_cache_ttl_has_a_floor() -> None:
    clock, fetch = Clock(0.0), CountingFetch(make_jwks())
    cache = fleet_auth.JwksCache("https://idp.test/keys", ttl=0,
                                 fetch=fetch, clock=clock)
    cache.get()
    cache.get()
    assert len(fetch.calls) == 1
    clock.advance(fleet_auth.MIN_REFRESH_INTERVAL)
    cache.get()
    assert len(fetch.calls) == 2


def test_verify_does_not_block_during_a_running_refresh() -> None:
    clock, calls = Clock(0.0), []
    started, release = threading.Event(), threading.Event()

    def fetch(uri: str, timeout: float) -> bytes:
        calls.append(uri)
        if len(calls) > 1:
            started.set()
            release.wait(5)
        return json.dumps(make_jwks()).encode()

    cache = fleet_auth.JwksCache("https://idp.test/keys", ttl=300,
                                 fetch=fetch, clock=clock)
    validator = _validator(cache.get(), current=cache.get)
    clock.advance(301)
    refresher = threading.Thread(target=cache.get)
    verifier = threading.Thread(
        target=lambda: results.append(validator.verify(make_jwt(claims()))))
    results: list = []
    refresher.start()
    try:
        assert started.wait(5)
        verifier.start()
        verifier.join(2)
        assert results and refresher.is_alive()
    finally:
        release.set()
        refresher.join(5)


def test_removed_key_is_rejected_inside_the_refresh_cooldown() -> None:
    clock, fetch = Clock(0.0), CountingFetch(make_jwks())
    cache = fleet_auth.JwksCache("https://idp.test/keys", ttl=300,
                                 fetch=fetch, clock=clock)
    validator = _validator(cache.get(), current=cache.get, monotonic=clock,
                           refresh=lambda: cache.get(force=True))
    with pytest.raises(fleet_auth.FleetAuthError):
        validator.verify(make_jwt(claims(), OTHER_KEY, kid="nope"))  # arms it
    fetch.document = make_jwks(jwk(OTHER_KEY, kid="new"))
    clock.advance(301)
    validator._last_refresh = clock.value  # cooldown active
    with pytest.raises(fleet_auth.FleetAuthError):
        validator.verify(make_jwt(claims()))


@pytest.mark.parametrize("document", [
    {"keys": []}, {"keys": "nope"}, {}, [], {"other": 1},
])
def test_jwks_cache_rejects_invalid_documents(document: Any) -> None:
    cache = fleet_auth.JwksCache("https://idp.test/keys",
                                 fetch=CountingFetch(document))
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        cache.get()
    assert _code(exc_info) == "invalid_token"


def test_jwks_cache_wraps_fetch_failures() -> None:
    def broken(uri: str, timeout: float) -> bytes:
        raise OSError("connection refused")

    cache = fleet_auth.JwksCache("https://idp.test/keys", fetch=broken)
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        cache.get()
    assert _code(exc_info) == "invalid_token"


def test_removed_key_is_rejected_after_ttl_and_stale_keys_survive_outage() -> None:
    clock, document = Clock(0.0), [make_jwks()]

    def fetch(uri: str, timeout: float) -> bytes:
        if document[0] is None:
            raise OSError("down")
        return json.dumps(document[0]).encode()

    cache = fleet_auth.JwksCache("https://idp.test/keys", ttl=300,
                                 fetch=fetch, clock=clock)
    validator = _validator(cache.get(), current=cache.get)
    token = make_jwt(claims())
    document[0], clock.value = None, 301.0
    assert validator.verify(token)["sub"] == "user-42"
    document[0], clock.value = make_jwks(jwk(OTHER_KEY, kid="new")), 307.0
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        validator.verify(token)
    assert _code(exc_info) == "invalid_token"


@pytest.mark.parametrize("force", [False, True])
def test_jwks_cache_keeps_stale_keys_on_unusable_responses(force: bool) -> None:
    clock, fetch = Clock(0.0), CountingFetch(make_jwks())
    cache = fleet_auth.JwksCache("https://idp.test/keys", ttl=300,
                                 fetch=fetch, clock=clock)
    first = cache.get()
    fetch.document = {"keys": []}
    clock.advance(301)
    assert cache.get(force=force) is first
    assert len(fetch.calls) == 2


def test_jwks_cache_outage_retry_waits_after_a_slow_timeout() -> None:
    """The cooldown starts when the failed fetch ends, not when it began."""
    clock, calls = Clock(0.0), []

    def fetch(uri: str, timeout: float) -> bytes:
        calls.append(uri)
        if len(calls) > 1:
            clock.advance(fleet_auth.MIN_REFRESH_INTERVAL)
            raise OSError("timed out")
        return json.dumps(make_jwks()).encode()

    cache = fleet_auth.JwksCache("https://idp.test/keys", ttl=300,
                                 fetch=fetch, clock=clock)
    cache.get()
    clock.advance(301)
    cache.get()
    cache.get()  # still inside the cooldown
    assert len(calls) == 2
    clock.advance(fleet_auth.MIN_REFRESH_INTERVAL)
    cache.get()
    assert len(calls) == 3


def test_built_validator_honours_the_jwks_ttl() -> None:
    import time

    fetch = CountingFetch(make_jwks())
    config = fleet_auth.auth_config_from_mapping({"oidc": {
        "enabled": True, "issuer": ISSUER, "audience": AUDIENCE,
        "jwks_uri": "https://idp.test/keys", "jwks_ttl_seconds": 0}})
    validator = fleet_auth.build_oidc_validator(config, fetch=fetch)
    now = time.time()
    token = make_jwt(claims(exp=now + 300, iat=now - 30))
    validator.verify(token)
    fetch.document = make_jwks(jwk(OTHER_KEY, kid="new"))
    validator._current.__self__._fetched_at -= fleet_auth.MIN_REFRESH_INTERVAL
    with pytest.raises(fleet_auth.FleetAuthError):
        validator.verify(token)


def test_jwks_cache_accepts_bytes_and_text() -> None:
    document = make_jwks()
    for raw in (json.dumps(document).encode(), json.dumps(document)):
        cache = fleet_auth.JwksCache("https://idp.test/keys",
                                     fetch=lambda uri, timeout, raw=raw: raw)
        assert cache.get() == document


# --------------------------------------------------------------------------- #
# Discovery                                                                  #
# --------------------------------------------------------------------------- #


def test_discovery_resolves_jwks_uri() -> None:
    fetch = CountingFetch({"issuer": ISSUER,
                           "jwks_uri": "https://idp.test/oauth/v2/keys"})
    assert fleet_auth.discover_jwks_uri(ISSUER + "/", fetch=fetch) == \
        "https://idp.test/oauth/v2/keys"
    assert fetch.calls[0][0] == ISSUER + "/.well-known/openid-configuration"


def test_discovery_rejects_issuer_mismatch() -> None:
    fetch = CountingFetch({"issuer": "https://evil.test",
                           "jwks_uri": "https://evil.test/keys"})
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth.discover_jwks_uri(ISSUER, fetch=fetch)
    assert _code(exc_info) == "config_invalid"


def test_discovery_rejects_non_https_issuer_before_fetching() -> None:
    fetch = CountingFetch({"issuer": "http://idp.test",
                           "jwks_uri": "https://idp.test/keys"})
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth.discover_jwks_uri("http://idp.test", fetch=fetch)
    assert _code(exc_info) == "config_invalid"
    assert fetch.calls == []  # rejected before any network access


def test_discovery_rejects_non_https_jwks_uri() -> None:
    fetch = CountingFetch({"issuer": ISSUER, "jwks_uri": "http://idp.test/keys"})
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth.discover_jwks_uri(ISSUER, fetch=fetch)
    assert _code(exc_info) == "config_invalid"


@pytest.mark.parametrize("document", [{}, {"jwks_uri": ""}, {"jwks_uri": 7}])
def test_discovery_requires_jwks_uri(document: dict) -> None:
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth.discover_jwks_uri(
            ISSUER, fetch=CountingFetch({"issuer": ISSUER, **document}))
    assert _code(exc_info) == "config_invalid"
    assert "jwks_uri" in str(exc_info.value)


@pytest.mark.parametrize("issuer", [None, "", 7])
def test_discovery_without_issuer_is_rejected(issuer: Any) -> None:
    fetch = CountingFetch({"issuer": issuer, "jwks_uri": "https://idp.test/keys"})
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth.discover_jwks_uri(ISSUER, fetch=fetch)
    assert _code(exc_info) == "config_invalid"


# --------------------------------------------------------------------------- #
# HTTP transport                                                             #
# --------------------------------------------------------------------------- #


def test_redirect_to_http_is_refused() -> None:
    handler = fleet_auth._HttpsOnlyRedirect()
    request = urllib.request.Request("https://idp.test/keys")
    with pytest.raises(urllib.error.URLError):
        handler.redirect_request(request, None, 302, "Found", {},
                                 "http://idp.test/keys")
    followed = handler.redirect_request(request, None, 302, "Found", {},
                                        "https://idp.test/v2/keys")
    assert followed.full_url == "https://idp.test/v2/keys"


def _stub_opener(monkeypatch: pytest.MonkeyPatch, response: Any) -> None:
    class Opener:
        def open(self, request: Any, timeout: float) -> Any:
            return response

    def build_opener(*handlers: Any) -> Opener:
        assert fleet_auth._HttpsOnlyRedirect in handlers
        return Opener()

    monkeypatch.setattr(fleet_auth.urllib.request, "build_opener", build_opener)


def test_oversized_document_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    limit = fleet_auth.MAX_DOCUMENT_BYTES
    _stub_opener(monkeypatch, io.BytesIO(b"x" * limit))
    assert len(fleet_auth._http_fetch("https://idp.test/keys", 1.0)) == limit
    _stub_opener(monkeypatch, io.BytesIO(b"x" * (limit + 1)))
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth._http_fetch("https://idp.test/keys", 1.0)
    assert _code(exc_info) == "invalid_token"


def test_truncated_response_is_a_fetch_failure(
        monkeypatch: pytest.MonkeyPatch) -> None:
    class Truncated(io.BytesIO):
        def read(self, size: int = -1) -> bytes:
            raise http.client.IncompleteRead(b"")

    _stub_opener(monkeypatch, Truncated())
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth._http_fetch("https://idp.test/keys", 1.0)
    assert _code(exc_info) == "invalid_token"


def test_opaque_token_is_named_in_the_error() -> None:
    with pytest.raises(fleet_auth.FleetAuthError, match="opaque tokens are not"):
        _validator().verify("opaque-access-token")


# --------------------------------------------------------------------------- #
# Config loading                                                             #
# --------------------------------------------------------------------------- #


def _write_config(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "project.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def test_load_auth_config_defaults_when_absent(tmp_path: Path) -> None:
    config = fleet_auth.load_auth_config(
        _write_config(tmp_path, "project:\n  name: demo\n"))
    assert config.oidc.enabled is False
    assert config.oidc.role_claim == ROLE_CLAIM
    assert config.oidc.role_map == fleet_auth.DEFAULT_ROLE_MAP
    assert config.break_glass_token is True


def test_load_auth_config_full_block(tmp_path: Path) -> None:
    config = fleet_auth.load_auth_config(_write_config(tmp_path, """
auth:
  oidc:
    enabled: true
    issuer: https://idp.test
    audience: agent-meta-fleet
    jwks_uri: https://idp.test/keys
    role_claim: roles
    role_map: {fleet-admin: admin}
    leeway_seconds: 5
    jwks_ttl_seconds: 60
  break_glass_token: false
"""))
    assert config.oidc.enabled is True
    assert config.oidc.issuer == "https://idp.test"
    assert config.oidc.audience == "agent-meta-fleet"
    assert config.oidc.jwks_uri == "https://idp.test/keys"
    assert config.oidc.role_claim == "roles"
    assert config.oidc.role_map == {"fleet-admin": "admin"}
    assert config.oidc.leeway_seconds == 5
    assert config.oidc.jwks_ttl_seconds == 60
    assert config.break_glass_token is False


@pytest.mark.parametrize("auth", [
    {"oidc": "on"},
    {"oidc": {"enabled": "yes"}},
    {"oidc": {"leeway_seconds": -1}},
    {"oidc": {"jwks_ttl_seconds": True}},
    {"oidc": {"role_map": ["fleet-admin"]}},
    {"oidc": {"role_map": {"fleet-admin": 3}}},
    {"unknown": 1},
    {"oidc": {"unknown": 1}},
    {"break_glass_token": "no"},
])
def test_auth_config_rejects_invalid_values(auth: dict) -> None:
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth.auth_config_from_mapping(auth)
    assert _code(exc_info) == "config_invalid"


def test_load_auth_config_reads_only_the_auth_block(tmp_path: Path) -> None:
    path = _write_config(tmp_path, "other:\n  nested: true\n")
    assert fleet_auth.load_auth_config(path) == fleet_auth.AuthConfig()


def test_load_auth_config_missing_file(tmp_path: Path) -> None:
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth.load_auth_config(tmp_path / "missing.yaml")
    assert _code(exc_info) == "config_invalid"


# --------------------------------------------------------------------------- #
# Validator factory                                                          #
# --------------------------------------------------------------------------- #


def test_build_oidc_validator_disabled_returns_none() -> None:
    assert fleet_auth.build_oidc_validator(fleet_auth.AuthConfig()) is None


@pytest.mark.parametrize("oidc", [
    {"enabled": True},
    {"enabled": True, "issuer": ISSUER},
    {"enabled": True, "audience": AUDIENCE},
])
def test_build_oidc_validator_requires_issuer_and_audience(oidc: dict) -> None:
    config = fleet_auth.auth_config_from_mapping({"oidc": oidc})
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth.build_oidc_validator(config)
    assert _code(exc_info) == "config_invalid"


def test_build_oidc_validator_rejects_non_https_issuer_and_jwks_uri() -> None:
    fetch = CountingFetch(make_jwks())
    for oidc in (
        {"enabled": True, "issuer": "http://idp.test", "audience": AUDIENCE},
        {"enabled": True, "issuer": ISSUER, "audience": AUDIENCE,
         "jwks_uri": "http://idp.test/keys"},
    ):
        config = fleet_auth.auth_config_from_mapping({"oidc": oidc})
        with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
            fleet_auth.build_oidc_validator(config, fetch=fetch)
        assert _code(exc_info) == "config_invalid"
    assert fetch.calls == []


def test_build_oidc_validator_end_to_end() -> None:
    import time

    fetch = CountingFetch(make_jwks())
    config = fleet_auth.auth_config_from_mapping({"oidc": {
        "enabled": True, "issuer": ISSUER, "audience": AUDIENCE,
        "jwks_uri": "https://idp.test/keys"}})
    validator = fleet_auth.build_oidc_validator(config, fetch=fetch)
    assert validator is not None
    # The factory uses the real clock (unlike the unit validator).
    token = make_jwt({"iss": ISSUER, "aud": AUDIENCE, "sub": "user-42",
                      "exp": time.time() + 300, "iat": time.time() - 30})
    assert validator.verify(token)["sub"] == "user-42"
    assert fetch.calls  # JWKS was loaded through the injected transport


@pytest.mark.parametrize("jwks_uri", ["https://idp.test/keys", ""])
@pytest.mark.parametrize("error", [
    OSError("connection refused"),
    fleet_auth.FleetAuthError("invalid_token", "cannot fetch"),  # _http_fetch
])
def test_build_oidc_validator_reports_unreachable_jwks(
        error: Exception, jwks_uri: str) -> None:
    def broken(uri: str, timeout: float) -> bytes:
        raise error

    config = fleet_auth.auth_config_from_mapping({"oidc": {
        "enabled": True, "issuer": ISSUER, "audience": AUDIENCE,
        "jwks_uri": jwks_uri}})
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth.build_oidc_validator(config, fetch=broken)
    assert _code(exc_info) == "jwks_unavailable"


# --------------------------------------------------------------------------- #
# RP-initiated logout                                                         #
# --------------------------------------------------------------------------- #


def test_logout_location() -> None:
    location = fleet_auth.logout_location(
        "https://idp.test/logout", "https://fleet.test/logged-out")
    assert location.startswith("/oauth2/sign_out?rd=")
    target = urllib.parse.unquote(location.split("rd=", 1)[1])
    assert target == ("https://idp.test/logout?id_token_hint={id_token}"
                      "&post_logout_redirect_uri=https%3A%2F%2Ffleet.test%2Flogged-out")
    assert "%3Fp%3D1%26id_token_hint%3D" in fleet_auth.logout_location(
        "https://idp.test/logout?p=1", "")
    assert fleet_auth.logout_location("", "x") == "/oauth2/sign_out?rd=%2Flogged-out"


@pytest.mark.parametrize("jwks_uri", ["", "https://idp.test/keys"])
@pytest.mark.parametrize("configured,advertised,expected", [
    ("", "https://idp.test/end", "https://idp.test/end"),
    ("https://other.test/end", "https://idp.test/end", "https://other.test/end"),
    ("", None, ""),
    ("", "http://idp.test/end", ""),
    ("", 5, ""),
])
def test_end_session_endpoint_resolution(jwks_uri: str, configured: str,
                                         advertised: Any, expected: str) -> None:
    document = {"issuer": ISSUER, "jwks_uri": "https://idp.test/keys"}
    if advertised:
        document["end_session_endpoint"] = advertised

    def fetch(uri: str, timeout: float) -> bytes:
        body = document if uri.endswith("openid-configuration") else make_jwks(jwk())
        return json.dumps(body).encode()

    config = fleet_auth.auth_config_from_mapping({"oidc": {
        "enabled": True, "issuer": ISSUER, "audience": "a", "jwks_uri": jwks_uri,
        "end_session_endpoint": configured,
        "post_logout_redirect_uri": "https://fleet.test/logged-out"}})
    validator = fleet_auth.build_oidc_validator(config, fetch=fetch)
    assert validator.end_session_endpoint == expected
    assert validator.post_logout_redirect_uri == "https://fleet.test/logged-out"


@pytest.mark.parametrize("error", [
    OSError("down"), ValueError("bad"),
    fleet_auth.FleetAuthError("config_invalid", "foreign issuer")])
def test_logout_discovery_failure_does_not_prevent_the_start(error: Exception) -> None:
    def fetch(uri: str, timeout: float) -> bytes:
        if uri.endswith("openid-configuration"):
            raise error
        return json.dumps(make_jwks(jwk())).encode()

    config = fleet_auth.auth_config_from_mapping({"oidc": {
        "enabled": True, "issuer": ISSUER, "audience": "a",
        "jwks_uri": "https://idp.test/keys"}})
    validator = fleet_auth.build_oidc_validator(config, fetch=fetch)
    assert validator.end_session_endpoint == ""
    assert str(error) in validator.end_session_error


def test_configured_end_session_endpoint_must_be_https() -> None:
    config = fleet_auth.auth_config_from_mapping({"oidc": {
        "enabled": True, "issuer": ISSUER, "audience": "a",
        "end_session_endpoint": "http://idp.test/end"}})
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth.build_oidc_validator(config, fetch=CountingFetch({}))
    assert _code(exc_info) == "config_invalid"


# --------------------------------------------------------------------------- #
# sync.py --validate warning (AC 7)                                           #
# --------------------------------------------------------------------------- #


def test_validate_warns_when_oidc_enabled_without_issuer_and_audience(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from lib import config as sync_config

    path = _write_config(tmp_path, "auth:\n  oidc:\n    enabled: true\n")
    sync_config.load_config(path)
    err = capsys.readouterr().err
    assert "auth.oidc.enabled is true" in err
    assert "auth.oidc.issuer" in err and "auth.oidc.audience" in err


def test_validate_stays_silent_when_oidc_is_complete_or_disabled(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from lib import config as sync_config

    for body in ("auth:\n  oidc:\n    enabled: false\n",
                 "auth:\n  oidc:\n    enabled: true\n"
                 "    issuer: https://idp.test\n    audience: fleet\n"):
        path = tmp_path / f"config-{abs(hash(body))}.yaml"
        path.write_text(body, encoding="utf-8")
        sync_config.load_config(path)
        assert "auth.oidc.enabled is true" not in capsys.readouterr().err


def test_non_ascii_token_is_an_invalid_token_not_a_codec_error() -> None:
    """#1593: the signing-input ASCII encoding must not leak a traceback.

    A non-ASCII token can never be a JWT; the codec error is translated into
    the module's ``FleetAuthError`` contract (code ``invalid_token``).
    """
    token = "é.b.c"
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        _validator().verify(token)
    assert _code(exc_info) == "invalid_token"
