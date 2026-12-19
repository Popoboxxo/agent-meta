"""CSafeLoader parity and AST guard for the central ``io.yaml_safe_load``.

Spec: docs/specs/2026-11-28-perf-test-cycles-spec.md (C1, AC 1-4).

Contract (B3/N4): exception TYPE and ``problem_mark`` line/column for the
cases where libyaml and the pure-Python scanner agree; ``str(exc)`` text is
NOT part of the contract. Known divergent cases are listed explicitly in
``_POSITION_DIVERGENT`` / ``_PARSE_DIVERGENT`` and assert only type + prefix.
"""
import ast
import subprocess
import sys
import types
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import io as lib_io  # noqa: E402
from lib import yaml_cache as lib_yaml_cache  # noqa: E402
from lib.frontmatter import _fm_inner, _split_frontmatter  # noqa: E402
from lib.io import SyncError, _load_yaml_or_json, load_yaml_file  # noqa: E402

_LIB_DIR = _REPO_ROOT / "scripts" / "lib"

# --- failure corpus: (id, text) ---------------------------------------------
_INVALID_CASES = {
    "unclosed-flow-seq": "key: [unclosed\n  other: :\n",
    "unclosed-flow-seq-short": "key: [unclosed\n",
    "project-unclosed": "project: [unclosed\n",
    "colon-bracket-broken": ": [broken",
    "not-valid-nested": "repos: [this is: not: valid: yaml",
    "tab-indent": "a:\n\tb: 1\n",
    "bad-indent": "a:\n  b: 1\n c: 2\n",
    "nested-colon": "a: b: c\n",
    "unknown-alias": "a: *nope\n",
    "unterminated-dq": 'a: "abc\n',
    "unexpected-char": "a: @x\n",
    "multi-doc": "a: 1\n---\nb: 2\n",
    "seq-then-map": "- a\nb: 1\n",
    "block-end-expected": "a:\n  - x\n y: 1\n",
    "unclosed-flow-map": "a: {x: 1\nb: 2\n",
}
# Documented N4 rule-(2) exceptions: libyaml reports a different position.
# (text, SafeLoader (line, col), CSafeLoader (line, col)) -- 1-based.
_POSITION_DIVERGENT = {
    "brace-broken": ("{broken", (1, 8), (2, 1)),
    "bad-escape-dq": ('a: "\\q"\n', (1, 6), (1, 5)),
}
# Documented R1 finding: libyaml rejects an unknown directive, the
# pure-Python SafeLoader accepts it. Never occurs in framework YAML.
_PARSE_DIVERGENT = {"unknown-directive": "%FOO\n---\na: 1\n"}

_needs_libyaml = pytest.mark.skipif(
    not getattr(yaml, "__with_libyaml__", False), reason="libyaml not available"
)


def _mark(loader, text):
    try:
        yaml.load(text, Loader=loader)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        return type(exc), ((mark.line + 1, mark.column + 1) if mark else None)
    return None, None


# --- AC 1 / AC 2 -------------------------------------------------------------

@_needs_libyaml
def test_safe_loader_is_csafeloader_when_libyaml_available():
    assert lib_io._SAFE_LOADER is yaml.CSafeLoader


def test_select_safe_loader_falls_back_without_csafeloader():
    fake = types.SimpleNamespace(SafeLoader=yaml.SafeLoader)
    assert lib_io._select_safe_loader(fake) is yaml.SafeLoader


def test_select_safe_loader_prefers_csafeloader_when_present():
    sentinel = type("FakeC", (), {})
    fake = types.SimpleNamespace(SafeLoader=yaml.SafeLoader, CSafeLoader=sentinel)
    assert lib_io._select_safe_loader(fake) is sentinel


def test_load_yaml_file_works_with_pure_python_loader(tmp_path, monkeypatch, recwarn, capsys):
    path = tmp_path / "ok.yaml"
    path.write_text("a: 1\nb: [x, y]\n", encoding="utf-8")
    expected = load_yaml_file(path)
    # Patch the DEFINING module: ``yaml_safe_load`` reads its own module global.
    monkeypatch.setattr(lib_yaml_cache, "_SAFE_LOADER", yaml.SafeLoader)
    assert load_yaml_file(path) == expected == {"a": 1, "b": ["x", "y"]}
    assert lib_io.yaml_safe_load("x: 1") == {"x": 1}
    assert len(recwarn) == 0
    assert capsys.readouterr().err == ""


