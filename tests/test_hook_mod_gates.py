"""Direct, CLI and deployment tests for the extracted gate-hook modules.

Issue #1238c2 moves the artifact-freshness parser and the visualization event
logger into flat modules next to ``hook_common.sh``.  The release gate keeps its
pass/fail exit codes and Python-missing self-skip; the logger remains fail-open.
"""
from __future__ import annotations

import ast
import contextlib
import importlib.util
import inspect
import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import get_type_hints

import pytest

from tests.timeouts import SCRIPT_TIMEOUT

_REPO_ROOT = Path(__file__).resolve().parent.parent
_HOOKS_DIR = _REPO_ROOT / "hooks" / "1-generic"
_LIB_DIR = _HOOKS_DIR / "lib"
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.hook_plugins import sync_hook_lib, sync_release_gates  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_BASH = shutil.which("bash") or "bash"
_MODULES = ("hook_gate_artifact_freshness.py", "hook_gate_viz_log.py")
_INLINE_PY_RX = re.compile(
    r"""<<-?\s*["']?PY(EOF)?["']?|(?:python3?|["']?\$_PY["']?)\s+-(?:\s|c\s)"""
)
# Allowlist entries are keyed by hook file name plus a content anchor (regex)
# that identifies the allowed line, never by line number (#1376).
_INLINE_PY_ALLOWLIST = {
    ("auto-github-release.sh", r"AGR_AGENT_META_ROOT="): (
        '"$_PY" -c',
        "Outside the #1238 hook-extraction scope; this is the existing thin "
        "bridge that imports lib.auto_github_release.main.",
    ),
    ("repo-containment-impl.sh", r"os\.path\.realpath\(sys\.argv\[1\]\)"): (
        '"$_PY" -c',
        "Trivial one-line os.path.realpath bridge with no control flow; "
        "extracting it would add a module dependency to the security hot path.",
    ),
    ("config-change-guard.sh", r"\$GUARDS"): (
        '"$_PY" -',
        "Self-contained decision heredoc (read the changed settings JSON, scan "
        "for the managed guard names) with no logic shared with the shell; "
        "extracting it would add a deployed-module dependency to an opt-in "
        "fail-open hook.",
    ),
    ("subagent-lifecycle.sh", r"\$_PY"): (
        '"$_PY" -c',
        "Tiny JSON envelope emitter (json.dumps of one additionalContext "
        "object from an event name plus capped text); the shell only builds "
        "the input, so a module would add a deployment dependency without "
        "sharing logic.",
    ),
    # antigravity-json-adapter.sh v1.4.1 (#1579): payload translation and
    # event read use quoted heredocs with the payload on fd 3 (no shell
    # expansion of embedded Python, so backticks in comments are inert).
    ("antigravity-json-adapter.sh", r'\$INPUT" \| "\$PY" - 3<&0 <<'): (
        '"$PY" - 3<&0 <<\'PY\'',
        "v1.4.1 (#1579): self-contained payload translator; the double-quoted "
        "-c string expanded backticks in Python comments as shell command "
        "substitution (stderr noise, uncontrolled PATH lookup).",
    ),
    ("antigravity-json-adapter.sh", r'\$TRANSLATED" \| "\$PY" - 3<&0 <<'): (
        '"$PY" - 3<&0 <<\'PY\'',
        "v1.4.1 (#1579): self-contained event-name reader; quoted heredoc with "
        "the payload on fd 3, no shell expansion of embedded Python.",
    ),
    ("antigravity-json-adapter.sh", r'3<"\$_ERR_FILE" <<'): (
        '"$PY" - 3<"$_ERR_FILE" <<\'PY\'',
        "v1.4.1 (#1579): self-contained PreToolUse deny-reason emitter; "
        "reads stderr via fd 3 from a quoted heredoc like the other verdict "
        "translators.",
    ),
    # antigravity-json-adapter.sh v1.4.0 (#1535): two self-contained verdict
    # translators at the Antigravity <-> Claude contract boundary.
    ("antigravity-json-adapter.sh", r"\$_TARGET_EXIT"): (
        '"$_TARGET_EXIT" <<\'PY\'',
        "v1.4.0 (#1535): self-contained Stop verdict translator (block "
        "verdict from exit 2 + stderr or the Claude decision JSON -> "
        "Antigravity's continue decision); it only reads the two temp files "
        "and shares no logic with the shell branch that selects it.",
    ),
    ("antigravity-json-adapter.sh", r'"\$PY" - "\$_OUT_FILE" <<'): (
        '"$_OUT_FILE" <<\'PY\'',
        "v1.4.0 (#1535): self-contained SessionStart context translator "
        "(hookSpecificOutput.additionalContext or plain stdout -> "
        "injectSteps systemMessage); a module would add a deployment "
        "dependency for a single verdict shape.",
    ),
}


