# ADR 0022: Self-Host Root Full-Sync Allow for Claude Code (Option B)

- **Status:** Accepted / APPROVED — maintainer risk acceptance recorded 2026-12-25
- **Datum:** 2026-12-25
- **Issue:** #1735 (open)
- **PR:** #1736 (branch `fix/sync-allow-auto-mode`)
- **Vorgänger:** #1695 (narrow managed-block regen allow), PR #1736 / commit `deb9a6d1` (consumer `.agent-meta/` full-sync allow)
- **Approver:** dduchrow (Daniel Duchrow / Popoboxxo), maintainer of the agent-meta origin checkout `/home/hermes/repos/agent-meta`
- **Entscheidung:** Q1 = **B — "Governte Root-Freigabe"** (governed root self-host full-sync allow); Q2 = **Claude Code (Auto Mode)** only
- **Kanal:** OpenCode main chat, structured question tool; final question *"Finale Entscheidung Self-Host Sync im Ursprungsrepo"*. Relayed to this worker via the main-chat orchestrator hand-off with `main_chat` / user-proxy authority. The approval and the already-accepted TOCTOU/self-modification risk are recorded here as given; they were not re-litigated by the implementation worker.
- **Nachtrag 2026-12-25 (scope):** self-host only. Asked how the allow should look, the maintainer chose *"Nur Self-Host"* in the Claude Code main chat (AskUserQuestion). The main chat relayed the answer to the implementation worker; it also answers #1735's request for direct maintainer confirmation.

> Nummern-Hinweis: `0015` ist für das Complexity-Tier-Routing-ADR reserviert
> (`docs/specs/2026-12-15-complexity-tier-routing-spec.md`, ADR 0016
> Nummern-Historie "0013–0015 vergeben bzw. reserviert"). Diese ADR ist die
> nächste freie Nummer `0022`.

## Context

Issue #1735 / PR #1736 (`fix: allow exact consumer sync.py runs and fix
update-meta path`, `Refs #1735`) enable `/update-meta` under Claude Code Auto
Mode. The committed PR head (`deb9a6d1`) added exact, wildcard-free
`Bash(...)` allow entries for the **consumer** full sync through the submodule
path `.agent-meta/scripts/sync.py` (`python`/`python3` × no args,
`--config .meta-config/project.yaml`, `--only-variables`), kept the narrow
`--regenerate-managed-blocks` path from #1695, and deliberately kept the
**origin/self-host root** `scripts/sync.py` full sync excluded.

That prior exclusion was explicit in three places:

- `scripts/lib/isolation.py` comment (pre-change): *"Only the submodule path:
  in the self-hosted checkout scripts/sync.py is the code under development, so
  it is deliberately not auto-approved. Never add destructive flags
  (`--force`, `--restore`, ...)."*
- The pinning test
  `tests/test_issue_1695_isolation_regeneration_allow.py`, whose parametrized
  `test_update_meta_render_matches_allow_strings` asserted
  `(f"Bash({command})" in _EXPECTED_ALLOW) is bool(rel_path)` — consumer render
  (`.agent-meta/`, truthy) allow-listed, self-host render (`""`, root) not.
- The PR #1736 body / open item and the CHANGELOG Fixed line, which recorded
  root self-host as *"deliberately not allowed"* pending direct maintainer
  confirmation. The documented manual path was `! python3 scripts/sync.py`.

The maintainer has now given that direct confirmation together with informed
risk acceptance (see below). This ADR records the governed boundary reversal:
the exact root full-sync forms are auto-allowed in the origin/self-host
checkout for Claude Code Auto Mode.

## Decision

**Option B — governed root release, self-host only.** In the self-host checkout,
`claude_sanctioned_allow_entries(self_host=True)` in `scripts/lib/isolation.py`
adds eight exact, literal, wildcard-free root entries: the six root full-sync
commands

- `Bash(python scripts/sync.py)`
- `Bash(python scripts/sync.py --config .meta-config/project.yaml)`
- `Bash(python scripts/sync.py --only-variables)`
- `Bash(python3 scripts/sync.py)`
- `Bash(python3 scripts/sync.py --config .meta-config/project.yaml)`
- `Bash(python3 scripts/sync.py --only-variables)`

plus the two root `--regenerate-managed-blocks` forms

