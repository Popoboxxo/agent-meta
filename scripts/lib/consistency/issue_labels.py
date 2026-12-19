"""Consistency checks for the issue-label taxonomy (issue #1188, T23/T24).

One module, six check IDs, two contexts (spec §4.7, RVW-1188-06):

* ``issue-labels.tracker-missing`` (INFO) — a taxonomy label does not exist on
  the tracker; fixable with ``sync.py --labels --apply``.
* ``issue-labels.tracker-unknown`` (WARNING) — a tracker label sits in our
  namespace (it starts with a projected axis prefix such as ``type/``, the same
  ``active_prefixes``/``inactive_prefixes`` used by the prune classifier) but
  is not part of the resolved taxonomy. A bare separator is **not** enough: a
  human label such as ``human-owned`` carries the multi separator but no axis
  prefix and stays silent. Classification only: this is **never** a removal
  reason, the label is reported for review.
* ``issue-labels.tracker-metadata-drift`` (WARNING) — colour or description of
  a taxonomy label differ from the resolved value; the message names the
  resolved ``source`` of that value.
* ``issue-labels.template-literal`` (ERROR) — a role template hardcodes a
  projected label literal (``type/bug``) in backticks instead of using a
  placeholder. Bare axis values (``bug``, ``high``) are **not** candidates:
  they are ordinary single-word tokens of the prose, so matching them produced
  false-positive ERRORs for common ``priority``/``severity`` values.
* ``issue-labels.role-placeholder-missing`` (ERROR) — an issue-creating role
  template lacks a placeholder it is required to carry.
* ``issue-labels.cardinality`` (ERROR) — a cardinality violation in the
  definition (an enabled axis with no values, or ``enabled: true`` with no
  active axis), taken from ``validate_issue_conventions``.

Context split (K-5/Q6): rules 4-6 are offline and run in ``--validate`` via
``scripts/consistency-check.py``; rules 1-3 need a tracker and only run when a
``tracker`` is passed (``sync.py --labels``). Nothing in the offline path
touches a transport.

Duck-typed tracker protocol (no provider name in any branch):

* ``tracker.labels()`` -> list of dicts with ``name`` / ``color`` /
  ``description`` keys (the already-fetched ``list`` payload);
* ``tracker.source`` -> optional human-readable provenance label.

The section is enabled by default (#1211); only an explicit
``issue-conventions.enabled: false`` disables the check. Fail-soft by
contract: a disabled section, an unreadable template or any unexpected error
yields no findings instead of raising — ``--validate`` must never break
because of this check.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from .report import Finding, Severity
from ..discovery import AGENTS_DIR, GENERIC_DIR, role_path

_SECTION = "issue-conventions"
_PROJECT_CONFIG = ".meta-config/project.yaml"

#: Prefix of every role template (flat or domain) as used in findings.
_TEMPLATE_DIR = f"{AGENTS_DIR}/{GENERIC_DIR}"

#: The four issue-creating role templates inspected by the offline rules.
#: Resolved through :func:`lib.discovery.role_path` (flat, then one domain
#: level), so a domain template is inspected instead of being skipped (#1573).
_ROLE_TEMPLATES = ("feedback", "meta-feedback", "bug-feature-analyzer", "git")

#: Placeholders each role template is required to carry (spec §4.7 rule 5,
#: §4.10). ``{{ISSUE_TAXONOMY_TABLE}}`` is required by every role; the others
#: follow the block each role owns.
_REQUIRED_PLACEHOLDERS = {
    "feedback": ("ISSUE_TAXONOMY_TABLE",),
    "meta-feedback": ("ISSUE_TAXONOMY_TABLE", "ISSUE_LABEL_MAP"),
    "bug-feature-analyzer": ("ISSUE_TAXONOMY_TABLE", "ISSUE_TRIAGE_LABELS"),
    "git": (
        "ISSUE_TAXONOMY_TABLE",
        "ISSUE_TITLE_FORMAT",
        "ISSUE_LABEL_MAP",
        "ISSUE_CLOSING_KEYWORDS",
    ),
}

#: One backtick-delimited inline token (single line, non-empty).
_BACKTICK = re.compile(r"`([^`\n]+)`")

#: Framework root that owns the role templates and the presets/adapters. The
#: project root passed to the checks only supplies ``project.yaml``.
_FRAMEWORK_ROOT = Path(__file__).resolve().parents[3]

_CHECK_TRACKER_MISSING = "issue-labels.tracker-missing"
_CHECK_TRACKER_UNKNOWN = "issue-labels.tracker-unknown"
_CHECK_TRACKER_DRIFT = "issue-labels.tracker-metadata-drift"
_CHECK_TEMPLATE_LITERAL = "issue-labels.template-literal"
_CHECK_PLACEHOLDER = "issue-labels.role-placeholder-missing"
_CHECK_CARDINALITY = "issue-labels.cardinality"

#: The online rule IDs (1-3), exposed so callers/tests can reason about the split.
ONLINE_CHECK_IDS = (
    _CHECK_TRACKER_MISSING,
    _CHECK_TRACKER_UNKNOWN,
    _CHECK_TRACKER_DRIFT,
)

#: The offline rule IDs (4-6).
OFFLINE_CHECK_IDS = (
    _CHECK_TEMPLATE_LITERAL,
    _CHECK_PLACEHOLDER,
    _CHECK_CARDINALITY,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_config(root: Path) -> dict:
    """Load the project config leniently (missing PyYAML/file -> {})."""
    from ..io import _load_yaml_or_json

    config, _ = _load_yaml_or_json(Path(root) / _PROJECT_CONFIG)
    return config if isinstance(config, dict) else {}


def _template(role: str) -> Optional[tuple[str, str]]:
    """Template text and ``rel_source``, or ``None`` when unreadable (fail-soft).

    Resolution goes through :func:`lib.discovery.role_path` (flat first, then
    one domain level), so a role template in ``agents/1-generic/<domain>/`` is
    found instead of being skipped silently (#1573, #820 IC-8).
    """
    path = role_path(_FRAMEWORK_ROOT, role)
    if path is None:
        return None
    try:
        content = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    return content, _rel_source(path)


def _rel_source(path: Path) -> str:
    """Repository-relative template path used in findings."""
    try:
        return path.relative_to(_FRAMEWORK_ROOT).as_posix()
    except ValueError:  # pragma: no cover - role_path resolves below the root
        return f"{_TEMPLATE_DIR}/{path.name}"


def _resolve(config: dict):
    """Resolve the taxonomy against the framework root, or ``None``.

    A resolver error (missing separator, unknown preset, ...) is owned by the
    ``--labels`` resolve phase and surfaces there as exit 2; the consistency
    check stays silent instead of duplicating that error (fail-soft).
    """
    from ..issue_conventions import (
        IssueConfigError,
        resolve_issue_conventions,
    )

    try:
        return resolve_issue_conventions(config, _FRAMEWORK_ROOT)
    except IssueConfigError:
        return None


def _active_label_names(resolved) -> tuple:
    """Projected label names of the active axes (``type/bug``, ``priority/p0``).

    Only the *projected* name is a taxonomy label literal. The bare value name
    (``bug``, ``high``) is deliberately not a candidate: it is an ordinary
    single-word token that a role template legitimately uses in prose, so
    matching it produced false-positive ERRORs for common axis values
    (``priority``/``severity`` axes such as ``high``, ``critical``, ...).
    Triage labels are excluded (D15): they reach the templates through
    ``{{ISSUE_TRIAGE_LABELS}}``, never as a taxonomy literal.
    """
    from ..issue_conventions import TRIAGE_LABELS, project_label

    excluded = set(TRIAGE_LABELS)
    labels = set()
    for axis in resolved.active_axes():
        for _value_name, value in sorted(axis.values.items()):
            name = project_label(axis, value, resolved.projection)
            labels.add(name.strip().lower())
    return tuple(sorted(labels - excluded))


# ---------------------------------------------------------------------------
# Offline rules 4-6
# ---------------------------------------------------------------------------

def _literal_findings(resolved) -> list:
    """Rule 4: backticked projected label literals in the four role templates."""
    candidates = set(_active_label_names(resolved))
    if not candidates:
        return []
    findings = []
    for role in _ROLE_TEMPLATES:
        template = _template(role)
        if template is None:
            continue
        content, rel = template
        hits: dict[str, str] = {}  # casefolded match -> original spelling
        for token in _BACKTICK.findall(content):
            text = token.strip()
            if not text or "{{" in text or any(ch.isspace() for ch in text):
                continue
            folded = text.lower()
            if folded in candidates:
                hits.setdefault(folded, text)
        for literal in hits.values():
            findings.append(Finding(
                severity=Severity.ERROR,
                check=_CHECK_TEMPLATE_LITERAL,
                file=rel,
                message=f"role template hardcodes the label literal "
                        f"'`{literal}`' instead of using an issue-taxonomy "
                        f"placeholder",
                suggestion="Replace the literal with the matching issue "
                           "placeholder ({{ISSUE_TAXONOMY_TABLE}}, "
                           "{{ISSUE_LABEL_MAP}} or {{ISSUE_TRIAGE_LABELS}}) so "
                           "the taxonomy stays the single source of truth.",
            ))
    return findings


def _placeholder_findings() -> list:
    """Rule 5: a role template lacks a placeholder it is required to carry."""
    findings = []
    for role in _ROLE_TEMPLATES:
        template = _template(role)
        if template is None:
            continue
        content, rel = template
        for name in _REQUIRED_PLACEHOLDERS.get(role, ()):
            placeholder = "{{" + name + "}}"
            if placeholder in content:
                continue
            findings.append(Finding(
                severity=Severity.ERROR,
                check=_CHECK_PLACEHOLDER,
                file=rel,
                message=f"issue-creating role template '{role}' has no "
                        f"{placeholder} placeholder; its label guidance is "
                        "not derived from the taxonomy",
                suggestion=f"Add {placeholder} to {rel}.",
            ))
    return findings


def _cardinality_findings(resolved) -> list:
    """Rule 6: cardinality violations from ``validate_issue_conventions``."""
    from ..issue_conventions import IssueConfigError, validate_issue_conventions

    try:
        validate_issue_conventions(resolved)
    except IssueConfigError as exc:
        return [Finding(
            severity=Severity.ERROR,
            check=_CHECK_CARDINALITY,
            file=_PROJECT_CONFIG,
            message=str(exc),
            suggestion="Fix the taxonomy definition so every enabled axis "
                       "declares values and at least one axis is active.",
        )]
    return []


def _offline_findings(resolved) -> list:
    findings = _literal_findings(resolved)
    findings.extend(_placeholder_findings())
    findings.extend(_cardinality_findings(resolved))
    return findings


# ---------------------------------------------------------------------------
# Online rules 1-3 (tracker required)
# ---------------------------------------------------------------------------

def _tracker_labels(tracker) -> Optional[list]:
    """The already-fetched ``list`` payload, or ``None`` when unusable."""
    try:
        labels = tracker.labels()
    except Exception:  # noqa: BLE001 - a broken tracker yields no findings
        return None
    if not isinstance(labels, (list, tuple)):
        return None
    return [entry for entry in labels if isinstance(entry, dict)]


def _desired_with_sources(resolved) -> dict:
    """``{projected name: (DesiredLabel, source)}`` for the active axes."""
    from ..issue_adapters import build_desired_labels
    from ..issue_conventions import project_label

    desired = build_desired_labels(resolved)
    sources = {}
    for axis in resolved.active_axes():
        for value_name, value in sorted(axis.values.items()):
            name = project_label(axis, value, resolved.projection)
            sources[name] = (value.source or axis.source
                             or "schema-default")
    return {name: (label, sources.get(name, "schema-default"))
            for name, label in desired.items()}


def _online_findings(resolved, tracker) -> list:
    """Rules 1-3 against a duck-typed tracker (no transport is opened here)."""
    from ..issue_adapters import (
        active_prefixes,
        inactive_prefixes,
        normalize_color,
    )
    from ..issue_conventions import TRIAGE_LABELS

    actual = _tracker_labels(tracker)
    if actual is None:
        return []
    by_name = {}
    for entry in actual:
        name = str(entry.get("name") or "")
        if name and name not in by_name:
            by_name[name] = entry

    desired = _desired_with_sources(resolved)
    tracker_source = getattr(tracker, "source", "") or ""
    findings = []

    # Rule 1: declared by the taxonomy, absent on the tracker.
    for name in sorted(desired):
        if name in by_name:
            continue
        findings.append(Finding(
            severity=Severity.INFO,
            check=_CHECK_TRACKER_MISSING,
            file=_PROJECT_CONFIG,
            message=f"taxonomy label '{name}' does not exist on the tracker"
                    + (f" (tracker: {tracker_source})" if tracker_source else ""),
            suggestion="Run 'python scripts/sync.py --labels --apply' to "
                       "create the missing label.",
        ))

    # Rule 2: in our namespace, not in the taxonomy — classification only.
    # "Our namespace" is the projected axis prefix (``type/``, ``area-``), not a
    # bare separator: ``owned_prefixes`` only reports which separator an axis
    # uses, so a bare ``-`` would also match a human label such as
    # ``human-owned``. The prefix set is the same one the prune classifier
    # uses (RVW-1188-04), which keeps both paths consistent.
    prefixes = tuple(sorted({
        prefix.lower()
        for prefix in (*active_prefixes(resolved), *inactive_prefixes(resolved))
        if prefix
    }))
    excluded = set(TRIAGE_LABELS)
    for name in sorted(by_name):
        if name in desired or name in excluded:
            continue
        if not any(name.lower().startswith(prefix) for prefix in prefixes):
            continue
        findings.append(Finding(
            severity=Severity.WARNING,
            check=_CHECK_TRACKER_UNKNOWN,
            file=_PROJECT_CONFIG,
            message=f"label '{name}' carries one of our namespace markers but "
                    "is not part of the resolved taxonomy; it is reported for "
                    "review and never removed automatically",
            suggestion="Add the value to the taxonomy, or keep the label as a "
                       "human-owned addition.",
        ))

    # Rule 3: colour/description drift, naming the resolved source.
    for name in sorted(desired):
        entry = by_name.get(name)
        if entry is None:
            continue
        want, source = desired[name]
        color_ok = normalize_color(entry.get("color")) == normalize_color(
            want.color)
        description = str(entry.get("description") or "")
        description_ok = description == want.description
        if color_ok and description_ok:
            continue
        differences = []
        if not color_ok:
            differences.append(
                f"colour {normalize_color(entry.get('color')) or '<none>'} vs "
                f"{normalize_color(want.color) or '<none>'}")
        if not description_ok:
            differences.append(
                f"description {description!r} vs {want.description!r}")
        findings.append(Finding(
            severity=Severity.WARNING,
            check=_CHECK_TRACKER_DRIFT,
            file=_PROJECT_CONFIG,
            message=f"label '{name}' differs from the resolved taxonomy "
                    f"(source: {source}): " + ", ".join(differences),
            suggestion="Run 'python scripts/sync.py --labels --apply' to "
                       "update the label, or fix the taxonomy value.",
        ))
    return findings


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def _check(root: Path, project_config: Optional[dict], tracker) -> list:
    config = (project_config if isinstance(project_config, dict)
              else _load_config(root))
    section = config.get(_SECTION)
    section = section if isinstance(section, dict) else {}
    if section.get("enabled", True) is False:
        return []  # explicit opt-out -> silent

    resolved = _resolve(config)
    if resolved is None or not resolved.enabled:
        return []

    findings = _offline_findings(resolved)
    if tracker is not None:
        findings.extend(_online_findings(resolved, tracker))
    return findings


def check_issue_labels(
    root: Path,
    project_config: Optional[dict] = None,
    *,
    tracker=None,
) -> list:
    """Return the ``issue-labels.*`` consistency findings for ``root``.

    ``root`` is the project root that supplies ``.meta-config/project.yaml``;
    the role templates and presets come from the framework checkout containing
    this module. Without ``tracker`` only the offline rules 4-6 run — that is
    the ``--validate`` context and it never touches a transport (K-5). With a
    duck-typed ``tracker`` (``labels()``, optional ``source``) the three online
    rules 1-3 run as well — the ``sync.py --labels`` context.

    Fail-soft: an explicitly disabled section or any unexpected error returns
    an empty list instead of raising.
    """
    try:
        return _check(Path(root), project_config, tracker)
    except Exception:  # noqa: BLE001 - fail-soft by contract (spec §4.7)
        return []
