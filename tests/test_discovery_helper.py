"""Tests for the role discovery helper (``scripts/lib/discovery.py``).

Spec ``docs/specs/2026-12-13-domain-subfolders-820-spec.md`` IC-1/IC-5 (S1-T1),
plan ``docs/plans/2026-12-13-domain-subfolders-820-plan.md``.

Covered contract:
- depth matrix: ``max_depth=0`` flat only, ``1`` adds exactly one domain level,
  ``2`` reaches ``<domain>/<sub>/<role>.md``; ``MAX_DEPTH == 1`` (OQ-3: depth 2
  is *not* part of the contract).
- skips: ``_``-prefixed files and folders, dot files/folders, ``__pycache__``,
  non-``.md`` files, symlinks (sorted out with exactly one warning per path).
- never silent: a role file below ``max_depth`` is reported (log warning and
  ``find_depth_violations``), an unreadable directory raises ``DiscoveryError``.
- ``RoleTemplate`` payload: ``role == path.stem``, ``domain is None`` for flat,
  ``rel_source`` in ``agents/1-generic[/<domain>]/<role>.md`` form; ordering is
  ``(domain is not None, rel_source)``.
- ``role_path``, ``validate_role_id``, ``domain_of_rel``,
  ``find_duplicate_stems``, ``resolve_extends_path``.

Parity anchor (AC-1): on this repository ``iter_role_templates`` yields exactly
the 99 flat template files of the historic flat glob (the ``provider-expert``
wrapper included — ``collect_sources`` drops it, hence 98 roles there).
"""
from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from scripts.lib.discovery import (
    MAX_DEPTH,
    DiscoveryError,
    RoleTemplate,
    domain_of_rel,
    find_depth_violations,
    find_duplicate_stems,
    iter_role_templates,
    resolve_extends_path,
    role_path,
    validate_role_id,
)

_REPO_ROOT = Path(__file__).resolve().parent.parent
_GENERIC = Path("agents") / "1-generic"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write(path: Path, text: str = "---\nname: x\n---\n\n# role\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class _FakeLog:
    """Minimal SyncLog stand-in: dedupe set plus collected warnings."""

    def __init__(self) -> None:
        self.seen_collisions: set[tuple] = set()
        self.warnings: list[str] = []

    def warning(self, message: str, p0: bool = False) -> None:  # noqa: ARG002
        self.warnings.append(message)

    # SyncLog.warning is an alias of SyncLog.warn; mirrors the real API.
    warn = warning


def _fixture_tree(root: Path) -> Path:
    """Build the IC-1 fixture tree and return the ``1-generic`` directory."""
    generic = root / _GENERIC
    _write(generic / "developer.md")
    _write(generic / "_README.md")
    _write(generic / "_reference-agent.md")
    _write(generic / "notes.txt")
    _write(generic / ".hidden.md")
    _write(generic / "knowledge" / "knowledge-ingestor.md")
    _write(generic / "knowledge" / "_reserved.md")
    _write(generic / "_reserved" / "x.md")
    _write(generic / "se" / "backend" / "deep.md")
    _write(generic / ".git" / "hidden-role.md")
    _write(generic / ".ipynb_checkpoints" / "checkpoint-role.md")
    _write(generic / "__pycache__" / "cached-role.md")
    (generic / "empty-domain").mkdir(parents=True, exist_ok=True)
    return generic


def _roles(templates) -> list[str]:
    return [t.role for t in templates]


# ---------------------------------------------------------------------------
# AC-1: parity with the historic flat glob on the real repository
# ---------------------------------------------------------------------------

def test_max_depth_is_one():
    """OQ-3 / D1: the contract is exactly one domain level."""
    assert MAX_DEPTH == 1


def test_real_repo_yields_the_99_flat_templates():
    """AC-1: the helper returns every flat role file — 99 templates.

    ``iter_role_templates`` does not judge: the WRAPPER template
    (``provider-expert``, base-only) is part of its result; ``collect_sources``
    drops it in step 1, which is why the parity test there pins 98 roles.
    """
    generic_dir = _REPO_ROOT / _GENERIC
    expected = {
        f.stem for f in generic_dir.glob("*.md") if not f.name.startswith("_")
    }
    # measured 2026-12-21: 102 entries, 3 reserved (+ plugin-lifecycle-manager, #1523).
    assert len(expected) == 99

    templates = list(iter_role_templates(_REPO_ROOT))
    assert {t.role for t in templates} == expected
    assert len(templates) == 99
    assert all(t.domain is None for t in templates)
    assert all(t.role == t.path.stem for t in templates)
    assert all(
        t.rel_source.startswith("agents/1-generic/") and t.rel_source.endswith(".md")
        for t in templates
    )
    assert find_duplicate_stems(_REPO_ROOT) == {}


def test_real_repo_paths_are_the_flat_files():
    for template in iter_role_templates(_REPO_ROOT):
        assert template.path == _REPO_ROOT / _GENERIC / f"{template.role}.md"
        assert template.rel_source == f"agents/1-generic/{template.role}.md"


# ---------------------------------------------------------------------------
# AC-2: depth matrix and the nested-template payload
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("max_depth", "expected"),
    [
        (0, {"developer"}),
        (1, {"developer", "knowledge-ingestor"}),
        (2, {"developer", "knowledge-ingestor", "deep"}),
    ],
)
def test_depth_matrix(tmp_path, max_depth, expected):
    _fixture_tree(tmp_path)
    assert set(_roles(iter_role_templates(tmp_path, max_depth=max_depth))) == expected


