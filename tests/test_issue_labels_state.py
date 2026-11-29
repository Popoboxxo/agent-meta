"""Persisted label-state manifest (Issue #1188, T17, IC-8).

Covers the file shape (``version`` + ``adapters.<id>.<repo>.labels``), the secret
and colour-free content (name + ``sha256:`` digest only), the sorted
one-label-per-line layout, the partial-apply rule (only successful labels are
recorded) and the additive read (a missing file is an empty state).

Run: python -m pytest tests/test_issue_labels_state.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.issue_adapters import (  # noqa: E402
    STATE_REL_PATH,
    STATE_VERSION,
    DesiredLabel,
    State,
    label_digest,
    load_state,
    save_state,
)

ADAPTER = "github"
REPO_KEY = "owner/repo"


def _label(name: str, color: str = "d73a4a", description: str = "Bug") -> DesiredLabel:
    return DesiredLabel(
        name=name,
        color=color,
        description=description,
        axis=name.split("/", 1)[0],
        value=name.split("/", 1)[1] if "/" in name else name,
        digest=label_digest(name, color, description),
    )


def _read(project_root: Path) -> str:
    return (project_root / STATE_REL_PATH).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# File shape (IC-8)
# ---------------------------------------------------------------------------

def test_state_has_version_and_repo_key(tmp_path):
    save_state(
        tmp_path,
        load_state(tmp_path),
        applied_names=[_label("type/bug")],
        adapter_id=ADAPTER,
        repo_key=REPO_KEY,
    )
    data = json.loads(_read(tmp_path))
    assert data["version"] == STATE_VERSION == 1
    assert list(data["adapters"]) == [ADAPTER]
    assert list(data["adapters"][ADAPTER]) == [REPO_KEY]
    assert list(data["adapters"][ADAPTER][REPO_KEY]["labels"]) == ["type/bug"]
    assert load_state(tmp_path).labels_for(ADAPTER, REPO_KEY) == {
        "type/bug": _label("type/bug").digest
    }


def test_state_stores_only_name_and_hash(tmp_path):
    save_state(
        tmp_path,
        load_state(tmp_path),
        applied_names=[_label("type/bug", "d73a4a", "Bug")],
        adapter_id=ADAPTER,
        repo_key=REPO_KEY,
    )
    text = _read(tmp_path)
    labels = load_state(tmp_path).labels_for(ADAPTER, REPO_KEY)
    assert set(labels) == {"type/bug"}
    assert labels["type/bug"].startswith("sha256:")
    assert len(labels["type/bug"]) == len("sha256:") + 64
    assert "d73a4a" not in text          # no colour in plaintext
    assert "Bug" not in text             # no description in plaintext
    assert "GITHUB_TOKEN" not in text    # no credential, ever
    assert "token" not in text.lower()


def test_save_state_is_sorted_and_line_per_label(tmp_path):
    applied = [_label("type/improvement"), _label("type/bug"),
               _label("type/feature")]
    save_state(
        tmp_path,
        load_state(tmp_path),
        applied_names=applied,
        adapter_id=ADAPTER,
        repo_key=REPO_KEY,
    )
    text = _read(tmp_path)
    label_lines = [line.strip() for line in text.splitlines()
                   if line.strip().startswith('"type/')]
    assert len(label_lines) == 3
    names = [line.split('"')[1] for line in label_lines]
    assert names == ["type/bug", "type/feature", "type/improvement"]
    # One label per line keeps merge conflicts on single rows (IC-8 rule 2).
    assert all(line.count("sha256:") == 1 for line in label_lines)
    assert json.loads(text)["version"] == STATE_VERSION


# ---------------------------------------------------------------------------
# Write rules (IC-8 rule 1) and additive read (IC-8 rule 4)
# ---------------------------------------------------------------------------

def test_partial_apply_adds_only_successful_names(tmp_path):
    applied = [_label("type/bug"), _label("type/feature"), _label("type/improvement"),
               _label("area/core"), _label("priority/P1")]
    ok = applied[:3]  # the last two failed with HTTP 500
    save_state(
        tmp_path,
        load_state(tmp_path),
        applied_names=ok,
        adapter_id=ADAPTER,
        repo_key=REPO_KEY,
    )
    labels = load_state(tmp_path).labels_for(ADAPTER, REPO_KEY)
    assert sorted(labels) == ["type/bug", "type/feature", "type/improvement"]
    assert "area/core" not in labels
    assert "priority/P1" not in labels


def test_prior_entries_survive_a_new_run(tmp_path):
    first = load_state(tmp_path).with_labels(
        ADAPTER, REPO_KEY, {"type/bug": _label("type/bug").digest}
    )
    save_state(
        tmp_path,
        first,
        applied_names=[_label("type/feature")],
        adapter_id=ADAPTER,
        repo_key=REPO_KEY,
    )
    assert sorted(load_state(tmp_path).labels_for(ADAPTER, REPO_KEY)) == [
        "type/bug", "type/feature",
    ]


def test_missing_state_file_yields_empty_state(tmp_path):
    state = load_state(tmp_path)
    assert isinstance(state, State)
    assert state.version == STATE_VERSION
    assert state.adapters == {}
    assert state.labels_for(ADAPTER, REPO_KEY) == {}
    assert not (tmp_path / STATE_REL_PATH).exists()


def test_state_roundtrip_is_idempotent(tmp_path):
    state = load_state(tmp_path)
    save_state(
        tmp_path,
        state,
        applied_names=[_label("type/bug"), _label("type/feature")],
        adapter_id=ADAPTER,
        repo_key=REPO_KEY,
    )
    first = _read(tmp_path)
    reloaded = load_state(tmp_path)
    save_state(
        tmp_path,
        reloaded,
        applied_names=[_label("type/bug"), _label("type/feature")],
        adapter_id=ADAPTER,
        repo_key=REPO_KEY,
    )
    assert _read(tmp_path) == first
