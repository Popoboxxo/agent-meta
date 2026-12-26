"""Repo-wide pytest configuration.

Warning-only guard: pytest's basetemp must not live inside the repository.

Why (2026-09-19/20 disk incident): a basetemp under ``<repo>/.tmp/`` makes
``tmp_path`` part of the repo. Two consequences:

1. Any test that copies the repo can copy its own output back into itself and
   grow without bound (16 GB / 432,138 entries observed on 2026-09-20).
2. Tests that probe repo-root discovery (``.meta-config/`` lookup, containment
   root checks) find the real repo instead of an isolated fixture.

The guard deliberately only *warns* — it never calls ``pytest.exit`` or
``pytest.fail``. Running the suite with an in-repo basetemp stays allowed,
because that run is a legitimate diagnostic for disk safety.

See ``docs/concepts/repo-containment-prison-mode.md`` §5.5.
"""

import importlib
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest
from pytest import PytestWarning

_AGENT_META_ROOT = Path(__file__).resolve().parents[1]

#: Single source of truth for "which providers exist" in the test suite
#: (issue #1240 / spec C4). Derived from the framework registry -- never
#: hardcoded, so a newly registered provider appears in every parametrised
#: test automatically.
_SCRIPTS_DIR = _AGENT_META_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

# The tests directory itself -- appended, never inserted first, so a test
# helper can never shadow a stdlib module. Needed so `slow_tier` imports both
# in a normal run and when this file is loaded by path
# (tests/test_basetemp_guard.py).
_TESTS_DIR = Path(__file__).resolve().parent
if str(_TESTS_DIR) not in sys.path:
    sys.path.append(str(_TESTS_DIR))

from slow_tier import apply_slow_tier, register_slow_marker  # noqa: E402


def _load_all_providers():
    """Provider names from the registry, or a loud failure (no fallback).

    ``lib.providers.registered_provider_names`` is the loader delivered by
    #1239 (spec C3): the union of ``config/ai-providers.yaml`` and
    ``config/provider-capabilities.yaml``, sorted. An empty or unreadable
    registry is a framework defect -- raising here turns it into a collection
    error instead of letting tests paper over it with a stale local list.
    """
    from lib.providers import registered_provider_names

    try:
        names = registered_provider_names(_AGENT_META_ROOT)
    except Exception as exc:  # noqa: BLE001 -- re-raised with context below
        raise RuntimeError(
            "Cannot read the provider registry "
            f"({_AGENT_META_ROOT / 'config'}) for tests.ALL_PROVIDERS: {exc}"
        ) from exc
    if not names or any(not str(name).strip() for name in names):
        raise RuntimeError(
            "Provider registry is empty: config/ai-providers.yaml and "
            "config/provider-capabilities.yaml yielded no usable provider "
            "names. tests.ALL_PROVIDERS has no silent fallback -- repair the "
            "registry instead of hardcoding a provider list in a test."
        )
    return tuple(names)


ALL_PROVIDERS = _load_all_providers()

#: The hint names the framework token, never a system-temp literal: the value
#: behind ``PYTEST_BASETEMP`` is what sync.py resolves from
#: ``repo_containment.tmp-sink.system-temp-exception`` (SPEC-tmp-sink-injection,
#: AC-19). A concrete system-temp path here would be exactly the literal the
#: temp-literal guard bans in shipped text.
_EXTERNAL_BASETEMP_HINT = '--basetemp="{{PYTEST_BASETEMP}}"'


def _is_within(path, root):
    """Python 3.8-compatible stand-in for ``Path.is_relative_to`` (3.9+)."""
    path = Path(path).resolve()
    root = Path(root).resolve()
    return path == root or root in path.parents


def effective_basetemp(config):
    """Best-effort basetemp pytest will use, derived from CLI/env only.

    ``--basetemp`` wins. Otherwise pytest falls back to the system temp dir
    (``TMPDIR``, else ``tempfile.gettempdir()``) as the basetemp *root*.
    """
    given = getattr(config.option, "basetemp", None)
    if given:
        return Path(given)
    return Path(os.environ.get("TMPDIR") or tempfile.gettempdir())


