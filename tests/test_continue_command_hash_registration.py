"""Regression tests for #1486: Continue command renders must enter the hash baseline.

The blind writer was the **command writer** (``scripts/lib/commands.py``), not
the role-prompt renderer. Continue shares one directory for two surfaces:

``.continue/prompts/``
    role prompts (``.agent-meta-managed``, written by ``context.py`` under
    ``generate-prompts: true``) and command renders
    (``.agent-meta-commands-managed``, declared as
    ``commands_managed_index`` in ``config/ai-providers.yaml``).

``generated_file_drift._iter_managed_files()`` only read
``.agent-meta-managed`` (plus ``-mcp``/``-tools`` sidecars), so the 25 command
renders never received a baseline key: no drift warning, no backup and no
rebaseline coverage for them, while Copilot's ``.github/prompts`` (default
index name) was fully covered.

Load-bearing proof (mutation): reverting
``measure_coverage.managed_dir_specs`` to the 2-tuple/en base-index-only
enumeration makes ``test_new_command_render_enters_the_hash_baseline`` and the
end-to-end prompt-key assertions fail (the command index is then never read).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SYNC = _REPO_ROOT / "scripts" / "sync.py"
_PROVIDER_CONFIG = yaml.safe_load(
    (_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8")
)["providers"]
_VERSION = (_REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()

CONTINUE_PROMPTS = ".continue/prompts"
CONTINUE_COMMAND_INDEX = ".continue/prompts/.agent-meta-commands-managed"
HASHES_REL = ".meta-config/generated-file-hashes.json"

#: Every provider that declares its own command index. Used to prove the
#: declared-index read is opt-in per provider key, never a global behaviour.
_DECLARING = sorted(
    name for name, pc in _PROVIDER_CONFIG.items() if pc.get("commands_managed_index")
)


def _write_project_config(project: Path, provider: str, extra: str = "") -> None:
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        f'agent-meta-version: "{_VERSION}"\n'
        f"ai-providers:\n- {provider}\n"
        "dod-preset: rapid-prototyping\n"
        "variables:\n  PROJECT_NAME: hash-fixture\n  PROJECT_PREFIX: hf\n"
        "  AGENT_META_REPO: example/agent-meta\n" + extra,
        encoding="utf-8",
    )


def _run_sync(project: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_SYNC), "--config",
         str(project / ".meta-config" / "project.yaml"), *extra],
        cwd=project, capture_output=True, text=True, timeout=300,
    )


def _init_project(root: Path, provider: str, extra: str = "") -> Path:
    project = root / provider
    _write_project_config(project, provider, extra)
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    result = _run_sync(project, "--init")
    assert result.returncode == 0, (
        f"{provider}: sync --init failed\n{result.stdout[-1500:]}\n{result.stderr[-1500:]}"
    )
    return project


def _hashes(project: Path) -> dict[str, str]:
    return json.loads((project / HASHES_REL).read_text(encoding="utf-8"))["hashes"]


def _content_hash(text: str) -> str:
    from lib.io import content_hash

    return content_hash(text)


def _index_entries(project: Path, rel: str) -> set[str]:
    path = project / rel
    return {
        line.strip() for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }


# ---------------------------------------------------------------------------
# End-to-end: the reported gap (a fresh Continue render has no hash key)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def continue_project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One real ``--init`` sync (expensive), reused by the read-only tests."""
    return _init_project(tmp_path_factory.mktemp("continue-hash"), "Continue")


def test_fresh_continue_project_hashes_every_command_render(
    continue_project: Path,
) -> None:
    """Every render the command writer tracked carries a baseline key.

    Before #1486 this asserted 0: the writer registered its files in
    ``.agent-meta-commands-managed``, which the baseline reader never opened.
    """
    hashes = _hashes(continue_project)
    index = _index_entries(continue_project, CONTINUE_COMMAND_INDEX)
    assert index, "fixture must have rendered Continue commands"
    prompt_keys = {k for k in hashes if k.startswith(f"{CONTINUE_PROMPTS}/")}
    expected = {f"{CONTINUE_PROMPTS}/{name}" for name in index}
    assert prompt_keys == expected, (
        "command-render keys must equal the declared command index\n"
        f"missing: {sorted(expected - prompt_keys)}\n"
        f"unexpected: {sorted(prompt_keys - expected)}"
    )