def test_default_depth_equals_max_depth_constant(tmp_path):
    _fixture_tree(tmp_path)
    default = set(_roles(iter_role_templates(tmp_path)))
    explicit = set(_roles(iter_role_templates(tmp_path, max_depth=MAX_DEPTH)))
    assert default == explicit == {"developer", "knowledge-ingestor"}


def test_nested_template_payload(tmp_path):
    _fixture_tree(tmp_path)
    templates = {t.role: t for t in iter_role_templates(tmp_path)}
    nested = templates["knowledge-ingestor"]
    assert nested.domain == "knowledge"
    assert nested.rel_source == "agents/1-generic/knowledge/knowledge-ingestor.md"
    assert nested.path == tmp_path / _GENERIC / "knowledge" / "knowledge-ingestor.md"

    flat = templates["developer"]
    assert flat.domain is None
    assert flat.rel_source == "agents/1-generic/developer.md"


def test_depth_two_template_keeps_the_top_level_domain(tmp_path):
    _fixture_tree(tmp_path)
    templates = {t.role: t for t in iter_role_templates(tmp_path, max_depth=2)}
    assert templates["deep"].domain == "se"
    assert templates["deep"].rel_source == "agents/1-generic/se/backend/deep.md"


def test_reserved_files_appear_only_when_requested(tmp_path):
    _fixture_tree(tmp_path)
    assert not [r for r in _roles(iter_role_templates(tmp_path)) if r.startswith("_")]
    reserved = set(_roles(iter_role_templates(tmp_path, include_reserved=True)))
    assert {"_README", "_reference-agent"} <= reserved
    # Reserved folders stay out even with include_reserved: they are not roles.
    assert "x" not in reserved


def test_skip_rules_drop_dotdirs_pycache_and_non_md(tmp_path):
    _fixture_tree(tmp_path)
    roles = set(_roles(iter_role_templates(tmp_path)))
    assert roles == {"developer", "knowledge-ingestor"}
    assert "notes" not in roles
    assert "hidden-role" not in roles
    assert "checkpoint-role" not in roles
    assert "cached-role" not in roles