def basetemp_inside_repo(config):
    """True when the effective basetemp lives inside the repository root."""
    return _is_within(effective_basetemp(config), _AGENT_META_ROOT)


def pytest_addoption(parser):
    """Register the slow-tier switch (issue #1362)."""
    parser.addoption(
        "--run-slow",
        action="store_true",
        default=False,
        help=(
            "run tests marked slow (measured > 60 s); CI passes this, "
            "the default local run skips them"
        ),
    )


def pytest_configure(config):
    """Default the test-only fsync opt-out; warn when basetemp is in the repo.

    ``setdefault`` keeps an explicitly exported ``AGENT_META_FSYNC`` (e.g. CI
    ``=1``) untouched, and subprocesses inherit the value.
    """
    register_slow_marker(config)
    os.environ.setdefault("AGENT_META_FSYNC", "0")
    if not basetemp_inside_repo(config):
        return
    config.issue_config_time_warning(
        PytestWarning(
            f"pytest basetemp '{effective_basetemp(config)}' is inside the "
            f"repository ({_AGENT_META_ROOT}). tmp_path then becomes part of the "
            "repo, so repo-root-discovery tests can find the real .meta-config/ "
            "and any repo copy can recurse into its own output. Pass an external "
            f"basetemp, e.g. {_EXTERNAL_BASETEMP_HINT}. Warning only — the run "
            "continues."
        ),
        stacklevel=2,
    )


def pytest_collection_modifyitems(config, items):
    """Skip slow items unless ``--run-slow`` was passed (issue #1362)."""
    apply_slow_tier(items, run_slow=config.getoption("run_slow"))


@pytest.fixture(autouse=True)
def _reset_yaml_parse_cache():
    """Start every test with an empty process-local YAML parse cache (C2).

    The cache is keyed on (path, stat signature); ``tmp_path`` files are
    fresh per test, but an empty cache keeps parse-count assertions and
    monkeypatched loaders deterministic regardless of test order.
    """
    from lib import yaml_cache as lib_yaml_cache

    lib_yaml_cache._testing.clear_cache()
    yield


@pytest.fixture(autouse=True)
def _reset_fsync_warned():
    """Re-arm the fsync warn-once flag so every test warns deterministically."""
    from lib import io as lib_io

    lib_io._FSYNC_WARNED = False
    yield


@pytest.fixture(autouse=True)
def _no_interactive_prompts(monkeypatch):
    """No test run may ask before destroying a user file (#1742), not even ``-s``.

    The library is imported under two names in this suite; both are patched.
    """
    for name in ("lib.generated_file_drift", "scripts.lib.generated_file_drift"):
        module = importlib.import_module(name)
        monkeypatch.setattr(module, "_is_interactive", lambda: False)


@pytest.fixture(scope="module")
def hook_project_root(tmp_path_factory):
    """Module-scoped throw-away project root for the hook test modules.

    Carries a copy of this repo's ``.meta-config/project.yaml`` (hence
    ``orchestrator.strict: true``, which makes the ``STRICT_CASES``
    meaningful) plus an existing ``.claude/hooks/`` directory.

    Deliberately *not* done here:

    * no ``.claude/hooks/.guard-audit.log`` is created -- the hook under test
      creates it on demand, which is what proves the write lands in the
      fixture and not in the checkout;
    * no repo tree is copied;
    * nothing depends on the warning-only basetemp guard in
      ``pytest_configure``: the fixture is isolated via ``tmp_path_factory``
      regardless of where the basetemp lives (IC-3 "Nicht-Zusicherung").

    Module scope keeps it once-per-worker-per-module under
    ``-n 2 --dist loadfile``; callers must use the root as both the child
    ``cwd=`` and the payload ``cwd`` so the hook sees the same project the
    test asserts against.
    """
    root = tmp_path_factory.mktemp("hook-project")
    (root / ".meta-config").mkdir()
    shutil.copy(
        _AGENT_META_ROOT / ".meta-config" / "project.yaml",
        root / ".meta-config" / "project.yaml",
    )
    (root / ".claude" / "hooks").mkdir(parents=True)
    return root
