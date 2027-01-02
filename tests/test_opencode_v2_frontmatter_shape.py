"""#1464 PR-2: the OpenCode v2 render carries the documented shape, values in the comment.

This module is the OpenCode counterpart of `tests/test_gemini_frontmatter_strip.py`
(#1418). It pins the three things #1464 actually changes:

1. **Shape (AC-4).** The v2 render carries only documented V2 keys. The
   bookkeeping keys `version` / `generated-from` / `prompt_mode` — and the two
   the builder silently dropped, `hint` / `based-on` — are gone from the
   frontmatter.
2. **Provenance (AC-5).** Exactly **one** `agent-meta-provenance` line carries
   those values. Not two: `strip_fields` has two consumers
   (`build_frontmatter`, then the v2 builder) and prepending both yielded one
   complete and one partial line before the guard landed (spec F1/N1).
3. **Surface scoping (AC-6 / AC-19 / R8).** The v1 surface stays byte-frozen,
   *including* its pre-existing double comment; and a block scalar (`hint: |`)
   cannot break the one-line comment.

   "Byte-frozen" here means the #1464 map does not reach v1 — it does **not**
   mean the orchestrator template body may not be edited. AC-6 is therefore
   guarded twice: a template-state digest (`_V1_ORCHESTRATOR_SHA256`, which
   moves on any legitimate body edit and must then be re-measured) and a
   mechanical map-independence test that answers the actual leak question.

Everything renders in-process through the real
`transform_agent_content_for_provider` — no subprocess, no `sync --init`, so the
test needs no CI workflow registration (spec N8).

Run: python -m pytest tests/test_opencode_v2_frontmatter_shape.py -q
"""
from __future__ import annotations

import copy
import hashlib
import re
import sys
from pathlib import Path

import pytest
import yaml

_TESTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TESTS_DIR.parent
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.agent_sync import (  # noqa: E402
    _agent_has_provenance,
    _agent_provenance_is_external_skill,
    compose_agent,
)
from lib.frontmatter import parse_frontmatter_text  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.provider_transform import transform_agent_content_for_provider  # noqa: E402
from lib.providers import _apply_surface_aux_selection, load_providers_config  # noqa: E402

_PROVIDER = "Opencode"
_PROVENANCE_PREFIX = "<!-- agent-meta-provenance:"

#: AC-4: every key the v2 render must NOT carry. `variant` is deliberately
#: absent — `surface-v2-fields` lists it, but the builder only ever emits it as
#: a `#variant` SUFFIX on the model id (`provider_transform.py:1483-1487`), so a
#: frontmatter key of that name would be a genuine bug, not an allowed one.
_FORBIDDEN_KEYS = (
    "version",
    "generated-from",
    "prompt_mode",
    "based-on",
    "hint",
    "permission",
    "tools",
    "temperature",
    "top_p",
    "disable",
    "maxSteps",
    "subagent",
    "prompt",
    "subagent_depth",
    "system",
)

#: AC-4: the documented V2 agent surface (S1, retrieved 2026-12-05) minus
#: `system` — the Markdown body IS the system prompt (S2), so it is a bug if it
#: ever appears as a frontmatter key (spec N5).
_ALLOWED_KEYS = frozenset({
    "name",
    "description",
    "mode",
    "model",
    "permissions",
    "steps",
    "hidden",
    "color",
    "disabled",
    "request",
})

