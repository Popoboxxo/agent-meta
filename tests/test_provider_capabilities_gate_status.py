"""#1412 (Claude/OpenCode part), #1416 9a, #1417 Codex comment -- gate-status truthfulness.

Data/comment corrections in ``config/provider-capabilities.yaml`` plus the
``--validate`` enforcement line per provider. Claude and Mammouth renders must
stay byte-identical (AC-1412-2): ``VERIFIED-DOCS`` never activates the shell
grant (``provider_transform._shell_grant_active`` only honours VERIFIED-RUNTIME).

Run: python3 -m pytest tests/test_provider_capabilities_gate_status.py -q
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.consistency.runtime_gate_status import runtime_gate_status_lines  # noqa: E402
from lib.provider_transform import _shell_grant_active  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402

CAPS_PATH = REPO_ROOT / "config" / "provider-capabilities.yaml"
CAPS_TEXT = CAPS_PATH.read_text(encoding="utf-8")
CAPS = yaml.safe_load(CAPS_TEXT)["capabilities"]
_URL_RE = re.compile(r"https?://\S+")
_DATE_RE = re.compile(r"retrieved 20\d\d-\d\d-\d\d")


def _block(provider: str) -> str:
    """Raw text of one provider block under ``capabilities:`` (comments included)."""
    match = re.search(
        rf"^  {provider}:\n(.*?)(?=^  [A-Za-z]+:\n|\Z)", CAPS_TEXT, re.M | re.S
    )
    assert match, provider
    return match.group(1)


def _comment_lines(block: str) -> str:
    return "\n".join(
        line for line in block.splitlines() if "#" in line
    )


def test_claude_subagent_shell_verified_docs_with_source():
    assert CAPS["Claude"]["subagent-shell"] is True
    assert CAPS["Claude"]["subagent-shell-verified-state"] == "VERIFIED-DOCS"
    comments = _comment_lines(_block("Claude"))
    assert _URL_RE.search(comments) and _DATE_RE.search(comments)


def test_claude_docs_state_does_not_activate_shell_grant():
    # AC-1412-2 guard: VERIFIED-DOCS must never act like VERIFIED-RUNTIME.
    assert _shell_grant_active(True, "VERIFIED-DOCS") is False
    assert _shell_grant_active(True, "VERIFIED-RUNTIME") is True


def test_opencode_runtime_gate_documented_as_partial():
    block = _block("Opencode")
    assert CAPS["Opencode"]["runtime_gate"] == "permission"
    assert "PARTIAL" in block
    assert "#1412" in block


def test_antigravity_permissions_global_ui_only_with_url():
    block = _block("Gemini")
    assert "permissions: global/UI only" in block
    gem_comments = _comment_lines(block)
    assert _URL_RE.search(gem_comments) and _DATE_RE.search(gem_comments)


def test_sync_never_writes_under_antigravity_cli_home():
    # AC-1416-4: no code path of the syncer targets ~/.gemini/antigravity-cli/.
    offenders = []
    for path in list((REPO_ROOT / "scripts").rglob("*.py")):
        for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "antigravity-cli" in line and not line.lstrip().startswith(("#", '"""')):
                offenders.append(f"{path.relative_to(REPO_ROOT)}:{no}")
    assert offenders == []
    # Config must not declare it as a managed write target either.
    providers = yaml.safe_load(
        (REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8")
    )["providers"]
    assert "antigravity-cli" not in yaml.safe_dump(providers)


def test_codex_comment_names_url_date_events_and_hooks_key():
    # AC-1417-1
    block = _block("Codex")
    header = CAPS_TEXT[: CAPS_TEXT.index("  Codex:\n")].rsplit("\n\n", 1)[-1]
    text = header + block
    assert _URL_RE.search(header) and _DATE_RE.search(header)
    for event in ("PreToolUse", "PostToolUse", "SessionStart", "Stop"):
        assert event in text
    assert "[features].hooks" in text or "`hooks`" in text
    assert "codex_hooks" in text  # only as the deprecated alias
    assert re.search(r"codex_hooks[^\n]*(deprecated|alias|renamed|replaced)", text, re.I)


def test_validate_status_line_per_provider():
    providers = ["Claude", "Opencode", "Gemini", "Mammouth"]
    config = {"ai-providers": providers}
    provider_config = load_providers_config(REPO_ROOT, config)
    lines = runtime_gate_status_lines(config, provider_config, REPO_ROOT)
    assert len(lines) == len(providers)
    by_provider = {line.split(":", 1)[0]: line for line in lines}
    assert by_provider["Claude"] == "Claude: hook (enforced)"
    # The v2 default resolves to tier plugin -> enforced (the declared
    # runtime_gate capability label remains `permission`).
    assert by_provider["Opencode"] == "Opencode: permission (enforced)"
    # #1676/#1680: base Gemini hook wiring is now internally consistent, so the
    # default (no profile) is enforced rather than reporting a mismatch.
    assert by_provider["Gemini"] == "Gemini: hook (enforced)"
    assert by_provider["Mammouth"].startswith("Mammouth: ")
    for line in lines:
        assert re.fullmatch(
            r"\w+: \w+ \((enforced|partial|advisory|not enforced: .+)\)", line
        ), line


def test_validate_status_never_stronger_than_flags():
    config = {"ai-providers": ["Claude"]}
    provider_config = {"Claude": {}}  # no hook_protocol -> effective advisory
    lines = runtime_gate_status_lines(config, provider_config, REPO_ROOT)
    assert lines == ["Claude: hook (advisory)"]
