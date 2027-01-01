"""Trigger collision pairs of intent routing (IC-9, AC-22)."""
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))
if str(_ROOT) not in sys.path:
    sys.path.append(str(_ROOT))

from lib.consistency import routing_collisions as rc
from lib.consistency.report import Severity  # noqa: F401


def _model(**roles):
    """roles: name=[triggers] or name={routing fields}."""
    full = {name: {"routing": {"addressability": "keyword",
                               **(value if isinstance(value, dict) else {"triggers": value})}}
            for name, value in roles.items()}
    return SimpleNamespace(roles=full, targets=tuple(sorted(full)))


def _pipes(**signals):
    return {name: {"signal_keywords": value} for name, value in signals.items()}


@pytest.mark.parametrize("left,right,rule", [
    ("Docs", "docs", "exact"),
    ("docs", "sdk docs", "token"), ("OWASP.", "owasp check", "token"),
    ("design", "systemdesign", "substring"),
    ("doc", "docker", None), ("Bug melden", "Bug beheben", None),
])
def test_rules_between_every_kind_of_owner(left, right, rule):
    pairs = [
        rc.find_collisions(_model(a=[left], b=[right]), {}),
        rc.find_collisions(_model(a=[left]), _pipes(p=[right])),
        rc.find_collisions(_model(), _pipes(p=[left], q=[right])),
    ]
    assert [[c.rule for c in found] for found in pairs] == [[rule] if rule else []] * 3


def test_same_owner_and_name_only_roles_do_not_count():
    assert rc.find_collisions(_model(a=["docs", "sdk docs"]), {}) == []
    silent = _model(a=["docs"], b={"triggers": ["docs"], "addressability": "name_only"})
    assert rc.find_collisions(silent, {}) == []


def test_pair_text_is_sorted_and_independent_of_the_order():
    one = rc.find_collisions(_model(b=["Docs"], a=["docs"]), {})[0]
    assert one.pair == "a:docs ~ b:Docs"
    assert rc.find_collisions(_model(a=["docs"]), _pipes(p=["Docs"]))[0].pair == (
        "a:docs ~ pipeline:p:Docs")


def test_framework_comparison_is_fast_enough():
    from lib.routing_manifest import framework_routing_model

    started = time.monotonic()
    rc.find_collisions(framework_routing_model(_ROOT), {})
    assert time.monotonic() - started < 10   # guard against quadratic surprises, not a benchmark


def test_effective_signal_pipelines_matches_catalog_filter():
    from lib.active_set import compute_active_set
    from lib.pipelines import effective_signal_pipelines

    from scripts import gen_routing_llm_eval_catalog as gen

    config = gen.load_project_config(gen.DEFAULT_PROJECT_CONFIG)
    active = compute_active_set(config, _ROOT, _ROOT, warn_sink=[])
    assert effective_signal_pipelines(_ROOT, config, active) == (
        gen.filter_effective_pipelines(_ROOT, config))
