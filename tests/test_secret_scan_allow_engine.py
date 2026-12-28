"""Allowlist matching engine (SPEC-secret-scan-allowlist, task 2).

Covers path globs (``**`` as a whole segment only, memoized DP matching), the
path-bound regex value allowlist (``fullmatch``), both pragma forms with their
declared-path scope (F-01) and staged-blob read (F-02), and the fail-closed
config load.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from lib import secret_scan_allow as allow  # noqa: E402


def _rules(block: dict) -> allow.AllowRules:
    return allow.normalize_allow_config({"security": {"secret-scan-allow": block}})


def _token() -> str:
    return "sk-test-" + "0123abcd"


def _init_repo(path: Path) -> None:
    for args in (("init", "-q"),
                 ("config", "user.email", "t@example.com"),
                 ("config", "user.name", "t")):
        subprocess.run(["git", *args], cwd=path, check=True)


def _write(path: Path, rel: str, content: str) -> Path:
    target = path / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


def _git_add(path: Path, rel: str) -> None:
    subprocess.run(["git", "add", rel], cwd=path, check=True)


# --------------------------------------------------------------------------- #
# Path globs                                                                  #
# --------------------------------------------------------------------------- #

def test_task_2_glob_double_star_segment():
    rules = _rules({"paths": ["tests/fixtures/**/*.yaml"]})
    assert allow.path_allowed("tests/fixtures/a/b.yaml", rules) == "path"
    assert allow.path_allowed("tests/fixtures/x.yaml", rules) == "path"
    assert allow.path_allowed("tests/other/x.yaml", rules) is None


def test_task_2_glob_star_stays_within_one_segment():
    rules = _rules({"paths": ["docs/examples/*.md"]})
    assert allow.path_allowed("docs/examples/a.md", rules) == "path"
    assert allow.path_allowed("docs/examples/nested/a.md", rules) is None


def test_task_2_glob_empty_rules_allow_nothing():
    assert allow.path_allowed("docs/examples/a.md", allow.AllowRules()) is None


# --------------------------------------------------------------------------- #
# Value allowlist                                                             #
# --------------------------------------------------------------------------- #

def test_task_2_path_binding_wins_over_pattern():
    rules = _rules({"patterns": [{
        "regex": r"^sk-test-[0-9a-f]{8}$",
        "paths": ["tests/fixtures/**"],
        "reason": "synthetic fixture token",
    }]})
    assert allow.value_allowed("tests/fixtures/a.yaml", _token(), rules) == "pattern"
    assert allow.value_allowed("docs/other.md", _token(), rules) is None
    assert allow.path_allowed("docs/other.md", rules) is None


def test_task_2_regex_fullmatch_only():
    rules = _rules({"patterns": [{
        "regex": r"^sk-test-[0-9a-f]{8}$",
        "paths": ["tests/fixtures/**"],
        "reason": "synthetic fixture token",
    }]})
    assert allow.value_allowed("tests/fixtures/a.yaml", _token(), rules) == "pattern"
    assert allow.value_allowed("tests/fixtures/a.yaml", _token() + "-extra", rules) is None
    assert allow.value_allowed("tests/fixtures/a.yaml", "prefix-" + _token(), rules) is None


# --------------------------------------------------------------------------- #
# Pragmas                                                                     #
# --------------------------------------------------------------------------- #

def test_task_2_line_pragma_trailing_only():
    line = f'AWS_KEY = "{_token()}"  # secret-scan: allow'
    assert allow.line_pragma_allows(line, line.index("#") - 2) is True
    # Standalone pragma: no effect on its own line or the next one.
    assert allow.line_pragma_allows("# secret-scan: allow", 5) is False
    # A pragma before the hit does not count either.
    assert allow.line_pragma_allows("# secret-scan: allow ABC", 4) is False


def test_task_2_line_pragma_rejects_allow_file():
    line = f'AWS_KEY = "{_token()}"  # secret-scan: allow-file'
    assert allow.line_pragma_allows(line, line.index("#") - 2) is False


def test_task_2_file_pragma_head_only():
    assert allow.file_pragma_in_head("# secret-scan: allow-file\nvalue\n") is True
    assert allow.file_pragma_in_head("# note\n# note\n# secret-scan: allow-file\n") is False
    assert allow.file_pragma_in_head(
        "#!/usr/bin/env python3\n# secret-scan: allow-file\n") is True
    # A shebang alone is not a pragma, and neither is the token in line 3.
    assert allow.file_pragma_in_head("#!/usr/bin/env python3\nvalue\n") is False


def test_task_2_file_pragma_reads_the_staged_blob(tmp_path):
    """F-02: the index decides, not the working tree."""
    _init_repo(tmp_path)
    pragma = "# secret-scan: allow-file\nvalue = 1\n"
    plain = "value = 1\n"

    _write(tmp_path, "a.py", pragma)
    _git_add(tmp_path, "a.py")
    assert allow.file_pragma_allows(tmp_path, "a.py") is True

    # Working tree loses the pragma, the index still has it: the index wins.
    _write(tmp_path, "a.py", plain)
    assert allow.file_pragma_allows(tmp_path, "a.py") is True

    # Index loses the pragma, the working tree gets it back: no suppression.
    _git_add(tmp_path, "a.py")
    _write(tmp_path, "a.py", pragma)
    assert allow.file_pragma_allows(tmp_path, "a.py") is False


def test_task_2_file_pragma_fails_closed(tmp_path):
    _init_repo(tmp_path)
    _write(tmp_path, "unstaged.py", "# secret-scan: allow-file\nvalue = 1\n")
    assert allow.file_pragma_allows(tmp_path, "unstaged.py") is False
    assert allow.file_pragma_allows(tmp_path, "missing.py") is False
    assert allow.file_pragma_allows(None, "unstaged.py") is False
    # Not a checkout at all: no staged blob, no pragma.
    assert allow.file_pragma_allows(tmp_path / "nowhere", "unstaged.py") is False


def test_task_2_pragmas_require_a_declared_path():
    """F-01: a pragma may never widen the declared scope."""
    rules = _rules({"paths": ["tests/fixtures/**"]})
    assert allow.pragmas_in_scope("tests/fixtures/a.py", rules) is True
    assert allow.pragmas_in_scope("src/app.py", rules) is False
    assert allow.pragmas_in_scope("tests/fixtures/a.py", allow.AllowRules()) is False
    assert allow.pragmas_in_scope("tests/fixtures/a.py", _rules({"paths": []})) is False
    # A value allowlist is not a path declaration: it never enables pragmas.
    pattern_only = _rules({"patterns": [{
        "regex": r"^sk-test-[0-9a-f]{8}$",
        "paths": ["tests/fixtures/**"],
        "reason": "synthetic fixture token",
    }]})
    assert allow.pragmas_in_scope("tests/fixtures/a.py", pattern_only) is False


def _line_pragma_matches(token: str) -> bool:
    return allow._LINE_PRAGMA_RE.search(f'KEY = "x"  # {token}') is not None


def _file_pragma_matches(token: str) -> bool:
    return allow._FILE_PRAGMA_RE.search(f"# {token}") is not None


def test_task_2_pragma_constants_drive_the_matchers():
    """F-06: no second copy of the token inside the regex source."""
    assert _line_pragma_matches(allow.PRAGMA_LINE) is True
    assert _file_pragma_matches(allow.PRAGMA_FILE) is True
    # ``allow`` never matches ``allow-file``.
    assert _line_pragma_matches(allow.PRAGMA_FILE) is False


# --------------------------------------------------------------------------- #
# F-03 -- glob matching stays polynomial                                      #
# --------------------------------------------------------------------------- #

def test_task_2_many_double_stars_terminate_quickly():
    # Non-consecutive ``**`` segments: they cannot collapse, so the DP (not a
    # short-circuit) is what keeps this from backtracking exponentially.
    pattern = "src/" + "/".join(["**", "x"] * 12) + "/target/*.py"
    rules = _rules({"paths": [pattern]})
    hit = "src/" + "/".join(["x"] * 12) + "/target/x.py"
    miss = "src/" + "/".join(["d"] * 40) + "/other/x.py"

    started = time.monotonic()
    assert allow.path_allowed(hit, rules) == "path"
    assert allow.path_allowed(miss, rules) is None
    elapsed = time.monotonic() - started
    assert elapsed < 2.0, f"glob matching took {elapsed:.2f}s -- backtracking is back"


def test_task_2_consecutive_double_stars_collapse():
    rules = _rules({"paths": ["a/**/**/b"]})
    assert allow.path_allowed("a/b", rules) == "path"
    assert allow.path_allowed("a/x/y/b", rules) == "path"
    assert allow.path_allowed("a/x/y/c", rules) is None


# --------------------------------------------------------------------------- #
# Fail-closed config load                                                     #
# --------------------------------------------------------------------------- #

def test_task_2_unreadable_config_yields_empty_rules(tmp_path):
    meta = tmp_path / ".meta-config"
    meta.mkdir()
    (meta / "project.yaml").write_text("security: [unclosed\n", encoding="utf-8")
    config = allow.load_allow_config(tmp_path)
    assert allow.normalize_allow_config(config) == allow.AllowRules()
    assert allow.load_allow_config(None) == {}


def test_task_2_overlay_is_never_read(tmp_path):
    meta = tmp_path / ".meta-config"
    meta.mkdir()
    (meta / "project.yaml").write_text("project:\n  name: t\n", encoding="utf-8")
    (meta / "project.yaml.local").write_text(
        "security:\n  secret-scan-allow:\n    paths: ['docs/**']\n", encoding="utf-8")
    config = allow.load_allow_config(tmp_path)
    assert allow.normalize_allow_config(config) == allow.AllowRules()


# --------------------------------------------------------------------------- #
# #1729 -- // and /* */ comment leaders + pragma-paths scope                  #
# --------------------------------------------------------------------------- #

def test_task_1729_line_pragma_slash_slash_leader():
    line = f'AWS_KEY = "{_token()}"  // secret-scan: allow'
    assert allow.line_pragma_allows(line, line.index("//") - 2) is True


def test_task_1729_line_pragma_block_comment_leader():
    line = f'AWS_KEY = "{_token()}"  /* secret-scan: allow */'
    assert allow.line_pragma_allows(line, line.index("/*") - 2) is True


def test_task_1729_file_pragma_slash_slash_leader():
    assert allow.file_pragma_in_head("// secret-scan: allow-file\nvalue = 1\n") is True


def test_task_1729_file_pragma_block_comment_leader():
    assert allow.file_pragma_in_head("/* secret-scan: allow-file */\nvalue = 1\n") is True


def test_task_1729_pragmas_in_scope_via_pragma_paths():
    rules = _rules({"pragma-paths": ["tests/fixtures/**"]})
    # pragma-paths enables pragmas but does NOT suppress by path.
    assert allow.pragmas_in_scope("tests/fixtures/a.py", rules) is True
    assert allow.path_allowed("tests/fixtures/a.py", rules) is None
    assert allow.pragmas_in_scope("src/app.py", rules) is False


def test_task_1729_slash_slash_pragma_ignored_outside_scope():
    # The line pragma text is recognized, but scope is the caller's job.
    line = f'AWS_KEY = "{_token()}"  // secret-scan: allow'
    assert allow.line_pragma_allows(line, line.index("//") - 2) is True
    rules = _rules({"pragma-paths": ["tests/fixtures/**"]})
    assert allow.pragmas_in_scope("src/app.py", rules) is False


def test_task_1729_slash_slash_pragma_works_in_pragma_paths_and_ignored_elsewhere(tmp_path):
    _init_repo(tmp_path)
    # Config: pragma-paths enables pragmas only under tests/fixtures/
    (tmp_path / ".meta-config").mkdir()
    (tmp_path / ".meta-config" / "project.yaml").write_text(
        "security:\n  secret-scan-allow:\n    pragma-paths: ['tests/fixtures/**']\n",
        encoding="utf-8",
    )
    token = "Bearer " + "tok_" + "live_" + "ABCDEFGHIJKLMNOP"  # literal

    # Inside pragma-paths: // pragma suppresses the finding.
    allowed = tmp_path / "tests" / "fixtures" / "a.ts"
    allowed.parent.mkdir(parents=True, exist_ok=True)
    allowed.write_text(f'const h = "{token}"; // secret-scan: allow\n', encoding="utf-8")
    subprocess.run(["git", "add", "tests/fixtures/a.ts"], cwd=tmp_path, check=True)

    # Outside pragma-paths: same // pragma is ignored, finding blocks.
    blocked = tmp_path / "src" / "a.ts"
    blocked.parent.mkdir(parents=True, exist_ok=True)
    blocked.write_text(f'const h = "{token}"; // secret-scan: allow\n', encoding="utf-8")
    subprocess.run(["git", "add", "src/a.ts"], cwd=tmp_path, check=True)

    repo_root = Path(__file__).resolve().parent.parent
    result = subprocess.run(
        [sys.executable, str(repo_root / "scripts" / "sync.py"), "--scan-staged"],
        cwd=tmp_path, capture_output=True, text=True,
    )
    assert result.returncode == 1
    # The blocked file is reported.
    assert "src/a.ts" in (result.stdout + result.stderr)
    # The allowed file is NOT reported as a blocking finding.
    assert "tests/fixtures/a.ts:1:" not in result.stdout
    # Suppression counter mentions pragma.
    assert "pragma=1" in result.stdout
