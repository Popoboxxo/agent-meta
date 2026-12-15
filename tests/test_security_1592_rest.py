"""Security regression tests for issue #1592 (SEC-REST).

Covers two rest findings:

* A) ``meta_optimizer._redacted_config_text`` must mask the whole key span of a
  credential, including the indented continuation lines of a multi-line block
  scalar (``|`` / ``>``), not only the key line.
* B) ``report.html`` must not inject data values unescaped into the
  ``.html(...)`` sink.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import meta_optimizer as mo  # noqa: E402

CONFIG_TEXT = """\
variables:
  API_TOKEN: |
    sk-block-secret-one
    sk-block-secret-two

  KEEP_AFTER_PIPE: keep-pipe
  OTHER_TOKEN: >
    ghp-folded-secret-one
    ghp-folded-secret-two
  KEEP_AFTER_FOLD: keep-fold
  PROJECT_NAME: demo
"""

SECRET_FRAGMENTS = (
    "sk-block-secret-one",
    "sk-block-secret-two",
    "ghp-folded-secret-one",
    "ghp-folded-secret-two",
)

CREDENTIALS = ("variables.API_TOKEN", "variables.OTHER_TOKEN")


def test_redacted_config_text_masks_block_scalar_continuations():
    config = yaml.safe_load(CONFIG_TEXT)
    redacted, keys = mo._redacted_config_text(
        CONFIG_TEXT, config, CREDENTIALS)

    for secret in SECRET_FRAGMENTS:
        assert secret not in redacted
    assert "redacted credential" in redacted
    assert keys == ("API_TOKEN", "OTHER_TOKEN")

    # Next keys after each block scalar must survive untouched.
    assert "  KEEP_AFTER_PIPE: keep-pipe" in redacted
    assert "  KEEP_AFTER_FOLD: keep-fold" in redacted
    assert "  PROJECT_NAME: demo" in redacted


def test_credential_source_lines_covers_block_scalar_continuations():
    config = yaml.safe_load(CONFIG_TEXT)
    lines = CONFIG_TEXT.splitlines()
    markers = mo._credential_source_lines(
        CONFIG_TEXT, CREDENTIALS, config)

    for secret in ("sk-block-secret-one", "sk-block-secret-two",
                   "ghp-folded-secret-one", "ghp-folded-secret-two"):
        source_line = next(line for line in lines if secret in line)
        assert source_line in markers
        assert "redacted credential" in markers[source_line]


def test_report_html_escapes_html_sinks():
    text = (REPO_ROOT / "report.html").read_text(encoding="utf-8")
    assert "const escapeHtml" in text
    calls = re.findall(r"\.html\((.+?)\);", text, re.DOTALL)
    assert calls
    for call in calls:
        for expression in re.findall(r"\$\{(.*?)\}", call):
            assert expression.strip().startswith("escapeHtml("), expression
