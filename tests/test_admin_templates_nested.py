"""Contract tests for domain-qualified template ids in the admin server.

Issue #820 (spec IC-7), defect #1572: ``TemplateService.template_path`` rejected
every name containing ``/`` (``scripts/admin-server.py:2631-2635``) and
``list_agent_templates`` listed only top-level ``*.md`` files
(``:2684``) — so a domain role such as
``agents/1-generic/knowledge/knowledge-ingestor.md`` could neither be listed
nor opened or saved in the Templates tab.

These tests pin the contract of plan task S5-T1 and are intentionally *red*
against the pre-S5-T2 code, except for the traversal/regression cases that must
stay green:

* listing — entries stay plain id strings (``developer``,
  ``knowledge/knowledge-ingestor``); the domain of each id is reported in the
  sibling ``domains`` mapping (``id -> domain | None``). Keeping ``templates``
  a list of strings is what makes existing clients keep working
  (``docs/ui/admin-ui.html`` renders ``templates.forEach(role => ...)`` and
  interpolates the id straight into ``/api/agent-template/<id>``); a list of
  objects would be an API form change that IC-7/plan S5-T3 exclude.
* reading/writing — a domain id resolves to exactly
  ``<root>/agents/1-generic/<domain>/<role>.md`` and the write lands there.
* rejection — the traversal/injection grammar of ``validate_role_id`` (IC-1) is
  preserved: ``SecurityError`` plus a 4xx status and no file outside
  ``agents/1-generic``. Adressability must not cost the protection.
* error semantics — an undeclared domain is HTTP 400 (never 500), a role that
  is missing inside a *declared* domain is HTTP 404.

HTTP status note: IC-7 requires the *unchanged* error mapping, so
``SecurityError`` keeps mapping to 403 while ``ValueError`` maps to 400 in
``do_GET``/``do_PUT``. The grammar rejections therefore assert
``SecurityError`` and accept 400/403 (both are refusals, neither writes); the
discovery errors assert the exact status the plan names.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
_ADMIN_SERVER_PATH = REPO_ROOT / "scripts" / "admin-server.py"

# `lib.*` is imported lazily by admin-server from ``<root>/scripts``; the
# throw-away fixture root has none, so the real scripts directory must be on
# ``sys.path`` up front (same seam as tests/test_admin_server.py).
_SCRIPTS_DIR = str(REPO_ROOT / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)


def _load_admin_server():
    """Load ``admin-server.py`` as a module (hyphen in the file name)."""
    spec = importlib.util.spec_from_file_location(
        "admin_server_templates_nested", _ADMIN_SERVER_PATH
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_templates_nested"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()


# --------------------------------------------------------------------------- #
# Fixture tree                                                                #
# --------------------------------------------------------------------------- #

FLAT_ID = "developer"
DOMAIN_ID = "knowledge/knowledge-ingestor"
SECOND_DOMAIN_ID = "se/deployer"
DECLARED_DOMAINS = ("knowledge", "se")
UNDECLARED_DOMAIN = "ghost"

FLAT_TEMPLATE = "---\nname: developer\n---\nflat developer body\n"
DOMAIN_TEMPLATE = (
    "---\nname: knowledge-ingestor\n---\ndomain knowledge-ingestor body\n"
)
SECOND_DOMAIN_TEMPLATE = "---\nname: deployer\n---\nse deployer body\n"
SENTINEL = "---\nname: secret\n---\nnever touched by a template write\n"


def _plant_tree(root: Path) -> None:
    """Build the fixture layout: two domains, one flat role, sentinels."""
    generic = root / "agents" / "1-generic"
    (generic / "knowledge").mkdir(parents=True)
    (generic / "se").mkdir(parents=True)
    (root / "config").mkdir(parents=True)
    (root / "docs").mkdir(parents=True)

    (generic / f"{FLAT_ID}.md").write_text(FLAT_TEMPLATE, encoding="utf-8")
    (generic / "knowledge" / "knowledge-ingestor.md").write_text(
        DOMAIN_TEMPLATE, encoding="utf-8"
    )
    (generic / "se" / "deployer.md").write_text(SECOND_DOMAIN_TEMPLATE, encoding="utf-8")
    # Reserved resources: never roles, never listed (IC-1 `include_reserved`).
    (generic / "_README.md").write_text("---\nname: readme\n---\nreserved\n", encoding="utf-8")
    (generic / "knowledge" / "_notes.md").write_text(
        "---\nname: notes\n---\nreserved\n", encoding="utf-8"
    )
    (root / "config" / "domains.yaml").write_text(
        "# domain allowlist (IC-9)\ndomains:\n"
        + "".join(f"  - {domain}\n" for domain in DECLARED_DOMAINS),
        encoding="utf-8",
    )
    # A file outside ``agents/1-generic`` a traversal must never reach.
    (root / "docs" / "secret.md").write_text(SENTINEL, encoding="utf-8")


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    _plant_tree(tmp_path)
    return tmp_path


@pytest.fixture()
def handler(root: Path):
    """Bare handler bound to the fixture root, as the unit tests do it."""
    cls = admin_server.AdminRequestHandler
    cls.root = root
    cls.config_manager = admin_server.ConfigManager(root, mode="super_admin")
    instance = cls.__new__(cls)
    instance._check_token = lambda *args, **kwargs: None
    instance._check_origin = lambda *args, **kwargs: None
    try:
        yield instance
    finally:
        for attr in ("root", "config_manager"):
            try:
                delattr(cls, attr)
            except AttributeError:  # pragma: no cover - defensive
                pass


# --------------------------------------------------------------------------- #
# Request drivers                                                             #
# --------------------------------------------------------------------------- #


def _get(handler: Any, role_id: str) -> dict:
    """Drive ``GET /api/agent-template/<role_id>`` and capture the response."""
    captured: dict = {"status": None, "body": b"", "payload": None}
    handler.path = f"/api/agent-template/{role_id}"

    def _capture_bytes(body, content_type, status=200):
        captured.update(status=status, body=body)

    def _capture_json(payload, status=200, extra_headers=None):
        captured.update(status=status, payload=payload)

    handler._send_bytes = _capture_bytes
    handler._send_json = _capture_json
    handler.do_GET()
    return captured


def _put(handler: Any, role_id: str, content: str) -> dict:
    """Drive ``PUT /api/agent-template/<role_id>`` and capture the response."""
    captured: dict = {"status": None, "payload": None}
    handler.path = f"/api/agent-template/{role_id}"
    handler._read_body = lambda: {"content": content}

    def _capture_json(payload, status=200, extra_headers=None):
        captured.update(status=status, payload=payload)

    handler._send_json = _capture_json
    handler.do_PUT()
    return captured


def _files_outside_generic(root: Path) -> set[str]:
    """Relative paths of every file that is not below ``agents/1-generic``."""
    generic = root / "agents" / "1-generic"
    return {
        str(path.relative_to(root))
        for path in root.rglob("*")
        if path.is_file() and generic not in path.parents
    }


# --------------------------------------------------------------------------- #
# Listing                                                                     #
# --------------------------------------------------------------------------- #


def test_list_reports_flat_and_domain_ids(handler) -> None:
    payload = handler._template_service().list_agent_templates()

    assert payload["available"] is True
    # Deterministic order: flat roles keep their bare id, domain roles are
    # qualified as ``domain/role`` and sorted lexicographically.
    assert payload["templates"] == [FLAT_ID, DOMAIN_ID, SECOND_DOMAIN_ID]


def test_list_reports_domain_per_id(handler) -> None:
    payload = handler._template_service().list_agent_templates()

    assert payload["domains"] == {
        FLAT_ID: None,
        DOMAIN_ID: "knowledge",
        SECOND_DOMAIN_ID: "se",
    }


def test_list_excludes_reserved_files(handler) -> None:
    payload = handler._template_service().list_agent_templates()

    assert not [name for name in payload["templates"] if Path(name).name.startswith("_")]
    assert "knowledge-ingestor" not in payload["templates"]
    assert "deployer" not in payload["templates"]


def test_hierarchy_keeps_flat_names_and_group(root: Path, handler) -> None:
    """Domains are ids, not a hierarchy replacement (IC-7: ``group`` stays)."""
    (root / "config" / "role-defaults.yaml").write_text(
        "roles:\n"
        "  developer:\n"
        "    group: se\n"
        "    description: flat role\n"
        "  knowledge-ingestor:\n"
        "    group: knowledge\n"
        "    description: domain role\n",
        encoding="utf-8",
    )

    payload = handler._template_service().build_agent_hierarchy()

    entries = {entry["name"]: entry for entry in payload["roles"]}
    # The role identity stays the stem — no ``domain/`` prefix leaks into it.
    assert set(entries) == {"developer", "knowledge-ingestor"}
    assert entries["developer"]["group"] == "se"
    assert entries["knowledge-ingestor"]["group"] == "knowledge"


# --------------------------------------------------------------------------- #
# Resolution and read path                                                    #
# --------------------------------------------------------------------------- #


def test_domain_id_resolves_to_nested_file(root: Path, handler) -> None:
    resolved = handler._template_service().template_path(DOMAIN_ID)

    assert resolved == root / "agents" / "1-generic" / "knowledge" / "knowledge-ingestor.md"
    assert (root / "agents" / "1-generic") in resolved.parents


def test_flat_id_stays_flat(root: Path, handler) -> None:
    resolved = handler._template_service().template_path(FLAT_ID)

    assert resolved == root / "agents" / "1-generic" / "developer.md"


def test_get_serves_domain_template(handler) -> None:
    response = _get(handler, DOMAIN_ID)

    assert response["status"] == 200
    assert response["body"].decode("utf-8") == DOMAIN_TEMPLATE


def test_get_serves_flat_template(handler) -> None:
    response = _get(handler, FLAT_ID)

    assert response["status"] == 200
    assert response["body"].decode("utf-8") == FLAT_TEMPLATE


# --------------------------------------------------------------------------- #
# Write path                                                                  #
# --------------------------------------------------------------------------- #

NEW_DOMAIN_BODY = "---\nname: knowledge-ingestor\n---\nrewritten via admin api\n"
NEW_FLAT_BODY = "---\nname: developer\n---\nrewritten flat body\n"


def test_put_writes_domain_template(root: Path, handler) -> None:
    generic = root / "agents" / "1-generic"
    nested = generic / "knowledge" / "knowledge-ingestor.md"

    response = _put(handler, DOMAIN_ID, NEW_DOMAIN_BODY)

    assert response["status"] == 200
    assert response["payload"]["status"] == "saved"
    assert response["payload"]["role"] == DOMAIN_ID
    assert nested.read_text(encoding="utf-8") == NEW_DOMAIN_BODY
    # The flat sibling of the same stem must not exist / not be created and the
    # flat role must stay untouched.
    assert not (generic / "knowledge-ingestor.md").exists()
    assert (generic / f"{FLAT_ID}.md").read_text(encoding="utf-8") == FLAT_TEMPLATE
    # The write goes through the existing backup path, next to the nested file.
    assert list(nested.parent.glob("knowledge-ingestor.md.bak.*"))


def test_put_flat_template_unchanged(root: Path, handler) -> None:
    flat = root / "agents" / "1-generic" / "developer.md"

    response = _put(handler, FLAT_ID, NEW_FLAT_BODY)

    assert response["status"] == 200
    assert flat.read_text(encoding="utf-8") == NEW_FLAT_BODY


# --------------------------------------------------------------------------- #
# Error semantics                                                             #
# --------------------------------------------------------------------------- #


def test_put_unknown_domain_is_400_not_500(root: Path, handler) -> None:
    undefined_id = f"{UNDECLARED_DOMAIN}/unknown-role"
    before = _files_outside_generic(root)

    response = _put(handler, undefined_id, NEW_DOMAIN_BODY)

    assert response["status"] == 400
    detail = str(response["payload"])
    assert UNDECLARED_DOMAIN in detail
    # No file was created, neither in the undeclared folder nor elsewhere.
    assert not (root / "agents" / "1-generic" / UNDECLARED_DOMAIN).exists()
    assert _files_outside_generic(root) == before


def test_put_missing_role_in_declared_domain_is_404(root: Path, handler) -> None:
    missing_id = "knowledge/does-not-exist"

    response = _put(handler, missing_id, NEW_DOMAIN_BODY)

    assert response["status"] == 404
    assert not (root / "agents" / "1-generic" / "knowledge" / "does-not-exist.md").exists()
    assert (root / "agents" / "1-generic" / "knowledge" / "knowledge-ingestor.md").read_text(
        encoding="utf-8"
    ) == DOMAIN_TEMPLATE


# --------------------------------------------------------------------------- #
# Traversal / injection rejection (protection must survive adressability)     #
# --------------------------------------------------------------------------- #

MALFORMED_IDS = (
    "",
    "..",
    "../etc/passwd",
    "../../etc/passwd",
    "../developer",
    "developer/../..",
    "knowledge/../../etc/passwd",
    "knowledge/../developer",
    "se/backend/role",  # depth 2 is not part of the contract (D1)
    "/etc/passwd",
    "knowledge/",
    "a//b",
    "knowledge//knowledge-ingestor",
    "Knowledge/role",
    "knowledge/KNOWLEDGE-INGESTOR",
    "knowledge\\knowledge-ingestor",
    "knowledge\\..\\developer",
    "knowledge-ingestor.md",
    "knowledge/knowledge-ingestor.md",
    ".git/config",
    "knowledge/.hidden",
    "knowledge/knowledge ingestor",
    "knowledge/knowledge-ingestor ",
    "knowledge/knowledge-ingestor\x00",
    "%2e%2e/etc/passwd",
    "..%2fetc%2fpasswd",
    "knowledge/%2e%2e/developer",
    "knowledge-ingestor/",
)


# ``_dispatch_get``/``_dispatch_put`` build the handler argument from
# ``urlparse(self.path).path.rstrip("/")``, so an id that differs only by a
# trailing slash never reaches the service through HTTP. Those cases are pinned
# at the service boundary above but cannot be driven over the route.
_HTTP_UNADDRESSABLE_IDS = frozenset({"", "knowledge/", "knowledge-ingestor/"})
HTTP_MALFORMED_IDS = tuple(bad for bad in MALFORMED_IDS if bad not in _HTTP_UNADDRESSABLE_IDS)


@pytest.mark.parametrize("bad_id", MALFORMED_IDS)
def test_template_path_rejects_malformed_ids(handler, bad_id: str) -> None:
    with pytest.raises(admin_server.SecurityError):
        handler._template_service().template_path(bad_id)


@pytest.mark.parametrize("verb", ["GET", "PUT"])
@pytest.mark.parametrize("bad_id", HTTP_MALFORMED_IDS)
def test_http_rejects_malformed_ids_without_writing(
    root: Path, handler, bad_id: str, verb: str
) -> None:
    before = _files_outside_generic(root)
    generic_before = {
        str(path.relative_to(root))
        for path in (root / "agents" / "1-generic").rglob("*")
        if path.is_file()
    }

    response = _get(handler, bad_id) if verb == "GET" else _put(handler, bad_id, "pwned")

    # Refused as a client error — never a 500 and never a silent success.
    assert response["status"] in (400, 403), (bad_id, response["status"])
    assert _files_outside_generic(root) == before
    assert {
        str(path.relative_to(root))
        for path in (root / "agents" / "1-generic").rglob("*")
        if path.is_file()
    } == generic_before
    assert (root / "docs" / "secret.md").read_text(encoding="utf-8") == SENTINEL


def test_write_target_outside_generic_stays_impossible(root: Path, handler) -> None:
    """``write_template`` can only ever produce paths below ``agents/1-generic``."""
    service = handler._template_service()
    generic = root / "agents" / "1-generic"

    for role_id in (FLAT_ID, DOMAIN_ID, SECOND_DOMAIN_ID):
        resolved = service.template_path(role_id)
        assert generic in resolved.parents
        assert root / "docs" not in resolved.parents
