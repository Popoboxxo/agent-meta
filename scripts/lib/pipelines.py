"""Quality pipeline configuration management and provider-specific injection."""
from __future__ import annotations

import difflib
import json
import logging
import os
import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .dod import resolve_dod
from .frontmatter import parse_frontmatter_text, split_frontmatter
from .io import SyncError, load_yaml_cached, load_yaml_file
from .providers import registered_provider_names
from .reflection import (
    apply_project_overrides,
    effective_reflection_pairs,
    find_pair,
    load_project_overrides,
    load_reflection_pairs,
    resolve_stage_loop,
)
from .routing_text import _shown, text_problem

if TYPE_CHECKING:
    from .active_set import ActiveSet

# Module-level logger for fail-soft branches that have no SyncLog instance in
# scope (Issue #568) — DEBUG-level only, so troubleshooting information isn't
# lost even though the error itself is deliberately non-fatal.
_logger = logging.getLogger(__name__)

# Framework root / config dir derived from this module's location — pipeline
# notation is framework config, independent of the project's agent_meta_root
# (the two coincide for a downstream `.agent-meta/` checkout).
_FRAMEWORK_ROOT = Path(__file__).resolve().parent.parent.parent
_DEFAULT_CONFIG_DIR = _FRAMEWORK_ROOT / "config"

# The exact key set a provider's ``pipeline_notation`` block must declare
# (Spec §2.3, AC-11). ``parallel_start``/``parallel_item`` are part of the set
# because ``_generate_pipeline_block()`` reads them for ``mode: parallel_group``.
_PIPELINE_NOTATION_KEYS = (
    "task_fmt",
    "mention_fmt",
    "loop_start",
    "loop_item",
    "parallel_start",
    "parallel_item",
    "fanout_start",
    "fanout_item",
    "conditional_start",
    "conditional_item",
    "sequential_start",
    "sequential_item",
)

# The provider list is registry-derived (AC-4): ``registered_provider_names``
# (``config/ai-providers.yaml`` ∪ ``config/provider-capabilities.yaml``) is the
# single source of truth. There is deliberately NO hardcoded provider tuple —
# a fallback list silently omitted newly registered providers (Copilot, D7) and
# would resurrect them after the registry was fixed.
DEFAULT_MAX_DEPTH = 4

# Non-string private variable carrying the one `effective` quality-pipelines dict
# from the variable builder (config.py) to the agent renderer (IC-18 no. 12).
PIPELINES_EFFECTIVE_KEY = "_PIPELINES_EFFECTIVE"

# A pipeline name is a file name (``<name>.md``) and a heading in the prompts.
_PIPELINE_NAME = re.compile(r"[a-z0-9][a-z0-9_-]*")


def is_valid_pipeline_name(name: object) -> bool:
    # YAML reads ``123:``, ``null:`` and ``true:`` as non-strings.
    return isinstance(name, str) and _PIPELINE_NAME.fullmatch(name) is not None


def pipeline_var_stem(name: str) -> str:
    """``concept-driven-dev`` -> ``CONCEPT_DRIVEN_DEV`` (stem of ``PIPELINE_<STEM>_*``)."""
    return str(name).upper().replace("-", "_")


def _registered_providers(agent_meta_root=None) -> list[str]:
    """Return the registry-driven provider list (single source of truth, AC-4).

    ``providers.registered_provider_names()`` unions ``config/ai-providers.yaml``
    and ``config/provider-capabilities.yaml``. There is no hardcoded fallback
    provider list: an unreadable or empty registry is fail-safe — it yields no
    providers and logs a WARNING, so callers surface the broken registry through
    their own guards (``validate_pipelines`` flags every non-empty
    ``providers.include``/``exclude`` entry) instead of rendering a stale
    provider set that silently misses a newly registered one.
    """
    root = Path(agent_meta_root) if agent_meta_root is not None else _FRAMEWORK_ROOT
    try:
        names = registered_provider_names(root)
    except (OSError, ValueError, SyncError) as exc:
        _logger.warning(
            "provider registry unreadable (%s: %s) — no providers, no fallback "
            "list; fix the registry under %s",
            type(exc).__name__, exc, root,
        )
        return []
    if not names:
        _logger.warning(
            "provider registry under %s declares no providers — no provider "
            "blocks are rendered; add the providers to config/ai-providers.yaml",
            root,
        )
    return names


@lru_cache(maxsize=None)
def pipeline_notation(provider: str, config_dir) -> dict:
    """Return the ``pipeline_notation`` block for ``provider`` (Spec §2.3, AC-11).

    Config-backed replacement for the former ``_PROVIDER_NOTATION`` map: reads
    ``delegation-syntax.yaml`` from ``config_dir`` (case-insensitive provider
    lookup) and fails loud — ``SyncError`` — when the provider, its
    ``pipeline_notation`` block, or any required key is missing. There is no
    silent ``opencode``/``task()`` fallback (D6/F11).
    """
    config_dir = Path(config_dir)
    path = config_dir / "delegation-syntax.yaml"
    registry = load_yaml_file(path, on_error="raise", default={})
    syntax = registry.get("delegation_syntax", {}) if isinstance(registry, dict) else {}
    block = syntax.get(provider)
    if block is None:
        for name, candidate in syntax.items():
            if isinstance(name, str) and name.lower() == provider.lower():
                block = candidate
                break
    if not isinstance(block, dict) or not isinstance(block.get("pipeline_notation"), dict):
        raise SyncError(
            f"delegation-syntax.yaml: provider '{provider}' has no "
            f"'pipeline_notation' block ({path}) — every registered provider "
            "must declare one; there is no Opencode/task() fallback (AC-11)."
        )
    notation = block["pipeline_notation"]
    missing = [key for key in _PIPELINE_NOTATION_KEYS if key not in notation]
    if missing:
        raise SyncError(
            f"delegation-syntax.yaml: provider '{provider}' pipeline_notation "
            f"is incomplete ({path}) — missing: {', '.join(missing)} (AC-11)."
        )
    return notation


def _pipeline_notation_declared(provider: str, config_dir) -> bool:
    """True when ``delegation-syntax.yaml`` declares a block for ``provider``.

    The per-provider detail writer uses this to skip providers the framework
    does not declare (e.g. a synthetic probe provider) — they have no notation
    surface. A *declared* provider whose ``pipeline_notation`` block is missing
    or incomplete still fails loud in :func:`pipeline_notation` (AC-11).
    """
    path = Path(config_dir) / "delegation-syntax.yaml"
    registry = load_yaml_cached(path, on_error="raise", default={})
    syntax = registry.get("delegation_syntax", {}) if isinstance(registry, dict) else {}
    return any(
        isinstance(name, str) and name.lower() == provider.lower() for name in syntax
    )


def _pipeline_active_for_provider(pipeline: dict, provider: str) -> bool:
    """Return whether a pipeline is active for `provider` per its `providers` field.

    No `providers` field means active everywhere (backward compatible with
    pipelines that predate this field, e.g. quick-fix/bugfix).
    """
    providers_cfg = pipeline.get("providers")
    if not providers_cfg:
        return True
    default = providers_cfg.get("default", "active")
    if default == "active":
        return provider not in providers_cfg.get("exclude", [])
    return provider in providers_cfg.get("include", [])


def _stage_requires_approval(stage: dict, pipeline: dict) -> bool:
    """Return whether `stage` needs explicit user approval before it runs.

    Stage-level `requires_approval` overrides the pipeline-level
    `approval_default`. Neither field set means `False` — backward
    compatible with pipelines that predate this mechanism.
    """
    return bool(stage.get("requires_approval", pipeline.get("approval_default", False)))


@lru_cache(maxsize=None)
def load_quality_pipelines(agent_meta_root: str) -> dict:
    """Load quality_pipelines from config/role-defaults.yaml.

    Cached per ``agent_meta_root`` (process lifetime) — read-only framework
    config, re-parsed on every call otherwise (#553 perf hotspot).

    Loads via the canonical single-file loader (Issue #479, fail-soft): an
    absent/malformed file or missing PyYAML yields {} — optional-file
    semantics, same as the former hand-rolled loader.
    """
    defaults_path = os.path.join(agent_meta_root, "config", "role-defaults.yaml")
    config = load_yaml_file(Path(defaults_path), on_error="default", default={})
    return config.get("quality_pipelines", {})


def pipeline_delegate_targets(agent_meta_root, config: Mapping) -> frozenset[str]:
    """``pipeline:<name>`` for every framework and project pipeline (IC-6).

    Shared by the routing collector (fragment validation) and the resolver so
    ``not_for.delegate_to`` accepts the same pipeline names on both paths.
    """
    project = config.get("quality-pipelines") if isinstance(config, Mapping) else {}
    project = project if isinstance(project, Mapping) else {}
    try:
        framework = load_quality_pipelines(str(agent_meta_root))
    except Exception:  # noqa: BLE001 - callers report unreadable framework files
        framework = {}
    names = set(framework if isinstance(framework, Mapping) else ())
    for section in ("overrides", "custom-pipelines"):
        values = project.get(section)
        if isinstance(values, Mapping):
            names |= set(values)
    return frozenset(f"pipeline:{name}" for name in names)


def load_pipeline_overrides(config_path: str) -> dict:
    """Load quality-pipelines Overrides from .meta-config/project.yaml.

    Fail-soft (Issue #479): absent/malformed overrides file or missing PyYAML
    yield {} — the overrides are optional by design.
    """
    config = load_yaml_file(Path(config_path), on_error="default", default={})
    return config.get("quality-pipelines", {})


def _mapping(value: object) -> Mapping:
    """``value`` when it is a mapping, else an empty one."""
    return value if isinstance(value, Mapping) else {}


def _loop_role(stage: Mapping, pairs: list, key: str) -> object:
    """``key`` of the resolved loop of a loop stage, else ``None``.

    Tolerates missing pairs and an unresolvable ``loop_ref`` (returns ``None``).
    """
    if stage.get("mode") != "loop":
        return None
    return (resolve_stage_loop(stage, pairs) or {}).get(key)


def _stage_role(stage: Mapping, pairs: list) -> object:
    """Who is responsible for the stage: the critic of a loop, else ``agent``."""
    return _loop_role(stage, pairs, "critic") or stage.get("agent")


