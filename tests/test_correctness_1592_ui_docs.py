"""Issue #1592 correctness cluster WP5: C20, C21, C23, C19, C1.

* C20 — provider deactivation checkbox state must be read at save time.
* C21 — remote-access confirmation must be derived from current modal values.
* C23 — replay pause/resume must keep a consistent absolute time base.
* C19 — translate_docs.py writes atomically and exits non-zero on failures.
* C1  — scratch/modify_sync.py uses maxsplit=1 and confines deletes to the
  project root.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
import types
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ADMIN_UI = REPO_ROOT / "docs" / "ui" / "admin-ui.html"
LIVE_DASHBOARD = REPO_ROOT / "docs" / "ui" / "live-dashboard.html"
TRANSLATE_DOCS = REPO_ROOT / "scripts" / "translate_docs.py"
MODIFY_SYNC = REPO_ROOT / "scratch" / "modify_sync.py"


def _slice(text: str, start: str, end: str) -> str:
    assert start in text, f"missing start marker: {start}"
    i = text.index(start)
    j = text.index(end, i)
    return text[i:j]


# ---------------------------------------------------------------------------
# C20 — provider deactivation checkbox state
# ---------------------------------------------------------------------------


def test_c20_deactivation_enabled_tracks_checkbox_and_save():
    html = ADMIN_UI.read_text(encoding="utf-8")
    block = _slice(html, "async function viewProviderDeactivation()", "/* -------------------------- Environment Variables")
    assert "const enabled = deactStatus.enabled === true;" not in block
    assert re.search(r"let enabled = deactStatus\.enabled === true;", block)
    assert re.search(r"onchange:\s*\(ev\)\s*=>\s*\{\s*enabled = ev\.target\.checked;", block)
    assert re.search(r'data\["provider-deactivation"\]\.enabled = enabled;', block)


# ---------------------------------------------------------------------------
# C21 — remote-access confirmation derived at save time
# ---------------------------------------------------------------------------


def test_c21_activates_remote_computed_at_save_time():
    html = ADMIN_UI.read_text(encoding="utf-8")
    block = _slice(html, "function openTestEnvModal(name)", "/* ------------------------------- Gitignore")
    assert not re.search(r"\bconst activatesRemote =", block)
    assert re.search(r"function activatesRemote\(\)\s*\{", block)
    assert re.search(r"if\s*\(\s*activatesRemote\(\)\s*\)\s*\{", block)
    assert "if (activatesRemote) {" not in block


# ---------------------------------------------------------------------------
# C23 — replay pause/resume time base
# ---------------------------------------------------------------------------


def test_c23_replay_resume_uses_absolute_anchor_plus_pause_duration():
    html = LIVE_DASHBOARD.read_text(encoding="utf-8")
    block = _slice(html, "const replay = {", "// Mode switching")
    assert "playAnchorEv:" in block
    assert "const t0Real = new Date(eventsToPlay[0].ts).getTime();" not in block
    assert "rawDelay - this.pausedTotal" not in block
    assert re.search(r"this\.playStartTime \+= pausedDur;", block)
    assert re.search(r"this\.playAnchorEv = new Date\(eventsToPlay\[0\]\.ts\)\.getTime\(\);", block)
    assert re.search(r"this\.pausedAt = performance\.now\(\);", block)
    assert re.search(r"const elapsed = performance\.now\(\) - this\.playStartTime;", block)
    assert re.search(r"const delay = Math\.max\(0, rawDelay - elapsed\);", block)


# ---------------------------------------------------------------------------
# C19 — translate_docs.py atomic write + non-zero exit on failure
# ---------------------------------------------------------------------------


def _load_translate_docs(fake_genai, monkeypatch):
    google_mod = types.ModuleType("google")
    google_mod.generativeai = fake_genai
    monkeypatch.setitem(sys.modules, "google", google_mod)
    monkeypatch.setitem(sys.modules, "google.generativeai", fake_genai)
    spec = importlib.util.spec_from_file_location("translate_docs_1592", TRANSLATE_DOCS)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fake_genai(response_text=None, error=None):
    class _Response:
        text = response_text

    class _Model:
        def generate_content(self, _prompt):
            if error is not None:
                raise error
            return _Response()

    mod = types.ModuleType("google.generativeai")
    mod.configure = lambda **_kw: None
    mod.GenerativeModel = lambda _name: _Model()
    return mod


def test_c19_success_writes_doc_and_exits_zero(tmp_path, monkeypatch, capsys):
    docs = tmp_path / "docs"
    docs.mkdir()
    doc = docs / "guide.md"
    doc.write_text("Hallo Welt", encoding="utf-8")

    mod = _load_translate_docs(_fake_genai(response_text="Hello World"), monkeypatch)
    rc = mod.main(docs)
    out = capsys.readouterr().out
    assert rc == 0
    assert doc.read_text(encoding="utf-8") == "Hello World"
    assert f"✅ Success: {doc}" in out
    assert [p.name for p in docs.iterdir()] == ["guide.md"]


def test_c19_failure_keeps_source_and_exits_nonzero(tmp_path, monkeypatch, capsys):
    docs = tmp_path / "docs"
    docs.mkdir()
    doc = docs / "guide.md"
    doc.write_text("Hallo Welt", encoding="utf-8")

    mod = _load_translate_docs(_fake_genai(error=RuntimeError("boom")), monkeypatch)
    rc = mod.main(docs)
    out = capsys.readouterr().out
    assert rc != 0
    assert doc.read_text(encoding="utf-8") == "Hallo Welt"
    assert "❌ Failed to translate" in out
    assert [p.name for p in docs.iterdir()] == ["guide.md"]


def test_c19_uses_atomic_temp_replace(tmp_path, monkeypatch):
    docs = tmp_path / "docs"
    docs.mkdir()
    doc = docs / "guide.md"
    doc.write_text("Hallo", encoding="utf-8")

    mod = _load_translate_docs(_fake_genai(response_text="Hi"), monkeypatch)
    assert mod.main(docs) == 0
    src = TRANSLATE_DOCS.read_text(encoding="utf-8")
    assert "os.replace(" in src
    assert "tempfile.mkstemp(" in src
    assert doc.read_text(encoding="utf-8") == "Hi"


# ---------------------------------------------------------------------------
# C1 — scratch/modify_sync.py maxsplit + containment guard
# ---------------------------------------------------------------------------


def _search_str_from_script() -> str:
    src = MODIFY_SYNC.read_text(encoding="utf-8")
    m = re.search(r'search_str = "(.*?)"\n', src, re.DOTALL)
    assert m, "search_str literal not found"
    return bytes(m.group(1), "utf-8").decode("unicode_escape")


def test_c1_preserves_content_after_second_occurrence(tmp_path):
    search_str = _search_str_from_script()
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    original = (
        "HEAD\n"
        + search_str
        + "\nMIDDLE\n"
        + search_str
        + "\nTAIL_MARKER_1592\n"
    )
    sync_py = scripts / "sync.py"
    sync_py.write_text(original, encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, str(MODIFY_SYNC)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert proc.returncode == 0, proc.stderr
    assert "Injected cleanup logic." in proc.stdout
    written = sync_py.read_text(encoding="utf-8")
    assert "TAIL_MARKER_1592" in written
    assert written.count(search_str) == 2
    assert written.startswith("HEAD\n")
    assert "MIDDLE\n" in written


def test_c1_uses_maxsplit_and_root_containment_guards():
    src = MODIFY_SYNC.read_text(encoding="utf-8")
    assert "content.split(search_str, 1)" in src
    assert src.count("is_relative_to") >= 2
    assert src.count("resolve()") >= 3  # project_root + agents_dir + context_file
    rmtree_idx = src.index("shutil.rmtree(agents_dir)")
    unlink_idx = src.index("context_file.unlink()")
    assert "is_relative_to" in src[:rmtree_idx]
    assert "is_relative_to" in src[:unlink_idx]
    assert src[:unlink_idx].count("is_relative_to") >= 2
