"""Red-first regression tests for the security decisions of #1593/#1594.

One test group per finding, all previously exploitable or fail-open:

1. ``scripts/lib/viz.py:274`` (security) — ``render_interactive_html``
   interpolated role/description/model/memory/delegation values into the
   generated ``docs/agent-graph.html`` unescaped, emitted inline ``onclick``
   handlers built from those values, and configured Mermaid with
   ``securityLevel: 'loose'`` + ``htmlLabels: true``.
2. ``scripts/lib/env.py`` (security) — the secret mask kept the first and last
   four characters, so the generated ``.meta-config/env.sh``/``env.ps1``
   transcript leaked 8 characters of every secret default.
3. ``scripts/lib/permissions.py:42/43`` (security) — hardening failed silently
   (callers learned nothing), only the file was chmodded (the directory stayed
   ``0755``) and ``os.chmod`` followed symlinks to arbitrary targets.
4. ``scripts/lib/yaml_cache.py:89`` (security) — secret exclusion matched the
   bare basename, so any document named ``secrets.local.yaml`` (a fixture) was
   uncacheable while the exclusion said nothing about *where* the store lives.
   The rule is now the resolved path (``.meta-config/<secret name>``).
5. ``scripts/issue_hygiene_check.py:130`` (security) — the WARN-only citation
   check read ``project_root / <citation>`` without confinement, so an absolute
   or ``..``-escaping citation read files outside the repository.
6. ``scripts/lib/redaction.py`` — the audit called the fleet write-token pattern
   unreachable and assumed unmasked values; pinned here: the header form was
   already masked, but the **quoted-key** form (``{"token": "..."}`` — the JSON
   dump shape the generic ``key=value`` rule cannot reach) leaked the whole
   credential. One pattern appended last (no historical output changes).

Follow-up review findings of the same change set:

* **N-1** ``permissions`` opened the hardening descriptor ``O_RDONLY`` only, so a
  secret with world read but no owner read (``0044``/``0004``) could not be
  opened by its own owner and stayed exposed while the hardening reported a
  failure. Now a write descriptor and a pinned-inode ``chmod`` (``O_PATH`` +
  ``/proc/self/fd``, ``fchmodat`` without follow) heal those modes — still
  refusing symlinks, FIFOs and any other non-regular target.
* **N-2** ``viz.render_mermaid_mindmap`` one-lined role/description but not
  ``Tier:``/``Model:``, so a newline in either value started a Markdown line in
  the generated ``agent-mindmap.md``.

Run: python3 -m pytest tests/test_security_1593_1594_sec_lib.py -q
"""
from __future__ import annotations

import errno
import os
import re
import stat
from pathlib import Path

import issue_hygiene_check as ihc  # scripts/ is on sys.path via conftest
import pytest
from lib import env as env_mod
from lib import permissions, redaction, viz, yaml_cache

_POSIX = pytest.mark.skipif(
    os.name == "nt", reason="POSIX mode bits and symlinks do not apply on Windows"
)


def _mode(path: Path) -> int:
    return path.stat().st_mode & 0o777


def _hostile_agents() -> dict:
    return {
        "orchestrator": {
            "tier": "required",
            "description": '<img src=x onerror="alert(1)">',
            "model": "",
            "models_by_provider": {"<script>alert(2)</script>": "m</script><b>"},
            "memory": "<b>team</b>",
            "children": ["developer", 'x"><script>alert(3)</script>'],
        },
        "developer": {
            "tier": "optional",
            "description": "</div><script>alert(4)</script>",
            "model": 'model"onmouseover="alert(5)',
            "models_by_provider": {},
            "memory": "",
            "children": [],
        },
        'x"><script>alert(3)</script>': {
            "tier": "optional",
            "description": "plain",
            "model": "m",
            "models_by_provider": {},
            "memory": "",
            "children": [],
        },
    }


# ---------------------------------------------------------------------------
# 1. viz.render_interactive_html — escape all data, Mermaid strict
# ---------------------------------------------------------------------------

def test_interactive_html_escapes_every_agent_value():
    """#1593 (viz.py:274): no template value may reach the page as markup."""
    html_out = viz.render_interactive_html(_hostile_agents(), {})

    for raw in (
        '<img src=x onerror="alert(1)">',
        "<script>alert(2)</script>",
        "</script><b>",
        "<b>team</b>",
        "</div><script>alert(4)</script>",
        'model"onmouseover="alert(5)',
        'x"><script>alert(3)</script>',
    ):
        assert raw not in html_out, f"unescaped payload in generated HTML: {raw}"

    # ... but the information is still rendered (escaping, not dropping).
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in html_out
    assert "&lt;b&gt;team&lt;/b&gt;" in html_out
    assert "&lt;/div&gt;&lt;script&gt;alert(4)&lt;/script&gt;" in html_out


