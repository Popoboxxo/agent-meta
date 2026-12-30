"""Regression: release-gates docs clarify the two gate families (#1763).

Pins that docs/schema/preset comments state: DoD flags and release gates are
separate families, top-level `release-gates:` overrides per gate key (not a
block replacement) and is independent of `dod:`/`dod-preset`, there are four
built-in gates (incl. `scenario-suite`) plus the platform gate fallback, and
the documented rapid-prototyping example matches the resolver.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
RELEASE_GATES_DOC = REPO_ROOT / "docs" / "RELEASE_GATES.md"
OVERVIEW_DOC = REPO_ROOT / "docs" / "CODEBASE_OVERVIEW.md"
SCHEMA = REPO_ROOT / "config" / "project-config.schema.json"
PRESETS = REPO_ROOT / "config" / "dod-presets.yaml"

BUILTINS = (
    "artifact-freshness",
    "docker-image-scan",
    "action-pin-validation",
    "scenario-suite",
)
PLATFORM_GATE = "release-migration-test-gate"


def _norm(text: str) -> str:
    return " ".join(text.split()).lower()


def test_release_gates_doc_names_two_families_and_four_builtins():
    text = RELEASE_GATES_DOC.read_text(encoding="utf-8")
    n = _norm(text)
    assert "zwei unabhängige gate-familien" in n
    assert "dod-kriterien" in n
    assert "kein block-ersatz" in n
    assert "pro gate-key" in n
    assert "pre_release_gate_enabled" in n
    for gate in BUILTINS:
        assert gate in text, gate
    assert PLATFORM_GATE in text
    assert "vier eingebauten" in n
    assert "drei eingebauten" not in n


def test_release_gates_doc_example_matches_resolver():
    text = RELEASE_GATES_DOC.read_text(encoding="utf-8")
    n = _norm(text)
    assert "beispiel 0: `dod-preset: rapid-prototyping`" in n
    assert "dod-preset: rapid-prototyping" in text
    assert "dod-flags" in n

    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from lib.dod import resolve_dod, resolve_release_gates

    config = {
        "dod-preset": "rapid-prototyping",
        "release-gates": {
            "artifact-freshness": {"enabled": True},
            "docker-image-scan": {"enabled": True},
            "action-pin-validation": {"enabled": True},
        },
    }
    gates = resolve_release_gates(config, REPO_ROOT)
    assert gates == {
        "artifact-freshness": True,
        "docker-image-scan": True,
        "action-pin-validation": True,
        "scenario-suite": False,
    }
    dod = resolve_dod(config, REPO_ROOT)
    assert "release-gates" not in dod
    assert dod["tests-required"] is False
    assert dod["req-traceability"] is False


def test_schema_descriptions_and_preset_header():
    props = json.loads(SCHEMA.read_text(encoding="utf-8"))["properties"]

    rg_desc = _norm(props["release-gates"]["description"])
    assert "four built-ins" in rg_desc
    for gate in BUILTINS:
        assert gate in rg_desc, gate
    assert "per gate key" in rg_desc
    assert "independent of 'dod'" in rg_desc
    assert "unlisted keys fall through" in rg_desc

    enabled_desc = _norm(
        props["release-gates"]["additionalProperties"]["oneOf"][1]["properties"][
            "enabled"
        ]["description"]
    )
    assert "for this key only" in enabled_desc
    assert "independent" in enabled_desc

    preset_desc = props["dod-preset"]["description"]
    assert "config/dod-presets.yaml" in preset_desc
    assert "dod-presets.config.json" not in preset_desc

    header = PRESETS.read_text(encoding="utf-8").split("\npresets:", 1)[0]
    h = _norm(header)
    assert "per-key merge" in h
    assert "not a block replacement" in h
    assert "flat 'dod:'" in h


def test_codebase_overview_lists_four_builtins_and_families():
    text = OVERVIEW_DOC.read_text(encoding="utf-8")
    n = _norm(text)
    assert "die vier eingebauten gates" in n
    assert "scenario-suite.sh" in text
    assert PLATFORM_GATE in text
    assert "zwei unabhängige gate-familien" in n
    assert "327 zeilen" not in n
