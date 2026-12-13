"""Tests for quoted hook commands in settings.json (issue #1420 13a).

AC-1420-1: every placeholder in a generated hook command is quoted, re-sync
over older settings yields no duplicates, and the command works in a project
path containing spaces.
AC-1420-2: the inverse parser accepts legacy, unquoted and quoted/exec forms.

Run: python3 -m pytest tests/test_hooks_settings_command.py -q
"""

import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.hooks import (  # noqa: E402
    _hook_settings_command,
    _hook_settings_handler,
    parse_hook_handler,
    parse_hook_settings_command,
)

_DIR = ".claude/hooks"
_QUOTED = 'AM_PROJECT_DIR="${CLAUDE_PROJECT_DIR}" bash "${CLAUDE_PROJECT_DIR}"/.claude/hooks/x.sh'


def test_generator_quotes_every_placeholder():
    assert _hook_settings_command("x.sh", _DIR, "${CLAUDE_PROJECT_DIR}") == _QUOTED


def test_generator_without_anchor_stays_legacy_relative():
    assert _hook_settings_command("x.sh", _DIR, "") == "bash .claude/hooks/x.sh"


@pytest.mark.parametrize("command", [
    # legacy cwd-relative
    "bash .claude/hooks/x.sh",
    # old anchored, unquoted
    "bash ${CLAUDE_PROJECT_DIR}/.claude/hooks/x.sh",
    # env-prefixed, unquoted (pre-#1420)
    "AM_PROJECT_DIR=${CLAUDE_PROJECT_DIR} bash ${CLAUDE_PROJECT_DIR}/.claude/hooks/x.sh",
    # quoted (current)
    _QUOTED,
    # quoted, whole path in quotes
    'AM_PROJECT_DIR="${CLAUDE_PROJECT_DIR}" bash "${CLAUDE_PROJECT_DIR}/.claude/hooks/x.sh"',
    # exec form
    'AM_PROJECT_DIR="${CLAUDE_PROJECT_DIR}" exec bash "${CLAUDE_PROJECT_DIR}"/.claude/hooks/x.sh',
    "exec bash .claude/hooks/x.sh",
    # other anchor variable
    'AM_PROJECT_DIR="${TEST_PROJECT_DIR}" bash "${TEST_PROJECT_DIR}"/.claude/hooks/x.sh',
])
def test_parser_accepts_legacy_unquoted_and_quoted_forms(command):
    assert parse_hook_settings_command(command, _DIR) == "x.sh"


@pytest.mark.parametrize("command", [
    # anchor mismatch between env value and path
    'AM_PROJECT_DIR="${CLAUDE_PROJECT_DIR}" bash "${OTHER_DIR}"/.claude/hooks/x.sh',
    # mixed quoting (unbalanced)
    'AM_PROJECT_DIR="${CLAUDE_PROJECT_DIR} bash "${CLAUDE_PROJECT_DIR}"/.claude/hooks/x.sh',
    # extra arguments / chaining / substitution
    _QUOTED + " --extra",
    _QUOTED + ";evil",
    'AM_PROJECT_DIR="${CLAUDE_PROJECT_DIR}" bash "${CLAUDE_PROJECT_DIR}"/.claude/hooks/$(evil).sh',
    'env AM_PROJECT_DIR="${CLAUDE_PROJECT_DIR}" bash "${CLAUDE_PROJECT_DIR}"/.claude/hooks/x.sh',
])
def test_parser_rejects_foreign_quoted_commands(command):
    assert parse_hook_settings_command(command, _DIR) is None


def test_generated_command_roundtrips_through_parser():
    cmd = _hook_settings_command("my-hook.sh", ".testprov/hooks", "${TEST_PROJECT_DIR}")
    assert parse_hook_settings_command(cmd, ".testprov/hooks") == "my-hook.sh"


def test_command_runs_in_project_path_with_spaces(tmp_path):
    """Smoke test: the quoted command works when the project path has spaces."""
    project = tmp_path / "my project dir"
    hooks = project / ".claude" / "hooks"
    hooks.mkdir(parents=True)
    (hooks / "probe.sh").write_text(
        '#!/bin/bash\nprintf "%s" "$AM_PROJECT_DIR"\n', encoding="utf-8"
    )
    command = _hook_settings_command("probe.sh", _DIR, "${CLAUDE_PROJECT_DIR}")
    res = subprocess.run(
        ["bash", "-c", command],
        env={"PATH": "/usr/bin:/bin", "CLAUDE_PROJECT_DIR": str(project)},
        capture_output=True, text=True, check=False,
    )
    assert res.returncode == 0, res.stderr
    assert res.stdout == str(project)


# --- issue #1533: exec form (`command` + `args`) ----------------------------


def test_exec_form_generator_shape():
    assert _hook_settings_handler(
        "x.sh", _DIR, "${CLAUDE_PROJECT_DIR}", exec_args_form=True
    ) == {
        "type": "command",
        "command": "env",
        "args": [
            "AM_PROJECT_DIR=${CLAUDE_PROJECT_DIR}",
            "bash",
            "${CLAUDE_PROJECT_DIR}/.claude/hooks/x.sh",
        ],
    }


@pytest.mark.parametrize("hooks_dir", [_DIR, ".claude/hooks with space"])
@pytest.mark.parametrize("anchor", ["${CLAUDE_PROJECT_DIR}", ""])
def test_exec_form_roundtrips_through_parser(hooks_dir, anchor):
    handler = _hook_settings_handler("x.sh", hooks_dir, anchor, exec_args_form=True)
    assert parse_hook_handler(handler, hooks_dir) == "x.sh"


@pytest.mark.parametrize("handler", [
    # foreign executable
    {"type": "command", "command": "sh", "args": [".claude/hooks/x.sh"]},
    # extra arguments
    {"type": "command", "command": "bash", "args": [".claude/hooks/x.sh", "--extra"]},
    # path outside the managed hooks dir
    {"type": "command", "command": "bash", "args": ["/tmp/x.sh"]},
    # non-string argument
    {"type": "command", "command": "bash", "args": [".claude/hooks/x.sh", 1]},
    # env without the bash executable
    {"type": "command", "command": "env",
     "args": ["AM_PROJECT_DIR=${CLAUDE_PROJECT_DIR}", ".claude/hooks/x.sh"]},
    # anchor mismatch is not required to parse, but an unknown anchor prefix is foreign
    {"type": "command", "command": "bash", "args": ["/other/.claude/hooks/x.sh"]},
])
def test_exec_parser_rejects_foreign_handlers(handler):
    assert parse_hook_handler(handler, _DIR) is None


def test_string_form_handler_still_parses():
    assert parse_hook_handler(
        {"type": "command", "command": _QUOTED}, _DIR
    ) == "x.sh"