def _merge_stage(
    stage_id: str, stage: Mapping, stage_override: Mapping, pairs: list = (),
) -> dict:
    """Merge one id-keyed stage override (IC-13); the key supplies a missing ``id``.

    ``loop`` and ``loop_ref`` exclude each other: setting one drops the inherited
    other. ``None`` removes a field. Nested fields are replaced as a whole.

    A differing stage role without an explicit ``select`` drops the inherited
    ``select``; a differing loop generator without an explicit ``rework_from``
    drops the inherited ``rework_from`` (resolved through ``loop_ref``).

    An ``id`` in the body still wins over the key; check_pipeline_config()
    reports the mismatch instead of changing this precedence.
    """
    merged = {**stage, **stage_override}
    for field, other in (("loop", "loop_ref"), ("loop_ref", "loop")):
        if stage_override.get(field) is not None and other not in stage_override:
            merged.pop(other, None)
    if "select" not in stage_override and merged.get("select") is not None:
        if _stage_role(merged, pairs) != _stage_role(stage, pairs):
            merged.pop("select", None)
    if "rework_from" not in stage_override and merged.get("rework_from") is not None:
        if _loop_role(merged, pairs, "generator") != _loop_role(stage, pairs, "generator"):
            merged.pop("rework_from", None)
    return {"id": stage_id, **{key: val for key, val in merged.items() if val is not None}}


def apply_overrides(base: dict, overrides: dict, *, reflection_pairs: list = ()) -> dict:
    """Merge overrides: {**base, **override} per pipeline.

    Handles two override sources:
    - overrides.get('overrides')   -> modify existing base pipelines
    - overrides.get('custom-pipelines') -> add new project-specific pipelines

    ``reflection_pairs`` resolves ``loop_ref`` roles when deciding whether an
    override keeps the inherited ``select`` / ``rework_from`` (IC-13).

    Entries that must be mappings but are not are ignored; check_pipeline_config()
    reports them.
    """
    result = dict(base)
    overrides = _mapping(overrides)

    # Apply explicit overrides to existing pipelines
    for name, override in _mapping(overrides.get("overrides")).items():
        if not isinstance(override, Mapping) or not isinstance(result.get(name, {}), Mapping):
            continue
        if name not in result:
            # New pipeline from overrides (if not explicitly disabled)
            if override.get("enabled", True):
                result[name] = override
            continue

        if override.get("enabled") is False:
            result.pop(name, None)
            continue

        merged_pipeline = {**result[name], **override}

        # Stage-level merging: override may supply stages as list or dict keyed by id
        base_stages = result[name].get("stages", [])
        override_stages = override.get("stages")
        if override_stages is not None:
            if isinstance(override_stages, list):
                merged_pipeline["stages"] = override_stages
            elif isinstance(override_stages, dict) and isinstance(base_stages, list):
                # Dict keyed by stage id -> merge into base stages list. A base
                # stage without a usable id keeps its place under its index.
                base_by_id = {
                    s["id"] if isinstance(s, dict) and isinstance(s.get("id"), str) else index: s
                    for index, s in enumerate(base_stages)
                }
                for stage_id, stage_override in override_stages.items():
                    if isinstance(stage_override, dict):
                        base_by_id[stage_id] = _merge_stage(
                            stage_id, _mapping(base_by_id.get(stage_id)), stage_override,
                            reflection_pairs)
                merged_pipeline["stages"] = list(base_by_id.values())

        result[name] = merged_pipeline

    # Add custom pipelines
    for name, custom in _mapping(overrides.get("custom-pipelines")).items():
        if isinstance(custom, Mapping):
            result[name] = custom

    return result


def signal_problems(base: dict, overrides: object):
    """Yield ``(section, name, problem)`` per signal that must not reach a routing line.

    Judges the raw entries, also disabled ones; ``section`` is ``""`` for the
    framework, else the key below ``quality-pipelines``. Used by the routing
    resolver (aborts the sync) and check_pipeline_config() (blocks the save).
    """
    sections = [("", base)] + [(key, _mapping(overrides).get(key))
                               for key in ("overrides", "custom-pipelines")]
    for section, pipelines in sections:
        for name, pipeline in _mapping(pipelines).items():
            signals = _mapping(pipeline).get("signal_keywords")
            for signal in signals if isinstance(signals, list) else []:
                problem = text_problem(str(signal))  # the renderer stringifies too
                if problem:
                    yield section, name, problem


def _double_loop_error(name: str, stage: Mapping) -> str:
    return (f"Pipeline '{name}': stage '{stage.get('id')}' defines "
            f"both 'loop' and 'loop_ref' — use exactly one loop source.")


def _validate_pipeline_composition(pipelines: dict, name: str, pipeline: dict) -> list[str]:
    """Check run_pipeline references for missing targets, cycles, and depth limit."""
    errors = []
    max_depth = pipeline.get("max_depth", DEFAULT_MAX_DEPTH)

    def _walk(current_name: str, visited: list[str], depth: int) -> None:
        if depth > max_depth:
            errors.append(
                f"Pipeline '{name}': run_pipeline nesting exceeds max_depth="
                f"{max_depth} (path: {' -> '.join(visited)})"
            )
            return
        current = pipelines.get(current_name)
        if current is None:
            errors.append(
                f"Pipeline '{name}': referenced pipeline '{current_name}' not found"
            )
            return
        current_stages = current.get("stages", [])
        if not isinstance(current_stages, list):
            return  # malformed structure already reported by validate_pipelines()
        for stage in current_stages:
            if not isinstance(stage, dict):
                continue
            ref = stage.get("run_pipeline")
            if not ref:
                continue
            if ref in visited:
                errors.append(
                    f"Pipeline '{name}': circular run_pipeline reference "
                    f"({' -> '.join(visited + [ref])})"
                )
                continue
            _walk(ref, visited + [ref], depth + 1)

    _walk(name, [name], 1)
    return errors


def _safe_load_reflection_pairs(agent_meta_root=None, *, config=None) -> list:
    """Load *effective* reflection pairs (framework + project overrides).

    Default source for `loop_ref` resolution when the caller does not pass an
    explicit list. Mirrors the broad fallback already applied in config.py so a
    malformed role-defaults.yaml cannot crash rendering.

    ``config`` is the consumer's loaded project config; when given, its
    ``reflection-pairs.overrides`` are used instead of agent-meta's own tracked
    ``.meta-config/project.yaml`` (same source as ``config._effective_pairs``).

    Catches ``SystemExit`` on purpose: the PyYAML-absent path in
    ``_require_yaml()`` raises ``SystemExit`` (not ``Exception``), which must not
    abort sync rendering (L7). ``KeyboardInterrupt`` propagates (#1155).
    Project overrides are applied here so a project override of a pair
    actually reaches the render path (M4).
    """
    try:
        if isinstance(config, Mapping):
            root = Path(agent_meta_root) if agent_meta_root is not None else _FRAMEWORK_ROOT
            pairs = load_reflection_pairs(str(root / "config"))
            return list(apply_project_overrides(
                pairs, load_project_overrides(dict(config))))
        return list(effective_reflection_pairs(agent_meta_root))
    except (Exception, SystemExit) as exc:
        _logger.debug(
            "reflection pairs unavailable (%s: %s) — loop_ref validation degraded",
            type(exc).__name__,
            exc,
        )
        return []


_TASK_REVIEW_STAGE_IDS = ("review-req", "review-quality")
_TASK_REVIEW_DEFAULT_MAX_ROUNDS = 4


def _validate_task_review_rounds(pipelines: dict, reflection_pairs: list) -> list[str]:
    """Validate the two-stage task review round cap (IC-08, AC-21/AC-22).

    Each stage whose id is ``review-req`` or ``review-quality`` must resolve a
    ``loop_ref`` pointing at a reflection pair with an explicit
    ``max_iterations >= 1``. The sum of the resolved iterations across those
    stages must not exceed the pipeline's ``task-review.max-rounds`` (default
    ``4``). Violations are returned as error strings (fail-closed), each naming
    the offending pipeline.
    """
    errors: list[str] = []
    for name, pipeline in pipelines.items():
        if not isinstance(pipeline, dict):
            continue
        stages = pipeline.get("stages", [])
        if not isinstance(stages, list):
            continue
        review_stages = [
            stage
            for stage in stages
            if isinstance(stage, dict) and stage.get("id") in _TASK_REVIEW_STAGE_IDS
        ]
        if not review_stages:
            continue

        max_rounds = _TASK_REVIEW_DEFAULT_MAX_ROUNDS
        task_review = pipeline.get("task-review")
        if isinstance(task_review, dict):
            configured = task_review.get("max-rounds", _TASK_REVIEW_DEFAULT_MAX_ROUNDS)
            if isinstance(configured, int) and not isinstance(configured, bool) and configured >= 0:
                max_rounds = configured

        total = 0
        complete = True
        for stage in review_stages:
            stage_id = stage.get("id")
            loop_ref = stage.get("loop_ref")
            if not loop_ref:
                errors.append(
                    f"Pipeline '{name}': task-review stage '{stage_id}' must define a "
                    f"'loop_ref' resolving an explicit 'max_iterations' >= 1."
                )
                complete = False
                continue
            pair = find_pair(reflection_pairs, loop_ref)
            iterations = pair.get("max_iterations") if pair else None
            if not isinstance(iterations, int) or isinstance(iterations, bool) or iterations < 1:
                errors.append(
                    f"Pipeline '{name}': task-review stage '{stage_id}' loop_ref "
                    f"'{loop_ref}' must resolve an explicit 'max_iterations' >= 1."
                )
                complete = False
                continue
            total += iterations

        if complete and total > max_rounds:
            errors.append(
                f"Pipeline '{name}': task-review round cap exceeded — the review "
                f"stages resolve {total} iterations but 'task-review.max-rounds' is "
                f"{max_rounds}."
            )
    return errors


def _stage_dod_flag_inactive(stage: dict, active_dod: dict) -> bool:
    """True for a ``conditional`` stage whose ``dod_flag`` is off (not rendered).

    Same rule as ``_generate_pipeline_block`` (flag missing in ``active_dod`` =
    active), so validation and rendering cannot disagree.
    """
    if stage.get("mode") != "conditional":
        return False
    cond = _mapping(stage.get("condition"))
    return "dod_flag" in cond and not active_dod.get(cond["dod_flag"], True)