#: AC-6: sha256 of the v1 `orchestrator` render at template version **8.15.0**.
#:
#: This is a *template-state* pin, not a leak detector. The v1 surface is frozen
#: by contract (spec E13, `config/ai-providers.yaml:434-438`/`:548-550`), but
#: "frozen" means "the #1464 map does not reach it" — it never meant "the
#: template body may not be edited". Any body edit to
#: `agents/1-generic/orchestrator.md` moves this digest, and that is expected.
#:
#: Re-measure history:
#: - `ea1fb9c5` (PR-1 base, `0fb82f57…`): the committed v1 state V0 measured.
#: - 8.12.8 (`a0588c47…`): orchestrator §7 gated steps 1/3/6 on
#:   `SUBAGENT_BACKGROUND_ALWAYS` (#1414/#1426 follow-up). The v1 render of
#:   OpenCode evaluates the `{{else}}` branch, so the v1 *text* is unchanged —
#:   only the raw conditional source plus the `version:` bump differ, because
#:   this helper calls `transform_agent_content_for_provider` directly and
#:   therefore never runs the variable-substitution stage. Measured on the
#:   branch: base render vs HEAD render differ by exactly those lines.
#: - #1176 waiting-handback contract (`f3cba321…`): the orchestrator §7
#:   barrier rules, the wait strategy and the output contract gained the
#:   `HANDOFF_STATE` text (spec
#:   `docs/specs/2026-12-08-orchestrator-handback-waiting-spec.md`). Same
#:   situation as 8.12.8: the v1 render evaluates the `{{else}}` branch, so
#:   only the raw conditional source differs, no version bump was made.
#: - 8.13.0 (`80c8b9b2…`): the #1176 rebaseline PR bumps the orchestrator
#:   version for the waiting-handback contract (8.12.8 -> 8.13.0, Minor:
#:   additive, capability-gated). Compared to the entry above this is the
#:   version pin only; the v1 render still evaluates the `{{else}}` branch.
#: - 8.13.1 (`a1113974…`): #1400 adds the unconditional `delivery-contract`
#:   pointer line in §12 and bumps the version (Patch). No conditional
#:   involved, so the v1 render moves with the line and the pin.
#: - 8.14.0 (`11225c76…`): #1337 approval delegation adds the
#:   `{{#if SPEC_PLAN_APPROVAL_DELEGATED}}` approve-gate text to the
#:   orchestrator template and bumps the version (Minor). The v1 render keeps
#:   the raw conditional source, so it moves with the block and the pin; the
#:   v2-strip-map independence guard below stays green (no map leakage).
#: - 8.15.0 (`aa4b8719…`): #1279 rewrites the checkpointing block (concrete
#:   `--checkpoint` BARRIER invocation, writer-responsibility table,
#:   `--progress-report` read command) and bumps the version (Minor). The v1
#:   render moves with the block and the pin; the v2-strip-map independence
#:   guard below stays green (no map leakage).
#: - 8.16.0 (`a9a8b3ff…`): OMR-08/OMR-10 add the §4a model-routing section to
#:   the orchestrator template and bump the version. The v1 render moves with
#:   the block and the pin; the v2-strip-map independence guard stays green (no
#:   map leakage).
#: - 8.17.0 (`2a0e43cb…`): #1113 adds the gated ask-user guide and the
#:   canonical `AskUserQuestion` frontmatter token to the orchestrator
#:   template and bumps the version (Minor). The v1 render moves with both;
#:   the v2-strip-map independence guard stays green (no map leakage).
#: - 8.18.0 (`c9ab79b7…`): #1549 adds the unconditional dispatch-verification
#:   paragraph to the orchestrator template and bumps the version (Patch).
#:   The v1 render moves with the paragraph and the pin; the v2-strip-map
#:   independence guard stays green (no map leakage).
#: - 8.19.0 (`985ca9bf…`): #960 adds the unconditional §4 model_range
#:   tier-bracket paragraph to the orchestrator template and bumps the version
#:   (Minor). The v1 render moves with the paragraph and the pin; the
#:   v2-strip-map independence guard stays green (no map leakage).
#: - 8.19.0 (`6f10e871…`): #783 adds the gated merge-policy block
#:   (`{{#if MERGE_GATE_ENABLED}}` / `{{MERGE_GATE_CLAIM}}`) to the
#:   orchestrator template without a version bump (the default render is
#:   unchanged). The v1 render keeps the raw conditional source, so it moves
#:   with the block and the pin; the v2-strip-map independence guard stays
#:   green (no map leakage).
#: - 8.20.0 (`2eff4d83…`): SPEC-delegation-first-orchestrator adds the gated
#:   §1a Direct-Read Policy and the §6 `Research Brief` format to the
#:   orchestrator template and bumps the version (Minor). The v1 render keeps
#:   the raw conditional source, so it moves with the blocks and the pin; the
#:   v2-strip-map independence guard stays green (no map leakage).
#: - 8.20.0 (`d1eb00d7…`): delegation-first follow-up guards the §1a role
#:   mapping behind the per-role ``ROLE_*_ACTIVE`` conditionals and prefixes
#:   the orchestrator-reference pointer with ``{{AGENT_META_REL_PATH}}`` (the
#:   default active render is unchanged apart from that path prefix). The v1
#:   render keeps the raw conditional source and moves with the pin; the
#:   v2-strip-map independence guard stays green (no map leakage).
#: - 8.21.0 (`b995ee5d…`): #1004 part E adds the gated §7a resume subsection
#:   (``SPEC_PLAN_WORKFLOW_ENABLED``) — including the second
#:   orchestrator-reference pointer, which carries the same
#:   ``{{AGENT_META_REL_PATH}}`` prefix required by the #932 invariant — and
#:   bumps the version (Minor). The v1 render keeps the raw conditional source
#:   and moves with the block and the pin; the v2-strip-map independence guard
#:   stays green (no map leakage).
#: - 8.21.0 (`07ff0562…`): #1697 stops emitting the blanket v1 ``read: allow``
#:   permission from the generated agent frontmatter (OpenCode's default allows
#:   reads while preserving the built-in ``*.env`` ask, and a blanket allow
#:   overrides the global isolation deny). The v1 orchestrator render loses its
#:   ``read: allow`` line and moves with the transform, not the template body;
#:   the v2-strip-map independence guard stays green (no map leakage).
#: - 8.22.0 (`307a297c…`): local model routing adds the default-ON §4b
#:   runtime local-delegation instructions, the unconditional D9 write
#:   verification and pointer, the default-on D11 spawn-limit block and tracker
#:   counters, the D9/D10/D11 recovery rows and the §11 local mention, and
#:   bumps the version (Minor). Batch 4 (PR #1783) refined the orchestrator
#:   template for idempotency, moving the v1 render; the v2-strip-map
#:   independence guard stays green (no map leakage).
#: - 8.23.0: #1773 adds the no-micro-spawn, reuse-known-facts, batching/dedup and
#:   boundary bullets to the §1a Direct-Read Policy and narrows the Glob/Grep
#:   heuristic; the v1 render moves with the pin; the v2-strip-map independence
#:   guard stays green (no map leakage).
#: - 8.24.0: #1674 refused-commit fallback adds the worker commit-refusal
#:   delegation to the §7 step-4 partial line and the refused-commit note to
#:   the direct-dispatch partial; the v1 render moves with the pin; the
#:   v2-strip-map independence guard stays green (no map leakage).
#: - 8.27.0: intent routing stage 1b (routing text, §3 match order, first
#:   examples only); the v1 render moves with the template, the v2-strip-map
#:   independence guard stays green (the v1 strip fields are identical with and
#:   without the v2 map).
#: - 8.25.0: #1767 native ask-user default generalizes the §11 question guide
#:   to every user question (Rule `ask-user-default`, canonical limits,
#:   one-shot fallback); the v1 render moves with the pin; the v2-strip-map
#:   independence guard stays green (no map leakage).
#: - 8.26.0: #1794 spec/plan pipeline guard adds the 6-step chain, review
#:   mandatory for M/L/XL, write-ban/materialization and the output-contract
#:   status fields to the orchestrator template (the write-denial HANDOFF_STATE
#:   literal is gated on SUBAGENT_BACKGROUND_DISPATCH so the foreground render
#:   contract holds); the v1 render moves with the pin; the v2-strip-map
#:   independence guard stays green (no map leakage).
#: - 8.27.0 (stage 6a, no version bump): the gated
#:   ``Direkte Reviews und Stages mit `Auswahl:` …`` pointer line in §3 moves
#:   the v1 render with the template; the v2-strip-map independence guard
#:   stays green (the v1 strip fields are identical with and without the v2
#:   map).
#: - 8.28.0 (stage 6b Task 6): the §4 manifest matrix/rating line replaces the
#:   tier table and task-size developer column; the v1 render moves with the
#:   template pins; the v2-strip-map independence guard stays green.
#:
#: The leak question is answered separately and mechanically by
#: `test_ac1464_6_v1_render_is_independent_of_the_v2_strip_map` — that test is
#: the AC-6/R3 guard, so a red digest here is not evidence of a leak.
_V1_ORCHESTRATOR_SHA256 = (
    "bcd47f03d9405ee9dcecb063ae0287cd86473487f62bca6dc6d739f7d93f5f9e"
)