def test_interactive_html_has_no_generated_inline_handlers():
    """#1593: delegation links must not compile names into JavaScript."""
    html_out = viz.render_interactive_html(_hostile_agents(), {})
    assert "onclick=" not in html_out
    assert 'data-agent-target="developer"' in html_out
    # One delegated listener serves all links.
    assert "closest('[data-agent-target]')" in html_out


def test_interactive_html_mermaid_runs_strict_without_html_labels():
    """#1593: ``securityLevel: 'loose'`` let graph labels inject markup."""
    html_out = viz.render_interactive_html(_hostile_agents(), {})
    assert "securityLevel: 'strict'" in html_out
    assert "securityLevel: 'loose'" not in html_out
    assert "htmlLabels: false" in html_out
    assert "htmlLabels: true" not in html_out


def test_interactive_html_escapes_the_mermaid_source():
    """The Mermaid source is DOM text: it must not open elements itself."""
    agents = {
        "orchestrator": {
            "tier": "required",
            "description": "",
            "model": "m",
            "models_by_provider": {},
            "memory": "",
            "children": [],
        },
        "</div><script>boom()</script>": {
            "tier": "optional",
            "description": "",
            "model": "m",
            "models_by_provider": {},
            "memory": "",
            "children": [],
        },
    }
    html_out = viz.render_interactive_html(agents, {})
    assert "</div><script>boom()</script>" not in html_out
    assert "&lt;/div&gt;&lt;script&gt;boom()&lt;/script&gt;" in html_out


def test_interactive_html_keeps_plain_values_readable():
    """Guard against over-escaping: harmless values stay verbatim."""
    agents = {
        "developer": {
            "tier": "recommended",
            "description": "Feature implementation",
            "model": "",
            "models_by_provider": {"Claude": "claude-sonnet-4", "Other": "m-2"},
            "memory": "team",
            "children": [],
        },
    }
    html_out = viz.render_interactive_html(agents, {})
    assert "Feature implementation" in html_out
    assert "<span>Claude: claude-sonnet-4</span>" in html_out
    assert '<div class="agent-card tier-recommended" id="developer">' in html_out


# ---------------------------------------------------------------------------
# 2. env._mask — full masking
# ---------------------------------------------------------------------------

def test_mask_hides_short_secret_completely():
    masked = env_mod._mask("s3cr3t")
    assert masked == env_mod._SECRET_MASK
    assert "s3cr3t" not in masked
    assert not any(ch in masked for ch in "s3cr3t")


def test_mask_hides_long_secret_prefix_and_suffix():
    """#1594: ``abcd****wxyz`` leaked 8 characters into the env transcript."""
    secret = "sk-live-0123456789abcdef"
    masked = env_mod._mask(secret)
    assert masked == env_mod._SECRET_MASK
    assert secret[:4] not in masked
    assert secret[-4:] not in masked
    assert str(len(secret)) not in masked  # no length oracle either


def test_mask_of_empty_value_is_empty():
    assert env_mod._mask("") == ""
    assert env_mod._mask("   ") == ""


def test_generated_env_scripts_print_only_the_full_mask(tmp_path: Path):
    config = {
        "environments": {
            "API_TOKEN": {
                "description": "api token",
                "default": "sk-live-0123456789abcdef",
                "secret": True,
            },
            "PLAIN_URL": {"description": "url", "default": "https://example.test"},
        }
    }
    env_mod.generate_env_scripts(config, tmp_path)

    bash = (tmp_path / ".meta-config" / "env.sh").read_text(encoding="utf-8")
    powershell = (tmp_path / ".meta-config" / "env.ps1").read_text(encoding="utf-8")
    secret = "sk-live-0123456789abcdef"
    for script in (bash, powershell):
        assert secret in script  # still exported/assigned for actual use
        # Only the transcript lines are assertions here: they must carry the
        # fixed-width mask and no fragment of the value.
        transcript = [
            line for line in script.splitlines()
            if "echo" in line or "Write-Host" in line
        ]
        joined = "\n".join(transcript)
        assert secret not in joined
        assert env_mod._SECRET_MASK in joined
        assert "sk-live-***" not in joined
        # Non-secret defaults keep being shown in full.
    assert "https://example.test" in bash
    assert "https://example.test" in powershell


# ---------------------------------------------------------------------------
# 3. permissions — fail closed, 0700 dirs, symlinks refused, failures reported
# ---------------------------------------------------------------------------

