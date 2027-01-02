"""IC-19 active-set reference checks (Task 0b.3, AC-43)."""
import re
import sys
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib.active_set import compute_active_set  # noqa: E402
from lib.consistency import active_set_refs as asr  # noqa: E402
from lib.consistency.report import Severity  # noqa: E402
from tests.active_set_render import (  # noqa: E402
    sync_configs_parallel, synced_project, tiers_on_config)

_FIX = Path(__file__).resolve().parent / "fixtures" / "active-set"
_AC43_ROLES = ("senior-developer", "validator", "bug-feature-analyzer",
               "concept-specifier", "concept-reviewer", "ideation")
_PROVIDERS = ["Claude"]


@pytest.fixture(scope="module")
def synced(tmp_path_factory):
    """A fixture project synced once per session (shared, read-only)."""
    def _get(name):
        config = yaml.safe_load(
            (_FIX / name / ".meta-config" / "project.yaml").read_text(encoding="utf-8"))
        project = synced_project(tmp_path_factory, config)
        return project, compute_active_set(config, _ROOT, project)

    return _get


def test_p10_dangling_dispatch_covers_ac43_roles(synced):
    project, active = synced("p10")
    findings = asr.check_dangling_dispatch(project, _PROVIDERS, {}, active)
    # IC-18 no. 2 (pipeline drop) removed the pipeline dispatches of bug-feature-analyzer,
    # ideation and validator; IC-18 no. 5 (tier chain) the senior-developer and concept
    # dispatches; IC-18 no. 11 / IC-30 triage (Task 1.19) the documenter route to
    # knowledge-ingestor. The AC-43 roles are still inactive on p10 -- nothing dispatches them.
    assert set(_AC43_ROLES) <= set(active.known_roles) - set(active.roles)
    assert findings == []


def test_p10_dangling_mention_is_info(synced):
    project, active = synced("p10")
    findings = asr.check_dangling_mention(project, _PROVIDERS, {}, active)
    # #1083: body mentions stay INFO, frontmatter mentions are WARNING.
    body = [f for f in findings if f.check == "active-set.dangling-mention"]
    frontmatter = [f for f in findings
                   if f.check == "active-set.dangling-mention-frontmatter"]
    assert body and all(f.severity == Severity.INFO for f in body)
    assert all(f.severity == Severity.WARNING for f in frontmatter)
    pairs = {(f.file.rsplit("/", 1)[-1], f.message.split("'")[1]) for f in body}
    # Prose references (boundary lists, "Delegation (reference only)") are mentions.
    # #1441 batch 1 gates the code-reviewer -> validator and tester -> se-test-engineer
    # mentions; #778 F-2 removed the delegation block in release.md, so only the
    # developer -> validator pair remains (set equality so a re-appearing pair still fails).
    pinned = {("code-reviewer.md", "validator"), ("release.md", "validator"),
              ("developer.md", "validator"), ("tester.md", "se-test-engineer")}
    assert pinned & pairs == {("developer.md", "validator")}
    assert all("(" in f.message and "x," in f.message for f in body)  # count + first line


def test_p20_gate_dropped_reports_senior_developer(synced):
    project, active = synced("p20")
    findings = asr.check_gate_dropped(project, _PROVIDERS, {}, active)
    assert any(f.check == "active-set.gate-dropped" and "senior-developer" in f.message
               and "developer_tiers" in f.message for f in findings)
    assert all(f.severity == Severity.WARNING for f in findings)


def test_pall_unresolved_placeholder_extra_donts(synced):
    project, active = synced("pall")
    findings = asr.check_unresolved_placeholder(project, _PROVIDERS, {}, active)
    assert any(f.check == "active-set.unresolved-placeholder"
               and "{{EXTRA_DONTS}}" in f.message for f in findings)
    assert all(f.severity == Severity.WARNING for f in findings)


def test_unknown_role_in_allowlist(synced, tmp_path):
    project, active = synced("p10")
    scratch = tmp_path / "proj"
    (scratch / ".meta-config").mkdir(parents=True)
    (scratch / ".meta-config" / "project.yaml").write_text(
        "roles:\n- orchestrator\n- no-such-role\n", encoding="utf-8")
    findings = asr.check_unknown_role(scratch, _PROVIDERS, {}, active)
    assert [f.check for f in findings] == ["active-set.unknown-role"]
    assert "no-such-role" in findings[0].message
    assert asr.check_unknown_role(project, _PROVIDERS, {}, active) == []


