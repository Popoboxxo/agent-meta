"""viz.event_source (#1479) — schema, parse/resolve, artefact, hook, gate, rebaseline.

Spec: docs/specs/2026-12-07-viz-event-source-spec.md (Rev. 1.3, APPROVED)
Plan: docs/plans/2026-12-07-viz-event-source-plan.md (T1-T9 = PR-1)

Run: python3 -m pytest tests/test_viz_event_source.py -q
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from scripts.lib.log import SyncLog
from scripts.lib.viz import (
    DEFAULT_EVENT_SOURCE,
    EVENT_SOURCES,
    parse_event_source,
    validate_event_source,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
_SCHEMA = REPO_ROOT / "config" / "project-config.schema.json"
_SYNC = REPO_ROOT / "scripts" / "sync.py"

_PROJECT_YAML = """\
agent-meta-version: "{version}"
ai-providers: [Claude]
dod-preset: rapid-prototyping
roles: [orchestrator, developer, git]
project:
  name: {name}
  prefix: {prefix}
  short: {name}
variables:
  PROJECT_NAME: {name}
  PROJECT_DESCRIPTION: viz.event_source probe
  PROJECT_GOAL: prove the viz event source contract
  GIT_PLATFORM: GitHub
  GIT_REMOTE_URL: https://github.com/example/{name}
  GIT_MAIN_BRANCH: main
