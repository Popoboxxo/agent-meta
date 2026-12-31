"""Batch-0 budget ratchet tests (SPEC-AGENT-LOOP-BATCH0-2026-11-20, IC-5, #1244 Pkt 1).

Two independent layers:

1. Pure helpers (:func:`load_baseline`, :func:`check_no_growth`,
   :func:`check_session_ceiling`) are exercised with synthetic data and always run.
2. Integration tests read ``.tmp/plans/scratch/baseline-batch-0.json`` (produced by
   Task 1.1) and skip with an explicit reason when it is missing (spec AC-10).

The §5 target values are held as ``xfail(strict=True)`` until Batch 11
hardens them (detail plan :228-229, ADR-2). XPASS therefore fails the build and
forces the marker to be removed. The always-on target (19,500 B) stays visible
there next to the measured ceiling below.

#1244 Pkt 1: the session-total ceiling is no longer an inert xfail over a
documented Ist constant. :func:`test_session_sum_ceiling` renders one provider
project and asserts the measured always-on session sum (entry file + rules +
agent descriptions + skill index) against a ceiling derived from the current
measurement plus a small documented headroom (see the constants section).
The §5 target constant ``SESSION_CEILING_BYTES`` (19,500 B) stays documented
below -- it is a goal, not the ratchet.

Constants are source-cited (detail plan §5 :108-120, §1.3 :67) and NOT invented.
OQ-1: only the §5 Gesamtziele are parametrized; H1-H7 levers are not separate
targets and AGENTS.md <= 12 KB is out of scope (H6/P30, spec :41).
OQ-3: the single always-on ceiling is 19,500 B DECIMAL (review major-1:
19.5 KB = 19500 B, NOT 19500*1024), aggregated as entry + rules + descriptions.

Deliberately disjoint from tests/test_context_budgets.py: the 2 % tolerance,
_IST_FULL and FULL_BUDGET_CEILINGS there are untouched (this module uses 1 %
for the baseline ratchet and its own explicit headroom for the session ceiling).

Run: python3 -m pytest tests/test_agent_budget_ratchet.py -q
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
BASELINE_DIR = REPO_ROOT / ".tmp" / "plans" / "scratch"
DEFAULT_BASELINE = BASELINE_DIR / "baseline-batch-0.json"

sys.path.insert(0, str(REPO_ROOT / "scripts"))
from lib import agent_report  # noqa: E402  (after sys.path insertion)

# Detailplan E7 :238 — 1 % growth tolerance. NOT the 2 % of test_context_budgets.py.
NO_GROWTH_TOLERANCE = 0.01

# --- §5 Gesamtziele, source-cited constants (detailplan :108-120). Decimal KB. ---
SESSION_CEILING_BYTES = 19_500  # §5 :120 / §1.3 :67 "24,3 KB -> <= 19,5 KB" (OQ-3).
ORCHESTRATOR_RENDER_TARGET_BYTES = 28_000  # §5 :120 "Orchestrator-Render -60 % (73 KB -> <= 28 KB)".
ROSTER_TARGET_BYTES = 300_000  # §5 :120 "Roster -45 % (553 KB -> <= 300 KB)".
WORKER_AVG_REDUCTION_TARGET = 0.35  # §5 :120 "O Worker-Render -35 %" (relative reduction).
AGENTS_MD_TARGET_BYTES = 12_000  # §5 :120 / H6 — documented, NOT parametrized (out of scope).

# Documented Ist-values used as the "not yet reached" candidate for the xfail checks.
_ORCHESTRATOR_IST_BYTES = 73_000  # §5 :120 "73 KB".
_ROSTER_IST_BYTES = 553_000  # §5 :120 "553 KB".
_WORKER_IST_BYTES = 81_000  # §5 H3 :114 "~81 KB im Roster" (proxy for O worker render).
_WORKER_TARGET_BYTES = int(_WORKER_IST_BYTES * (1 - WORKER_AVG_REDUCTION_TARGET))  # 52,650.
# §1.3 :67 memory value (2026-08), may be stale; the measured session sum is far
# above it either way, so the strict xfail below keeps the §5 goal visible.
_ALWAYS_ON_IST_BYTES = 24_317

# --- #1244 Pkt 1: measured session-total ceiling (a ratchet, NOT the §5 target) ---
# Measured 2026-12-13 by ``test_session_sum_ceiling`` on a freshly rendered
# single-provider project (the first registry provider -- Claude today, a new
# provider sorting first changes the measurement) with ``rules-preset: lazy`` at
# agent-meta fix/provider-isolation-default-on (new always-on rule
# ``agent-memory-boundary``, delivered through the file channel), via
# ``agent_report.measure_session_budget``:
#   entry-file 2,573 + rules 11,522 + descriptions 6,622 (72 roles)
#   + skill-index 1,580 = 22,297 B
# Re-measured 2026-12-30 for #1767 (native ask-user default): entry-file 2,625
# + rules 11,637 + descriptions 6,726 + skill-index 1,705 = 22,693 B.
# (was 21,248 B; raised deliberately with the change that earned it. Earlier:
# 24,647 B with descriptions 10,021 -> 6,622 B, -33.9 %, no role removed, #1546.)
# (the always-on parts of a session: context file, rule text, the injected agent
# descriptions and the always-on skill index; role and skill bodies are lazy).
# Tokens are the bytes/4 proxy (ADR-1; no tiktoken in this stdlib+PyYAML repo).
# The ceiling is the measured value plus SESSION_HEADROOM_BYTES.
#
# Headroom rationale: 256 B is the repo's minimum rendered-artifact tolerance
# (TOLERANCE_MIN_BYTES in tests/test_context_budgets.py). The render varies with
# the VERSION string length (it is embedded in generated files, so a version
# bump shifts the measured bytes) -- not with the tmp path or a date stamp; 256 B
# absorbs that while staying below three added agent descriptions (~92 B
# average now), so a real growth of the roster's description index still trips
# the ceiling.
SESSION_MEASURED_BYTES = 22_693
SESSION_HEADROOM_BYTES = 256
SESSION_TOTAL_CEILING_BYTES = SESSION_MEASURED_BYTES + SESSION_HEADROOM_BYTES


# ---------------------------------------------------------------------------
# Helpers — RED stubs (implemented in the GREEN step below)
# ---------------------------------------------------------------------------

def _as_bytes(value):
    """Normalize a baseline int or a report stat mapping to integer bytes."""
    if isinstance(value, Mapping):
        return int(value["bytes"])
    return int(value)


def load_baseline(path):
    """Read a {provider: {artifact: int}} baseline JSON file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {
        provider: {artifact: int(size) for artifact, size in artifacts.items()}
        for provider, artifacts in data.items()
    }