def test_dangling_dispatch_is_error_level(synced, tmp_path):
    # Task 1.20 (AC-49): the check is ERROR from phase 1 on; mentions stay INFO.
    _, active = synced("p10")
    proj = _scratch(tmp_path, "Delegiere an `validator`.\nsee `validator`\n")
    found = asr.check_dangling_dispatch(proj, _PROVIDERS, {}, active)
    assert [(f.check, f.severity) for f in found] == [
        ("active-set.dangling-dispatch", Severity.ERROR)]
    assert all(f.severity == Severity.INFO
               for f in asr.check_dangling_mention(proj, _PROVIDERS, {}, active))


def test_missing_dispatch_pattern_is_reported_not_silent(synced, monkeypatch):
    project, active = synced("p10")
    monkeypatch.setattr(asr, "_dispatch_formats", lambda root, provider: [])
    findings = asr.check_dangling_dispatch(project, _PROVIDERS, {}, active)
    assert [f.check for f in findings] == ["active-set.dispatch-pattern-missing"]
    assert findings[0].severity == Severity.WARNING
    assert "Claude" in findings[0].message


def test_module_has_no_provider_branch_or_print():
    src = (_ROOT / "scripts" / "lib" / "consistency" / "active_set_refs.py").read_text(encoding="utf-8")
    assert "provider ==" not in src and "print(" not in src


# --- heuristics, allowlists, negatives -------------------------------------

def _scratch(tmp_path, body, name="x.md"):
    agents = tmp_path / ".claude" / "agents"
    agents.mkdir(parents=True)
    (agents / name).write_text(body, encoding="utf-8")
    return tmp_path


def _dangling_roles_of(findings):
    return sorted({f.message.split("'")[1] for f in findings})


def test_dispatch_to_active_role_is_not_a_finding(synced, tmp_path):
    _, active = synced("p10")
    proj = _scratch(tmp_path, 'background(agent="developer", prompt="x")\n'
                              "| Tier | When |\n|---|---|\n| `developer` | std |\n")
    assert asr.check_dangling_dispatch(proj, _PROVIDERS, {}, active) == []
    assert asr.check_dangling_mention(proj, _PROVIDERS, {}, active) == []


def test_arrow_and_conditional_are_not_dispatch(synced, tmp_path):
    _, active = synced("p10")
    proj = _scratch(tmp_path, "Boundary: DoD check -> `validator`\n"
                              "Condition evaluated by validator: ok\n")
    assert asr.check_dangling_dispatch(proj, _PROVIDERS, {}, active) == []
    assert _dangling_roles_of(asr.check_dangling_mention(proj, _PROVIDERS, {}, active)) == ["validator"]


def test_table_heuristic_positive_only_dispatch_columns(synced, tmp_path):
    _, active = synced("p10")
    proj = _scratch(tmp_path, "| Tier | When |\n|---|---|\n"
                              "| `senior-developer` | after `validator` fails |\n")
    found = asr.check_dangling_dispatch(proj, _PROVIDERS, {}, active)
    assert _dangling_roles_of(found) == ["senior-developer"]


def test_table_heuristic_boundary_no_dispatch_header(synced, tmp_path):
    _, active = synced("p10")
    proj = _scratch(tmp_path, "| Name | Notes |\n|---|---|\n| `senior-developer` | x |\n")
    assert asr.check_dangling_dispatch(proj, _PROVIDERS, {}, active) == []
    assert _dangling_roles_of(asr.check_dangling_mention(proj, _PROVIDERS, {}, active)) == ["senior-developer"]


def test_fanout_head_slots_are_matched(synced, tmp_path):
    _, active = synced("p10")
    proj = _scratch(tmp_path, 'FANOUT(3, validator):\n  - background(agent="ideation", prompt="x")\n')
    found = asr.check_dangling_dispatch(proj, _PROVIDERS, {}, active)
    assert _dangling_roles_of(found) == ["ideation", "validator"]