@_POSIX
def test_restrict_owner_only_refuses_a_symlink(tmp_path: Path):
    """#1594: ``os.chmod`` followed the link and changed the *target* mode."""
    secret = tmp_path / "outside.yaml"
    secret.write_text("token: keep\n", encoding="utf-8")
    os.chmod(secret, 0o600)
    link = tmp_path / "project.yaml"
    link.symlink_to(secret)

    assert permissions.restrict_owner_only(link) is False
    assert _mode(secret) == 0o600, "symlink target must stay untouched"
    assert link.is_symlink()


@_POSIX
def test_restrict_owner_only_refuses_a_dangling_symlink(tmp_path: Path):
    link = tmp_path / "project.yaml"
    link.symlink_to(tmp_path / "missing.yaml")
    assert permissions.restrict_owner_only(link) is False


@_POSIX
def test_restrict_owner_only_still_hardens_a_regular_file(tmp_path: Path):
    target = tmp_path / "project.yaml"
    target.write_text("project: {}\n", encoding="utf-8")
    os.chmod(target, 0o644)

    assert permissions.restrict_owner_only(target) is True
    assert _mode(target) == 0o600


@_POSIX
def test_hardening_failure_is_reported_not_swallowed(tmp_path: Path, caplog):
    """#1593: "hardening fails silently, callers learn nothing"."""
    secret = tmp_path / "outside.yaml"
    secret.write_text("token: keep\n", encoding="utf-8")
    before = _mode(secret)
    config_dir = tmp_path / ".meta-config"
    config_dir.mkdir()
    (config_dir / "project.yaml").symlink_to(secret)

    with caplog.at_level("WARNING", logger="lib.permissions"):
        findings = permissions.harden_admin_config_files(config_dir / "project.yaml")

    assert len(findings) == 1
    assert "symlink" in findings[0]
    assert any("symlink" in record.getMessage() for record in caplog.records)
    assert _mode(secret) == before, "symlink target must stay untouched"


@_POSIX
def test_hardening_reports_through_a_sync_log(tmp_path: Path):
    """A caller with a SyncLog gets the finding through its own channel."""
    class _Log:
        def __init__(self) -> None:
            self.warnings: list[str] = []

        def warning(self, message: str, p0: bool = False) -> None:
            self.warnings.append(message)

    config_dir = tmp_path / ".meta-config"
    config_dir.mkdir()
    config_dir.joinpath("project.yaml").write_text("project: {}\n", encoding="utf-8")
    (tmp_path / "elsewhere.yaml").write_text("token: x\n", encoding="utf-8")
    os.chmod(tmp_path / "elsewhere.yaml", 0o644)
    config_dir.joinpath("secrets.local.yaml").symlink_to(tmp_path / "elsewhere.yaml")

    log = _Log()
    findings = permissions.harden_admin_config_files(
        config_dir / "project.yaml", log=log
    )

    assert findings, "a refused secrets.local.yaml symlink must be a finding"
    assert any("secrets.local.yaml" in warning for warning in log.warnings)


@_POSIX
def test_harden_admin_config_files_closes_the_directory(tmp_path: Path):
    """#1594: only the file mode was enforced, ``.meta-config`` stayed open."""
    config_dir = tmp_path / ".meta-config"
    config_dir.mkdir()
    os.chmod(config_dir, 0o755)
    config_path = config_dir / "project.yaml"
    config_path.write_text("project: {}\n", encoding="utf-8")
    os.chmod(config_path, 0o644)
    sibling = config_dir / "secrets.local.yaml"
    sibling.write_text("TOKEN: value\n", encoding="utf-8")
    os.chmod(sibling, 0o644)

    assert permissions.harden_admin_config_files(config_path) == []

    assert _mode(config_path) == 0o600
    assert _mode(sibling) == 0o600
    assert _mode(config_dir) == 0o700


@_POSIX
def test_harden_admin_config_files_is_idempotent_for_missing_siblings(tmp_path: Path):
    config_dir = tmp_path / ".meta-config"
    config_dir.mkdir()
    config_path = config_dir / "project.yaml"
    config_path.write_text("project: {}\n", encoding="utf-8")

    assert permissions.harden_admin_config_files(config_path) == []
    assert not (config_dir / "plugin-catalog.yaml").exists()
    assert not (config_dir / "secrets.local.yaml").exists()


@_POSIX
def test_ensure_private_dir_creates_0700(tmp_path: Path):
    target = tmp_path / "nested" / ".meta-config"
    assert permissions.ensure_private_dir(target) is True
    assert target.is_dir()
    assert _mode(target) == 0o700


@_POSIX
def test_ensure_private_dir_heals_an_open_directory(tmp_path: Path):
    target = tmp_path / ".meta-config"
    target.mkdir()
    os.chmod(target, 0o755)
    assert permissions.ensure_private_dir(target) is True
    assert _mode(target) == 0o700