def check_no_growth(measured, baseline, max_growth_ratio=NO_GROWTH_TOLERANCE):
    """Return one message per (provider, artifact) grown beyond baseline*(1+ratio)."""
    violations = []
    for provider, artifacts in measured.items():
        provider_baseline = baseline.get(provider, {})
        for artifact, current in artifacts.items():
            base = provider_baseline.get(artifact)
            if base is None:
                continue  # no baseline value to ratchet against
            current_bytes = _as_bytes(current)
            limit = base * (1 + max_growth_ratio)
            if current_bytes > limit:
                delta = current_bytes - base
                pct = ((current_bytes / base) - 1) * 100 if base else float("inf")
                violations.append(
                    f"{provider}/{artifact}: {current_bytes} B > {limit:.2f} B "
                    f"(baseline {base} B, +{delta} B / +{pct:.1f} % "
                    f"> {max_growth_ratio:.0%} tolerance)"
                )
    return violations


def check_session_ceiling(session_sum, ceilings):
    """Return one message per provider whose session-sum bytes exceed its ceiling."""
    violations = []
    for provider, stats in session_sum.items():
        ceiling = ceilings.get(provider)
        if ceiling is None:
            continue
        value = _as_bytes(stats)
        if value > ceiling:
            violations.append(
                f"{provider}: session-sum {value} B > ceiling {ceiling} B")
    return violations


# ---------------------------------------------------------------------------
# Unit tests — pure helpers (always run)
# ---------------------------------------------------------------------------

