"""The committed standalone/ export must match what --render-standalone produces.

The export is generated from agents/1-generic and had drifted unnoticed (15 roles
missing) because nothing gated it. Read-only: uses --check, never writes.

Additive domain-subfolder coverage (#820, S3-T1 / IC-6 / D8): role discovery and
both source lookups go through ``scripts/lib/discovery.py``, while the *output*
file name stays flat — ``standalone/agents/<role>.md``, never a domain folder.

Run: python3 -m pytest tests/test_standalone_export_in_sync.py -q \
        --basetemp=/var/tmp/agent-meta-pytest
"""

import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent

# Flat by contract (D8): a domain role renders to this exact file name.
_DOMAIN = "knowledge"
_DOMAIN_ROLE = "knowledge-ingestor"


def test_standalone_export_is_up_to_date():
    result = subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py"), "--render-standalone", "--check"],
        cwd=_REPO_ROOT, capture_output=True, text=True, timeout=300,
    )
    assert result.returncode == 0, (
        "standalone/ is stale -- run `python scripts/sync.py --render-standalone` and commit:\n"
        + result.stdout[-1500:]
    )


# ---------------------------------------------------------------------------
# Fixture tree: flat role + domain role + reserved file + deprecated template
# ---------------------------------------------------------------------------

def _write_template(
    path: Path, *, name: str, deprecated: bool = False, description: str = ""
) -> None:
    """Write a minimal role template (frontmatter + one body paragraph)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frontmatter = [f"name: {name}"]
    if description:
        frontmatter.append(f'description: "{description}"')
    if deprecated:
        frontmatter.append("deprecated: true")
    path.write_text(
        "---\n" + "\n".join(frontmatter) + "\n---\n\nBody of the role.\n",
        encoding="utf-8",
    )


@pytest.fixture()
def fixture_root(tmp_path: Path) -> Path:
    """An agent-meta tree with one flat, one domain, one deprecated role."""
    root = tmp_path / "agent-meta-fixture"
    generic = root / "agents" / "1-generic"
    _write_template(generic / "developer.md", name="developer", description="Implements features.")
    _write_template(
        generic / _DOMAIN / f"{_DOMAIN_ROLE}.md",
        name=_DOMAIN_ROLE,
        description="Ingests knowledge sources.",
    )
    _write_template(generic / "legacy-role.md", name="legacy-role", deprecated=True)
    _write_template(generic / "_README.md", name="_README")
    return root


def test_discovery_includes_domain_role_once(fixture_root: Path):
    """IC-6: discovery runs through iter_role_templates, not a flat glob."""
    from lib.standalone import discover_standalone_roles

    roles = discover_standalone_roles(fixture_root)

    assert isinstance(roles, tuple)
    assert roles == ("developer", _DOMAIN_ROLE), (
        "flat roles first, then domain roles; reserved/deprecated excluded -- "
        f"got {roles!r}"
    )


def test_domain_role_renders_to_flat_output_name(fixture_root: Path):
    """AC-9 / D8: a domain role renders to standalone/agents/<role>.md (flat)."""
    from lib.standalone import render_standalone_agent, write_standalone_files

    rendered = render_standalone_agent(_DOMAIN_ROLE, fixture_root)
    assert "# Knowledge Ingestor — Standalone Persona" in rendered, (
        "render_standalone_agent must resolve the domain template as its source"
    )

    write_standalone_files(fixture_root)

    agents_dir = fixture_root / "standalone" / "agents"
    assert (agents_dir / f"{_DOMAIN_ROLE}.md").is_file(), (
        f"expected flat output {agents_dir / f'{_DOMAIN_ROLE}.md'} -- "
        "output names never carry the domain folder (D8)"
    )
    assert (agents_dir / "developer.md").is_file()
    assert not (agents_dir / _DOMAIN).exists(), (
        "no domain subfolder may appear under standalone/agents/ (D8)"
    )

    # The index path renders the description lookup (standalone.py::_role_summary)
    # for every discovered role; a raw flat-path lookup would have raised above.
    index = (fixture_root / "standalone" / "README.md").read_text(encoding="utf-8")
    assert (
        f"| `{_DOMAIN_ROLE}` | Ingests knowledge sources. |" in index
    ), "index must carry the domain role's frontmatter description (flat row)"
    assert f"(agents/{_DOMAIN_ROLE}.md)" in index, (
        "index links stay flat: agents/<role>.md, never agents/<domain>/<role>.md (D8)"
    )
