"""Provenance label of a generated Continue prompt: the layer, not the parent folder.

Sibling of the ``agents.py`` layer-column and ``agent_sync.py`` ``generated-from``
fixes (#820 D12, ADR 0009). ``sync_prompts_for_continue`` logs a source label of
the form ``<layer>/<path below the layer>``. A domain role lives in
``agents/1-generic/<domain>/<role>.md`` and is still a **1-generic** role; the
domain folder is not a fourth layer.

Red (before the fix): the label was derived from ``source_path.parts[-2]``, so a
domain role logged ``knowledge/developer.md`` instead of
``1-generic/knowledge/developer.md``. The label is pure logging/provenance and
never enters a rendered artifact. Flat and platform roles were already correct
and must stay byte-identical.

The label is pinned through the single shared derivation
(``agent_sync._source_label`` over ``agents._source_layer``): the last test
asserts the emitter uses that helper rather than a second, divergent copy.

Run: python3 -m pytest tests/test_context_prompt_label_domain.py -q
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.active_set import ActiveSet  # noqa: E402
from lib.agent_sync import _source_label  # noqa: E402
from lib.context import sync_prompts_for_continue  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_PROVIDER_CONFIG = {"Continue": {"commands_dir": ".continue/prompts"}}
_TEMPLATE_BODY = (
    "---\n"
    "name: {role}\n"
    'description: "{role} role"\n'
    "version: 1.0.0\n"
    "tools: []\n"
    "---\n"
    "Body for the {role} role.\n"
)


def _make_agent_meta_root(
    tmp_path: Path,
    sources: dict[str, str],
    roles: tuple[str, ...],
) -> Path:
    """Scratch agent-meta root holding exactly the given templates."""
    root = tmp_path / "agent-meta"
    (root / "config").mkdir(parents=True)
    (root / "config" / "role-defaults.yaml").write_text(
        "roles:\n" + "".join(f"  {role}: {{}}\n" for role in roles),
        encoding="utf-8",
    )
    (root / "config" / "domains.yaml").write_text(
        "domains:\n  - knowledge\n", encoding="utf-8"
    )
    for rel, role in sources.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_TEMPLATE_BODY.format(role=role), encoding="utf-8")
    return root


def _active(config: dict) -> ActiveSet:
    """Minimal ActiveSet whose roles and raw allowlist mirror the config (no gates)."""
    raw = config.get("roles")
    roles = frozenset(raw or ())
    return ActiveSet(
        roles=roles, routable=roles, known_roles=roles, sources={}, gates={},
        gate_dropped=(), missing_template=(), producers={},
        raw_roles=frozenset(raw) if raw is not None else None,
    )


def _config(roles: tuple[str, ...], platforms: tuple[str, ...] = ()) -> dict:
    return {
        "project": {"name": "TestProj"},
        "roles": list(roles),
        "platforms": list(platforms),
        "provider-options": {"Continue": {"generate-prompts": True}},
    }


def _prompt_source_labels(
    agent_meta_root: Path, project_root: Path, config: dict
) -> list[str]:
    """Run the prompt emitter and return the source field of every WRITE action."""
    log = SyncLog()
    sync_prompts_for_continue(
        agent_meta_root, project_root, config, {}, log,
        dry_run=False,
        provider_config=_PROVIDER_CONFIG,
        provider="Continue",
        active_set=_active(config),
    )
    labels = []
    for line in log.actions:
        match = re.search(r"\(([^()]*)\)\s*$", line)
        if match:
            labels.append(match.group(1))
    return labels


def test_domain_role_prompt_label_names_layer_and_domain(tmp_path: Path) -> None:
    """A domain role logs ``1-generic/<domain>/<role>.md``, not ``<domain>/<role>.md``."""
    agent_meta_root = _make_agent_meta_root(
        tmp_path, {"agents/1-generic/knowledge/developer.md": "developer"}, ("developer",)
    )

    assert _prompt_source_labels(
        agent_meta_root, tmp_path / "project", _config(("developer",))
    ) == ["1-generic/knowledge/developer.md [prompt/full]"]


def test_flat_role_prompt_label_is_byte_identical(tmp_path: Path) -> None:
    """The historic two-level label for a flat template is unchanged."""
    agent_meta_root = _make_agent_meta_root(
        tmp_path, {"agents/1-generic/developer.md": "developer"}, ("developer",)
    )

    assert _prompt_source_labels(
        agent_meta_root, tmp_path / "project", _config(("developer",))
    ) == ["1-generic/developer.md [prompt/full]"]


def test_platform_role_prompt_label_is_byte_identical(tmp_path: Path) -> None:
    """The historic two-level label for a platform template is unchanged."""
    agent_meta_root = _make_agent_meta_root(
        tmp_path, {"agents/2-platform/claude-reviewer.md": "reviewer"}, ("reviewer",)
    )

    assert _prompt_source_labels(
        agent_meta_root, tmp_path / "project", _config(("reviewer",), ("claude",))
    ) == ["2-platform/claude-reviewer.md [prompt/full]"]


@pytest.mark.parametrize(
    ("rel_source", "role", "platforms"),
    [
        ("agents/1-generic/knowledge/developer.md", "developer", ()),
        ("agents/1-generic/developer.md", "developer", ()),
        ("agents/2-platform/claude-reviewer.md", "reviewer", ("claude",)),
    ],
)
def test_label_uses_the_shared_source_label_helper(
    tmp_path: Path, rel_source: str, role: str, platforms: tuple[str, ...]
) -> None:
    """One derivation: the emitted label equals ``agent_sync._source_label``."""
    agent_meta_root = _make_agent_meta_root(tmp_path, {rel_source: role}, (role,))
    expected = _source_label(agent_meta_root / rel_source, agent_meta_root)

    assert _prompt_source_labels(
        agent_meta_root, tmp_path / "project", _config((role,), platforms)
    ) == [f"{expected} [prompt/full]"]
