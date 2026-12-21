"""Security rest, findings 5-8 of audit #1593.

Focused regression tests for the remaining fail-open findings:

5. ``scripts/lib/mcp.py`` — an unparseable ``secrets.local.yaml`` must abort
   with an explicit error instead of being treated as an empty mapping (a
   silent empty would re-append empty keys and shadow filled-in values).
6. ``scripts/lib/skills.py`` — the ``load_provider_capabilities`` call catches
   only expected registry-read errors and surfaces them; anything else
   propagates (no blind ``except Exception`` around a permission input).
7. ``scripts/admin-server.py`` — a ``PROJECT_FILES`` config (``.meta-config``,
   can hold plaintext secrets) is created owner-only *before* the first byte,
   so no umask-derived permission window exists and no ``chmod``-after-replace
   is needed to close it.
8. ``hooks/1-generic/lib/kernel/__init__.py`` — a write event without a target
   path is denied (fail closed) and matches the deployed hook, which blocks an
   empty target.
"""
from __future__ import annotations

import importlib.util
import json
import os
import stat
import sys
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_HOOK_LIB_DIR = _PROJECT_ROOT / "hooks" / "1-generic" / "lib"

for _path in (_PROJECT_ROOT / "scripts", _HOOK_LIB_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from lib import mcp, providers, skills  # noqa: E402
from lib.errors import SyncError  # noqa: E402
import hook_containment_path  # noqa: E402
import kernel  # noqa: E402
from kernel import model  # noqa: E402


def _load_admin_server():
    """Load ``scripts/admin-server.py`` (hyphen prevents a normal import)."""
    module_name = "admin_server_sec_rest_2"
    if module_name in sys.modules:
        return sys.modules[module_name]
    spec = importlib.util.spec_from_file_location(
        module_name, _PROJECT_ROOT / "scripts" / "admin-server.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


class _StubLog:
    """Minimal SyncLog stand-in that records every emitted line."""

    def __init__(self) -> None:
        self.warnings: list[str] = []
        self.notes: list[str] = []

    def warning(self, message: str) -> None:
        self.warnings.append(message)

    def note(self, *args, **kwargs) -> None:  # noqa: D401 - test double
        self.notes.append(" ".join(str(a) for a in args))

    def action(self, *args, **kwargs) -> None:
        self.notes.append(" ".join(str(a) for a in args))

    def skip(self, *args, **kwargs) -> None:
        self.notes.append(" ".join(str(a) for a in args))

    def note_unchanged(self, *args, **kwargs) -> None:
        self.notes.append(" ".join(str(a) for a in args))


class _ActiveSetStub:
    """Active-set double: no listed roles, nothing active."""

    raw_roles = None

    def has(self, _name: str) -> bool:
        return False


# ---------------------------------------------------------------------------
# Finding 5 — unparseable secrets.local.yaml is an error, never "empty"
# ---------------------------------------------------------------------------
class TestSecretsTemplateFailClosed:
    def _secrets_file(self, root: Path, content: str) -> Path:
        target = root / ".meta-config" / "secrets.local.yaml"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def test_unparseable_yaml_raises_and_leaves_file_untouched(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(
            mcp, "_required_secrets_by_server", lambda *a, **k: {"gh": ["TOKEN"]}
        )
        target = self._secrets_file(tmp_path, "token: [unclosed\n")
        with pytest.raises(SyncError) as excinfo:
            mcp.sync_secrets_template(Path("."), tmp_path, {}, _StubLog(), dry_run=False)
        assert "secrets.local.yaml" in str(excinfo.value)
        # No silent-empty rewrite: no empty key was appended next to the broken
        # document (that would shadow a filled-in value on the next load).
        assert target.read_text(encoding="utf-8") == "token: [unclosed\n"

    def test_non_mapping_document_raises(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            mcp, "_required_secrets_by_server", lambda *a, **k: {"gh": ["TOKEN"]}
        )
        self._secrets_file(tmp_path, "- just\n- a list\n")
        with pytest.raises(SyncError):
            mcp.sync_secrets_template(Path("."), tmp_path, {}, _StubLog(), dry_run=False)

    def test_empty_file_is_not_an_error(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            mcp, "_required_secrets_by_server", lambda *a, **k: {"gh": ["TOKEN"]}
        )
        target = self._secrets_file(tmp_path, "")
        mcp.sync_secrets_template(Path("."), tmp_path, {}, _StubLog(), dry_run=False)
        assert 'TOKEN: ""' in target.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Finding 6 — capability lookup: expected errors surfaced, the rest propagate
# ---------------------------------------------------------------------------
class TestCapabilityLoadNotBlind:
    def _sync(self, tmp_path, log):
        skills.sync_external_skills_for_provider(
            _PROJECT_ROOT,
            tmp_path,
            {},
            {},
            log,
            False,
            "claude",
            {"claude": {"agents_dir": ".claude/agents", "skills_dir": ".claude/skills"}},
            active_set=_ActiveSetStub(),
        )

    def test_expected_read_error_is_surfaced(self, tmp_path, monkeypatch):
        def boom(*_args, **_kwargs):
            raise SyncError("Invalid YAML in 'config/provider-capabilities.yaml'")

        monkeypatch.setattr(providers, "load_provider_capabilities", boom)
        log = _StubLog()
        self._sync(tmp_path, log)
        assert any(
            "Provider capabilities unavailable" in message for message in log.warnings
        )

    def test_unexpected_error_propagates(self, tmp_path, monkeypatch):
        def boom(*_args, **_kwargs):
            raise RuntimeError("unexpected boom")

        monkeypatch.setattr(providers, "load_provider_capabilities", boom)
        with pytest.raises(RuntimeError):
            self._sync(tmp_path, _StubLog())


# ---------------------------------------------------------------------------
# Finding 7 — secrets-bearing config is owner-only from creation on
# ---------------------------------------------------------------------------
class TestProjectConfigWritePermissions:
    def test_temp_file_is_owner_only_before_replace(self, tmp_path):
        admin_server = _load_admin_server()
        (tmp_path / ".meta-config").mkdir()
        manager = admin_server.ConfigManager(tmp_path, mode="project_admin")
        observed: list[int] = []
        real_replace = os.replace

        def recording_replace(src, dst, *args, **kwargs):
            observed.append(stat.S_IMODE(os.stat(src).st_mode))
            return real_replace(src, dst, *args, **kwargs)

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(admin_server.os, "replace", recording_replace)
            manager.write("project", {"admin-ui": {"token": "secret123"}})

        assert observed, "os.replace was never called"
        assert observed == [0o600]
        assert stat.S_IMODE((tmp_path / ".meta-config" / "project.yaml").stat().st_mode) == 0o600

    def test_world_readable_target_is_tightened_by_the_write(self, tmp_path):
        admin_server = _load_admin_server()
        meta = tmp_path / ".meta-config"
        meta.mkdir()
        target = meta / "project.yaml"
        target.write_text("admin-ui:\n  token: old\n", encoding="utf-8")
        os.chmod(target, 0o644)

        manager = admin_server.ConfigManager(tmp_path, mode="project_admin")
        manager.write("project", {"admin-ui": {"token": "new"}})

        assert stat.S_IMODE(target.stat().st_mode) == 0o600

    def test_super_admin_config_keeps_its_open_mode(self, tmp_path):
        admin_server = _load_admin_server()
        (tmp_path / "config").mkdir()
        manager = admin_server.ConfigManager(tmp_path, mode="super_admin")
        manager.write("role-defaults", {"roles": []})
        mode = stat.S_IMODE((tmp_path / "config" / "role-defaults.yaml").stat().st_mode)
        assert mode != 0o600


# ---------------------------------------------------------------------------
# Finding 8 — write event without a path is denied (kernel + hook parity)
# ---------------------------------------------------------------------------
class TestKernelWriteWithoutPath:
    def test_kernel_denies_path_less_write(self, tmp_path):
        decision = kernel.decide(
            model.NormEvent(tool_kind="write", project_dir=str(tmp_path))
        )
        assert decision.outcome == "deny"
        assert decision.reason == "kernel.write-no-path"

    def test_empty_path_string_is_denied_too(self, tmp_path):
        decision = kernel.decide(
            model.NormEvent(tool_kind="write", path="", project_dir=str(tmp_path))
        )
        assert decision.outcome == "deny"
        assert decision.reason == "kernel.write-no-path"

    def test_deployed_hook_blocks_an_empty_target(self, tmp_path):
        """Parity: the deployed path gate already returns BLOCK for ''."""
        verdict = hook_containment_path.path_verdict(
            str(tmp_path), str(tmp_path), True, ".tmp", ""
        )
        assert verdict == "BLOCK"

    def test_cli_denies_path_less_write(self, capsys):
        payload = json.dumps({"tool_kind": "write", "project_dir": "/tmp/project"})
        assert kernel.cli.main([], payload) == 0
        decision = json.loads(capsys.readouterr().out)
        assert decision["outcome"] == "deny"
        assert decision["reason"] == "kernel.write-no-path"