@_POSIX
def test_ensure_private_dir_refuses_a_symlinked_directory(tmp_path: Path):
    real = tmp_path / "real-config"
    real.mkdir()
    os.chmod(real, 0o755)
    link = tmp_path / ".meta-config"
    link.symlink_to(real)

    assert permissions.ensure_private_dir(link) is False
    assert _mode(real) == 0o755, "symlink target must stay untouched"


@_POSIX
def test_ensure_private_dir_refuses_a_regular_file(tmp_path: Path):
    target = tmp_path / ".meta-config"
    target.write_text("not a directory\n", encoding="utf-8")
    before = _mode(target)

    assert permissions.ensure_private_dir(target) is False
    assert _mode(target) == before


@_POSIX
def test_env_scripts_harden_their_directory(tmp_path: Path):
    """#1594: ``.meta-config`` is created 0700, not 0755 via the umask."""
    env_mod.generate_env_scripts({"environments": {}}, tmp_path)
    assert _mode(tmp_path / ".meta-config") == 0o700


# ---------------------------------------------------------------------------
# 4. yaml_cache — path-based secret exclusion
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _clean_yaml_cache():
    yaml_cache._testing.clear_cache()
    yield
    yaml_cache._testing.clear_cache()


def _yaml_file(path: Path, body: str = "a: 1\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def test_secret_store_is_never_cached(tmp_path: Path):
    """#1594: exclusion must key on the path, not on the bare basename."""
    target = _yaml_file(tmp_path / ".meta-config" / "secrets.local.yaml")
    for _ in range(3):
        yaml_cache._parse_yaml_cached(target)

    # Nothing is retained, and no read is ever served from a cache entry.
    assert yaml_cache._testing.cache_masters() == []
    assert yaml_cache._testing.stats["hits"] == 0


def test_project_yaml_stays_cacheable(tmp_path: Path):
    """Guard against over-excluding: only the secret store is excluded."""
    target = _yaml_file(tmp_path / ".meta-config" / "project.yaml")

    yaml_cache._parse_yaml_cached(target)
    yaml_cache._parse_yaml_cached(target)

    assert len(yaml_cache._testing.cache_masters()) == 1
    assert yaml_cache._testing.stats["hits"] == 1


def test_secret_basename_outside_a_secret_path_is_cached(tmp_path: Path):
    """A fixture named ``secrets.local.yaml`` is not a secret (name ≠ path)."""
    target = _yaml_file(tmp_path / "tests" / "fixtures" / "secrets.local.yaml")

    yaml_cache._parse_yaml_cached(target)
    yaml_cache._parse_yaml_cached(target)

    assert yaml_cache._testing.stats["misses"] == 1
    assert yaml_cache._testing.stats["hits"] == 1
    assert len(yaml_cache._testing.cache_masters()) == 1


def test_symlink_into_the_config_dir_is_not_cached(tmp_path: Path):
    """A symlink must not smuggle the secret store into the cache."""
    secret = _yaml_file(tmp_path / ".meta-config" / "secrets.local.yaml")
    alias = tmp_path / "alias.yaml"
    alias.symlink_to(secret)

    yaml_cache._parse_yaml_cached(alias)
    yaml_cache._parse_yaml_cached(alias)

    assert yaml_cache._testing.cache_masters() == []
    assert yaml_cache._testing.stats["hits"] == 0


# ---------------------------------------------------------------------------
# 5. issue_hygiene_check.citation_warnings — confined to the repo root
# ---------------------------------------------------------------------------

def test_citation_absolute_path_is_refused(tmp_path: Path):
    """#1594: ``/etc/hostname:1`` was read and its line count reported."""
    warnings = ihc.citation_warnings("Cite `/etc/hostname:1`\n", tmp_path)
    assert len(warnings) == 1
    assert warnings[0].startswith("outside:")
    assert "line(s)" not in warnings[0]


def test_citation_dotdot_escape_is_refused(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = _yaml_file(tmp_path / "outside" / "secret.yaml", "a: 1\nb: 2\nc: 3\n")

    warnings = ihc.citation_warnings(
        "Cite `../outside/secret.yaml:1`\n", repo
    )

    assert len(warnings) == 1
    assert warnings[0].startswith("outside:")
    assert str(outside) not in warnings[0]


def test_citation_symlink_escape_is_refused(tmp_path: Path):
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    outside = _yaml_file(tmp_path / "outside.yaml", "a: 1\n")
    (repo / "scripts" / "linked.yaml").symlink_to(outside)

    warnings = ihc.citation_warnings("Cite `scripts/linked.yaml:1`\n", repo)

    assert len(warnings) == 1
    assert warnings[0].startswith("outside:")


def test_citation_inside_the_repo_still_resolves(tmp_path: Path):
    repo = tmp_path / "repo"
    _yaml_file(repo / "scripts" / "lib" / "viz.py", "a\nb\nc\n")

    assert ihc.citation_warnings("Cite `scripts/lib/viz.py:2-3`\n", repo) == []


def test_citation_range_still_reported_inside_the_repo(tmp_path: Path):
    repo = tmp_path / "repo"
    _yaml_file(repo / "scripts" / "lib" / "viz.py", "a\nb\nc\n")

    warnings = ihc.citation_warnings("Cite `scripts/lib/viz.py:9`\n", repo)
    assert warnings == ["range: `scripts/lib/viz.py:9` (file has 3 line(s))"]


# ---------------------------------------------------------------------------
# 6. redaction — fleet write-token value stays masked (no code change)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "text",
    [
        "X-Fleet-Write-Token: abcdef123456",
        "x-fleet-write-token=abcdef123456",
        '{"x-fleet-write-token": "abcdef123456"}',
    ],
)
def test_fleet_write_token_value_is_still_masked(text: str):
    """The audit's "unreachable pattern" claim: no value leaks either way."""
    redacted = redaction.redact_text(text)
    assert "abcdef123456" not in redacted
    assert "[REDACTED]" in redacted or "***" in redacted


# ---------------------------------------------------------------------------
# 7. viz — Mermaid injection sink (review findings F-1, #1593/#1594)
# ---------------------------------------------------------------------------

#: Role name that tries every Mermaid-level escape an HTML escape cannot stop:
#: a newline to start a statement, a directive, and a ``click`` with JS.
_HOSTILE_ROLE = 'x\n%%{init: {"securityLevel":"loose"}}%%\nclick x "javascript:alert(1)"'

#: Every line of a composed ``graph TD`` must match one of these shapes. An
#: injected statement, directive or split line cannot match.
_GRAPH_LINE_RE = re.compile(
    r"^(?:```mermaid|```|graph TD"
    r'|[A-Za-z0-9_-]+\["[^"\r\n]*"\]'
    r"|[A-Za-z0-9_-]+ --> [A-Za-z0-9_-]+"
    r"|classDef (?:required|recommended|optional) fill:#[0-9a-f]{6},[^\r\n]*"
    r"|class [A-Za-z0-9_,_-]+ (?:required|recommended|optional)"
    r")$"
)


def _hostile_role_agents() -> dict:
    return {
        "orchestrator": {
            "tier": "required",
            "description": "",
            "model": "m",
            "models_by_provider": {},
            "memory": "",
            "children": [_HOSTILE_ROLE],
        },
        _HOSTILE_ROLE: {
            "tier": "optional",
            "description": "",
            "model": "m",
            "models_by_provider": {},
            "memory": "",
            "children": [],
        },
    }


def test_mermaid_graph_neutralizes_a_hostile_role_name():
    """F-1: HTML escaping does not sanitize Mermaid grammar."""
    source = viz.render_mermaid_graph_td(_hostile_role_agents())

    assert _HOSTILE_ROLE not in source
    assert "%%" not in source, "Mermaid directive survived sanitization"
    assert re.search(r"(?m)^\s*click\b", source) is None, "click statement injected"
    assert '"javascript:alert(1)"' not in source

    for line in source.splitlines():
        assert _GRAPH_LINE_RE.match(line.strip()) or line.strip() == "", (
            f"unexpected Mermaid line (possible newline injection): {line!r}"
        )


def test_mermaid_graph_ids_are_sanitized_and_unique():
    """F-1: sanitizing must not merge two distinct roles into one node."""
    agents = {
        "a b": {"tier": "required", "children": ["a_b"]},
        "a_b": {"tier": "optional", "children": []},
    }
    source = viz.render_mermaid_graph_td(agents)

    declared = re.findall(r'(?m)^\s*([A-Za-z0-9_-]+)\["', source)
    assert len(declared) == 2
    assert len(set(declared)) == 2, "sanitized ids collided"
    assert viz._mermaid_id("a b") == "a_b"
    assert viz._mermaid_id(_HOSTILE_ROLE).startswith("x_")


def test_mermaid_mindmap_neutralizes_a_hostile_role_name():
    """F-1: the mindmap is indentation-based — a newline restructures it."""
    source = viz.render_mermaid_mindmap(_hostile_role_agents())

    assert _HOSTILE_ROLE not in source
    diagram = source.split("```mermaid\n", 1)[1].split("```", 1)[0]
    assert "%%" not in diagram, "Mermaid directive survived sanitization"
    assert re.search(r"(?m)^\s*click\b", diagram) is None, "click statement injected"
    # The hostile name contributes exactly one line to the diagram.
    assert len([line for line in diagram.splitlines() if line.strip()]) == 3


#: Value that tries to start a Markdown line from inside a detail list entry.
_HOSTILE_DETAIL = "x\n## Injected heading\n- **Model:** forged"


def _mindmap_agents(detail: dict) -> dict:
    return {
        "orchestrator": {
            "tier": "required",
            "description": "",
            "model": "m",
            "models_by_provider": {},
            "memory": "",
            "children": [],
        },
        "worker": detail,
    }


def _assert_no_forged_markdown_line(source: str) -> None:
    """Every line below ``## Agenten-Details`` is a heading, a bullet or blank."""
    assert re.search(r"(?m)^#+ Injected heading", source) is None
    details = source.split("## Agenten-Details", 1)[1]
    for line in details.splitlines():
        assert not line.strip() or line.startswith(
            ("### ", "- **")
        ), f"forged Markdown line in the detail list: {line!r}"


def test_mindmap_details_neutralize_newlines_in_tier_and_model():
    """N-2: ``tier`` and ``Model:`` were emitted raw — a newline started a line."""
    source = viz.render_mermaid_mindmap(
        _mindmap_agents(
            {
                "tier": _HOSTILE_DETAIL,
                "description": _HOSTILE_DETAIL,
                "model": _HOSTILE_DETAIL,
                "models_by_provider": {},
                "memory": "",
                "children": [],
            }
        )
    )

    _assert_no_forged_markdown_line(source)


def test_mindmap_details_neutralize_newlines_in_per_provider_models():
    """N-2: the multi-provider branch interpolated provider and model raw too."""
    source = viz.render_mermaid_mindmap(
        _mindmap_agents(
            {
                "tier": "optional",
                "description": "",
                "model": "",
                "models_by_provider": {_HOSTILE_DETAIL: _HOSTILE_DETAIL, "p2": "m"},
                "memory": "",
                "children": [],
            }
        )
    )

    _assert_no_forged_markdown_line(source)


# ---------------------------------------------------------------------------
# 8. redaction — quoted-key forms that used to fail open (F-2 … F-4)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "key",
    [
        "token",
        "sessionToken",
        "clientSecret",
        "private_key",
        "credential",
        "apiKey",
        "x-fleet-write-token",
    ],
)
def test_quoted_key_masks_camel_case_and_compound_keys(key: str):
    """F-4: camelCase/compound keys were outside the quoted-key pattern."""
    text = '{"%s": "EXAMPLE_NOT_A_QUOTED_KEY_SECRET"}' % key
    redacted = redaction.redact_text(text)
    assert "EXAMPLE_NOT_A_QUOTED_KEY_SECRET" not in redacted, f"leaked for key {key!r}"


