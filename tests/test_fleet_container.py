"""Docker-free verification of the fleet server container contract.

Three independent checks (no Docker, no network egress):

1. ``--state-dir`` is respected: ``issue-token`` writes ``registry.json`` and
   ``audit.log`` only under the given state dir, and the token file is ``0600``.
2. ``GET /healthz`` answers ``200`` with ``{"status": "ok"}`` and needs no
   ``Authorization`` header (the image HEALTHCHECK depends on both).
3. ``Dockerfile`` / ``docker-compose.fleet.yml`` / ``.dockerignore`` satisfy the
   static contract (non-root user, ``/data`` volume, port 7430, healthcheck,
   tokens only from the environment, ``docs/ui`` kept in the build context).

The server module is loaded via :mod:`importlib` because the file name contains
a hyphen; the pattern mirrors ``tests/test_fleet_server.py``.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import stat
import sys
import threading
import urllib.request
from pathlib import Path
from typing import Any


_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_FLEET_SERVER_PATH = _PROJECT_ROOT / "scripts" / "fleet-server.py"
_DOCKERFILE = _PROJECT_ROOT / "Dockerfile"
_COMPOSE = _PROJECT_ROOT / "docker-compose.fleet.yml"
_DOCKERIGNORE = _PROJECT_ROOT / ".dockerignore"
sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))


def _load_fleet_server() -> Any:
    """Load ``fleet-server.py`` as the module ``fleet_server``."""
    spec = importlib.util.spec_from_file_location("fleet_server", _FLEET_SERVER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["fleet_server"] = module
    spec.loader.exec_module(module)
    return module


fleet_server = _load_fleet_server()

# --------------------------------------------------------------------------- #
# 1. State dir contract                                                       #
# --------------------------------------------------------------------------- #


def test_issue_token_writes_only_under_state_dir(tmp_path: Path) -> None:
    """``issue-token`` keeps all state in ``--state-dir``; the token file is 0600."""
    state_dir, out = tmp_path / "state", tmp_path / "c.token"

    exit_code = fleet_server.main(["issue-token", "--name", "c",
                                   "--out", str(out), "--state-dir", str(state_dir)])

    assert exit_code == 0
    assert (state_dir / "registry.json").is_file()
    assert (state_dir / "audit.log").is_file()
    # Nothing leaked next to the state dir (e.g. into the working directory).
    assert sorted(entry.name for entry in tmp_path.iterdir()) == ["c.token", "state"]
    assert not (Path.cwd() / "registry.json").exists()
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    assert stat.S_IMODE(state_dir.stat().st_mode) == 0o700


# --------------------------------------------------------------------------- #
# 2. Health endpoint                                                          #
# --------------------------------------------------------------------------- #


def test_healthz_is_public_and_reports_ok(tmp_path: Path) -> None:
    """``GET /healthz`` returns 200 + ``{"status": "ok"}`` without a token."""
    state_dir = tmp_path / "state"
    state_dir.mkdir(mode=0o700)
    os.chmod(state_dir, 0o700)  # umask must not widen the state dir
    audit = fleet_server.AuditLog(state_dir / "audit.log", "server")
    registry = fleet_server.Registry(state_dir, audit)
    server = fleet_server.FleetHTTPServer(
        ("127.0.0.1", 0), fleet_server.FleetHandler, registry=registry,
        broker=fleet_server.CommandBroker(audit), admin_token="health-probe-admin",
        ui_path=_PROJECT_ROOT / "docs" / "ui" / "fleet-ui.html")
    thread = threading.Thread(target=server.serve_forever,
                              kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/healthz"
        with urllib.request.urlopen(url, timeout=5) as response:  # no auth header
            assert response.status == 200
            payload = json.loads(response.read().decode("utf-8"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)

    assert payload == {"status": "ok"}
    assert not thread.is_alive()


# --------------------------------------------------------------------------- #
# 3. Container artifact contract                                              #
# --------------------------------------------------------------------------- #


def test_dockerfile_contract() -> None:
    """The image stays non-root, keeps ``/data`` writable and probes ``/healthz``."""
    dockerfile = _DOCKERFILE.read_text(encoding="utf-8")
    assert re.search(r"^USER\s+(fleet|\d+)\s*$", dockerfile, re.MULTILINE)
    assert "PYTHONUNBUFFERED=1" in dockerfile
    assert "PYTHONDONTWRITEBYTECODE=1" in dockerfile
    assert 'VOLUME ["/data"]' in dockerfile
    assert re.search(r"^EXPOSE\s+7430\s*$", dockerfile, re.MULTILINE)
    assert re.search(r"^HEALTHCHECK\b", dockerfile, re.MULTILINE)
    assert "/healthz" in dockerfile
    assert '"--state-dir", "/data"' in dockerfile
    # TLS terminates inside the container by default: certs come from a mount.
    assert "/certs/tls.crt" in dockerfile and "/certs/tls.key" in dockerfile
    # No dependency install: the server is stdlib-only (PyYAML is client-side).
    assert "pip install" not in dockerfile


def test_compose_contract() -> None:
    """State lives on a volume; the admin token only ever comes from the host env."""
    compose = _COMPOSE.read_text(encoding="utf-8")
    assert "fleet-data:/data" in compose
    assert "./certs:/certs:ro" in compose
    assert "read_only: true" in compose
    assert "/tmp" in compose
    assert re.search(r"\$\{AGENT_META_FLEET_ADMIN_TOKEN:\?", compose)
    assert "amf_" not in compose  # no baked token value of any kind
    token_lines = [line.strip() for line in compose.splitlines()
                   if line.strip().startswith("AGENT_META_FLEET_ADMIN_TOKEN:")]
    assert token_lines, "compose must pass the admin token from the host env"
    for line in token_lines:  # interpolation only, never a literal value
        assert line.startswith("AGENT_META_FLEET_ADMIN_TOKEN: ${AGENT_META_FLEET_ADMIN_TOKEN:")


def test_dockerignore_keeps_the_ui_page() -> None:
    """``docs/`` is excluded except the page the image copies."""
    patterns = _DOCKERIGNORE.read_text(encoding="utf-8").split()
    assert "docs/**" in patterns
    assert "!docs/ui/fleet-ui.html" in patterns
    assert ".git" in patterns and "tests" in patterns


def test_dockerignore_covers_nested_bytecode_and_secrets() -> None:
    """Bytecode and secret patterns must be recursive.

    Docker matches bare patterns only against the context root, so ``__pycache__``
    or ``*.pyc`` would leak ``scripts/lib/__pycache__/*.pyc`` into the image.
    """
    patterns = _DOCKERIGNORE.read_text(encoding="utf-8").split()

    for pattern in ("**/__pycache__", "**/*.pyc", "**/*.pyo", "**/certs",
                    "**/.env", "**/*.env", "**/*.token", ".venv*/"):
        assert pattern in patterns, f"missing recursive ignore pattern {pattern!r}"

    for bare in ("__pycache__", "*.pyc", "*.pyo", "certs", ".env", "*.env",
                 "*.token", "admin.token"):
        assert bare not in patterns, f"bare pattern {bare!r} leaks nested matches"
