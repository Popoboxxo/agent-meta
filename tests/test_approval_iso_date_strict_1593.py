"""Regression tests for issue #1593-18: ``is_valid_iso_date`` accepted ``20260901``.

``date.fromisoformat`` also parses the compact ``YYYYMMDD`` form from Python
3.11 on, but the approval-provenance grammar
(``> approved-by: user-instruction YYYY-MM-DD``) only allows the dashed form.
The shape is therefore checked before parsing.
"""

import pytest

from scripts.lib.approval import is_valid_iso_date, status_date


@pytest.mark.parametrize(
    "value",
    [
        "20260901",       # compact form — the regression this fixes
        "2026091",        # 7 digits
        "2026-09-1",      # single-digit month/day
        "2026-9-01",
        "2026-W36-2",     # ISO week date
        "2026-09-01T00:00",
        "2026-02-30",     # right shape, impossible day
        "2026-13-01",     # right shape, impossible month
        "",
        "not-a-date",
    ],
)
def test_non_dashed_or_impossible_dates_are_rejected(value: str) -> None:
    assert is_valid_iso_date(value) is False


@pytest.mark.parametrize("value", ["2026-09-01", "2024-02-29", "1999-12-31"])
def test_real_calendar_days_are_accepted(value: str) -> None:
    assert is_valid_iso_date(value) is True


def test_non_string_input_is_rejected() -> None:
    assert is_valid_iso_date(None) is False  # type: ignore[arg-type]


def test_compact_date_is_not_read_as_a_status_date() -> None:
    """The status-date extractor must not hand a compact date to the parser."""
    assert status_date("> Status: APPROVED (20260901)") is None
    assert status_date("> Status: APPROVED (2026-09-01)") == "2026-09-01"
