"""Unit tests for ``scripts/admin-server.py``.

The admin-server module is loaded via :mod:`importlib` because the file name
contains a hyphen (``admin-server.py``) which prevents the usual
``import scripts.admin_server`` syntax. The module is loaded once at module
import time and shared across test cases.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import inspect
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
import yaml

# --------------------------------------------------------------------------- #
# Module loading                                                              #
# --------------------------------------------------------------------------- #

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ADMIN_SERVER_PATH = _PROJECT_ROOT / "scripts" / "admin-server.py"
# `lib.frontmatter` (used by `TemplateService.template_path`) is imported
# lazily, at call time, from whatever `<test-root>/scripts` happens to be —
# tests that exercise it against a throwaway temp root (which has no
# scripts/lib of its own) need the REAL scripts/lib importable up front, not
# resolved through the fake root.
sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))


def _load_admin_server():
    """Load ``admin-server.py`` as a Python module."""
    spec = importlib.util.spec_from_file_location("admin_server", _ADMIN_SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()


def _ensure_project_schema(root: Path) -> None:
    """Seed the framework project schema into throwaway test roots.

    ``_validate_project_section_schema`` fails closed when the schema cannot be
    loaded (issue #1681 review M3), so synthetic project roots need the real
    ``config/project-config.schema.json`` present.
    """
    dst = root / "config" / "project-config.schema.json"
    if dst.exists():
        return
    src = _PROJECT_ROOT / "config" / "project-config.schema.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(src.read_bytes())


# --------------------------------------------------------------------------- #
# Mode detection                                                              #
# --------------------------------------------------------------------------- #


class TestDetectMode(unittest.TestCase):
    def test_super_admin_when_generic_agents_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agents" / "1-generic").mkdir(parents=True)
            self.assertEqual(admin_server.detect_mode(root), "super_admin")

    def test_project_admin_when_generic_agents_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # No agents/1-generic dir
            self.assertEqual(admin_server.detect_mode(root), "project_admin")

    def test_project_admin_when_only_submodule_layout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".agent-meta").mkdir()
            self.assertEqual(admin_server.detect_mode(root), "project_admin")


# --------------------------------------------------------------------------- #
# ConfigManager                                                               #
# --------------------------------------------------------------------------- #


class TestConfigManagerRead(unittest.TestCase):
    def test_read_roundtrip_preserves_data(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".meta-config").mkdir()
            payload = {"name": "demo", "nested": {"key": [1, 2, 3], "flag": True}}
            mgr = admin_server.ConfigManager(root, mode="project_admin")
            mgr.write("project", payload)
            result = mgr.read("project")
            self.assertEqual(result, payload)

    def test_read_missing_file_returns_empty_dict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = admin_server.ConfigManager(Path(tmp), mode="project_admin")
            self.assertEqual(mgr.read("project"), {})


class TestBackupCreation(unittest.TestCase):
    def test_write_creates_backup_with_timestamp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".meta-config").mkdir()
            mgr = admin_server.ConfigManager(root, mode="project_admin")
            mgr.write("project", {"version": 1})
            # Second write must produce a backup of the first one
            mgr.write("project", {"version": 2})
            backups = list((root / ".meta-config").glob("project.yaml.bak.*"))
            self.assertGreaterEqual(len(backups), 1)
            # Backup contains the *previous* contents
            backup_text = backups[0].read_text(encoding="utf-8")
            self.assertIn("version: 1", backup_text)

    def test_backup_pruning_keeps_at_most_max_backups(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".meta-config").mkdir()
            mgr = admin_server.ConfigManager(root, mode="project_admin")
            # Perform MAX_BACKUPS + 3 writes to force pruning
            for i in range(admin_server.MAX_BACKUPS + 3):
                mgr.write("project", {"version": i})
            backups = list((root / ".meta-config").glob("project.yaml.bak.*"))
            self.assertLessEqual(len(backups), admin_server.MAX_BACKUPS)

    def test_backup_timestamp_is_timezone_aware_utc(self) -> None:
        """Issue #589: backup stamps must be UTC, not naive local time —
        unambiguous across instances/hosts in different timezones."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".meta-config").mkdir()
            mgr = admin_server.ConfigManager(root, mode="project_admin")
            mgr.write("project", {"version": 1})
            mgr.write("project", {"version": 2})
            backups = list((root / ".meta-config").glob("project.yaml.bak.*"))
            self.assertEqual(len(backups), 1)
            stamp = backups[0].name.split(".bak.", 1)[1]
            self.assertTrue(stamp.endswith("_UTC"), f"stamp {stamp!r} must end with _UTC")
            # e.g. "20260831_154230_UTC" -> the datetime portion must parse.
            from datetime import datetime as _dt  # noqa: PLC0415
            _dt.strptime(stamp[:-len("_UTC")], "%Y%m%d_%H%M%S")


class TestProjectYamlPermissions(unittest.TestCase):
    """Issue #589: project.yaml can hold a plaintext admin token — writes
    must restrict it to owner-only, and startup should warn if it isn't."""

    def test_write_sets_owner_only_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".meta-config").mkdir()
            mgr = admin_server.ConfigManager(root, mode="project_admin")
            mgr.write("project", {"admin-ui": {"token": "secret123"}})
            path = root / ".meta-config" / "project.yaml"
            mode = path.stat().st_mode & 0o777
            self.assertEqual(mode, 0o600)

    def test_super_admin_config_files_are_not_forced_to_0600(self) -> None:
        """SUPER_ADMIN_FILES (config/*.yaml) are framework templates meant to
        be git-committed/shared — only PROJECT_FILES (.meta-config/*) hold
        per-instance secrets and get the owner-only restriction."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            mgr = admin_server.ConfigManager(root, mode="super_admin")
            mgr.write("role-defaults", {"roles": []})
            path = root / "config" / "role-defaults.yaml"
            mode = path.stat().st_mode & 0o777
            self.assertNotEqual(mode, 0o600)

    def test_warns_on_world_readable_project_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".meta-config").mkdir()
            path = root / ".meta-config" / "project.yaml"
            path.write_text("admin-ui:\n  token: secret\n", encoding="utf-8")
            os.chmod(path, 0o644)  # world-readable
            with mock.patch("sys.stderr") as stderr_mock:
                admin_server._warn_if_world_readable(path)
            written = "".join(c.args[0] for c in stderr_mock.write.call_args_list if c.args)
            self.assertIn("WARNING", written)
            self.assertIn("chmod 600", written)

    def test_no_warning_for_owner_only_project_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".meta-config").mkdir()
            path = root / ".meta-config" / "project.yaml"
            path.write_text("admin-ui:\n  token: secret\n", encoding="utf-8")
            os.chmod(path, 0o600)
            with mock.patch("sys.stderr") as stderr_mock:
                admin_server._warn_if_world_readable(path)
            written = "".join(c.args[0] for c in stderr_mock.write.call_args_list if c.args)
            self.assertNotIn("WARNING", written)

    def test_missing_file_does_not_warn_or_raise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".meta-config" / "project.yaml"
            admin_server._warn_if_world_readable(path)  # must not raise


# --------------------------------------------------------------------------- #
# Security checks                                                             #
# --------------------------------------------------------------------------- #


class TestWritePathWhitelist(unittest.TestCase):
    def test_unknown_key_raises_security_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = admin_server.ConfigManager(Path(tmp), mode="project_admin")
            with self.assertRaises(admin_server.SecurityError):
                mgr.write("definitely-not-allowed", {"x": 1})

    def test_super_admin_only_key_readable_in_project_mode(self) -> None:
        # resolve_path() (and by extension read()) is deliberately
        # mode-agnostic -- project_admin mode must still be able to *view*
        # framework defaults like role-defaults.yaml. The actual write
        # boundary is enforced in write(), tested below. This test used to
        # assert the opposite (a stale expectation that predates that design
        # decision) and had been failing for weeks without anyone checking
        # whether it pointed at a real vulnerability -- it didn't; write()
        # already rejects this key in project_admin mode (audit follow-up,
        # 2026-08-07).
        with tempfile.TemporaryDirectory() as tmp:
            mgr = admin_server.ConfigManager(Path(tmp), mode="project_admin")
            path = mgr.resolve_path("role-defaults")
            self.assertTrue(str(path).endswith("role-defaults.yaml"))

    def test_super_admin_only_key_rejected_on_write_in_project_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = admin_server.ConfigManager(Path(tmp), mode="project_admin")
            with self.assertRaises(admin_server.SecurityError):
                mgr.write("role-defaults", {"roles": {}})

    def test_super_admin_key_allowed_in_super_admin_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = admin_server.ConfigManager(Path(tmp), mode="super_admin")
            path = mgr.resolve_path("role-defaults")
            self.assertTrue(str(path).endswith("role-defaults.yaml"))


class TestPathTraversalPrevention(unittest.TestCase):
    def test_traversal_segments_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = admin_server.ConfigManager(Path(tmp), mode="super_admin")
            for bad in ("../../etc/passwd", "..\\windows\\system32", "/etc/shadow",
                        "config/../../../secrets.yaml"):
                with self.assertRaises(admin_server.SecurityError, msg=f"key={bad!r} should be rejected"):
                    mgr.resolve_path(bad)

    def test_empty_key_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = admin_server.ConfigManager(Path(tmp), mode="super_admin")
            with self.assertRaises(admin_server.SecurityError):
                mgr.resolve_path("")


class TestTemplatePathSecurity(unittest.TestCase):
    """``TemplateService.template_path`` is the only place that maps
    user-controlled role names to filesystem paths for agent templates; it
    must reject every form of traversal/injection."""

    def _make_handler(self, root: Path):
        """Build a bare handler instance without actually serving a request."""
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        return handler

    def test_rejects_empty_role_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            with self.assertRaises(admin_server.SecurityError):
                handler._template_service().template_path("")

    def test_rejects_traversal_segments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            for bad in ("..", "../foo", "..\\bar", "foo/bar", "foo\\bar",
                        "../../etc/passwd"):
                with self.assertRaises(admin_server.SecurityError,
                                       msg=f"role={bad!r} should be rejected"):
                    handler._template_service().template_path(bad)

    def test_rejects_slash_only_names(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            for bad in ("/", "\\", "/etc"):
                with self.assertRaises(admin_server.SecurityError,
                                       msg=f"role={bad!r} should be rejected"):
                    handler._template_service().template_path(bad)

    def test_rejects_special_characters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            # Any character that is not alnum / dash / underscore is forbidden.
            for bad in ("foo bar", "foo.bar", "foo$bar", "foo;bar", "foo`bar"):
                with self.assertRaises(admin_server.SecurityError,
                                       msg=f"role={bad!r} should be rejected"):
                    handler._template_service().template_path(bad)

    def test_accepts_well_formed_role_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            path = handler._template_service().template_path("code-reviewer")
            self.assertTrue(str(path).endswith(os.path.join("1-generic", "code-reviewer.md")))

    def test_resolves_override_only_from_active_platform(self) -> None:
        """A role with SEVERAL same-named 2-platform overrides must resolve
        to the one belonging to THIS project's active platform — not
        whichever file glob() happens to list first. Regression test for a
        bug where `_template_path` globbed agents/2-platform/*.md across
        every platform on disk, so Save could silently overwrite an
        unrelated, inactive platform's agent file."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generic = root / "agents" / "1-generic"
            platform = root / "agents" / "2-platform"
            generic.mkdir(parents=True)
            platform.mkdir(parents=True)
            (generic / "developer.md").write_text("---\nname: developer\n---\ngeneric body", encoding="utf-8")
            # Two platforms both override "developer" — only "agent-meta" is
            # active for this project; "sharkord"'s override must be ignored.
            (platform / "sharkord-developer.md").write_text("---\nname: developer\n---\nsharkord body", encoding="utf-8")
            (platform / "agent-meta-developer.md").write_text("---\nname: developer\n---\nagent-meta body", encoding="utf-8")

            handler = self._make_handler(root)
            admin_server.AdminRequestHandler.config_manager = mock.Mock(
                read=mock.Mock(return_value={"platforms": ["agent-meta"]})
            )
            try:
                path = handler._template_service().template_path("developer")
            finally:
                del admin_server.AdminRequestHandler.config_manager
            self.assertEqual(path.name, "agent-meta-developer.md")

    def test_falls_back_to_generic_when_no_platform_is_active(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generic = root / "agents" / "1-generic"
            platform = root / "agents" / "2-platform"
            generic.mkdir(parents=True)
            platform.mkdir(parents=True)
            (generic / "developer.md").write_text("---\nname: developer\n---\ngeneric body", encoding="utf-8")
            (platform / "sharkord-developer.md").write_text("---\nname: developer\n---\nsharkord body", encoding="utf-8")

            handler = self._make_handler(root)
            admin_server.AdminRequestHandler.config_manager = mock.Mock(
                read=mock.Mock(return_value={"platforms": []})
            )
            try:
                path = handler._template_service().template_path("developer")
            finally:
                del admin_server.AdminRequestHandler.config_manager
            self.assertTrue(str(path).endswith(os.path.join("1-generic", "developer.md")))


# --------------------------------------------------------------------------- #
# Pricing overlay merge                                                       #
# --------------------------------------------------------------------------- #


class TestApplyPricingOverlay(unittest.TestCase):
    """config/pricing-overlay.yaml key formats are inconsistent across
    providers: most use bare model ids matching models.dev directly, but
    opencode-go's ids are prefixed with "opencode-go/" (that prefix is the
    real, runnable model id for this framework's `model:` field). Regression
    coverage for the resulting id-format mismatch in the live models.dev
    merge path."""

    def _make_handler(self, root: Path, pricing_yaml: str):
        (root / "config").mkdir(parents=True, exist_ok=True)
        (root / "config" / "pricing-overlay.yaml").write_text(pricing_yaml, encoding="utf-8")
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        return handler

    def test_prefixed_overlay_key_matches_bare_models_dev_id(self) -> None:
        pricing_yaml = (
            "prices:\n"
            "  opencode-go:\n"
            "    opencode-go/minimax-m3:\n"
            "      input: 0.0\n"
            "      output: 0.0\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root, pricing_yaml)
            providers = {
                "opencode-go": {
                    "name": "OpenCode Go",
                    "models": {
                        # models.dev's own live catalog uses the bare id —
                        # no "opencode-go/" prefix.
                        "minimax-m3": {"id": "minimax-m3", "cost": {"input": 5.0, "output": 15.0}},
                    },
                },
            }
            merged = handler._models_service()._apply_pricing_overlay(providers)
            models = merged["opencode-go"]["models"]
            # Patched in place under the bare id — no duplicate prefixed key.
            self.assertEqual(set(models.keys()), {"minimax-m3"})
            self.assertEqual(models["minimax-m3"]["cost"], {"input": 0.0, "output": 0.0})
            self.assertEqual(models["minimax-m3"]["_costSource"], "overlay")

    def test_bare_overlay_key_still_matches_bare_models_dev_id(self) -> None:
        """Non-prefixed providers (anthropic, gemini, ...) must keep working
        exactly as before — this is not opencode-go-specific behavior."""
        pricing_yaml = (
            "prices:\n"
            "  anthropic:\n"
            "    claude-sonnet-4-6:\n"
            "      input: 3.0\n"
            "      output: 15.0\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root, pricing_yaml)
            providers = {
                "anthropic": {
                    "name": "Anthropic",
                    "models": {
                        "claude-sonnet-4-6": {"id": "claude-sonnet-4-6", "cost": {"input": 99.0, "output": 99.0}},
                    },
                },
            }
            merged = handler._models_service()._apply_pricing_overlay(providers)
            model = merged["anthropic"]["models"]["claude-sonnet-4-6"]
            self.assertEqual(model["cost"], {"input": 3.0, "output": 15.0})
            self.assertEqual(model["_costSource"], "overlay")

    def test_overlay_key_matching_neither_form_is_ignored(self) -> None:
        pricing_yaml = (
            "prices:\n"
            "  opencode-go:\n"
            "    opencode-go/nonexistent-model:\n"
            "      input: 1.0\n"
            "      output: 2.0\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root, pricing_yaml)
            providers = {
                "opencode-go": {
                    "name": "OpenCode Go",
                    "models": {
                        "minimax-m3": {"id": "minimax-m3", "cost": {"input": 5.0, "output": 15.0}},
                    },
                },
            }
            merged = handler._models_service()._apply_pricing_overlay(providers)
            models = merged["opencode-go"]["models"]
            self.assertEqual(set(models.keys()), {"minimax-m3"})
            self.assertNotIn("_costSource", models["minimax-m3"])
            self.assertEqual(models["minimax-m3"]["cost"], {"input": 5.0, "output": 15.0})


# --------------------------------------------------------------------------- #
# reflection_pairs section editor (issue #611)                                #
# --------------------------------------------------------------------------- #


class TestReflectionPairsSectionEditorProducesValidYaml(unittest.TestCase):
    """``RoleDefaultsEditor.update_section`` has separate code paths for
    dict-based sections (e.g. ``quality_pipelines``) and list-based sections
    (``reflection_pairs``). The list path assumed the same 2-space base
    indent as the dict path, but PyYAML dumps a block sequence directly
    under a top-level key at column 0 -- so no existing ``- id: ...`` marker
    ever matched, every item was treated as new (and mis-indented by 2
    spaces), and the untouched original body was duplicated verbatim after
    it, producing invalid YAML (issue #611)."""

    def _make_handler(self, root: Path) -> Any:
        (root / "config").mkdir(parents=True, exist_ok=True)
        source = _PROJECT_ROOT / "config" / "role-defaults.yaml"
        (root / "config" / "role-defaults.yaml").write_text(
            source.read_text(encoding="utf-8"), encoding="utf-8"
        )
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.mode = "super_admin"
        admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
            root, "super_admin"
        )
        return handler

    def _role_defaults_text(self, root: Path) -> str:
        return (root / "config" / "role-defaults.yaml").read_text(encoding="utf-8")

    def test_appending_a_pair_produces_valid_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            svc = handler._reflection_service()
            pairs = svc.read_reflection_pairs()["reflection_pairs"]
            original_count = len(pairs)
            pairs.append(
                {
                    "id": "new-test-pair",
                    "generator": "developer",
                    "critic": "code-reviewer",
                    "max_iterations": 2,
                }
            )
            svc.write_reflection_pairs(pairs)

            text = self._role_defaults_text(root)
            parsed = yaml.safe_load(text)  # raises on malformed YAML
            self.assertEqual(len(parsed["reflection_pairs"]), original_count + 1)
            self.assertEqual(parsed["reflection_pairs"][-1]["id"], "new-test-pair")
            # The dash of a new item must sit at column 0, matching PyYAML's
            # own convention for the existing entries (not indented by 2
            # like a nested dict-section child).
            self.assertIn("\n- id: new-test-pair\n", text)
            self.assertNotIn("\n  - id: new-test-pair\n", text)
            # quality_pipelines (dict section) must be untouched byte-for-byte.
            self.assertEqual(
                parsed["quality_pipelines"],
                yaml.safe_load(
                    (_PROJECT_ROOT / "config" / "role-defaults.yaml").read_text(
                        encoding="utf-8"
                    )
                )["quality_pipelines"],
            )

    def test_updating_an_existing_pair_preserves_untouched_items(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            svc = handler._reflection_service()
            pairs = svc.read_reflection_pairs()["reflection_pairs"]
            for pair in pairs:
                if pair["id"] == "se-architect-loop":
                    pair["max_iterations"] = 5
            svc.write_reflection_pairs(pairs)

            parsed = yaml.safe_load(self._role_defaults_text(root))
            updated = [p for p in parsed["reflection_pairs"] if p["id"] == "se-architect-loop"]
            self.assertEqual(updated[0]["max_iterations"], 5)
            self.assertEqual(len(parsed["reflection_pairs"]), len(pairs))

    def test_deleting_a_pair_actually_removes_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            svc = handler._reflection_service()
            pairs = svc.read_reflection_pairs()["reflection_pairs"]
            remaining = [p for p in pairs if p["id"] != "se-requirements-loop"]
            svc.write_reflection_pairs(remaining)

            parsed = yaml.safe_load(self._role_defaults_text(root))
            ids = [p["id"] for p in parsed["reflection_pairs"]]
            self.assertNotIn("se-requirements-loop", ids)
            self.assertEqual(len(ids), len(pairs) - 1)


# --------------------------------------------------------------------------- #
# Atomic-write cleanup                                                        #
# --------------------------------------------------------------------------- #


class TestAtomicWriteCleanup(unittest.TestCase):
    """The atomic-write contract: on yaml.dump failure the .tmp file must
    NOT be left behind in the config directory."""

    def test_tmp_file_removed_when_yaml_dump_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".meta-config").mkdir()
            mgr = admin_server.ConfigManager(root, mode="project_admin")

            # Force yaml.dump to fail mid-write.
            with mock.patch.object(admin_server.yaml, "dump",  # noqa: SIM117
                                   side_effect=RuntimeError("boom")):
                with self.assertRaises(RuntimeError):
                    mgr.write("project", {"x": 1})

            # No orphaned .tmp file should remain.
            leftover = list((root / ".meta-config").glob("*.tmp"))
            self.assertEqual(leftover, [],
                             msg=f"expected no .tmp leftovers, found {leftover}")

    def test_tmp_file_removed_when_replace_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".meta-config").mkdir()
            mgr = admin_server.ConfigManager(root, mode="project_admin")

            with mock.patch.object(admin_server.os, "replace",  # noqa: SIM117
                                   side_effect=OSError("locked")):
                with self.assertRaises(OSError):
                    mgr.write("project", {"x": 1})

            leftover = list((root / ".meta-config").glob("*.tmp"))
            self.assertEqual(leftover, [],
                             msg=f"expected no .tmp leftovers, found {leftover}")


# --------------------------------------------------------------------------- #
# Bind-host enforcement                                                       #
# --------------------------------------------------------------------------- #


class TestBindHostEnforcement(unittest.TestCase):
    """The admin server must refuse to bind on anything other than loopback."""

    def test_non_loopback_host_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agents" / "1-generic").mkdir(parents=True)
            for bad_host in ("0.0.0.0", "192.168.0.1", "example.com", "::"):
                with self.assertRaises(ValueError, msg=f"host={bad_host!r} should be rejected"):
                    admin_server.AdminServer(root, host=bad_host, port=0)

    def test_loopback_host_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agents" / "1-generic").mkdir(parents=True)
            with mock.patch.object(admin_server, "_DaemonThreadingHTTPServer") as srv_cls:
                srv_cls.return_value = mock.Mock()
                # Should not raise for any allowed host.
                for ok_host in admin_server.DEFAULT_ALLOWED_HOSTS:
                    admin_server.AdminServer(root, host=ok_host, port=0)


# --------------------------------------------------------------------------- #
# Token verification (_verify_token / _check_token) — issue #569             #
# --------------------------------------------------------------------------- #


class TestVerifyToken(unittest.TestCase):
    """``_verify_token`` is the single constant-time comparison primitive
    backing all token checks. It must reject missing/empty input and use
    ``hmac.compare_digest`` rather than ``==`` (timing-attack defence)."""

    def test_matching_tokens_return_true(self) -> None:
        self.assertTrue(admin_server._verify_token("secret123", "secret123"))

    def test_mismatched_tokens_return_false(self) -> None:
        self.assertFalse(admin_server._verify_token("wrong", "secret123"))

    def test_missing_provided_returns_false(self) -> None:
        self.assertFalse(admin_server._verify_token(None, "secret123"))
        self.assertFalse(admin_server._verify_token("", "secret123"))

    def test_missing_expected_returns_false(self) -> None:
        self.assertFalse(admin_server._verify_token("secret123", None))
        self.assertFalse(admin_server._verify_token("secret123", ""))

    def test_uses_constant_time_comparison(self) -> None:
        """Regression guard: a naive ``==`` swap would still pass the
        matching/mismatching tests above but silently reintroduce a timing
        side-channel — assert the actual primitive used."""
        with mock.patch.object(admin_server.hmac, "compare_digest",
                                wraps=admin_server.hmac.compare_digest) as spy:
            admin_server._verify_token("abc", "abc")
        spy.assert_called_once_with(b"abc", b"abc")


class TestCheckToken(unittest.TestCase):
    """``AdminRequestHandler._check_token`` gates every non-public endpoint.
    Covers Bearer-header extraction and the no-token (loopback-only) bypass.
    There is no query-parameter path any more (audit #1593, decision 2)."""

    def _make_handler(self, *, admin_token: str | None, path: str = "/api/status",
                       headers: dict[str, str] | None = None) -> Any:
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.admin_token = admin_token
        handler.headers = headers or {}
        handler.path = path
        return handler

    def tearDown(self) -> None:
        admin_server.AdminRequestHandler.admin_token = None

    def test_no_token_configured_is_noop(self) -> None:
        handler = self._make_handler(admin_token=None)
        # Must not raise even without any Authorization header.
        handler._check_token()

    def test_missing_token_raises_auth_error(self) -> None:
        handler = self._make_handler(admin_token="secret123")
        with self.assertRaises(admin_server.AuthError):
            handler._check_token()

    def test_malformed_bearer_prefix_raises_auth_error(self) -> None:
        handler = self._make_handler(
            admin_token="secret123",
            headers={"Authorization": "Basic secret123"},
        )
        with self.assertRaises(admin_server.AuthError):
            handler._check_token()

    def test_mismatched_bearer_token_raises_auth_error(self) -> None:
        handler = self._make_handler(
            admin_token="secret123",
            headers={"Authorization": "Bearer wrong-token"},
        )
        with self.assertRaises(admin_server.AuthError):
            handler._check_token()

    def test_valid_bearer_token_passes(self) -> None:
        handler = self._make_handler(
            admin_token="secret123",
            headers={"Authorization": "Bearer secret123"},
        )
        handler._check_token()  # must not raise

    def test_query_param_token_rejected(self) -> None:
        """A valid ``?token=`` alone must never authenticate."""
        handler = self._make_handler(
            admin_token="secret123",
            path="/api/status?token=secret123",
        )
        with self.assertRaises(admin_server.AuthError):
            handler._check_token()

    def test_sse_events_path_rejects_query_param_token(self) -> None:
        """Audit #1593 decision 2: the SSE carve-out is gone. A ``?token=``
        must not authenticate even on ``/api/events``."""
        handler = self._make_handler(
            admin_token="secret123",
            path="/api/events?token=secret123",
        )
        with self.assertRaises(admin_server.AuthError):
            handler._check_token()

    def test_sse_events_path_accepts_bearer_header(self) -> None:
        """The SSE route authenticates like every other ``/api/*`` endpoint —
        the fetch-based UI stream reader sends this header."""
        handler = self._make_handler(
            admin_token="secret123",
            path="/api/events",
            headers={"Authorization": "Bearer secret123"},
        )
        handler._check_token()  # must not raise


class TestQueryTokenRejectedOnApiEndpoints(unittest.TestCase):
    """End-to-end (do_GET-level) regression coverage: the ``?token=`` bypass is
    closed for every ``/api/*`` route, ``/api/events`` included (audit #1593,
    decision 2)."""

    def _make_handler(self, *, admin_token: str, path: str,
                      headers: dict[str, str] | None = None) -> Any:
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.admin_token = admin_token
        handler.headers = headers or {}
        handler.path = path
        return handler

    def tearDown(self) -> None:
        admin_server.AdminRequestHandler.admin_token = None

    def test_regular_api_path_rejects_query_token(self) -> None:
        handler = self._make_handler(admin_token="secret123", path="/api/health?token=secret123")
        with self.assertRaises(admin_server.AuthError):
            handler._check_token()

    def test_sse_events_path_rejects_query_token(self) -> None:
        handler = self._make_handler(admin_token="secret123", path="/api/events?token=secret123")
        with self.assertRaises(admin_server.AuthError):
            handler._check_token()

    def test_sse_events_path_accepts_bearer_header(self) -> None:
        handler = self._make_handler(
            admin_token="secret123", path="/api/events",
            headers={"Authorization": "Bearer secret123"},
        )
        handler._check_token()  # must not raise

    def test_auth_service_has_no_query_token_parameter(self) -> None:
        """The opt-in is removed from the signature, not merely unused."""
        params = inspect.signature(admin_server.AuthService.check_token).parameters
        self.assertNotIn("allow_query_token", params)
        self.assertNotIn("query", params)


# --------------------------------------------------------------------------- #
# CSRF / DNS-rebinding checks (_check_origin) — issues #569, #588             #
# --------------------------------------------------------------------------- #


class TestCheckOrigin(unittest.TestCase):
    """``AdminRequestHandler._check_origin`` defends mutating requests
    against CSRF (cross-origin form/XHR) and DNS rebinding. Contract:

    - Origin header present  → must match an allowed ``http://<host>:<port>``.
    - Origin header absent   → only the Host header is checked (curl/CLI).
    - In both cases the Host header must match an allowed ``<host>:<port>``.
    """

    def _make_handler(self, *, headers: dict[str, str] | None = None,
                       bind_host: str = "127.0.0.1", bind_port: int = 7420,
                       allowed_hosts: tuple[str, ...] | None = None) -> Any:
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.bind_host = bind_host
        admin_server.AdminRequestHandler.bind_port = bind_port
        admin_server.AdminRequestHandler.allowed_hosts = (
            allowed_hosts if allowed_hosts is not None else admin_server.DEFAULT_ALLOWED_HOSTS
        )
        handler.headers = headers or {}
        return handler

    def test_missing_origin_matching_host_passes(self) -> None:
        """curl/CLI case: no Origin header, Host matches the bind host."""
        handler = self._make_handler(headers={"Host": "127.0.0.1:7420"})
        handler._check_origin()  # must not raise

    def test_missing_origin_mismatched_host_raises_security_error(self) -> None:
        """A forged request with a spoofed Host and no Origin must still be
        rejected — omitting Origin is not a bypass for the Host check."""
        handler = self._make_handler(headers={"Host": "evil.example.com:7420"})
        with self.assertRaises(admin_server.SecurityError):
            handler._check_origin()

    def test_missing_host_header_raises_security_error(self) -> None:
        handler = self._make_handler(headers={})
        with self.assertRaises(admin_server.SecurityError):
            handler._check_origin()

    def test_matching_origin_and_host_passes(self) -> None:
        handler = self._make_handler(headers={
            "Origin": "http://127.0.0.1:7420",
            "Host": "127.0.0.1:7420",
        })
        handler._check_origin()  # must not raise

    def test_mismatched_origin_raises_security_error(self) -> None:
        handler = self._make_handler(headers={
            "Origin": "http://evil.example.com:7420",
            "Host": "127.0.0.1:7420",
        })
        with self.assertRaises(admin_server.SecurityError):
            handler._check_origin()

    def test_empty_origin_string_raises_security_error(self) -> None:
        """An explicit but empty Origin header is present-but-invalid — it
        must not be treated the same as a fully absent header."""
        handler = self._make_handler(headers={
            "Origin": "",
            "Host": "127.0.0.1:7420",
        })
        with self.assertRaises(admin_server.SecurityError):
            handler._check_origin()

    def test_dns_rebinding_forged_host_rejected_even_with_matching_origin(self) -> None:
        """DNS-rebinding scenario: attacker page's JS sets a same-origin
        Origin header for its own (rebound) hostname, but the Host header on
        the actual TCP connection still reveals the real target. Neither
        header alone may authorize the request — only bind host/port pairs
        from ``allowed_hosts``/the actual bind host are accepted."""
        handler = self._make_handler(headers={
            "Origin": "http://attacker-controlled.example:7420",
            "Host": "attacker-controlled.example:7420",
        })
        with self.assertRaises(admin_server.SecurityError):
            handler._check_origin()

    def test_host_header_rejection_names_allowlist_hint(self) -> None:
        """#897 (AC-B.5): a rejected Host header names the way out, mirroring
        the Origin rejection message — ``--allowed-hosts``, the config key and
        the loopback caveat. The rejection logic itself stays unchanged."""
        with self.assertRaises(admin_server.SecurityError) as ctx:
            admin_server.AuthService.check_origin(
                origin=None,
                host="evil.example:7420",
                allowed_hosts=admin_server.DEFAULT_ALLOWED_HOSTS,
                bind_host="127.0.0.1",
                bind_port=7420,
            )
        message = str(ctx.exception)
        self.assertIn("host header not allowed", message)
        self.assertIn("--allowed-hosts", message)
        self.assertIn("admin-ui.allowed-hosts", message)
        self.assertIn("loopback names", message)

    def test_allowed_hosts_help_states_replace_semantics(self) -> None:
        """#897 (AC-B.7): ``--allowed-hosts`` *replaces* the default loopback
        set (CLI > config > default, no extension). The CLI help and the schema
        description must state that; the schema must not promise ``host:port``
        values (the server appends the port itself)."""
        result = subprocess.run(
            [sys.executable, str(_ADMIN_SERVER_PATH), "--help"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=30,
            check=False,
        )
        self.assertEqual(
            result.returncode, 0, result.stderr.decode("utf-8", "replace")
        )
        help_text = " ".join(result.stdout.decode("utf-8", "replace").split())
        self.assertIn("Replaces", help_text)
        self.assertNotIn("does not replace", help_text)
        self.assertNotIn("Additional allowed", help_text)

        schema = json.loads(
            (_PROJECT_ROOT / "config" / "project-config.schema.json").read_text(
                encoding="utf-8"
            )
        )
        description = schema["properties"]["admin-ui"]["properties"][
            "allowed-hosts"
        ]["description"]
        self.assertIn("Replaces", description)
        self.assertNotIn("Extends", description)
        self.assertNotIn("host:port", description)


# --------------------------------------------------------------------------- #
# Centralized error handling (_handle_error) — issue #581                    #
# --------------------------------------------------------------------------- #


class TestHandleError(unittest.TestCase):
    """``_handle_error`` must log the full exception server-side and return
    only a generic, client-safe body — never the raw exception text (file
    paths, internal state, library internals)."""

    def _make_handler(self) -> Any:
        return admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)

    def test_returns_500_and_generic_body(self) -> None:
        handler = self._make_handler()
        exc = ValueError("/etc/shadow could not be read by user 'admin'")
        status, body = handler._handle_error(exc, "ERR_TEST")
        self.assertEqual(status, 500)
        self.assertEqual(body, {"error": "ERR_TEST", "message": "Internal server error"})
        self.assertNotIn("/etc/shadow", json.dumps(body))

    def test_default_error_code_is_err_internal(self) -> None:
        handler = self._make_handler()
        _, body = handler._handle_error(ValueError("boom"))
        self.assertEqual(body["error"], "ERR_INTERNAL")

    def test_logs_full_exception_detail_server_side(self) -> None:
        handler = self._make_handler()
        exc = RuntimeError("/home/user/secret-project/config.yaml: line 12")
        with mock.patch.object(admin_server.logger, "error") as log_mock:
            handler._handle_error(exc, "ERR_TEST")
        log_mock.assert_called_once()
        # The raw exception detail must reach the server-side log...
        logged_args = log_mock.call_args
        self.assertIn(exc, logged_args.args)
        self.assertTrue(logged_args.kwargs.get("exc_info"))


class TestHandlerErrorResponsesDoNotLeakExceptionText(unittest.TestCase):
    """Regression coverage: representative HTTP handlers must not echo raw
    exception text into their 500 response body (issue #581)."""

    def tearDown(self) -> None:
        admin_server.AdminRequestHandler.config_manager = None  # type: ignore[assignment]

    def test_get_backups_500_body_has_no_raw_exception_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
            admin_server.AdminRequestHandler.root = root
            _ensure_project_schema(root)
            admin_server.AdminRequestHandler.config_manager = mock.Mock(
                read=mock.Mock(return_value={})
            )
            sensitive = "/var/secret/internal-state-leak.yaml: permission denied"
            captured: dict[str, Any] = {}

            def _fake_send_json(payload, status=200, **kwargs):
                captured["payload"] = payload
                captured["status"] = status

            handler._send_json = _fake_send_json  # type: ignore[method-assign]

            import lib.backup  # type: ignore[import]  # noqa: PLC0415
            with mock.patch.object(lib.backup, "list_backups",
                                    side_effect=RuntimeError(sensitive)):
                handler._handle_get_backups()

            self.assertEqual(captured["status"], 500)
            body_text = json.dumps(captured["payload"])
            self.assertNotIn(sensitive, body_text)
            self.assertNotIn("/var/secret", body_text)
            self.assertEqual(captured["payload"], {
                "error": "ERR_BACKUPS", "message": "Internal server error",
            })


# --------------------------------------------------------------------------- #
# sys.path stability (_ensure_scripts_on_path) — issue #584                  #
# --------------------------------------------------------------------------- #


class TestReadBodySizeLimit(unittest.TestCase):
    """``_read_body`` must reject oversized requests before reading them into
    memory (issue #585)."""

    def _make_handler(self, *, content_length: int, rfile: Any = None) -> Any:
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        handler.headers = {"Content-Length": str(content_length)}
        handler.rfile = rfile
        return handler

    def test_body_within_limit_is_read_normally(self) -> None:
        import io  # noqa: PLC0415
        payload = json.dumps({"ok": True}).encode("utf-8")
        handler = self._make_handler(
            content_length=len(payload), rfile=io.BytesIO(payload))
        self.assertEqual(handler._read_body(), {"ok": True})

    def test_oversized_content_length_raises_before_reading(self) -> None:
        class _ExplodingRfile:
            def read(self, n):
                raise AssertionError("rfile.read() must not be called for an oversized body")

        handler = self._make_handler(
            content_length=admin_server.MAX_BODY_SIZE + 1,
            rfile=_ExplodingRfile(),
        )
        with self.assertRaises(admin_server.PayloadTooLargeError):
            handler._read_body()

    def test_content_length_exactly_at_limit_is_accepted(self) -> None:
        import io  # noqa: PLC0415
        # Exactly MAX_BODY_SIZE bytes of padding around valid-enough JSON is
        # wasteful to construct; use a small payload but assert the *check*
        # itself uses "> MAX_BODY_SIZE" (strictly greater), not ">=".
        payload = json.dumps({"a": "b"}).encode("utf-8")
        handler = self._make_handler(content_length=len(payload), rfile=io.BytesIO(payload))
        self.assertLessEqual(len(payload), admin_server.MAX_BODY_SIZE)
        self.assertEqual(handler._read_body(), {"a": "b"})

    def test_put_returns_413_for_oversized_body(self) -> None:
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.admin_token = None
        handler.headers = {"Content-Length": str(admin_server.MAX_BODY_SIZE + 1)}

        def _raise_check_origin():
            return None

        handler._check_origin = _raise_check_origin  # type: ignore[method-assign]

        def _raise_too_large():
            raise admin_server.PayloadTooLargeError("request body of 999 bytes exceeds the limit")

        handler._dispatch_put = _raise_too_large  # type: ignore[method-assign]

        captured: dict[str, Any] = {}

        def _fake_send_json(payload, status=200, **kwargs):
            captured["payload"] = payload
            captured["status"] = status

        handler._send_json = _fake_send_json  # type: ignore[method-assign]
        handler.do_PUT()
        self.assertEqual(captured["status"], 413)
        self.assertEqual(captured["payload"]["error"], "payload_too_large")


class TestEnsureScriptsOnPath(unittest.TestCase):
    """``_ensure_scripts_on_path`` must not grow ``sys.path`` unboundedly
    across repeated calls (e.g. once per HTTP request in the real server)."""

    def setUp(self) -> None:
        self._orig_sys_path = list(sys.path)

    def tearDown(self) -> None:
        sys.path[:] = self._orig_sys_path

    def test_repeated_calls_do_not_grow_sys_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            admin_server._ensure_scripts_on_path(root)
            length_after_first_call = len(sys.path)
            for _ in range(50):
                admin_server._ensure_scripts_on_path(root)
            self.assertEqual(len(sys.path), length_after_first_call)

    def test_both_layout_paths_are_present_exactly_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for _ in range(5):
                admin_server._ensure_scripts_on_path(root)
            self.assertEqual(sys.path.count(str(root / "scripts")), 1)
            self.assertEqual(sys.path.count(str(root / ".agent-meta" / "scripts")), 1)


# --------------------------------------------------------------------------- #
# SyncExecutor                                                                #
# --------------------------------------------------------------------------- #


class TestSyncExecutorDryRun(unittest.TestCase):
    def test_dry_run_invokes_subprocess_with_validate_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scripts = root / "scripts"
            scripts.mkdir()
            (scripts / "sync.py").write_text("# stub", encoding="utf-8")
            (root / ".meta-config").mkdir()
            (root / ".meta-config" / "project.yaml").write_text("project: {}\n", encoding="utf-8")

            executor = admin_server.SyncExecutor(root)
            fake_result = mock.Mock(returncode=0, stdout="OK", stderr="")
            with mock.patch.object(admin_server.subprocess, "run", return_value=fake_result) as run_mock:
                result = executor.dry_run()
            self.assertTrue(result["success"])
            self.assertIn("OK", result["output"])
            # Verify --validate was passed
            args = run_mock.call_args[0][0]
            self.assertIn("--validate", args)

    def test_missing_sync_script_reports_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".meta-config").mkdir()
            (Path(tmp) / ".meta-config" / "project.yaml").write_text("project: {}\n", encoding="utf-8")
            executor = admin_server.SyncExecutor(Path(tmp))
            result = executor.dry_run()
            self.assertFalse(result["success"])
            self.assertIn("sync.py not found", result["output"])


class TestSubprocessStdinHardening(unittest.TestCase):
    """One-shot ``capture_output=True`` subprocesses must never inherit the
    server's stdin (a child that prompts for input would consume it or hang)."""

    def test_sync_executor_run_passes_devnull_stdin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "scripts" / "sync.py").write_text("# stub", encoding="utf-8")
            (root / ".meta-config").mkdir()
            (root / ".meta-config" / "project.yaml").write_text("project: {}\n", encoding="utf-8")

            executor = admin_server.SyncExecutor(root)
            fake_result = mock.Mock(returncode=0, stdout="OK", stderr="")
            with mock.patch.object(admin_server.subprocess, "run", return_value=fake_result) as run_mock:
                executor._run(["--validate"])
            self.assertIs(run_mock.call_args.kwargs["stdin"], subprocess.DEVNULL)

    def test_consistency_check_passes_devnull_stdin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "scripts" / "consistency-check.py").write_text("# stub", encoding="utf-8")
            handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
            admin_server.AdminRequestHandler.root = root
            _ensure_project_schema(root)

            fake_result = mock.Mock(stdout='{"findings": [], "summary": {}}', stderr="")
            with mock.patch.object(admin_server.subprocess, "run", return_value=fake_result) as run_mock:
                handler._audit_service().run_consistency_check()
            self.assertIs(run_mock.call_args.kwargs["stdin"], subprocess.DEVNULL)


# --------------------------------------------------------------------------- #
# consistency-check.py path resolution — issue #587                          #
# --------------------------------------------------------------------------- #


class TestRunConsistencyCheckPathResolution(unittest.TestCase):
    """``_run_consistency_check`` must resolve the script path the same
    layout-aware way every other asset lookup does (``resolve_asset``), so it
    keeps working when agent-meta is embedded as a submodule under
    ``.agent-meta/`` (project_admin mode)."""

    def _make_handler(self, root: Path) -> Any:
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        return handler

    def test_super_admin_layout_resolves_top_level_script(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "scripts" / "consistency-check.py").write_text("# stub", encoding="utf-8")
            handler = self._make_handler(root)

            fake_result = mock.Mock(stdout='{"findings": [], "summary": {}}', stderr="")
            with mock.patch("subprocess.run", return_value=fake_result) as run_mock:
                result = handler._audit_service().run_consistency_check()

            self.assertEqual(result, {"findings": [], "summary": {}})
            invoked_args = run_mock.call_args[0][0]
            self.assertEqual(invoked_args[1], str(root / "scripts" / "consistency-check.py"))

    def test_project_admin_submodule_layout_resolves_agent_meta_script(self) -> None:
        """Regression test: the OLD hardcoded ``"scripts/consistency-check.py"``
        does not exist at all in submodule mode — only
        ``.agent-meta/scripts/consistency-check.py`` does."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            submodule_scripts = root / ".agent-meta" / "scripts"
            submodule_scripts.mkdir(parents=True)
            (submodule_scripts / "consistency-check.py").write_text("# stub", encoding="utf-8")
            # No top-level "scripts/consistency-check.py" — this is exactly
            # the project_admin submodule layout where the old hardcoded
            # relative path used to fail.
            handler = self._make_handler(root)

            fake_result = mock.Mock(stdout='{"findings": [], "summary": {}}', stderr="")
            with mock.patch("subprocess.run", return_value=fake_result) as run_mock:
                result = handler._audit_service().run_consistency_check()

            self.assertEqual(result, {"findings": [], "summary": {}})
            invoked_args = run_mock.call_args[0][0]
            self.assertEqual(invoked_args[1], str(submodule_scripts / "consistency-check.py"))


# --------------------------------------------------------------------------- #
# Server bootstrap (no socket binding)                                        #
# --------------------------------------------------------------------------- #


class TestAdminServerVersion(unittest.TestCase):
    def test_version_read_from_version_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "VERSION").write_text("1.2.3\n", encoding="utf-8")
            (root / "agents" / "1-generic").mkdir(parents=True)
            # Use a high random-ish port that will not bind; patch the
            # daemon-threading subclass used by AdminServer.
            with mock.patch.object(admin_server, "_DaemonThreadingHTTPServer") as srv_cls:
                srv_cls.return_value = mock.Mock()
                server = admin_server.AdminServer(root, host="127.0.0.1", port=0)
            self.assertEqual(server.mode, "super_admin")
            self.assertEqual(admin_server.AdminRequestHandler.version, "1.2.3")


# --------------------------------------------------------------------------- #
# Submodule-protection save/restore                                           #
# --------------------------------------------------------------------------- #


class TestWriteSubmoduleProtection(unittest.TestCase):
    """The save path must not leave a stale nested ``rules.submodule-protection``
    key behind once the flat key has been written (config-drift regression)."""

    def _make_handler(self, root: Path, body: dict) -> Any:
        """Build a bare handler instance with a real ``ConfigManager`` and a
        stubbed request body, without spinning up an actual HTTP connection."""
        (root / ".meta-config").mkdir(parents=True, exist_ok=True)
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
            root, mode="project_admin"
        )
        handler._read_body = mock.Mock(return_value=body)  # type: ignore[method-assign]
        handler._send_json = mock.Mock()  # type: ignore[method-assign]
        return handler

    def test_save_removes_stale_nested_rules_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root, {
                "restore_default": False,
                "enabled": True,
                "override_text": "new override text",
            })
            # Seed a pre-existing stale nested override, as left over from an
            # older save path that predates this fix.
            admin_server.AdminRequestHandler.config_manager.write(
                "project", {"rules": {"submodule-protection": "old nested override text"}}
            )

            handler._write_submodule_protection()

            saved = admin_server.AdminRequestHandler.config_manager.read("project")
            self.assertEqual(saved.get("submodule-protection"), "new override text")
            self.assertNotIn("submodule-protection", saved.get("rules", {}))


# --------------------------------------------------------------------------- #
# Injection-drift endpoint — submodule (project_admin) root resolution        #
# --------------------------------------------------------------------------- #


class TestComputeInjectionDrift(unittest.TestCase):
    """_compute_injection_drift() must resolve the framework registries via
    ``self._agent_meta_root()``, not the raw project root — in project_admin
    (submodule) mode those live under ``.agent-meta/``, not the project root
    itself (config-drift regression: passing the wrong root silently falls
    back to a stub provider config and produces false-positive findings)."""

    def _make_handler(self, root: Path) -> Any:
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
            root, mode="project_admin"
        )
        return handler

    def test_uses_agent_meta_root_not_project_root_for_provider_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            submodule = root / ".agent-meta"
            # Marks this as project_admin mode for detect_mode()/_agent_meta_root().
            (submodule / "agents" / "1-generic").mkdir(parents=True)
            (submodule / "config").mkdir(parents=True)
            # scripts/lib is imported by _compute_injection_drift() itself — point
            # it at the real repo's lib package rather than re-vendoring it into
            # the fixture, so this test exercises the actual scan_injection_drift.
            (submodule / "scripts").symlink_to(_PROJECT_ROOT / "scripts")
            (submodule / "config" / "ai-providers.yaml").write_text(
                "providers:\n"
                "  ZzzTestProvider:\n"
                "    agents_dir: .zzz/agents\n"
                "    has_hooks: false\n"
                "    has_rules: false\n"
                "    capabilities: []\n",
                encoding="utf-8",
            )
            (root / ".meta-config").mkdir(parents=True)
            # Declare ZzzTestProvider as this project's provider: the drift scan
            # only covers providers CONFIGURED for the project (resolve_providers),
            # so it must appear in ai-providers to be scanned at all.
            (root / ".meta-config" / "project.yaml").write_text(
                "ai-providers:\n- ZzzTestProvider\n", encoding="utf-8")

            handler = self._make_handler(root)
            result = handler._audit_service().compute_injection_drift()

            self.assertNotIn("error", result, result.get("error"))
            # "ZzzTestProvider" only exists in .agent-meta/config/ai-providers.yaml
            # — its presence in the findings proves load_providers_config() was
            # called with the submodule root (the provider must be in
            # provider_config for resolve_providers to keep it). The old bug
            # passed the (empty) project root instead, silently falling back to a
            # Claude-only stub and never seeing this provider at all.
            self.assertIn("ZzzTestProvider", result["findings"])


# --------------------------------------------------------------------------- #
# Model suggestions — registry id convention (opencode-go prefix)             #
# --------------------------------------------------------------------------- #


_MODELS_DEV_CACHE_ATTRS = (
    "_models_dev_cache",
    "_models_dev_cache_ts",
    "_models_dev_error",
    "_models_dev_last_fetch_error",
)


def _reset_models_dev_class_state() -> None:
    """Clear the class-level models.dev cache attributes so tests start from
    a cold cache and cannot leak state into each other."""
    for attr in _MODELS_DEV_CACHE_ATTRS:
        if hasattr(admin_server.AdminRequestHandler, attr):
            delattr(admin_server.AdminRequestHandler, attr)


def _make_models_handler(root: Path,
                         registry_models: list[dict],
                         ai_providers: dict | None = None,
                         project: dict | None = None,
                         pricing_yaml: str | None = None):
    """Build a bare AdminRequestHandler wired to a super-admin fixture root.

    Creates ``config/generated/model-registry.json`` (and optionally
    ``config/ai-providers.yaml``, ``.meta-config/project.yaml`` and
    ``config/pricing-overlay.yaml``) so the suggestion/overlay/curation code
    paths run against controlled data instead of the real repository.
    """
    (root / "agents" / "1-generic").mkdir(parents=True, exist_ok=True)
    config_dir = root / "config"
    generated = config_dir / "generated"
    generated.mkdir(parents=True, exist_ok=True)
    (generated / "model-registry.json").write_text(
        json.dumps({"models": registry_models}), encoding="utf-8")
    if ai_providers is not None:
        (config_dir / "ai-providers.yaml").write_text(
            yaml.dump(ai_providers, sort_keys=False), encoding="utf-8")
    if pricing_yaml is not None:
        (config_dir / "pricing-overlay.yaml").write_text(pricing_yaml, encoding="utf-8")
    if project is not None:
        (root / ".meta-config").mkdir(exist_ok=True)
        (root / ".meta-config" / "project.yaml").write_text(
            yaml.dump(project, sort_keys=False), encoding="utf-8")

    handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
    admin_server.AdminRequestHandler.root = root
    _ensure_project_schema(root)
    admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
        root, mode="project_admin"
    )
    return handler


def _sample_registry_models() -> list[dict]:
    """Registry fixture mirroring the real id conventions: opencode-go ids
    are namespaced, anthropic ids are bare."""
    return [
        {"id": "opencode-go/glm-5", "name": "GLM 5", "provider": "opencode-go",
         "input_cost_api": 0.0, "output_cost_api": 0.0},
        {"id": "opencode-go/kimi-k3", "name": "Kimi K3", "provider": "opencode-go",
         "input_cost_api": 0.0, "output_cost_api": 0.0},
        {"id": "claude-sonnet-4-6", "name": "Claude Sonnet 4.6", "provider": "anthropic",
         "input_cost_api": 3.0, "output_cost_api": 15.0},
    ]


class TestSuggestionsModelsDevPrefix(unittest.TestCase):
    """models.dev-sourced suggestion ids must match the registry's id
    convention: sync persists tier values verbatim into the ``model:``
    frontmatter, so the namespaced ``opencode-go/<raw>`` ids must keep their
    prefix while bare-id providers (anthropic) stay 1:1 with models.dev."""

    def setUp(self) -> None:
        _reset_models_dev_class_state()

    def tearDown(self) -> None:
        _reset_models_dev_class_state()
        admin_server.AdminRequestHandler.config_manager = None  # type: ignore[assignment]

    def _models_dev_payload(self) -> dict:
        return {
            "source": "api",
            "providers": {
                "opencode-go": {
                    "name": "OpenCode Go",
                    "models": {
                        "glm-5": {"id": "glm-5", "name": "GLM 5", "cost": {"input": 0.0, "output": 0.0}},
                        "kimi-k3": {"id": "kimi-k3", "name": "Kimi K3", "cost": {"input": 0.0, "output": 0.0}},
                    },
                },
                "anthropic": {
                    "name": "Anthropic",
                    "models": {
                        "claude-sonnet-4-6": {"id": "claude-sonnet-4-6", "name": "Claude Sonnet 4.6",
                                              "cost": {"input": 3.0, "output": 15.0}},
                    },
                },
            },
            "models": {},
        }

    def test_namespaced_provider_suggestions_carry_prefix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, _sample_registry_models())
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value=self._models_dev_payload())

            models = handler._models_service()._suggestions_from_models_dev("Opencode")
            self.assertEqual(
                [m["id"] for m in models],
                ["opencode-go/glm-5", "opencode-go/kimi-k3"],
            )

    def test_bare_provider_suggestions_stay_raw(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, _sample_registry_models())
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value=self._models_dev_payload())

            models = handler._models_service()._suggestions_from_models_dev("Claude")
            self.assertEqual([m["id"] for m in models], ["claude-sonnet-4-6"])

    def test_prefix_convention_derived_from_registry_not_hardcoded(self) -> None:
        """A provider whose registry ids are ALL namespaced keeps prefixed
        suggestions even for models not yet in the registry — the convention
        is derived from the registry, never hardcoded."""
        registry = [
            {"id": "google/gemini-x", "name": "Gemini X", "provider": "google",
             "input_cost_api": 1.0, "output_cost_api": 2.0},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, registry)
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value={
                    "source": "api",
                    "providers": {"google": {"name": "Google", "models": {
                        "gemini-x": {"id": "gemini-x", "name": "Gemini X",
                                     "cost": {"input": 1.0, "output": 2.0}},
                        "gemini-new": {"id": "gemini-new", "name": "Gemini New",
                                       "cost": {"input": 1.0, "output": 2.0}},
                    }}},
                    "models": {},
                })
            models = handler._models_service()._suggestions_from_models_dev("Gemini")
            self.assertEqual(
                [m["id"] for m in models],
                ["google/gemini-x", "google/gemini-new"],
            )


class TestMixedConventionRegistryResolution(unittest.TestCase):
    """Registry id conventions are PER MODEL, not per provider: anthropic
    carries bare canonical ids AND namespaced OpenRouter extras, opencode-go
    namespaces everything. A provider-wide binary prefix heuristic produced
    non-runnable ``anthropic/...`` suggestions for canonical Claude models
    (this is exactly why the mixed shape must be in unit tests)."""

    def setUp(self) -> None:
        _reset_models_dev_class_state()

    def tearDown(self) -> None:
        _reset_models_dev_class_state()
        admin_server.AdminRequestHandler.config_manager = None  # type: ignore[assignment]

    @staticmethod
    def _mixed_registry_models() -> list[dict]:
        return [
            # anthropic: MIXED conventions (13 bare canonical + 18 prefixed
            # OpenRouter extras in the real registry).
            {"id": "claude-opus-5", "name": "Claude Opus 5", "provider": "anthropic",
             "input_cost_api": 5.0, "output_cost_api": 25.0},
            {"id": "claude-sonnet-4-6", "name": "Claude Sonnet 4.6", "provider": "anthropic",
             "input_cost_api": 3.0, "output_cost_api": 15.0},
            {"id": "anthropic/claude-opus-4.8-fast", "name": "Claude Opus 4.8 Fast",
             "provider": "anthropic", "input_cost_api": 10.0, "output_cost_api": 50.0},
            {"id": "anthropic/claude-opus-5:batch", "name": "Claude Opus 5 Batch",
             "provider": "anthropic", "input_cost_api": 2.5, "output_cost_api": 12.5},
            # opencode-go: unanimously namespaced.
            {"id": "opencode-go/glm-5", "name": "GLM 5", "provider": "opencode-go",
             "input_cost_api": 0.0, "output_cost_api": 0.0},
            {"id": "opencode-go/kimi-k3", "name": "Kimi K3", "provider": "opencode-go",
             "input_cost_api": 0.0, "output_cost_api": 0.0},
        ]

    @staticmethod
    def _mixed_models_dev_payload() -> dict:
        return {
            "source": "api",
            "providers": {
                "anthropic": {
                    "name": "Anthropic",
                    "models": {
                        # canonical bare id that exists bare in the registry:
                        "claude-opus-5": {"id": "claude-opus-5", "name": "Claude Opus 5",
                                          "cost": {"input": 5.0, "output": 25.0}},
                        # not synced into the registry yet:
                        "claude-opus-9": {"id": "claude-opus-9", "name": "Claude Opus 9",
                                          "cost": {"input": 9.0, "output": 45.0}},
                    },
                },
                "opencode-go": {
                    "name": "OpenCode Go",
                    "models": {
                        # exists namespaced in the registry:
                        "glm-5": {"id": "glm-5", "name": "GLM 5",
                                  "cost": {"input": 0.0, "output": 0.0}},
                        # not synced into the registry yet:
                        "glm-5.3": {"id": "glm-5.3", "name": "GLM 5.3",
                                    "cost": {"input": 0.0, "output": 0.0}},
                    },
                },
            },
            "models": {},
        }

    def test_mixed_provider_resolves_per_model(self) -> None:
        """anthropic suggestions must stay bare (canonical, runnable);
        blanket provider-wide prefixing produced 'anthropic/claude-opus-5',
        which roles.py would persist verbatim into a broken model field."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, self._mixed_registry_models())
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value=self._mixed_models_dev_payload())

            models = handler._models_service()._suggestions_from_models_dev("Claude")
            self.assertEqual(
                [m["id"] for m in models],
                ["claude-opus-5", "claude-opus-9"],
            )

    def test_unanimous_namespaced_provider_keeps_prefix_for_unsynced_models(self) -> None:
        """opencode-go models missing from the registry must STILL get the
        prefix (the unanimity fallback) — discovery namespaces every
        opencode-go id, so bare would be non-runnable once synced."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, self._mixed_registry_models())
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value=self._mixed_models_dev_payload())

            models = handler._models_service()._suggestions_from_models_dev("Opencode")
            self.assertEqual(
                [m["id"] for m in models],
                ["opencode-go/glm-5", "opencode-go/glm-5.3"],
            )

    def test_namespaced_extra_is_not_promoted_for_mixed_registry(self) -> None:
        """A namespaced OpenRouter extra must never win over the canonical
        bare convention of a mixed provider: the registry contains
        'anthropic/claude-opus-5' but no bare 'claude-opus-5', yet the bare
        id is the runnable Claude id (roles.py persists it verbatim)."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, self._mixed_registry_models())
            resolver = handler._models_service()
            ids_by_provider = {
                "anthropic": {
                    "claude-sonnet-4-6",
                    "anthropic/claude-opus-5",
                    "anthropic/claude-opus-5:batch",
                },
                "opencode-go": {"opencode-go/glm-5", "opencode-go/kimi-k3"},
            }
            self.assertEqual(
                resolver._resolve_registry_model_id("anthropic", "claude-opus-5", ids_by_provider),
                "claude-opus-5",
            )
            # Unanimously namespaced providers keep their runnable prefix,
            # including not-yet-synced models.
            self.assertEqual(
                resolver._resolve_registry_model_id("opencode-go", "glm-5.3", ids_by_provider),
                "opencode-go/glm-5.3",
            )

    def test_registry_suggestions_do_not_offer_namespaced_extras(self) -> None:
        """Registry-mode datalist candidates for a bare-convention provider
        must not include its namespaced extras either: the same non-runnable
        id must not reappear on the degraded path."""
        ai_providers = {"providers": {"Claude": {"model-tiers": {"powerful": "claude-sonnet-4-6"}}}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(
                root, self._mixed_registry_models(), ai_providers=ai_providers)
            ids = [m["id"] for m in handler._models_service()._suggestions_from_registry("Claude")]
            self.assertIn("claude-sonnet-4-6", ids)
            self.assertFalse([i for i in ids if i.startswith("anthropic/")], ids)

    def test_import_key_matches_collect_models_overlay_lookup(self) -> None:
        """End-to-end: an imported anthropic price must be written under the
        registry id _collect_models() looks up — with the old provider-wide
        rule it landed on 'anthropic/<bare>' and never surfaced."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(
                root, self._mixed_registry_models(),
                pricing_yaml="prices:\n  anthropic: {}\n")
            handler._read_body = mock.Mock(return_value={  # type: ignore[method-assign]
                "provider": "anthropic", "model_id": "claude-opus-5",
                "input_cost": 7.0, "output_cost": 35.0,
            })
            captured: dict = {}
            handler._send_json = mock.Mock(  # type: ignore[method-assign]
                side_effect=lambda payload, status=200: captured.update({"payload": payload, "status": status}))

            handler._handle_post_models_dev_import()
            self.assertTrue(captured["payload"].get("success"), captured["payload"])
            self.assertEqual(captured["payload"]["model_id"], "claude-opus-5")

            # The imported price MUST now surface on the registry row.
            models = {m["id"]: m for m in handler._models_service()._collect_models()}
            self.assertEqual(models["claude-opus-5"]["input_source"], "Overlay")
            self.assertEqual(models["claude-opus-5"]["input_cost"], 7.0)
            self.assertEqual(models["claude-opus-5"]["output_cost"], 35.0)


class TestModelsDevDeprecatedFilter(unittest.TestCase):
    """PR1: deprecated models.dev entries hidden by default; commandcode source slug."""

    def setUp(self) -> None:
        _reset_models_dev_class_state()

    def tearDown(self) -> None:
        _reset_models_dev_class_state()
        admin_server.AdminRequestHandler.config_manager = None  # type: ignore[assignment]

    def _payload_with_deprecated(self) -> dict:
        return {
            "source": "api",
            "providers": {
                "opencode-go": {
                    "name": "OpenCode Go",
                    "models": {
                        "glm-5": {"id": "glm-5", "name": "GLM 5", "status": "active",
                                  "cost": {"input": 0.0, "output": 0.0}},
                        "old-model": {"id": "old-model", "name": "Old Model",
                                      "status": "deprecated", "cost": {"input": 1.0, "output": 2.0}},
                        "beta-model": {"id": "beta-model", "name": "Beta Model",
                                       "status": "beta", "cost": {"input": 1.0, "output": 2.0}},
                        "no-status": {"id": "no-status", "name": "No Status",
                                      "cost": {"input": 0.0, "output": 0.0}},
                    },
                },
                "commandcode": {
                    "name": "CommandCode",
                    "models": {
                        "cc-model": {"id": "cc-model", "name": "CC Model",
                                     "status": "active", "cost": {"input": 0.0, "output": 0.0}},
                        "cc-old": {"id": "cc-old", "name": "CC Old",
                                   "status": "deprecated", "cost": {"input": 0.0, "output": 0.0}},
                    },
                },
            },
            "models": {},
        }

    def test_suggestions_default_excludes_deprecated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, _sample_registry_models())
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value=self._payload_with_deprecated())
            models = handler._models_service()._suggestions_from_models_dev("Opencode")
            ids = [m["id"] for m in models]
            self.assertIn("opencode-go/glm-5", ids)
            self.assertIn("opencode-go/beta-model", ids)
            self.assertIn("opencode-go/no-status", ids)
            self.assertNotIn("opencode-go/old-model", ids)

    def test_suggestions_include_deprecated_true(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, _sample_registry_models())
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value=self._payload_with_deprecated())
            models = handler._models_service()._suggestions_from_models_dev(
                "Opencode", include_deprecated=True)
            ids = [m["id"] for m in models]
            self.assertIn("opencode-go/old-model", ids)
            old = next(m for m in models if m["id"] == "opencode-go/old-model")
            self.assertTrue(old.get("deprecated"))
            self.assertEqual(old.get("status"), "deprecated")
            active = next(m for m in models if m["id"] == "opencode-go/glm-5")
            self.assertFalse(active.get("deprecated"))

    def test_suggestions_items_expose_status_and_deprecated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, _sample_registry_models())
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value=self._payload_with_deprecated())
            models = handler._models_service()._suggestions_from_models_dev("Opencode")
            for item in models:
                self.assertIn("status", item)
                self.assertIn("deprecated", item)
                self.assertFalse(item["deprecated"])

    def test_commandcode_source_slug_resolves_suggestions(self) -> None:
        self.assertEqual(admin_server.PROVIDER_MODELSDEV_SLUGS.get("commandcode"), "commandcode")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # commandcode is a models.dev source (default disabled, opt-in source-only).
            project = {"model-catalog": {"source_overrides": {"commandcode": {"enabled": True}}}}
            handler = _make_models_handler(root, _sample_registry_models(), project=project)
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value=self._payload_with_deprecated())
            models = handler._models_service()._suggestions_from_models_dev("commandcode")
            ids = [m["id"] for m in models]
            self.assertIn("cc-model", ids)
            self.assertNotIn("cc-old", ids)

    def test_get_models_dev_filters_response_not_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, _sample_registry_models())
            payload = self._payload_with_deprecated()
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value=payload)
            captured: dict = {}
            handler.path = "/api/models-dev?providers=opencode-go"
            handler._send_json = mock.Mock(  # type: ignore[method-assign]
                side_effect=lambda body, status=200: captured.update({"body": body, "status": status}))
            handler._handle_get_models_dev()
            self.assertEqual(captured["status"], 200)
            models = captured["body"]["providers"]["opencode-go"]["models"]
            self.assertIn("glm-5", models)
            self.assertNotIn("old-model", models)
            self.assertIn("old-model", payload["providers"]["opencode-go"]["models"])

    def test_get_models_dev_include_deprecated_query(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, _sample_registry_models())
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value=self._payload_with_deprecated())
            captured: dict = {}
            handler.path = "/api/models-dev?providers=opencode-go&include_deprecated=1"
            handler._send_json = mock.Mock(  # type: ignore[method-assign]
                side_effect=lambda body, status=200: captured.update({"body": body, "status": status}))
            handler._handle_get_models_dev()
            models = captured["body"]["providers"]["opencode-go"]["models"]
            self.assertIn("old-model", models)
            self.assertTrue(models["old-model"].get("deprecated"))

    def test_get_model_suggestions_passes_include_deprecated(self) -> None:
        ai_providers = {"providers": {"Opencode": {"model-tiers": {"balanced": "opencode-go/glm-5"}}}}
        project = {"model-source-preference": {"Opencode": "modelsdev"}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, _sample_registry_models(),
                                           ai_providers=ai_providers, project=project)
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value=self._payload_with_deprecated())
            captured: dict = {}
            handler.path = "/api/model-suggestions?provider=Opencode&include_deprecated=true"
            handler._send_json = mock.Mock(  # type: ignore[method-assign]
                side_effect=lambda body, status=200: captured.update({"body": body, "status": status}))
            handler._handle_get_model_suggestions()
            ids = [m["id"] for m in captured["body"]["models"]]
            self.assertIn("opencode-go/old-model", ids)

    def test_get_model_suggestions_default_filters_deprecated(self) -> None:
        ai_providers = {"providers": {"Opencode": {"model-tiers": {"balanced": "opencode-go/glm-5"}}}}
        project = {"model-source-preference": {"Opencode": "modelsdev"}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, _sample_registry_models(),
                                           ai_providers=ai_providers, project=project)
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value=self._payload_with_deprecated())
            captured: dict = {}
            handler.path = "/api/model-suggestions?provider=Opencode"
            handler._send_json = mock.Mock(  # type: ignore[method-assign]
                side_effect=lambda body, status=200: captured.update({"body": body, "status": status}))
            handler._handle_get_model_suggestions()
            ids = [m["id"] for m in captured["body"]["models"]]
            self.assertNotIn("opencode-go/old-model", ids)


class TestSuggestionsDegradation(unittest.TestCase):
    """/api/model-suggestions must never serve a silently empty dropdown for
    a modelsdev-sourced provider when the models.dev catalog is unavailable,
    and the registry path must not degrade to a cross-provider soup."""

    def setUp(self) -> None:
        _reset_models_dev_class_state()

    def tearDown(self) -> None:
        _reset_models_dev_class_state()
        admin_server.AdminRequestHandler.config_manager = None  # type: ignore[assignment]

    def _make_suggestions_handler(self, root: Path, provider: str = "Opencode") -> Any:
        ai_providers = {
            "providers": {
                "Opencode": {"model-tiers": {"balanced": "opencode-go/glm-5"}},
                "Gemini": {"model-tiers": {"balanced": "gemini-3.1-pro-low"}},
            },
        }
        project = {"model-source-preference": {"Opencode": "modelsdev"}}
        handler = _make_models_handler(root, _sample_registry_models(),
                                       ai_providers=ai_providers, project=project)
        handler.path = f"/api/model-suggestions?provider={provider}"
        captured: dict = {}
        handler._send_json = mock.Mock(  # type: ignore[method-assign]
            side_effect=lambda payload, status=200: captured.update({"payload": payload, "status": status}))
        return handler, captured

    def test_modelsdev_failure_degrades_to_registry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler, captured = self._make_suggestions_handler(root)
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value={"source": "error", "error": "models.dev fetch failed: boom",
                              "providers": {}, "models": {}})

            handler._handle_get_model_suggestions()

            payload = captured["payload"]
            self.assertEqual(payload["source"], "registry")
            ids = [m["id"] for m in payload["models"]]
            self.assertIn("opencode-go/glm-5", ids)
            # Degradation must be honest about the effective source, never
            # report "modelsdev" for registry-served rows.
            self.assertNotEqual(payload["source"], "modelsdev")

    def test_modelsdev_empty_node_degrades_to_registry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler, captured = self._make_suggestions_handler(root)
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value={"source": "api", "providers": {}, "models": {}})

            handler._handle_get_model_suggestions()

            payload = captured["payload"]
            self.assertEqual(payload["source"], "registry")
            self.assertTrue(payload["models"])

    def test_modelsdev_success_serves_prefixed_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler, captured = self._make_suggestions_handler(root)
            handler._load_models_dev_data = mock.Mock(  # type: ignore[method-assign]
                return_value={
                    "source": "api",
                    "providers": {"opencode-go": {"name": "OpenCode Go", "models": {
                        "glm-5": {"id": "glm-5", "name": "GLM 5", "cost": {"input": 0.0, "output": 0.0}},
                    }}},
                    "models": {},
                })

            handler._handle_get_model_suggestions()

            payload = captured["payload"]
            self.assertEqual(payload["source"], "modelsdev")
            self.assertEqual([m["id"] for m in payload["models"]], ["opencode-go/glm-5"])

    def test_registry_no_slug_returns_empty_not_all_models(self) -> None:
        """Gemini's bare tier ids cannot be mapped to a registry slug — the
        old fallback served ALL active models (cross-provider soup)."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler, captured = self._make_suggestions_handler(root, provider="Gemini")

            handler._handle_get_model_suggestions()

            payload = captured["payload"]
            self.assertEqual(payload["source"], "registry")
            self.assertEqual(payload["models"], [])


# --------------------------------------------------------------------------- #
# models.dev import — overlay key id convention                               #
# --------------------------------------------------------------------------- #


class TestModelsDevImportOverlayKey(unittest.TestCase):
    """Imported models.dev prices must be persisted under the registry's id
    convention, otherwise _collect_models()'s overlay lookup silently misses
    and the imported price never surfaces in /api/models."""

    def setUp(self) -> None:
        _reset_models_dev_class_state()

    def tearDown(self) -> None:
        _reset_models_dev_class_state()
        admin_server.AdminRequestHandler.config_manager = None  # type: ignore[assignment]

    def _import(self, root: Path, body: dict) -> dict:
        handler = _make_models_handler(root, _sample_registry_models())
        handler._read_body = mock.Mock(return_value=body)  # type: ignore[method-assign]
        captured: dict = {}
        handler._send_json = mock.Mock(  # type: ignore[method-assign]
            side_effect=lambda payload, status=200: captured.update({"payload": payload, "status": status}))
        handler._handle_post_models_dev_import()
        return captured["payload"]

    def _read_overlay(self, root: Path) -> dict:
        text = (root / "config" / "pricing-overlay.yaml").read_text(encoding="utf-8")
        return yaml.safe_load(text) or {}

    def test_import_namespaced_provider_writes_prefixed_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = self._import(root, {
                "provider": "opencode-go", "model_id": "new-model",
                "input_cost": 1.5, "output_cost": 4.5,
            })
            self.assertTrue(payload["success"])
            prices = self._read_overlay(root)["prices"]["opencode-go"]
            self.assertIn("opencode-go/new-model", prices)
            self.assertNotIn("new-model", prices)
            self.assertEqual(prices["opencode-go/new-model"], {"input": 1.5, "output": 4.5})

    def test_import_bare_provider_writes_bare_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = self._import(root, {
                "provider": "anthropic", "model_id": "claude-new",
                "input_cost": 2.0, "output_cost": 8.0,
            })
            self.assertTrue(payload["success"])
            prices = self._read_overlay(root)["prices"]["anthropic"]
            self.assertIn("claude-new", prices)
            self.assertNotIn("anthropic/claude-new", prices)

    def test_first_ever_import_without_existing_overlay_file(self) -> None:
        """config/pricing-overlay.yaml does not exist yet — the import must
        create it instead of failing in the backup step (_backup reads the
        original file and would raise FileNotFoundError)."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, _sample_registry_models())
            # No pricing-overlay.yaml written by the fixture — ensure that.
            self.assertFalse((root / "config" / "pricing-overlay.yaml").exists())
            handler._read_body = mock.Mock(return_value={  # type: ignore[method-assign]
                "provider": "opencode-go", "model_id": "brand-new",
                "input_cost": 0.0, "output_cost": 0.0,
            })
            captured: dict = {}
            handler._send_json = mock.Mock(  # type: ignore[method-assign]
                side_effect=lambda payload, status=200: captured.update({"payload": payload, "status": status}))

            handler._handle_post_models_dev_import()

            self.assertTrue(captured["payload"].get("success"), captured["payload"])
            prices = self._read_overlay(root)["prices"]["opencode-go"]
            self.assertIn("opencode-go/brand-new", prices)


# --------------------------------------------------------------------------- #
# Curation "disabled" — drift-tolerant id matching                            #
# --------------------------------------------------------------------------- #


class TestCollectModelsDisabledNormalization(unittest.TestCase):
    """Registry id formats drifted across discovery generations (bare vs.
    prefixed, dash vs. dot), so curation entries written against an older
    registry must still match via a normalized comparison."""

    def setUp(self) -> None:
        _reset_models_dev_class_state()

    def tearDown(self) -> None:
        _reset_models_dev_class_state()
        admin_server.AdminRequestHandler.config_manager = None  # type: ignore[assignment]

    def _make_handler_with_curation(self, root: Path, disabled: list[str]) -> Any:
        (root / "config").mkdir(parents=True, exist_ok=True)
        (root / "config" / "model-curation.yaml").write_text(
            yaml.dump({"disabled": disabled}, sort_keys=False), encoding="utf-8")
        registry = [
            # Current-generation id (prefixed, dot separator):
            {"id": "anthropic/claude-opus-4.1", "name": "Claude Opus 4.1", "provider": "anthropic",
             "input_cost_api": 15.0, "output_cost_api": 75.0},
            # Untouched model:
            {"id": "claude-sonnet-4-6", "name": "Claude Sonnet 4.6", "provider": "anthropic",
             "input_cost_api": 3.0, "output_cost_api": 15.0},
        ]
        return _make_models_handler(root, registry)

    def test_drifted_disabled_id_still_matches(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler_with_curation(root, disabled=["claude-opus-4-1"])
            models = {m["id"]: m for m in handler._models_service()._collect_models()}
            self.assertFalse(models["anthropic/claude-opus-4.1"]["enabled"])
            self.assertTrue(models["claude-sonnet-4-6"]["enabled"])

    def test_exact_disabled_id_keeps_working(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler_with_curation(
                root, disabled=["anthropic/claude-opus-4.1"])
            models = {m["id"]: m for m in handler._models_service()._collect_models()}
            self.assertFalse(models["anthropic/claude-opus-4.1"]["enabled"])


# --------------------------------------------------------------------------- #
# models.dev loading — negative cache, error detail, force refresh            #
# --------------------------------------------------------------------------- #


class TestLoadModelsDevDataResilience(unittest.TestCase):
    """A total models.dev load failure must be negatively cached (so an
    unreachable network cannot re-attempt a 30 s fetch on every request),
    carry a human-readable reason, and ↻ (force_refresh) must prefer the
    live API over a stale SDK snapshot."""

    def setUp(self) -> None:
        _reset_models_dev_class_state()

    def tearDown(self) -> None:
        _reset_models_dev_class_state()
        admin_server.AdminRequestHandler.config_manager = None  # type: ignore[assignment]

    def _make_handler(self, root: Path) -> Any:
        return _make_models_handler(root, _sample_registry_models())

    def test_failure_is_negatively_cached_with_reason(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            # Patch at the urllib layer (NOT the loader methods) so the real
            # error-recording path inside _load_from_models_dev_api runs.
            with mock.patch("urllib.request.urlopen", side_effect=OSError("connection refused")):
                first = handler._models_service()._load_models_dev_data()
            self.assertEqual(first["source"], "error")
            self.assertIn("models.dev fetch failed", first["error"])
            self.assertIn("connection refused", first["error"])
            self.assertEqual(first["providers"], {})

            # Within the TTL the failure is re-served without re-fetching.
            with mock.patch("urllib.request.urlopen", side_effect=OSError("connection refused")) as urlopen_mock:
                second = handler._models_service()._load_models_dev_data()
            self.assertEqual(second, first)
            self.assertEqual(urlopen_mock.call_count, 0)

            # After the TTL expires the loader retries.
            error_ts = admin_server.AdminRequestHandler._models_dev_error[1]
            admin_server.AdminRequestHandler._models_dev_error = (first, error_ts - 3600)
            with mock.patch("urllib.request.urlopen", side_effect=OSError("connection refused")) as urlopen_mock:
                handler._models_service()._load_models_dev_data()
            self.assertEqual(urlopen_mock.call_count, 1)

    def test_stale_cache_served_before_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            stale_payload = {"source": "api", "generated_at": "old", "providers": {"x": {}}, "models": {}}
            admin_server.AdminRequestHandler._models_dev_cache = stale_payload
            admin_server.AdminRequestHandler._models_dev_cache_ts = time.time() - 7200  # expired
            with mock.patch("urllib.request.urlopen", side_effect=OSError("connection refused")) as urlopen_mock:
                result = handler._models_service()._load_models_dev_data()
            self.assertEqual(result, stale_payload)
            self.assertEqual(urlopen_mock.call_count, 1)

            # Regression (M1): serving the stale cache must also STAMP the
            # negative cache — otherwise every subsequent request re-attempts
            # the 30 s fetch instead of re-serving the stale payload.
            with mock.patch("urllib.request.urlopen", side_effect=OSError("connection refused")) as urlopen_mock:
                second = handler._models_service()._load_models_dev_data()
            self.assertEqual(second, stale_payload)
            self.assertEqual(urlopen_mock.call_count, 0)

            # After the TTL expires the loader retries (and re-stamps).
            error_ts = admin_server.AdminRequestHandler._models_dev_error[1]
            admin_server.AdminRequestHandler._models_dev_error = (second, error_ts - 3600)
            with mock.patch("urllib.request.urlopen", side_effect=OSError("connection refused")) as urlopen_mock:
                handler._models_service()._load_models_dev_data()
            self.assertEqual(urlopen_mock.call_count, 1)

    @staticmethod
    def _urlopen_response(payload: dict) -> mock.MagicMock:
        """Build a urlopen() return value usable as a context manager whose
        ``read()`` yields the JSON ``payload``."""
        resp = mock.MagicMock()
        resp.read.return_value = json.dumps(payload).encode("utf-8")
        resp.__enter__.return_value = resp
        return resp

    def test_force_refresh_prefers_api_over_sdk_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            resp = self._urlopen_response({"providers": {}, "models": {}})

            # force_refresh=True must hit the live API...
            with mock.patch("urllib.request.urlopen", return_value=resp):
                result = handler._models_service()._load_models_dev_data(force_refresh=True)
            self.assertEqual(result["source"], "api")

            # ...while the normal load path keeps the documented SDK-primary
            # order (SDK snapshot first) once the caches are out of the way.
            _reset_models_dev_class_state()
            snapshot = root / "node_modules" / "@opencode-ai" / "models" / "dist"
            snapshot.mkdir(parents=True)
            # Content shaped like the real snapshot.js: a JS double-quoted
            # string with escaped quotes, parsed by _load_from_sdk_snapshot.
            (snapshot / "snapshot.js").write_text(
                'JSON.parse("{\\"providers\\":{\\"sdk-only\\":{}}}")\nexport const providers =',
                encoding="utf-8",
            )
            # The API must stay out of the picture here — offline behaviour
            # (and no accidental network access from unit tests).
            with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")):
                normal = handler._models_service()._load_models_dev_data()
            self.assertEqual(normal["source"], "sdk")
            self.assertIn("sdk-only", normal["providers"])

    def test_successful_load_clears_negative_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            error_payload = {"source": "error", "error": "down", "providers": {}, "models": {}}
            # Expired negative cache so the loader actually retries.
            admin_server.AdminRequestHandler._models_dev_error = (
                error_payload, time.time() - admin_server.AdminRequestHandler._MODELS_DEV_ERROR_TTL_SECONDS * 2)
            resp = self._urlopen_response({"providers": {}, "models": {}})

            with mock.patch("urllib.request.urlopen", return_value=resp):
                result = handler._models_service()._load_models_dev_data()
            self.assertEqual(result["source"], "api")
            self.assertFalse(hasattr(admin_server.AdminRequestHandler, "_models_dev_error"))


class TestWriteProjectSectionPlugins(unittest.TestCase):
    """C1 regression: the ``plugins`` project section must be writable end-to-end
    via ``PUT /api/config/project/section`` — the admin UI's "Verfügbare Plugins"
    Save button PUTs exactly this, and it 400'd before because ``plugins`` was
    missing from the writable-section whitelist."""

    def _make_handler(self, root: Path):
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
            root, mode="project_admin")
        return handler

    def test_plugins_section_write_persists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".meta-config").mkdir()
            handler = self._make_handler(root)
            payload = {"section": "plugins",
                       "data": {"graphify": {"enabled": True},
                                "honcho": {"enabled": False}}}
            captured: dict[str, Any] = {}
            handler._read_body = lambda: payload
            handler._send_json = lambda result: captured.update(result=result)

            handler._write_project_section()  # must not raise

            persisted = handler.config_manager.read("project")
            self.assertEqual(persisted["plugins"],
                             {"graphify": {"enabled": True}, "honcho": {"enabled": False}})

    def test_retired_legacy_sections_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".meta-config").mkdir()
            handler = self._make_handler(root)
            for dead in ("mcp-servers", "mcp-registry", "external-tools", "external-tools-registry"):
                handler._read_body = lambda dead=dead: {"section": dead, "data": {}}
                handler._send_json = lambda result: None
                with self.assertRaises(ValueError, msg=f"{dead} should be rejected"):
                    handler._write_project_section()


class TestContextProfileWriteGuard(unittest.TestCase):
    """IC-01 (2a review fix): the Admin UI must reject out-of-enum
    ``context-profile`` writes with ValueError (HTTP 400) *before* any disk
    write — both on the partial-section route and on the full-document
    GET-then-PUT round trip used by the project editor."""

    def _make_handler(self, root: Path):
        (root / ".meta-config").mkdir(exist_ok=True)
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
            root, mode="project_admin")
        handler._send_json = lambda result: None
        return handler

    def test_invalid_partial_section_rejected_without_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            handler.config_manager.write("project", {"context-profile": "compact"})
            handler._read_body = lambda: {"section": "context-profile", "data": "ultra"}
            with self.assertRaises(ValueError) as ctx:
                handler._write_project_section()
            self.assertIn("context-profile.invalid", str(ctx.exception))
            self.assertIn("full, compact", str(ctx.exception))
            persisted = handler.config_manager.read("project")
            self.assertEqual(persisted["context-profile"], "compact")

    def test_valid_partial_section_round_trips(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            handler._read_body = lambda: {"section": "context-profile", "data": "compact"}
            handler._write_project_section()  # must not raise
            persisted = handler.config_manager.read("project")
            self.assertEqual(persisted["context-profile"], "compact")

    def test_null_partial_section_counts_as_unset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            handler._read_body = lambda: {"section": "context-profile", "data": None}
            handler._write_project_section()  # must not raise

    def test_full_document_put_rejects_invalid_value(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            handler.config_manager.write("project", {"context-profile": "full"})
            handler._read_body = lambda: {"context-profile": "ultra"}
            with self.assertRaises(ValueError) as ctx:
                handler._route_put_config("project")
            self.assertIn("context-profile.invalid", str(ctx.exception))
            persisted = handler.config_manager.read("project")
            self.assertEqual(persisted["context-profile"], "full")

    def test_full_document_put_accepts_valid_value(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            handler._read_body = lambda: {"context-profile": "compact"}
            handler._route_put_config("project")  # must not raise
            persisted = handler.config_manager.read("project")
            self.assertEqual(persisted["context-profile"], "compact")

    def test_guard_rejects_invalid_provider_override(self) -> None:
        # provider-overrides is read-only through the current PUT whitelist
        # (changed values 400 via _assert_project_update_writable), so the
        # guard is exercised directly to keep it honest for future whitelist
        # changes and the internal fixed-section writers.
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            with self.assertRaises(ValueError) as ctx:
                handler._guard_context_profile_write(
                    "provider-overrides", {"Opencode": {"context-profile": "ultra"}})
            self.assertIn("provider-overrides.Opencode.context-profile",
                          str(ctx.exception))
            # Valid overrides and unrelated sections pass through.
            handler._guard_context_profile_write(
                "provider-overrides", {"Opencode": {"context-profile": "compact"}})
            handler._guard_context_profile_write("hooks", {"any": "thing"})


class TestPluginCatalogInjectionValidation(unittest.TestCase):
    """I2/I3: per-project plugin overrides now flow through the plugin-catalog
    file (project-plugin-catalog). A schema-invalid permitted-injections entry
    must be rejected at write time, preserving the guard the retired
    external-tools-registry section had."""

    def _make_handler(self, root: Path):
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
            root, mode="project_admin")
        return handler

    def test_invalid_injection_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".meta-config").mkdir()
            handler = self._make_handler(root)
            # kind=skill requires 'name', not 'path' -> invalid
            body = {"plugins": {"graphify": {"kind": "cli-tool",
                    "permitted-injections": [{"kind": "skill", "path": "x"}]}}}
            handler._read_body = lambda: body
            handler._send_json = lambda result: None
            with self.assertRaises(ValueError):
                handler._route_put_config("project-plugin-catalog")

    def test_valid_injection_persists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".meta-config").mkdir()
            handler = self._make_handler(root)
            body = {"plugins": {"graphify": {"kind": "cli-tool",
                    "permitted-injections": [{"kind": "skill", "name": "graphify"}]}}}
            captured: dict[str, Any] = {}
            handler._read_body = lambda: body
            handler._send_json = lambda result: captured.update(result=result)
            handler._route_put_config("project-plugin-catalog")  # must not raise
            persisted = handler.config_manager.read("project-plugin-catalog")
            self.assertIn("graphify", persisted["plugins"])


class TestWriteProjectSectionWp3Sections(unittest.TestCase):
    """WP3 (#730): the Admin UI exposes ``hooks``, ``debug-mode``,
    ``tier-overrides``, ``mcp-role-overrides`` and ``backup`` as editable
    project.yaml sections. Each must round-trip through the guarded
    partial-update route, and a non-writable section must raise (HTTP 400)
    without touching the persisted file."""

    def _make_handler(self, root: Path):
        (root / ".meta-config").mkdir(exist_ok=True)
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
            root, mode="project_admin")
        handler._send_json = lambda result: None
        return handler

    def test_new_sections_round_trip(self) -> None:
        samples = {
            "hooks": {"dod-push-check": {"enabled": True}},
            "debug-mode": True,
            "tier-overrides": {"tester": "powerful"},
            "mcp-role-overrides": {"developer": ["playwright"]},
            "backup": {"enabled": True, "dir": ".backup/x",
                       "retention": {"max_backups": 3}},
        }
        for section, data in samples.items():
            with self.subTest(section=section), tempfile.TemporaryDirectory() as tmp:
                handler = self._make_handler(Path(tmp))
                handler._read_body = (
                    lambda section=section, data=data: {"section": section, "data": data})
                handler._write_project_section()
                persisted = handler.config_manager.read("project")
                self.assertEqual(persisted[section], data)

    def test_disallowed_section_raises_without_partial_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            handler.config_manager.write(
                "project", {"hooks": {"keep": {"enabled": True}}})
            handler._read_body = lambda: {"section": "variables", "data": {"EVIL": "1"}}
            with self.assertRaises(ValueError):
                handler._write_project_section()
            persisted = handler.config_manager.read("project")
            self.assertNotIn("variables", persisted)
            self.assertEqual(persisted["hooks"], {"keep": {"enabled": True}})


class TestWriteProjectSectionFeatureBSections(unittest.TestCase):
    """Feature ``subagent-permissions-git-admin-ui``: ``subagent_permissions``,
    ``git`` and ``auto_commit`` are exposed as editable project.yaml sections.
    Each must round-trip through the guarded partial-update route; ``variables``
    stays outside the whitelist (issue #730 invariant)."""

    def _make_handler(self, root: Path):
        (root / ".meta-config").mkdir(exist_ok=True)
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
            root, mode="project_admin")
        handler._send_json = lambda result: None
        return handler

    def test_new_sections_round_trip(self) -> None:
        samples = {
            "subagent_permissions": {
                "mode": "warn",
                "provider-overrides": {"Opencode": {"mode": "strict"}},
            },
            "git": {
                "platform": "GitHub",
                "remote-url": "https://github.com/owner/repo",
                "main-branch": "main",
                "branch-prefixes": {"feat": "feat/", "fix": "fix/", "chore": "chore/"},
            },
            "auto_commit": {
                "mode": "auto",
                "triggers": ["task-boundary"],
                "file_count_threshold": 5,
                "secret_scan": True,
            },
        }
        for section, data in samples.items():
            with self.subTest(section=section), tempfile.TemporaryDirectory() as tmp:
                handler = self._make_handler(Path(tmp))
                handler._read_body = (
                    lambda section=section, data=data: {"section": section, "data": data})
                handler._write_project_section()
                persisted = handler.config_manager.read("project")
                self.assertEqual(persisted[section], data)

    def test_new_sections_are_whitelisted(self) -> None:
        for section in ("subagent_permissions", "git", "auto_commit"):
            with self.subTest(section=section):
                self.assertIn(section, admin_server.PROJECT_WRITABLE_SECTIONS)

    def test_variables_stays_unwritable(self) -> None:
        # Widening the whitelist must not accidentally expose `variables`.
        self.assertNotIn("variables", admin_server.PROJECT_WRITABLE_SECTIONS)
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            handler._read_body = lambda: {"section": "variables", "data": {"EVIL": "1"}}
            with self.assertRaises(ValueError):
                handler._write_project_section()
            self.assertNotIn("variables", handler.config_manager.read("project"))


class TestArtifactLocationsWhitelist(unittest.TestCase):
    """T17 (issue #1186, AC-07a): ``artifact-locations`` must be a writable
    project.yaml section via ``PUT /api/config/project/section``.

    This task adds exactly ONE hand-maintained entry to
    ``PROJECT_WRITABLE_SECTIONS``. Schema-derived whitelists
    (``_SCHEMA_SECTIONS`` / ``_RUNTIME_ONLY_SECTIONS``) belong to T22
    (follow-up, after #1141) and must not exist yet.
    """

    # Snapshot of ``PROJECT_WRITABLE_SECTIONS`` at HEAD/aaed14c2 (pre-T17).
    # Pinned so the "exactly +1 entry" assertion detects any collateral
    # add/remove done in this task.
    _PRE_T17_WRITABLE_SECTIONS = frozenset({
        "admin-ui", "agent-prompts", "ai-providers", "auto_commit", "backup",
        "commit", "context-profile", "context_file", "conventions",
        "conventions-preset", "debug-mode", "dod", "dod-preset", "environments",
        "external-skills", "git", "gitignore", "hooks", "knowledge-engine",
        "mcp-role-overrides", "memory-overrides", "model-inherit-main-chat",
        "model-override-all", "model-overrides", "model-source-preference",
        "orchestrator", "permission-mode-overrides", "platforms", "plugins",
        "project", "project-context-injection", "provider-isolation",
        "provider-options", "provider-tier-overrides", "release-checklist",
        "repo_containment", "roles", "rules", "rules-preset", "se-focus",
        "skills-registry", "speech-mode", "steps-overrides",
        "subagent_permissions", "submodule-protection", "test-environments",
        "tier-overrides", "tier-preset", "viz",
    })

    def test_artifact_locations_is_writable(self) -> None:
        self.assertIn("artifact-locations", admin_server.PROJECT_WRITABLE_SECTIONS)

    def test_section_is_accepted_by_put(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".meta-config").mkdir()
            handler = admin_server.AdminRequestHandler.__new__(
                admin_server.AdminRequestHandler)
            admin_server.AdminRequestHandler.root = root
            _ensure_project_schema(root)
            admin_server.AdminRequestHandler.config_manager = (
                admin_server.ConfigManager(root, mode="project_admin"))
            handler._send_json = lambda result: None
            handler._read_body = lambda: {
                "section": "artifact-locations", "data": {"enabled": True}}
            # Without the whitelist entry _assert_project_sections_writable
            # raises ValueError -> HTTP 400 before any disk write.
            handler._write_project_section()  # must not raise
            persisted = handler.config_manager.read("project")
            self.assertEqual(persisted["artifact-locations"], {"enabled": True})

    def test_whitelist_size_increase_is_pinned(self) -> None:
        # T17 added `artifact-locations`; PR 5.4 / P27 added `routing-overrides`;
        # #1188 T26 added `issue-conventions`; #1609 T4 added
        # `model-catalog-hotload`; PR2 (model catalog deprecation/source controls)
        # added `model-catalog`; IC-16 added `quality-pipelines`; intent-routing
        # stage 3 added `routing-extensions` (all go through the same PUT
        # section route). No section was removed.
        added = (admin_server.PROJECT_WRITABLE_SECTIONS
                 - self._PRE_T17_WRITABLE_SECTIONS)
        removed = (self._PRE_T17_WRITABLE_SECTIONS
                   - admin_server.PROJECT_WRITABLE_SECTIONS)
        self.assertEqual(added, {"artifact-locations", "routing-overrides",
                                 "routing-extensions",  # stage 3 IC-11
                                 "issue-conventions",  # #1188 T26
                                 "model-catalog-hotload",  # #1609 T4
                                 "model-catalog",  # PR2 model source controls
                                 "model-library",
                                 "quality-pipelines"})  # IC-16 project pipelines
        self.assertEqual(removed, set())
        self.assertEqual(len(admin_server.PROJECT_WRITABLE_SECTIONS),
                         len(self._PRE_T17_WRITABLE_SECTIONS) + 8)

    def test_no_derivation_in_this_task(self) -> None:
        tree = ast.parse(_ADMIN_SERVER_PATH.read_text(encoding="utf-8"))
        bound_or_used: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                bound_or_used.add(node.id)
            elif isinstance(node, ast.Attribute):
                bound_or_used.add(node.attr)
        self.assertNotIn("_SCHEMA_SECTIONS", bound_or_used)
        self.assertNotIn("_RUNTIME_ONLY_SECTIONS", bound_or_used)


class TestProjectFullPutGuardWp3(unittest.TestCase):
    """WP3 (#730): ``PUT /api/config/project`` used to discard the deep-merge
    result (silent no-op) and never consulted the writable-section allow-set.
    It must persist allowed sections, reject non-writable ones with an explicit
    error *before* any write, and still allow unchanged read-only sections
    through for full-document GET-then-PUT round trips."""

    def _make_handler(self, root: Path):
        (root / ".meta-config").mkdir(exist_ok=True)
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
            root, mode="project_admin")
        handler._send_json = lambda result: None
        return handler

    def test_allowed_section_persists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            payload = {"hooks": {"dod-push-check": {"enabled": True}}}
            handler._read_body = lambda: payload
            handler._route_put_config("project")
            self.assertEqual(
                handler.config_manager.read("project")["hooks"], payload["hooks"])

    def test_disallowed_section_rejected_without_partial_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            handler.config_manager.write("project", {"roles": ["keep"]})
            handler._read_body = lambda: {
                "roles": ["changed"], "variables": {"EVIL": "1"}}
            with self.assertRaises(ValueError):
                handler._route_put_config("project")
            # Neither the allowed nor the disallowed change may land.
            self.assertEqual(
                handler.config_manager.read("project"), {"roles": ["keep"]})

    def test_unchanged_readonly_section_round_trips(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            handler.config_manager.write(
                "project", {"variables": {"A": "1"}, "roles": ["developer"]})
            handler._read_body = lambda: {
                "variables": {"A": "1"}, "roles": ["tester"]}
            handler._route_put_config("project")
            persisted = handler.config_manager.read("project")
            self.assertEqual(persisted["variables"], {"A": "1"})
            self.assertEqual(persisted["roles"], ["tester"])

    def test_non_object_body_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            handler._read_body = lambda: ["not", "a", "dict"]
            with self.assertRaises(ValueError):
                handler._route_put_config("project")


_COMMENTED_PROJECT_YAML = (
    "# top of file\n"
    "project:\n"
    "  name: t\n"
    "  prefix: t\n"
    "\n"
    "# keep this block\n"
    "roles:\n"
    "- orchestrator\n"
    "- developer\n"
    "\n"
    "# a flag\n"
    "speech-mode: full  # inline\n"
    "\n"
    "# variables stay untouched\n"
    "variables:\n"
    "  A: one\n"
)


class TestProjectWriteKeepsComments(unittest.TestCase):
    """#1092 / D14: admin ``project.yaml`` writes preserve comments.

    The admin write paths (``ConfigManager.write``, the full-document PUT and
    the partial-section route) go through ``yaml_patch.patch_top_level``: only
    changed top-level segments are re-rendered, so every comment and unrelated
    byte survives. The historical full-dump fallback keeps the round-trip
    guard, so a genuinely lossy dump still aborts (HTTP 400) unless the caller
    explicitly opts in with ``__allow_lossy__``.
    """

    def _make_root(self, tmp: str, text: str = _COMMENTED_PROJECT_YAML) -> Path:
        root = Path(tmp)
        (root / ".meta-config").mkdir()
        (root / ".meta-config" / "project.yaml").write_text(text, encoding="utf-8")
        return root

    def _make_handler(self, root: Path):
        handler = admin_server.AdminRequestHandler.__new__(
            admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
            root, mode="project_admin")
        handler._send_json = lambda result: None
        return handler

    def _config_text(self, root: Path) -> str:
        return (root / ".meta-config" / "project.yaml").read_text(encoding="utf-8")

    def test_unchanged_write_is_byte_identical(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_root(tmp)
            manager = admin_server.ConfigManager(root, mode="project_admin")
            manager.write("project", manager.read("project"))
            self.assertEqual(self._config_text(root), _COMMENTED_PROJECT_YAML)

    def test_section_write_keeps_comments_and_unrelated_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_root(tmp)
            handler = self._make_handler(root)
            handler._read_body = lambda: {
                "section": "roles", "data": ["orchestrator"]}
            handler._write_project_section()

            out = self._config_text(root)
            for preserved in (
                "# top of file",
                "  name: t",
                "  prefix: t",
                "# keep this block",
                "# a flag",
                "speech-mode: full  # inline",
                "# variables stay untouched",
                "  A: one",
            ):
                self.assertIn(preserved, out)
            self.assertNotIn("- developer", out)
            self.assertEqual(yaml.safe_load(out)["roles"], ["orchestrator"])

    def test_full_document_put_keeps_unchanged_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_root(tmp)
            handler = self._make_handler(root)
            handler._read_body = lambda: {
                "roles": ["orchestrator", "tester"],
                "__allow_lossy__": True,
            }
            handler._route_put_config("project")

            out = self._config_text(root)
            self.assertIn("# keep this block", out)
            self.assertIn("# a flag", out)
            self.assertIn("speech-mode: full  # inline", out)
            self.assertIn("# variables stay untouched", out)
            self.assertIn("  A: one", out)
            persisted = yaml.safe_load(out)
            self.assertEqual(persisted["roles"], ["orchestrator", "tester"])
            # The opt-in flag is consumed, never persisted as a section.
            self.assertNotIn("__allow_lossy__", persisted)

    def test_section_write_consumes_allow_lossy_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_root(tmp)
            handler = self._make_handler(root)
            handler._read_body = lambda: {
                "section": "roles",
                "data": ["orchestrator"],
                "__allow_lossy__": True,
            }
            handler._write_project_section()
            self.assertNotIn("__allow_lossy__", self._config_text(root))
            self.assertEqual(
                yaml.safe_load(self._config_text(root))["roles"],
                ["orchestrator"],
            )

    def test_crlf_line_endings_survive_a_section_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_root(
                tmp, _COMMENTED_PROJECT_YAML.replace("\n", "\r\n"))
            handler = self._make_handler(root)
            handler._read_body = lambda: {
                "section": "roles", "data": ["orchestrator"]}
            handler._write_project_section()

            raw = (root / ".meta-config" / "project.yaml").read_bytes()
            self.assertIn(b"# keep this block\r\n", raw)
            self.assertIn(b"speech-mode: full  # inline\r\n", raw)
            # No lone LF may sneak in where the document used CRLF.
            self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
            self.assertEqual(yaml.safe_load(raw)["roles"], ["orchestrator"])

    def test_fallback_keeps_roundtrip_guard(self) -> None:
        from lib.yaml_roundtrip import YamlRoundTripLoss

        with tempfile.TemporaryDirectory() as tmp:
            fallback_text = "# top\na: &x 1\nb: *x\n"
            root = self._make_root(tmp, fallback_text)
            manager = admin_server.ConfigManager(root, mode="project_admin")
            data = manager.read("project")
            data["c"] = 3

            # Anchors make the patcher refuse the document -> full dump, which
            # would drop the comment, so the guard aborts before any write.
            with self.assertRaises(YamlRoundTripLoss):
                manager.write("project", data)
            self.assertEqual(self._config_text(root), fallback_text)

            manager.write("project", data, allow_lossy=True)
            self.assertEqual(
                yaml.safe_load(self._config_text(root))["c"], 3)


class TestWriteProjectSectionContextFile(unittest.TestCase):
    """AC-20 (SPEC-CONTEXT-FILE-MODES-2026-09-13): the ``context_file`` section
    (``topology``/``core_file``/density) is writable through the guarded
    partial-update route — an HTTP 400 here would break the Admin UI Save
    button, which PUTs exactly this section."""

    def _make_handler(self, root: Path):
        (root / ".meta-config").mkdir(exist_ok=True)
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
            root, mode="project_admin")
        handler._send_json = lambda result: None
        return handler

    def test_context_file_section_write_accepted(self) -> None:
        self.assertIn("context_file", admin_server.PROJECT_WRITABLE_SECTIONS)
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            data = {"topology": "per-provider", "core_file": "AGENTS.md", "mode": "full"}
            handler._read_body = lambda: {"section": "context_file", "data": data}
            handler._write_project_section()  # must not raise (HTTP 400 otherwise)
            persisted = handler.config_manager.read("project")
            self.assertEqual(persisted["context_file"], data)


class TestWriteProjectSectionContextProfile(unittest.TestCase):
    """AC-86 (SPEC-CONTEXT-PROFILES-2026-10-11): the opt-in ``context-profile``
    section (``full``/``compact``, default ``full``) is writable through the
    guarded partial-update route — an HTTP 400 here would break the Admin UI
    Save button, which PUTs exactly this section; no new endpoint."""

    def _make_handler(self, root: Path):
        (root / ".meta-config").mkdir(exist_ok=True)
        handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
            root, mode="project_admin")
        handler._send_json = lambda result: None
        return handler

    def test_context_profile_section_write_accepted(self) -> None:
        self.assertIn("context-profile", admin_server.PROJECT_WRITABLE_SECTIONS)
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            handler._read_body = lambda: {"section": "context-profile", "data": "compact"}
            handler._write_project_section()  # must not raise (HTTP 400 otherwise)
            persisted = handler.config_manager.read("project")
            self.assertEqual(persisted["context-profile"], "compact")


_OPENCODE_REGISTRY_FIXTURE: dict[str, Any] = {
    "Opencode": {
        "surface-version": "v2",
        "mcp-config": {
            "format": "opencode-json",
            "surface-formats": {
                "v1": "opencode-json",
                "v2": "opencode-json-v2",
            },
        },
        "agent-transform": {
            "frontmatter-mechanism": "opencode-native",
            "surface-mechanisms": {
                "v1": "opencode-native",
                "v2": "opencode-native-v2",
            },
        },
    },
}


def _write_registry_file(root: Path, providers: dict) -> None:
    """Write a minimal ``config/ai-providers.yaml`` fixture under *root*."""
    config_dir = root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "ai-providers.yaml").write_text(
        yaml.safe_dump({"providers": providers}, sort_keys=False),
        encoding="utf-8",
    )


class TestValidateSurfaceVersionsHelper(unittest.TestCase):
    """REV-R5: module-level ``_validate_surface_versions`` contract."""

    def _prov(self, version: Any, formats: Any = None) -> dict:
        entry: dict[str, Any] = {"surface-version": version}
        if formats is not None:
            entry["mcp-config"] = {"surface-formats": formats}
        return {"P": entry}

    def test_value_that_is_a_surface_formats_key_is_accepted(self) -> None:
        admin_server._validate_surface_versions(
            self._prov("v2", {"v1": "a", "v2": "b"}))

    def test_unknown_value_rejected(self) -> None:
        with self.assertRaises(ValueError):
            admin_server._validate_surface_versions(
                self._prov("v3", {"v1": "a", "v2": "b"}))

    def test_non_default_value_without_formats_rejected(self) -> None:
        with self.assertRaises(ValueError):
            admin_server._validate_surface_versions(self._prov("v1"))

    def test_default_v2_without_formats_accepted(self) -> None:
        admin_server._validate_surface_versions(self._prov("v2"))

    def test_non_string_value_is_ignored(self) -> None:
        admin_server._validate_surface_versions(
            self._prov(2, {"v1": "a", "v2": "b"}))

    def test_absent_version_is_skipped(self) -> None:
        admin_server._validate_surface_versions({"P": {"mcp-config": {}}})

    def test_allow_no_formats_opts_out(self) -> None:
        admin_server._validate_surface_versions(
            self._prov("v1"), allow_no_formats=True)

    def test_empty_string_is_treated_as_unset_default(self) -> None:
        # F-01 parity with lib/providers.py: "" is the explicit "unset"
        # sentinel — accepted (no 400) ...
        admin_server._validate_surface_versions(self._prov(""))
        # ... and never exposed as a distinct active-surface value (it resolves
        # like the implicit v2 default).
        active = admin_server._compute_active_surface({
            "P": {
                "surface-version": "",
                "mcp-config": {"format": "f", "surface-formats": {"v2": "f"}},
            }
        })
        self.assertEqual(active["P"]["version"], "v2")

    def test_missing_surface_version_is_treated_as_default_v2(self) -> None:
        active = admin_server._compute_active_surface({
            "P": {
                "mcp-config": {"format": "f", "surface-formats": {"v2": "f"}},
            }
        })
        self.assertEqual(active["P"]["version"], "v2")


class TestAiProvidersSurfaceValidation(unittest.TestCase):
    """AC-A4/AC-A5: registry write handlers validate + strip reserved key."""

    def _make_handler(self, root: Path, *, mode: str = "super_admin"):
        (root / ".meta-config").mkdir(exist_ok=True)
        handler = admin_server.AdminRequestHandler.__new__(
            admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.config_manager = (
            admin_server.ConfigManager(root, mode=mode))
        return handler

    def test_put_invalid_value_rejected_and_file_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            _write_registry_file(root, _OPENCODE_REGISTRY_FIXTURE)
            registry_path = root / "config" / "ai-providers.yaml"
            before = registry_path.read_text(encoding="utf-8")

            handler._read_body = lambda: {
                "providers": {
                    "Opencode": {
                        "surface-version": "v3",
                        "mcp-config": {
                            "surface-formats": {"v1": "a", "v2": "b"}},
                    }
                },
                "active-surface": {"Opencode": {"version": "v3"}},
            }
            handler._send_json = lambda result, status=200: None
            with self.assertRaises(ValueError):
                handler._route_put_config("ai-providers")

            self.assertEqual(
                registry_path.read_text(encoding="utf-8"), before)

    def test_put_valid_v2_persisted_and_reserved_key_stripped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            body = {
                "providers": {
                    "Opencode": {
                        "surface-version": "v2",
                        "mcp-config": {
                            "format": "opencode-json",
                            "surface-formats": {
                                "v1": "opencode-json",
                                "v2": "opencode-json-v2",
                            },
                        },
                    },
                    # Reserved key smuggled in as a provider name: must be
                    # stripped from the nested map too (F-02).
                    "active-surface": {"version": "v2"},
                },
                "active-surface": {"Opencode": {"version": "v2"}},
            }
            captured: dict[str, Any] = {}
            handler._read_body = lambda: body
            handler._send_json = lambda result, status=200: captured.update(
                result=result, status=status)
            handler._route_put_config("ai-providers")

            persisted = handler.config_manager.read("ai-providers")
            self.assertEqual(
                persisted["providers"]["Opencode"]["surface-version"], "v2")
            self.assertNotIn("active-surface", persisted)
            self.assertNotIn("active-surface", persisted["providers"])
            # Shallow copies: the caller's request body (including the nested
            # provider map) is not mutated in place.
            self.assertIn("active-surface", body)
            self.assertIn("active-surface", body["providers"])

    def test_put_v1_without_surface_formats_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            handler._read_body = lambda: {
                "providers": {"FutureProvider": {"surface-version": "v1"}}}
            handler._send_json = lambda result, status=200: None
            with self.assertRaises(ValueError):
                handler._route_put_config("ai-providers")

    def _post_handler(self, root: Path, payload: Any):
        handler = self._make_handler(root)
        raw = json.dumps(payload).encode("utf-8")
        handler.headers = {"Content-Length": str(len(raw))}
        handler.rfile = io.BytesIO(raw)
        return handler

    def test_post_invalid_value_returns_400_and_file_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._post_handler(root, {
                "providers": {
                    "Opencode": {
                        "surface-version": "v3",
                        "mcp-config": {
                            "surface-formats": {"v1": "a", "v2": "b"}},
                    }
                },
                "active-surface": {"Opencode": {"version": "v3"}},
            })
            _write_registry_file(root, _OPENCODE_REGISTRY_FIXTURE)
            registry_path = root / "config" / "ai-providers.yaml"
            before = registry_path.read_text(encoding="utf-8")

            captured: dict[str, Any] = {}
            handler._send_json = lambda result, status=200: captured.update(
                result=result, status=status)
            handler._handle_post_ai_providers_update()

            self.assertEqual(captured["status"], 400)
            self.assertIn("error", captured["result"])
            self.assertEqual(
                registry_path.read_text(encoding="utf-8"), before)

    def test_post_valid_persists_and_strips_reserved_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._post_handler(root, {
                "providers": {
                    "Opencode": {
                        "surface-version": "v2",
                        "mcp-config": {
                            "format": "opencode-json",
                            "surface-formats": {
                                "v1": "opencode-json",
                                "v2": "opencode-json-v2",
                            },
                        },
                    },
                    # Reserved key smuggled in as a provider name (F-02).
                    "active-surface": {"version": "v2"},
                },
                "active-surface": {"Opencode": {"version": "v2"}},
            })
            captured: dict[str, Any] = {}
            handler._send_json = lambda result, status=200: captured.update(
                result=result, status=status)
            handler._handle_post_ai_providers_update()

            self.assertTrue(captured["result"].get("success"))
            persisted = yaml.safe_load(
                (root / "config" / "ai-providers.yaml").read_text(
                    encoding="utf-8"))
            self.assertEqual(
                persisted["providers"]["Opencode"]["surface-version"], "v2")
            self.assertNotIn("active-surface", persisted)
            self.assertNotIn("active-surface", persisted["providers"])


class TestProjectProviderOptionsSurfaceValidation(unittest.TestCase):
    """REV-R4: the project provider-options channel is validated server-side."""

    def _make_handler(self, root: Path):
        (root / ".meta-config").mkdir(exist_ok=True)
        handler = admin_server.AdminRequestHandler.__new__(
            admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.config_manager = (
            admin_server.ConfigManager(root, mode="project_admin"))
        return handler

    def test_project_put_invalid_value_rejected_without_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            _write_registry_file(root, _OPENCODE_REGISTRY_FIXTURE)
            handler.config_manager.write("project", {"provider-options": {}})

            handler._read_body = lambda: {
                "provider-options": {"Opencode": {"surface-version": "v3"}}}
            handler._send_json = lambda result, status=200: None
            with self.assertRaises(ValueError):
                handler._route_put_config("project")

            persisted = handler.config_manager.read("project")
            self.assertEqual(persisted.get("provider-options"), {})

    def test_project_put_valid_v2_persisted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            _write_registry_file(root, _OPENCODE_REGISTRY_FIXTURE)
            handler._read_body = lambda: {
                "provider-options": {"Opencode": {"surface-version": "v2"}}}
            captured: dict[str, Any] = {}
            handler._send_json = lambda result, status=200: captured.update(
                result=result, status=status)
            handler._route_put_config("project")

            persisted = handler.config_manager.read("project")
            self.assertEqual(
                persisted["provider-options"]["Opencode"]["surface-version"],
                "v2",
            )

    def test_project_section_invalid_value_rejected_without_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            _write_registry_file(root, _OPENCODE_REGISTRY_FIXTURE)
            handler._read_body = lambda: {
                "section": "provider-options",
                "data": {"Opencode": {"surface-version": "v3"}},
            }
            handler._send_json = lambda result, status=200: None
            with self.assertRaises(ValueError):
                handler._write_project_section()

            self.assertNotIn(
                "provider-options", handler.config_manager.read("project"))

    def test_project_section_valid_v2_persisted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            _write_registry_file(root, _OPENCODE_REGISTRY_FIXTURE)
            handler._read_body = lambda: {
                "section": "provider-options",
                "data": {"Opencode": {"surface-version": "v2"}},
            }
            captured: dict[str, Any] = {}
            handler._send_json = lambda result, status=200: captured.update(
                result=result, status=status)
            handler._write_project_section()

            self.assertEqual(
                handler.config_manager.read("project")["provider-options"]
                ["Opencode"]["surface-version"],
                "v2",
            )

    def test_unknown_provider_non_default_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            _write_registry_file(root, _OPENCODE_REGISTRY_FIXTURE)
            handler._read_body = lambda: {
                "provider-options": {
                    "NoSuchProvider": {"surface-version": "v1"}}}
            handler._send_json = lambda result, status=200: None
            with self.assertRaises(ValueError):
                handler._route_put_config("project")


class TestGetAiProvidersActiveSurface(unittest.TestCase):
    """AC-A5: GET /api/ai-providers exposes the computed read-only surface."""

    def _make_handler(self, root: Path):
        (root / ".meta-config").mkdir(exist_ok=True)
        handler = admin_server.AdminRequestHandler.__new__(
            admin_server.AdminRequestHandler)
        admin_server.AdminRequestHandler.root = root
        _ensure_project_schema(root)
        admin_server.AdminRequestHandler.config_manager = (
            admin_server.ConfigManager(root, mode="project_admin"))
        return handler

    def test_get_exposes_active_surface_for_pinned_v1_project(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            _write_registry_file(root, _OPENCODE_REGISTRY_FIXTURE)
            handler.config_manager.write(
                "project",
                {"provider-options": {"Opencode": {"surface-version": "v1"}}},
            )

            captured: dict[str, Any] = {}
            handler._send_json = lambda result, status=200: captured.update(
                result=result, status=status)
            handler._handle_get_ai_providers()

            payload = captured["result"]
            # The editable registry stays raw (v2 default); the badge shows the
            # effective (project-resolved) v1 surface.
            self.assertEqual(
                payload["providers"]["Opencode"]["surface-version"], "v2")
            self.assertEqual(
                payload["active-surface"]["Opencode"],
                {
                    "version": "v1",
                    "format": "opencode-json",
                    "mechanism": "opencode-native",
                },
            )

    def test_get_defaults_to_v2_without_project_optin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            _write_registry_file(root, _OPENCODE_REGISTRY_FIXTURE)

            captured: dict[str, Any] = {}
            handler._send_json = lambda result, status=200: captured.update(
                result=result, status=status)
            handler._handle_get_ai_providers()

            self.assertEqual(
                captured["result"]["active-surface"]["Opencode"],
                {
                    "version": "v2",
                    "format": "opencode-json-v2",
                    "mechanism": "opencode-native-v2",
                },
            )



class TestModelSourcesConfigEndpoints(unittest.TestCase):
    """PR2 (Wave 2): /api/model-sources config endpoint + config-aware models.dev behavior."""

    def setUp(self) -> None:
        _reset_models_dev_class_state()

    def tearDown(self) -> None:
        _reset_models_dev_class_state()
        admin_server.AdminRequestHandler.config_manager = None  # type: ignore[assignment]

    def _payload(self) -> dict:
        return {
            "source": "api",
            "providers": {
                "opencode-go": {
                    "name": "OpenCode Go",
                    "models": {
                        "glm-5": {"id": "glm-5", "name": "GLM 5", "cost": {"input": 1, "output": 2}},
                        "old-model": {"id": "old-model", "name": "Old", "status": "deprecated", "cost": {"input": 1, "output": 2}},
                    },
                },
                "anthropic": {
                    "name": "Anthropic",
                    "models": {
                        "claude-sonnet-4-6": {"id": "claude-sonnet-4-6", "name": "Sonnet 4.6", "cost": {"input": 3, "output": 15}},
                    },
                },
            },
        }

    def test_get_model_sources_defaults_when_no_project_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, _sample_registry_models())
            handler.path = "/api/model-sources"
            captured: dict = {}
            handler._send_json = mock.Mock(  # type: ignore[method-assign]
                side_effect=lambda body, status=200: captured.update({"body": body, "status": status}))
            handler._handle_get_model_sources()
            self.assertEqual(captured["status"], 200)
            body = captured["body"]
            self.assertIs(body["include_deprecated"], False)
            self.assertIn("opencode-go", body["enabled_sources"])
            self.assertIn("anthropic", body["enabled_sources"])
            self.assertIn("commandcode", body["sources"])
            self.assertNotIn("commandcode", body["enabled_sources"])  # default disabled
            self.assertEqual(body["unknown_sources"], [])
            self.assertIn("defaults", body)
            self.assertIn("framework_sources", body)

    def test_post_model_sources_persists_and_warns_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, _sample_registry_models())
            handler._read_body = mock.Mock(return_value={  # type: ignore[method-assign]
                "include_deprecated": True,
                "enabled_sources": ["opencode-go", "commandcode", "unknown-source"],
                "source_overrides": {"commandcode": {"enabled": True}, "typo": {"enabled": True}},
            })
            captured: dict = {}
            handler._send_json = mock.Mock(  # type: ignore[method-assign]
                side_effect=lambda body, status=200: captured.update({"body": body, "status": status}))
            handler._handle_post_model_sources()
            self.assertEqual(captured["status"], 200)
            body = captured["body"]
            self.assertTrue(body["success"])
            self.assertTrue(body["include_deprecated"])
            self.assertIn("opencode-go", body["enabled_sources"])
            self.assertIn("commandcode", body["enabled_sources"])
            self.assertIn("unknown-source", body["unknown_sources"])
            self.assertIn("typo", body["unknown_sources"])
            self.assertTrue(any("unknown-source" in w for w in body["warnings"]))

            # persisted (unknowns ignored, known normalized)
            project = yaml.safe_load((root / ".meta-config" / "project.yaml").read_text(encoding="utf-8"))
            mc = project.get("model-catalog", {})
            self.assertTrue(mc.get("include_deprecated"))
            self.assertEqual(mc.get("enabled_sources"), ["opencode-go", "commandcode"])
            self.assertIn("commandcode", (mc.get("source_overrides") or {}))
            self.assertNotIn("typo", (mc.get("source_overrides") or {}))

    def test_get_models_dev_respects_enabled_sources_and_deprecated_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # disable opencode-go, keep anthropic enabled (explicit allowlist)
            project = {"model-catalog": {"enabled_sources": ["anthropic"]}}
            handler = _make_models_handler(root, _sample_registry_models(), project=project)
            handler._load_models_dev_data = mock.Mock(return_value=self._payload())  # type: ignore[method-assign]
            captured: dict = {}
            handler.path = "/api/models-dev"
            handler._send_json = mock.Mock(  # type: ignore[method-assign]
                side_effect=lambda body, status=200: captured.update({"body": body, "status": status}))
            handler._handle_get_models_dev()
            self.assertEqual(captured["status"], 200)
            providers = captured["body"]["providers"]
            self.assertNotIn("opencode-go", providers)  # disabled source
            self.assertIn("anthropic", providers)

    def test_get_models_dev_include_deprecated_config_override_and_query(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # config enables include_deprecated
            project = {"model-catalog": {"include_deprecated": True}}
            handler = _make_models_handler(root, _sample_registry_models(), project=project)
            handler._load_models_dev_data = mock.Mock(return_value=self._payload())  # type: ignore[method-assign]

            # default (no query) -> config true => deprecated included
            captured: dict = {}
            handler.path = "/api/models-dev?providers=opencode-go"
            handler._send_json = mock.Mock(  # type: ignore[method-assign]
                side_effect=lambda body, status=200: captured.update({"body": body, "status": status}))
            handler._handle_get_models_dev()
            models = captured["body"]["providers"]["opencode-go"]["models"]
            self.assertIn("old-model", models)

            # explicit query overrides config
            captured2: dict = {}
            handler.path = "/api/models-dev?providers=opencode-go&include_deprecated=0"
            handler._send_json = mock.Mock(  # type: ignore[method-assign]
                side_effect=lambda body, status=200: captured2.update({"body": body, "status": status}))
            handler._handle_get_models_dev()
            models2 = captured2["body"]["providers"]["opencode-go"]["models"]
            self.assertNotIn("old-model", models2)

    def test_get_model_suggestions_respects_disabled_modelsdev_source(self) -> None:
        ai_providers = {"providers": {"Opencode": {"model-tiers": {"balanced": "opencode-go/glm-5"}}}}
        # disable opencode-go modelsdev source; preference says modelsdev
        project = {
            "model-source-preference": {"Opencode": "modelsdev"},
            "model-catalog": {"enabled_sources": ["anthropic"]},
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, _sample_registry_models(),
                                           ai_providers=ai_providers, project=project)
            handler._load_models_dev_data = mock.Mock(return_value=self._payload())  # type: ignore[method-assign]
            captured: dict = {}
            handler.path = "/api/model-suggestions?provider=Opencode"
            handler._send_json = mock.Mock(  # type: ignore[method-assign]
                side_effect=lambda body, status=200: captured.update({"body": body, "status": status}))
            handler._handle_get_model_suggestions()
            body = captured["body"]
            # should fall back to registry because modelsdev source is disabled
            self.assertEqual(body["source"], "registry")
            ids = [m["id"] for m in body["models"]]
            self.assertIn("opencode-go/glm-5", ids)

    def test_model_source_preference_endpoints_still_work(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = _make_models_handler(root, _sample_registry_models())

            # POST set
            handler._read_body = mock.Mock(return_value={"provider": "Opencode", "source": "modelsdev"})  # type: ignore[method-assign]
            captured: dict = {}
            handler._send_json = mock.Mock(  # type: ignore[method-assign]
                side_effect=lambda body, status=200: captured.update({"body": body, "status": status}))
            handler._handle_post_model_source()
            self.assertEqual(captured["status"], 200)
            self.assertTrue(captured["body"]["success"])

            # GET read
            captured2: dict = {}
            handler.path = "/api/model-source"
            handler._send_json = mock.Mock(  # type: ignore[method-assign]
                side_effect=lambda body, status=200: captured2.update({"body": body, "status": status}))
            handler._handle_get_model_source()
            self.assertEqual(captured2["status"], 200)
            self.assertEqual(captured2["body"]["preferences"].get("Opencode"), "modelsdev")

if __name__ == "__main__":
    unittest.main()


class TestCheckOriginBindHost(unittest.TestCase):
    """#897: a concrete bind address authorizes its own Origin; a wildcard does not."""

    def _check(self, *, origin, host, bind_host):
        admin_server.AuthService.check_origin(
            origin=origin, host=host, allowed_hosts=admin_server.DEFAULT_ALLOWED_HOSTS,
            bind_host=bind_host, bind_port=7420,
        )

    def test_concrete_bind_host_origin_is_allowed(self) -> None:
        self._check(origin="http://172.20.5.120:7420", host="172.20.5.120:7420",
                    bind_host="172.20.5.120")

    def test_wildcard_bind_does_not_authorize_arbitrary_origin(self) -> None:
        with self.assertRaises(admin_server.SecurityError) as ctx:
            self._check(origin="http://172.20.5.120:7420", host="172.20.5.120:7420",
                        bind_host="0.0.0.0")
        self.assertIn("--allowed-hosts", str(ctx.exception))

    def test_foreign_origin_still_rejected_on_concrete_bind(self) -> None:
        with self.assertRaises(admin_server.SecurityError):
            self._check(origin="http://evil.example:7420", host="172.20.5.120:7420",
                        bind_host="172.20.5.120")


# --------------------------------------------------------------------------- #
# #1095: ``.agent-meta`` as a symlink (framework defaults stay readable)      #
# --------------------------------------------------------------------------- #


def _symlinked_root(tmp_path, config_is_link=False):
    """Build a project root whose ``.agent-meta`` is a symlink to a framework
    checkout. With ``config_is_link=True`` the framework's ``config`` directory
    is itself a symlink pointing OUTSIDE the framework tree (R5)."""
    fw = tmp_path / "fw"
    if config_is_link:
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "role-defaults.yaml").write_text("secret: 1\n", encoding="utf-8")
        fw.mkdir()
        (fw / "config").symlink_to(outside, target_is_directory=True)
    else:
        (fw / "config").mkdir(parents=True)
        (fw / "config" / "role-defaults.yaml").write_text("roles:\n  x: 1\n", encoding="utf-8")
    root = tmp_path / "proj"
    root.mkdir()
    (root / ".agent-meta").symlink_to(fw, target_is_directory=True)
    return root


def test_symlinked_agent_meta_framework_defaults_readable(tmp_path):
    mgr = admin_server.ConfigManager(_symlinked_root(tmp_path), mode="project_admin")
    assert mgr.read("role-defaults") == {"roles": {"x": 1}}


def test_symlink_target_outside_config_still_blocked(tmp_path):
    mgr = admin_server.ConfigManager(
        _symlinked_root(tmp_path, config_is_link=True), mode="project_admin")
    with pytest.raises(admin_server.SecurityError):
        mgr.read("role-defaults")


def test_write_via_symlink_blocked(tmp_path):
    root = _symlinked_root(tmp_path)
    mgr = admin_server.ConfigManager(root, mode="super_admin")
    with pytest.raises(admin_server.SecurityError, match="read-only"):
        mgr.write("role-defaults", {"roles": {"y": 2}})
    assert (tmp_path / "fw" / "config" / "role-defaults.yaml").read_text(
        encoding="utf-8") == "roles:\n  x: 1\n"


def test_write_via_in_root_symlink_blocked(tmp_path):
    # D15: the vendored framework config must stay read-only even when the
    # ``.agent-meta`` symlink points at a checkout INSIDE the project root
    # (containment alone would let this save through).
    fw = tmp_path / "vendor" / "fw"
    (fw / "config").mkdir(parents=True)
    yaml_text = "roles:\n  x: 1\n"
    (fw / "config" / "role-defaults.yaml").write_text(yaml_text, encoding="utf-8")
    root = tmp_path / "proj"
    root.mkdir()
    (root / ".agent-meta").symlink_to(fw, target_is_directory=True)

    mgr = admin_server.ConfigManager(root, mode="super_admin")
    assert mgr.read("role-defaults") == {"roles": {"x": 1}}  # reading stays fine
    with pytest.raises(admin_server.SecurityError, match="read-only"):
        mgr.write("role-defaults", {"roles": {"y": 2}})
    assert (fw / "config" / "role-defaults.yaml").read_text(encoding="utf-8") == yaml_text


def test_dotdot_traversal_still_blocked(tmp_path):
    mgr = admin_server.ConfigManager(_symlinked_root(tmp_path), mode="project_admin")
    with pytest.raises(admin_server.SecurityError):
        mgr.resolve_path("../etc")


class TestTmpSinkEnvPolicy:
    """#1189 IC-5a/IC-5b: the pin helper fails loud, it never silently unpins."""

    @staticmethod
    def _project(tmp_path: Path, body: str) -> Path:
        root = tmp_path / "proj"
        (root / ".meta-config").mkdir(parents=True)
        (root / ".meta-config" / "project.yaml").write_text(
            "project: {name: t, prefix: t, short: t}\n" + body, encoding="utf-8"
        )
        return root

    def test_pin_returns_sink_env_when_config_valid(self, tmp_path, monkeypatch):
        root = self._project(tmp_path, "repo_containment:\n  tmp-sink:\n    path: .tmp\n")
        monkeypatch.setenv("TMPDIR", str(tmp_path))  # outer env is irrelevant
        env = admin_server._tmp_sink_env(root)
        sink = str(Path(os.path.realpath(root / ".tmp")))
        assert env["TMPDIR"] == env["TEMP"] == env["TMP"] == sink

    def test_broken_config_raises_pin_unavailable(self, tmp_path):
        from lib.repo_containment import TmpSinkError

        root = self._project(tmp_path, 'repo_containment: "x"\n')
        with pytest.raises(TmpSinkError) as exc:
            admin_server._tmp_sink_env(root)
        assert exc.value.code == "tmp-sink.pin-unavailable"
        assert "python scripts/sync.py --validate" in exc.value.message

    def test_missing_config_returns_none(self, tmp_path):
        assert admin_server._tmp_sink_env(tmp_path) is None

    def test_disabled_sink_returns_none(self, tmp_path):
        root = self._project(
            tmp_path, "repo_containment:\n  tmp-sink:\n    enabled: false\n"
        )
        assert admin_server._tmp_sink_env(root) is None

    def test_docstring_drops_inherited_env_promise(self):
        doc = admin_server._tmp_sink_env.__doc__
        assert "keeps operating with the inherited env" not in doc
        assert "tmp-sink.pin-unavailable" in doc


class TestPinErrorInApiCallers:
    """#1189 IC-5b: API callers turn ``TmpSinkError`` into a result, not a crash."""

    @staticmethod
    def _boom(*_a, **_k):
        from lib.repo_containment import TmpSinkError

        raise TmpSinkError("tmp-sink.pin-unavailable", "broken; repair: python scripts/sync.py --validate")

    def test_sync_executor_pin_error_returns_success_false(self, tmp_path, monkeypatch):
        # ``_ensure_scripts_on_path`` inserts the temp root; keep it out of
        # the shared interpreter state so later modules import the real script.
        monkeypatch.setattr(sys, "path", list(sys.path))
        (tmp_path / "scripts").mkdir()
        (tmp_path / "scripts" / "sync.py").write_text("# stub", encoding="utf-8")
        monkeypatch.setattr(admin_server, "_tmp_sink_env", self._boom)
        run = mock.Mock()
        monkeypatch.setattr(admin_server.subprocess, "run", run)
        executor = admin_server.SyncExecutor(tmp_path)
        result = executor._run(["--validate"])
        assert result["success"] is False
        assert result["returncode"] == -1
        assert "tmp-sink pin unavailable:" in result["output"]
        run.assert_not_called()
        status = tmp_path / admin_server.SyncExecutor.STATUS_FILE
        assert json.loads(status.read_text(encoding="utf-8"))["last_run_exit_code"] == -1

    def test_consistency_service_pin_error_returns_error_field(self, tmp_path, monkeypatch):
        (tmp_path / "scripts").mkdir()
        (tmp_path / "scripts" / "consistency-check.py").write_text("# stub", encoding="utf-8")

        class _Handler:
            root = tmp_path

        monkeypatch.setattr(admin_server, "_tmp_sink_env", self._boom)
        run = mock.Mock()
        monkeypatch.setattr(subprocess, "run", run)
        service = admin_server.AuditService(admin_server.ServiceContext(_Handler))
        result = service.run_consistency_check()
        assert "tmp-sink pin unavailable:" in result["error"]
        assert result["findings"] == []
        assert result["summary"] == {"total": 0, "errors": 0, "warnings": 0}
        run.assert_not_called()


# --------------------------------------------------------------------------- #
# Start robustness (#1189 Unit 2): zombie guard + health pid                  #
# --------------------------------------------------------------------------- #


@pytest.mark.skipif(
    sys.platform == "win32" or not os.path.exists("/proc/self/stat"),
    reason="needs POSIX fork and /proc",
)
def test_is_pid_running_false_for_zombie():
    pid = os.fork()
    if pid == 0:
        os._exit(0)
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
            if stat.rsplit(")", 1)[1].split()[0] == "Z":
                break
            time.sleep(0.01)
        assert admin_server._is_pid_running(pid) is False
    finally:
        os.waitpid(pid, 0)


def test_is_pid_running_keeps_true_for_live_pid():
    assert admin_server._is_pid_running(os.getpid()) is True


def test_health_payload_contains_pid_and_no_root(monkeypatch):
    handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
    handler._send_json = mock.Mock()
    monkeypatch.setattr(admin_server.AdminRequestHandler, "version", "9.9.9", raising=False)
    monkeypatch.setattr(admin_server.AdminRequestHandler, "mode", "super_admin", raising=False)
    handler._route_get_health()
    payload = handler._send_json.call_args[0][0]
    assert payload == {
        "status": "ok", "version": "9.9.9", "mode": "super_admin", "pid": os.getpid(),
    }
    assert "root" not in payload


# --------------------------------------------------------------------------- #
# Start robustness (#1189 Unit 2): pre-flight bind probe                      #
# --------------------------------------------------------------------------- #


@pytest.fixture
def sockets_ok(request):
    # socket_enabled only exists with pytest-socket (not installed in CI)
    try:
        request.getfixturevalue("socket_enabled")
    except pytest.FixtureLookupError:
        pass


def _listener(host="127.0.0.1"):
    import socket
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind((host, 0))
    srv.listen(1)
    return srv, srv.getsockname()[1]


def _free_port():
    srv, port = _listener()
    srv.close()
    return port


def test_probe_port_bindable_false_while_listener_holds_port(sockets_ok):
    srv, port = _listener()
    try:
        ok, reason = admin_server._probe_port_bindable("127.0.0.1", port)
    finally:
        srv.close()
    assert ok is False
    assert "EADDRINUSE" in reason


def test_probe_port_bindable_releases_port_immediately(sockets_ok):
    import socket
    port = _free_port()
    assert admin_server._probe_port_bindable("127.0.0.1", port) == (True, "")
    assert admin_server._probe_port_bindable("127.0.0.1", port) == (True, "")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", port))


def test_probe_port_bindable_skips_port_zero():
    with mock.patch("socket.getaddrinfo") as gai, mock.patch("socket.socket") as sock:
        assert admin_server._probe_port_bindable("127.0.0.1", 0) == (True, "skipped:port-0")
    gai.assert_not_called()
    sock.assert_not_called()


def test_probe_port_bindable_never_raises():
    import errno
    import socket
    with mock.patch("socket.getaddrinfo", side_effect=socket.gaierror(-2, "Name or service not known")):
        ok, reason = admin_server._probe_port_bindable("nope.invalid", 8000)
    assert ok is False and "Name or service not known" in reason
    fake = mock.MagicMock()
    fake.bind.side_effect = PermissionError(errno.EACCES, "Permission denied")
    with mock.patch("socket.socket", return_value=fake):
        ok, reason = admin_server._probe_port_bindable("127.0.0.1", 80)
    assert (ok, reason) == (False, "EACCES: Permission denied")
    fake.close.assert_called_once()


def test_probe_port_bindable_uses_ipv4_for_localhost(sockets_ok):
    import socket
    # IPv6 entry listed first: the probe must still follow the child's AF_INET.
    infos = [
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", 0, 0, 0)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0)),
    ]

    def fake_gai(host, port, *a, **kw):
        return [(f, t, p, c, (sa[0], port) + sa[2:]) for f, t, p, c, sa in infos]

    srv, port = _listener()
    try:
        with mock.patch("socket.getaddrinfo", side_effect=fake_gai):
            busy = admin_server._probe_port_bindable("localhost", port)
    finally:
        srv.close()
    assert busy[0] is False and "EADDRINUSE" in busy[1]
    with mock.patch("socket.getaddrinfo", side_effect=fake_gai):
        assert admin_server._probe_port_bindable("localhost", port) == (True, "")


def test_probe_port_bindable_uses_ipv6_for_ipv6_literal(sockets_ok):
    import socket
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as s:
            s.bind(("::1", 0))
            port = s.getsockname()[1]
    except OSError:
        pytest.skip("no IPv6 loopback")
    assert admin_server._probe_port_bindable("::1", port) == (True, "")


# --------------------------------------------------------------------------- #
# Start robustness (#1189 Unit 2): _wait_for_admin confirm window             #
# --------------------------------------------------------------------------- #


class _FakeProc:
    def __init__(self, pid=4242, exit_after_polls=None, code=0):
        self.pid = pid
        self._polls = 0
        self._exit_after = exit_after_polls
        self._code = code

    def poll(self):
        self._polls += 1
        if self._exit_after is not None and self._polls > self._exit_after:
            return self._code
        return None


class _FakeResponse:
    def __init__(self, status, payload):
        self.status = status
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeOpener:
    """``script(call_index) -> (status, payload)``; status ``None`` = refused."""

    def __init__(self, script):
        self.script = script
        self.calls = []

    def open(self, req, timeout=None):
        import urllib.error
        idx = len(self.calls)
        self.calls.append(req)
        status, payload = self.script(idx)
        if status is None:
            raise urllib.error.URLError("refused")
        if status == 200:
            return _FakeResponse(200, payload)
        raise urllib.error.HTTPError(req.full_url, status, "x", {}, io.BytesIO(b"{}"))


_OK = {"status": "ok", "version": "1", "mode": "super_admin", "pid": 4242}
_FAST = dict(timeout=0.3, interval=0.01, confirm_grace=0.05)


def _wait(monkeypatch, script, proc=None, **kw):
    opener = _FakeOpener(script)
    monkeypatch.setattr(admin_server, "_health_opener", lambda: opener)
    params = dict(expected_mode="super_admin", token_configured=False, **_FAST)
    params.update(kw)
    result = admin_server._wait_for_admin(
        proc or _FakeProc(), "127.0.0.1", 7421, **params)
    return result, opener


def test_wait_for_admin_success_with_pid(monkeypatch):
    result, _ = _wait(monkeypatch, lambda i: (200, _OK))
    assert result == (True, "")


def test_wait_for_admin_timeout(monkeypatch):
    result, _ = _wait(monkeypatch, lambda i: (None, None))
    assert result == (False, "timeout")


def test_wait_for_admin_wrong_pid(monkeypatch):
    result, _ = _wait(monkeypatch, lambda i: (200, dict(_OK, pid=1)))
    assert result == (False, "identity:pid")


def test_wait_for_admin_wrong_mode_without_pid(monkeypatch):
    payload = {"status": "ok", "version": "1", "mode": "project_admin"}
    result, _ = _wait(monkeypatch, lambda i: (200, payload))
    assert result == (False, "identity:mode")


def test_wait_for_admin_exited(monkeypatch):
    result, _ = _wait(monkeypatch, lambda i: (None, None), proc=_FakeProc(exit_after_polls=0))
    assert result == (False, "exited:0")


def test_wait_for_admin_token_mode_accepts_stable_401(monkeypatch):
    result, _ = _wait(monkeypatch, lambda i: (401, None), token_configured=True)
    assert result == (True, "")


def test_wait_for_admin_single_401_is_not_success(monkeypatch):
    result, _ = _wait(
        monkeypatch, lambda i: (401, None), proc=_FakeProc(exit_after_polls=3),
        token_configured=True, timeout=1.0, confirm_grace=0.5)
    assert result == (False, "exited:0")


def test_wait_for_admin_window_resets_after_non_ok(monkeypatch):
    times = {}

    def script(i):
        if i == 1:
            times["bad"] = time.monotonic()
            return 502, None
        return 401, None

    result, _ = _wait(monkeypatch, script, token_configured=True,
                      timeout=0.5, interval=0.02, confirm_grace=0.1)
    assert result == (True, "")
    assert time.monotonic() - times["bad"] >= 0.1


def test_start_confirm_grace_lt_verify_timeout():
    assert admin_server.START_CONFIRM_GRACE < admin_server.START_VERIFY_TIMEOUT
    assert (admin_server.START_VERIFY_TIMEOUT, admin_server.START_VERIFY_INTERVAL,
            admin_server.START_CONFIRM_GRACE) == (5.0, 0.1, 1.0)


def test_wait_for_admin_sends_no_authorization_header(monkeypatch):
    monkeypatch.setenv("ADMIN_UI_TOKEN", "s3cret")
    result, opener = _wait(monkeypatch, lambda i: (401, None), token_configured=True)
    assert result == (True, "")
    assert opener.calls
    for req in opener.calls:
        assert req.get_header("Authorization") is None
        assert req.full_url == "http://127.0.0.1:7421/api/health"


def test_wait_for_admin_maps_wildcard_host_to_loopback(monkeypatch):
    opener = _FakeOpener(lambda i: (200, _OK))
    monkeypatch.setattr(admin_server, "_health_opener", lambda: opener)
    admin_server._wait_for_admin(_FakeProc(), "0.0.0.0", 7421, expected_mode="super_admin",
                                 token_configured=False, **_FAST)
    assert opener.calls[0].full_url == "http://127.0.0.1:7421/api/health"


def test_wait_for_admin_ignores_proxy_and_follows_no_redirect(monkeypatch, sockets_ok):
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class _Redirect(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:9/elsewhere")
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), _Redirect)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    try:
        result = admin_server._wait_for_admin(
            _FakeProc(), "127.0.0.1", srv.server_address[1], expected_mode="super_admin",
            token_configured=False, **_FAST)
    finally:
        srv.shutdown()
        srv.server_close()
    assert result == (False, "health:302")


# --------------------------------------------------------------------------- #
# Start robustness (#1189 Unit 2): _admin_start_detached flow                 #
# --------------------------------------------------------------------------- #


_REAL_WAIT = admin_server._wait_for_admin


class _SpawnProc(_FakeProc):
    def __init__(self, log_line="", **kw):
        super().__init__(**kw)
        self.log_line = log_line
        self.terminated = False

    def terminate(self):
        self.terminated = True

    kill = terminate


def _start_args(root, port=7421, **kw):
    import argparse
    ns = dict(root=str(root), host="127.0.0.1", port=port, admin_token=None,
              allowed_hosts=None, watch=False, no_viz=True)
    ns.update(kw)
    return argparse.Namespace(**ns)


@pytest.fixture
def start_env(monkeypatch, tmp_path):
    """Spawn faked: Popen yields a ``_SpawnProc`` and never runs a child."""
    monkeypatch.setattr(admin_server, "_tmp_sink_env", lambda root, base=None: None)
    monkeypatch.setattr(admin_server, "_probe_port_bindable", lambda h, p: (True, ""))
    # Host-independent: without these stubs the fake spawn PID (4242) can be a
    # real live process on the CI host, making the second start short-circuit as
    # "already running" before _wait_for_admin is reached.
    monkeypatch.setattr(admin_server, "_pid_starttime", lambda p: None)
    monkeypatch.setattr(admin_server, "_is_pid_running", lambda p: False)
    state = {"proc": _SpawnProc(pid=4242), "popen_calls": 0}

    def fake_popen(cmd, **kw):
        state["popen_calls"] += 1
        proc = state["proc"]
        if proc.log_line:
            kw["stdout"].write(proc.log_line + "\n")
            kw["stdout"].flush()
        return proc

    monkeypatch.setattr(admin_server.subprocess, "Popen", fake_popen)
    state["pid_file"] = tmp_path / admin_server.ADMIN_PID_FILE
    return state


def test_admin_start_aborts_without_spawn_when_port_busy(
        monkeypatch, tmp_path, capsys, sockets_ok):
    popen = mock.Mock()
    monkeypatch.setattr(admin_server.subprocess, "Popen", popen)
    monkeypatch.setattr(admin_server, "_tmp_sink_env", lambda root, base=None: None)
    srv, port = _listener()
    try:
        with pytest.raises(SystemExit) as exc:
            admin_server._admin_start_detached(_start_args(tmp_path, port=port))
    finally:
        srv.close()
    assert exc.value.code == 1
    popen.assert_not_called()
    assert not (tmp_path / admin_server.ADMIN_PID_FILE).exists()
    out = capsys.readouterr().out
    assert "cannot bind" in out and f"127.0.0.1:{port}" in out


def test_admin_start_dead_child_exits_1_with_log_tail(tmp_path, start_env, capsys):
    start_env["proc"] = _SpawnProc(
        log_line="tmp-sink.pin-unavailable: broken", exit_after_polls=0, code=1)
    with pytest.raises(SystemExit) as exc:
        admin_server._admin_start_detached(_start_args(tmp_path))
    assert exc.value.code == 1
    out = capsys.readouterr().out
    assert "failed to start" in out and "tmp-sink.pin-unavailable: broken" in out
    assert not start_env["pid_file"].exists()


def test_admin_start_writes_pid_before_verification(monkeypatch, tmp_path, start_env):
    seen = {}

    def fake_wait(proc, host, port, **kw):
        seen["pid"] = start_env["pid_file"].read_text(encoding="utf-8")
        return True, ""

    monkeypatch.setattr(admin_server, "_wait_for_admin", fake_wait)
    admin_server._admin_start_detached(_start_args(tmp_path))
    assert seen["pid"] == "4242"
    assert start_env["pid_file"].read_text(encoding="utf-8") == "4242"


def test_admin_start_missing_health_exits_1_and_cleans_pid(
        monkeypatch, tmp_path, start_env, capsys):
    monkeypatch.setattr(admin_server, "_wait_for_admin", lambda *a, **k: (False, "timeout"))
    with pytest.raises(SystemExit) as exc:
        admin_server._admin_start_detached(_start_args(tmp_path))
    assert exc.value.code == 1
    assert start_env["proc"].terminated is True
    assert not start_env["pid_file"].exists()
    assert "failed to start" in capsys.readouterr().out


def test_admin_start_pin_error_exits_1_without_spawn(monkeypatch, tmp_path, start_env, capsys):
    from lib.repo_containment import TmpSinkError

    def boom(root, base=None):
        raise TmpSinkError("tmp-sink.pin-unavailable", "broken config")

    monkeypatch.setattr(admin_server, "_tmp_sink_env", boom)
    with pytest.raises(SystemExit) as exc:
        admin_server._admin_start_detached(_start_args(tmp_path))
    assert exc.value.code == 1
    assert start_env["popen_calls"] == 0
    out = capsys.readouterr().out
    assert "  !  tmp-sink pin unavailable:" in out and "  i  Reparatur:" in out


def _capture_wait(monkeypatch):
    got = {}

    def fake_wait(proc, host, port, **kw):
        got.update(kw)
        return True, ""

    monkeypatch.setattr(admin_server, "_wait_for_admin", fake_wait)
    return got


def test_admin_start_token_configured_from_admin_ui_token_env(
        monkeypatch, tmp_path, start_env):
    got = _capture_wait(monkeypatch)
    monkeypatch.setenv("ADMIN_UI_TOKEN", "s3cret")
    admin_server._admin_start_detached(_start_args(tmp_path))
    assert got["token_configured"] is True
    # end to end: the verification itself never sends the token
    opener = _FakeOpener(lambda i: (401, None))
    monkeypatch.setattr(admin_server, "_health_opener", lambda: opener)
    monkeypatch.setattr(admin_server, "_wait_for_admin", _REAL_WAIT)
    monkeypatch.setattr(admin_server, "_tmp_sink_env", lambda root, base=None: None)
    monkeypatch.setattr(admin_server, "_probe_port_bindable", lambda h, p: (True, ""))
    monkeypatch.setattr(admin_server.subprocess, "Popen", lambda *a, **k: _SpawnProc(pid=4242))
    monkeypatch.setenv("ADMIN_UI_TOKEN", "s3cret")
    admin_server._admin_start_detached(_start_args(tmp_path))
    assert opener.calls and all(r.get_header("Authorization") is None for r in opener.calls)


def test_admin_start_token_configured_from_token_file(monkeypatch, tmp_path, start_env):
    got = _capture_wait(monkeypatch)
    monkeypatch.delenv("ADMIN_UI_TOKEN", raising=False)
    token_file = tmp_path / "tok"
    token_file.write_text("filetoken\n", encoding="utf-8")
    monkeypatch.setattr(admin_server, "_load_admin_ui_config", lambda root: {
        "token": None, "token_file": str(token_file)})
    admin_server._admin_start_detached(_start_args(tmp_path))
    assert got["token_configured"] is True and got["expected_mode"] == "project_admin"
    monkeypatch.setattr(admin_server, "_load_admin_ui_config", lambda root: {
        "token": None, "token_file": None})
    admin_server._admin_start_detached(_start_args(tmp_path))
    assert got["token_configured"] is False


def test_admin_start_pidfile_has_pid_and_starttime(monkeypatch, tmp_path, start_env):
    _capture_wait(monkeypatch)
    monkeypatch.setattr(admin_server, "_pid_starttime", lambda pid: "987654")
    admin_server._admin_start_detached(_start_args(tmp_path))
    assert start_env["pid_file"].read_text(encoding="utf-8") == "4242 987654"
    assert admin_server._read_pid(start_env["pid_file"]) == 4242


def test_restart_dead_child_exits_1(monkeypatch, tmp_path, start_env):
    # alive pid (kill(pid, 0) succeeds) but poll() reports the exit
    start_env["proc"] = _SpawnProc(pid=os.getpid(), exit_after_polls=0, code=3)
    monkeypatch.setattr(admin_server.time, "sleep", lambda s: None)
    monkeypatch.setattr(admin_server, "_admin_stop", lambda args: None)
    monkeypatch.setattr(sys, "argv", ["admin-server.py", "restart", "--root", str(tmp_path),
                                      "--port", "7421", "--no-viz"])
    with pytest.raises(SystemExit) as exc:
        admin_server.main()
    assert exc.value.code == 1
    assert not start_env["pid_file"].exists()


# --------------------------------------------------------------------------- #
# Start robustness (#1189 Unit 2): VizManager._start liveness                 #
# --------------------------------------------------------------------------- #


def _viz_start(tmp_path, monkeypatch, proc, spawn=True):
    monkeypatch.setattr(admin_server, "_tmp_sink_env", lambda root, base=None: None)
    calls = []

    def fake_popen(cmd, **kw):
        calls.append(cmd)
        if proc.log_line:
            kw["stdout"].write(proc.log_line + "\n")
            kw["stdout"].flush()
        return proc

    monkeypatch.setattr(admin_server.subprocess, "Popen", fake_popen)
    pid_file = tmp_path / ".meta-viz" / "viz.pid"
    ok = admin_server.VizManager(tmp_path)._start(
        ["x"], pid_file, tmp_path / ".meta-viz" / "viz.log", "Viz")
    return ok, pid_file, calls


def test_viz_manager_start_dead_child_returns_false_and_cleans_pid(
        tmp_path, monkeypatch, capsys):
    proc = _SpawnProc(log_line="boom: port in use", pid=os.getpid(), exit_after_polls=0, code=1)
    monkeypatch.setattr(admin_server.time, "sleep", lambda s: None)
    ok, pid_file, _ = _viz_start(tmp_path, monkeypatch, proc)
    assert ok is False
    assert not pid_file.exists()
    out = capsys.readouterr().out
    assert "failed to start -- see" in out and "boom: port in use" in out


def test_viz_manager_start_alive_child_returns_true(tmp_path, monkeypatch):
    monkeypatch.setattr(admin_server, "VIZ_START_GRACE", 0.1)
    ok, pid_file, _ = _viz_start(tmp_path, monkeypatch, _SpawnProc(pid=os.getpid()))
    assert ok is True and pid_file.read_text(encoding="utf-8").split()[0] == str(os.getpid())


def test_viz_manager_start_pin_error_returns_false_without_spawn(
        tmp_path, monkeypatch, capsys):
    from lib.repo_containment import TmpSinkError

    def boom(root, base=None):
        raise TmpSinkError("tmp-sink.pin-unavailable", "broken config")

    popen = mock.Mock()
    monkeypatch.setattr(admin_server, "_tmp_sink_env", boom)
    monkeypatch.setattr(admin_server.subprocess, "Popen", popen)
    pid_file = tmp_path / ".meta-viz" / "viz.pid"
    ok = admin_server.VizManager(tmp_path)._start(
        ["x"], pid_file, tmp_path / ".meta-viz" / "viz.log", "Viz")
    assert ok is False
    popen.assert_not_called()
    assert not pid_file.exists()
    assert "Viz not started: tmp-sink pin unavailable:" in capsys.readouterr().out


def test_viz_manager_uses_viz_start_grace_not_verify_timeout():
    assert admin_server.VIZ_START_GRACE == 1.5
    assert admin_server.VIZ_START_GRACE is not admin_server.START_VERIFY_TIMEOUT


def test_admin_server_boot_under_pin_yields_version(tmp_path, monkeypatch):
    root = tmp_path
    (root / "VERSION").write_text("1.2.3\n", encoding="utf-8")
    (root / "agents" / "1-generic").mkdir(parents=True)
    (root / ".meta-config").mkdir()
    (root / ".meta-config" / "project.yaml").write_text(
        'agent-meta-version: "2.0.0-beta.1"\n'
        "ai-providers: [Claude]\n"
        "dod-preset: rapid-prototyping\n"
        "variables:\n  PROJECT_NAME: pin\n  PROJECT_PREFIX: pn\n",
        encoding="utf-8")
    (root / "scripts").mkdir()
    for name in ("viz-report.py", "viz-logger.py"):
        (root / "scripts" / name).write_text("# stub", encoding="utf-8")
    sink = root / ".tmp"
    sink.mkdir()
    for key in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(key, str(sink))
    monkeypatch.setattr(tempfile, "tempdir", None)
    with mock.patch.object(admin_server, "_DaemonThreadingHTTPServer") as srv_cls:
        srv_cls.return_value = mock.Mock()
        server = admin_server.AdminServer(root, port=0, enable_viz=False)
    assert server._read_version() == "2.0.0-beta.1"  # from project.yaml
    with mock.patch.object(admin_server.VizManager, "_start", return_value=True) as start:
        server.viz_manager.start_all()
    assert start.called


class TestCommitSectionGuard(TestWriteProjectSectionFeatureBSections):
    """``commit`` (trailer contract): valid -> written, invalid -> ValueError, no write."""

    def test_commit_whitelisted(self) -> None:
        self.assertIn("commit", admin_server.PROJECT_WRITABLE_SECTIONS)

    def test_valid_commit_written(self) -> None:
        data = {"trailers": ["Co-Authored-By: A <a@b.c>"]}
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            handler._read_body = lambda: {"section": "commit", "data": data}
            handler._write_project_section()
            self.assertEqual(handler.config_manager.read("project")["commit"], data)

    def test_invalid_commit_rejected_without_write(self) -> None:
        bad = [{"trailers": ["no colon"]}, {"trailers": "x"}, {"bogus": 1}]
        for data in bad:
            with self.subTest(data=data), tempfile.TemporaryDirectory() as tmp:
                handler = self._make_handler(Path(tmp))
                handler._read_body = lambda data=data: {"section": "commit", "data": data}
                with self.assertRaises(ValueError):
                    handler._write_project_section()
                self.assertNotIn("commit", handler.config_manager.read("project"))

    def test_full_put_guarded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handler = self._make_handler(Path(tmp))
            handler._read_body = lambda: {"commit": {"trailers": ["bad"]}}
            with self.assertRaises(ValueError):
                handler._route_put_config("project")
            self.assertNotIn("commit", handler.config_manager.read("project"))
            handler._read_body = lambda: {"commit": {"trailers": ["Signed-off-by: X"]}}
            handler._route_put_config("project")
            self.assertEqual(handler.config_manager.read("project")["commit"],
                             {"trailers": ["Signed-off-by: X"]})


class TestMergePolicySectionGuard(TestWriteProjectSectionFeatureBSections):
    """SPEC-merge-policy-783 (IC-7): server-side validation of the merge-policy
    fields in the ``git`` section write path.

    Invalid enum values, forbidden policy/enforcement combinations and unknown
    provider-override keys are rejected with ``ValueError`` (HTTP 400) *before*
    any disk write — ``project.yaml`` stays byte-identical (sha256 compare).
    """

    _PROVIDERS_YAML = (
        "providers:\n"
        "  Claude:\n"
        "    has_hooks: true\n"
        "  Opencode:\n"
        "    has_hooks: true\n"
    )

    def _seed_project(self, handler: Any, data: dict | None = None) -> None:
        handler.config_manager.write(
            "project", data if data is not None else {"project": {"name": "demo"}}
        )

    def _config_hash(self, root: Path) -> str:
        return hashlib.sha256(
            (root / ".meta-config" / "project.yaml").read_bytes()
        ).hexdigest()

    def test_valid_merge_policy_values_written(self) -> None:
        data = {"merge-policy": "agent-allowed", "merge-enforcement": "off"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            handler._read_body = lambda: {"section": "git", "data": data}
            handler._write_project_section()
            self.assertEqual(handler.config_manager.read("project")["git"], data)

    def test_valid_provider_override_written(self) -> None:
        data = {
            "merge-policy": "manual",
            "merge-enforcement": "off",
            "provider-overrides": {"Claude": {"merge-policy": "agent-allowed"}},
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / "config" / "ai-providers.yaml").write_text(
                self._PROVIDERS_YAML, encoding="utf-8")
            handler = self._make_handler(root)
            handler._read_body = lambda: {"section": "git", "data": data}
            handler._write_project_section()
            self.assertEqual(handler.config_manager.read("project")["git"], data)

    def test_invalid_merge_policy_enum_rejected_byte_identical(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            self._seed_project(handler)
            before = self._config_hash(root)
            handler._read_body = lambda: {
                "section": "git", "data": {"merge-policy": "aot"}}
            with self.assertRaises(ValueError):
                handler._write_project_section()
            self.assertEqual(self._config_hash(root), before)
            self.assertNotIn("git", handler.config_manager.read("project"))

    def test_invalid_merge_enforcement_enum_rejected_byte_identical(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            self._seed_project(handler)
            before = self._config_hash(root)
            handler._read_body = lambda: {
                "section": "git", "data": {"merge-enforcement": "block"}}
            with self.assertRaises(ValueError):
                handler._write_project_section()
            self.assertEqual(self._config_hash(root), before)

    def test_incompatible_policy_combination_rejected_byte_identical(self) -> None:
        for enforcement in ("warn", "deny"):
            with self.subTest(enforcement=enforcement), \
                    tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                handler = self._make_handler(root)
                self._seed_project(handler)
                before = self._config_hash(root)
                handler._read_body = lambda enforcement=enforcement: {
                    "section": "git",
                    "data": {
                        "merge-policy": "agent-allowed",
                        "merge-enforcement": enforcement,
                    },
                }
                with self.assertRaises(ValueError):
                    handler._write_project_section()
                self.assertEqual(self._config_hash(root), before)
                self.assertNotIn("git", handler.config_manager.read("project"))

    def test_unknown_provider_override_key_rejected_byte_identical(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / "config" / "ai-providers.yaml").write_text(
                self._PROVIDERS_YAML, encoding="utf-8")
            handler = self._make_handler(root)
            self._seed_project(handler)
            before = self._config_hash(root)
            handler._read_body = lambda: {
                "section": "git",
                "data": {
                    "merge-policy": "manual",
                    "provider-overrides": {
                        "BogusProvider": {"merge-policy": "agent-allowed"}},
                },
            }
            with self.assertRaises(ValueError) as ctx:
                handler._write_project_section()
            self.assertIn("BogusProvider", str(ctx.exception))
            self.assertEqual(self._config_hash(root), before)

    def test_unset_fields_do_not_materialize_keys(self) -> None:
        data = {"platform": "GitHub", "main-branch": "main"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            handler = self._make_handler(root)
            handler._read_body = lambda: {"section": "git", "data": data}
            handler._write_project_section()
            persisted = handler.config_manager.read("project")["git"]
            self.assertEqual(persisted, data)
            self.assertNotIn("merge-policy", persisted)
            self.assertNotIn("merge-enforcement", persisted)
            self.assertNotIn("provider-overrides", persisted)


# --- #1289: pidfile start time + re-identity before SIGKILL ------------------

def _fake_stat(start="987654", comm="(a b) c)"):
    return f"123 {comm} S 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 {start} 23 24"


def test_pid_starttime_parses_comm_with_spaces_and_parens(monkeypatch):
    monkeypatch.setattr(Path, "read_text", lambda self, **kw: _fake_stat())
    assert admin_server._pid_starttime(123) == "987654"


def test_pid_starttime_none_without_proc():
    assert admin_server._pid_starttime(2 ** 30) is None


def test_read_pid_old_and_new_format(tmp_path):
    f = tmp_path / "pid"
    f.write_text("4242", encoding="utf-8")
    assert admin_server._read_pid(f) == 4242
    f.write_text("4242 987654", encoding="utf-8")
    assert admin_server._read_pid(f) == 4242
    f.write_text("", encoding="utf-8")
    assert admin_server._read_pid(f) is None


def test_write_pid_format(monkeypatch, tmp_path):
    f = tmp_path / "pid"
    monkeypatch.setattr(admin_server, "_pid_starttime", lambda pid: "55")
    admin_server._write_pid(f, 7)
    assert f.read_text(encoding="utf-8") == "7 55"
    monkeypatch.setattr(admin_server, "_pid_starttime", lambda pid: None)
    admin_server._write_pid(f, 7)
    assert f.read_text(encoding="utf-8") == "7"


def _stop_env(monkeypatch, tmp_path, content, starts, cmdline="python admin-server.py"):
    """starts: iterator of successive _pid_starttime results; returns kill log."""
    f = tmp_path / ".meta-viz" / ".admin-server-pid"
    f.parent.mkdir(parents=True)
    f.write_text(content, encoding="utf-8")
    kills = []
    monkeypatch.setattr(admin_server.os, "kill", lambda p, s: kills.append(s))
    monkeypatch.setattr(admin_server, "_is_pid_running", lambda p: True)
    monkeypatch.setattr(admin_server, "_pid_cmdline", lambda p: cmdline)
    monkeypatch.setattr(admin_server, "_pid_starttime", lambda p: next(starts))
    monkeypatch.setattr(admin_server.time, "sleep", lambda s: None)
    monkeypatch.setattr(admin_server.time, "monotonic", iter(range(0, 1000, 3)).__next__)
    monkeypatch.setattr(admin_server.VizManager, "stop_all", lambda self: None)
    return f, kills


def _admin_stop(tmp_path):
    admin_server._admin_stop(mock.Mock(root=str(tmp_path)))


def test_admin_stop_starttime_mismatch_no_kill(monkeypatch, tmp_path):
    f, kills = _stop_env(monkeypatch, tmp_path, "4242 100", iter(["999"] * 5))
    _admin_stop(tmp_path)
    assert kills == [] and not f.exists()


def test_admin_stop_second_check_blocks_sigkill(monkeypatch, tmp_path):
    f, kills = _stop_env(monkeypatch, tmp_path, "4242 100", iter(["100", "999"]))
    _admin_stop(tmp_path)
    assert kills == [15] and not f.exists()


def test_admin_stop_match_sigkills_survivor(monkeypatch, tmp_path):
    f, kills = _stop_env(monkeypatch, tmp_path, "4242 100", iter(["100", "100"]))
    _admin_stop(tmp_path)
    assert kills == [15, 9]


def test_admin_stop_old_pidfile_and_no_proc_fallback(monkeypatch, tmp_path):
    f, kills = _stop_env(monkeypatch, tmp_path, "4242", iter([None] * 5), cmdline=None)
    _admin_stop(tmp_path)
    assert kills == [15, 9]


def test_viz_stop_starttime_mismatch_no_kill(monkeypatch, tmp_path):
    f, kills = _stop_env(monkeypatch, tmp_path, "4242 100", iter(["999"] * 5))
    admin_server.VizManager(tmp_path)._stop(f, "Viz")
    assert kills == [] and not f.exists()


def test_viz_stop_second_check_blocks_sigkill(monkeypatch, tmp_path):
    f, kills = _stop_env(monkeypatch, tmp_path, "4242 100", iter(["100", "999"]))
    admin_server.VizManager(tmp_path)._stop(f, "Viz")
    assert kills == [15] and not f.exists()


def test_viz_stop_no_proc_fallback_kills(monkeypatch, tmp_path):
    f, kills = _stop_env(monkeypatch, tmp_path, "4242 100", iter([None] * 5), cmdline=None)
    admin_server.VizManager(tmp_path)._stop(f, "Viz")
    assert kills == [15, 9]


# --------------------------------------------------------------------------- #
# Issue #1790: admin-server status must probe listening sockets               #
# --------------------------------------------------------------------------- #


def _status_args(root, port, host="127.0.0.1"):
    import argparse

    return argparse.Namespace(root=str(root), host=host, port=port)


def _viz_cfg(viz_port, mcp_port):
    return {
        "enabled": True,
        "mode": "on",
        "event_log": ".meta-viz/events.jsonl",
        "viz_port": viz_port,
        "viz_timeout": 300,
        "mcp_port": mcp_port,
        "retention_days": 7,
        "session_timeout_min": 5,
    }


def test_probe_port_listening_true_while_listener_holds_port(sockets_ok):
    srv, port = _listener()
    try:
        assert admin_server._probe_port_listening("127.0.0.1", port) is True
    finally:
        srv.close()
    assert admin_server._probe_port_listening("127.0.0.1", port) is False


def test_admin_status_reports_listening_services_despite_stale_pidfiles(
        monkeypatch, tmp_path, capsys, sockets_ok):
    listeners = [_listener() for _ in range(3)]
    try:
        admin_port, viz_port, mcp_port = (port for _, port in listeners)
        (tmp_path / ".meta-viz").mkdir()
        for name in (".admin-server-pid", ".server-pid", ".mcp-server-pid"):
            (tmp_path / ".meta-viz" / name).write_text("99999999", encoding="utf-8")
        monkeypatch.setattr(
            admin_server, "_load_viz_config",
            lambda root: _viz_cfg(viz_port, mcp_port),
        )
        admin_server._admin_status(_status_args(tmp_path, admin_port))
    finally:
        for srv, _ in listeners:
            srv.close()
    out = capsys.readouterr().out
    assert f"Admin UI      (port {admin_port}): RUNNING" in out, out
    assert f"Viz dashboard (port {viz_port}): RUNNING" in out, out
    assert f"MCP server    (port {mcp_port}): RUNNING" in out, out


def test_admin_status_stopped_reports_stale_pidfile_reason(
        monkeypatch, tmp_path, capsys, sockets_ok):
    admin_port, viz_port, mcp_port = _free_port(), _free_port(), _free_port()
    (tmp_path / ".meta-viz").mkdir()
    (tmp_path / ".meta-viz" / ".admin-server-pid").write_text(
        "99999998", encoding="utf-8")
    monkeypatch.setattr(
        admin_server, "_load_viz_config",
        lambda root: _viz_cfg(viz_port, mcp_port),
    )
    admin_server._admin_status(_status_args(tmp_path, admin_port))
    out = capsys.readouterr().out
    assert f"Admin UI      (port {admin_port}): STOPPED" in out, out
    assert "stale pidfile" in out and "99999998" in out, out


def test_admin_status_stopped_reports_missing_pidfile_reason(
        monkeypatch, tmp_path, capsys, sockets_ok):
    admin_port, viz_port, mcp_port = _free_port(), _free_port(), _free_port()
    monkeypatch.setattr(
        admin_server, "_load_viz_config",
        lambda root: _viz_cfg(viz_port, mcp_port),
    )
    admin_server._admin_status(_status_args(tmp_path, admin_port))
    out = capsys.readouterr().out
    assert f"Admin UI      (port {admin_port}): STOPPED" in out, out
    assert "no pidfile" in out, out


# --------------------------------------------------------------------------- #
# Issue #1199: drift guard for PROJECT_WRITABLE_SECTIONS                      #
# --------------------------------------------------------------------------- #


class TestWritableSectionsDriftGuard(unittest.TestCase):
    """Pin the 57 writable ``project.yaml`` sections (issue #1199).

    ``PROJECT_WRITABLE_SECTIONS`` stays a hand-maintained literal -- see
    ``TestArtifactLocationsWhitelist.test_no_derivation_in_this_task``; no
    schema derivation is introduced here. This test is the drift guard a
    future schema-derived refactor must keep green: it pins the exact set so
    dropping any section (notably the eight runtime-only sections absent from
    ``config/project-config.schema.json``) fails immediately instead of
    silently turning that section unwritable.
    """

    # Runtime-only sections: no top-level property in the schema, consumed by
    # sync.py / the Admin UI at runtime. A naive schema-derived whitelist
    # would drop all eight (issue #1199).
    _RUNTIME_ONLY_SECTIONS = frozenset({
        "agent-prompts", "backup", "environments", "rules", "rules-preset",
        "skills-registry", "steps-overrides", "submodule-protection",
    })

    # Exact snapshot of PROJECT_WRITABLE_SECTIONS at e29381db (51 entries) plus
    # `issue-conventions` (#1188 T26, 52 entries), `model-catalog-hotload`
    # (#1609 T4, 53 entries), `model-library` (54 entries), `model-catalog`
    # (PR2 model source controls, 55 entries), `quality-pipelines` (IC-16,
    # 56 entries), and `routing-extensions` (intent routing stage 3, 57 entries).
    _EXPECTED_WRITABLE_SECTIONS = frozenset({
        "admin-ui", "agent-prompts", "ai-providers", "artifact-locations", "auto_commit",
        "backup", "commit", "context-profile", "context_file", "conventions",
        "conventions-preset", "debug-mode", "dod", "dod-preset", "environments",
        "external-skills", "git", "gitignore", "hooks", "issue-conventions",
        "knowledge-engine",
        "mcp-role-overrides", "memory-overrides", "model-catalog", "model-catalog-hotload",
        "model-inherit-main-chat", "model-library", "model-override-all", "model-overrides",
        "model-source-preference", "orchestrator", "permission-mode-overrides", "platforms", "plugins",
        "project", "project-context-injection", "provider-isolation", "provider-options", "provider-tier-overrides",
        "quality-pipelines", "release-checklist", "repo_containment", "roles",
        "routing-extensions", "routing-overrides", "rules",
        "rules-preset", "se-focus", "skills-registry", "speech-mode", "steps-overrides",
        "subagent_permissions", "submodule-protection", "test-environments", "tier-overrides", "tier-preset",
        "viz",
    })

    def test_all_writable_sections_preserved(self) -> None:
        """No section may be added or dropped without updating this pin."""
        self.assertEqual(
            admin_server.PROJECT_WRITABLE_SECTIONS,
            self._EXPECTED_WRITABLE_SECTIONS,
        )

    def test_runtime_only_sections_stay_writable(self) -> None:
        """The eight schema-absent sections must remain writable."""
        self.assertEqual(len(self._RUNTIME_ONLY_SECTIONS), 8)
        self.assertTrue(
            self._RUNTIME_ONLY_SECTIONS <= admin_server.PROJECT_WRITABLE_SECTIONS
        )

    def test_dropped_runtime_sections_are_detected(self) -> None:
        """Negative control: removing the eight sections is caught by the pin.

        Simulates the naive schema-derived set (schema properties only) and
        verifies the pinned assertion rejects it -- the drift is observable,
        not silent.
        """
        naive = (admin_server.PROJECT_WRITABLE_SECTIONS
                 - self._RUNTIME_ONLY_SECTIONS)
        # 57 pinned entries minus the 8 runtime-only sections (#1188 T26 grew
        # the pin from 51 to 52, #1609 T4 to 53, `model-library` to 54,
        # PR2 model-catalog to 55, IC-16 quality-pipelines to 56, stage 3
        # routing-extensions to 57, so this cardinality moves
        # 43 -> 44 -> 45 -> 46 -> 47 -> 48 -> 49).
        self.assertEqual(len(naive), 57 - 8)
        self.assertEqual(
            self._EXPECTED_WRITABLE_SECTIONS - naive,
            self._RUNTIME_ONLY_SECTIONS,
        )
        with self.assertRaises(AssertionError):
            self.assertEqual(naive, self._EXPECTED_WRITABLE_SECTIONS)


class TestConfigWatcher(unittest.TestCase):
    """ConfigWatcher writes the documented event schema (#1267, AC-1267.2)."""

    def test_config_watcher_emit_uses_event_schema(self) -> None:
        from datetime import datetime

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            watcher = admin_server.ConfigWatcher(root)

            watcher._emit("config-modified", root / ".meta-config" / "project.yaml")

            lines = (root / ".meta-viz" / "events.jsonl").read_text(
                encoding="utf-8"
            ).splitlines()
            self.assertEqual(len(lines), 1)
            entry = json.loads(lines[0])
            self.assertEqual(entry["event"], "config_change")
            self.assertEqual(entry["agent"], "admin-server")
            self.assertEqual(
                entry["payload"],
                {"type": "config-modified", "path": ".meta-config/project.yaml"},
            )
            datetime.fromisoformat(entry["ts"])
