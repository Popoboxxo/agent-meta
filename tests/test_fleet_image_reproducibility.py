"""Reproducible fleet image: static guards for the build inputs.

The docker agent verifies the two actual builds separately. These tests pin the
inputs that make that verification meaningful: a digest-pinned base, a fixed
SOURCE_DATE_EPOCH source, a cache-friendly buildx invocation and an ignore file
that cannot leak certs/tokens/pyc artifacts.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_DOCKERFILE = _ROOT / "Dockerfile"
_DOCKERIGNORE = _ROOT / ".dockerignore"
_SCRIPT = _ROOT / "scripts" / "build-fleet-image.sh"
_DOCS = _ROOT / "docs" / "howto" / "fleet-server.md"

_DIGEST = "sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76"


def test_dockerfile_pins_the_base_image_digest():
    text = _DOCKERFILE.read_text(encoding="utf-8")
    from_line = next(line for line in text.splitlines() if line.startswith("FROM "))
    assert "@sha256:" in from_line
    assert _DIGEST in from_line
    assert from_line.startswith("FROM python:3.12-slim@")


def test_dockerfile_declares_source_date_epoch():
    text = _DOCKERFILE.read_text(encoding="utf-8")
    assert "ARG SOURCE_DATE_EPOCH" in text
    assert "ENV SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH}" in text


def test_dockerignore_excludes_build_artifacts_and_secrets():
    entries = {
        line.strip()
        for line in _DOCKERIGNORE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    for required in (
        "**/__pycache__", "**/*.pyc", "**/*.pyo", ".git",
        "**/certs", "**/*.env", "**/*.token",
    ):
        assert required in entries, required


def test_build_script_uses_commit_date_and_buildx_iidfile():
    text = _SCRIPT.read_text(encoding="utf-8")
    assert "git log -1 --format=%ct" in text
    assert "buildx build" in text
    assert "--iidfile" in text
    assert "--build-arg SOURCE_DATE_EPOCH" in text
    # Two-build verification: both IDs are captured and compared.
    assert text.count("--iidfile") >= 2
    assert "image IDs differ" in text
    assert "--verify-reproducible" in text


def test_build_script_uses_docker_tar_output_not_load_flag():
    text = _SCRIPT.read_text(encoding="utf-8")
    assert "rewrite-timestamp=true" in text
    assert "type=docker,dest=" in text
    assert "unpack=false" in text
    assert "--provenance=false" in text
    assert "--platform linux/amd64" in text
    assert "docker load -i" in text
    # BuildKit cannot combine --load with rewrite-timestamp; the build must not
    # use the --load flag (the separate `docker load` is the intended path).
    assert "buildx build --load" not in text
    assert "--no-cache" in text  # verify mode builds twice without cache


def test_build_script_is_posix_shell_valid():
    result = subprocess.run(
        ["bash", "-n", str(_SCRIPT)], capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert _SCRIPT.read_text(encoding="utf-8").startswith("#!/usr/bin/env bash")
    assert "set -euo pipefail" in _SCRIPT.read_text(encoding="utf-8")


def test_docs_document_the_reproducible_workflow():
    text = _DOCS.read_text(encoding="utf-8")
    for fragment in (
        "buildx", "--iidfile", "SOURCE_DATE_EPOCH", "--verify-reproducible",
        "rewrite-timestamp", "--provenance=false", "docker load -i",
    ):
        assert fragment in text, fragment


def test_dockerfile_keeps_runtime_security_and_pyc_settings():
    text = _DOCKERFILE.read_text(encoding="utf-8")
    assert "PYTHONDONTWRITEBYTECODE=1" in text
    assert "USER fleet" in text
    # /data remains the single writable, non-group/other-accessible path.
    assert "install -d -m 0700 -o 10001 -g 10001 /data" in text
    assert 'VOLUME ["/data"]' in text
    assert "HEALTHCHECK" in text
    assert "--no-create-home" in text
