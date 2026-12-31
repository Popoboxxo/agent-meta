"""Runtime-gate plugin generator contract (Phase 1, enforce shipped since P6).

Covers the capability-gated plugin generator
(SPEC-OPENCODE-RUNTIME-GATE-2026-09-13, IC-08/IC-15) in its shipped,
**enforce** form (P6 live verification 2026-12-16, all P1-P7 green):

- AC-16: a provider with ``has_plugins`` + verified ``plugin_protocol`` gets the
  artifact written and recorded in the ``.agent-meta-managed`` index; without
  the capability no file is written.
- AC-17: flipping ``has_plugins`` off removes the previously managed artifact
  and leaves project-owned files in the plugin directory untouched.
- AC-18: an unknown ``plugin_protocol`` or a missing template warns and writes
  nothing (never silent, never a crash).
- AC-19: the artifact bakes ``MODE=enforce`` and ``STRICT=true`` since the
  P6 real-repo verification (2026-12-16) is green.

The generated v2 artifact registers its permission hook and enforces via
``effect``/``message``; the declarative ``runtime-gate.plugin-mode`` project
key does not override the baked constants.

Run: python -m pytest tests/test_runtime_gate_plugins.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.log import SyncLog
from lib.runtime_gate import (
    PLUGIN_STEM,
    PLUGIN_TEMPLATE_BY_PROTOCOL,
    runtime_gate_plugin_relpath,
    sync_runtime_gate_plugins,
)

_PROVIDER = "ProviderX"
_PLUGIN_REL = Path(".opencode/plugins") / f"{PLUGIN_STEM}.js"


def _pc(**overrides) -> dict:
    pc = {
        "has_plugins": True,
        "plugin_dir": ".opencode/plugins",
        "plugin_ext": ".js",
        "plugin_protocol": "opencode-plugin-js",
    }
    pc.update(overrides)
    return pc


def _sync(project_root: Path, pc: dict, *, agent_meta_root: Path = _REPO_ROOT,
          config: dict | None = None, dry_run: bool = False) -> SyncLog:
    log = SyncLog()
    sync_runtime_gate_plugins(
        agent_meta_root, project_root, config or {}, log, dry_run, _PROVIDER,
        {_PROVIDER: pc},
    )
    return log


def test_plugin_written_when_supported(tmp_path: Path) -> None:
    """AC-16: capability + verified protocol -> artifact written + indexed."""
    project_root = tmp_path / "project"
    log = _sync(project_root, _pc())

    target = project_root / _PLUGIN_REL
    assert target.is_file(), log.warnings
    index = (project_root / ".opencode/plugins/.agent-meta-managed").read_text(
        encoding="utf-8"
    )
    assert f"{PLUGIN_STEM}.js" in index
    assert any("COPY" in action for action in log.actions)


def test_no_plugin_written_without_capability(tmp_path: Path) -> None:
    """AC-16/AC-22: no ``has_plugins`` -> no artifact, no plugin dir."""
    project_root = tmp_path / "project"
    log = _sync(project_root, _pc(has_plugins=False))

    assert not (project_root / _PLUGIN_REL).exists()
    assert not (project_root / ".opencode/plugins").exists()
    assert log.actions == []


def test_plugin_rollback_when_has_plugins_false(tmp_path: Path) -> None:
    """AC-17: capability off removes the managed artifact, keeps project files."""
    project_root = tmp_path / "project"
    _sync(project_root, _pc())
    target = project_root / _PLUGIN_REL
    assert target.is_file()

    owned = project_root / ".opencode/plugins/custom-project-plugin.js"
    owned.write_text("// project-owned\n", encoding="utf-8")

    log = _sync(project_root, _pc(has_plugins=False))

    assert not target.exists()
    assert owned.is_file()
    assert owned.read_text(encoding="utf-8") == "// project-owned\n"
    assert not (project_root / ".opencode/plugins/.agent-meta-managed").exists()
    assert any("DELETE" in action for action in log.actions)


def test_unlink_oserror_during_prune_warns_without_crashing(
    tmp_path: Path, monkeypatch
) -> None:
    project_root = tmp_path / "project"
    _sync(project_root, _pc())
    target = project_root / _PLUGIN_REL
    assert target.is_file()

    original_unlink = Path.unlink

    def _raising_unlink(self, *args, **kwargs):
        if self.resolve() == target.resolve():
            raise PermissionError("locked")
        return original_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", _raising_unlink)
    log = _sync(project_root, _pc(has_plugins=False))

    assert target.is_file()
    assert any("could not remove stale" in w for w in log.warnings)
    # A failed unlink must neither claim a DELETE nor drop the still-present
    # file from the managed index.
    assert not any("DELETE" in action for action in log.actions)
    index = project_root / ".opencode/plugins/.agent-meta-managed"
    assert index.is_file()
    assert target.name in index.read_text(encoding="utf-8")


def test_unknown_protocol_or_missing_template_warns_without_write(
    tmp_path: Path,
) -> None:
    """AC-18: unknown protocol / missing template -> warn, no write, no crash."""
    project_root = tmp_path / "project"
    log = _sync(project_root, _pc(plugin_protocol="bogus-plugin-js"))

    assert not (project_root / _PLUGIN_REL).exists()
    assert any("unsupported plugin_protocol" in w for w in log.warnings)

    empty_root = tmp_path / "empty-agent-meta"
    empty_root.mkdir()
    project_root_2 = tmp_path / "project-2"
    log_2 = _sync(project_root_2, _pc(), agent_meta_root=empty_root)

    assert not (project_root_2 / _PLUGIN_REL).exists()
    assert any("no template" in w for w in log_2.warnings)


def test_missing_plugin_dir_warns_without_write(tmp_path: Path) -> None:
    """IC-08: ``has_plugins`` without a ``plugin_dir`` warns, never silent."""
    project_root = tmp_path / "project"
    log = _sync(project_root, _pc(plugin_dir=""))

    assert not (project_root / ".opencode/plugins").exists()
    assert any("no plugin_dir" in w for w in log.warnings)


def test_plugin_mode_enforce_and_strict_by_default(tmp_path: Path) -> None:
    """AC-19: the artifact bakes ``MODE=enforce`` and ``STRICT=true`` (P6 green)."""
    project_root = tmp_path / "project"
    _sync(project_root, _pc())
    content = (project_root / _PLUGIN_REL).read_text(encoding="utf-8")

    assert 'MODE = "enforce"' in content
    assert 'MODE = "observe"' not in content
    assert "STRICT = true" in content
    assert "STRICT = false" not in content
    assert "{{" not in content


def test_plugin_mode_is_code_baked_and_config_stays_declarative(tmp_path: Path) -> None:
    """AC-19: the declarative project key never overrides the baked enforce mode."""
    for configured in ("observe", "enforce"):
        project_root = tmp_path / f"project-{configured}"
        _sync(
            project_root, _pc(),
            config={"runtime-gate": {"plugin-mode": configured}},
        )
        content = (project_root / _PLUGIN_REL).read_text(encoding="utf-8")

        assert 'MODE = "enforce"' in content
        assert "STRICT = true" in content
        assert 'MODE = "observe"' not in content


def test_agent_allowlist_baked_from_role_registry(tmp_path: Path) -> None:
    """IC-15: the allowlist holds delegated roles, never the entry point."""
    project_root = tmp_path / "project"
    _sync(project_root, _pc())
    content = (project_root / _PLUGIN_REL).read_text(encoding="utf-8")

    assert "AGENT_ALLOWLIST = [" in content
    # orchestrator is addressability: excluded -> an entry point, not delegated
    assert '"orchestrator"' not in content
    assert '"developer"' in content
    assert "AGENT_ALLOWLIST = {{" not in content


def test_agent_allowlist_scoped_to_project_active_roles(tmp_path: Path) -> None:
    """#1717: the allowlist is the project's active roles, not the full inventory."""
    import json
    import re

    project_root = tmp_path / "project"
    _sync(
        project_root, _pc(),
        config={"roles": ["developer", "orchestrator"]},
    )
    content = (project_root / _PLUGIN_REL).read_text(encoding="utf-8")
    match = re.search(r"export const AGENT_ALLOWLIST = (\[.*?\]);", content)
    assert match is not None, content

    assert json.loads(match.group(1)) == ["developer"]
    assert "ai-governance-engineer" not in match.group(1)
    assert "senior-developer" not in match.group(1)


