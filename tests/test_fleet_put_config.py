"""Tests for the pure ``put-config`` logic in ``scripts/lib/fleet_client.py``.

Covers Task 18 (F2-T4) of ``docs/plans/2026-10-23-fleet-server-f2-plan.md``
(AC-41 allowlist/blocklist, AC-43 redaction markers, ops limit, defence in
depth in ``apply_config_ops``). Unit level only: no network, no filesystem.
"""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(_SCRIPTS_DIR))

from lib import fleet_client  # noqa: E402  (path setup must run first)
from lib.fleet_client import (  # noqa: E402
    REMOTE_NEVER_WRITABLE, REMOTE_WRITE_ALLOWLIST, apply_config_ops,
    validate_put_config_args)
from lib.redaction import REDACTED  # noqa: E402

_SHA = "a" * 64


def _args(ops, **overrides):
    """Build a valid ``put-config`` args object; ``overrides`` replace keys."""
    args = {"key": "project", "base_sha256": _SHA, "ops": ops}
    args.update(overrides)
    return args


def _set(path, value="x"):
    return {"op": "set", "path": path, "value": value}


def _code(result):
    return None if result is None else result[0]


class TestValidatePutConfigArgs(unittest.TestCase):
    """AC-41 / AC-43: form, path and value checks of the poll-thread gate."""

    def test_ac41_allowlist_boundary(self) -> None:
        for entry in REMOTE_WRITE_ALLOWLIST:
            for path in (entry, entry + ".child"):
                with self.subTest(path=path):
                    self.assertIsNone(validate_put_config_args(_args([_set(path)])))
        self.assertEqual(
            _code(validate_put_config_args(_args([_set("not-listed")]))),
            "path_not_writable")
        self.assertEqual(
            _code(validate_put_config_args(_args([_set("dod-presets")]))),
            "path_not_writable")

    def test_ac41_provider_options_and_context_profile_not_default(self) -> None:
        for path in ("provider-options", "context-profile"):
            with self.subTest(path=path):
                self.assertEqual(
                    _code(validate_put_config_args(_args([_set(path)]))),
                    "path_not_writable")

    def test_ac41_never_writable_is_exact_set(self) -> None:
        # IC-15 base set plus 'auth' (issue #1518): OIDC/break-glass settings
        # must never be remotely writable, even via an extended allowlist.
        # 'provider-isolation-exceptions' grants cross-provider read access and
        # is an authority registry like 'provider-isolation' itself.
        self.assertEqual(set(REMOTE_NEVER_WRITABLE), {
            "fleet", "admin-ui", "hooks", "repo_containment", "variables",
            "mcp-servers", "mcp-registry", "plugins", "environments",
            "allow-committed-secrets", "provider-isolation",
            "provider-isolation-exceptions", "auth"})
        self.assertEqual(len(REMOTE_NEVER_WRITABLE), 13)

    def test_delete_on_allowlisted_path_accepted(self) -> None:
        for path in ("dod-preset", "model-overrides.developer"):
            with self.subTest(path=path):
                self.assertIsNone(validate_put_config_args(
                    _args([{"op": "delete", "path": path}])))

    def test_ac41_never_writable_even_if_allowlisted(self) -> None:
        for key in REMOTE_NEVER_WRITABLE:
            extended = tuple(REMOTE_WRITE_ALLOWLIST) + (key,)
            for path in (key, key + ".child"):
                with self.subTest(path=path):
                    self.assertEqual(
                        _code(validate_put_config_args(_args([_set(path)]), extended)),
                        "path_not_writable")
                    delete = {"op": "delete", "path": path}
                    self.assertEqual(
                        _code(validate_put_config_args(_args([delete]), extended)),
                        "path_not_writable")

    def test_ac43_redaction_marker_rejected(self) -> None:
        values = (REDACTED, {"a": [REDACTED]}, [{"b": f"pre {REDACTED}"}],
                  "amf_***", {"k": "tok_***"})
        for value in values:
            with self.subTest(value=value):
                self.assertEqual(
                    _code(validate_put_config_args(_args([_set("dod-preset", value)]))),
                    "redacted_value")

    def test_ac43_clean_values_accepted(self) -> None:
        for value in ("standard", 4, None, {"a": ["b"]}, [1, 2]):
            with self.subTest(value=value):
                self.assertIsNone(
                    validate_put_config_args(_args([_set("model-overrides.x", value)])))

    def test_ops_limit_20(self) -> None:
        self.assertEqual(fleet_client.MAX_CONFIG_OPS, 20)
        self.assertEqual(
            _code(validate_put_config_args(_args([_set("dod-preset")] * 21))),
            "invalid_args")
        self.assertIsNone(validate_put_config_args(_args([_set("dod-preset")] * 20)))
        self.assertEqual(_code(validate_put_config_args(_args([]))), "invalid_args")

    def test_bad_shape_invalid_args(self) -> None:
        good = [_set("dod-preset")]
        cases = {
            "not an object": ["x"],
            "missing ops": {"key": "project", "base_sha256": _SHA},
            "missing base": {"key": "project", "ops": good},
            "missing key": {"base_sha256": _SHA, "ops": good},
            "extra key": _args(good, extra=1),
            "wrong key": _args(good, key="ai-providers"),
            "short sha": _args(good, base_sha256="a" * 63),
            "upper sha": _args(good, base_sha256="A" * 64),
            "non-hex sha": _args(good, base_sha256="g" * 64),
            "non-string sha": _args(good, base_sha256=None),
            "sha trailing newline": _args(good, base_sha256="a" * 64 + "\n"),
            "sha leading newline": _args(good, base_sha256="\n" + "a" * 64),
            "sha internal space": _args(good, base_sha256="a" * 32 + " " + "a" * 31),
            "path trailing newline": _args([_set("dod-preset.x\n")]),
            "path leading newline": _args([_set("\ndod-preset.x")]),
            "path internal space": _args([_set("dod-preset. x")]),
            "ops not list": _args({"op": "set"}),
            "op not object": _args(["set"]),
            "unknown op": _args([{"op": "rename", "path": "dod-preset"}]),
            "set without value": _args([{"op": "set", "path": "dod-preset"}]),
            "delete with value": _args(
                [{"op": "delete", "path": "dod-preset", "value": 1}]),
            "extra op key": _args([dict(_set("dod-preset"), extra=1)]),
            "slash dotdot path": _args([_set("dod-preset/../x")]),
            "dotdot segment": _args([_set("dod-preset...x")]),
            "empty segment": _args([_set("dod-preset..x")]),
            "trailing dot": _args([_set("dod-preset.")]),
            "leading dot": _args([_set(".dod-preset")]),
            "empty path": _args([_set("")]),
            "non-string path": _args([_set(None)]),
        }
        for name, args in cases.items():
            with self.subTest(name):
                self.assertEqual(_code(validate_put_config_args(args)), "invalid_args")

    def test_check_order_paths_before_values(self) -> None:
        ops = [_set("not-listed", REDACTED)]
        self.assertEqual(_code(validate_put_config_args(_args(ops))), "path_not_writable")
        # Form errors win over everything else.
        ops = [_set("not-listed", REDACTED), {"op": "bogus", "path": "x"}]
        self.assertEqual(_code(validate_put_config_args(_args(ops))), "invalid_args")

    def test_all_paths_checked_before_values(self) -> None:
        ops = [_set("dod-preset", REDACTED), _set("fleet.enabled")]
        self.assertEqual(_code(validate_put_config_args(_args(ops))), "path_not_writable")

    def test_validate_write_args_delegates_put_config(self) -> None:
        bad = _args([_set("fleet.enabled", False)])
        self.assertEqual(_code(fleet_client.validate_write_args("put-config", bad)),
                         "path_not_writable")
        self.assertIsNone(
            fleet_client.validate_write_args("put-config", _args([_set("dod-preset")])))


