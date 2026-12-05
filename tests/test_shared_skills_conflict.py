"""Shared skills-directory conflict tests (#1427).

T2 (task 4): two providers that resolve to the *same* ``skills_dir`` must render
byte-identical lazy-rule bodies, so neither can overwrite the other with a
different payload. The test renders against the **real** framework root (real
``rules/`` sources, real ``config/rules-presets.yaml``) into a throw-away
project root, and passes the real ``build_variables`` bundle plus a real
``active_set`` -- a ``None`` bundle would leave ``{{PLACEHOLDER}}`` literals in
the body and make the byte comparison meaningless (SPEC-shared-skills-1427
§C1.3).

Run: python3 -m pytest -q tests/test_shared_skills_conflict.py \
        --basetemp=/var/tmp/pytest-1427-t4
"""
from __future__ import annotations

import sys
from pathlib import Path

_TESTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TESTS_DIR.parent
for _path in (str(_TESTS_DIR), str(_REPO_ROOT / "scripts")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from lib.active_set import compute_active_set  # noqa: E402
from lib.config import build_variables  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402
from lib.rules import render_skill_channel_bodies  # noqa: E402
from lib.shared_skills import resolve_skills_targets  # noqa: E402

#: The co-located pair from the issue: Codex always writes ``.agents/skills``,
#: Gemini only does so on its ``antigravity`` surface profile.
_PAIR = ("Codex", "Gemini")


def _shared_config() -> dict:
    return {
        "project": {"name": "shared-skills-scratch", "prefix": "ss"},
        "ai-providers": list(_PAIR),
        "provider-options": {"Gemini": {"surface-profile": "antigravity"}},
        "roles": ["developer"],
        # The lazy preset is what routes the stems to ``channel: skill`` at all.
        "rules-preset": "lazy",
    }


def test_shared_pair_renders_identical_rule_bodies(tmp_path):
    """T2: the two co-owners of one skills directory render the same bytes.

    Load-bearing distinctions:

    * the real bundle (``build_variables``) is required -- with ``None`` both
      bodies would carry the same unresolved ``{{...}}`` literals and pass for
      the wrong reason;
    * the real ``active_set`` is required -- ``None`` collapses the topology
      derivation to ``subagent`` for every provider;
    * the bodies must arrive *frontmatter included*, i.e. exactly what lands in
      ``<skills_dir>/<stem>/SKILL.md``.

    Both stems that were actually divergent before task 4 are asserted: the
    runtime-gate tier (``a2a-delegation-gates``) and the provider-scoped
    pending-tasks path (``lifecycle-tasks``).
    """
    config = _shared_config()
    provider_config = load_providers_config(_REPO_ROOT, config)
    targets = resolve_skills_targets(config, provider_config, _REPO_ROOT)
    assert targets, "the pair must resolve to a skills target"
    assert len(set(targets.values())) == 1, targets

    variables, _ = build_variables(config, _REPO_ROOT, tmp_path)
    active_set = compute_active_set(config, _REPO_ROOT, tmp_path, warn_sink=[])

    bodies = {
        provider: render_skill_channel_bodies(
            _REPO_ROOT, tmp_path, config, provider, provider_config,
            variables, SyncLog(), active_set=active_set,
        )
        for provider in _PAIR
    }

    for stem in ("a2a-delegation-gates", "lifecycle-tasks"):
        for provider in _PAIR:
            assert stem in bodies[provider], (provider, stem)
            assert "{{" not in bodies[provider][stem], (provider, stem)
        left, right = (bodies[provider][stem] for provider in _PAIR)
        assert left == right, f"{stem} diverges between the co-located providers"
