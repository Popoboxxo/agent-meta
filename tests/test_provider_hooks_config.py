"""Regression test: every provider with has_hooks/has_settings true must have
its own hooks_dir/settings_file, not silently fall back to Claude's paths.

Run: python -m pytest tests/test_provider_hooks_config.py -v
"""

import copy
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))
_PROVIDERS_CONFIG = _REPO_ROOT / "config" / "ai-providers.yaml"


def _load_providers() -> dict:
    with _PROVIDERS_CONFIG.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def test_mammouth_declares_no_unverified_hooks_dir_and_has_own_settings_file():
    """S-M1 (#1417, 2026-12-01): no file-based Mammouth hook surface is evidenced,
    so has_hooks is false and no hooks_dir is reserved. The settings file must
    still not collide with Claude's.
    """
    providers = _load_providers()["providers"]
    mammouth = providers["Mammouth"]
    claude = providers["Claude"]
    assert mammouth.get("has_hooks") is False
    assert "hooks_dir" not in mammouth
    assert mammouth.get("settings_file") == "mammouth.json"
    assert mammouth["settings_file"] != claude["settings_file"]


def test_codex_has_hooks_true_with_reserved_own_hooks_dir():
    """Codex declares has_hooks:true with its own hooks_dir as a PATH RESERVATION
    only (no hook_protocol yet — see config/ai-providers.yaml). The dir must
    differ from Claude's default .claude/hooks so a future hook mirror cannot
    silently collide with Claude's hook scripts.
    """
    providers = _load_providers()["providers"]
    codex = providers["Codex"]
    assert codex.get("has_hooks") is True
    assert codex.get("hooks_dir") == ".codex/hooks"
    assert codex["hooks_dir"] != providers["Claude"].get("hooks_dir", ".claude/hooks")
    # Deliberately no hook_protocol: sync must NOT mirror hook scripts until the
    # contract deviations are handled (config comment, issue #630 pattern).
    assert codex.get("hook_protocol") is None


def test_gemini_antigravity_hooks_supported():
    """Gemini default (gemini-cli) hook wiring is consistent and supported, and the
    antigravity surface profile carries the verified Antigravity hooks.json
    contract (issue #1676, #674 Phase 3.1).

    Base/default: gemini-cli product + gemini-cli-settings-json protocol writing
    to .gemini/settings.json (hooks_dir .gemini/hooks, no dedicated hooks file).
    Antigravity profile: antigravity product + antigravity-hooks-json protocol
    writing .agents/hooks.json / .agents/hooks.
    """
    import sys

    sys.path.insert(0, str(_REPO_ROOT / "scripts"))
    from lib.providers import SUPPORTED_HOOK_PROTOCOLS, provider_hooks_supported  # noqa: E402

    providers = _load_providers()["providers"]
    gemini = providers["Gemini"]
    assert gemini.get("has_hooks") is True
    assert "hooks" in gemini.get("capabilities", [])
    # Default (gemini-cli) wiring is consistent.
    assert gemini.get("hook_product") == "gemini-cli"
    assert gemini.get("hook_protocol") == "gemini-cli-settings-json"
    assert gemini.get("hooks_dir") == ".gemini/hooks"
    assert gemini.get("hooks_config_file") is None
    assert gemini.get("hook_protocol") in SUPPORTED_HOOK_PROTOCOLS
    assert provider_hooks_supported(gemini) is True
    # Registration artifacts on the Antigravity surface (verified Antigravity
    # workspace locations): hooks.json at the documented .agents/ customization
    # dir, mirrored scripts beside it.
    antigravity = _resolved_entry("Gemini", gemini, "antigravity")
    assert antigravity.get("hook_product") == "antigravity"
    assert antigravity.get("hook_protocol") == "antigravity-hooks-json"
    assert antigravity.get("hooks_dir") == ".agents/hooks"
    assert antigravity.get("hooks_config_file") == ".agents/hooks.json"
    assert provider_hooks_supported(antigravity) is True