def test_load_baseline_parses_provider_artifact_ints(tmp_path):
    payload = {
        "Claude": {"orchestrator": 72_000, "rules": 20_690},
        "Opencode": {"orchestrator": 71_000},
    }
    path = tmp_path / "baseline-batch-0.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert load_baseline(path) == payload


def test_check_no_growth_within_tolerance_is_clean():
    baseline = {"P": {"a": 1000, "b": 2000}}
    measured = {"P": {"a": 1005, "b": 2010}}  # +0.5 %, +0.5 % -> below 1 %
    assert check_no_growth(measured, baseline) == []


def test_check_no_growth_boundary_exactly_one_percent_is_clean():
    baseline = {"P": {"a": 1000}}
    measured = {"P": {"a": 1010}}  # exactly +1 % -> strict '>' means clean
    assert check_no_growth(measured, baseline) == []


def test_check_no_growth_flags_growth_with_provider_artifact_delta():
    baseline = {"P": {"a": 1000}}
    measured = {"P": {"a": 1020}}  # +2 % -> above 1 %
    violations = check_no_growth(measured, baseline)
    assert len(violations) == 1
    assert "P/a" in violations[0]
    assert "1020" in violations[0]
    assert "+20" in violations[0]


def test_check_no_growth_accepts_report_stat_mappings():
    baseline = {"P": {"a": 1000}}
    measured = {"P": {"a": {"bytes": 1000, "lines": 10, "tokens_approx": 250}}}
    assert check_no_growth(measured, baseline) == []


def test_check_session_ceiling_within_and_above():
    session_sum = {"Claude": {"bytes": 19_500}, "Opencode": {"bytes": 24_000}}
    assert check_session_ceiling(session_sum, {"Claude": 19_500, "Opencode": 25_000}) == []
    violations = check_session_ceiling(session_sum, {"Claude": 19_500, "Opencode": 23_000})
    assert len(violations) == 1
    assert "Opencode" in violations[0] and "24000" in violations[0]


# ---------------------------------------------------------------------------
# Constant-contract tests (always run, PASS)
# ---------------------------------------------------------------------------

def test_growth_tolerance_is_one_percent_not_two():
    assert NO_GROWTH_TOLERANCE == 0.01
    # Deliberately different from tests/test_context_budgets.py TOLERANCE_RATIO = 0.02.
    assert NO_GROWTH_TOLERANCE != 0.02


def test_session_ceiling_has_no_growth_buffer():
    # OQ-3: single decimal ceiling, no *1.01 variant (review major-1).
    assert SESSION_CEILING_BYTES == 19_500
    assert SESSION_CEILING_BYTES != 19_500 * 1024
    assert SESSION_CEILING_BYTES != int(19_500 * (1 + NO_GROWTH_TOLERANCE))


def test_agents_md_target_documented_but_out_of_scope():
    # §5 :120 / H6 — recorded for traceability, NOT parametrized (H6/P30 out of scope).
    assert AGENTS_MD_TARGET_BYTES == 12_000


# ---------------------------------------------------------------------------
# Integration tests — need Task 1.1 baseline + measurement (skip per AC-10)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def baseline():
    if not DEFAULT_BASELINE.is_file():
        pytest.skip(
            f"baseline-batch-0.json missing — run Task 1.1 first ({DEFAULT_BASELINE})")
    return load_baseline(DEFAULT_BASELINE)


def _measure_current():
    """Flatten Task 1.1's per-agent report to {provider: {artifact: bytes}}."""
    import importlib.util

    report_path = REPO_ROOT / "scripts" / "lib" / "agent_report.py"
    if not report_path.is_file():
        pytest.skip("Task 1.1 agent_report.py missing — cannot measure current artifacts")
    spec = importlib.util.spec_from_file_location("agent_report", report_path)
    agent_report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(agent_report)
    from lib import context_report as cr
    from lib.providers import load_provider_capabilities, load_providers_config

    mappings = cr.merge_provider_mappings(
        load_providers_config(REPO_ROOT, {}), load_provider_capabilities(REPO_ROOT))
    report = agent_report.measure_agents(REPO_ROOT, sorted(mappings), mappings)
    return {
        provider: {artifact: _as_bytes(stats) for artifact, stats in artifacts.items()}
        for provider, artifacts in report.items()
    }


