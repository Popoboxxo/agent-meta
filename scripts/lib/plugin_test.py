"""Active health-check for a single plugin, dispatched by origin-type. Shared by
`sync.py --test-plugin` (CLI) and admin-server `POST /api/plugins/<id>/test`
(HTTP) so both surfaces exercise one implementation. The three I/O seams
(_run_version, _mcp_initialize_handshake, _http_probe) are module-level so tests
mock them without real subprocess/network.
"""
from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

_SECRET_RE = re.compile(r"\{\{(\w+)\}\}")
_TIMEOUT = 8
_AGENT_META_ROOT = Path(__file__).resolve().parents[2]


def _resolve_internal_placeholders(text: str, agent_meta_root: Path | None = None) -> str:
    """Resolve non-secret built-in placeholders used by repo-owned plugins."""
    root = _AGENT_META_ROOT if agent_meta_root is None else Path(agent_meta_root)
    return text.replace("{{AGENT_META_ROOT}}", root.as_posix())


def _resolve_secrets(text: str, secrets: dict) -> str:
    return _SECRET_RE.sub(lambda m: str(secrets.get(m.group(1), m.group(0))), text)


def _unresolved_placeholder_names(text: str, secrets: dict) -> list[str]:
    """Names of `{{VAR}}` placeholders in `text` with no truthy value in
    `secrets` — i.e. the project has no value for it (issue #693: this is a
    per-project setup gap, not a broken plugin).

    Checked pre-substitution, on the raw template text, so it catches both a
    wholly missing secret (the placeholder text would survive substitution
    unchanged) AND a scaffolded-but-blank one (the shipped secrets.local
    template ships empty strings, not missing keys — after substitution that
    silently becomes just an empty string, no longer matching the `{{VAR}}`
    pattern at all). A post-substitution regex check on the resolved string
    would miss the second case, letting a blank/unresolved URL through to the
    actual connection attempt (e.g. `urllib`'s "unknown url type").
    """
    return [name for name in _SECRET_RE.findall(text) if not secrets.get(name)]


def _read_line_with_timeout(stream, timeout: float) -> str | None:
    """Read one line from stream with bounded timeout. Returns the line,
    or None on timeout. Uses a daemon thread to avoid select() limitations
    (only works on sockets on Windows, partial-line semantics on Unix).
    The thread will unblock and exit once the stream is closed by the caller."""
    q: queue.Queue = queue.Queue(maxsize=1)

    def _reader():
        try:
            q.put(stream.readline())
        except Exception:  # noqa: BLE001
            q.put("")

    t = threading.Thread(target=_reader, daemon=True)
    t.start()
    try:
        return q.get(timeout=timeout)
    except queue.Empty:
        return None  # timed out; daemon thread left running but harmless


def _run_version(binary: str) -> tuple[bool, str]:
    try:
        out = subprocess.run([binary, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=_TIMEOUT)  # noqa: S603
        msg = (out.stdout or out.stderr or "").strip().splitlines()
        return out.returncode == 0, (msg[0] if msg else f"{binary} present")
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def _mcp_initialize_handshake(command: str, args: list, env: dict) -> tuple[bool, str]:
    """Start the stdio MCP process, send an `initialize` request, read one line,
    terminate. `command` must be the path already resolved by shutil.which()
    (the caller confirms it exists before calling this) — subprocess.Popen(
    shell=False) does no PATH/PATHEXT resolution of its own, so passing the
    raw command name instead would silently break on Windows for PATHEXT-only
    shims (.cmd/.bat, typical for `npm install -g` tools) even though the same
    name resolves fine in an interactive shell. Bounded by _TIMEOUT to prevent
    hangs. Uses _read_line_with_timeout for correct timeout semantics on all
    platforms."""
    proc = None
    try:
        # Merge the plugin's declared vars ON TOP of the parent environment —
        # passing only `env` (which holds solely the plugin's own vars, no PATH
        # or HOME) makes every stdio plugin with an env: block fail to even
        # spawn (e.g. `npx`/`node` not found because PATH is gone).
        child_env = {**os.environ, **env} if env else None
        proc = subprocess.Popen([command, *args], stdin=subprocess.PIPE,  # noqa: S603
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                text=True, encoding="utf-8", errors="replace", env=child_env)
        req = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                          "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                                     "clientInfo": {"name": "agent-meta", "version": "1"}}})
        proc.stdin.write(req + "\n")
        proc.stdin.flush()
        # Read one line with bounded timeout (works on all platforms, handles partial lines)
        line = _read_line_with_timeout(proc.stdout, _TIMEOUT)
        if line is None:
            return False, f"no response within {_TIMEOUT}s"
        if not line:
            # EOF on stdout: the process exited without answering.
            return False, "no response from MCP server (process exited before replying)"
        return ("result" in line or "jsonrpc" in line), "initialize responded"
    except FileNotFoundError as exc:
        # The caller only calls this function after shutil.which(command)
        # already confirmed a resolved path exists — the "not installed" case
        # is short-circuited before we ever get here. So a FileNotFoundError
        # at this point, despite a resolved path, is an unexpected condition
        # (permissions, a TOCTOU race, or — on Windows — a resolved .cmd/.bat
        # shim that CreateProcess cannot exec directly without going through
        # the command interpreter, i.e. would need shell=True or
        # ["cmd", "/c", command, *args]; deliberately not implemented here —
        # no Windows test coverage in this repo, and shell=True on
        # externally-configured args is a command-injection risk). Report it
        # as a real FAIL, not silently as UNAVAILABLE (issue #725 misfix).
        return False, f"'{command}' failed to start despite being resolved: {exc}"
    except (BrokenPipeError, ConnectionResetError):
        # The process exited before reading the request (writing to its closed
        # stdin raced with the exit) — same user-facing outcome as no reply.
        return False, "no response from MCP server (process exited before reading the request)"
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)
    finally:
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=_TIMEOUT)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def _http_probe(url: str, headers: dict) -> tuple[int, str]:
    req = urllib.request.Request(url, headers=headers or {}, method="HEAD")  # noqa: S310
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:  # noqa: S310
        return resp.status, "reachable"


