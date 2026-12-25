"""IC-15 Nr. 17 / AC-51: reflection overrides come from the CONSUMER config.

Before the fix ``_build_pipeline_variables`` called
``load_project_overrides(agent_meta_root/.meta-config/project.yaml)`` — i.e.
agent-meta's OWN tracked config — so a consumer project without a
``reflection-pairs`` block inherited agent-meta's ``MAX_ITERATIONS`` (5) instead
of the framework default (3). These tests pin that the override source is the
``config`` dict handed to ``build_variables``. The framework root used here
carries its own temporary owner config with a non-default value, so a leak stays
detectable whatever the live ``.meta-config/project.yaml`` sets.

Red (before the fix): ``test_consumer_without_overrides_gets_framework_default``
fails — it observes the owner config's value.
Green: the consumer config (absent block -> default, present block -> project
value) drives ``MAX_ITERATIONS``.

Run: python -m pytest tests/test_reflection_overrides_source.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.config import build_variables, load_config  # noqa: E402

_OWNER_MAX_ITERATIONS = 7
_PROJECT_YAML = _REPO_ROOT / ".meta-config" / "project.yaml"


def _consumer_config() -> dict:
    """The tracked config WITHOUT its own ``reflection-pairs`` block."""
    config = load_config(_PROJECT_YAML)
    config.pop("reflection-pairs", None)
    return config


@pytest.fixture
def owner_root(tmp_path: Path) -> Path:
    """The framework checkout (symlinked) with a temporary owner config."""
    for entry in _REPO_ROOT.iterdir():
        if entry.name not in (".git", ".meta-config", ".tmp"):
            (tmp_path / entry.name).symlink_to(entry)
    (tmp_path / ".meta-config").mkdir()
    (tmp_path / ".meta-config" / "project.yaml").write_text(
        "reflection-pairs:\n  overrides:\n    dev-review-loop:\n"
        f"      max_iterations: {_OWNER_MAX_ITERATIONS}\n",
        encoding="utf-8",
    )
    return tmp_path


def test_owner_override_differs_from_framework_default(owner_root):
    """Precondition of the leak: the owner config overrides the default."""
    owner = load_config(owner_root / ".meta-config" / "project.yaml")
    override = owner["reflection-pairs"]["overrides"]["dev-review-loop"]
    assert override["max_iterations"] == _OWNER_MAX_ITERATIONS != 3


def test_consumer_without_overrides_gets_framework_default(owner_root):
    """AC-51: no ``reflection-pairs`` -> MAX_ITERATIONS is the framework value."""
    variables, _ = build_variables(_consumer_config(), owner_root)
    assert variables["REFLECTION_PAIRS_ENABLED"] == "true"
    assert variables["MAX_ITERATIONS"] == "3"


def test_consumer_override_wins(owner_root):
    """AC-51: an explicit project override is honored."""
    config = _consumer_config()
    config["reflection-pairs"] = {
        "overrides": {"dev-review-loop": {"max_iterations": 9}}
    }
    variables, _ = build_variables(config, owner_root)
    assert variables["MAX_ITERATIONS"] == "9"