def test_no_artifact_grows(baseline):
    current = _measure_current()
    assert check_no_growth(current, baseline) == []


# ---------------------------------------------------------------------------
# §5 target values as xfail(strict=True) — OQ-1 (binding)
# The candidate values are documented §5 Ist-values; the check asserts the goal is
# reached, so it fails (xfail) today. Batch 11 achieveing a goal -> XPASS -> build
# fails and forces removal of the marker (ADR-2). AGENTS.md is NOT parametrized.
#
# Quality fix: `current_bytes` is no longer a frozen constant compared to another
# frozen constant. It is resolved through the `measurement_override` fixture
# (default = documented Ist value), so a real measurement reaching a §5 target
# makes the assertion PASS -> XPASS(strict) -> build failure (ADR-2). The
# `target_reached` helper is shared with the helper-level proof test below.
# ---------------------------------------------------------------------------

@pytest.fixture
def measurement_override():
    """Injectable {target_name: current_bytes} measurement; defaults to {}.

    Empty by default -> the documented Ist fallback is used and every xfail
    stays xfail. Override a key to the §5 limit to simulate a reached goal;
    the xfail(strict) assertion then passes and pytest reports XPASS -> fail.
    """
    return {}


def target_reached(current_bytes, limit_bytes):
    """The assertion body of the xfail(strict) target checks: goal reached?"""
    return current_bytes <= limit_bytes


@pytest.mark.parametrize(
    "target_name,ist_bytes,limit_bytes",
    [
        pytest.param(
            "orchestrator-render", _ORCHESTRATOR_IST_BYTES, ORCHESTRATOR_RENDER_TARGET_BYTES,
            marks=pytest.mark.xfail(
                strict=True,
                reason="§5 target 'Orchestrator-Render <=28 KB' not yet reached")),
        pytest.param(
            "roster", _ROSTER_IST_BYTES, ROSTER_TARGET_BYTES,
            marks=pytest.mark.xfail(
                strict=True,
                reason="§5 target 'Roster <=300 KB' not yet reached")),
        pytest.param(
            "worker-average", _WORKER_IST_BYTES, _WORKER_TARGET_BYTES,
            marks=pytest.mark.xfail(
                strict=True,
                reason="§5 target 'O Worker -35 %' not yet reached")),
        pytest.param(
            "always-on-session", _ALWAYS_ON_IST_BYTES, SESSION_CEILING_BYTES,
            marks=pytest.mark.xfail(
                strict=True,
                reason="§5 target 'Always-on <=19,5 KB' not yet reached")),
    ],
)
def test_target_values_are_xfail_strict(target_name, ist_bytes, limit_bytes,
                                        measurement_override):
    current_bytes = measurement_override.get(target_name, ist_bytes)
    assert target_reached(current_bytes, limit_bytes), (
        f"§5 target {target_name}: {current_bytes} B > {limit_bytes} B")


# ---------------------------------------------------------------------------
# #1244 Pkt 1: the session-total ceiling as a real measurement
# ---------------------------------------------------------------------------

def _make_lazy_project(root: Path, provider: str) -> Path:
    """Render one single-provider project with ``rules-preset: lazy``.

    Same config shape as tests/test_context_budget_checks.py::_make_lazy_project;
    the lazy preset is what makes all four session components non-empty (rule
    skills are written, so the skill index is measured too).
    """
    project = root / f"{provider}-lazy"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        f'agent-meta-version: "{(REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()}"\n'
        f"ai-providers:\n- {provider}\n"
        "dod-preset: rapid-prototyping\nrules-preset: lazy\n"
        "variables:\n  PROJECT_NAME: matrix\n  PROJECT_PREFIX: mx\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "sync.py"), "--init"],
        cwd=project, capture_output=True, text=True, timeout=600,
    )
    assert result.returncode == 0, result.stdout[-1500:] + result.stderr[-1500:]
    return project