def test_placeholder_allow_suppresses(synced, tmp_path, monkeypatch):
    _, active = synced("p10")
    proj = _scratch(tmp_path, "{{FOO_BAR}} and {{BAZ}}\n")
    monkeypatch.setattr(asr, "_refs", lambda: {"placeholder_allow": ["{{FOO_BAR}}"]})
    found = asr.check_unresolved_placeholder(proj, _PROVIDERS, {}, active)
    assert [("{{BAZ}}" in f.message) for f in found] == [True]


def test_mention_allow_suppresses(synced, tmp_path, monkeypatch):
    _, active = synced("p10")
    proj = _scratch(tmp_path, "see `validator`\n")
    assert asr.check_dangling_mention(proj, _PROVIDERS, {}, active)
    monkeypatch.setattr(asr, "_refs", lambda: {"mention_allow": [".claude/agents/x.md"]})
    assert asr.check_dangling_mention(proj, _PROVIDERS, {}, active) == []


_SYNTAX = yaml.safe_load((_ROOT / "config" / "delegation-syntax.yaml").read_text(encoding="utf-8"))
_ALL_PROVIDERS = sorted(_SYNTAX["delegation_syntax"])


@pytest.mark.parametrize("provider", _ALL_PROVIDERS)
def test_every_provider_derives_a_dispatch_pattern(provider):
    fmts = asr._dispatch_formats(_ROOT, provider)
    pats = [asr._fmt_pattern(f, "validator") for f in fmts]
    assert fmts and all(pats), f"{provider}: formats {fmts}"


def test_non_dispatch_keys_conditional_item_is_unit_excluded(monkeypatch):
    monkeypatch.setattr(asr, "load_yaml_file", lambda path: {"delegation_syntax": {"P": {
        "pipeline_notation": {
            "task_fmt": "run({agent})",
            "conditional_item": "  - Condition evaluated by {agent}: {task}"}}}})
    assert asr._dispatch_formats(_ROOT, "P") == ["run({agent})"]
    pat = asr._fmt_pattern("run({agent})", "validator")
    assert pat.search("run(validator)")
    assert asr._NON_DISPATCH_KEYS == ("conditional",)


def test_conditional_line_yields_no_dispatch(synced, tmp_path):
    _, active = synced("p10")
    proj = _scratch(tmp_path, "  - Condition evaluated by validator: x\n")
    assert asr.check_dangling_dispatch(proj, _PROVIDERS, {}, active) == []


def test_phrase_patterns_positive():
    pats, invalid = asr._phrase_patterns("validator")
    assert invalid == []
    assert any(p.search("delegiere an validator") for p in pats)
    assert any(p.search("Hand off to the `validator`") for p in pats)
    assert not any(p.search("validator is nice") for p in pats)


def test_invalid_phrase_regex_is_surfaced(synced, tmp_path, monkeypatch):
    _, active = synced("p10")
    monkeypatch.setattr(asr, "_refs", lambda: {"dispatch_phrases": {"en": ["bad(", "route to"]}})
    proj = _scratch(tmp_path, "route to validator\n")
    found = asr.check_dangling_dispatch(proj, _PROVIDERS, {}, active)
    assert sorted((f.check, f.severity.value) for f in found) == [
        ("active-set.dangling-dispatch", Severity.ERROR.value),
        ("active-set.invalid-dispatch-phrase", Severity.WARNING.value)]


# --- Task 1.20 (AC-49): scan scope and fixture matrix x provider matrix --------

@pytest.mark.parametrize("rel", [
    ".claude/commands/x.md", ".claude/rules/x.md", ".claude/pipeline-details/x.md"])
def test_commands_rules_and_pipeline_details_are_scanned(synced, tmp_path, rel):
    _, active = synced("p10")
    target = tmp_path / rel
    target.parent.mkdir(parents=True)
    target.write_text("Delegiere an `validator`.\n", encoding="utf-8")
    found = asr.check_dangling_dispatch(tmp_path, _PROVIDERS, {}, active)
    assert [(f.file, f.severity) for f in found] == [(rel, Severity.ERROR)]


_PROVIDER_CFG = yaml.safe_load(
    (_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))["providers"]
_MATRIX_PROVIDERS = sorted(_PROVIDER_CFG)
_CAPS = yaml.safe_load(
    (_ROOT / "config" / "provider-capabilities.yaml").read_text(encoding="utf-8"))["capabilities"]

