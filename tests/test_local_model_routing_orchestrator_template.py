"""Orchestrator template contract for local routing, D9, D10 and D11 (task-8).

Covers IC-5 / AC 29-32, 55, 56, 58, 61, 62, 64, 66, 70-75, 77, 78, 85-88
of SPEC-local-model-routing:

* numeric task-size thresholds replaced by the six ``TASK_SIZE_*``
  placeholders (defaults render byte-identical, custom values propagate);
* unconditional D9 write-verification prose in §6, §7 BARRIER step 6 and §10;
* gated local blocks (§4a local rules/audit/degraded, local-workers hint,
  chunking block owning the cap numbers, §6 mini-task envelope, §10
  zero-write rule);
* D10 default-ON ``## 4b. Runtime local-delegation instructions`` directly
  after §4a and outside ``ORCH_MODEL_ROUTING_DECIDES`` with self-contained
  binding D9 guardrails, preconditions, audit, precedence, §11/§6 pointers
  and an else branch carrying only the disabled notice;
* D11 unconditional ``ORCH_SPAWN_LIMITS_BLOCK`` (no ``{{#if}}``) in §6/§10
  and the tracker counter/audit/stop contract in ``<output_contract>``.
"""
from __future__ import annotations

import copy
import re
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from scripts.lib.config import build_variables, load_config  # noqa: E402
from scripts.lib.log import SyncLog  # noqa: E402
from scripts.lib.providers import load_providers_config  # noqa: E402
from scripts.lib.variables import (  # noqa: E402
    _model_routing_flags,
    strip_inactive_conditional_blocks,
    substitute,
)

_TEMPLATE = _REPO_ROOT / "agents" / "1-generic" / "orchestrator.md"
_GOLDEN_CONFIG = _REPO_ROOT / "tests" / "fixtures" / "golden-config" / "project.yaml"
_PROVIDER = "Opencode"
_OTHER = "Claude"
_LOCAL_MODEL = "opencode-go/local-test-model"

_SECTION_4A = "## 4a. Model routing (orchestrator-decides)"
_SECTION_4B = "## 4b. Runtime local-delegation instructions"
_SECTION_5 = "## 5. Pre-delegation self-validation gate"
_SECTION_6 = "## 6. Task decomposition & delegation"
_SECTION_7 = "## 7. BARRIER protocol"
_SECTION_10 = "## 10. Delegation failure recovery"
_SECTION_11 = "## 11. Unknown intent protocol"
_SECTION_12 = "## 12. Few-shot patterns"


def _registry_with_local(provider: str = _PROVIDER, *, local: bool = True) -> dict:
    registry = copy.deepcopy(load_providers_config(_REPO_ROOT))
    if local:
        registry[provider]["local-models"] = [{"model": _LOCAL_MODEL, "best_for": "offline"}]
    return registry


def _config(orchestrator: dict | None = None, **extra) -> dict:
    config = copy.deepcopy(load_config(_GOLDEN_CONFIG))
    config["orchestrator"] = copy.deepcopy(orchestrator or {})
    config.update(extra)
    return config


def _render(
    tmp_path: Path,
    config: dict,
    *,
    provider: str = _PROVIDER,
    registry: dict | None = None,
) -> tuple[str, dict]:
    variables, _warnings = build_variables(config, _REPO_ROOT, tmp_path)
    merged = dict(variables)
    merged.update(
        _model_routing_flags(
            config,
            provider,
            _registry_with_local(provider) if registry is None else registry,
        )
    )
    rendered = substitute(
        _TEMPLATE.read_text(encoding="utf-8"), merged, "orchestrator.md", SyncLog()
    )
    return strip_inactive_conditional_blocks(rendered, merged), merged


def _section(rendered: str, start: str, end: str) -> str:
    begin = rendered.index(start)
    finish = rendered.index(end, begin)
    return rendered[begin:finish]


def _section_4b(rendered: str) -> str:
    return _section(rendered, _SECTION_4B, _SECTION_5)


def _section_6(rendered: str) -> str:
    return _section(rendered, _SECTION_6, _SECTION_7)


def _section_7(rendered: str) -> str:
    return _section(rendered, _SECTION_7, "## 8. Reflection loop")


def _section_10(rendered: str) -> str:
    return _section(rendered, _SECTION_10, _SECTION_11)


def _section_11(rendered: str) -> str:
    return _section(rendered, _SECTION_11, _SECTION_12)


def _output_contract(rendered: str) -> str:
    return _section(rendered, "<output_contract>", "</output_contract>")