def test_agent_allowlist_fails_closed_on_broken_routing(tmp_path: Path) -> None:
    """A role with missing/malformed routing is not provably delegated -> excluded."""
    from lib.runtime_gate import _plugin_agent_allowlist

    root = tmp_path / "agent-meta"
    (root / "config").mkdir(parents=True)
    (root / "config/role-defaults.yaml").write_text(
        "roles:\n"
        "  developer:\n"
        "    routing:\n"
        "      addressability: keyword\n"
        "  entry-point:\n"
        "    routing:\n"
        "      addressability: excluded\n"
        "  broken-string: not-a-mapping\n"
        "  no-routing:\n"
        "    model: fast\n"
        "  broken-routing:\n"
        "    routing: not-a-mapping\n",
        encoding="utf-8",
    )

    assert _plugin_agent_allowlist(root) == ["developer"]


def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    """``dry_run`` detects but never writes the artifact."""
    project_root = tmp_path / "project"
    _sync(project_root, _pc(), dry_run=True)
    assert not (project_root / ".opencode/plugins").exists()


def test_second_sync_is_idempotent(tmp_path: Path) -> None:
    """A second sync leaves identical content and reports ``unchanged``."""
    project_root = tmp_path / "project"
    _sync(project_root, _pc())
    target = project_root / _PLUGIN_REL
    first = target.read_text(encoding="utf-8")

    log = _sync(project_root, _pc())
    assert target.read_text(encoding="utf-8") == first
    assert bool(log.unchanged)


def test_plugin_relpath_is_config_driven() -> None:
    """IC-08: the relpath derives from config keys only, fail-safe to None."""
    assert runtime_gate_plugin_relpath(_pc()) == (
        f".opencode/plugins/{PLUGIN_STEM}.js"
    )
    assert runtime_gate_plugin_relpath(_pc(has_plugins=False)) is None
    assert runtime_gate_plugin_relpath(_pc(plugin_ext="")) is None
    assert runtime_gate_plugin_relpath(_pc(plugin_dir="")) is None
    assert runtime_gate_plugin_relpath(None) is None
    assert runtime_gate_plugin_relpath({}) is None


def test_template_mapping_targets_existing_plugin_template() -> None:
    """IC-08/IC-15: the protocol maps to the shipped plugin template."""
    rel = PLUGIN_TEMPLATE_BY_PROTOCOL["opencode-plugin-js"]
    template = _REPO_ROOT / rel
    assert template.is_file()
    text = template.read_text(encoding="utf-8")
    assert "tool.execute.before" in text
    assert 'MODE = "observe"' not in text  # mode is substituted, not hard-coded
    assert 'MODE !== "enforce"' in text
    assert "throw new Error" not in text
