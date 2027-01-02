"""Routing collision lint on project fixtures and examples-language fallback log (AC-26, AC-63)."""
import sys
from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib.active_set import compute_active_set  # noqa: E402
from lib.consistency import routing_collisions as rc  # noqa: E402
from lib.delegation_table import _select_examples, get_routing_rules  # noqa: E402

_FIX = Path(__file__).resolve().parent / "fixtures" / "active-set"


def _project_state(name, all_gates=False):
    root = _FIX / name
    cfg = yaml.safe_load((root / ".meta-config" / "project.yaml").read_text(encoding="utf-8"))
    if all_gates:
        # The bare pall fixture leaves gated groups (SE, knowledge, developer
        # tiers) off; AC-63 needs every role active, so enable all gates in memory.
        known = sorted(compute_active_set(cfg, _ROOT, root).known_roles)
        cfg = dict(cfg, roles=known,
                   **{"systems-engineering": {"enabled": True},
                      "knowledge-engine": {"enabled": True}})
    return root, cfg, compute_active_set(cfg, _ROOT, root)


def _findings(name, *, all_gates=False, extra=None, surface="validate"):
    from lib.routing_manifest import resolve_routing_model

    root, cfg, active = _project_state(name, all_gates=all_gates)
    if extra:
        cfg = {**cfg, **extra}
    model = resolve_routing_model(_ROOT, root, cfg, active)
    return rc.project_collision_findings(_ROOT, cfg, model, active, surface=surface)


def test_all_roles_fixture_without_own_triggers_is_silent():
    for surface in ("validate", "sync", "admin"):
        assert _findings("pall", all_gates=True, surface=surface) == []


def test_p10_without_own_triggers_is_silent():
    assert _findings("p10") == []


def test_own_trigger_collision_is_reported_deterministically():
    from lib.routing_source import load_routed_roles

    own = load_routed_roles(_ROOT)["tester"]["routing"]["triggers"]
    extra = {"routing-overrides": {"roles": {"tester": {"triggers": [*own, "Bugfix"]}}}}
    a = _findings("p10", extra=extra)
    b = _findings("p10", extra=extra)
    assert [str(f) for f in a] == [str(f) for f in b]
    assert any(f.check == "routing.collision" and "developer" in f.message
               and "Bugfix" in f.message for f in a)


def test_language_fallback_is_logged_not_rendered():
    examples = {"Deutsch": ["a"], "English": ["b"]}
    sink: list = []
    assert _select_examples(examples, "Francais", role="r1", info_sink=sink) == ["a"]
    assert len(sink) == 1
    assert "routing.examples-language-fallback" in sink[0] and "r1" in sink[0]
    # no fallback, no log; render result identical with and without a sink
    sink.clear()
    assert _select_examples(examples, "English", role="r1", info_sink=sink) == ["b"]
    assert _select_examples(["x"], "Francais", role="r1", info_sink=sink) == ["x"]
    assert sink == []
    assert _select_examples(examples, "Francais") == ["a"]


def test_get_routing_rules_threads_info_sink(monkeypatch):
    import lib.delegation_table as dt
    real = dt.load_routed_roles

    def fake(root):
        roles = real(root)
        dev = dict(roles["developer"])
        dev["routing"] = {
            **(dev.get("routing") or {}),
            "triggers": ["k"],
            "examples": {"Deutsch": ["a"]},
        }
        return {**roles, "developer": dev}

    monkeypatch.setattr(dt, "load_routed_roles", fake)
    sink: list = []
    rules = get_routing_rules(_ROOT, {}, {}, language="English", info_sink=sink)
    assert any("routing.examples-language-fallback" in m and "developer" in m for m in sink)
    assert [r for r in rules["rules"] if r["agent"] == "developer"][0]["examples"] == ["a"]


def test_fallback_log_skips_empty_role_and_language_alias():
    examples = {"Deutsch": ["a"], "English": ["b"]}
    sink: list = []
    assert _select_examples(examples, "Francais", info_sink=sink) == ["a"]  # no role
    assert sink == []
    _select_examples(examples, "en", role="r1", info_sink=sink)  # alias of English
    assert sink == []