def test_gemini_cli_profile_targets_settings_json_with_supported_protocol():
    """#1430 PR C: the `gemini-cli` profile targets .gemini/settings.json.

    The profile sets the settings.json protocol (writer + whitelist exist since
    Task 5), the CLI hooks dir, unsets hooks_config_file and pins the event map
    and the $GEMINI_PROJECT_DIR command anchor. provider_hooks_supported() must
    stay true -- a protocol outside SUPPORTED_HOOK_PROTOCOLS would silently stop
    deploying hooks (sequence trap, spec §7A)."""
    from lib.providers import provider_hooks_supported

    providers = _load_providers()["providers"]
    gemini = providers["Gemini"]
    profile = gemini["surface-profiles"]["gemini-cli"]
    assert profile.get("hook_protocol") == "gemini-cli-settings-json"
    assert profile.get("hooks_dir") == ".gemini/hooks"
    assert "hooks_config_file" in profile and profile["hooks_config_file"] is None
    assert profile.get("hook-command-anchor") == "${GEMINI_PROJECT_DIR}"
    assert profile.get("hook_event_map") == {
        "PreToolUse": "BeforeTool",
        "PostToolUse": "AfterTool",
        "Stop": "AfterAgent",
    }
    cli = _resolved_entry("Gemini", gemini, "gemini-cli")
    assert cli.get("hook_product") == "gemini-cli"
    assert cli.get("hook_protocol") == "gemini-cli-settings-json"
    assert cli.get("hooks_dir") == ".gemini/hooks"
    assert cli.get("hooks_config_file") is None
    assert cli.get("hook-command-anchor") == "${GEMINI_PROJECT_DIR}"
    assert cli.get("hook_event_map") == {
        "PreToolUse": "BeforeTool",
        "PostToolUse": "AfterTool",
        "Stop": "AfterAgent",
    }
    assert provider_hooks_supported(cli) is True
    assert gemini["settings_file"] == ".gemini/settings.json"


def test_gemini_antigravity_hooks_paths_do_not_collide_with_gemini_settings():
    """On the `antigravity` surface the hook reservation must not collide with
    anything already owned by the Gemini provider itself (settings_file
    .gemini/settings.json is Gemini CLI's settings surface AND the MCP
    committed-file target — the Antigravity registration artifact is a
    separate file at the documented AGY workspace location).

    Scoped to the profile: the `gemini-cli` surface deliberately targets
    .gemini/settings.json (PR C), so "nothing under .gemini/ may be hooks" is
    not a universal truth."""
    providers = _load_providers()["providers"]
    gemini = providers["Gemini"]
    antigravity = _resolved_entry("Gemini", gemini, "antigravity")
    assert antigravity["hooks_dir"] != gemini["settings_file"]
    assert antigravity["hooks_config_file"] != gemini["settings_file"]
    assert antigravity["hooks_config_file"] != gemini["mcp-config"]["committed-file"]
    # On the Antigravity surface nothing under .gemini/ is claimed by hooks.
    assert not antigravity["hooks_dir"].startswith(".gemini/")
    assert not antigravity["hooks_config_file"].startswith(".gemini/")


def test_gemini_hooks_registration_artifact_is_committed():
    """.agents/hooks.json + .agents/hooks/ are committed artifacts (like
    .claude/settings.json) — they must NOT appear in gitignore_entries, and
    `.agents/` must NOT be claimed as a provider root (shared cross-tool
    directory: Codex claims .agents/skills; whole-dir ignoring would hide
    other tools' files)."""
    providers = _load_providers()["providers"]
    gemini = providers["Gemini"]
    entries = set(gemini.get("gitignore_entries", []))
    assert ".agents/hooks.json" not in entries
    assert ".agents/" not in entries and ".agents/" not in gemini.get("provider_root_dirs", [])


@pytest.mark.parametrize("provider", ["ZCode", "KimiCode"])
def test_no_hooks_providers_reserve_no_hooks_dir(provider):
    """ZCode/KimiCode have has_hooks:false — no hooks_dir may be configured for
    them, so no hook path is reserved/consumed (project-level hooks are ignored
    by both harnesses; user-level config only)."""
    providers = _load_providers()["providers"]
    assert providers[provider].get("has_hooks") is False
    assert providers[provider].get("hooks_dir") is None


# ---------------------------------------------------------------------------
# Provider path-collision sweep (Codex/ZCode/KimiCode onboarding, 2026-09)
#
# Every generated path a provider owns must be owned by AT MOST ONE provider —
# a shared path would make two providers' sync runs fight over the same
# directory/file. Intentionally shared values are asserted explicitly below and
# excluded from the sweep:
#   - context_file AGENTS.md: shared by Gemini/Opencode/Mammouth/Codex/ZCode/
#     KimiCode (documented multi-provider context convergence),
#   - checkpoint_dir .meta-viz: shared viz checkpoint dir for all providers.
#
# Issue #1427: the sweep reads the RESOLVED surface (surface profiles +
# agent-discovery overlay), not the raw registry. Sweeping the raw block made
# Gemini look like `.gemini/skills` forever, so the sweep could never see the
# `.agents/skills` two-provider claim while `test_gemini_profiles.py` pinned
# the `antigravity` resolution — two contradictory green tests, each blind to
# the other's layer.
# ---------------------------------------------------------------------------

