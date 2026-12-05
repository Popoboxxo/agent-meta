"""Doctor runner (IC-22, Task 0d.2): registry-driven diagnosis of an installation.

``run_doctor`` loads ``<agent_meta_root>/config/known-issues.yaml`` (the only
registry source, AC-78), evaluates the predicates per active provider, runs the
detectors (:mod:`lib.doctor_detectors`) and returns a sorted
:class:`DoctorReport`. The runner never writes a file: the sole write target of
the doctor tool set (``--out`` in the tmp-sink) belongs to the CLI (Task 0d.3).

Since issue #1389 :func:`run_health` adds a second, non-registry report
(``sync.py --health``) with four stable ``doctor.health.*`` checks for the
installation state itself (checkout, generated roles, version drift, sync
backups). It reuses :class:`DoctorReport` / ``report_to_dict`` so the
``--json`` contract stays one schema (``doctor-findings-v1``, ``summary.mode``).

Severity rule (ADR-11, spec IC-22): effective severity = min(registry severity,
level of the referenced check, UNVERIFIED cap per provider). Finding text is a
registry template with bindings; artifact content only appears in ``quoted``
(at most 120 characters) and as ``file[:line]``.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

import yaml

from .active_set import compute_active_set
from .consistency.report import Finding, Severity
from .context_report import merge_provider_mappings
from .deactivation import get_active_providers
from .doctor_detectors import (
    DetectorSkipped, DetectorUnavailable, Hit, detect,
)
from .doctor_formats import (
    QUOTED_MAX, SkippedCheck, clip, record_skip, skipped_detail_json, skipped_detail_tuple,
    skipped_projection, skipped_severity_counts)
from .doctor_predicates import (
    Env, base_bindings, evaluate_predicates, fixed_in_reached, needs_provider,
    passes_deferred, render, resolve_verified_state,
)
from .doctor_registry import load_validation_context, validate_entry
from .io import yaml_safe_load
from .providers import load_provider_capabilities, load_providers_config
from .repo_containment import resolve_effective_repo_containment

REGISTRY_REL = "config/known-issues.yaml"
REGISTRY_VERSION = 1
CHECK_REGISTRY_INVALID = "doctor.registry-invalid"
CHECK_DETECTOR_UNAVAILABLE = "doctor.detector-unavailable"
CHECK_PROVIDER_FILTER = "doctor.provider-filter"
# Issue #1389: additive read-only health mode (``sync.py --health``). The checks
# are not registry entries: they describe the installation state itself, so they
# always emit exactly one finding per check (INFO when healthy).
SCHEMA_VERSION = "doctor-findings-v1"
HEALTH_FRAMEWORK_CHECKOUT = "doctor.health.framework-checkout"
HEALTH_GENERATED_ROLES = "doctor.health.generated-roles"
HEALTH_VERSION_DRIFT = "doctor.health.version-drift"
HEALTH_SYNC_BACKUPS = "doctor.health.sync-backups"
# Thresholds mirror the sync-backup prune policy (scripts/lib/sync_pipeline.py:
# SYNC_BACKUP_MAX_AGE_DAYS = 30, SYNC_BACKUP_MAX_TOTAL_PER_DIR = 30). They are
# duplicated as plain constants to keep this read-only module independent of the
# sync pipeline; a health finding only recommends the prune, it never deletes.
HEALTH_BACKUP_MAX_AGE_DAYS = 30
HEALTH_BACKUP_MAX_PER_DIR = 30
HEALTH_EXCLUDED_DIRS = frozenset({".git", ".tmp"})
_GITMODULE_PATH = re.compile(r"^\s*path\s*=\s*(.+?)\s*$", re.MULTILINE)
SKIP_FIXED_IN = "fixed-in"
SKIP_PREDICATE = "predicate"
SKIP_UNAVAILABLE = "detector-unavailable"
SKIP_INVALID = "registry-invalid"
_RANK = {Severity.INFO: 0, Severity.WARNING: 1, Severity.ERROR: 2}


@dataclass
class DoctorFinding(Finding):
    """Finding of the doctor; superset of ``consistency.report.Finding``."""

    issue_id: str = ""
    provider: str = ""            # empty = provider-independent
    verified_state: str = ""
    evidence: str = ""
    fix_owner: str = ""
    severity_registry: str = ""   # severity declared by the registry entry
    quoted: str = ""              # artifact excerpt, at most 120 characters
    ref_check: str = ""           # check id behind a finding-ref


@dataclass(frozen=True)
class DoctorReport:
    findings: tuple[DoctorFinding, ...]
    # (issue_id, reason: fixed-in|predicate|detector-unavailable|registry-invalid)
    skipped: tuple[tuple[str, str], ...]
    registry_version: int
    agent_meta_version: str
    mode: str = "doctor"          # "doctor" (registry) | "health" (issue #1389)
    # Canonical skip metadata (issue #1461); ``skipped`` is its projection.
    skipped_detail: tuple[SkippedCheck, ...] = ()


# ------------------------------------------------------------------- registry

def _runner_finding(check: str, issue_id: str, message: str, suggestion: str,
                    severity: Severity, registry: Severity) -> DoctorFinding:
    return DoctorFinding(
        severity, check, REGISTRY_REL, message, suggestion, issue_id=issue_id,
        verified_state="VERIFIED-SOURCE", fix_owner="framework-issue",
        evidence="source: scripts/lib/doctor.py", severity_registry=registry.value)


def _invalid_finding(issue_id: str, error: str) -> DoctorFinding:
    # WARNING without --strict (spec IC-21 H-6); the registry level ERROR lets the
    # CLI raise it to ERROR / exit 2 for --strict (Task 0d.3).
    subject = f"entry {issue_id!r}" if issue_id else "file"
    return _runner_finding(
        CHECK_REGISTRY_INVALID, issue_id,
        f"known-issues registry {subject} is invalid and was skipped",
        clip(error, 200), Severity.WARNING, Severity.ERROR)


def load_known_issues(agent_meta_root: Path) -> tuple[list[dict], list[DoctorFinding]]:
    """Load and validate the registry; fail-soft, never raises.

    Only ``<agent_meta_root>/config/known-issues.yaml`` is read: no project
    override, no search path, no extension (AC-78). Invalid entries are skipped
    and reported as ``doctor.registry-invalid`` findings.
    """
    root = Path(agent_meta_root)
    try:
        doc = yaml_safe_load((root / REGISTRY_REL).read_text(encoding="utf-8"))
        ctx = load_validation_context(root)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError) as exc:
        return [], [_invalid_finding("", f"registry could not be loaded: {type(exc).__name__}")]
    if (not isinstance(doc, dict) or doc.get("registry-version") != REGISTRY_VERSION
            or not isinstance(doc.get("issues"), list) or not doc["issues"]):
        return [], [_invalid_finding("", "registry-version must be 1 and issues a non-empty list")]
    valid, findings, seen = [], [], set()
    for entry in doc["issues"]:
        eid = entry.get("id") if isinstance(entry, dict) else None
        try:
            errors = validate_entry(entry, ctx) if isinstance(entry, dict) else ["entry not a mapping"]
        except Exception as exc:  # validator must never crash the doctor
            errors = [f"validator failed: {type(exc).__name__}"]
        if eid in seen:
            errors = errors + [f"duplicate id {eid!r}"]
        seen.add(eid)
        if errors:
            findings.append(_invalid_finding(str(eid or ""), errors[0]))
        else:
            valid.append(entry)
    return valid, findings


# ---------------------------------------------------------------------- runner

def _agent_meta_version(agent_meta_root: Path) -> str:
    try:
        return (agent_meta_root / "VERSION").read_text(encoding="utf-8").strip() or "unknown"
    except OSError:
        return "unknown"


def _effective_severity(entry: dict, hit: Hit, state: str) -> tuple:
    registry = Severity(entry["severity"])
    effective = registry if hit.severity is None else min(registry, hit.severity, key=_RANK.get)
    if state == "UNVERIFIED":  # ADR-11 cap, evaluated per provider
        effective = min(effective, Severity.WARNING, key=_RANK.get)
    return registry, effective


def _build_finding(entry: dict, env: Env, hit: Hit, bindings: dict) -> DoctorFinding:
    state = resolve_verified_state(entry, env)
    registry, effective = _effective_severity(entry, hit, state)
    # binding values may stem from artifact names: strip control chars, cap length
    values = {k: clip(v) for k, v in {**env.bindings, **bindings}.items()}
    file = hit.file or render(entry["target"].get("path"), values)
    if hit.line:
        file = f"{file}:{hit.line}"
    ev = entry["evidence"]
    return DoctorFinding(
        effective, "doctor." + entry["id"], file,
        render(entry.get("message") or entry["title"], values),
        render(entry["fix-hint"], values),
        issue_id=entry["id"], provider=hit.provider or env.provider, verified_state=state,
        evidence=f"{ev['kind']}: {ev['ref']} ({ev['date']})",
        fix_owner=entry["fix-owner"], severity_registry=registry.value,
        quoted=clip(hit.quoted, QUOTED_MAX), ref_check=hit.ref_check)


def _unavailable_finding(entry: dict, env: Env, reason: str) -> DoctorFinding:
    return DoctorFinding(
        Severity.INFO, CHECK_DETECTOR_UNAVAILABLE, "",
        f"Detector of known issue {entry['id']!r} is unavailable in this environment",
        clip(reason, 200), issue_id=entry["id"], provider=env.provider,
        verified_state="VERIFIED-SOURCE", fix_owner="project-config",
        evidence="source: scripts/lib/doctor_detectors.py", severity_registry="INFO")


def _filter_finding(name: str, known: bool) -> DoctorFinding:
    why = "is not active in this project" if known else "is not a registered provider"
    return DoctorFinding(
        Severity.INFO, CHECK_PROVIDER_FILTER, "",
        "A requested provider was ignored by the provider filter",
        f"Provider {clip(name, 40)!r} {why}; only active providers are checked.",
        provider=clip(name, 40), verified_state="VERIFIED-SOURCE",
        fix_owner="project-config", evidence="source: scripts/lib/doctor.py",
        severity_registry="INFO")


def _provider_env(base: Env, provider: str) -> Env:
    caps = base.caps_map.get(provider) or {}
    return replace(base, provider=provider, providers=(provider,), caps=caps,
                   bindings=base_bindings(provider, caps, base.bindings["tmp_sink"]))


def _run_entry(entry: dict, base: Env, findings: list, detail: dict) -> None:
    envs = ([_provider_env(base, p) for p in base.providers]
            if needs_provider(entry) else [base])
    applied = False
    for env in envs:
        combos, deferred = evaluate_predicates(entry.get("applies_to"), env)
        for combo in combos:
            applied = True
            sub = replace(env, bindings={**env.bindings, **combo})
            try:
                hits = detect(entry["detector"], sub, entry["target"])
            except DetectorSkipped:
                record_skip(detail, entry["id"], SKIP_PREDICATE,
                            entry=entry, provider=env.provider)
                continue
            except DetectorUnavailable as exc:
                # Runtime skip: the environment decided this, not the registry.
                record_skip(detail, entry["id"], SKIP_UNAVAILABLE, provider=env.provider)
                if exc.notify:
                    findings.append(_unavailable_finding(entry, env, exc.reason))
                continue
            for hit in hits:
                bindings = {**combo, **hit.bindings}
                if passes_deferred(deferred, bindings):
                    findings.append(_build_finding(entry, sub, hit, bindings))
    if not applied:
        record_skip(detail, entry["id"], SKIP_PREDICATE, entry=entry)


def _sort_key(f: DoctorFinding) -> tuple:
    return (-_RANK[f.severity], f.issue_id, f.provider, f.file, f.check, f.message, f.quoted)


def _dedupe(findings: list) -> list:
    unique = {}
    for f in findings:
        unique.setdefault((f.check, f.issue_id, f.provider, f.file, f.message, f.quoted), f)
    return sorted(unique.values(), key=_sort_key)


def run_doctor(project_root: Path, agent_meta_root: Path, config: dict, *,
               providers: Sequence[str] | None = None) -> DoctorReport:
    """Evaluate the registry against the project installation (read-only).

    Order (spec IC-22): sync.log snapshot, static / ``finding-ref`` detectors,
    then ``command`` detectors. ``providers`` is intersected with the active
    providers of *config* (``None`` = all active providers); a requested name that
    is unknown or not active is ignored and reported as INFO ``doctor.provider-filter``.
    """
    project_root, agent_meta_root = Path(project_root), Path(agent_meta_root)
    config = config if isinstance(config, dict) else {}
    entries, findings = load_known_issues(agent_meta_root)
    detail: dict = {}   # (issue_id, reason) -> SkippedCheck (issue #1461)
    for finding in findings:
        if finding.issue_id:   # registry-invalid is a runtime class -> ERROR
            record_skip(detail, finding.issue_id, SKIP_INVALID)
    version = _agent_meta_version(agent_meta_root)

    provider_config = load_providers_config(agent_meta_root, config)
    names = get_active_providers(config, provider_config)
    if providers is not None:
        for name in sorted(set(providers) - set(names)):
            known = name in provider_config
            findings.append(_filter_finding(name, known))
        names = [p for p in names if p in set(providers)]
    caps_map = merge_provider_mappings(
        provider_config, load_provider_capabilities(agent_meta_root))
    effective = resolve_effective_repo_containment(config)
    base = Env(
        project_root=project_root, agent_meta_root=agent_meta_root, config=config,
        active_set=compute_active_set(config, agent_meta_root, project_root, warn_sink=[]),
        caps_map=caps_map, provider_config=provider_config, providers=tuple(names),
        bindings=base_bindings("", {}, effective.tmp_sink_path),
        sink_enabled=effective.tmp_sink_enabled,
        shared={"own_variable_seeds": {
            e["detector"]["key"] for e in entries
            if e["detector"].get("kind") == "variable-unreferenced"
            and e["detector"]["key"] != "*"}})

    ordered = sorted(entries, key=lambda e: e["detector"].get("kind") == "command")
    for entry in ordered:
        if fixed_in_reached(version, entry.get("fixed-in")):
            record_skip(detail, entry["id"], SKIP_FIXED_IN, entry=entry)
            continue
        _run_entry(entry, base, findings, detail)

    skipped_detail = skipped_detail_tuple(detail)
    return DoctorReport(
        findings=tuple(_dedupe(findings)), skipped=skipped_projection(skipped_detail),
        registry_version=REGISTRY_VERSION if entries else 0,
        agent_meta_version=version, skipped_detail=skipped_detail)


# ---------------------------------------------------------------------- health

def _health_finding(check: str, severity: Severity, file: str, message: str,
                    suggestion: str, evidence: str) -> DoctorFinding:
    """One health finding; ``issue_id`` is the stable check suffix."""
    return DoctorFinding(
        severity, check, file, message, suggestion,
        issue_id=check.split("doctor.health.", 1)[-1],
        verified_state="VERIFIED-SOURCE", fix_owner="project-config",
        evidence=evidence, severity_registry=severity.value)


def _shown(path: Path, project_root: Path) -> str:
    try:
        return path.relative_to(project_root).as_posix()
    except ValueError:
        return str(path)


def _check_framework_checkout(project_root: Path, agent_meta_root: Path) -> DoctorFinding:
    """Check 1: the framework checkout exists and its submodule is initialized."""
    required = (
        agent_meta_root / "VERSION",
        agent_meta_root / "config" / "known-issues.yaml",
        agent_meta_root / "scripts" / "lib" / "doctor.py",
    )
    missing = [_shown(p, project_root) for p in required if not p.is_file()]
    if missing:
        return _health_finding(
            HEALTH_FRAMEWORK_CHECKOUT, Severity.ERROR,
            _shown(agent_meta_root, project_root),
            f"framework checkout is incomplete (missing: {', '.join(missing)})",
            "restore the agent-meta checkout (or re-run 'git submodule update "
            "--init') before syncing",
            "source: scripts/lib/doctor.py")
    gitmodules = project_root / ".gitmodules"
    declared = []
    if gitmodules.is_file():
        try:
            paths = _GITMODULE_PATH.findall(gitmodules.read_text(encoding="utf-8"))
        except OSError:
            paths = []
        declared = [p for p in paths if "agent-meta" in p]
    for rel in declared:
        sub = project_root / rel
        if not sub.is_dir() or not any(sub.iterdir()):
            return _health_finding(
                HEALTH_FRAMEWORK_CHECKOUT, Severity.ERROR, rel,
                f"agent-meta submodule '{rel}' is declared in .gitmodules but empty",
                "run 'git submodule update --init --recursive'",
                "source: scripts/lib/doctor.py")
    return _health_finding(
        HEALTH_FRAMEWORK_CHECKOUT, Severity.INFO,
        _shown(agent_meta_root, project_root),
        f"framework checkout present (VERSION {_agent_meta_version(agent_meta_root)}); "
        f"{len(declared)} declared agent-meta submodule(s) initialized",
        "", "source: scripts/lib/doctor.py")


def _check_generated_roles(project_root: Path, agent_meta_root: Path, config: dict,
                           caps_map: dict, providers: Sequence[str]) -> DoctorFinding:
    """Check 2: every active provider has its generated role set on disk."""
    try:
        from .roles import resolve_active_roles

        expected = set(resolve_active_roles(agent_meta_root, config))
    except Exception:  # noqa: BLE001 -- a health check must never crash the mode
        expected = set()
    problems, counts = [], []
    for provider in providers:
        rel = (caps_map.get(provider) or {}).get("agents_dir")
        if not rel:
            problems.append(f"{provider}: no agents_dir capability")
            continue
        directory = project_root / str(rel)
        if not directory.is_dir():
            problems.append(f"{provider}: {rel} is missing")
            continue
        stems = {p.stem for p in directory.glob("*.md") if p.is_file()}
        if not stems:
            problems.append(f"{provider}: {rel} is empty")
            continue
        counts.append(f"{provider}={len(stems)}")
        if expected:
            missing = sorted(expected - stems)
            if missing:
                problems.append(
                    f"{provider}: {len(missing)} configured role(s) missing "
                    f"({', '.join(missing[:5])}{'...' if len(missing) > 5 else ''})")
    if problems:
        return _health_finding(
            HEALTH_GENERATED_ROLES, Severity.ERROR, "",
            "generated roles do not match the configured provider(s): "
            + "; ".join(problems),
            "re-run 'python scripts/sync.py' and check the provider "
            "agents_dir configuration",
            "source: scripts/lib/doctor.py")
    return _health_finding(
        HEALTH_GENERATED_ROLES, Severity.INFO, "",
        f"generated roles present for every active provider "
        f"({', '.join(counts)}; expected {len(expected)})",
        "", "source: scripts/lib/doctor.py")


def _project_side_version(project_root: Path, config: dict) -> tuple[str, str]:
    """Return ``(version, source)`` as seen from the project installation."""
    submodule_version = project_root / ".agent-meta" / "VERSION"
    try:
        text = submodule_version.read_text(encoding="utf-8").strip()
    except OSError:
        text = ""
    if text:
        return text, ".agent-meta/VERSION"
    configured = config.get("agent-meta-version") or config.get("agent_meta_version")
    if isinstance(configured, (str, int, float)) and str(configured).strip():
        return str(configured).strip(), ".meta-config/project.yaml"
    return "", ""


def _check_version_drift(project_root: Path, agent_meta_root: Path,
                         config: dict) -> DoctorFinding:
    """Check 3: project-side agent-meta version vs checkout VERSION."""
    checkout = _agent_meta_version(agent_meta_root)
    project_version, source = _project_side_version(project_root, config)
    if not project_version:
        return _health_finding(
            HEALTH_VERSION_DRIFT, Severity.WARNING, "",
            f"project-side framework version is unknown (checkout is {checkout})",
            "run a sync or set 'agent-meta-version' in .meta-config/project.yaml",
            "source: scripts/lib/doctor.py")
    if checkout == "unknown":
        return _health_finding(
            HEALTH_VERSION_DRIFT, Severity.WARNING, "",
            f"checkout VERSION is unreadable; project records {project_version}",
            "restore <agent-meta>/VERSION", "source: scripts/lib/doctor.py")
    if project_version != checkout:
        return _health_finding(
            HEALTH_VERSION_DRIFT, Severity.ERROR, source,
            f"version drift: project records {project_version} ({source}) "
            f"but the checkout is {checkout}",
            "re-run 'python scripts/sync.py' with the intended framework version",
            "source: scripts/lib/doctor.py")
    return _health_finding(
        HEALTH_VERSION_DRIFT, Severity.INFO, source,
        f"project version {project_version} matches the checkout ({source})",
        "", "source: scripts/lib/doctor.py")


def _iter_sync_backups(project_root: Path):
    for path in project_root.rglob("*"):
        if not path.is_file() or ".sync-backup-" not in path.name:
            continue
        parts = path.relative_to(project_root).parts
        if HEALTH_EXCLUDED_DIRS.intersection(parts):
            continue
        yield path


def _check_sync_backups(project_root: Path) -> DoctorFinding:
    """Check 4: age/count of ``*.sync-backup-*`` siblings (WARNING only)."""
    now = datetime.now(timezone.utc).timestamp()
    backups = list(_iter_sync_backups(project_root))
    if not backups:
        return _health_finding(
            HEALTH_SYNC_BACKUPS, Severity.INFO, "",
            "no *.sync-backup-* files present", "",
            "source: scripts/lib/doctor.py")
    aged = [p for p in backups
            if now - p.stat().st_mtime > HEALTH_BACKUP_MAX_AGE_DAYS * 86400]
    per_dir = Counter(p.parent for p in backups)
    crowded = {d: n for d, n in per_dir.items() if n > HEALTH_BACKUP_MAX_PER_DIR}
    if aged or crowded:
        worst = max(crowded, key=crowded.get) if crowded else aged[0].parent
        reasons = []
        if aged:
            reasons.append(f"{len(aged)} older than {HEALTH_BACKUP_MAX_AGE_DAYS} days")
        if crowded:
            reasons.append(
                f"{len(crowded)} director{'y' if len(crowded) == 1 else 'ies'} "
                f"with more than {HEALTH_BACKUP_MAX_PER_DIR} files")
        return _health_finding(
            HEALTH_SYNC_BACKUPS, Severity.WARNING,
            _shown(worst, project_root),
            f"{len(backups)} *.sync-backup-* file(s): " + "; ".join(reasons),
            "prune with 'python scripts/sync.py --prune-sync-backups --dry-run', "
            "then without --dry-run",
            "source: scripts/lib/doctor.py")
    return _health_finding(
        HEALTH_SYNC_BACKUPS, Severity.INFO, "",
        f"{len(backups)} *.sync-backup-* file(s) within the retention policy "
        f"(<= {HEALTH_BACKUP_MAX_AGE_DAYS} days, <= {HEALTH_BACKUP_MAX_PER_DIR} per directory)",
        "", "source: scripts/lib/doctor.py")


def run_health(project_root: Path, agent_meta_root: Path, config: dict, *,
               providers: Sequence[str] | None = None) -> DoctorReport:
    """Run the four additive health checks (issue #1389), read-only.

    Unlike :func:`run_doctor` the report is not registry-driven: each check
    always emits exactly one finding (INFO when healthy, ERROR/WARNING when
    not). ``providers`` limits the generated-role check to the named active
    providers; ``None`` checks all active providers of *config*.
    """
    project_root, agent_meta_root = Path(project_root), Path(agent_meta_root)
    config = config if isinstance(config, dict) else {}
    provider_config = load_providers_config(agent_meta_root, config)
    names = get_active_providers(config, provider_config)
    if providers is not None:
        names = [p for p in names if p in set(providers)]
    caps_map = merge_provider_mappings(
        provider_config, load_provider_capabilities(agent_meta_root))
    findings = [
        _check_framework_checkout(project_root, agent_meta_root),
        _check_generated_roles(project_root, agent_meta_root, config, caps_map, names),
        _check_version_drift(project_root, agent_meta_root, config),
        _check_sync_backups(project_root),
    ]
    return DoctorReport(
        findings=tuple(_dedupe(findings)), skipped=(), registry_version=0,
        agent_meta_version=_agent_meta_version(agent_meta_root), mode="health")


# ---------------------------------------------------------------------- output

def report_to_dict(report: DoctorReport) -> dict:
    """JSON-serialisable form (doctor-findings-v1).

    Fields: top-level ``findings`` and ``summary`` (``total``/``errors``/``warnings``/
    ``infos``, ``registry_version``, ``agent_meta_version``, ``mode``, ``schema``).
    Additive since #1461: ``skipped_detail`` + ``skipped_by_severity`` (exit-neutral).
    """
    findings = [{
        "severity": f.severity.value, "check": f.check, "file": f.file,
        "message": f.message, "suggestion": f.suggestion, "issue_id": f.issue_id,
        "provider": f.provider, "verified_state": f.verified_state,
        "evidence": f.evidence, "fix_owner": f.fix_owner, "quoted": f.quoted,
        "ref_check": f.ref_check, "severity_registry": f.severity_registry,
        "severity_effective": f.severity.value,
    } for f in report.findings]
    count = lambda sev: sum(1 for f in report.findings if f.severity == sev)  # noqa: E731
    return {
        "findings": findings,
        "summary": {
            "total": len(findings), "errors": count(Severity.ERROR),
            "warnings": count(Severity.WARNING), "infos": count(Severity.INFO),
            "registry_version": report.registry_version,
            "agent_meta_version": report.agent_meta_version,
            "mode": report.mode,
            "schema": SCHEMA_VERSION,
            "skipped": [{"issue_id": i, "reason": r} for i, r in report.skipped],
            "skipped_detail": skipped_detail_json(report.skipped_detail),
            "skipped_by_severity": skipped_severity_counts(report.skipped_detail),
            "severity": [{
                "issue_id": f["issue_id"], "provider": f["provider"], "file": f["file"],
                "severity_registry": f["severity_registry"],
                "severity_effective": f["severity_effective"],
            } for f in findings],
        },
    }


def print_doctor_json(report: DoctorReport) -> int:
    """Print the deterministic JSON report; exit code 1 if an effective ERROR exists.

    The return value is deliberately **not** an exit source (ADR-3, #1461): the only
    caller discards it and ``_doctor_exit_code`` (strict-aware) decides.
    """
    data = report_to_dict(report)
    print(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True))
    return 1 if data["summary"]["errors"] else 0


def print_health_text(report: DoctorReport) -> None:
    """Human-readable health report on stdout (issue #1389)."""
    counts: dict = {}
    for finding in report.findings:
        counts[finding.severity.value] = counts.get(finding.severity.value, 0) + 1
    print("Health: {} check(s) | errors {} | warnings {} | infos {} | "
          "agent-meta {}".format(
              len(report.findings), counts.get("ERROR", 0), counts.get("WARNING", 0),
              counts.get("INFO", 0), report.agent_meta_version))
    for f in report.findings:
        print(f"  {f.severity.value:<7} {f.check}")
        print(f"          {f.message}")
        if f.suggestion:
            print(f"          fix: {f.suggestion}")
