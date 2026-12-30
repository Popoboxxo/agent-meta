"""Provider-agnostic artifact validators.

Plan Task 1 (SPEC-PROVIDER-AUDIT-OPENCODE-V2-2026-09-30). One pure function per
artifact kind returns :class:`~lib.consistency.report.Finding` objects and never
writes or raises on malformed input.

Provider-agnostic by construction: the artifact **format** is a parameter
(``opencode-json-v2`` vs ``opencode-json``, a frontmatter allow-list, a TOML
document) — no function reads a provider name. This is the single place where a
silent-drop / invalid-artifact class is turned into a signal (design DECISION-3,
§4.3; spec §5).

The validators are pure (text in, findings out). The one exception is
:func:`validate_mcp_document`, the read-only resolver shared by the sync-time
``--check``/``--validate`` gate and the consistency check so the committed MCP
document is validated by exactly one code path (issue #849).

Reuses ``scripts/lib/consistency/report.py::{Finding, Severity}``.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .doctor_formats import TomlUnsupported, toml_loads_and_error

from .consistency.report import Finding, Severity
from .frontmatter import split_frontmatter
from .io import strip_jsonc_comments, yaml_safe_load
from .path_guard import resolve_contained

try:
    import yaml as _yaml

    _YAML_AVAILABLE = True
except ImportError:  # pragma: no cover - optional dependency
    _YAML_AVAILABLE = False

# tomllib (3.11+) -> tomli -> builtin subset parser; tomli is a tests-only dep (#1154).
_toml_loads, _TomlDecodeError = toml_loads_and_error()

#: Finding check name. Matches the sync-log line ``artifact-contract: <message>``
#: (spec §5) and the AC-13 ``artifact-contract`` error label.
CHECK = "artifact-contract"

#: Mechanisms whose artifacts are serialized as TOML, not Markdown frontmatter.
#: (The former v1-only ``subagent_depth`` guard was removed: the v2 settings
#: document carries the orchestrator depth as ``experimental.subagent_depth`` —
#: IC-15 Nr. 16 is REVERSED by SPEC-OPENCODE-V2-SUPPORT-2026-10-22; a top-level
#: ``subagent_depth`` key is not emitted on the v2 surface.)
TOML_MECHANISMS = frozenset({"codex-toml"})

#: Frontmatter keys every generated agent artifact MUST carry.
REQUIRED_FIELDS = frozenset({"name", "description"})

#: Connection keys opencode v2 supports on an MCP server entry (spec §3.5,
#: Amendment B1). The document check and the merged-catalog check share these
#: rules, so a registry connection and the emitted entry cannot drift apart.
V2_CONNECTION_KEYS = ("timeout", "oauth", "disabled")

#: ``timeout`` sub-keys (milliseconds). All optional; ``startup`` was added by
#: Amendment B1.
V2_TIMEOUT_KEYS = ("startup", "catalog", "execution")

#: ``oauth`` sub-keys — snake_case only. The v2-documented but unsupported
#: ``callback_port``/``redirect_uri``/``auth_server_metadata_url`` and
#: ``oauth: false`` are reported, never silently dropped
#: (``additionalProperties: false`` semantics, spec §3.5).
V2_OAUTH_KEYS = ("client_id", "client_secret", "scope")


@dataclass(frozen=True)
class ArtifactContract:
    """Resolved, provider-agnostic format contract for one provider's artifacts.

    Resolution reads only declared config **values** (``surface-version`` and
    ``agent-transform.{frontmatter-mechanism,allowed-fields,reject-fields}``),
    never a provider name. This is the single source of truth shared by the
    sync-time warning (``agent_sync``) and the consistency check
    (``consistency.artifact_contracts``) so the two cannot diverge.
    """

    mechanism: str
    allowed_fields: set[str] | None
    reject_fields: set[str]
    required_fields: frozenset[str] = REQUIRED_FIELDS
    #: Resolved ``agent-transform.model-pattern`` (SPEC-OPENCODE-V2-SUPPORT
    #: §3.1, plan Task 6). ``None`` disables the model-id check, which keeps
    #: every surface without a declared pattern (all v1 entries) byte-frozen.
    model_pattern: str | None = None


def _artifact_transform(provider_config: dict | None) -> dict:
    """The provider's ``agent-transform`` mapping (empty when absent/malformed)."""
    transform = (provider_config or {}).get("agent-transform")
    return transform if isinstance(transform, dict) else {}


