"""Red-first regression tests for issue #1593 (error-handling cluster), WP-B2.

Findings in ``scripts/run_role_routing_eval.py``:

1. missing/duplicate case ids silently overwrite outcomes
2. ``inactive_role_dispatch`` was hard-coded to 0.0
3. missing metric values were filled with 0.0 in ``build_baseline``
4. ``validate_skip_record`` was defined but never called
5. ``_shell`` fell back to ``sh`` for bash wrapper scripts
6. ``_tmp_sink_env`` hard-coded ``_REPO_ROOT`` instead of an injected root
7. blind ``except Exception`` turned programming errors into a model miss

Run: python3 -m pytest tests/test_error_handling_1593_b2_eval.py -q
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from scripts import run_role_routing_eval as runner  # noqa: E402
from scripts.lib import eval_gate  # noqa: E402

_CASES = [
    {
        "id": "c-one",
        "role": "developer",
        "lang": "de",
        "task": "Fix it.",
        "expected": {"target": "developer", "tier_escalation": False},
    },
    {
        "id": "c-ask",
        "role": "orchestrator",
        "lang": "de",
        "task": "Do something.",
        "expected": {"target": "ASK", "tier_escalation": False},
    },
]

_CLASS = {"name": "m", "provider": "p", "model_id": "x"}


def _pred(target: str, tier: bool = False) -> dict:
    return {"target": target, "tier_escalation": tier}


def _project(root: Path, body: str = "repo_containment:\n  tmp-sink:\n    path: .tmp\n") -> Path:
    (root / ".meta-config").mkdir(parents=True, exist_ok=True)
    (root / ".meta-config" / "project.yaml").write_text(
        "project: {name: t, prefix: t, short: t}\n" + body, encoding="utf-8"
    )
    return root


# --- 1. missing/duplicate case ids -----------------------------------------


def test_case_ids_must_be_present_and_unique(tmp_path):
    duplicate = [
        {"id": "dup", "expected": {"target": "developer"}},
        {"id": "dup", "expected": {"target": "developer"}},
    ]
    with pytest.raises(ValueError, match="duplicate"):
        runner.compute_case_outcomes(duplicate, {})
    with pytest.raises(ValueError, match="id"):
        runner.compute_case_outcomes([{"expected": {"target": "developer"}}], {})
    with pytest.raises(ValueError, match="duplicate"):
        runner.compute_metrics(duplicate, {})

    out = tmp_path / "roles"
    out.mkdir()
    (out / "catalog.generated.yaml").write_text("cases: []\n", encoding="utf-8")
    (out / "catalog.manual.yaml").write_text(
        yaml.safe_dump({"cases": duplicate}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="duplicate"):
        runner.load_catalog(out)


# --- 2. inactive_role_dispatch is computed, not fabricated -----------------


def test_inactive_role_dispatch_is_computed_from_predictions():
    # Asking back, a known corpus role and pipelines are not inactive dispatches.
    predictions = {"c-one": _pred("retired-role"), "c-ask": _pred("ASK")}
    metrics = runner.compute_metrics(_CASES, predictions)
    assert metrics["inactive_role_dispatch"] == 50.0
    clean = {"c-one": _pred("developer"), "c-ask": _pred("ASK")}
    assert runner.compute_metrics(_CASES, clean)["inactive_role_dispatch"] == 0.0

    # A pipeline target is not a role dispatch either.
    pipeline = {"c-one": _pred("pipeline:bugfix"), "c-ask": _pred("ASK")}
    assert runner.compute_metrics(_CASES, pipeline)["inactive_role_dispatch"] == 0.0


def test_inactive_role_dispatch_uses_active_targets_when_given():
    case = {"id": "c-one", "task": "Fix it.", "expected": {"target": "tester"}}
    wrong = {"c-one": _pred("Developer")}
    assert runner.compute_metrics(
        [case], wrong, active_targets={"Tester", "pipeline:bugfix"}
    )["inactive_role_dispatch"] == 100.0
    assert runner.compute_metrics(
        [case], wrong, active_targets={"tester", "developer"}
    )["inactive_role_dispatch"] == 0.0
    # A pipeline target stays a non-role dispatch even with explicit active targets.
    pipeline = {"c-one": _pred("pipeline:bugfix")}
    assert runner.compute_metrics(
        [case], pipeline, active_targets={"tester"}
    )["inactive_role_dispatch"] == 0.0


# --- 3. missing metrics must not be filled with 0.0 ------------------------


def test_build_baseline_rejects_missing_metric_values():
    class_runs = {
        "m": [
            {
                "run": 1,
                "metrics": {"top1_accuracy": 50.0},
                "errors": [],
            }
        ]
    }
    with pytest.raises(ValueError, match="missing metric"):
        runner.build_baseline(
            cases=_CASES,
            class_runs=class_runs,
            model_ids={"m": "model-m"},
            providers={"m": "p"},
            parameters={},
            corpus_hash="a" * 64,
            profile="full",
            run_date="2026-12-15",
            label="m",
        )


# --- 4. validate_skip_record must be called --------------------------------


def test_main_validates_written_skip_record(tmp_path, monkeypatch, capsys):
    contract = tmp_path / "contract.md"
    contract.write_text("c", encoding="utf-8")
    out_dir = tmp_path / "out"

    monkeypatch.setattr(runner, "load_catalog", lambda _d: (list(_CASES), "h"))
    monkeypatch.setattr(runner, "parse_model_classes", lambda *a, **k: [dict(_CLASS)])
    monkeypatch.setattr(runner, "build_context_report", lambda *a, **k: {"tokens_est": 1})
    monkeypatch.setattr(runner, "estimate_for", lambda **k: {"calls": 1, "models": []})
    monkeypatch.setattr(runner.eval_gate, "format_estimate", lambda e: "estimate")

    def _broken_skip(estimate, approval, runners, skip_path, *a, **k):
        skip_path.parent.mkdir(parents=True, exist_ok=True)
        skip_path.write_text(json.dumps({}), encoding="utf-8")
        return {"status": eval_gate.SKIPPED_BY_USER, "results": []}

    monkeypatch.setattr(runner.eval_gate, "run_with_approval", _broken_skip)
    rc = runner.main(
        [
            "--non-interactive",
            "--approval",
            "no",
            "--contract",
            str(contract),
            "--out-dir",
            str(out_dir),
        ]
    )
    assert rc == 1
    assert "skip record" in capsys.readouterr().err


# --- 5. bash must be required, no sh fallback ------------------------------


def test_shell_requires_bash_without_sh_fallback(monkeypatch):
    monkeypatch.setattr(
        runner.shutil, "which", lambda name: "/usr/bin/bash" if name == "bash" else "/usr/bin/sh"
    )
    assert runner._shell() == "/usr/bin/bash"

    monkeypatch.setattr(runner.shutil, "which", lambda name: None if name == "bash" else "/usr/bin/sh")
    with pytest.raises(runner.ProviderError, match="bash"):
        runner._shell()


# --- 6. _tmp_sink_env accepts an injected root -----------------------------


def test_tmp_sink_env_uses_injected_root(tmp_path, monkeypatch):
    good = _project(tmp_path / "good", "repo_containment:\n  tmp-sink:\n    path: .tmp\n")
    bad = _project(tmp_path / "bad", 'repo_containment: "x"\n')
    monkeypatch.setattr(runner, "_REPO_ROOT", bad)
    env = runner._tmp_sink_env({"PATH": "/bin"}, root=good)
    assert env["TMPDIR"] == os.path.realpath(good / ".tmp")
    assert env["TEMP"] == env["TMP"] == env["TMPDIR"]


# --- 7. known error classes only; programming errors propagate -------------


def test_parse_model_classes_rechecks_explicit_models_after_filter(tmp_path):
    eval_dir = tmp_path / "eval"
    eval_dir.mkdir()
    (eval_dir / "provider-a.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    (eval_dir / "provider-b.sh").write_text("#!/bin/sh\n", encoding="utf-8")

    with pytest.raises(ValueError, match="requires --model-class"):
        runner.parse_model_classes(
            ["m=a/model"],
            providers_filter=["b"],
            eval_dir=eval_dir,
            require_explicit_models=True,
        )

    classes = runner.parse_model_classes(
        ["m=a/model"],
        providers_filter=["b"],
        eval_dir=eval_dir,
        require_explicit_models=False,
    )
    assert classes == [{"name": "b", "provider": "b", "model_id": "default"}]


def test_main_rejects_invalid_date_with_exit_code_2(capsys):
    assert runner.main(["--date", "not-a-date"]) == 2
    assert "--date" in capsys.readouterr().err


def test_run_class_only_absorbs_known_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "_tmp_sink_env", lambda base=None, root=None: dict(base or {}))

    def _bug(*_a, **_k):
        raise RuntimeError("programming error")

    monkeypatch.setattr(runner, "call_provider", _bug)
    with pytest.raises(RuntimeError, match="programming error"):
        runner.run_class(
            model_class=_CLASS,
            cases=[{"id": "c", "task": "t", "expected": {"target": "developer"}}],
            repeat=1,
            contract=tmp_path / "c.md",
            timeout=1.0,
        )

    # A parse failure (ValueError) is still a normal miss with an error record.
    monkeypatch.setattr(runner, "call_provider", lambda *a, **k: "no json here")
    result = runner.run_class(
        model_class=_CLASS,
        cases=[{"id": "c", "task": "t", "expected": {"target": "developer"}}],
        repeat=1,
        contract=tmp_path / "c.md",
        timeout=1.0,
    )
    assert len(result["runs"][0]["errors"]) == 1