def _providers(surface: str) -> dict:
    """Registry resolved for exactly one surface (project config reaches it)."""
    return load_providers_config(
        _REPO_ROOT,
        {"provider-options": {_PROVIDER: {"surface-version": surface}}},
    )


def _render(name: str, template: str, surface: str, tmp_path: Path) -> str:
    project = tmp_path / surface
    project.mkdir(parents=True, exist_ok=True)
    return transform_agent_content_for_provider(
        template, _PROVIDER, name, name, "Rendered description",
        f"1-generic/{name}.md@1.0.0",
        {"provider-options": {_PROVIDER: {"surface-version": surface}}},
        _REPO_ROOT, project, project / f"{name}.md", _providers(surface), SyncLog(),
    )


def _body_of(content: str) -> str:
    return content.split("---", 2)[2]


def _provenance_lines(body: str) -> list[str]:
    return [line for line in body.split("\n") if line.startswith(_PROVENANCE_PREFIX)]


def _template_frontmatter(template: str) -> dict:
    return yaml.safe_load(template.split("---", 2)[1]) or {}


def _source_templates() -> dict[str, str]:
    """Role -> composed template, the same way the sync composes it.

    A 2-platform override is not a standalone document: it declares
    `extends:` + `patches:` and `agent_sync.compose_agent` builds the real
    template (which strips those two composition keys,
    `frontmatter.py:609-611`). Rendering the raw override would leak
    `extends`/`patches` into the frontmatter and measure something the sync
    never emits.
    """
    templates: dict[str, str] = {}
    for layer in ("1-generic", "2-platform"):
        for path in sorted((_REPO_ROOT / "agents" / layer).glob("*.md")):
            if path.name.startswith("_"):
                continue
            content = path.read_text(encoding="utf-8")
            extends = _template_frontmatter(content).get("extends")
            if isinstance(extends, str) and extends:
                base_path = _REPO_ROOT / "agents" / extends
                if base_path.is_file():
                    content = compose_agent(base_path, content, SyncLog())
            templates[path.stem] = content
    return templates


