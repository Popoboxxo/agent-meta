"""#1742 / IC-17: the prompt before user files are destroyed and its CLI flag."""
from __future__ import annotations

import io
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.lib.generated_file_drift import FORCE_USER_FILES_NOTICE, confirm_destructive
from scripts.lib.log import SyncLog

_REPO_ROOT = Path(__file__).resolve().parents[1]
_FLAG = "--force-user-files"


@pytest.fixture(autouse=True)
def _no_interactive_prompts():
    """Override the repo-wide fixture: these tests exercise the TTY check itself."""


class _Tty(io.StringIO):
    def isatty(self) -> bool:
        super().isatty()  # raises ValueError when closed, like a real stream
        return True


def _terminal(monkeypatch) -> _Tty:
    """Make both streams a terminal; returns the stderr buffer.

    Not a fixture: pytest's capture reinstalls ``sys.stderr`` after setup.
    """
    err = _Tty()
    monkeypatch.setattr(sys, "stdin", _Tty())
    monkeypatch.setattr(sys, "stderr", err)
    return err


def _answer(monkeypatch, value) -> list:
    """Patch ``input``: return *value*, or raise it when it is an exception."""
    calls: list = []

    def _input(*args):
        calls.append(args)
        if isinstance(value, type) and issubclass(value, BaseException):
            raise value
        return value

    monkeypatch.setattr("builtins.input", _input)
    return calls


@pytest.mark.parametrize("answer, expected", [
    ("j", True), ("ja", True), ("y", True), (" YES ", True),
    ("", False), ("n", False), ("alle", False),
    (EOFError, False), (KeyboardInterrupt, False),
])
def test_interactive_answer(monkeypatch, answer, expected):
    terminal = _terminal(monkeypatch)
    calls = _answer(monkeypatch, answer)
    assert confirm_destructive("x löschen?", SyncLog(), False) is expected
    assert len(calls) == 1
    assert "x löschen? [j/N] " in terminal.getvalue()


@pytest.mark.parametrize("dry_run", [False, True])
def test_flag_answers_without_asking(monkeypatch, dry_run):
    _terminal(monkeypatch)
    calls = _answer(monkeypatch, "n")
    log = SyncLog()
    log.force_user_files = True
    assert confirm_destructive("x?", log, dry_run) is True
    assert calls == []


def test_dry_run_never_asks(monkeypatch):
    _terminal(monkeypatch)
    calls = _answer(monkeypatch, "j")
    log = SyncLog()
    assert confirm_destructive("x?", log, True) is False
    assert calls == []
    assert any("would ask: x?" in w for w in log.warnings)


def _closed() -> _Tty:
    stream = _Tty()
    stream.close()
    return stream


@pytest.mark.parametrize("stream", ["stdin", "stderr"])
@pytest.mark.parametrize("make", [lambda: None, _closed, io.StringIO],
                         ids=["none", "closed", "no-tty"])
def test_without_terminal_keeps(monkeypatch, stream, make):
    _terminal(monkeypatch)
    calls = _answer(monkeypatch, "j")
    monkeypatch.setattr(sys, stream, make())
    assert confirm_destructive("x?", SyncLog(), False) is False
    assert calls == []


# --- AC-52: the flag is the only switch, and nothing in the framework passes it

def test_flag_default_is_off(monkeypatch):
    monkeypatch.setenv("AGENT_META_FORCE_USER_FILES", "1")
    assert SyncLog().force_user_files is False


@pytest.mark.parametrize("argv, expected", [([], False), (["--force"], False), ([_FLAG], True)])
def test_cli_wiring(monkeypatch, argv, expected):
    import sync as sync_mod

    seen: list = []

    def _stop(_args, _root, log):
        seen.append(log.force_user_files)
        raise SystemExit(0)

    monkeypatch.setattr(sync_mod, "_build_context", _stop)
    monkeypatch.setattr(sys, "argv", ["sync.py", "--dry-run", *argv])
    with pytest.raises(SystemExit):
        sync_mod.main()
    assert seen == [expected]


def test_help_carries_the_notice():
    out = subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py"), "--help"],
        capture_output=True, text=True, timeout=60, env={"COLUMNS": "1000", "PATH": ""},
    ).stdout
    assert FORCE_USER_FILES_NOTICE in " ".join(out.split())


def test_nothing_in_the_framework_passes_the_flag():
    files = [_REPO_ROOT / "scripts" / "admin-server.py"]
    for directory in ("agents", "hooks", "commands", "rules"):
        files += [p for p in (_REPO_ROOT / directory).rglob("*") if p.is_file()]
    assert len(files) > 4
    assert [str(p) for p in files if _FLAG.encode() in p.read_bytes()] == []