def artifact_v2_surface(provider_config: dict | None) -> bool:
    """Whether the provider declares the v2 silent-drop surface (spec §2.1/§5).

    The allow-list is the v2 guard; the v1 byte shape keeps its unknown keys,
    which the runtime normalizes internally. Missing ``surface-version`` = v2 (#1727).
    """
    surface = str((provider_config or {}).get("surface-version") or "v2")
    mechanism = str(_artifact_transform(provider_config).get("frontmatter-mechanism", "provider-md"))
    return surface == "v2" or mechanism.endswith("-v2")


def resolve_artifact_contract(provider_config: dict | None) -> ArtifactContract:
    """Resolve one provider's declared artifact contract from config data only.

    The ``allowed-fields`` allow-list is enforced on the v2 surface only (spec
    §2.1/§5); this is the one place that rule is applied, so the sync-time
    warning and the consistency check cannot drift apart.

    ``model-pattern`` is read from the already resolved ``agent-transform``
    (the loader selects it from ``surface-model-patterns`` by surface-version,
    plan Task 6). Absent, empty or non-string values mean "no model check" --
    the fail-safe default that keeps surfaces without a declared pattern (the
    whole v1 tree) exactly as before.
    """
    transform = _artifact_transform(provider_config)
    mechanism = str(transform.get("frontmatter-mechanism", "provider-md"))
    allowed = transform.get("allowed-fields")
    allowed_fields = (
        set(allowed)
        if isinstance(allowed, list) and allowed and artifact_v2_surface(provider_config)
        else None
    )
    pattern = transform.get("model-pattern")
    return ArtifactContract(
        mechanism=mechanism,
        allowed_fields=allowed_fields,
        reject_fields=set(transform.get("reject-fields") or []),
        model_pattern=pattern if isinstance(pattern, str) and pattern else None,
    )


def _model_id_matches(model: str, pattern: str) -> bool:
    """Whether *model* fully matches the resolved *pattern*.

    A malformed pattern is treated as "no constraint" (fail-open): the pattern
    is config data and a sync must not crash on it. Runtime behavior is
    unaffected because the emitted value is still whatever the resolver
    produced.
    """
    try:
        return re.fullmatch(pattern, model) is not None
    except re.error:  # pragma: no cover - config-error path
        return True


def _finding(path: str, message: str, suggestion: str = "") -> Finding:
    return Finding(Severity.ERROR, CHECK, path, message, suggestion)


def validate_toml(text: str, path: str) -> list[Finding]:
    """Parse ``text`` as TOML; a parse failure is a single ERROR Finding.

    An empty document is valid (``tomllib`` yields ``{}``). This closes the
    F1 class where a serialized artifact shipped a singleton block after the
    closing ``\"\"\"`` and a runtime parser rejected it while ``sync.py``
    exited ``0``.
    """
    try:
        _toml_loads(text)
    except TomlUnsupported:
        # Subset fallback (Py < 3.11, no tomli) cannot tell "outside the
        # subset" (e.g. the multi-line strings agent_toml always writes) from
        # broken TOML: cannot validate -> no finding (#1154).
        return []
    except _TomlDecodeError as exc:
        return [_finding(path, f"invalid TOML: {exc}", "Re-serialize so the document parses.")]
    return []


def validate_frontmatter(
    text: str,
    *,
    allowed_fields: set[str] | None,
    required_fields: set[str],
    reject_fields: set[str],
    path: str,
    model_pattern: str | None = None,
) -> list[Finding]:
    """Validate a Markdown document's YAML frontmatter against field contracts.

    * ``required_fields`` — every listed key MUST be present.
    * ``allowed_fields`` — when not ``None``, every emitted key MUST be listed.
      ``None`` disables the allow-list (the conservative, no-false-positive
      default; spec §2.1).
    * ``reject_fields`` — every listed key MUST be absent.
    * ``model_pattern`` — when not ``None``, an emitted string ``model`` MUST
      fully match it (the resolved ``provider/model[#variant]`` contract, spec
      §3.1). ``None`` disables the check, so surfaces without a declared
      pattern behave exactly as before.

    A missing block or malformed YAML yields exactly one ERROR Finding and no
    field-level findings (avoids double-reporting an unparseable document).
    """
    findings: list[Finding] = []

    block, _body = split_frontmatter(text)
    if not block:
        return [_finding(path, "missing YAML frontmatter block")]

    if not _YAML_AVAILABLE:  # pragma: no cover - PyYAML is a runtime dependency
        return [_finding(path, "PyYAML unavailable; cannot validate frontmatter")]

    inner = re.sub(r"^---\n?", "", block)
    inner = re.sub(r"\n?---\s*$", "", inner)
    try:
        parsed = yaml_safe_load(inner)
    except _yaml.YAMLError as exc:
        return [_finding(path, f"frontmatter is not valid YAML: {exc}")]

    if not isinstance(parsed, dict):
        return [_finding(path, "frontmatter does not parse to a YAML mapping")]

    # Normalize key types once: YAML keys may parse as int/bool, and the
    # sorted() calls below would raise TypeError on a mixed str/int set.
    keys = {str(key) for key in parsed}

    for field in sorted(required_fields - keys):
        findings.append(_finding(path, f"missing required frontmatter field '{field}'"))

    if allowed_fields is not None:
        for field in sorted(keys - set(allowed_fields)):
            findings.append(
                _finding(
                    path,
                    f"frontmatter field '{field}' is not in allowed-fields",
                    "Remove the field or add it to agent-transform.allowed-fields.",
                )
            )

    for field in sorted(keys & set(reject_fields)):
        findings.append(
            _finding(
                path,
                f"frontmatter field '{field}' is rejected (reject-fields)",
                "Remove the field from the emitted frontmatter.",
            )
        )

    if model_pattern is not None:
        model = parsed.get("model")
        if (
            isinstance(model, str)
            and model
            and not _model_id_matches(model, model_pattern)
        ):
            findings.append(
                _finding(
                    path,
                    f"model '{model}' is not provider/model[#variant]",
                    "Emit the model as 'provider/model' or 'provider/model#variant'.",
                )
            )

    return findings


