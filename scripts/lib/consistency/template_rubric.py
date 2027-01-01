"""Template rubric rules and baseline gating (IC-1 / G1 / D1, issue #885).

The six rubric rules R1/R2/R4/R5/R9/R11 lived only inside the pytest module
``tests/test_template_rubric_lint.py``; with an empty allowlist and
``xfail(strict=False)`` the lint could never turn red (G1). This module moves
the rule bodies 1:1 out of the test so they are executable outside pytest
(D1), and adds the fail-closed gating against a measured, shrink-only
baseline (``config/template-rubric-baseline.yaml``).

Gating rules:
- ``(rule, role)`` in the baseline -> INFO ``templates.rubric``
- ``(rule, role)`` not in the baseline -> ERROR ``templates.rubric``
- missing/unreadable baseline -> exactly one ERROR
  ``templates.rubric-baseline-missing`` (never "everything tolerated")

``--write`` is the only write path (``if __name__ == "__main__"``): it
measures, writes sorted/deterministically, and refuses to shrink an existing
baseline (``BaselineShrinkRefused``, exit code 2).
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Mapping, Sequence

if __package__ in (None, ""):  # pragma: no cover - direct script invocation
    _SCRIPTS_DIR = Path(__file__).resolve().parents[2]
    if str(_SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS_DIR))
    from lib.consistency.report import Finding as ConsistencyFinding
    from lib.consistency.report import Severity
    from lib.discovery import iter_role_templates
    from lib.yaml_cache import yaml_safe_load
else:
    from .report import Finding as ConsistencyFinding
    from .report import Severity
    from ..discovery import iter_role_templates
    from ..yaml_cache import yaml_safe_load

RULES = ("R1", "R2", "R4", "R5", "R9", "R11")

CANONICAL_SECTIONS = (
    "Purpose",
    "Boundaries",
    "Parse input",
    "Workflow",
    "Output contract",
    "Don'ts",
    "Escalation",
    "Project context",
    "Language",
)

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_ISSUE_RE = re.compile(r"Issue\s+#\d+")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüß]+")
_DE_MARKERS = frozenset({
    "der", "die", "das", "den", "dem", "des", "und", "oder", "aber",
    "ist", "sind", "war", "waren", "nicht", "kein", "keine", "keinen",
    "mit", "für", "von", "zu", "zum", "zur", "im", "auf", "aus", "bei",
    "durch", "über", "unter", "vor", "nach", "wird", "werden", "wurde",
    "wurden", "hat", "haben", "hatte", "kann", "können", "soll", "sollte",
    "sollten", "muss", "müssen", "darf", "dürfen", "ich", "du", "wir",
    "sie", "sich", "dies", "diese", "dieses", "jeder", "jede", "jedes",
    "aller", "alle", "alles", "etwas", "nichts", "wenn", "dann", "weil",
    "dass", "obwohl", "während", "seit", "bis", "daher", "deshalb",
    "bitte", "hinweis", "anmerkung", "fehler", "siehe", "könnte", "würde",
    "müsste", "einem", "einer", "eines", "einen", "nur", "auch", "noch",
    "bereits", "wieder", "hier", "dort", "sowie", "insbesondere", "gemäß",
    "zwischen", "innerhalb", "beispielsweise",
})

DEFAULT_MAPPINGS: Mapping[str, Mapping] = {
    "source": {"agents_dir": "agents/1-generic", "agent_ext": ".md"},
}

BASELINE_RELPATH = "config/template-rubric-baseline.yaml"
BASELINE_SCHEMA = 1
CHECK_ID = "templates.rubric"
BASELINE_MISSING_CHECK_ID = "templates.rubric-baseline-missing"


@dataclass(frozen=True)
class Finding:
    """Rule finding produced by an individual ``check_r*`` body.

    Kept under the historic name so the six rule bodies move over unchanged
    from ``tests/test_template_rubric_lint.py``.
    """

    rule_id: str
    path: str
    message: str


@dataclass(frozen=True)
class RubricViolation:
    """One measured rule violation of a single role template."""

    rule: str          # "R1" …
    role: str          # file stem
    message: str       # plain text from check_<rule>


class BaselineUnavailableError(RuntimeError):
    """The rubric baseline is missing, unreadable or structurally invalid."""


class BaselineShrinkRefused(RuntimeError):
    """``--write`` would shrink the existing baseline; shrinking is hand work."""


def check_r1(text: str, path: str = "") -> list[Finding]:
    """R1: frontmatter description length only (max 160 chars)."""
    frontmatter, _ = _frontmatter_and_body(text)
    description = _description(frontmatter)
    if description is None:
        return [Finding("R1", path, "missing frontmatter description")]
    if len(description) > 160:
        return [Finding("R1", path, f"description has {len(description)} chars (max 160)")]
    return []


def check_r2(text: str, path: str = "") -> list[Finding]:
    """R2: Boundaries present (class-aware, D2/Q3)."""
    _, body = _frontmatter_and_body(text)
    if _is_xml6block_template(body):
        persona = _extract_tag_block(body, "persona")
        if persona is None:
            return [Finding("R2", path, "missing '<persona>' block")]
        markers = (
            "boundaries",
            "does not",
            "do not",
            "don't",
            "{{worker_role_block}}",
            "execute nothing directly",
        )
        persona_lower = persona.lower()
        if any(marker in persona_lower for marker in markers):
            return []
        return [Finding("R2", path, "xml-6block persona missing boundary marker")]
    names = [name for _, name in _headings(body)]
    if "Boundaries" in names:
        return []
    legacy = [name for name in names if name.lower() in {"grenzen", "does not", "does-not"}]
    if legacy:
        return [Finding("R2", path, f"non-canonical Boundaries section: {legacy[0]!r}")]
    return [Finding("R2", path, "missing canonical 'Boundaries' section")]


def check_r4(text: str, path: str = "") -> list[Finding]:
    """R4: Output contract present (class-aware, D2)."""
    _, body = _frontmatter_and_body(text)
    if _is_xml6block_template(body):
        if _extract_tag_block(body, "output_contract") is None:
            return [Finding("R4", path, "missing '<output_contract>' block")]
        return []
    names = [name for _, name in _headings(body)]
    canonical = [name for name in names if name == "Output contract"]
    legacy_variants = {"return", "json output schema", "output-contract", "output schema"}
    legacy = [name for name in names if name.lower() in legacy_variants]
    findings: list[Finding] = []
    if len(canonical) != 1:
        findings.append(
            Finding("R4", path, f"expected 1 'Output contract' section, found {len(canonical)}")
        )
    if legacy:
        findings.append(Finding("R4", path, f"non-canonical output section: {legacy[0]!r}"))
    return findings


def check_r5(text: str, path: str = "") -> list[Finding]:
    """R5: Don'ts/constraints present (class-aware, D2)."""
    _, body = _frontmatter_and_body(text)
    if _is_xml6block_template(body):
        if _extract_tag_block(body, "constraints") is None and _extract_tag_block(body, "rules") is None:
            return [Finding("R5", path, "missing '<constraints>' or '<rules>' block")]
        return []
    lines = body.splitlines()
    start = None
    level = None
    for index, line in enumerate(lines):
        match = _HEADING_RE.match(line)
        if match and match.group(2).strip() == "Don'ts":
            start, level = index + 1, len(match.group(1))
            break
    if start is None:
        return [Finding("R5", path, "missing canonical \"Don'ts\" section")]
    bullets = 0
    for line in lines[start:]:
        match = _HEADING_RE.match(line)
        if match and len(match.group(1)) <= (level or 6):
            break
        if re.match(r"^\s*([-*+]|\d+\.)\s+", line):
            bullets += 1
    if bullets > 7:
        return [Finding("R5", path, f"Don'ts has {bullets} bullets (max 7)")]
    return []