_TEMPLATES = _source_templates()


# ---------------------------------------------------------------------------
# AC-4 — the documented V2 shape
# ---------------------------------------------------------------------------


def test_ac1464_4_v2_frontmatter_carries_no_bookkeeping_keys(tmp_path):
    """AC-4: no render keeps a bookkeeping or legacy key in its frontmatter."""
    offenders: dict[str, list[str]] = {}
    for name, template in _TEMPLATES.items():
        content = _render(name, template, "v2", tmp_path / name)
        frontmatter = parse_frontmatter_text(content)
        present = [key for key in _FORBIDDEN_KEYS if key in frontmatter]
        if present:
            offenders[name] = present
    assert not offenders, (
        "v2 renders still carry forbidden frontmatter keys "
        f"(key -> roles): {offenders}"
    )


def test_ac1464_4_v2_frontmatter_is_a_subset_of_the_documented_keys(tmp_path):
    """AC-4: an undocumented key must fail loudly (spec R1)."""
    offenders: dict[str, list[str]] = {}
    for name, template in _TEMPLATES.items():
        content = _render(name, template, "v2", tmp_path / name)
        keys = set(parse_frontmatter_text(content))
        unexpected = sorted(keys - _ALLOWED_KEYS)
        if unexpected:
            offenders[name] = unexpected
    assert not offenders, (
        "v2 render carries undocumented keys; document the key in S1 and add it "
        f"to the allow-list, or stop emitting it: {offenders}"
    )


