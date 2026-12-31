"""Pipeline editor must not inject an empty inline `loop: {}` into loop_ref stages."""
import re
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "docs" / "ui" / "admin-ui.html").read_text(encoding="utf-8")


def test_loop_ref_stage_never_gets_inline_loop():
    inject = HTML.index("stage.loop = stage.loop || {};")
    guard = HTML.rindex('stage.mode === "loop" && stage.loop_ref', 0, inject)
    # the loop_ref branch must precede the injecting branch, with nothing in between assigning stage.loop
    assert "stage.loop =" not in HTML[guard:inject]
    assert re.search(r'else if \(stage\.mode === "loop"\) \{\s*stage\.loop = ', HTML)
