"""Render baseline harness for the test-environments feature (SPEC-TEST-ENVIRONMENTS-2026-10-31).

Freezes the **unconfigured** render of the six base role templates across the
five platform variants, so every later template edit (Tasks 8/9) can be proven
byte-neutral while ``test-environments`` is absent (AC-ENV-1, C3).

Provenance of ``tests/fixtures/test-env-baseline/hashes.json``: the fixture is
never hand-written. It is produced from the *unchanged* templates through the
real sync path::

    python3 tests/test_test_environments_render.py --capture-baseline

which runs ``python3 scripts/sync.py --config <project>/.meta-config/project.yaml
--init`` (same invocation as ``tests/test_ac01_render_identity.py::_run_sync``)
for every entry of :data:`PLATFORM_MATRIX` and hashes the rendered
``.claude/agents/*.md`` of the six roles.

Rebaseline log:

- G4 (spec-gate / DoD REQ gating): the five ``tester`` hashes moved (tester
  2.10.1, REQ-traceability gating in the template); the other roles'
  hashes are unchanged. Intended delta only.
- #1159 G5 (K-08/K-09): exactly one of 30 hashes moved, ``agent-meta/developer``
  (``da1a95ec…`` -> ``b43ddf27…``): ``agent-meta-developer`` 2.0.4 escape example,
  and its placeholder constraint line (the matrix project sets no ``EXTRA_DONTS``). Patched
  per key from ``_matrix_hashes``' own helpers, not via ``--capture-baseline``.
- #1329 (central golden rebaseline): #1329 added one provider-neutral "Measured
  evidence only" line inside ``<constraints>`` in seven execution roles
  (``code-reviewer``, ``developer``, ``devops-engineer``, ``e2e-tester``, ``git``,
  ``test-executor``, ``tester``). ``_normalized_hash`` strips frontmatter versions
  but NOT body content, so the added body line legitimately changed the rendered
  contract: **23 of 30 hashes moved; 0 added/removed**. The baseline was
  re-captured with this test's own ``--capture-baseline`` helper (the fixture is
  never hand-written); the re-pin records the intended output, not a test fix.
- #1167/T21 (central golden rebaseline, 2026-11-23,
  ``fix/decision-points-bundle-20261123``): #1167/T21: D-mandate gating extended to 24 roles;
  re-pin records intended rendered output. The branch also fixed the ``- {{#if …}}`` bullet
  form to ``{{#if …}}- `` in nine templates. In the ``rapid-prototyping`` (off) render the
  gated REQ-mandate bullet is stripped entirely, so the stray ``- `` prefix disappears.
  ``_normalized_hash`` strips frontmatter versions but NOT body content, so the OFF-state
  body legitimately changed: exactly **5 of 30 hashes moved; 0 added/removed** — all five
  ``devops-engineer`` matrix variants (``base``, ``homeassistant``, ``sharkord``, ``hacs``,
  ``agent-meta``). The baseline was re-captured with this test's own ``--capture-baseline``
  helper (the fixture is never hand-written); the re-pin records the intended output, not a
  test fix. No other role drifted; no assertion or whitelist was weakened.
- #1517 (neutral metadata defaults): exactly one of 30 hashes moved,
  ``sharkord/docker``: the new empty-string ``BUILD_COMMAND`` fallback replaces
  the literal ``{{BUILD_COMMAND}}`` token this baseline recorded (sharkord
  defines no ``BUILD_COMMAND`` platform default, while the docker agent renders
  it). The baseline was re-captured with this test's own ``--capture-baseline``
  helper (the fixture is never hand-written); the re-pin records intended
  output, not a test fix. No other role drifted.
- #1106 follow-up (hacs-tester matrix row 5 wording): exactly 1 of 30 hashes
  moved, ``hacs/tester``: row 5 now says the retry happens after an HA restart
  (``MIGRATION_ERROR`` = entry not loaded), matching the documented semantics.
  The baseline was re-captured with this test's own ``--capture-baseline``
  helper (the fixture is never hand-written); the re-pin records intended
  output, not a test fix. No other role drifted.
- #1106 (HACS entity-ID migration paved road): exactly 3 of 30 hashes moved,
  ``hacs/developer``, ``hacs/devops-engineer`` and ``hacs/tester``: the dirty-registry
  anchor rule, the mandatory migration test matrix and the CI migration duty were added
  to those HACS overrides. The baseline was re-captured with this test's own
  ``--capture-baseline`` helper (the fixture is never hand-written); the re-pin records
  intended output, not a test fix. No other role drifted.
- #1546 (context roster reduction): description-only delta of the six matrix
  roles across ``PLATFORM_MATRIX`` (agent descriptions shortened). The baseline
  was re-captured with this test's own ``--capture-baseline`` helper (the
  fixture is never hand-written): **23 of 30 hashes moved; 0 added/removed**.
  The re-pin records intended output, not a test fix.
- #676 (HACS best-practice PR 2, P2-T6): exactly **2 of 30 hashes moved; 0
  added/removed** — ``hacs/developer`` (version 1.3.5 -> 2.1.0) and
  ``hacs/devops-engineer`` (version 1.0.5 -> 1.1.0). Both bodies gained the
  HACS best-practice paved-road text added in P2-T1..P2-T5 (release
  precondition, brand asset + real GitHub Release). ``_normalized_hash`` strips
  frontmatter versions but NOT body content, so the content change legitimately
  moved these two keys. The baseline was re-captured with this test's own
  ``--capture-baseline`` helper (the fixture is never hand-written); the re-pin
  records intended output, not a test fix. No other role drifted, and
  ``hacs/tester`` is unchanged (bumped later, in P3-T5).
- #676 P3-T5 harness/lint anchors (2026-12-14): exactly **2 of 30 hashes
  moved; 0 added/removed** — ``hacs/tester`` (``0700a4db…`` -> ``1ae481b1…``)
  and ``hacs/devops-engineer`` (``c44c2875…`` -> ``aa4aa74d…``). P3-T5 added
  the harness/lint anchors (``pytest-homeassistant-custom-component``,
  ``ruff check``/``mypy`` gate, ``ir.async_create_issue`` error path) to those
  two HACS override bodies. ``_normalized_hash`` strips frontmatter versions
  but NOT body content, so the added body text legitimately moved these two
  keys. The baseline was re-captured with this test's own
  ``--capture-baseline`` helper (the fixture is never hand-written); the re-pin
  records intended output, not a test fix. No other role drifted, and
  ``hacs/developer`` (already re-pinned in P2-T6) is unchanged.
- #778 F-2/IC-2.5 (2026-12-15): exactly **15 of 30 hashes moved; 0
  added/removed** — ``base``, ``homeassistant``, ``sharkord``, ``hacs`` and
  ``agent-meta`` × ``tester``, ``e2e-tester``, ``test-executor``. S3 replaced
  the per-template delegation target lists with the byte-identical central
  handoff pointer line (``**Handoff:** declared centrally in
  `config/role-defaults.yaml` (`handoff`) — do not restate targets here.``)
  and made the ``tester`` boundary arrow-free. ``_normalized_hash`` strips
  frontmatter versions but NOT body content, so these body edits legitimately
  moved exactly those three roles; ``developer``, ``docker`` and
  ``devops-engineer`` are unchanged. The baseline was re-captured with this
  test's own ``--capture-baseline`` helper (the fixture is never
  hand-written); the re-pin records intended output, not a test fix.

- #1696 (template audit P1 fixes, 2026-12-31): exactly **3 of 30 hashes moved;
  0 added/removed** — ``hacs/developer`` (``a87aa07f…`` -> ``6ae5a546…``;
  description shortened; template 2.1.2), ``sharkord/developer``
  (``54ad5fe8…`` -> ``9aee95dd…``; description shortened; template 3.0.7) and
  ``sharkord/docker`` (``ac66324d…`` -> ``d5defc6e…``; appended
  ``## Output contract`` section; template 1.2.7).
  ``_normalized_hash`` strips frontmatter versions but NOT description or body
  content, so these content changes legitimately moved those three keys. The
  baseline was re-captured with this test's own ``--capture-baseline`` helper
  (the fixture is never hand-written); the re-pin records intended output, not
  a test fix. No other role drifted.

- #1696 (template audit low-priority fixes, 2026-12-31): exactly **5 of 30
  hashes moved; 0 added/removed** — the ``devops-engineer`` matrix entries
  (``agent-meta``, ``base``, ``homeassistant``, ``sharkord``
  ``11f43ca5…`` -> ``c736faae…``; ``hacs`` ``aa4aa74d…`` -> ``f4e1768d…``)
  because the template dropped the stale nonexistent
  ``schemas/infra-report.schema.json`` path prefix (template 1.8.3).
  ``_normalized_hash`` strips frontmatter versions but NOT body content, so
  that content change legitimately moved those keys. The baseline was
  re-captured with this test's own ``--capture-baseline`` helper (the fixture
  is never hand-written); the re-pin records intended output, not a test fix.
  No other role drifted.

Run: ``python3 -m pytest tests/test_test_environments_render.py --basetemp="{{PYTEST_BASETEMP}}"``
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, Optional, Sequence

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SYNC = REPO_ROOT / "scripts" / "sync.py"
BASELINE = Path(__file__).parent / "fixtures" / "test-env-baseline" / "hashes.json"

#: The six roles that receive the gated test-environment block (Tasks 8/9).
ROLES = (
    "developer",
    "tester",
    "e2e-tester",
    "docker",
    "devops-engineer",
    "test-executor",
)

#: Five variants: the unconfigured base plus one project per platform override.
PLATFORM_MATRIX = (
    ("base", ()),
    ("homeassistant", ("homeassistant",)),
    ("sharkord", ("sharkord",)),
    ("hacs", ("hacs",)),
    ("agent-meta", ("agent-meta",)),
)

#: Every platform override must actually reach the render (Task 1, Step 4).
OVERRIDE_COVERAGE = {
    "homeassistant": {"developer"},
    "sharkord": {"developer", "docker"},
    "hacs": {"developer", "tester", "devops-engineer"},
    "agent-meta": {"developer"},
}

#: Task 8: the minor version bump each base template receives with the gate.
BASE_VERSIONS = {
    "tester": "2.10.6",
    "e2e-tester": "1.7.3",
    "developer": "4.12.0",
    "docker": "1.10.1",
    "devops-engineer": "1.8.3",
    "test-executor": "1.3.2",
}

#: Static role line inside the gate, directly below {{TEST_ENVIRONMENT_BLOCK}}.
ROLE_LINES = {
    "tester": "Run tests locally before touching any remote environment.",
    "e2e-tester": "Run tests locally before touching any remote environment.",
    "developer": (
        "Develop and test locally first; touch a remote environment only as "
        "the rules above allow."
    ),
    "docker": (
        "Deploy to a remote environment only if its access is deploy and the "
        "approval protocol above is satisfied."
    ),
    "devops-engineer": (
        "Deploy to a remote environment only if its access is deploy and the "
        "approval protocol above is satisfied."
    ),
    "test-executor": (
        "Read-only: run existing suites against environments only as the rules "
        "above allow; never deploy."
    ),
}

#: Spec §9.1 example: one remote (both) target with a secret token plus one local.
CONFIG_YAML = """
environments:
  HA_DEV_TOKEN:
    description: "Long-lived access token of the HA dev server"
    secret: true
