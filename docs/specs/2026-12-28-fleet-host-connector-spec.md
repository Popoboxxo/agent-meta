# Fleet Host-Connector & Multi-Host Hub — Specification (draft v1.0)

Status: **DRAFT for review** (2026-12-28). Decisions: `fleet-host-connector-brainstorm-v0.3.md`. Implementation plan: `fleet-host-connector-umsetzungsplan-v1.0.md`.
Public-safe: no internal hosts/domains/IPs. Placeholders: `<HUB-HOST>`, `<QS-HOST>` (Linux host), `<WIN-HOST>` (Windows host).

## 1. Summary

Introduce an optional **Host-Connector** (small hardened container per host, outbound to a central **Fleet Hub**) that manages the explicitly listed repos on that host across multiple hosts. The Hub becomes the central place for inventory/status/health, on-demand logs, repo-scoped configuration changes and local sync triggers. Execution and version pinning stay **local and pinned** in each repo; the connector is an orchestrator/telemetry/dispatch layer, not a central `sync.py` replacement. The existing per-repo sidecar/single-repo mode remains fully supported.

## 2. Motivation & Goals

- One always-on connector per host instead of one fleet sidecar process per repo; explicit repo inventory across hosts.
- Central visibility (hosts, repos, agents, health, last sync) and on-demand log/config access from the Hub UI/API.
- Repo-scoped, gated management: push config changes into the target repo (secured) and trigger local `sync.py validate|run`.
- Multi-host from the start: Linux container (native) and Windows/Mac via Docker Desktop; one codebase/protocol.
- Unique, server-assigned identities per host and per repo; robust across hosts with equal repo names.
- Preserve all existing Fleet security guarantees.

**Non-goals:** replacing the repo's pinned `sync.py` with a central framework version; arbitrary remote shell/exec; hard multi-tenant isolation by default; mandatory central log storage; QA/system data sources in the agent visualization.

## 3. Terminology

- **Hub:** central Fleet Server + Management UI/API.
- **Host-Connector:** outbound container on a host, owns an explicit repo list, multiplexes repo telemetry/commands.
- **host_id (`hst_…`):** server-assigned host identity.
- **repo_id / logical instance (`rep_…` / `inst_…`):** server-assigned repo identity (never path/name).
- **owner / org:** required metadata on every repo; filter/scope dimension for audit/logs/commands/tokens/revoke.
- **Pinned execution:** running the target repo's own `.agent-meta/scripts/sync.py` (submodule pin).

## 4. Architecture

- **Hub-and-Spoke, multi-host.** Hub is the only reachable server (TLS/reverse proxy). Host-Connectors connect **outbound** to the Hub (no inbound ports on hosts; NAT/firewall friendly). One connector per host with an explicit repo list (no root/archive/worktree/tmp scans).
- **Connector roles:** enroll/heartbeat/poll/ack; collect telemetry (PIN/VERSION, validate/sync rc, drift, health, `last_sync`); local log ring buffer; execute fixed repo-scoped verbs; return results/logs.
- **Execution stays local/pinned:** the connector invokes the target repo's `.agent-meta/scripts/sync.py` (cwd = repo) under existing guards (`repo-containment`, provider isolation, tmp-sink rules) with a per-repo lock. If `.agent-meta` is missing, report `agent-meta-missing`; no implicit central fallback.
- **Compatibility:** single-repo/per-repo sidecar mode remains opt-in and unchanged.

## 5. Identities

- Server assigns `host_id` at connector enrollment and `repo_id`/logical instance per registered repo.
- Repo metadata (display only, not identity): host, git `origin` (expected/original), repo root, agent-meta PIN/VERSION, `project.name`, `owner`, `org`.
- `name_mismatch` (token name vs `project.name`) is a flag, never an identity.
- Commands, nonce, audit, logs, tokens and revoke are bound to `host_id` + `repo_id`.
- `expected-origin` guard: a repo whose git origin does not match the configured expectation is reported/blocked for writes.

## 6. Authentication & Authorization

- **Humans (UI/API):** OIDC (provider-neutral, existing fail-closed issuer/audience/JWKS contract).
- **Connectors:** host credential via 0600 token file and/or mTLS; separate from human auth. No tokens in env/URLs; existing "env tokens ignored" rule applies.
- **No global token without repo scope.** Repo-scoped claims/credentials; per-repo and per-host revoke/rotation (granular).
- **owner/org** filter for audit, logs, commands, tokens, revoke. (Isolation model §11.)
- Audit events: `host, repo, actor, command, nonce, ts`; secret material never logged (hash-only as today).

## 7. Connector Configuration (sketch, host-local, 0600)

