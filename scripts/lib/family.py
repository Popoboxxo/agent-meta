"""Family content channel: declaration, containment, pin and roster (#877).

Implements IC-1/IC-2 of ``SPEC-family-layer-877``: the ``family:`` block of
``.meta-config/project.yaml`` is parsed into a :class:`FamilyDeclaration`, its
checkout path is confined to the member repository, and the pinned commit is
verified against the checkout HEAD with exactly one ``git rev-parse HEAD``
call. No network access, no clone/fetch -- a missing checkout is an error with
a submodule-init instruction, never an auto-clone. The canon roster
(``family.yaml``) is parsed into a :class:`FamilyRoster` and its identity is
validated against the declaration.

Absence of the ``family:`` key keeps the channel off: every function here is a
no-op (empty result, no filesystem/git access) without it (invariant 1).
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .io import SyncError, load_yaml_file

FAMILY_CLASSES = ("rules", "snippets", "contracts")
FAMILY_CANON_RULES_DIR = "rules"
FAMILY_CANON_SNIPPETS_DIR = "snippets"
FAMILY_CANON_CONTRACTS_DIR = "contracts"
FAMILY_ROSTER_FILE = "family.yaml"
FAMILY_SIDECAR_DIR = ".meta-config/family"
FAMILY_SOURCE_FIELD = "family-source"
FAMILY_HEADER_PREFIX = "> Family-Source: "
DEFAULT_CHECKOUT_TEMPLATE = "external/{slug}-canon"

_SLUG_RE = re.compile(r"[a-z][a-z0-9-]*")
_COMMIT_RE = re.compile(r"[0-9a-f]{40}")
_GIT_REV_PARSE_TIMEOUT = 5


class FamilyError(ValueError):
    """Fail-closed family resolution error (missing checkout, pin mismatch, path escape)."""


@dataclass(frozen=True)
class FamilyDeclaration:
    """Parsed ``family:`` block with structural defaults applied."""

    slug: str
    canon: str
    member: str
    checkout: str
    pinned_commit: str
    classes: tuple[str, ...]


def parse_family_declaration(config: dict) -> FamilyDeclaration | None:
    """Return the ``family:`` declaration of *config*; ``None`` when absent.

    Structural defaults (IC-1): ``checkout = external/<slug>-canon``,
    ``member = config.project.name`` and all three content classes.
    """
    if not isinstance(config, dict) or "family" not in config:
        return None
    family = config.get("family")
    if not isinstance(family, dict):
        family = {}

    project = config.get("project")
    project_name = project.get("name") if isinstance(project, dict) else None

    slug = family.get("slug") if isinstance(family.get("slug"), str) else ""
    canon = family.get("canon") if isinstance(family.get("canon"), str) else ""
    member = family.get("member") if isinstance(family.get("member"), str) else ""
    if not member:
        member = project_name if isinstance(project_name, str) else ""
    checkout = family.get("checkout") if isinstance(family.get("checkout"), str) else ""
    if not checkout:
        checkout = DEFAULT_CHECKOUT_TEMPLATE.format(slug=slug)
    pinned_commit = (
        family.get("pinned_commit")
        if isinstance(family.get("pinned_commit"), str)
        else ""
    )

    raw_classes = family.get("classes")
    if raw_classes is None:
        classes: tuple[str, ...] = FAMILY_CLASSES
    elif isinstance(raw_classes, list):
        classes = tuple(c for c in raw_classes if isinstance(c, str))
    else:
        classes = ()

    return FamilyDeclaration(
        slug=slug,
        canon=canon,
        member=member,
        checkout=checkout,
        pinned_commit=pinned_commit,
        classes=classes,
    )


def normalize_canon_ref(canon: str) -> str:
    """Normalize a canon reference: strip whitespace, trailing ``/`` and ``.git``."""
    normalized = canon.strip()
    while True:
        stripped = normalized.rstrip("/")
        if stripped.endswith(".git"):
            stripped = stripped[: -len(".git")]
        if stripped == normalized:
            return normalized
        normalized = stripped


def _resolve_checkout_path(
    project_root: Path, checkout: str,
) -> tuple[Path | None, str | None]:
    """Resolve *checkout* under *project_root*; return ``(path, error)``.

    Containment is a convention against accidental misuse, not a security
    boundary (N11): absolute paths, ``..`` parts and symlink escapes are
    rejected fail-closed.
    """
    if not checkout.strip():
        return None, (
            "family.checkout-invalid: checkout must be a non-empty relative "
            "path inside the project repository"
        )
    path = Path(checkout)
    if path.is_absolute() or ".." in path.parts:
        return None, (
            "family.checkout-invalid: checkout must be a relative path "
            f"without '..' (got {checkout!r})"
        )
    root = project_root.resolve()
    resolved = (project_root / path).resolve()
    if not resolved.is_relative_to(root):
        return None, (
            f"family.checkout-invalid: checkout {checkout!r} resolves outside "
            f"the project root ({resolved})"
        )
    return resolved, None


def checkout_commit(checkout_root: Path) -> str | None:
    """Full HEAD SHA of *checkout_root* via one ``git rev-parse HEAD``.

    Runs with ``cwd=checkout_root`` and a 5 s timeout; returns ``None`` when
    the directory is not a git checkout or git is unavailable.
    """
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=checkout_root,
            capture_output=True,
            text=True,
            timeout=_GIT_REV_PARSE_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    sha = completed.stdout.strip()
    return sha if _COMMIT_RE.fullmatch(sha) else None


def validate_family_config(config: dict, project_root: Path) -> list[str]:
    """Return hard-error messages for the ``family:`` block (IC-1 table).

    Checks shape/pattern (``family.invalid-config``), pin format
    (``family.pin-not-a-commit``), checkout containment
    (``family.checkout-invalid``), checkout existence
    (``family.checkout-missing``) and pin==HEAD (``family.pin-mismatch``).
    Empty list when ``family:`` is absent or valid. Never raises for user
    input; roster mismatches are warnings handled by the resolver.
    """
    if not isinstance(config, dict) or "family" not in config:
        return []
    family = config.get("family")
    if not isinstance(family, dict):
        return ["family.invalid-config: 'family' must be a mapping"]
    errors: list[str] = []

    slug = family.get("slug")
    if not isinstance(slug, str) or not _SLUG_RE.fullmatch(slug):
        errors.append(
            "family.invalid-config: slug must match ^[a-z][a-z0-9-]*$ "
            f"(got {slug!r})"
        )

    canon = family.get("canon")
    if not isinstance(canon, str) or not canon.strip():
        errors.append("family.invalid-config: canon must be a non-empty string")

    member = family.get("member")
    if member is not None and not isinstance(member, str):
        errors.append("family.invalid-config: member must be a string")

    classes = family.get("classes")
    if classes is not None and (
        not isinstance(classes, list)
        or not all(isinstance(c, str) and c in FAMILY_CLASSES for c in classes)
    ):
        errors.append(
            "family.invalid-config: classes must be a list of "
            f"{'|'.join(FAMILY_CLASSES)}"
        )

    pin = family.get("pinned_commit")
    pin_ok = isinstance(pin, str) and _COMMIT_RE.fullmatch(pin) is not None
    if not pin_ok:
        errors.append(
            "family.pin-not-a-commit: pinned_commit must be a full 40-hex "
            f"commit SHA (got {pin!r})"
        )

    checkout = family.get("checkout")
    if checkout is None:
        checkout = DEFAULT_CHECKOUT_TEMPLATE.format(
            slug=slug if isinstance(slug, str) else "",
        )
    if not isinstance(checkout, str):
        errors.append(
            "family.checkout-invalid: checkout must be a relative path "
            "inside the project repository"
        )
    else:
        resolved, error = _resolve_checkout_path(project_root, checkout)
        if error is not None:
            errors.append(error)
        elif not resolved.is_dir():
            errors.append(
                f"family.checkout-missing: checkout directory {checkout!r} "
                "does not exist; run "
                f"'git submodule update --init {checkout}'"
            )
        elif pin_ok:
            actual = checkout_commit(resolved)
            if actual != pin:
                errors.append(
                    "family.pin-mismatch: "
                    f"actual={actual or 'not-a-git-checkout'} expected={pin}; "
                    f"run 'git -C {checkout} checkout {pin}'"
                )
    return errors


@dataclass(frozen=True)
class FamilyRoster:
    """Parsed ``<canon>/family.yaml`` roster (IC-2)."""

    family: str
    canon: str | None
    members: tuple[str, ...]


def read_family_roster(canon_root: Path) -> FamilyRoster | None:
    """Parse ``<canon_root>/family.yaml``; ``None`` when the file is absent.

    Raises :class:`FamilyError` (``family.roster-invalid``) when the file is
    present but unreadable/malformed, when ``family`` is not a non-empty
    string, when ``canon`` is present but not a string, or when ``members``
    is not a list of strings. ``canon`` is optional; ``members`` defaults to
    an empty tuple.
    """
    path = canon_root / FAMILY_ROSTER_FILE
    if not path.exists():
        return None
    try:
        data = load_yaml_file(path, on_error="raise")
    except SyncError as exc:
        raise FamilyError(
            f"family.roster-invalid: cannot read {path}: {exc}"
        ) from exc
    if not isinstance(data, dict):
        raise FamilyError(f"family.roster-invalid: {path} must be a mapping")

    family = data.get("family")
    if not isinstance(family, str) or not family:
        raise FamilyError(
            f"family.roster-invalid: {path}: 'family' must be a non-empty string"
        )
    canon = data.get("canon")
    if canon is not None and not isinstance(canon, str):
        raise FamilyError(
            f"family.roster-invalid: {path}: 'canon' must be a string"
        )
    members = data.get("members", [])
    if not isinstance(members, list) or not all(
        isinstance(member, str) for member in members
    ):
        raise FamilyError(
            f"family.roster-invalid: {path}: 'members' must be a list of strings"
        )
    return FamilyRoster(family=family, canon=canon, members=tuple(members))


def validate_family_identity(
    declaration: FamilyDeclaration, roster: FamilyRoster,
) -> list[str]:
    """Return ``family.identity-mismatch`` ERROR messages (O6, AC-8).

    The roster slug must equal the declared slug; when the roster declares a
    canon reference it must equal the declaration's canon after
    :func:`normalize_canon_ref` (``repo`` and ``repo.git`` are the same).
    """
    errors: list[str] = []
    if roster.family != declaration.slug:
        errors.append(
            "family.identity-mismatch: roster family "
            f"{roster.family!r} does not match declared slug "
            f"{declaration.slug!r}"
        )
    if roster.canon is not None and (
        normalize_canon_ref(roster.canon) != normalize_canon_ref(declaration.canon)
    ):
        errors.append(
            "family.identity-mismatch: roster canon "
            f"{roster.canon!r} does not match declared canon "
            f"{declaration.canon!r}"
        )
    return errors