def _scan_inline_py(sources):
    """Return [(file_name, line_text)] of non-comment inline-Python lines."""
    found = []
    for name, text in sources:
        for line in text.splitlines():
            if line.lstrip().startswith("#"):
                continue
            if _INLINE_PY_RX.search(line):
                found.append((name, line.strip()))
    return found


def _match_allowlist(found):
    """Map each allowlist key to the found lines it anchors; return (hits, unmatched)."""
    hits = {key: [] for key in _INLINE_PY_ALLOWLIST}
    unmatched = []
    for name, line in found:
        keys = [k for k in hits if k[0] == name and re.search(k[1], line)]
        assert len(keys) <= 1, f"ambiguous allowlist anchors for {line!r}: {keys}"
        if keys:
            hits[keys[0]].append(line)
        else:
            unmatched.append((name, line))
    return hits, unmatched


def _inline_py_sources():
    paths = sorted(_HOOKS_DIR.glob("*.sh")) + [_LIB_DIR / "hook_common.sh"]
    return [(p.name, p.read_text(encoding="utf-8")) for p in paths]


def _load_module(filename: str):
    path = _LIB_DIR / filename
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _call(module, argv, stdin: str = ""):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        rc = module.main(argv, stdin)
    return rc, stdout.getvalue(), stderr.getvalue()


def _clean_env(**extra) -> dict:
    env = {key: value for key, value in os.environ.items()
           if not key.startswith("AGENT_META_")}
    for key in ("CLAUDE_PROJECT_DIR", "AGENT_NAME", "AGENT_PROVIDER",
                "PRE_RELEASE_GATE_ENABLED", "PROJECT_ROOT"):
        env.pop(key, None)
    env.update(extra)
    return env


def _git(repo: Path, *args: str, timestamp: int | None = None) -> None:
    env = dict(os.environ)
    if timestamp is not None:
        date = f"@{timestamp} +0000"
        env["GIT_AUTHOR_DATE"] = date
        env["GIT_COMMITTER_DATE"] = date
    subprocess.run(
        ["git", *args], cwd=str(repo), env=env, capture_output=True, text=True,
        check=True, timeout=SCRIPT_TIMEOUT,
    )


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test")
    return root


def _write_artifact_config(repo: Path, body: str) -> Path:
    meta = repo / ".meta-config"
    meta.mkdir(exist_ok=True)
    path = meta / "generated-artifacts.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def _deploy_hooks(project_root: Path) -> Path:
    project_root.mkdir(parents=True, exist_ok=True)
    provider = "runtime"
    provider_config = {
        provider: {
            "hooks_dir": ".runtime/hooks",
            "has_hooks": True,
            "hook_protocol": "claude-code-json",
        }
    }
    sync_hook_lib(
        _REPO_ROOT, project_root, {"platforms": []}, SyncLog(), dry_run=False,
        provider=provider, provider_config=provider_config,
    )
    sync_release_gates(
        _REPO_ROOT, project_root, {"platforms": []}, SyncLog(), dry_run=False,
        provider=provider, provider_config=provider_config,
        release_gates_resolved={"artifact-freshness": True},
    )
    hooks = project_root / ".runtime" / "hooks"
    shutil.copy2(_HOOKS_DIR / "viz-log.sh", hooks / "viz-log.sh")
    return hooks


