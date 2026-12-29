# Hermes repo-scoped agent-meta activation — Umsetzungsplan / implementation plan

- **Date:** 2026-12-29
- **Status:** Draft for review (docs-only)
- **Companion spec:** [`docs/specs/2026-12-29-hermes-repo-scoped-activation-spec.md`](../specs/2026-12-29-hermes-repo-scoped-activation-spec.md)
- **Builds on:** PR [#1787](https://github.com/Popoboxxo/agent-meta/pull/1787) (merged hardening spec/plan), ADR 0016–0020, agent-meta `v2.0.0-beta.20`, Hermes `v1.1.2`, and stage 1–7 QS evidence.
- **Delivery decision (Daniel, 2026-12-29):** goal = **`1A` staged overall roadmap**; delivery = **docs/design first — no committed product code**. Examples, runbook commands, pseudocode and ADR/upstream drafts are explicitly welcome **inside the documentation**, clearly marked as design drafts. Real generator or Hermes-core code ships only in later, separately approved PRs.

> Language note: the agent-meta repository documentation is maintained in English. This plan is therefore written in English to match `docs/specs`, `docs/plans` and the merged #1787 documents.

---

## 1. Objectives and non-objectives

### 1.1 Objectives

1. Give Hermes the agent-meta mechanics globally (orchestrator-first delegation, active roles/skills, abstract tiers, rules, pipelines, gates) while scoping their **effect and context to a trusted repository/profile on explicit opt-in**.
2. Make **every** generated agent-meta setting/context surface operable and documented: `project.yaml` values, provider capabilities, roles/agents, rules, pipelines, routing, hooks, MCP declarations, spec/plan paths, AGENTS.md.
3. Preserve the measured trust model: install/enable/trust/config are separate, explicit, fail-closed steps; no silent code/MCP/hook activation; no secret leakage.
4. Provide a staged, evidence-backed path:
   - **Stage 0/1 — operate today:** L1 profile/user plugin (automated, gateway/headless/delegation) + L3 trusted project skills/context.
   - **Stage 2 — productize repo-local context:** agent-meta generator concept to render into `.hermes/skills` / `.agents/skills` (design + contract here; code later).
   - **Stage 3 — mode C:** live repo-aware routing via a Hermes-core ADR/upstream RFC (draft here; core PR later/optional).

### 1.2 Non-objectives for this PR

- No edits to agent-meta Python/sync/installer/runtime code, schemas, workflows, default config or tests.
- No Hermes-core patch, no upstream PR opened automatically (RFC/issue draft only).
- No production Hermes/gateway/cron/Messaging change; QS and PROD stay separated.
- No real provider key committed or required in examples; all hosts/accounts/addresses are placeholders.

---

## 2. Evidence baseline (stage 1–7)

All results are from an isolated, throwaway QS deployment (`<QS-HOST>`, official `nousresearch/hermes-agent:v1.1.2`, private `HERMES_HOME`, disposable agent-meta beta.20 checkout). Full comments: [#1787](https://github.com/Popoboxxo/agent-meta/pull/1787).

| Stage | Result | Evidence |
|---|---|---|
| S1 | 99-role skill export; installer fail-closed before Hermes provider opt-in | [S1](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8167743916) |
| S2 | Hermes opt-in accepted; managed tree generated (53 roles, manifest, references); installer `installed`, hash + marker; copy ≠ trust | [S2](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8169088280) |
| S2b | Enable → 53 skills + 1 delegation provider; backend/route contract, 53 enum, fail-closed, no secret route keys | [S2b](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8169412172) |
| S2c | Real headless child delegation over agent-meta (`E2E-PONG`, `platform=subagent`, 3.67 s) | [S2c](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8169689703) |
| S3 | Project discovery code + generated settings inventory; `source=project` scan/winner/precedence; management-CLI blindness | [S3](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8178034031) |
| S4 | Isolated project-plugin activation negative in headless/session runtime (`no enabled plugin provides it`) | [S4](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8178222881) |
| S5 | Exact gateway/session boundary (`project_plugins_warning`); project-skills trust = supported repo-local gate | [S5](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8181856927) |
| S6 | `hermes skills trust` works; scan roots `.hermes/skills` + `.agents/skills`; sync does not render there yet | [S6](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8181939667) |
| S7 | Symlink probe: trusted project skill loads headless without plugin code env (`SKILL-PONG explorer`) | [S7](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8185068024) |

**Interpretation:** three runtime layers — **L1** user/profile plugin (executable, automated), **L2** interactive project plugin (client/TUI only; gateway/headless/subagent skip it), **L3** trusted project skills/context (repo-local, session/gateway-visible, data-only). See spec §4–§6.

---

## 3. Target architecture (summary)

```text
Global Hermes mechanics (one install)
├── L1  <HERMES_HOME>/plugins/agent-meta   source=user   executable provider/skills/hooks-data
│        • enable + delegation.backend=agent-meta        automated / gateway / headless / child runs
│        • one dedicated HOME/profile per agent-meta repo/context (mode B); manifest baked at sync
│
├── L2  <REPO>/.hermes/plugins/agent-meta   source=project (interactive developer client only)
│        • HERMES_ENABLE_PROJECT_PLUGINS=1 + repo cwd + plugins.enabled
│        • NOT loaded by gateway/headless/session/subagent (project_plugins_warning)
│
└── L3  <REPO>/.hermes/skills | .agents/skills           repo-local skills/context (data)
         • hermes skills trust <REPO> → trusted_project_dirs + project_discovery
         • session/headless/gateway-visible; precedence over same-named profile skills
         • roles/persona/rules/pipelines/AGENTS context; NO delegation provider/hooks/MCP process

Mode C (future, Hermes-core RFC): trusted repo_root/workspace in RouteContext +
trusted project-code/session load path + project config/MCP/hook gates → live repo-aware router.
```

---

## 4. Work packages

> Each WP lists: goal, key tasks, deliverable, dependencies, QS/acceptance, risk. Checkboxes are for the implementing PRs; this plan PR only adds the documentation and draft artifacts.

### WP0 — Runbook consolidation and knowledge base (docs, now)

**Goal:** make the proven stage 0/1 operations repeatable without tribal knowledge.

**Tasks**

- [ ] Document L1 install/enable/backend/trust sequence with placeholders (spec §7.1).
- [ ] Document L3 trust + `.hermes/skills`/`.agents/skills` workflow, including the current symlink/copy workaround and the "trust ≠ file write" rule (spec §7.2, §8).
- [ ] Document L2 interactive-only project plugin path and the gateway/headless boundary (spec §7.3, §4.3).
- [ ] Consolidate keyless/demo model notes (Nous guest limits, Strata reachability, OpenCode free/demo key handling) without secrets.
- [ ] Add a short troubleshooting table: `no enabled plugin provides it`, `No project skills found`, `No plugin named ... nested key`, `not logged into Nous Portal`, backend fail-closed, stale manifest.

**Deliverable:** spec + this plan + runbook subsections (this PR).
**Dependencies:** none beyond #1787 + S1–S7.
**Acceptance:** a fresh operator can reproduce L1 E2E and L3 trust/headless skill load from the docs using an isolated HOME and placeholder host.
**Risk:** low; docs drift — mitigated by linking exact evidence comments and Hermes/image version.

---

### WP1 — L1 profile/HOME + user-plugin operating model (mode B, no core code)

**Goal:** reliable automated/gateway/headless/delegation operation today, with repo/context separation by profile.

**Tasks**

- [ ] Define the per-context `HERMES_HOME`/profile convention for agent-meta repos (naming, provisioning, config, volume, update/staleness). *Design only here; provisioning scripts later.*
- [ ] Runbook: opt-in capabilities → `sync.py --write` → `hermes_plugin_install.py --dry-run/--json` then real → `plugins enable agent-meta` → `config set delegation.backend agent-meta` → trust skills as needed.
- [ ] Document tier→model/profile mapping location (`delegation.backends.agent-meta.tiers.*`) as config, with ROUTE_KEYS-only output and no secret fields; leave actual mapping values to the operator.
- [ ] Re-run the structural E2E assertion set: provider status, 53 enum, known/unknown/missing role routes, real child session (`platform=subagent`, tool completion), fail-closed on unknown role/backend.
- [ ] Staleness: installer marker/hash + re-sync/re-install/update workflow; note Hermes does not compare project vs profile plugin versions.

**Deliverable:** operating runbook + acceptance checklist (docs). Optional later: provisioning/automation PR after explicit approval.
**Dependencies:** WP0; isolated QS host; demo model access (keyless where possible).
**QS/acceptance:** fresh HOME, no production key requirement; child delegation succeeds; unknown role/backend errors are fail-closed; no secret in route/manifest/logs.
**Risk:** profile fragmentation and manifest staleness; free-model variance. Mitigation: one HOME per context, hash/marker, structural assertions over exact prose.

---

### WP2 — L3 repo-local skills productization: generator contract + draft (design now; code later)

**Goal:** remove the manual symlink/copy so trusted repo-local roles/context load from scanned roots in session/gateway runtimes.

**Measured gap:** Hermes scans exactly `./.hermes/skills` and `./.agents/skills`; agent-meta beta.20 writes plugin roles to `.hermes/plugins/agent-meta/roles/agent-meta-<role>/` and persona to `.hermes/agents/`, so `hermes skills trust` reports *"No project skills found yet — add them under .hermes/skills or .agents/skills."* (S6). A relative symlink of one role into `.hermes/skills/agent-meta-explorer` was trusted and loaded headless (`SKILL-PONG explorer`, S7).

**Contract / draft (no shipped code in this PR):**

- Additional, data-only render target from the same ActiveSet source as plugin roles:
  - `.hermes/skills/agent-meta-<role>/SKILL.md` + `references/` (and/or `.agents/skills/agent-meta-<role>/...`).
- Preserve plugin export unchanged (L1/L2); project-skills output is additive.
- Managed marker + content hash + exported role set; idempotent prune of stale managed dirs; copy by default (portability), optional explicit `--link` with realpath/containment if symlinks are desired.
- Rules/pipelines/persona: either per-role references or one bundled context skill; no hook installation, no MCP process, no delegation provider in `.hermes/skills`.
- Trust remains a separate Hermes step: sync writes files; `hermes skills trust <repo>` / `trusted_project_dirs` authorizes loading.

**Draft pseudocode (illustration only — NOT committed product code):**

```python
# DRAFT EXAMPLE — future scripts/hermes_export.py / sync.py addition.
def export_project_skills(active_roles, repo_root, manifest_hash,
                          roots=(".hermes/skills", ".agents/skills"), link=False):
    for rel in roots:
        out = repo_root / rel
        out.mkdir(parents=True, exist_ok=True)
        # prune only dirs carrying the agent-meta managed marker for this root
        # for role in active_roles:
        #     dst = out / f"agent-meta-{role.id}"
        #     write SKILL.md + references from the single ActiveSet source
        #     copy tree; or os.symlink(relative_target, dst) only when link=True
        # write marker {manifest_hash, roles:[...], managed:true}
    # Hermes unchanged: `hermes skills trust <repo>` then scans the root.
```

**Future implementation PR (separate approval):** real exporter/sync code + tests for copy/prune/hash/trust interaction, Windows/FS behavior, and no-executable-content guarantee.

**QS/acceptance for the future code PR:** after sync, `hermes skills trust <repo>` + `hermes skills list` shows project/local enabled skills with no manual link; headless/session run loads a role skill; re-sync prunes removed roles; untrusted repo is not scanned; no plugin-code env required.

**Risk:** medium (generator change, FS/portability, prune safety). This plan deliberately specifies the contract and draft only.

---

### WP3 — L2 interactive project plugin: document and bound it

**Goal:** describe the developer-client project plugin path and its hard runtime boundary so it is not mistaken for an automated/gateway solution.

**Tasks**

- [ ] Document: `HERMES_ENABLE_PROJECT_PLUGINS=1`, repo cwd containing `.hermes/plugins/agent-meta`, `plugins.enabled` allow-list; winner precedence `project > user > bundled`.
- [ ] Document management-CLI blindness (`plugins list/show` may not resolve `source=project`; runtime discovery does) and the exact gateway/session boundary (`project_plugins_warning`: gateway/session/subagent do not load `./.hermes/plugins`; project dashboard `api.py` is never imported).
- [ ] Keep the fail-loud plugin guard (version/capability/`register_*` availability) and thin-plugin/no-tools-override posture (`tools.override` capability was measured `deny`).
- [ ] QS probe script/runbook for the interactive/TUI path where a TTY is available; do not assert it for headless/gateway.

**Deliverable:** docs/runbook + expected log signatures (`Scanning project plugins`, `source=project`, `registered 53 skill(s) and 1 delegation provider(s)`, and the gateway warning).
**Dependencies:** WP0; optional TTY/PTY QS session.
**Risk:** low (documentation); risk of overclaiming automated repo-local code execution — explicitly rejected by S4/S5.

---

### WP4 — Mode C: live repo-aware routing — Hermes-core ADR/RFC draft (design only)

**Goal:** frame the upstream change required for the full vision: one global Hermes that, for a **trusted** repository, resolves that repo's live agent-meta context/config and delegation without a per-repo HOME.

**Measured gap:** `route_task(task, config)` / `RouteContext.source` carry no trusted `cwd`/`repo_root`/workspace identity; `delegation.backend` is profile-global; the subagent layer already computes `workdir`, git toplevel and worktrees but does not pass them to the provider. Gateway/session/subagent runtimes do not load project code plugins. See spec §5 and §9.

**Draft ADR/RFC contents (in spec §9, refined here):**

- **Context contract:** add an optional trusted `WorkspaceContext` (`repo_root`, `cwd`, `trusted`, `source`) to delegation/route context, reusing subagent git/workdir signals; never trust an unvalidated path (realpath + `git rev-parse --show-toplevel` containment + project trust).
- **Options:** A profile-per-context/status quo; B read-only trusted workspace/context for skills + provider context (incremental); C full live repo router + trusted project-code/session load path with config/MCP/hook gates and audit.
- **Security model:** explicit trust/consent for repo code, MCP (`untrusted`/`full`), hooks and secrets; secret scoping per profile/repo; audit; fail-closed default; no arbitrary untrusted repo code/config reads.
- **Upstream issue outline:** current `project_plugins_warning` boundary; missing route repo signal; existing cwd/worktree signals; L1/L2/L3 model; options and open questions (project-code allowlist/signing, dashboard/commands W1, `plugins.isolation: host`, catalog/network install, profile-routes vs repo routes).

**Deliverable:** unnumbered ADR/upstream-RFC draft + issue title/body outline in the docs (no `agent-meta/docs/adr` number claim, no automatic Hermes PR).
**Dependencies:** WP0–WP3 evidence; upstream Hermes discussion.
**Risk:** high/long-dated (cross-project core contract, security review). Mode B + L3 remain the supported near-term answer; mode C is explicitly staged, not promised.

---

### WP5 — V&V, regression and evidence

- Re-run the structural QS suite after any future generator change (WP2) and profile/HOME changes (WP1): installer hash/marker, enable/provider, 53 enum, route keys/no-secret, unknown-role/backend fail-closed, real child session, trusted project-skill headless load, untrusted/no-env negative cases.
- Keep QS and PROD Hermes separated; no production `~/.hermes`, gateway, cron or `delegation.backend` mutation; demo secrets locally generated and disposable; no production key transfer unless separately approved (none required for docs).
- Post future evidence as PR/issue comments with placeholders; never include internal hosts, LAN addresses, account IDs or tokens.
- Preserve the o19/probe evidence and the `agent-meta-o19-probe` fixture untouched.

### WP6 — Rollout, docs index and follow-up PRs

- Add the new spec/plan to `docs/INDEX.md` if that is the repo convention (docs-only; follow existing index pattern).
- Follow-up PRs, each separately scoped and approved: (1) generator `.hermes/skills`/`.agents/skills` export + tests; (2) profile/HOME provisioning/runbook automation if wanted; (3) Hermes-core RFC/issue and optional implementation; (4) W1 rest points (gateway live-load, dashboard port/cookie origin, isolation host, catalog/network install).
- Communicate the three-layer mental model: **context/skills repo-local via trust; executable delegation via profile/user plugin today; live repo code routing is a future core decision.**

---

## 5. Sequencing and dependencies

```text
WP0 runbook/evidence (docs) ──► WP1 L1 profile/HOME operations (docs/runbook; automation later)
        │
        ├──► WP2 L3 skills trust today (workaround documented) ──► generator contract/draft
        │                                                          └─ real code PR (separate approval)
        ├──► WP3 L2 interactive project-plugin boundary (docs)
        └──► WP4 mode C ADR/RFC draft ──► upstream discussion ──► optional core PR (separate)
WP5 V&V/evidence runs across WP1–WP4; WP6 index/rollout after docs merge.
```

No hard calendar dates are asserted; stages are ordered by dependency and approval gates.

---

## 6. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Overclaiming repo-local code execution in gateway/headless | Failed automated delegation, false docs | Document `project_plugins_warning` boundary; L1 for automated runs; L2 client-only; S4/S5 evidence |
| Symlink not followed / non-portable / containment escape | Skills not loaded or path escape | Copy default; managed marker + realpath/containment; generator renders real dirs (WP2); QS both link and copy |
| Stale project vs profile plugin/skills | Old roles/routes/context | Installer hash/marker; managed prune + manifest hash; re-sync/re-install runbook; staleness owned by plugin/sync (Hermes does not compare) |
| Repo-declared MCP/hooks/code auto-trusted | Code/process/secret exposure | Explicit `untrusted`/`full` MCP gate, project env + enable + trust, isolation/host, secret scoping; never auto-start from repo files |
| Missing repo signal in delegation contract | No live per-repo routing | Mode C RFC (WP4); near-term profile/HOME (L1) + baked manifest + L3 context |
| Free/keyless model variance or guest bootstrap limits | Flaky E2E prose | Structural assertions; dedicated demo key only in disposable HOME; keyless paths documented honestly |
| Secret/host leakage into public docs/PR | Credential/internal exposure | Placeholders, no tokens/addresses/hosts; pre-commit secret/host scan; evidence comments already sanitized |
| Profile/HOME fragmentation | Operational sprawl | One HOME per context, naming/provisioning convention, update workflow (WP1) |

---

## 7. Open decisions (from spec §12)

1. Project-skills render root: `.hermes/skills`, `.agents/skills`, or both; copy vs link; prune/staleness (WP2). **Recommendation:** both roots optional, copy by default, managed marker/hash, link only behind an explicit flag.
2. Rules/pipelines packaging into project skills: per-role references vs one bundled context skill.
3. Hooks/MCP Hermes-native activation UX vs agent-meta CI/CLI ownership.
4. Profile-per-repo provisioning and tier→model/profile mapping values.
5. Whether/when to open the Hermes-core RFC/ADR + upstream issue for mode C (WP4).
6. W1 rest points and management-CLI parity for `source=project` plugins.

---

## 8. PR review checklist (this change)

- [ ] Exactly two new docs files under `docs/specs/` and `docs/plans/` (plus this plan's companion), no product code/tests/config/workflows.
- [ ] All code/YAML/JSON/bash/Python blocks are illustrative and marked draft/example; no claim of shipped implementation.
- [ ] No internal hosts, LAN addresses, account IDs, tokens, keys or absolute user paths; QS values are placeholders.
- [ ] Evidence links point to public PR #1787 comments only; no private data.
- [ ] Follows the merged #1787 spec/plan style and ADR 0016–0020 references.
- [ ] Merge only after explicit Daniel approval; feature branch + PR, never direct commit to `main`.