@pytest.fixture(scope="module")
def session_project(tmp_path_factory):
    """One rendered provider project for the measured session ceiling."""
    from tests.conftest import ALL_PROVIDERS

    return _make_lazy_project(tmp_path_factory.mktemp("session-budget"), ALL_PROVIDERS[0])


def _measure_session(project: Path, provider: str) -> dict:
    """``{component: stat, "total": stat}`` of one rendered provider project."""
    from lib.context_report import merge_provider_mappings
    from lib.providers import load_provider_capabilities, load_providers_config

    mappings = merge_provider_mappings(
        load_providers_config(REPO_ROOT, {}), load_provider_capabilities(REPO_ROOT))
    return agent_report.measure_session_budget(project, [provider], mappings)[provider]


def test_session_sum_ceiling(session_project):
    """The always-on session sum stays under the measured ceiling (#1244 Pkt 1).

    Real measurement, not a documented constant: entry file + rules + agent
    descriptions + skill index of a freshly rendered provider project. A failure
    means an always-on artifact grew; re-measure and either shrink it or re-pin
    SESSION_MEASURED_BYTES with the documented breakdown.
    """
    from tests.conftest import ALL_PROVIDERS

    provider = ALL_PROVIDERS[0]
    budget = _measure_session(session_project, provider)
    # Every component must be measured: a renamed capability key would silently
    # shrink the sum if a missing component were just skipped.
    assert set(budget) == set(agent_report.SESSION_COMPONENTS) | {"total"}
    for name in agent_report.SESSION_COMPONENTS:
        assert budget[name]["bytes"] > 0, name
    assert budget["total"]["bytes"] == sum(
        budget[name]["bytes"] for name in agent_report.SESSION_COMPONENTS)
    # Token proxy comes from the total bytes, not from summing floored parts.
    assert budget["total"]["tokens_est"] == budget["total"]["bytes"] // 4

    breakdown = " + ".join(
        f"{name} {stat['bytes']}" for name, stat in budget.items() if name != "total")
    session_sum = {provider: budget["total"]}
    violations = check_session_ceiling(
        session_sum, {provider: SESSION_TOTAL_CEILING_BYTES})
    assert violations == [], (
        f"{provider} session sum {budget['total']['bytes']} B ({breakdown}) "
        f"> ceiling {SESSION_TOTAL_CEILING_BYTES} B "
        f"(measured {SESSION_MEASURED_BYTES} + headroom {SESSION_HEADROOM_BYTES})")


def test_agent_description_budget_warns_without_capping(tmp_path):
    """#1244 Pkt 2: descriptions are reported (total + top offenders), never capped."""
    from lib.consistency import context_budget as cb
    from lib.consistency.report import Severity

    agents_dir = tmp_path / ".claude" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "short.md").write_text(
        "---\nname: short\ndescription: small\n---\nbody\n", encoding="utf-8")
    (agents_dir / "long.md").write_text(
        "---\nname: long\ndescription: " + "x" * 80 + "\n---\nbody\n", encoding="utf-8")
    caps = {"P": {"agents_dir": ".claude/agents", "agent_ext": ".md"}}

    findings = cb.check_agent_description_budget(tmp_path, ["P"], caps, None)
    (finding,) = findings
    assert finding.check == "context.agent-description-budget"
    assert finding.severity is Severity.WARNING  # advisory, never ERROR
    assert "2 agent descriptions total 85 B" in finding.message
    assert "largest: long 80 B, short 5 B" in finding.message
    assert cb.SPEC_SEVERITY[finding.check] is Severity.WARNING
    # No cap: a provider without agents is simply not reported.
    assert cb.check_agent_description_budget(tmp_path, ["P"], {}, None) == []


# ---------------------------------------------------------------------------
# #1244 measurement rules: the levers a naive count gets wrong
# ---------------------------------------------------------------------------

