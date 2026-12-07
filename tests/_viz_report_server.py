"""Subprocess harness for ``scripts/viz-report.py`` in tests (#1479).

``viz-report.py`` exposes no WSGI app factory: ``serve_web`` builds the app in
its own body and blocks in ``serve_forever``. A real loopback socket is
therefore the cheapest faithful way to exercise its handlers — the same
pattern the suite already uses for the admin server
(``tests/test_viz_subserver_live.py``).
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
VIZ_REPORT = REPO_ROOT / "scripts" / "viz-report.py"
VIZ_SOURCE = Path(".meta-viz") / "viz-source.json"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def http_json(url: str, timeout: float = 10) -> tuple[int, dict]:
    """GET ``url`` and return ``(status, parsed JSON)``."""
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def http_text(url: str, timeout: float = 10) -> tuple[int, str]:
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.status, response.read().decode("utf-8")


def wait_http(url: str, timeout: float = 20) -> None:
    """Block until ``url`` answers 200 or fail loudly after ``timeout``."""
    deadline = time.time() + timeout
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except OSError as exc:  # not up yet (connection refused / reset)
            last_error = exc
        time.sleep(0.1)
    raise AssertionError(f"viz-report server did not answer {url}: {last_error}")


@contextmanager
def viz_report_server(project_root: Path):
    """Run ``viz-report.py --serve`` for ``project_root``; yields the base URL."""
    port = free_port()
    proc = subprocess.Popen(
        [
            sys.executable,
            str(VIZ_REPORT),
            "--serve",
            "--port",
            str(port),
            "--project-root",
            str(project_root),
            "--timeout",
            "0",  # no inactivity watcher; the fixture owns the lifecycle
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        wait_http(f"{base}/api/state")
        yield base
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)


def write_source_artefact(
    project_root: Path,
    *,
    configured: str = "hook",
    effective: str = "hook",
    degraded: bool = False,
    reason: str | None = None,
    schema_version: int = 1,
) -> Path:
    """Write ``<project_root>/.meta-viz/viz-source.json`` (the sync artefact)."""
    target = project_root / VIZ_SOURCE
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": schema_version,
        "configured": configured,
        "effective": effective,
        "degraded": degraded,
        "reason": reason,
    }
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return target


def link_repo_docs(project_root: Path) -> None:
    """Serve the real ``docs/ui/live-dashboard.html`` from a temp project root."""
    link = project_root / "docs"
    if not link.exists():
        link.symlink_to(REPO_ROOT / "docs")
