"""Every sync.py flag named in the agent-meta-manager template exists in argparse (#1690)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = (ROOT / "agents" / "1-generic" / "agent-meta-manager.md").read_text(encoding="utf-8")
# Flags of other tools (git, consistency-check.py, gh release) that the template also names.
NON_SYNC = {"--help", "--changed", "--prerelease", "--recursive", "--sort", "--tags"}


def _argparse_flags():
    src = "\n".join(
        p.read_text(encoding="utf-8")
        for p in [ROOT / "scripts" / "sync.py", *(ROOT / "scripts" / "lib").rglob("*.py")]
    )
    return set(re.findall(r"add_argument\(\s*(?:\"(?:-\w)\",\s*)?\"(--[a-z0-9-]+)\"", src))


def test_template_flags_exist_in_sync_argparse():
    named = set(re.findall(r"(?<![\w-])(--[a-z][a-z0-9-]*)", TEMPLATE)) - NON_SYNC
    missing = sorted(named - _argparse_flags())
    assert not missing, f"flags in template but not in sync.py argparse: {missing}"