class TestApplyConfigOps(unittest.TestCase):
    """``apply_config_ops``: pure, sequential, atomic, allowlist-enforcing."""

    def test_set_creates_intermediate_mappings(self) -> None:
        out = apply_config_ops({"dod-preset": "a"}, [_set("model-overrides.developer")],
                               REMOTE_WRITE_ALLOWLIST)
        self.assertEqual(out, {"dod-preset": "a", "model-overrides": {"developer": "x"}})
        deep = apply_config_ops({}, [_set("roles.a.b.c", 1)], REMOTE_WRITE_ALLOWLIST)
        self.assertEqual(deep, {"roles": {"a": {"b": {"c": 1}}}})

    def test_set_overwrites_existing_scalar(self) -> None:
        out = apply_config_ops({"dod-preset": "a"}, [_set("dod-preset", "b")],
                               REMOTE_WRITE_ALLOWLIST)
        self.assertEqual(out, {"dod-preset": "b"})

    def test_delete_existing_path(self) -> None:
        current = {"model-overrides": {"developer": "x", "tester": "y"}, "dod-preset": "a"}
        out = apply_config_ops(
            current, [{"op": "delete", "path": "model-overrides.developer"}],
            REMOTE_WRITE_ALLOWLIST)
        self.assertEqual(out, {"model-overrides": {"tester": "y"}, "dod-preset": "a"})
        out = apply_config_ops(current, [{"op": "delete", "path": "dod-preset"}],
                               REMOTE_WRITE_ALLOWLIST)
        self.assertNotIn("dod-preset", out)

    def test_delete_missing_path_raises_value_error(self) -> None:
        for current, path in (({}, "dod-preset"),
                              ({"model-overrides": {}}, "model-overrides.developer"),
                              ({}, "model-overrides.developer")):
            with self.subTest(path=path, current=current):
                with self.assertRaisesRegex(ValueError, "path does not exist"):
                    apply_config_ops(current, [{"op": "delete", "path": path}],
                                     REMOTE_WRITE_ALLOWLIST)

    def test_traverse_non_mapping_raises_value_error(self) -> None:
        for current in ({"model-overrides": "scalar"}, {"model-overrides": ["a"]}):
            for op in (_set("model-overrides.developer"),
                       {"op": "delete", "path": "model-overrides.developer"}):
                with self.subTest(current=current, op=op["op"]):
                    with self.assertRaisesRegex(ValueError,
                                                "path segment is not a mapping"):
                        apply_config_ops(current, [op], REMOTE_WRITE_ALLOWLIST)

    def test_set_into_null_section_creates_mapping(self) -> None:
        # issue #1407: an existing but empty section is treated like a missing
        # one for ``set`` — the mapping is created instead of raising.
        out = apply_config_ops({"model-overrides": None},
                               [_set("model-overrides.developer")],
                               REMOTE_WRITE_ALLOWLIST)
        self.assertEqual(out, {"model-overrides": {"developer": "x"}})

    def test_delete_through_null_section_raises(self) -> None:
        # ``delete`` stays strict: a null section has no path to delete.
        with self.assertRaisesRegex(ValueError, "path does not exist"):
            apply_config_ops({"model-overrides": None},
                             [{"op": "delete",
                               "path": "model-overrides.developer"}],
                             REMOTE_WRITE_ALLOWLIST)

    def test_input_not_mutated(self) -> None:
        current = {"dod-preset": "a", "model-overrides": {"developer": "x"}}
        before = copy.deepcopy(current)
        value = {"nested": ["v"]}
        out = apply_config_ops(
            current, [_set("model-overrides.tester", value),
                      {"op": "delete", "path": "model-overrides.developer"}],
            REMOTE_WRITE_ALLOWLIST)
        self.assertEqual(current, before)
        value["nested"].append("changed")  # result must not alias the op value
        self.assertEqual(out["model-overrides"]["tester"], {"nested": ["v"]})
        out["model-overrides"]["tester"]["nested"].append("z")
        self.assertEqual(current, before)

    def test_ops_applied_sequentially(self) -> None:
        ops = [_set("model-overrides.developer", "one"),
               _set("model-overrides.developer", "two"),
               {"op": "delete", "path": "model-overrides.developer"},
               _set("model-overrides.tester", "t")]
        out = apply_config_ops({}, ops, REMOTE_WRITE_ALLOWLIST)
        self.assertEqual(out, {"model-overrides": {"tester": "t"}})
        # A later op sees the effect of an earlier one (delete after create).
        ops = [_set("roles.a", 1), {"op": "delete", "path": "roles.a"}]
        self.assertEqual(apply_config_ops({}, ops, REMOTE_WRITE_ALLOWLIST), {"roles": {}})

    def test_path_outside_allowlist_raises_value_error(self) -> None:
        for path in ("fleet.enabled", "admin-ui.token", "not-listed", "hooks"):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    apply_config_ops({}, [_set(path)], REMOTE_WRITE_ALLOWLIST)
        # Blocklist wins even with an extended allowlist.
        with self.assertRaises(ValueError):
            apply_config_ops({}, [_set("fleet.enabled")],
                             tuple(REMOTE_WRITE_ALLOWLIST) + ("fleet",))

    def test_failure_is_atomic(self) -> None:
        # The first op succeeds on the working copy; the second raises, so
        # the caller must get no partial result and ``current`` stays intact.
        current = {"dod-preset": "a"}
        before = copy.deepcopy(current)
        ops = [_set("dod-preset", "b"),
               {"op": "delete", "path": "model-overrides.developer"}]
        with self.assertRaises(ValueError):
            apply_config_ops(current, ops, REMOTE_WRITE_ALLOWLIST)
        self.assertEqual(current, before)

    def test_unsupported_op_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            apply_config_ops({}, [{"op": "rename", "path": "dod-preset"}],
                             REMOTE_WRITE_ALLOWLIST)


if __name__ == "__main__":
    unittest.main()
