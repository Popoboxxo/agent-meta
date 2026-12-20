# Remote Access to the Admin UI

The Admin UI (`scripts/admin-server.py` + `docs/ui/admin-ui.html`) is a
zero-dependency HTTP server that exposes a visual configuration surface for
agent-meta. By default it binds to **loopback only** (`127.0.0.1`) and requires
**no authentication** — anyone with shell access to the machine can open it.
This guide shows you how to:

1. Run and manage the server (start / stop / status / restart).
2. Expose it beyond localhost **with token authentication**.
3. Access it from a browser or `curl` — and how the token travels.
4. Diagnose the most common failure modes.

> **In a consumer repository** agent-meta is a submodule. The server script then
> lives at `.agent-meta/scripts/admin-server.py` and you usually pass
> `--root .` so the server finds `.meta-config/project.yaml`. All commands below
> use the top-level `scripts/admin-server.py` path; adapt it if you run from a
> submodule layout.

---

## 1. Server lifecycle

Run the server in the **foreground** (historic default, stops on `Ctrl+C`):

```bash
python3 scripts/admin-server.py
```

Or manage it as a **detached background process**:

```bash
python3 scripts/admin-server.py start      # launch detached, returns immediately
python3 scripts/admin-server.py status     # show running state of all services
python3 scripts/admin-server.py restart    # stop, then start again
python3 scripts/admin-server.py stop       # stop Admin UI + Viz dashboard + MCP server
```

Notes on the detached mode:

- `start` writes its PID to `.meta-viz/.admin-server-pid` and logs to
  `.meta-viz/admin-server.log`. A second `start` while the server is running
  prints `Admin UI already running (PID: …)` and does nothing.
- `stop` tears down **all three** services together (Admin UI, Viz dashboard,
  MCP SSE server) — `start` brings them up together.
- The same server can be launched via the sync entry point:
  `python3 scripts/sync.py --admin` (after a sync) or
  `python3 scripts/sync.py --admin-only` (skip the sync).

---

## 2. CLI flags

The server accepts the following flags (verified against the built-in `--help`):