test-environments:
  ha-dev:
    kind: both
    url: "http://ha-dev.lan:8123"
    token-env: HA_DEV_TOKEN
    access: deploy
    remote-access: ask
    notes: "Integration erst nach lokalem Test auf den Dev-Server deployen."
  sharkord-local:
    kind: local
    notes: "Docker-Compose-Stack: docker compose run --rm test"
"""

#: Drift-only frontmatter/provenance lines: they carry the template version, not
#: rendered body content, so a minor template bump must not move the baseline
#: (Task 8 keeps ``test_unset_render_matches_baseline`` green).
_VOLATILE_LINE_RE = re.compile(
    r"^(?:version|based-on|model):.*\n?", re.MULTILINE
)
#: ``generated-from:`` keeps its source path (render identity) but not the
#: template version suffix — the same drift rule as ``based-on:``.
_GENERATED_FROM_VERSION_RE = re.compile(
    r"^(generated-from:[^\n@]*)@[^\n]*$", re.MULTILINE
)
#: The YAML frontmatter block: leading ``---`` up to the closing ``---``. The
#: volatile-line stripping is scoped to exactly this span (Advisory 1).
_FRONTMATTER_RE = re.compile(r"\A---\n.*?\n---\n?", re.DOTALL)


def _project_yaml(platforms: Sequence[str], extra_yaml: str) -> str:
    """Build the throw-away ``project.yaml`` for one matrix variant."""
    lines = [
        'agent-meta-version: "2.0.0-beta.5"',
        "ai-providers: [Claude]",
        "dod-preset: rapid-prototyping",
    ]
    if platforms:
        lines.append("platforms:")
        lines.extend("- %s" % p for p in platforms)
    lines.append("roles:")
    lines.extend("- %s" % r for r in ROLES)
    lines.append("project: {name: te, prefix: te, short: te}")
    lines.append("variables: {PROJECT_NAME: te, AGENT_META_REPO: example/agent-meta}")
    text = "\n".join(lines) + "\n"
    if extra_yaml:
        text += extra_yaml if extra_yaml.endswith("\n") else extra_yaml + "\n"
    return text


def _sync_project(
    root: Path,
    platforms: Sequence[str] = (),
    extra_yaml: str = "",
    extra_env: Optional[Dict[str, str]] = None,
) -> Path:
    """Create a minimal project, run the real sync (``--init``) and return it."""
    project = Path(root)
    (project / ".meta-config").mkdir(parents=True, exist_ok=True)
    config_path = project / ".meta-config" / "project.yaml"
    config_path.write_text(
        _project_yaml(platforms, extra_yaml), encoding="utf-8"
    )
    subprocess.run(
        ["git", "init", "-q"], cwd=str(project), check=True, capture_output=True
    )
    env = dict(os.environ)
    if extra_env:
        env.update(extra_env)
    result = subprocess.run(
        [
            sys.executable,
            str(SYNC),
            "--config",
            str(config_path),
            "--init",
        ],
        cwd=str(project),
        capture_output=True,
        text=True,
        timeout=300,
        env=env,
    )
    assert result.returncode == 0, (
        "sync failed for %s (platforms=%r)\nstdout:\n%s\nstderr:\n%s"
        % (project, tuple(platforms), result.stdout[-3000:], result.stderr[-3000:])
    )
    return project


def _role_of(stem: str) -> Optional[str]:
    """Map an agent stem to one of the six roles (longest suffix wins)."""
    for role in sorted(ROLES, key=len, reverse=True):
        if stem == role or stem.endswith("-" + role):
            return role
    return None


def _role_texts(project: Path) -> Dict[str, str]:
    """Return ``{stem: text}`` for every rendered agent of the six roles."""
    texts: Dict[str, str] = {}
    agents_dir = Path(project) / ".claude" / "agents"
    if not agents_dir.is_dir():
        return texts
    for path in sorted(agents_dir.glob("*.md")):
        if _role_of(path.stem) is not None:
            texts[path.stem] = path.read_text(encoding="utf-8")
    return texts


def _normalized_hash(text: str) -> str:
    """Hash the body contract: LF, version/provenance lines stripped.

    The volatile frontmatter keys are stripped **only inside the YAML
    frontmatter block** — a future body line starting with one of those
    prefixes must never be silently ignored.
    """
    normalized = text.replace("\r\n", "\n")
    match = _FRONTMATTER_RE.match(normalized)
    if match:
        frontmatter = _VOLATILE_LINE_RE.sub("", match.group(0))
        frontmatter = _GENERATED_FROM_VERSION_RE.sub(r"\1", frontmatter)
        normalized = frontmatter + normalized[match.end():]
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _root_normalized(text: str, *roots: Path) -> str:
    """Replace scratch paths with ``<ROOT>`` so runs on any host compare equal."""
    variants = set()
    for root in roots:
        raw = str(root)
        variants.add(raw)
        variants.add(Path(raw).as_posix())
        variants.add(raw.replace("\\", "\\\\"))
    for needle in sorted(variants, key=len, reverse=True):
        if needle:
            text = text.replace(needle, "<ROOT>")
    return text


def _matrix_hashes(root: Path) -> Dict[str, str]:
    """Sync every entry of :data:`PLATFORM_MATRIX` and hash its six role agents."""
    root = Path(root)
    hashes: Dict[str, str] = {}
    for label, platforms in PLATFORM_MATRIX:
        project = _sync_project(root / label, platforms)
        for stem, text in _role_texts(project).items():
            hashes["%s/%s" % (label, stem)] = _normalized_hash(
                _root_normalized(text, project, root)
            )
    return hashes


def _scratch_root() -> Path:
    """A fresh scratch directory below the resolved ``{{PYTEST_BASETEMP}}``."""
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from lib import tmp_paths  # noqa: PLC0415 - CLI-only import

    config = yaml.safe_load(
        (REPO_ROOT / ".meta-config" / "project.yaml").read_text(encoding="utf-8")
    )
    paths = tmp_paths.resolve_tmp_paths(REPO_ROOT, config)
    base = Path(tmp_paths.resolve_pytest_basetemp(REPO_ROOT, paths))
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="te-baseline-", dir=str(base)))


def capture_baseline() -> Path:
    """Capture the unset-render baseline from the current (unchanged) templates."""
    hashes = _matrix_hashes(_scratch_root())
    BASELINE.parent.mkdir(parents=True, exist_ok=True)
    BASELINE.write_text(
        json.dumps(hashes, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return BASELINE


def test_unset_render_matches_baseline(tmp_path_factory):
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    assert _matrix_hashes(tmp_path_factory.mktemp("teb")) == baseline


def test_matrix_exercises_every_override(tmp_path_factory):
    current = _matrix_hashes(tmp_path_factory.mktemp("teo"))
    for label, roles in OVERRIDE_COVERAGE.items():
        for role in roles:
            stems = [
                k.split("/", 1)[1]
                for k in current
                if k.startswith(label + "/") and _role_of(k.split("/", 1)[1]) == role
            ]
            assert stems, (label, role)
            assert any(
                current["%s/%s" % (label, s)] != current.get("base/%s" % s)
                for s in stems
            ), (label, role)


# ---------------------------------------------------------------------------
# Task 8: gate block in the six base templates + configured render
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", sorted(BASE_VERSIONS))
def test_template_has_gated_block_directly_after_constraints(role):
    src = (REPO_ROOT / "agents" / "1-generic" / f"{role}.md").read_text(encoding="utf-8")
    gate = (
        "{{#if TEST_ENVIRONMENTS_SET}}\n{{TEST_ENVIRONMENT_BLOCK}}\n\n"
        + ROLE_LINES[role]
        + "\n{{/if}}\n"
    )
    assert f'version: "{BASE_VERSIONS[role]}"' in src and src.count(gate) == 1
    end = src.index("</constraints>") + len("</constraints>")
    assert src[end:src.index(gate)].strip() == ""
    if "{{OUTPUT_GUARD_BLOCK}}" in src:
        assert src.index(gate) < src.index("{{OUTPUT_GUARD_BLOCK}}")


@pytest.fixture(scope="module")
def configured(tmp_path_factory):
    return _role_texts(_sync_project(tmp_path_factory.mktemp("cfg"), extra_yaml=CONFIG_YAML))


def test_configured_render_has_block_table_and_role_line(configured):  # AC-ENV-7
    assert {_role_of(s) for s in configured} == set(BASE_VERSIONS)
    for stem, text in configured.items():
        assert "## Test environments" in text
        assert "| ha-dev | both | http://ha-dev.lan:8123 | deploy | ask |" in text
        assert ROLE_LINES[_role_of(stem)] in text
        assert text.index("</constraints>") < text.index("## Test environments")


def test_configured_render_separates_block_and_role_line(configured):
    """The static role line must not lazy-continue the block's last bullet."""
    for stem, text in configured.items():
        role_line = ROLE_LINES[_role_of(stem)]
        before = text[: text.index(role_line)]
        assert before.endswith("\n\n"), stem


