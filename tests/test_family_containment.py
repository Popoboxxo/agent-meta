"""IC-1/IC-2: family declaration defaults, containment and pin validation (#877).

Covers AC-3 (pattern errors), AC-4 (containment), AC-5 (missing checkout, no
auto-clone), AC-6 (pin mismatch) and AC-23 (exactly one ``git rev-parse``,
no clone/fetch).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from lib.family import (
    DEFAULT_CHECKOUT_TEMPLATE,
    FAMILY_CLASSES,
    FamilyDeclaration,
    checkout_commit,
    normalize_canon_ref,
    parse_family_declaration,
    validate_family_config,
)

PIN = "0123456789abcdef0123456789abcdef01234567"
CANON = "https://github.com/org/ha-gauge-canon"


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    root = tmp_path / "member"
    root.mkdir()
    return root


def _config(**family_overrides) -> dict:
    family = {"slug": "ha-gauge", "canon": CANON, "pinned_commit": PIN}
    family.update(family_overrides)
    return {"project": {"name": "ha-go-gauge"}, "family": family}


def _codes(messages: list[str]) -> list[str]:
    return [message.split(":", 1)[0] for message in messages]


class _RunSpy:
    """Record ``subprocess.run`` calls and answer like a git invocation."""

    def __init__(self, stdout: str = "", returncode: int = 0):
        self.calls: list[tuple[list[str], dict]] = []
        self._stdout = stdout
        self._returncode = returncode

    def __call__(self, args, **kwargs):
        self.calls.append((list(args), kwargs))
        return subprocess.CompletedProcess(
            args, self._returncode, stdout=self._stdout, stderr="",
        )

    @property
    def commands(self) -> list[list[str]]:
        return [args for args, _ in self.calls]


# --- declaration parsing ---------------------------------------------------

def test_parse_returns_none_without_family_key():
    assert parse_family_declaration({"project": {"name": "x"}}) is None


def test_parse_applies_structural_defaults():
    declaration = parse_family_declaration(_config())
    assert declaration == FamilyDeclaration(
        slug="ha-gauge",
        canon=CANON,
        member="ha-go-gauge",
        checkout="external/ha-gauge-canon",
        pinned_commit=PIN,
        classes=("rules", "snippets", "contracts"),
    )
    assert DEFAULT_CHECKOUT_TEMPLATE == "external/{slug}-canon"
    assert FAMILY_CLASSES == ("rules", "snippets", "contracts")


def test_parse_keeps_explicit_values():
    declaration = parse_family_declaration(
        _config(
            member="ha-command-gauge",
            checkout="vendor/canon",
            classes=["rules"],
        )
    )
    assert declaration.member == "ha-command-gauge"
    assert declaration.checkout == "vendor/canon"
    assert declaration.classes == ("rules",)


@pytest.mark.parametrize(
    ("canon", "expected"),
    [
        ("https://github.com/org/ha-gauge-canon", CANON),
        ("  https://github.com/org/ha-gauge-canon/  ", CANON),
        ("https://github.com/org/ha-gauge-canon.git", CANON),
        ("https://github.com/org/ha-gauge-canon.git/", CANON),
    ],
)
def test_normalize_canon_ref(canon, expected):
    assert normalize_canon_ref(canon) == expected


# --- no-op without key -----------------------------------------------------

def test_validate_without_family_key_is_noop(monkeypatch):
    spy = _RunSpy()
    monkeypatch.setattr(subprocess, "run", spy)
    assert validate_family_config({"project": {"name": "x"}}, Path("/nonexistent")) == []
    assert spy.calls == []


# --- structural errors -----------------------------------------------------

@pytest.mark.parametrize("slug", ["Ha_Gauge", "1gauge", "ha gauge", ""])
def test_invalid_slug_is_invalid_config(project_root, slug):
    messages = validate_family_config(_config(slug=slug), project_root)
    assert "family.invalid-config" in _codes(messages)


@pytest.mark.parametrize("pin", ["abc123", "A" * 40, PIN + "0", ""])
def test_invalid_pin_is_pin_not_a_commit(project_root, pin):
    messages = validate_family_config(_config(pinned_commit=pin), project_root)
    assert "family.pin-not-a-commit" in _codes(messages)


def test_malformed_family_block_is_invalid_config(project_root):
    messages = validate_family_config(
        {"project": {"name": "x"}, "family": []}, project_root,
    )
    assert _codes(messages) == ["family.invalid-config"]


# --- containment -----------------------------------------------------------

@pytest.mark.parametrize(
    "checkout", ["/abs/canon", "../canon", "external/../../canon", ""],
)
def test_invalid_checkout_path_is_containment_error(project_root, checkout):
    messages = validate_family_config(_config(checkout=checkout), project_root)
    assert "family.checkout-invalid" in _codes(messages)
    assert "family.checkout-missing" not in _codes(messages)


def test_symlink_escape_is_containment_error(project_root, tmp_path):
    outside = tmp_path / "outside-canon"
    outside.mkdir()
    (project_root / "external").symlink_to(outside, target_is_directory=True)
    messages = validate_family_config(_config(), project_root)
    assert _codes(messages) == ["family.checkout-invalid"]


# --- checkout / pin checks -------------------------------------------------

def test_missing_checkout_names_submodule_init(project_root):
    messages = validate_family_config(_config(), project_root)
    assert _codes(messages) == ["family.checkout-missing"]
    assert "git submodule update --init external/ha-gauge-canon" in messages[0]


def test_pin_mismatch_reports_actual_and_expected(project_root, monkeypatch):
    checkout = project_root / "external" / "ha-gauge-canon"
    checkout.mkdir(parents=True)
    other = "f" * 40
    spy = _RunSpy(stdout=other + "\n")
    monkeypatch.setattr(subprocess, "run", spy)

    messages = validate_family_config(_config(), project_root)

    assert _codes(messages) == ["family.pin-mismatch"]
    assert f"actual={other}" in messages[0]
    assert f"expected={PIN}" in messages[0]
    assert spy.commands == [["git", "rev-parse", "HEAD"]]
    assert spy.calls[0][1]["timeout"] == 5
    assert spy.calls[0][1]["cwd"] == checkout.resolve()
    assert not any("clone" in cmd or "fetch" in cmd for cmd in spy.commands)


def test_non_git_checkout_is_pin_mismatch(project_root, monkeypatch):
    (project_root / "external" / "ha-gauge-canon").mkdir(parents=True)
    spy = _RunSpy(stdout="", returncode=128)
    monkeypatch.setattr(subprocess, "run", spy)

    messages = validate_family_config(_config(), project_root)

    assert _codes(messages) == ["family.pin-mismatch"]
    assert "actual=not-a-git-checkout" in messages[0]


def test_matching_pin_is_valid_with_exactly_one_git_call(project_root, monkeypatch):
    (project_root / "external" / "ha-gauge-canon").mkdir(parents=True)
    spy = _RunSpy(stdout=PIN + "\n")
    monkeypatch.setattr(subprocess, "run", spy)

    assert validate_family_config(_config(), project_root) == []
    assert spy.commands == [["git", "rev-parse", "HEAD"]]


# --- checkout_commit -------------------------------------------------------

def test_checkout_commit_returns_full_sha(tmp_path, monkeypatch):
    spy = _RunSpy(stdout=PIN + "\n")
    monkeypatch.setattr(subprocess, "run", spy)
    assert checkout_commit(tmp_path) == PIN
    assert spy.commands == [["git", "rev-parse", "HEAD"]]
    assert spy.calls[0][1]["timeout"] == 5
    assert spy.calls[0][1]["cwd"] == tmp_path


def test_checkout_commit_returns_none_on_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy(returncode=128))
    assert checkout_commit(tmp_path) is None


def test_checkout_commit_returns_none_when_git_is_unavailable(tmp_path, monkeypatch):
    def _raise(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "run", _raise)
    assert checkout_commit(tmp_path) is None
