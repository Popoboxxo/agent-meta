"""Unit tests for ``lib.shared_skills`` (IC-1..IC-3, IC-9, T10, #1427).

The module under test is the path-equality predicate that decides whether two
providers write the same ``skills_dir``. It is deliberately provider-neutral:
every test either uses synthetic names (``Alpha``/``Beta``) or derives the
expectation from the registry itself.

The load-bearing distinctions this file pins:

* R4 -- the effective provider set is ``resolve_providers`` (the project's
  ``ai-providers`` list), never ``is_provider_active`` alone: a merely
  *defined* provider must not count as a writer.
* T10 -- ``resolve_skills_targets`` must resolve every entry itself. A
  partially migrated registry (``apply_discovery_migration`` mutates only the
  current provider's entry, ``sync_pipeline.py:861-862``) must yield the same
  targets as a fully resolved one, in either provider order.
* IC-9 -- ``_effective_entry_for_render`` is the single resolution seam and is
  idempotent.

Run: python3 -m pytest tests/test_shared_skills_targets.py -q \
        --basetemp=/tmp/opencode/pytest-1427-t1
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_TESTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TESTS_DIR.parent
for _path in (str(_TESTS_DIR), str(_REPO_ROOT / "scripts")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from lib import shared_skills  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402
from lib.sync_pipeline import resolve_discovery_paths  # noqa: E402

_SHARED = ".agents/skills"


def _project_config() -> dict:
    """The pair from the issue: Codex always writes ``.agents/skills``; Gemini
    only does so on its ``antigravity`` surface profile."""
    return {
        "ai-providers": ["Codex", "Gemini"],
        "provider-options": {"Gemini": {"surface-profile": "antigravity"}},
    }


def _registry(config: dict | None = None) -> dict:
    return load_providers_config(_REPO_ROOT, config or _project_config())


# --------------------------------------------------------------------------
# IC-2: shared_skills_dirs
# --------------------------------------------------------------------------

def test_shared_skills_dirs_returns_only_two_plus_claimants():
    targets = {
        "Alpha": _SHARED,
        "Beta": _SHARED,
        "Gamma": ".gamma/skills",
    }
    assert shared_skills.shared_skills_dirs(targets) == {_SHARED: ["Alpha", "Beta"]}


def test_disjoint_skills_dirs_are_not_shared():
    targets = {"Alpha": ".alpha/skills", "Beta": ".beta/skills"}
    assert shared_skills.shared_skills_dirs(targets) == {}
    assert shared_skills.skills_dir_is_shared(targets, "Alpha") is False


def test_provider_claiming_one_path_twice_counts_once():
    """A provider listed twice must not be its own co-claimant.

    ``targets`` is keyed by provider, so the duplicate can only enter through
    the provider list itself (``ai-providers: [Alpha, Alpha]``). The claimant
    set per path is a set, and the returned list is sorted.
    """
    provider_config = {"Alpha": {"skills_dir": _SHARED}, "Beta": {"skills_dir": _SHARED}}
    config = {"ai-providers": ["Alpha", "Alpha", "Beta"]}
    targets = shared_skills.resolve_skills_targets(config, provider_config, _REPO_ROOT)
    assert targets == {"Alpha": _SHARED, "Beta": _SHARED}
    assert shared_skills.shared_skills_dirs(targets) == {_SHARED: ["Alpha", "Beta"]}

    # One provider alone never counts as a shared claim, no matter how often
    # it appears.
    solo = shared_skills.resolve_skills_targets(
        {"ai-providers": ["Alpha", "Alpha"]}, provider_config, _REPO_ROOT
    )
    assert shared_skills.shared_skills_dirs(solo) == {}
    assert shared_skills.skills_dir_is_shared(solo, "Alpha") is False


# --------------------------------------------------------------------------
# IC-3: skills_dir_is_shared
# --------------------------------------------------------------------------

def test_single_provider_is_not_shared():
    config = {"ai-providers": ["Codex"]}
    targets = shared_skills.resolve_skills_targets(config, _registry(config), _REPO_ROOT)
    assert targets  # the provider resolved to some dir
    assert shared_skills.skills_dir_is_shared(targets, "Codex") is False
    assert shared_skills.shared_skills_dirs(targets) == {}


def test_unknown_provider_is_not_shared():
    targets = {"Alpha": _SHARED, "Beta": _SHARED}
    assert shared_skills.skills_dir_is_shared(targets, "NoSuchProvider") is False
    assert shared_skills.skills_dir_is_shared(targets, "") is False
    assert shared_skills.skills_dir_is_shared({}, "Alpha") is False


# --------------------------------------------------------------------------
# IC-1: resolve_skills_targets -- effective provider set (R4)
# --------------------------------------------------------------------------

def test_provider_defined_but_not_configured_is_not_a_writer():
    """R4: a provider present in the registry but absent from ``ai-providers``
    must not be part of the target map.

    This is the ``resolve_providers`` vs ``is_provider_active`` distinction:
    the registry fully resolves Gemini to the shared path, but a Codex-only
    project never writes through it, so there is nothing shared.
    """
    registry = _registry()
    assert registry["Gemini"]["skills_dir"] == ".gemini/skills"  # without profile

    config = {"ai-providers": ["Codex"]}
    targets = shared_skills.resolve_skills_targets(config, registry, _REPO_ROOT)
    assert set(targets) == {"Codex"}, targets
    assert shared_skills.shared_skills_dirs(targets) == {}


def test_deactivated_provider_is_not_a_writer():
    config = {
        "ai-providers": ["Codex", "Gemini"],
        "provider-options": {"Gemini": {"surface-profile": "antigravity"}},
        "provider-deactivation": {"enabled": True, "mode": "selective",
                                  "providers": ["Gemini"]},
    }
    targets = shared_skills.resolve_skills_targets(config, _registry(config), _REPO_ROOT)
    assert set(targets) == {"Codex"}, targets


# --------------------------------------------------------------------------
# T10: order independence on a partially migrated registry
# --------------------------------------------------------------------------

def test_partially_migrated_registry_is_order_independent():
    """T10: one entry resolved, one raw -- in both orders.

    ``apply_discovery_migration`` writes the resolved entry back for the
    *current* provider only, so the caller's map is a function of loop
    position. ``resolve_skills_targets`` must therefore resolve every entry
    itself and never trust the migrated key.
    """
    raw = _registry()
    resolved_gemini = resolve_discovery_paths(raw["Gemini"])
    resolved_codex = resolve_discovery_paths(raw["Codex"])
    assert resolved_gemini["skills_dir"] == _SHARED

    fully_resolved = {
        "Codex": resolved_codex,
        "Gemini": resolved_gemini,
    }
    partially_migrated = {
        "Codex": resolved_codex,
        "Gemini": dict(raw["Gemini"]),  # profile applied, discovery not
    }
    reversed_partial = dict(reversed(list(partially_migrated.items())))
    reversed_resolved = dict(reversed(list(fully_resolved.items())))

    config = _project_config()
    expected = shared_skills.resolve_skills_targets(config, fully_resolved, _REPO_ROOT)

    for variant in (partially_migrated, reversed_partial, reversed_resolved):
        assert shared_skills.resolve_skills_targets(config, variant, _REPO_ROOT) == expected

    assert expected == {"Codex": _SHARED, "Gemini": _SHARED}

    # The body-determining input is the effective entry; byte comparison of
    # the rendered bodies belongs to the renderer test (T3/T4) because no
    # renderer exists yet at T1.
    for provider in ("Codex", "Gemini"):
        assert (
            shared_skills._effective_entry_for_render(partially_migrated[provider])
            == shared_skills._effective_entry_for_render(fully_resolved[provider])
        )


# --------------------------------------------------------------------------
# Live registry: the pair from #1427
# --------------------------------------------------------------------------

def test_repo_registry_shares_agents_skills_under_antigravity():
    config = _project_config()
    targets = shared_skills.resolve_skills_targets(config, _registry(config), _REPO_ROOT)
    assert shared_skills.shared_skills_dirs(targets) == {_SHARED: ["Codex", "Gemini"]}
    assert shared_skills.skills_dir_is_shared(targets, "Codex") is True
    assert shared_skills.skills_dir_is_shared(targets, "Gemini") is True


def test_repo_registry_does_not_share_without_antigravity():
    config = {"ai-providers": ["Codex", "Gemini"]}
    targets = shared_skills.resolve_skills_targets(config, _registry(config), _REPO_ROOT)
    assert targets["Gemini"] == ".gemini/skills"
    assert shared_skills.shared_skills_dirs(targets) == {}


# --------------------------------------------------------------------------
# IC-9: _effective_entry_for_render
# --------------------------------------------------------------------------

def test_effective_entry_for_render_is_idempotent():
    entry = _registry()["Gemini"]
    once = shared_skills._effective_entry_for_render(entry)
    twice = shared_skills._effective_entry_for_render(once)
    assert once == twice
    assert once["skills_dir"] == _SHARED
    # The input mapping is never mutated.
    assert entry["skills_dir"] == ".gemini/skills"


def test_effective_entry_for_render_returns_non_mapping_unchanged():
    assert shared_skills._effective_entry_for_render(None) is None
    assert shared_skills._effective_entry_for_render("not-a-mapping") == "not-a-mapping"


def test_effective_entry_for_render_ignores_disabled_discovery():
    entry = _registry()["Codex"]
    assert shared_skills._effective_entry_for_render(entry)["skills_dir"] == _SHARED


# --------------------------------------------------------------------------
# Rule 6: malformed input never raises
# --------------------------------------------------------------------------

@pytest.mark.parametrize(
    "config, provider_config",
    [
        (None, None),
        ([], []),
        ({"ai-providers": ["Alpha"]}, {"Alpha": "not-a-mapping"}),
        ({"ai-providers": ["Alpha"]}, {"Alpha": {"skills_dir": ""}}),
        ({"ai-providers": ["Alpha"]}, {"Alpha": {"skills_dir": None}}),
        ({"ai-providers": ["Alpha"]}, {"Alpha": {"skills_dir": 42}}),
        ({"ai-providers": ["Unknown"]}, {"Alpha": {}}),
        ({"provider-deactivation": "nonsense", "ai-providers": ["Alpha"]},
         {"Alpha": {}}),
        (None, {"Alpha": {"skills_dir": _SHARED}}),
    ],
)
def test_malformed_input_never_raises(config, provider_config):
    assert shared_skills.resolve_skills_targets(config, provider_config, _REPO_ROOT) == {}


def test_malformed_targets_never_raise():
    assert shared_skills.shared_skills_dirs(None) == {}
    assert shared_skills.shared_skills_dirs([]) == {}
    assert shared_skills.shared_skills_dirs({"Alpha": None}) == {}
    assert shared_skills.skills_dir_is_shared(None, "Alpha") is False
    assert shared_skills.skills_dir_is_shared({"Alpha": None}, "Alpha") is False


# --------------------------------------------------------------------------
# Provider neutrality (AC-1427-5)
# --------------------------------------------------------------------------

def test_module_contains_no_provider_literal():
    source = (_REPO_ROOT / "scripts" / "lib" / "shared_skills.py").read_text(
        encoding="utf-8"
    )
    for literal in ("Claude", "Gemini", "Codex", "Opencode", "Continue",
                    "Copilot", "Mammouth", "ZCode", "Kimi"):
        assert literal not in source, f"provider literal {literal!r} in module"
