"""#1418 keep-list guard: agent-meta's own keep lists never re-emit a strip key.

``resolve_frontmatter_strip_fields`` lets keep win over strip (IC-03). If an
agent-meta-owned keep list (provider ``frontmatter_keep_fields`` in
``config/ai-providers.yaml`` or project ``provider-options.<P>.frontmatter-
keep-fields`` in ``.meta-config/project.yaml``) named one of the #1418 keys,
the Gemini render would silently ship a loader-foreign key again. Keep lists
in *target* projects are caught by ``--validate`` (``foreign-frontmatter-key``,
see ``tests/test_foreign_frontmatter_key_check.py``).

Run: python -m pytest tests/test_gemini_keep_lists.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.providers import (  # noqa: E402
    load_providers_config,
    registered_provider_names,
    resolve_frontmatter_strip_fields,
)

STRIP_KEYS = ("version", "hint", "prompt_mode", "generated-from", "based-on")
_PROJECT_CONFIG = _REPO_ROOT / ".meta-config" / "project.yaml"


def _project_config() -> dict:
    if not _PROJECT_CONFIG.is_file():
        return {}
    data = yaml.safe_load(_PROJECT_CONFIG.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


@pytest.mark.parametrize("provider", registered_provider_names(_REPO_ROOT))
def test_provider_keep_lists_hold_no_strip_key(provider):
    entry = load_providers_config(_REPO_ROOT).get(provider) or {}
    keep = set(entry.get("frontmatter_keep_fields") or [])
    assert not keep & set(STRIP_KEYS), f"{provider}: frontmatter_keep_fields re-emits {sorted(keep & set(STRIP_KEYS))}"


def test_project_keep_lists_hold_no_strip_key():
    options = _project_config().get("provider-options") or {}
    for provider, opts in options.items():
        keep = set((opts or {}).get("frontmatter-keep-fields") or [])
        assert not keep & set(STRIP_KEYS), f"{provider}: frontmatter-keep-fields re-emits {sorted(keep & set(STRIP_KEYS))}"


def test_effective_gemini_strip_set_contains_all_keys():
    # The self-host config (project + registry, keep subtracted) strips all five.
    resolved = resolve_frontmatter_strip_fields(
        "Gemini", _project_config(), load_providers_config(_REPO_ROOT))
    assert set(STRIP_KEYS) <= set(resolved), resolved