def validate_pipelines(
    pipelines: dict,
    available_roles: list,
    roles_config: dict | None = None,
    known_roles: set | None = None,
    reflection_pairs: list | None = None,
    agent_meta_root=None,
    active_dod: dict | None = None,
) -> list[str]:
    """Validate pipelines and return a list of error messages (empty = valid).

    Checks:
    - agent exists in available_roles
    - loop.generator / loop.critic exist (inline `loop` or resolved `loop_ref`)
    - no stage sets both `loop` and `loop_ref`; a `mode: loop` stage sets one
    - no circular orchestration (orchestrator agents inside pipelines)
    - providers field is well-formed (default/include/exclude, known providers)
    - run_pipeline composition: referenced pipelines exist, no cycles, depth limit
    - plan-driven stage roles: fallback_agent must be active; allowed_agents
      entries must be real roles somewhere in the system (typo guard)
    - two-stage task review (`review-req`/`review-quality`): each stage needs a
      `loop_ref` with an explicit `max_iterations >= 1`; their sum must fit the
      pipeline's `task-review.max-rounds` (default 4)

    known_roles: the full set of role names that exist as templates anywhere
      (not just the per-project active `roles:`). Used only to flag genuine
      typos in `allowed_agents` — a valid-but-inactive role there is normal
      (issue
    reflection_pairs: optional pre-resolved `reflection_pairs` list for
      `loop_ref` resolution; defaults to the framework role-defaults.
    active_dod: optional resolved DoD flags (IC-15 no. 18). A ``conditional``
      stage whose ``condition.dod_flag`` is inactive is not rendered, so its
      roles are not validated (no false positive, e.g. ``quick-fix``/``root-cause``
      with ``root-cause-required`` off). ``None`` validates every stage.
    """
    errors = []
    orchestrator_roles = {"orchestrator"}
    registered_providers = set(_registered_providers(agent_meta_root))
    if reflection_pairs is None:
        reflection_pairs = _safe_load_reflection_pairs()


    for name, pipeline in pipelines.items():
        stages = pipeline.get("stages", [])
        if not isinstance(stages, list):
            errors.append(
                f"Pipeline '{name}': 'stages' must be a list, got "
                f"{type(stages).__name__} (check for a malformed override in "
                f".meta-config/project.yaml)"
            )
            continue
        providers_cfg = pipeline.get("providers")
        if providers_cfg:
            default = providers_cfg.get("default", "active")
            if default not in ("active", "inactive"):
                errors.append(
                    f"Pipeline '{name}': providers.default must be 'active' or "
                    f"'inactive', got '{default}'"
                )
            for key in ("include", "exclude"):
                for p in providers_cfg.get(key, []):
                    if p not in registered_providers:
                        errors.append(
                            f"Pipeline '{name}': providers.{key} entry '{p}' is not "
                            f"a known provider "
                            f"({', '.join(sorted(registered_providers))})"
                        )

        approval_default = pipeline.get("approval_default")
        if approval_default is not None and not isinstance(approval_default, bool):
            errors.append(
                f"Pipeline '{name}': approval_default must be a boolean, got "
                f"{type(approval_default).__name__}"
            )

        errors.extend(_validate_pipeline_composition(pipelines, name, pipeline))

        for stage in stages:
            if not isinstance(stage, dict):
                errors.append(
                    f"Pipeline '{name}': stage entries must be mappings, got "
                    f"{type(stage).__name__}"
                )
                continue
            requires_approval = stage.get("requires_approval")
            if requires_approval is not None and not isinstance(requires_approval, bool):
                errors.append(
                    f"Pipeline '{name}': stage '{stage.get('id')}' requires_approval "
                    f"must be a boolean, got {type(requires_approval).__name__}"
                )

            loop_ref = stage.get("loop_ref")
            has_inline = isinstance(stage.get("loop"), dict)
            has_ref = bool(loop_ref)
            # Before the skips below: rendering never reads the shadowed `loop`.
            if has_inline and has_ref:
                errors.append(_double_loop_error(name, stage))

            if active_dod is not None and _stage_dod_flag_inactive(stage, active_dod):
                continue

            agent = stage.get("agent")
            if agent and agent not in available_roles:
                if stage.get("optional"):
                    continue  # Optional stages are skipped when role is not available
                errors.append(
                    f"Pipeline '{name}': stage '{stage.get('id')}' agent '{agent}' "
                    f"not found in available roles. "
                    f"Add '{agent}' to roles: in .meta-config/project.yaml to enable this pipeline."
                )

            mode = stage.get("mode")
            if mode == "loop" and not (has_inline and has_ref):
                if not has_inline and not has_ref:
                    errors.append(
                        f"Pipeline '{name}': stage '{stage.get('id')}' mode 'loop' "
                        f"requires 'loop' or 'loop_ref'."
                    )
                else:
                    loop = resolve_stage_loop(stage, reflection_pairs)
                    if has_ref and not loop:
                        errors.append(
                            f"Pipeline '{name}': stage '{stage.get('id')}' loop_ref "
                            f"'{loop_ref}' not found in reflection_pairs."
                        )
                    gen = loop.get("generator")
                    crit = loop.get("critic")
                    if gen and gen not in available_roles:
                        errors.append(
                            f"Pipeline '{name}': loop generator '{gen}' not found in available roles. "
                            f"Add '{gen}' to roles: in .meta-config/project.yaml to enable this pipeline."
                        )
                    if crit and crit not in available_roles:
                        errors.append(
                            f"Pipeline '{name}': loop critic '{crit}' not found in available roles. "
                            f"Add '{crit}' to roles: in .meta-config/project.yaml to enable this pipeline."
                        )

            if mode == "parallel_group":
                pg = stage.get("parallel_group", [])
                for item in pg:
                    sub_agent = item.get("agent")
                    if sub_agent and sub_agent not in available_roles:
                        errors.append(
                            f"Pipeline '{name}': parallel_group agent '{sub_agent}' "
                            f"not found in available roles. "
                            f"Add '{sub_agent}' to roles: in .meta-config/project.yaml to enable this pipeline."
                        )

            if mode == "plan-driven":
                pd = stage.get("plan-driven", {})
                fallback = pd.get("fallback_agent")
                if fallback and fallback not in available_roles:
                    errors.append(
                        f"Pipeline '{name}': stage '{stage.get('id')}' plan-driven "
                        f"fallback_agent '{fallback}' not found in available roles."
                    )
                # allowed_agents is an allowlist of OPTIONAL extra implementers
                # (issue #718) -- a project simply not having one of them active
                # (e.g. no frontend-component-engineer in a backend-only repo) is
                # normal, not a config error, and is filtered at render time.
                # But an entry that is a real role NOWHERE in the system is a
                # genuine typo worth catching, so validate against the full
                # known-role set (not the per-project active set) when available.
                if known_roles is not None:
                    for extra in pd.get("allowed_agents", []):
                        if extra and extra not in known_roles:
                            errors.append(
                                f"Pipeline '{name}': stage '{stage.get('id')}' "
                                f"plan-driven allowed_agents entry '{extra}' is not "
                                "a known role (typo? — it matches no agent template)."
                            )

            # Circular orchestration guard
            if agent in orchestrator_roles and not stage.get("allow_orchestrator"):
                errors.append(
                    f"Pipeline '{name}': stage '{stage.get('id')}' uses orchestrator "
                    f"agent '{agent}' — would create circular delegation"
                )

    # Consolidated hint for missing roles
    missing_roles = set()
    for err in errors:
        if "not found in available roles" in err:
            # Extract agent name from error message
            match = re.search(r"agent '([^']+)'", err)
            if match:
                missing_roles.add(match.group(1))
            match = re.search(r"generator '([^']+)'", err)
            if match:
                missing_roles.add(match.group(1))
            match = re.search(r"critic '([^']+)'", err)
            if match:
                missing_roles.add(match.group(1))
    if missing_roles:
        errors.append(
            f"Summary: {len(missing_roles)} missing role(s): {', '.join(sorted(missing_roles))}. "
            f"Add them to 'roles:' in .meta-config/project.yaml."
        )

    # Check plan-producer coupling (non-fatal warnings)
    if roles_config is not None:
        coupling_warnings = check_plan_producer_coupling(pipelines, roles_config)
        errors.extend(coupling_warnings)

    errors.extend(_validate_task_review_rounds(pipelines, reflection_pairs))

    return errors


# ---------------------------------------------------------------------------
# Shared config check for save and sync (spec IC-16)
# ---------------------------------------------------------------------------

# Required stage fields per mode, next to ``id``; nested ones: _missing_fields().
_REQUIRED_STAGE_FIELDS = {
    "sequential": ("agent", "task"),
    "parallel_group": ("parallel_group",),
    "fanout": ("agent",),
    "loop": ("agent", "task"),
    "conditional": ("agent", "task", "condition"),
    "plan-driven": (),
    "run_pipeline": ("run_pipeline",),
}
# Modes that allow a ``select`` field (IC-13); in all others it is an error.
_SELECT_MODES = ("sequential", "loop", "plan-driven", "conditional")
PIPELINE_MODES: tuple[str, ...] = tuple(_REQUIRED_STAGE_FIELDS)

# Expected types: a dict describes a mapping, a one-item list a list of that item.
# Fields whose type validate_pipelines() already checks are left out.
_MEMBER_SHAPE = {"agent": str, "task": str}
_PIPELINE_SHAPE = {
    "description": str, "enabled": bool, "max_depth": int, "signal_keywords": [str],
    "on_error": str, "providers": {"include": [str], "exclude": [str]},
    "task-review": {"max-rounds": int},
}
_STAGE_SHAPE = {
    "id": str, "agent": str, "task": str, "loop_ref": str, "run_pipeline": str,
    "select": str, "rework_from": str,
    "optional": bool, "allow_orchestrator": bool,
    "loop": {"generator": str, "critic": str, "max_iterations": int},
    "condition": {"dod_flag": str, "payload_flag": str, "type": str, "agent": str},
    "plan-driven": {"fallback_agent": str, "allowed_agents": [str]},
    "parallel_group": [_MEMBER_SHAPE],
    "fanout_items": [_MEMBER_SHAPE],
}
_TYPE_NAMES = {str: "text", bool: "true or false", int: "a whole number"}


def _shape_findings(value: object, shape, path: str) -> list[tuple[str, str]]:
    """Return ``(path, text)`` for every value whose type does not fit ``shape``."""
    if isinstance(shape, dict):
        if not isinstance(value, Mapping):
            return [(path, f"expected a mapping, got {_shown(value)}")]
        return [finding for key in shape if key in value
                for finding in _shape_findings(value[key], shape[key], f"{path}.{key}")]
    if isinstance(shape, list):
        if not isinstance(value, list):
            return [(path, f"expected a list, got {_shown(value)}")]
        return [finding for index, item in enumerate(value)
                for finding in _shape_findings(item, shape[0], f"{path}[{index}]")]
    if type(value) is shape:  # type() on purpose: bool is a subclass of int
        return []
    return [(path, f"expected {_TYPE_NAMES[shape]}, got {_shown(value)}")]


def _missing_fields(stage: Mapping, mode: str) -> list[str]:
    """Required fields of ``mode`` absent or empty in a stage with valid types.

    A loop stage without any loop source is reported by validate_pipelines().
    """
    missing = [field for field in ("id", *_REQUIRED_STAGE_FIELDS[mode]) if not stage.get(field)]
    if mode == "fanout" and not stage.get("task") and not stage.get("fanout_items"):
        missing.append("task")
    if mode == "parallel_group":
        missing += [f"parallel_group[{index}].{field}"
                    for index, member in enumerate(stage.get("parallel_group", []))
                    for field in ("agent", "task") if not member.get(field)]
    if mode == "loop" and "loop" in stage and not stage.get("loop_ref"):
        missing += [f"loop.{field}" for field in ("generator", "critic")
                    if not stage["loop"].get(field)]
    if mode == "plan-driven" and not stage.get("plan-driven", {}).get("fallback_agent"):
        missing.append("plan-driven.fallback_agent")
    return missing


