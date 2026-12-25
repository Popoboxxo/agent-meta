"""Provider-neutral OIDC configuration: claim shapes, audiences, schema.

One fixture per IdP proves that the providers differ in configuration only.
No live IdP is involved; the claim shapes follow the vendors' documentation.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import fleet_auth  # noqa: E402
from lib.config import _validate_fleet_auth  # noqa: E402

from tests._fleet_auth_helpers import NOW, claims, make_jwks, make_jwt  # noqa: E402

ZITADEL = "urn:zitadel:iam:org:project:roles"
CASES = [
    ("zitadel", ZITADEL, lambda role: {ZITADEL: {role: {"1": "x"}}}),
    ("keycloak-realm", ["realm_access", "roles"],
     lambda role: {"realm_access": {"roles": [role]}}),
    ("keycloak-client", ["resource_access", "fleet.ui", "roles"],
     lambda role: {"resource_access": {"fleet.ui": {"roles": [role]}}}),
    ("authentik", "groups", lambda role: {"groups": [role, "other"]}),
    ("entra", "roles", lambda role: {"roles": [role]}),
    ("okta", "groups", lambda role: {"groups": ["Everyone", role]}),
    ("dex", "groups", lambda role: {"groups": [role]}),
    ("namespaced", "https://example.com/roles",
     lambda role: {"https://example.com/roles": [role]}),
]
ROLE_MAP = {"ro": "fleet-viewer", "ops": "fleet-operator", "root": "fleet-admin"}


@pytest.mark.parametrize("role_claim,shape", [c[1:] for c in CASES],
                         ids=[c[0] for c in CASES])
def test_provider_claim_shapes(role_claim, shape) -> None:
    config = fleet_auth.auth_config_from_mapping(
        {"oidc": {"role_claim": role_claim, "role_map": ROLE_MAP}})
    validator = fleet_auth.OidcValidator(
        "https://idp.test", "agent-meta-fleet", {"keys": []},
        role_claim=config.oidc.role_claim, role_map=config.oidc.role_map)
    for role, level in (("ro", 1), ("ops", 2), ("root", 3), ("unmapped", 0)):
        assert validator.access_level(claims(**shape(role))) == level
    assert validator.access_level(claims()) == 0


@pytest.mark.parametrize("value", ["roles", ["roles"], None, 7])
def test_claim_path_through_a_non_object_grants_nothing(value) -> None:
    token_claims = claims(realm_access=value)
    assert fleet_auth.OidcValidator.roles(
        token_claims, ("realm_access", "roles")) == set()


@pytest.mark.parametrize("bad", [[], [""], [" "], [1], {"a": "b"}, 5])
def test_invalid_role_claim_is_config_error(bad) -> None:
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth.auth_config_from_mapping({"oidc": {"role_claim": bad}})
    assert exc_info.value.code == "config_invalid"


@pytest.mark.parametrize("aud,ok", [
    ("web", True), (["api", "x"], True), ("x", False), ([], False)])
def test_audience_list(aud, ok) -> None:
    config = fleet_auth.auth_config_from_mapping(
        {"oidc": {"audience": ["web", "api"]}})
    validator = fleet_auth.OidcValidator(
        "https://idp.test", config.oidc.audience, make_jwks(), clock=lambda: NOW)
    token = make_jwt(claims(aud=aud))
    if ok:
        assert validator.verify(token)["aud"] == aud
    else:
        with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
            validator.verify(token)
        assert exc_info.value.code == "jwt_audience_mismatch"


@pytest.mark.parametrize("bad", ["", " ", [], ["web", ""], ["web", 1], None])
def test_empty_audience_is_refused_by_the_validator(bad) -> None:
    with pytest.raises(ValueError, match="audience"):
        fleet_auth.OidcValidator("https://idp.test", bad, make_jwks())


@pytest.mark.parametrize("bad", [[], [""], [1], {"a": "b"}, 5])
def test_invalid_audience_is_config_error(bad) -> None:
    with pytest.raises(fleet_auth.FleetAuthError) as exc_info:
        fleet_auth.auth_config_from_mapping({"oidc": {"audience": bad}})
    assert exc_info.value.code == "config_invalid"


@pytest.mark.parametrize("audience,warns", [
    ("a", False), (["a", "b"], False), ("", True), ([], True), ([""], True), (5, True)])
def test_sync_warning_accepts_audience_list(audience, warns, capsys) -> None:
    _validate_fleet_auth({"auth": {"oidc": {
        "enabled": True, "issuer": "https://idp.test", "audience": audience}}},
        Path("p.yaml"))
    assert ("auth.oidc.audience" in capsys.readouterr().err) is warns


@pytest.mark.parametrize("name", ["audience", "role_claim"])
def test_schema_accepts_string_or_non_empty_list(name) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((REPO_ROOT / "config/project-config.schema.json")
                        .read_text(encoding="utf-8"))
    field = schema["properties"]["auth"]["properties"]["oidc"]["properties"][name]
    validator = jsonschema.Draft7Validator(field)
    assert validator.is_valid("a") and validator.is_valid(["a", "b"])
    for bad in ([], [""], [1], 5, {"a": "b"}):
        assert not validator.is_valid(bad)
