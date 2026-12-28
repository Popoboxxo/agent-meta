"""#1784: Gemini TodoWrite must be silently dropped, not emitted."""
from __future__ import annotations

from pathlib import Path

from lib.log import SyncLog
from lib.provider_transform import _validate_tools_against_whitelist


def test_gemini_todowrite_is_dropped_silently():
    root = Path(__file__).resolve().parents[1]
    log = SyncLog()

    out = _validate_tools_against_whitelist(
        ["Read", "TodoWrite", "WebSearch"],
        "Gemini",
        root,
        log,
        "developer",
    )

    assert out == ["Read", "WebSearch"]
    assert not log.warnings
    assert any("TodoWrite" in msg and "dropped by design" in msg for msg in log.infos)
