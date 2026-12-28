# ADR-0023 (draft): Fleet Host-Connector — multi-host hub-and-spoke instead of per-repo sidecars

Status: **Proposed (draft)** · Date: 2026-12-28 · Public-safe (no internal hosts/domains/IPs).
Related: `fleet-host-connector-spec-v1.0-draft.md`, `fleet-host-connector-umsetzungsplan-v1.0.md`, `fleet-host-connector-brainstorm-v0.3.md`.

## Context

Today each agent-meta repo runs its own always-on sidecar (Admin Server embedding the Fleet Client) with its own instance credential (`inst_…`), heartbeat/poll/ack, and write-gate chain; `scripts/sync.py` is a pinned one-shot CLI executed per repo/version. Managing many repos across multiple hosts means many sidecars/tokens, and there is no central place for cross-host inventory, on-demand logs, repo-scoped config pushes or triggered local syncs.

A proposal: a small per-host **Host-Connector** container (with mounts to the host's repos) that connects to a central **Fleet Hub** and multiplexes its repos, while keeping per-repo mode allowed.

## Decision

Adopt an optional **Hub-and-Spoke** architecture:

1. **Central Fleet Hub** (Fleet Server + UI/API, TLS, OIDC for humans, token/mTLS for connectors).
2. **One outbound Host-Connector container per host** (Linux native; Windows/Mac via Docker Desktop; one codebase), with an explicit repo list, multiplexing repo telemetry/logs/commands.
3. **Orchestrator, not central runner:** execution stays local and **pinned** — the connector invokes the target repo's own `.agent-meta/scripts/sync.py` under existing guards and a per-repo lock. No central framework version is applied across repos.
4. **Unique server-assigned identities:** `host_id` (`hst_…`) and `repo_id`/logical `inst_…` bound to host+repo; commands/nonce/audit/logs/tokens/revoke are scoped accordingly; `name_mismatch` is a flag.
5. **Repo-scoped management:** fixed verbs only (`get-config`, `get-logs`, `put-config`, `trigger-sync validate|run`, `refresh-models`, enroll/revoke/rotate); existing write-gate chain unchanged (write token, `allow_remote_write`, liveness, single-use nonce bound to host+repo+type+args, audit, granular revoke/rotation).
6. **Config changes:** direct secured write/merge into the target repo with backup, schema validation and repo lock (not an autonomous git push to the default branch).
7. **Logs:** on-demand pull + local ring buffer; no mandatory central log retention.
8. **Isolation:** foreign/customer repos are handled like own repos plus `owner`/`org` metadata/filter; no hard multi-tenant boundary by default; a strong boundary (dedicated connector/hub area) stays an optional future option.
9. **Visualization:** later read-only "agent office" pixel UI using Fleet/agent-meta telemetry only.

## Consequences

**Positive**
- One always-on connector per host instead of one sidecar per repo; central inventory/status/logs/config/sync for multi-host setups.
- Preserves reproducible per-repo pinning and all existing Fleet security guarantees.
- Outbound connectors avoid inbound ports/tunnels on hosts; works for NAT/Windows.

**Negative / risks**
- A host-level connector has a larger blast radius than a single-repo sidecar → mitigated by explicit repo mounts, hardened container, repo-scoped tokens/nonce/audit/revoke, write opt-in.
- `owner`/`org` is metadata/filter, not a hard security boundary (documented; strong boundary optional).
- Direct config write is more powerful than a PR gate → mitigated by backup/merge/schema/lock + write-gate chain; no auto git push to default.
- Windows Docker Desktop bind mounts/UID/git locks need pilot validation.
- Protocol/Server extension (host-connector scope) adds complexity (phased: mux existing instances first, native scope later).

## Alternatives considered

- **Status quo (per-repo sidecar only):** simple, isolated, but no central multi-host inventory/logs/config/sync; many tokens/processes. Chosen as still-supported opt-in, not the only mode.
- **One server-level container with mounts (not multi-host):** rejected — requirement is multiple hosts including Windows.
- **Central `sync.py` runner using one framework version for all repos:** rejected — breaks per-repo pinning/reproducibility and existing version guarantees.
- **Expose each host via inbound tunnel/reverse proxy:** rejected — more attack surface/ops complexity; outbound connector is simpler and safer.
- **Native Windows/Mac agent instead of Docker Desktop:** decision was containers everywhere for one operational model (K2); native form may be revisited only if Docker Desktop proves unsuitable.
- **Read-only default for customer repos / mandatory PR path:** considered; overridden by owner decision (K1: same handling + `owner` flag; Git path: direct secured write/merge with backup).

## Implementation notes

See `fleet-host-connector-umsetzungsplan-v1.0.md` (WP0–WP6, tests, rollout) and spec draft. Phasing: WP0 connector mux (Linux pilot) → WP1 hub/identities/auth → WP2 log/config pull + UI → WP3 config write/sync trigger → WP4 native host-connector scope/mTLS/batch → WP5 Windows pilot → WP6 pixel office. Open details: enrollment/mTLS policy, connector rollout, optional central log retention.