# ---------------------------------------------------------------------------
# AC-5 — exactly one provenance line, carrying every stripped value
# ---------------------------------------------------------------------------


def test_ac1464_5_v2_body_has_exactly_one_provenance_line(tmp_path):
    """AC-5(a): the F1/N1 regression pin — one line, never two."""
    offenders: dict[str, int] = {}
    for name, template in _TEMPLATES.items():
        content = _render(name, template, "v2", tmp_path / name)
        count = len(_provenance_lines(_body_of(content)))
        if count != 1:
            offenders[name] = count
    assert not offenders, (
        "every v2 render must carry exactly ONE provenance line; "
        f"role -> line count: {offenders}"
    )


def test_ac1464_5_provenance_line_is_complete_and_closed(tmp_path):
    """AC-5(b)(e): the line closes `-->`, carries the values, precedes the body."""
    problems: dict[str, str] = {}
    for name, template in _TEMPLATES.items():
        content = _render(name, template, "v2", tmp_path / name)
        lines = _provenance_lines(_body_of(content))
        if not lines:
            problems[name] = "missing provenance line"
            continue
        line = lines[0]
        if not line.endswith("-->"):
            problems[name] = f"line does not close -->: {line[:80]}"
            continue
        for key in ("version=", "generated-from="):
            if key not in line:
                problems[name] = f"missing {key} in the provenance line"
        source = _template_frontmatter(template)
        for key in ("hint", "based-on", "prompt_mode"):
            if key in source and f"{key}=" not in line:
                problems[name] = f"template carries {key} but the comment omits it"
    assert not problems, problems


def test_ac1464_5_prompt_mode_appears_exactly_where_the_template_has_it(tmp_path):
    """AC-5(c): derived from the template, never a hard-coded count."""
    problems: dict[str, str] = {}
    for name, template in _TEMPLATES.items():
        content = _render(name, template, "v2", tmp_path / name)
        line = _provenance_lines(_body_of(content))[0]
        expected = "prompt_mode" in _template_frontmatter(template)
        if expected != ("prompt_mode=" in line):
            problems[name] = f"expected prompt_mode={expected}"
    assert not problems, problems


# ---------------------------------------------------------------------------
# AC-6 — v1 stays byte-frozen
# ---------------------------------------------------------------------------


def test_ac1464_6_v1_render_is_byte_frozen(tmp_path):
    """AC-6: the v1 render is pinned for the CURRENT template state (8.28.0).

    Read the failure message as two questions, in this order:

    1. **Did the template body change?** — the common case. The digest is a
       template-state pin; a §-text edit, a version bump or a new `{{#if}}`
       moves it and the pin must be re-measured (record why in
       `_V1_ORCHESTRATOR_SHA256`).
    2. **Did the map leak?** — answered by
       `test_ac1464_6_v1_render_is_independent_of_the_v2_strip_map`, never by
       this digest. A leak would mean the v2 provenance map changed how v1
       strips frontmatter, and that test compares the v1 strip set with and
       without the map.

    So a new digest here is NOT a leak claim. This test's job is to make a
    *silent* v1 change impossible, not to classify it.
    """
    template = _TEMPLATES["orchestrator"]
    content = _render("orchestrator", template, "v1", tmp_path / "orchestrator")
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if digest != _V1_ORCHESTRATOR_SHA256:
        declared = _template_frontmatter(template).get("version")
        # Distinguish the two causes instead of asserting one of them.
        strip_keys = _v1_strip_fields(with_map=True)
        map_leaked = strip_keys != _v1_strip_fields(with_map=False)
        if map_leaked:
            pytest.fail(
                "the #1464 v2 strip map LEAKED into the v1 surface: "
                f"v1 strip fields {strip_keys} differ from the map-free "
                f"{_v1_strip_fields(with_map=False)} (spec R3). "
                "Revert the map resolution for v1.")
        pytest.fail(
            "the v1 render changed because the TEMPLATE changed, not because "
            f"of map leakage. Template version is now {declared!r}; the v1 "
            "strip fields are identical with and without the v2 map "
            f"(resolved: {strip_keys}), so this is a legitimate body/pin move. "
            "Re-measure _V1_ORCHESTRATOR_SHA256 and record the reason there "
            f"(expected {_V1_ORCHESTRATOR_SHA256}, got {digest}).")
    assert digest == _V1_ORCHESTRATOR_SHA256