# Readers that truncate the shared ``AGENTS.md`` through a hard cap (AC-13).
# A fixture without a ``roles:`` allowlist renders every gate-enabled role,
# which grows that shared context past the strictest cap; its sync then aborts
# by design with ``context.over-hard-cap`` (Task 1.25; asserted in
# ``tests/test_dispatch_depth_and_hard_cap.py``). Such fixtures are synced over
# the uncapped providers only, so the hard-cap providers contribute no
# artifacts for them: their reference coverage comes solely from the
# allowlisted fixtures (p10/p20), not from pall/ha. The shared ``AGENTS.md``
# the all-roles fixtures do produce is still scanned once through the uncapped
# readers, so that content is covered — but not per hard-cap provider.
_SHARED_CONTEXT_HARD_CAP = {
    p for p in _MATRIX_PROVIDERS
    if _PROVIDER_CFG[p].get("context_file") == "AGENTS.md"
    and _CAPS.get(p, {}).get("context_hard_cap_bytes")}
_UNCAPPED_PROVIDERS = [p for p in _MATRIX_PROVIDERS if p not in _SHARED_CONTEXT_HARD_CAP]

# AC-49: mentions outside mention_allow must be 0 for these generated artifacts.
_MENTION_ZERO_PARTS = ("orchestrator", "pipeline-details", "commands", "prompts")


@pytest.fixture(scope="module")
def matrix(tmp_path_factory):
    """Each AC-49 fixture synced once with every registered provider (concurrently).

    Fixtures that share ``AGENTS.md`` can exceed a reader hard cap once the
    AGENTS.md sharer set grows (see ``_SHARED_CONTEXT_HARD_CAP``), so they are
    synced over ``_UNCAPPED_PROVIDERS`` instead.
    """
    names = ("p10", "p20", "pall", "ha", "pt")
    configs = {name: yaml.safe_load(
        (_FIX / name / ".meta-config" / "project.yaml").read_text(encoding="utf-8"))
        for name in names}
    root = tmp_path_factory.mktemp("matrix")
    allowlisted = {name: cfg for name, cfg in configs.items() if "roles" in cfg}
    all_roles = {name: cfg for name, cfg in configs.items() if "roles" not in cfg}
    # All fixtures use uncapped providers: adding another AGENTS.md sharer
    # (e.g. Hermes) can push even allowlisted fixtures over Codex's 32 KB
    # shared-context hard cap. Hard-cap providers keep reference coverage via
    # the uncapped readers that produce the same shared AGENTS.md content.
    projects = sync_configs_parallel(root, allowlisted, providers=_UNCAPPED_PROVIDERS)
    projects.update(sync_configs_parallel(root, all_roles, providers=_UNCAPPED_PROVIDERS))
    return {name: (projects[name], compute_active_set(configs[name], _ROOT, projects[name]))
            for name in names}


@pytest.mark.parametrize("name", ["p10", "p20", "pall", "ha", "pt"])
def test_ac49_no_dangling_dispatch_over_provider_matrix(matrix, name):
    project, active = matrix[name]
    found = asr.check_dangling_dispatch(project, _MATRIX_PROVIDERS, {}, active)
    assert found == [], "\n".join(f"{f.file}: {f.message}" for f in found)


def test_1071_inactive_principal_and_feedback_not_dispatched(matrix):
    # The dev tiers are on (junior+senior) but the base `developer`,
    # `principal-developer` and `feedback` are not in the allowlist: no
    # generated artifact may dispatch any of them.
    project, active = matrix["pt"]
    for role in ("developer", "principal-developer", "feedback"):
        assert role not in active.roles
    found = asr.check_dangling_dispatch(project, _MATRIX_PROVIDERS, {}, active)
    assert found == [], "\n".join(f"{f.file}: {f.message}" for f in found)


def test_1071_active_principal_row_still_rendered(tmp_path_factory):
    # Positive control: the gate must not hide the matrix when the roles ARE active.
    from lib.routing_manifest import framework_routing_model
    from lib.routing_selection import render_matrix

    project = synced_project(tmp_path_factory, tiers_on_config(), providers=["Claude"])
    text = (project / ".claude" / "agents" / "orchestrator.md").read_text(encoding="utf-8")
    assert render_matrix(framework_routing_model(_ROOT)) in text
    assert "| `principal-developer` |" not in text


