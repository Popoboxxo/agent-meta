"""Per-flag documentation checks for config/provider-capabilities.yaml.

The capability header documents each flag group once, with its ``# Doc:``
line(s) after the flag list. Asserting only "the URL appears somewhere in the
header" would pass even when a flag's own group lost its Doc line, so each
check resolves the flag's group first and validates the Doc paragraph inside
it (flag name and URL/date in one match, not somewhere else in the file).
"""
from __future__ import annotations

import re

_DOC_BLOCK = re.compile(r"^# Doc:.*(?:\n#\s{4,}.*)*", re.MULTILINE)


def documented_block(header: str, flag: str) -> str:
    """Header slice from *flag*'s mention through its group's Doc paragraph."""
    match = re.search(rf"^#.*\b{re.escape(flag)}\b", header, re.MULTILINE)
    assert match, f"{flag} not documented in the capability header"
    rest = header[match.start():]
    doc = _DOC_BLOCK.search(rest)
    assert doc, f"{flag}: its documentation group has no '# Doc:' line"
    return rest[: doc.end()]


def assert_flag_documented(
    header: str,
    flag: str,
    urls: tuple[str, ...],
    retrieved: str = "2026-11-30",
) -> None:
    """The flag's own Doc paragraph names every *url* and the retrieval date."""
    block = documented_block(header, flag)
    for url in urls:
        assert url in block, f"{flag}: {url} missing from its Doc paragraph"
    assert f"retrieved {retrieved}" in block, (
        f"{flag}: retrieval date {retrieved} missing from its Doc paragraph"
    )