def test_quoted_key_masks_a_truncated_value():
    """F-2: a log line cut inside the value left the fragment readable."""
    text = 'upstream: {"token": "EXAMPLE_NOT_A_TRUNCATED_SECRET'
    redacted = redaction.redact_text(text)
    assert "EXAMPLE_NOT_A_TRUNCATED_SECRET" not in redacted


def test_quoted_key_masks_a_value_with_escaped_quotes():
    """F-3: ``[^"']*`` stopped at ``\\"`` and leaked the tail."""
    text = r'{"secret": "abc\"EXAMPLE_NOT_AN_ESCAPED_TAIL"}'
    redacted = redaction.redact_text(text)
    assert "EXAMPLE_NOT_AN_ESCAPED_TAIL" not in redacted


def test_quoted_key_masks_every_key_on_a_multi_key_line():
    text = '{"token": "EXAMPLE_ONE", "password": "EXAMPLE_TWO", "credential": "EXAMPLE_THREE"}'
    redacted = redaction.redact_text(text)
    for secret in ("EXAMPLE_ONE", "EXAMPLE_TWO", "EXAMPLE_THREE"):
        assert secret not in redacted, f"{secret} leaked: {redacted!r}"


def test_quoted_key_masks_yaml_flow_style():
    text = 'values: {apiKey: "EXAMPLE_NOT_A_YAML_SECRET", token: "EXAMPLE_NOT_A_YAML_TOKEN"}'
    redacted = redaction.redact_text(text)
    assert "EXAMPLE_NOT_A_YAML_SECRET" not in redacted
    assert "EXAMPLE_NOT_A_YAML_TOKEN" not in redacted