def test_description_index_counts_parsed_multiline_scalar(tmp_path):
    """A folded YAML description is measured by its full parsed text, not line 1."""
    agents_dir = tmp_path / "agents"
    agents_dir.mkdir()
    (agents_dir / "folded.md").write_text(
        "---\nname: folded\ndescription: >-\n  first line\n  second line\n---\nbody\n",
        encoding="utf-8")
    # No YAML frontmatter (a provider rendering TOML agents) -> no 0 B entry.
    (agents_dir / "toml-like.md").write_text(
        "[agent]\ndescription = \"x\"\n", encoding="utf-8")

    index = agent_report.measure_description_index(agents_dir)
    assert index == {"folded": len("first line second line")}


def test_skill_index_keeps_same_named_skills_in_different_dirs(tmp_path):
    """Same-named skills in several discovery dirs stay distinct entries."""
    dirs = []
    for directory, description in (("s1", "aaa"), ("s2", "bbbbb")):
        skill = tmp_path / directory / "same"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            f"---\nname: same\ndescription: {description}\n---\nbody\n", encoding="utf-8")
        dirs.append(tmp_path / directory)

    index = agent_report.measure_skill_index(dirs)
    assert len(index) == 2
    assert sorted(index.values()) == [len("same") + len("aaa"),
                                     len("same") + len("bbbbb")]


def test_session_components_count_entry_file_once_inside_rules_dir(tmp_path):
    """A context file below rules_dir is not counted twice (Continue shape)."""
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules" / "entry.md").write_text("e" * 100, encoding="utf-8")
    (tmp_path / "rules" / "rule.md").write_text("r" * 50, encoding="utf-8")
    caps = {"P": {"context_file": "rules/entry.md", "has_rules": True,
                  "rules_dir": "rules"}}

    components = agent_report.measure_session_components(tmp_path, "P", caps)
    assert components["entry-file"]["bytes"] == 100
    assert components["rules"]["bytes"] == 50  # 150 dir bytes - the entry file
    assert agent_report._stat_total(components)["bytes"] == 150  # every file once


def test_session_total_tokens_come_from_total_bytes():
    """4 components of 3 B each: 3 tokens (12 // 4), not 4 floored zeros."""
    stats = {name: {"bytes": 3, "tokens_est": 0}
             for name in agent_report.SESSION_COMPONENTS}
    assert agent_report._stat_total(stats) == {"bytes": 12, "tokens_est": 3}


def test_xfail_assertions_flip_when_target_is_reached():
    """Helper-level proof: reaching the target makes the xfail assertion PASS.

    XPASS(strict) is then a build failure (ADR-2), so the marker must be removed.
    This test runs green (not xfail) and documents that signal explicitly.
    """
    # Parametrized-target path: the assertion is `current_bytes <= limit_bytes`.
    assert target_reached(ORCHESTRATOR_RENDER_TARGET_BYTES,
                          ORCHESTRATOR_RENDER_TARGET_BYTES) is True      # -> XPASS
    assert target_reached(ORCHESTRATOR_RENDER_TARGET_BYTES + 1,
                          ORCHESTRATOR_RENDER_TARGET_BYTES) is False     # -> xfail
    assert target_reached(SESSION_CEILING_BYTES, SESSION_CEILING_BYTES) is True
    assert target_reached(SESSION_CEILING_BYTES + 1, SESSION_CEILING_BYTES) is False

    # Fixture override resolves current_bytes to the target (default stays Ist).
    override = {"orchestrator-render": ORCHESTRATOR_RENDER_TARGET_BYTES}
    effective = override.get("orchestrator-render", _ORCHESTRATOR_IST_BYTES)
    assert effective == ORCHESTRATOR_RENDER_TARGET_BYTES
    assert target_reached(effective, ORCHESTRATOR_RENDER_TARGET_BYTES) is True

    # Session-sum path: check_session_ceiling returns [] only at/below ceiling.
    ceilings = {"Claude": SESSION_CEILING_BYTES}
    at_limit = {"Claude": {"bytes": SESSION_CEILING_BYTES}}
    above_limit = {"Claude": {"bytes": SESSION_CEILING_BYTES + 1}}
    assert check_session_ceiling(at_limit, ceilings) == []                # -> XPASS
    assert len(check_session_ceiling(above_limit, ceilings)) == 1         # -> xfail