def test_volatile_strip_is_scoped_to_frontmatter():
    text = '---\nversion: "1.0.0"\nname: x\n---\nbody\nversion: kept\n'
    without_body_line = text.replace("version: kept\n", "")
    assert _normalized_hash(text) != _normalized_hash(without_body_line)


def test_approval_protocol_in_all_six_roles(configured):  # AC-ENV-8, AC-ENV-20
    for text in configured.values():
        assert "APPROVAL_REQUEST: env=<name>; action=<read|deploy: action>" in text
        assert "APPROVED: env=<name>; action=<action>" in text
        assert "convention boundary" in text
        block = text.split("## Test environments", 1)[1].split("\n## ", 1)[0]
        assert "{{" not in block


def test_settings_json_identical_and_no_secrets_file(tmp_path_factory):  # AC-ENV-11, AC-ENV-1
    unset = _sync_project(tmp_path_factory.mktemp("u"))
    cfg = _sync_project(tmp_path_factory.mktemp("c"), extra_yaml=CONFIG_YAML)
    assert (unset / ".claude/settings.json").read_bytes() == (
        cfg / ".claude/settings.json"
    ).read_bytes()
    assert not (unset / ".meta-config/secrets.local.yaml").exists()
    assert not (cfg / ".meta-config/secrets.local.yaml").exists()