def test_unquoted_key_masks_a_quoted_value_with_a_space():
    """F-2/F-3: the generic rule used to stop at the first whitespace."""
    text = 'password: "EXAMPLE_NOT_A spaced SECRET"'
    redacted = redaction.redact_text(text)
    assert "spaced" not in redacted
    assert "SECRET" not in redacted


def test_quoted_key_leaves_harmless_json_untouched():
    text = '{"name": "agent-meta", "port": 8765, "notes": "plain text"}'
    assert redaction.redact_text(text) == text


# ---------------------------------------------------------------------------
# 9. permissions — race-free chmod (F-5) and reasons (F-8)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not hasattr(os, "O_NOFOLLOW"), reason="no O_NOFOLLOW here")
def test_hardening_opens_no_follow_and_uses_fchmod(tmp_path: Path, monkeypatch):
    """F-5: ``lstat``→``chmod`` raced; the fix opens with O_NOFOLLOW + fchmod."""
    target = tmp_path / "project.yaml"
    target.write_text("project: {}\n", encoding="utf-8")
    os.chmod(target, 0o644)

    opened_flags: list[int] = []
    real_open = os.open

    def spy_open(path, flags, *args, **kwargs):
        opened_flags.append(flags)
        return real_open(path, flags, *args, **kwargs)

    fchmod_modes: list[int] = []
    real_fchmod = os.fchmod

    def spy_fchmod(fd, mode):
        fchmod_modes.append(mode)
        return real_fchmod(fd, mode)

    monkeypatch.setattr(permissions.os, "open", spy_open)
    monkeypatch.setattr(permissions.os, "fchmod", spy_fchmod)
    monkeypatch.setattr(
        permissions.os, "chmod",
        lambda *_a, **_k: pytest.fail("chmod(path) reintroduces the symlink race"),
    )

    assert permissions.restrict_owner_only(target) is True
    assert opened_flags and opened_flags[0] & os.O_NOFOLLOW
    assert fchmod_modes == [0o600]
    assert _mode(target) == 0o600


