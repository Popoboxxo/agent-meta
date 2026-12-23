"""Health check ``doctor.health.model-library`` (SPEC-model-library-update-models).

Part of ``sync.py --health``; :func:`lib.doctor.run_health` imports it lazily,
so the import of its helpers from :mod:`lib.doctor` is not a cycle.
"""
from __future__ import annotations

from pathlib import Path

from . import model_library as lib
from .consistency.report import Severity
from .doctor import HEALTH_MODEL_LIBRARY, DoctorFinding, _health_finding, _shown


def model_library_findings(project_root: Path, agent_meta_root: Path,
                           config: dict) -> list[DoctorFinding]:
    """Check 5: master/consumer model library; one finding per problem.

    Healthy installations yield exactly one INFO ``mode-report``; problems are
    additional WARNINGs whose message starts with a stable problem id.
    """
    source = "source: scripts/lib/model_library.py"
    findings: list[DoctorFinding] = []

    def warn(file: str, message: str, suggestion: str) -> None:
        findings.append(_health_finding(
            HEALTH_MODEL_LIBRARY, Severity.WARNING, file, message, suggestion, source))

    master = lib.is_master(agent_meta_root, project_root)
    mode = lib.library_source(config)
    dirty = lib.dirty_framework_files(agent_meta_root, project_root)
    if dirty:
        checkout = _shown(agent_meta_root, project_root)
        warn(checkout,
             f"submodule-dirty: library files changed inside the framework checkout: "
             f"{', '.join(dirty)}",
             "back up the changed values, then after user confirmation run "
             f"'git -C {checkout} checkout -- {' '.join(dirty)}' and re-run "
             "'sync.py --update-models' in the project")
    layers = [
        (path, lib.read_registry(path))
        for path in lib.layer_paths(lib.REGISTRY, agent_meta_root, project_root, config)
    ]
    path, models = layers[-1]
    if not master and mode == "local":
        problem = ("missing" if not path.exists() else "corrupt" if models is None
                   else "too-small" if len(models) < lib.MIN_MODELS else "")
        if problem:
            warn(_shown(path, project_root),
                 f"local-library-{problem}: the project model library is not usable",
                 "run 'sync.py' (seeds a missing library)" if problem == "missing"
                 else "delete the file and run 'sync.py', or run 'sync.py --update-models'")
    effective = lib.load_effective_registry(agent_meta_root, project_root, config)
    for row in lib.tier_models_missing(
            agent_meta_root, effective, None if master else config):
        warn("",
             f"{'tier-models-not-in-registry' if master else 'tier-model-missing'}: "
             f"{row['provider']} {row['model']} ({', '.join(row['used-by'])})",
             "run 'sync.py --update-models'" + (
                 "; tier files are maintained by hand" if master else
                 ", add the model to model-library.entries, or set "
                 "model-library.source: global"))
    known = {str(m["id"]) for _path, loaded in layers for m in loaded or []}
    entries = lib.own_entries(config)
    overrides = sum(1 for entry in entries if str(entry["id"]) in known)
    counts = ", ".join(f"{_shown(p, project_root)}={len(m or [])}" for p, m in layers)
    findings.append(_health_finding(
        HEALTH_MODEL_LIBRARY, Severity.INFO, "",
        f"mode-report: {'master' if master else mode}; {counts}; "
        f"own entries {len(entries)} ({overrides} override a library model)",
        "", source))
    return findings