def check_r9(text: str, path: str = "") -> list[Finding]:
    """R9: no 'Issue #N' in the body outside HTML comments."""
    _, body = _frontmatter_and_body(text)
    stripped = _HTML_COMMENT_RE.sub("", body)
    matches = _ISSUE_RE.findall(stripped)
    if matches:
        return [Finding("R9", path, f"Issue reference in body: {matches[0]!r}")]
    return []


def check_r11(text: str, path: str = "") -> list[Finding]:
    """R11: German marker quote below 5 percent."""
    _, body = _frontmatter_and_body(text)
    words = _WORD_RE.findall(body)
    if not words:
        return []
    de_count = sum(1 for word in words if word.lower() in _DE_MARKERS)
    ratio = de_count / len(words)
    if ratio >= 0.05:
        return [Finding("R11", path, f"DE-marker quote {ratio:.1%} (max 5%)")]
    return []


def _frontmatter_and_body(text: str) -> tuple[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return "", text
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            return "\n".join(lines[1:index]), "\n".join(lines[index + 1:])
    return "", text


def _is_xml6block_template(body: str) -> bool:
    """Conservative xml-6block signal (Q1): persona + output_contract tags."""
    return "<persona>" in body and "<output_contract>" in body


def _extract_tag_block(body: str, tag: str) -> str | None:
    """Return inner text of the first <tag>...</tag> block, or None."""
    open_re = re.compile(rf"<{re.escape(tag)}(?:\s[^>]*)?>")
    close_re = re.compile(rf"</{re.escape(tag)}>")
    m_open = open_re.search(body)
    if not m_open:
        return None
    m_close = close_re.search(body, m_open.end())
    if not m_close:
        return None
    return body[m_open.end():m_close.start()]


def _description(frontmatter: str) -> str | None:
    for line in frontmatter.splitlines():
        match = re.match(r"^description:\s*(.*)$", line)
        if match:
            value = match.group(1).strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            return value
    return None


def _headings(body: str) -> list[tuple[int, str]]:
    result: list[tuple[int, str]] = []
    for line in body.splitlines():
        match = _HEADING_RE.match(line)
        if match:
            result.append((len(match.group(1)), match.group(2).strip()))
    return result


CHECKS = {
    "R1": check_r1,
    "R2": check_r2,
    "R4": check_r4,
    "R5": check_r5,
    "R9": check_r9,
    "R11": check_r11,
}


def _pair_sort_key(rule: str, role: str) -> tuple[int, str]:
    return (RULES.index(rule), role)


def measure_violations(agent_meta_root: Path) -> list[RubricViolation]:
    """Measure every rubric violation of the role templates below ``root``.

    The scan set is the role discovery contract
    :func:`lib.discovery.iter_role_templates` (roles only; reserved
    ``_``-prefixed resources are not roles), never an own glob.
    """
    root = Path(agent_meta_root)
    violations: list[RubricViolation] = []
    for template in iter_role_templates(root):
        role = template.role
        try:
            text = template.path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        for rule in RULES:
            for finding in CHECKS[rule](text, role):
                violations.append(RubricViolation(
                    rule=finding.rule_id,
                    role=role,
                    message=finding.message,
                ))
    violations.sort(key=lambda v: (*_pair_sort_key(v.rule, v.role), v.message))
    return violations


def load_baseline_entries(
    path: Path, label: str, *, required: Sequence[str]
) -> list[dict]:
    """Read the ``entries`` list of a baseline YAML and check its shape.

    ``label`` is the path shown in messages; ``required`` names the fields every
    entry must carry as a string, so rubric and collision baselines share one
    reader (IC-9).

    Raises:
        BaselineUnavailableError: file missing, unreadable, malformed or
            structurally invalid (fail-closed; never "everything tolerated").
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise BaselineUnavailableError(
            f"cannot read {label}: {exc}"
        ) from exc
    try:
        data = yaml_safe_load(text)
    except Exception as exc:  # noqa: BLE001 - any parse failure is fail-closed
        raise BaselineUnavailableError(
            f"cannot parse {label}: {exc}"
        ) from exc
    if not isinstance(data, dict):
        raise BaselineUnavailableError(
            f"{label}: top-level document must be a mapping"
        )
    entries = data.get("entries")
    if entries is None:
        entries = []
    if not isinstance(entries, list):
        raise BaselineUnavailableError(
            f"{label}: 'entries' must be a list"
        )
    fields = " and ".join(f"'{name}'" for name in required)
    for index, item in enumerate(entries):
        if not isinstance(item, dict):
            raise BaselineUnavailableError(
                f"{label}: entries[{index}] must be a mapping"
            )
        if any(not isinstance(item.get(name), str) for name in required):
            raise BaselineUnavailableError(
                f"{label}: entries[{index}] needs string {fields}"
            )
    return entries


def load_baseline(agent_meta_root: Path) -> frozenset[tuple[str, str]]:
    """Load the tolerated ``(rule, role)`` pairs from the baseline YAML.

    Raises:
        BaselineUnavailableError: file missing, unreadable, malformed or
            structurally invalid (fail-closed; never "everything tolerated").
    """
    path = Path(agent_meta_root) / BASELINE_RELPATH
    entries = load_baseline_entries(path, BASELINE_RELPATH, required=("rule", "role"))
    return frozenset((item["rule"], item["role"]) for item in entries)


def check_template_rubric(agent_meta_root: Path) -> list[ConsistencyFinding]:
    """Run the rubric against all role templates, gated by the baseline.

    Baseline pair -> INFO ``templates.rubric``; other violation -> ERROR
    ``templates.rubric``; missing/unreadable baseline -> exactly one ERROR
    ``templates.rubric-baseline-missing``.
    """
    root = Path(agent_meta_root)
    try:
        baseline = load_baseline(root)
    except BaselineUnavailableError as exc:
        return [ConsistencyFinding(
            Severity.ERROR,
            BASELINE_MISSING_CHECK_ID,
            BASELINE_RELPATH,
            f"template rubric baseline unavailable: {exc}",
            "Generate the baseline with "
            "'python3 scripts/lib/consistency/template_rubric.py --write'",
        )]
    rel_by_role = {t.role: t.rel_source for t in iter_role_templates(root)}
    findings: list[ConsistencyFinding] = []
    for violation in measure_violations(root):
        rel = rel_by_role.get(violation.role, violation.role)
        detail = f"{violation.rule} {violation.role}: {violation.message}"
        if (violation.rule, violation.role) in baseline:
            findings.append(ConsistencyFinding(
                Severity.INFO, CHECK_ID, rel,
                f"{detail} (baseline-tolerated)",
            ))
        else:
            findings.append(ConsistencyFinding(
                Severity.ERROR, CHECK_ID, rel,
                detail,
                "Fix the template or add a reviewed baseline entry via the generator",
            ))
    return findings


def _render_baseline(
    violations: list[RubricViolation],
    templates_count: int,
    measured: str,
) -> str:
    pairs = sorted(
        {(v.rule, v.role) for v in violations},
        key=lambda pair: _pair_sort_key(pair[0], pair[1]),
    )
    lines = [
        "# Gemessen, nicht erfunden: erzeugt von "
        "`python3 scripts/lib/consistency/template_rubric.py --write`.",
        "# Nur schrumpfen. Jede Vergrößerung ist eine Review-Entscheidung (Pin im Test).",
        f"schema: {BASELINE_SCHEMA}",
        f'measured: "{measured}"',
        f"templates: {templates_count}",
    ]
    if pairs:
        lines.append("entries:")
        for rule, role in pairs:
            lines.append(f"  - {{rule: {rule}, role: {role}}}")
    else:
        lines.append("entries: []")
    return "\n".join(lines) + "\n"


def write_baseline(
    agent_meta_root: Path,
    *,
    measured: str | None = None,
) -> Path:
    """Measure and write the baseline sorted/deterministically.

    Raises:
        BaselineShrinkRefused: the new entry set would be smaller than the
            existing baseline (shrink only by hand with a visible diff).
    """
    root = Path(agent_meta_root)
    path = root / BASELINE_RELPATH
    violations = measure_violations(root)
    new_pairs = {(v.rule, v.role) for v in violations}
    if path.exists():
        existing = load_baseline(root)
        if len(new_pairs) < len(existing):
            raise BaselineShrinkRefused(
                f"{BASELINE_RELPATH}: refusing to shrink baseline from "
                f"{len(existing)} to {len(new_pairs)} entries"
            )
    templates_count = len(list(iter_role_templates(root)))
    rendered = _render_baseline(
        violations,
        templates_count,
        measured if measured is not None else date.today().isoformat(),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(rendered, encoding="utf-8")
    return path


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Measure and write the template rubric baseline (IC-1).")
    parser.add_argument(
        "--write",
        action="store_true",
        help="measure violations and write config/template-rubric-baseline.yaml",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[3],
        help="agent-meta repository root",
    )
    parser.add_argument(
        "--measured",
        default=None,
        help="override the measured date (ISO date, default: today)",
    )
    args = parser.parse_args(argv)
    if not args.write:
        parser.print_help()
        return 2
    try:
        write_baseline(args.root, measured=args.measured)
    except BaselineShrinkRefused as exc:
        print(f"BaselineShrinkRefused: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised via CLI
    raise SystemExit(_cli())