# Path keys that must be provider-exclusive. hooks_dir applies hooks.py's
# .claude/hooks default for has_hooks providers that don't declare it.
# hooks_config_file (issue #674 Phase 3.1): the Antigravity hooks.json
# registration artifact — provider-exclusive like hooks_dir/settings_file.
_COLLISION_PATH_KEYS = (
    "agents_dir", "hooks_dir", "hooks_config_file", "skills_dir", "snippets_dir",
    "extension_dir", "artifact_dir", "settings_file", "pending_tasks_file",
)

_INTENTIONAL_AGENTS_MD_SHARERS = (
    "Codex", "Gemini", "Hermes", "KimiCode", "Mammouth", "Opencode", "ZCode",
)

#: Resolved (surface-profile aware) path -> exact provider set that may claim it.
#: Both dimensions are asserted: a path shared by a DIFFERENT provider set is a
#: new decision, not an inherited one. Adding an entry needs a documented reason
#: here.
#:
#: `.agents/skills` (#1427, measured at the T6 base over all nine providers ×
#: [unprofiled default + declared surface profiles]): Codex claims it in its
#: unprofiled default and Gemini claims it only under the `antigravity` profile
#: (`config/ai-providers.yaml`). The two write the same rule-channel bytes by
#: design (AC-1427-1); the `--validate` shared-skills gate guards any future
#: divergence.
_DOCUMENTED_SHARED_PATHS = {".agents/skills": {"Codex", "Gemini"}}


def _surface_variants(pcfg: dict) -> list:
    """Variants to resolve for one provider: the unprofiled default plus every
    declared surface profile (sorted, deterministic).

    The unprofiled default is mandatory — a profile-less project keeps the block
    values byte-for-byte (`scripts/lib/providers.py`), and that is the surface
    most projects actually render.
    """
    from lib.surface_view import declared_surface_profiles

    return [None] + sorted(declared_surface_profiles(pcfg))


def _resolved_entry(provider: str, pcfg: dict, variant) -> dict:
    """The provider entry as the sync sees it under *variant*.

    Deep copy -> ``apply_surface_profiles`` with the variant selected through
    ``provider-options.<P>.surface-profile`` (``None`` = no selection) ->
    ``resolve_discovery_paths`` (the ``agent-discovery`` overlay). No provider
    name is special-cased: the variant list comes from the registry data.
    """
    from lib.surface_view import apply_surface_profiles
    from lib.sync_pipeline import resolve_discovery_paths

    registry = copy.deepcopy({provider: pcfg})
    options: dict = {} if variant is None else {provider: {"surface-profile": variant}}
    apply_surface_profiles(registry, {"provider-options": options})
    return resolve_discovery_paths(registry[provider])


def _collect_sweep_paths(providers: dict) -> dict:
    """``(provider, profile_or_None) -> {path_key: resolved path}``.

    The sweep runs over the cross product provider × (its declared surface
    profiles + the unprofiled default) with ``apply_surface_profiles`` and
    ``resolve_discovery_paths`` applied BEFORE reading the path keys. Keeping
    the variant in the key makes the colliding surface visible instead of
    collapsing two claims of one provider into a single entry.

    Applies hooks.py's default (``.claude/hooks``) for has_hooks providers
    without an explicit hooks_dir, so the sweep also sees Claude's effective
    default.
    """
    sweep: dict = {}
    for provider, pcfg in providers.items():
        for variant in _surface_variants(pcfg):
            resolved = _resolved_entry(provider, pcfg, variant)
            paths = {}
            for key in _COLLISION_PATH_KEYS:
                value = resolved.get(key)
                if value is None and key == "hooks_dir" and resolved.get("has_hooks"):
                    value = ".claude/hooks"  # default in scripts/lib/hooks.py
                if value:
                    paths[key] = value
            sweep[(provider, variant)] = paths
    return sweep


def _collision_owners(sweep: dict) -> dict:
    """path -> set of providers claiming it (each provider counted once, even
    when it claims the same path under several surface variants)."""
    owners: dict = {}
    for (_provider, _variant), paths in sweep.items():
        for rel in paths.values():
            owners.setdefault(rel, set()).add(_provider)
    return owners