rules-preset: default
speech-mode: full
tier-preset: Normal
max-parallel-agents: 2
conventions-preset: default
{extra}"""


def _write_project_config(project: Path, name: str, extra: str = "") -> None:
    """(Re)write the minimal project.yaml used by the sync scenarios."""
    from scripts.lib.config import read_version

    (project / ".meta-config").mkdir(parents=True, exist_ok=True)
    (project / ".meta-config" / "project.yaml").write_text(
        _PROJECT_YAML.format(
            version=read_version(REPO_ROOT), name=name, prefix=name[:2], extra=extra),
        encoding="utf-8")


def _sync_project(tmp_path: Path, name: str, extra: str = "", *sync_args: str):
    """Materialise a minimal Claude project and run sync.py in it."""
    project = tmp_path / name
    _write_project_config(project, name, extra)
    subprocess.run(["git", "init", "-q"], cwd=str(project), check=True)
    result = subprocess.run(
        [sys.executable, str(_SYNC), "--config",
         str(project / ".meta-config" / "project.yaml"), *(sync_args or ("--init",))],
        cwd=str(project), capture_output=True, text=True, timeout=300)
    return project, result


# ---------------------------------------------------------------------------
# T1 — schema property
# ---------------------------------------------------------------------------

def test_t1_schema_event_source_enum_and_default():
    """AC-1479.1: enum + default in viz, no stutter key, no top-level key."""
    schema = json.loads(_SCHEMA.read_text(encoding="utf-8"))
    viz_props = schema["properties"]["viz"]["properties"]
    event_source = viz_props["event_source"]

    assert event_source["type"] == "string"
    assert event_source["enum"] == ["hook", "mcp", "none"]
    assert event_source["default"] == "hook"
    assert event_source.get("description")

    assert "viz_event_source" not in viz_props
    assert "event_source" not in schema["properties"]


# ---------------------------------------------------------------------------
# T2 — lenient parse + hard validation tuples
# ---------------------------------------------------------------------------

def test_t2_parse_event_source_lenient():
    """AC-1479.2: absent/invalid -> default, one warning for an invalid value."""
    assert EVENT_SOURCES == ("hook", "mcp", "none")
    assert DEFAULT_EVENT_SOURCE == "hook"

    for value, expected in ((None, "hook"), ("hook", "hook"), ("mcp", "mcp"), ("none", "none")):
        log = SyncLog()
        assert parse_event_source(value, log) == expected
        assert log.warnings == []

    for bad in ("http", 123, ["hook"]):
        log = SyncLog()
        assert parse_event_source(bad, log) == "hook"
        assert len(log.warnings) == 1, log.warnings
        assert "viz.event_source" in log.warnings[0]


def test_t2_validate_event_source_warn_only():
    """AC-1479.13: none is a WARNING (no ERROR); an unknown value is an ERROR."""
    assert validate_event_source({}) == []
    assert validate_event_source({"viz": {"enabled": True, "mode": "full", "event_source": "mcp"}}) == []

    errors = validate_event_source({"viz": {"event_source": "http"}})
    assert len(errors) == 1
    severity, message = errors[0]
    assert severity == "ERROR"
    assert "viz.event_source" in message
    assert "http" in message
    for allowed in EVENT_SOURCES:
        assert allowed in message

    warnings = validate_event_source(
        {"viz": {"enabled": True, "mode": "full", "event_source": "none"}})
    assert len(warnings) == 1
    assert warnings[0][0] == "WARNING"
    assert "none" in warnings[0][1]
    assert not any(sev == "ERROR" for sev, _ in warnings)

    # `none` while viz is off (or mode static) contradicts nothing.
    assert validate_event_source(
        {"viz": {"enabled": False, "mode": "full", "event_source": "none"}}) == []
    assert validate_event_source(
        {"viz": {"enabled": True, "mode": "static", "event_source": "none"}}) == []


# ---------------------------------------------------------------------------
# T3 — pure resolve_event_source (one truth for `effective`)
# ---------------------------------------------------------------------------

def _cfg(**viz):
    return {"viz": {"enabled": True, "mode": "full", **viz}}


def test_t3_resolve_event_source_effective_table():
    """AC-1479.8: six effective rows plus degraded/hook_deployed assertions."""
    from scripts.lib.viz import resolve_event_source

    all_providers = ["Claude", "Opencode"]

    # Row 1: viz disabled -> none / viz-disabled, never degraded.
    payload = resolve_event_source(
        {"viz": {"enabled": False, "mode": "full", "event_source": "hook"}},
        providers_with_hooks=["Claude"], all_providers=all_providers,
        mcp_server_active=True)
    assert payload["schema_version"] == 1
    assert payload["configured"] == "hook"
    assert payload["effective"] == "none"
    assert payload["reason"] == "viz-disabled"
    assert payload["degraded"] is False
    assert payload["hook_deployed"] is False
    assert payload["viz_enabled"] is False
    assert payload["viz_mode"] == "full"

    # Row 2: viz enabled but mode not dynamic/full -> none / viz-mode-inactive
    # (spec Rev 1.4: no capability claim, and nothing is degraded).
    for inactive_mode in ("off", "static"):
        payload = resolve_event_source(
            {"viz": {"enabled": True, "mode": inactive_mode,
                     "event_source": "hook"}},
            providers_with_hooks=["Claude"], all_providers=all_providers,
            mcp_server_active=True)
        assert payload["configured"] == "hook"
        assert payload["effective"] == "none"
        assert payload["reason"] == "viz-mode-inactive"
        assert payload["degraded"] is False
        # Capability truth (Rev. 1.5): no hook is registered in this row.
        assert payload["hook_deployed"] is False
        json.dumps(payload)

    # Row 3: hook + non-empty provider set -> hook, not degraded.
    payload = resolve_event_source(
        _cfg(event_source="hook"),
        providers_with_hooks=["Claude"], all_providers=all_providers,
        mcp_server_active=True)
    assert payload["configured"] == "hook"
    assert payload["effective"] == "hook"
    assert payload["degraded"] is False
    assert payload["hook_deployed"] is True
    assert payload["reason"] is None
    assert payload["hook_providers"] == ["Claude"]
    assert payload["hook_missing_providers"] == ["Opencode"]

    # Row 4: hook + empty provider set -> mcp / degraded (belegbar).
    payload = resolve_event_source(
        _cfg(event_source="hook"),
        providers_with_hooks=[], all_providers=all_providers,
        mcp_server_active=True)
    assert payload["configured"] == "hook"
    assert payload["effective"] == "mcp"
    assert payload["degraded"] is True
    assert payload["hook_deployed"] is False
    assert payload["reason"] == "provider-without-hook-protocol"
    assert payload["hook_providers"] == []
    assert payload["hook_missing_providers"] == all_providers

    # Row 5: mcp -> mcp, best effort, never degraded.
    payload = resolve_event_source(
        _cfg(event_source="mcp"),
        providers_with_hooks=[], all_providers=all_providers,
        mcp_server_active=True)
    assert payload["configured"] == "mcp"
    assert payload["effective"] == "mcp"
    assert payload["degraded"] is False
    assert payload["reason"] is None
    assert payload["mcp_server_active"] is True

    # Row 6: none -> none.
    payload = resolve_event_source(
        _cfg(event_source="none"),
        providers_with_hooks=["Claude"], all_providers=all_providers,
        mcp_server_active=True)
    assert payload["configured"] == "none"
    assert payload["effective"] == "none"
    assert payload["degraded"] is False
    assert payload["reason"] is None

    # Informational only: an inactive MCP server never flips degraded.
    payload = resolve_event_source(
        _cfg(event_source="mcp"),
        providers_with_hooks=["Claude"], all_providers=all_providers,
        mcp_server_active=False)
    assert payload["reason"] == "mcp-server-inactive"
    assert payload["degraded"] is False
    assert payload["effective"] == "mcp"

    # The whole payload is JSON-serialisable (status artefact contract).
    json.dumps(payload)

    # Absent key resolves as the documented default.
    assert resolve_event_source(
        {"viz": {"enabled": True, "mode": "full"}},
        providers_with_hooks=["Claude"], all_providers=all_providers,
        mcp_server_active=True)["configured"] == "hook"


# ---------------------------------------------------------------------------
# T4 — status artefact: deterministic write, dry-run, D7, tolerant read
# ---------------------------------------------------------------------------

def test_t4_write_event_source_deterministic_and_dry_run(tmp_path):
    """AC-1479.7: deterministic bytes, dry-run semantics, D7 creation rule."""
    import subprocess

    from scripts.lib.viz import VIZ_SOURCE_FILENAME, write_event_source

    config = _cfg()
    target = tmp_path / ".meta-viz" / VIZ_SOURCE_FILENAME

    first_log = SyncLog()
    first = write_event_source(
        tmp_path, REPO_ROOT, config, log=first_log, dry_run=False,
        provider_config={}, active_providers=[])
    assert target.exists()
    assert first["schema_version"] == 1
    first_bytes = target.read_bytes()
    assert b"timestamp" not in first_bytes

    second_log = SyncLog()
    write_event_source(
        tmp_path, REPO_ROOT, config, log=second_log, dry_run=False,
        provider_config={}, active_providers=[])
    assert target.read_bytes() == first_bytes
    assert second_log.actions == []

    # (b) dry-run over differing old content: action line, file untouched.
    target.write_text("stale\n", encoding="utf-8")
    dry_log = SyncLog()
    payload = write_event_source(
        tmp_path, REPO_ROOT, config, log=dry_log, dry_run=True,
        provider_config={}, active_providers=[])
    assert target.read_text(encoding="utf-8") == "stale\n"
    assert len(dry_log.actions) == 1
    assert payload["configured"] == "hook"

    # (c) dry-run, no file, git repo with .meta-viz/ already ignored: no write,
    # no action (the #752 rule: an absent but gitignored target is no drift).
    git_proj = tmp_path / "gitproj"
    git_proj.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=str(git_proj), check=True)
    (git_proj / ".gitignore").write_text(".meta-viz/\n", encoding="utf-8")
    fresh_log = SyncLog()
    write_event_source(
        git_proj, REPO_ROOT, config, log=fresh_log, dry_run=True,
        provider_config={}, active_providers=[])
    assert not (git_proj / ".meta-viz" / VIZ_SOURCE_FILENAME).exists()
    assert fresh_log.actions == []

    # (e) viz disabled, no file -> None, nothing written.
    off_proj = tmp_path / "off"
    off_proj.mkdir()
    off_log = SyncLog()
    assert write_event_source(
        off_proj, REPO_ROOT, _cfg(enabled=False), log=off_log, dry_run=False,
        provider_config={}, active_providers=[]) is None
    assert not (off_proj / ".meta-viz" / VIZ_SOURCE_FILENAME).exists()

    # (e) viz disabled, file exists -> rewritten to reason: viz-disabled.
    off_target = off_proj / ".meta-viz" / VIZ_SOURCE_FILENAME
    off_target.parent.mkdir(parents=True)
    off_target.write_text('{"schema_version": 1}\n', encoding="utf-8")
    off_payload = write_event_source(
        off_proj, REPO_ROOT, _cfg(enabled=False), log=SyncLog(), dry_run=False,
        provider_config={}, active_providers=[])
    assert off_payload["reason"] == "viz-disabled"
    assert json.loads(off_target.read_text(encoding="utf-8"))["reason"] == "viz-disabled"


def test_t4_read_event_source_tolerant(tmp_path):
    """read_event_source never raises; unknown schema versions are ignored."""
    from scripts.lib.viz import VIZ_SOURCE_FILENAME, read_event_source

    assert read_event_source(tmp_path) is None

    target = tmp_path / ".meta-viz" / VIZ_SOURCE_FILENAME
    target.parent.mkdir(parents=True)

    target.write_text("{not json", encoding="utf-8")
    assert read_event_source(tmp_path) is None

    target.write_text("[]", encoding="utf-8")
    assert read_event_source(tmp_path) is None

    target.write_text(json.dumps({"schema_version": 99, "configured": "hook"}), encoding="utf-8")
    assert read_event_source(tmp_path) is None

    valid = {"schema_version": 1, "configured": "hook", "effective": "hook"}
    target.write_text(json.dumps(valid), encoding="utf-8")
    assert read_event_source(tmp_path) == valid


# ---------------------------------------------------------------------------
# T5 — viz-log registration follows viz.event_source (authoritative)
# ---------------------------------------------------------------------------

def test_t5_viz_log_registration_follows_event_source(tmp_path):
    """AC-1479.4 / AC-1479.6: mcp and none never register the hook."""
    hooks_on = "hooks:\n  viz-log:\n    enabled: true\n"
    hooks_off = "hooks:\n  viz-log:\n    enabled: false\n"

    # (a) mcp + explicit hooks.viz-log.enabled: true -> no entry, one warning.
    project, result = _sync_project(
        tmp_path, "mcp-warn",
        "viz:\n  enabled: true\n  mode: full\n  event_source: mcp\n" + hooks_on)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    settings = (project / ".claude" / "settings.json").read_text(encoding="utf-8")
    assert "viz-log.sh" not in settings
    assert result.stderr.count("viz.event_source") == 1, result.stderr[-2000:]
    assert "hooks.viz-log.enabled" in result.stderr

    # (b) none -> no entry.
    project, result = _sync_project(
        tmp_path, "none-proj",
        "viz:\n  enabled: true\n  mode: full\n  event_source: none\n")
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    settings = (project / ".claude" / "settings.json").read_text(encoding="utf-8")
    assert "viz-log.sh" not in settings

    # (c) hook + explicit enabled: false -> auto-enable wins, warning-free.
    project, result = _sync_project(
        tmp_path, "hook-off",
        "viz:\n  enabled: true\n  mode: full\n  event_source: hook\n" + hooks_off)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    settings = (project / ".claude" / "settings.json").read_text(encoding="utf-8")
    assert "viz-log.sh" in settings
    assert "hooks.viz-log.enabled" not in result.stderr

    # (d) mcp: the script stays deployed and managed (D6) — only registration off.
    project, result = _sync_project(
        tmp_path, "mcp-deployed",
        "viz:\n  enabled: true\n  mode: full\n  event_source: mcp\n")
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    assert (project / ".claude" / "hooks" / "viz-log.sh").exists()
    managed = (project / ".claude" / "hooks" / ".agent-meta-managed").read_text(
        encoding="utf-8")
    assert "viz-log.sh" in managed


# ---------------------------------------------------------------------------
# T6 — prompt-block gate
# ---------------------------------------------------------------------------

def test_t6_prompt_block_gate(tmp_path):
    """AC-1479.5: mcp keeps the block, none drops it and leaves a log.note."""
    mcp_project, mcp_result = _sync_project(
        tmp_path, "prompt-mcp",
        "viz:\n  enabled: true\n  mode: full\n  event_source: mcp\n")
    assert mcp_result.returncode == 0, mcp_result.stderr[-2000:]
    agents = sorted((mcp_project / ".claude" / "agents").glob("*.md"))
    assert agents
    developer = (mcp_project / ".claude" / "agents" / "developer.md").read_text(encoding="utf-8")
    assert "Visualization Reporting" in developer
    assert "log_viz_event" in developer

    none_project, none_result = _sync_project(
        tmp_path, "prompt-none",
        "viz:\n  enabled: true\n  mode: full\n  event_source: none\n")
    assert none_result.returncode == 0, none_result.stderr[-2000:]
    generated = [p.read_text(encoding="utf-8")
                 for p in (none_project / ".claude" / "agents").glob("*.md")]
    assert generated
    assert not any("log_viz_event" in text for text in generated)
    assert not any("Visualization Reporting" in text for text in generated)

    sync_log = (none_project / "sync.log").read_text(encoding="utf-8")
    assert "event_source: none" in sync_log


# ---------------------------------------------------------------------------
# T7 — Stage 11b writes the artefact; no fifth event-log writer
# ---------------------------------------------------------------------------

def test_t7_stage11b_writes_artefact(tmp_path):
    """AC-1479.7: normal sync writes it, --check never does, output identical."""
    viz_block = "viz:\n  enabled: true\n  mode: full\n  event_source: hook\n"
    project, result = _sync_project(tmp_path / "a", "ident", viz_block)
    assert result.returncode == 0, result.stderr[-2000:]

    target = project / ".meta-viz" / "viz-source.json"
    assert target.exists()
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    assert payload["configured"] == "hook"
    assert payload["effective"] == "hook"
    assert payload["degraded"] is False
    assert payload["hook_providers"] == ["Claude"]

    # --check must not run the writer: file absent afterwards, exit 0.
    target.unlink()
    check = subprocess.run(
        [sys.executable, str(_SYNC), "--config",
         str(project / ".meta-config" / "project.yaml"), "--check"],
        cwd=str(project), capture_output=True, text=True, timeout=300)
    assert check.returncode == 0, check.stdout[-2000:] + check.stderr[-2000:]
    assert not target.exists()
    assert "viz-source.json" not in check.stdout + check.stderr

    # Behaviour identity: an explicit `hook` and an absent key produce the
    # same --check output byte for byte.
    same_name = tmp_path / "b"
    project_no_key, no_key_result = _sync_project(
        same_name, "ident", "viz:\n  enabled: true\n  mode: full\n")
    assert no_key_result.returncode == 0, no_key_result.stderr[-2000:]
    (project_no_key / ".meta-viz" / "viz-source.json").unlink()
    check_no_key = subprocess.run(
        [sys.executable, str(_SYNC), "--config",
         str(project_no_key / ".meta-config" / "project.yaml"), "--check"],
        cwd=str(project_no_key), capture_output=True, text=True, timeout=300)
    assert check_no_key.returncode == 0, check_no_key.stderr[-2000:]

    def _stable(text: str, root: Path) -> list[str]:
        lines = []
        for line in text.splitlines():
            if "agent-meta sync —" in line or line.startswith(("Logfile:", "Config:")):
                continue
            lines.append(line.replace(str(root), "<PROJECT>"))
        return lines

    stable_check = _stable(check.stdout, project)
    stable_no_key = _stable(check_no_key.stdout, project_no_key)
    assert stable_check, "--check output must not be empty"
    assert stable_check == stable_no_key


_APPEND_RE = __import__("re").compile(
    r'(?:(?P<obj>[\w\.\]\)]+)\.open\(\s*["\']a["\']'
    r'|open\(\s*(?P<target>[^,\n]+),\s*["\']a["\'])')


def _event_append_sites():
    """Return (relpath, line) for append operations on the event-log path."""
    sites = []
    for base in (REPO_ROOT / "scripts", REPO_ROOT / "hooks"):
        for path in sorted(base.rglob("*.py")):
            lines = path.read_text(encoding="utf-8").splitlines()
            for index, line in enumerate(lines):
                match = _APPEND_RE.search(line)
                if not match:
                    continue
                target = match.group("obj") or match.group("target") or ""
                window = "\n".join(lines[max(0, index - 12):index + 1]).lower()
                if ("event" in target.lower()
                        or "events.jsonl" in window
                        or "event_log" in window
                        or "get_event_log_path" in window):
                    sites.append((str(path.relative_to(REPO_ROOT)), index + 1))
    return sites


def test_t7_no_fifth_event_log_writer():
    """AC-1267.1: exactly one append site on the event log (the shared primitive)."""
    sites = _event_append_sites()
    files = [rel for rel, _line in sites]
    assert len(sites) == 1, sites
    assert files == ["scripts/lib/viz.py"], sites


# ---------------------------------------------------------------------------
# T8 — hard gate in sync.py (--check / --validate / --validate-config-only)
# ---------------------------------------------------------------------------

def _make_project(tmp_path: Path, name: str, extra: str = "") -> Path:
    """Write a minimal project config and git-init it (no sync)."""
    from scripts.lib.config import read_version

    project = tmp_path / name
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        _PROJECT_YAML.format(
            version=read_version(REPO_ROOT), name=name, prefix=name[:2], extra=extra),
        encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=str(project), check=True)
    return project


def _run_sync(project: Path, *args: str):
    return subprocess.run(
        [sys.executable, str(_SYNC), "--config",
         str(project / ".meta-config" / "project.yaml"), *args],
        cwd=str(project), capture_output=True, text=True, timeout=300)


def test_t8_viz_source_gate_exit_codes(tmp_path):
    """AC-1479.12 / AC-1479.13: invalid -> exit 1, none -> warning only."""
    bad = _make_project(tmp_path, "bad", "viz:\n  event_source: http\n")
    for flag in ("--validate-config-only", "--check"):
        result = _run_sync(bad, flag)
        assert result.returncode == 1, (flag, result.stdout[-2000:], result.stderr[-2000:])
        assert "viz.event_source" in result.stderr
        assert "http" in result.stderr
        for allowed in EVENT_SOURCES:
            assert allowed in result.stderr

    mcp = _make_project(tmp_path, "ok", "viz:\n  event_source: mcp\n")
    result = _run_sync(mcp, "--validate-config-only")
    assert result.returncode == 0, result.stderr[-2000:]
    assert "viz.event_source" not in result.stderr

    warn_only = _make_project(
        tmp_path, "warn", "viz:\n  enabled: true\n  mode: full\n  event_source: none\n")
    result = _run_sync(warn_only, "--validate-config-only")
    assert result.returncode == 0, result.stderr[-2000:]
    gate_lines = [line for line in result.stderr.splitlines() if "viz.event_source" in line]
    assert len(gate_lines) == 1, result.stderr[-2000:]
    assert gate_lines[0].strip().startswith("!")
    assert not any(line.strip().startswith("X") for line in gate_lines)

    missing_config_gate = _run_sync(warn_only, "--validate-config-only")
    assert missing_config_gate.returncode == 0, missing_config_gate.stderr[-2000:]


def test_t8_provider_agnostic_scan():
    """AC-1479.15: no provider-name branch in any touched runtime module."""
    from scripts.lib.providers import registered_provider_names

    names = registered_provider_names(REPO_ROOT)
    assert names

    files = [
        "scripts/lib/viz.py",
        "scripts/lib/hooks.py",
        "scripts/lib/agent_sync.py",
        "scripts/lib/sync_pipeline.py",
        "scripts/sync.py",
        "scripts/viz-report.py",
    ]
    import re as _re

    for rel in files:
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for name in names:
            quoted = _re.escape(f'"{name}"') + "|" + _re.escape(f"'{name}'")
            forward = _re.compile(rf"\b(?:provider|prov|provider_name)\b[^\n]{{0,30}}(?:==|!=)\s*(?:{quoted})")
            backward = _re.compile(rf"(?:{quoted})\s*(?:==|!=)\s*\b(?:provider|prov|provider_name)\b")
            for pattern in (forward, backward):
                match = pattern.search(text)
                assert match is None, f"{rel}: provider-name branch: {match.group(0)!r}"


# ---------------------------------------------------------------------------
# T9 — corrected viz-log.sh header + rebaseline scope
# ---------------------------------------------------------------------------

_VIZ_LOG_HASH_KEYS = (
    "Claude/.claude/hooks/viz-log.sh",
    "Gemini/.gemini/hooks/viz-log.sh",
)
#: Pinned sha256 of the corrected viz-log.sh render. Literal by design:
#: the post-commit test must not recompute it from the source it guards.
#: The #1593/#1594 hook audit rebaseline moved viz-log.sh here; both provider
#: renders still share this one pinned hash. #1680 moves Gemini's render from
#: the legacy ``.agents/hooks`` tree to the ``gemini-cli`` surface
#: (``.gemini/hooks``) without changing the hash.
_VIZ_LOG_SHA256 = "99081dadef684ce5defa30cb96babda7d3bc0286bc1824d404970fdcc916a3e5"

#: Baseline keys the current UNCOMMITTED rebaseline legitimately re-pins.
#: The earlier #1530/#1531/#1533 batch is already committed in HEAD, so its
#: keys no longer appear in the working-tree diff. #1535 re-pins the
#: protocol-scoped Antigravity adapter: it is deployed only where
#: ``hook_protocol`` is ``antigravity-hooks-json`` (one copy under Gemini),
#: and the translation is inert while all new capability flags stay ``false``.
#: The viz-log.sh pins above are deliberately NOT part of this set:
#: AC-1479.3 keeps its value.
_BATCH_REBASELINE_KEYS = frozenset({
    "Gemini/.agents/hooks/antigravity-json-adapter.sh",
})

#: The provider-isolation rebaseline (no issue): the always-on
#: ``agent-memory-boundary`` rule is delivered through the file channel in the
#: ``default`` preset (its body does not fit below the Codex 32 KiB hard cap),
#: the lazy pointer was shortened and every provider's generated-file-hashes
#: moved. Reasons: ``.meta-config/rebaseline-log.jsonl`` and the rebaseline log
#: in ``tests/test_ac01_render_identity.py``. The viz-log.sh pins above are
#: still not part of it.
_PROVIDER_ISOLATION_REBASELINE_KEYS = frozenset({
    "Claude/.claude/rules/.agent-meta-managed",
    "Claude/.claude/rules/agent-memory-boundary.md",
    "Claude/.meta-config/generated-file-hashes.json",
    "Codex/.agents/skills/.agent-meta-managed",
    "Codex/.agents/skills/agent-memory-boundary/SKILL.md",
    "Codex/.meta-config/generated-file-hashes.json",
    "Codex/AGENTS.md",
    "Continue/.continue/rules/.agent-meta-managed",
    "Continue/.continue/rules/agent-memory-boundary.md",
    "Continue/.meta-config/generated-file-hashes.json",
    "Copilot/.github/instructions/.agent-meta-managed",
    "Copilot/.github/instructions/agent-memory-boundary.instructions.md",
    "Copilot/.meta-config/generated-file-hashes.json",
    "Gemini/.gemini/skills/.agent-meta-managed",
    "Gemini/.gemini/skills/agent-memory-boundary/SKILL.md",
    "Gemini/.meta-config/generated-file-hashes.json",
    "Gemini/AGENTS.md",
    "KimiCode/.kimi-code/skills/.agent-meta-managed",
    "KimiCode/.kimi-code/skills/agent-memory-boundary/SKILL.md",
    "KimiCode/.meta-config/generated-file-hashes.json",
    "KimiCode/AGENTS.md",
    "Mammouth/.mammouth/skills/.agent-meta-managed",
    "Mammouth/.mammouth/skills/agent-memory-boundary/SKILL.md",
    "Mammouth/.meta-config/generated-file-hashes.json",
    "Mammouth/AGENTS.md",
    "Opencode/.meta-config/generated-file-hashes.json",
    "Opencode/.opencode/skills/.agent-meta-managed",
    "Opencode/.opencode/skills/agent-memory-boundary/SKILL.md",
    "Opencode/AGENTS.md",
    "ZCode/.meta-config/generated-file-hashes.json",
    "ZCode/.zcode/skills/.agent-meta-managed",
    "ZCode/.zcode/skills/agent-memory-boundary/SKILL.md",
    "ZCode/AGENTS.md",
})

#: The version-bump rebaseline for #1535: ``VERSION`` moves from
#: ``2.0.0-beta.16`` to ``2.0.0-beta.17``, and every version-bearing render
#: (agent frontmatter, AGENTS.md/CLAUDE.md headers, per-provider project.yaml
#: and ``generated-file-hashes``) follows. Precedent: the rebaseline-log entry
#: "PR A ReqogniLoom activation contract: VERSION 2.0.0-beta.11 moves the
#: rendered version line". The #1535 plugin-component change itself is inert
#: while its two new capability flags stay ``false``, so this set is the
#: version line only. Reason: ``.meta-config/rebaseline-log.jsonl`` entry
#: "version bump for #1535 plugin components". The viz-log.sh pins above are
#: not part of it either.
_VERSION_BUMP_REBASELINE_KEYS = frozenset({
    "Claude/.claude/agents/agent-meta-manager.md",
    "Claude/.claude/agents/agent-meta-scout.md",
    "Claude/.claude/agents/control-framework-assessor.md",
    "Claude/.claude/agents/documenter.md",
    "Claude/.claude/agents/fraud-risk-assessor.md",
    "Claude/.claude/agents/meta-feedback.md",
    "Claude/.claude/agents/risk-based-audit-planner.md",
    "Claude/.meta-config/context-hashes.json",
    "Claude/.meta-config/project.yaml",
    "Claude/CLAUDE.md",
    "Codex/.codex/agents/agent-meta-manager.toml",
    "Codex/.codex/agents/agent-meta-scout.toml",
    "Codex/.codex/agents/control-framework-assessor.toml",
    "Codex/.codex/agents/documenter.toml",
    "Codex/.codex/agents/fraud-risk-assessor.toml",
    "Codex/.codex/agents/meta-feedback.toml",
    "Codex/.codex/agents/risk-based-audit-planner.toml",
    "Codex/.meta-config/project.yaml",
    "Codex/AGENTS.md",
    "Continue/.continue/agents/agent-meta-manager.md",
    "Continue/.continue/agents/agent-meta-scout.md",
    "Continue/.continue/agents/control-framework-assessor.md",
    "Continue/.continue/agents/documenter.md",
    "Continue/.continue/agents/fraud-risk-assessor.md",
    "Continue/.continue/agents/meta-feedback.md",
    "Continue/.continue/agents/risk-based-audit-planner.md",
    "Continue/.continue/config.yaml",
    "Continue/.meta-config/project.yaml",
    "Copilot/.github/agents/agent-meta-manager.agent.md",
    "Copilot/.github/agents/agent-meta-scout.agent.md",
    "Copilot/.github/agents/control-framework-assessor.agent.md",
    "Copilot/.github/agents/documenter.agent.md",
    "Copilot/.github/agents/fraud-risk-assessor.agent.md",
    "Copilot/.github/agents/meta-feedback.agent.md",
    "Copilot/.github/agents/risk-based-audit-planner.agent.md",
    "Copilot/.github/copilot-instructions.md",
    "Copilot/.meta-config/project.yaml",
    "Gemini/.gemini/agents/agent-meta-manager.md",
    "Gemini/.gemini/agents/agent-meta-scout.md",
    "Gemini/.gemini/agents/control-framework-assessor.md",
    "Gemini/.gemini/agents/documenter.md",
    "Gemini/.gemini/agents/fraud-risk-assessor.md",
    "Gemini/.gemini/agents/meta-feedback.md",
    "Gemini/.gemini/agents/risk-based-audit-planner.md",
    "Gemini/.meta-config/project.yaml",
    "Gemini/AGENTS.md",
    "KimiCode/.kimi-code/agents/agent-meta-manager.md",
    "KimiCode/.kimi-code/agents/agent-meta-scout.md",
    "KimiCode/.kimi-code/agents/control-framework-assessor.md",
    "KimiCode/.kimi-code/agents/documenter.md",
    "KimiCode/.kimi-code/agents/fraud-risk-assessor.md",
    "KimiCode/.kimi-code/agents/meta-feedback.md",
    "KimiCode/.kimi-code/agents/risk-based-audit-planner.md",
    "KimiCode/.meta-config/project.yaml",
    "KimiCode/AGENTS.md",
    "Mammouth/.mammouth/agents/agent-meta-manager.md",
    "Mammouth/.mammouth/agents/agent-meta-scout.md",
    "Mammouth/.mammouth/agents/control-framework-assessor.md",
    "Mammouth/.mammouth/agents/documenter.md",
    "Mammouth/.mammouth/agents/fraud-risk-assessor.md",
    "Mammouth/.mammouth/agents/meta-feedback.md",
    "Mammouth/.mammouth/agents/risk-based-audit-planner.md",
    "Mammouth/.meta-config/project.yaml",
    "Mammouth/AGENTS.md",
    "Opencode/.meta-config/project.yaml",
    "Opencode/.opencode/agents/agent-meta-manager.md",
    "Opencode/.opencode/agents/agent-meta-scout.md",
    "Opencode/.opencode/agents/control-framework-assessor.md",
    "Opencode/.opencode/agents/documenter.md",
    "Opencode/.opencode/agents/fraud-risk-assessor.md",
    "Opencode/.opencode/agents/meta-feedback.md",
    "Opencode/.opencode/agents/risk-based-audit-planner.md",
    "Opencode/AGENTS.md",
    "ZCode/.meta-config/project.yaml",
    "ZCode/.zcode/agents/agent-meta-manager.md",
    "ZCode/.zcode/agents/agent-meta-scout.md",
    "ZCode/.zcode/agents/control-framework-assessor.md",
    "ZCode/.zcode/agents/documenter.md",
    "ZCode/.zcode/agents/fraud-risk-assessor.md",
    "ZCode/.zcode/agents/meta-feedback.md",
    "ZCode/.zcode/agents/risk-based-audit-planner.md",
    "ZCode/AGENTS.md",
})

#: The #1592 security-cluster rebaseline: ``repo-containment-impl.sh`` and
#: ``lib/hook_containment_shell.py`` changed, so their two renders per
#: hook-capable provider were re-pinned. The viz-log.sh pins above are still
#: not part of it. Reason: ``.meta-config/rebaseline-log.jsonl`` entry
#: "#1592 security cluster: hook containment and gate changes re-pin changed
#: hook renders".
_SECURITY_1592_REBASELINE_KEYS = frozenset({
    "Claude/.claude/hooks/lib/hook_containment_shell.py",
    "Claude/.claude/hooks/repo-containment-impl.sh",
    "Gemini/.agents/hooks/lib/hook_containment_shell.py",
    "Gemini/.agents/hooks/repo-containment-impl.sh",
})


#: The #1594 hook-source audit fixes harden the deployed hook modules
#: (``hook_dod_push_classify.py``, ``hook_gate_artifact_freshness.py``,
#: ``hook_gate_viz_log.py``, ``hook_guard_policy.py``, ``hook_json_many.py``,
#: ``hook_precompact_checkpoint.py``), ``lifecycle-check.sh`` and the
#: ``release-gates`` scripts. Their two renders per hook-capable provider plus
#: the two provider ``generated-file-hashes.json`` files are re-pinned in one
#: batch; the ``hook_containment_shell.py`` renders belong to the #1592 set
#: above. The #1593/#1594 hook audit rebaseline moved the shared viz-log.sh
#: render (both provider keys carry the one pinned hash), while the viz-log
#: keys stay excluded from the uncommitted-diff rebaseline sets.
_AUDIT_1594_REBASELINE_KEYS = frozenset({
    "Claude/.claude/hooks/lib/hook_dod_push_classify.py",
    "Claude/.claude/hooks/lib/hook_gate_artifact_freshness.py",
    "Claude/.claude/hooks/lib/hook_gate_viz_log.py",
    "Claude/.claude/hooks/lib/hook_guard_policy.py",
    "Claude/.claude/hooks/lib/hook_json_many.py",
    "Claude/.claude/hooks/lib/hook_precompact_checkpoint.py",
    "Claude/.claude/hooks/lifecycle-check.sh",
    "Claude/.claude/hooks/release-gates/.sha256-checksums",
    "Claude/.claude/hooks/release-gates/artifact-freshness.sh",
    "Claude/.meta-config/generated-file-hashes.json",
    "Gemini/.agents/hooks/lib/hook_dod_push_classify.py",
    "Gemini/.agents/hooks/lib/hook_gate_artifact_freshness.py",
    "Gemini/.agents/hooks/lib/hook_gate_viz_log.py",
    "Gemini/.agents/hooks/lib/hook_guard_policy.py",
    "Gemini/.agents/hooks/lib/hook_json_many.py",
    "Gemini/.agents/hooks/lib/hook_precompact_checkpoint.py",
    "Gemini/.agents/hooks/lifecycle-check.sh",
    "Gemini/.agents/hooks/release-gates/.sha256-checksums",
    "Gemini/.agents/hooks/release-gates/artifact-freshness.sh",
    "Gemini/.meta-config/generated-file-hashes.json",
})

#: The #1004 Phase 1 planner plan-contract rebaseline: ``planner.md``
#: ``1.7.1 -> 1.8.0`` rewrites §3 (ten mandatory task fields, the three
#: mandatory sections, the extended task overview, the precedence rules), so the
#: planner render of every provider is re-pinned. Reason:
#: ``.meta-config/rebaseline-log.jsonl`` entry "#1004 planner plan contract
#: phase 1: ten mandatory task fields + three mandatory sections in planner.md
#: 1.8.0 and the writing-plans rule".
_PLANNER_CONTRACT_1004_REBASELINE_KEYS = frozenset({
    "Claude/.claude/agents/planner.md",
    "Codex/.codex/agents/planner.toml",
    "Continue/.continue/agents/planner.md",
    "Copilot/.github/agents/planner.agent.md",
    "Gemini/.gemini/agents/planner.md",
    "KimiCode/.kimi-code/agents/planner.md",
    "Mammouth/.mammouth/agents/planner.md",
    "Opencode/.opencode/agents/planner.md",
    "ZCode/.zcode/agents/planner.md",
})


#: ``--validate`` output hint: ``agent-meta-manager.md`` ``2.3.1 -> 2.3.2``
#: (``--validate`` no longer writes ``sync.log``) re-pins the manager render of
#: the ten providers. Reason: the rebaseline log in
#: ``tests/test_ac01_render_identity.py``.
# 2.0.0-beta.19 release bump: version-only re-render of the AC-01 manifest (the
# same version-bearing files as the #1535 bump; the derived context hashes follow).
_RELEASE_BETA19_REBASELINE_KEYS = frozenset({
    "Claude/.claude/agents/agent-meta-manager.md",
    "Claude/.claude/agents/agent-meta-scout.md",
    "Claude/.claude/agents/control-framework-assessor.md",
    "Claude/.claude/agents/documenter.md",
    "Claude/.claude/agents/fraud-risk-assessor.md",
    "Claude/.claude/agents/meta-feedback.md",
    "Claude/.claude/agents/risk-based-audit-planner.md",
    "Claude/.meta-config/context-hashes.json",
    "Claude/.meta-config/project.yaml",
    "Claude/CLAUDE.md",
    "Codex/.codex/agents/agent-meta-manager.toml",
    "Codex/.codex/agents/agent-meta-scout.toml",
    "Codex/.codex/agents/control-framework-assessor.toml",
    "Codex/.codex/agents/documenter.toml",
    "Codex/.codex/agents/fraud-risk-assessor.toml",
    "Codex/.codex/agents/meta-feedback.toml",
    "Codex/.codex/agents/risk-based-audit-planner.toml",
    "Codex/.meta-config/project.yaml",
    "Codex/AGENTS.md",
    "Continue/.continue/agents/agent-meta-manager.md",
    "Continue/.continue/agents/agent-meta-scout.md",
    "Continue/.continue/agents/control-framework-assessor.md",
    "Continue/.continue/agents/documenter.md",
    "Continue/.continue/agents/fraud-risk-assessor.md",
    "Continue/.continue/agents/meta-feedback.md",
    "Continue/.continue/agents/risk-based-audit-planner.md",
    "Continue/.continue/config.yaml",
    "Continue/.meta-config/project.yaml",
    "Copilot/.github/agents/agent-meta-manager.agent.md",
    "Copilot/.github/agents/agent-meta-scout.agent.md",
    "Copilot/.github/agents/control-framework-assessor.agent.md",
    "Copilot/.github/agents/documenter.agent.md",
    "Copilot/.github/agents/fraud-risk-assessor.agent.md",
    "Copilot/.github/agents/meta-feedback.agent.md",
    "Copilot/.github/agents/risk-based-audit-planner.agent.md",
    "Copilot/.github/copilot-instructions.md",
    "Copilot/.meta-config/project.yaml",
    "Gemini/.gemini/agents/agent-meta-manager.md",
    "Gemini/.gemini/agents/agent-meta-scout.md",
    "Gemini/.gemini/agents/control-framework-assessor.md",
    "Gemini/.gemini/agents/documenter.md",
    "Gemini/.gemini/agents/fraud-risk-assessor.md",
    "Gemini/.gemini/agents/meta-feedback.md",
    "Gemini/.gemini/agents/risk-based-audit-planner.md",
    "Gemini/.meta-config/project.yaml",
    "Gemini/AGENTS.md",
    "Hermes/.hermes/agents/agent-meta-manager.md",
    "Hermes/.hermes/agents/agent-meta-scout.md",
    "Hermes/.hermes/agents/control-framework-assessor.md",
    "Hermes/.hermes/agents/documenter.md",
    "Hermes/.hermes/agents/fraud-risk-assessor.md",
    "Hermes/.hermes/agents/meta-feedback.md",
    "Hermes/.hermes/agents/risk-based-audit-planner.md",
    "Hermes/.meta-config/project.yaml",
    "KimiCode/.kimi-code/agents/agent-meta-manager.md",
    "KimiCode/.kimi-code/agents/agent-meta-scout.md",
    "KimiCode/.kimi-code/agents/control-framework-assessor.md",
    "KimiCode/.kimi-code/agents/documenter.md",
    "KimiCode/.kimi-code/agents/fraud-risk-assessor.md",
    "KimiCode/.kimi-code/agents/meta-feedback.md",
    "KimiCode/.kimi-code/agents/risk-based-audit-planner.md",
    "KimiCode/.meta-config/project.yaml",
    "KimiCode/AGENTS.md",
    "Mammouth/.mammouth/agents/agent-meta-manager.md",
    "Mammouth/.mammouth/agents/agent-meta-scout.md",
    "Mammouth/.mammouth/agents/control-framework-assessor.md",
    "Mammouth/.mammouth/agents/documenter.md",
    "Mammouth/.mammouth/agents/fraud-risk-assessor.md",
    "Mammouth/.mammouth/agents/meta-feedback.md",
    "Mammouth/.mammouth/agents/risk-based-audit-planner.md",
    "Mammouth/.meta-config/project.yaml",
    "Mammouth/AGENTS.md",
    "Opencode/.meta-config/project.yaml",
    "Opencode/.opencode/agents/agent-meta-manager.md",
    "Opencode/.opencode/agents/agent-meta-scout.md",
    "Opencode/.opencode/agents/control-framework-assessor.md",
    "Opencode/.opencode/agents/documenter.md",
    "Opencode/.opencode/agents/fraud-risk-assessor.md",
    "Opencode/.opencode/agents/meta-feedback.md",
    "Opencode/.opencode/agents/risk-based-audit-planner.md",
    "Opencode/AGENTS.md",
    "ZCode/.meta-config/project.yaml",
    "ZCode/.zcode/agents/agent-meta-manager.md",
    "ZCode/.zcode/agents/agent-meta-scout.md",
    "ZCode/.zcode/agents/control-framework-assessor.md",
    "ZCode/.zcode/agents/documenter.md",
    "ZCode/.zcode/agents/fraud-risk-assessor.md",
    "ZCode/.zcode/agents/meta-feedback.md",
    "ZCode/.zcode/agents/risk-based-audit-planner.md",
    "ZCode/AGENTS.md",
})

_VALIDATE_HINT_REBASELINE_KEYS = frozenset({
    "Claude/.claude/agents/agent-meta-manager.md",
    "Codex/.codex/agents/agent-meta-manager.toml",
    "Continue/.continue/agents/agent-meta-manager.md",
    "Copilot/.github/agents/agent-meta-manager.agent.md",
    "Gemini/.gemini/agents/agent-meta-manager.md",
    "Hermes/.hermes/agents/agent-meta-manager.md",
    "KimiCode/.kimi-code/agents/agent-meta-manager.md",
    "Mammouth/.mammouth/agents/agent-meta-manager.md",
    "Opencode/.opencode/agents/agent-meta-manager.md",
    "ZCode/.zcode/agents/agent-meta-manager.md",
})


def _expected_baseline_delta(expected, current: dict, head: dict) -> tuple:
    """``(added, removed)`` line counts a rebaseline of *expected* keys produces.

    Derived from the two manifest states instead of a magic number: a key absent
    in HEAD is one added line, a key present in both with a different hash is one
    added plus one removed line, a vanished key is one removed line.
    """
    added = removed = 0
    for key in expected:
        in_head, in_current = key in head, key in current
        if in_head and in_current:
            if head[key] != current[key]:
                added += 1
                removed += 1
        elif in_current:
            added += 1
        elif in_head:
            removed += 1
    return added, removed


#: The #1767 native ask-user default rebaseline: the shared rule/snippet and
#: role updates move the changed role renders, the new rule/skill files, the
#: lifecycle-tasks rule reference and every provider's generated-file-hashes.
_ASK_USER_DEFAULT_1767_REBASELINE_KEYS = frozenset({
    "Claude/.claude/agents/agent-meta-manager.md",
    "Claude/.claude/agents/bug-feature-analyzer.md",
    "Claude/.claude/agents/developer.md",
    "Claude/.claude/agents/frontend-component-engineer.md",
    "Claude/.claude/agents/ideation.md",
    "Claude/.claude/agents/orchestrator.md",
    "Claude/.claude/rules/.agent-meta-managed",
    "Claude/.claude/rules/ask-user-default.md",
    "Claude/.claude/rules/lifecycle-tasks.md",
    "Claude/.meta-config/generated-file-hashes.json",
    "Codex/.agents/skills/.agent-meta-managed",
    "Codex/.agents/skills/ask-user-default/SKILL.md",
    "Codex/.codex/agents/agent-meta-manager.toml",
    "Codex/.codex/agents/bug-feature-analyzer.toml",
    "Codex/.codex/agents/developer.toml",
    "Codex/.codex/agents/frontend-component-engineer.toml",
    "Codex/.codex/agents/ideation.toml",
    "Codex/.codex/agents/orchestrator.toml",
    "Codex/.meta-config/generated-file-hashes.json",
    "Codex/AGENTS.md",
    "Continue/.continue/agents/agent-meta-manager.md",
    "Continue/.continue/agents/bug-feature-analyzer.md",
    "Continue/.continue/agents/developer.md",
    "Continue/.continue/agents/frontend-component-engineer.md",
    "Continue/.continue/agents/ideation.md",
    "Continue/.continue/agents/orchestrator.md",
    "Continue/.continue/rules/.agent-meta-managed",
    "Continue/.continue/rules/ask-user-default.md",
    "Continue/.continue/rules/lifecycle-tasks.md",
    "Continue/.meta-config/generated-file-hashes.json",
    "Copilot/.github/agents/agent-meta-manager.agent.md",
    "Copilot/.github/agents/bug-feature-analyzer.agent.md",
    "Copilot/.github/agents/developer.agent.md",
    "Copilot/.github/agents/frontend-component-engineer.agent.md",
    "Copilot/.github/agents/ideation.agent.md",
    "Copilot/.github/agents/orchestrator.agent.md",
    "Copilot/.github/instructions/.agent-meta-managed",
    "Copilot/.github/instructions/ask-user-default.instructions.md",
    "Copilot/.github/instructions/lifecycle-tasks.instructions.md",
    "Copilot/.meta-config/generated-file-hashes.json",
    "Gemini/.gemini/agents/agent-meta-manager.md",
    "Gemini/.gemini/agents/bug-feature-analyzer.md",
    "Gemini/.gemini/agents/developer.md",
    "Gemini/.gemini/agents/frontend-component-engineer.md",
    "Gemini/.gemini/agents/ideation.md",
    "Gemini/.gemini/agents/orchestrator.md",
    "Gemini/.gemini/skills/.agent-meta-managed",
    "Gemini/.gemini/skills/ask-user-default/SKILL.md",
    "Gemini/.meta-config/generated-file-hashes.json",
    "Gemini/AGENTS.md",
    "Hermes/.hermes/agents/agent-meta-manager.md",
    "Hermes/.hermes/agents/bug-feature-analyzer.md",
    "Hermes/.hermes/agents/developer.md",
    "Hermes/.hermes/agents/frontend-component-engineer.md",
    "Hermes/.hermes/agents/ideation.md",
    "Hermes/.hermes/agents/orchestrator.md",
    "Hermes/AGENTS.md",
    "KimiCode/.kimi-code/agents/agent-meta-manager.md",
    "KimiCode/.kimi-code/agents/bug-feature-analyzer.md",
    "KimiCode/.kimi-code/agents/developer.md",
    "KimiCode/.kimi-code/agents/frontend-component-engineer.md",
    "KimiCode/.kimi-code/agents/ideation.md",
    "KimiCode/.kimi-code/agents/orchestrator.md",
    "KimiCode/.kimi-code/skills/.agent-meta-managed",
    "KimiCode/.kimi-code/skills/ask-user-default/SKILL.md",
    "KimiCode/.meta-config/generated-file-hashes.json",
    "KimiCode/AGENTS.md",
    "Mammouth/.mammouth/agents/agent-meta-manager.md",
    "Mammouth/.mammouth/agents/bug-feature-analyzer.md",
    "Mammouth/.mammouth/agents/developer.md",
    "Mammouth/.mammouth/agents/frontend-component-engineer.md",
    "Mammouth/.mammouth/agents/ideation.md",
    "Mammouth/.mammouth/agents/orchestrator.md",
    "Mammouth/.mammouth/skills/.agent-meta-managed",
    "Mammouth/.mammouth/skills/ask-user-default/SKILL.md",
    "Mammouth/.meta-config/generated-file-hashes.json",
    "Mammouth/AGENTS.md",
    "Opencode/.meta-config/generated-file-hashes.json",
    "Opencode/.opencode/agents/agent-meta-manager.md",
    "Opencode/.opencode/agents/bug-feature-analyzer.md",
    "Opencode/.opencode/agents/developer.md",
    "Opencode/.opencode/agents/frontend-component-engineer.md",
    "Opencode/.opencode/agents/ideation.md",
    "Opencode/.opencode/agents/orchestrator.md",
    "Opencode/.opencode/skills/.agent-meta-managed",
    "Opencode/.opencode/skills/ask-user-default/SKILL.md",
    "Opencode/AGENTS.md",
    "ZCode/.meta-config/generated-file-hashes.json",
    "ZCode/.zcode/agents/agent-meta-manager.md",
    "ZCode/.zcode/agents/bug-feature-analyzer.md",
    "ZCode/.zcode/agents/developer.md",
    "ZCode/.zcode/agents/frontend-component-engineer.md",
    "ZCode/.zcode/agents/ideation.md",
    "ZCode/.zcode/agents/orchestrator.md",
    "ZCode/.zcode/skills/.agent-meta-managed",
    "ZCode/.zcode/skills/ask-user-default/SKILL.md",
    "ZCode/AGENTS.md",
})

def test_t9_rebaseline_scope():
    """AC-1479.3: header corrected, artefact skipped, viz-log pin tracked.

    Any uncommitted manifest diff must be exactly the documented #1530/#1533
    hook rebaseline (``_BATCH_REBASELINE_KEYS``) or one of the later documented
    rebaseline sets; the two viz-log.sh keys are excluded from those sets and
    share one pinned hash, moved by the #1593/#1594 hook audit rebaseline.
    """
    header = (REPO_ROOT / "hooks" / "1-generic" / "viz-log.sh").read_text(
        encoding="utf-8").splitlines()[:18]
    assert not any("ONLY copied and enabled" in line for line in header)
    assert any("viz.event_source" in line for line in header)
    assert any("ALWAYS copied" in line for line in header)

    from tests.test_ac01_render_identity import _SKIP_RE

    assert _SKIP_RE.search("Claude/.meta-viz/viz-source.json")
    assert not _SKIP_RE.search("Claude/.claude/agents/developer.md")

    # AC-1479.3 required hook_gate_viz_log.py byte-identical for the #1479
    # viz.event_source PR. The #1594 audit fix supersedes that pin: it hardens
    # the module's root resolution, so the file is now part of the documented
    # #1594 rebaseline set instead of an asserted-empty diff.
    baseline = json.loads(
        (REPO_ROOT / "tests" / "fixtures" / "ac01-baseline" / "hashes.json").read_text(
            encoding="utf-8"))
    for key in _VIZ_LOG_HASH_KEYS:
        assert baseline[key] == _VIZ_LOG_SHA256, key

    # Before the PR is committed, the working tree may differ from HEAD; the
    # diff then has to name only documented rebaseline keys. #1535 re-pins the
    # protocol-scoped Antigravity adapter (``_BATCH_REBASELINE_KEYS``), the
    # provider-isolation change re-pins the memory-boundary delivery
    # (``_PROVIDER_ISOLATION_REBASELINE_KEYS``) and the #1535 version bump
    # re-renders the version-bearing files (``_VERSION_BUMP_REBASELINE_KEYS``);
    # the viz-log.sh keys above stay excluded from this set (their #1593/#1594
    # hook audit rebaseline is committed). A documented key that is not
    # actually changed (its batch was committed meanwhile) is excluded instead
    # of failing the equality.
    numstat = subprocess.run(
        ["git", "diff", "--numstat", "HEAD", "--", "tests/fixtures/ac01-baseline/hashes.json"],
        cwd=str(REPO_ROOT), capture_output=True, text=True)
    if numstat.stdout.strip():
        added, removed, _path = numstat.stdout.split()
        head_manifest = json.loads(subprocess.run(
            ["git", "show", "HEAD:tests/fixtures/ac01-baseline/hashes.json"],
            cwd=str(REPO_ROOT), capture_output=True, text=True, check=True).stdout)
        documented = (
            _BATCH_REBASELINE_KEYS
            | _PROVIDER_ISOLATION_REBASELINE_KEYS
            | _VERSION_BUMP_REBASELINE_KEYS
            | _SECURITY_1592_REBASELINE_KEYS
            | _AUDIT_1594_REBASELINE_KEYS
            | _PLANNER_CONTRACT_1004_REBASELINE_KEYS
            | _VALIDATE_HINT_REBASELINE_KEYS
            | _RELEASE_BETA19_REBASELINE_KEYS
            | _ASK_USER_DEFAULT_1767_REBASELINE_KEYS
        )
        expected_keys = {
            key for key in documented
            if head_manifest.get(key) != baseline.get(key)
            or (key in head_manifest) != (key in baseline)
        }
        assert (added, removed) == tuple(
            str(n) for n in _expected_baseline_delta(expected_keys, baseline, head_manifest)
        ), numstat.stdout
        diff = subprocess.run(
            ["git", "diff", "-U0", "HEAD", "--", "tests/fixtures/ac01-baseline/hashes.json"],
            cwd=str(REPO_ROOT), capture_output=True, text=True).stdout
        changed = [line for line in diff.splitlines()
                   if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
        changed_keys = {
            line[2:].strip().split('"')[1] for line in changed
        }
        assert changed_keys == expected_keys, (
            sorted(changed_keys ^ expected_keys), changed)
        for key in _VIZ_LOG_HASH_KEYS:
            assert key not in changed_keys, (key, changed)


def test_t4_write_event_source_ignores_custom_event_log(tmp_path):
    """The artefact lives in the real viz dir, not next to a custom event_log.

    The four event-log writers hard-code ``VIZ_DIR = ".meta-viz"`` via
    ``get_event_log_path``; ``viz.event_log`` is not honoured (pre-existing
    gap). Writer and reader must therefore agree on that same directory.
    """
    from scripts.lib.viz import (
        VIZ_SOURCE_FILENAME,
        get_event_log_path,
        get_viz_dir,
        read_event_source,
        write_event_source,
    )

    config = _cfg(event_log="custom/events.jsonl")
    payload = write_event_source(
        tmp_path, REPO_ROOT, config, log=SyncLog(), dry_run=False,
        provider_config={}, active_providers=[])

    target = get_viz_dir(tmp_path) / VIZ_SOURCE_FILENAME
    assert target.exists()
    assert target.parent == get_event_log_path(tmp_path).parent
    assert not (tmp_path / "custom" / VIZ_SOURCE_FILENAME).exists()
    assert read_event_source(tmp_path) == payload


# ---------------------------------------------------------------------------
# Review round: hooks.py messaging, --check suppression, transition, AC-1479.3/4
# ---------------------------------------------------------------------------

def _viz_log_pretool_entries(project: Path):
    """(event, command) of every registration whose command ends in viz-log.sh."""
    settings = json.loads(
        (project / ".claude" / "settings.json").read_text(encoding="utf-8"))
    entries = []
    for event, groups in (settings.get("hooks") or {}).items():
        for group in groups or []:
            for hook in group.get("hooks") or []:
                command = str(hook.get("command", ""))
                if command.endswith("viz-log.sh"):
                    entries.append((event, command))
    return entries


def test_t5_viz_log_messaging_names_real_cause(tmp_path):
    """F1: D5 only for event_source != hook; disabled viz-log names the cause."""
    hooks_on = "hooks:\n  viz-log:\n    enabled: true\n"

    def _viz_log_generic_advice(stdout: str) -> bool:
        return any("viz-log.sh" in line and 'add "hooks"' in line
                   for line in stdout.splitlines())

    # (a) viz disabled + explicit enable: no D5 warning (event_source not
    # evaluated), specific note instead of the ineffective opt-in advice.
    project, result = _sync_project(
        tmp_path, "msg-viz-off",
        "viz:\n  enabled: false\n  mode: full\n" + hooks_on)
    assert result.returncode == 0, result.stderr[-2000:]
    assert "viz-log.sh" not in (project / ".claude" / "settings.json").read_text(
        encoding="utf-8")
    assert "hooks.viz-log.enabled" not in result.stderr
    assert result.stdout.count("copied (not registered) — viz.enabled is false") == 1
    assert not _viz_log_generic_advice(result.stdout)

    # (b) mcp + explicit enable: one D5 warning, note names event_source.
    project, result = _sync_project(
        tmp_path, "msg-mcp",
        "viz:\n  enabled: true\n  mode: full\n  event_source: mcp\n" + hooks_on)
    assert result.returncode == 0, result.stderr[-2000:]
    warning_lines = [line for line in result.stderr.splitlines()
                     if line.startswith("  !") and "viz.event_source" in line]
    assert len(warning_lines) == 1, result.stderr[-2000:]
    assert "hooks.viz-log.enabled" in warning_lines[0]
    assert result.stdout.count("copied (not registered) — event_source: mcp") == 1
    assert not _viz_log_generic_advice(result.stdout)

    # (c) mode not dynamic/full: note names the mode, no warning.
    project, result = _sync_project(
        tmp_path, "msg-mode",
        "viz:\n  enabled: true\n  mode: static\n  event_source: hook\n")
    assert result.returncode == 0, result.stderr[-2000:]
    assert "viz.mode 'static' is not dynamic/full" in result.stdout
    assert "hooks.viz-log.enabled" not in result.stderr
    assert not _viz_log_generic_advice(result.stdout)

    # (d) none: note names the source, no warning without explicit enable.
    project, result = _sync_project(
        tmp_path, "msg-none",
        "viz:\n  enabled: true\n  mode: full\n  event_source: none\n")
    assert result.returncode == 0, result.stderr[-2000:]
    assert result.stdout.count("copied (not registered) — event_source: none") == 1
    assert "hooks.viz-log.enabled" not in result.stderr
    assert not _viz_log_generic_advice(result.stdout)


def test_t5_viz_source_warning_suppressed_in_check(tmp_path):
    """F2 / AC-1479.7d: the D5 warning stays silent under --check."""
    project, normal = _sync_project(
        tmp_path, "check-warn",
        "viz:\n  enabled: true\n  mode: full\n  event_source: mcp\n"
        "hooks:\n  viz-log:\n    enabled: true\n")
    assert normal.returncode == 0, normal.stderr[-2000:]
    normal_warnings = [line for line in normal.stderr.splitlines()
                       if line.startswith("  !") and "hooks.viz-log.enabled" in line]
    assert len(normal_warnings) == 1

    check = _run_sync(project, "--check")
    assert check.returncode == 0, check.stdout[-2000:] + check.stderr[-2000:]
    assert "hooks.viz-log.enabled" not in check.stderr
    assert "viz.event_source" not in check.stderr
    assert not any(line.startswith("  !") and "viz-log" in line
                   for line in check.stderr.splitlines())
    # Rev. 1.5 AC-1479.7d: the note wording is allowed to change under --check.
    assert "copied (not registered) — event_source: mcp" in check.stdout


def test_ac1479_3_settings_entry_identical_with_and_without_key(tmp_path):
    """AC-1479.3 (settings half): one PreToolUse entry, byte-identical files."""
    project, first = _sync_project(
        tmp_path, "ac3-settings",
        "viz:\n  enabled: true\n  mode: full\n  event_source: hook\n")
    assert first.returncode == 0, first.stderr[-2000:]
    settings_with_key = (project / ".claude" / "settings.json").read_bytes()
    entries_with_key = _viz_log_pretool_entries(project)
    assert len(entries_with_key) == 1, entries_with_key
    assert entries_with_key[0][0] == "PreToolUse"

    # Same project, key removed: the rendered settings must not change at all.
    _write_project_config(project, "ac3-settings", "viz:\n  enabled: true\n  mode: full\n")
    second = _run_sync(project)
    assert second.returncode == 0, second.stdout[-2000:] + second.stderr[-2000:]
    settings_without_key = (project / ".claude" / "settings.json").read_bytes()
    entries_without_key = _viz_log_pretool_entries(project)
    assert len(entries_without_key) == 1, entries_without_key
    assert entries_without_key[0][0] == "PreToolUse"
    assert settings_with_key == settings_without_key


def test_ac1479_4_mcp_cli_writes_one_event(tmp_path):
    """AC-1479.4(d): the mcp/CLI path writes exactly one parsable event line."""
    root = tmp_path / "mcp-cli"
    root.mkdir()
    # cwd deliberately differs from --root: the flag must be honoured, not the
    # upward discovery from the working directory.
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "viz-logger.py"),
         "--root", str(root), "--event", "agent_start", "--agent", "developer"],
        cwd=str(tmp_path), capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr[-2000:]

    event_log = root / ".meta-viz" / "events.jsonl"
    lines = event_log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1, lines
    event = json.loads(lines[0])
    assert event["event"] == "agent_start"


def test_t5_registration_transition_hook_mcp_hook(tmp_path):
    """F7: the entry follows the source across hook -> mcp -> hook."""
    block = "viz:\n  enabled: true\n  mode: full\n  event_source: {source}\n"
    project, first = _sync_project(
        tmp_path, "transition", block.format(source="hook"))
    assert first.returncode == 0, first.stderr[-2000:]
    assert len(_viz_log_pretool_entries(project)) == 1

    _write_project_config(project, "transition", block.format(source="mcp"))
    second = _run_sync(project)
    assert second.returncode == 0, second.stderr[-2000:]
    assert _viz_log_pretool_entries(project) == []

    _write_project_config(project, "transition", block.format(source="hook"))
    third = _run_sync(project)
    assert third.returncode == 0, third.stderr[-2000:]
    assert len(_viz_log_pretool_entries(project)) == 1


def test_t5_viz_disabled_overrides_explicit_hook_enable(tmp_path):
    """F10 / Vorrang row 1: viz.enabled false wins over hooks.viz-log.enabled."""
    project, result = _sync_project(
        tmp_path, "viz-off-explicit",
        "viz:\n  enabled: false\n  mode: full\n"
        "hooks:\n  viz-log:\n    enabled: true\n")
    assert result.returncode == 0, result.stderr[-2000:]
    settings = (project / ".claude" / "settings.json").read_text(encoding="utf-8")
    assert "viz-log.sh" not in settings
    assert "hooks.viz-log.enabled" not in result.stderr
    assert (project / ".claude" / "hooks" / "viz-log.sh").exists()