```yaml
hub:
  url: https://<HUB-HOST>
  tls: { ca-file: /etc/connector/ca.pem }     # or system trust
host:
  id: hst_...                                  # assigned at enroll
  token-file: /run/secrets/host.token          # 0600; or mTLS material
repos:                                         # explicit list; never a root scan
  - path: /srv/repos/agent-meta
    expected-origin: https://github.com/<org>/agent-meta
    owner: daniel
    write: false                               # opt-in for put-config / sync run
  - path: /srv/repos/customer-x
    expected-origin: https://example.invalid/customer-x
    owner: customer-x
    write: false
```

- `write: false` (default): telemetry, `get-config`, `get-logs`, `trigger-sync validate` only. `write: true`: additionally `put-config` and `trigger-sync run`.
- Explicit repo list only; no automatic recursion over a parent/root mount.

## 8. Protocol & Commands

- Reuse existing Fleet instance surface semantics (`enroll`, `heartbeat`, `poll`, `ack`, `deregister`; admin `/api/instances`, `/api/commands`). Phase 0 may multiplex existing logical instances; Phase 3 adds a native `kind: host-connector` scope with a host credential and repo-scoped claims.
- **Fixed verbs only** (no arbitrary shell): `get-config`, `get-logs` (read-only, no write token), `put-config`, `trigger-sync` (`validate` | `run`), `refresh-models`, `fleet enroll/revoke/rotate`.
- **Write-gate chain unchanged:** `X-Fleet-Write-Token` → `allow_remote_write` (last heartbeat) → liveness (`409 instance_offline`) → single-use `confirm_nonce` bound to host + repo + command type + canonicalized args (60 s) → server/instance arg validation → audit → revoke/rotation.
- Command status/timeout semantics retained (`504 command_timeout`; query by command id).

## 9. Configuration Write Semantics

- Target repo's config (e.g. `.meta-config/project.yaml`) is updated **locally** by the connector: backup (`.bak`), merge (no blind overwrite), schema validation, per-repo lock, then optional separate `trigger-sync validate|run`.
- This path performs a **config file write**, not an autonomous git commit/push to the default branch; committing/PR remains subject to the repo workflow.
- Writes require `write: true`, the full gate chain above and audit.

## 10. Logs

- **On-demand pull:** Hub UI/API calls `get-logs`/`get-config` (read-only) from the connector; connector keeps a local ring buffer (configurable size).
- No mandatory central log storage in phases 1–2; central retention/search is optional later.

## 11. Isolation Model

- All repos share the credential/write-gate model; `owner`/`org` is required metadata and the filter/scope dimension.
- Foreign/customer repos are treated like own repos with a different `owner`/`org` flag (decision K1). `owner` is not a hard security boundary.
- A **strong boundary** (dedicated connector or dedicated Hub/org area) remains an optional future option for customers requiring isolation.

## 12. UI & Visualization

- **Hub console:** hosts, repos, status/health, `last_sync`, log tail (on-demand), config/sync actions with gate feedback, audit view.
- **Phase 4 "agent office" (read-only):** pixel-style live view of agents from **Fleet/agent-meta telemetry only** (hosts, repos, agents, health, phase/command, last sync). No QA/Langfuse/Influx/system sources. Read-only client; click actions later via the same gated command chain.

## 13. Security Requirements

- Connector container: non-root, `read_only`, tmpfs, `no-new-privileges`, `cap_drop ALL`, no `docker.sock`, only explicit repo bind mounts, dedicated state/log volume, UID/GID mapping.
- Hub: TLS required on non-loopback, OIDC fail-closed, 0600 token files, state dir 0700, no env/URL tokens, audit hash-only, offline revoke/rotate.
- No arbitrary exec; fixed verbs + argument schemas; nonce/args binding; per-repo locking to prevent concurrent syncs.

## 14. Compatibility & Migration

- Single-repo mode unchanged; host-connector is optional.
- Rollout: pilot Linux `<QS-HOST>` (read-only telemetry → one repo `write:true` → `run`), then Windows `<WIN-HOST>` via Docker Desktop (verify bind mounts, UID/GID, git locks).
- Windows/macOS: same connector codebase/image, Docker Desktop/WSL2.

## 15. Acceptance Criteria (summary)

- Connector enrolls outbound, registers only explicit repos, appears in Hub inventory with `host_id`/`repo_id`/`owner`.
- Logs/config on-demand work without write token; local ring buffer.
- `put-config` writes with backup/merge/schema/lock only with `write:true` + full gate chain; replay with used nonce fails; wrong repo/args rejected.
- `trigger-sync validate|run` executes the repo's pinned `sync.py`; concurrent sync blocked by lock; result/log returned.
- Revoke/rotate works per repo and per host; `owner`/`org` filters apply; audit complete.
- Two hosts with equal repo names do not collide.
- Existing single-repo/fleet tests stay green; container hardening preserved.

## 16. Open Details (to finalize in review)

- Enrollment/mTLS policy details (cert issuance/rotation, optional device attestation).
- Connector rollout/update mechanism.
- Optional central log retention policy (only if/when enabled).
- Windows pilot checklist specifics.
