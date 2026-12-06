"""CLI wiring guard for the shared-skills gate (#1427 §C1.7, T5 step 4).

``check_shared_skills_conflict`` needs the sync's ``build_variables`` bundle and
its per-sync ``ActiveSet`` to render comparable bodies (spec §C1.3), and §C1.7
forbids passing ``None`` for either. The T5 matrix in
``test_shared_skills_conflict.py`` exercises the *check function* with a real
bundle, so it cannot see a wiring regression in
``lib/cli_commands.py::_handle_validate`` that hands the gate ``None``.

This test closes that hole: it spies on the gate **as the CLI reaches it** and
drives the real ``--validate`` path in-process (``sync.main()`` with an argv of
``--config <tmp>/.meta-config/project.yaml --validate``), then asserts that the
objects the wiring passed are

* not ``None`` -- on **either** parameter (the two red directions),
* a dict that carries the ``build_variables``-only marker ``A2A_MAX_DEPTH``, so
  a bare ``{}`` bundle cannot slip through, and
* a real ``ActiveSet`` -- a ``{}``/``frozenset()`` stand-in would render every
  role inactive and silently change what the gate compares.

Every ``variables``/``active_set`` handed to the gate comes from the single call
site in ``_handle_validate``, so one probe of that call site guards both the
clean and the findings path.

This file is separate from ``test_shared_skills_conflict.py`` on purpose: that
file's T5 matrix is deliberately in-process-cheap, while this test pays for a
full ``--validate``. Keeping the two run profiles apart keeps the fast matrix
fast.

Runtime: ~26 s (one full ``--validate``). The repository defines no ``slow`` /
integration pytest marker (no ``pytest.ini``, no ``[tool.pytest]`` section and
no test marks itself), so this test is intentionally unmarked rather than
inventing a marker that a default run would then silently skip -- a skipped
guard is exactly the residual the reviewer rejected.

Run: python3 -m pytest -q tests/test_shared_skills_wiring.py \
        --basetemp=/var/tmp/pytest-1427-t5wire
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

_TESTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TESTS_DIR.parent
for _path in (str(_TESTS_DIR), str(_REPO_ROOT / "scripts")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from lib.active_set import ActiveSet  # noqa: E402
from lib.consistency import shared_skills as shared_skills_check  # noqa: E402


def _validate_project(tmp_path: Path) -> Path:
    """Minimal project root that makes a full ``--validate`` run clean.

    Same shipped co-located pair (Codex + Gemini/antigravity) as the T5 matrix,
    but no divergent override: the gate reports nothing, so the run is a plain
    green ``--validate`` and the test measures the wiring, not a finding.
    """
    project = tmp_path / "wiring-project"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        'agent-meta-version: "2.0.0-beta.10"\n'
        "ai-providers:\n- Codex\n- Gemini\n"
        "dod-preset: rapid-prototyping\n"
        "rules-preset: lazy\n"
        "provider-options:\n  Gemini:\n    surface-profile: antigravity\n"
        "variables:\n  PROJECT_NAME: t5wire\n  PROJECT_PREFIX: t5w\n"
        "  AGENT_META_REPO: example/agent-meta\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    return project


def test_validate_passes_a_real_bundle_and_active_set_to_the_gate(tmp_path, monkeypatch):
    """§C1.7: the gate must never receive ``None`` from the ``--validate`` wiring.

    Red on either half of the wiring:

    * ``variables=None``  -> ``wiring passed variables=None``
    * ``active_set=None`` -> ``wiring passed active_set=None``
    """
    project = _validate_project(tmp_path)

    calls: list[tuple[object, object]] = []
    real_gate = shared_skills_check.check_shared_skills_conflict

    def _spy(*args, **kwargs):
        # The CLI calls positionally: (agent_meta_root, provider_config,
        # config, variables, active_set).
        variables = kwargs.get("variables", args[3] if len(args) > 3 else None)
        active_set = kwargs.get("active_set", args[4] if len(args) > 4 else None)
        calls.append((variables, active_set))
        return real_gate(*args, **kwargs)

    monkeypatch.setattr(shared_skills_check, "check_shared_skills_conflict", _spy)

    import sync as sync_mod

    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", [
        "sync.py", "--config", str(project / ".meta-config" / "project.yaml"),
        "--validate",
    ])
    try:
        sync_mod.main()
        exit_code = 0
    except SystemExit as exc:
        exit_code = int(exc.code or 0)

    assert calls, "the --validate wiring never called check_shared_skills_conflict"
    assert exit_code == 0, f"--validate was not clean in the fixture project (rc={exit_code})"

    for index, (variables, active_set) in enumerate(calls):
        # §C1.7: no None, on either parameter, at any call.
        assert variables is not None, f"wiring passed variables=None (call {index})"
        assert active_set is not None, f"wiring passed active_set=None (call {index})"
        # A2A_MAX_DEPTH is supplied only by build_variables (lib/config.py) --
        # presence proves this is the sync's own bundle, not a placeholder {}.
        assert isinstance(variables, dict)
        assert "A2A_MAX_DEPTH" in variables, (
            "wiring passed a bundle that build_variables did not produce "
            f"(no A2A_MAX_DEPTH; keys={sorted(variables)[:8]})"
        )
        # Same identity/shape argument for the set: a non-ActiveSet stand-in
        # would render every role as inactive and change the comparison.
        assert isinstance(active_set, ActiveSet), (
            f"wiring passed a non-ActiveSet active_set: {type(active_set)!r}"
        )
