# Hermes repo-scoped agent-meta activation — trust boundaries, three-layer runtime model, and repo-aware operation

- **Date:** 2026-12-29
- **Status:** Draft for review (docs-only)
- **Scope:** Documentation, runtime evidence, operating runbooks, design drafts and an ADR-style proposal. **This document ships no executable product code.** Shell/YAML/JSON/Python blocks marked `DRAFT EXAMPLE` are illustrations and design sketches only, not patches against `agent-meta` or Hermes.
- **Builds on:** PR [#1787](https://github.com/Popoboxxo/agent-meta/pull/1787) (Hermes plugin/provider hardening spec + plan, merged), ADR 0016–0020, the W0b Hermes provider/plugin implementation in agent-meta `v2.0.0-beta.20`, and the stage 1–7 runtime evidence collected on an isolated, throwaway QS host against Hermes `v1.1.2` (official `nousresearch/hermes-agent` image).
- **Evidence index:** stage comments on [#1787](https://github.com/Popoboxxo/agent-meta/pull/1787) — [S1](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8167743916), [S2](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8169088280), [S2b](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8169412172), [S2c](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8169689703), [S3](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8178034031), [S4](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8178222881), [S5](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8181856927), [S6](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8181939667), [S7](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8185068024).

---

## 1. Executive summary

### 1.1 Vision

Make the **mechanics of agent-meta** — orchestrator-first delegation, the active role/skill set, abstract tiers, rules, pipelines, hooks, MCP declarations and project configuration — available **globally** inside Hermes, while their **effect is scoped to a repository on explicit opt-in**. A repository that carries an agent-meta configuration (a synced `.meta-config/project.yaml` plus the generated `.hermes/` surfaces) should, when trusted/activated, be operated by Hermes **the way agent-meta defines**, including the project context and the accompanying settings files.

### 1.2 What the QS runtime proved (Hermes 1.1.2, agent-meta beta.20)

The end-to-end managed path works **today at the user/profile-plugin layer**:

1. Opt-in (`Hermes` provider + capability flags) → `sync.py --write` generates the managed plugin tree, role skills, agents, rules, hooks, MCP and context files.
2. The managed installer copies the plugin into a demo `HERMES_HOME` (hash + marker, no auto-trust).
3. `hermes plugins enable agent-meta` registers **53 skills and 1 delegation provider**.
4. `delegation.backend: agent-meta` resolves the provider; `agent_role` exposes the 53-role enum; known roles route with ROUTE_KEYS-compliant, non-secret output; unknown roles fail closed (`DelegationRouteError`).
5. A real headless `delegate_task` child run completed over the agent-meta backend (`platform=subagent`, `delegate_task completed`, child reply `E2E-PONG`).

Two **repo-local** activation paths were then isolated and measured:

- **Project code plugin (`.hermes/plugins`, `source=project`):** the interactive client/discovery path scans and loads it (`HERMES_ENABLE_PROJECT_PLUGINS=1`, repo cwd, `plugins.enabled`), but the **gateway / headless / session / subagent runtime deliberately does not load project plugins** (`project_plugins_warning`: *"the gateway that runs Hermes sessions does not load ./.hermes/plugins, so HERMES_ENABLE_PROJECT_PLUGINS has no effect here"*). The management CLI (`hermes plugins list/show`) is also largely blind to `source=project`.
- **Project skills/context (`.hermes/skills`, trust):** this is the supported, session/gateway-visible repo-local opt-in. `hermes skills trust <repo>` plus skills rendered under `./.hermes/skills/` (or `./.agents/skills/`) load in headless/session runs with precedence over same-named profile skills. A symlink probe of one generated role produced a successful headless run (`SKILL-PONG explorer`) **without** project-plugin code env.

### 1.3 The three-layer model (the core of this spec)

| Layer | What it carries | Repo-local? | Automated / gateway / child runs? | Activation |
|---|---|---|---|---|
| **L1 — User/profile plugin** (`source=user`) | Executable plugin: delegation provider, registered skills, thin shell | No — bound to a `HERMES_HOME`/profile; values baked at sync time | **Yes** (proven) | installer + `plugins enable` + `delegation.backend`; one dedicated HOME/profile per agent-meta context/repo (mode B) |
| **L2 — Interactive project plugin** (`source=project`) | Same executable plugin, loaded from `<repo>/.hermes/plugins` | **Yes** (cwd + project env) | **No** — client/TUI/discovery only; gateway/headless/session/subagent skip it | `HERMES_ENABLE_PROJECT_PLUGINS=1` + repo cwd + `plugins.enabled`; interactive developer client |
| **L3 — Repo-local project skills/context** | Skills, persona, rules, pipeline/context markdown (**data, not code**) | **Yes** (trusted repo root) | **Yes** — session/headless/gateway skill index (proven for the headless oneshot path) | `hermes skills trust <repo>` (`skills.trusted_project_dirs`) + skills under `.hermes/skills/` or `.agents/skills/` |

**Executable concerns** — the delegation provider, hooks, MCP server processes, any code-level override — stay on **L1** (profile/user plugin) for automated runs, or require the **mode-C Hermes-core work** in §9. **Context/skills/rules/persona** can be repo-local on **L3** after trust, once the sync renders into a scanned skills root (§8).

### 1.4 Recommended staged roadmap (decision `1A`)

- **Stage 0 — Runbook (now, no code):** operate the proven L1 profile/HOME path and the L3 trust + skills path (symlink/copy workaround) with isolated QS evidence.
- **Stage 1 — Repo-local context productization (agent-meta generator concept, design only here):** render/sync the active role/rule/persona set into `.hermes/skills/` and/or `.agents/skills/` so `hermes skills trust` works with no manual link. Real generator code ships in a separate, explicitly approved implementation PR; this spec contains only the contract and draft sketches.
- **Stage 2 — Profile/HOME hardening & operations:** per-repo/profile runbooks, tier→model mapping, MCP/hook activation decisions, free/keyless model options, W1 runtime rest points.
- **Stage 3 — Mode C live repo-aware routing (Hermes-core ADR/upstream):** trusted `repo_root`/workspace signal in the delegation/route context, a trusted project-code load path for gateway/session/subagent (or a documented boundary), and project-local config/MCP/hook gates. ADR draft + upstream issue sketch only; no core PR in this docs change.

---

## 2. Goals and non-goals

### 2.1 Goals

1. **Global mechanics, scoped effect:** agent-meta orchestration, roles, tiers, rules and gates are available in Hermes; a given repository's configuration and context apply only where that repo is trusted/activated.
2. **Full settings fidelity:** every generated agent-meta context/settings surface — `project.yaml` values, roles/agents, rules, pipelines, routing, hooks, MCP declarations, spec/plan paths — has a documented Hermes mapping and activation/trust status (§6).
3. **Fail-closed, opt-in, no silent trust:** copying/installing never enables or trusts; provider capability flags are explicit booleans; unknown delegation roles/routes error rather than silently substituting; secrets never appear in routes, logs, manifests or docs.
4. **Honest runtime boundaries:** document and test the L1/L2/L3 differences, including the gateway/headless project-plugin boundary and the missing repo signal in the delegation contract.
5. **Staged, reviewable delivery:** docs + runbooks + design/ADR drafts now; implementation code (generator, core) only after separate approval.

### 2.2 Non-goals (this PR)

- No change to agent-meta product code, Hermes core, schemas, workflows or default config.
- No real `.hermes/skills` exporter implementation, no Hermes-core patch, no upstream PR opened by this document (drafts only).
- No production profile, gateway, cron or messaging change; QS/PROD remain separated.
- No transfer of production provider keys into QS hosts; examples use placeholders.

---

## 3. Evidence base and method

All runtime claims come from an isolated, throwaway QS deployment:

- Official image `nousresearch/hermes-agent:v1.1.2` (digest verified at pull time), container with a private `HERMES_HOME` and a disposable agent-meta `v2.0.0-beta.20` checkout; no published ports, `--restart=no`, memory/CPU limits, locally generated demo secrets.
- Two demo homes were used: an **installed** home (`<DEMO_HERMES_HOME>` = `/opt/data` in the container) for the user-plugin path, and a **fresh project home** (`/opt/data/proj-home`) with no user `agent-meta` plugin for the isolated project/skills tests.
- Host names, LAN addresses, account identifiers and keys are intentionally omitted from this document; `<QS-HOST>`, `<DEMO_REPO>` (`/work/agent-meta` in the container) and `<DEMO_HERMES_HOME>` are placeholders.

| Stage | Claim proven | Evidence |
|---|---|---|
| S1 | 99-role skill export; installer fail-closed before Hermes provider opt-in | [link](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8167743916) |
| S2 | Hermes opt-in accepted; managed plugin tree generated (53 roles, manifest, references); installer `installed`, hash + marker; plugin copied, not trusted | [link](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8169088280) |
| S2b | `plugins enable` → 53 skills + 1 delegation provider; `delegation.backend=agent-meta`; provider/route contract, enum, fail-closed, no secret keys | [link](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8169412172) |
| S2c | Real headless `delegate_task` child over the agent-meta backend (`E2E-PONG`, `platform=subagent`, 3.67 s) | [link](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8169689703) |
| S3 | Project discovery code path + generated settings inventory; `source=project` scan/winner/precedence; management-CLI blindness | [link](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8178034031) |
| S4 | Isolated project-plugin activation negative test in the headless/session runtime (`no enabled plugin provides it`) | [link](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8178222881) |
| S5 | Exact gateway/session boundary (`project_plugins_warning`); project-skills trust identified as the supported repo-local gate | [link](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8181856927) |
| S6 | `hermes skills trust` works; scan roots are `.hermes/skills` + `.agents/skills`; sync does not render there yet | [link](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8181939667) |
| S7 | Symlink probe: trusted project skill loads headless without plugin code env (`SKILL-PONG explorer`) | [link](https://github.com/Popoboxxo/agent-meta/pull/1787#issuecomment-8185068024) |

---

## 4. Current-state architecture (as measured)

### 4.1 Managed thin plugin (ADR 0017)

The generated Hermes plugin is a thin registration shell. At sync time, agent-meta bakes the active configuration and role set into a JSON manifest; the runtime plugin registers skills and a delegation provider from that manifest. It does **not** read a live `meta-config/project.yaml` from an arbitrary repository root at runtime (cross-root live config read is the trust boundary the thin plugin avoids).

Generated tree (representative, `<DEMO_REPO>` = the synced agent-meta checkout):

```text
.hermes/
  agents/                         # 58 role/persona markdown files + .agent-meta-managed
  pipeline-details/               # bugfix, feature-lifecycle, quick-fix, refactor, ...
  routing-details.md
  plugins/agent-meta/
    plugin.yaml                   # name, version, manifest_version, requires_hermes
    __init__.py                   # thin register(ctx) shell
    hermes-plugin-manifest.json   # ~101 KB baked data contract
    .agent-meta-managed
    references/
      project-config.json         # baked subset of project.yaml
      mcp.json                    # managed MCP declarations
      rules/{1-generic,2-platform}/**
      hooks/{0-external,1-generic,2-platform}/** + lib/
    roles/agent-meta-<role>/SKILL.md (+ references/)   # 53 role skills
AGENTS.md                         # repo-level agent instructions (~18 KB)
.mcp.json                         # repo-root MCP declarations (e.g. stdio servers)
meta-config/project.yaml          # source of truth (Hermes provider + capabilities added)
```

The installer (`scripts/hermes_plugin_install.py`) verifies the manifest content hash, copies the tree into `<HERMES_HOME>/plugins/agent-meta`, writes an install marker (`.agent-meta-install.json`), and prints an explicit untrusted/next-step notice. It never writes `plugins.enabled`, never trusts skills and never changes delegation config.

### 4.2 Delegation provider contract

Measured against Hermes 1.1.2:

- Exactly one active delegation backend is selected profile-globally via `delegation.backend`; `delegation.backends.<name>` holds backend-specific mapping (empty in the demo → default/parent route).
- The agent-meta provider exposes one non-reserved task parameter, `agent_role`, with an enum of the 53 active roles.
- `route_task(task, config)` returns only `ROUTE_KEYS` (`model, provider, base_url, api_key, api_mode, request_overrides, reasoning_effort, service_tier, fallback_providers, profile, label`). The measured known-role route returned `label` + `instructions` only, with no `model/provider/api_key/base_url` values.
- Unknown role → `DelegationRouteError` (fail closed, no child started). Missing role → empty/default route.
- The provider is selected by name from the active backend; if the plugin is not loaded/enabled, `delegation.backend: agent-meta` fails closed with `Delegation backend 'agent-meta' is not installed: no enabled plugin provides it`.

### 4.3 The three runtime layers and their load boundaries

**L1 — user/profile plugin (`source=user`).** Installed under `<HERMES_HOME>/plugins/agent-meta`, enabled in that HOME's `plugins.enabled`. Loaded by the normal Hermes startup, including headless/oneshot, gateway and subagent/session runtimes. This is the proven automated path. Repo-specific values are those baked into the manifest by the sync/install that ran against a given repo; operating several agent-meta repositories/contexts cleanly maps to several dedicated HOMEs/profiles (mode B).

**L2 — interactive project plugin (`source=project`).** Hermes scans `<cwd>/.hermes/plugins` only when `HERMES_ENABLE_PROJECT_PLUGINS=1`, and the plugin key must be allow-listed in `plugins.enabled`; winner precedence is `project > user > bundled`. In the interactive client/discovery path the QS log showed:

```text
Scanning project plugins: <DEMO_REPO>/.hermes/plugins
Parsed manifest: key=agent-meta source=project path=<DEMO_REPO>/.hermes/plugins/agent-meta
Loading plugin 'agent-meta' (source=project, kind=standalone, ...)
[agent-meta] registered 53 skill(s) and 1 delegation provider(s)
```

Two limits were measured:

1. The management CLI (`hermes plugins list/show`) does not resolve/display `source=project` entries the same way as user plugins (`No plugin named 'agent-meta' ... nested plugins use their full key`). Runtime discovery and management views differ.
2. The gateway/session runtime does **not** load project code plugins. `gateway/session_local.py` (`project_plugins_warning`, around lines 222–239; invoked from `stage_local_session`/`create_local_session`, around lines 421 and 669) states, in substance:

   > project plugins in `<folder>/.hermes/plugins` are not loaded: the gateway that runs Hermes sessions does not load `./.hermes/plugins`, so `HERMES_ENABLE_PROJECT_PLUGINS` has no effect here.

   The isolated headless run without a user `agent-meta` plugin reproduced the consequence: the agent-meta delegation provider and the `agent_role` schema extension were absent, and the agent correctly refused to invent a child reply.

**L3 — repo-local project skills/context (trust).** Hermes has a separate, data-only repo-local opt-in for skills:

- `hermes skills trust <repo>` (default root = enclosing git checkout) manages `skills.trusted_project_dirs`; `skills.project_discovery: true` enables discovery; untrusted roots produce a notice and are not scanned.
- Project skill scan roots are exactly `./.hermes/skills` and `./.agents/skills`.
- Trusted project skills load in sessions started inside the repo and take precedence over same-named profile skills. The QS headless run (no project-plugin code env) proved this path:

  ```text
  $ ln -s ../plugins/agent-meta/roles/agent-meta-explorer .hermes/skills/agent-meta-explorer
  $ hermes skills trust <DEMO_REPO>
  1 project skill(s) will load in sessions started inside this repo (they take precedence ...)
  $ hermes skills list            # agent-meta-explorer | project | local | enabled
  $ hermes --yolo -z "... load .hermes/skills/agent-meta-explorer/SKILL.md ... SKILL-PONG <role>"
  SKILL-PONG explorer            # RC=0, no HERMES_ENABLE_PROJECT_PLUGINS
  ```

This layer carries markdown context/skills/rules/persona. It does **not** register a delegation provider, execute hooks, or start MCP servers.

---

## 5. The repo-signal gap (why live repo-aware delegation is mode C)

The delegation provider contract receives only the task mapping and the global delegation config:

```python
# DRAFT EXAMPLE — current contract shape, simplified from agent/delegation_provider.py
def route_task(self, task: Mapping[str, Any], config: Mapping[str, Any]) -> dict[str, Any]:
    ...
# RouteContext.source is the session platform: cli | tui | desktop | telegram | cron | ...
# It carries no trusted cwd / repo_root / workspace identity.
```

The subagent/spawn layer **does** know working-directory and git identity — QS read-only inspection found `workdir`/`cwd` in run receipts, cwd/worktree resume notes, and git toplevel/worktree helpers (`_toplevel(cwd)` → `git rev-parse --show-toplevel`, `_worktrees_of(cwd)` → `git worktree list`). These signals are not passed through to `route_task` or the provider `RouteContext`. Consequently:

- A globally installed agent-meta provider cannot, at runtime, resolve the active repository or read that repo's live `project.yaml`/settings; it uses the manifest baked at sync/install time.
- `delegation.backend` is profile-global; there is no supported repo-local backend switch.
- A truly live, repo-aware global router (mode C) needs a Hermes-core contract/trust change (§9), not only a plugin change.

---

## 6. Full settings/context inventory and Hermes mapping

This table covers every generated agent-meta surface observed in beta.20 and how it maps to Hermes 1.1.2. "Auto-activate" means Hermes enables the surface without an explicit trust/enable/config step.

| agent-meta surface | Source / generated file | Hermes surface | Loaded how | Trust / activation | Auto-activate? | Gap / notes |
|---|---|---|---|---|---|---|
| Project config & capabilities | `meta-config/project.yaml` → baked `references/project-config.json` + manifest | Plugin data / provider options | Sync-time bake; thin plugin reads manifest | Hermes provider + 7 capability booleans in `ai-providers`/`provider-options` | Opt-in flags required | Live `project.yaml` not read at runtime (ADR 0017); change requires re-sync/re-install |
| Provider list & platforms | `ai-providers`, `platforms`, `project.name`, `tier-preset` | Manifest + provider registration | Plugin register | Same opt-in | Partial | Unknown keys warn; strict booleans, default off |
| Role skills (53) | `roles/agent-meta-<role>/SKILL.md` | Plugin skills `agent-meta:*` | `plugins enable` (L1/L2) | Enable + trust | After explicit enable | Namespaced skill names; `*-expert` roles without standalone template are not exported (expected) |
| Agent/persona markdown (58) | `.hermes/agents/*.md` | Context/agents | Generated files; skill/context index | Via plugin or L3 skills | L1 yes; L3 after render+trust | Not a Hermes "agent" registry by themselves |
| Repo instructions | `AGENTS.md` | Project context | Standard agent context | Repo cwd / trust conventions | Context read | Large file; QS ran from a neutral cwd to avoid context flooding |
| Pipeline & routing | `.hermes/pipeline-details/*`, `routing-details.md` | Context markdown | Skill/context references | Same as roles/context | Via skills/plugin | Data, not executable Hermes pipelines |
| Rules | `references/rules/{1-generic,2-platform}/**` | Skill/reference data + manifest | Plugin references; L3 if rendered to skills | Enable/trust | Via plugin; L3 after render | agent-meta rule content; not Hermes-core policy engine rules |
| Hooks/guards | `references/hooks/{0-external,1-generic,2-platform}/**` + `lib/` | agent-meta shell/python guards (orchestrator, config-change, repo-containment, release-gates, lifecycle, artifact-path, pre-compact, …) | Used by agent-meta sync/CLI/CI/orchestration | agent-meta-owned; Hermes hook activation separate | **No** automatic Hermes-core hook registration | Do not assume Hermes executes these; mapping/trust is a separate integration decision |
| MCP declarations | `references/mcp.json`, repo `.mcp.json` (e.g. stdio Playwright) | Hermes MCP server config | MCP subsystem | `untrusted` vs `full` trust gate; explicit MCP config | **No** auto-start from repo file | Repo-declared MCP servers are a code/process trust boundary |
| Plugin shell/manifest | `plugin.yaml`, `__init__.py`, `hermes-plugin-manifest.json`, `.agent-meta-managed` | Native Hermes plugin | L1 user or L2 project scan | Installer copy + `plugins enable`; project env for L2 | After enable | `requires_hermes` fail-open on unknown version; fail-loud version/guard recommended in plugin |
| Install marker/hash | `.agent-meta-install.json`, content hash | Installer provenance/staleness | Installer writes marker | Copy only; no Hermes config write | Copy yes, trust no | Hermes does not compare project vs profile plugin versions; staleness is plugin/installer responsibility |
| Delegation provider | `register_delegation_provider` | `delegation.backend=agent-meta` | L1 (automated) / L2 client only | Enable + backend config | After explicit config | Profile-global backend; no repo-local switch; route contract lacks repo signal (§5, §9) |
| Commands/settings/dashboard | Generated command/settings references | Hermes plugin commands/dashboard | Plugin host; project dashboard `api.py` never imported | `plugins.isolation: host`; enable | User/bundled only | W1 rest point: gateway live-load, dashboard port/cookie origin, catalog/network install |

---

## 7. Operating model today (stages 0–2) — runbook with examples

All commands are illustrative; replace `<QS-HOST>`, `<DEMO_HOME>`, `<DEMO_REPO>`, `<HERMES>` with the real isolated values. No production key is shown.

### 7.1 L1 — profile/user plugin (automated, gateway/headless/delegation)

```bash
# 1) Opt-in in the TARGET repo config (disposable QS repo only):
#    ai-providers: [..., Hermes]
#    provider-options:
#      Hermes:
#        capabilities:
#          hermes-plugin-export: true
#          hermes-plugin-skills: true
#          hermes-plugin-routes: true
#          hermes-plugin-rules: true
#          hermes-plugin-hooks: true
#          hermes-plugin-mcp: true
#          hermes-plugin-project-config: true

# 2) Generate + install (dry-run first, then real)
<HERMES> python scripts/sync.py --write --json
<HERMES> python scripts/hermes_plugin_install.py \
  --config .meta-config/project.yaml --hermes-home <DEMO_HOME> --dry-run --json
<HERMES> python scripts/hermes_plugin_install.py \
  --config .meta-config/project.yaml --hermes-home <DEMO_HOME> --json

# 3) Explicit Hermes/user steps (installer never does these)
HERMES_HOME=<DEMO_HOME> hermes plugins enable agent-meta
HERMES_HOME=<DEMO_HOME> hermes config set delegation.backend agent-meta
HERMES_HOME=<DEMO_HOME> hermes plugins list     # agent-meta | enabled | ... | user
```

For several agent-meta repositories/contexts, use one dedicated `HERMES_HOME`/profile per context (mode B). The manifest is baked per sync; re-run sync + installer after config changes and re-enable/update as the installer documents.

### 7.2 L3 — repo-local skills/context (trust; works headless/session)

```bash
# Hermes scans exactly these project roots:
#   <REPO>/.hermes/skills/<skill>/SKILL.md
#   <REPO>/.agents/skills/<skill>/SKILL.md

# QS workaround until the sync renders there directly:
mkdir -p <REPO>/.hermes/skills
ln -sfn ../plugins/agent-meta/roles/agent-meta-explorer \
        <REPO>/.hermes/skills/agent-meta-explorer

# Trust the repo (writes skills.trusted_project_dirs):
HERMES_HOME=<DEMO_HOME> hermes skills trust <REPO>
HERMES_HOME=<DEMO_HOME> hermes skills list     # agent-meta-explorer | project | local | enabled

# Headless/session run (note: NO HERMES_ENABLE_PROJECT_PLUGINS needed for skills):
cd <REPO>
HERMES_HOME=<DEMO_HOME> hermes --yolo -z \
  "Load the project skill agent-meta-explorer and follow it; reply with the role name."
```

Prefer a real copy over a symlink if the target filesystem or Hermes skill scanner does not follow links; the productive fix is direct rendering (§8).

### 7.3 L2 — interactive project plugin (developer client only)

```bash
export HERMES_ENABLE_PROJECT_PLUGINS=1
cd <REPO>                       # must contain .hermes/plugins/agent-meta
# plugins.enabled must list agent-meta in the active HOME config
hermes plugins list             # management CLI may not show source=project; runtime discovery does
hermes                          # interactive TUI/client session
```

Do not expect L2 project code plugins in gateway, cron, messaging, headless `-z`/`chat -q --oneshot`, or spawned subagent sessions — Hermes skips them there by design (`project_plugins_warning`). Use L1 for those runtimes.

---

## 8. Repo-local skills productization — generator contract (design draft, no shipped code)

The supported repo-local, session/gateway-visible context path is L3. The gap is purely output layout: agent-meta currently writes role skills under `.hermes/plugins/agent-meta/roles/` and `.hermes/agents/`, while Hermes project-skill discovery reads `.hermes/skills/` and `.agents/skills/`.

### 8.1 Target contract

- For each **active** exported role/skill, render a self-contained skill directory into one or both scanned roots:
  - `.hermes/skills/agent-meta-<role>/SKILL.md` (+ `references/`, `persona.md`, rules/pipeline context as needed), and/or
  - `.agents/skills/agent-meta-<role>/...` (portable Agent Skills layout).
- Preserve the existing plugin export unchanged (L1/L2); the project-skills output is an additional, data-only rendering.
- Use the same managed marker, content hash and staleness discipline as the plugin tree (`.agent-meta-managed`, manifest hash, prune/`--force` semantics) so re-sync is idempotent and stale roles are removed.
- Keep executable concerns out of `.hermes/skills`: no hook installation, no MCP process start, no delegation provider; those remain L1/profile or mode C.
- Respect trust: files are written into the repo working tree by agent-meta sync, but Hermes only loads them after `hermes skills trust <repo>` (`trusted_project_dirs`). Writing files must not imply trust.

### 8.2 Draft example — desired tree

```text
<REPO>/.hermes/skills/
  agent-meta-explorer/
    SKILL.md
    references/persona.md
  agent-meta-code-reviewer/
    SKILL.md
    references/persona.md
  ...                         # one dir per active role (53 in beta.20)
```

### 8.3 Draft example — exporter sketch (pseudocode only; NOT product code)

```python
# DRAFT EXAMPLE — design sketch for scripts/hermes_export.py / sync.py.
# Not shipped, not a patch; illustrates the additional render target.

def export_project_skills(active_roles, out_root, manifest_hash):
    skills_dir = out_root / ".hermes" / "skills"          # and/or .agents/skills
    skills_dir.mkdir(parents=True, exist_ok=True)
    managed = skills_dir / ".agent-meta-managed"
    # 1) prune directories owned by a previous managed set (marker + hash)
    # 2) for role in active_roles:
    #      dst = skills_dir / f"agent-meta-{role.id}"
    #      write SKILL.md + references from the same ActiveSet source used
    #      for the plugin roles/ export (single source of truth)
    #      copy, not symlink, for portability; or symlink only with an explicit
    #      --link flag and a follow/realpath containment check
    # 3) write marker with manifest_hash + exported role set for staleness
    # Hermes side remains unchanged: `hermes skills trust <repo>` then scans it.
```

Open implementation choices for the future, separately approved code PR: copy vs link vs hardlink; `.hermes/skills` vs `.agents/skills` vs both; whether rules/pipelines become skill references or a single bundled context skill; Windows/FS portability; prune safety.

---

## 9. Mode C — live repo-aware global routing (Hermes-core ADR/upstream draft)

> **Status:** design proposal only. No ADR number is claimed in `agent-meta/docs/adr`; this is an unnumbered draft for discussion and an eventual upstream issue/PR. It does not modify Hermes in this repository.

### 9.1 Problem

L1 gives automated delegation but is profile/HOME-scoped and uses sync-time baked config; L3 gives repo-local context but not code/delegation; L2 gives repo-local code only in the interactive client. The vision "one global Hermes that, on entering a trusted repository, operates it live under that repo's agent-meta config, including delegation, hooks, MCP and all settings" requires a trusted runtime repo identity and a supported project-code/session load path that Hermes does not currently expose to providers or to gateway/session/subagent runtimes.

### 9.2 Draft decision / options

- **Option A — status quo, profile-per-context (mode B):** no core change; isolate by `HERMES_HOME`/profile; bake config at sync; use L3 trust for shared repo context. Safe, operable, but no live cwd-driven repo switching and profile-global delegation backend.
- **Option B — repo-aware context + trusted project skills (incremental):** pass trusted `repo_root`/cwd/workspace identity into skill/context resolution and (read-only) provider context; keep executable code on L1. Extends L3 and the route context without opening gateway code loading.
- **Option C — full live repo router (mode C):** extend the delegation/route contract with a trusted workspace/repo signal; allow a repo-aware provider to resolve that repo's manifest/config; define a trusted project-code load path for gateway/session/subagent (or explicitly keep the boundary and route code execution to profile plugins); add project-local config/MCP/hook gates and audit.

### 9.3 Draft contract sketch

```python
# DRAFT EXAMPLE — proposed Hermes-core shape; illustrative only.
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class WorkspaceContext:
    repo_root: Path | None          # trusted, resolved git toplevel
    cwd: Path | None
    trusted: bool                   # skills.trusted_project_dirs / project trust
    source: str                     # cli | tui | gateway | cron | subagent | ...

# RouteContext would gain: workspace: WorkspaceContext | None
# route_task(task, config, context=None) -> ROUTE_KEYS dict
#
# The agent-meta provider could then, ONLY when context.trusted and repo_root
# matches a synced agent-meta repo, select that repo's baked manifest/profile
# and tier mapping; otherwise it must fail closed to the profile default or
# DelegationRouteError. It must never read arbitrary untrusted repo code/config.
```

The subagent layer already computes `workdir`, git toplevel and worktrees; the draft reuses those signals rather than inventing new repo discovery. Trust, containment (realpath/`git rev-parse --show-toplevel`), secret scoping and audit are first-class requirements; repo-declared MCP/hooks/code remain explicit consent gates (`untrusted`/`full`, project env, enable lists, isolation host).

### 9.4 Upstream issue/ADR outline

Title proposal: *"RFC: trusted workspace/repo context for delegation providers and project plugins in gateway/session runtimes"*. Body: current `project_plugins_warning` boundary; missing repo signal in `RouteContext`/`route_task`; existing cwd/worktree signals in the subagent layer; L1/L2/L3 model; security model (trust, containment, secret scope, audit); options A/B/C; open questions (project-code signing/allowlist, dashboard/commands W1 rest points, `plugins.isolation: host`, catalog/network install, profile-routes vs repo routes).

---

## 10. Requirements and coverage matrix

FR = functional requirement; NFR = non-functional. Status: ✅ proven in QS (S1–S7); ◑ partial / workaround; ⛔ blocked or core-dependent; 📄 documented/draft only.

| ID | Requirement | Status | Evidence / path |
|---|---|---|---|
| FR-1 | Explicit Hermes provider + capability opt-in, default off, strict booleans | ✅ | S2; §4.1 |
| FR-2 | Managed generation of plugin, 53 role skills, agents, rules, hooks, MCP, context, manifest | ✅ | S2; §6 |
| FR-3 | Hash/marker installer; copy only; no auto-enable/trust/config write | ✅ | S2; §4.1, §7.1 |
| FR-4 | Enable registers skills + delegation provider; explicit backend selection | ✅ | S2b; §4.2 |
| FR-5 | `agent_role` enum routing; ROUTE_KEYS-only output; unknown role fail-closed; default route | ✅ | S2b; §4.2 |
| FR-6 | Real child delegation over agent-meta backend, headless | ✅ | S2c; §1.2 |
| FR-7 | Repo-local interactive project plugin load (`source=project`) in client/TUI | ✅ (client/discovery) | S3/S5; §4.3 L2 |
| FR-8 | Repo-local skills/context load in headless/session via trust + `.hermes/skills` | ✅ (symlink probe) | S6/S7; §4.3 L3, §7.2 |
| FR-9 | Sync renders directly into scanned project-skills roots | ⛔ (workaround ◑) | S6/S7; generator contract §8 (draft) |
| FR-10 | Project code plugin loads in gateway/headless/subagent | ⛔ by design | S4/S5; `project_plugins_warning`; mode C §9 |
| FR-11 | Live repo-aware delegation (repo signal + per-repo backend/config) | ⛔ core gap | S3/S5; §5, §9 (ADR draft) |
| FR-12 | All settings files mapped (project.yaml, rules, hooks, MCP, pipelines, AGENTS.md) | 📄/✅ inventory | §6 |
| FR-13 | MCP/hooks auto-activation from repo | ⛔ trust boundary | §6; explicit gates; mode C |
| NFR-1 | No secrets/tokens in routes, manifests, logs, docs, PR | ✅ | S2b leak check; docs use placeholders |
| NFR-2 | Fail-closed on unknown role/backend/untrusted project | ✅ | S2b/S2c/S4/S5 |
| NFR-3 | Idempotent sync/install/trust; markers + hash; staleness ownership | ◑/📄 | installer marker ✅; project-skills prune/hash draft §8 |
| NFR-4 | QS/PROD separation; isolated HOME/volume; no production key transfer requirement | ✅ | throwaway demo; keyless paths investigated; §11 |
| NFR-5 | Public docs contain no internal hosts/addresses/credentials | ✅ | placeholders; host/IP/account omitted |

---

## 11. Model/access notes from QS (no production dependency)

- The automated E2E used an explicit provider key injected only into the disposable demo HOME via stdin (never printed, chmod 600); no production profile was modified.
- Keyless alternatives were probed and documented honestly: the anonymous Nous guest/free tier (`nous/welcome`) is not minted in the one-shot CLI path (`not logged into Nous Portal`; guest bootstrap is gateway/interactive oriented); the self-hosted Strata endpoint was unreachable from the QS host at test time. OpenCode free/keyless or a dedicated demo key remain options for repeatable QS; none are required for the docs/contract.
- Free models are variable; delegation E2E assertions should target structural evidence (subagent session, tool completion, role route, fail-closed errors) rather than exact child prose.

---

## 12. Open questions

1. **Project-skills render target:** `.hermes/skills`, `.agents/skills`, or both? Copy vs managed symlink vs hardlink; prune/staleness and Windows/FS portability (Stage 1 generator PR).
2. **Rules/pipelines packaging:** individual skill references vs one bundled `agent-meta-context` skill; how much of `references/rules` and pipeline detail enters project skills vs plugin data.
3. **Hooks/MCP activation:** desired Hermes-native trust/activation UX for agent-meta guards and repo MCP servers; what stays agent-meta-CI/CLI vs Hermes hooks/MCP.
4. **Profile-per-repo operations:** naming, HOME/provisioning, tier→model/profile mapping (`delegation.backends.agent-meta.tiers.*`), update/staleness workflow.
5. **Mode C priority:** whether to open the Hermes-core RFC/ADR + upstream issue now (draft in §9) and the acceptable trusted project-code model for gateway/session/subagent.
6. **W1 rest points:** gateway live-load, real dashboard port/cookie origin, `plugins.isolation: host`, catalog/network install, project dashboard API (never imported for project plugins).
7. **Management CLI parity:** should `hermes plugins list/show/enable` resolve and manage `source=project` plugins, or is client-only runtime + docs the intended boundary?

---

## 13. References

- PR [#1787](https://github.com/Popoboxxo/agent-meta/pull/1787): Hermes plugin/provider hardening spec + plan (merged), and stage 1–7 evidence comments S1–S7.
- agent-meta ADR 0016 (Hermes provider target), 0017 (thin plugin / JSON manifest / fail-loud guard), 0018 (fleet speaker boundary), 0019 (model-range routing / abstract tiers), 0020 (plugin install contract).
- `docs/howto/hermes-plugin.md`, `docs/howto/hermes-skill-pack.md`, `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md`, `docs/plans/2026-12-15-hermes-plugin-and-provider-plan.md`, O19 runtime probe/runbook.
- Hermes runtime seams (measured in the demo image): `hermes_cli/plugins_discovery.py` (project scan, `HERMES_ENABLE_PROJECT_PLUGINS`, winner precedence, `plugins.enabled` gate), `hermes_cli/plugins_context.py` (forwarded env allowlist), `gateway/session_local.py` (`project_plugins_warning`, local session staging), `agent/delegation_provider.py` (`ROUTE_KEYS`, `DelegationRouteError`, `route_task`), `agent/delegation_registry.py` (backend resolution/fail-closed), `agent/subagents/{receipts,continuation,resumable}.py` (cwd/workdir/git signals), `hermes_cli/subcommands/skills.py` + `skills.trusted_project_dirs` (project skill trust/scan roots).

*All `DRAFT EXAMPLE` blocks are design illustrations for review; they are not committed or executed product code.*