@_POSIX
def test_restrict_owner_only_refuses_a_fifo_without_blocking(tmp_path: Path):
    """A non-regular target is refused instead of opened (no hang)."""
    fifo = tmp_path / "project.yaml"
    os.mkfifo(fifo)
    assert permissions.restrict_owner_only(fifo) is False


@_POSIX
def test_hardening_reports_a_missing_target_but_not_a_missing_sibling(tmp_path: Path):
    """F-8: a missing target is a finding; a missing sibling is expected."""
    config_dir = tmp_path / ".meta-config"
    config_dir.mkdir()
    os.chmod(config_dir, 0o755)

    findings = permissions.harden_admin_config_files(config_dir / "project.yaml")

    assert findings == [f"{config_dir / 'project.yaml'}: {permissions.SKIP_MISSING}"]
    assert _mode(config_dir) == 0o700, "the existing directory is still hardened"


# ---------------------------------------------------------------------------
# 10. permissions — owner-unreadable secrets are hardened anyway (N-1)
# ---------------------------------------------------------------------------

#: Modes that leave the *owner* without read and write: the read bit is granted
#: to group/other (or nobody), so the world can read what the owner may not even
#: open. Used to stay exposed while hardening only reported a failure.
_OWNER_DENIED_MODES = (0o044, 0o004, 0o040, 0o000)

_NEEDS_PINNED_FALLBACK = pytest.mark.skipif(
    not (getattr(os, "O_PATH", 0) and os.path.isdir("/proc/self/fd")),
    reason="pinned-inode fallback needs Linux O_PATH and /proc",
)


@_POSIX
@pytest.mark.parametrize("narrowed", _OWNER_DENIED_MODES)
def test_restrict_owner_only_heals_a_file_without_owner_read(
    tmp_path: Path, narrowed: int
):
    """N-1: ``0044``/``0004`` stayed exposed — the owner could not even open it."""
    target = tmp_path / "project.yaml"
    target.write_text("admin-ui:\n  token: keep\n", encoding="utf-8")
    os.chmod(target, narrowed)
    assert _mode(target) == narrowed

    assert permissions.restrict_owner_only(target) is True
    assert _mode(target) == 0o600


@_POSIX
def test_write_only_file_is_hardened_through_the_write_descriptor(tmp_path: Path):
    """The second ``open`` attempt (``O_WRONLY``) keeps the race-free fchmod."""
    target = tmp_path / "project.yaml"
    target.write_text("project: {}\n", encoding="utf-8")
    os.chmod(target, 0o200)

    assert permissions.restrict_owner_only(target) is True
    assert _mode(target) == 0o600


@_NEEDS_PINNED_FALLBACK
def test_owner_denied_file_is_hardened_through_the_pinned_inode(
    tmp_path: Path, monkeypatch
):
    """N-1: no followed ``chmod`` — the mode goes to the pinned, checked inode."""
    target = tmp_path / "project.yaml"
    target.write_text("admin-ui:\n  token: keep\n", encoding="utf-8")
    os.chmod(target, 0o044)

    real_open = os.open
    real_chmod = os.chmod
    chmod_targets: list[str] = []

    def spy_open(path, flags, *args, **kwargs):
        if not flags & os.O_PATH:
            # Reproduce the permission check that made the fchmod route fail.
            raise PermissionError(errno.EACCES, "denied", str(path))
        return real_open(path, flags, *args, **kwargs)

    def spy_chmod(path, mode, *args, **kwargs):
        chmod_targets.append(str(path))
        return real_chmod(path, mode, *args, **kwargs)

    monkeypatch.setattr(permissions.os, "open", spy_open)
    monkeypatch.setattr(permissions.os, "chmod", spy_chmod)

    assert permissions.restrict_owner_only(target) is True
    assert _mode(target) == 0o600
    assert chmod_targets, "the fallback must chmod something"
    assert all(t.startswith("/proc/self/fd/") for t in chmod_targets), chmod_targets