def test_all_loader_paths_use_safe_loader_constant(tmp_path, monkeypatch):
    """yaml_safe_load, load_yaml_file and _load_yaml_or_json must route
    through ``_SAFE_LOADER`` (not through plain ``yaml.safe_load``)."""
    used = []

    class SpyLoader(yaml.SafeLoader):
        def __init__(self, stream):
            used.append(1)
            super().__init__(stream)

    # One fresh file per loader path: the parse cache (C2) would otherwise
    # serve the second/third loader from the first parse and hide the spy.
    file_loader_path = tmp_path / "ok-file-loader.yaml"
    file_loader_path.write_text("a: 1\n", encoding="utf-8")
    or_json_path = tmp_path / "ok-or-json.yaml"
    or_json_path.write_text("a: 1\n", encoding="utf-8")
    lib_yaml_cache._testing.clear_cache()
    monkeypatch.setattr(lib_yaml_cache, "_SAFE_LOADER", SpyLoader)
    assert lib_io.yaml_safe_load("a: 1") == {"a": 1}
    assert len(used) == 1
    assert load_yaml_file(file_loader_path) == {"a": 1}
    assert len(used) == 2
    assert _load_yaml_or_json(or_json_path)[0] == {"a": 1}
    assert len(used) == 3


def test_yaml_safe_load_semantics():
    assert lib_io.yaml_safe_load("") is None
    assert lib_io.yaml_safe_load("a: 1") == {"a": 1}
    assert lib_io.yaml_safe_load(b"a: 1") == {"a": 1}


def test_yaml_safe_load_without_pyyaml_raises_sync_error(monkeypatch):
    monkeypatch.setattr(lib_yaml_cache, "_YAML_AVAILABLE", False)
    with pytest.raises(SyncError, match="PyYAML not installed"):
        lib_io.yaml_safe_load("a: 1")


# --- AC 3 (io.py call sites) -------------------------------------------------

@_needs_libyaml
@pytest.mark.parametrize("case", sorted(_INVALID_CASES))
def test_error_type_and_position_identical(case):
    text = _INVALID_CASES[case]
    assert _mark(yaml.SafeLoader, text) == _mark(yaml.CSafeLoader, text)
    assert _mark(yaml.CSafeLoader, text)[0] is not None


@_needs_libyaml
@pytest.mark.parametrize("case", sorted(_POSITION_DIVERGENT))
def test_documented_position_divergence_keeps_error_type(case):
    text, py_pos, c_pos = _POSITION_DIVERGENT[case]
    py_type, py_found = _mark(yaml.SafeLoader, text)
    c_type, c_found = _mark(yaml.CSafeLoader, text)
    assert py_type is c_type is not None
    assert py_found == py_pos and c_found == c_pos


@_needs_libyaml
def test_documented_parse_divergence_unknown_directive():
    text = _PARSE_DIVERGENT["unknown-directive"]
    assert yaml.load(text, Loader=yaml.SafeLoader) == {"a": 1}
    with pytest.raises(yaml.YAMLError):
        yaml.load(text, Loader=yaml.CSafeLoader)