# ---------------------------------------------------------------------------
# Task 9: the seven platform overrides follow the new base versions
# ---------------------------------------------------------------------------

#: Override file -> (own version, based-on pin) after Task 9 (AC-ENV-10).
OVERRIDES = {
    "homeassistant-developer.md": ("2.1.6", "1-generic/developer.md@4.12.0"),
    "sharkord-developer.md": ("3.0.8", "1-generic/developer.md@4.12.0"),
    "hacs-developer.md": ("2.1.3", "1-generic/developer.md@4.12.0"),
    "agent-meta-developer.md": ("2.0.7", "1-generic/developer.md@4.12.0"),
    "hacs-tester.md": ("1.2.1", "1-generic/tester.md@2.10.6"),
    "hacs-devops-engineer.md": ("1.2.1", "1-generic/devops-engineer.md@1.8.3"),
    "sharkord-docker.md": ("1.2.7", "1-generic/docker.md@1.10.1"),
}


@pytest.mark.parametrize("fname", sorted(OVERRIDES))
def test_override_version_and_based_on(fname):  # AC-ENV-10
    head = (
        REPO_ROOT / "agents" / "2-platform" / fname
    ).read_text(encoding="utf-8").split("---", 2)[1]
    ver, based = OVERRIDES[fname]
    assert f'version: "{ver}"' in head and f'based-on: "{based}"' in head