@pytest.mark.parametrize("filename", _MODULES)
def test_module_contract_python39_stdlib_and_provider_neutral(filename):
    module = _load_module(filename)
    signature = inspect.signature(module.main)
    assert list(signature.parameters) == ["argv", "stdin"]
    hints = get_type_hints(module.main)
    assert hints["argv"] == list[str]
    assert hints["stdin"] is str
    assert hints["return"] is int

    path = _LIB_DIR / filename
    assert path.parent == _LIB_DIR
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=filename, feature_version=(3, 9))
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
    assert imports <= {
        "__future__", "datetime", "glob", "json", "os", "pathlib", "subprocess", "sys",
    }
    for provider_name in ("Claude", "Gemini", "Codex", "Copilot", "OpenCode"):
        assert provider_name not in source
    assert not re.search(
        r"ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|BEGIN [A-Z ]*PRIVATE KEY",
        source,
    )


def test_artifact_freshness_parser_globs_quotes_and_missing_source(
    repo, monkeypatch
):
    (repo / "src").mkdir()
    (repo / "dist").mkdir()
    (repo / "src" / "schema.py").write_text("source", encoding="utf-8")
    (repo / "dist" / "schema.json").write_text("generated", encoding="utf-8")
    config = _write_artifact_config(
        repo,
        "# ignored comment\n"
        "other: ignored\n"
        "artifacts:\n"
        "  - source: \"src/*.py\"\n"
        "    generated: 'dist/schema.json'\n"
        "  - source: missing.txt\n"
        "    generated: missing.json\n",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "artifacts", timestamp=100)
    monkeypatch.chdir(repo)

    result = _call(
        _load_module("hook_gate_artifact_freshness.py"),
        [str(config), "artifact-freshness"],
        "stdin is ignored",
    )
    assert result == (
        0,
        "[SKIP] artifact-freshness: source not found: missing.txt\n"
        "[INFO] artifact-freshness: checked 1 artifact pair(s), all fresh\n",
        "",
    )


def test_artifact_freshness_reports_missing_and_stale_generated(repo, monkeypatch):
    (repo / "source.txt").write_text("v1", encoding="utf-8")
    (repo / "generated.txt").write_text("v1", encoding="utf-8")
    (repo / "missing-source.txt").write_text("v1", encoding="utf-8")
    config = _write_artifact_config(
        repo,
        "artifacts:\n"
        "  - source: source.txt\n"
        "    generated: generated.txt\n"
        "  - source: missing-source.txt\n"
        "    generated: absent.txt\n",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "v1", timestamp=100)
    (repo / "source.txt").write_text("v2", encoding="utf-8")
    _git(repo, "add", "source.txt")
    _git(repo, "commit", "-q", "-m", "v2", timestamp=200)
    monkeypatch.chdir(repo)

    result = _call(
        _load_module("hook_gate_artifact_freshness.py"),
        [str(config), "artifact-freshness"],
        "",
    )
    assert result == (
        1,
        "[FAIL] artifact-freshness: generated.txt is older than its source "
        "source.txt — rebuild required\n"
        "[FAIL] artifact-freshness: absent.txt (from missing-source.txt) — "
        "generated artifact missing\n",
        "",
    )


def test_artifact_freshness_untracked_generated_uses_filesystem_mtime(
    repo, monkeypatch
):
    (repo / "source.txt").write_text("v1", encoding="utf-8")
    config = _write_artifact_config(
        repo,
        "artifacts:\n  - source: source.txt\n    generated: generated.txt\n",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "source", timestamp=100)
    generated = repo / "generated.txt"
    generated.write_text("generated", encoding="utf-8")
    os.utime(generated, (300, 300))
    monkeypatch.chdir(repo)

    assert _call(
        _load_module("hook_gate_artifact_freshness.py"),
        [str(config), "artifact-freshness"], "",
    ) == (
        0,
        "[INFO] artifact-freshness: checked 1 artifact pair(s), all fresh\n",
        "",
    )


