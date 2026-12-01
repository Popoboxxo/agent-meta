"""#1418 (IC-1418): the Gemini render emits only loader-allowed frontmatter keys.

SPEC-harness-compat-wave-2026-11-30, ADR-A option (a) / OF-12 = a: Gemini
strips agent-meta's bookkeeping keys (``version``, ``hint``, ``prompt_mode``,
``generated-from``, ``based-on``) through the provenance-preserving channel
``frontmatter_strip_fields`` -- never through ``agent-transform.strip-fields``.

- AC-1418-1: every rendered ``.gemini/agents/*.md`` carries only keys of
  ``agent-transform.validate-allowed-keys`` (count derived from the render).
- AC-1418-2 / AC-1418-5: every other provider (Claude and OpenCode included)
  renders byte-identical to the pre-task manifest; the only drift is confined
  to the Gemini agent files (delta keys of the task).
- Channel contract: the five keys live in ``frontmatter_strip_fields`` and NOT
  in ``agent-transform.strip-fields`` (that channel drops provenance).

Renders run only in pytest ``tmp_path`` (isolation procedure (a), plan Task 6).

Run: python -m pytest tests/test_gemini_frontmatter_strip.py -q
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

_TESTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TESTS_DIR.parent
for _path in (str(_TESTS_DIR), str(_REPO_ROOT / "scripts")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_ac01_render_identity as matrix  # noqa: E402
from lib.frontmatter import parse_frontmatter_text  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402

_PROVIDER = "Gemini"
#: The bookkeeping keys the Gemini CLI loader rejects (plan Task 6 inventory).
STRIP_KEYS = ("version", "hint", "prompt_mode", "generated-from", "based-on")
#: Gemini CLI agentLoader.ts allow-list (main, 2026-11-30; code-derived, R-8).
ALLOWED_KEYS = (
    "kind", "name", "description", "display_name", "tools", "mcp_servers",
    "model", "temperature", "max_turns", "timeout_mins",
)
_GEMINI_AGENT_RE = re.compile(r"^changed: Gemini/\.gemini/agents/[^/]+\.md$")


def _gemini_entry() -> dict:
    return load_providers_config(_REPO_ROOT)[_PROVIDER]


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    root = tmp_path_factory.mktemp("t1418")
    return root, matrix.render_matrix_hashes(root)


def test_strip_keys_use_the_provenance_channel():
    entry = _gemini_entry()
    assert list(entry.get("frontmatter_strip_fields") or []) == list(STRIP_KEYS)
    legacy_channel = set(entry["agent-transform"].get("strip-fields") or [])
    assert not legacy_channel & set(STRIP_KEYS), (
        "agent-transform.strip-fields drops keys without provenance; "
        "the #1418 keys belong to frontmatter_strip_fields"
    )


def test_validate_allowed_keys_declared():
    allowed = _gemini_entry()["agent-transform"].get("validate-allowed-keys")
    assert list(allowed) == list(ALLOWED_KEYS)
    assert len(set(allowed)) == len(allowed)
    assert not set(STRIP_KEYS) & set(allowed)


def test_ac1418_1_gemini_agents_carry_only_allowed_keys(rendered):
    root, _hashes = rendered
    allowed = set(_gemini_entry()["agent-transform"]["validate-allowed-keys"])
    agents = sorted((root / _PROVIDER / ".gemini" / "agents").glob("*.md"))
    assert agents, "Gemini render produced no agent files"
    offenders = {}
    for path in agents:
        keys = set(parse_frontmatter_text(path.read_text(encoding="utf-8")))
        foreign = sorted(keys - allowed)
        if foreign:
            offenders[path.name] = foreign
    assert not offenders, f"foreign frontmatter keys in {len(offenders)} of {len(agents)}: " + json.dumps(
        dict(list(offenders.items())[:10]))


def test_ac1418_2_5_only_gemini_agents_drift(rendered):
    _root, current = rendered
    baseline = json.loads(matrix._MANIFEST.read_text(encoding="utf-8"))
    drift = matrix.diff_against_manifest(current, baseline)
    unexpected = [entry for entry in drift if not _GEMINI_AGENT_RE.match(entry)]
    assert not unexpected, "render drift outside Gemini agent files:\n" + "\n".join(unexpected[:30])


def test_claude_and_opencode_byte_identical(rendered):
    _root, current = rendered
    baseline = json.loads(matrix._MANIFEST.read_text(encoding="utf-8"))
    for provider in ("Claude", "Opencode"):
        prefix = f"{provider}/"
        cur = {k: v for k, v in current.items() if k.startswith(prefix) and not matrix.is_host_local(k)}
        base = {k: v for k, v in baseline.items() if k.startswith(prefix) and not matrix.is_host_local(k)}
        assert cur == base, f"{provider} render changed ({len(set(cur.items()) ^ set(base.items()))} entries)"