def test_new_command_render_enters_the_hash_baseline(
    tmp_path: Path, continue_project: Path,
) -> None:
    """A render that exists on disk but not yet in the baseline gains a key.

    The exact gap from the issue: ``commit.md`` was rendered and indexed but
    had no ``generated-file-hashes.json`` key. Modelled on a private copy of
    the fixture by dropping the key, then re-capturing the baseline the way
    the sync tail does (the shared fixture must stay pristine for the other
    read-only tests).
    """
    import shutil

    project = tmp_path / "project"
    shutil.copytree(continue_project, project)
    render = project / CONTINUE_PROMPTS / "commit.md"
    assert render.is_file()

    # Model "the render exists, the baseline does not know it yet".
    data = json.loads((project / HASHES_REL).read_text(encoding="utf-8"))
    data["hashes"].pop(f"{CONTINUE_PROMPTS}/commit.md", None)
    (project / HASHES_REL).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    from lib.deactivation import get_active_providers
    from lib.generated_file_drift import capture_generated_file_hashes
    from lib.providers import load_providers_config

    config = {"ai-providers": ["Continue"]}
    provider_config = load_providers_config(_REPO_ROOT, config)
    captured = capture_generated_file_hashes(
        _REPO_ROOT, project, config, provider_config, dry_run=True,
    )
    key = f"{CONTINUE_PROMPTS}/commit.md"
    assert key in captured, "a command render must enter the would-be baseline"
    assert captured[key] == _content_hash(render.read_text(encoding="utf-8"))
    # Sanity: the provider really is active in this config (no vacuous pass).
    assert "Continue" in get_active_providers(config, provider_config)


def test_every_index_on_disk_has_baseline_keys(continue_project: Path) -> None:
    """Invariant: an index entry without a baseline key is exactly the #1486 class.

    Deliberately reads the indexes **from disk** (every ``.agent-meta-*-managed``
    file in every managed directory), not the spec under test: a writer that
    introduces an index name the baseline reader does not know fails here, which
    is precisely how the Continue command index stayed unhashed. A directory
    entry (skill-style, e.g. ``a2a-delegation-gates``) is expanded to its files.
    """
    from lib.measure_coverage import managed_dir_specs

    project = continue_project
    pc = _PROVIDER_CONFIG["Continue"]
    hashes = _hashes(project)
    checked = 0
    seen_indexes: set[str] = set()
    for dir_rel, _extra, _index_name in managed_dir_specs("Continue", pc):
        dir_path = project / dir_rel
        if not dir_path.is_dir():
            continue
        index_paths = sorted(set(dir_path.glob(".agent-meta-managed*"))
                             | set(dir_path.glob(".agent-meta-*-managed")))
        for index_path in index_paths:
            if not index_path.is_file():
                continue
            seen_indexes.add(index_path.relative_to(project).as_posix())
            for name in _index_entries(project, index_path.relative_to(project).as_posix()):
                target = dir_path / name
                paths = (
                    [p for p in sorted(target.rglob("*")) if p.is_file()]
                    if target.is_dir() else [target]
                )
                for path in paths:
                    rel = path.relative_to(project).as_posix()
                    assert rel in hashes, f"indexed but unhashed: {rel} (index {index_path.name})"
                    checked += 1
    # Non-vacuous: the fixture has an index on disk for every surface, including
    # the command writer's declared one, and 90+ entries were actually checked.
    assert CONTINUE_COMMAND_INDEX in seen_indexes, seen_indexes
    assert checked > 90, checked


# ---------------------------------------------------------------------------
# AC1: a hand edit of a command render is a drift finding + backup
# ---------------------------------------------------------------------------


def test_hand_edit_of_command_render_is_drift_finding_with_backup(tmp_path: Path) -> None:
    """Editing a hashed command render yields a finding and a safety backup."""
    project = tmp_path / "project"
    prompts = project / CONTINUE_PROMPTS
    prompts.mkdir(parents=True)
    render = prompts / "commit.md"
    render.write_text("---\ninvokable: true\n---\ngenerated\n", encoding="utf-8")
    (prompts / ".agent-meta-commands-managed").write_text("commit.md\n", encoding="utf-8")

    from lib.deactivation import get_active_providers
    from lib.generated_file_drift import (
        backup_drifted_files,
        capture_generated_file_hashes,
        resolve_drift_findings,
        scan_generated_file_drift,
    )
    from lib.log import SyncLog
    from lib.providers import load_providers_config

    config = {"ai-providers": ["Continue"]}
    provider_config = load_providers_config(_REPO_ROOT, config)
    assert "Continue" in get_active_providers(config, provider_config)

    capture_generated_file_hashes(
        _REPO_ROOT, project, config, provider_config, dry_run=False,
    )
    assert f"{CONTINUE_PROMPTS}/commit.md" in _hashes(project)

    edited = render.read_text(encoding="utf-8") + "hand edit\n"
    render.write_text(edited, encoding="utf-8")
    log = SyncLog()
    findings = scan_generated_file_drift(_REPO_ROOT, project, config, provider_config)
    paths = {f["path"] for f in findings}
    assert f"{CONTINUE_PROMPTS}/commit.md" in paths, paths

    real = resolve_drift_findings(findings, project, log, dry_run=False, written_paths=set())
    backups = backup_drifted_files(real, project, log, dry_run=False)
    assert any(b.startswith(f"{CONTINUE_PROMPTS}/commit.md.sync-backup-") for b in backups)
    backup = project / next(
        b for b in backups if b.startswith(f"{CONTINUE_PROMPTS}/commit.md.sync-backup-"))
    assert backup.read_text(encoding="utf-8") == edited