def _ignored_override_findings(base: dict, overrides: object) -> list[str]:
    """Report override entries :func:`apply_overrides` skips because they are no mapping."""
    def _finding(source: str, path: str, value: object) -> str:
        return (f"pipeline.invalid-type: {source}: {path}: expected a mapping, got "
                f"{_shown(value)}; the entry is ignored")

    if overrides is not None and not isinstance(overrides, Mapping):
        return [_finding("override", "quality-pipelines", overrides)]
    findings = []
    for source, section in (("override", "overrides"), ("custom", "custom-pipelines")):
        entries = _mapping(overrides).get(section)
        path = f"quality-pipelines.{section}"
        if entries is not None and not isinstance(entries, Mapping):
            findings.append(_finding(source, path, entries))
        for name, entry in _mapping(entries).items():
            if not isinstance(entry, Mapping):
                findings.append(_finding(source, f"{path}.{name}", entry))
            elif section == "overrides" and name in base:
                findings += [_finding(source, f"{path}.{name}.stages.{stage_id}", stage)
                             for stage_id, stage in _mapping(entry.get("stages")).items()
                             if not isinstance(stage, Mapping)]
    return findings


def _selection_field_findings(
    name: str, stage: Mapping, mode: str, stage_path: str, source: str,
    stage_ids: set, selections,
) -> list[str]:
    """Findings for ``select`` and ``rework_from`` of one stage (IC-13, AC-39)."""
    findings = []
    stage_id = stage.get("id")
    select = _mapping(stage).get("select")
    if isinstance(select, str):
        prefix = (f"pipeline.invalid-selection: {source}: {stage_path}.select: "
                  f"Pipeline '{name}': stage '{stage_id}': ")
        if mode in PIPELINE_MODES and mode not in _SELECT_MODES:
            findings.append(prefix + f"select is not allowed for mode '{mode}'")
        if selections is not None and select not in selections:
            findings.append(prefix + f"unknown selection {_shown(select)}")
    rework_from = _mapping(stage).get("rework_from")
    if isinstance(rework_from, str):
        prefix = (f"pipeline.invalid-selection: {source}: {stage_path}.rework_from: "
                  f"Pipeline '{name}': stage '{stage_id}': ")
        if mode != "loop":
            findings.append(prefix + f"rework_from is only allowed for mode 'loop'")
        if rework_from == stage_id:
            findings.append(prefix + f"rework_from points to the stage itself "
                                      f"({_shown(rework_from)})")
        elif rework_from not in stage_ids:
            findings.append(prefix + f"rework_from refers to no stage in this pipeline "
                                      f"({_shown(rework_from)})")
    return findings


def lost_security_selections(base: Mapping, effective: Mapping, model) -> list[str]:
    """Warn when a framework stage loses a selection that names a security role.

    Compares the framework pipelines (``base``) with the effective, enabled
    pipelines of the same name (``effective``, IC-13). Disabled pipelines do not
    count. Covers ``select: null``, another stage role, list-form overrides and
    custom pipelines that replace a framework pipeline.
    """
    security = set(getattr(model, "security_roles", ()) or ())
    selections = _mapping(getattr(model, "selections", None))
    cache: dict = {}

    def _roles_of(selection: object) -> set:
        if selection not in cache:
            entry = _mapping(selections.get(selection))
            cache[selection] = {
                role for rule in entry.get("rules") or []
                if isinstance(rule, Mapping)
                for role in rule.get("roles") or []
                if isinstance(role, str) and role in security}
        return cache[selection]

    lost: set[str] = set()
    for name, pipeline in _mapping(base).items():
        if not isinstance(pipeline, Mapping) or not pipeline.get("enabled", True):
            continue
        active = _mapping(effective).get(name)
        if not isinstance(active, Mapping) or not active.get("enabled", True):
            continue
        base_stages = pipeline.get("stages")
        if not isinstance(base_stages, list):
            continue
        active_stages = active.get("stages")
        by_id = {stage.get("id"): stage for stage in active_stages
                 if isinstance(stage, Mapping)} if isinstance(active_stages, list) else {}
        for stage in base_stages:
            if not isinstance(stage, Mapping):
                continue
            selected = _mapping(stage).get("select")
            if not isinstance(selected, str):
                continue
            roles = _roles_of(selected)
            if not roles:
                continue
            active_stage = by_id.get(stage.get("id"))
            active_select = (_mapping(active_stage).get("select")
                             if isinstance(active_stage, Mapping) else None)
            if isinstance(active_select, str) and roles <= _roles_of(active_select):
                continue
            lost.add(
                f"routing.security-rule-disabled: pipeline: quality-pipelines.{name}"
                f".stages.{stage.get('id')}: stage no longer uses selection {selected!r}; "
                f"security role(s) {', '.join(sorted(roles))} are no longer selected")
    return sorted(lost)


def _pipeline_location(name: str, overrides: object) -> tuple[str, str]:
    """Return ``(source, path)`` of the entry that decides pipeline ``name``."""
    for source, section in (("custom", "custom-pipelines"), ("override", "overrides")):
        if isinstance(_mapping(_mapping(overrides).get(section)).get(name), Mapping):
            return source, f"quality-pipelines.{section}.{name}"
    return "framework", f"quality_pipelines.{name}"


def _new_stage_ids(base: dict, overrides: object, name: str) -> set:
    """Stage ids an id-keyed override adds to a framework pipeline."""
    override = _mapping(_mapping(_mapping(overrides).get("overrides")).get(name))
    stages = _mapping(base.get(name)).get("stages")
    known = [stage.get("id") for stage in stages if isinstance(stage, Mapping)] \
        if isinstance(stages, list) else []
    return {stage_id for stage_id in _mapping(override.get("stages")) if stage_id not in known}


def check_pipeline_config(
    base: dict, overrides: dict, *, known_roles: set[str], reflection_pairs: list,
    selections=None,
) -> list[str]:
    """Return every finding that blocks a save of the pipeline config (IC-16).

    Checks the effective state of ``base`` (framework pipelines) and ``overrides``
    (the project's ``quality-pipelines``) with :func:`validate_pipelines` against
    all ``known_roles`` (code ``pipeline.invalid``) and adds what that function
    does not cover. ``selections`` is the collection of known selection names
    (``None`` skips the unknown-selection check). Selection errors use the code
    ``pipeline.invalid-selection`` and abort the sync without a grace period.
    Messages read ``"<code>: <framework|override|custom>: <path>: <text>"``,
    sorted and unique. Never raises on malformed input.
    """
    findings = _ignored_override_findings(base, overrides)
    for name, override in _mapping(_mapping(overrides).get("overrides")).items():
        if name not in base and isinstance(override, Mapping) and override.get("enabled", True):
            findings.append(
                f"pipeline.stale-override: override: quality-pipelines.overrides.{name}: "
                f"the framework has no pipeline '{name}'; define a new pipeline under "
                "quality-pipelines.custom-pipelines or remove the entry")

    for section, name, problem in signal_problems(base, overrides):
        source, path = (("framework", f"quality_pipelines.{name}") if not section else
                        ("custom" if section == "custom-pipelines" else "override",
                         f"quality-pipelines.{section}.{name}"))
        findings.append(
            f"pipeline.invalid-signal: {source}: {path}.signal_keywords: {problem}")

    # The dict form merges by key, so a differing body id renames the stage.
    # A disabled or fully replaced override renames nothing.
    replaced = _mapping(_mapping(overrides).get("custom-pipelines"))
    for name, override in _mapping(_mapping(overrides).get("overrides")).items():
        if _mapping(override).get("enabled") is False or isinstance(replaced.get(name), Mapping):
            continue
        for key, stage in _mapping(_mapping(override).get("stages")).items():
            stage_id = _mapping(stage).get("id")
            if stage_id is not None and stage_id != key:
                findings.append(
                    f"pipeline.id-mismatch: override: quality-pipelines.overrides.{name}"
                    f".stages.{key}.id: {_shown(stage_id)} differs from the key {_shown(key)}")

    effective = apply_overrides(base, overrides, reflection_pairs=reflection_pairs)
    type_findings = []
    valid_names = {}
    for name, pipeline in effective.items():
        source, path = _pipeline_location(name, overrides)
        if not is_valid_pipeline_name(name):
            findings.append(
                f"pipeline.invalid-name: {source}: {path}: the name {_shown(name)} must match "
                f"^{_PIPELINE_NAME.pattern}$; the pipeline is skipped")
            continue
        valid_names[name] = pipeline
        shapes = _shape_findings(pipeline, _PIPELINE_SHAPE, path)
        rounds = _mapping(_mapping(pipeline).get("task-review")).get("max-rounds")
        if type(rounds) is int and rounds < 1:
            findings.append(f"pipeline.out-of-range: {source}: {path}.task-review.max-rounds: "
                            f"must be at least 1, got {rounds}")
        stages = _mapping(pipeline).get("stages")
        stage_list = stages if isinstance(stages, list) else []
        stage_ids = {_mapping(s).get("id") for s in stage_list
                     if isinstance(_mapping(s).get("id"), str)}
        new_ids = _new_stage_ids(base, overrides, name) if source == "override" else set()
        seen_ids: set = set()
        for index, stage in enumerate(stage_list):
            if not isinstance(stage, Mapping):
                continue  # reported by validate_pipelines()
            stage_path = f"{path}.stages.{stage.get('id') or index}"
            stage_shapes = _shape_findings(stage, _STAGE_SHAPE, stage_path)
            shapes += stage_shapes
            stage_id = stage.get("id")
            if isinstance(stage_id, str) and stage_id:
                if stage_id in seen_ids:
                    findings.append(f"pipeline.duplicate-id: {source}: {stage_path}.id: "
                                    f"the stage id {_shown(stage_id)} is used more than once")
                seen_ids.add(stage_id)
            # Also emitted here: a type error elsewhere skips validate_pipelines().
            if isinstance(stage.get("loop"), dict) and stage.get("loop_ref"):
                findings.append(
                    f"pipeline.invalid: {source}: {path}: {_double_loop_error(name, stage)}")
            iterations = _mapping(stage.get("loop")).get("max_iterations")
            if type(iterations) is int and iterations < 1:
                findings.append(f"pipeline.out-of-range: {source}: {stage_path}.loop.max_iterations: "
                                f"must be at least 1, got {iterations}")
            mode = stage.get("mode", "sequential")
            if mode not in PIPELINE_MODES:
                findings.append(
                    f"pipeline.unknown-mode: {source}: {stage_path}.mode: unknown mode "
                    f"{_shown(mode)}, the stage is not rendered; expected one of "
                    f"{', '.join(PIPELINE_MODES)}")
            elif not stage_shapes:
                code, hint = "pipeline.missing-field", ""
                if stage.get("id") in new_ids:
                    code = "pipeline.incomplete-stage"
                    hint = (f"; the framework pipeline has no stage '{stage['id']}', "
                            "so the entry must be complete")
                findings += [f"{code}: {source}: {stage_path}.{field}: required for mode "
                             f"'{mode}'{hint}" for field in _missing_fields(stage, mode)]
            findings += _selection_field_findings(
                name, stage, mode, stage_path, source, stage_ids, selections)
        type_findings += [f"pipeline.invalid-type: {source}: {where}: {text}"
                          for where, text in shapes]
    findings += type_findings

    if not type_findings:  # validate_pipelines() relies on correct types
        for error in validate_pipelines(valid_names, sorted(known_roles), known_roles=known_roles,
                                        reflection_pairs=reflection_pairs):
            named = re.match(r"Pipeline '([^']+)'", error)
            if named:  # skips the "Summary:" line, a repetition
                source, path = _pipeline_location(named.group(1), overrides)
                findings.append(f"pipeline.invalid: {source}: {path}: {error}")
    return sorted(set(findings))


