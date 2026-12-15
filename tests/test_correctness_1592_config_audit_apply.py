"""Regression tests for issue #1592 (Nachtrag C35).

``apply_audit`` must only disable deprecated role lines inside the top-level
``roles:`` block of ``project.yaml`` -- never a same-named list item in another
section (e.g. ``platforms:`` or a nested block).
"""

from pathlib import Path

from scripts.lib.config_audit_apply import apply_audit
from scripts.lib.config_audit_types import AuditReport


def _report(*roles: str) -> AuditReport:
    report = AuditReport()
    for role in roles:
        report.add("deprecated_roles", "warning", role, f"{role} is deprecated")
    return report


def _write_config(tmp_path: Path, body: str) -> Path:
    path = tmp_path / ".meta-config" / "project.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def test_apply_audit_only_touches_roles_section(tmp_path: Path) -> None:
    """A deprecated role name in any other list must stay untouched."""
    cfg = _write_config(
        tmp_path,
        "platforms:\n"
        "  - old-role\n"
        "roles:\n"
        "  - developer\n"
        "  - old-role\n"
        "quality_pipelines:\n"
        "  feature:\n"
        "    stages:\n"
        "      - old-role\n",
    )

    changed = apply_audit(_report("old-role"), cfg)
    text = cfg.read_text(encoding="utf-8")

    assert changed == 1
    assert "platforms:\n  - old-role\n" in text
    assert "quality_pipelines:\n  feature:\n    stages:\n      - old-role\n" in text
    assert "  - developer\n" in text
    assert "  # - old-role  # AUTO-DISABLED" in text


def test_apply_audit_roles_section_preserved_and_idempotent(tmp_path: Path) -> None:
    """Normal roles list is still disabled, and a second run is a no-op."""
    cfg = _write_config(tmp_path, "roles:\n  - developer\n  - old-role\n")
    report = _report("old-role")

    first = apply_audit(report, cfg)
    after_first = cfg.read_text(encoding="utf-8")
    second = apply_audit(report, cfg)

    assert first == 1
    assert second == 0
    assert "  - developer\n" in after_first
    assert "  # - old-role  # AUTO-DISABLED" in after_first
    assert cfg.read_text(encoding="utf-8") == after_first


def test_apply_audit_roles_block_ends_at_next_top_level_key(tmp_path: Path) -> None:
    """Roles block with inline comment ends at the next top-level key."""
    cfg = _write_config(
        tmp_path,
        "roles:  # active roles\n"
        "  - old-role\n"
        "  - developer\n"
        "# boundary comment\n"
        "\n"
        "platforms:\n"
        "  - old-role\n",
    )

    changed = apply_audit(_report("old-role"), cfg)
    text = cfg.read_text(encoding="utf-8")

    assert changed == 1
    assert "roles:  # active roles\n" in text
    assert "  # - old-role  # AUTO-DISABLED" in text
    assert "platforms:\n  - old-role\n" in text