| Flag | Type / Default | Semantics |
|---|---|---|
| `command` | `start` \| `stop` \| `status` \| `restart` | Detached lifecycle commands. Omitted → foreground mode until `Ctrl+C`. |
| `--mode local\|network` | `local` (behaviour) | Start mode (issue #896). `local` = loopback, no token; `network` = `0.0.0.0`, **operator-supplied** token (never generated/printed/persisted, audit #1593), reachable URLs + firewall guidance. |
| `--port PORT` | int, default `7420` | TCP port the Admin UI binds to. |
| `--host HOST` | default `127.0.0.1` | Bind address. **Non-loopback addresses (e.g. `0.0.0.0`) require `--admin-token` or the `ADMIN_UI_TOKEN` env var.** |
| `--admin-token TOKEN` | default none | Authentication token for remote access. Required when `--host` is non-loopback or `--mode network` is used. Equivalent to the `ADMIN_UI_TOKEN` env var or `admin-ui.token` in `project.yaml`. Never printed, never logged, never put into a URL. **Caveat:** the value sits in `argv` (`ps`, `/proc/<pid>/cmdline`) and shell history — prefer `admin-ui.token-file` (0600) or `read -rs` (see [Section 5](#5-setting-the-admin-token)). |
| `--allowed-hosts [HOST …]` | default none | Origin hosts for the CORS / DNS-rebinding protection. **Replaces** the default loopback set `127.0.0.1 localhost ::1` (it does not extend it); include loopback names if loopback access must keep working. |
| `--root DIR` | default `.` | Project root directory (where `.meta-config/project.yaml` lives). |
| `--watch` | flag | Enable the filesystem watcher: polls config files every 2 s and emits events to `.meta-viz/events.jsonl` (feeds the live-events stream). |
| `--no-viz` | flag | Skip starting the Viz dashboard and MCP server subprocesses. Useful for lightweight / CI environments that only need the Admin UI. |

> **Reading flags vs. writing config:** the bind address and port are controlled
> by `--host` / `--port` on the command line. From `.meta-config/project.yaml`
> the server currently applies only `admin-ui.token`, `admin-ui.token-file` and
> `admin-ui.allowed-hosts` (see [Token persistence](#6-token-persistence)); the
> schema also documents `admin-ui.bind-host` and `admin-ui.port`, but the server
> does not apply those two at runtime.

---

## 3. Port matrix

`start` launches up to three services. Only the Admin UI itself can be exposed
to the network; the two sub-servers are hard-bound to loopback.

| Port | Service | Default | Configured by | Bind |
|---|---|---|---|---|
| `7420` | **Admin UI** (`admin-server.py`) | yes | `--port` / `admin-ui.port` | `--host` (default `127.0.0.1`) |
| `8765` | **Viz dashboard** (`viz-report.py --serve`) | yes | `viz.server.port` in `project.yaml` | `127.0.0.1` only |
| `9090` | **MCP SSE server** (`viz-logger.py --http`) | yes | `viz.mcp.port` in `project.yaml` | `127.0.0.1` only |

Remote users reach only the Admin UI (`http://<host>:7420/`). The Viz dashboard
and MCP SSE endpoint stay local; if you need them on another machine, tunnel
them (see [Troubleshooting](#9-troubleshooting)).

The MCP SSE endpoint rejects foreign `Origin`/`Host` with `403` — on
`GET /sse`, `POST /message` and `OPTIONS`. `Access-Control-Allow-Origin` is
echoed only for loopback origins (`127.0.0.1`, `localhost` on the server port);
the literal `*` is never sent. Requests without an `Origin` header (curl, MCP
clients) stay usable as long as the `Host` header names the loopback bind
(DNS-rebinding defence, #1272). The decision lives once in
`scripts/lib/http_origin.py` and is shared with the admin server (#588).

> **Entscheidung 31 (N12):** both sub-servers are to become network-configurable,
> each with its own option and a safe default. Today `viz-report.py:912` and
> `viz-logger.py:654` hard-bind `127.0.0.1`; that gap is a documented, open
> implementation item — no new option is introduced by the start-mode change.

---

## 4. Bind behavior

**Loopback = no token required (by default).** The default bind hosts
`127.0.0.1`, `localhost` and `::1` are the trusted loopback set. With the
default configuration (no token set anywhere) the authentication check is a
no-op, so the historic local workflow stays unchanged: start the server, open
`http://127.0.0.1:7420/`, done. If you *do* configure a token, it is enforced
on loopback as well — loopback just removes the requirement, it does not
disable the check.

**Non-loopback = token mandatory (fail-closed).** Binding anywhere else
(`--host 0.0.0.0`, a LAN IP, …) without a token aborts startup with an error:

```
ValueError: refusing to bind on non-loopback host '0.0.0.0' without token authentication.
Configure admin-ui.token in .meta-config/project.yaml, set ADMIN_UI_TOKEN
environment variable, or pass --admin-token.
```

You cannot accidentally expose the server without a token — it refuses to start.

Minimal remote launch — supply the token from a `0600` file (see
[Section 5](#5-setting-the-admin-token)) instead of an inline flag:

```bash
python3 scripts/admin-server.py --host 0.0.0.0     # admin-ui.token-file configured
```

or, for a one-off session, without touching shell history:

```bash
read -rs ADMIN_UI_TOKEN && export ADMIN_UI_TOKEN
python3 scripts/admin-server.py --host 0.0.0.0
```

### Quick start: `--mode network` (guided remote start)

The explicit start mode removes the manual flag combination. Provide the token
from a `0600` file (`admin-ui.token-file`) or via `read -rs ADMIN_UI_TOKEN`
([Section 5](#5-setting-the-admin-token)) — an inline `--admin-token` /
`ADMIN_UI_TOKEN=…` lands in `ps` or shell history:

```bash
python3 scripts/admin-server.py start --mode network --allowed-hosts <your-hostname>
```

`network` binds `0.0.0.0` and prints the reachable URLs (`http://<ip>:7420/`),
a **firewall** rule ("Allow inbound TCP 7420 only from trusted networks") and
a security warning. It **requires an explicit token** via `--admin-token`,
`ADMIN_UI_TOKEN`, `admin-ui.token` or `admin-ui.token-file`; without one the
start fails closed. The server never generates, prints or persists the token
(audit #1593): no `Token:` line, no `?token=` URLs, no token file written by
the start helper. Server-side the token lives only in the server process; it is
transported to the child via `ADMIN_UI_TOKEN` only — never in argv (`ps`) and
never in `.meta-viz/admin-server.log`. `local` (the default) binds loopback,
needs no token and behaves exactly as before.

Security: the token is a shared secret — treat it like a password, terminate
TLS in front of the server, restrict exposure with `--allowed-hosts` and a
host firewall/security group. If you do not need network access, stay in
`local` mode and tunnel instead: `ssh -L 7420:127.0.0.1:7420 user@host`.

---

## 5. Setting the admin token

The token is resolved with the following precedence (**CLI > env > config > file**):

1. `--admin-token <token>` (CLI flag)
2. `ADMIN_UI_TOKEN` (environment variable)
3. `admin-ui.token` (in `.meta-config/project.yaml`)
4. `admin-ui.token-file` (path to a file whose trimmed content is the token)

### Recommended: token file (`0600`) or a silent `read -rs` prompt

Both recommended paths keep the secret out of shell history **and** out of
process listings.

**Preferred — `admin-ui.token-file` (mode `0600`):**

```bash
mkdir -p .secrets && chmod 700 .secrets
python3 -c "import secrets; print(secrets.token_urlsafe(32))" > .secrets/admin-token
chmod 600 .secrets/admin-token
```

```yaml
# .meta-config/project.yaml
admin-ui:
  token-file: ".secrets/admin-token"
```

```bash
python3 scripts/admin-server.py --host 0.0.0.0   # token read from the 0600 file
```

Keep `.secrets/` out of version control (`.gitignore`). Only the trimmed file
content is used — no shell expansion, no argv, no environment entry.

**Alternative — read the token silently into the environment:**

```bash
read -rs ADMIN_UI_TOKEN && export ADMIN_UI_TOKEN   # no echo, no history entry
python3 scripts/admin-server.py --host 0.0.0.0
```

`read -rs` writes nothing to shell history and echoes nothing; `export` keeps
the value out of `argv`.

### Inline forms carry a caveat

Use these only for throwaway local testing, then rotate the token:

- `ADMIN_UI_TOKEN='<token>' python3 …` — the assignment is recorded in shell
  history (`~/.bash_history`, `~/.zsh_history`) and inherited by child
  processes; same-user processes can read it from `/proc/<pid>/environ`. It is
  *not* in `argv`, so `ps` does not show it.
- `python3 scripts/admin-server.py --admin-token '<token>'` — the token sits in
  `argv`: visible in `ps` and `/proc/<pid>/cmdline` to every local user and
  recorded in shell history.

---

## 6. Token persistence

The recommended persistent form is a `0600` token file referenced from
`.meta-config/project.yaml` — the secret never sits in the config file itself:

```yaml
admin-ui:
  enabled: true
  port: 7420
  token-file: ".secrets/admin-token"   # exact key path: admin-ui.token-file
  # inline alternative (avoid: plaintext secret in the config file)
  # token: "<your-token>"              # exact key path: admin-ui.token
  # replaces the default loopback set -- include loopback names if needed
  allowed-hosts: ["myhost.example.com"]
```

- The exact key paths are **`admin-ui.token-file`** (preferred) and
  **`admin-ui.token`** (inline, kebab-case, top-level `admin-ui` block) —
  verified against `config/project-config.schema.json` and
  `scripts/admin-server.py`. The trimmed content of the token file is the
  token; the file should be mode `0600` in a directory outside version
  control.
- **Never commit the token to version control.** The schema explicitly warns
  about this; use `token-file` or the `ADMIN_UI_TOKEN` env var for secret
  management (Docker secrets, password managers, …).
- `admin-ui.allowed-hosts` is an array of hostnames/IPs; it replaces the default
  loopback set `["127.0.0.1", "localhost", "::1"]`. The effective list is
  CLI > config > default — a configured list does not extend the defaults, so
  include loopback names if you still need loopback access.
- **File permissions.** `.meta-config/project.yaml` (and the other
  `.meta-config/*.yaml` runtime configs) may hold this token in plaintext. The
  server writes it with `0o600` (owner read/write only) whenever it saves the
  file via the Admin UI, and warns on stderr at startup if the file is
  group/other-readable (e.g. left over from a manual edit under a `022`
  umask). If you edit the file by hand outside the Admin UI, set the
  permissions yourself: `chmod 600 .meta-config/project.yaml`.

---

## 7. Accessing from a browser

**Server-side token delivery (audit #1593).** The start command prints **no
token and no token-bearing URL** — not into stdout, not into
`.meta-viz/admin-server.log`, not into a deep link. The token is not persisted
by the server: it lives in process memory only. Supply it at start
(`--admin-token`, `ADMIN_UI_TOKEN`, `admin-ui.token` or `admin-ui.token-file`)
and keep it in your secret store. The old `?token=` deep link is deprecated:
it is no longer emitted by the server and is not a supported delivery channel.

**Login overlay (supported path).** Open `http://<host>:7420/` without a
token. The UI shell loads (it is public), the first `/api/*` request returns
`401`, and a *"Admin token required"* overlay appears. Enter the token; the UI
keeps it for this browser session only and sends it as
`Authorization: Bearer` on every subsequent request.

> **Known residual (follow-up to audit #1593).** `docs/ui/admin-ui.html` is not
> migrated yet: it keeps the token in `sessionStorage` (tab-scoped, survives a
> reload, dies with the tab) and still ingests a `?token=` deep link if one is
> supplied, scrubbing it from the URL afterwards. "Memory-only" is true for the
> **server** and for `docs/ui/fleet-ui.html`, not yet for the Admin UI. Until
> the migration lands, treat the token as readable by anything running in that
> tab's origin — including an XSS sink.

How the token travels afterwards:

1. Regular requests (`/api/*`) send `Authorization: Bearer <token>` — injected
   by the UI's central fetch wrapper. **As of issue #577, this is the only
   accepted transport for every `/api/*` endpoint except `/api/events`** — the
   server no longer honors a `?token=` query parameter there (constant-time
   comparison, no plain `==`, applies either way). See
   [Migrating from `?token=`](#migrating-from-token-breaking-change) below if
   you have scripts or reverse-proxy setups relying on the old query-param
   behavior.
2. `GET /` and `GET /favicon.png` are public and load before authentication.
   Every other `/api/*` endpoint is token-gated (Bearer header only); mutations
   (`PUT`/`POST`/`DELETE`) additionally enforce the origin/Host check (CORS +
   DNS-rebinding defence).
3. The live-events stream (`/api/events`, SSE) is the **sole, deliberate
   exception**: browsers' `EventSource` cannot set `Authorization` headers, so
   the UI appends the token as `?token=` to the SSE URL, and the server accepts
   it only on this one read-only route. See
   [Security](#10-security-considerations) for why this matters.

**Full remote operation needs `--allowed-hosts`.** Mutating requests are
rejected with `403` when the browser's `Origin`/`Host` header does not match an
allowed host (default: loopback only). If you reach the UI as
`http://myhost.example.com:7420`, add that name at server start. The list
replaces the loopback default, so include loopback names if you still need
loopback access:

```bash
python3 scripts/admin-server.py --host 0.0.0.0 \
  --allowed-hosts myhost.example.com        # token from admin-ui.token-file (§5)
```

Viewing works with the token alone; saving configs, running syncs and similar
mutations require the host to be allowed.

---

## 8. Accessing from the command line

With a token configured, API calls need the `Authorization` header — as of
issue #577 this is the **only** accepted transport for `/api/*` (except the
SSE endpoint, see [Section 7](#7-accessing-from-a-browser)):

```bash
curl -H "Authorization: Bearer <your-token>" http://<host>:7420/api/mode
```

The old query-parameter form no longer authenticates and now returns `401`:

```bash
curl "http://<host>:7420/api/mode?token=<your-token>"   # 401 — no longer accepted
```

Without a token (or with a wrong one) you get a `401`:

```json
{"error": "unauthorized", "detail": "invalid or missing admin token"}
```

`GET /` returns the UI shell and is the only path that works without a token —
handy as a connectivity check:

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://<host>:7420/
```

---

## 9. Troubleshooting

### `ERR_CONNECTION_REFUSED` — remote client cannot reach the server

The server binds loopback only (the default). A remote browser gets a
connection-refused error even though the server is running on the host.

- Verify the bind: `python3 scripts/admin-server.py status` prints the URL the
  server actually bound to.
- Fix (guided): use `--mode network` — it binds to all interfaces and prints
  the reachable URL. Supply the token from a `0600` file or a silent prompt
  ([Section 5](#5-setting-the-admin-token)), otherwise the start fails closed:
  `read -rs ADMIN_UI_TOKEN && export ADMIN_UI_TOKEN; python3 scripts/admin-server.py start --mode network --allowed-hosts <host>`.
- Fix (manual, requires token): bind to all interfaces —
  `python3 scripts/admin-server.py --host 0.0.0.0` (token via
  `admin-ui.token-file`); an inline `--admin-token` also works but lands in
  `ps` and shell history.
- Or keep loopback and tunnel: `ssh -L 7420:127.0.0.1:7420 user@host`, then
  open `http://127.0.0.1:7420/` locally (no token needed on the loopback side).
- Remember: the Viz dashboard (`8765`) and MCP SSE server (`9090`) are always
  loopback-bound — tunnel them too if you need them remotely.

### `401 invalid or missing admin token` — authentication failed

The JSON body is `{"error": "unauthorized", "detail": "invalid or missing
admin token"}` with a `WWW-Authenticate: Bearer` header. In the browser the
login overlay appears (or re-appears with *"Invalid token. Please try again."*).

- Check which token the server actually uses (precedence):
  `--admin-token` > `ADMIN_UI_TOKEN` > `admin-ui.token` > `admin-ui.token-file`.
  A leftover `ADMIN_UI_TOKEN` env var silently overrides your `project.yaml`
  value.
- The start command never prints the token (audit #1593). Retrieve it from
  your secret source: the `ADMIN_UI_TOKEN` env var, `admin-ui.token` in
  `project.yaml` or the `admin-ui.token-file` you configured.
- A rejected token is not retained by the UI; type it again in the overlay
  (or reload the page to start from a clean state).

### Port collision — crash loop on startup

The Admin UI port is already in use by another process:

- Foreground mode: Python exits with a traceback containing
  `OSError: [Errno 98] Address already in use`.
- Detached mode: the child process dies immediately; `start` reports
  `! Admin UI failed to start -- see .meta-viz/admin-server.log`, and the log
  contains the same `Address already in use` error. `status` shows `STOPPED`
  even though the port is occupied — by a foreign process, a stale instance,
  or a previous server whose PID file was lost.

Fixes: stop the conflicting process, or run on another port:
`python3 scripts/admin-server.py --port 7421 …` (the UI is a single-page app —
the port only affects the URL you open).

### `403` on save — host not allowed

Mutating requests carry an origin/Host check. Add the hostname/IP you use to
reach the UI via `--allowed-hosts` (or `admin-ui.allowed-hosts`), see
[Section 7](#7-accessing-from-a-browser).

---

## 10. Security considerations

- **The token is a shared secret.** Anyone who has it can read and modify every
  configuration file the server exposes (in `super_admin` mode: the framework
  `config/*.yaml` files; in `project_admin` mode: `.meta-config/project.yaml`).
  Treat it like a password: rotate it, never commit it, prefer the
  `ADMIN_UI_TOKEN` env var or `token-file` over an inline `admin-ui.token`.
- **The SSE stream puts the token in the URL.** Because `EventSource` cannot
  send `Authorization` headers, the UI connects to `/api/events` with the token
  as a `?token=` query parameter (code comment in `docs/ui/admin-ui.html`:
  *"EventSource cannot carry Authorization headers, so the token travels as a
  query parameter"*). Query strings are routinely recorded by HTTP server and
  reverse-proxy access logs, and can leak through `Referer` headers on
  outbound links. The server never prints or emits token URLs (audit #1593),
  but the SSE request line a client constructs still hits every layer in front
  of the server.
- **Mitigations for remote deployments:**
  - Sanitize or redact `token` from access logs, or disable query-string
    logging on the proxy/web server in front of the Admin UI.
  - Keep log retention short and restrict access to the logs.
  - Terminate TLS in front of the server (reverse proxy): the Admin UI speaks
    plain HTTP and must not travel unencrypted over untrusted networks.
  - Restrict exposure with `--allowed-hosts` and, ideally, a firewall rule so
    the port is reachable only from the networks/users that need it.
  - Use the login overlay and never hand out token URLs; keep the SSE
    exception described above in mind when reviewing proxy logs.

### Migrating from `?token=` (breaking change)

**Issue #577 removed the `?token=` query-parameter fallback for every
`/api/*` endpoint except `/api/events`.** This is a deliberate, accepted
breaking change: query strings are routinely recorded by proxy/reverse-proxy
access logs, browser history and `Referer` headers — none of which are under
this server's control — while `Authorization` headers are not.

If you relied on the old behavior, update:

- **`curl`/shell scripts:** replace `?token=<token>` with
  `-H "Authorization: Bearer <token>"` (see [Section 8](#8-accessing-from-the-command-line)).
- **Reverse-proxy setups:** if a proxy in front of the Admin UI previously
  injected or forwarded `?token=`, switch it to inject the `Authorization`
  header instead.
- **Custom integrations / bookmarks:** any tooling that called `/api/*`
  endpoints with `?token=` directly (not via the shipped UI) must switch to
  the `Authorization: Bearer` header — it will otherwise start receiving `401`
  responses after upgrading.
- **The browser UI itself needs no changes** — the login overlay (see
  [Section 7](#7-accessing-from-a-browser)) sends the token as
  `Authorization: Bearer` for all subsequent `/api/*` calls. Only the SSE
  stream (`/api/events`) keeps using `?token=`, unchanged. The deep link is
  deprecated: the server no longer prints token URLs (audit #1593).

---

## Monitoring multiple repos centrally → Fleet server

To watch several agent-meta installations from one place, use the
[Fleet server](fleet-server.md) instead of exposing each Admin UI on its own.

Fleet authenticates with its **own tokens** — a per-instance token plus a fleet
admin token. It neither forwards nor reuses `admin-ui.token`: the Admin UI token
stays local to its instance and is never sent to the fleet server or to the
other instances.

---

## Related

- [Admin UI & Function Reference](../api/admin-ui-reference.md) — UI panels and configuration options.
- [CLI Reference](../api/cli-reference.md) — `sync.py` flags including `--admin` / `--admin-only`.
- [Fleet Server](fleet-server.md) — monitor multiple repos centrally; uses its own instance and admin tokens, not `admin-ui.token`.