def _stage_items(pipeline: object) -> list[tuple[object, Mapping]]:
    """``(id or index, stage)`` for the list form and the id-keyed form."""
    stages = _mapping(pipeline).get("stages")
    items = stages.items() if isinstance(stages, Mapping) else \
        enumerate(stages if isinstance(stages, list) else [])
    return [(_mapping(stage).get("id") or key, _mapping(stage)) for key, stage in items]


def _unknown_key_notices(base: dict, overrides: object) -> list[str]:
    """Keys that no reader knows but that look like a typo of a known one."""
    shipped = [_mapping(pipeline) for pipeline in base.values()]
    pipeline_keys = {*_PIPELINE_SHAPE, "stages", "approval_default", "accepts_plan_ref",
                     *(str(key) for pipeline in shipped for key in pipeline)}
    stage_keys = {*_STAGE_SHAPE, "mode", "requires_approval",
                  *(str(key) for pipeline in shipped
                    for _, stage in _stage_items(pipeline) for key in stage)}
    notices: list[str] = []

    def _check(source: str, path: str, mapping: object, known: set) -> None:
        for key in _mapping(mapping):
            if key in known:
                continue
            close = difflib.get_close_matches(str(key), sorted(known), n=1, cutoff=0.8)
            if close:
                notices.append(f"pipeline.unknown-key: {source}: {path}.{key}: unknown key "
                               f"without effect, did you mean '{close[0]}'?")

    _check("override", "quality-pipelines", overrides, {"overrides", "custom-pipelines"})
    for source, section in (("override", "overrides"), ("custom", "custom-pipelines")):
        for name, pipeline in _mapping(_mapping(overrides).get(section)).items():
            path = f"quality-pipelines.{section}.{name}"
            _check(source, path, pipeline, pipeline_keys)
            for stage_id, stage in _stage_items(pipeline):
                _check(source, f"{path}.stages.{stage_id}", stage, stage_keys)
    return notices


def pipeline_config_notices(base: dict, overrides: dict) -> list[str]:
    """Return allowed but noteworthy overrides: worth a warning, never blocking (IC-16)."""
    notices = [
        f"pipeline.disabled-unknown: override: quality-pipelines.overrides.{name}: "
        f"disables '{name}', but the framework has no such pipeline; the entry has no effect"
        for name, override in _mapping(_mapping(overrides).get("overrides")).items()
        if name not in base and isinstance(override, Mapping) and not override.get("enabled", True)
    ]
    notices += [
        f"pipeline.replaces-framework: custom: quality-pipelines.custom-pipelines.{name}: "
        f"replaces the framework pipeline '{name}' completely"
        for name, custom in _mapping(_mapping(overrides).get("custom-pipelines")).items()
        if name in base and isinstance(custom, Mapping)
    ]
    notices += _unknown_key_notices(base, overrides)
    return sorted(notices)


def check_plan_producer_coupling(pipelines: dict, roles_config: dict) -> list[str]:
    """Check that every pipeline with plan-driven stages has a declared producer.

    Returns a list of warning messages (non-fatal). Empty list = consistent.
    """
    warnings = []
    roles = roles_config.get("roles", {})

    plan_driven_pipelines = set()
    for name, pipeline in pipelines.items():
        if not pipeline.get("enabled", True):
            continue
        stages = pipeline.get("stages", [])
        if not isinstance(stages, list):
            continue  # malformed structure already reported by validate_pipelines()
        for stage in stages:
            if not isinstance(stage, dict):
                continue
            if stage.get("mode") == "plan-driven":
                plan_driven_pipelines.add(name)

    if not plan_driven_pipelines:
        return warnings

    producers_by_pipeline: dict[str, list[str]] = {}
    for role_name, role_info in roles.items():
        produces = role_info.get("produces", {})
        plan_cfg = produces.get("plan")
        if plan_cfg and plan_cfg.get("pipeline"):
            pipeline_name = plan_cfg["pipeline"]
            producers_by_pipeline.setdefault(pipeline_name, []).append(role_name)

    missing = plan_driven_pipelines - set(producers_by_pipeline.keys())
    for pipeline_name in sorted(missing):
        warnings.append(
            f"Pipeline '{pipeline_name}' has plan-driven stage(s) but no role "
            f"declares produces.plan.pipeline = '{pipeline_name}'. "
            f"Add a 'produces:' block to the planner role in config/role-defaults.yaml."
        )

    for pipeline_name, producers in producers_by_pipeline.items():
        if pipeline_name not in pipelines:
            warnings.append(
                f"Role(s) {', '.join(producers)} declare produces.plan.pipeline = "
                f"'{pipeline_name}' but this pipeline does not exist."
            )
        elif pipeline_name not in plan_driven_pipelines:
            warnings.append(
                f"Role(s) {', '.join(producers)} declare produces.plan.pipeline = "
                f"'{pipeline_name}' but this pipeline has no plan-driven stages."
            )

    return warnings


