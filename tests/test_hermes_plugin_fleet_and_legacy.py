"""Legacy skill-pack ActiveSet binding and the Hermes fleet boundary (W0b-T7).

Two contracts:

* ``scripts/hermes_export.py`` keeps its CLI/layout/``manifest.yaml`` format and
  binds its role selection to the project ``ActiveSet`` when project context is
  given (IC-12/AC-9). Without project context it keeps the historical role set
  -- the documented deviation, also pinned in ``docs/howto/hermes-skill-pack.md``.
* Fleet: Hermes appears only as a ``providers`` string when it is active in the
  enrolled checkout; ``put-config`` cannot touch ``plugins``/``hermes``/
  ``hermes-plugin``; ``get-config`` stays redacted; the plugin ships no network
  client (ADR 0018/AC-17).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import hermes_export  # noqa: E402
from lib import fleet_client  # noqa: E402
from lib.redaction import REDACTED, redact_config  # noqa: E402

_SKILL_PACK_DOC = _ROOT / "docs" / "howto" / "hermes-skill-pack.md"


def _export(tmp_path: Path, **kwargs) -> Path:
    output = tmp_path / "pack"
    hermes_export.export_skill_pack(_ROOT, output, **kwargs)
    return output


def _manifest(output: Path) -> dict:
    return yaml.safe_load((output / "manifest.yaml").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Legacy format (must stay unchanged)
# ---------------------------------------------------------------------------


def test_legacy_layout_and_manifest_format(tmp_path: Path):
    output = _export(tmp_path, roles=["developer"])
    manifest = _manifest(output)
    assert manifest["format"] == "hermes-skillpack"
    assert manifest["format-version"] == "0.1.0"
    assert list(manifest["roles"]) == ["developer"]
    assert (output / "roles" / "agent-meta-developer" / "SKILL.md").is_file()
    assert (output / "roles" / "agent-meta-developer" / "references" / "persona.md").is_file()
    # No model IDs in the legacy manifest.
    assert "claude-" not in (output / "manifest.yaml").read_text(encoding="utf-8")


def test_legacy_export_is_deterministic(tmp_path: Path):
    first = _export(tmp_path / "a", roles=["developer", "explorer"])
    second = _export(tmp_path / "b", roles=["developer", "explorer"])
    assert (first / "manifest.yaml").read_bytes() == (second / "manifest.yaml").read_bytes()


# ---------------------------------------------------------------------------
# ActiveSet binding (IC-12)
# ---------------------------------------------------------------------------


def test_without_project_context_the_historical_role_set_is_kept(tmp_path: Path):
    output = _export(tmp_path, roles=["developer", "explorer"])
    assert sorted(_manifest(output)["roles"]) == ["developer", "explorer"]


def test_active_roles_filter_the_export(tmp_path: Path):
    output = _export(
        tmp_path, roles=["developer", "explorer"], active_roles={"developer"},
    )
    manifest = _manifest(output)
    assert list(manifest["roles"]) == ["developer"]
    assert not (output / "roles" / "agent-meta-explorer").exists()


def test_cli_config_flag_binds_the_active_set(tmp_path: Path):
    project = tmp_path / "project"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        "agent-meta-version: 2.0.0-beta.17\n"
        "ai-providers:\n  - Claude\n"
        "roles:\n  - developer\n"
        "variables:\n  PROJECT_NAME: legacy\n  PROJECT_PREFIX: lg\n",
        encoding="utf-8",
    )
    output = tmp_path / "pack"

    rc = hermes_export.main(
        ["--output", str(output), "--config", str(project / ".meta-config" / "project.yaml")]
    )

    assert rc == 0
    manifest = _manifest(output)
    assert list(manifest["roles"]) == ["developer"]
    assert "explorer" not in manifest["roles"]


def test_docs_document_the_active_set_deviation():
    text = _SKILL_PACK_DOC.read_text(encoding="utf-8")
    assert "ActiveSet" in text
    assert "inactive in the project active set" in text
    assert "Ohne Projektkontext" in text
    assert "hermes-plugin.md" in text


# ---------------------------------------------------------------------------
# Fleet boundary (IC-8)
# ---------------------------------------------------------------------------


def _fleet_client(tmp_path: Path, providers: list[str]) -> fleet_client.FleetClient:
    config = {
        "project": {"name": "fleet-hermes", "prefix": "fh"},
        "ai-providers": providers,
        "fleet": {"enabled": False},
    }
    path = tmp_path / ".meta-config" / "project.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    settings = fleet_client.FleetSettings(
        url="http://127.0.0.1:9",
        host="127.0.0.1",
        port=9,
        use_tls=False,
        token_file=None,
        fingerprints=(),
        allow_remote_write=False,
        heartbeat_interval=30,
    )
    return fleet_client.FleetClient(tmp_path, settings)


def test_hermes_appears_in_providers_only_when_active(tmp_path: Path):
    active = _fleet_client(tmp_path / "a", ["Hermes", "Claude"]).build_status()
    assert active["providers"] == ["Hermes", "Claude"]

    inactive = _fleet_client(tmp_path / "b", ["Claude"]).build_status()
    assert "Hermes" not in inactive["providers"]


def test_plugin_paths_are_not_remote_writable():
    base = {"key": "project", "base_sha256": "0" * 64}
    for path in ("plugins", "plugins.agent-meta", "hermes", "hermes.enabled", "hermes-plugin"):
        args = {**base, "ops": [{"op": "set", "path": path, "value": True}]}
        verdict = fleet_client.validate_put_config_args(args)
        assert verdict is not None and verdict[0] == "path_not_writable", path


def test_get_config_view_stays_redacted():
    config = {
        "ai-providers": ["Hermes"],
        "fleet": {"enabled": True, "url": "https://fleet.example", "token": "s3cr3t"},
        "variables": {"SECRET_TOKEN": "abc"},
    }
    view = redact_config(config)
    assert view["ai-providers"] == ["Hermes"]
    assert "s3cr3t" not in str(view)
    assert "abc" not in str(view)
    assert REDACTED in str(view) or "***" in str(view)


def test_fleet_status_payload_carries_no_secret_or_model_id(tmp_path: Path):
    status = _fleet_client(tmp_path, ["Hermes"]).build_status()
    text = str(status)
    for marker in ("ghp_", "sk-", "Bearer "):
        assert marker not in text
    assert "Hermes" in status["providers"]