def _collision_findings(owners: dict) -> tuple:
    """``(unexpected, mismatched, stale)`` for a path -> provider-set map.

    ``unexpected``: collisions on a path that is not allowlisted.
    ``mismatched``: allowlisted path whose measured set differs (set equality,
    never a subset — a third co-claimant or a swapped claimant is a new
    decision).
    ``stale``: allowlisted path that no longer collides.

    Shared by the registry sweep and the synthetic-map test so both exercise the
    same predicate.
    """
    collisions = {
        path: claimants for path, claimants in owners.items() if len(claimants) > 1
    }
    unexpected = {
        path: sorted(claimants)
        for path, claimants in collisions.items()
        if path not in _DOCUMENTED_SHARED_PATHS
    }
    mismatched = {
        path: {"measured": sorted(claimants),
               "documented": sorted(_DOCUMENTED_SHARED_PATHS[path])}
        for path, claimants in collisions.items()
        if path in _DOCUMENTED_SHARED_PATHS
        and claimants != _DOCUMENTED_SHARED_PATHS[path]
    }
    stale = sorted(
        path for path in _DOCUMENTED_SHARED_PATHS if path not in collisions
    )
    return unexpected, mismatched, stale


def test_path_collision_sweep_each_path_owned_by_one_provider():
    """No RESOLVED path from _COLLISION_PATH_KEYS may be claimed by more than
    one provider across the whole registry — except an explicitly documented
    shared path whose provider set must match the allowlist EXACTLY.

    The sweep fails in three directions:

    * a collision on a path that is not allowlisted;
    * an allowlisted path claimed by a provider set that differs from the
      documented one (set equality, never a subset — a third co-claimant is a
      new decision, and a swapped claimant is not the inherited one);
    * a stale exemption — an allowlisted entry that no longer collides.

    Both dimensions are asserted because the provider set IS the fact under
    test: a path-only key would flap as soon as one provider legitimately
    shares a path in one surface variant but not another, and a subset check
    would silently accept a third claimant.
    """
    providers = _load_providers()["providers"]
    owners = _collision_owners(_collect_sweep_paths(providers))

    unexpected, mismatched, stale = _collision_findings(owners)
    assert not unexpected and not mismatched and not stale, (
        "Provider path collisions in config/ai-providers.yaml (resolved view) — "
        f"unexpected: {unexpected}; documented-set mismatch: {mismatched}; "
        f"stale exemptions: {stale}"
    )


def test_documented_shared_paths_have_no_stale_entries():
    """Every entry in _DOCUMENTED_SHARED_PATHS must still be a real collision
    with exactly the documented provider set, and the only one.

    Keeps the allowlist honest: an exemption that outlives its cause would hide
    the next genuine collision on the same path.
    """
    providers = _load_providers()["providers"]
    owners = _collision_owners(_collect_sweep_paths(providers))
    collisions = {
        path: claimants for path, claimants in owners.items() if len(claimants) > 1
    }
    assert set(collisions) == set(_DOCUMENTED_SHARED_PATHS), (
        "documented shared paths must be exactly the measured collisions: "
        f"measured={ {p: sorted(c) for p, c in sorted(collisions.items())} }, "
        f"documented={ {p: sorted(c) for p, c in sorted(_DOCUMENTED_SHARED_PATHS.items())} }"
    )
    for path, documented in _DOCUMENTED_SHARED_PATHS.items():
        assert collisions[path] == documented, (
            f"{path}: measured claimants {sorted(collisions[path])} != "
            f"documented {sorted(documented)}"
        )


def test_collision_sweep_ignores_allowlisted_shared_path_and_fails_elsewhere():
    """Synthetic owners maps through the sweep predicate: the allowlisted path
    with its documented set passes; any other collision fails; a widened or
    swapped set on the allowlisted path fails; a missing collision is stale."""
    assert _collision_findings({}) == ({}, {}, [".agents/skills"])
    assert _collision_findings(
        {".agents/skills": {"Codex", "Gemini"}}) == ({}, {}, [])

    unexpected, mismatched, stale = _collision_findings({
        ".agents/skills": {"Codex", "Gemini"},
        ".gemini/skills": {"Gemini", "Opencode"},
    })
    assert unexpected == {".gemini/skills": ["Gemini", "Opencode"]}
    assert mismatched == {} and stale == []

    # Subset is NOT accepted: a narrower allowlist must be reported, not pass.
    unexpected, mismatched, stale = _collision_findings(
        {".agents/skills": {"Codex", "Gemini", "Opencode"}})
    assert unexpected == {}
    assert mismatched == {".agents/skills": {
        "measured": ["Codex", "Gemini", "Opencode"],
        "documented": ["Codex", "Gemini"]}}
    assert stale == []

    # A lone claimant is not a collision — no exemption may linger implicitly.
    assert _collision_findings({".agents/skills": {"Codex"}}) == (
        {}, {}, [".agents/skills"])


