"""IC-1: ``family`` schema block and loader validation (#877).

Covers AC-1 (absent key = no-op), AC-2 (valid block accepted), AC-3 (pattern
errors exit 1 with ``ERROR: <config_path>: family:``) and AC-4 (containment
enforced via the loader).

Run: python3 -m pytest tests/test_family_schema.py -q --basetemp=/var/tmp/agent-meta-pytest-877
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

jsonschema = pytest.importorskip("jsonschema")

from lib.config import _validate_family  # noqa: E402

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCHEMA_PATH = _REPO_ROOT / "config" / "project-config.schema.json"

PIN = "0123456789abcdef0123456789abcdef01234567"
CANON = "https://github.com/org/ha-gauge-canon"


def _schema() -> dict:
    with _SCHEMA_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def _family(**overrides) -> dict:
    family = {"slug": "ha-gauge", "canon": CANON, "pinned_commit": PIN}
    family.update(overrides)
    return family


def _config(family: dict | None = None) -> dict:
    config: dict = {
        "project": {"name": "ha-go-gauge", "prefix": "hgg", "short": "hgg"},
    }
    if family is not None:
        config["family"] = family
    return config


def _config_path(tmp_path: Path) -> Path:
    path = tmp_path / ".meta-config" / "project.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("project:\n  name: ha-go-gauge\n", encoding="utf-8")
    return path


class _RunSpy:
    """Answer ``git rev-parse HEAD`` with a fixed SHA and record calls."""

    def __init__(self, stdout: str):
        self.calls: list[tuple[list[str], dict]] = []
        self._stdout = stdout

    def __call__(self, args, **kwargs):
        self.calls.append((list(args), kwargs))
        return subprocess.CompletedProcess(args, 0, stdout=self._stdout, stderr="")

    @property
    def commands(self) -> list[list[str]]:
        return [args for args, _ in self.calls]


# --- schema contract (IC-1) ------------------------------------------------


def test_schema_family_block_matches_ic1():
    family = _schema()["properties"]["family"]
    assert family["type"] == "object"
    assert family["additionalProperties"] is False
    assert family["required"] == ["slug", "canon", "pinned_commit"]
    properties = family["properties"]
    assert properties["slug"]["pattern"] == "^[a-z][a-z0-9-]*$"
    for field in ("canon", "member", "checkout"):
        assert properties[field]["minLength"] == 1
    assert properties["pinned_commit"]["pattern"] == "^[0-9a-f]{40}$"
    classes = properties["classes"]
    assert classes["type"] == "array"
    assert classes["uniqueItems"] is True
    assert classes["items"]["enum"] == ["rules", "snippets", "contracts"]
    assert classes["default"] == ["rules", "snippets", "contracts"]


def test_schema_accepts_valid_family_block():
    jsonschema.validate(_config(_family()), _schema())


def test_schema_accepts_full_family_block():
    jsonschema.validate(
        _config(
            _family(
                member="ha-go-gauge",
                checkout="vendor/ha-gauge-canon",
                classes=["rules"],
            )
        ),
        _schema(),
    )


@pytest.mark.parametrize(
    "family",
    [
        pytest.param({}, id="missing-all-required"),
        pytest.param({"slug": "ha-gauge", "canon": CANON}, id="missing-pin"),
        pytest.param({"canon": CANON, "pinned_commit": PIN}, id="missing-slug"),
        pytest.param(_family(slug="Ha-Gauge"), id="slug-uppercase"),
        pytest.param(_family(slug="1gauge"), id="slug-leading-digit"),
        pytest.param(_family(slug="ha_gauge"), id="slug-underscore"),
        pytest.param(_family(slug=""), id="slug-empty"),
        pytest.param(_family(canon=""), id="canon-empty"),
        pytest.param(_family(pinned_commit="abc123"), id="pin-short"),
        pytest.param(_family(pinned_commit="A" * 40), id="pin-uppercase"),
        pytest.param(_family(pinned_commit="v1.2.3"), id="pin-tag"),
        pytest.param(_family(classes=["roles"]), id="classes-unknown"),
        pytest.param(_family(classes=["rules", "rules"]), id="classes-duplicate"),
        pytest.param(_family(classes="rules"), id="classes-not-array"),
        pytest.param(_family(bogus=1), id="unknown-key"),
    ],
)
def test_schema_rejects_invalid_family_variants(family):
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(_config(family), _schema())


# --- loader validation (IC-1) ---------------------------------------------


def test_validate_family_without_key_is_noop(tmp_path, capsys):
    config_path = _config_path(tmp_path)
    assert _validate_family(_config(), config_path) is None
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_validate_family_accepts_valid_block(tmp_path, monkeypatch):
    (tmp_path / "external" / "ha-gauge-canon").mkdir(parents=True)
    spy = _RunSpy(stdout=PIN + "\n")
    monkeypatch.setattr(subprocess, "run", spy)
    config_path = _config_path(tmp_path)

    assert _validate_family(_config(_family()), config_path) is None
    assert spy.commands == [["git", "rev-parse", "HEAD"]]


@pytest.mark.parametrize(
    ("family", "code"),
    [
        pytest.param(_family(slug="Ha-Gauge"), "family.invalid-config", id="slug"),
        pytest.param(_family(pinned_commit="abc"), "family.pin-not-a-commit", id="pin"),
        pytest.param(_family(checkout="/abs/canon"), "family.checkout-invalid", id="absolute"),
        pytest.param(_family(checkout="../canon"), "family.checkout-invalid", id="dotdot"),
    ],
)
def test_validate_family_hard_exits_with_prefixed_error(
    tmp_path, capsys, family, code,
):
    config_path = _config_path(tmp_path)
    with pytest.raises(SystemExit) as exc:
        _validate_family(_config(family), config_path)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert err.startswith(f"ERROR: {config_path}: family: ")
    assert code in err


def test_validate_family_missing_checkout_hard_exits(tmp_path, capsys):
    config_path = _config_path(tmp_path)
    with pytest.raises(SystemExit) as exc:
        _validate_family(_config(_family()), config_path)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "family.checkout-missing" in err
    assert "git submodule update --init external/ha-gauge-canon" in err


def test_validate_family_does_not_write_on_error(tmp_path, capsys):
    config_path = _config_path(tmp_path)
    before = sorted(path for path in tmp_path.rglob("*"))
    with pytest.raises(SystemExit):
        _validate_family(_config(_family(slug="Bad Slug")), config_path)
    capsys.readouterr()
    assert sorted(path for path in tmp_path.rglob("*")) == before