def test_1071_active_feedback_row_still_rendered(tmp_path_factory):
    # Positive control for the #1071 `ROLE_FEEDBACK_ACTIVE` gate (meta-feedback).
    project = synced_project(tmp_path_factory, tiers_on_config(), providers=["Claude"])
    text = (project / ".claude" / "agents" / "meta-feedback.md").read_text(encoding="utf-8")
    assert "| `feedback` |" in text


# --- #1083: dangling role mentions in frontmatter are a WARNING --------------

def test_1083_frontmatter_mention_is_warning_body_is_info(synced, tmp_path):
    _, active = synced("p10")
    proj = _scratch(tmp_path, '---\ndescription: "see se-test-engineer"\n---\n'
                              "body mentions se-test-engineer\n")
    found = asr.check_dangling_mention(proj, _PROVIDERS, {}, active)
    by_check = {f.check: f for f in found}
    assert set(by_check) == {"active-set.dangling-mention-frontmatter",
                             "active-set.dangling-mention"}
    assert by_check["active-set.dangling-mention-frontmatter"].severity == Severity.WARNING
    assert by_check["active-set.dangling-mention"].severity == Severity.INFO


def test_1083_no_frontmatter_only_info(synced, tmp_path):
    _, active = synced("p10")
    proj = _scratch(tmp_path, "body mentions se-test-engineer\n")
    found = asr.check_dangling_mention(proj, _PROVIDERS, {}, active)
    assert [f.severity for f in found] == [Severity.INFO]


def test_1083_frontmatter_dispatch_phrase_is_metadata_not_a_dispatch(synced, tmp_path):
    # Decision D7: frontmatter is metadata. A dispatch-shaped phrase there is
    # neither a hard error (dispatch check) nor a body dispatch.
    _, active = synced("p10")
    proj = _scratch(tmp_path, '---\ndescription: "Hand off to validator"\n---\n'
                              "body names no inactive role\n")
    assert asr.check_dangling_dispatch(proj, _PROVIDERS, {}, active) == []
    fm = [f for f in asr.check_dangling_mention(proj, _PROVIDERS, {}, active)
          if f.check == asr.CHECK_DANGLING_MENTION_FM]
    assert fm == []


def test_1083_frontmatter_dispatch_phrase_stays_error(synced, tmp_path):
    _, active = synced("p10")
    proj = _scratch(tmp_path, '---\ndescription: "x"\n---\n'
                              'background(agent="validator", prompt="x")\n')
    assert [f.severity for f in asr.check_dangling_dispatch(proj, _PROVIDERS, {}, active)] == [
        Severity.ERROR]


def test_1083_templates_description_names_no_inactive_role():
    # Frontmatter conditionals are parser-risky (decision D7): the descriptions
    # name the sibling role neutrally instead of using a conditional block.
    for name in ("tester", "data-engineer"):
        text = (_ROOT / "agents" / "1-generic" / f"{name}.md").read_text(encoding="utf-8")
        desc = re.search(r'^description: "(.*)"$', text, re.M).group(1)
        assert "se-test-engineer" not in desc and "database-engineer" not in desc


# --- #1441: provenance entries are metadata, not role mentions ---------------

def test_provenance_scalar_frontmatter_is_not_a_mention(synced, tmp_path):
    # AC-1441.4: a one-line `based-on:`/`generated-from:` scalar names its source
    # role as metadata; it must not become a frontmatter WARNING.
    _, active = synced("p10")
    proj = _scratch(
        tmp_path,
        '---\nname: x\nbased-on: "1-generic/provider-expert.md@1.5.1"\n---\n'
        "body names no inactive role\n")
    found = asr.check_dangling_mention(proj, _PROVIDERS, {}, active)
    assert [f for f in found if f.check == asr.CHECK_DANGLING_MENTION_FM] == []
    assert found == []