def test_ordering_is_flat_first_then_rel_source(tmp_path):
    generic = _fixture_tree(tmp_path)
    _write(generic / "a-flat.md")
    _write(generic / "aaa" / "z-role.md")
    _write(generic / "knowledge" / "a-role.md")

    templates = list(iter_role_templates(tmp_path))
    assert [(t.domain is not None, t.rel_source) for t in templates] == sorted(
        (t.domain is not None, t.rel_source) for t in templates
    )
    assert _roles(templates) == [
        "a-flat", "developer", "z-role", "a-role", "knowledge-ingestor",
    ]


def test_missing_generic_dir_is_empty_not_an_error(tmp_path):
    assert list(iter_role_templates(tmp_path)) == []
    assert find_duplicate_stems(tmp_path) == {}


def test_invalid_domain_folder_name_is_not_a_domain(tmp_path):
    """IC-1 name rule: a folder must be ``^[a-z][a-z0-9-]*$`` to be addressable.

    Such a folder is never a role container, matching ``role_path`` (whose id
    grammar cannot address it); the consistency scanner reports the folder
    itself, so nothing is silently swallowed.
    """
    generic = _fixture_tree(tmp_path)
    _write(generic / "Archive" / "old-role.md")
    _write(generic / "se_backend" / "other-role.md")

    assert set(_roles(iter_role_templates(tmp_path))) == {"developer", "knowledge-ingestor"}
    with pytest.raises(ValueError):
        role_path(tmp_path, "Archive/old-role")
    with pytest.raises(ValueError):
        role_path(tmp_path, "se_backend/other-role")


# ---------------------------------------------------------------------------
# AC-3: fail-closed error paths
# ---------------------------------------------------------------------------

@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory permissions")
def test_unreadable_domain_dir_raises_discovery_error(tmp_path):
    _fixture_tree(tmp_path)
    broken = tmp_path / _GENERIC / "knowledge"
    broken.chmod(0o000)
    try:
        with pytest.raises(DiscoveryError) as excinfo:
            list(iter_role_templates(tmp_path))
        assert "knowledge" in str(excinfo.value)
        assert isinstance(excinfo.value.__cause__, OSError)
    finally:
        broken.chmod(0o700)


def test_symlink_is_skipped_and_warned_exactly_once(tmp_path):
    generic = _fixture_tree(tmp_path)
    outside = tmp_path / "outside"
    _write(outside / "escaped-role.md")
    os.symlink(outside, generic / "linked")
    os.symlink(generic / "developer.md", generic / "alias.md")

    log = _FakeLog()
    first = set(_roles(iter_role_templates(tmp_path, log=log)))
    second = set(_roles(iter_role_templates(tmp_path, log=log)))

    assert first == second == {"developer", "knowledge-ingestor"}
    assert sum("linked" in msg for msg in log.warnings) == 1
    assert sum("alias.md" in msg for msg in log.warnings) == 1


def test_depth_violation_is_reported_not_silent(tmp_path):
    _fixture_tree(tmp_path)
    log = _FakeLog()

    templates = list(iter_role_templates(tmp_path, log=log))
    assert "deep" not in _roles(templates)
    assert any("se/backend" in msg for msg in log.warnings)

    assert find_depth_violations(tmp_path) == ("agents/1-generic/se/backend",)
    assert find_depth_violations(tmp_path, max_depth=2) == ()

    # Allowed depth produces neither a warning nor a violation.
    allowed = _FakeLog()
    list(iter_role_templates(tmp_path, max_depth=2, log=allowed))
    assert allowed.warnings == []


# ---------------------------------------------------------------------------
# validate_role_id matrix
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "role_id",
    ["developer", "a", "a1-b", "knowledge/knowledge-ingestor", "se/backend-reviewer"],
)
def test_validate_role_id_accepts(role_id):
    assert validate_role_id(role_id) == role_id


