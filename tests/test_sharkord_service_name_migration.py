"""Task 8 (platform-project-defaults feature): sharkord's
{{platform.sharkord.host_lan_ip}} template placeholder migrated to the
generic, platform-cascaded {{HOST_LAN_IP}} (design spec Architektur §1 --
sharkord SERVICE_NAME/HOST_LAN_IP duplication cleanup).

Verified real call sites before writing this test (grep, see plan Task 8
notes): agents/2-platform/sharkord-docker.md lines 139 and 157 were the
ONLY two real usages of {{platform.sharkord.host_lan_ip}} in the whole
repo; {{platform.sharkord.service_name}} had ZERO real usages (only the
design spec's own illustrative comment) -- so only host_lan_ip needed a
template edit; service_name's now-redundant defaults key is removed outright.
Spec: docs/superpowers/specs/2026-09-09-platform-project-defaults-design.md
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.timeouts import SYNC_TIMEOUT, SYNC_VALIDATE_TIMEOUT

_REPO_ROOT = Path(__file__).resolve().parents[1]

_PROJECT_YAML = """
agent-meta-version: 0.101.0
ai-providers: [Claude]
platforms: [sharkord]
roles: [orchestrator, docker, git]
project:
  name: sharkord-migration-test
  prefix: smt
  short: sharkord-migration-test
"""


def test_generated_docker_agent_has_no_leftover_platform_namespace_placeholder(tmp_path):
    (tmp_path / ".meta-config").mkdir()
    (tmp_path / ".meta-config" / "project.yaml").write_text(_PROJECT_YAML, encoding="utf-8")

    sync_result = subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py")],
        cwd=str(tmp_path), capture_output=True, text=True, timeout=SYNC_TIMEOUT,
    )
    assert sync_result.returncode == 0, sync_result.stdout + sync_result.stderr

    validate_result = subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py"), "--validate"],
        cwd=str(tmp_path), capture_output=True, text=True,
        timeout=SYNC_VALIDATE_TIMEOUT,
    )
    assert validate_result.returncode == 0, validate_result.stdout + validate_result.stderr

    docker_agent = tmp_path / ".claude" / "agents" / "docker.md"
    assert docker_agent.is_file()
    content = docker_agent.read_text(encoding="utf-8")
    assert "{{platform.sharkord.service_name}}" not in content
    assert "{{platform.sharkord.host_lan_ip}}" not in content
    assert "127.0.0.1" in content  # HOST_LAN_IP resolved via the platform cascade (Task 3)


# --- #1401: every compose invocation carries an explicit project namespace -------------
#
# ADR-6: no new template placeholder. Each compose invocation uses a literal, slug-safe
# example project name, and every compose file template sets a top-level `name:`.
# The fourth entry is the versioned standalone render of the generic docker role: it is
# sync output, but it is committed, so it must stay `-p`-clean too (AC-1401.4).

_COMPOSE_SUBCOMMANDS = (
    "up|down|logs|exec|build|ps|restart|run|start|stop|pull|config|create|kill|rm|"
    "top|scale|wait|watch|cp|events|port|images|ls|version|pause|unpause"
)
# `docker compose [<flag> <value>]… <subcommand>` — matches executable invocations only.
_COMPOSE_INVOCATION = re.compile(
    r"\bdocker\s+compose\b"
    r"(?:\s+(?:-[fp]|--file|--project-name|--project-directory)(?:=|\s+)\S+)*"
    rf"\s+(?:{_COMPOSE_SUBCOMMANDS})\b"
)
_PROJECT_FLAG = re.compile(r"\s-p(?:\s+|=)(?P<slug>\S+)")
_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")

_COMPOSE_SOURCES = (
    "agents/1-generic/docker.md",
    "agents/2-platform/sharkord-docker.md",
    "templates/configs/agent-meta.config.example.yaml",
    "standalone/agents/docker.md",
)


def _compose_code_lines(text: str) -> list[tuple[int, str]]:
    return [
        (lineno, line.strip())
        for lineno, line in enumerate(text.splitlines(), 1)
        if _COMPOSE_INVOCATION.search(line)
    ]


@pytest.mark.parametrize("relpath", _COMPOSE_SOURCES)
def test_every_compose_invocation_declares_project_namespace(relpath: str) -> None:
    text = (_REPO_ROOT / relpath).read_text(encoding="utf-8")
    lines = _compose_code_lines(text)
    assert lines, f"{relpath}: no compose invocation matched — detection pattern drifted"

    missing = [f"{relpath}:{lineno}: {line}" for lineno, line in lines if not _PROJECT_FLAG.search(line)]
    assert not missing, "compose invocation without -p <project>:\n" + "\n".join(missing)

    for lineno, line in lines:
        slug = _PROJECT_FLAG.search(line).group("slug")
        assert _SLUG.match(slug), f"{relpath}:{lineno}: {slug!r} is not a valid compose slug"


def test_sharkord_compose_template_sets_top_level_project_name() -> None:
    text = (_REPO_ROOT / "agents/2-platform/sharkord-docker.md").read_text(encoding="utf-8")
    yaml_blocks = re.findall(r"```ya?ml\n(.*?)```", text, re.DOTALL)
    compose_blocks = [b for b in yaml_blocks if re.search(r"^services:", b, re.MULTILINE)]
    assert len(compose_blocks) == 1, "expected exactly one compose template block"
    first_line = compose_blocks[0].splitlines()[0]
    assert first_line.startswith("name: "), f"compose template lacks top-level name:, got {first_line!r}"