@pytest.mark.parametrize("entry", [
    "generated-from: |\n  1-generic/provider-expert.md@1.5.1\n",
    "generated-from:\n  - 1-generic/provider-expert.md@1.5.1\n",
])
def test_provenance_block_scalar_and_list_are_not_mentions(synced, tmp_path, entry):
    # AC-1441.5: `|` block scalar and YAML list keep the whole block provenance.
    _, active = synced("p10")
    proj = _scratch(tmp_path, "---\nname: x\n" + entry + "---\n"
                              "body names no inactive role\n")
    found = asr.check_dangling_mention(proj, _PROVIDERS, {}, active)
    assert [f for f in found if f.check == asr.CHECK_DANGLING_MENTION_FM] == []
    assert found == []


def test_gemini_provenance_comment_is_skipped_but_prose_is_not(synced, tmp_path):
    # AC-1441.6: Gemini strips the frontmatter keys into a body comment; that line
    # is provenance, a prose line naming the same role stays exactly one INFO.
    _, active = synced("p10")
    proj = _scratch(
        tmp_path,
        "<!-- agent-meta-provenance: version=1.0.0 "
        "based-on=1-generic/provider-expert.md@1.5.1 -->\n"
        "The provider-expert keeps provider docs current.\n")
    body = [f for f in asr.check_dangling_mention(proj, _PROVIDERS, {}, active)
            if f.check == asr.CHECK_DANGLING_MENTION]
    assert len(body) == 1
    assert "provider-expert" in body[0].message
    assert body[0].message.endswith("first line 2)")


def test_provenance_block_and_body_mention_yield_one_body_finding(synced, tmp_path):
    # AC-1441.7: a provenance block plus a real body mention -> exactly one body
    # finding and no frontmatter finding.
    _, active = synced("p10")
    proj = _scratch(
        tmp_path,
        "---\nname: x\nbased-on: |\n  1-generic/provider-expert.md@1.5.1\n---\n"
        "Delegate provider questions to provider-expert.\n")
    found = asr.check_dangling_mention(proj, _PROVIDERS, {}, active)
    body = [f for f in found if f.check == asr.CHECK_DANGLING_MENTION]
    frontmatter = [f for f in found if f.check == asr.CHECK_DANGLING_MENTION_FM]
    assert len(body) == 1 and frontmatter == []
    assert "provider-expert" in body[0].message


def test_provenance_block_is_limited_to_frontmatter(synced, tmp_path):
    # Review edge (a): a body line that starts with `based-on:` is prose, not
    # provenance metadata; only the frontmatter region carries provenance.
    _, active = synced("p10")
    proj = _scratch(
        tmp_path,
        "---\nname: x\n---\n"
        "based-on: 1-generic/provider-expert.md@1.5.1\n")
    found = asr.check_dangling_mention(proj, _PROVIDERS, {}, active)
    body = [f for f in found if f.check == asr.CHECK_DANGLING_MENTION]
    assert len(body) == 1 and "provider-expert" in body[0].message


def test_provenance_block_scalar_treats_blank_line_as_continuation(synced, tmp_path):
    # Review edge (b): a blank line inside a `|` block scalar must not end the
    # provenance block; the indented continuation after it stays provenance.
    _, active = synced("p10")
    proj = _scratch(
        tmp_path,
        "---\nname: x\nbased-on: |\n"
        "  1-generic/provider-expert.md@1.5.1\n"
        "\n"
        "  1-generic/provider-expert.md@1.5.1\n"
        "---\nbody names no inactive role\n")
    found = asr.check_dangling_mention(proj, _PROVIDERS, {}, active)
    assert [f for f in found if f.check == asr.CHECK_DANGLING_MENTION_FM] == []
    assert found == []


def test_provenance_skip_is_key_and_line_scoped(synced, tmp_path):
    # The skip is not file-wide: a `description:` naming the same role still fires,
    # and a body mention on another line still fires.
    _, active = synced("p10")
    proj = _scratch(
        tmp_path,
        "---\nname: x\nbased-on: '1-generic/provider-expert.md@1.5.1'\n"
        'description: "see provider-expert"\n---\n'
        "Prose mention of provider-expert on line 6.\n")
    found = asr.check_dangling_mention(proj, _PROVIDERS, {}, active)
    fm = [f for f in found if f.check == asr.CHECK_DANGLING_MENTION_FM]
    body = [f for f in found if f.check == asr.CHECK_DANGLING_MENTION]
    assert len(fm) == 1 and "provider-expert" in fm[0].message
    assert len(body) == 1 and body[0].message.endswith("first line 6)")


