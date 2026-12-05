"""#1464: the v2 builder must never double the provenance comment.

Background — why this file exists at all:

`strip_fields` has TWO consumers (`provider_transform.transform_agent_content_for_provider`):

1. `frontmatter.build_frontmatter(strip_fields=…)` runs FIRST. It builds the
   provenance comment from the **original** frontmatter, so it holds every
   stripped value, then strips the keys and inserts the comment as the first
   body line.
2. `_transform_frontmatter_for_opencode_v2` runs SECOND. It parses the
   **already stripped** content, so its own comment can only ever carry what it
   can reconstruct (`generated-from`, `provider_transform.py:1354-1359`).

Prepending (2) in front of (1) leaves two comment lines, the first one
incomplete — the defect behind spec finding F1. This module pins the two
guards that prevent it:

- the DEDUP guard (`_has_provenance_comment`) — only one line survives;
- the R8 collapse (`_collapse_provenance_comment`) — a YAML block scalar
  (`hint: |`) must not turn that one line into several.

See `docs/specs/2026-12-05-opencode-v2-frontmatter-spec.md` (Rev 1.4, APPROVED)
IC-2b, AC-5, AC-19 and R8.

Run: python -m pytest tests/test_opencode_v2_provenance_guard.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

_TESTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TESTS_DIR.parent
for _path in (str(_REPO_ROOT / "scripts"),):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from lib.log import SyncLog  # noqa: E402
from lib.provider_transform import (  # noqa: E402
    _collapse_provenance_comment,
    _has_provenance_comment,
    transform_agent_content_for_provider,
)
from lib.providers import load_providers_config  # noqa: E402

_PROVENANCE_PREFIX = "<!-- agent-meta-provenance:"
_KEYS = ["version", "hint", "prompt_mode", "generated-from", "based-on"]


def _provenance_lines(body: str) -> list[str]:
    return [line for line in body.split("\n") if line.startswith(_PROVENANCE_PREFIX)]


def _body_of(content: str) -> str:
    return content.split("---", 2)[2]


def _render(tmp_path: Path, template: str, *, surface: str = "v2",
            strip_fields: list[str] | None = None) -> str:
    """Render one template for Opencode on the given surface, isolated per call."""
    project = tmp_path / surface
    project.mkdir(parents=True, exist_ok=True)
    options: dict = {"surface-version": surface}
    if strip_fields is not None:
        options["frontmatter-strip-fields"] = list(strip_fields)
    config: dict = {"provider-options": {"Opencode": options}}
    # The project config MUST reach the registry load: `surface-version` is
    # project data that selects the mechanism (`opencode-native-v2`). Passing it
    # only to the transform would silently render through the frozen v1 builder.
    return transform_agent_content_for_provider(
        template, "Opencode", "developer", "developer", "A description",
        "1-generic/developer.md@1.0.0", config, _REPO_ROOT, project,
        project / "developer.md", load_providers_config(_REPO_ROOT, config),
        SyncLog(),
    )


def _template(extra: str = "") -> str:
    return (
        "---\n"
        "name: template-developer\n"
        'version: "1.0.0"\n'
        "description: A description\n"
        'hint: "a hint"\n'
        "prompt_mode: modern\n"
        f"{extra}"
        "---\n"
        "\nBody content.\n"
    )


# ---------------------------------------------------------------------------
# Unit level: the guard and the collapse, in isolation
# ---------------------------------------------------------------------------


def test_has_provenance_comment_detects_the_single_line():
    body = "<!-- agent-meta-provenance: version=1.0.0 -->\nBody.\n"
    assert _has_provenance_comment(body) is True


def test_has_provenance_comment_tolerates_leading_blank_lines():
    body = "\n\n<!-- agent-meta-provenance: version=1.0.0 -->\nBody.\n"
    assert _has_provenance_comment(body) is True


def test_has_provenance_comment_false_for_plain_body():
    assert _has_provenance_comment("> **Extension:** …\n\nBody.\n") is False
    assert _has_provenance_comment("") is False


def test_collapse_leaves_a_single_line_comment_byte_identical():
    body = f"{_PROVENANCE_PREFIX} version=1.0.0 -->\nBody.\n"
    assert _collapse_provenance_comment(body) == body


def test_collapse_joins_a_two_line_comment():
    body = (
        f"{_PROVENANCE_PREFIX} version=1.0.0 hint=\"line one\n"
        "line two\" -->\n"
        "Body content.\n"
    )
    collapsed = _collapse_provenance_comment(body)
    lines = collapsed.split("\n")
    assert len(_provenance_lines(collapsed)) == 1, collapsed
    assert lines[0].startswith(_PROVENANCE_PREFIX)
    assert lines[0].endswith("-->")
    assert "line one" in lines[0] and "line two" in lines[0]
    # The body below the comment is untouched.
    assert lines[1] == "Body content."


def test_collapse_does_not_touch_lines_after_the_comment():
    body = (
        "Preamble.\n"
        f"{_PROVENANCE_PREFIX} version=1.0.0\n"
        "prompt_mode=modern -->\n"
        "Body one.\n"
        "Body two.\n"
    )
    collapsed = _collapse_provenance_comment(body)
    lines = collapsed.split("\n")
    assert lines[0] == "Preamble."
    assert len(_provenance_lines(collapsed)) == 1
    # Everything after the collapsed comment is byte-identical, including the
    # trailing empty element produced by the final newline.
    assert lines[2:] == ["Body one.", "Body two.", ""]


def test_collapse_is_a_noop_without_a_comment():
    body = "> **Extension:** …\n\nBody content.\n"
    assert _collapse_provenance_comment(body) == body


def test_collapse_is_fail_safe_on_an_unterminated_comment():
    """A comment that never closes `-->` is left alone, never eaten."""
    body = f"{_PROVENANCE_PREFIX} version=1.0.0\nBody content.\n"
    assert _collapse_provenance_comment(body) == body


# ---------------------------------------------------------------------------
# Integration: the real render path (both consumers)
# ---------------------------------------------------------------------------


def test_render_writes_exactly_one_provenance_line(tmp_path):
    """AC-5(a): the two-consumer path yields ONE complete comment line."""
    out = _render(tmp_path, _template(), strip_fields=_KEYS)
    body = _body_of(out)
    lines = _provenance_lines(body)
    assert len(lines) == 1, (
        "expected exactly one agent-meta-provenance line, got "
        f"{len(lines)}:\n" + "\n".join(lines)
    )
    assert lines[0].endswith("-->")
    assert "version=" in lines[0]
    assert "generated-from=" in lines[0]


def test_render_keeps_the_single_comment_despite_the_builder_comment(tmp_path):
    """F1 regression pin: the builder must not prepend a second, partial line.

    `generated-from` is the only key the builder could reconstruct from the
    stripped frontmatter, so a duplicated comment would show up as a second
    line carrying `generated-from=` alone.
    """
    out = _render(tmp_path, _template(), strip_fields=_KEYS)
    lines = _provenance_lines(_body_of(out))
    assert len(lines) == 1, lines
    assert "version=" in lines[0], "the surviving line must be the COMPLETE one"


def test_render_strips_the_five_keys_from_the_frontmatter(tmp_path):
    """The comment is the only place those values may survive."""
    out = _render(tmp_path, _template(), strip_fields=_KEYS)
    fm = yaml.safe_load(out.split("---", 2)[1]) or {}
    for key in ("version", "hint", "prompt_mode", "generated-from"):
        assert key not in fm, f"{key} must not stay in the v2 frontmatter"


def test_multiline_hint_yields_single_line_comment(tmp_path):
    """R8: a `hint: |` block scalar must NOT break the one-line comment.

    Both real block scalars in the repo are the SE-SE roles
    (`agents/1-generic/se-developer.md:5`, `se-junior-developer.md:5`), which
    are outside the active set today — so without this fixture the case would
    go unnoticed until someone activates them.
    """
    template = (
        "---\n"
        "name: template-se-developer\n"
        'version: "1.0.0"\n'
        "description: A description\n"
        "hint: |\n"
        "  first line of the hint\n"
        "  second line of the hint\n"
        "prompt_mode: modern\n"
        "---\n"
        "\nBody content.\n"
    )
    out = _render(tmp_path, template, strip_fields=_KEYS)
    body = _body_of(out)
    lines = _provenance_lines(body)
    assert len(lines) == 1, (
        "a multi-line hint must still produce exactly one provenance line; "
        f"got {len(lines)}:\n" + "\n".join(lines)
    )
    assert lines[0].endswith("-->"), (
        "the collapsed line must close the HTML comment: " + lines[0]
    )
    assert "hint=" in lines[0]
    assert "first line of the hint" in lines[0]
    assert "second line of the hint" in lines[0]
