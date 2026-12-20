"""Audit finding S27: provider names are validated strictly, never dropped.

Both provider toggles used to *filter* unknown names instead of rejecting them:

* ``deactivate_providers(["Gemini", "nope"])`` zipped/removed Gemini, ignored
  ``nope`` and then ``update_deactivation_config`` wrote the surviving list --
  a typo in a multi-name request produced a partial run;
* a request with *only* unknown names resolved to an empty list, which the CLI
  turned into ``provider-deactivation: {enabled: false}`` -- a wrong-case
  ``opencode`` looked like a successful deactivation;
* ``activate_providers(["Claude", "nope"])`` restored Claude and reported
  nothing about ``nope``;
* provider names reach ``provider_config[<name>]["agents_dir"]``, so an
  unvalidated ``../Claude`` was the traversal surface behind
  ``remove_provider_dir``/``zip_provider_dir``;
* both admin routes coerced a non-array ``providers`` field to ``[]`` — which
  means "all providers" — so ``{"providers": "Claude"}`` deactivated every
  provider and answered HTTP 200.

Policy (``lib.providers.validate_provider_names``, re-exported by
``lib.deactivation``): ``None``/``[]``/``all`` (in any case) select every
registered provider, every other token must be an exact, case-sensitive key of
the caller-supplied registry (the deactivate/activate paths pass
``config/ai-providers.yaml``, whose key set the three-file invariant test keeps
equal to ``config/provider-capabilities.yaml``); non-strings, empty names,
surrounding whitespace and anything with ``/``, ``\\`` or ``..`` are rejected
lexically, a non-list argument raises ``TypeError``. The admin routes answer
``400`` (also for a non-array ``providers`` field) and the CLI exits ``2`` --
both before any filesystem or ``project.yaml`` write.

Run: python -m pytest tests/test_provider_name_validation_s27.py -q
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import cli_commands, deactivation
from lib.deactivation import deactivate_providers
from lib.log import SyncLog
from lib.providers import (
    UnknownProviderName,
    load_providers_config,
    validate_provider_names,
)

_PROVIDER_CONFIG = {
    "Claude": {"agents_dir": ".claude/agents"},
    "Gemini": {"agents_dir": ".gemini/agents"},
    "Opencode": {"agents_dir": ".opencode/agents"},
}

_ADMIN_SERVER_PATH = _REPO_ROOT / "scripts" / "admin-server.py"


def _load_admin_server():
    """Load ``admin-server.py`` under a dedicated module name for this file."""
    spec = importlib.util.spec_from_file_location("admin_server_s27", _ADMIN_SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_s27"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()


def _bare_handler(
    monkeypatch: pytest.MonkeyPatch, root: Path, body: Any
):
    """Build a bare handler wired to ``root`` with stubbed body/JSON output."""
    root.mkdir(parents=True, exist_ok=True)
    cls = admin_server.AdminRequestHandler
    handler = cls.__new__(cls)
    monkeypatch.setattr(cls, "root", root, raising=False)
    monkeypatch.setattr(
        cls, "config_manager", admin_server.ConfigManager(root, mode="project_admin"),
        raising=False,
    )
    handler._read_body = lambda: body  # type: ignore[method-assign]
    replies: list[tuple[Any, int]] = []
    handler._send_json = (  # type: ignore[method-assign]
        lambda payload, status=200: replies.append((payload, status))
    )
    return handler, replies


def _seed_provider_dir(root: Path, agents_dir: str) -> Path:
    """Create ``<root>/<agents_dir>`` with one file; return the provider root."""
    agents = root / agents_dir
    agents.mkdir(parents=True)
    (agents / "x.md").write_text("x\n", encoding="utf-8")
    return agents.parent


def _recording_service(monkeypatch: pytest.MonkeyPatch, method_name: str) -> list:
    """Replace ``AuditService.<method_name>`` with a recorder; return its calls.

    Lets a route test prove that a rejected request never reaches the service
    (no directory is zipped/removed/restored).
    """
    calls: list = []

    def _record(self, providers):
        calls.append(providers)
        return {"success": True, "results": {}}

    monkeypatch.setattr(admin_server.AuditService, method_name, _record)
    return calls


# --------------------------------------------------------------------------- #
# Policy: registry lookup, keyword, case, lexical rejection                    #
# --------------------------------------------------------------------------- #


def test_valid_names_pass_through_in_request_order() -> None:
    assert validate_provider_names(["Gemini", "Claude"], _PROVIDER_CONFIG) == [
        "Gemini", "Claude",
    ]
    # Duplicates collapse but keep the first position (idempotent request).
    assert validate_provider_names(["Gemini", "Gemini"], _PROVIDER_CONFIG) == ["Gemini"]


@pytest.mark.parametrize("requested", [None, [], ["all"], ["ALL"], ["All"]])
def test_empty_and_all_keyword_select_every_registered_provider(requested) -> None:
    assert validate_provider_names(requested, _PROVIDER_CONFIG) == list(_PROVIDER_CONFIG)


def test_all_keyword_does_not_hide_an_invalid_sibling_name() -> None:
    """``["all", "nope"]`` must fail: the keyword never masks a typo."""
    with pytest.raises(UnknownProviderName):
        validate_provider_names(["all", "nope"], _PROVIDER_CONFIG)
    # "all" next to registered names stays valid and collapses to everything.
    assert validate_provider_names(["all", "Claude"], _PROVIDER_CONFIG) == list(
        _PROVIDER_CONFIG
    )


def test_registry_is_the_only_source_of_truth() -> None:
    """A newly registered provider is accepted without a code change."""
    extended = dict(_PROVIDER_CONFIG, ZCode={"agents_dir": ".zcode/agents"})
    assert validate_provider_names(["ZCode"], extended) == ["ZCode"]

    # ... and the same name is unknown for a registry that does not declare it.
    with pytest.raises(UnknownProviderName):
        validate_provider_names(["ZCode"], _PROVIDER_CONFIG)


def test_unknown_provider_name_is_rejected_with_the_registered_list() -> None:
    with pytest.raises(UnknownProviderName) as excinfo:
        validate_provider_names(["Nope"], _PROVIDER_CONFIG)
    message = str(excinfo.value)
    assert "'Nope'" in message
    assert "not a registered provider" in message
    for name in _PROVIDER_CONFIG:
        assert name in message


def test_wrong_case_is_rejected() -> None:
    """Case policy: names are exact registry keys, no case folding."""
    with pytest.raises(UnknownProviderName) as excinfo:
        validate_provider_names(["opencode"], _PROVIDER_CONFIG)
    assert "not a registered provider" in str(excinfo.value)
    assert "Opencode" in str(excinfo.value)


@pytest.mark.parametrize(
    "name",
    [
        "../Claude",
        "..",
        ".",
        "Claude/../Gemini",
        "Claude/agents",
        "..\\Claude",
        "/etc/passwd",
        "C:\\Windows",
    ],
)
def test_path_traversal_and_separators_are_rejected(name: str) -> None:
    with pytest.raises(UnknownProviderName) as excinfo:
        validate_provider_names([name], _PROVIDER_CONFIG)
    assert "path separators and '..' are not allowed" in str(excinfo.value)


@pytest.mark.parametrize("name", ["", " ", " Claude", "Claude ", "\tClaude"])
def test_empty_and_whitespace_names_are_rejected(name: str) -> None:
    with pytest.raises(UnknownProviderName):
        validate_provider_names([name], _PROVIDER_CONFIG)


@pytest.mark.parametrize("name", [None, 3, 3.5, True, {"Claude": 1}, ["Claude"]])
def test_non_string_names_are_rejected(name: Any) -> None:
    with pytest.raises(UnknownProviderName) as excinfo:
        validate_provider_names([name], _PROVIDER_CONFIG)
    assert "expected a string" in str(excinfo.value)


@pytest.mark.parametrize(
    "value",
    ["Claude", "all", {"Claude": 1}, 5, 0, 1.5, True],
    ids=["str", "all-as-str", "dict", "int", "zero", "float", "bool"],
)
def test_non_sequence_providers_argument_raises_type_error(value: Any) -> None:
    """A bare string is not a name list: no per-character iteration (S27/N2)."""
    with pytest.raises(TypeError) as excinfo:
        validate_provider_names(value, _PROVIDER_CONFIG)
    assert "providers must be a list" in str(excinfo.value)


def test_tuple_of_names_is_accepted() -> None:
    assert validate_provider_names(("Claude", "Gemini"), _PROVIDER_CONFIG) == [
        "Claude", "Gemini",
    ]
    assert validate_provider_names((), _PROVIDER_CONFIG) == list(_PROVIDER_CONFIG)


# --------------------------------------------------------------------------- #
# No partial write: validation runs before the first backup/removal/restore    #
# --------------------------------------------------------------------------- #


def test_deactivate_rejects_before_any_backup_or_removal(tmp_path: Path) -> None:
    provider_root = _seed_provider_dir(tmp_path, ".gemini/agents")

    with pytest.raises(UnknownProviderName):
        deactivate_providers(
            tmp_path, ["Gemini", "nope"], _PROVIDER_CONFIG, {}, SyncLog(),
        )

    assert provider_root.is_dir(), "rejected request must not touch the filesystem"
    assert (provider_root / "agents" / "x.md").is_file()
    assert not (tmp_path / ".backup").exists(), "no backup archive may be written"

    # Positive control: the same call without the invalid name still works.
    results = deactivate_providers(tmp_path, ["Gemini"], _PROVIDER_CONFIG, {}, SyncLog())
    assert results["Gemini"]["removed"] is True
    assert not provider_root.exists()


def test_activate_rejects_before_any_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    restores: list[str] = []
    monkeypatch.setattr(
        deactivation, "_restore_single",
        lambda project_root, provider, *a, **k: restores.append(provider) or True,
    )

    with pytest.raises(UnknownProviderName):
        deactivation.activate_providers(
            tmp_path, ["Claude", "nope"], _PROVIDER_CONFIG, {}, SyncLog(),
        )

    assert restores == []


def test_deactivate_all_still_expands_after_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    zipped: list[str] = []
    monkeypatch.setattr(
        deactivation, "zip_provider_dir",
        lambda project_root, provider, *a, **k: zipped.append(provider),
    )
    monkeypatch.setattr(deactivation, "remove_provider_dir", lambda *a, **k: True)

    deactivation.deactivate_providers(tmp_path, ["ALL"], _PROVIDER_CONFIG, {}, SyncLog())

    assert zipped == list(_PROVIDER_CONFIG)


# --------------------------------------------------------------------------- #
# Admin routes: 400 + untouched project, valid name still works                #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "method_name",
    ["_handle_deactivate_providers", "_handle_activate_providers"],
)
@pytest.mark.parametrize("name", ["Opencode", "opencode", "..", ""])
def test_admin_route_rejects_invalid_provider_with_400(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method_name: str, name: str
) -> None:
    root = tmp_path / "proj"
    handler, replies = _bare_handler(monkeypatch, root, {"providers": [name]})

    getattr(handler, method_name)()

    assert len(replies) == 1, replies
    payload, status = replies[0]
    assert status == 400
    # The registry here is the Claude-only fallback (no ai-providers.yaml).
    assert "Registered providers: Claude" in payload["error"]
    assert not (root / ".backup").exists()
    assert not (root / ".claude").exists()


@pytest.mark.parametrize(
    "method_name",
    ["_handle_deactivate_providers", "_handle_activate_providers"],
)
def test_admin_route_rejects_before_mutating_a_valid_first_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method_name: str
) -> None:
    root = tmp_path / "proj"
    provider_root = _seed_provider_dir(root, ".claude/agents")
    handler, replies = _bare_handler(
        monkeypatch, root, {"providers": ["Claude", "nope"]}
    )

    getattr(handler, method_name)()

    payload, status = replies[0]
    assert status == 400, payload
    assert provider_root.is_dir(), "no partial run for the valid first name"
    assert not (root / ".backup").exists()


@pytest.mark.parametrize(
    "method_name",
    ["_handle_deactivate_providers", "_handle_activate_providers"],
)
@pytest.mark.parametrize(
    "value",
    ["Claude", {"x": 1}, 5, 0, 1.5, True, None],
    ids=["string", "dict", "int", "zero", "float", "bool", "null"],
)
def test_admin_route_rejects_non_list_providers_without_service_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method_name: str, value: Any
) -> None:
    """B1: a non-array ``providers`` field never means "all providers".

    The routes used to coerce it to ``[]`` (= all) and answer 200, so a
    malformed body deactivated every provider.
    """
    calls = _recording_service(monkeypatch, method_name.removeprefix("_handle_"))
    root = tmp_path / "proj"
    handler, replies = _bare_handler(monkeypatch, root, {"providers": value})

    getattr(handler, method_name)()

    assert calls == [], "the service must not be reached for a malformed body"
    assert len(replies) == 1, replies
    payload, status = replies[0]
    assert status == 400, payload
    assert "'providers' must be a JSON array" in payload["error"]
    assert not (root / ".backup").exists()


@pytest.mark.parametrize(
    "method_name",
    ["_handle_deactivate_providers", "_handle_activate_providers"],
)
@pytest.mark.parametrize("body", [{}, {"providers": []}], ids=["absent", "empty-list"])
def test_admin_route_keeps_empty_selection_as_all_providers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method_name: str, body: dict
) -> None:
    """The documented ``[]`` == "all providers" contract is unchanged."""
    calls = _recording_service(monkeypatch, method_name.removeprefix("_handle_"))
    root = tmp_path / "proj"
    handler, replies = _bare_handler(monkeypatch, root, body)

    getattr(handler, method_name)()

    assert calls == [[]], "an empty selection must still select all providers"
    payload, status = replies[0]
    assert status == 200, payload


def test_admin_deactivate_then_activate_round_trip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "proj"
    provider_root = _seed_provider_dir(root, ".claude/agents")
    body = {"providers": ["Claude"]}

    handler, replies = _bare_handler(monkeypatch, root, body)
    handler._handle_deactivate_providers()
    payload, status = replies[0]
    assert status == 200, payload
    assert payload["results"]["Claude"]["removed"] is True
    assert not provider_root.exists()

    handler, replies = _bare_handler(monkeypatch, root, body)
    handler._handle_activate_providers()
    payload, status = replies[0]
    assert status == 200, payload
    assert payload["results"]["Claude"]["restored"] is True
    assert (provider_root / "agents" / "x.md").is_file()


# --------------------------------------------------------------------------- #
# CLI: exit 2, message on stderr, project.yaml untouched                       #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "flag, handler",
    [
        ("deactivate_providers", cli_commands._handle_deactivate_providers),
        ("activate_providers", cli_commands._handle_activate_providers),
    ],
)
def test_cli_rejects_unknown_name_before_config_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flag: str, handler
) -> None:
    config_path = tmp_path / ".meta-config" / "project.yaml"
    config_path.parent.mkdir(parents=True)
    original = (
        'agent-meta-version: "2.0.0-beta.1"\n'
        "ai-providers: [Claude]\n"
        "provider-deactivation:\n"
        "  enabled: true\n"
        "  mode: selective\n"
        "  providers: [Gemini]\n"
    )
    config_path.write_text(original, encoding="utf-8")

    ctx = cli_commands._SyncContext(
        args=argparse.Namespace(dry_run=False, **{flag: ["nope"]}),
        log=SyncLog(), agent_meta_root=_REPO_ROOT, project_root=tmp_path,
        config={"ai-providers": ["Claude"]}, config_path=config_path,
        variables={}, platforms=[], source_version="test", viz_cfg={},
    )

    with pytest.raises(SystemExit) as excinfo:
        handler(ctx)

    assert excinfo.value.code == 2
    assert "'nope'" in capsys.readouterr().err
    assert config_path.read_text(encoding="utf-8") == original


def test_deactivation_reexports_the_canonical_policy() -> None:
    """``lib.deactivation`` keeps its historical import surface (S27)."""
    assert deactivation.UnknownProviderName is UnknownProviderName
    assert deactivation.validate_provider_names is validate_provider_names


def test_real_registry_accepts_every_registered_provider() -> None:
    """The framework's own registry is the contract this policy is tested on."""
    registry = load_providers_config(_REPO_ROOT)
    assert validate_provider_names(list(registry), registry) == list(registry)
    with pytest.raises(UnknownProviderName):
        validate_provider_names(["claude"], registry)
