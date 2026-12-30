"""Outdated guides that the agent-meta-manager consults must carry a banner (#1690).

The audit for #1690 found the manager answering from stale documents without a
warning. Every guide that is kept for history but no longer matches the code
must say so in its header and point to the current authority.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Each entry: file, substring that must appear in the banner, current authority
# the banner has to name.
OUTDATED = {
    "docs/guides/setup/upgrade-guide.md": ("veraltet", "agent-meta-manager"),
    "docs/guides/features/provider-abstraction-layer.md": (
        "veraltet",
        "config/ai-providers.yaml",
    ),
    "docs/superpowers/specs/2026-07-24-knowledge-engine-phase-c-design.md": (
        "historisch",
        "config/project-config.schema.json",
    ),
}


def _header(path: Path) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    return "\n".join(lines[:12]).lower()


def test_outdated_guides_carry_a_banner_pointing_to_current_authority():
    missing = []
    for rel, (marker, authority) in OUTDATED.items():
        header = _header(ROOT / rel)
        if marker not in header or authority.lower() not in header:
            missing.append(rel)
    assert not missing, f"outdated guides without banner/authority: {missing}"