# --- #1082: code spans/fences are documentation, not unresolved placeholders -

def test_1082_placeholder_in_inline_code_and_fence_is_not_flagged(synced, tmp_path):
    _, active = synced("p10")
    proj = _scratch(tmp_path, "use `{{VAR}}` as example\n```\n{{FLAG_A}}\n```\n``{{X_Y}}``\n")
    assert asr.check_unresolved_placeholder(proj, _PROVIDERS, {}, active) == []


def test_1082_plain_and_mixed_placeholders_still_flagged(synced, tmp_path):
    _, active = synced("p10")
    proj = _scratch(tmp_path, "plain {{FOO}} text\nmixed `{{BAR}}` and {{BAZ}}\n")
    found = asr.check_unresolved_placeholder(proj, _PROVIDERS, {}, active)
    assert sorted(f.message.split()[2] for f in found) == ["{{BAZ}}", "{{FOO}}"]


def test_1082_unclosed_fence_does_not_hide_the_rest(synced, tmp_path):
    # A stray ``` must not blind the check for the whole file.
    _, active = synced("p10")
    proj = _scratch(tmp_path, "text ``` stray\nplain {{FOO}}\n")
    found = asr.check_unresolved_placeholder(proj, _PROVIDERS, {}, active)
    assert [f.message.split()[2] for f in found] == ["{{FOO}}"]


# `pt` is deliberately NOT part of this parametrization: the shared pipeline block
# ("Review / Critic feedback") contains the English noun "feedback", which the
# mention heuristic reports as a role mention. That false positive predates B1 and
# lives in the pipeline source (scripts/lib/pipelines.py), not in the templates
# this task owns; it stays an INFO finding on `pt`.
@pytest.mark.parametrize("name", ["p10", "p20", "pall", "ha"])
def test_ac49_no_dangling_mention_in_orchestrator_pipelines_commands(matrix, name):
    project, active = matrix[name]
    found = [f for f in asr.check_dangling_mention(project, _MATRIX_PROVIDERS, {}, active)
             if any(part in f.file for part in _MENTION_ZERO_PARTS)]
    assert found == [], "\n".join(f"{f.file}: {f.message}" for f in found)


def test_selections_table_is_exempt_from_mention_scan_only(synced, tmp_path):
    """IC-12/AC-36: ``_selections.md`` lists inactive roles by design (INFO).

    The mention exemption is scoped to that exact generated file name and to
    the mention scan; a sibling pipeline-detail file still reports, and a
    dispatch-shaped line in ``_selections.md`` still raises ERROR.
    """
    _, active = synced("p10")
    details = tmp_path / ".claude" / "pipeline-details"
    details.mkdir(parents=True)
    (details / "_selections.md").write_text(
        "Hier nicht aktiv: validator, senior-developer\n", encoding="utf-8")
    (details / "other.md").write_text("see `validator`\n", encoding="utf-8")

    found = asr.check_dangling_mention(tmp_path, _PROVIDERS, {}, active)
    assert [(f.file, f.check) for f in found] == [
        (".claude/pipeline-details/other.md", "active-set.dangling-mention")]

    (details / "_selections.md").write_text("Delegiere an `validator`.\n",
                                            encoding="utf-8")
    dispatched = asr.check_dangling_dispatch(tmp_path, _PROVIDERS, {}, active)
    assert [(f.file, f.check) for f in dispatched] == [
        (".claude/pipeline-details/_selections.md", "active-set.dangling-dispatch")]


def test_unmanaged_user_command_is_not_scanned(synced, tmp_path):
    # Review fix: with a managed index present only sync-managed files are scanned,
    # so a user's own command can never make --doctor fail.
    _, active = synced("p10")
    commands = tmp_path / ".claude" / "commands"
    commands.mkdir(parents=True)
    (commands / "mine.md").write_text("Delegiere an `validator`.\n", encoding="utf-8")
    (commands / "managed.md").write_text("Delegiere an `validator`.\n", encoding="utf-8")
    (commands / ".agent-meta-managed").write_text("managed.md\n", encoding="utf-8")
    found = asr.check_dangling_dispatch(tmp_path, _PROVIDERS, {}, active)
    assert [f.file for f in found] == [".claude/commands/managed.md"]
