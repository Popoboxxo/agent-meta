"""Contract for the fleet image publish job in the release workflow."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parent.parent / ".github/workflows/release-gate.yml"


def test_publish_job_is_gated_pinned_and_attested() -> None:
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
