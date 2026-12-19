"""Regression tests for issue #1593-C7: symmetric deprecated-secret matching.

``_deprecated_target`` accepted both suffix directions, so a *canonical* name
could be resolved to a longer *deprecated* alias — rewriting a correct
placeholder into an obsolete one. A rename is directional: the old name ends
with the new one, never the other way round.
"""

from scripts.lib.mcp_provider_config import (
    _deprecated_target,
    deprecated_secret_targets,
)


def test_deprecated_name_resolves_to_its_canonical_suffix():
    assert _deprecated_target("MCP_FOO_API_KEY", ["FOO_API_KEY"]) == "FOO_API_KEY"


def test_canonical_name_never_resolves_to_a_deprecated_prefix():
    """Reverse direction: a canonical name is not an alias of a deprecated one."""
    assert _deprecated_target("FOO_API_KEY", ["MCP_FOO_API_KEY"]) is None


def test_longest_suffix_wins():
    canonical = ["API_KEY", "FOO_API_KEY", "MCP_FOO_API_KEY"]
    assert _deprecated_target("MCP_MCP_FOO_API_KEY", canonical) == "MCP_FOO_API_KEY"


def test_unrelated_and_identical_names_do_not_alias():
    assert _deprecated_target("SOME_KEY", ["OTHER_TOKEN"]) is None
    assert _deprecated_target("FOO_API_KEY", ["FOO_API_KEY"]) is None


def test_prefix_only_overlap_is_not_a_rename():
    """``FOO`` is a prefix of the deprecated name, not a suffix -> no alias."""
    assert _deprecated_target("MCP_FOO_API_KEY", ["MCP_FOO"]) is None


def test_targets_map_is_directional_end_to_end():
    server = {
        "secrets": ["REQOGNILOOM_API_KEY"],
        "secrets-deprecated": ["MCP_REQOGNILOOM_API_KEY"],
    }
    assert deprecated_secret_targets(server) == {
        "MCP_REQOGNILOOM_API_KEY": "REQOGNILOOM_API_KEY"
    }

    reversed_declaration = {
        "secrets": ["MCP_REQOGNILOOM_API_KEY"],
        "secrets-deprecated": ["REQOGNILOOM_API_KEY"],
    }
    assert deprecated_secret_targets(reversed_declaration) == {}