def test_intentionally_shared_context_file_agents_md():
    """context_file is EXCLUDED from the sweep — AGENTS.md is the documented
    multi-provider context convergence; assert the exact documented sharer set
    instead of silently allowing arbitrary overlap."""
    providers = _load_providers()["providers"]
    sharers = sorted(p for p, pcfg in providers.items()
                     if pcfg.get("context_file") == "AGENTS.md")
    assert sharers == sorted(_INTENTIONAL_AGENTS_MD_SHARERS)
    # Claude keeps its dedicated context file.
    assert providers["Claude"]["context_file"] == "CLAUDE.md"


def test_checkpoint_dir_meta_viz_shared_by_all_providers():
    """checkpoint_dir .meta-viz is EXCLUDED from the sweep — the viz checkpoint
    dir is deliberately shared infrastructure across all providers."""
    providers = _load_providers()["providers"]
    for provider, pcfg in providers.items():
        assert pcfg.get("checkpoint_dir") == ".meta-viz", (
            f"{provider}: checkpoint_dir must stay the shared .meta-viz"
        )


def test_codex_cross_tool_skills_dir_is_a_documented_shared_path():
    """.agents/skills is the cross-tool convention claimed by Codex in its
    unprofiled default AND by Gemini under the `antigravity` surface profile.

    That sharing is deliberate (#1427): both write the same rule-channel bytes,
    and the shared-skills gate guards future divergence. The allowlist pins the
    exact provider set so a third claimant cannot slip in, and ``.agents/skills``
    is the only documented shared path.
    """
    providers = _load_providers()["providers"]
    assert providers["Codex"]["skills_dir"] == ".agents/skills"

    # Resolved claimants: Gemini only via the `antigravity` profile, Codex in
    # its unprofiled default. Built from the resolution helpers, not literals.
    claimants = set()
    for provider, pcfg in providers.items():
        for variant in _surface_variants(pcfg):
            if _resolved_entry(provider, pcfg, variant).get("skills_dir") == ".agents/skills":
                claimants.add(provider)
    assert claimants == {"Codex", "Gemini"}

    assert _DOCUMENTED_SHARED_PATHS == {".agents/skills": {"Codex", "Gemini"}}


def test_hook_registration_writers_match_supported_protocols():
    """Issue #1252: writer table and SUPPORTED_HOOK_PROTOCOLS must not drift."""
    from lib import hooks, providers

    assert set(hooks._HOOK_REGISTRATION_WRITERS) == providers.SUPPORTED_HOOK_PROTOCOLS


def test_unknown_hook_protocol_warns_and_writes_nothing(tmp_path, monkeypatch):
    """Issue #1252: a set-but-unknown protocol must not use the Claude writer."""
    from lib import providers
    from lib.hooks import sync_hooks
    from lib.log import SyncLog

    monkeypatch.setattr(
        providers, "SUPPORTED_HOOK_PROTOCOLS",
        set(providers.SUPPORTED_HOOK_PROTOCOLS) | {"fake-proto"})
    root = tmp_path / "meta"
    (root / "hooks" / "1-generic").mkdir(parents=True)
    (root / "hooks" / "1-generic" / "demo.sh").write_text(
        "#!/bin/bash\n# version: 1.0.0\nexit 0\n", encoding="utf-8")
    proj = tmp_path / "proj"
    proj.mkdir()
    log = SyncLog()
    sync_hooks(
        root, proj, {"platforms": [], "hooks": {}}, log, dry_run=False,
        provider="Fake",
        provider_config={"Fake": {
            "has_hooks": True, "hook_protocol": "fake-proto",
            "hooks_dir": ".fake/hooks", "settings_file": ".fake/settings.json"}},
    )
    assert not (proj / ".fake" / "settings.json").exists()
    assert any("unknown hook_protocol 'fake-proto'" in w for w in log.warnings)
