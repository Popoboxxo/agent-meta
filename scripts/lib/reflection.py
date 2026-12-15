"""Reflection-Loop configuration management."""

import os
import sys
from functools import lru_cache
from pathlib import Path

from .frontmatter import _YAML_AVAILABLE
from .io import load_yaml_file


def _require_yaml() -> None:
    """Abort with a clear message when PyYAML is not installed."""
    if not _YAML_AVAILABLE:
        print(
            "ERROR: PyYAML not installed but required for reflection configuration. "
            "Run: pip install pyyaml",
            file=sys.stderr,
        )
        sys.exit(1)


@lru_cache(maxsize=None)
def load_reflection_pairs(config_dir=None):
    """Load reflection pairs from role-defaults.yaml.

    Cached per ``config_dir`` (process lifetime) — read-only framework config
    (#553 perf hotspot: re-parsed on every build_variables() call otherwise).

    Loads via the canonical single-file loader (Issue #479): malformed YAML
    now raises the project's SyncError (with file + location) instead of a
    raw ``yaml.YAMLError`` — both were/are caught by the caller's broad
    fallback in config.py, so behavior is unchanged for valid configs.
    """
    _require_yaml()
    if config_dir is None:
        config_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'config')
    defaults_path = os.path.join(config_dir, 'role-defaults.yaml')
    config = load_yaml_file(Path(defaults_path), on_error="raise", default={})
    return config.get('reflection_pairs', [])


def load_project_overrides(project_config=None):
    """Load project-specific overrides from project.yaml.

    ``project_config`` is either the path to a ``project.yaml`` (default: the
    repo-local ``.meta-config/project.yaml``) or an already-loaded config dict
    (F7: ``config.py`` reads the CONSUMER config handed to ``build_variables``,
    never agent-meta's own tracked file). Same loader upgrade as
    `load_reflection_pairs` (Issue #479): malformed YAML raises SyncError
    instead of a raw YAMLError.
    """
    if isinstance(project_config, dict):
        return (project_config.get('reflection-pairs') or {}).get('overrides', {})
    _require_yaml()
    if project_config is None:
        project_config = os.path.join(os.path.dirname(__file__), '..', '..', '.meta-config', 'project.yaml')
    if not os.path.exists(project_config):
        return {}
    config = load_yaml_file(Path(project_config), on_error="raise", default={}, copy=True)
    return (config.get('reflection-pairs') or {}).get('overrides', {})


def apply_project_overrides(pairs, overrides):
    """Merge project overrides into reflection pairs."""
    result = []
    for pair in pairs:
        pair_id = pair.get('id')
        if pair_id in overrides:
            override = overrides[pair_id]
            merged = {**pair, **override}
            if not merged.get('enabled', True):
                continue  # Skip disabled pairs
            merged.pop('enabled', None)  # Remove internal flag
            result.append(merged)
        else:
            result.append(pair)
    return result


def effective_reflection_pairs(agent_meta_root=None):
    """Load framework reflection pairs with project overrides applied.

    Single source for the render path (M4): the same framework + project
    ``reflection-pairs.overrides`` merge that ``config.py`` validates against is
    what actually drives ``loop_ref`` rendering. Without an ``agent_meta_root``
    the module-relative framework default (repo root) is used.

    The PyYAML-absent path raises ``SystemExit``; callers on the render path use
    ``pipelines._safe_load_reflection_pairs``, which catches that and fails soft.
    """
    if agent_meta_root is None:
        root = Path(os.path.dirname(__file__)).parent.parent
    else:
        root = Path(agent_meta_root)
    pairs = load_reflection_pairs(str(root / "config"))
    overrides = load_project_overrides(str(root / ".meta-config" / "project.yaml"))
    return apply_project_overrides(pairs, overrides)


def find_pair(pairs, pair_id):
    """Return the reflection pair with ``pair_id``, or ``None``.

    Defensive: ``None``/empty ``pair_id`` and ``None``/non-list ``pairs``
    yield ``None`` instead of raising.
    """
    if not pair_id or not pairs:
        return None
    for pair in pairs:
        if isinstance(pair, dict) and pair.get("id") == pair_id:
            return pair
    return None


def resolve_stage_loop(stage, reflection_pairs):
    """Resolve the effective loop config of a pipeline ``stage``.

    Two mutually exclusive sources are supported (spec §Revision v6 A.3):

    * ``loop: {generator, critic, max_iterations, ...}`` — legacy inline
      definition, returned verbatim (copy) for backward compatibility.
    * ``loop_ref: <pair-id>`` — references an entry in ``reflection_pairs``;
      resolved to ``{generator, critic, max_iterations}``.

    Fail-closed: an unknown ``loop_ref`` id yields an empty dict so callers
    (validation/render) can report or skip it instead of silently rendering a
    wrong loop.
    """
    loop_ref = stage.get("loop_ref")
    if loop_ref:
        pair = find_pair(reflection_pairs, loop_ref)
        if pair is None:
            return {}
        return {
            "generator": pair.get("generator"),
            "critic": pair.get("critic"),
            "max_iterations": pair.get("max_iterations", 3),
        }
    loop = stage.get("loop")
    return dict(loop) if isinstance(loop, dict) else {}


def validate_reflection_pairs(pairs, available_roles):
    """Validate that generator and critic roles exist."""
    errors = []
    for pair in pairs or []:
        if not isinstance(pair, dict):
            errors.append(f"Reflection pair {pair!r}: expected a mapping")
            continue
        pair_id = pair.get('id')
        if not pair_id:
            errors.append("Reflection pair without an 'id'")
            continue
        gen = pair.get('generator')
        crit = pair.get('critic')
        if gen not in available_roles:
            errors.append(f"Reflection pair '{pair_id}': generator '{gen}' not found in available roles")
        if crit not in available_roles:
            errors.append(f"Reflection pair '{pair_id}': critic '{crit}' not found in available roles")
    return errors


def inject_loop_config(template_content, pair_config):
    """Inject reflection loop placeholders into template content."""
    pair_config = pair_config or {}

    def _text(key: str, default: str) -> str:
        value = pair_config.get(key)
        return default if value is None else str(value)

    replacements = {
        '{{MAX_ITERATIONS}}': _text('max_iterations', '3'),
        '{{CRITIC_NAME}}': _text('critic', 'unknown'),
        '{{GENERATOR_NAME}}': _text('generator', 'unknown'),
        '{{PAIR_ID}}': _text('id', 'unknown'),
        '{{ON_BLOCKED}}': _text('on_blocked', 'escalate_to_orchestrator'),
    }
    result = template_content
    for placeholder, value in replacements.items():
        result = result.replace(placeholder, value)
    return result


def get_reflection_pairs_for_role(role, pairs):
    """Get all reflection pairs where the given role is generator or critic."""
    return [p for p in pairs if p.get('generator') == role or p.get('critic') == role]
