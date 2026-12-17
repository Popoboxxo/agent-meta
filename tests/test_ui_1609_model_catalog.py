"""Issue #1609 (T5): Admin-/Fleet-UI and docs trace for the model catalog.

Static HTML/markdown assertions only — no browser, no network.
Covers AC5 (admin UI state/loader/badges/refresh/audit), AC6 (coverage shown as
status) and AC9 (documentation and index).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ADMIN_UI = ROOT / "docs" / "ui" / "admin-ui.html"
FLEET_UI = ROOT / "docs" / "ui" / "fleet-ui.html"
ADMIN_REF = ROOT / "docs" / "api" / "admin-ui-reference.md"
FLEET_REF = ROOT / "docs" / "api" / "fleet-api-reference.md"
AUDIT = ROOT / "docs" / "plans" / "audit-admin-ui-model-loading.md"
INDEX = ROOT / "docs" / "INDEX.md"

SPEC_PATH = "specs/2026-12-17-model-catalog-hotload-1609-spec.md"
PLAN_PATH = "plans/2026-12-17-model-catalog-hotload-1609-plan.md"
ERROR_FORMAT = '"<code>: <message>"'
CONFIG_KEYS = (
    "model-catalog",
    "catalog-sources",
    "catalog-namespaces",
    "catalog-write-target",
    "model-catalog-hotload",
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _function_body(source: str, name: str) -> str:
    match = re.search(
        rf"(?:async )?function {name}\([^)]*\)\s*\{{(.*?)\n\}}", source, re.S
    )
    assert match, f"function {name}() not found"
    return match.group(1)


# ---------------------------------------------------------------------------
# Admin UI (IC-7 / AC5)
# ---------------------------------------------------------------------------
def test_models_view_has_catalog_state_and_loader():
    html = _read(ADMIN_UI)
    assert "catalog: null" in html
    body = _function_body(html, "loadCatalog")
    assert '"/api/model-catalog"' in body


def test_models_view_loads_catalog_in_initial_promise_all():
    html = _read(ADMIN_UI)
    match = re.search(r"Promise\.all\(\[[^\]\n]*\]\)", html)
    assert match, "initial Promise.all not found"
    entries = match.group(0)
    for loader in ("loadProviders()", "loadRegistry()", "loadModelsDev()", "loadCatalog("):
        assert loader in entries, loader


def test_catalog_refresh_button_posts_then_reloads_without_page_reload():
    html = _read(ADMIN_UI)
    assert "\u21bb alle Provider" in html
    match = re.search(r"function (\w+)\([^)]*\)\s*\{[^}]*?/api/model-catalog/refresh", html, re.S)
    assert match, "catalog refresh handler posting /api/model-catalog/refresh not found"
    body = _function_body(html, match.group(1))
    for call in ("loadCatalog(", "loadRegistry(", "loadModelsDev(", "render("):
        assert call in body, call
    assert "location.reload" not in body


def test_catalog_section_renders_source_badges_stale_error_count_and_version():
    html = _read(ADMIN_UI)
    body = _function_body(html, "renderCatalogSection")
    for needle in ("sources", "source", "stale", "error", "catalog_version"):
        assert needle in body, needle
    assert "catalogVersionShort" in body
    assert ".slice(0, 12)" in html, "catalog_version must be truncated to 12 chars"
    assert "models" in body, "model count must be visible"


def test_existing_models_dev_refresh_is_kept():
    html = _read(ADMIN_UI)
    assert '"/api/models-dev/refresh"' in html
    assert '"/api/models-dev"' in html


def test_system_audit_renders_catalog_coverage_as_status():
    html = _read(ADMIN_UI)
    body = _function_body(html, "viewSystemAudit")
    assert "buildModelCatalogCoverage" in body
    coverage = _function_body(html, "buildModelCatalogCoverage")
    assert "/api/model-catalog" in coverage
    assert "static-only" in coverage
    assert "static_only" in coverage


def test_datalists_keep_fetch_on_mount_without_new_client_cache():
    html = _read(ADMIN_UI)
    body = _function_body(html, "viewProjectProviderTierOverrides")
    assert "/api/model-suggestions" in body
    body = _function_body(html, "viewTierPresets")
    assert "/api/model-suggestions" in body


# ---------------------------------------------------------------------------
# Fleet UI (IC-6 dashboard / AC7 surface)
# ---------------------------------------------------------------------------
def test_fleet_ui_has_model_catalogs_view():
    html = _read(FLEET_UI)
    assert "Model Catalogs" in html
    assert '"/api/model-catalog"' in html
    loader = _function_body(html, "loadModelCatalogs")
    assert "apiRequest(" in loader


def test_fleet_ui_refresh_models_posts_refresh_command():
    html = _read(FLEET_UI)
    assert "Refresh models" in html
    assert '"refresh-models"' in html
    body = _function_body(html, "refreshModelsFromCatalog")
    assert '"refresh-models"' in body
    assert "commandPath(" in body or "/api/instances/" in body


# ---------------------------------------------------------------------------
# Docs (AC9)
# ---------------------------------------------------------------------------
def test_admin_reference_documents_catalog_routes_keys_and_errors():
    doc = _read(ADMIN_REF)
    assert "GET /api/model-catalog" in doc
    assert "POST /api/model-catalog/refresh" in doc
    for key in CONFIG_KEYS:
        assert key in doc, key
    assert ERROR_FORMAT in doc


def test_fleet_reference_documents_catalog_route_command_and_errors():
    doc = _read(FLEET_REF)
    assert "GET /api/model-catalog" in doc
    assert "refresh-models" in doc
    for key in CONFIG_KEYS:
        assert key in doc, key
    assert ERROR_FORMAT in doc


def test_model_loading_audit_is_marked_superseded():
    doc = _read(AUDIT)
    assert "umgesetzt" in doc
    assert "abgel\u00f6st" in doc


def test_index_lists_spec_and_plan():
    doc = _read(INDEX)
    assert SPEC_PATH in doc
    assert PLAN_PATH in doc
