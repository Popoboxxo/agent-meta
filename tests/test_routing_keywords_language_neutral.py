"""IC-29 keyword guard (Phase 0 ratchet): routing keywords are language-neutral.

No keyword may contain umlauts (a, o, u with diaeresis, sharp s) or a word from a small German stoplist, unless
it is listed in ``config/routing-language.yaml: keyword_allow`` with a reason.
The allowlist may only shrink (ratchet): stale entries and growth beyond the
Phase-0 baseline fail.

"Migrationsschuld" (migration debt) is a deliberate, accepted reason for an
allowlist entry. PHASE0_ALLOW_MAX must be lowered together with every
shrinkage of ``keyword_allow`` so the ratchet stays tight.
"""
import re
import sys
from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

from scripts.lib.routing_source import load_routed_roles  # noqa: E402

PHASE0_ALLOW_MAX = 16 # exact current count; may only decrease (AC-68)
_UMLAUT_RE = re.compile("[äöüßÄÖÜ]")
_STOPLIST = frozenset({
    "und", "oder", "der", "die", "das", "mit", "für", "fuer", "nicht", "bitte",
    "ein", "eine", "einen", "zum", "zur", "von", "dem", "den", "des", "auf", "aus",
    "bei", "nach", "wie", "ist", "wird",
})


def _config() -> dict:
    return yaml.safe_load((_ROOT / "config" / "routing-language.yaml").read_text(encoding="utf-8"))


def find_german_keywords(keywords_by_role: dict, allow: set) -> list:
    """Return ``(role, keyword)`` pairs that are German and not allowlisted."""
    hits = []
    for role, keywords in sorted(keywords_by_role.items()):
        for kw in keywords or []:
            words = set(re.findall(r"[^\W\d_]+", str(kw).casefold()))
            german = _UMLAUT_RE.search(str(kw)) or words & _STOPLIST
            if german and str(kw) not in allow:
                hits.append((role, str(kw)))
    return hits


def _real_keywords() -> dict:
    roles = load_routed_roles(_ROOT)
    return {n: (i.get("routing") or {}).get("triggers") or [] for n, i in roles.items()}


def test_umlaut_keyword_without_allowlist_is_red():
    assert find_german_keywords({"r": ["Prüfen"]}, set()) == [("r", "Prüfen")]
    assert find_german_keywords({"r": ["Prüfen"]}, {"Prüfen"}) == []


def test_stoplist_word_without_allowlist_is_red():
    assert find_german_keywords({"r": ["Tests und Docs"]}, set()) == [("r", "Tests und Docs")]
    assert find_german_keywords({"r": ["Tests and Docs"]}, set()) == []


def test_real_keywords_are_language_neutral_or_allowlisted():
    allow = {e["keyword"] for e in _config()["keyword_allow"]}
    assert find_german_keywords(_real_keywords(), allow) == []


def test_allowlist_entries_have_reason_and_are_not_stale():
    entries = _config()["keyword_allow"]
    present = {str(k) for kws in _real_keywords().values() for k in kws}
    for e in entries:
        assert str(e.get("reason", "")).strip(), e
        assert e["keyword"] in present, f"stale allowlist entry: {e['keyword']}"
    assert len({e["keyword"] for e in entries}) == len(entries)


def test_allowlist_only_shrinks():
    # Equality: the bound must be lowered together with every shrinkage.
    assert len(_config()["keyword_allow"]) == PHASE0_ALLOW_MAX

# --- #1442: sharpened ambiguous keywords have exactly one owner -------------

_APPROVED_OWNERS = {
    "a11y": "accessibility-specialist",
    "accessibility": "accessibility-specialist",
    "architekturentscheidung": "senior-developer",
    "design": "ui-ux-designer",
    "refactoring": "refactoring-specialist",
}


def test_ambiguous_tokens_have_exactly_one_active_owner():
    """AC-1442.3: each shared token has exactly one keyword owner."""
    keywords = _real_keywords()
    for token, owner in _APPROVED_OWNERS.items():
        owners = {
            role for role, values in keywords.items()
            if any(str(value).casefold() == token for value in values)
        }
        assert owners == {owner}, f"{token}: expected only {owner}, got {sorted(owners)}"


def test_sharpened_roles_keep_their_approved_triggers():
    """AC-1442.5: the three changed roles keep their final trigger lists.

    ``accessibility-specialist`` and ``refactoring-specialist`` are the
    unchanged owners and keep their full sets.
    """
    keywords = {
        role: {str(value).casefold() for value in values}
        for role, values in _real_keywords().items()
    }
    approved = {
        "e2e-tester": {"e2e", "end-to-end", "browser-test", "visuelle regression",
                       "browser accessibility", "browser a11y check"},
        "ideation": {"idee", "konzept", "product vision", "product idea"},
        "developer": {"bugfix", "implementierung", "code schreiben", "small refactor"},
    }
    for role, expected in approved.items():
        assert expected <= keywords[role], (
            f"{role}: missing {sorted(expected - keywords[role])}")
    assert keywords["accessibility-specialist"] == {
        "accessibility", "a11y", "wcag", "aria", "screen reader",
        "keyboard navigation", "color contrast", "focus management"}
    assert keywords["refactoring-specialist"] == {
        "refactoring", "strangler fig", "legacy modernization", "code smell",
        "systematic transformation", "framework upgrade"}



def test_fragment_triggers_are_language_neutral_or_allowlisted():
    from scripts.lib.role_config import load_roles_config
    from scripts.lib.routing_fragments import collect_sources

    found = collect_sources(
        _ROOT, _ROOT / ".tmp" / "no-project", {},
        framework_roles=load_roles_config(_ROOT)["roles"], everything=True)
    assert found.errors == ()
    triggers = {source.name: source.entry.get("triggers") or []
                for source in found.sources}
    allow = {e["keyword"] for e in _config()["keyword_allow"]}
    assert find_german_keywords(triggers, allow) == []
