"""Issue #1688: invalid speech-mode is a validate error and leaves no stale rule."""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.config import _validate_speech_mode  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.rules import speech_mode_error, sync_speech_mode  # noqa: E402


@pytest.mark.parametrize("mode", [False, None, 5, "nope", "../x"])
def test_invalid_mode_is_error(mode):
    assert speech_mode_error(REPO_ROOT, {"speech-mode": mode})


@pytest.mark.parametrize("mode", ["full", "short", "caveman"])
def test_valid_mode_ok(mode):
    assert speech_mode_error(REPO_ROOT, {"speech-mode": mode}) is None
    assert speech_mode_error(REPO_ROOT, {}) is None


def test_validate_exits_on_yaml_bool(capsys):
    with pytest.raises(SystemExit):
        _validate_speech_mode({"speech-mode": False}, Path("/x/.meta-config/project.yaml"))
    assert "speech-mode" in capsys.readouterr().err


def test_stale_rule_removed_on_invalid_mode(tmp_path):
    stale = tmp_path / ".claude/rules/speech-mode.md"
    stale.parent.mkdir(parents=True)
    stale.write_text("old", encoding="utf-8")
    sync_speech_mode(REPO_ROOT, tmp_path, {"speech-mode": False}, SyncLog(), False)
    assert not stale.exists()
