"""Shared fixtures for the fleet OIDC tests (issue #1518).

The validator is stdlib-only, so the tests are too: a deterministic 512-bit
RSA key is generated with Miller-Rabin (fast enough at that size, never used
outside tests) and tokens are signed with plain modular exponentiation. No
third-party crypto/JWT package and no live Zitadel instance is involved.

The module is named with a leading underscore so pytest does not collect it.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import random
from typing import Any

ISSUER = "https://idp.test"
AUDIENCE = "agent-meta-fleet"
ROLE_CLAIM = "urn:zitadel:iam:org:project:roles"
NOW = 1_700_000_000.0
KID = "test-kid"

_SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")


# -- deterministic small RSA keys (test-only) -----------------------------


def _is_probable_prime(value: int, rng: random.Random, rounds: int = 8) -> bool:
    if value < 2:
        return False
    for prime in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if value % prime == 0:
            return value == prime
    divisor, power = value - 1, 0
    while divisor % 2 == 0:
        divisor, power = divisor // 2, power + 1
    for _ in range(rounds):
        base = rng.randrange(2, value - 1)
        witness = pow(base, divisor, value)
        if witness in (1, value - 1):
            continue
        for _ in range(power - 1):
            witness = witness * witness % value
            if witness == value - 1:
                break
        else:
            return False
    return True


def _prime(bits: int, rng: random.Random) -> int:
    while True:
        candidate = rng.getrandbits(bits) | (1 << (bits - 1)) | 1
        if _is_probable_prime(candidate, rng):
            return candidate


def generate_rsa_key(bits: int = 512, seed: int = 1518) -> dict[str, int]:
    """Return ``{"n", "e", "d"}`` for a deterministic test-only RSA key."""
    rng, exponent = random.Random(seed), 65537
    while True:
        p, q = _prime(bits // 2, rng), _prime(bits // 2, rng)
        if p == q:
            continue
        modulus, phi = p * q, (p - 1) * (q - 1)
        if modulus.bit_length() >= bits and math.gcd(exponent, phi) == 1:
            return {"n": modulus, "e": exponent, "d": pow(exponent, -1, phi)}


TEST_KEY = generate_rsa_key()
OTHER_KEY = generate_rsa_key(seed=1519)


# -- JWT/JWKS encoding ----------------------------------------------------


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_int(value: int) -> str:
    return b64url(value.to_bytes((value.bit_length() + 7) // 8 or 1, "big"))


def sign_rs256(data: bytes, key: dict[str, int]) -> bytes:
    """RSASSA-PKCS1-v1_5 / SHA-256 with the test key (no crypto library)."""
    digest_info = _SHA256_DIGEST_INFO + hashlib.sha256(data).digest()
    size = (key["n"].bit_length() + 7) // 8
    encoded = (b"\x00\x01" + b"\xff" * (size - len(digest_info) - 3)
               + b"\x00" + digest_info)
    return pow(int.from_bytes(encoded, "big"), key["d"],
               key["n"]).to_bytes(size, "big")


def make_jwt(claims: dict[str, Any], key: dict[str, int] = TEST_KEY, *,
             kid: str | None = KID, alg: str = "RS256",
             header: dict[str, Any] | None = None) -> str:
    """Build a compact JWT; non-RS256 variants get an empty signature."""
    head: dict[str, Any] = {"alg": alg, "typ": "JWT"}
    if kid is not None:
        head["kid"] = kid
    head.update(header or {})
    segments = [b64url(json.dumps(head, separators=(",", ":")).encode()),
                b64url(json.dumps(claims, separators=(",", ":")).encode())]
    signing_input = ".".join(segments)
    # Non-RS256 variants keep a non-empty signature so the algorithm check
    # (not the segment-shape check) is the code under test.
    signature = (sign_rs256(signing_input.encode("ascii"), key)
                 if alg == "RS256" else b"\x00" * 64)
    return signing_input + "." + b64url(signature)


def jwk(key: dict[str, int] = TEST_KEY, kid: str = KID,
        **overrides: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {"kty": "RSA", "kid": kid, "use": "sig",
                            "alg": "RS256", "n": b64url_int(key["n"]),
                            "e": b64url_int(key["e"])}
    entry.update(overrides)
    return entry


def make_jwks(*entries: dict[str, Any]) -> dict[str, Any]:
    return {"keys": list(entries) or [jwk()]}


def claims(**overrides: Any) -> dict[str, Any]:
    """Valid baseline claims at ``NOW``; overrides (or ``None``) adjust them."""
    base: dict[str, Any] = {"iss": ISSUER, "aud": AUDIENCE, "sub": "user-42",
                           "exp": NOW + 300, "iat": NOW - 30}
    for name, value in overrides.items():
        if value is None:
            base.pop(name, None)
        else:
            base[name] = value
    return base


def role_claims(*roles: str, claim: str = ROLE_CLAIM) -> dict[str, Any]:
    """Zitadel shape: a role-keyed map whose values are org metadata."""
    return claims(**{claim: {role: {"agent-meta": "agent-meta"} for role in roles}})


class CountingFetch:
    """Injectable ``fetch(uri, timeout)`` that returns a fixed document."""

    def __init__(self, document: Any) -> None:
        self.document, self.calls = document, []

    def __call__(self, uri: str, timeout: float) -> bytes:
        self.calls.append((uri, timeout))
        return json.dumps(self.document).encode("utf-8")
