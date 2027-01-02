import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from lib.path_glob import expand_groups, glob_error, matches_glob  # noqa: E402


@pytest.mark.parametrize("pattern,path,expected", [
    ("**/*.{tsx,css}", "src/ui/Form.tsx", True),
    ("**/*.{tsx,css}", "Form.css", True),                 # ** matches zero directories
    ("**/*.{tsx,css}", "src/ui/Form.ts", False),
    ("**/.env*", ".env.local", True),                     # leading dot is an ordinary character
    ("**/{auth,login}[A-Z.]*", "src/authService.ts", True),
    ("**/{auth,login}[A-Z.]*", "src/author.ts", False),
    ("**/{a,b}{_,-}{c,d}.py", "x/b-c.py", True),
    ("docs/**", "docs", True),
])
def test_groups_match(pattern, path, expected):
    assert matches_glob(pattern, path, groups=True) is expected


def test_expansion_is_the_product():
    assert expand_groups("{a,b}/{c,d}") == ("a/c", "a/d", "b/c", "b/d")


@pytest.mark.parametrize("pattern", [
    "../x", "/abs", "a/{b,{c,d}}", "a/{b", "a/b}", "{{x}}", "a/{b,}", "a/{b/c,d}",
    "{a,b}{a,b}{a,b}{a,b}", "a b", "a/[a-z]x", "ä/*.py", 3, "",
])
def test_invalid_group_patterns_are_named(pattern):
    assert glob_error(pattern, groups=True)


def test_secret_scan_still_reads_braces_literally():
    """Widening the allow-list syntax would weaken the secret scan."""
    assert matches_glob("tests/{a,b}.py", "tests/a.py") is False
    assert matches_glob("tests/{a,b}.py", "tests/{a,b}.py") is True
