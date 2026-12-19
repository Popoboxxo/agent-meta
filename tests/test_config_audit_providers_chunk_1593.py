"""Regression tests for issue #1593-C5: truncated provider touchpoint chunks.

``config_audit_providers`` locates a provider-keyed construct with a regex whose
body capture stops at the first line-starting ``}``. A construct containing a
nested dict therefore ends inside the nested block, and every provider listed
after it was reported as "missing" — a false finding that pointed at a file
which actually mentions it.
"""

import re
from pathlib import Path

from scripts.lib.config_audit_providers import (
    ProviderTouchpoint,
    _extract_balanced,
    find_missing_providers,
)

_NESTED_CONSTRUCT = '''\
_PROVIDER_PENDING_FILES: dict[str, str] = {
    "alpha": {
        "file": "a.md",
        "nested": {"depth": 1},
    },
    "beta": "b.md",
}
'''

_TOUCHPOINT = ProviderTouchpoint(
    id="test.pending_tasks",
    file="scripts/lifecycle_check.py",
    chunk_pattern=re.compile(
        r"_PROVIDER_PENDING_FILES\s*:\s*dict\[[^\]]*\]\s*=\s*\{(.*?)\n\s*\}", re.S
    ),
    description="fixture map",
)


def _fixture_root(tmp_path: Path, body: str) -> Path:
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir()
    (scripts_dir / "lifecycle_check.py").write_text(body, encoding="utf-8")
    return tmp_path


def test_nested_dict_does_not_hide_providers_listed_after_it(tmp_path):
    root = _fixture_root(tmp_path, _NESTED_CONSTRUCT)
    missing = find_missing_providers(root, {"alpha", "beta"}, touchpoints=(_TOUCHPOINT,))
    assert missing == []


def test_provider_really_absent_is_still_reported(tmp_path):
    root = _fixture_root(tmp_path, _NESTED_CONSTRUCT)
    missing = find_missing_providers(
        root, {"alpha", "beta", "gamma"}, touchpoints=(_TOUCHPOINT,)
    )
    assert [provider for _, provider in missing] == ["gamma"]


def test_balanced_extraction_skips_braces_in_strings_and_comments():
    source = 'x = {\n  "a": "}}{",  # } not a delimiter\n  "b": {"c": 1},\n}\n'
    open_index = source.index("{")
    chunk = _extract_balanced(source, open_index)
    assert chunk is not None
    # Both entries are inside the body: the brace inside the string and the one
    # in the comment did not close the construct early.
    assert '"a": "}}{"' in chunk
    assert '"b": {"c": 1}' in chunk
    assert chunk.startswith('\n  "a"')


def test_unbalanced_construct_is_skipped_not_reported(tmp_path):
    root = _fixture_root(tmp_path, "_PROVIDER_PENDING_FILES = {\n  'alpha': 'a',\n")
    missing = find_missing_providers(root, {"beta"}, touchpoints=(_TOUCHPOINT,))
    # No match at all -> the touchpoint is silently skipped (warn-only design).
    assert missing == []


def test_extract_balanced_rejects_non_delimiters():
    assert _extract_balanced("abc", 0) is None
    assert _extract_balanced("{", 0) is None