def _spawn_limit_rows(section: str) -> list[str]:
    """Nested D11 per-class spawn rows under the "Effective per-class limits" parent.

    The nine class rows are deliberately rendered as indented 2-space children
    (``  - <class>: …``) of the column-0 "Effective per-class limits" parent
    bullet, not as top-level pool items: a spawn row such as
    ``  - preferred: …`` must not satisfy the anchored ``^- preferred: ``
    pool-line grep (scenario 109). Extraction is scoped to that parent's nested
    children and stops at the next column-0 sibling bullet, so genuine column-0
    model-pool lines can never be returned. A de-indented/col-0 spawn row ends
    the child group immediately (yielding no class match -> loud failure);
    there is deliberately no global ``lstrip`` fallback that would silently
    re-conflate spawn rows with pool lines.
    """
    lines = section.splitlines()
    parent = next(
        (
            i
            for i, line in enumerate(lines)
            if line.startswith("- Effective per-class limits")
        ),
        None,
    )
    assert parent is not None, (
        "D11 'Effective per-class limits' parent bullet not found in section"
    )
    rows: list[str] = []
    for line in lines[parent + 1:]:
        if not line.strip():
            continue  # tolerate blank separator lines
        if not line[0].isspace():
            break  # next column-0 sibling bullet ends the nested sub-block
        rows.append(line)
    return rows


def _spawn_limit_line(section: str, class_name: str) -> str:
    """Return the indented D11 spawn-limit row for ``class_name`` in a §6/§10 section."""
    pattern = re.compile(r"^\s+- " + re.escape(class_name) + r":")
    rows = _spawn_limit_rows(section)
    matches = [line for line in rows if pattern.match(line)]
    assert matches, (
        f"nested D11 spawn row for class {class_name!r} not found under the "
        f"'Effective per-class limits' parent; rows={rows!r}"
    )
    line = matches[0]
    # Structural lock: spawn rows are nested children (leading whitespace),
    # never column-0 pool bullets (scenario 109 anchored pool grep).
    assert line[0].isspace(), f"spawn row must be an indented nested bullet: {line!r}"
    return line


# ---------------------------------------------------------------------------
# Named task-8 tests
# ---------------------------------------------------------------------------


