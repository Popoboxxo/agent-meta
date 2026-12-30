"""Regression tests for issue #1751 -- docs reference drift.

Pins the README provider/version/feature claims and the generated role
catalogs in ``docs/guides/framework-reference.md`` and
``docs/guides/setup/instantiate-project.md`` against the framework sources
(``config/ai-providers.yaml``, ``VERSION``, ``agents/1-generic``,
``config/role-defaults.yaml``).

Run: python3 -m pytest tests/test_docs_reference_freshness.py -q \
    --basetemp=/var/tmp/pytest-1751
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
README = REPO_ROOT / "README.md"
LLMS = REPO_ROOT / "llms.txt"
VERSION = REPO_ROOT / "VERSION"
FRAMEWORK_REF = REPO_ROOT / "docs" / "guides" / "framework-reference.md"
INSTANTIATE = REPO_ROOT / "docs" / "guides" / "setup" / "instantiate-project.md"
MINDMAP = REPO_ROOT / "docs" / "agent-mindmap.md"
GENERATOR = REPO_ROOT / "scripts" / "gen_role_catalog.py"


def _providers() -> list[str]:
    data = yaml.safe_load((REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))
    return list(data["providers"].keys())


def _catalog_roles() -> set[str]:
    sys.path.insert(0, str(REPO_ROOT))
    from scripts.gen_role_catalog import collect_role_catalog  # type: ignore

    return {entry["role"] for entry in collect_role_catalog(REPO_ROOT)}


def test_readme_key_facts_lists_every_registered_provider():
    line = next(
        (ln for ln in README.read_text(encoding="utf-8").splitlines()
         if ln.startswith("- **Providers:**")),
        None,
    )
    assert line is not None, "README key facts has no '- **Providers:**' bullet"
    missing = [p for p in _providers() if p.lower() not in line.lower()]
    assert not missing, f"README provider bullet misses: {missing}"


def test_readme_provider_table_has_row_for_every_registered_provider():
    text = README.read_text(encoding="utf-8")
    section = text.split("## Providers", 1)[1].split("\n## ", 1)[0]
    rows = [
        line for line in section.splitlines()
        if line.startswith("|") and not line.startswith("|---") and "Provider" not in line
        and not set(line.replace("|", "").strip()) <= {"-", ":", " "}
    ]
    first_cells = [r.split("|")[1].strip().lower() for r in rows]
    missing = [p for p in _providers() if not any(p.lower() in cell for cell in first_cells)]
    assert not missing, f"README provider table misses rows: {missing}"


def test_llms_txt_lists_every_registered_provider():
    text = LLMS.read_text(encoding="utf-8")
    missing = [p for p in _providers() if p.lower() not in text.lower()]
    assert not missing, f"llms.txt misses providers: {missing}"


def test_readme_examples_use_current_version():
    text = README.read_text(encoding="utf-8")
    version = VERSION.read_text(encoding="utf-8").strip()
    assert "v2.0.0-beta.10" not in text, "README still carries the stale beta.10 example"
    assert "v0.21.1-beta" not in text
    assert f"v{version}" in text


def test_guides_version_references_match_version_file():
    version = VERSION.read_text(encoding="utf-8").strip()
    framework_ref = FRAMEWORK_REF.read_text(encoding="utf-8")
    assert f"Stand {version}" in framework_ref
    instantiate = INSTANTIATE.read_text(encoding="utf-8")
    assert f"v{version}" in instantiate
    assert f'"agent-meta-version": "{version}"' in instantiate or f'agent-meta-version: "{version}"' in instantiate


def test_readme_lists_the_missing_framework_features():
    text = README.read_text(encoding="utf-8")
    for needle in (
        "docs/issue-labels.md",
        "docs/concepts/repo-containment-prison-mode.md",
        "config/artifact-locations-presets.yaml",
    ):
        assert needle in text, f"README feature list lacks {needle}"


def test_instantiate_project_has_no_stale_version_or_deprecated_role():
    text = INSTANTIATE.read_text(encoding="utf-8")
    assert "0.21.1-beta" not in text
    assert "se-orchestrator" not in text, "instantiate-project still lists the deleted se-orchestrator role"


def test_role_catalog_generator_is_fresh():
    result = subprocess.run(
        [sys.executable, str(GENERATOR), "--check"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, (
        "role catalog docs are stale -- run python3 scripts/gen_role_catalog.py --write\n"
        f"{result.stdout}\n{result.stderr}"
    )


def test_agent_mindmap_lists_every_catalog_role():
    text = MINDMAP.read_text(encoding="utf-8")
    headings = set(re.findall(r"^### ([a-z0-9-]+)", text, re.M))
    missing = sorted(_catalog_roles() - headings)
    assert not missing, f"docs/agent-mindmap.md misses roles: {missing}"
