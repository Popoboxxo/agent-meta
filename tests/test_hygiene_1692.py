"""#1692: sync-backup files are not agents; tmp-sink.path alias not materialized."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from lib.agent_report import _measure_provider_dir, measure_description_index  # noqa: E402
from lib.repo_containment import default_repo_containment_block  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def test_backup_files_not_loaded_as_agents(tmp_path):
    body = "---\nname: x\ndescription: d\n---\nbody\n"
    (tmp_path / "x.md").write_text(body)
    (tmp_path / "x.md.sync-backup-20260101-000000").write_text(body)
    assert set(_measure_provider_dir(tmp_path)) == {"x"}
    assert set(measure_description_index(tmp_path)) == {"x"}


def test_default_block_has_no_deprecated_path_alias():
    assert "path" not in default_repo_containment_block()["tmp-sink"]


def test_example_template_has_no_active_tmp_sink_path():
    text = (ROOT / "templates/configs/project.yaml.example").read_text()
    sink = text.split("  tmp-sink:\n", 1)[1].split("\n\n", 1)[0]
    assert not [l for l in sink.splitlines() if l.startswith("    path:")]