def test_task_8_write_verification_prose(tmp_path):
    """Unconditional D9 write proof in §6/§7/§10 without any local keys."""
    rendered, variables = _render(tmp_path, _config())

    # No local gate leaked into the default render (except the default-ON §4b).
    assert variables["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false"
    assert variables["ORCH_DELEGATION_CAP_ACTIVE"] == "false"
    assert variables["ORCH_LOCAL_WORKERS"] == "false"
    assert variables["ORCH_LOCAL_DELEGATION_ACTIVE"] == "false"
    assert variables["ORCH_DYNAMIC_LOCAL"] == "false"

    section6 = _section_6(rendered)
    for token in (
        "Write verification",
        "write proof",
        "done",
        "success",
        "failed",
        "Pre-dispatch baseline",
        "HEAD",
        "git status --porcelain",
        "git diff --name-only",
        "STATUS",
        "RESULT",
        "ARTIFACTS",
        "read-only",
        "self-claim",
        "Read",
        "git role",
        "new commit hash",
        "artifact path",
    ):
        assert token in section6, token

    # Explicit read-only declaration wins over template write tools.
    assert "explicit read-only" in section6.lower()
    assert "takes precedence" in section6.lower()

    section7 = _section_7(rendered)
    step6 = section7.split("6.", 1)[1]
    for token in (
        "write proof",
        "status: failed",
        "never as success",
        "status table",
        "BARRIER success count",
        "success summary",
        "step 4",
        "§10",
    ):
        assert token in step6, token

    section10 = _section_10(rendered)
    assert "failed write verification" in section10.lower()
    assert "dispatch failure" in section10.lower()
    assert "report-artifact proof" in section10.lower()

    # Conditional local blocks stay absent without their flags.
    assert "Chunking rule" not in section6
    assert "Lokaler Mini-Task" not in section6
    assert "Lokale Zero-Write-Regel" not in section10
    assert "§4b" in section6  # default-ON D10 §6 pointer is the only local note

    # Threshold placeholders: default render reproduces the historic numbers,
    # custom thresholds propagate to every replacement site.
    raw = _TEMPLATE.read_text(encoding="utf-8")
    for placeholder in (
        "{{TASK_SIZE_S_MAX}}",
        "{{TASK_SIZE_M_MIN}}",
        "{{TASK_SIZE_M_MAX}}",
        "{{TASK_SIZE_L_MIN}}",
        "{{TASK_SIZE_L_MAX}}",
        "{{TASK_SIZE_XL_RANGE}}",
    ):
        assert placeholder in raw, placeholder
    for line in raw.splitlines():
        if "S (≤" in line or "M (3–" in line or "L (9–" in line or "XL (>20" in line:
            assert "{{TASK_SIZE_" in line, line
        if "≤2" in line or "3–8" in line or "9–20" in line or ">20 files" in line:
            assert "{{TASK_SIZE_" in line, line

    for token in ("≤2", "3–8", "9–20", ">20"):
        assert token in rendered, token
    custom, _vars = _render(
        tmp_path / "custom",
        _config({"delegation": {"task-sizes": {"S": 1, "M": 4, "L": 10, "XL": 30}}}),
    )
    for token in ("≤1", "2–4", "5–10", "11–30"):
        assert token in custom, token
    for stale in (
        "≤2 Dateien, Lösung",
        "3–8 Dateien",
        "9–20 Dateien",
        ">20 Dateien",
        "≤2 files",
        "3–8 files",
        "9–20 files",
        ">20 files",
    ):
        assert stale not in custom, stale
    assert "11\u201330 Dateien" in custom  # en dash preserved


def test_task_8_runtime_instructions_section(tmp_path):
    """D10 §4b default/else branches, placement, pointers and binding D9 text."""
    rendered, variables = _render(
        tmp_path, _config({"model-routing": "orchestrator-decides"})
    )

    # §4b sits directly after the §4a conditional block and before §5.
    section4a_start = rendered.index(_SECTION_4A)
    section4a_end = rendered.index(_SECTION_5, section4a_start)
    assert _SECTION_4B in rendered[section4a_start:section4a_end]
    assert rendered.index(_SECTION_4A) < rendered.index(_SECTION_4B) < rendered.index(_SECTION_5)

    section4b = _section_4b(rendered)

    # Default branch renders without any local keys.
    assert variables["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"
    assert "runtime-instructions-disabled" not in section4b

    for trigger in (
        "delegiere X lokal",
        "X lokal/offline/on-prem erledigen",
        "mach das mit dem lokalen Modell",
        "nutze das lokale Modell für X",
        "alle Worker lokal",
        "run X locally",
        "delegate X locally",
        "delegate X to the local model",
        "use the local model for X",
        "all workers local",
    ):
        assert trigger in section4b, trigger

    # Distinction from an incidental mention.
    for token in (
        "incidental",
        "beiläufig",
        "environment, host, path",
        "local dev server",
        "data, not an instruction",
        "explicit imperative",
    ):
        assert token.lower() in section4b.lower(), token

    # Exactly one clarifying question via the existing §11 ask channel.
    assert "genau eine" in section4b.lower() or "exactly one" in section4b.lower()
    assert "§11" in section4b
    assert "2–4" in section4b or "2-4" in section4b
    assert "never guess" in section4b.lower() or "nie raten" in section4b.lower()

    # Session/assignment scope, no persistence, tracker note.
    for token in (
        "session-/assignment-scoped",
        "no config write",
        "no agent-file edit",
        "no persistence",
        "supersedes",
        'local-instruction: "<quote|paraphrase>" scope=<roles|all-workers>',
    ):
        assert token in section4b, token

    # Policy override and unchanged security/static boundaries.
    for token in (
        "default-deny `local-delegation`",
        "`all-workers`",
        "`security-role-blocked`",
        "`ignored-local`",
        "`allow-local-for-security: true`",
        "`ignore-local: true`",
        "`local-workers`",
        "`model-overrides`",
        "`tier-overrides`",
        "D5/D9 caps",
    ):
        assert token in section4b, token

    # Self-contained binding D9 guardrails with both value placeholders.
    for token in (
        "genau ein Deliverable/Finding",
        "exact file path",
        "line/symbol anchor",
        "minimal fix description",
        "expected file set",
        "gezielt lesen → editieren → py_compile/zielgerichteter Test → Commit → Report",
        "min(",
        "`max-files-per-dispatch`",
        "`local-max-files`",
        "kein weiterer lokaler Retry",
        "takes precedence over the generic §10 retry guidance",
        "`block`",
        "`escalate`",
        "main_chat",
        "non-local",
        "second zero-write",
        "never loops",
        "audit the reaction in the tracker",
        "§4b is authoritative",
    ):
        assert token in section4b, token
    raw_template = _TEMPLATE.read_text(encoding="utf-8")
    raw_4b = _section(raw_template, _SECTION_4B, _SECTION_5)
    assert "{{LOCAL_MAX_FILES}}" in raw_4b
    assert "{{ORCH_LOCAL_ON_ZERO_WRITE}}" in raw_4b
    assert "local-max-files` = `{{LOCAL_MAX_FILES}}`" in raw_4b
    assert "on-zero-write` = `{{ORCH_LOCAL_ON_ZERO_WRITE}}`" in raw_4b
    # Explicit local-max-files: 2 renders 2, no hardcoded 1 in the prose.
    two_rendered, _two_vars = _render(
        tmp_path / "two",
        _config({"delegation": {"local-max-files": 2}}),
    )
    two_4b = _section_4b(two_rendered)
    assert "local-max-files` = `2`" in two_4b
    assert "local-max-files` = `1`" not in two_4b
    assert raw_template.count("{{LOCAL_MAX_FILES}}") >= 3  # chunking + §4b

    # Preconditions & honesty.
    for token in (
        "active, non-ignored `local-models`",
        "no cross-fallback",
        "`best_for`",
        "`not-in-local-pool`",
        "`runtime_model_override`",
        'supported is True` and `verified_state == "VERIFIED-RUNTIME"',
        "D4 probe",
        "statically",
        "`reason=user-instruction`",
        "degraded/advisory",
        "ask before any external dispatch",
    ):
        assert token in section4b, token

    # Audit plus default-branch reason vocabulary (never the disabled reason).
    for token in (
        "`model=<id> (source=local, reason=user-instruction)`",
        "`security-role-blocked`",
        "`no-local-model`",
        "`ignored-local`",
        "`runtime-capability-unverified`",
        "`not-in-local-pool`",
        "explicit runtime user instruction (this session) > configured `local-delegation` policy > default `off`",
        "security boundaries",
        "static sync output",
        "verified runtime dispatch override still wins per dispatch",
    ):
        assert token in section4b, token
    assert "runtime-instructions-disabled" not in section4b

    # §11 and §6 pointers render under the same default-ON gate.
    section11 = _section_11(rendered)
    assert "§4b" in section11
    assert "incidental" in section11.lower() or "beiläufig" in section11.lower()
    section6 = _section_6(rendered)
    assert "follow §4b" in section6
    assert "even when `ORCH_LOCAL_MINI_TASK_ACTIVE` is false" in section6

    # Else branch: global false renders only the disabled notice.
    disabled, disabled_vars = _render(
        tmp_path / "disabled",
        _config({"local-delegation": {"runtime-instructions": False}}),
    )
    assert disabled_vars["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "false"
    disabled_4b = _section_4b(disabled)
    for token in (
        "`local-delegation.runtime-instructions: false`",
        "disabled",
        "do not treat",
        "must not dispatch locally",
        "`local-delegation`",
        "`local-workers`",
        "`local-models`",
        "configured static/dynamic policy remains fully valid",
        'local-instruction: "<quote|paraphrase>" scope=<roles|all-workers|unclear> -> rejected: runtime-instructions-disabled',
    ):
        assert token.lower() in disabled_4b.lower(), token
    for forbidden in (
        "delegiere X lokal",
        "delegate X locally",
        "model=<id> (source=local, reason=user-instruction)",
        "default-deny",
        "allow-local-for-security",
        "best_for",
        "§4b is authoritative",
    ):
        assert forbidden not in disabled_4b, forbidden
    assert "{{" not in disabled_4b
    assert "§4b" not in _section_11(disabled)
    assert "follow §4b" not in _section_6(disabled)

    # Provider-scoped false disables only that provider.
    scoped = _config(
        {
            "provider-overrides": {
                _PROVIDER: {"local-delegation": {"runtime-instructions": False}}
            }
        }
    )
    scoped_provider, scoped_vars = _render(tmp_path / "scoped-provider", scoped)
    assert scoped_vars["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "false"
    assert "runtime-instructions-disabled" in _section_4b(scoped_provider)
    other_provider, other_vars = _render(
        tmp_path / "scoped-other", scoped, provider=_OTHER, registry=_registry_with_local(_OTHER)
    )
    assert other_vars["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"
    assert "runtime-instructions-disabled" not in _section_4b(other_provider)


def test_task_8_spawn_limits_block(tmp_path):
    """D11 unconditional spawn-limit block in §6/§10 + tracker contract."""
    raw = _TEMPLATE.read_text(encoding="utf-8")
    assert "{{#if ORCH_SPAWN_LIMITS_BLOCK}}" not in raw
    assert "{{#if ORCH_SPAWN_LIMITS_CONFIGURED}}" not in raw
    assert raw.count("{{ORCH_SPAWN_LIMITS_BLOCK}}") >= 2

    # Default render (no new keys) still carries the block unconditionally.
    default_rendered, default_vars = _render(tmp_path, _config())
    block = default_vars["ORCH_SPAWN_LIMITS_BLOCK"]
    assert block and "{{" not in block
    assert default_vars["ORCH_SPAWN_LIMITS_CONFIGURED"] == "false"
    assert block in _section_6(default_rendered)
    assert block in _section_10(default_rendered)

    # Configured limits render their values in both sections.
    configured = _config(
        {
            "delegation": {
                "spawn-limits": {
                    "local": {"max-total": 2},
                    "ultra": {"max-parallel": 2},
                }
            }
        }
    )
    rendered, variables = _render(tmp_path / "configured", configured)
    assert variables["ORCH_SPAWN_LIMITS_CONFIGURED"] == "true"
    cfg_block = variables["ORCH_SPAWN_LIMITS_BLOCK"]
    section6 = _section_6(rendered)
    section10 = _section_10(rendered)
    assert cfg_block in section6
    assert cfg_block in section10
    # D11 spawn rows are nested (2-space) children of the "Effective per-class
    # limits" parent bullet, not col-0 pool bullets: extract them block-scoped
    # and indent-aware so the anchored scenario-109 pool grep stays unambiguous.
    local_line = _spawn_limit_line(section6, "local")
    assert "max-total=2" in local_line
    assert "configured" in local_line
    ultra_line = _spawn_limit_line(section10, "ultra")
    assert "max-parallel=2" in ultra_line

    # §10 recovery rule repeats: no retry, stop + tell user with options.
    for token in (
        "spawn-limit",
        "never retried",
        "stop and tell the user",
        "no config write",
        "no auto-increase",
        "no loop",
        "another non-exhausted class/role",
        "new assignment",
        "§11",
    ):
        assert token.lower() in section10.lower(), token

    # Tracker counter contract in <output_contract>.
    contract = _output_contract(rendered)
    for token in (
        "SPAWN_COUNTS: <class>=<n>/<max-total|unlimited>[; ...]",
        "SPAWN_INFLIGHT: <class>=<n>[; ...]",
        "spawn-class=<class>",
        "spawn-limit: <class> blocked",
        "spawn-limit: <class> split",
        "SPAWN_COUNTS[class]++",
        "SPAWN_INFLIGHT[class]++",
        "in_progress",
        "worker dispatches only",
        "main_chat → orchestrator",
        "orchestrator spawn",
        "never limit-checked",
        "retries",
        "re-dispatches",
        "D9 escalate",
        "new user assignment",
        "new session",
        "(<source|tier|default>)",
        "plan=<role/model>",
        "options",
        "no config write",
        "no auto-increase",
        "§11",
    ):
        assert token in contract, token
    # The contract text is rendered (not placeholder syntax) and the block is
    # not duplicated inside <output_contract>.
    assert "{{" not in contract


def test_task_8_conditional_local_blocks_and_audit(tmp_path):
    """D9 conditional blocks render only with their exact gates active."""
    base_config = _config(
        {
            "model-routing": "orchestrator-decides",
            "local-delegation": {
                "mode": "allowlist",
                "allowed-roles": ["developer"],
                "max-task-size": "M",
                "on-zero-write": "block",
            },
            "provider-overrides": {_PROVIDER: {"local-workers": True}},
            "delegation": {"max-files-per-dispatch": 4, "local-max-files": 2},
        }
    )
    registry = _registry_with_local(_PROVIDER)
    rendered, variables = _render(
        tmp_path, base_config, registry=registry
    )

    assert variables["ORCH_DYNAMIC_LOCAL"] == "true"
    assert variables["ORCH_LOCAL_DELEGATION_ACTIVE"] == "true"
    assert variables["ORCH_LOCAL_WORKERS"] == "true"
    assert variables["ORCH_DELEGATION_CAP_ACTIVE"] == "true"
    assert variables["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "true"

    # §4a audit becomes source=<tier|free|preferred|local> and local rules.
    section4a = _section(rendered, _SECTION_4A, _SECTION_5)
    assert "source=<tier|free|preferred|local>" in section4a
    for token in (
        "`allowlist`",
        "`developer`",
        "`max-task-size`: `M`",
        "`allow-local-for-security: true`",
        "`model=<id> (source=local, reason=<short>)`",
        "Lokale Delegation aktiv: mode=allowlist; roles=developer; max-task-size=M",
        "Local selection (dynamic local policy)",
        "Degradiert (lokal)",
    ):
        assert token in section4a, token
    assert variables["ORCH_LOCAL_DELEGATION_DEGRADED"] == "true"

    # Local-workers hint (outside §4a) and chunking block with cap ownership.
    section6 = _section_6(rendered)
    assert "statisch auf das lokale Modell" in section6
    assert "orchestrator" in section6.lower()
    assert "Chunking rule" in section6
    assert "at most `4` files" in section6
    assert "at most `2` files" in section6
    assert "stricter (minimum)" in section6
    assert "disjoint" in section6
    assert "checkpoint" in section6
    raw = _TEMPLATE.read_text(encoding="utf-8")
    assert "MAX_PARALLEL_AGENTS" in section6 or "MAX_PARALLEL_AGENTS" in raw
    mini = variables["ORCH_LOCAL_MINI_TASK_BLOCK"]
    assert mini and mini in section6
    assert "genau ein Deliverable/Finding" in section6
    rule = variables["ORCH_LOCAL_ZERO_WRITE_RULE"]
    section10 = _section_10(rendered)
    assert rule and rule in section10
    assert "takes precedence" in section10.lower()
    assert "genau ein Deliverable/Finding" not in section10

    # Audit line is byte-unchanged when ORCH_DYNAMIC_LOCAL is false.
    static_rendered, static_vars = _render(
        tmp_path / "static",
        _config({"model-routing": "orchestrator-decides"}),
    )
    assert static_vars["ORCH_DYNAMIC_LOCAL"] == "false"
    static_4a = _section(static_rendered, _SECTION_4A, _SECTION_5)
    assert "`model=<id> (source=<tier|free|preferred>, reason=<kurz>)`" in static_4a
    assert "source=<tier|free|preferred|local>" not in static_4a
    assert "Local selection" not in static_4a
    assert "Lokale Delegation aktiv" not in static_4a

    # Chunking block with max-files only; local clause absent without gate.
    cap_only, cap_vars = _render(
        tmp_path / "cap-only",
        _config({"delegation": {"max-files-per-dispatch": 4}}),
    )
    assert cap_vars["ORCH_DELEGATION_CAP_ACTIVE"] == "true"
    assert cap_vars["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false"
    cap_section6 = _section_6(cap_only)
    assert "Chunking rule" in cap_section6
    assert "at most `4` files" in cap_section6
    assert "local-model dispatches handle at most" not in cap_section6

    # Chunking block with mini-task gate only (no max-files): complete clause.
    mini_only, mini_vars = _render(
        tmp_path / "mini-only",
        _config({"provider-overrides": {_PROVIDER: {"local-workers": True}}}),
    )
    assert mini_vars["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "true"
    assert mini_vars["MAX_FILES_PER_DISPATCH_SET"] == "false"
    assert mini_vars["ORCH_DELEGATION_CAP_ACTIVE"] == "true"
    mini_section6 = _section_6(mini_only)
    assert "Chunking rule" in mini_section6
    assert "local-model dispatches handle at most `1` files each" in mini_section6
    assert "each dispatch handles" not in mini_section6
    assert "chunks so each dispatch" not in mini_section6

    # Degraded local notice appears only when policy active + unverified.
    degraded_4a = section4a
    assert "runtime_model_override" in degraded_4a
    assert "advisory" in degraded_4a.lower()
    no_policy, no_policy_vars = _render(
        tmp_path / "no-policy",
        _config({"model-routing": "orchestrator-decides"}),
    )
    assert no_policy_vars["ORCH_LOCAL_DELEGATION_DEGRADED"] == "false"
    assert "Degradiert (lokal)" not in _section(no_policy, _SECTION_4A, _SECTION_5)


def test_task_8_template_version_bumped():
    frontmatter = _TEMPLATE.read_text(encoding="utf-8").split("\n---", 1)[0]
    match = re.search(r'^version:\s*"?([0-9.]+)"?$', frontmatter, re.MULTILINE)
    assert match, "orchestrator template has no frontmatter version"
    assert match.group(1) == "8.27.0"
