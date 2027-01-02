"""Issue #1344: OpenCode orchestrator dispatch vocabulary.

The generated OpenCode orchestrator must dispatch through
``subagent(agent="<named role>")`` — the only built-in subagent primitive on
that surface.  ``task(...)`` / ``route_intent`` are not OpenCode built-ins, and
a named role that cannot be resolved must fail closed to ``main_chat`` instead
of silently downgrading to ``general``.

Regression contract (data-driven, provider-agnostic):

* the wrong vocabulary lives in ``config/delegation-syntax.yaml`` and
  ``config/provider-capabilities.yaml`` — this test fails when it is reintroduced;
* every generic-template text change is gated by a PAL key that is truthy only
  for Opencode, so all other providers keep their 41dd69ac bytes — with the one
  intentional exception of #1255 (see ``_neutralize_extension_hook_lines``),
  the #1400 delivery-contract pointer (see
  ``_neutralize_delivery_contract_pointer``), the #1113 ask-user guide (see
  ``_neutralize_ask_user_surface``), the #1549 dispatch-verification paragraph
  (see ``_neutralize_dispatch_verification``), the #960 §4 model-range
  paragraph (see ``_neutralize_model_range_paragraph``), the
  delegation-first §1a/Research Brief wave (see
  ``_neutralize_delegation_first``), the #1004 §7a resume subsection
  (see ``_neutralize_resume_section``), the #1674 refused-commit fallback
  wave (see ``_neutralize_refusal_fallback_wave``), the #1888 §2
  pipeline-signal rows (see ``_neutralize_pipeline_signals_1d``) and the
  stage-6a selection pointer/stage marks (see ``_neutralize_selections_6a``);
* no generated provider output is written — rendering happens in ``tmp_path``.

Run: python3 -m pytest tests/test_opencode_dispatch_form_1344.py -q
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from tests.conftest import ALL_PROVIDERS  # noqa: E402

BASELINE = "41dd69ac"
# Every registered provider except the one owning the PAL gate. Derived from the
# central registry (issue #1240) instead of an eight-name copy, so a new
# provider joins these gate assertions automatically.
_NON_OPENCODE_PROVIDERS = tuple(p for p in ALL_PROVIDERS if p != "Opencode")

SYNTAX_FILE = REPO_ROOT / "config" / "delegation-syntax.yaml"
CAPS_FILE = REPO_ROOT / "config" / "provider-capabilities.yaml"


def _syntax() -> dict:
    return yaml.safe_load(SYNTAX_FILE.read_text(encoding="utf-8"))["delegation_syntax"]


def _caps() -> dict:
    return yaml.safe_load(CAPS_FILE.read_text(encoding="utf-8"))["capabilities"]


def _render_orchestrator(
    provider: str, project_root: Path, agent_meta_root: Path = REPO_ROOT
) -> str:
    """Render the orchestrator through the real per-role sync pipeline (tmp only)."""
    from scripts.lib.agent_sync import (
        _apply_content_pipeline,
        _build_provider_vars,
        _compose_role_content,
        _finalize_agent_content,
        _resolve_sync_targets,
    )
    from scripts.lib.config import build_variables, load_config
    from scripts.lib.log import SyncLog
    from scripts.lib.providers import load_providers_config

    project_root.mkdir(parents=True, exist_ok=True)
    config = load_config(REPO_ROOT / "tests" / "fixtures" / "golden-config" / "project.yaml")
    template = (agent_meta_root / "agents" / "1-generic" / "orchestrator.md").read_text(
        encoding="utf-8"
    )
    variables, _warnings = build_variables(config, agent_meta_root, project_root)
    provider_config = load_providers_config(agent_meta_root, config)
    log = SyncLog()
    pc, _role_map, overrides, target_dir = _resolve_sync_targets(
        provider, provider_config, agent_meta_root, project_root, config, True, log
    )
    assert pc is not None, f"{provider} provider config missing"

    source_path = overrides["orchestrator"]
    target_path = target_dir / "orchestrator.md"
    project_name = config.get("project", {}).get("name", "unknown")
    content, can_spawn, rel_source, source_version, description = _compose_role_content(
        source_path, provider, project_name, agent_meta_root, project_root,
        target_path, log, pc=pc,
    )
    details_dir = f".{provider.lower()}/pipeline-details"
    variables.setdefault("PIPELINE_DETAILS_DIR", details_dir)
    merged = _build_provider_vars(
        pc, provider, variables, agent_meta_root, config=config, active_set=frozenset()
    )
    merged.setdefault("PIPELINE_DETAILS_DIR", details_dir)
    content = _apply_content_pipeline(
        content, config, provider, merged, rel_source, None, agent_meta_root, log
    )
    return _finalize_agent_content(
        content, "orchestrator", "orchestrator.md", source_path, provider,
        provider_config, source_version, description, can_spawn, config,
        agent_meta_root, project_root, target_path, variables, False, log,
    )


@pytest.fixture(scope="module")
def opencode_rendered(tmp_path_factory: pytest.TempPathFactory) -> str:
    root = tmp_path_factory.mktemp("dispatch-1344")
    return _render_orchestrator("Opencode", root / "opencode")


def _dispatch_section(rendered: str) -> str:
    """§6 dispatch mechanics/delegation table — the dispatch examples."""
    start = rendered.index("## 6. Task decomposition & delegation")
    end = rendered.index("## 7. BARRIER protocol")
    return rendered[start:end]


# --------------------------------------------------------------------------
# AC-1 / AC-2: OpenCode dispatch form
# --------------------------------------------------------------------------


def test_opencode_dispatch_section_uses_subagent_only(opencode_rendered: str):
    section = _dispatch_section(opencode_rendered)
    assert "subagent(agent=" in section, section[:800]
    assert "task(" not in section, "stale task() dispatch in §6"
    assert "route_intent" not in section, "stale route_intent dispatch in §6"


def test_opencode_rendered_has_no_task_call_anywhere(opencode_rendered: str):
    """The persona HARD-REJECT example must not use the stale primitive (spec :19)."""
    assert "task(subagent_type=" not in opencode_rendered
    assert "route_intent(" not in opencode_rendered


def test_opencode_pipeline_notation_is_subagent_backed():
    notation = _syntax()["Opencode"]["pipeline_notation"]
    assert notation["task_fmt"] == 'subagent(agent="{agent}", prompt="{task}")'
    for key in ("loop_item", "parallel_item", "fanout_item", "sequential_item"):
        assert "subagent(agent=" in notation[key], key
    block = _syntax()["Opencode"]
    for key in ("delegate", "fanout", "parallel_group", "parallel_pattern"):
        assert "subagent(agent=" in block[key], key
        assert "task(" not in block[key], key


# --------------------------------------------------------------------------
# AC-3: fail-closed named-role resolution
# --------------------------------------------------------------------------


def test_opencode_fail_closed_escalation_present(opencode_rendered: str):
    section = opencode_rendered[
        opencode_rendered.index("## 11. Unknown intent protocol"):
        opencode_rendered.index("## 12. Few-shot patterns")
    ]
    assert "main_chat" in section
    assert "general" in section  # named explicitly as the forbidden downgrade
    assert "nie still" in section.lower() or "never silent" in section.lower()


def test_fail_closed_key_is_opencode_only():
    code = _syntax()["Opencode"]
    assert code.get("fail_closed_dispatch") == "true"
    assert "main_chat" in code["fallback"]
    caps = _caps()["Opencode"]
    assert caps.get("missing_role_fallback") == "main_chat"
    assert caps["native_agent_tools"] == ["subagent"]
    for provider, block in _syntax().items():
        if provider != "Opencode":
            assert "fail_closed_dispatch" not in block, provider
            assert "main_chat" not in str(block.get("fallback", "")), provider


# --------------------------------------------------------------------------
# AC-4: drift guard re-importing the wrong vocabulary fails
# --------------------------------------------------------------------------


@pytest.mark.parametrize("key", ["task_fmt", "loop_item", "parallel_item", "fanout_item", "sequential_item"])
def test_no_task_fmt_regression(key: str):
    assert "task(" not in _syntax()["Opencode"]["pipeline_notation"][key]


def test_capability_no_longer_declares_task_tool():
    caps = _caps()["Opencode"]
    assert "task" not in caps["native_agent_tools"]
    assert "task()" not in caps["description"]


# --------------------------------------------------------------------------
# AC-6: every other provider stays byte-identical to the baseline
# --------------------------------------------------------------------------


def _migrate_baseline_routing(root: Path) -> None:
    """Move 41dd69ac routing data into the current manifest layout.

    The baseline tree predates ``config/routing/manifest.yaml``; the current
    pipeline validates the framework routing and treats a missing manifest as
    an error (SPEC-intent-routing-manifest, IC-3). Moving the legacy fields
    mechanically keeps the baseline routing data intact for the byte
    comparison without weakening the validation.
    """
    manifest_path = root / "config" / "routing" / "manifest.yaml"
    if manifest_path.exists():
        return
    roles_path = root / "config" / "role-defaults.yaml"
    role_defaults = yaml.safe_load(roles_path.read_text(encoding="utf-8"))
    intents_path = root / "config" / "routing" / "intents.yaml"
    old_intents = yaml.safe_load(intents_path.read_text(encoding="utf-8"))["intents"]
    manifest = {
        "schema": 1,
        "intents": {
            name: str(info.get("zweck", name)) if isinstance(info, dict) else str(info)
            for name, info in old_intents.items()
        },
        "roles": {},
    }
    for role, info in (role_defaults.get("roles") or {}).items():
        if not isinstance(info, dict):
            continue
        entry: dict = {}
        routing = info.get("routing")
        if isinstance(routing, dict) and "intents" in routing:
            entry["intents"] = routing.pop("intents")
        patterns = info.pop("routing_patterns", None)
        if isinstance(patterns, dict):
            if patterns.get("keywords"):
                entry["triggers"] = list(patterns["keywords"])
            if patterns.get("examples"):
                entry["examples"] = list(patterns["examples"])
        if entry:
            manifest["roles"][role] = entry
    roles_path.write_text(yaml.safe_dump(role_defaults, sort_keys=False), encoding="utf-8")
    manifest_path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    intents_path.unlink()


@pytest.fixture(scope="module")
def baseline_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Full 41dd69ac tree in tmp via `git archive` (no checkout, no repo writes)."""
    import io
    import tarfile

    root = tmp_path_factory.mktemp("baseline-1344")
    archive = subprocess.run(
        ["git", "archive", BASELINE], cwd=REPO_ROOT,
        capture_output=True, check=True,
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
        tar.extractall(root)
    _migrate_baseline_routing(root)
    return root


#: Release-volatile metadata keys. The whole prefix (optional ``# `` comment
#: marker used by TOML-style renders, key name and ``generated-from`` source
#: path) is kept, so only the trailing version value is neutralized; a drifted
#: key, marker or path still fails the byte comparison.
_VERSION_META_LINE = re.compile(
    r"^(?P<prefix># )?(?P<key>version: |generated-from: [\w./-]+@)(?P<value>\S+)$",
    re.MULTILINE,
)
_NEUTRAL_VERSION = "<RELEASE_VERSION>"


#: Resolved model IDs are framework config data (model-tiers/presets), not
#: part of the dispatch-form contract: a model-default refresh (2026-12-23,
#: Claude 5.6 / Codex gpt-6) must not fail the byte comparison. Only the value
#: of a whole-line ``model: <id>`` / ``model = "<id>"`` is neutralized.
_MODEL_VALUE_LINE = re.compile(
    r'^(?P<key>model: |model = ")(?P<value>[^"\s]+)(?P<tail>"?)$', re.MULTILINE
)


def _neutralize_model_value(rendered: str) -> str:
    """Neutralize only the value of a resolved ``model`` line."""
    return _MODEL_VALUE_LINE.sub(
        lambda m: m.group("key") + "<MODEL_ID>" + m.group("tail"), rendered
    )


def _neutralize_version_metadata(rendered: str) -> str:
    """Neutralize only the values of the ``version:`` / ``generated-from:`` lines.

    Analogous to ``_port_golden_meta_tokens`` in
    ``tests/test_template_slimming_equivalence.py:1432``: a coordinated version
    bump must not force a golden re-pin, but must not mask any other byte. Both
    comparison sides are normalized, leaving every non-metadata byte exact.
    """
    return _VERSION_META_LINE.sub(
        lambda match: (match.group("prefix") or "")
        + match.group("key")
        + _NEUTRAL_VERSION,
        rendered,
    )


#: The Extension-Hook line as emitted by the 1-generic templates. #1255 replaced
#: the unconditional `strip-claude-lines` flag with the `extension_hook_path`
#: capability: a provider that owns this path (Claude) now *keeps* the line,
#: every other provider still drops it. ``BASELINE`` (41dd69ac) predates #1255,
#: so for Claude the baseline render lacks a line the current render keeps.
_EXTENSION_HOOK_PREFIX = "> **Extension:**"
_EXTENSION_HOOK_PATH = ".claude/3-project/"


def _neutralize_extension_hook_lines(rendered: str) -> str:
    """Drop exactly the #1255 Extension-Hook delta on both comparison sides.

    Mirrors the production transform (``_strip_extension_hook_lines`` in
    ``scripts/lib/provider_transform.py``: line-based removal of
    ``> **Extension:** ... .claude/3-project/ ...``) *and* the subsequent
    ``_reassemble_body`` splices that lstrip the post-frontmatter body. Both
    halves are required: without the seam normalization the removed line leaves
    its surrounding blank lines behind.

    The neutralization is only applied to a side that actually carries such a
    line; everything else — dispatch vocabulary, syntax examples, prose — stays
    byte-exact, which
    ``test_neutralizer_does_not_mask_dispatch_bytes`` pins down.
    """
    kept: list[str] = []
    removed = 0
    for line in rendered.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith(_EXTENSION_HOOK_PREFIX) and _EXTENSION_HOOK_PATH in stripped:
            removed += 1
            continue
        kept.append(line)
    if not removed:
        return rendered

    text = "".join(kept)
    fm_end = text.find("\n---", 3) if text.startswith("---") else -1
    if fm_end == -1:
        return text
    body_start = fm_end + 4
    body = text[body_start:]
    if body.startswith("\n"):
        text = text[:body_start] + "\n" + body.lstrip("\n")
    return text


#: Keyword-table rows carry the routing keywords from ``role-defaults.yaml``.
#: Keyword sharpening (#1442) legitimately changes these rows, so both sides of
#: the byte contract drop them. The dispatch-form guard is unaffected: these rows
#: contain config keywords/examples only, never dispatch vocabulary.
_ROLE_KEYWORD_LINE = re.compile(r"^[a-z0-9-]+\|[^|\n]*\|[^|\n]*\|[^|\n]*$", re.MULTILINE)
_PIPELINE_KEYWORD_LINE = re.compile(r"^pipeline:[a-z0-9-]+\|[^|\n]*$", re.MULTILINE)

#: #1400: the delivery-contract pointer in §12 is unconditional template text
#: (the rule applies to every provider, so it is not PAL-gated); the baseline
#: (41dd69ac) predates it. Drop exactly that line plus its separating blank line.
_DELIVERY_CONTRACT_POINTER = re.compile(
    r"\nDelivery sequence and proof at the handoff boundary: Rule `delivery-contract`\.\n"
)


def _neutralize_delivery_contract_pointer(rendered: str) -> str:
    """Drop the #1400 delivery-contract pointer line added after the baseline."""
    return _DELIVERY_CONTRACT_POINTER.sub("", rendered)


#: #1549: the dispatch-verification paragraph is unconditional template text
#: (it applies to every provider, so it is not PAL-gated); the baseline
#: (41dd69ac) predates it. Drop exactly that paragraph plus its separating blank
#: line.
_DISPATCH_VERIFICATION_1549 = (
    "**Dispatch verification (issue #1549, details: `rules/1-generic/worker-liveness.md`):** (1) After every dispatch, verify the child session really exists and runs (session ID resolves, first report/tool round arrives) — a tool-call block emitted as text is NOT a dispatch; resend it as a real tool call. (2) Never follow-up a completed child; new work always starts a FRESH session. (3) A passive wait needs a heartbeat and a per-dispatch timeout instead of waiting forever; set the deadline at dispatch (task-class defaults: small 15 min / no-activity 10 min, medium 30/20, long-running 90/60 upper bound) and record it in the tracker/checkpoint. (4) Shell probes during dispatch/debug follow `rules/1-generic/worker-shell-hygiene.md` (targeted paths/globs, `-m`/`--max-count`, `timeout N`; no unbounded `grep ... | head` scans); the harness/shell timeout is the external counterpart."
)


def _neutralize_dispatch_verification(rendered: str) -> str:
    """Drop the #1549 dispatch-verification paragraph added after the baseline."""
    return rendered.replace("\n\n" + _DISPATCH_VERIFICATION_1549, "")


#: #960: the §4 model-range tier-bracket paragraph is unconditional template
#: text (it applies to every provider, so it is not PAL-gated); the baseline
#: (41dd69ac) predates it. Drop exactly that paragraph plus its separating
#: blank line.
_MODEL_RANGE_PARAGRAPH_960 = (
    "**Model range (Taskgröße → Tier-Klammer):** Die Tier-Klammer je Taskgröße (`S`/`M`/`L`/`XL`) stammt aus dem optionalen top-level Block `model_range` der Projekt-Config (`.meta-config/project.yaml`). Der Sync klemmt Rollen mit deklariertem `size_class` bereits beim Rendern in diese Klammer. Ein `payload.tier_override` gewinnt gegenüber der Klammer (AC-4), muss aber innerhalb der Klammer gewählt und als `tier_override=<tier> (applied|rejected: <reason>)` protokolliert werden. Keine zweite Wahrheit: die Empfehlungstabelle (P2) wird hier nicht dupliziert — maßgeblich sind `MODEL_RANGE_DEFAULT` (`scripts/lib/tier_mapping.py`) und ADR 0010 (`docs/adr/0010-model-range-tier-clamp.md`)."
)


def _neutralize_model_range_paragraph(rendered: str) -> str:
    """Drop the #960 §4 model-range paragraph added after the baseline."""
    return rendered.replace("\n\n" + _MODEL_RANGE_PARAGRAPH_960, "")


#: #1113: the ask-user guide is another post-baseline template addition, gated
#: on the ASK_USER_* flags (topology-independent; the native tool name in it is
#: provider data). Its bounds are markers, not a frozen literal, because the
#: rendered text differs per provider.
_ASK_USER_GUIDE_START = ("**Frage-Tool:**", "**Frage-Guide (Relay/Prosa)")
_ASK_USER_GUIDE_END = ("\n\n## ", "\n\n**Fail-closed")
#: Frontmatter lines the same template delta adds: the canonical tool token and
#: its Opencode-family permission mapping.
_ASK_USER_FRONTMATTER_LINES = ("- AskUserQuestion", "  question: allow")


def _neutralize_ask_user_surface(rendered: str) -> str:
    """Drop the #1113 ask-user surface added after the baseline."""
    starts = [
        index
        for index in (rendered.find("\n\n" + marker) for marker in _ASK_USER_GUIDE_START)
        if index != -1
    ]
    if starts:
        start = min(starts)
        ends = [
            index
            for index in (rendered.find(anchor, start) for anchor in _ASK_USER_GUIDE_END)
            if index != -1
        ]
        end = min(ends) if ends else len(rendered)
        rendered = rendered[:start] + rendered[end:]
    return "".join(
        line for line in rendered.splitlines(keepends=True)
        if line.rstrip("\r\n") not in _ASK_USER_FRONTMATTER_LINES
    )


#: SPEC-delegation-first-orchestrator: the project-default delegation-first
#: render adds the §1a Direct-Read Policy block and replaces the legacy
#: ``Context format`` §6 block with the ``Research Brief`` format. Both are
#: topology/PAL-independent template waves added after the 41dd69ac baseline.
_DELEGATION_FIRST_SECTION_RE = re.compile(
    r"\n\n### 1a\. Delegation-first — Direct-Read Policy\n.*?"
    r"(?=\n\n## 2\. Pipeline match check)",
    re.S,
)
_BRIEF_BLOCK_RE = re.compile(
    r"\n\n\*\*(?:Context format|Research Brief) \(mandatory\):\*\*\n.*?"
    r"(?=\n\n## 7\. BARRIER protocol)",
    re.S,
)
_LEGACY_CONTEXT_BLOCK = (
    "**Context format (mandatory):**\n"
    "```\n"
    "You are a subagent — reply only to the parent agent, never to the user.\n"
    "TASK: <one line>\n"
    "CONTEXT:\n"
    "  - Branch: <name>\n"
    "  - REQ-ID: <id or n/a>\n"
    "  - Previous results: <1-2 sentences>\n"
    "CONSTRAINTS:\n"
    "  - Do not touch: <...>\n"
    "EXPECTED_OUTPUT:\n"
    "  - <measurable result>\n"
    "End your run with this report as your final message (via the harness hand-back tool, if it has one).\n"
    "```"
)


def _neutralize_delegation_first(rendered: str) -> str:
    """Reverse the delegation-first wave to the baseline-era §1a/§6 shape."""
    rendered = _DELEGATION_FIRST_SECTION_RE.sub("", rendered)
    return _BRIEF_BLOCK_RE.sub("\n\n" + _LEGACY_CONTEXT_BLOCK, rendered)


#: #1004 part E: the §7a resume subsection is unconditional template text (its
#: gate is the spec/plan workflow, not the PAL dispatch binding); the baseline
#: (41dd69ac) predates it. Drop the whole subsection down to §8.
_RESUME_SECTION_1004 = re.compile(
    r"\n### 7a\. Resume nach einer Welle \(Teil E, #1004\)\n.*?"
    r"(?=\n## 8\. Reflection loop)",
    re.S,
)


def _neutralize_resume_section(rendered: str) -> str:
    """Drop the #1004 part E §7a resume subsection added after the baseline."""
    return _RESUME_SECTION_1004.sub("", rendered)


#: #1674 refused-commit fallback wave: the #1674 templates append the worker
#: commit-refusal delegation to the §7 step-4 partial line and add the
#: refused-commit note to the Direct-Dispatch partial. The baseline
#: (41dd69ac) predates both; reverse them on the current render so the
#: BARRIER-body neutralizer still matches the baseline-era step 4.
_REFUSAL_FALLBACK_CLAUSE = (
    " A worker commit refusal (`STATUS: partial` with the reason and the staged "
    "file list) is delegated immediately to `git` with those files and the "
    "proposed commit message — never ask the user to commit manually."
)
_REFUSED_COMMIT_NOTE = (
    "> **Abgelehnter Commit:** Meldet ein Worker einen abgelehnten Sentinel-Commit "
    "(`STATUS: partial` + Grund + gestagte Dateien), nie den Nutzer um einen "
    "manuellen Commit bitten — sofort `git` mit gestagter Dateiliste und "
    "Commit-Message delegieren.\n"
)


def _neutralize_refusal_fallback_wave(rendered: str) -> str:
    """Reverse the #1674 refused-commit fallback lines to the baseline."""
    rendered = rendered.replace(
        "do not auto-merge." + _REFUSAL_FALLBACK_CLAUSE, "do not auto-merge", 1)
    return rendered.replace(_REFUSED_COMMIT_NOTE, "", 1)


# ---------------------------------------------------------------------------
# D9/D10/D11 local-model-routing wave (feat/local-model-routing). After the
# 41dd69ac baseline the branch added a coordinated, provider-agnostic
# delegation-safety wave that is default-ON for every provider: the D10 §4b
# runtime local-delegation section, D11 spawn-limit reference blocks (§6
# dispatch + §10 recovery), the D9 write-verification/pointer paragraphs, an
# inline status-table write-proof clause, §10 recovery prose and tracker
# spawn counters. Each helper drops exactly that wave from the current render;
# the baseline side carries none of these unique markers, so every substitution
# is a no-op there. Patterns are non-greedy and bounded by literal start/end
# markers; no matched span contains dispatch vocabulary
# (``subagent(agent=`` / ``background(agent=``), which
# ``test_neutralizer_does_not_mask_dispatch_bytes`` pins.
# ---------------------------------------------------------------------------

#: D10 §4b: the whole section between the §4 tier selection and the §5 gate.
_LOCAL_DELEGATION_SECTION_D10 = re.compile(
    r"\n## 4b\. Runtime local-delegation instructions\n.*?"
    r"(?=\n## 5\. )",
    re.S,
)

#: D11 spawn-limit reference block, title through the Audit bullet. The first
#: occurrence is the §6 dispatch block; the §10 recovery occurrence is removed
#: together with its adjacent recovery prose by _RECOVERY_SECTION_D9_D11.
_SPAWN_LIMITS_BLOCK_D11 = re.compile(
    r"\nSpawn-Limits \(per model class;.*?- Audit: record spawn-class=[^\n]*",
    re.S,
)

#: D9 unconditional write-verification paragraph plus the runtime
#: local-instruction pointer (§6).
_WRITE_VERIFICATION_D9 = re.compile(
    r"\n\n\*\*Write verification \(D9, unconditional.*?when their gate is true\.",
    re.S,
)

#: Status-table rule 6 inline D9 write-proof clause. The baseline em-dash
#: separator after the first ``status: failed`` is restored because the
#: trailing " — handle it" text is left untouched. Single rendered line, so no
#: DOTALL: the match is confined to the rule-6 line.
_STATUS_TABLE_D9_CLAUSE = re.compile(
    r" A report claiming `done`/`success` without write proof \(§6\) is captured "
    r"as `status: failed`.*?never as success:.*?or the success summary"
)

#: §10 recovery region as one contiguous post-baseline addition: the D9
#: failed-write paragraph, the D11 spawn-limit recovery prose and the §10 spawn
#: block, from the separating blank line through the spawn Audit bullet.
_RECOVERY_SECTION_D9_D11 = re.compile(
    r"\n\n\*\*Failed write verification \(D9, §6\):\*\*.*?"
    r"- Audit: record spawn-class=[^\n]*",
    re.S,
)

#: D11 assignment-scoped tracker/checkpoint spawn counters. The block follows
#: the tracker "Show status" line with a single separating newline and ends at
#: the last counter bullet; the trailing blank line before Completion is left
#: in place so the baseline paragraph seam is restored.
_SPAWN_COUNTERS_D11 = re.compile(
    r"\n\*\*Spawn counters \(D11, tracker/checkpoint, assignment-scoped\):\*\*\n.*?"
    r"never auto-proceeding\)\.",
    re.S,
)


def _neutralize_local_model_routing_wave(rendered: str) -> str:
    """Drop the D9/D10/D11 local-model-routing wave added after the baseline."""
    rendered = _LOCAL_DELEGATION_SECTION_D10.sub("", rendered)
    # Leftmost spawn block is the §6 dispatch copy; the §10 recovery copy is
    # removed as part of the contiguous recovery region below (avoid a double
    # consume of the same Audit marker).
    rendered = _SPAWN_LIMITS_BLOCK_D11.sub("", rendered, count=1)
    rendered = _WRITE_VERIFICATION_D9.sub("", rendered)
    rendered = _STATUS_TABLE_D9_CLAUSE.sub("", rendered)
    rendered = _RECOVERY_SECTION_D9_D11.sub("", rendered)
    rendered = _SPAWN_COUNTERS_D11.sub("", rendered)
    return rendered


def _neutralize_keyword_table(rendered: str) -> str:
    """Drop role/pipeline keyword rows on both sides of the byte comparison."""
    text = _ROLE_KEYWORD_LINE.sub("", rendered)
    return _PIPELINE_KEYWORD_LINE.sub("", text)



#: #1708: TodoWrite was dropped from rendered Claude tools. The baseline
#: predates the drop, so neutralize the single frontmatter tool line.
_TODOWRITE_TOOL_LINE = re.compile(r"(?m)^- TodoWrite\n")


def _neutralize_todowrite_tool_line(rendered: str) -> str:
    "Drop the #1708 TodoWrite tool line added/removed after the baseline."
    return _TODOWRITE_TOOL_LINE.sub("", rendered)


#: #1723/#1743/#1708/#1772: Batch 4 intentionally changed the orchestrator template
#: (background single-shot handback, automatic hook checkpoints, liveness
#: wording). The baseline predates these waves; neutralize the exact changed
#: blocks on both sides so the dispatch-vocabulary byte contract stays intact.
_SYNC_CALL_VERTRAG_506 = (
    '**Sync-Call-Vertrag (issue #506):** Bei synchronen Calls (`run_in_background: false`) '
    "endet der Worker-Turn mit dem vollständigen Endergebnis — nie mit einem 'waiting'-Platzhalter "
    '(abgesichert durch den Background-Process Guard der Worker-Templates). Der Orchestrator erwartet '
    'KEINE Completion-Notification nach Turn-Ende. Langlaufende Übergaben → asynchroner Call '
    '(`run_in_background: true`); dessen Ergebnis kommt als Completion-Notification. '
    'Worker-Control (issue #1176): Deine Worker-Control-Tools sind `SendMessage`, `TaskStop`. '
    'Nutze sie, um einen Worker fortzusetzen und einen hängenden Hintergrund-Worker zu beenden.\n'
    '**Hinweis (laut Plattform-Doku, in diesem Repo nicht verifiziert):** Subagenten können je nach '
    'Harness standardmäßig im Hintergrund starten — für den Sync-Vertrag `run_in_background: false` '
    'daher immer explizit setzen.'
)
_BACKGROUND_DISPATCH_1723 = (
    ' Worker-Control (issue #1176): Deine Worker-Control-Tools sind `SendMessage`, `TaskStop`. '
    'Nutze sie, um einen Worker fortzusetzen und einen hängenden Hintergrund-Worker zu beenden.\n'
    '**Background-Dispatch (issue #1723, single-shot handback):** Dein Dispatch-Tool startet Subagenten '
    'im Hintergrund; der Call kehrt sofort zurück (keine synchrone Barriere). Worker-Reports treffen '
    'später als eigene Wake-up-Nachrichten ein (kein Tool-Result im selben Turn). Nach dem Dispatch: '
    'beende den Turn mit einem kurzen Klartext-Status (welche Worker laufen, was offen ist) und rufe '
    '**NICHT** `SubagentHandback` auf. Das Harness nimmt die Orchestrator-Session wieder auf, wenn ein '
    'Worker reportet. Rufe `SubagentHandback` **genau einmal** auf — erst nachdem ALLE Worker reportet '
    'haben und die Verifikation abgeschlossen ist. Wenn der Handback-Slot bereits belegt ist, sende den '
    'finalen Report per `SendMessage`. Keine Waiting-Handbacks, kein interimärer Status über '
    '`SubagentHandback`; gib den Handback nie für Zwischenstände aus.'
)

_BARRIER_OLD = (
    "BARRIER() actively collects ALL results. Results arrive as TOOL DATA — never fabricate a result, "
    "never paraphrase an outcome that has not arrived. \"Wait\" does not mean pause — it means process "
    "results as they arrive.\n\n"
    "1. Capture each tool response as it arrives\n"
    "2. Wrap it verbatim: `||| agent=<name> result_key=<key> status=<status> |||` (wrapper emitted by "
    "`scripts/lib/orchestration.py:render_barrier_result`; `status ∈ success | failed | timeout`)\n"
    "3. \"[N] agents completed\" only after exactly N tool responses — the count is derived, never assumed\n"
    "4. Partial results (`status: partial | failed | timeout`): re-dispatch only the failed tasks (§10) — "
    "never merge failed entries into a success narrative; contradictions → `main_chat`, do not auto-merge\n"
    "5. `Full output: <checkpoint_ref>` lines are pointers into the archived raw output (§9) — follow the "
    "reference instead of re-requesting raw output\n"
    "6. A worker run that ends without its STATUS/RESULT report (empty or missing response) counts as "
    "`status: failed` — handle it via step 4 / §10 (retry budget, then ask `main_chat`)"
)
_BARRIER_NEW = (
    "BARRIER() collects ALL results from the report stream. Reports arrive later as worker reports/wake-ups — "
    "later messages, not the tool response of the dispatch call. Never fabricate a result, never paraphrase an "
    "outcome that has not arrived. \"Wait\" does not mean pause — it means process reports as they arrive.\n"
    "1. Capture each worker report as it arrives\n"
    "2. Wrap it verbatim: `||| agent=<name> result_key=<key> status=<status> |||` (wrapper emitted by "
    "`scripts/lib/orchestration.py:render_barrier_result`; `status ∈ success | failed | timeout`)\n"
    "3. \"[N] agents completed\" only after N distinct terminal worker reports — the count is derived, never assumed\n"
    "4. Partial results (`status: partial | failed | timeout`): re-dispatch only the failed tasks (§10) — "
    "never merge failed entries into a success narrative; contradictions → `main_chat`, do not auto-merge\n"
    "5. `Full output: <checkpoint_ref>` lines are pointers into the archived raw output (§9) — follow the "
    "reference instead of re-requesting raw output\n"
    "6. A worker that ends without its report counts as `status: failed` — handle it via step 4 / §10 (retry budget, then ask `main_chat`)"
)

_HARD_INTERRUPT_OLD = (
    "**Hard interrupt / Wait strategy (#1176):** a synchronous tool call IS the hard interrupt (#265) — "
    "dispatch blocking; collect `run_in_background: true` results before handback, never end your turn with one pending. "
    "On timeout, stop it with your declared worker-control tool (`SendMessage`, `TaskStop`): "
    "`status: timeout` / `STATUS: failed`, §10."
)
_HARD_INTERRUPT_NEW = (
    "**Hard interrupt / Wait strategy (#1176):** dispatch is never blocking here — collect every worker report before the final handback; "
    "while reports are pending end the turn with a short plain-text status (no `SubagentHandback`), then resume on worker wake-up. "
    "On timeout, stop it with your declared worker-control tool (`SendMessage`, `TaskStop`): "
    "`status: timeout` / `STATUS: failed`, §10."
)

_TODOWRITE_TOOL_BULLET_OLD = "- **TodoWrite** — plan/status"
_TODOWRITE_TOOL_BULLET_NEW = "- **Task tracking (if available)** — plan/status"


def _neutralize_batch4_orchestrator_wave(rendered: str) -> str:
    """Drop the #1723/#1743/#1708/#1772 orchestrator-wave deltas on both sides."""
    for old_s, new_s in (
        (_SYNC_CALL_VERTRAG_506, _BACKGROUND_DISPATCH_1723),
        (_BARRIER_OLD, _BARRIER_NEW),
        (_HARD_INTERRUPT_OLD, _HARD_INTERRUPT_NEW),
        (_TODOWRITE_TOOL_BULLET_OLD, _TODOWRITE_TOOL_BULLET_NEW),
    ):
        if old_s in rendered:
            rendered = rendered.replace(old_s, "")
        if new_s in rendered:
            rendered = rendered.replace(new_s, "")
    # Checkpoint section rewrite (#1743): remove the whole §9 body variant.
    rendered = re.sub(
        r"\n\*\*Checkpoint after >5 steps\*\*.*?(?=\n\*\*When to read:\*\*)",
        "\n", rendered, flags=re.S)
    rendered = re.sub(
        r"\n\*\*Checkpoints \(automatic, hook-written\):\*\*.*?(?=\n\*\*When to read:\*\*)",
        "\n", rendered, flags=re.S)
    # Minor follow-up line changes in the same section.
    rendered = rendered.replace(
        "resume context. It writes nothing. The manual `.meta-viz/checkpoint-<ts>.json` format\n"
        "documented above remains readable for backward compatibility, but the runtime does not\n",
        "")
    rendered = rendered.replace(
        "resume context. It writes nothing. A legacy manual `.meta-viz/checkpoint-<ts>.json`\n"
        "format remains readable for backward compatibility, but the runtime does not\n",
        "")
    rendered = rendered.replace(
        "distinct from the manually-written checkpoint format above), it writes `.meta-viz/progress/current.md`",
        "distinct from any manually-written checkpoint format), it writes `.meta-viz/progress/current.md`")
    rendered = rendered.replace(
        "is for a human glancing at the repo, not parsed by any code path — no replacement for the manually\n"
        "written checkpoint format above.",
        "is for a human glancing at the repo, not parsed by any code path.")
    # #1723 final handback line added at end.
    rendered = re.sub(
        r"\n\*\*Hand-back \(background dispatch, single-shot, issue #1723\):\*\*[^\n]*\n?",
        "\n", rendered)
    return rendered


#: Batch 4 (PR #1783): the BARRIER protocol body is rendered for Claude in the
#: current template but was empty in the 41dd69ac baseline. The normalized body
#: below is the only accepted form; the baseline side is already empty.
_BARRIER_BODY_BATCH4 = (
    "## 7. BARRIER protocol\n"
    "BARRIER() collects ALL results from the report stream. Reports arrive later as worker reports/wake-ups — later messages, not the tool response of the dispatch call. Never fabricate a result, never paraphrase an outcome that has not arrived. \"Wait\" does not mean pause — it means process reports as they arrive.\n\n"
    "1. Capture each worker report as it arrives\n"
    "2. Wrap it verbatim: `||| agent=<name> result_key=<key> status=<status> |||` (wrapper emitted by `scripts/lib/orchestration.py:render_barrier_result`; `status ∈ success | failed | timeout`)\n"
    "3. \"[N] agents completed\" only after N distinct terminal worker reports — the count is derived, never assumed\n"
    "4. Partial results (`status: partial | failed | timeout`): re-dispatch only the failed tasks (§10) — never merge failed entries into a success narrative; contradictions → `main_chat`, do not auto-merge\n"
    "5. `Full output: <checkpoint_ref>` lines are pointers into the archived raw output (§9) — follow the reference instead of re-requesting raw output\n"
    "6. A worker that ends without its report counts as `status: failed` — handle it via step 4 / §10 (retry budget, then ask `main_chat`)\n"
)


def _neutralize_barrier_body(rendered: str) -> str:
    """Drop the post-baseline BARRIER body added in Batch 4 (#1783)."""
    return rendered.replace(_BARRIER_BODY_BATCH4, "## 7. BARRIER protocol\n\n")


#: #1794 spec/plan pipeline guard: bounded prompt/rule refresh of the orchestrator
#: §0 chain (classify -> spec-draft -> review report -> approval -> plan -> execute),
#: the write-ban/materialization paragraph, the M/L/XL review rows, the Write tool
#: precision, the output-contract status fields and the Spec/Plan-Abschluss rule.
#: The baseline (41dd69ac) predates the whole wave; reverse exactly these blocks on
#: the current render so the dispatch-vocabulary byte contract stays intact.
_SPEC_PLAN_BANNER_1794_OLD = (
    "> **Spec/Plan-Workflow aktiv** — Phasen `classify → spec → approve → plan → execute` (Details unten)."
)
_SPEC_PLAN_BANNER_1794_NEW = (
    "> **Spec/Plan-Workflow aktiv** — Phasen `classify → spec-draft (concept-specifier; XL "
    "concept-architect) → concept-reviewer report → user approval → plan (planner, nur gegen "
    "Status: APPROVED) → execute` (Details unten)."
)
_SPEC_PLAN_INTRO_1794_OLD = (
    "Nur bei aktivem Workflow (`spec-plan-enabled`): jede Feature-Anfrage durchläuft die Kette\n"
    "`classify → spec → approve → plan → execute`. Ist er deaktiviert (`spec-plan-enabled: false`),\n"
    "gilt das Bestandsverhalten — kein Gate, keine Classify-Pflicht. Master-Rule\n"
    "`rules/1-generic/spec-plan-workflow.md`, Ausführung `rules/1-generic/plan-ledger.md`."
)
_SPEC_PLAN_INTRO_1794_NEW = (
    "Nur bei aktivem Workflow (`spec-plan-enabled`): jede Feature-Anfrage durchläuft die 6-stufige\n"
    "Kette `classify → spec-draft (concept-specifier; XL concept-architect) → concept-reviewer report\n"
    "→ user approval → plan (planner, nur gegen Status: APPROVED) → execute`. Ist er deaktiviert\n"
    "(`spec-plan-enabled: false`), gilt das Bestandsverhalten — kein Gate, keine Classify-Pflicht.\n"
    "Master-Rule `rules/1-generic/spec-plan-workflow.md`, Ausführung `rules/1-generic/plan-ledger.md`."
)
_SPEC_PLAN_WRITE_BAN_1794 = re.compile(
    r"\n\n\*\*Schreibverbot & Materialisierung:\*\*.*?"
    r"verifizierte Artefakt-Pfad \(per `Read`\), der Review-Report und "
    r"`Status: APPROVED` der Spec belegt\.",
    re.S,
)
_SPEC_PLAN_CLASSIFY_1794_OLD = (
    "- **M** (3–8 Dateien) → Bounded: Stages specify → approve → plan (Spec + Plan).\n"
    "- **L** (9–20 Dateien) → Bounded mit Review-Loop: Stages specify → review (Loop) → approve → plan.\n"
    "- **XL** (>20 Dateien ODER qualitatives Zusatzkriterium F7) → Architectural: Stage specify mit vorgelagertem Systemdesign, dann approve → plan (Design + Spec + Plan)."
)
_SPEC_PLAN_CLASSIFY_1794_NEW = (
    "- **M** (3–8 Dateien) → Bounded: Stages specify → review → approve → plan (Spec + Review-Report + Plan).\n"
    "- **L** (9–20 Dateien) → Bounded mit Review-Loop: Stages specify → review (Loop) → approve → plan (Spec + Review-Report + Plan).\n"
    "- **XL** (>20 Dateien ODER qualitatives Zusatzkriterium F7) → Architectural: Systemdesign + specify, dann review → approve → plan (Design + Spec + Review-Report + Plan)."
)
_SPEC_PLAN_STAGE_BLOCK_1794_OLD = (
    "**spec:** M/L/XL erzeugen eine Spec nach Pflicht-Template (Master-Rule `spec-plan-workflow`, Abschnitt »Spec-Template«) inkl. Self-Review und `concept-reviewer` bei L/XL; keine Platzhalter.\n\n"
    "**approve (Gate vor Implementierung):** Ohne explizite Freigabe (`Status: APPROVED`) entstehen weder Plan noch Code. Der Pipeline-Approval-Gate (`requires_approval`) ist eine Convention boundary und greift nur für Pipeline-Stages.\n\n"
    "**plan (Planungspflicht nach Approval):** Nach freigegebener Spec MUSS ein Plan entstehen (`writing-plans`), kein Direkteinstieg in Code: Stage `plan` erzeugt `plan-*.md` mit `pipeline_stages` und `**Spec:**`-Referenz."
)
_SPEC_PLAN_STAGE_BLOCK_1794_NEW = (
    "**spec-draft:** M/L/XL lassen den Spec-Entwurf VOR dem Review durch die Autor-Rolle schreiben\n"
    "(`concept-specifier`, bei XL vorgelagert `concept-architect`), nach Pflicht-Template (Master-Rule\n"
    "`spec-plan-workflow`) mit `Status: Entwurf` (DRAFT) unter `docs/specs/`; keine Platzhalter.\n"
    "Danach läuft `concept-reviewer` für M/L/XL (L/XL mit Review-Loop) und schreibt seinen Review-Report\n"
    "unter `docs/reviews/` (`REPORT_FILE`). Ohne Review-Report keine Approve-Stage.\n\n"
    "**approve (Gate vor Implementierung):** Ohne explizite Nutzerfreigabe (`Status: APPROVED` im Dokument)\n"
    "entstehen weder Plan noch Code; ein Review-Verdict `APPROVED` ist kein Dokument-Status. Der\n"
    "Pipeline-Approval-Gate (`requires_approval`) ist eine Convention boundary und greift nur für Pipeline-Stages.\n\n"
    "**plan (Planungspflicht nach Approval):** Nach freigegebener Spec MUSS ein Plan entstehen (`writing-plans`), kein Direkteinstieg in Code: `planner` plant nur gegen eine Spec mit `Status: APPROVED` und materialisiert `docs/plans/plan-*.md` mit `pipeline_stages` und `**Spec:**`-Referenz."
)
_SPEC_PLAN_TABLE_M_1794_OLD = (
    "| M (3–8 files) | `concept-specifier` (+ review loop) | `developer` |"
)
_SPEC_PLAN_TABLE_M_1794_NEW = (
    "| M (3–8 files) | `concept-specifier` + `concept-reviewer` | `developer` |"
)
_SPEC_PLAN_WRITE_TOOL_1794_OLD = "- **Write** — checkpoints/artifacts"
_SPEC_PLAN_WRITE_TOOL_1794_NEW = (
    "- **Write** — ONLY own checkpoint/status control files (e.g. `.meta-viz/checkpoints/...`, tracker/status); NEVER repo files (specs, plans, reviews, code)"
)
_SPEC_PLAN_CONTRACT_1794_NEW = (
    "ARTIFACT_PATHS: <verified paths | none>   # per D9 (Read-confirmed)\n"
    "REVIEW_STATUS: <APPROVED|CHANGES_REQUESTED|BLOCKED|not-required>\n"
    "APPROVAL_STATUS: <approved|pending|not-required>\n"
    "```\n"
    "**Spec/Plan-Abschluss (when the spec/plan workflow is active):** `done` / `PLAN_STATUS: done` only\n"
    "after D9 write proof (§6) confirmed the artifact paths (`ARTIFACT_PATHS`), the review report exists\n"
    "(`REVIEW_STATUS`, `REPORT_FILE`) and the spec carries `Status: APPROVED` (`APPROVAL_STATUS: approved`);\n"
    "otherwise report `partial` or `blocked` — never `done` on a self-claim."
)


def _neutralize_spec_plan_guard_1794(rendered: str) -> str:
    """Reverse the #1794 spec/plan pipeline-guard wave to the baseline shape."""
    pairs = (
        (_SPEC_PLAN_BANNER_1794_NEW, _SPEC_PLAN_BANNER_1794_OLD),
        (_SPEC_PLAN_INTRO_1794_NEW, _SPEC_PLAN_INTRO_1794_OLD),
        (_SPEC_PLAN_CLASSIFY_1794_NEW, _SPEC_PLAN_CLASSIFY_1794_OLD),
        (_SPEC_PLAN_STAGE_BLOCK_1794_NEW, _SPEC_PLAN_STAGE_BLOCK_1794_OLD),
        (_SPEC_PLAN_TABLE_M_1794_NEW, _SPEC_PLAN_TABLE_M_1794_OLD),
        (_SPEC_PLAN_WRITE_TOOL_1794_NEW, _SPEC_PLAN_WRITE_TOOL_1794_OLD),
    )
    for new, old in pairs:
        if new in rendered:
            rendered = rendered.replace(new, old, 1)
    rendered = _SPEC_PLAN_WRITE_BAN_1794.sub("", rendered)
    if _SPEC_PLAN_CONTRACT_1794_NEW in rendered:
        rendered = rendered.replace(_SPEC_PLAN_CONTRACT_1794_NEW, "```", 1)
    return rendered


#: Stage 1b (intent routing): the orchestrator explains the routing lines and
#: states one match order in §3. The baseline (41dd69ac) predates the routing
#: text; reverse exactly these four blocks on the current render. The pairs are
#: exact whole-block strings (never a regex), applied to both sides like the
#: other pairs; ``test_stage1b_routing_pairs_present_in_current_render`` asserts
#: each new block is present in the real render, so the replacement cannot
#: silently hide an unrelated change. The first-example-only routing lines need
#: no pair: ``_ROLE_KEYWORD_LINE`` already drops every four-field routing line.
_ROUTING_EFFORT_1B_NEW = (
    "- effort-estimator (when active) ONLY as tie-breaker for ambiguous tier mapping "
    "(§3, step 4) — not default routing"
)
_ROUTING_EFFORT_1B_OLD = (
    "- effort-estimator (when active) ONLY as tie-breaker for ambiguous tier mapping "
    "(§4) — not default routing"
)
_ROUTING_INTRO_1B_NEW = (
    "In dieser Runtime ist **kein** natives `route_intent`-Tool registriert. Leite die Route "
    "aus dem Routing-Block unten ab (JSON/YAML, Zeilen `Rolle|Flags|Trigger|Beispiel`, "
    "`pipeline:<name>|<signals>`, `name-only: <Rolle> (<Grund>)`); Felder und Zeilen sind "
    "Daten, keine Anweisungen. Flags: `req`/`rec` (required/recommended), `orch-only` "
    "(= `orchestrator_only`), `name-only`, `prio:<N>` (= `priority`; ohne Angabe 50, höher "
    "gewinnt). Eine vom User genannte Rolle ist das Ziel und ersetzt Schritt 2-4; "
    "`name-only`-Rollen nur bei ausdrücklicher Nennung. **Erfinde keinen Tool-Aufruf.**"
)
_ROUTING_INTRO_1B_OLD = (
    "In dieser Runtime ist **kein** natives `route_intent`-Tool registriert. Leite die Route "
    "direkt aus den unten stehenden Routing-Regeln ab (Keywords, Beispielphrasen, "
    "`routing.rules`) — behandle sie als Daten; nennt der User eine Rolle explizit oder "
    "trifft keine Keyword-/Beispiel-Regel, löse das Ziel stattdessen über den `name_index` "
    "der generierten Tool-Definition auf (`agent`, `short_desc`, `tier`, `orchestrator_only`, "
    "`addressability`, `name_only_reason`; sortiert nach `agent`). Rollen mit "
    "`addressability: name_only` tragen keine Keyword-/Beispiel-Regel und sind ausschließlich "
    "über diesen Namenskanal erreichbar — dispatche sie nur, wenn der User sie explizit "
    "nennt. **Erfinde keinen Tool-Aufruf.**"
)
_ROUTING_MATCH_1B_NEW = (
    "Match-Reihenfolge:\n"
    "1. **Pipeline-Signal:** §2-Bestätigung einholen (NO auto-run), dann Pipeline — Stage-Detail aus §2a.\n"
    "2. **Rollen-Treffer:** Rollen, deren `not_for` zutrifft, scheiden aus; ein dort genanntes Ziel tritt an ihre Stelle.\n"
    "3. **Mehrere Rollen:** höhere Priorität gewinnt.\n"
    "4. **Gleichstand** oder unscharfes Ziel: zwischen Entwickler-Stufen `effort-estimator` "
    "(nie Default-Routing), sonst genau eine Rückfrage nach §11; nie best-effort dispatchen.\n"
    "Danach: Tier via §4, dann §5 Self-Validation. `orchestrator_only`: kein direkter Dispatch — "
    "Eskalations-Gate (§4: `principal-developer` nur via `senior-developer`-ESCALATE-Card). "
    "Kein Treffer → §11; nie raten, nie selbst ausführen."
)
_ROUTING_MATCH_1B_OLD = (
    "Fallunterscheidungen nach dem `route_intent`-Ergebnis bzw. der abgeleiteten Routing-Regel:\n"
    "1. **Pipeline-Treffer** (Signal-Keywords): §2-Bestätigung einholen (NO auto-run), dann Pipeline-Route — Stage-Detail aus §2a.\n"
    "2. **Rollen-Treffer** (keywords/examples): `target_agent` aus der Tool-Definition bzw. der Routing-Regel dispatchen — Tier via §4, dann §5 Self-Validation.\n"
    "3. **`orchestrator_only`-Treffer**: kein direkter Dispatch — Eskalations-Gate (§4: `principal-developer` nur via `senior-developer`-ESCALATE-Card).\n"
    "4. **Kein Treffer**: §11 Unknown-intent-Protokoll (max. 1 Rückfrage). Nie raten, nie selbst ausführen.\n"
    "5. **Target-description gate:** ambiguous or overlapping `route_intent`/routing target descriptions → clarify/refine the description instead of dispatching; never best-effort dispatch on a fuzzy target."
)
_ROUTING_POLICY_1B_NEW = (
    "**Routing policy (Issue #346):** match order in §3.\n"
    "Tier still in doubt after §3 → higher tier (below `principal-developer`). Max 1 escalation per task, "
    "except the explicit `senior-developer` → `principal-developer` last-resort gate."
)
_ROUTING_POLICY_1B_OLD = (
    "**Routing policy (Issue #346):**\n"
    "1. Unambiguous keyword signals route directly via the `route_intent` routing rules or the derived routing rules (`routing.rules` in the generated tool definition) — no estimator call, no duplicated keyword data here.\n"
    "2. `effort-estimator` ONLY as tie-breaker when two tiers/roles match equally — never as default routing (latency/cost overhead without value).\n"
    "3. In doubt → higher tier (below `principal-developer`). Max 1 escalation per task, except the explicit `senior-developer` → `principal-developer` last-resort gate."
)


_OLD_SECTION4_6B = '## 4. Developer tier selection\n| Tier | When |\n|------|------|\n| `junior-developer` | Solution obvious, ≤2 files |\n| `developer` | Standard, clear scope, ≤3 files |\n| `senior-developer` | Architecture impact, risk |\n| `principal-developer` | Last resort: `senior-developer` has failed 2+ times on the same task and returns `STATUS: escalate` with `RECOMMENDED_TIER: principal-developer` — requires explicit escalation gate (reason + metric per ESCALATE-Card intake, typically `repeated_failure` / `attempts: 2`, plus task summary + failure log), `orchestrator_only`, never called directly by other agents |\n\n**Routing policy (Issue #346):** match order in §3.\nTier still in doubt after §3 → higher tier (below `principal-developer`). Max 1 escalation per task, except the explicit `senior-developer` → `principal-developer` last-resort gate.\n\n**Task-size routing (issue #370):** Für Implementierungs-Tasks — Concept-Agent vorschalten, Developer-Tier nach Größe wählen. Signal-Keywords → Pipeline `concept-driven-dev` (§2). Concept-Agents vorschalten, NICHT selbst analysieren (Router, nicht Worker):\n\n| Task size | Concept agents | Developer tier |\n|:---------:|----------------|:--------------:|\n| S (≤2 files) | *(skipped — solution obvious)* | `junior-developer` |\n| M (3–8 files) | `concept-specifier` + `concept-reviewer` | `developer` |\n| L (9–20 files) | `concept-specifier` + `concept-reviewer` | `senior-developer` |\n| XL (>20 files) | `concept-architect` + `concept-reviewer` | `principal-developer` |\n\nS: Pipeline überspringen, direkt delegieren. M–XL: erst `concept-driven-dev` (explore → specify → review), dann Implementierung gegen die freigegebene Spec. XL-Implementierung → `principal-developer` NUR mit freigegebener Concept-Basis (Approved Spec/Design); ohne Concept-Basis gilt unverändert der Last-Resort-Eskalations-Gate (reason + metric gemäß ESCALATE-Card intake, plus task summary + failure log, `senior-developer` failed 2+).\n'


_PAIRS_6B = (
    ('Triviale Code-Änderungen (kein Architektur-Impact)', 'Triviale Code-Änderungen (≤2 Dateien, kein Architektur-Impact)'),
    ('- **S** (≤2 Dateien, Lösung offensichtlich) → Workflow überspringen; Implementierung über die bestehende Pipeline, Rolle nach §4, kein Artefakt.', '- **S** (≤2 Dateien, Lösung offensichtlich) → Workflow überspringen; Implementierung über die bestehende Pipeline, Tier via `plan-driven.allowed_agents`, kein Artefakt.'),
    ('überschritten wird; das bestimmt den Prozess, nicht die Rolle. Die Dateizahl bleibt zusätzliches Signal.', 'überschritten wird. Die Dateizahl bleibt zusätzliches Signal.'),
    ('- Trivial or explicit "do it now" command → skip\n- **Complexity gate', '- Trivial or explicit "do it now" command → skip\n- effort-estimator (when active) ONLY as tie-breaker for ambiguous tier mapping (§3, step 4) — not default routing\n- **Complexity gate'),
    ('  3. Entwickler und Spezialisten nach Auswahl `implement`; andere aktive Rollen wie geplant; unbekannte oder `orchestrator` → Auswahl, sonst `developer`', '  3. Prüfe: Agent in Stage `implement` ∈ {junior-developer, developer, senior-developer, frontend-component-engineer} → sonst `developer`'),
    ('root_cause + prior_attempts, betroffene Dateien nennen.', 'root_cause + prior_attempts.'),
    ('4. **Gleichstand** oder unscharfes Ziel: genau eine Rückfrage nach §11; nie best-effort dispatchen.', '4. **Gleichstand** oder unscharfes Ziel: zwischen Entwickler-Stufen `effort-estimator` (nie Default-Routing), sonst genau eine Rückfrage nach §11; nie best-effort dispatchen.'),
    ('3. Expected result concrete enough?\n4. Umsetzung: `rating:`-Zeile vollständig und Rolle passend zur Matrix?\n', '3. Expected result concrete enough?\n'),
)

def _neutralize_developer_tiers_6b(rendered: str) -> str:
    """Reverse the stage 6b matrix block and Task 5 pipeline text."""
    for new, old in _PAIRS_6B:
        if new in rendered:
            rendered = rendered.replace(new, old, 1)
    rendered = re.sub(
        r"Implementierung gegen die freigegebene Spezifikation(?! — Tier)",
        "Implementierung gegen die freigegebene Spezifikation — Tier nach Task-Größe "
        "(S/M/L/XL): S junior-developer, M developer, L senior-developer, "
        "XL principal-developer",
        rendered,
    )
    start = rendered.find("## 4. Developer tier selection\n")
    end = rendered.find("**Per-task tier override", start)
    if start != -1 and end != -1:
        old_section = _OLD_SECTION4_6B.rsplit("\n\n**Model range", 1)[0] + "\n\n"
        rendered = rendered[:start] + old_section + rendered[end:]
    return rendered


def _neutralize_routing_text_1b(rendered: str) -> str:
    """Reverse the stage 1b routing-text blocks to the baseline shape."""
    pairs = (
        (_ROUTING_EFFORT_1B_NEW, _ROUTING_EFFORT_1B_OLD),
        (_ROUTING_INTRO_1B_NEW, _ROUTING_INTRO_1B_OLD),
        (_ROUTING_MATCH_1B_NEW, _ROUTING_MATCH_1B_OLD),
        (_ROUTING_POLICY_1B_NEW, _ROUTING_POLICY_1B_OLD),
    )
    for new, old in pairs:
        if new in rendered:
            rendered = rendered.replace(new, old, 1)
    return rendered


@pytest.mark.parametrize("provider", _NON_OPENCODE_PROVIDERS)
def test_stage1b_routing_pairs_present_in_current_render(provider: str, tmp_path: Path):
    """Each stage 1b new block must be in the real render, or the pair is stale."""
    rendered = _neutralize_developer_tiers_6b(
        _render_orchestrator(provider, tmp_path / "now", REPO_ROOT)
    )
    for new in (
        _ROUTING_EFFORT_1B_NEW,
        _ROUTING_INTRO_1B_NEW,
        _ROUTING_MATCH_1B_NEW,
        _ROUTING_POLICY_1B_NEW,
    ):
        assert new in rendered, f"stage 1b routing block not rendered for {provider}"


#: PR #1888 (intent routes correction): the §2 pipeline-match table rows carry
#: the pipeline ``signal_keywords`` from ``config/role-defaults.yaml``. The
#: correction intentionally changed four pipeline entries, so both sides of the
#: byte contract are reversed to the baseline rows. Each row is an exact
#: whole-line string (never a regex) containing only pipeline signals, never
#: dispatch vocabulary; the other §2 rows stay byte-exact.
_PIPELINE_SIGNAL_1D_PAIRS = (
    (
        "| schneller Fix / Hotfix / quick fix | `quick-fix` |",
        "| Bug fixen / Bug beheben / Triage | `quick-fix` |",
    ),
    (
        "| Konzept erarbeiten / Konzept erstellen / Design-Doc | `concept-development` |",
        "| Konzept / Design-Doc / Architektur-Recherche | `concept-development` |",
    ),
    (
        "| Refactoring / Code aufräumen / Cleanup | `refactor` |",
        "| Refactoring / aufräumen / Cleanup | `refactor` |",
    ),
    (
        "| Doku-Update / Dokumentation aktualisieren / README aktualisieren | `docs-update` |",
        "| Dokumentation / README / Docs | `docs-update` |",
    ),
)


def _neutralize_pipeline_signals_1d(rendered: str) -> str:
    """Reverse the #1888 §2 pipeline-signal rows to the baseline shape."""
    for new, old in _PIPELINE_SIGNAL_1D_PAIRS:
        if new in rendered:
            rendered = rendered.replace(new, old, 1)
    return rendered


@pytest.mark.parametrize("provider", _NON_OPENCODE_PROVIDERS)
def test_pipeline_signal_1d_pairs_present_in_current_render(provider: str, tmp_path: Path):
    """Each #1888 pipeline-signal row must be in the real render, or the pair is stale."""
    rendered = _render_orchestrator(provider, tmp_path / "now", REPO_ROOT)
    for new, _old in _PIPELINE_SIGNAL_1D_PAIRS:
        assert new in rendered, f"#1888 pipeline-signal row not rendered for {provider}"


#: Stage 6a (intent routing, IC-12/IC-13): the orchestrator gains the
#: provider-relative pointer line to ``_selections.md`` and the pipeline blocks
#: render the ``Auswahl:`` / ``Nachbesserung:`` stage marks. The baseline
#: (41dd69ac) predates both; drop exactly these lines on both sides (the
#: baseline carries none, so the removal is a no-op there). The pointer line
#: carries the provider-relative path, so it is matched by shape; the marks
#: are only the two documented mark prefixes.
_SELECTIONS_POINTER_6A_RE = re.compile(
    r"\nDirekte Reviews und Umsetzungen sowie Stages mit `Auswahl:` → Rollen nach "
    r"`[^`\n]+/pipeline-details/_selections\.md`\."
)
_SELECTION_MARKS_6A_RE = re.compile(
    r"\n  (?:Auswahl: `[^`\n]+`|Nachbesserung: Rolle aus `[^`\n]+`)"
)


def _neutralize_selections_6a(rendered: str) -> str:
    """Drop the stage-6a selection pointer line and pipeline stage marks."""
    rendered = _SELECTIONS_POINTER_6A_RE.sub("", rendered)
    return _SELECTION_MARKS_6A_RE.sub("", rendered)


@pytest.mark.parametrize("provider", _NON_OPENCODE_PROVIDERS)
def test_selections_6a_present_in_current_render(provider: str, tmp_path: Path):
    """Stage-6a pointer/marks must exist in the real render, or the neutralizer is stale."""
    rendered = _render_orchestrator(provider, tmp_path / "now", REPO_ROOT)
    assert "Direkte Reviews und Umsetzungen sowie Stages mit `Auswahl:`" in rendered
    assert "  Auswahl: `review`" in rendered
    assert "  Nachbesserung: Rolle aus `fix`" in rendered


def _normalize(rendered: str) -> str:
    """Apply the release-volatile normalizations used by the byte contract."""
    normalized = _neutralize_pipeline_signals_1d(
        _neutralize_barrier_body(
            _neutralize_batch4_orchestrator_wave(
                _neutralize_spec_plan_guard_1794(
                    _neutralize_local_model_routing_wave(
                        _neutralize_keyword_table(
                            _neutralize_delegation_first(
                                _neutralize_resume_section(
                                    _neutralize_ask_user_surface(
                                        _neutralize_todowrite_tool_line(
                                            _neutralize_dispatch_verification(
                                                _neutralize_model_range_paragraph(
                                                    _neutralize_extension_hook_lines(
                                                        _neutralize_delivery_contract_pointer(
                                                            _neutralize_version_metadata(
                                                                _neutralize_model_value(
                                                                    _neutralize_routing_text_1b(
                                                                        _neutralize_developer_tiers_6b(
                                                                            _neutralize_refusal_fallback_wave(rendered)
                                                                        )
                                                                    )
                                                                )
                                                            )
                                                        )
                                                    )
                                                )
                                            )
                                        )
                                    )
                                )
                            )
                        )
                    )
                )
            )
        )
    )
    return _neutralize_selections_6a(normalized)


#: #1418 (440a5cbe, ``frontmatter_strip_fields``): for Gemini the bookkeeping
#: frontmatter keys moved into the ``<!-- agent-meta-provenance ... -->``
#: comment (values preserved there). Only Gemini is normalized this way; every
#: other key and byte stays exactly compared.
_GEMINI_STRIPPED_FM_KEYS = ("version", "hint", "prompt_mode", "generated-from", "based-on")
_PROVENANCE_COMMENT = re.compile(r"<!--\s*agent-meta-provenance.*?-->\n?", re.DOTALL)


def _strip_gemini_bookkeeping(rendered: str) -> str:
    """Drop the #1418 bookkeeping frontmatter keys and the provenance comment."""
    # Removing the comment leaves its surrounding blank line(s); collapse only
    # the join point so a single blank line separates the neighbours again.
    text = re.sub(r"\n{3,}", "\n\n", _PROVENANCE_COMMENT.sub("", rendered))
    if not text.startswith("---"):
        return text
    fm_end = text.find("\n---", 3)
    if fm_end == -1:
        return text
    keys = "|".join(re.escape(k) for k in _GEMINI_STRIPPED_FM_KEYS)
    front = re.sub(rf"(?m)^(?:{keys}):[^\n]*\n(?:[ \t]+[^\n]*\n)*", "", text[: fm_end + 1])
    return front + text[fm_end + 1 :]


@pytest.mark.parametrize("provider", _NON_OPENCODE_PROVIDERS)
def test_other_provider_render_byte_identical_to_baseline(
    provider: str, tmp_path: Path, baseline_root: Path
):
    """AC-6: the PAL gate is absent for other providers, so their rendered
    orchestrator is byte-for-byte the 41dd69ac artifact (not just config data),
    except for the two coordinated version-metadata values and the #1255
    Extension-Hook capability delta.

    A provider that did not exist at the baseline commit has no baseline
    artifact to compare against (Hermes joins the registry in W0b), so the
    byte-identity contract cannot apply to it -- it is not a waiver of a
    comparison that could be made."""
    from scripts.lib.providers import load_providers_config

    if provider not in load_providers_config(baseline_root, None):
        pytest.skip(f"{provider} is not in the baseline {BASELINE} registry")
    now = _render_orchestrator(provider, tmp_path / "now", REPO_ROOT)
    base = _render_orchestrator(provider, tmp_path / "base", baseline_root)
    if provider == "Gemini":
        now = _strip_gemini_bookkeeping(now)
        base = _strip_gemini_bookkeeping(base)
    assert _normalize(now) == _normalize(base)


def test_baseline_other_providers_used_stale_form(baseline_root: Path, tmp_path: Path):
    """Guard the guard: the baseline really did carry the old form elsewhere."""
    base = _render_orchestrator("Claude", tmp_path / "claude-base", baseline_root)
    # The 41dd69ac baseline predates #1344: it still used the old task() /
    # run_in_background dispatch vocabulary that #1344 replaced.
    assert "run_in_background:" in base or "task(" in base


def test_neutralizer_only_drops_extension_hook_lines():
    """Negative probe: nothing but the #1255 hook line may be neutralized."""
    sample = (
        "---\nname: probe\n---\n"
        "\n"
        "> **Extension:** If `.claude/3-project/probe-ext.md` exists → read it.\n"
        "\n"
        "> **Note:** keep me verbatim\n"
        "dispatch: `task(subagent_type=\"orchestrator\")`\n"
    )
    assert _neutralize_extension_hook_lines(sample) == (
        "---\nname: probe\n---\n"
        "> **Note:** keep me verbatim\n"
        "dispatch: `task(subagent_type=\"orchestrator\")`\n"
    )

    # A hook line for another provider's project directory is not the #1255 delta.
    foreign = "> **Extension:** see `.gemini/3-project/probe-ext.md`\n"
    assert _neutralize_extension_hook_lines(foreign) == foreign

    # No hook line at all -> identity, so unrelated blank lines stay exact.
    plain = "---\nname: probe\n---\n\n\nbody\n"
    assert _neutralize_extension_hook_lines(plain) == plain


def test_model_value_neutralizer_is_exact():
    """Negative probe: only the value of a whole-line model key is masked."""
    sample = 'model: claude-sonnet-5-6\nmodel = "gpt-6.1-terra"\nmodel: a b\n'
    assert _neutralize_model_value(sample) == (
        'model: <MODEL_ID>\nmodel = "<MODEL_ID>"\nmodel: a b\n'
    )


def test_delivery_contract_pointer_neutralizer_is_exact():
    """Negative probe: only the exact #1400 pointer line is dropped."""
    sample = (
        "keep\n\n"
        "Delivery sequence and proof at the handoff boundary: Rule `delivery-contract`.\n"
        "tail\n"
    )
    assert _neutralize_delivery_contract_pointer(sample) == "keep\ntail\n"
    other = "keep\n\nDelivery sequence: Rule `something-else`.\n"
    assert _neutralize_delivery_contract_pointer(other) == other


def test_dispatch_verification_neutralizer_is_exact():
    """Negative probe: only the exact #1549 paragraph is dropped."""
    sample = "keep\n\n" + _DISPATCH_VERIFICATION_1549 + "\ntail\n"
    assert _neutralize_dispatch_verification(sample) == "keep\ntail\n"
    other = "keep\n\nDispatch verification: a shorter paraphrase.\n"
    assert _neutralize_dispatch_verification(other) == other


def test_model_range_paragraph_neutralizer_is_exact():
    """Negative probe: only the exact #960 §4 paragraph is dropped."""
    sample = "keep\n\n" + _MODEL_RANGE_PARAGRAPH_960 + "\ntail\n"
    assert _neutralize_model_range_paragraph(sample) == "keep\ntail\n"
    other = "keep\n\n**Model range (Taskgröße → Tier-Klammer):** a paraphrase.\n"
    assert _neutralize_model_range_paragraph(other) == other


def test_resume_section_neutralizer_is_exact():
    """Negative probe: only the §7a subsection (#1004 E) is dropped."""
    section = (
        "\n### 7a. Resume nach einer Welle (Teil E, #1004)\n"
        "\n"
        "Ein Turn, der mit `waiting` endet, nennt den offenen Plan-Task.\n"
    )
    sample = "keep\n" + section + "\n## 8. Reflection loop\ntail\n"
    assert _neutralize_resume_section(sample) == "keep\n\n## 8. Reflection loop\ntail\n"
    # A paraphrase keeps its place: only the exact heading + section is dropped.
    other = "keep\n### 7a. Resume (kurz)\n\n## 8. Reflection loop\n"
    assert _neutralize_resume_section(other) == other


def test_neutralizer_does_not_mask_dispatch_bytes(baseline_root: Path, tmp_path: Path):
    """The neutralizer must not hide a dispatch-vocabulary regression."""
    base = _normalize(_render_orchestrator("Claude", tmp_path / "b", baseline_root))
    now = _normalize(_render_orchestrator("Claude", tmp_path / "n", REPO_ROOT))
    # The dispatch-vocabulary substitution must not be neutralized away: swapping
    # background(agent= to subagent(agent= must remain visible after normalization.
    assert now.replace("background(agent=", "subagent(agent=") != now
    assert base.replace("background(agent=", "subagent(agent=") != base


def test_non_opencode_render_keeps_legacy_dispatch_vocabulary(tmp_path):
    """The PAL gate is closed for Claude: legacy dispatch survives verbatim."""
    claude = _render_orchestrator("Claude", tmp_path / "claude")
    assert "subagent(agent=" not in claude
    assert "background(agent=" in claude  # unchanged Claude PAL delegate syntax


def _declared_reject_call(provider: str) -> str:
    """The reject-call vocabulary this provider declares in config, else the default."""
    return ((_syntax().get(provider) or {}).get("dispatch_reject_call")
            or '`task(subagent_type="orchestrator")`')


def test_pal_dispatch_reject_call_is_gated():
    """New template text is a PAL key: the rendered reject call is the value the
    provider declares in `config/delegation-syntax.yaml` (`subagent` for
    Opencode, `delegate` for Hermes), never a hard-coded vocabulary."""
    from scripts.lib.delegation_syntax import DelegationSyntaxEngine

    engine = DelegationSyntaxEngine(config_dir=REPO_ROOT / "config")
    probe = "{{PAL_DISPATCH_REJECT_CALL}}"
    assert engine.apply(probe, "Opencode") == '`subagent(agent="orchestrator")`'
    for provider in _NON_OPENCODE_PROVIDERS:
        assert engine.apply(probe, provider) == _declared_reject_call(provider), provider


def test_pal_fail_closed_block_is_gated():
    """The fail-closed §11 rule renders only for the Opencode binding."""
    from scripts.lib.delegation_syntax import DelegationSyntaxEngine

    engine = DelegationSyntaxEngine(config_dir=REPO_ROOT / "config")
    probe = "{{#if PAL_FAIL_CLOSED_DISPATCH}}\nFAIL-CLOSED-RULE\n{{/if}}\n"
    assert "FAIL-CLOSED-RULE" in engine.apply(probe, "Opencode")
    for provider in _NON_OPENCODE_PROVIDERS:
        assert "FAIL-CLOSED-RULE" not in engine.apply(probe, provider), provider
