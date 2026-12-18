"""Family content channel consistency checks (IC-7, #877).

Implements the 15 stable family finding IDs of ``SPEC-family-layer-877`` with
their fixed severities. :func:`check_family` resolves the pinned canon under
the member project and reports config, checkout, pin, roster, identity, rule
collision, unknown canon file, contract, snippet reference and provenance
problems as :class:`Finding` objects -- never by raising. Absence of the
``family:`` key (or a missing ``project_root``/``config``) keeps the channel
off: the result is an empty list and no filesystem/git access happens
(invariant 1).

:func:`check_family_provenance` verifies that rendered family artifacts carry
their provenance carriers: materialized ``.meta-config/family/*.json`` data
files need a matching sidecar (``family-source``, ``pin``, ``sha256`` over the
data bytes) and rendered family rule targets need the ``family-source``
frontmatter field plus the ``> Family-Source:`` header line.

Finding IDs are a public contract: the names and severities below must stay
stable (AC-20).
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from ..family import (
    FAMILY_HEADER_PREFIX,
    FAMILY_ROSTER_FILE,
    FAMILY_SIDECAR_DIR,
    FAMILY_SOURCE_FIELD,
    FamilyError,
    check_family_collisions,
    parse_family_declaration,
    qualify_rule_name,
    read_family_roster,
    resolve_family_sources,
)
from ..io import load_yaml_file
from ..log import SyncLog
from .report import Finding, Severity

PROJECT_CONFIG_REL = ".meta-config/project.yaml"
_FAMILY_MANAGED_INDEX = ".agent-meta-managed"
_SIDECAR_SUFFIX = ".meta.yaml"
_COMMIT_RE = re.compile(r"[0-9a-f]{40}")
_SHA256_RE = re.compile(r"[0-9a-f]{64}")
_SNIPPET_REF_RE = re.compile(r"\{\{(FAMILY_[A-Z0-9_]+_BLOCK)\}\}")
_IGNORED_WARNING_RE = re.compile(
    r"^family: ignored (.+?) \(not an enabled",
)
_MEMBER_WARNING_RE = re.compile(
    r"^family: member '([^']*)' is not in roster of '([^']*)'",
)
_COLLISION_PATH_RE = re.compile(r" from (.+?) collides ")
_WARN_PREFIX = "[WARN]   "
_SKIP_SCAN_DIRS = frozenset({
    ".git",
    ".tmp",
    ".meta-config",
    ".venv",
    "__pycache__",
    "external",
    "node_modules",
    "venv",
})

#: Stable finding IDs in the order of the IC-7 table (never rename).
FINDING_IDS: tuple[str, ...] = (
    "family.invalid-config",
    "family.checkout-invalid",
    "family.checkout-missing",
    "family.pin-not-a-commit",
    "family.pin-mismatch",
    "family.roster-missing",
    "family.roster-invalid",
    "family.roster-mismatch",
    "family.identity-mismatch",
    "family.rule-collision",
    "family.unknown-file",
    "family.contract-invalid",
    "family.unknown-snippet-variable",
    "family.provenance-missing",
    "family.snippet-unused",
)

FINDING_SEVERITIES: dict[str, Severity] = {
    "family.invalid-config": Severity.ERROR,
    "family.checkout-invalid": Severity.ERROR,
    "family.checkout-missing": Severity.ERROR,
    "family.pin-not-a-commit": Severity.ERROR,
    "family.pin-mismatch": Severity.ERROR,
    "family.roster-missing": Severity.WARNING,
    "family.roster-invalid": Severity.ERROR,
    "family.roster-mismatch": Severity.WARNING,
    "family.identity-mismatch": Severity.ERROR,
    "family.rule-collision": Severity.ERROR,
    "family.unknown-file": Severity.WARNING,
    "family.contract-invalid": Severity.ERROR,
    "family.unknown-snippet-variable": Severity.ERROR,
    "family.provenance-missing": Severity.ERROR,
    "family.snippet-unused": Severity.INFO,
}

_ROSTER_FINDING_IDS = frozenset({
    "family.roster-missing",
    "family.roster-invalid",
    "family.roster-mismatch",
    "family.identity-mismatch",
})


class _QuietLog(SyncLog):
    """SyncLog that records warnings without printing them to stderr."""

    def warn(self, message: str, p0: bool = False) -> None:
        if message in self._seen_warnings:
            return
        self._seen_warnings.add(message)
        self.warnings.append(f"{_WARN_PREFIX}{message}")
        if p0:
            self.p0.append(message)


def _finding(
    check_id: str, file: str, message: str, suggestion: str = "",
) -> Finding:
    """Build a Finding with the stable severity for *check_id*."""
    severity = FINDING_SEVERITIES.get(check_id, Severity.ERROR)
    if not message.startswith(f"{check_id}:"):
        message = f"{check_id}: {message}"
    return Finding(severity, check_id, file, message, suggestion)


def _relative(path: Path, base: Path) -> str:
    """Posix path of *path* relative to *base*; absolute fallback if outside."""
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        try:
            return path.relative_to(base).as_posix()
        except ValueError:
            return path.as_posix()


def _checkout_rel(checkout: str, *parts: str) -> str:
    """Project-relative posix path below the declared *checkout*."""
    base = Path(checkout).as_posix().rstrip("/")
    tail = [Path(part).as_posix().lstrip("/") for part in parts]
    return "/".join([base, *tail]) if base else "/".join(tail)


def _sorted_unique(findings: list[Finding]) -> list[Finding]:
    """Deduplicate identical findings and sort deterministically."""
    seen: set[tuple[str, str, str, str]] = set()
    unique: list[Finding] = []
    for finding in findings:
        key = (
            finding.severity.value,
            finding.check,
            finding.file,
            finding.message,
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(finding)
    return sorted(
        unique,
        key=lambda finding: (
            finding.file, finding.check, finding.message,
        ),
    )


def _finding_file_for_error(check_id: str, checkout: str) -> str:
    """Project-relative Finding.file for an error line of *check_id*."""
    if check_id in _ROSTER_FINDING_IDS:
        return _checkout_rel(checkout, FAMILY_ROSTER_FILE)
    return PROJECT_CONFIG_REL


def _findings_from_family_error(
    exc: FamilyError, declaration,
) -> list[Finding]:
    """Map every ``<finding-id>: <detail>`` line of *exc* to a Finding."""
    findings: list[Finding] = []
    for raw_line in str(exc).splitlines():
        line = raw_line.strip()
        if not line:
            continue
        check_id = line.split(":", 1)[0].strip()
        if check_id not in FINDING_SEVERITIES:
            check_id = "family.invalid-config"
        file = _finding_file_for_error(check_id, declaration.checkout)
        findings.append(_finding(check_id, file, line))
    return findings


def _resolver_warning_findings(
    warnings: list[str],
    declaration,
    sources: list,
    project_root: Path,
) -> list[Finding]:
    """Translate resolver log warnings into typed family findings."""
    roster_file = _checkout_rel(declaration.checkout, FAMILY_ROSTER_FILE)
    canon_root = sources[0].root if sources else None
    findings: list[Finding] = []
    for entry in warnings:
        message = entry.removeprefix(_WARN_PREFIX)
        if message.startswith("family: no family.yaml"):
            findings.append(_finding(
                "family.roster-missing",
                roster_file,
                f"no {FAMILY_ROSTER_FILE} in canon checkout "
                f"{declaration.checkout!r}; roster check skipped",
            ))
            continue
        member_match = _MEMBER_WARNING_RE.match(message)
        if member_match is not None:
            member, roster_family = member_match.groups()
            detail = (
                f"member {member!r} is not listed in roster of "
                f"{roster_family!r}"
            )
            members: tuple[str, ...] | None = None
            if canon_root is not None:
                try:
                    roster = read_family_roster(canon_root)
                except (FamilyError, OSError):
                    roster = None
                if roster is not None:
                    members = roster.members
            if members is not None:
                listed = ", ".join(members) if members else "(none)"
                detail += f" (members: {listed})"
            findings.append(_finding(
                "family.roster-mismatch", roster_file, detail,
            ))
            continue
        ignored_match = _IGNORED_WARNING_RE.match(message)
        if ignored_match is not None:
            rel_posix = ignored_match.group(1)
            findings.append(_finding(
                "family.unknown-file",
                _checkout_rel(declaration.checkout, rel_posix),
                f"canon file {rel_posix!r} in {declaration.checkout!r} is "
                "outside the allowlist (rules/*.md, snippets/*.md, "
                "contracts/*.json|*.yaml|*.yml) and is ignored",
            ))
    return findings


def _rule_collision_findings(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    sources: list,
) -> list[Finding]:
    """Report family rules whose qualified output name is already taken."""
    try:
        from ..rules import collect_rule_sources

        baseline_config = {
            key: value for key, value in config.items() if key != "family"
        }
        platforms = config.get("platforms", [])
        if not isinstance(platforms, list):
            platforms = []
        baseline = collect_rule_sources(
            agent_meta_root,
            platforms,
            config=baseline_config,
            project_root=project_root,
            log=_QuietLog(),
        )
        rule_names = {source.output_name for source in baseline}
        messages = check_family_collisions(sources, rule_names)
    except Exception:  # noqa: BLE001 - consistency check must never raise
        return []

    findings: list[Finding] = []
    for message in messages:
        file = PROJECT_CONFIG_REL
        path_match = _COLLISION_PATH_RE.search(message)
        if path_match is not None:
            canon_path = Path(path_match.group(1))
            if canon_path.is_absolute():
                file = _relative(canon_path, project_root)
        findings.append(_finding("family.rule-collision", file, message))
    return findings


def _contract_findings(
    sources: list, project_root: Path,
) -> list[Finding]:
    """Validate every classified canon contract; report parse/shape errors."""
    try:
        from ..family_contracts import normalize_contract_data
    except Exception:  # noqa: BLE001 - optional module import must not raise
        return []
    findings: list[Finding] = []
    for source in sources:
        for path in source.contracts:
            try:
                normalize_contract_data(path)
            except FamilyError as exc:
                check_id = str(exc).split(":", 1)[0].strip()
                if check_id != "family.contract-invalid":
                    check_id = "family.contract-invalid"
                findings.append(_finding(
                    check_id,
                    _relative(path, project_root),
                    str(exc),
                ))
            except Exception as exc:  # noqa: BLE001 - map every failure
                findings.append(_finding(
                    "family.contract-invalid",
                    _relative(path, project_root),
                    f"cannot validate contract {path}: {exc}",
                ))
    return findings


def _snippet_variable_name(path: Path) -> str:
    """``FAMILY_<STEM>_BLOCK`` variable name for a canon snippet file."""
    stem = re.sub(r"[^A-Za-z0-9]+", "_", path.stem).upper()
    return f"FAMILY_{stem}_BLOCK"


def _scan_template_files(
    agent_meta_root: Path, project_root: Path,
) -> list[tuple[Path, Path]]:
    """Deterministically sorted (file, relative base) snippet-scan targets."""
    targets: list[tuple[Path, Path]] = []
    agents_dir = agent_meta_root / "agents"
    if agents_dir.is_dir():
        for path in sorted(
            agents_dir.rglob("*.md"), key=lambda item: item.as_posix(),
        ):
            if path.is_file():
                targets.append((path, agent_meta_root))
    ext_dir = project_root / ".claude" / "3-project"
    if ext_dir.is_dir():
        for path in sorted(
            ext_dir.glob("*-ext.md"), key=lambda item: item.as_posix(),
        ):
            if path.is_file():
                targets.append((path, project_root))
    return targets


def _snippet_findings(
    agent_meta_root: Path,
    project_root: Path,
    sources: list,
) -> list[Finding]:
    """Scan templates/extensions for ``{{FAMILY_<STEM>_BLOCK}}`` references."""
    available: dict[str, Path] = {}
    for source in sources:
        for path in source.snippets:
            available[_snippet_variable_name(path)] = path

    referenced: set[str] = set()
    findings: list[Finding] = []
    for path, base in _scan_template_files(agent_meta_root, project_root):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        rel = _relative(path, base)
        for variable in sorted(set(_SNIPPET_REF_RE.findall(text))):
            referenced.add(variable)
            if variable in available:
                continue
            findings.append(_finding(
                "family.unknown-snippet-variable",
                rel,
                f"{{{{{variable}}}}} referenced in {rel} has no matching "
                "canon snippet",
            ))

    for variable, path in sorted(available.items()):
        if variable in referenced:
            continue
        rel = _relative(path, project_root)
        findings.append(_finding(
            "family.snippet-unused",
            rel,
            f"canon snippet {rel} ({variable}) is not referenced by any "
            "template or extension",
        ))
    return findings


def _managed_json_files(family_dir: Path) -> list[Path]:
    """JSON data artifacts in ``.meta-config/family`` (managed if indexed)."""
    index_path = family_dir / _FAMILY_MANAGED_INDEX
    managed: set[str] | None = None
    if index_path.is_file():
        try:
            managed = {
                line.strip()
                for line in index_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            }
        except (OSError, UnicodeDecodeError):
            managed = None
    json_files = sorted(
        path
        for path in family_dir.iterdir()
        if path.is_file() and path.suffix == ".json"
    )
    if managed is not None:
        json_files = [path for path in json_files if path.name in managed]
    return json_files


def _sidecar_findings(
    project_root: Path, declaration,
) -> list[Finding]:
    """Check materialized contract JSON files and their provenance sidecars."""
    family_dir = project_root / FAMILY_SIDECAR_DIR
    if not family_dir.is_dir():
        return []
    findings: list[Finding] = []
    for json_path in _managed_json_files(family_dir):
        rel_json = _relative(json_path, project_root)
        sidecar = json_path.with_name(f"{json_path.stem}{_SIDECAR_SUFFIX}")
        rel_sidecar = _relative(sidecar, project_root)
        if not sidecar.is_file():
            findings.append(_finding(
                "family.provenance-missing",
                rel_json,
                f"materialized contract {rel_json} has no provenance sidecar "
                f"{rel_sidecar}",
            ))
            continue
        try:
            sidecar_data = load_yaml_file(sidecar, on_error="raise")
        except Exception as exc:  # noqa: BLE001 - unreadable sidecar is a finding
            findings.append(_finding(
                "family.provenance-missing",
                rel_sidecar,
                f"sidecar {rel_sidecar} is unreadable: {exc}",
            ))
            continue
        if not isinstance(sidecar_data, dict):
            findings.append(_finding(
                "family.provenance-missing",
                rel_sidecar,
                f"sidecar {rel_sidecar} is not a mapping",
            ))
            continue

        problems: list[str] = []
        source_value = sidecar_data.get("family-source")
        if not isinstance(source_value, str) or not source_value.strip():
            problems.append("missing 'family-source'")
        pin_value = sidecar_data.get("pin")
        if not (
            isinstance(pin_value, str) and _COMMIT_RE.fullmatch(pin_value)
        ):
            problems.append("missing or invalid 'pin'")
        digest = hashlib.sha256(json_path.read_bytes()).hexdigest()
        sha_value = sidecar_data.get("sha256")
        if not (
            isinstance(sha_value, str)
            and _SHA256_RE.fullmatch(sha_value)
            and sha_value == digest
        ):
            problems.append(
                f"'sha256' does not match artifact bytes (expected {digest})"
            )
        if (
            isinstance(pin_value, str)
            and _COMMIT_RE.fullmatch(pin_value)
            and _COMMIT_RE.fullmatch(declaration.pinned_commit or "")
            and pin_value != declaration.pinned_commit
        ):
            problems.append(
                f"'pin' {pin_value} does not match declared pinned_commit "
                f"{declaration.pinned_commit}"
            )
        if (
            isinstance(source_value, str)
            and isinstance(pin_value, str)
            and pin_value
            and not source_value.endswith(f"@{pin_value}")
        ):
            problems.append(
                "'family-source' does not reference the sidecar pin"
            )
        if problems:
            findings.append(_finding(
                "family.provenance-missing",
                rel_sidecar,
                f"sidecar {rel_sidecar} for {rel_json} does not match: "
                + "; ".join(problems),
            ))
    return findings


def _rendered_rule_targets(
    project_root: Path, names: set[str], excluded_roots: set[Path],
) -> list[Path]:
    """Deterministically find rendered rule targets matching *names*."""
    if not project_root.is_dir() or not names:
        return []
    resolved_excluded = {root.resolve() for root in excluded_roots}
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(project_root):
        current = Path(dirpath)
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in _SKIP_SCAN_DIRS
            and current.joinpath(name).resolve() not in resolved_excluded
        )
        for filename in sorted(filenames):
            if filename in names:
                found.append(current / filename)
    return found


def _rule_provenance_findings(
    project_root: Path, sources: list,
) -> list[Finding]:
    """Verify rendered family rule targets carry frontmatter + header line."""
    expected_names: set[str] = set()
    excluded_roots: set[Path] = set()
    for source in sources:
        excluded_roots.add(source.root)
        for path in source.rules:
            expected_names.add(qualify_rule_name(source.family, path))
    if not expected_names:
        return []
    findings: list[Finding] = []
    for target in _rendered_rule_targets(
        project_root, expected_names, excluded_roots,
    ):
        rel = _relative(target, project_root)
        try:
            text = target.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        missing: list[str] = []
        if not re.search(
            rf"(?m)^{re.escape(FAMILY_SOURCE_FIELD)}\s*:", text,
        ):
            missing.append(f"missing '{FAMILY_SOURCE_FIELD}' frontmatter field")
        if FAMILY_HEADER_PREFIX not in text:
            missing.append(
                f"missing '{FAMILY_HEADER_PREFIX.strip()}' header line"
            )
        if missing:
            findings.append(_finding(
                "family.provenance-missing",
                rel,
                f"rendered rule target {rel} has no family provenance: "
                + ", ".join(missing),
            ))
    return findings


def _provenance_findings(
    project_root: Path,
    config: dict,
    sources: list | None = None,
) -> list[Finding]:
    """Internal provenance checks shared by both public entry points."""
    if not isinstance(config, dict) or "family" not in config:
        return []
    declaration = parse_family_declaration(config)
    if declaration is None:
        return []
    findings = _sidecar_findings(project_root, declaration)
    if sources is None:
        try:
            sources = resolve_family_sources(
                config, project_root, _QuietLog(),
            )
        except Exception:  # noqa: BLE001 - provenance check never raises
            sources = []
    findings.extend(_rule_provenance_findings(project_root, sources))
    return findings


def check_family_provenance(
    project_root: Path, config: dict,
) -> list[Finding]:
    """Verify rendered family artifacts carry their provenance carriers.

    Materialized ``.meta-config/family/*.json`` data artifacts must have a
    matching ``<name>.meta.yaml`` sidecar with ``family-source``, a valid
    ``pin`` (matching the declared pin) and a ``sha256`` over the data bytes.
    Rendered family rule targets must contain the ``family-source``
    frontmatter field and the ``> Family-Source:`` header line when the
    family channel is active. Never raises; returns ``[]`` without ``family:``.
    """
    try:
        return _sorted_unique(_provenance_findings(project_root, config))
    except Exception:  # noqa: BLE001 - consistency check must never raise
        return []


def _check_family(
    agent_meta_root: Path,
    project_root: Path | None,
    config: dict | None,
) -> list[Finding]:
    if project_root is None or not isinstance(config, dict):
        return []
    if "family" not in config:
        return []
    declaration = parse_family_declaration(config)
    if declaration is None:
        return []

    log = _QuietLog()
    try:
        sources = resolve_family_sources(config, project_root, log)
    except FamilyError as exc:
        findings = _findings_from_family_error(exc, declaration)
        findings.extend(_provenance_findings(project_root, config, sources=None))
        return _sorted_unique(findings)
    except Exception as exc:  # noqa: BLE001 - map every failure to a Finding
        findings = [_finding(
            "family.invalid-config",
            PROJECT_CONFIG_REL,
            f"family declaration could not be resolved: {exc}",
        )]
        return _sorted_unique(findings)

    findings: list[Finding] = []
    findings.extend(_resolver_warning_findings(
        log.warnings, declaration, sources, project_root,
    ))
    findings.extend(_rule_collision_findings(
        agent_meta_root, project_root, config, sources,
    ))
    findings.extend(_contract_findings(sources, project_root))
    findings.extend(_snippet_findings(
        agent_meta_root, project_root, sources,
    ))
    findings.extend(_provenance_findings(
        project_root, config, sources=sources,
    ))
    return _sorted_unique(findings)


def check_family(
    agent_meta_root: Path,
    project_root: Path | None,
    config: dict | None,
) -> list[Finding]:
    """Run all family checks (IC-7 table).

    Returns ``[]`` when *project_root* or *config* is ``None`` or the
    ``family:`` key is absent (no filesystem/git access in that case).
    Otherwise never raises: every problem is reported as a :class:`Finding`
    with one of the 15 stable ``family.*`` IDs and severities.
    """
    try:
        return _check_family(agent_meta_root, project_root, config)
    except Exception as exc:  # noqa: BLE001 - consistency check must never raise
        return [_finding(
            "family.invalid-config",
            PROJECT_CONFIG_REL,
            f"family check failed: {exc}",
        )]
