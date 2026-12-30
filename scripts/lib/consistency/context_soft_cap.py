"""Project-level soft-cap override/waiver for generated context files (issue #1755).

``context.over-soft-cap`` compares the generated entry file against the provider
capability soft caps (``context_soft_cap_{bytes,chars,lines}``). A project can
acknowledge or override those caps declaratively in ``.meta-config/project.yaml``
without editing framework files:

    context_file:
      soft_cap_override:
        reason: "shared AGENTS.md is intentionally kept compact"  # required
        lines: 250       # optional replacement cap (positive int)
        chars: 30000     # optional replacement cap (positive int)
        bytes: 40000     # optional replacement cap (positive int)

Semantics:

* ``reason`` is mandatory (non-empty) — an override must be explicit.
* When one or more unit keys are present, they replace the provider soft cap
  for that unit project-wide; other units keep their provider cap.
* A reason-only object acknowledges the provider soft caps as they are
  (warning suppressed, hard cap still enforced).
* ``over-soft-cap`` remains a WARNING; an invalid override is ignored (the
  warning stays) and reported as a WARNING finding with check id
  ``context.soft-cap-override``. A valid active override is surfaced as an
  INFO finding with the same check id so ``--validate`` and the sync log show
  it.

Data only: no provider names, no rendering.
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping, Optional

from .report import Finding, Severity

PROJECT_CONFIG_REL = ".meta-config/project.yaml"
CHECK_ID = "context.soft-cap-override"
#: Canonical line soft cap for generated entry files (#1755). Matches Claude's
#: documented provider soft cap and the CLAUDE.md template recommendation.
DEFAULT_MAX_LINES = 200
_UNITS = ("bytes", "chars", "lines")
_FIELDS = frozenset(("reason", *_UNITS))


def load_project_config(root: Path) -> dict:
    """Load ``.meta-config/project.yaml`` below *root* ({} when absent)."""
    from ..io import _load_yaml_or_json

    config, _ = _load_yaml_or_json(Path(root) / PROJECT_CONFIG_REL)
    return config if isinstance(config, dict) else {}


def context_file_block(config: Optional[Mapping]) -> dict:
    """Return the ``context_file`` mapping of *config* ({} when absent/invalid)."""
    if not isinstance(config, Mapping):
        return {}
    block = config.get("context_file")
    return block if isinstance(block, Mapping) else {}


def _positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def parse_soft_cap_override(
    config: Optional[Mapping],
) -> tuple[Optional[dict], list[str]]:
    """Return ``(override, problems)`` for ``context_file.soft_cap_override``.

    ``override`` is ``None`` when the key is absent or invalid. An invalid
    override is never partially applied; *problems* explains why.
    """
    block = context_file_block(config)
    raw = block.get("soft_cap_override")
    if raw is None:
        return None, []
    if not isinstance(raw, Mapping):
        return None, ["context_file.soft_cap_override must be a mapping"]
    problems: list[str] = []
    unknown = sorted(str(k) for k in raw if k not in _FIELDS)
    if unknown:
        problems.append(
            "unknown key(s) " + ", ".join(unknown)
            + " (allowed: reason, bytes, chars, lines)"
        )
    reason = raw.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        problems.append("context_file.soft_cap_override.reason must be a non-empty string")
    override: dict = {}
    if isinstance(reason, str) and reason.strip():
        override["reason"] = reason.strip()
    for unit in _UNITS:
        if unit not in raw:
            continue
        value = raw[unit]
        if not _positive_int(value):
            problems.append(
                f"context_file.soft_cap_override.{unit} must be a positive integer"
            )
        else:
            override[unit] = value
    if problems:
        return None, problems
    return override, []


def resolve_soft_cap_override(config: Optional[Mapping]) -> Optional[dict]:
    """Valid override dict or ``None`` (invalid/missing; fail-safe)."""
    override, _problems = parse_soft_cap_override(config)
    return override


def explicit_max_lines(config: Optional[Mapping]) -> Optional[int]:
    """``context_file.max_lines`` when explicitly configured and valid."""
    value = context_file_block(config).get("max_lines")
    return value if _positive_int(value) else None


def oversize_acknowledged(config: Optional[Mapping]) -> bool:
    """True when ``context_file.oversize_acknowledged: true`` is set."""
    return context_file_block(config).get("oversize_acknowledged") is True


def effective_max_lines(config: Optional[Mapping]) -> int:
    """Authoritative line limit for the size guard and the line soft cap.

    Precedence: valid ``soft_cap_override.lines`` > explicit
    ``context_file.max_lines`` > :data:`DEFAULT_MAX_LINES`.
    """
    override = resolve_soft_cap_override(config)
    if override and "lines" in override:
        return override["lines"]
    return explicit_max_lines(config) or DEFAULT_MAX_LINES


def _override_finding(override: Mapping) -> Finding:
    values = ", ".join(
        f"{unit}={override[unit]}" for unit in _UNITS if unit in override
    ) or "acknowledge only (soft caps unchanged)"
    return Finding(
        severity=Severity.INFO,
        check=CHECK_ID,
        file=PROJECT_CONFIG_REL,
        message=(
            "context_file.soft_cap_override is active: "
            f"{values}; reason: {override['reason']}"
        ),
        suggestion=(
            "Remove context_file.soft_cap_override to restore the provider "
            "soft caps (hard caps are never overridden)."
        ),
    )


def check_soft_cap_override(config: Optional[Mapping]) -> list[Finding]:
    """Surface the project soft-cap override in ``--validate`` (INFO/WARNING only).

    * valid override -> one INFO finding naming the effective values and reason
    * invalid override -> one WARNING finding naming the problems (never ERROR)
    * absent -> no finding
    """
    override, problems = parse_soft_cap_override(config)
    if problems:
        return [Finding(
            severity=Severity.WARNING,
            check=CHECK_ID,
            file=PROJECT_CONFIG_REL,
            message=(
                "Invalid context_file.soft_cap_override ignored: "
                + "; ".join(problems)
            ),
            suggestion=(
                "Declare context_file.soft_cap_override with a non-empty "
                "reason and optional positive integer bytes/chars/lines caps."
            ),
        )]
    if override is None:
        return []
    return [_override_finding(override)]