def _v1_strip_fields(*, with_map: bool) -> list[str]:
    """Resolved v1 ``frontmatter_strip_fields``, optionally with the map removed.

    Loads the *raw* registry (no project overrides) and runs the real
    ``_apply_surface_aux_selection`` on a copy, so the two runs differ only by
    the presence of ``surface-provenance-strip-fields``.
    """
    raw = yaml.safe_load(
        (_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))
    providers = copy.deepcopy(raw.get("providers", raw))
    entry = providers[_PROVIDER]
    entry["surface-version"] = "v1"
    if not with_map:
        entry["agent-transform"].pop("surface-provenance-strip-fields", None)
    _apply_surface_aux_selection(providers)
    return list(entry.get("frontmatter_strip_fields") or [])


def test_ac1464_6_v1_render_is_independent_of_the_v2_strip_map():
    """AC-6/R3: the real leak guard — the v2 map must not reach v1 at all.

    The frozen digest above cannot answer the leak question (a template edit
    moves it too). This test does: the v1 strip set is computed twice from the
    raw registry, with and without ``surface-provenance-strip-fields``. Identical
    results mean the map is surface-scoped as claimed; any difference means v1
    lost or gained strip keys and the map leaked.
    """
    with_map = _v1_strip_fields(with_map=True)
    without_map = _v1_strip_fields(with_map=False)
    assert with_map == without_map, (
        "the #1464 map must be v2-only: v1 strip fields resolve to "
        f"{with_map} with the map and {without_map} without it")

    # And the five #1464 keys are absent from v1 by construction, not by luck.
    provenance_keys = {"version", "hint", "prompt_mode", "generated-from", "based-on"}
    assert not (provenance_keys & set(with_map)), (
        "v1 must not strip #1464 provenance keys "
        f"(got {sorted(provenance_keys & set(with_map))})")


def test_ac1464_6_v1_keeps_its_pre_existing_double_comment(tmp_path):
    """AC-19 negative pin: v1 behaviour is UNCHANGED, including the double comment.

    On v1 the two strip consumers still both prepend a comment when
    `generated-from` is project-stripped (`provider_transform.py:1300-1301`).
    That is the pre-existing behaviour this change deliberately does NOT touch:
    v1 is byte-frozen, so "fixing" it would break the freeze.
    """
    template = _TEMPLATES["orchestrator"]
    project = tmp_path / "v1-double"
    project.mkdir(parents=True, exist_ok=True)
    content = transform_agent_content_for_provider(
        template, _PROVIDER, "orchestrator", "orchestrator", "Rendered description",
        "1-generic/orchestrator.md@1.0.0",
        {"provider-options": {_PROVIDER: {
            "surface-version": "v1",
            "frontmatter-strip-fields": ["version", "prompt_mode", "generated-from"],
        }}},
        _REPO_ROOT, project, project / "orchestrator.md", _providers("v1"), SyncLog(),
    )
    lines = _provenance_lines(_body_of(content))
    assert len(lines) == 2, (
        "v1 is frozen WITH its pre-existing double comment; the dedup guard is "
        f"v2-scoped (spec AC-19). Got {len(lines)} line(s):\n" + "\n".join(lines)
    )


