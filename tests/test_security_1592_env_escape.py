"""Security regression tests for issue #1592 WP2: command injection in
generated env scripts (``.meta-config/env.sh`` / ``env.ps1``).

Values, descriptions and variable names from ``project.yaml`` end up in shell
scripts that users source. Before the fix they were interpolated unquoted or
inside double quotes, so a value like ``$(touch pwned)`` or ``"; rm -rf ...``
executed on ``source``.

These tests are red on the vulnerable code and assert:
- sourcing ``env.sh`` never runs an injected command,
- each variable value round-trips exactly (including quotes, ``$``, backticks,
  newlines and backslashes),
- PowerShell assignments use single-quoted literals with ``''`` escaping and
  ``$`` is not interpolated,
- descriptions/comments cannot break out into code,
- invalid variable names are never emitted as executable shell/PowerShell code.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import env as env_mod  # noqa: E402


def _write_envs(tmp_path: Path, envs: dict) -> Path:
    result = env_mod.generate_env_scripts({"environments": envs}, tmp_path)
    assert result[env_mod.SET_SH] == "created"
    assert result[env_mod.SET_PS1] == "created"
    return tmp_path / env_mod.SET_SH


def _source_sh(script: Path, var: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            "/bin/sh",
            "-c",
            f'. "$1" >/dev/null; printf %s "${{{var}}}"',
            "sh",
            str(script),
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def _source_sh_quiet(script: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["/bin/sh", "-c", '. "$1" >/dev/null', "sh", str(script)],
        capture_output=True,
        text=True,
        check=False,
    )


def _decode_ps_single_literal(script: str, name: str) -> str:
    """Extract ``$env:NAME = '...'`` and decode PowerShell single-quote escaping."""
    prefix = f"$env:{name} = '"
    start = script.index(prefix) + len(prefix)
    out: list[str] = []
    i = start
    while i < len(script):
        ch = script[i]
        if ch == "'":
            if i + 1 < len(script) and script[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            return "".join(out)
        out.append(ch)
        i += 1
    raise AssertionError(f"unterminated single-quoted literal for {name}")


def test_sh_injection_payloads_do_not_execute_and_roundtrip(tmp_path: Path) -> None:
    marker = tmp_path / "pwned-sh"
    payloads = {
        "DOLLAR_CMD": f"$(touch {marker})",
        "BACKTICK_CMD": f"`touch {marker}`",
        "DQ_BREAK": f'"; touch {marker}; echo "',
        "SQ_BREAK": f"' ; touch {marker} ; #",
        "NEWLINE_BREAK": f"line1\ntouch {marker}\nline2",
        "DOLLAR_HOME": "$HOME",
        "BACKSLASH": r"a\b\\c\n",
        "PIPE": f"x | touch {marker}",
    }
    envs = {
        name: {"description": f"desc {name}", "default": value}
        for name, value in payloads.items()
    }
    script = _write_envs(tmp_path, envs)

    proc = _source_sh_quiet(script)
    assert proc.returncode == 0, proc.stderr
    assert not marker.exists(), "injected command executed while sourcing env.sh"

    for name, expected in payloads.items():
        got = _source_sh(script, name)
        assert got.returncode == 0, got.stderr
        assert got.stdout == expected, (name, got.stdout, expected)


def test_sh_description_cannot_inject_code(tmp_path: Path) -> None:
    marker = tmp_path / "pwned-desc"
    envs = {
        "SAFE_VAR": {
            "description": f"line one\n$(touch {marker})\n'\" ; touch {marker}",
            "default": "ok",
        },
        "OTHER": {"description": f"`touch {marker}`", "default": "ok2"},
    }
    script = _write_envs(tmp_path, envs)

    proc = _source_sh_quiet(script)
    assert proc.returncode == 0, proc.stderr
    assert not marker.exists(), "description injected into shell comments"
    # Valid variables still work.
    assert _source_sh(script, "SAFE_VAR").stdout == "ok"


def test_sh_invalid_variable_names_are_not_executable(tmp_path: Path) -> None:
    marker = tmp_path / "pwned-var"
    envs = {
        f"EVIL; touch {marker}; #": {"description": "bad", "default": "x"},
        f"BAD\nNAME": {"description": "bad2", "default": "y"},
        "GOOD_VAR": {"description": "good", "default": "z"},
    }
    _write_envs(tmp_path, envs)

    for script in (
        tmp_path / env_mod.SET_SH,
        tmp_path / env_mod.UNSET_SH,
    ):
        proc = _source_sh_quiet(script)
        assert proc.returncode == 0, proc.stderr
    assert not marker.exists(), "invalid variable name was emitted as code"


def test_sh_unset_payload_values_and_valid_unset(tmp_path: Path) -> None:
    marker = tmp_path / "pwned-unset"
    payloads = {
        "DOLLAR_CMD": f"$(touch {marker})",
        "SQ_BREAK": f"'; touch {marker}; #",
    }
    envs = {
        name: {"description": f"desc\n$(touch {marker})", "default": value}
        for name, value in payloads.items()
    }
    _write_envs(tmp_path, envs)
    set_script = tmp_path / env_mod.SET_SH
    unset_script = tmp_path / env_mod.UNSET_SH

    proc = subprocess.run(
        [
            "/bin/sh",
            "-c",
            '. "$1" >/dev/null; . "$2" >/dev/null; printf %s "${DOLLAR_CMD-unset}"',
            "sh",
            str(set_script),
            str(unset_script),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert not marker.exists(), "injected command executed in unset flow"
    assert proc.stdout == "unset"


def test_sh_positive_values_remain_readable_and_exact(tmp_path: Path) -> None:
    values = {
        "API_URL": "https://example.com/api?x=1&y=2",
        "PATH_ENTRY": "/usr/local/bin:/opt/app",
        "GREETING": "hello world",
        "APOSTROPHE": "it's fine",
        "PASSWORD": "p@ss'word",
    }
    envs = {
        name: {"description": "normal value", "default": value}
        for name, value in values.items()
    }
    script = _write_envs(tmp_path, envs)
    text = script.read_text(encoding="utf-8")
    assert "export API_URL='https://example.com/api?x=1&y=2'" in text
    assert "export APOSTROPHE='it'\\''s fine'" in text

    for name, expected in values.items():
        got = _source_sh(script, name)
        assert got.returncode == 0, got.stderr
        assert got.stdout == expected, (name, got.stdout, expected)


def test_ps_injection_payloads_use_safe_single_quoted_literals(tmp_path: Path) -> None:
    marker = tmp_path / "pwned-ps"
    payloads = {
        "DOLLAR_CMD": f"$(touch {marker})",
        "BACKTICK_CMD": f"`touch {marker}`",
        "DQ_BREAK": f'"; touch {marker}; echo "',
        "SQ_BREAK": f"'; touch {marker}; #",
        "DOUBLE_SQ": "a''b'c",
        "NEWLINE_BREAK": f"line1\ntouch {marker}\nline2",
        "DOLLAR_HOME": "$HOME",
        "BACKSLASH": r"a\b\\c`n",
    }
    envs = {
        name: {"description": f"desc {name}", "default": value}
        for name, value in payloads.items()
    }
    _write_envs(tmp_path, envs)
    ps = (tmp_path / env_mod.SET_PS1).read_text(encoding="utf-8")

    for name, expected in payloads.items():
        assert f"$env:{name} = '" in ps
        assert f'$env:{name} = "' not in ps, f"{name} uses interpolating double quotes"
        decoded = _decode_ps_single_literal(ps, name)
        assert decoded == expected, (name, decoded, expected)


def test_ps_description_and_name_injection_are_neutralized(tmp_path: Path) -> None:
    marker = tmp_path / "pwned-ps-desc"
    envs = {
        "SAFE_VAR": {
            "description": f"desc\n$(touch {marker})\n`touch {marker}`",
            "default": "ok",
        },
        "EVIL; touch x": {"description": "bad", "default": "x"},
    }
    _write_envs(tmp_path, envs)
    ps = (tmp_path / env_mod.SET_PS1).read_text(encoding="utf-8")
    unset_ps = (tmp_path / env_mod.UNSET_PS1).read_text(encoding="utf-8")

    # Description newline must not create a standalone executable line.
    for line in ps.splitlines():
        stripped = line.strip()
        assert not (stripped.startswith("$(touch") or stripped.startswith("`touch"))
    # Invalid variable name is not emitted as cmdlet target / env assignment.
    assert "$env:EVIL" not in ps
    assert "Remove-Item env:EVIL" not in unset_ps
    assert "$env:SAFE_VAR = 'ok'" in ps
    # Valid unset line remains functional and Write-Host is single-quoted.
    assert "Remove-Item env:SAFE_VAR -ErrorAction SilentlyContinue" in unset_ps
    assert re.search(r"Write-Host '[^']*SAFE_VAR", unset_ps)