def validate_artifact(text: str, contract: ArtifactContract, path: str) -> list[Finding]:
    """Validate *text* against a resolved *contract*.

    Dispatch is on the declared mechanism only (:data:`TOML_MECHANISMS`), never
    on a provider name. The caller resolves the contract once via
    :func:`resolve_artifact_contract`; this function is the single validation
    entry point for both the sync-time warning and the consistency check.
    """
    if contract.mechanism in TOML_MECHANISMS:
        return validate_toml(text, path)
    return validate_frontmatter(
        text,
        allowed_fields=contract.allowed_fields,
        required_fields=set(contract.required_fields),
        reject_fields=contract.reject_fields,
        path=path,
        model_pattern=contract.model_pattern,
    )


def _declares_mcp_content(mcp: object) -> bool:
    """Whether a top-level ``mcp`` value actually declares MCP content.

    A project with no configured MCP server legitimately emits **no** ``mcp``
    key at all — the MCP writer returns early when the active-server list is
    empty, while ``opencode.json`` is still emitted for isolation/permissions.
    An absent or empty ``mcp`` object must therefore not be treated as a shape
    violation (issue #849 follow-up: the gate produced a false positive for
    every scenario-generated project without MCP servers).

    A present value that is not an object (or a non-empty object) *does*
    declare content and must satisfy the declared format contract.
    """
    if mcp is None:
        return False
    if isinstance(mcp, dict):
        return bool(mcp)
    return True


def validate_json_document(text: str, fmt: str, path: str) -> list[Finding]:
    """Validate a JSON config document against the key shape implied by ``fmt``.

    Shape is only asserted when the document actually declares MCP content
    (:func:`_declares_mcp_content`); an absent/empty ``mcp`` object is valid
    because it means "no MCP servers configured".

    * ``opencode-json-v2`` — a document that declares MCP content MUST carry the
      nested ``mcp.servers`` object and MUST NOT carry a flat top-level ``mcp``
      server map. (IC-15 Nr. 16 is reversed by
      SPEC-OPENCODE-V2-SUPPORT-2026-10-22: the v2 document carries the depth as
      ``experimental.subagent_depth`` and no top-level ``subagent_depth``.)
      Each ``mcp.servers.<name>`` entry MUST NOT carry the legacy v1 ``enabled``
      flag and MUST use the documented v2 ``timeout``/``oauth``/``disabled``
      shapes (AC-C10, :func:`v2_connection_key_violations`).
    * ``opencode-json`` — a document that declares MCP content MUST carry the
      flat top-level ``mcp`` object (frozen v1 byte shape, AC-21).

    Formats without a declared contract are not guessed (no findings).

    These committed settings documents are JSONC (``//`` comments, trailing
    commas) — the runtime (OpenCode/Mammouth) reads them that way and so does
    the rest of sync (``io.read_json_lenient``/``isolation._read_json_safe``).
    A comment-only template (e.g. ``mammouth.json`` when no writer rewrites it
    into comment-free JSON) is a legitimate empty config, so comments and
    trailing commas are stripped before parsing; only genuinely broken JSON
    still yields a finding.
    """
    cleaned = re.sub(r",\s*([}\]])", r"\1", strip_jsonc_comments(text))
    try:
        doc = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        return [_finding(path, f"invalid JSON: {exc}")]

    if not isinstance(doc, dict):
        return [_finding(path, "JSON document root is not an object")]

    if fmt == "opencode-json-v2":
        return _validate_opencode_v2(doc, path)
    if fmt == "opencode-json":
        return _validate_opencode_v1(doc, path)
    return []