# ---------------------------------------------------------------------------
# Requirement: no key-set change for any other provider
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("provider", sorted(_PROVIDER_CONFIG))
def test_exactly_one_commands_index_is_read_and_it_is_the_declared_one(
    provider: str, tmp_path: Path,
) -> None:
    """Only the declared index name is added; every other surface keeps the base.

    For all providers without ``commands_managed_index`` (Claude, Copilot,
    Gemini, Opencode, Mammouth, ...) the commands dir enumerates exactly the
    base ``.agent-meta-managed`` entries it always did — even when a
    ``.agent-meta-commands-managed`` file happens to exist beside it.
    """
    from lib.generated_file_drift import _iter_managed_files
    from lib.measure_coverage import managed_dir_specs

    pc = _PROVIDER_CONFIG[provider]
    try:
        specs = managed_dir_specs(provider, pc)
    except Exception:  # pragma: no cover - registry shape guard
        pytest.skip(f"{provider}: no resolvable managed dir specs")
    commands_dir = pc.get("commands_dir")
    if not pc.get("has_commands", False) or not commands_dir:
        pytest.skip(f"{provider}: no commands surface")
    commands_spec = next((s for s in specs if s[0] == commands_dir), None)
    assert commands_spec is not None, f"{provider}: commands dir not enumerated"
    _dir_rel, _extra, index_name = commands_spec
    assert index_name == pc.get("commands_managed_index", ".agent-meta-managed")

    project = tmp_path / provider
    dir_path = project / commands_dir
    dir_path.mkdir(parents=True)
    (dir_path / ".agent-meta-managed").write_text("base.md\n", encoding="utf-8")
    (dir_path / ".agent-meta-commands-managed").write_text("declared.md\n", encoding="utf-8")
    (dir_path / "base.md").write_text("base\n", encoding="utf-8")
    (dir_path / "declared.md").write_text("declared\n", encoding="utf-8")

    names = {
        path.name for path in
        _iter_managed_files(_REPO_ROOT, project, provider, pc, {"ai-providers": [provider]})
        if path.parent == dir_path
    }
    if pc.get("commands_managed_index"):
        assert names == {"base.md", "declared.md"}, (
            f"{provider}: the declared index must be unioned with the base index "
            "(role prompts in the same directory must stay hashed)"
        )
    else:
        assert names == {"base.md"}, (
            f"{provider}: no declared command index means the base index only — "
            "a stray .agent-meta-commands-managed must not change the key set"
        )


def test_registry_declares_command_index_only_where_a_distinct_writer_exists(
    continue_project: Path,
) -> None:
    """The declaring set is derived from the registry, and the writer honours it.

    Continue is the only provider whose command surface shares its directory
    with another writer (role prompts under ``.agent-meta-managed``), so its
    command writer declares a distinct index file. The real sync writes exactly
    that file — not the base index — which is why the baseline reader must know
    the name (the #1486 blindness).
    """
    from lib.generated_file_drift import MANAGED_INDEX_FILENAME

    declared = _PROVIDER_CONFIG["Continue"]["commands_managed_index"]
    assert declared == CONTINUE_COMMAND_INDEX.rsplit("/", 1)[-1]
    assert declared != MANAGED_INDEX_FILENAME
    for provider, pc in _PROVIDER_CONFIG.items():
        name = pc.get("commands_managed_index")
        if name:
            assert name.startswith(".agent-meta-"), (provider, name)

    prompts = continue_project / CONTINUE_PROMPTS
    assert (prompts / declared).is_file(), (
        "the command writer must register its renders in the declared index"
    )
    # No generate-prompts in this fixture: the base index must not exist, so the
    # e2e assertion above cannot be satisfied by the role-prompt writer.
    assert not (prompts / MANAGED_INDEX_FILENAME).exists()
    # And every declaring provider's index is the one the specs reader uses.
    from lib.measure_coverage import managed_dir_specs

    for provider in _DECLARING:
        pc = _PROVIDER_CONFIG[provider]
        spec = next(
            s for s in managed_dir_specs(provider, pc) if s[0] == pc["commands_dir"])
        assert spec[2] == pc["commands_managed_index"], (provider, spec)
