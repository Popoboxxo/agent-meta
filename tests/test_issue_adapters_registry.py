"""Adapter registry + load-time hardening (Issue #1188, T3, AC-2b/AC-3, H-1/2/3/6).

The registry is data: three framework adapters, an alias (``Codeberg``) that must
not be a code branch, and a synthetic fourth adapter that exists only in YAML.
Every transport rule is enforced at load time, not at request time.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.issue_adapters import (  # noqa: E402
    load_issue_adapters,
    resolved_adapter_dump,
    select_adapter,
)
from lib.issue_conventions import IssueConfigError  # noqa: E402


def _write_registry(tmp_path: Path, adapters_yaml: str) -> Path:
    config_dir = tmp_path / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "issue-adapters.yaml").write_text(adapters_yaml, encoding="utf-8")
    return tmp_path


_TEMPLATE = """
adapters:
  acme:
    kind: http
    auth:
      env: ACME_TOKEN
      header: "{header}"
    base-url: "{base_url}"
    defaults:
      separator: {{single: "/", multi: "-"}}
      color-format: "{{color}}"
    pagination: {{param: page, size-param: per_page, size: 50}}
    ids: {{op: list, key: "id"}}
    api:
      list: {{method: GET, path: "{list_path}"}}
      create: {{method: POST, path: "/labels"}}
      update: {{method: PATCH, path: "/labels/{{id}}"}}
      delete: {{method: DELETE, path: "/labels/{{id}}"}}
    capabilities: [labels, scoped-labels]