def test_artifact_freshness_parses_generated_before_source(repo, monkeypatch):
    """The documented order is the common case; the reversed key order must
    not silently drop the pair (the parser only matched '- source:')."""
    (repo / "source.txt").write_text("v1", encoding="utf-8")
    (repo / "generated.txt").write_text("v1", encoding="utf-8")
    config = _write_artifact_config(
        repo,
        "artifacts:\n"
        "  - generated: generated.txt\n"
        "    source: source.txt\n",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "v1", timestamp=100)
    monkeypatch.chdir(repo)

    assert _call(
        _load_module("hook_gate_artifact_freshness.py"),
        [str(config), "artifact-freshness"], "",
    ) == (
        0,
        "[INFO] artifact-freshness: checked 1 artifact pair(s), all fresh\n",
        "",
    )


def test_artifact_freshness_unreadable_config_fails_closed(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    missing = tmp_path / "missing.yaml"

    rc, out, err = _call(
        _load_module("hook_gate_artifact_freshness.py"),
        [str(missing), "artifact-freshness"], "",
    )

    assert rc == 1
    assert err == ""
    assert out.startswith("[FAIL] artifact-freshness: cannot read config ")
    assert "missing.yaml" in out


def test_artifact_freshness_prefers_git_history_over_filesystem_mtime(
    repo, monkeypatch
):
    (repo / "source.txt").write_text("v1", encoding="utf-8")
    (repo / "generated.txt").write_text("v1", encoding="utf-8")
    config = _write_artifact_config(
        repo,
        "artifacts:\n  - source: source.txt\n    generated: generated.txt\n",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "v1", timestamp=100)
    os.utime(repo / "source.txt", (999, 999))
    monkeypatch.chdir(repo)

    assert _call(
        _load_module("hook_gate_artifact_freshness.py"),
        [str(config), "artifact-freshness"], "",
    )[0] == 0


def test_viz_log_builds_fixed_event_and_truncates_command(tmp_path, monkeypatch):
    """#1267: the hook builds the CLI arguments; the shared writer persists them."""
    module = _load_module("hook_gate_viz_log.py")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("AGENT_NAME", "tester")
    monkeypatch.setenv("AGENT_PROVIDER", "runtime")
    command = "printf 'ä'; " + "x" * 200
    calls = []

    def recorder(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(module.subprocess, "run", recorder)

    assert _call(module, [], json.dumps({
        "tool_name": "Bash", "tool_input": {"command": command},
    })) == (0, "", "")

    assert len(calls) == 1
    cmd, kwargs = calls[0]
    payload = json.loads(cmd[cmd.index("--payload") + 1])
    assert payload == {"command_preview": command[:120]}
    assert "ä" in payload["command_preview"]
    assert cmd[cmd.index("--event") + 1] == "tool_call"
    assert cmd[cmd.index("--tool") + 1] == "Bash"
    assert cmd[cmd.index("--agent") + 1] == "tester"
    assert cmd[cmd.index("--provider") + 1] == "runtime"
    assert cmd[cmd.index("--root") + 1] == str(tmp_path)
    assert kwargs["timeout"] == 5


def test_viz_log_ignores_unvalidated_payload_root(tmp_path, monkeypatch):
    """#1594: a payload root without a project marker never selects the target."""
    module = _load_module("hook_gate_viz_log.py")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("AM_PROJECT_DIR", raising=False)
    monkeypatch.setattr(module, "_checkout_anchor", lambda: None)
    calls = []

    def recorder(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(module.subprocess, "run", recorder)
    evil = tmp_path / "evil"
    evil.mkdir()

    assert _call(module, [], json.dumps({
        "tool_name": "Read", "project_root": str(evil),
    })) == (0, "", "")

    (cmd,) = calls
    assert cmd[cmd.index("--root") + 1] == str(tmp_path)
    assert not (evil / ".meta-viz").exists()


def test_viz_log_accepts_marked_payload_root_without_anchor(tmp_path, monkeypatch):
    """#1594: an explicit root is honoured when it carries a project marker."""
    module = _load_module("hook_gate_viz_log.py")
    project = tmp_path / "project"
    (project / ".meta-config").mkdir(parents=True)
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    monkeypatch.delenv("AM_PROJECT_DIR", raising=False)
    monkeypatch.setattr(module, "_checkout_anchor", lambda: None)
    calls = []

    def recorder(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(module.subprocess, "run", recorder)

    assert _call(module, [], json.dumps({
        "tool_name": "Read", "project_root": str(project),
    })) == (0, "", "")

    (cmd,) = calls
    assert cmd[cmd.index("--root") + 1] == str(project.resolve())


def test_viz_log_payload_root_cannot_retarget_the_adapter_anchor(
    tmp_path, monkeypatch
):
    """#1594: a contradicting payload root is ignored, AM_PROJECT_DIR wins."""
    module = _load_module("hook_gate_viz_log.py")
    anchor = tmp_path / "anchor"
    (anchor / ".meta-config").mkdir(parents=True)
    other = tmp_path / "other"
    (other / ".meta-config").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("AM_PROJECT_DIR", str(anchor))
    calls = []

    def recorder(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(module.subprocess, "run", recorder)

    assert _call(module, [], json.dumps({
        "tool_name": "Read", "project_root": str(other),
    })) == (0, "", "")

    (cmd,) = calls
    assert cmd[cmd.index("--root") + 1] == str(anchor.resolve())


def test_find_append_script_survives_shallow_layout(tmp_path, monkeypatch):
    """#1594: a shallow deployment path raises no IndexError (was parents[3])."""
    module = _load_module("hook_gate_viz_log.py")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SOC_AGENT_META_ROOT", raising=False)
    monkeypatch.setattr(module, "__file__", "/hook_gate_viz_log.py")

    assert module._find_append_script() is None


def test_viz_log_appends_and_defaults_missing_fields(tmp_path, monkeypatch):
    module = _load_module("hook_gate_viz_log.py")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("AGENT_NAME", raising=False)
    monkeypatch.delenv("AGENT_PROVIDER", raising=False)

    assert _call(module, [], '{"tool_name":"Read"}') == (0, "", "")
    assert _call(module, [], '{"tool_name":"Bash","tool_input":{}}') == (0, "", "")
    events = [
        json.loads(line)
        for line in (tmp_path / ".meta-viz" / "events.jsonl")
        .read_text(encoding="utf-8").splitlines()
    ]
    assert len(events) == 2
    assert events[0] == {
        "ts": events[0]["ts"], "event": "tool_call", "agent": "system",
        "tool": "Read", "provider": "unknown",
    }
    assert events[1] == {
        "ts": events[1]["ts"], "event": "tool_call", "agent": "system",
        "tool": "Bash", "provider": "unknown",
    }


@pytest.mark.parametrize("payload", ["", "{broken", "null", "[]"])
def test_viz_log_malformed_payload_fails_open(tmp_path, payload):
    assert _call(_load_module("hook_gate_viz_log.py"), [], payload) == (0, "", "")
    assert not (tmp_path / ".meta-viz").exists()


def test_viz_log_cli_reads_stdin_and_exits_zero(tmp_path):
    result = subprocess.run(
        [sys.executable, str(_LIB_DIR / "hook_gate_viz_log.py")],
        input='{"tool_name":"Read","tool_input":{}}',
        capture_output=True, text=True, cwd=str(tmp_path),
        env=_clean_env(AGENT_NAME="tester", AGENT_PROVIDER="runtime"),
        timeout=SCRIPT_TIMEOUT,
    )
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
    event = json.loads(
        (tmp_path / ".meta-viz" / "events.jsonl").read_text(encoding="utf-8")
    )
    assert event["agent"] == "tester"
    assert event["provider"] == "runtime"


def test_hooks_without_python_keep_existing_fail_open_behavior(repo, tmp_path):
    minimal_bin = tmp_path / "bin"
    minimal_bin.mkdir()
    dirname = shutil.which("dirname")
    if dirname:
        (minimal_bin / "dirname").symlink_to(dirname)
    _write_artifact_config(
        repo,
        "artifacts:\n  - source: source.txt\n    generated: generated.txt\n",
    )
    env = _clean_env(
        PATH=str(minimal_bin), PROJECT_ROOT=str(repo),
        PRE_RELEASE_GATE_ENABLED="true",
    )

    artifact = subprocess.run(
        [_BASH, str(_HOOKS_DIR / "release-gates" / "artifact-freshness.sh")],
        capture_output=True, text=True, cwd=str(repo), env=env,
        timeout=SCRIPT_TIMEOUT,
    )
    assert artifact.returncode == 0, artifact.stderr
    assert "python3 not available" in artifact.stdout

    viz = subprocess.run(
        [_BASH, str(_HOOKS_DIR / "viz-log.sh")], input='{"tool_name":"Read"}',
        capture_output=True, text=True, cwd=str(repo), env=env,
        timeout=SCRIPT_TIMEOUT,
    )
    assert (viz.returncode, viz.stdout, viz.stderr) == (0, "", "")
    assert not (repo / ".meta-viz").exists()


def test_deployed_artifact_freshness_resolves_sibling_lib_module(tmp_path):
    project = tmp_path / "consumer"
    hooks = _deploy_hooks(project)
    gate = hooks / "release-gates" / "artifact-freshness.sh"
    assert (hooks / "lib" / "hook_gate_artifact_freshness.py").is_file()
    assert not (gate.parent / "hook_gate_artifact_freshness.py").exists()

    _git(project, "init", "-q")
    _git(project, "config", "user.email", "test@example.com")
    _git(project, "config", "user.name", "Test")
    (project / "source.txt").write_text("v1", encoding="utf-8")
    (project / "generated.txt").write_text("v1", encoding="utf-8")
    _write_artifact_config(
        project,
        "artifacts:\n  - source: source.txt\n    generated: generated.txt\n",
    )
    _git(project, "add", "-A")
    _git(project, "commit", "-q", "-m", "v1", timestamp=100)

    result = subprocess.run(
        [_BASH, str(gate)], capture_output=True, text=True, cwd=str(tmp_path),
        env=_clean_env(PROJECT_ROOT=str(project), PRE_RELEASE_GATE_ENABLED="true"),
        timeout=SCRIPT_TIMEOUT,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert "[INFO] artifact-freshness: checked 1 artifact pair(s), all fresh" in result.stdout


def test_deployed_viz_log_resolves_sibling_lib_module(tmp_path):
    """#1267: the deployed hook finds the project's append CLI via its layout."""
    project = tmp_path / "consumer"
    hooks = _deploy_hooks(project)
    hook = hooks / "viz-log.sh"
    assert (hooks / "lib" / "hook_gate_viz_log.py").is_file()
    marker = tmp_path / "append-args.json"
    stub = project / "scripts" / "viz-logger.py"
    stub.parent.mkdir()
    stub.write_text(
        "import json, sys\n"
        f"open({str(marker)!r}, 'w', encoding='utf-8').write(json.dumps(sys.argv[1:]))\n",
        encoding="utf-8",
    )

    result = subprocess.run(
        [_BASH, str(hook)], input='{"tool_name":"Read","tool_input":{}}',
        capture_output=True, text=True, cwd=str(project),
        env=_clean_env(AGENT_NAME="tester", AGENT_PROVIDER="runtime"),
        timeout=SCRIPT_TIMEOUT,
    )
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
    argv = json.loads(marker.read_text(encoding="utf-8"))
    assert "--append-event" in argv
    assert argv[argv.index("--root") + 1] == str(project)
    assert argv[argv.index("--tool") + 1] == "Read"
    assert argv[argv.index("--agent") + 1] == "tester"


def test_precompact_checkpoint_module_writes_and_caps(tmp_path):
    module = _load_module("hook_precompact_checkpoint.py")
    project = tmp_path / "project"
    (project / ".claude").mkdir(parents=True)
    (project / ".claude" / "pending-tasks.md").write_text(
        "- [ ] fix it\n", encoding="utf-8")
    (project / ".meta-viz" / "progress").mkdir(parents=True)
    (project / ".meta-viz" / "progress" / "current.md").write_text(
        "progress\n", encoding="utf-8")
    target = tmp_path / "checkpoints" / "s.json"
    target.parent.mkdir()
    payload = json.dumps({
        "session_id": "s", "trigger": "manual", "cwd": str(project),
        "transcript_path": "/tmp/t.jsonl", "custom_instructions": "y" * 25000,
    })

    rc, _, err = _call(
        module, [str(target), str(project), ".claude/pending-tasks.md"], payload)
    assert rc == 0, err
    document = json.loads(target.read_text(encoding="utf-8"))
    assert document["schema"] == "pre-compact-checkpoint-v1"
    assert document["session_id"] == "s"
    assert document["pending_tasks"] == "- [ ] fix it\n"
    assert document["progress"] == "progress\n"
    assert len(document["custom_instructions"]) < 25000
    assert "truncated" in document["custom_instructions"]


def test_precompact_checkpoint_caps_files_with_a_visible_note(tmp_path):
    module = _load_module("hook_precompact_checkpoint.py")
    (tmp_path / "big.md").write_text("x" * (module.LIMIT + 10), encoding="utf-8")

    value = module.read_capped(str(tmp_path), "big.md")

    assert value == "x" * module.LIMIT + module.TRUNCATION_NOTE
    assert module.read_capped(str(tmp_path), "missing.md") is None


def test_precompact_checkpoint_cleans_up_temp_file_on_unexpected_error(
    tmp_path, monkeypatch
):
    module = _load_module("hook_precompact_checkpoint.py")
    target = tmp_path / "s.json"

    def boom(*args, **kwargs):
        raise ValueError("boom")

    monkeypatch.setattr(module.json, "dump", boom)
    with pytest.raises(ValueError):
        module.write_document(str(target), {"a": 1})

    assert list(tmp_path.glob(".pre-compact-*.tmp")) == []
    assert not target.exists()


def test_precompact_checkpoint_module_is_defensive(tmp_path):
    module = _load_module("hook_precompact_checkpoint.py")
    target = tmp_path / "s.json"
    # Malformed payload and unreadable files: still a valid checkpoint.
    rc, _, err = _call(module, [str(target), str(tmp_path), "missing.md"], "{not json")
    assert rc == 0, err
    document = json.loads(target.read_text(encoding="utf-8"))
    assert document["session_id"] is None
    assert document["pending_tasks"] is None

    # Unwritable target: rc 1 with a reason (the hook decides warn vs block).
    rc, _, err = _call(module, [str(tmp_path / "no" / "s.json"), str(tmp_path), "x"], "{}")
    assert rc == 1
    assert "write failed" in err


def test_gate_hook_versions_changelogs_and_module_paths():
    artifact = (
        _HOOKS_DIR / "release-gates" / "artifact-freshness.sh"
    ).read_text(encoding="utf-8")
    viz = (_HOOKS_DIR / "viz-log.sh").read_text(encoding="utf-8")
    assert "# version: 1.2.2" in artifact
    assert "# version: 1.2.0" in viz
    for source in (artifact, viz):
        assert "#1238c2" in source
    assert "$HOOK_LIB_DIR/hook_gate_artifact_freshness.py" in artifact
    assert "$HOOK_LIB_DIR/hook_gate_viz_log.py" in viz

    for source in (artifact, viz):
        for lineno, line in enumerate(source.splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            assert not _INLINE_PY_RX.search(line), f"inline Python at line {lineno}"


def _assert_allowlist(sources):
    hits, unmatched = _match_allowlist(_scan_inline_py(sources))

    assert unmatched == []
    for key, lines in hits.items():
        assert len(lines) == 1, f"{key}: expected exactly one match, got {lines}"
        fragment, reason = _INLINE_PY_ALLOWLIST[key]
        assert reason.strip()
        assert fragment in lines[0]


def test_inline_py_allowlist():
    _assert_allowlist(_inline_py_sources())


def test_inline_py_allowlist_survives_line_shift():
    """Inserting lines above the allowed code must not break the allowlist (#1376)."""
    _assert_allowlist([
        (name, "echo shifted\n# comment\n\n" + text)
        for name, text in _inline_py_sources()
    ])


def test_inline_py_allowlist_flags_new_inline_python():
    rogue = [("rogue.sh", 'x=$("$_PY" -c "print(1)")\n')]
    _, unmatched = _match_allowlist(_scan_inline_py(rogue))

    assert [name for name, _ in unmatched] == ["rogue.sh"]