@_POSIX
def test_owner_denied_fallback_refuses_a_symlink(tmp_path: Path):
    """N-1 must not reopen the #1594 escape while healing an unreadable file."""
    secret = tmp_path / "outside.yaml"
    secret.write_text("token: keep\n", encoding="utf-8")
    os.chmod(secret, 0o044)
    link = tmp_path / "project.yaml"
    link.symlink_to(secret)

    assert permissions.restrict_owner_only(link) is False
    assert _mode(secret) == 0o044, "symlink target must stay untouched"
    # The refusal is also pinned at the fallback itself, bypassing the probe.
    applied, reason = permissions._chmod_denied_no_follow(link, 0o600)
    assert applied is False
    assert reason == permissions.SKIP_SYMLINK
    assert _mode(secret) == 0o044


@_NEEDS_PINNED_FALLBACK
def test_pinned_inode_mechanism_refuses_a_symlink_object(tmp_path: Path):
    """``O_PATH`` returns the *link* on ``O_NOFOLLOW`` — the fstat check refuses it."""
    secret = tmp_path / "outside.yaml"
    secret.write_text("token: keep\n", encoding="utf-8")
    os.chmod(secret, 0o600)
    link = tmp_path / "project.yaml"
    link.symlink_to(secret)

    applied, reason = permissions._chmod_via_pinned_inode(
        link, 0o600, os.lstat(link)
    )

    assert applied is False
    assert reason == permissions.SKIP_SYMLINK
    assert _mode(secret) == 0o600


@_POSIX
def test_owner_denied_fifo_is_refused_without_blocking(tmp_path: Path):
    """The fallback never opens a non-regular target, so a FIFO cannot hang it."""
    fifo = tmp_path / "project.yaml"
    os.mkfifo(fifo)
    os.chmod(fifo, 0o044)

    assert permissions.restrict_owner_only(fifo) is False
    assert stat.S_ISFIFO(fifo.lstat().st_mode)


@_POSIX
def test_ensure_private_dir_heals_a_directory_without_owner_read(tmp_path: Path):
    """The same N-1 route closes a ``0044`` ``.meta-config`` directory."""
    target = tmp_path / ".meta-config"
    target.mkdir()
    os.chmod(target, 0o044)

    assert permissions.ensure_private_dir(target) is True
    assert _mode(target) == 0o700


@_POSIX
def test_harden_admin_config_files_heals_an_owner_denied_config(tmp_path: Path):
    """N-1 end to end: an already-open ``0044`` config must end at ``0600``."""
    config_dir = tmp_path / ".meta-config"
    config_dir.mkdir()
    config_path = config_dir / "project.yaml"
    config_path.write_text("admin-ui:\n  token: keep\n", encoding="utf-8")
    os.chmod(config_path, 0o044)

    assert permissions.harden_admin_config_files(config_path) == []

    assert _mode(config_path) == 0o600
    assert _mode(config_dir) == 0o700


# ---------------------------------------------------------------------------
# 11. yaml_cache — basename first, resolve only when it can matter (F-7)
# ---------------------------------------------------------------------------

def test_regular_document_is_not_resolved_for_the_secret_check(tmp_path: Path, monkeypatch):
    """F-7: the hot read path paid a resolve chain for a name-only decision."""
    target = _yaml_file(tmp_path / "docs" / "project.yaml")

    resolved: list[str] = []
    real_resolve = Path.resolve

    def spy_resolve(self, *args, **kwargs):
        resolved.append(str(self))
        return real_resolve(self, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", spy_resolve)
    cache_check = yaml_cache._is_excluded_from_cache
    assert cache_check(target) is False
    assert resolved == []


def test_secret_store_name_is_still_resolved_and_excluded(tmp_path: Path):
    target = _yaml_file(tmp_path / ".meta-config" / "secrets.local.yaml")
    assert yaml_cache._is_excluded_from_cache(target) is True


def test_symlinked_document_is_still_resolved_and_excluded(tmp_path: Path):
    secret = _yaml_file(tmp_path / ".meta-config" / "secrets.local.yaml")
    alias = tmp_path / "alias.yaml"
    alias.symlink_to(secret)
    assert yaml_cache._is_excluded_from_cache(alias) is True