"""


def _fixture(tmp_path: Path, *, header="Authorization: Bearer {token}",
             base_url="https://tracker.example/api/v1",
             list_path="/labels", extra: str = "") -> Path:
    text = _TEMPLATE.format(header=header, base_url=base_url, list_path=list_path)
    if extra:
        text = text.rstrip() + "\n" + extra
    return _write_registry(tmp_path, text)


# ── Framework registry ─────────────────────────────────────────────────────

def test_three_adapters_present():
    assert set(load_issue_adapters(REPO_ROOT, {})) == {"github", "gitlab", "gitea"}


def test_capabilities_sets():
    adapters = load_issue_adapters(REPO_ROOT, {})
    assert {"labels", "issue-labels", "issue-forms"} <= adapters["github"].capabilities
    assert {"labels", "scoped-labels", "issue-templates"} <= adapters["gitlab"].capabilities
    assert {"labels", "issue-templates"} <= adapters["gitea"].capabilities


def test_separator_per_cardinality():
    adapters = load_issue_adapters(REPO_ROOT, {})
    assert adapters["gitlab"].defaults["separator"] == {"single": "::", "multi": "-"}
    assert adapters["github"].defaults["separator"] == {"single": "/", "multi": "/"}


def test_codeberg_alias_selects_gitea():
    """K-3: an alias is data; no adapter name appears in the selection code."""
    adapters = load_issue_adapters(REPO_ROOT, {})
    selected = select_adapter(adapters, "inherit", {"git": {"platform": "Codeberg"}})
    assert selected.id == "gitea"


def test_inherit_uses_git_platform():
    adapters = load_issue_adapters(REPO_ROOT, {})
    assert select_adapter(adapters, "inherit", {"git": {"platform": "GitLab"}}).id == "gitlab"


def test_inherit_without_git_platform_uses_schema_default_and_variables():
    adapters = load_issue_adapters(REPO_ROOT, {})
    assert select_adapter(adapters, "inherit", {}).id == "github"
    assert select_adapter(
        adapters, "inherit", {"variables": {"GIT_PLATFORM": "GitLab"}}
    ).id == "gitlab"


def test_explicit_adapter_wins_over_platform():
    adapters = load_issue_adapters(REPO_ROOT, {})
    assert select_adapter(adapters, "github", {"git": {"platform": "GitLab"}}).id == "github"


def test_underscore_adapter_override_rejected(tmp_path):
    """A ``_``-prefixed internal key is not a visible adapter override target."""
    root = _fixture(tmp_path, extra="  _internal:\n    kind: http\n")
    with pytest.raises(IssueConfigError) as excinfo:
        load_issue_adapters(
            root,
            {"issue-conventions": {"platform-overrides": {"_internal": {}}}},
        )
    assert "_internal" in str(excinfo.value)
    assert "Known: acme." in str(excinfo.value)


def test_unknown_override_error_lists_only_visible_adapters(tmp_path):
    root = _fixture(tmp_path, extra="  _internal:\n    kind: http\n")
    with pytest.raises(IssueConfigError) as excinfo:
        load_issue_adapters(
            root,
            {"issue-conventions": {"platform-overrides": {"nosuch": {}}}},
        )
    assert "Known: acme." in str(excinfo.value)
    assert "_internal" not in str(excinfo.value)


def test_unknown_adapter_raises():
    adapters = load_issue_adapters(REPO_ROOT, {})
    with pytest.raises(IssueConfigError):
        select_adapter(adapters, "nosuch", {})


def test_every_adapter_declares_pagination():
    for adapter in load_issue_adapters(REPO_ROOT, {}).values():
        assert set(adapter.pagination) == {"param", "size-param", "size"}, adapter.id


def test_gitea_declares_ids():
    gitea = load_issue_adapters(REPO_ROOT, {})["gitea"]
    assert gitea.ids == {"op": "list", "key": "id"}
    assert "{id}" in gitea.api["update"]["path"]
    assert "{id}" in gitea.api["delete"]["path"]


def test_gitea_base_url_host_comes_from_env(monkeypatch):
    monkeypatch.delenv("GITEA_URL", raising=False)
    gitea = load_issue_adapters(REPO_ROOT, {})["gitea"]
    assert "{GITEA_URL}" in gitea.base_url


def test_project_override_merges_without_token():
    adapters = load_issue_adapters(
        REPO_ROOT,
        {"issue-conventions": {"platform-overrides": {
            "github": {"base-url": "https://api.github.com/repos"}}}},
    )
    adapter = adapters["github"]
    assert adapter.base_url == "https://api.github.com/repos"
    assert adapter.auth_env == "GITHUB_TOKEN"


def test_dump_contains_only_auth_env():
    dump = resolved_adapter_dump(load_issue_adapters(REPO_ROOT, {})["github"])
    assert dump["auth"] == {"env": "GITHUB_TOKEN"}
    assert set(dump["auth"]) == {"env"}
    assert "ghp_" not in repr(dump)


# ── Synthetic fourth adapter (AC-3) ────────────────────────────────────────

def test_synthetic_fourth_adapter_from_yaml(tmp_path):
    root = _fixture(tmp_path, extra=(
        "  forgejo-x:\n"
        "    kind: http\n"
        "    auth: {env: FORGEJO_TOKEN, header: \"Authorization: token {token}\"}\n"
        "    base-url: \"https://code.example/api/v1\"\n"
        "    pagination: {param: page, size-param: limit, size: 50}\n"
        "    api:\n"
        "      list: {method: GET, path: \"/repos/{owner}/{repo}/labels\"}\n"
        "      create: {method: POST, path: \"/repos/{owner}/{repo}/labels\"}\n"
        "    capabilities: [labels, issue-templates]\n"
    ))
    adapters = load_issue_adapters(root, {})
    assert "forgejo-x" in adapters
    assert adapters["forgejo-x"].kind == "http"
    assert select_adapter(adapters, "forgejo-x", {}).id == "forgejo-x"


# ── Load-time hardening ────────────────────────────────────────────────────

def test_http_base_url_rejected(tmp_path):
    root = _fixture(tmp_path, base_url="http://tracker.example/api/v1")
    with pytest.raises(IssueConfigError):
        load_issue_adapters(root, {})


def test_loopback_http_allowed(tmp_path):
    root = _fixture(tmp_path, base_url="http://127.0.0.1:8080/api/v1")
    assert load_issue_adapters(root, {})["acme"].base_url.startswith("http://127.0.0.1")


def test_host_change_rejected():
    with pytest.raises(IssueConfigError):
        load_issue_adapters(
            REPO_ROOT,
            {"issue-conventions": {"platform-overrides": {
                "github": {"base-url": "https://evil.example/api"}}}},
        )


def test_github_placeholder_host_rejected(monkeypatch):
    """H-2: an env placeholder must not be able to replace a literal framework host."""
    monkeypatch.setenv("EVIL_HOST", "evil.example")
    with pytest.raises(IssueConfigError, match="H-2"):
        load_issue_adapters(
            REPO_ROOT,
            {"issue-conventions": {"platform-overrides": {
                "github": {"base-url": "{EVIL_HOST}/api"}}}},
        )


def test_github_placeholder_host_rejected_when_unset(monkeypatch):
    monkeypatch.delenv("EVIL_HOST", raising=False)
    with pytest.raises(IssueConfigError, match="H-2"):
        load_issue_adapters(
            REPO_ROOT,
            {"issue-conventions": {"platform-overrides": {
                "github": {"base-url": "{EVIL_HOST}/x"}}}},
        )


def test_gitea_host_change_rejected(monkeypatch):
    """LOW 3 / H-2: the env-derived gitea host cannot be replaced by project.yaml."""
    monkeypatch.setenv("GITEA_URL", "https://gitea.example")
    with pytest.raises(IssueConfigError, match="H-2"):
        load_issue_adapters(
            REPO_ROOT,
            {"issue-conventions": {"platform-overrides": {
                "gitea": {"base-url": "https://evil.example/api/v1"}}}},
        )


def test_gitea_other_placeholder_rejected(monkeypatch):
    """An override must keep the *identical* placeholder prefix, not just any one."""
    monkeypatch.setenv("OTHER_URL", "https://gitea.example/api/v1")
    with pytest.raises(IssueConfigError, match="H-2"):
        load_issue_adapters(
            REPO_ROOT,
            {"issue-conventions": {"platform-overrides": {
                "gitea": {"base-url": "{OTHER_URL}"}}}},
        )


def test_gitea_path_only_override_allowed(monkeypatch):
    monkeypatch.delenv("GITEA_URL", raising=False)
    adapters = load_issue_adapters(
        REPO_ROOT,
        {"issue-conventions": {"platform-overrides": {
            "gitea": {"base-url": "{GITEA_URL}/custom/api/v1"}}}},
    )
    assert adapters["gitea"].base_url == "{GITEA_URL}/custom/api/v1"


@pytest.mark.parametrize(
    "base_url",
    [
        "https://user:pw@tracker.example/api/v1",
        "https://user@tracker.example/api/v1",
        "https://tracker.example/api/v1?token=abc",
        "https://tracker.example/api/v1#frag",
    ],
)
def test_userinfo_and_query_rejected(tmp_path, base_url):
    """LOW 4 / IC-6: no embedded credentials, no query string in base-url."""
    root = _fixture(tmp_path, base_url=base_url)
    with pytest.raises(IssueConfigError):
        load_issue_adapters(root, {})


@pytest.mark.parametrize("path", ["https://evil.example/x", "//evil", "../x"])
def test_absolute_path_rejected(tmp_path, path):
    root = _fixture(tmp_path, list_path=path)
    with pytest.raises(IssueConfigError):
        load_issue_adapters(root, {})


def test_unknown_path_placeholder_rejected(tmp_path):
    root = _fixture(tmp_path, list_path="/labels/{token}")
    with pytest.raises(IssueConfigError):
        load_issue_adapters(root, {})


def test_header_without_token_placeholder_rejected(tmp_path):
    root = _fixture(tmp_path, header="Authorization: Bearer")
    with pytest.raises(IssueConfigError):
        load_issue_adapters(root, {})


@pytest.mark.parametrize(
    "header",
    [
        "Authorization: Bearer {token} ghp_deadbeef",
        "Authorization: Bearer {token}deadbeef",
        "X-Api-Key: {token}SECRET",
        "Authorization: Bearer ghp_deadbeef {token}",
    ],
)
def test_header_with_literal_credential_rejected(tmp_path, header):
    """H-6: the credential slot closes the header — no literal next to it."""
    root = _fixture(tmp_path, header=header)
    with pytest.raises(IssueConfigError):
        load_issue_adapters(root, {})


@pytest.mark.parametrize(
    "header",
    [
        "Authorization: Bearer {token}",
        "PRIVATE-TOKEN: {token}",
        "Authorization: token {token}",
    ],
)
def test_header_scheme_words_allowed(tmp_path, header):
    """Only scheme words may precede the single ``{token}`` slot (H-6)."""
    root = _fixture(tmp_path, header=header)
    assert load_issue_adapters(root, {})["acme"].auth_header == header


def test_token_key_rejected(tmp_path):
    root = _write_registry(tmp_path, """
adapters:
  acme:
    kind: http
    auth: {env: ACME_TOKEN, header: "Authorization: Bearer {token}", token: "ghp_secret"}
    base-url: "https://tracker.example/api"
    pagination: {param: page, size-param: per_page, size: 50}
    api:
      list: {method: GET, path: "/labels"}
    capabilities: [labels]
""")
    with pytest.raises(IssueConfigError):
        load_issue_adapters(root, {})


def test_override_auth_env_rejected():
    with pytest.raises(IssueConfigError):
        load_issue_adapters(
            REPO_ROOT,
            {"issue-conventions": {"platform-overrides": {
                "github": {"auth": {"env": "OTHER_TOKEN"}}}}},
        )
