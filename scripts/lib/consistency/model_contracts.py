"""Generated-model-ID consistency check (registry/catalog-driven).

Plan Task 2 (SPEC-PROVIDER-AUDIT-OPENCODE-V2-2026-09-30), AC-2 + AC-12
(consistency side).

For every provider in ``config/ai-providers.yaml`` the check reads the
generated agent artifacts and validates each emitted ``model`` value against
the provider's declared ``model-format`` template and optional
``model-catalog``:

* ``model-format`` — the literal part before ``{model}`` is the required
  prefix (e.g. ``kimi-code/{model}`` → every ID starts with ``kimi-code/``).
  A missing prefix and a **doubled** prefix (``model-format`` applied twice:
  ``kimi-code/kimi-code/*``) are both ERROR findings.
* ``model-catalog`` — when declared (non-empty), every emitted ID must be in
  the catalog; an ID outside it is fail-loud. An absent catalog disables the
  containment check (conservative; spec §2.1 / DECISION-5). The containment
  key drops a ``#variant`` suffix (``provider/model#variant`` is the same
  catalog entry with a selection suffix, spec §3.1).

Provider-agnostic by construction: the check iterates the registry and the
catalog; no provider-name literal appears in the code.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator

from ..frontmatter import parse_frontmatter_text
from ..providers import load_providers_config
from .report import Finding, Severity

from ..doctor_formats import toml_loads_and_error

# tomllib (3.11+) -> tomli -> builtin subset parser; tomli is a tests-only dep (#1154).
_toml_loads, _TomlDecodeError = toml_loads_and_error()

CHECK = "model-contract"
_PLACEHOLDER = "{model}"
_TOML_MECHANISMS = frozenset({"codex-toml"})
_TOML_MODEL_RE = re.compile(r'^\s*model\s*=\s*"([^"]*)"', re.MULTILINE)


def _finding(path: str, message: str, suggestion: str = "") -> Finding:
    return Finding(Severity.ERROR, CHECK, path, message, suggestion)


def _iter_artifacts(directory: Path, ext: str) -> Iterator[Path]:
    if not directory.is_dir():
        return
    for path in sorted(directory.iterdir()):
        if path.is_file() and path.name.endswith(ext):
            yield path


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None


def _rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return str(path)


def _format_prefix(model_format: str) -> str:
    """Literal prefix before ``{model}`` (``""`` when the template is bare)."""
    index = model_format.find(_PLACEHOLDER)
    if index == -1:
        return ""
    return model_format[:index]


def _extract_models(text: str, mechanism: str) -> list[str]:
    """Return the emitted ``model`` value(s) from a generated artifact."""
    if mechanism in _TOML_MECHANISMS:
        try:
            doc = _toml_loads(text)
        except _TomlDecodeError:  # malformed TOML is reported by the artifact check
            return []
        model = doc.get("model") if isinstance(doc, dict) else None
        return [model] if isinstance(model, str) and model else []

    data = parse_frontmatter_text(text)
    model = data.get("model") if isinstance(data, dict) else None
    return [model] if isinstance(model, str) and model else []


def check_model_contracts(
    agent_meta_root: Path, project_config: dict | None = None
) -> list[Finding]:
    """Validate emitted model IDs against ``model-format`` / ``model-catalog``.

    *project_config* is the effective project configuration; it is threaded
    into :func:`load_providers_config` so the check resolves the same surface
    generation emitted (D2). ``None`` keeps the historic registry-only behavior.
    """
    findings: list[Finding] = []
    providers = load_providers_config(agent_meta_root, project_config)
    if not isinstance(providers, dict):
        return findings

    for cfg in providers.values():
        if not isinstance(cfg, dict):
            continue
        agents_dir = cfg.get("agents_dir")
        if not agents_dir:
            continue

        model_format = str(cfg.get("model-format", _PLACEHOLDER))
        prefix = _format_prefix(model_format)
        catalog = cfg.get("model-catalog")
        catalog_set = set(catalog) if isinstance(catalog, list) and catalog else None

        transform = cfg.get("agent-transform")
        transform = transform if isinstance(transform, dict) else {}
        mechanism = str(transform.get("frontmatter-mechanism", "provider-md"))

        ext = str(cfg.get("agent_ext", ".md"))
        for path in _iter_artifacts(agent_meta_root / str(agents_dir), ext):
            text = _read(path)
            if text is None:
                continue
            rel = _rel(path, agent_meta_root)
            for model in _extract_models(text, mechanism):
                findings += _check_model(model, rel, model_format, prefix, catalog_set)

    return findings


def _check_model(
    model: str,
    path: str,
    model_format: str,
    prefix: str,
    catalog_set: set[str] | None,
) -> list[Finding]:
    findings: list[Finding] = []

    if prefix:
        if model.startswith(prefix + prefix):
            findings.append(
                _finding(
                    path,
                    f"model '{model}' has a doubled prefix — model-format "
                    f"'{model_format}' was applied twice.",
                    "Apply model-format exactly once at emission.",
                )
            )
        elif not model.startswith(prefix):
            findings.append(
                _finding(
                    path,
                    f"model '{model}' does not match model-format "
                    f"'{model_format}' (expected prefix '{prefix}').",
                    f"Emit the model as '{prefix}{model}'.",
                )
            )

    if catalog_set is not None and _catalog_id(model) not in catalog_set:
        findings.append(
            _finding(
                path,
                f"model '{model}' is not in the configured model-catalog.",
                "Use a runtime-verified model ID, or extend model-catalog from "
                "the provider's own catalog output.",
            )
        )

    return findings


def _catalog_id(model: str) -> str:
    """The catalog key for *model*: the id without the ``#variant`` suffix.

    The ``#variant`` stripping is a **universal model-ID rule**, not a v2-only
    special case: ``provider/model#variant`` always denotes the same catalog
    entry with a selection suffix, for every provider/catalog this checker
    visits. SPEC-OPENCODE-V2-SUPPORT §3.1 is only the first surface that emits
    the suffix; keeping the rule here (instead of behind a surface/format
    branch) prevents a later provider from producing false mismatches.
    """
    return model.split("#", 1)[0]
