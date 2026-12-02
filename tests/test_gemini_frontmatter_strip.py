"""#1418 (IC-1418): the Gemini render emits only loader-allowed frontmatter keys.

SPEC-harness-compat-wave-2026-11-30, ADR-A option (a) / OF-12 = a: Gemini
strips agent-meta's bookkeeping keys (``version``, ``hint``, ``prompt_mode``,
``generated-from``, ``based-on``) through the provenance-preserving channel
``frontmatter_strip_fields`` -- never through ``agent-transform.strip-fields``.

- AC-1418-1: every rendered ``.gemini/agents/*.md`` carries only keys of
  ``agent-transform.validate-allowed-keys`` (count derived from the render).
- AC-1418-2 / AC-1418-5: every other provider (Claude and OpenCode included)
  agent files render byte-identical to the pre-task manifest; the only drift
  is confined to the Gemini agent files. Scope is agent files only -- other
  issues' Wave 1 deltas (hooks, rules, settings, AGENTS.md) are out of scope.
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
_GEMINI_AGENT_PATH_RE = re.compile(r"^Gemini/\.gemini/agents/[^/]+\.md$")
#: Known foreign delta, hash-pinned: #1414 (Wave 2, f250b454) legitimately changes
#: the OpenCode orchestrator wording. The exemption holds ONLY while the render
#: hash equals the pin, so later edits to that file stay visible. Pin derived by
#: an isolated render probe (``matrix.render_matrix_hashes(tmp_path)``, pytest
#: tmp_path, never sync in the repo) after f250b454; Task 21 (#1395, option A)
#: does not change the Opencode render.
_KNOWN_FOREIGN_AGENT_DELTAS = {
    "Opencode/.opencode/agents/orchestrator.md":
        "9105abe8d880fe1c6b38a9a395bf3f80759d5cd3a68e1454f70c68f539f9f67c",
}
_AGENT_FILE_RE = re.compile(r"^[^/]+/[^/]+/agents/[^/]+\.(md|toml)$")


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


def _is_agent_file(path: str) -> bool:
    """Agent render file of any provider layout (``<Provider>/<dir>/agents/<name>.md|toml``)."""
    return bool(_AGENT_FILE_RE.match(path))


def _agent_files(hashes: dict, provider: str | None = None) -> dict:
    prefix = f"{provider}/" if provider else ""
    return {
        k: v for k, v in hashes.items()
        if k.startswith(prefix) and _is_agent_file(k) and not matrix.is_host_local(k)
    }


def _agent_drift(current: dict, baseline: dict, provider: str | None = None) -> list:
    cur = _agent_files(current, provider)
    base = _agent_files(baseline, provider)
    return sorted(
        k for k in set(cur) | set(base)
        if cur.get(k) != base.get(k)
        and not (k in _KNOWN_FOREIGN_AGENT_DELTAS and cur.get(k) == _KNOWN_FOREIGN_AGENT_DELTAS[k])
    )


def test_ac1418_2_5_only_gemini_agents_drift(rendered):
    """#1418 may change ONLY Gemini agent files.

    Scope: agent files (``*/agents/*.md|toml``) of every provider. Deltas of
    other issues (hooks, rules, settings, AGENTS.md of #1410/#1415/#1420/#1417)
    are deliberately out of scope here -- they are covered by their own tests.
    Any drift in a non-Gemini agent file still fails.
    """
    _root, current = rendered
    baseline = json.loads(matrix._MANIFEST.read_text(encoding="utf-8"))
    drift = _agent_drift(current, baseline)
    unexpected = [k for k in drift if not _GEMINI_AGENT_PATH_RE.match(k)]
    assert not unexpected, "agent-file drift outside Gemini agents:\n" + "\n".join(unexpected[:30])
    # Gemini agent set unchanged (no added/removed files), only content differs.
    gemini_cur = set(_agent_files(current, _PROVIDER))
    gemini_base = set(_agent_files(baseline, _PROVIDER))
    assert gemini_cur == gemini_base, sorted(gemini_cur ^ gemini_base)[:10]
    assert drift, "expected the Gemini agent files to change (frontmatter strip)"


def test_claude_and_opencode_byte_identical(rendered):
    """Claude/OpenCode agent files stay byte-identical to the ac01 baseline.

    Only agent files are compared; other issues' legitimate deltas (hooks,
    rules, settings, AGENTS.md) are out of scope for #1418. One exception:
    ``Opencode/.opencode/agents/orchestrator.md`` (#1414 wording) is exempt
    only while its hash equals the pin in ``_KNOWN_FOREIGN_AGENT_DELTAS``.
    """
    _root, current = rendered
    baseline = json.loads(matrix._MANIFEST.read_text(encoding="utf-8"))
    for provider in ("Claude", "Opencode"):
        assert _agent_files(baseline, provider), f"{provider}: no baseline agent files"
        drift = _agent_drift(current, baseline, provider)
        assert not drift, f"{provider} agent render changed ({len(drift)}): {drift[:5]}"


def test_agent_scope_detects_non_gemini_agent_delta():
    """Mutation guard: a Claude agent delta must be reported as unexpected drift."""
    base = {"Claude/.claude/agents/developer.md": "a", "Claude/.claude/hooks/x.sh": "h",
            "Gemini/.gemini/agents/developer.md": "g"}
    cur = dict(base, **{"Claude/.claude/agents/developer.md": "b",
                        "Claude/.claude/hooks/x.sh": "h2",
                        "Gemini/.gemini/agents/developer.md": "g2"})
    drift = _agent_drift(cur, base)
    assert drift == ["Claude/.claude/agents/developer.md", "Gemini/.gemini/agents/developer.md"]
    assert _agent_drift(cur, base, "Claude") == ["Claude/.claude/agents/developer.md"]
    assert [k for k in drift if not _GEMINI_AGENT_PATH_RE.match(k)] == ["Claude/.claude/agents/developer.md"]


def test_known_foreign_delta_is_narrow():
    """Only the pinned #1414 OpenCode orchestrator hash is exempt."""
    orch = "Opencode/.opencode/agents/orchestrator.md"
    pin = _KNOWN_FOREIGN_AGENT_DELTAS[orch]
    base = {"Claude/.claude/agents/orchestrator.md": "a", orch: "o",
            "Opencode/.opencode/agents/developer.md": "d"}
    cur = dict(base, **{orch: pin})
    assert _agent_drift(cur, base) == []
    cur[orch] = "other-hash"
    assert _agent_drift(cur, base, "Opencode") == [orch]
    cur[orch] = pin
    cur["Opencode/.opencode/agents/developer.md"] = "d2"
    assert _agent_drift(cur, base, "Opencode") == ["Opencode/.opencode/agents/developer.md"]
    cur["Claude/.claude/agents/orchestrator.md"] = "a2"
    assert _agent_drift(cur, base, "Claude") == ["Claude/.claude/agents/orchestrator.md"]