- `Bash(python scripts/sync.py --regenerate-managed-blocks)`
- `Bash(python3 scripts/sync.py --regenerate-managed-blocks)`

That makes 16 entries in the self-host render: the 8 consumer `.agent-meta/`
entries and these 8 root entries. A consumer render has only the 8 consumer
`.agent-meta/` entries.

Self-host means that the framework root and the project root resolve to the same
directory, the same path comparison that makes `AGENT_META_REL_PATH` empty. There
the root `scripts/sync.py` is the framework sync itself. An unknown framework root
counts as consumer. There is no project-name or provider-name check, so forks and
clones of agent-meta count as self-host too.

Consumers never get a root entry, neither from the managed merge nor from the
settings template. This includes the root `--regenerate-managed-blocks` entries
from #1695, which were on `main` but in no release: a consumer's own
`scripts/sync.py` would run unreviewed with that flag as well. The self-host
checkout does get those root `--regenerate-managed-blocks` entries, as listed
above.

Scope and invariants that do **not** change:

- The consumer `.agent-meta/scripts/sync.py` entries, including
  `--regenerate-managed-blocks`, are kept as they were.
- No wildcards, no shell chaining/redirects/substitution, no
  `--force`/`--restore`/`--init` or other destructive/extra flags, no
  guard/deny/secret-scan disablement, and no `Edit`/`Read`/`Write` allow on
  `AGENTS.md`.
- **Claude Code only (Q2).** The `_CLAUDE_SANCTIONED` allowlist and
  `~/.claude/settings.json` are the target. The separate OpenCode topology,
  its strict/permission gate and `opencode.json` are explicitly **out of
  scope**; no OpenCode permission or `opencode.json` change is made.
- No push, merge, tag, remote PR edit, full `scripts/sync.py` run or
  `/update-meta` is performed by the implementation worker.

## Approval & risk acceptance

This is the faithful, relayed record of the direct maintainer approval and
informed risk acceptance. The approval/provenance is attached via the OpenCode
main-chat orchestrator hand-off (`main_chat` / user-proxy authority); the
implementation worker treated it as authoritative and did not re-decide the
already-accepted risk.

- **Date / session:** 2026-12-25 (OpenCode session spanning 2026-12-24/25).
- **Approver:** dduchrow (Daniel Duchrow / Popoboxxo), maintainer of the
  agent-meta origin repository.
- **Channel:** OpenCode main chat, structured question/answer tool. Final
  question: *"Finale Entscheidung Self-Host Sync im Ursprungsrepo"*.
- **Selections:** **Q1 = B** — *"Governte Root-Freigabe"* (direct recorded
  APPROVED + risk acceptance for the boundary reversal); **Q2 = Claude Code
  (Auto Mode)**.
- **Maintainer intent (verbatim quotes, German original preserved):**
  - *"Fixen! Ich will dass der sync auch hier im Ursprungsrepo funktioniert!"*
  - *"Auch Self-Host"*
  - Final choice Q1 = **B** with Q2 = **Claude Code (Auto Mode)**.

**Risk as presented and accepted (relayed approval package, English):** the
root `scripts/sync.py` full sync may agent-auto-run **despite** the
self-modification/TOCTOU risk — the live root `scripts/sync.py` and its
imported modules are editable code, and an agent or an injected prompt could
edit them, or set `provider-isolation: disabled`, causing an unreviewed full
sync to run without the classifier or a human prompt. The prior code comment,
test and PR open item had kept root excluded precisely because *"an agent
could modify the script and then run it unreviewed"* (see
`docs/providers/multi-provider.md`, pre-change self-host bullet). The Q1=B
choice was made with this risk explicitly stated in the structured question;
the orchestrator hand-off records that the direct confirmation and informed
risk acceptance arrived and that the already-accepted
TOCTOU/self-modification/`provider-isolation: disabled` auto-run risk is not a
new blocker to re-litigate. This ADR is the durable record of that acceptance.

The approval is harness-scoped: Q2 = Claude Code (Auto Mode). Live Claude Code
Auto Mode behaviour is **not** drivable or verified from this OpenCode run; it
is explicitly recorded as untested / E2E-open. The verified proof is the
unit/allow-entry test suite and the rendered settings/template equality.

## Alternatives considered

