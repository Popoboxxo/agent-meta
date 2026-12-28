"""Hit API in ``lib/secrets.py`` (SPEC-secret-scan-allowlist, task 1).

``find_secret_matches`` exposes every unsafe hit with its offsets; the
long-standing ``scan_for_secrets`` stays the deduplicated wrapper (one label
per pattern, same order). All secret-looking values are assembled at runtime so
this file never carries a literal credential pattern.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from lib import secrets  # noqa: E402


def _aws_key() -> str:
    return "AKIA" + "ABCDEFGHIJKLMNOP"


def _openai_style_key() -> str:
    return "sk-" + "0123456789abcdef" * 3  # 48 chars


def test_task_1_find_secret_matches_returns_all_occurrences():
    aws = _aws_key()
    content = f'first = "{aws}"\nsecond = "{aws}"\n'

    matches = secrets.find_secret_matches(content)

    aws_matches = [m for m in matches if m.label == "AWS access key ID"]
    assert len(aws_matches) == 2
    for match in aws_matches:
        assert match.value == aws
        assert content[match.start:match.end] == aws


def test_task_1_offset_slices_reconstruct_the_value():
    content = f'{"x" * 7}{_aws_key()}{"y" * 3}'
    (match,) = secrets.find_secret_matches(content)
    assert match.start == 7
    assert match.end == 7 + len(_aws_key())


def test_task_1_order_is_pattern_major():
    # The OpenAI-style key appears later in the text but stems from the first
    # pattern, so it must be reported first (identical to the legacy output).
    content = f'{_aws_key()} {_openai_style_key()}'
    labels = [match.label for match in secrets.find_secret_matches(content)]
    assert labels == ["OpenAI-style API key", "AWS access key ID"]


def test_task_1_scan_for_secrets_labels_unchanged():
    content = f'AWS_SECRET_ACCESS_KEY = "{_aws_key()}"\n'
    assert secrets.scan_for_secrets(content) == ["AWS access key ID"]


def test_task_1_scan_for_secrets_collapses_repeated_hits():
    aws = _aws_key()
    content = f'a = "{aws}"\nb = "{aws}"\n'
    assert secrets.scan_for_secrets(content) == ["AWS access key ID"]
    assert len(secrets.find_secret_matches(content)) == 2


def test_task_1_project_patterns_are_appended_last():
    config = {"security": {"secret-patterns": [
        {"name": "custom token", "regex": r"my_[a-zA-Z0-9]{8}"},
    ]}}
    content = f'{_aws_key()} my_1234abcd'
    labels = [match.label for match in secrets.find_secret_matches(content, config)]
    assert labels == ["AWS access key ID", "custom token"]


def test_task_1_safe_values_still_filtered():
    content = 'api_key = "example_example_example"\n'
    assert secrets.find_secret_matches(content) == []
    assert secrets.scan_for_secrets(content) == []


def test_task_1_pattern_constants_unchanged():
    # N2/S8: detection and safety constants stay byte-identical.
    assert secrets._SECRET_PATTERNS[0] == (r'sk-[a-zA-Z0-9]{48}', "OpenAI-style API key")
    assert r"example" in secrets._SAFE_PATTERNS
    assert len(secrets._SECRET_PATTERNS) == 11


def _jwt_example() -> str:
    # Classic non-secret JWT example (sub=1234567890), assembled at runtime.
    return ("eyJ" + "hbGciOiJIUzI1NiJ9."
            + "eyJ" + "zdWIiOiIxMjM0NTY3ODkwIn0."
            + "dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U")


def _bearer_literal() -> str:
    # Literal (non-reference) bearer credential, assembled at runtime.
    return "Bearer " + "tok_" + "live_" + "ABCDEFGHIJKLMNOP"


def test_task_1729_bearer_dollar_var_reference_is_safe():
    # $VAR (no braces) is a reference, not a literal credential.
    content = 'expect(x).toContain(\'"Authorization: Bearer $SERVICE_API_TOKEN"\');\n'
    assert secrets.scan_for_secrets(content) == []
    assert secrets.find_secret_matches(content) == []


def test_task_1729_bearer_template_expr_reference_is_safe():
    # ${expr} (non-UPPER_CASE / expression) is a reference, not a literal credential.
    content = 'expect(y).toContain("Bearer ${getToken()}");\n'
    assert secrets.scan_for_secrets(content) == []
    assert secrets.find_secret_matches(content) == []


def test_task_1729_bearer_template_member_expr_reference_is_safe():
    # ${config.token} style expression is a reference, not a literal credential.
    content = 'const h = "Bearer ${config.token}";\n'
    assert secrets.scan_for_secrets(content) == []


def test_task_1729_bearer_literal_token_still_reported():
    content = f"Authorization: {_bearer_literal()}\n"
    labels = secrets.scan_for_secrets(content)
    assert "Literal Bearer token" in labels


def test_task_1729_bearer_dollar_ref_followed_by_literal_still_reported():
    # $x followed by a literal token must NOT be treated as a safe ref.
    content = f"Authorization: Bearer $x{_jwt_example()}\n"
    labels = secrets.scan_for_secrets(content)
    assert "Literal Bearer token" in labels or "JWT / Bearer token" in labels


def test_task_1729_bearer_braced_ref_followed_by_literal_still_reported():
    # ${x} followed by a literal token must NOT be treated as a safe ref.
    content = f"Authorization: Bearer ${{x}}{_jwt_example()}\n"
    labels = secrets.scan_for_secrets(content)
    assert "Literal Bearer token" in labels or "JWT / Bearer token" in labels
