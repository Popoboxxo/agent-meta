"""Pipeline editor must not inject an empty inline `loop: {}` into loop_ref stages."""
import re
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "docs" / "ui" / "admin-ui.html").read_text(encoding="utf-8")


def test_loop_ref_stage_never_gets_inline_loop():
    # Rendering never creates a loop block, with or without loop_ref. The behaviour
    # check is in test_ui_batch_4_1593_1594.py (round trip through the view).
    assert not re.search(r"stage\.loop\s*=\s*stage\.loop\s*\|\|", HTML)
    assert not re.search(r"stage\.loop\s*(\|\||\?\?)=", HTML)
    assert not re.search(r"if\s*\(\s*!\s*stage\.loop\s*\)\s*\{?\s*stage\.loop\s*=", HTML)