# ---------------------------------------------------------------------------
# AC-19 — the project-side strip channel is healed on v2
# ---------------------------------------------------------------------------


def test_ac1464_19_project_strip_channel_heals_double_comment_on_v2(tmp_path):
    """AC-19: on v2 the same project channel yields exactly ONE line.

    This is the case the guard heals beyond the registry map: a consumer that
    strips through `provider-options.<P>.frontmatter-strip-fields` used to get
    two comment lines. The v2 builder now suppresses its own partial one.
    """
    template = _TEMPLATES["orchestrator"]
    project = tmp_path / "v2-project"
    project.mkdir(parents=True, exist_ok=True)
    content = transform_agent_content_for_provider(
        template, _PROVIDER, "orchestrator", "orchestrator", "Rendered description",
        "1-generic/orchestrator.md@1.0.0",
        {"provider-options": {_PROVIDER: {
            "surface-version": "v2",
            "frontmatter-strip-fields": ["version", "prompt_mode", "generated-from"],
        }}},
        _REPO_ROOT, project, project / "orchestrator.md", _providers("v2"), SyncLog(),
    )
    lines = _provenance_lines(_body_of(content))
    assert len(lines) == 1, (
        "the v2 guard must collapse the project-channel pair to one line; "
        f"got {len(lines)}:\n" + "\n".join(lines)
    )
    for key in ("version=", "generated-from="):
        assert key in lines[0], key


# ---------------------------------------------------------------------------
# R8 — a block scalar cannot break the single-line comment
# ---------------------------------------------------------------------------


def test_multiline_hint_yields_single_line_comment(tmp_path):
    """R8: `hint: |` must still produce exactly one commented line.

    Both real block scalars are the SE roles (`agents/1-generic/se-developer.md:5`,
    `se-junior-developer.md:5`), which are outside the active set today — the
    fixture keeps the case covered before someone activates them.
    """
    template = (
        "---\n"
        "name: template-se-developer\n"
        'version: "1.0.0"\n'
        "description: Rendered description\n"
        "hint: |\n"
        "  first line of the hint\n"
        "  second line of the hint\n"
        "prompt_mode: modern\n"
        "---\n"
        "\nBody content.\n"
    )
    content = _render("se-developer", template, "v2", tmp_path / "se")
    lines = _provenance_lines(_body_of(content))
    assert len(lines) == 1, (
        f"a multi-line hint must yield one provenance line; got {len(lines)}"
    )
    assert lines[0].endswith("-->"), lines[0]
    assert "first line of the hint" in lines[0]
    assert "second line of the hint" in lines[0]


# ---------------------------------------------------------------------------
# AC-15 — the provenance readers accept the comment-only render
# ---------------------------------------------------------------------------


def test_ac1464_15_provenance_readers_accept_v2_renders(tmp_path):
    """AC-15: both readers recognise a render that carries values only in the comment."""
    for name, template in _TEMPLATES.items():
        path = tmp_path / name / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        content = _render(name, template, "v2", tmp_path / name)
        path.write_text(content, encoding="utf-8")
        assert _agent_has_provenance(path, content), name


def test_ac1464_15_external_skill_reader_works_on_a_comment_only_render(tmp_path):
    """AC-15: an external-skill wrapper keeps its origin in the comment (#1418 pattern)."""
    template = "---\nname: some-skill\nversion: \"1.0.0\"\ndescription: d\n---\n\nBody.\n"
    project = tmp_path / "ext"
    project.mkdir(parents=True, exist_ok=True)
    content = transform_agent_content_for_provider(
        template, _PROVIDER, "some-skill", "some-skill", "d",
        "0-external/some-skill@abc123", {}, _REPO_ROOT, project,
        project / "some-skill.md", _providers("v2"), SyncLog(),
    )
    path = project / "some-skill.md"
    path.write_text(content, encoding="utf-8")
    frontmatter = parse_frontmatter_text(content)
    assert "generated-from" not in frontmatter
    assert _agent_has_provenance(path, content)
    assert _agent_provenance_is_external_skill(path, content)