@pytest.mark.parametrize("case", sorted(_INVALID_CASES))
def test_load_yaml_file_error_prefix_and_location(case, tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text(_INVALID_CASES[case], encoding="utf-8")
    _, pos = _mark(yaml.SafeLoader, _INVALID_CASES[case])
    with pytest.raises(SyncError) as exc:
        load_yaml_file(path, on_error="raise")
    msg = str(exc.value)
    assert msg.startswith(f"Invalid YAML in '{path}'")
    assert isinstance(exc.value.__context__, yaml.YAMLError)
    if pos is not None:
        assert f"(line {pos[0]}, col {pos[1]})" in msg


@pytest.mark.parametrize("case", sorted(_INVALID_CASES))
def test_load_yaml_or_json_error_prefix_without_location(case, tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text(_INVALID_CASES[case], encoding="utf-8")
    with pytest.raises(SyncError) as exc:
        _load_yaml_or_json(path)
    assert str(exc.value).startswith(f"Invalid YAML in '{path}': ")
    assert isinstance(exc.value.__cause__, yaml.YAMLError)


@pytest.mark.parametrize("case", sorted(_POSITION_DIVERGENT))
def test_divergent_cases_assert_only_prefix_and_type(case, tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text(_POSITION_DIVERGENT[case][0], encoding="utf-8")
    with pytest.raises(SyncError) as exc:
        load_yaml_file(path, on_error="raise")
    assert str(exc.value).startswith(f"Invalid YAML in '{path}'")
    assert isinstance(exc.value.__context__, yaml.YAMLError)


# --- AC 4 corpus parity ------------------------------------------------------

def _tracked(*patterns):
    out = subprocess.run(
        ["git", "ls-files", "-z", "--", *patterns],
        cwd=_REPO_ROOT, capture_output=True, check=True,
    ).stdout.decode("utf-8")
    return [_REPO_ROOT / p for p in out.split("\0") if p]


def _corpus():
    items = []
    for path in _tracked("*.yaml", "*.yml"):
        if path.is_file():
            items.append((str(path.relative_to(_REPO_ROOT)), path.read_text(encoding="utf-8")))
    for path in _tracked(
        "agents/**/*.md", "snippets/**/*.md", "rules/**/*.md",
        "commands/**/*.md", "skills/**/*.md",
    ):
        if not path.is_file():
            continue
        block, _ = _split_frontmatter(path.read_text(encoding="utf-8"))
        if block:
            items.append((str(path.relative_to(_REPO_ROOT)) + "#frontmatter", _fm_inner(block)))
    return items


def _outcome(loader, text):
    try:
        return ("ok", yaml.load(text, Loader=loader))
    except yaml.YAMLError as exc:
        return ("err", type(exc))


@_needs_libyaml
def test_corpus_csafeloader_equals_safeloader():
    corpus = _corpus()
    assert len(corpus) > 100
    mismatches = [
        name for name, text in corpus
        if _outcome(yaml.SafeLoader, text) != _outcome(yaml.CSafeLoader, text)
    ]
    assert mismatches == []


# --- AST guard (AC 4) --------------------------------------------------------

# Final allowlist (spec AC 4): modules allowed to call ``safe_load`` directly.
# Paths are relative to ``scripts/`` (the scan covers ``scripts/*.py`` and
# ``scripts/lib/**/*.py``). ``lib/yaml_cache.py`` is the single definition site
# of the safe-loader call; the round-trip modules are permanent parity
# exceptions, never migrated.
_PERMANENT_ALLOWLIST = {
    "lib/yaml_patch.py", "lib/yaml_roundtrip.py", "lib/yaml_cache.py",
}
# Exempt from the stale-entry check: these modules *define* the loader instead
# of calling ``safe_load`` (``yaml_cache.py`` calls
# ``_yaml.load(..., Loader=_SAFE_LOADER)``), so they can never appear in
# ``_safe_load_calls()``. The offender check below still scans the full
# allowlist, so a ``safe_load`` call in any of these files stays governed.
_LOADER_DEFINITION_MODULES = {"lib/yaml_cache.py"}
# Modules migrated in T6 (G4); io must not import them back (cycle guard).
_G4_MODULES = {
    "meta_optimizer.py", "context_report.py", "commands.py",
    "repo_containment.py", "artifact_locations.py", "artifact_migration.py",
}
# Machine-readable marker for a deliberate direct ``safe_load`` that parses a
# STRING/SUBSTRING (frontmatter text, an inline YAML block), never a file.
# The hit counts as governed when this marker sits on the call's source line or
# the immediately preceding line.
_SUBSTRING_MARKER = "yaml-substring-parser:"
_SCRIPTS_DIR = _REPO_ROOT / "scripts"


def _has_substring_marker(lines, lineno):
    """True when the marker is on the hit line (1-based) or the line before."""
    for idx in (lineno - 1, lineno - 2):
        if 0 <= idx < len(lines) and _SUBSTRING_MARKER in lines[idx]:
            return True
    return False


def _is_safe_load_call(node):
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    return (
        isinstance(func, ast.Attribute)
        and func.attr == "safe_load"
        and isinstance(func.value, ast.Name)
        and func.value.id in {"yaml", "_yaml"}
    ) or (isinstance(func, ast.Name) and func.id == "safe_load")


def _safe_load_hits():
    """``[(relpath_to_scripts, lineno, marked)]`` for direct ``safe_load`` calls.

    Scope: top-level ``scripts/*.py`` (non-recursive) plus ``scripts/lib/**``,
    normalized relative to ``scripts/`` (e.g. ``admin-server.py``,
    ``lib/yaml_patch.py``). ``marked`` is the substring-parser annotation.
    """
    paths = sorted(_SCRIPTS_DIR.glob("*.py")) + sorted(_LIB_DIR.rglob("*.py"))
    hits = []
    for path in paths:
        lines = path.read_text(encoding="utf-8").splitlines()
        tree = ast.parse("\n".join(lines), filename=str(path))
        rel = path.relative_to(_SCRIPTS_DIR).as_posix()
        for node in ast.walk(tree):
            if _is_safe_load_call(node):
                hits.append((rel, node.lineno, _has_substring_marker(lines, node.lineno)))
    return hits


def _safe_load_calls():
    """``[(relpath_to_scripts, lineno)]`` of every direct ``safe_load`` call."""
    return [(rel, lineno) for rel, lineno, _ in _safe_load_hits()]


def _unmarked_offenders():
    """Hits outside the permanent allowlist without the substring marker."""
    return [
        (rel, lineno) for rel, lineno, marked in _safe_load_hits()
        if rel not in _PERMANENT_ALLOWLIST and not marked
    ]


def test_ast_guard_only_allowlisted_or_marked_files_call_safe_load():
    assert _unmarked_offenders() == []


def test_ast_guard_io_py_has_no_direct_safe_load():
    assert [h for h in _safe_load_calls() if h[0] == "lib/io.py"] == []


def test_ast_guard_allowlist_has_no_stale_entries():
    present = {f for f, _ in _safe_load_calls()}
    stale = _PERMANENT_ALLOWLIST - present - _LOADER_DEFINITION_MODULES
    assert stale == set()


def test_ast_guard_scan_covers_top_level_scripts():
    """The extended scope is real: top-level ``scripts/*.py`` are scanned."""
    files = {f for f, _, _ in _safe_load_hits()}
    assert "admin-server.py" in files          # top-level script, has hits
    assert "lib/yaml_patch.py" in files        # lib package, has hits
    assert all("/" not in f or f.startswith("lib/") for f in files)


def test_ast_guard_admin_server_substring_exceptions_are_marked():
    """Non-vacuity: exactly the 4 intentional admin-server exceptions are marked."""
    marked = [(f, ln) for f, ln, m in _safe_load_hits() if m]
    admin_marked = [h for h in marked if h[0] == "admin-server.py"]
    assert len(admin_marked) == 4
    # ...and the marker never leaks into a whole-file allowlist.
    assert "admin-server.py" not in _PERMANENT_ALLOWLIST


def test_io_has_no_back_imports_of_target_modules():
    """io must not import any module it serves (cycle guard)."""
    targets = {Path(f).stem for f in _G4_MODULES} | {"yaml_patch", "yaml_roundtrip"}
    tree = ast.parse((_LIB_DIR / "io.py").read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[-1] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported |= {(node.module or "").split(".")[-1]}
            imported |= {a.name for a in node.names}
    assert imported & targets == set()


# --- AC 3 per G1 call site (T2) ---------------------------------------------

_BAD_YAML = "key: [unclosed\n  other: :\n"
_BAD_FM = "---\nname: [unclosed\n  other: :\n---\nbody\n"


def _g1_spy(monkeypatch, module):
    """Count calls routed through ``io.yaml_safe_load`` imported in *module*."""
    calls = []
    real = module.yaml_safe_load

    def spy(stream):
        calls.append(1)
        return real(stream)

    monkeypatch.setattr(module, "yaml_safe_load", spy)
    return calls


def test_g1_config_load_config_uses_central_loader_and_reports_location(tmp_path, monkeypatch, capsys):
    from lib import config as cfg

    calls = _g1_spy(monkeypatch, cfg)
    ok = tmp_path / "ok.yaml"
    ok.write_text("a: 1\n", encoding="utf-8")
    assert cfg.load_config(ok) == {"a": 1}
    assert len(calls) == 1
    bad = tmp_path / "bad.yaml"
    bad.write_text(_BAD_YAML, encoding="utf-8")
    _, pos = _mark(yaml.SafeLoader, _BAD_YAML)
    with pytest.raises(SystemExit):
        cfg.load_config(bad)
    err = capsys.readouterr().err
    assert f"YAML parse error in {bad} (line {pos[0]}, col {pos[1]})" in err


def test_g1_frontmatter_provider_tools_uses_central_loader(tmp_path, monkeypatch):
    from lib import frontmatter as fm

    calls = _g1_spy(monkeypatch, fm)
    monkeypatch.setattr(fm, "_provider_tools_cache", None)
    cfg_path = tmp_path / fm.PROVIDER_TOOLS_CONFIG
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text("a: 1\n", encoding="utf-8")
    assert fm.load_provider_tools_config(tmp_path) == {"a": 1}
    assert len(calls) == 1
    monkeypatch.setattr(fm, "_provider_tools_cache", None)
    cfg_path.write_text(_BAD_YAML, encoding="utf-8")
    assert fm.load_provider_tools_config(tmp_path) == {}  # fail-soft unchanged
    monkeypatch.setattr(fm, "_provider_tools_cache", None)


def test_g1_frontmatter_update_dict_invalid_yaml_left_unchanged(monkeypatch, capsys):
    from lib import frontmatter as fm

    calls = _g1_spy(monkeypatch, fm)
    assert fm._update_frontmatter_dict(_BAD_FM, {"x": 1}) == _BAD_FM
    assert len(calls) == 1
    assert "not valid YAML, left unchanged (" in capsys.readouterr().err


def test_g1_frontmatter_parse_yaml_fail_soft(monkeypatch):
    from lib import frontmatter as fm

    calls = _g1_spy(monkeypatch, fm)
    assert fm._parse_frontmatter_yaml("---\nname: x\n---\nbody\n") == {"name": "x"}
    assert fm._parse_frontmatter_yaml(_BAD_FM) == {}
    assert len(calls) == 2


def test_g1_sync_pipeline_verify_migrated_artifact(tmp_path, monkeypatch):
    from lib import sync_pipeline as sp

    calls = _g1_spy(monkeypatch, sp)
    good = tmp_path / "good.md"
    good.write_text("---\nname: x\n---\nbody\n", encoding="utf-8")
    bad = tmp_path / "bad.md"
    bad.write_text(_BAD_FM, encoding="utf-8")
    assert sp.verify_migrated_artifact(good) is True
    assert sp.verify_migrated_artifact(bad) is False
    assert len(calls) == 2


def test_g1_artifact_validate_reports_invalid_yaml(monkeypatch):
    from lib import artifact_validate as av

    calls = _g1_spy(monkeypatch, av)
    findings = av.validate_frontmatter(
        _BAD_FM, allowed_fields=None, required_fields=set(),
        reject_fields=set(), path="x.md",
    )
    assert len(calls) == 1
    assert any("frontmatter is not valid YAML" in str(f.message) for f in findings)


# --- AC 3 per G2 call site (T4) ---------------------------------------------


def _io_spy(monkeypatch):
    """Count calls of ``lib.io.yaml_safe_load`` (lazy-imported call sites)."""
    calls = []
    real = lib_io.yaml_safe_load

    def spy(stream):
        calls.append(1)
        return real(stream)

    monkeypatch.setattr(lib_io, "yaml_safe_load", spy)
    return calls


def test_g2_commands_parse_frontmatter_central_loader_and_line_fallback(monkeypatch):
    from lib.consistency import commands as cc

    calls = _io_spy(monkeypatch)
    assert cc._parse_frontmatter("name: x\n") == {"name": "x"}
    assert len(calls) == 1
    # malformed YAML -> broad except falls back to the line parser (not {})
    assert cc._parse_frontmatter("name: [unclosed\n  other: :\n") == \
        cc._parse_frontmatter_lines("name: [unclosed\n  other: :\n")
    assert len(calls) == 2


def test_g2_context_budget_anchor_list_fail_soft(tmp_path, monkeypatch):
    from lib.consistency import context_budget as cb

    calls = _io_spy(monkeypatch)
    monkeypatch.setattr(cb, "_FRAMEWORK_ROOT", tmp_path)
    anchors = tmp_path / cb._ANCHORS_YAML
    anchors.parent.mkdir(parents=True, exist_ok=True)
    anchors.write_text("k:\n  - a\n  - b\n", encoding="utf-8")
    assert cb._load_anchor_list("k") == ["a", "b"]
    assert len(calls) == 1
    # Issue #1594: a malformed anchors document is NOT swallowed any more -- the
    # parse error propagates instead of degrading to "no exemptions" silently.
    anchors.write_text(_BAD_YAML, encoding="utf-8")
    with pytest.raises(yaml.YAMLError):
        cb._load_anchor_list("k")
    assert len(calls) == 2
    # A missing file stays fail-soft (no exemptions, no exception).
    anchors.unlink()
    assert cb._load_anchor_list("k") == []
    assert len(calls) == 2


def test_g2_frontmatter_parse_strict_none_on_invalid(monkeypatch):
    from lib.consistency import frontmatter as cf

    calls = _g1_spy(monkeypatch, cf)
    assert cf._parse_frontmatter("---\nname: x\n---\nbody\n") == {"name": "x"}
    assert len(calls) == 1
    assert cf._parse_frontmatter(_BAD_FM) is None  # strict: YAMLError -> None
    assert len(calls) == 2


def test_g2_surface_content_project_config_fail_soft(tmp_path, monkeypatch):
    from lib.consistency import surface_content as sc

    calls = _io_spy(monkeypatch)
    cfg = tmp_path / ".meta-config" / "project.yaml"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("a: 1\n", encoding="utf-8")
    assert sc._project_config(tmp_path) == {"a": 1}
    assert len(calls) == 1
    cfg.write_text(_BAD_YAML, encoding="utf-8")
    assert sc._project_config(tmp_path) == {}
    assert len(calls) == 2


# --- G2 without PyYAML: SyncError must be caught by the broad except (T4) ----


def _no_pyyaml_spy(monkeypatch):
    """Force the no-PyYAML path and record the exception ``yaml_safe_load`` raises."""
    # The flag lives in the DEFINING module (``lib.yaml_cache``); patching the
    # ``lib.io`` re-export would not reach ``yaml_safe_load``.
    monkeypatch.setattr(lib_yaml_cache, "_YAML_AVAILABLE", False)
    raised = []
    real = lib_io.yaml_safe_load

    def spy(stream):
        try:
            return real(stream)
        except Exception as exc:  # noqa: BLE001 -- record, re-raise
            raised.append(exc)
            raise

    monkeypatch.setattr(lib_io, "yaml_safe_load", spy)
    return raised


def test_g2_commands_without_pyyaml_uses_line_parser(monkeypatch):
    from lib.consistency import commands as cc

    raised = _no_pyyaml_spy(monkeypatch)
    raw = "name: x\ntools: [a, b]\n"
    assert cc._parse_frontmatter(raw) == cc._parse_frontmatter_lines(raw)
    assert len(raised) == 1 and isinstance(raised[0], SyncError)


def test_g2_context_budget_without_pyyaml_returns_empty(tmp_path, monkeypatch):
    from lib.consistency import context_budget as cb

    raised = _no_pyyaml_spy(monkeypatch)
    monkeypatch.setattr(cb, "_FRAMEWORK_ROOT", tmp_path)
    anchors = tmp_path / cb._ANCHORS_YAML
    anchors.parent.mkdir(parents=True, exist_ok=True)
    anchors.write_text("k:\n  - a\n", encoding="utf-8")
    assert cb._load_anchor_list("k") == []
    assert len(raised) == 1 and isinstance(raised[0], SyncError)


def test_g2_surface_content_without_pyyaml_returns_empty(tmp_path, monkeypatch):
    from lib.consistency import surface_content as sc

    raised = _no_pyyaml_spy(monkeypatch)
    cfg = tmp_path / ".meta-config" / "project.yaml"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("a: 1\n", encoding="utf-8")
    assert sc._project_config(tmp_path) == {}
    assert len(raised) == 1 and isinstance(raised[0], SyncError)


# --- AC 3 per G3 call site (T5, doctor*) -------------------------------------

_REGISTRY_ISSUES = (
    "registry-version: 1\nissues:\n  - id: x\n"
)


def _doctor_tree(tmp_path, registry_text):
    """Minimal agent-meta root with every file ``load_known_issues`` reads."""
    cfg = tmp_path / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "known-issues.yaml").write_text(registry_text, encoding="utf-8")
    (cfg / "provider-capabilities.yaml").write_text(
        "capabilities:\n  claude: {}\n", encoding="utf-8")
    (cfg / "ai-providers.yaml").write_text(
        "providers:\n  claude: {}\n", encoding="utf-8")
    (cfg / "project-config.schema.json").write_text(
        '{"properties": {"a": {}}}', encoding="utf-8")
    return tmp_path


def test_g3_doctor_load_known_issues_central_loader_and_fail_soft(tmp_path, monkeypatch):
    from lib import doctor

    calls = _g1_spy(monkeypatch, doctor)
    root = _doctor_tree(tmp_path, _BAD_YAML)
    issues, findings = doctor.load_known_issues(root)
    assert issues == [] and len(findings) == 1
    err_name = _mark(yaml.SafeLoader, _BAD_YAML)[0].__name__   # type is the contract
    assert f"registry could not be loaded: {err_name}" in str(findings[0])
    assert len(calls) == 1      # parse fails before the validation context loads
    # valid YAML, wrong shape -> second (non-YAML) fail-soft branch is unchanged
    (root / "config" / "known-issues.yaml").write_text("a: 1\n", encoding="utf-8")
    issues, findings = doctor.load_known_issues(root)
    assert issues == [] and len(findings) == 1
    assert "registry-version must be 1" in str(findings[0])
    assert len(calls) == 2      # lib.doctor spy sees only the registry parse


def test_g3_doctor_registry_load_validation_context_two_calls(tmp_path, monkeypatch):
    from lib import doctor_registry as dr

    calls = _g1_spy(monkeypatch, dr)
    root = _doctor_tree(tmp_path, "a: 1\n")
    ctx = dr.load_validation_context(root)
    assert len(calls) == 2
    assert ctx["identities"] == {"claude"} and ctx["schema_top"] == {"a"}
    # malformed YAML still raises YAMLError (callers rely on it, e.g. doctor.py)
    (root / "config" / "provider-capabilities.yaml").write_text(_BAD_YAML, encoding="utf-8")
    with pytest.raises(yaml.YAMLError):
        dr.load_validation_context(root)


def test_g3_detectors_yaml_key_skips_invalid_yaml(tmp_path, monkeypatch):
    from lib import doctor_detectors as dd

    calls = _g1_spy(monkeypatch, dd)
    good = tmp_path / "good.yaml"
    good.write_text("a: 1\n", encoding="utf-8")
    bad = tmp_path / "bad.yaml"
    bad.write_text(_BAD_YAML, encoding="utf-8")
    monkeypatch.setattr(dd, "target_files", lambda tgt, env: [bad, good])
    env = types.SimpleNamespace(project_root=tmp_path, bindings={}, caps={}, config={})
    det = {"key": "a", "op": "eq", "value": 1}
    hits = dd.detect_yaml_key(det, env, {"artifact": "x", "path": "p"})
    assert len(calls) == 2                      # both files parsed centrally
    assert [h.file for h in hits] == ["good.yaml"]   # bad.yaml skipped (YAMLError)


def test_g3_detectors_runtime_reader_keys_fail_soft(tmp_path, monkeypatch):
    from lib import doctor_detectors as dd

    calls = _g1_spy(monkeypatch, dd)
    reg = tmp_path / dd.RUNTIME_READERS_REL
    reg.parent.mkdir(parents=True)
    reg.write_text("readers:\n  - key: foo\n  - nokey: 1\n", encoding="utf-8")
    env = types.SimpleNamespace(agent_meta_root=tmp_path, shared={})
    assert dd._runtime_reader_keys(env) == {"foo"}
    assert len(calls) == 1
    reg.write_text(_BAD_YAML, encoding="utf-8")
    env = types.SimpleNamespace(agent_meta_root=tmp_path, shared={})
    assert dd._runtime_reader_keys(env) == set()    # broad except unchanged
    assert len(calls) == 2


# --- G3 without PyYAML (T5) ---------------------------------------------------
# The three doctor modules ``import yaml`` at module top, so the no-PyYAML
# state is unreachable in production (ImportError at import). With the io
# flag forced off, ``yaml_safe_load`` raises SyncError; only the broad
# ``except Exception`` site (_runtime_reader_keys) swallows it -- the narrow
# tuples (doctor.py, detect_yaml_key) never caught ImportError either, so
# the SyncError propagates. Pinned so a future change is a conscious one.


def test_g3_runtime_reader_keys_without_pyyaml_returns_empty(tmp_path, monkeypatch):
    from lib import doctor_detectors as dd

    raised = _no_pyyaml_spy(monkeypatch)
    monkeypatch.setattr(dd, "yaml_safe_load", lib_io.yaml_safe_load)
    reg = tmp_path / dd.RUNTIME_READERS_REL
    reg.parent.mkdir(parents=True)
    reg.write_text("readers:\n  - key: foo\n", encoding="utf-8")
    env = types.SimpleNamespace(agent_meta_root=tmp_path, shared={})
    assert dd._runtime_reader_keys(env) == set()
    assert len(raised) == 1 and isinstance(raised[0], SyncError)


def test_g3_narrow_except_sites_propagate_sync_error_without_pyyaml(tmp_path, monkeypatch):
    from lib import doctor, doctor_detectors as dd, doctor_registry as dr

    raised = _no_pyyaml_spy(monkeypatch)
    for mod in (doctor, dd, dr):
        monkeypatch.setattr(mod, "yaml_safe_load", lib_io.yaml_safe_load)
    root = _doctor_tree(tmp_path, "registry-version: 1\n")
    with pytest.raises(SyncError, match="PyYAML not installed"):
        doctor.load_known_issues(root)
    with pytest.raises(SyncError, match="PyYAML not installed"):
        dr.load_validation_context(root)
    f = tmp_path / "f.yaml"
    f.write_text("a: 1\n", encoding="utf-8")
    monkeypatch.setattr(dd, "target_files", lambda tgt, env: [f])
    env = types.SimpleNamespace(project_root=tmp_path, bindings={}, caps={}, config={})
    with pytest.raises(SyncError, match="PyYAML not installed"):
        dd.detect_yaml_key({"key": "a", "op": "eq", "value": 1}, env,
                           {"artifact": "x", "path": "p"})
    assert len(raised) == 3 and all(isinstance(e, SyncError) for e in raised)


# --- AC 3 per G4 call site (T6) ----------------------------------------------


def test_g4_meta_optimizer_load_registry_central_loader(tmp_path, monkeypatch):
    from lib import meta_optimizer as mo

    calls = _g1_spy(monkeypatch, mo)
    reg = tmp_path / mo._REGISTRY_RELPATH
    reg.parent.mkdir(parents=True)
    reg.write_text("credentials:\n  a: 1\n", encoding="utf-8")
    assert mo._load_registry(tmp_path) == {"credentials": {"a": 1}}
    assert len(calls) == 1
    reg.write_text(_BAD_YAML, encoding="utf-8")
    with pytest.raises(mo.RegistryError, match="cannot read"):
        mo._load_registry(tmp_path)
    assert len(calls) == 2


def test_g4_meta_optimizer_apply_config_parse_error_is_usage_report(tmp_path, monkeypatch):
    from lib import meta_optimizer as mo

    calls = _g1_spy(monkeypatch, mo)
    (tmp_path / "VERSION").write_text("1.0\n", encoding="utf-8")
    cfg = tmp_path / mo._PROJECT_CONFIG_RELPATH
    cfg.parent.mkdir(parents=True)
    cfg.write_text(_BAD_YAML, encoding="utf-8")
    prop = tmp_path / "proposal.json"
    prop.write_text('{"agent_meta_version": "1.0", "project_yaml_sha256": "x"}',
                    encoding="utf-8")
    report = mo.apply_config_patch(tmp_path, tmp_path, prop, ["c1"], dry_run=True)
    assert len(calls) == 1
    assert report.exit_code == 2 and report.code == mo.USAGE_CODE
    assert "cannot read" in report.errors[0]
    cfg.write_text("- not a mapping\n", encoding="utf-8")
    report = mo.apply_config_patch(tmp_path, tmp_path, prop, ["c1"], dry_run=True)
    assert len(calls) == 2 and "is not a mapping" in report.errors[0]


def test_g4_context_report_write_render_config_both_branches(tmp_path, monkeypatch):
    from lib import context_report as cr

    calls = _g1_spy(monkeypatch, cr)
    src = tmp_path / "project.yaml"
    src.write_text("a: 1\n", encoding="utf-8")
    full = tmp_path / "full.yaml"
    other = tmp_path / "other.yaml"
    fn = cr._write_render_config
    assert fn(src, full, "full") == {"a": 1}
    assert len(calls) == 1
    assert fn(src, other, "minimal") == {"a": 1, "context-profile": "minimal"}
    assert len(calls) == 2
    # full branch: YAMLError -> {} (narrow tuple unchanged)
    src.write_text(_BAD_YAML, encoding="utf-8")
    assert fn(src, full, "full") == {}
    assert len(calls) == 3


def test_g4_commands_required_roles_central_loader(monkeypatch):
    from lib import commands as cm

    calls = _g1_spy(monkeypatch, cm)
    assert cm.command_required_roles("---\nrequires_roles: [a, b]\n---\nbody\n") == ["a", "b"]
    assert len(calls) == 1
    with pytest.raises(SyncError, match="unreadable 'requires_roles'"):
        cm.command_required_roles("---\nrequires_roles: [a, \n---\nbody\n")
    assert len(calls) == 2


def test_g4_repo_containment_protected_prefixes_central_loader(monkeypatch):
    from lib import repo_containment as rc

    calls = _io_spy(monkeypatch)
    monkeypatch.setattr(rc, "_protected_cache", None)
    prefixes = rc._protected_prefixes()
    assert len(calls) == 1
    assert (".gemini",) in prefixes       # only the registry provides it
    monkeypatch.setattr(rc, "_protected_cache", None)


def test_g4_repo_containment_without_pyyaml_falls_back_to_static(monkeypatch):
    from lib import repo_containment as rc

    raised = _no_pyyaml_spy(monkeypatch)
    monkeypatch.setattr(rc, "_protected_cache", None)
    prefixes = rc._protected_prefixes()   # broad except swallows the SyncError
    assert len(raised) == 1 and isinstance(raised[0], SyncError)
    assert set(prefixes) == {(".git",), (".claude",), (".meta-config",)}
    monkeypatch.setattr(rc, "_protected_cache", None)


def test_g4_artifact_locations_load_presets_central_loader(tmp_path, monkeypatch):
    from lib import artifact_locations as al

    calls = _g1_spy(monkeypatch, al)
    preset = tmp_path / al._PRESET_RELATIVE_PATH
    preset.parent.mkdir(parents=True)
    preset.write_text("presets:\n  p: {a: 1}\n", encoding="utf-8")
    fn = al.load_presets
    assert fn(tmp_path) == {"p": {"a": 1}}
    assert len(calls) == 1
    preset.write_text(_BAD_YAML, encoding="utf-8")
    assert fn(tmp_path) == {}             # YAMLError -> {} unchanged
    assert len(calls) == 2


def test_g4_artifact_migration_merged_config_invalid_yaml(tmp_path, monkeypatch):
    from lib import artifact_migration as am

    calls = _g1_spy(monkeypatch, am)
    monkeypatch.setattr(am, "_merge_assignments", lambda original, assignments: _BAD_YAML)
    cfg = tmp_path / "project.yaml"
    cfg.write_text("a: 1\n", encoding="utf-8")
    plan = types.SimpleNamespace(entries=(object(),), assignments=[])
    with pytest.raises(am.MigrationError) as ei:
        am.apply_migration(cfg, plan)
    assert ei.value.code == "artifact-locations.migration-invalid"
    assert len(calls) == 1
    assert cfg.read_text(encoding="utf-8") == "a: 1\n"     # nothing written


def test_g4_narrow_sites_propagate_sync_error_without_pyyaml(tmp_path, monkeypatch):
    """Module- or function-level ``import yaml`` before the try: no-PyYAML is
    unreachable in production;
    pinned: the narrow except tuples do not swallow the SyncError."""
    from lib import artifact_locations as al, commands as cm, context_report as cr

    _no_pyyaml_spy(monkeypatch)
    for mod in (al, cm, cr):
        monkeypatch.setattr(mod, "yaml_safe_load", lib_io.yaml_safe_load)
    with pytest.raises(SyncError, match="PyYAML not installed"):
        cm.command_required_roles("---\nrequires_roles: [a]\n---\nb\n")
    preset = tmp_path / al._PRESET_RELATIVE_PATH
    preset.parent.mkdir(parents=True)
    preset.write_text("presets: {}\n", encoding="utf-8")
    with pytest.raises(SyncError, match="PyYAML not installed"):
        al.load_presets(tmp_path)
