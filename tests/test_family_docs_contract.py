"""#877: docs contract for the family content channel (IC-9/IC-10/AC-24).

Pins the trust-boundary documentation and its negative scope guards:

* ADR 0012 exists with the MADR-minimal sections and the binding decision
  terms (no layer, pin-bump PR, trust at the member, alternatives),
* the family canon guide covers layout, declaration, pin bump, provenance,
  drift/validation checks, rollback and the absence of an ``approved``
  central gate,
* the layer priority line in ``01-layer-model.md`` stays unchanged and no
  ``agents/**`` family role or new layer folder appears,
* the guide never promises family roles, hooks or commands.

Run: python3 -m pytest tests/test_family_docs_contract.py -q \
    --basetemp=/var/tmp/agent-meta-pytest
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
ADR = REPO_ROOT / "docs" / "adr" / "0012-family-content-channel.md"
GUIDE = REPO_ROOT / "docs" / "guides" / "features" / "family-canon.md"
LAYER_MODEL = REPO_ROOT / "docs" / "architecture" / "01-layer-model.md"
AGENTS_DIR = REPO_ROOT / "agents"

#: AC-22 / S6-T2: the override priority line stays verbatim on line 32.
PRIORITY_LINE = (
    "- Die Override-Priorität `0-external < 1-generic < 2-platform < 3-project`"
)
PRIORITY_LINE_NUMBER = 32

_ADR_SECTIONS = [
    "## Kontext",
    "## Entscheidung",
    "## Konsequenzen",
    "## Alternativen",
]


def _text(path: Path) -> str:
    assert path.is_file(), f"missing documentation file: {path}"
    return path.read_text(encoding="utf-8")


def test_adr_exists_with_madr_sections() -> None:
    text = _text(ADR)
    for section in _ADR_SECTIONS:
        assert section in text, f"ADR 0012 missing section {section!r}"


def test_adr_metadata_and_references() -> None:
    text = _text(ADR)
    head = "\n".join(text.splitlines()[:20])
    assert "0012" in head
    assert re.search(r"Status:\s*Accepted", head), "ADR must be Accepted"
    assert "2026-12-17" in head
    assert "#877" in text
    assert "SPEC-family-layer-877" in text
    assert "docs/concepts/2026-12-14-domain-clusters-and-family-layer-877-concept.md" in text


def test_adr_decision_terms() -> None:
    text = _text(ADR)
    lowered = text.lower()
    # F1/F3/F7 context: no layer, family is a source, pinned checkout + provenance.
    assert "keine layer" in lowered
    assert "quelle" in lowered
    assert "f1" in lowered and "f3" in lowered and "f7" in lowered
    assert "pinned checkout" in lowered or "gepinnter checkout" in lowered
    assert "provenance" in lowered
    # Consequences: pin-bump PR without auto-merge, trust at member/owner, R12.
    assert "pin-bump" in lowered
    assert "Pin-Bump-PR" in text
    assert "kein Auto-Merge" in text
    assert "trust" in lowered
    assert "mitglied" in lowered
    assert "r12" in lowered
    assert "supply-chain" in lowered or "supply chain" in lowered


def test_adr_alternatives() -> None:
    text = _text(ADR)
    lowered = text.lower()
    assert "2.5" in text and "3.5" in text
    assert "external-skills" in lowered or "external skills" in lowered
    assert "registry" in lowered
    assert "projectrule" in lowered or "3-project" in lowered


def test_guide_exists_and_lists_canon_layout_and_config() -> None:
    text = _text(GUIDE)
    for term in (
        "family:",
        "rules/",
        "snippets/",
        "contracts/",
        "family.yaml",
        "family-source",
        "pinned_commit",
        "git submodule update --init",
        "--check",
        "--validate",
    ):
        assert term in text, f"guide missing {term!r}"
    assert "family@canon@commit" in text, "guide must show provenance format"


def test_guide_covers_pin_bump_rollback_and_trust_boundary() -> None:
    text = _text(GUIDE)
    lowered = text.lower()
    assert "pin-bump" in lowered
    assert "rollback" in lowered
    assert "provenance" in lowered
    assert "trust" in lowered
    # Explicit: no approved central gate exists.
    assert re.search(r"kein[es]?\s+`approved`-Zentral", text), (
        "guide must state that no approved central gate exists"
    )
    # Technical gates from IC-9.
    for gate in (
        "containment",
        "pin-mismatch",
        "allowlist",
        "provenance",
        "roster",
    ):
        assert gate in lowered, f"guide missing technical gate {gate!r}"


def test_guide_promises_no_family_roles_hooks_commands() -> None:
    text = _text(GUIDE)
    lowered = text.lower()
    assert re.search(r"keine\s+familien-rollen", lowered), (
        "guide must explicitly exclude family roles"
    )
    assert re.search(r"keine\s+`?hooks`?", lowered), (
        "guide must explicitly exclude family hooks"
    )
    assert re.search(r"keine\s+`?commands`?", lowered), (
        "guide must explicitly exclude family commands"
    )
    forbidden_promises = [
        r"Familien-Rollen\s+werden\s+(?:generiert|gerendert|erzeugt)",
        r"generiert\s+Familien-Rollen",
        r"rendert\s+Familien-Rollen",
        r"`hooks/`\s+werden\s+",
        r"`commands/`\s+werden\s+",
    ]
    for pattern in forbidden_promises:
        assert not re.search(pattern, text), (
            f"guide promises family rendering: {pattern!r}"
        )


def test_layer_priority_line_unchanged() -> None:
    lines = _text(LAYER_MODEL).splitlines()
    assert len(lines) >= PRIORITY_LINE_NUMBER
    assert lines[PRIORITY_LINE_NUMBER - 1] == PRIORITY_LINE, (
        "layer priority line drifted from docs/architecture/01-layer-model.md:32"
    )


def test_no_family_layer_folder_or_role_rendering_under_agents() -> None:
    assert AGENTS_DIR.is_dir()
    layer_dirs = sorted(p.name for p in AGENTS_DIR.iterdir() if p.is_dir())
    assert layer_dirs == ["0-external", "1-generic", "2-platform"]
    family_paths = [
        p.relative_to(REPO_ROOT).as_posix()
        for p in AGENTS_DIR.rglob("*")
        if "family" in p.name.lower()
    ]
    assert family_paths == [], (
        f"no family role rendering allowed under agents/: {family_paths}"
    )


@pytest.mark.parametrize("path", [ADR, GUIDE])
def test_no_family_layer_folder_promised_in_docs(path: Path) -> None:
    text = _text(path)
    for folder in ("agents/2.5-subplatform", "agents/3.5-family"):
        assert folder not in text, f"{path} must not reference layer folder {folder}"