def _quoted(keys: list[str]) -> str:
    return ", ".join(f"'{key}'" for key in keys)


def _is_positive_int(value: object) -> bool:
    """True for a positive integer — booleans are not millisecond budgets."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _timeout_detail(timeout: object) -> str:
    """Why *timeout* is not a valid v2 timeout object (``""`` when it is)."""
    if not isinstance(timeout, dict) or not timeout:
        return (
            "must be an object with integer 'catalog'/'execution' "
            "(optional 'startup')"
        )
    unknown = sorted(set(timeout) - set(V2_TIMEOUT_KEYS))
    if unknown:
        return (
            f"carries unsupported key(s) {_quoted(unknown)} "
            f"(allowed: {', '.join(V2_TIMEOUT_KEYS)})"
        )
    invalid = sorted(k for k, v in timeout.items() if not _is_positive_int(v))
    if invalid:
        noun = "value" if len(invalid) == 1 else "values"
        return f"has invalid {noun} for {_quoted(invalid)} (must be a positive integer)"
    return ""


def _oauth_detail(oauth: object) -> str:
    """Why *oauth* is not a valid v2 oauth object (``""`` when it is)."""
    if not isinstance(oauth, dict) or not oauth:
        return (
            "must be an object with the snake_case keys "
            f"{_quoted(list(V2_OAUTH_KEYS))} ('oauth: false' is not supported)"
        )
    unknown = sorted(set(oauth) - set(V2_OAUTH_KEYS))
    if unknown:
        return (
            f"carries unsupported key(s) {_quoted(unknown)} "
            f"(allowed: {', '.join(V2_OAUTH_KEYS)}; camelCase and the "
            "v2-documented callback/redirect keys are not supported)"
        )
    invalid = sorted(k for k, v in oauth.items() if not isinstance(v, str))
    if invalid:
        noun = "value" if len(invalid) == 1 else "values"
        return f"has non-string {noun} for {_quoted(invalid)}"
    return ""


def _disabled_detail(disabled: object) -> str:
    """Why *disabled* is not a valid v2 flag (``""`` when it is)."""
    if isinstance(disabled, bool):
        return ""
    return "must be a boolean"


def v2_connection_key_violations(connection: object) -> list[tuple[str, str]]:
    """``(key, detail)`` pairs for every invalid opencode v2 connection key.

    Single source of truth for the two validation layers that must agree:

    * the committed-document check (:func:`_validate_opencode_v2`), and
    * the merged-catalog check
      (``consistency.artifact_contracts.check_mcp_connection_keys``).

    Absent keys are valid (not emitted). A present key must match the documented
    shape exactly, so unsupported values (camelCase, ``oauth: false``) surface as
    a finding instead of being silently dropped or half-written.
    """
    if not isinstance(connection, dict):
        return []
    detectors = {
        "timeout": _timeout_detail,
        "oauth": _oauth_detail,
        "disabled": _disabled_detail,
    }
    violations: list[tuple[str, str]] = []
    for key in V2_CONNECTION_KEYS:
        if key not in connection:
            continue
        detail = detectors[key](connection[key])
        if detail:
            violations.append((key, detail))
    return violations


def is_v2_mcp_default(key: str, value: object) -> bool:
    """A documented v2 ``mcp.<key>`` default, not a v1 server that has that name."""
    server_keys = {"type", "command", "url", "enabled"}
    return key == "timeout" and not (isinstance(value, dict) and value.keys() & server_keys)


def _validate_opencode_v2(doc: dict, path: str) -> list[Finding]:
    findings: list[Finding] = []
    if "subagent_depth" in doc:
        findings.append(
            _finding(
                path,
                "opencode-json-v2 carries a top-level 'subagent_depth' "
                "(dead key)",
                "use 'experimental.subagent_depth'",
            )
        )

    mcp = doc.get("mcp")
    if _declares_mcp_content(mcp):
        if not isinstance(mcp, dict):
            findings.append(
                _finding(
                    path,
                    "opencode-json-v2 'mcp' must be an object with nested "
                    "'servers'",
                )
            )
        elif "servers" not in mcp and not all(map(is_v2_mcp_default, mcp, mcp.values())):
            findings.append(
                _finding(
                    path,
                    "opencode-json-v2 'mcp' is a flat v1 server map; expected nested "
                    "'mcp.servers'",
                )
            )
        else:
            servers = mcp.get("servers", {})
            servers_is_dict = isinstance(servers, dict)
            if not servers_is_dict:
                findings.append(
                    _finding(path, "opencode-json-v2 'mcp.servers' must be an object")
                )

            for field in sorted(set(mcp) - {"servers"}):
                if not is_v2_mcp_default(field, mcp[field]):
                    problem = f"carries flat key '{field}' next to 'servers'"
                elif detail := _timeout_detail(mcp[field]):
                    problem = f"key '{field}' is invalid: {detail}"
                else:
                    continue
                findings.append(_finding(path, f"opencode-json-v2 'mcp' {problem}"))

            if servers_is_dict:
                findings += _validate_v2_servers(servers, path)

    return findings


def _validate_v2_servers(servers: dict, path: str) -> list[Finding]:
    """Validate the connection keys of every v2 ``mcp.servers.<name>`` entry.

    AC-C10: the v2 serializer writes neither the v1 ``enabled`` nor (for active
    servers) ``disabled``. Same rules as the merged-catalog check
    (:func:`v2_connection_key_violations`): a hand-edited document fails loudly.
    """
    findings: list[Finding] = []
    for name in sorted(servers):
        entry = servers[name]
        if not isinstance(entry, dict):
            continue
        if "enabled" in entry:
            findings.append(
                _finding(
                    path,
                    f"v2 server uses legacy 'enabled' ('{name}')",
                    "Drop 'enabled'; an active v2 server carries no flag "
                    "(use 'disabled: true' to deactivate it).",
                )
            )
        for key, detail in v2_connection_key_violations(entry):
            findings.append(
                _finding(
                    path,
                    f"v2 server '{name}' {key} is invalid: {detail}",
                    "Emit the documented v2 shape.",
                )
            )
    return findings


def _validate_opencode_v1(doc: dict, path: str) -> list[Finding]:
    mcp = doc.get("mcp")
    if not _declares_mcp_content(mcp):
        return []
    if not isinstance(mcp, dict):
        return [
            _finding(
                path, "opencode-json 'mcp' must be the flat top-level object"
            )
        ]
    return []


_MCP_JSON_FORMATS = frozenset({"opencode-json", "opencode-json-v2"})

_MCP_TOML_FORMATS = frozenset({"codex-toml-mcp"})


def validate_mcp_document(mcp_config: dict | None, root: Path) -> list[Finding]:
    """Validate the committed MCP document declared by *mcp_config* under *root*.

    The one shared resolver for the committed MCP document: the sync-time
    ``--check``/``--validate`` gate (``agent_sync.collect_artifact_findings``)
    and the registry-wide consistency check
    (``consistency.artifact_contracts.check_artifact_contracts``) both call this
    function, so the two paths cannot diverge (issue #849).

    Reads the declared ``committed-file`` and dispatches on the declared
    ``format`` value only (never a provider name):
    :data:`_MCP_JSON_FORMATS` -> :func:`validate_json_document`;
    :data:`_MCP_TOML_FORMATS` -> :func:`validate_toml`.

    Conservative and fail-soft: a missing/empty ``mcp-config``, a missing
    ``committed-file``, an absent or unreadable file, or an undeclared format
    yields no findings. Malformed input never raises.

    Strict containment (security decision 1): the declared ``committed-file``
    must stay inside *root*. An absolute path, a ``..`` segment or a symlink
    escape becomes an ERROR finding and is **never read** — configured data
    must not turn the validation gate into an arbitrary-file reader.
    """
    if not isinstance(mcp_config, dict):
        return []
    committed = mcp_config.get("committed-file")
    fmt = mcp_config.get("format")
    if not committed or not isinstance(fmt, str):
        return []

    declared = str(committed)
    path, error = resolve_contained(root, declared)
    if path is None:
        return [_finding(
            declared,
            f"mcp-config committed-file {declared!r} {error}; refusing to read it",
            "Declare a path relative to the project root (repo-root containment).",
        )]
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    try:
        rel = str(path.relative_to(root)).replace("\\", "/")
    except ValueError:  # pragma: no cover - resolve_contained already confined it
        rel = declared

    if fmt in _MCP_JSON_FORMATS:
        return validate_json_document(text, fmt, rel)
    if fmt in _MCP_TOML_FORMATS:
        return validate_toml(text, rel)
    return []
