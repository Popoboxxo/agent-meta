"""Guard primitives and gate contract for issue #783 (IC-2/IC-3/IC-4).

The deployed orchestrator guard runs ``hook_guard_policy.py`` as a flat,
side-effect-free reader. These tests pin the primitive side of the shell
contract, the actor matrix and denial message of the merge-policy gate, and
the resolver/shell parity matrix. The full hook flow is additionally covered
by ``tests/test_orchestrator_guard_hook.py``.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_LIB_DIR = _REPO_ROOT / "hooks" / "1-generic" / "lib"
_POLICY_PATH = _LIB_DIR / "hook_guard_policy.py"
_GIT_GATE_PATH = _LIB_DIR / "kernel" / "git_gate.py"
_IMPL_PATH = _REPO_ROOT / "hooks" / "1-generic" / "orchestrator-guard-impl.sh"
_BASH = shutil.which("bash")
_requires_bash = pytest.mark.skipif(_BASH is None, reason="requires bash")

if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
if str(_LIB_DIR) not in sys.path:
    sys.path.insert(0, str(_LIB_DIR))

from scripts.lib.merge_policy import resolve_merge_policy  # noqa: E402


def _load_policy():
    spec = importlib.util.spec_from_file_location(
        "hook_guard_policy_merge", _POLICY_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_git_gate():
    name = "kernel_git_gate_merge"
    spec = importlib.util.spec_from_file_location(name, _GIT_GATE_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _call(argv, stdin=""):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        rc = _load_policy().main(argv, stdin)
    return rc, stdout.getvalue(), stderr.getvalue()


def _intent(command, cwd="/work/project"):
    return _call(["merge-intent", cwd], command)


def _write_config(tmp_path: Path, text: str) -> str:
    path = tmp_path / "project.yaml"
    path.write_text(text, encoding="utf-8")
    return str(path)


# ---------------------------------------------------------------------------
# merge-intent: classification matrix
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("git merge origin/main", "git-merge"),
        ("git -C repo merge", "git-merge"),
        ("gh pr merge 42 --merge", "pr-merge"),
        ("gh api -X PUT repos/o/r/pulls/42/merge", "api-merge"),
        ("git status", "none"),
        ('echo "git merge"', "none"),
        ("git add . && gh pr merge 1", "pr-merge"),
    ],
)
def test_merge_intent_classification_matrix(command, expected):
    assert _intent(command) == (0, expected + "\n", "")


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("git merge origin/main", "git-merge"),
        ("git -C repo merge", "git-merge"),
        ("gh pr merge 42 --merge", "pr-merge"),
        ("gh api -X PUT repos/o/r/pulls/42/merge", "api-merge"),
        ("git status", "none"),
        ('echo "git merge"', "none"),
        ("git add . && gh pr merge 1", "pr-merge"),
    ],
)
def test_git_gate_merge_intent_parity_with_primitive(command, expected):
    # IC-3 parity: the non-deployed kernel must report the same merge class as
    # the deployed `merge-intent` primitive (issue #783).
    assert _load_git_gate().classify_merge_intent(command) == expected
    assert _intent(command) == (0, expected + "\n", "")


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("sudo git merge origin/main", "git-merge"),
        ("timeout 5 git merge origin/main", "git-merge"),
        ("env X=1 git merge origin/main", "git-merge"),
        ("git -c core.pager=cat merge origin/main", "git-merge"),
        ("git --no-pager merge origin/main", "git-merge"),
        ("gh -R o/r pr merge 42", "pr-merge"),
        ("gh api --method PUT /repos/o/r/pulls/42/merge", "api-merge"),
        ("gh api -XPUT /repos/o/r/pulls/42/merge", "api-merge"),
        ("gh api -X GET repos/o/r/pulls/42/merge", "none"),
        ("gh api -X PUT repos/o/r/issues/42", "none"),
        ('echo "$(git merge origin/main)"', "git-merge"),
    ],
)
def test_merge_intent_wrappers_global_options_and_path_shapes(command, expected):
    assert _intent(command) == (0, expected + "\n", "")


def test_merge_intent_empty_stdin_is_none():
    assert _intent("") == (0, "none\n", "")


def test_merge_intent_unparseable_command_is_none_with_warning():
    rc, stdout, stderr = _intent('git merge "origin/main')
    assert (rc, stdout) == (0, "none\n")
    assert "merge" in stderr


@pytest.mark.parametrize(
    "argv",
    [
        ["merge-intent"],
        ["merge-intent", "/work", "extra"],
    ],
)
def test_merge_intent_wrong_argument_count_fails(argv):
    assert _call(argv, "git merge origin/main") == (1, "", "")


def test_merge_intent_cli_contract(tmp_path):
    result = subprocess.run(
        [sys.executable, str(_POLICY_PATH), "merge-intent", str(tmp_path)],
        input="gh pr merge 7",
        capture_output=True,
        text=True,
        cwd=str(tmp_path),
        timeout=60,
    )
    assert result.returncode == 0
    assert result.stdout == "pr-merge\n"
    assert result.stderr == ""


# ---------------------------------------------------------------------------
# merge-policy: IC-2 contract as a shell reader
# ---------------------------------------------------------------------------


def test_merge_policy_missing_config_path():
    assert _call(["merge-policy", "", "runtime"]) == (
        0,
        "error missing-config\n",
        "",
    )


def test_merge_policy_missing_file_is_unreadable(tmp_path):
    path = tmp_path / "does-not-exist.yaml"
    assert _call(["merge-policy", str(path), "runtime"]) == (
        0,
        "error unreadable\n",
        "",
    )


def test_merge_policy_malformed_yaml_is_unreadable(tmp_path):
    path = _write_config(tmp_path, "git: [unclosed\n")
    assert _call(["merge-policy", path, "runtime"]) == (
        0,
        "error unreadable\n",
        "",
    )


def test_merge_policy_empty_config_defaults(tmp_path):
    path = _write_config(tmp_path, "")
    assert _call(["merge-policy", path, "runtime"]) == (
        0,
        "ok manual off default default\n",
        "",
    )


def test_merge_policy_null_git_block_defaults(tmp_path):
    path = _write_config(tmp_path, "git: null\n")
    assert _call(["merge-policy", path, "runtime"]) == (
        0,
        "ok manual off default default\n",
        "",
    )


def test_merge_policy_project_values(tmp_path):
    path = _write_config(
        tmp_path,
        "git:\n"
        "  merge-policy: manual\n"
        "  merge-enforcement: warn\n",
    )
    assert _call(["merge-policy", path, "runtime"]) == (
        0,
        "ok manual warn project project\n",
        "",
    )


def test_merge_policy_provider_override_wins(tmp_path):
    path = _write_config(
        tmp_path,
        "git:\n"
        "  merge-policy: manual\n"
        "  merge-enforcement: off\n"
        "  provider-overrides:\n"
        "    runtime:\n"
        "      merge-policy: manual\n"
        "      merge-enforcement: deny\n",
    )
    assert _call(["merge-policy", path, "runtime"]) == (
        0,
        "ok manual deny provider-override:runtime provider-override:runtime\n",
        "",
    )


@pytest.mark.parametrize(
    "body",
    [
        "git:\n  merge-policy: aot\n",
        "git:\n  merge-enforcement: denny\n",
        "git:\n"
        "  provider-overrides:\n"
        "    runtime:\n"
        "      merge-policy: agent-allowed-typo\n",
    ],
)
def test_merge_policy_invalid_values(tmp_path, body):
    path = _write_config(tmp_path, body)
    assert _call(["merge-policy", path, "runtime"]) == (0, "error invalid\n", "")


def test_merge_policy_incompatible_combination(tmp_path):
    path = _write_config(
        tmp_path,
        "git:\n"
        "  merge-policy: agent-allowed\n"
        "  merge-enforcement: deny\n",
    )
    assert _call(["merge-policy", path, "runtime"]) == (
        0,
        "error incompatible\n",
        "",
    )


def test_merge_policy_incompatible_from_provider_override(tmp_path):
    path = _write_config(
        tmp_path,
        "git:\n"
        "  merge-policy: manual\n"
        "  merge-enforcement: deny\n"
        "  provider-overrides:\n"
        "    runtime:\n"
        "      merge-policy: agent-allowed\n",
    )
    assert _call(["merge-policy", path, "runtime"]) == (
        0,
        "error incompatible\n",
        "",
    )


@pytest.mark.parametrize(
    "body",
    [
        "git: not-a-mapping\n",
        "git:\n  provider-overrides: not-a-mapping\n",
        "git:\n  provider-overrides:\n    runtime: not-a-mapping\n",
    ],
)
def test_merge_policy_structurally_unreadable_git_block(tmp_path, body):
    path = _write_config(tmp_path, body)
    assert _call(["merge-policy", path, "runtime"]) == (
        0,
        "error unreadable\n",
        "",
    )


@pytest.mark.parametrize(
    "argv",
    [
        ["merge-policy"],
        ["merge-policy", "project.yaml"],
        ["merge-policy", "project.yaml", "runtime", "extra"],
    ],
)
def test_merge_policy_wrong_argument_count_fails(argv):
    assert _call(argv) == (1, "", "")


def test_merge_policy_provider_name_is_redacted(tmp_path):
    path = _write_config(
        tmp_path,
        "git:\n"
        "  provider-overrides:\n"
        "    token=top-secret:\n"
        "      merge-policy: manual\n",
    )
    rc, stdout, stderr = _call(["merge-policy", path, "token=top-secret"])
    assert rc == 0
    assert "top-secret" not in stdout
    assert "top-secret" not in stderr
    assert stdout.startswith("ok manual ")


# ---------------------------------------------------------------------------
# IC-4: merge-policy gate actor matrix and message contract
# ---------------------------------------------------------------------------


def _merge_gate_block() -> str:
    """Extract the merge-policy gate block from the deployed guard script."""
    source = _IMPL_PATH.read_text(encoding="utf-8")
    start_marker = (
        "# --- Merge-policy gate: applies regardless of sentinel (issue #783) ---"
    )
    end_marker = (
        '# -z "$AGENT_ID": strict-mode main-chat blocking applies ONLY to the'
    )
    start = source.index(start_marker)
    end = source.index(end_marker)
    assert start < end
    block = source[start:end]
    assert 'if [ "$TOOL_NAME" = "Bash" ]; then' in block
    assert block.rstrip().endswith("fi")
    return block


def _run_merge_gate(tmp_path, *, command, policy, enforcement, signals=None):
    """Run the real gate block with only the guard signal variables set."""
    signals = signals or {}
    project = tmp_path / "gate-project"
    cfg_dir = project / ".meta-config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    config_file = cfg_dir / "project.yaml"
    config_file.write_text(
        "orchestrator:\n"
        "  strict: false\n"
        "git:\n"
        f'  merge-policy: "{policy}"\n'
        f'  merge-enforcement: "{enforcement}"\n',
        encoding="utf-8",
    )
    driver = tmp_path / "driver.sh"
    driver.write_text(
        "#!/bin/bash\n"
        "set -uo pipefail\n"
        "_PY=python3\n"
        f'_GUARD_MODULE_DIR="{_LIB_DIR.as_posix()}"\n'
        + _merge_gate_block(),
        encoding="utf-8",
    )
    env = {
        "PATH": os.environ.get("PATH", ""),
        "TOOL_NAME": "Bash",
        "BASH_CMD": command,
        "PAYLOAD_CWD": project.as_posix(),
        "CONFIG_FILE": config_file.as_posix(),
        "AGENT_META_PROVIDER": "runtime",
        "DECLARED_AGENT": "",
        "_ROLE_ATTRIBUTION": "sentinel",
        "AGENT_ID": signals.get("AGENT_ID", ""),
        "EFFECTIVE_ROLE": signals.get("EFFECTIVE_ROLE", ""),
        "IS_GIT_SENTINEL": signals.get("IS_GIT_SENTINEL", "0"),
        "SENTINEL_DISCARDED": signals.get("SENTINEL_DISCARDED", "0"),
    }
    return subprocess.run(
        [_BASH, str(driver)],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )


_ACTOR_CASES = [
    pytest.param(
        {"IS_GIT_SENTINEL": "1", "EFFECTIVE_ROLE": "git"},
        "manual",
        "deny",
        "git merge origin/main",
        2,
        "agent:git",
        "git-merge",
        id="agent-git-manual-deny",
    ),
    pytest.param(
        {"AGENT_ID": "subagent-123"},
        "manual",
        "deny",
        "gh pr merge 42",
        2,
        "agent:other",
        "pr-merge",
        id="agent-other-manual-deny-gh-pr-merge",
    ),
    pytest.param(
        {},
        "manual",
        "deny",
        "gh pr merge 42",
        0,
        None,
        None,
        id="human-manual-deny-no-signals",
    ),
    pytest.param(
        {"SENTINEL_DISCARDED": "1"},
        "manual",
        "deny",
        "git merge origin/main",
        2,
        "agent:other",
        "git-merge",
        id="sentinel-discarded-manual-deny",
    ),
    pytest.param(
        {"AGENT_ID": "subagent-123"},
        "agent-allowed",
        "off",
        "gh pr merge 42",
        0,
        None,
        None,
        id="agent-allowed-off-no-new-deny",
    ),
    pytest.param(
        {"IS_GIT_SENTINEL": "1", "EFFECTIVE_ROLE": "git"},
        "agent-allowed",
        "off",
        "git merge origin/main",
        0,
        None,
        None,
        id="agent-git-agent-allowed-allow",
    ),
]


@_requires_bash
@pytest.mark.parametrize(
    (
        "signals",
        "policy",
        "enforcement",
        "command",
        "expected_rc",
        "expected_actor",
        "expected_path",
    ),
    _ACTOR_CASES,
)
def test_merge_gate_actor_matrix(
    tmp_path,
    signals,
    policy,
    enforcement,
    command,
    expected_rc,
    expected_actor,
    expected_path,
):
    result = _run_merge_gate(
        tmp_path,
        command=command,
        policy=policy,
        enforcement=enforcement,
        signals=signals,
    )
    assert result.returncode == expected_rc, result.stderr
    if expected_actor is not None:
        assert "ORCHESTRATOR_GUARD: merge denied by policy" in result.stderr
        assert (
            f"Actor: {expected_actor} — detected merge path: {expected_path} — "
            in result.stderr
        )
        assert "Policy source: " in result.stderr
        assert "merge from the main chat" not in result.stderr
    else:
        assert "merge denied" not in result.stderr
        assert result.stderr.strip() == ""


@_requires_bash
def test_merge_denied_message_contract(tmp_path):
    result = _run_merge_gate(
        tmp_path,
        command="git merge origin/main",
        policy="manual",
        enforcement="deny",
        signals={"IS_GIT_SENTINEL": "1", "EFFECTIVE_ROLE": "git"},
    )
    assert result.returncode == 2
    lines = result.stderr.splitlines()
    assert lines[0] == (
        "ORCHESTRATOR_GUARD: merge denied by policy 'manual' "
        "(issue #783, spec SPEC-merge-policy-783)."
    )
    assert (
        "Actor: agent:git — detected merge path: git-merge — "
        "git merge origin/main" in lines
    )
    assert (
        "Policy source: project (git.merge-policy), enforcement: deny (project)"
        in lines
    )
    assert "merge from the main chat" not in result.stderr
    proceed_lines = [line for line in lines if line.startswith("To proceed:")]
    assert len(proceed_lines) == 1
    proceed = proceed_lines[0]
    assert "have the human merge outside the agent harness" in proceed
    assert "set git.merge-enforcement to 'off'" in proceed
    assert "`git merge` in the main chat stays blocked" in proceed
    assert not re.search(r"(run|use|recommend)\s+[`'\"]?git merge", proceed, re.I)


# ---------------------------------------------------------------------------
# AC-9: resolver / shell primitive parity matrix
# ---------------------------------------------------------------------------


_TWO_FIELD_OVERRIDES = {
    ("manual", "off"): {"merge-policy": "manual", "merge-enforcement": "deny"},
    ("manual", "warn"): {"merge-enforcement": "off"},
    ("manual", "deny"): {"merge-policy": "manual", "merge-enforcement": "warn"},
    ("agent-allowed", "off"): {
        "merge-policy": "manual",
        "merge-enforcement": "deny",
    },
}

_PARITY_CASES = []
for _base in (
    ("manual", "off"),
    ("manual", "warn"),
    ("manual", "deny"),
    ("agent-allowed", "off"),
):
    _PARITY_CASES.append(
        pytest.param(_base[0], _base[1], None, id=f"{_base[0]}-{_base[1]}")
    )
    _PARITY_CASES.append(
        pytest.param(
            _base[0],
            _base[1],
            _TWO_FIELD_OVERRIDES[_base],
            id=f"{_base[0]}-{_base[1]}-override",
        )
    )


def _policy_yaml(policy, enforcement, override=None) -> str:
    lines = [
        "git:",
        f'  merge-policy: "{policy}"',
        f'  merge-enforcement: "{enforcement}"',
    ]
    if override:
        lines.extend(["  provider-overrides:", "    runtime:"])
        for key in ("merge-policy", "merge-enforcement"):
            if key in override:
                lines.append(f'      {key}: "{override[key]}"')
    return "\n".join(lines) + "\n"


def _policy_config(policy, enforcement, override=None) -> dict:
    git_block = {
        "merge-policy": policy,
        "merge-enforcement": enforcement,
    }
    if override:
        git_block["provider-overrides"] = {"runtime": dict(override)}
    return {"git": git_block}


@pytest.mark.parametrize(("policy", "enforcement", "override"), _PARITY_CASES)
def test_resolver_shell_primitive_parity_eight_configs(
    tmp_path, policy, enforcement, override
):
    path = _write_config(tmp_path, _policy_yaml(policy, enforcement, override))
    resolution = resolve_merge_policy(
        _policy_config(policy, enforcement, override), "runtime"
    )
    assert resolution.invalid == ()
    rc, stdout, stderr = _call(["merge-policy", path, "runtime"])
    assert (rc, stderr) == (0, "")
    expected = (
        f"ok {resolution.policy} {resolution.enforcement} "
        f"{resolution.policy_source} {resolution.enforcement_source}\n"
    )
    assert stdout == expected


@pytest.mark.parametrize(
    ("policy", "enforcement", "override"),
    [
        pytest.param("agent-allowed", "warn", None, id="warn-forbidden"),
        pytest.param("agent-allowed", "deny", None, id="deny-forbidden"),
        pytest.param(
            "manual",
            "deny",
            {"merge-policy": "agent-allowed"},
            id="override-forbidden",
        ),
    ],
)
def test_resolver_shell_primitive_incompatible_parity(
    tmp_path, policy, enforcement, override
):
    path = _write_config(tmp_path, _policy_yaml(policy, enforcement, override))
    resolution = resolve_merge_policy(
        _policy_config(policy, enforcement, override), "runtime"
    )
    assert len(resolution.invalid) == 1
    assert resolution.invalid[0].startswith("merge-policy.incompatible:")
    assert (resolution.policy, resolution.enforcement) == ("agent-allowed", "off")
    rc, stdout, stderr = _call(["merge-policy", path, "runtime"])
    assert (rc, stderr) == (0, "")
    assert stdout == "error incompatible\n"