def test_extends_overrides_do_not_duplicate_the_block():
    for fname in OVERRIDES:
        if fname != "sharkord-docker.md":
            assert "TEST_ENVIRONMENT_BLOCK" not in (
                REPO_ROOT / "agents" / "2-platform" / fname
            ).read_text(encoding="utf-8")


def test_sharkord_docker_has_manual_gate_before_sprache():
    src = (
        REPO_ROOT / "agents" / "2-platform" / "sharkord-docker.md"
    ).read_text(encoding="utf-8")
    gate = (
        "{{#if TEST_ENVIRONMENTS_SET}}\n{{TEST_ENVIRONMENT_BLOCK}}\n"
        "Deploy auf eine Remote-Umgebung nur bei `access: deploy` und erfülltem Freigabeprotokoll.\n"
        "{{/if}}\n"
    )
    assert src.count(gate) == 1
    assert src.index("## Don'ts") < src.index(gate) < src.index("## Sprache")


@pytest.mark.parametrize("label", ["homeassistant", "sharkord", "hacs", "agent-meta"])
def test_override_render_with_block_resolves_anchors(label, tmp_path_factory):
    project = _sync_project(
        tmp_path_factory.mktemp(label), platforms=(label,), extra_yaml=CONFIG_YAML
    )
    log_file = project / "sync.log"
    log = (
        log_file.read_text(encoding="utf-8", errors="replace").lower()
        if log_file.exists()
        else ""
    )
    assert "anchor" not in log or "not found" not in log  # no composition-patch warning
    texts = _role_texts(project)
    for role in OVERRIDE_COVERAGE[label]:
        stems = [s for s in texts if _role_of(s) == role]
        assert stems, (label, role)
        for s in stems:
            text = texts[s]
            assert "## Test environments" in text
            if "</constraints>" in text:  # extends overrides: block after the tag anchors
                assert text.rindex("</constraints>") < text.index("## Test environments")
            else:  # sharkord-docker (standalone)
                assert text.index("## Test environments") < text.index("## Sprache")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--capture-baseline",
        action="store_true",
        help="re-render the unset matrix and overwrite the baseline fixture",
    )
    args = parser.parse_args(argv)
    if not args.capture_baseline:
        parser.error("nothing to do: pass --capture-baseline")
    path = capture_baseline()
    count = len(json.loads(path.read_text(encoding="utf-8")))
    print("wrote %s (%d hashes)" % (path, count))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