@pytest.mark.parametrize(
    "role_id",
    [
        "", "Knowledge/x", "a//b", "../x", "a/B", "-x", "x ", " leading",
        "/x", "x/", "a/b/c", "a\\b", "developer.md", ".hidden", "a/b c",
        "1x", "x\n", "x/Developer",
    ],
)
def test_validate_role_id_rejects(role_id):
    with pytest.raises(ValueError):
        validate_role_id(role_id)


@pytest.mark.parametrize("role_id", [None, 42, b"developer"])
def test_validate_role_id_rejects_non_string(role_id):
    with pytest.raises(ValueError):
        validate_role_id(role_id)


# ---------------------------------------------------------------------------
# role_path
# ---------------------------------------------------------------------------

def test_role_path_resolves_flat_domain_and_stem_only(tmp_path):
    generic = _fixture_tree(tmp_path)
    assert role_path(tmp_path, "developer") == generic / "developer.md"
    assert role_path(tmp_path, "knowledge/knowledge-ingestor") == (
        generic / "knowledge" / "knowledge-ingestor.md"
    )
    # A bare stem still finds a domain role (IC-6 render path).
    assert role_path(tmp_path, "knowledge-ingestor") == (
        generic / "knowledge" / "knowledge-ingestor.md"
    )


def test_role_path_unknown_is_none(tmp_path):
    _fixture_tree(tmp_path)
    assert role_path(tmp_path, "knowledge/unknown") is None
    assert role_path(tmp_path, "unknown") is None


def test_role_path_flat_wins_over_domain_duplicate(tmp_path):
    generic = _fixture_tree(tmp_path)
    _write(generic / "knowledge" / "developer.md")
    assert role_path(tmp_path, "developer") == generic / "developer.md"
    assert role_path(tmp_path, "knowledge/developer") == generic / "developer.md"


def test_role_path_rejects_invalid_ids(tmp_path):
    _fixture_tree(tmp_path)
    with pytest.raises(ValueError):
        role_path(tmp_path, "../etc/passwd")
    with pytest.raises(ValueError):
        role_path(tmp_path, "a//b")


# ---------------------------------------------------------------------------
# domain_of_rel
# ---------------------------------------------------------------------------

def test_domain_of_rel():
    assert domain_of_rel("agents/1-generic/knowledge/x.md") == "knowledge"
    assert domain_of_rel("agents/1-generic/x.md") is None
    assert domain_of_rel("agents/1-generic/se/backend/deep.md") == "se"


@pytest.mark.parametrize("rel_source", ["config/domains.yaml", "agents/1-generic/x", ""])
def test_domain_of_rel_rejects_non_template_paths(rel_source):
    with pytest.raises(ValueError):
        domain_of_rel(rel_source)


# ---------------------------------------------------------------------------
# find_duplicate_stems
# ---------------------------------------------------------------------------

def test_find_duplicate_stems_groups_without_judging(tmp_path):
    generic = _fixture_tree(tmp_path)
    _write(generic / "knowledge" / "developer.md")

    duplicates = find_duplicate_stems(tmp_path)
    assert set(duplicates) == {"developer"}
    paths = [t.rel_source for t in duplicates["developer"]]
    assert paths == [
        "agents/1-generic/developer.md",
        "agents/1-generic/knowledge/developer.md",
    ]
    # iter_role_templates delivers duplicates completely (no dedupe).
    assert sum(t.role == "developer" for t in iter_role_templates(tmp_path)) == 2


# ---------------------------------------------------------------------------
# resolve_extends_path (IC-5)
# ---------------------------------------------------------------------------

def test_resolve_extends_path_joins_agents_dir(tmp_path):
    _fixture_tree(tmp_path)
    resolved = resolve_extends_path(tmp_path, "1-generic/knowledge/knowledge-ingestor.md")
    assert resolved == (
        tmp_path / "agents" / "1-generic" / "knowledge" / "knowledge-ingestor.md"
    )
    assert resolved.is_file()


def test_resolve_extends_path_normalizes_without_leaving_agents(tmp_path):
    assert resolve_extends_path(tmp_path, "./1-generic/developer.md") == (
        tmp_path / "agents" / "1-generic" / "developer.md"
    )