def _result(status: str, message: str, started: float) -> dict:
    return {"status": status, "message": message,
            "latency_ms": int((time.monotonic() - started) * 1000)}


def run_plugin_test(plugin_id: str, plugin_def: dict, secrets: dict | None = None) -> dict:
    """Test one plugin's reachability. status in {PASS, FAIL, UNAVAILABLE, UNKNOWN}.

    UNAVAILABLE (issue #693) marks a per-project/per-machine setup gap that is
    not a plugin bug: a local binary/command not installed on this machine, or
    a remote-saas plugin missing the secrets needed to build its URL. The
    admin UI shows these as "Experimental / nicht konfiguriert" instead of a
    scary FAIL. A real reachability/protocol failure still reports FAIL.
    """
    secrets = secrets or {}
    started = time.monotonic()
    origin = plugin_def.get("origin-type")
    conn = plugin_def.get("connection", {}) or {}

    if origin == "local-binary":
        binary = plugin_def.get("binary") or plugin_id
        # Use the resolved path from which(), not the raw `binary` string —
        # subprocess.Popen(shell=False) doesn't repeat which()'s PATH/PATHEXT
        # resolution itself (root cause of issue #725's misfix).
        resolved = shutil.which(binary)
        if resolved is None:
            return _result("UNAVAILABLE", f"binary '{binary}' not installed locally", started)
        ok, msg = _run_version(resolved)
        return _result("PASS" if ok else "FAIL", msg, started)

    if origin in ("local-process", "repo-owned-process"):
        command = _resolve_internal_placeholders(str(conn.get("command", "")))
        args = [_resolve_internal_placeholders(str(a)) for a in (conn.get("args") or [])]
        # Same reasoning as local-binary above: pass the resolved path on to
        # the handshake, not the raw command string.
        resolved_command = shutil.which(command) if command else None
        if command and resolved_command is None:
            return _result("UNAVAILABLE", f"command '{command}' not installed locally", started)
        if origin == "repo-owned-process":
            script_args = [a for a in args if a.endswith(".py")]
            for script_arg in script_args:
                if not Path(script_arg).exists():
                    return _result(
                        "UNAVAILABLE",
                        f"repo-owned script '{script_arg}' not found locally",
                        started,
                    )
        env = {
            _resolve_secrets(_resolve_internal_placeholders(str(k)), secrets): _resolve_secrets(
                _resolve_internal_placeholders(str(v)), secrets
            )
            for k, v in (conn.get("env") or {}).items()
        }
        ok, msg = _mcp_initialize_handshake(resolved_command or command, args, env)
        return _result("PASS" if ok else "FAIL", msg, started)

    if origin == "remote-saas":
        raw_url = conn.get("url", "")
        if _unresolved_placeholder_names(raw_url, secrets):
            return _result("UNAVAILABLE", "missing secret(s) — not configured for this project", started)
        url = _resolve_secrets(raw_url, secrets)
        headers = {k: _resolve_secrets(str(v), secrets) for k, v in (conn.get("headers") or {}).items()}
        try:
            code, _ = _http_probe(url, headers)
        except Exception as exc:  # noqa: BLE001 - refused/timeout/etc = not reachable
            return _result("FAIL", f"not reachable: {exc}", started)
        # Endpoint reachable if it responds with any status < 500 (incl. 401 auth errors)
        reachable = code < 500
        return _result("PASS" if reachable else "FAIL", f"HTTP {code}", started)

    return _result("UNKNOWN", f"no test strategy for origin-type '{origin}'", started)