- **Keep the exclusion; manual run only.** The user runs the root sync
  themselves via the `! python3 scripts/sync.py` prefix (consumer:
  `! python3 .agent-meta/scripts/sync.py`). Zero new auto-run surface, but
  leaves the reported origin friction ("sync auch hier im Ursprungsrepo") in
  place; rejected by Q1=B.
- **User-global allow in `~/.claude/settings.json`.** Add an
  `autoMode.allow` rule with `"$defaults"` as the first entry (otherwise the
  default rules are dropped); project-level `autoMode` is ignored by the
  classifier. This remains a valid per-user bootstrap/override, but does not
  give the framework-managed, exact, idempotent allowlist that the managed
  merge and template provide; chosen as complement/bootstrap, not the primary
  mechanism.
- **Root entries for every project.** The first version of PR #1736 also shipped
  them to consumers and called them inert there because the path does not exist.
  That was wrong: a consumer can have its own `scripts/sync.py`, which would then
  run unreviewed. Rejected by the maintainer's "Nur Self-Host".
- **Config key or environment gate.** Rejected: the path comparison already
  identifies the self-host, and a key could be set in a consumer.
- **Keep the prior exclusion (status quo).** Safest, but explicitly overridden
  by the direct maintainer approval Q1=B after informed risk acceptance.

## Consequences

- **Easier:** `/update-meta` full sync runs under Claude Code Auto Mode in the
  agent-meta origin/self-host checkout for the exact sanctioned forms,
  removing the manual `! python3 scripts/sync.py` detour.
- **Accepted tighter self-mod/TOCTOU loop:** in the origin, the same live sync
  code that is allowed to auto-run is editable by the agent (or an injected
  prompt), and `provider-isolation: disabled` could remove the gate; an
  unreviewed full sync is therefore within the accepted residual risk. This is
  a Convention boundary, not a Security boundary (same class as the
  self-deactivation / Bash-indirection limits recorded in ADR 0006).
- **Consumers:** the next sync removes root entries that an earlier sync recorded
  as managed. Entries that a project copied from the earlier template count as user
  entries and stay until removed by hand.
- **Matching is done by Claude Code:** the literal list does not by itself rule out
  chaining, a preceding `cd`, wrappers or redirects; see
  `docs/providers/multi-provider.md`.
- **Strict mode:** `orchestrator-guard` still blocks the command in the main chat.
- **Claude-only / OpenCode gap:** the OpenCode delegated-worker/orchestrator
  permission topology is unchanged; this approval does not extend to
  OpenCode strict mode or `opencode.json`.
- **Bootstrap:** in the origin, `.claude/settings.json` is gitignored (local
  bootstrap); the managed allow entries are written by the isolation merge on
  the first successful sync. Until then the manual `!` run or the user-global
  `~/.claude/settings.json` `autoMode.allow` (with `"$defaults"`) remains the
  fallback. Project `autoMode` is ignored by the Claude classifier.

## Mitigations and verification

- Exact, complete, wildcard-free `Bash(...)` literals only; anchored regex
  pinning in `tests/test_issue_1695_isolation_regeneration_allow.py` rejects
  wildcards, `--force`/`--restore`/`--init`, shell chaining/redirect/
  substitution, `AGENTS.md` access and `Edit`/`Read`/`Write` allows; an
  explicit assertion pins the self-host root allows to the sanctioned forms.
- Main-chat/orchestrator deny gate and the pre-commit secret scan
  (`python3 scripts/sync.py --scan-staged`, no `--no-verify`) remain active.
- Tests pin that consumers and the settings template get no root entry, that the
  self-host does, and that a consumer sync removes earlier managed root entries.
- If a call is denied: stop and report; never work around the denial or disable
  the guard (recorded in `commands/1-generic/update-meta.md` and
  `docs/providers/multi-provider.md`).
- No push, merge, tag, remote PR-body edit, full sync run or `/update-meta`
  from this worker; PR #1736 body addendum is staged locally at
  `.tmp/pr-1736-addendum-self-host-APPROVED.md` only.
- **Untested / open:** live Claude Code Auto Mode end-to-end behaviour is not
  verified from this OpenCode run; unit/allow-entry, render-identity and
  fixture-digest tests are the automated proof. The uncommitted-baseline scope
  guard `test_t9_rebaseline_scope` is expected red while the rebaseline is
  uncommitted and returns green after the git worker stages and commits the
  owned files (known baseline-sensitive guard, not a product defect).
