"""Family content channel: declaration, containment, pin and roster (#877).

Implements IC-1/IC-2 of ``SPEC-family-layer-877``: the ``family:`` block of
``.meta-config/project.yaml`` is parsed into a :class:`FamilyDeclaration`, its
checkout path is confined to the member repository, and the pinned commit is
verified against the checkout HEAD with exactly one ``git rev-parse HEAD``
call. No network access, no clone/fetch -- a missing checkout is an error with
a submodule-init instruction, never an auto-clone. The canon roster
(``family.yaml``) is parsed into a :class:`FamilyRoster` and its identity is
validated against the declaration. :func:`resolve_family_sources` resolves the
pinned checkout into a :class:`FamilySource`, classifying direct children via
the closed class allowlist (rules/snippets/contracts) and warning about every
ignored canon file.

Absence of the ``family:`` key keeps the channel off: every function here is a
no-op (empty result, no filesystem/git access) without it (invariant 1).
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .frontmatter import split_frontmatter
from .io import SyncError, load_yaml_file
from .log import SyncLog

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
            encoding="utf-8",
            errors="replace",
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


@dataclass(frozen=True)
class FamilySource:
    """Resolved family canon source with allowlisted content classes (IC-2)."""

    family: str
    canon: str
    member: str
    root: Path
    pinned_commit: str
    rules: tuple[Path, ...]
    snippets: tuple[Path, ...]
    contracts: tuple[Path, ...]
    provenance: str


_CONTRACTS_SUFFIXES = (".json", ".yaml", ".yml")
_CLASS_DIRS = {
    "rules": (FAMILY_CANON_RULES_DIR, (".md",)),
    "snippets": (FAMILY_CANON_SNIPPETS_DIR, (".md",)),
    "contracts": (FAMILY_CANON_CONTRACTS_DIR, _CONTRACTS_SUFFIXES),
}


def _classify_canon_files(
    canon_root: Path, classes: tuple[str, ...],
) -> tuple[
    tuple[Path, ...], tuple[Path, ...], tuple[Path, ...], list[str],
]:
    """Classify direct canon children by the class allowlist (IC-2).

    Only ``rules/*.md``, ``snippets/*.md`` and ``contracts/*.json|*.yaml|*.yml``
    are classified, and only for enabled *classes*. Every other file under the
    canon root is returned as a relative path for a ``family: ignored`` warning.
    Candidate paths whose realpath escapes the checkout root fail closed.
    """
    root_real = canon_root.resolve()
    rules: list[Path] = []
    snippets: list[Path] = []
    contracts: list[Path] = []
    unknown: list[str] = []

    files = sorted(
        (path for path in canon_root.rglob("*") if path.is_file()),
        key=lambda path: path.relative_to(canon_root).as_posix(),
    )
    for path in files:
        rel = path.relative_to(canon_root)
        rel_posix = rel.as_posix()
        if rel_posix == FAMILY_ROSTER_FILE:
            continue
        if len(rel.parts) == 2 and rel.parts[0] in classes:
            dir_name, suffixes = _CLASS_DIRS[rel.parts[0]]
            if rel.parts[0] == dir_name and path.suffix in suffixes:
                resolved = path.resolve()
                if not resolved.is_relative_to(root_real):
                    raise FamilyError(
                        f"family.checkout-invalid: canon file {rel_posix!r} "
                        f"resolves outside the checkout root ({resolved})"
                    )
                target = {
                    "rules": rules,
                    "snippets": snippets,
                    "contracts": contracts,
                }[rel.parts[0]]
                target.append(path)
                continue
        unknown.append(rel_posix)
    return tuple(rules), tuple(snippets), tuple(contracts), unknown


def resolve_family_sources(
    config: dict, project_root: Path, log: SyncLog,
) -> list[FamilySource]:
    """Resolve the pinned family canon under *project_root* (IC-2).

    Returns an empty list when ``family:`` is absent -- no filesystem or git
    access happens in that case. Otherwise fail-closed: raises
    :class:`FamilyError` with all IC-1 validation messages (checkout/pin/path)
    or identity mismatch messages. Roster problems that are warnings only
    (missing ``family.yaml``, member not listed) are emitted via ``log.warning``.
    Unknown canon files outside the allowlist are ignored with a warning.
    At most one ``git rev-parse HEAD`` runs per checkout.
    """
    declaration = parse_family_declaration(config)
    if declaration is None:
        return []

    errors = validate_family_config(config, project_root)
    if errors:
        raise FamilyError("\n".join(errors))

    canon_root, path_error = _resolve_checkout_path(
        project_root, declaration.checkout,
    )
    if path_error is not None or canon_root is None:
        raise FamilyError(path_error or (
            "family.checkout-invalid: checkout path could not be resolved"
        ))

    roster = read_family_roster(canon_root)
    if roster is None:
        log.warning(
            f"family: no family.yaml in checkout {declaration.checkout!r}; "
            "roster check skipped"
        )
    else:
        identity_errors = validate_family_identity(declaration, roster)
        if identity_errors:
            raise FamilyError("\n".join(identity_errors))
        if declaration.member not in roster.members:
            log.warning(
                f"family: member '{declaration.member}' is not in roster "
                f"of '{roster.family}'"
            )

    family = roster.family if roster is not None else declaration.slug
    canon = normalize_canon_ref(declaration.canon)
    rules, snippets, contracts, unknown = _classify_canon_files(
        canon_root, declaration.classes,
    )
    for rel_posix in unknown:
        log.warning(
            f"family: ignored {rel_posix} (not an enabled allowlisted class "
            "file: rules/*.md, snippets/*.md, contracts/*.json|*.yaml|*.yml)"
        )

    provenance = f"{family}@{canon}@{declaration.pinned_commit}"
    return [
        FamilySource(
            family=family,
            canon=canon,
            member=declaration.member,
            root=canon_root,
            pinned_commit=declaration.pinned_commit,
            rules=rules,
            snippets=snippets,
            contracts=contracts,
            provenance=provenance,
        )
    ]


def apply_family_provenance(body: str, provenance: str) -> str:
    """Idempotently stamp a rendered family content body (IC-4).

    Ensures the YAML frontmatter field ``family-source: "<provenance>"`` (the
    leading ``---`` block gets it right after its opening delimiter, an
    existing ``family-source:`` line is replaced, and a minimal frontmatter
    block is prepended when none exists) and inserts the human-readable
    header line ``> Family-Source: <provenance>`` directly after the
    frontmatter, exactly once. Line endings are normalized to LF; stamping an
    already stamped body is byte-identical.
    """
    text = body.replace("\r\n", "\n").replace("\r", "\n")
    fm_block, rest = split_frontmatter(text)
    marker = f'{FAMILY_SOURCE_FIELD}: "{provenance}"'
    header = f"{FAMILY_HEADER_PREFIX}{provenance}"

    if fm_block:
        lines = fm_block.split("\n")
        inner = [
            line
            for line in lines[1:-1]
            if not line.lstrip().startswith(f"{FAMILY_SOURCE_FIELD}:")
        ]
        frontmatter = "\n".join([lines[0], marker, *inner, lines[-1]])
    else:
        frontmatter = f"---\n{marker}\n---"

    remaining = [
        line for line in rest.split("\n")
        if not line.startswith(FAMILY_HEADER_PREFIX)
    ]
    content = "\n".join(remaining).strip("\n")

    stamped = f"{frontmatter}\n\n{header}\n"
    if content:
        stamped += f"\n{content}\n"
    return stamped


def render_family_snippet_block(body: str, provenance: str) -> str:
    """Header line + blank line + body (frontmatter stripped), trailing newline.

    Mirrors the canonical block-snippet transform (``_load_block_snippet``):
    a leading YAML frontmatter block is stripped, line endings are normalized
    to LF and the result is reduced with ``strip("\\n")``.
    """
    text = body.replace("\r\n", "\n").replace("\r", "\n")
    _fm_block, rest = split_frontmatter(text)
    content = rest.strip("\n")
    header = f"{FAMILY_HEADER_PREFIX}{provenance}"
    if not content:
        return header + "\n"
    return f"{header}\n\n{content}\n"


def qualify_rule_name(family_slug: str, source: Path) -> str:
    """Namespaced output name of a family rule: ``{family_slug}-{source.name}``."""
    return f"{family_slug}-{source.name}"


def check_family_collisions(
    sources: list[FamilySource], rule_names: set[str],
) -> list[str]:
    """Return ``family.rule-collision`` ERROR messages for occupied names.

    *rule_names* holds the qualified output names of framework/project rules;
    every family rule whose :func:`qualify_rule_name` result is already taken
    yields exactly one message naming the colliding name and canon path.
    """
    messages: list[str] = []
    for source in sources:
        for path in source.rules:
            name = qualify_rule_name(source.family, path)
            if name in rule_names:
                messages.append(
                    f"family.rule-collision: {name} from {path} collides "
                    "with an existing framework/project rule"
                )
    return messages