def parse_plan_ref(plan_path: str) -> dict:
    """Parse a plan markdown file and extract stage-to-agent mappings.

    Recognizes two sources of stage-to-agent information, in priority order:
    1. Frontmatter field `pipeline_stages:` — explicit mapping of pipeline
       stage IDs to step numbers: ``{implement: 4, verify: 5}``
    2. Steps table (markdown table with columns Step and Agent) — treated
       as fallback: step_index → agent mapping, consumer must match stage
       IDs to step indices externally.

    Returns:
        dict with keys:
        - 'stages': dict[str, int]  — {stage_id: step_number} from frontmatter
        - 'steps':  dict[int, str]  — {step_number: agent_name} from table
        - 'raw_agents': list[str]    — all agent names found in the plan
        - 'file_exists': bool
    """
    result = {
        "stages": {},
        "steps": {},
        "raw_agents": [],
        "file_exists": False,
    }

    if not os.path.exists(plan_path):
        return result

    result["file_exists"] = True

    with open(plan_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Frontmatter parsing via the canonical frontmatter module (Issue #473):
    # replaces the former inline regex + inline `import yaml` duplicate.
    # parse_frontmatter_text is fail-soft ({}) — a missing/unparseable
    # pipeline_stages block simply leaves result["stages"] at its
    # already-initialized empty default.
    fm_block, _ = split_frontmatter(content)
    if fm_block:
        fm = parse_frontmatter_text(content)
        ps = fm.get("pipeline_stages")
        if isinstance(ps, dict):
            try:
                result["stages"] = {str(k): int(v) for k, v in ps.items()}
            except (TypeError, ValueError) as e:
                # A non-numeric stage value (TypeError/ValueError from
                # int(v)) falls back to the already-initialized empty
                # result["stages"] rather than aborting plan-ref parsing
                # entirely.
                _logger.debug("parse_plan_ref: pipeline_stages frontmatter ignored for %s: %s: %s", plan_path, type(e).__name__, e)

    table_pattern = re.compile(
        r'^\|\s*(\d+)\s*\|\s*.+?\|\s*`?(\w[\w-]*)`?\s*\|',
        re.MULTILINE,
    )
    for match in table_pattern.finditer(content):
        step_num = int(match.group(1))
        agent = match.group(2)
        result["steps"][step_num] = agent
        if agent not in result["raw_agents"]:
            result["raw_agents"].append(agent)

    return result


def plan_agents(stage: Mapping, active_roles: Collection[str]) -> list[str]:
    """Roles a plan may name at *stage*: the project's list, else every active worker (IC-13)."""
    return list((stage.get("plan-driven") or {}).get("allowed_agents") or ()) or sorted(
        role for role in active_roles if role != "orchestrator")


def validate_plan_ref(
    plan_path: str,
    pipeline_name: str,
    stage_id: str,
    fallback_agent: str,
    allowed_agents: list[str],
) -> list[str]:
    """Validate a plan file against a pipeline's plan-driven stage constraints.

    Callers pass ``plan_agents(stage, active_roles)`` as ``allowed_agents``. This
    helper has no caller under ``scripts/`` today (IC-13).

    Returns:
        list of error messages (empty = valid plan_ref for this stage).
    """
    errors = []
    plan = parse_plan_ref(plan_path)

    if not plan["file_exists"]:
        errors.append(
            f"Plan file '{plan_path}' does not exist. "
            f"Check the plan_ref path in the payload."
        )
        return errors

    if plan["stages"]:
        if stage_id not in plan["stages"]:
            errors.append(
                f"Plan file '{plan_path}' has pipeline_stages frontmatter "
                f"but stage '{stage_id}' is not mapped. "
                f"Available stages: {', '.join(sorted(plan['stages'].keys()))}."
            )
            return errors
        step_num = plan["stages"][stage_id]
        agent = plan["steps"].get(step_num)
    else:
        if not plan["steps"]:
            errors.append(
                f"Plan file '{plan_path}' contains no parsable steps table. "
                f"Expected format: | # | Step | Agent | ... |"
            )
            return errors
        return errors

    if agent is None:
        errors.append(
            f"Plan stage '{stage_id}' maps to step {step_num}, "
            f"but step {step_num} has no agent assigned."
        )
        return errors

    if allowed_agents and agent not in allowed_agents:
        errors.append(
            f"Plan assigns agent '{agent}' to stage '{stage_id}', "
            f"but pipeline '{pipeline_name}' only allows: "
            f"{', '.join(allowed_agents)}. "
            f"Fallback agent '{fallback_agent}' will be used instead."
        )

    return errors


# ---------------------------------------------------------------------------
# Active-set filter (IC-18 no. 2, Spec §4.4)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PipelineDrop:
    """A pipeline removed because a required stage role is not in the ActiveSet."""

    pipeline: str
    missing_roles: tuple
    dropped_stages: tuple


def _stage_roles(stage: dict, reflection_pairs: list) -> set:
    """Roles a stage needs when it is rendered (agent, group members, loop pair, fallback)."""
    roles = set()
    if stage.get("agent"):
        roles.add(stage["agent"])
    for item in stage.get("parallel_group") or []:
        if isinstance(item, dict) and item.get("agent"):
            roles.add(item["agent"])
    if stage.get("mode") == "loop":
        loop = resolve_stage_loop(stage, reflection_pairs) or {}
        roles.update(r for r in (loop.get("generator"), loop.get("critic")) if r)
    if stage.get("mode") == "plan-driven":
        fallback = (stage.get("plan-driven") or {}).get("fallback_agent")
        if fallback:
            roles.add(fallback)
    return roles


def _intersect_allowed_agents(stage: dict, roles) -> dict:
    """Plan-driven ``allowed_agents`` restricted to the active roles (IC-18 no. 3).

    Returns the very same ``stage`` object when nothing changes, else a copy
    (inputs are shared/cached and must not be mutated). If the intersection
    would be empty, the restriction falls back to ``[fallback_agent]`` instead of
    an empty list -- the renderer reads an empty list as "no restriction". Without a
    ``fallback_agent`` the stage is left unchanged.
    """
    if stage.get("mode") != "plan-driven":
        return stage
    plan = stage.get("plan-driven") or {}
    fallback = plan.get("fallback_agent")
    if not fallback:
        return stage  # never produce an empty list (= "no restriction") without a fallback
    allowed = plan.get("allowed_agents") or []
    narrowed = [agent for agent in allowed if agent in roles]
    if len(narrowed) == len(allowed):
        return stage
    return {**stage, "plan-driven": {**plan, "allowed_agents": narrowed or [fallback]}}


def _dod_flag_off(stage: dict, active_dod: Mapping | None, variables: Mapping) -> bool:
    """Inactive ``dod_flag`` of a conditional stage (same rule as the renderer).

    ``active_dod`` (resolved DoD) wins; without it the ``DOD_<FLAG>`` variable
    is consulted, and an unknown flag counts as active (renderer default).
    """
    if active_dod is not None:
        return _stage_dod_flag_inactive(stage, active_dod)  # one rule set
    if stage.get("mode") != "conditional":
        return False
    flag = _mapping(stage.get("condition")).get("dod_flag")
    if not flag:
        return False
    return variables.get("DOD_" + flag.upper().replace("-", "_")) == "false"


def filter_pipelines_by_active_set(
    effective: dict,
    active: "ActiveSet",
    variables: Mapping[str, str],
    *,
    active_dod: Mapping | None = None,
    reflection_pairs: list | None = None,
) -> tuple:
    """Drop pipelines whose required stage roles are not in ``active.roles``.

    Rule (Spec §4.4): a pipeline stays when every **required** stage role is
    active, including the reflection-loop generator/critic and ``parallel_group``
    members. Not required are stages with an inactive ``dod_flag`` and stages
    marked ``optional`` (an optional stage with an inactive role is removed from
    the surviving pipeline). Plan-driven ``allowed_agents`` of surviving pipelines
    are intersected with ``active.roles`` (IC-18 no. 3, AC-47). A ``run_pipeline`` reference to a dropped pipeline
    drops the referencing pipeline too. Disabled pipelines pass through untouched
    (they are not rendered anyway).

    Pure: ``effective`` (and its shared nested stage dicts) is never mutated.
    Returns ``(surviving pipelines in input order, drops sorted by pipeline)``.
    """
    if reflection_pairs is None:
        reflection_pairs = _safe_load_reflection_pairs()
    roles = active.roles
    result: dict = {}
    drops: dict = {}

    for name, pipeline in effective.items():
        stages = pipeline.get("stages", []) if isinstance(pipeline, dict) else None
        if not isinstance(stages, list) or not pipeline.get("enabled", True):
            result[name] = pipeline
            continue
        missing: set = set()
        bad_stages: list = []
        kept: list = []
        modified = False
        for stage in stages:
            if not isinstance(stage, dict) or _dod_flag_off(stage, active_dod, variables):
                kept.append(stage)
                continue
            stage_missing = {r for r in _stage_roles(stage, reflection_pairs) if r not in roles}
            if stage_missing and stage.get("optional"):
                continue  # inactive optional stage: removed, pipeline survives
            if stage_missing:
                missing |= stage_missing
                bad_stages.append(str(stage.get("id", "")))
            narrowed = _intersect_allowed_agents(stage, roles)
            if narrowed is not stage:
                modified = True
            kept.append(narrowed)
        if missing:
            drops[name] = PipelineDrop(name, tuple(sorted(missing)), tuple(bad_stages))
        elif modified or len(kept) != len(stages):
            result[name] = {**pipeline, "stages": kept}
        else:
            result[name] = pipeline

    # Transitive: a pipeline referencing a dropped pipeline via run_pipeline.
    changed = True
    while changed:
        changed = False
        for name in list(result):
            pipeline = result[name]
            stages = pipeline.get("stages", []) if isinstance(pipeline, dict) else []
            if not isinstance(stages, list) or not pipeline.get("enabled", True):
                continue
            via = [
                (st, drops[st["run_pipeline"]]) for st in stages
                if isinstance(st, dict) and st.get("mode") == "run_pipeline"
                and st.get("run_pipeline") in drops
                and not _dod_flag_off(st, active_dod, variables)
            ]
            if via:
                missing = sorted({r for _, d in via for r in d.missing_roles})
                drops[name] = PipelineDrop(
                    name, tuple(missing), tuple(str(st.get("id", "")) for st, _ in via))
                del result[name]
                changed = True

    return result, [drops[n] for n in sorted(drops)]


def effective_signal_pipelines(
    agent_meta_root: Path, config: Mapping[str, Any], active_set: "ActiveSet",
) -> dict:
    """Effective pipelines whose ``signal_keywords`` render a routing-table row.

    Mirrors the render path: framework pipelines plus project overrides,
    ``se-`` pipelines only with ``se-focus``, malformed ``stages`` dropped and
    the ActiveSet filter of IC-18 no. 2 applied. Only pipelines with signals
    remain — the set that actually renders an intent-routing row.
    """
    pipelines = load_quality_pipelines(str(agent_meta_root))
    effective = apply_overrides(
        pipelines, config.get("quality-pipelines", {}),
        reflection_pairs=_safe_load_reflection_pairs(agent_meta_root, config=config))

    if not bool(config.get("se-focus", False)):
        effective = {
            name: pipeline for name, pipeline in effective.items()
            if not name.startswith("se-")
        }

    effective = {
        name: pipeline for name, pipeline in effective.items()
        if isinstance(pipeline.get("stages", []), list)
    }

    effective, _drops = filter_pipelines_by_active_set(
        effective, active_set, {}, active_dod=resolve_dod(config, agent_meta_root))
    return {
        name: pipeline for name, pipeline in effective.items()
        if pipeline.get("signal_keywords")
    }


_ALLOWLIST_NOTE = (
    "NOTE: `roles:` is an allowlist - if your project has no `roles:` key yet, adding "
    "one restricts it to the listed roles, so list ALL roles you want to keep, not only this one"
)


def _role_gate_advice(role: str, groups: Mapping) -> str:
    """Activation advice for one missing role, resolved from the gate groups (no allowlist needed)."""
    from .roles import _role_matches_patterns

    for group, spec in sorted(groups.items()):
        spec = spec or {}
        if not _role_matches_patterns(role, [str(p) for p in spec.get("role_patterns") or []]):
            continue
        predicate = spec.get("config_predicate") or {}
        kind = predicate.get("kind")
        if kind == "roles_membership":
            members = [str(r) for r in predicate.get("roles") or []]
            listed = ", ".join(f"`{m}`" for m in members)
            if predicate.get("mode", "any") == "all" and len(members) > 1:
                need = f"needs BOTH {' AND '.join(f'`{m}`' for m in members)}" if len(members) == 2 else f"needs ALL of {listed}"
                return (f"'{role}': gate `{group}` is off by default and {need} in `roles:`. "
                        + _ALLOWLIST_NOTE)
            return (f"'{role}': gate `{group}` is off by default. Enable it by listing {listed} "
                    f"in `roles:` - " + _ALLOWLIST_NOTE)
        if kind == "config_flag":
            return (f"'{role}': gate `{group}` is off by default. Enable it with "
                    f"`{predicate.get('path', '')}: true` in .meta-config/project.yaml")
        return f"'{role}': activation group `{group}` is disabled by default"
    return f"'{role}': list it in `roles:` (the allowlist excludes it). " + _ALLOWLIST_NOTE


def format_pipeline_drop(drop: PipelineDrop, active: "ActiveSet", agent_meta_root=None) -> str:
    """WARN text ``active-set.pipeline-dropped`` (pipeline, missing roles, way to enable).

    The gate group of each missing role is resolved from ``role-defaults.yaml``
    (``activation_groups`` + ``role_patterns``), independent of any allowlist, so the
    advice is correct in the default project as well. Without ``agent_meta_root``
    the framework root of this module is used.
    """
    from .roles import load_roles_config

    root = Path(agent_meta_root) if agent_meta_root is not None else _FRAMEWORK_ROOT
    groups = load_roles_config(root).get("activation_groups", {}) or {}
    ways = [_role_gate_advice(role, groups) for role in drop.missing_roles]
    stages = ", ".join(drop.dropped_stages)
    return (
        f"active-set.pipeline-dropped: pipeline '{drop.pipeline}' is not rendered - "
        f"required role(s) {', '.join(repr(r) for r in drop.missing_roles)} "
        f"not active (stage(s): {stages}). To enable: " + "; ".join(ways)
    )


def generate_pipeline_match_table(pipelines: dict) -> str:
    """Generate Pipeline Match Check table from quality_pipelines config."""
    lines = ["| Signal | Pipeline |", "|--------|----------|"]
    for name, pipeline in pipelines.items():
        if not pipeline.get("enabled", True):
            continue
        keywords = pipeline.get("signal_keywords", [pipeline.get("description", name)])
        signal = " / ".join(keywords[:3])  # max 3 keywords
        lines.append(f"| {signal} | `{name}` |")
    return "\n".join(lines)


def build_pipeline_variables(
    pipelines: dict,
    active_dod: dict,
    reflection_pairs: list | None = None,
    agent_meta_root=None,
) -> dict:
    """Build Mustache variables for template substitution.

    Returns:
        dict with keys:
        - PIPELINE_<NAME>_ENABLED: "true" or "false"
        - PIPELINE_<NAME>_STAGES: JSON string of stages
        - PIPELINE_<NAME>_DESCRIPTION: string
        - PIPELINE_<NAME>_BLOCK: empty string (replaced by inject_pipeline_blocks)
        - PIPELINE_<NAME>_PROVIDER_BLOCKS: dict(provider -> formatted block)
    """
    variables = {}
    providers = _registered_providers(agent_meta_root)
    for name, pipeline in pipelines.items():
        var_name = pipeline_var_stem(name)
        variables[f"PIPELINE_{var_name}_ENABLED"] = (
            "true" if pipeline.get("enabled", True) else "false"
        )
        variables[f"PIPELINE_{var_name}_STAGES"] = json.dumps(
            pipeline.get("stages", []), ensure_ascii=False
        )
        variables[f"PIPELINE_{var_name}_DESCRIPTION"] = pipeline.get("description", "")
        # Set BLOCK to empty string so substitute() never warns.
        # inject_pipeline_blocks replaces it with provider-specific content
        # before substitute() runs; for disabled pipelines strip_inactive_conditional_blocks
        # removes the surrounding {{#if}} block.
        variables[f"PIPELINE_{var_name}_BLOCK"] = ""
        # Pre-compute provider-specific blocks for later injection
        provider_blocks = {}
        for provider in providers:
            if not _pipeline_notation_declared(provider, _DEFAULT_CONFIG_DIR):
                # Not a notation provider (e.g. a synthetic/probe provider that
                # is registered in provider-capabilities.yaml but deliberately
                # absent from delegation-syntax.yaml) — skip it, never render.
                # A *declared* provider whose block is missing/incomplete still
                # fails loud in ``pipeline_notation`` (AC-11).
                provider_blocks[provider] = ""
                continue
            if _pipeline_active_for_provider(pipeline, provider):
                provider_blocks[provider] = _generate_pipeline_block(
                    pipeline, provider, all_pipelines=pipelines, active_dod=active_dod,
                    reflection_pairs=reflection_pairs,
                )
            else:
                provider_blocks[provider] = ""
        variables[f"PIPELINE_{var_name}_PROVIDER_BLOCKS"] = provider_blocks
    return variables


def inject_pipeline_blocks(
    content: str,
    pipelines: dict,
    provider: str,
    active_dod: dict,
    reflection_pairs: list | None = None,
    agent_meta_root=None,
    config=None,
) -> str:
    """Replace {{PIPELINE_<NAME>_BLOCK}} in template with provider-optimised notation.

    Also replaces the aggregate {{PIPELINE_DETAIL_BLOCKS}} marker (all active
    pipelines, one after another) where present — see
    `generate_pipeline_detail_blocks()`.

    ``reflection_pairs`` is the single resolution point for ``loop_ref``
    rendering (M4): when the caller does not pass a list, the *effective* pairs
    (framework + project ``reflection-pairs.overrides``) are resolved once here
    and threaded to every nested block, so a project override actually renders.
    ``config`` is the consumer's loaded project config; its
    ``reflection-pairs.overrides`` feed the fallback resolution.

    Runs *before* standard variable substitution so the placeholder does not
    trigger a "missing variable" warning.
    """
    if reflection_pairs is None:
        reflection_pairs = _safe_load_reflection_pairs(agent_meta_root, config=config)
    pattern = re.compile(r"\{\{PIPELINE_([A-Z0-9_]+)_BLOCK\}\}")
    # Undeclared providers (e.g. a synthetic probe) have no notation surface:
    # skip, exactly like ``build_pipeline_variables``/``sync_pipeline_detail_files``.
    # A *declared* provider with a missing/incomplete block still fails loud in
    # ``pipeline_notation`` (AC-11) — see ``_pipeline_notation_declared``.
    declared = _pipeline_notation_declared(provider, _DEFAULT_CONFIG_DIR)

    def _replacer(match):
        name = match.group(1).lower().replace("_", "-")
        pipeline = pipelines.get(name)
        if not pipeline:
            return match.group(0)
        if not declared:
            return ""
        if not _pipeline_active_for_provider(pipeline, provider):
            return ""
        return _generate_pipeline_block(
            pipeline, provider, all_pipelines=pipelines, active_dod=active_dod,
            reflection_pairs=reflection_pairs, config=config,
        )

    content = pattern.sub(_replacer, content)
    if "{{PIPELINE_DETAIL_BLOCKS}}" in content:
        content = content.replace(
            "{{PIPELINE_DETAIL_BLOCKS}}",
            generate_pipeline_detail_blocks(
                pipelines, provider, active_dod, reflection_pairs=reflection_pairs,
                config=config,
            ),
        )
    return content


def generate_pipeline_detail_blocks(
    pipelines: dict,
    provider: str,
    active_dod: dict,
    reflection_pairs: list | None = None,
    config=None,
) -> str:
    """Concatenate provider-specific stage-detail blocks for every active pipeline.

    Companion to `generate_pipeline_match_table()` (which only lists signal →
    pipeline-name rows): this renders the actual stage-by-stage instructions
    `_generate_pipeline_block()` produces, headed by the pipeline name, for
    every pipeline that is enabled and active for `provider`.

    Undeclared providers (e.g. a synthetic probe) are skipped — same guard as
    ``build_pipeline_variables``/``sync_pipeline_detail_files``; a *declared*
    provider whose ``pipeline_notation`` block is missing/incomplete still fails
    loud in ``_generate_pipeline_block`` (AC-11).
    """
    if not _pipeline_notation_declared(provider, _DEFAULT_CONFIG_DIR):
        return ""
    sections = []
    for name, pipeline in pipelines.items():
        if not pipeline.get("enabled", True):
            continue
        if not _pipeline_active_for_provider(pipeline, provider):
            continue
        block = _generate_pipeline_block(
            pipeline, provider, all_pipelines=pipelines, active_dod=active_dod,
            reflection_pairs=reflection_pairs, config=config,
        )
        if block:
            sections.append(f"### `{name}`\n{block}")
    return "\n\n".join(sections)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

# `_PROVIDER_NOTATION` was removed (AC-11 / Spec §2.3): notation now lives in
# config/delegation-syntax.yaml as `delegation_syntax.<Provider>.pipeline_notation`
# and is read via `pipeline_notation()` — a missing block fails loud.


def _execution_mode_for_pipeline(stages: list) -> str:
    """Derive the dominant execution mode label from pipeline stages."""
    modes = {s.get("mode", "sequential") for s in stages}
    if "loop" in modes:
        return "loop"
    if "parallel_group" in modes or "fanout" in modes:
        return "parallel_group"
    return "sequential"


def _single_line(value: object) -> object:
    """Join multi-line texts: a config value must not add Markdown blocks to the prompt."""
    if isinstance(value, str):
        if value.splitlines() == [value]:
            return value
        return " ".join(part.strip() for part in value.splitlines() if part.strip())
    if isinstance(value, Mapping):
        return {key: _single_line(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_single_line(item) for item in value]
    return value


def _selection_marks(stage: Mapping, available: bool) -> list[str]:
    """Short stage marks when the provider gets ``_selections.md`` (IC-13)."""
    if not available:
        return []
    select = _mapping(stage).get("select")
    rework_from = _mapping(stage).get("rework_from")
    marks = []
    if isinstance(select, str) and select:
        marks.append(f"Auswahl: `{select}`")
    if isinstance(rework_from, str) and rework_from:
        marks.append(f"Nachbesserung: Rolle aus `{rework_from}`")
    return marks


def _append_selection_marks(lines: list, marks: list) -> None:
    if not marks:
        return
    at = len(lines) - 1 if lines and lines[-1] == "" else len(lines)
    lines[at:at] = [f"  {mark}" for mark in marks]


def _generate_pipeline_block(
    pipeline: dict,
    provider: str,
    all_pipelines: dict | None = None,
    active_dod: dict | None = None,
    reflection_pairs: list | None = None,
    config_dir=None,
    config=None,
    _depth: int = 0,
    _max_depth: int | None = None,
) -> str:
    """Generate a provider-specific markdown block for a single pipeline.

    Notation is read per provider from ``delegation-syntax.yaml`` via
    :func:`pipeline_notation` (AC-11) — a provider without a block fails loud
    instead of falling back to the Opencode ``task()`` notation.
    """
    fmt = pipeline_notation(provider, config_dir or _DEFAULT_CONFIG_DIR)
    # Same provider gate as the pipeline-detail writer: only a provider that
    # receives pipeline details (and thus ``_selections.md``) gets the marks.
    selections_available = _pipeline_notation_declared(
        provider, config_dir or _DEFAULT_CONFIG_DIR)
    active_dod = active_dod or {}
    lines = []
    stages = pipeline.get("stages", [])
    seq_idx = 0
    # max_depth is resolved once at the entry point (_depth == 0) from the
    # root pipeline's own field, then threaded unchanged through recursion —
    # mirrors _validate_pipeline_composition()'s semantics, so a validated
    # composition renders consistently instead of being cut off early by a
    # sub-pipeline's own (possibly lower) default.
    if _max_depth is None:
        _max_depth = pipeline.get("max_depth", DEFAULT_MAX_DEPTH)

    # Execution mode header (Issue #285)
    exec_mode = _execution_mode_for_pipeline(stages)
    lines.append(f"Execution mode: {exec_mode}")
    lines.append("")

    for stage in stages:
        stage = _single_line(stage)
        mode = stage.get("mode", "sequential")
        if mode == "conditional":
            cond = _mapping(stage.get("condition"))
            if _stage_dod_flag_inactive(stage, active_dod):
                continue
        agent = stage.get("agent", "")
        task = stage.get("task", "")
        stage_id = stage.get("id", "")
        marks = _selection_marks(stage, selections_available) if mode in _SELECT_MODES else []

        if _stage_requires_approval(stage, pipeline):
            lines.append(
                f"⏸ Abnahme erforderlich vor Stage '{stage_id}' — warte auf "
                f"explizite Nutzerbestätigung, bevor {agent or 'diese Stage'} startet."
            )

        if mode == "sequential":
            seq_idx += 1
            line = fmt["sequential_item"].format(
                index=seq_idx, agent=agent, task=task
            )
            lines.append(line + " → warten bis abgeschlossen")

        elif mode == "parallel_group":
            lines.append("")
            lines.append(f"**{stage_id}** — {fmt['parallel_start']}")
            pg = stage.get("parallel_group", [])
            for item in pg:
                lines.append(
                    fmt["parallel_item"].format(
                        agent=item.get("agent", ""), task=item.get("task", "")
                    )
                )
            lines.append("")

        elif mode == "fanout":
            lines.append("")
            lines.append(
                fmt["fanout_start"].format(
                    count=len(stage.get("fanout_items", [1])),
                    agent=agent,
                )
            )
            for item in stage.get("fanout_items", []):
                lines.append(
                    fmt["fanout_item"].format(
                        agent=agent, task=item.get("task", task)
                    )
                )
            lines.append("")

        elif mode == "loop":
            pairs = (
                reflection_pairs
                if reflection_pairs is not None
                else _safe_load_reflection_pairs(config=config)
            )
            loop = _single_line(resolve_stage_loop(stage, pairs))
            if stage.get("loop_ref") and not loop:
                # Fail-closed at render (M5): an unresolved `loop_ref` must not
                # silently render a critic-less loop (`crit=""`).
                raise SyncError(
                    f"Pipeline stage '{stage_id}' (agent '{agent}') references "
                    f"unknown loop_ref '{stage.get('loop_ref')}' — no matching "
                    f"reflection pair."
                )
            max_iter = loop.get("max_iterations", 3)
            gen = loop.get("generator", agent)
            crit = loop.get("critic", "")
            lines.append("")
            lines.append(
                f"**{stage_id}** — {fmt['loop_start'].format(max_iterations=max_iter)}"
            )
            lines.append(
                fmt["loop_item"].format(agent=gen, task=task)
            )
            if crit:
                lines.append(
                    fmt["loop_item"].format(
                        agent=crit, task="Review / Critic feedback"
                    )
                )
            lines.append(f"  Max iterations: {max_iter} → Erfolg pruefen; bei Abbruch User benachrichtigen")
            lines.append("")

        elif mode == "conditional":
            cond = _mapping(stage.get("condition"))
            if "dod_flag" in cond:
                # Already resolved at sync time (inactive stages were skipped
                # via `continue` above) — render as a plain instruction, not
                # as an unresolved runtime conditional.
                seq_idx += 1
                line = fmt["sequential_item"].format(
                    index=seq_idx, agent=agent, task=task
                )
                lines.append(line + " → warten bis abgeschlossen")
                _append_selection_marks(lines, marks)
                continue
            lines.append("")
            lines.append(f"**{stage_id}** — {fmt['conditional_start']}")
            lines.append(
                fmt["conditional_item"].format(agent=agent, task=task)
            )
            if cond.get("type") == "agent_decision":
                lines.append(f"  Decision agent: {cond.get('agent', agent)}")
                lines.append("  If 'continue': Orchestrator spawns new cell at level n+1 with sanitized context")
                lines.append("  If 'leaf': Component is final — handover to implementation discipline")
            elif "payload_flag" in cond:
                lines.append(
                    f"  Laufzeit-Skip: Orchestrator überspringt diese Stage, wenn "
                    f"payload.{cond['payload_flag']} fehlt oder false ist."
                )
            lines.append("")

        elif mode == "run_pipeline":
            ref_name = stage.get("run_pipeline", "")
            ref_pipeline = (all_pipelines or {}).get(ref_name)
            lines.append("")
            lines.append(f"**{stage_id}** — enthält Pipeline `{ref_name}`:")
            if ref_pipeline is None:
                lines.append(f"  [nicht aufgelöst — Pipeline '{ref_name}' nicht gefunden]")
            elif not _pipeline_active_for_provider(ref_pipeline, provider):
                lines.append(
                    f"  [nicht aufgelöst — Pipeline '{ref_name}' für Provider {provider} inaktiv]"
                )
            elif _depth + 1 >= _max_depth:
                lines.append(f"  [nicht aufgelöst — max_depth={_max_depth} erreicht]")
            else:
                sub_block = _generate_pipeline_block(
                    ref_pipeline,
                    provider,
                    all_pipelines=all_pipelines,
                    active_dod=active_dod,
                    reflection_pairs=reflection_pairs,
                    config_dir=config_dir,
                    config=config,
                    _depth=_depth + 1,
                    _max_depth=_max_depth,
                )
                for sub_line in sub_block.splitlines():
                    lines.append(f"  {sub_line}")
            lines.append("")

        elif mode == "plan-driven":
            pd = stage.get("plan-driven", {})
            fallback = pd.get("fallback_agent", "")
            allowed = pd.get("allowed_agents", [])
            lines.append("")
            lines.append(
                f"**{stage_id}** — Plan-driven: Agent aus payload.plan_ref "
                f"(Stage-ID '{stage_id}') übernehmen."
            )
            lines.append("")
            lines.append("  **Plan-Validierung (vor Delegation):**")
            lines.append(f"  1. Prüfe: payload.plan_ref-Pfad existiert → sonst fallback_agent = `{fallback}`")
            lines.append(f"  2. Prüfe: Plan-Frontmatter `pipeline_stages` enthält `{stage_id}` → sonst Fehler")
            if allowed:
                lines.append(f"  3. Prüfe: Agent in Stage `{stage_id}` ∈ {{{', '.join(allowed)}}} → sonst `{fallback}`")
            elif stage.get("select"):
                lines.append(f"  3. Entwickler und Spezialisten nach Auswahl `{stage['select']}`; andere "
                             "aktive Rollen wie geplant; unbekannte oder `orchestrator` → Auswahl, "
                             f"sonst `{fallback}`")
            else:
                lines.append(f"  3. Jede aktive Rolle außer `orchestrator`, sonst `{fallback}`")
            lines.append(f"  4. Bei allen Fehlern: `{fallback}` verwenden, Fehler in Status-Payload dokumentieren")
            lines.append("")

        _append_selection_marks(lines, marks)

    if not lines:
        return ""

    return "\n".join(lines)


def resolve_pipeline_details_dir(pc: dict, provider: str) -> str:
    """Resolve the provider-specific pipeline-detail-files directory.

    An explicit `pipeline_details_dir` in ai-providers.yaml wins. Otherwise
    derived as a sibling of `agents_dir` — not a naive `.{provider.lower()}/`
    literal — so providers with non-standard nesting (e.g. Copilot's
    `.github/copilot/agents`) resolve correctly instead of a wrong
    `.copilot/pipeline-details`. The basename is always "pipeline-details"
    regardless of provider (see `_PIPELINE_DETAILS_DIR_NAME` in
    external_tools_drift.py, which relies on this for drift-detection).
    """
    if pc.get("pipeline_details_dir"):
        return pc["pipeline_details_dir"]
    agents_dir = pc.get("agents_dir", f".{provider.lower()}/agents")
    return str(Path(agents_dir).parent / "pipeline-details")


def resolve_selections_path(pc: dict, provider: str) -> str:
    """Project-relative ``_selections.md`` path, empty when details are skipped."""
    if not _pipeline_notation_declared(provider, _DEFAULT_CONFIG_DIR):
        return ""
    return str(Path(resolve_pipeline_details_dir(pc, provider)) / "_selections.md")


def resolve_rating_path(pc: dict, provider: str) -> str:
    """Project-relative ``_rating.md`` path, empty when details are skipped."""
    if not _pipeline_notation_declared(provider, _DEFAULT_CONFIG_DIR):
        return ""
    return str(Path(resolve_pipeline_details_dir(pc, provider)) / "_rating.md")


#: Size limits of the rendered detail files (IC-10); larger files warn.
_SELECTIONS_BUDGET_BYTES = 6000
_RATING_BUDGET_BYTES = 8500
_DETAIL_BUDGETS = {
    "_selections.md": _SELECTIONS_BUDGET_BYTES,
    "_rating.md": _RATING_BUDGET_BYTES,
}


def sync_pipeline_detail_files(
    pipelines: dict,
    provider: str,
    target_dir,
    project_root,
    active_dod: dict,
    log,
    dry_run: bool,
    extra_files: Mapping[str, str] | None = None,
) -> None:
    """Write one `<name>.md` stage-detail file per active pipeline to `target_dir`.

    Lean, token-saving companion to `generate_pipeline_detail_blocks()`: instead
    of inlining every pipeline's full stage detail into an always-loaded rules
    file (main-chat mode's `use-orchestrator.md`), each pipeline gets its own
    file that `main_chat` reads on demand only once it actually routes there —
    the always-on cost stays a single routing-table line pointing at this
    directory. Stale files (pipeline renamed/removed/disabled) are cleaned up
    via the same previously_managed/now_managed index pattern used by
    `mcp.py`/`external_tools.py` (`scripts/lib/rule_index.py`).

    Fail-closed (R-05): when the managed index is absent, the shared
    ``bootstrap_previously_managed`` is called with neither a marker nor a
    predicate, so it adopts **nothing**. Pipeline-detail files carry no
    provenance marker, so a pre-index legacy file is never swept — the same
    safe-but-conservative behaviour the IC-01 contract mandates for every
    marker-less caller. The next run (index now present) tracks and cleans up
    normally. See ``tests/test_pipelines.py::test_sync_pipeline_detail_files_index_absent_is_fail_closed``.
    """
    from .io import safe_path, write_checked
    from .rule_index import (
        bootstrap_previously_managed,
        cleanup_stale_managed_files,
        write_managed_index,
    )

    # A provider the framework does not declare has no pipeline-notation
    # surface; skipping keeps synthetic/probe providers from crashing sync
    # while a *declared* provider with a missing block still fails loud
    # (AC-11, see `_pipeline_notation_declared`).
    if not _pipeline_notation_declared(provider, _DEFAULT_CONFIG_DIR):
        log.skip(provider, "no pipeline_notation in delegation-syntax.yaml")
        return

    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)

    managed_index_path = target_dir / ".agent-meta-managed"
    previously_managed = bootstrap_previously_managed(target_dir, managed_index_path, "*.md")
    now_managed: set[str] = set()

    for name, pipeline in pipelines.items():
        # Callers without the variable builder pass unfiltered pipelines.
        if not is_valid_pipeline_name(name) or not pipeline.get("enabled", True):
            continue
        if not _pipeline_active_for_provider(pipeline, provider):
            continue
        block = _generate_pipeline_block(
            pipeline, provider, all_pipelines=pipelines, active_dod=active_dod
        )
        if not block:
            continue

        filename = f"{name}.md"
        now_managed.add(filename)
        target_path = safe_path(target_dir, filename)
        rel_out = str(target_path.relative_to(project_root))
        content = f"# Pipeline `{name}`\n\n{block}\n"

        if write_checked(target_path, content, log, f"pipelines/{name}", dry_run=dry_run):
            log.action("WRITE", rel_out, f"pipeline-details/{name}")
        else:
            log.note_unchanged(rel_out)

    for filename, content in (extra_files or {}).items():
        limit = _DETAIL_BUDGETS.get(filename)
        if limit is not None:
            size = len(content.encode("utf-8"))
            if size > limit:
                log.warning(
                    f"routing.budget: {filename} is {size} bytes "
                    f"(framework limit {limit})"
                )
        now_managed.add(filename)
        target_path = safe_path(target_dir, filename)
        rel_out = str(target_path.relative_to(project_root))
        if write_checked(target_path, content, log, f"pipeline-details/{filename}",
                         dry_run=dry_run):
            log.action("WRITE", rel_out, f"pipeline-details/{filename}")
        else:
            log.note_unchanged(rel_out)

    cleanup_stale_managed_files(
        target_dir, project_root, previously_managed, now_managed, log, dry_run,
        "pipeline no longer active/enabled",
    )
    write_managed_index(managed_index_path, now_managed, dry_run)
