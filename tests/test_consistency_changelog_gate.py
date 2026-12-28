"""Regression: changelog check runs only for framework self-check (#1764)."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from lib.consistency.report import Finding, Severity


def _load():
    root = Path(__file__).resolve().parents[1]
    path = root / "scripts" / "consistency-check.py"
    spec = importlib.util.spec_from_file_location("consistency_check", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["consistency_check"] = mod
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _stub_common(monkeypatch, cc, sentinel):
    for name in [
        "collect_agent_files",
        "collect_command_files",
        "load_project_vars",
        "_discovery_contract_checks",
        "_model_and_template_checks",
        "_docs_and_ui_checks",
        "_topology_and_taxonomy_checks",
        "check_pr_templates",
        "check_family",
    ]:
        if name == "load_project_vars":
            monkeypatch.setattr(cc, name, lambda *a, **k: {})
        else:
            monkeypatch.setattr(cc, name, lambda *a, **k: [])
    monkeypatch.setattr(cc, "_changelog_checks", lambda root: [sentinel])


def test_changelog_gated_for_consumer_project(monkeypatch, tmp_path):
    cc = _load()
    root = tmp_path / "fw"
    root.mkdir()
    (root / ".meta-config").mkdir()
    (root / ".meta-config" / "project.yaml").write_text("version: 1\n", encoding="utf-8")
    consumer = tmp_path / "consumer"
    consumer.mkdir()
    sentinel = Finding(Severity.WARNING, "crossrefs.changelog-missing-entry", "x", "m")
    _stub_common(monkeypatch, cc, sentinel)

    out = cc.run_checks(root, project_root=consumer)
    assert not any(f.check == "crossrefs.changelog-missing-entry" for f in out)

    out = cc.run_checks(root, project_root=root)
    assert any(f.check == "crossrefs.changelog-missing-entry" for f in out)

    out = cc.run_checks(root, project_root=None)
    assert any(f.check == "crossrefs.changelog-missing-entry" for f in out)
