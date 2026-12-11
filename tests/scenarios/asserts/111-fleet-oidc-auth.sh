#!/bin/bash
# Scenario 111 (issue #1518): the generated project config is readable by the
# fleet server's auth loader and wires JWKS into a validator.
# cwd = scenario temp project dir; $1/REPO_ROOT = this agent-meta checkout.
set -euo pipefail

REPO_ROOT="${REPO_ROOT:-$1}"
PYTHON="${PYTHON:-python3}"

"$PYTHON" - "$REPO_ROOT" "$PWD/.meta-config/project.yaml" <<'PY'
import json
import sys
from pathlib import Path

root, config_path = sys.argv[1], sys.argv[2]
sys.path.insert(0, root + "/scripts")

from lib import fleet_auth

config = fleet_auth.load_auth_config(Path(config_path))
assert config.oidc.enabled is True, config
assert config.oidc.issuer == "https://idp.test", config.oidc.issuer
assert config.oidc.audience == "agent-meta-fleet", config.oidc.audience
assert config.oidc.role_map["fleet-admin"] == "fleet-admin", config.oidc.role_map
assert config.break_glass_token is True, config

fetch_calls = []


def fetch(uri, timeout):
    fetch_calls.append(uri)
    return json.dumps({"keys": []}).encode()


# An empty JWKS must fail closed instead of yielding a permissive validator.
try:
    fleet_auth.build_oidc_validator(config, fetch=fetch)
except fleet_auth.FleetAuthError as exc:
    assert exc.code == "jwks_unavailable", exc
else:
    raise AssertionError("an empty JWKS must not build a validator")

# auth.oidc.jwks_uri is configured: no discovery request may happen.
assert fetch_calls == ["https://idp.test/oauth/v2/keys"], fetch_calls
print("fleet-auth scenario ok")
PY