@pytest.mark.parametrize(
    "value",
    [
        "../etc/passwd",
        "1-generic/../../etc/passwd",
        "/etc/passwd",
        "",
        "1-generic/../2-platform/x.md",
    ],
)
def test_resolve_extends_path_rejects_traversal(tmp_path, value):
    with pytest.raises(ValueError):
        resolve_extends_path(tmp_path, value)


# ---------------------------------------------------------------------------
# RoleTemplate shape
# ---------------------------------------------------------------------------

def test_role_template_is_frozen_and_slotted_shape(tmp_path):
    _fixture_tree(tmp_path)
    template = next(iter_role_templates(tmp_path))
    assert isinstance(template, RoleTemplate)
    with pytest.raises(Exception):
        template.role = "changed"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# #1594: symlink handling is lstat-based (no TOCTOU) and named accurately
# ---------------------------------------------------------------------------


def test_symlink_warning_names_both_template_and_folder(tmp_path):
    """A file alias is a skipped *template*, not a "role folder" (old message)."""
    generic = _fixture_tree(tmp_path)
    os.symlink(generic / "developer.md", generic / "alias.md")

    log = _FakeLog()
    list(iter_role_templates(tmp_path, log=log))

    (message,) = [m for m in log.warnings if "alias.md" in m]
    assert "a role template or role folder" in message
    assert "may not resolve outside" not in message


def test_entry_type_is_decided_by_lstat_alone(tmp_path, monkeypatch):
    """The follow-up predicates are gone: classification uses one ``lstat``.

    ``is_symlink()`` + ``is_dir()``/``is_file()`` left a TOCTOU window in which
    a swapped entry was traversed; no following predicate may be consulted.
    """
    _fixture_tree(tmp_path)

    def _forbidden(self):  # pragma: no cover - only reached on regression
        raise AssertionError(f"discovery followed an entry: {self}")

    for name in ("is_symlink", "is_dir", "is_file"):
        monkeypatch.setattr(Path, name, _forbidden)

    roles = _roles(iter_role_templates(tmp_path))
    assert "developer" in roles
    assert "knowledge-ingestor" in roles


def test_uninspectable_entry_is_skipped_not_chased(tmp_path, monkeypatch):
    """Fail closed: an entry whose type is unknown is skipped and reported."""
    from scripts.lib import discovery

    _fixture_tree(tmp_path)
    original = discovery._entry_mode

    def _flaky(entry: Path) -> int | None:
        return None if entry.name == "developer.md" else original(entry)

    monkeypatch.setattr(discovery, "_entry_mode", _flaky)

    log = _FakeLog()
    roles = _roles(iter_role_templates(tmp_path, log=log))

    assert "developer" not in roles
    assert "knowledge-ingestor" in roles
    assert any("cannot be inspected" in m for m in log.warnings)


def test_directory_swapped_for_a_symlink_before_traversal_is_skipped(
    tmp_path, monkeypatch
):
    """Use-time re-check: a folder that turns into a link is never traversed."""
    from scripts.lib import discovery

    _fixture_tree(tmp_path)
    original = discovery._entry_mode
    calls: dict[str, int] = {}

    def _swap(entry: Path) -> int | None:
        real = original(entry)
        if real is None or not stat.S_ISDIR(real) or entry.name != "knowledge":
            return real
        # First answer: a real directory (classification). Second answer: the
        # entry the traversal is about to enter is a link now.
        calls[str(entry)] = calls.get(str(entry), 0) + 1
        return real if calls[str(entry)] == 1 else stat.S_IFLNK

    monkeypatch.setattr(discovery, "_entry_mode", _swap)

    log = _FakeLog()
    roles = _roles(iter_role_templates(tmp_path, log=log))

    assert "knowledge-ingestor" not in roles
    assert any("no longer a real directory" in m for m in log.warnings)
