# Admin UI & Function Reference

This document provides an exhaustive technical reference for every configuration option and function available within the **Agent Meta Manager**. It serves as the definitive Single Source of Truth for the framework's architecture and is dynamically injected into the Admin UI via the Help System.

---

## 1. Super Admin

### Workspace
<!-- help-id: super_admin-workspace -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Workspace configuration defines the absolute filesystem path where the Agent Meta framework is actively operating. This is critical because it establishes the execution context for all underlying Python scripts, Git operations, and agent file generation processes. If you are running the `admin-server.py` from within a parent repository that integrates `agent-meta` as a submodule, this path must point to the parent repository root. Incorrect workspace paths will result in agents being generated in the wrong directory or `sync.py` failing to find the `.meta-config/project.yaml` file.

### Dashboard
<!-- help-id: super_admin-dashboard -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Super Admin Dashboard is the central command center for the entire framework ecosystem. It provides immediate, high-level telemetry on the health of your agent configurations. Here you can monitor the total number of instantiated agent roles, quickly verify which project instance configuration is currently active, and check the timestamp of the last successful `sync.py` execution. It serves as a rapid diagnostic tool before diving into specific project or framework overrides.

### Viz Dashboard
<!-- help-id: super_admin-viz_dashboard -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Viz Dashboard is an advanced, interactive D3.js visualization suite that maps out your entire agent architecture. It visually represents the inheritance chain (how `3-project` agents override `1-generic` templates) and maps the complex web of delegation paths defined in the Orchestrator. Nodes in the graph can be clicked to reveal individual agent prompts and tools. This visual representation is invaluable for debugging circular dependencies or identifying "orphaned" agents that are never invoked by the Orchestrator.

### Sync
<!-- help-id: super_admin-sync -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Sync function is the beating heart of the framework. Triggering a Sync invokes the `scripts/sync.py` engine, which forcefully compiles all abstract templates into concrete Markdown files ready for LLM consumption. During this process, the engine resolves all PAL (Provider Abstraction Layer) variables, applies project-specific YAML overrides, and strictly validates input/output handoff contracts. This process must be run every time you modify a template, a rule, or a role default to ensure your IDE (like Continue or Copilot) is using the latest agent definitions.

### Live events
<!-- help-id: super_admin-live_events -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Live Events interface provides a real-time, WebSocket-driven telemetry stream of the framework's internal operations. It surfaces standard output (`stdout`) and error logs (`stderr`) directly from background tasks like the `sync.py` compiler and the Viz logger. When agents are actively running and making tool calls, their lifecycle events (spawn, tool execution, termination, handoff) are streamed here. This is your primary debugging console for diagnosing silent failures or infinite loops during agent execution.

---

## 2. Project instance

### General
<!-- help-id: project_instance-general -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The General settings define the core identity and namespace of your current active project. Changing these settings ensures that generic agents behave as if they were custom-built exclusively for your specific codebase.

#### Field: Project name
<!-- help-id: field-project_name -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
**Project Name** defines the human-readable title of your application or repository. This exact string is injected into the context of every single agent's system prompt. For example, if set to "E-Commerce Backend", the developer agent will naturally structure code decisions around backend architecture rather than making assumptions.

#### Field: ID prefix
<!-- help-id: field-id_prefix -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
**ID Prefix** (e.g., `REQ-`, `BUG-`, `TASK-`) is highly critical. It strictly dictates how agents like the `requirements` or `feedback` agent format their output issue IDs. If you integrate with Jira and your project key is `SHOP`, you must set this field to `SHOP-` so all agent-generated artifacts match your ticketing system.

### Providers & Platforms
<!-- help-id: project_instance-providers -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
This critical configuration dictates which AI platforms (e.g., Claude Code, Continue, Gemini, GitHub Copilot) are active targets for generation in this project. You can enable multiple platforms simultaneously if your team uses a mixed IDE environment.

#### Field: Active platforms
<!-- help-id: field-active_platforms -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Check the boxes for the IDE ecosystems you actively use. When you select a provider, the `sync.py` engine will automatically parse the `ai-providers` schema and generate the specific folder structure (e.g., `.claude/agents/` vs `.continue/prompts/`) required by that tool. Deselecting a platform will not delete existing files, it will only prevent future syncs from updating them.

### Provider Deactivation
<!-- help-id: project_instance-deactivation -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Provider Deactivation allows you to cleanly "pause" an AI provider without permanently deleting its configuration. Reactivating a provider unzips the archive and seamlessly restores the exact previous state.

#### Field: Deactivate provider
<!-- help-id: field-deactivate_provider -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Clicking this button automatically compresses the provider's active agent folders into a backup `.zip` archive and completely removes the `.md` files from your workspace. This drastically reduces IDE clutter and indexer overhead (e.g., preventing VSCode from scanning thousands of Markdown files) when you temporarily switch to another IDE.

### Backups
<!-- help-id: project_instance-backups -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Backups interface provides manual and automated snapshotting of your entire agent configuration state.

#### Field: Backup name
<!-- help-id: field-backup_name -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Enter an optional label for your backup snapshot (e.g., `pre-orchestrator-refactor`). When you click 'Create Backup', a timestamped ZIP archive containing your `.meta-config/` and provider folders is generated. This acts as a localized version control system specifically for your AI setup, allowing instant rollbacks if an experimental prompt breaks your agents.

### Roles
<!-- help-id: project_instance-roles -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Roles panel is the most powerful customization tool for a project. It allows you to fundamentally alter the behavior of a `1-generic` agent without modifying the upstream source code.

#### Field: Role patch
<!-- help-id: field-role_patch -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Patch text area expects raw YAML syntax. Patches use a diff-like syntax (append, replace, delete) to surgically inject new Markdown instructions into specific sections of an agent's prompt. For example, you can `append` a paragraph to the `developer` agent's `## Constraints` section to force it to use specific libraries, creating a perfectly tailored `3-project` override.

#### Field: Role active
<!-- help-id: field-role_active -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Toggle whether this specific sub-agent is active in your project. You can completely disable specific agents (e.g., turning off the `ui-ux-designer` for a purely backend API project). Disabled agents are structurally pruned from the Orchestrator's delegation graph during compilation.

### Orchestrator
<!-- help-id: project_instance-orchestrator -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Orchestrator is the apex agent (`orchestrator.md`) responsible for interpreting the user's initial prompt and dynamically delegating work to specialized sub-agents. These settings define its cognitive boundaries.

### Routing
<!-- help-id: project_instance-routing -->
<!-- last-updated: 2027-01-01 -->
<!-- author: Agent Meta Admin -->
The Routing view edits `routing-overrides` in `project.yaml` (Roadmap PR 5.4 / P27). It lists every active role with its effective intents, triggers, addressability, size class, priority, examples and direct-dispatch flag, and marks each field as **Default** (framework value from `config/role-defaults.yaml`) or **Override** (set in the project). Edits stay in the browser until **Save**; the framework defaults are never written to `project.yaml`. **Save** sends `PUT /api/config/project/section`; the server runs the same resolver as `sync.py` and answers HTTP 400 without writing when a value is rejected. A saved change reaches generated files only after a sync (see "Sync required"). Rules and limits are defined in `scripts/lib/routing_manifest.py`; the HTTP routes are defined in `scripts/admin-server.py` (`RoutingService`).

**Source of each statement:** the field limits, codes and grace period below come from `scripts/lib/routing_manifest.py`, `scripts/lib/routing_fragments.py` (fragments and entry kinds) and `scripts/lib/routing_text.py`; the routes and status codes come from `scripts/admin-server.py`; the controls and messages come from `docs/ui/admin-ui.html` (`viewProjectRouting`, `renderSyncHint`, `sourceBadge`, `sourceLabel`).

#### Keys of `routing-overrides`

| Key | Value | Limit | Notes |
|---|---|---|---|
| `format` | `auto` (default), `compact`, `json`, `off` | one of these four | YAML reads an unquoted `off` as `false`, which is rejected; write `"off"`. `off` renders no routing block. |
| `detail-file` | `true` (default), `false` | boolean | A non-boolean is ignored with a WARNING and the save is rejected (HTTP 400). |
| `schema` | `1` | integer, must be `1` | Any other value is the immediate error `routing.unsupported-schema`. |
| `roles.<role>` | mapping of framework role ids | role must exist in `config/role-defaults.yaml` | Unknown role: immediate error `routing.unknown-role` with a "did you mean" hint. Project or skill role: WARNING `routing.no-effect`, the entry is ignored. |
| `resolved-collisions` | list of collision entries `{pair, resolved_by, reason?}` | `resolved_by` one of `accepted`, `not_for`, `priority`; `reason` required for `accepted`, 1–250 characters | Stage 4 (IC-9). A project resolves an own trigger collision pair through this list; `resolved_by` is mandatory in a project (no open entries). Unknown fields, a missing/empty `pair` or an invalid `resolved_by` are the immediate error `routing.invalid-entry` (HTTP 400). The key is new and has **no grace period**. Fields below. |
| `selections.<name>.disable-rules` | list of rule IDs | framework rule id, or `<source>:<id>` for a fragment rule (`extension:<id>`, `skill:<skill-id>:<id>`, `plugin:<plugin-id>:<id>`) | Stage 6a (IC-12/IC-13). Disables rules of a selection; only `disable-rules` is allowed here, every other field is `routing.field-not-allowed`. Unknown selection or unknown rule ID is the immediate error `routing.invalid-entry` (HTTP 400). Disabling a rule that names a role from `security-critical-roles` warns `routing.security-rule-disabled` on every sync (still allowed). See "Fields of `routing-overrides.selections.<name>`". |

#### Fields of `routing-overrides.roles.<role>`

| Field | Value | Limit | Notes |
|---|---|---|---|
| `triggers` | list of keyword strings | 1–12 entries, each 2–60 characters | No leading or trailing whitespace. Forbidden: `\|`, `` ` ``, `<`, `>`, `{`, `}`, `;`, control and format characters, U+2028, U+2029. Ignored for `name_only` roles (NOTE `routing.no-effect`). |
| `examples` | list, or mapping with keys `de` and `en` that each hold a list | at most 3 per language, each 1–160 characters | Same character rules as `triggers`. Any other mapping key is invalid. |
| `not_for` | list of at most 3 cases; each case is a mapping `{when: <text>, delegate_to?: <role or pipeline:<name>>}` | `when` 2–60 characters; `delegate_to` optional | `when` follows the same character rules as `triggers`. Unknown, self or `orchestrator` target: immediate error `routing.unknown-delegate` with a "did you mean" hint. Malformed entry: WARNING `routing.invalid-entry`. A chain that returns to its start for the same case: immediate error `routing.not-for-cycle`. |
| `priority` | whole number | 1–100 | Rendered as `prio:<N>` in the role's routing line. |
| `addressability` | `keyword`, `name_only` | one of these two | `excluded` is valid only for framework roles and is not accepted here. A `keyword` role needs at least one trigger or example. |
| `name_only_reason` | text | 1–250 characters; `;` allowed | Checked for framework entries only: a `name_only` framework role must have it. Overrides are not checked for it. |
| `size_class` | `S`, `M`, `L`, `XL` | one of these four | Read by the model bracket (`model_range`). For `orchestrator` this is the only field with effect. |
| `orchestrator_only` | boolean | `true` or `false` | |
| `intents` | list of intent names | each name must exist in `intents` of `config/routing/manifest.yaml` | Unknown name: WARNING `routing.unknown-intent`. |
| `direct_dispatch` | boolean | `true` only if the framework role defines both operation and condition text | Otherwise WARNING `routing.invalid-entry`; the field is ignored. |

Fields that exist only in `config/role-defaults.yaml` (`parallel`, `direct_dispatch_order`, `direct_dispatch_operation`, `direct_dispatch_condition`) are rejected in overrides with the immediate error `routing.field-not-allowed`. For `orchestrator`, every field except `size_class` is ignored with a WARNING.

#### Fields of `routing-overrides.resolved-collisions[]` (stage 4)

| Field | Required | Value | Notes |
|---|---|---|---|
| `pair` | yes | sorted pair text `<owner>:<trigger> ~ <owner>:<trigger>` (pipeline owner `pipeline:<name>`) | Resolves exactly this one pair. `~` and `:` are key separators only and are never split; an empty or non-string value is `routing.invalid-entry`. |
| `resolved_by` | yes in a project | `accepted`, `not_for`, `priority` | `accepted` needs a non-empty `reason`; `not_for` needs a `not_for` case between the two owners; `priority` needs different priorities of the two roles (pipelines have no priority). Routing data that does not back the named reason reports `routing.collision-baseline`. |
| `reason` | required for `accepted` | text, 1–250 characters | IC-7 text rules as for `triggers`; `;` is allowed here. Any other field is rejected with `routing.invalid-entry`. |

Unknown field, missing `resolved_by`, malformed mapping or non-list value are the immediate error `routing.invalid-entry` (validation code, HTTP 400 on save). A stale entry (no matching collision any more) or a duplicate entry is a WARNING in a project and must be removed. The entry shape is pinned in `config/project-config.schema.json` and validated by `_check_resolved_collisions` in `scripts/lib/routing_manifest.py`; the collision semantics live in `scripts/lib/consistency/routing_collisions.py`.

#### Fields of `routing-overrides.selections.<name>` (stage 6a)

| Field | Required | Value | Notes |
|---|---|---|---|
| `disable-rules` | yes (the only allowed key) | list of rule IDs | A framework rule keeps its manifest ID (`ui`, `database`, `backend`, `security`). A rule contributed by a fragment carries `<source>:<id>` after merging: `extension:billing`, `skill:home-organization:home-org`, `plugin:playwright:e2e`. Unknown selection, unknown ID or a non-list value is the immediate error `routing.invalid-entry` (HTTP 400, sync abort). Rules cannot be added, changed or replaced through this key; fragments and `routing-extensions` add rules, this key only removes them. |
| any other key | — | — | Immediate error `routing.field-not-allowed`. An empty mapping is `routing.invalid-entry` (`expected disable-rules`). |

Disabling a rule that names a security-critical role (`tier-override-policy.security-critical-roles`, currently `security-auditor` and `code-reviewer`) is allowed and reports WARNING `routing.security-rule-disabled` on every sync. The same warning appears when a framework stage loses a `select` whose selection names such a role in the effective, enabled pipeline of the same name (`select: null`, another stage role, a list-form override, or a custom pipeline that replaces the framework pipeline). If the security role is inactive, only `routing.security-role-inactive` is reported instead.

#### Immediate errors and grace period

Each finding is one line `<code>: <source>: <path>: <text>`.

- **Immediate errors** (`violations`): the sync aborts and the save fails with HTTP 400, nothing is written. Codes: `routing.unknown-role`, `routing.field-not-allowed`, `routing.unsupported-schema`, `routing.invalid-entry` for an invalid `format` (also under `provider-overrides.<P>.routing-overrides`), for a non-mapping `routing-overrides` or `roles` value, and for forbidden characters in `quality-pipelines.*.signal_keywords`; `routing.missing-entry` when the framework role or intent file cannot be read. `resolved-collisions` entries are checked by the same resolver (`routing.invalid-entry`). A new collision ERROR of the `admin` surface is refused with HTTP 400 (IC-9, see "Collisions in the Routing view"); token and substring collisions are hints only.
- **Fragment errors (stage 3):** the same codes apply to fragments — `routing.invalid-entry`, `routing.field-not-allowed`, `routing.unsupported-schema`, `routing.unknown-role`. Two more abort a sync and a save: `routing.protected-trigger` in a skill or plugin fragment and `routing.owner-conflict` (two owners for one role). A deprecated `project-roles.<r>.routing_patterns` forms only a WARNING `config.deprecated-key`; both routing forms at once are `routing.invalid-entry`.
- **Grace period** (WARNING, value ignored for now): codes `routing.invalid-entry` (role field values), `routing.unknown-intent`, `routing.deprecated-key`, `routing.no-effect`. A save is rejected with HTTP 400 when it introduces such a finding or changes its value; a stored, unchanged value does not block a save. The message ends with "will become an error".
- **Not blocking:** other WARNINGs (`routing.inactive-role`, `routing.no-surface`, `routing.protected-trigger`, `config.deprecated-key`) and NOTEs (`routing.no-effect` for pattern fields of `name_only` roles).

#### Deprecated keys (grace period)

| Old key | Status | Replacement |
|---|---|---|
| `routing-overrides.pipelines.<name>.signal_keywords` | WARNING `routing.deprecated-key`, no effect | `quality-pipelines.overrides.<name>.signal_keywords`; the warning prints the exact list to copy. |
| `routing-overrides.table-in-orchestrator` | WARNING `routing.deprecated-key`, no effect | Remove the key. |
| `admin-ui.auto-sync-on-save` | WARNING `config.deprecated-key`, no effect; does not block saves | Remove the key. The **Remove** button in the Routing view deletes it. |
| `routing-overrides.roles.<role>.size_class` for a project or skill role | WARNING `routing.no-effect`, no effect | Remove the entry; a project or skill role cannot be overridden yet. |
| `routing.roles.<role>.size_class` | WARNING `config.deprecated-key`, deprecated; the override wins over it | `routing-overrides.roles.<role>.size_class` (read by `_role_size_class` in `scripts/lib/model_resolution.py`). |

#### Sync required hint

After a successful **Save**, after **Remove** of `admin-ui.auto-sync-on-save`, and when the view opens, the hint below the form calls `GET /api/sync/state` (`SyncExecutor.check()`, which runs `sync.py --check`) and shows:

- **Sync required** (`in_sync: false`), with a **Go to sync** button.
- **State unknown: …** (`in_sync: null`) with the reason: `not_generated` ("no sync has run yet"), `config_missing` ("project.yaml is missing"), `timeout` ("the check timed out"), `check_failed` ("the check failed").
- **A sync or check is running; try again shortly.** when the route answers HTTP 409 (sync lock held).
- Nothing when `in_sync: true`.

`GET /api/sync/state` answers HTTP 200 with `in_sync` `true`, `false` or `null`, `reason` and `output`; HTTP 409 with `error: sync_in_progress` when another sync or check holds the lock.

#### Preview

The preview panel renders the routing block of one provider, selected in the **Provider** field. It shows the bytes, lines and `tokens_est` (`bytes/4 (proxy)`), the violations and warnings, and the collision findings of the stage-4 check (IC-9, surface `admin`).

- **Draft preview** (what the view uses while editing): `POST /api/routing/preview` with `{"provider": "<name>", "sections": {"routing-overrides": {...}}}`. Only `routing-overrides`, `routing-extensions` and `quality-pipelines` (`RoutingService.DRAFT_SECTIONS`) are accepted in `sections`; any other section, a non-object `sections`, a non-object `routing-overrides` or a non-object `routing-extensions` answers HTTP 400. Nothing is written. The view refreshes it 400 ms after each edit.
- **Stored preview**: `GET /api/routing/preview?provider=<name>` renders the saved config. A missing `provider` answers HTTP 400.
- Response (both): `provider`, `format`, `block`, `violations`, `warnings`, `bytes`, `lines`, `tokens_est`, `token_basis`, `lint[]` (`severity`, `check`, `message`), `collisions[]` (`pair`, `rule`, `left`, `right`, `severity`, `resolvable_by`). `lint` carries the collision findings of `project_collision_findings(..., surface="admin")` (`routing.collision`, `routing.collision-baseline`); `collisions` carries the hints described under Model. When `violations` is not empty the view shows no block.

#### Model

`GET /api/routing/model` returns the effective model (HTTP 400 `bad_request` on a `SyncError`): `format`, `detail-file`, `roles` (per role: `addressability`, `intents`, `triggers`, `size_class`, `priority`, `direct_dispatch`, `orchestrator_only`, `parallel`, `examples`, `description`, `framework_patterns`, `direct_dispatch_available`), `pipelines`, `source` (per field `default` or `override`, keys `format`, `detail-file`, `roles.<role>.<field>`, `pipelines.<name>.signal_keywords`), `sources` (resolver origin per field, keys `<role>.<field>`), `overrides`, `violations`, `warnings`, `notes`, `collisions`, `selections` (effective selections with merged rules, each rule carrying `source`; fragment rules carry the prefixed `id`), `path_groups` (group name → list of patterns), `selection_users` (selection name → list of pipeline stage paths using it, framework and project stages alike), `active_roles` (sorted active targets). `framework_patterns` is true when the framework role has its own triggers or examples; `direct_dispatch_available` is true when the framework defines operation and condition text. `source` stays the coarse switch (`default`/`override`); the exact origin of a role field sits in `sources`.

`collisions[]` (stage 4, IC-9/IC-11) lists every collision hint of the project scope (`collision_hints` in `scripts/lib/consistency/routing_collisions.py`, scoped to active targets, pairs of pure framework stock omitted, same evaluation as lint and write guard), sorted by severity then pair:

| Field | Value |
|---|---|
| `pair` | sorted pair text `<owner>:<trigger> ~ <owner>:<trigger>` (pipeline as `pipeline:<name>`) |
| `rule` | `exact`, `token` or `substring` |
| `left`, `right` | two-item lists `[owner, trigger]` |
| `severity` | highest finding of the same check on the `admin` surface: `ERROR` for an unbacked entry or an unbaselined `exact` pair, `WARNING` for token/substring pairs, `INFO` when an entry resolves the pair (stale or duplicate entries are reported only in `lint`, not in `collisions[]`, because collision hints come from pairs) |
| `resolvable_by` | first data-backed resolution kind of `not_for`, `priority`, else `accepted` |

A pair without an entry has `severity` `ERROR` for `exact` and `WARNING` for `token`/`substring` (IC-9 admin column).

#### Selection check (`POST /api/routing/select`) and Selections panel (stage 6a)

`POST /api/routing/select` evaluates one selection over file paths without writing anything (`RoutingService.select`,
`scripts/admin-server.py` `_route_post_routing_select`; stage 8a replaces the route with `POST /api/routing/explain`).
Request body: a JSON object with only these keys (`SELECT_INPUT_KEYS`):

| Key | Type | Meaning |
|---|---|---|
| `selection` | non-empty string | Name of an existing selection (e.g. `review`). |
| `files` | list of strings | Changed paths; defaults to `[]`. An empty list matches no rule with `paths`/`path-groups`. |
| `size` | optional string | Task size; default `M` in the evaluator. |
| `complexity` | optional string | Complexity class; default `C2` in the evaluator. |

Unknown keys (including `task`), wrong types, an unknown selection or an invalid project configuration answer HTTP 400
and never write. Response (HTTP 200) is the exact `select_specialists` result: `{"roles": [...], "inactive": [...],
"undecided": [...], "reasons": {role: rule-id}, "complexity": null}` — active roles with security roles first,
matched-but-inactive roles, rule IDs with a `when` condition for the LLM, the selecting rule per role, and the effective
complexity (`null` while only `pick: all` exists).

The Routing view renders a **Selections** panel below the role table (`viewProjectRouting` in `docs/ui/admin-ui.html`):
per selection a table with the columns **Rule**, **Source**, **Condition**, **Roles** (inactive roles marked
`<role> (inactive)`) and **Users** (from `model.selection_users`), then a textarea labelled **Files, one per line** and
the button **Check selection**. The button posts `{selection, files}` to `/api/routing/select` and writes the answer
(`Roles`, `Inactive`, `Undecided`, `Reasons`, `Complexity`) into a `role="status"` area. Labels are linked with
`for`, the panel uses no `innerHTML`.

#### Origin per field (`model.sources`)

Since stage 3 the routing data is merged from owners, plugins, the project extension and overrides (see
`scripts/lib/routing_fragments.py`, `scripts/lib/routing_manifest.py`). `sources["<role>.<field>"]` names the contributors:
`framework`, `project`, `skill:<id>`, `plugin:<id>`, `extension` and `override`; several contributors to `triggers` are joined
with `, ` in merge order (owner, plugins by id, extension, override).

The Routing view renders that as a text badge per role field (`sourceBadge(name, key)` / `sourceLabel(name, key)` in
`docs/ui/admin-ui.html`, no `innerHTML`):

| `model.sources` value | Badge |
|---|---|
| entry missing | `Default` |
| `override` | `Override` |
| `framework` | `Framework` |
| `framework, plugin:playwright` | `Framework + plugin playwright` |
| `skill:home-organization` | `skill home-organization` |
| `project` | `Project` |
| `framework, extension` | `Framework + extension` |

Each `part` is split at the first `:`; a part without an id only gets its first letter capitalised. Global fields
(`format`, `detail-file`) keep the plain `Default` / `Override` label. The coarse `source` map (`default` / `override`) is
unchanged.

#### Section `routing-extensions`

`routing-extensions` is a project-writable section of `project.yaml` (`PROJECT_WRITABLE_SECTIONS`): a project routing
fragment with `schema: 1` and at least one of `roles`, `selections` or `path-groups` (`complexity` stays rejected until
stage 6c). `roles` holds 1–12 triggers of 2–60 characters per role; the role may be a framework, project or skill role.
`selections` adds rules to an existing selection (only `rules` allowed there) or defines a new selection (`pick: all`
required; `pick: one` is rejected until stage 6b). `path-groups` appends patterns to an existing framework group
(`sensitive`, `delivery`, `contract`): 1–10 patterns per group and fragment, at most 25 per group in total; new group
names are rejected in this stage (`routing.invalid-entry`). Every rule follows the selection limits (ID
`[a-z0-9][a-z0-9-]*`, 1–10 `paths`, 1–5 roles excluding `orchestrator`, at least one condition; at most 20 rules per
selection and source). A rule contributed by this section is stored in the model with the prefixed ID
`extension:<id>` (so `disable-rules` uses that ID). `PUT /api/config/project/section` with
`section: "routing-extensions"` writes it through `_locked_project_config()`. Before any write it is validated twice:
the routing guard (`_guard_routing_overrides_write`, resolver codes `routing.*`) and the project-config schema
(`config/project-config.schema.json`, `additionalProperties: false`). An invalid extension answers HTTP 400 and leaves
`project.yaml` byte-unchanged.

```yaml
# .meta-config/project.yaml
routing-extensions:
  schema: 1
  roles:
    tester:
      triggers: [Regressionslauf]
  selections:
    review:
      rules:
        - id: billing
          paths: ["src/billing/**"]
          roles: [billing-expert]
    papers:
      pick: all
      rules:
        - id: x-docs
          paths: ["docs/**"]
          roles: [documenter]
  path-groups:
    sensitive:
      - "**/billing/keys/**"
```

- **Removing a used project selection (HTTP 409 `in_use`, AC-61/62):** if a save removes a selection that exists only
  in `routing-extensions` and a pipeline still uses it, the write is refused with HTTP 409, `error: "in_use"` and a
  `used_by` list naming every user, e.g.
  `["quality-pipelines.custom-pipelines.own.stages.s", "quality-pipelines.overrides.bugfix.stages.review"]`.
  Framework pipelines appear as `quality_pipelines.<name>.stages.<id>`. The check runs inside the project write lock
  before writing (`_guard_routing_selection_removal`, `selection_users` in `scripts/lib/routing_selection.py`) and
  leaves the file unchanged. Dropping an extension block of a framework selection is not a removal because the framework
  selection still exists.
- Accepted in the draft preview (`POST /api/routing/preview`, `sections.routing-extensions`): `RoutingService.DRAFT_SECTIONS`
  is `("routing-overrides", "routing-extensions", "quality-pipelines")`.
- Protected triggers in `routing-extensions` are allowed and reported as WARNING `routing.protected-trigger`.
- The Routing view has no dedicated input form for `routing-extensions` yet (planned for stage 8b); the section is
  written in YAML until then, and a role that receives triggers from it names `extension` in its badge.
- Selection warnings on sync: `routing.selection-size` (WARNING) when a `pick: all` selection names more than eight
  different active roles after merging; `routing.security-rule-disabled` (WARNING) when a security rule is disabled or a
  stage loses its selection; `routing.security-role-inactive` (WARNING) when an active pipeline uses a selection that
  names an inactive security role (the stage role takes over; other inactive roles are INFO `routing.inactive-role`);
  `routing.budget` (WARNING) when the generated `_selections.md` exceeds 6,000 bytes. The old
  `config/routing/reviewers.yaml` is gone: the manifest's `selections` and `path-groups` replaced it, and the sync
  generates `_selections.md` next to the pipeline detail files (variable `SELECTIONS_PATH`).

#### Write guard `_guard_routing_overrides_write`

`_guard_routing_overrides_write(existing, candidate)` runs whenever one of `routing-overrides`, `routing-extensions` or
`project-roles` changes — on the partial-section route (`_write_project_section`) and on the full-document save
(`PUT /api/config/project`) — and never for an unchanged section (`repr()` comparison, so a type change counts).

1. It resolves the old and the new config to a routing model (`RoutingService._resolve`).
2. Every resolver error that is new, or whose value at its path changed, rejects the save with HTTP 400
   (`invalid '<section>': <code>: ...`). Stored errors that already existed at an unchanged path do not block a save.
3. Every ERROR of the IC-9 collision check on the `admin` surface that the new effective model introduces rejects the
   save with HTTP 400 (`invalid '<section>': <message>`; a detail line names the offending pairs). The check runs
   `project_collision_findings(..., surface="admin")` on the effective model scoped to active targets, with framework
   stock by text, and covers framework, owners, plugins, extension and overrides. Unbaselined `exact` collisions are
   ERROR (HTTP 400), `token` and `substring` are WARNING hints (save succeeds); stale/duplicate project entries are
   WARNING; a missing `resolved_by` or an unbacked `resolved_by` in a project entry is ERROR. ERRORs that already
   existed in the stored state do not block a save. The pre-stage-4 exact-overlap shortcut
   (`_routing_overlap_findings`) is gone.

4. If the candidate removes a selection that exists only in `routing-extensions` while a pipeline stage still selects it,
   the save is refused with HTTP 409 `error: "in_use"` and a `used_by` list of the stage paths (see Section
   `routing-extensions`).

The plugin overlay write path has its own guard (`_guard_plugin_overlay_write`): a project catalog overlay
(`.meta-config/plugin-catalog.yaml` or inline `plugin-catalog:`) may set `routing` only for its own plugins — for a
framework plugin id the save answers HTTP 400 `PLUGIN_OVERRIDE_FORBIDDEN` and points to `routing-overrides`.

#### Collisions in the Routing view (stage 4)

The Routing view renders a collision box per role row (`collisionBox(name)` in `docs/ui/admin-ui.html`). It lists every
`model.collisions` hint whose `left[0]` or `right[0]` is that role (a pair is shown at both owners) as
`<rule>: overlaps <other-owner> ("<other-trigger>")`:

- **Accept overlap** opens the reason dialog `Accept overlap — <pair>` with a required **Reason** field (label linked,
  empty text keeps the dialog open) and adds `{pair, resolved_by: "accepted", reason}` to the draft
  `routing-overrides.resolved-collisions`.
- **Withdraw** (shown when an entry for the pair exists in the draft) removes that entry from the draft; when the list
  empties the key is deleted. A withdrawal is only savable together with a trigger change: while the trigger conflict
  itself still exists, removing the entry reopens the ERROR collision and **Save** answers HTTP 400
  (`invalid 'routing-overrides': exact collision …`) — the write guard refuses a newly open ERROR instead of storing it.
  For an exact pair (`rule: exact`) the button is therefore semantically disabled (`aria-disabled="true"`, still
  focusable) and carries a visible and assistive hint (`Change a trigger first to withdraw.`, linked via
  `aria-describedby` and `title`); a click or Enter does nothing (no `setResolved`, no dialog, no save) — IC-9, F3,
  AC-32: no control that creates a value the save guard inevitably rejects. For other rules (`token`/`substring`)
  Withdraw stays operable.
- Both buttons carry an accessible name (`Accept overlap — <pair>` / `Withdraw acceptance — <pair>`), are reachable by
  keyboard (Accept is operable; Withdraw for exact pairs is `aria-disabled`), and focus returns to the button of the
  same owner and collision after the dialog and after a withdrawal (`focusControl`); the DOM id carries the owner,
  so the same pair has one distinct id per owner box.
- Edits stay in the browser draft until **Save**; the server's write guard then accepts or rejects with HTTP 400 (see
  above). Only pairs with a project trigger appear — pure framework-stock pairs stay silent in the project scope.
- There is no `innerHTML` in this view; the box is built with `el(...)`.

Rules, severities and the framework baseline are documented in `docs/guides/framework-reference.md`, section 7
"Kollisionen lesen und lösen".

#### Reset and Remove

- **Reset** next to `format`, `detail-file` and each role field removes that one key from the draft; the framework default applies after the next save.
- **Reset to default** in a role row removes the whole `routing-overrides.roles.<role>` entry from the draft.
- **Remove** appears next to a finding only for dead or rejected keys (codes `routing.deprecated-key`, `config.deprecated-key`, `routing.no-effect`, `routing.inactive-role`, `routing.field-not-allowed`, `routing.unknown-role`, `routing.invalid-entry`, `routing.unknown-intent`, `routing.unsupported-schema`). It removes the key from the draft; for `admin-ui.auto-sync-on-save` it saves `admin-ui` without that key instead.

#### Removed controls

The Routing view has no **Auto-sync on save** switch and no **Table in orchestrator** switch. Their keys are only reported (see the table above).

#### Field: Routing mode
<!-- help-id: field-routing_mode -->
<!-- last-updated: 2026-07-23 -->
<!-- author: Agent Meta Admin -->
Selects the Orchestrator's routing behavior (`orchestrator.mode` in `project.yaml`). `strict` (default) makes the orchestrator mandatory — every dev task is routed through it, no user override. `advisory` still recommends the orchestrator but allows the user to bypass it. `main-chat` removes the orchestrator subagent entirely — the main chat acts as router and worker itself. This field takes precedence over the deprecated `enabled`/`strict` booleans; if left unset, `sync.py` derives it from those legacy fields (`enabled=true` + `strict=true` → `strict`), which matches the framework default.

#### Field: Maximum delegation depth
<!-- help-id: field-maximum_delegation_depth -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
This integer value restricts how deep the sub-agent chain can go (e.g., Orchestrator -> Developer -> Tester -> BugFixer = Depth 3). This is an essential failsafe to prevent infinite looping sub-agents and runaway API costs. A standard setting is 3.

#### Field: Execution mode
<!-- help-id: field-execution_mode -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Defines whether the Orchestrator runs sub-agents `synchronously` (one after another, blocking) or `asynchronously` (spawning multiple agents in parallel). Asynchronous mode drastically speeds up tasks like multi-file code reviews, but requires an IDE that natively supports parallel sub-agent threading (like Continue).

#### Field: Fallback strategy
<!-- help-id: field-fallback_strategy -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Defines what the Orchestrator should do if a user requests a task but no specialized sub-agent is available (or they are all disabled). `graceful_decline` forces the Orchestrator to reject the task. `generic_attempt` allows the Orchestrator to try and solve the problem itself using its baseline coding tools.

### Local Model Routing and Spawn Limits (D1–D11)
<!-- help-id: project_instance-local_model_routing -->
<!-- last-updated: 2026-12-27 -->
<!-- author: Agent Meta Admin -->
The Orchestrator view edits the local model routing keys (`SPEC-local-model-routing`, D1–D11): a provider-scoped local pool, local security opt-in, default-deny dynamic local delegation (including the D10 runtime-instruction switch) and the delegation granularity/spawn-limit fields. Only explicitly set keys are written; empty selects/inputs omit the key and an empty nested block is deleted, while unknown keys are preserved by the clone-on-load pattern. Writes are validated by the server-side pre-write guard (the same `_validate_model_routing` / `_validate_delegation` / `_validate_max_parallel_agents` functions as CLI sync); a refusal returns HTTP 400 and leaves `project.yaml` byte-unchanged. Explicit JSON `null` values are valid where the schema allows them.

#### Field: Local routing checkboxes (General and Provider Overrides)
<!-- help-id: field-local_routing_checkboxes -->
<!-- last-updated: 2026-12-27 -->
<!-- author: Agent Meta Admin -->
The **General** panel has checkboxes **Ignore local models** (`orchestrator.ignore-local`, default `false`) and **Allow local models for security roles** (`orchestrator.allow-local-for-security`, default `false`; opt-in for security-critical roles on every local path, otherwise resolution stays fail-closed). The **Provider Overrides** panel repeats both checkboxes per provider (provider value wins per key) and adds **Local workers** (`orchestrator.provider-overrides.<P>.local-workers`, default `false`). `local-workers` exists in the provider scope only — there is no global checkbox — and enables the static local-worker resolution path for worker roles (never for the orchestrator).

#### Field: Local models collector (Provider Overrides only)
<!-- help-id: field-local_models -->
<!-- last-updated: 2026-12-27 -->
<!-- author: Agent Meta Admin -->
**Local models** (`orchestrator.provider-overrides.<P>.local-models`) uses the same row editor as **Free models** and **Preferred models**: each entry is a `model` id with an optional `best_for` one-line hint (max 120 characters). It is provider-scoped only (there is no global/General editor) and a non-empty list replaces the provider's local pool wholly; the registry seed is empty, so a provider without a `local-models` list has no local models. Removing every row removes the key (`entries.length ? entries : ""`).

#### Field: Local delegation (General and Provider Overrides)
<!-- help-id: field-local_delegation -->
<!-- last-updated: 2026-12-27 -->
<!-- author: Agent Meta Admin -->
**Local delegation** edits the optional `orchestrator.local-delegation` object (and the per-provider `orchestrator.provider-overrides.<P>.local-delegation` counterpart). The dynamic local delegation policy is default-deny: `mode` (`""/off/allowlist/all-workers`, default `off`), `allowed-roles` (role checkboxes fed by `/api/roles` when available, otherwise a comma-separated text input; empty removes the key), `max-task-size` (`""/S/M`, empty = unset), `on-zero-write` and `runtime-instructions` (D10). In the **General** panel an empty select means "unset → resolver default"; in the **Provider Overrides** panel an empty select means "inherit the global value per key" and only explicit non-empty selections are written, so a provider block never silently overrides global defaults. When every field of the block is unset the whole `local-delegation` object is deleted (and an empty provider entry is pruned).
- **On zero write** (`on-zero-write`, D9): `""/block/escalate`. Empty = unset in General (resolver default `block`) or inherit global per key in Provider Overrides; `block` stops and reports to `main_chat`, `escalate` allows at most one non-local external dispatch. Invalid values (including explicit `null`) are rejected with `local-delegation.on-zero-write-invalid`.
- **Runtime local instructions** (`runtime-instructions`, D10): select `""/true/false`, written as a real JSON boolean (`true`/`false`, never a string). On load, a stored boolean `true`/`false` maps to `"true"`/`"false"` and an absent key to `""`. In General, empty = unset → resolver default `true` (runtime local-delegation instructions are on by default); in Provider Overrides, empty = inherit the global value per key (absent in both scopes → `true`). A value that is not a literal boolean is rejected with `local-delegation.runtime-instructions-invalid` (HTTP 400) and the resolver fails closed to `false`.
- **Local max files** (`orchestrator.delegation.local-max-files`): edited in the **Delegation** panel, not in the `local-delegation` block. The input is an integer ≥1 with placeholder `1` (the D9 default: one file per local dispatch; an explicit `2` remains valid). Empty input removes the key (unset → default `1`).

#### Field: Delegation granularity
<!-- help-id: field-delegation_granularity -->
<!-- last-updated: 2026-12-27 -->
<!-- author: Agent Meta Admin -->
The **Delegation** panel edits `orchestrator.delegation` and preserves unknown keys:
- **Task size S / M / L / XL**: `task-sizes` upper file-count bounds. Inputs show the defaults as placeholders (`2`, `8`, `20`, `unlimited` for XL = `null`); empty input removes the key (unset → default) and integers must be ≥1.
- **Max files per dispatch** (`max-files-per-dispatch`): optional integer ≥1; empty = unset (`null`, off).
- **Local max files** (`local-max-files`): integer ≥1, placeholder `1` (see above).
When all delegation fields are unset the empty `delegation` object is removed.

#### Field: Spawn limits (Delegation panel, global only)
<!-- help-id: field-spawn_limits -->
<!-- last-updated: 2026-12-27 -->
<!-- author: Agent Meta Admin -->
The **Delegation** panel adds a **Spawn limits** section for `orchestrator.delegation.spawn-limits` (D11). It is global project scope only — the Provider Overrides panel has no spawn-limits editor and `spawn-limits` is not accepted under `provider-overrides`. There is one row per class in `SPAWN_LIMIT_CLASSES`: `local`, `free`, `preferred`, `nano`, `fast`, `balanced`, `powerful`, `max`, `ultra`, each with two controls, `max-parallel` and `max-total`.

Each control is three-state:
- empty input + unchecked checkbox → key omitted (unset → built-in default, shown as the placeholder);
- positive integer → JSON integer (`≥1`);
- checkbox checked → explicit JSON `null` (the adjacent input is disabled and ignored).

The `null` labels and help distinguish the two meanings: **max-total** checkbox `unlimited` (explicit `null` = unlimited/disabled) and **max-parallel** checkbox `no class cap (use global ceiling)` (explicit `null` = no class cap; the effective value is the global `max-parallel-agents`, **not** unlimited). Default-matrix placeholders are `local 1/1`, `free 4/unlimited`, `preferred 3/4`, `nano 4/unlimited`, `fast 4/unlimited`, `balanced 3/4`, `powerful 1/2`, `max 1/1`, `ultra 1/1`. Missing class/key → built-in default; explicit `null` never silently resets to the default. Effective `max-parallel = min(effective global max-parallel-agents, class cap)`; a configured class cap above the global ceiling is valid and accepted, but effectively clamped (consistency WARNING `delegation.spawn-limits.clamped`). Only changed/explicit keys are written, an empty `spawn-limits` object is deleted, and unknown keys/classes are preserved. Validation rejects malformed values with `delegation.spawn-limits.invalid`, `delegation.spawn-limits.max-parallel-invalid` and `delegation.spawn-limits.max-total-invalid` (HTTP 400 in the pre-write guard).

The top-level `max-parallel-agents` key has no admin editor in this view (unchanged); its pre-write guard still validates the base config and rejects present values outside `1..5` or non-integer/boolean values with `max-parallel-agents.invalid` (HTTP 400; absent, valid `1..5` and explicit `null` are accepted).

#### Field: Model source allowlist (General and Provider Overrides)
<!-- help-id: field-model_source_allowlist -->
<!-- last-updated: 2026-12-31 -->
<!-- author: Agent Meta Admin -->
The **General** panel adds an **Allowed sources** checkbox group for `orchestrator.allowed-sources` with the four source tokens `tiers`, `free`, `preferred`, `local` (canonical order). None checked means the key is omitted = unrestricted; any checked box writes the array in canonical order and never an empty array (modes: `[local]` local-only, `[free]` free-only, `[local, free]` local+free, `[tiers]` tiers-only). The **Apply allowlist to orchestrator** checkbox edits `orchestrator.apply-to-orchestrator` (checked = `true`, unchecked = key deleted); its default is off, so the allowlist applies to workers/pools only unless enabled. In the **Provider Overrides** panel the same controls edit `orchestrator.provider-overrides.<P>.allowed-sources` and `orchestrator.provider-overrides.<P>.apply-to-orchestrator` per provider: none checked / unchecked removes the key, i.e. the provider inherits the global list or `apply-to-orchestrator` value per key; a checked provider list replaces the global list wholly (no merge; an explicit stored `null` shows as none checked and is not rewritten unless toggled). Unknown keys survive the clone-on-load round-trip.

Writes are checked by the server pre-write guard (the same `_validate_model_routing` as CLI sync); invalid values return HTTP 400 and leave `project.yaml` byte-unchanged with the validation codes `allowed-sources.invalid`, `allowed-sources.empty`, `allowed-sources.unknown-source`, `allowed-sources.flag-type`, `allowed-sources.ignore-conflict`, `allowed-sources.local-workers-conflict` and `allowed-sources.override-all-conflict`.

### Repo Containment
<!-- help-id: project_instance-repo_containment -->
<!-- last-updated: 2026-09-12 -->
<!-- author: Agent Meta Admin -->
Repo Containment ("prison mode") confines agent **write** access to the project root — the directory containing `.meta-config/` (in the submodule layout this is *not* the Git toplevel). It is enabled by default and is the only master switch (`repo_containment.enabled`); the pre-tool-use hook reads it at runtime, and the optional tmp-sink provides one sanctioned scratch exception. Because the hook runs at PreToolUse on providers with a verified `hook_protocol`, this is a convention boundary against accidental misuse, not an OS sandbox.

#### Field: Path
<!-- help-id: field-path -->
<!-- last-updated: 2026-09-12 -->
<!-- author: Agent Meta Admin -->
The relative path of the scratch tmp-sink, resolved against the repo root (default: `.tmp`). It must stay relative and must not contain `..` segments; the Admin UI validates this client-side and the sync-time validator rejects an unsafe path before anything is generated. When the sink is disabled, containment stays strictly root-only.

#### Field: Gitignore
<!-- help-id: field-gitignore -->
<!-- last-updated: 2026-09-12 -->
<!-- author: Agent Meta Admin -->
When enabled, the framework adds the scratch directory to the agent-meta managed `.gitignore` block and writes a self-ignoring `<path>/.gitignore` fallback, so scratch contents never enter the repository state.

#### Field: Cleanup
<!-- help-id: field-cleanup -->
<!-- last-updated: 2026-09-12 -->
<!-- author: Agent Meta Admin -->
How the scratch directory is pruned. `manual` (default) never deletes contents automatically. `on-sync` is a destructive opt-in: the directory contents are pruned on every sync run, so only choose it when the scratch data is truly disposable.

### Artifacts
<!-- help-id: project_instance-artifact_locations -->
<!-- last-updated: 2026-11-17 -->
<!-- author: Agent Meta Admin -->
The consolidated `artifact-locations` matrix (issue #1186). Each artifact class has one editable row keyed by its `artifact.id`, with a relative `path`, a `mode` (`files`, `inline`, `off`), a `git` treatment (`tracked`, `ignored`) and an optional `naming` pattern. Per-class values override the selected `preset`; the master `enabled` switch falls back to the legacy behaviour when off. The `legacy[]` and `unmanaged[]` lists are framework-declared and shown read-only — they cannot be edited here. The preview ("where each role writes") is fed exclusively by `sync.py --status-artifacts --json` (exposed as `/api/status-artifacts` or embedded as `window.__ARTIFACT_STATUS_JSON__`); the browser never re-resolves artifact locations. Writes are validated by the admin server before they reach `project.yaml`.

### Subagent Permissions
<!-- help-id: project_instance-subagent_permissions -->
<!-- last-updated: 2026-09-12 -->
<!-- author: Agent Meta Admin -->
Configures the `subagent_permissions` policy for this project. `mode` is one of `strict`, `warn` or `off` (framework default: `off` — zero behaviour change). `strict` rejects subagent dispatches for roles whose resolved template declares no explicit allow/deny `tools:` list and requires every subagent result to follow the structured `STATUS`/`RESULT`/`ARTIFACTS` format (one retry, then escalation). `warn` reports violations in the delegating agent's own report but never blocks. Resolution order is provider override (`provider-overrides.<Provider>.mode`) > project value (`mode`) > framework default. The policy is prompt-based on every provider — there is no runtime dispatch gate. Note: YAML 1.1 parses an unquoted `off`/`on`/`yes`/`no` as a boolean, which normalizes to `off` (safe side); keep mode values quoted.

### Git
<!-- help-id: project_instance-git -->
<!-- last-updated: 2026-09-12 -->
<!-- author: Agent Meta Admin -->
Repository and branch conventions surfaced in the `git` section of `project.yaml`. `platform` (`GitHub`, `GitLab`, `Gitea`, `Codeberg`), `remote-url` and `main-branch` are the canonical source for the generated `{{GIT_PLATFORM}}`, `{{GIT_REMOTE_URL}}` and `{{GIT_MAIN_BRANCH}}` variables — an explicit `variables.GIT_*` entry in `project.yaml` still wins over this section. `branch-prefixes` (`feat`, `fix`, `chore`) are stored and displayed only; the branch-guard enforcement wiring is a follow-up issue and the historic `feat/ fix/ chore/` prefixes in `branch-guard.md` remain unchanged.

#### Field: Merge policy
<!-- help-id: field-git-merge-policy -->
<!-- last-updated: 2026-12-15 -->
<!-- author: Agent Meta Admin -->
Merge authority for agent merges to `main` (issue #783, `git.merge-policy`). `manual` (framework default) = only the human merges (agent merges are denied); `agent-allowed` = the `git` role merges an approved PR under DC-8. Leave the field unset to keep the key out of `project.yaml` (the resolver falls back to the framework default). Resolution order: provider override > project value > framework default.

#### Field: Merge enforcement
<!-- help-id: field-git-merge-enforcement -->
<!-- last-updated: 2026-12-15 -->
<!-- author: Agent Meta Admin -->
Merge gate enforcement (issue #783, `git.merge-enforcement`). `off` (framework default) = documentation only (today's behaviour); `warn` = agent merges are reported; `deny` = the orchestrator guard blocks agent merge commands. The incompatible combinations `agent-allowed` + `warn` and `agent-allowed` + `deny` are rejected with HTTP 400 before anything is written. Leave the field unset to keep the key out of `project.yaml`.

#### Field: Merge policy provider override
<!-- help-id: field-git-merge-policy-provider-override -->
<!-- last-updated: 2026-12-15 -->
<!-- author: Agent Meta Admin -->
Per-provider override of the merge authority (`git.provider-overrides.<provider>.merge-policy`, issue #783). Precedence: provider override > project > default. Leave a provider at “(inherit project value)” to use the project value above; an empty override is never written to `project.yaml`.

### Auto-Commit
<!-- help-id: project_instance-auto_commit -->
<!-- last-updated: 2026-11-22 -->
<!-- author: Agent Meta Admin -->
Controls the opt-in tiered commit authority for write-capable agents (issue #694). `off` (default) keeps today's behaviour where only the dedicated `git` role commits. `suggest` has agents propose a commit message in their own report but never run git. `auto` lets agents commit directly when any selected trigger (`task-boundary`, `per-edit`, `context-pressure`, `file-count-threshold`, `custom`) fires — any one is enough (OR). `custom` hands the entire decision to `custom_script` and ignores the built-in triggers. `file_count_threshold` (default 5) is only read for the `file-count-threshold` trigger. `secret_scan_mode` (issue #1482; `commit` | `manual` | `off`, default `manual`) controls the built-in secret scan: `commit` installs a managed Git pre-commit hook that runs `python3 scripts/sync.py --scan-staged` and aborts the commit on a finding; `manual` runs nothing automatically and names the command in the agent prose; `off` renders that no scan runs. The legacy `secret_scan` boolean is migrated on save (`true` → `commit`, `false` → `off`). A `custom` mode, or `custom` among the triggers, requires `custom_script`.

`authority_overrides` (issue #1181) is a YAML-only field: edit it directly in `project.yaml`, not in this panel. Each entry is an object with `authority: direct` and a mandatory `acknowledge_full_shell: true`; the scalar shorthand (`documenter: direct`) is invalid. A grant escalates a write-capable role (`delegate`/`notify`) to `direct` and renders a full `Bash` permission. The panel has no field editor for this key yet (finding F-2), but saving the auto-commit section preserves unknown keys, so a grant set in YAML survives a round-trip through the UI. A grant on a role that is not active is reported by `sync.py --validate` as ``config-audit [INFO] auto_commit: auto_commit.authority_overrides.<role>: grant ignored — role is not active (not listed in `roles:` or dropped by the active set)`` — an INFO line with no exit-code effect.

### Project Context Injection
<!-- help-id: project_instance-project_context_injection -->
<!-- last-updated: 2026-11-17 -->
<!-- author: Agent Meta Admin -->
Configures the optional `project-context-injection` section of `project.yaml` (issue #1187): per-role control over whether the `{{PROJECT_CONTEXT}}` paragraph is embedded into generated role prompts. `mode` is one of `all` (default — byte-identical to the previous behaviour for every role), `core+orchestrator`, `core+whitelist` or `core` (embed nothing). `whitelist` is a unique list of lowercase role slugs consulted only under `core+whitelist`. `orchestrator` (`inherit`, `include`, `exclude`) refines the orchestrator set; `exclude` wins over the mode. `orchestrator-roles` overrides the derived orchestrator set: **omitting the key** means default derivation (the active provider's orchestrator ∪ primary-role set), while an **explicit empty list** means no orchestrator role. `pointer-language` (`en`, `de`, `project`) selects the read-first pointer language; `project` derives it from `COMMUNICATION_LANGUAGE` and falls back to `en` for unknown values. `pointer-text` is an optional override: a single line, at least one character, containing exactly one `{context_file}` token. Leave `pointer-text` empty to use the language default. The Admin UI writes this whole section through `PUT /api/config/project/section` and shows a read-only effect preview — the server is authoritative for the effective result.

### Commit Trailers
<!-- help-id: project_instance-commit -->
<!-- last-updated: 2026-11-15 -->
<!-- author: Agent Meta Admin -->
Edits `commit.trailers` in `project.yaml`: git trailers that agents append to every commit message. One trailer per line in the form `Token: value` (e.g. `Co-Authored-By: Name <mail@example.com>`); duplicates and malformed lines are rejected with HTTP 400 before anything is written. A `Co-Authored-By` trailer without an email address is accepted but warned about at sync time. Never put secrets in trailers — they end up in the git history.

### Release Checklist
<!-- help-id: project_instance-release_checklist -->
<!-- last-updated: 2026-11-01 -->
<!-- author: Agent Meta Admin -->
Configures the optional `release-checklist` section of `project.yaml`. `mode` is one of `off`, `advisory` or `strict` (framework default without a `mode`: `advisory`). `off` renders no checklist block; `advisory` reports every item and asks for an explicit approval on findings; `strict` requires every required item to pass before the release proceeds. This is a **Prompt convention only, no hook**: the built-in gates (`pre-release-check.sh`, step 0) stay hard in every mode, so `strict` is never a security boundary. `items` extends the built-in defaults; each item has an `id` (lowercase slug `^[a-z0-9][a-z0-9-]*$`, unique, reserved default ids cannot be redefined), a `task`, a `verification`, an optional `check` (`agent` = the release agent judges it, default; `script` = run the command, exit 0 = pass), a `script` (single line, required only for `check: script`), an optional `phase` (`precondition` = evaluated before the release, `step` = confirmed after its execution), an optional `required` boolean and an optional free-text `applies-when`. Script items must be side-effect free because they also run in check-only mode (`MODE: check-only`); the Admin UI stores the command but never executes it. Keep `mode` quoted in YAML — an unquoted `off`/`on` parses as a boolean (`off` normalises to `"off"`, `on` is rejected with a "quote the value" error).

### Issue Labels
<!-- help-id: project_instance-issue_labels -->
<!-- last-updated: 2026-11-29 -->
<!-- author: Agent Meta Admin -->
Configures the optional `issue-conventions` section of `project.yaml` — the single source of truth for the type/area/priority labels that the feedback, meta-feedback and bug-feature-analyzer agents reference. With the master switch off (or the section absent) generated output is **byte-identical**; the section is purely additive and inert by default. The pane shows the three axes (`type`, `area`, `priority`), each with an `enabled` switch, a values table (name, colour, description) and a commit-type → taxonomy-value mapping table. `adapter` is `inherit` (derived from `git.platform` through the alias table) or an explicit adapter id from the framework registry. **Save** writes the section through the partial project-section route (HTTP 400 on an invalid payload, before any disk write). **Show diff** posts to `/api/labels/preview` in offline mode: it resolves the taxonomy against the current `project.yaml`, returns the `--explain` provenance lines (`origin ← source`) and never opens a network connection. **Check tracker (online)** additionally reads the tracker's labels using the same hardened transport as the `--labels` CLI: a foreign `base-url` host, a missing token or an unparsable repository is answered with HTTP 409 and **zero** HTTP calls. The preview is read-only — no sync, no write, no `git` — and never returns a token or an `auth.header` value.

### Test Environments
<!-- help-id: project_instance-test_environments -->
<!-- last-updated: 2026-11-01 -->
<!-- author: Agent Meta Admin -->
Konfiguriert den optionalen Block `test-environments` in `project.yaml`. Er beschreibt Test-Ziele (lokal, remote oder beide) und ist **nicht** mit `environments` (Umgebungsvariablen) zu verwechseln: `token-env` referenziert lediglich den **Namen** eines Eintrags aus „Environment Variables“ mit `secret: true`; der Wert selbst steht nie in `project.yaml` und wird in diesem Formular auch nicht abgefragt. Pro Eintrag: `kind` (`local`, `remote`, `both`), optional `url` (sonst Plattform-Fallback), optional `token-env` (Client-Regex `^[A-Z][A-Z0-9_]*$`), `access` (`read`, `deploy`), `remote-access` (`deny`, `ask`, `allow`) und optional `notes`. Das Aktivieren von `remote`/`both`, `access: deploy` oder `remote-access: allow` öffnet vor dem Speichern einen Bestätigungsdialog (Freigabeprotokoll: `ask` verlangt eine Bestätigung pro Aktion, `deny` gewinnt immer). Die Durchsetzung ist eine Prompt-Konvention im generierten Agentenblock — **kein `permissions`-Mechanismus** und keine technische Barriere; Server-seitig wird der Block beim Schreiben gegen `lib.test_environments` validiert (HTTP 400 bei Fehlern, `null` löscht die Sektion).

### Viz & Admin
<!-- help-id: project_instance-viz_admin -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
These settings govern the technical behavior of the local web servers powering the Admin UI and the D3.js visualization graph.

#### Field: TCP port
<!-- help-id: field-tcp_port -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The port the Admin Server binds to (default: `7420`). Modify this if you experience port conflicts with other local dev servers. If you are running the agent-meta framework inside a Docker container, ensure this port is mapped to your host machine.

#### Field: Hot reload
<!-- help-id: field-hot_reload -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
When enabled, the D3.js Viz Dashboard will establish a WebSocket connection and automatically re-render the agent graph the moment a `sync.py` compilation completes, providing immediate visual feedback on architectural changes.

### Admin UI start modes and port matrix (issue #896)

`scripts/admin-server.py` accepts an explicit start mode (issue #896):

| Mode | Bind | Token | Reachability |
|---|---|---|---|
| `local` (default) | `127.0.0.1` | none | loopback only; never exposed to the network |
| `network` | `0.0.0.0` (or explicit non-loopback `--host`) | operator-supplied token (`--admin-token`, `ADMIN_UI_TOKEN`, `admin-ui.token`, `admin-ui.token-file`); **never generated, never printed, never persisted** (audit #1593) | prints token-free reachable URLs `http://<ip>:7420/` plus firewall and security guidance |

The network token is never generated and never printed; a missing token makes
the start fail closed. It is transported to the child process via
`ADMIN_UI_TOKEN` only — never in argv (`ps`), never in
`.meta-viz/admin-server.log` and never in a start URL. `local` stays
behaviourally identical (loopback, no token). Token-bearing `?token=` deep
links are deprecated (not emitted by the server); the operator enters the
token in the UI login overlay.

| Port | Service | Configured by | Bind (current code) |
|---|---|---|---|
| `7420` | Admin UI (`admin-server.py`) | `--port` / `admin-ui.port` | `--mode network` / `--host` |
| `8765` | Viz dashboard (`viz-report.py --serve`) | `viz.server.port` | hard `127.0.0.1` (`viz-report.py:945`) |
| `9090` | MCP SSE (`viz-logger.py --http`) | `viz.mcp.port` | hard `127.0.0.1` (`viz-logger.py:654`; literal `_BIND_HOST` at `:472`, Origin-/Host-Guard at `:493-524`) |

Firewall: allow inbound TCP `7420` only from trusted networks (host firewall /
security group). Security warning for network mode: the token is a shared
secret (treat it like a password), terminate TLS / use a reverse proxy and
restrict exposure with `--allowed-hosts`; alternatively stay in `local` mode
and tunnel (`ssh -L 7420:127.0.0.1:7420 user@host`).

The MCP SSE endpoint rejects foreign `Origin`/`Host` with `403` — on
`GET /sse`, `POST /message` and `OPTIONS`. `Access-Control-Allow-Origin` is
echoed only for loopback origins (`127.0.0.1`, `localhost` on the server port);
the literal `*` is never sent. Requests without an `Origin` header (curl, MCP
clients) stay usable as long as the `Host` header names the loopback bind
(DNS-rebinding defence, #1272). The decision lives once in
`scripts/lib/http_origin.py` and is shared with the admin server (#588).

**Entscheidung 31 (N12)** — the documented roadmap decision for the open
8765/9090 question: both sub-servers are to become network-configurable, each
with its own option and a safe default. The current loopback hard-bind is the
safe default; the missing network options are an open implementation item, not
a new decision here.

### Provider Tier Overrides
<!-- help-id: project_instance-tier_overrides -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The framework uses abstract intelligence tiers (`nano`, `fast`, `balanced`, `powerful`, `max`). This section allows you to override the *global* mapping of these tiers for your specific project.

#### Field: Tier mapping
<!-- help-id: field-tier_mapping -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Select a specific, concrete model string (e.g., `claude-3-haiku-20240307`) to replace the default model for a given tier. If your project requires maximum speed across all "fast" tasks, mapping the `fast` tier to a smaller model allows for massive, project-wide performance shifts without editing dozens of individual agent templates.

### DoD Overrides
<!-- help-id: project_instance-dod_overrides -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The "Definition of Done" (DoD) consists of strict criteria an agent must fulfill before concluding its task.

#### Field: DoD requirement
<!-- help-id: field-dod_requirement -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
A text input where you define custom success criteria. For example, you can enforce that every developer agent in this project must "ensure 100% unit test coverage" and "update the CHANGELOG.md". These overrides are physically appended to the end of the agent's instructions during the sync process.

---

## 3. Framework defaults

### Models & Pricing
<!-- help-id: framework_defaults-models -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
This is the foundational database of all known LLM models supported by the framework.

#### Field: Cost per 1m tokens
<!-- help-id: field-cost_per_1m_tokens -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The exact monetary cost for 1 million input or output tokens for a given model. The Orchestrator agent reads this database at runtime to perform cost-benefit analysis, allowing it to dynamically route simple tasks to cheap models and complex tasks to expensive models. Keeping this updated optimizes your API burn rate.

### Model Catalog
<!-- help-id: framework_defaults-model_catalog -->
<!-- last-updated: 2026-12-17 -->
<!-- author: Agent Meta Admin -->
The provider-agnostic model catalog (issue #1609) replaces the former single-source
suggestion path. Every provider gets exactly one effective `source` and a deduplicated,
priority-ordered `sources` list; `source` is always `sources[0]`. A provider without a
live adapter is `static_only: true` and serves its static entries (`model-catalog`,
`model-tiers`, `free-models`, `preferred-models`) — that is a status, not an error.

**Routes** (both registered in the admin server's exact-route tables):

| Route | Semantics |
|---|---|
| `GET /api/model-catalog[?provider=<Name>]` | `200 {"generated_at", "providers": [...]}`; per provider `provider`, `source`, `sources`, `models[]`, `fetched_at`, `stale`, `error`, `static_only`, `live`, `registry_live`, `catalog_version`, `source_status[]`. Unknown `provider` → `400`. |
| `POST /api/model-catalog/refresh[?provider=<Name>]` | Clears **both** models.dev caches atomically, force-fetches without a restart, returns `{refreshed_at, providers:[{provider, source, sources, count, fetched_at, stale, static_only, catalog_version, error?, hotload?}]}`. Adapter failures stay per-provider data (`200`); unknown `provider` → `400`. |

`catalog_version` is the first 12 hex characters of the sha256 over the sorted model ids.
`GET /api/model-suggestions` now returns the **union** of models.dev, the runtime probe and
the provider API for modelsdev-sourced providers and adds a `catalog: {source, sources,
stale, error?}` object; the registry result is a fail-over, never a mix.

**UI behaviour.** The Models & Pricing page shows one row per configured provider with its
`source`/`sources` badges, `stale` marker, `error` text, model count and the 12-character
`catalog_version`; the **↻ alle Provider** button posts the refresh and then reloads
catalog, registry and models.dev without a page reload. The existing models.dev **↻**
button stays unchanged. System Health & Audit renders the same coverage and labels
`static-only` as a status.

**Config keys** (`config/ai-providers.yaml` + project opt-in):

- `model-catalog` — root block (sibling of `providers`) with `adapters`, `http-timeout`, `total-budget`.
- `catalog-sources` — per-provider source list, e.g. `[modelsdev, runtime:opencode-runtime, provider-api:commandcode]`; missing/empty → `static`.
- `catalog-namespaces` — per-provider namespace slugs used for namespaced ids and the registry filter.
- `catalog-write-target` — per-provider write target for the OpenCode hot-write (`providers-models` or `providers-models:<ns>`).
- `model-catalog-hotload` — project-level opt-in (`.meta-config/project.yaml`, default `false`); only `true` allows the hot-write into `opencode.json(c)`.
- `model-library` — `source` (`local` default, `global`) and own `entries`. In a project, prices, curation and "Refresh via sync.py" write only below `.meta-config/`; `GET /api/models` returns `library: {role, source}`. See [Model Library](../howto/model-library.md).

All catalog fields are snake_case in every layer (admin API, fleet wire, UI):
`catalog_version`, never `catalogVersion`. Errors use one format everywhere:
`"<code>: <message>"` (a bare `"<code>"` when there is no message); a provider's `error`
is the `"; "`-join of `"<source>: <SourceStatus.error>"`.

### role-defaults
<!-- help-id: framework_defaults-role_defaults -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The `role-defaults.yaml` is the DNA sequence of the agent ecosystem. It strictly defines every valid agent that can exist in the system.

#### Field: Minimum tier
<!-- help-id: field-minimum_tier -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Enforces the lowest cognitive tier (e.g., `fast`, `balanced`, `powerful`) an agent requires to function correctly. The `tester` agent might only require `fast`, while the `senior-developer` requires `powerful`. The Orchestrator uses this minimum baseline when mapping tasks to models.

#### Field: Input contracts
<!-- help-id: field-input_contracts -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Defines exactly what JSON schemas, variables, or data formats an agent expects to receive before it can start working. This guarantees type-safe handoffs between autonomous agents, preventing errors where Agent A passes unstructured text to Agent B who expects a JSON array.

### export
<!-- help-id: framework_defaults-export -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Export configuration governs the automated routing of structured data produced by agents.

#### Field: Export target
<!-- help-id: field-export_target -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Defines where the artifact produced by an agent should be sent. Options typically include `file` (append to a local Markdown document), `github-issue` (execute the GitHub CLI to create an issue), or `webhook` (POST the JSON payload to an external server). This seamlessly integrates agent outputs into human workflows.

### Model Overrides
<!-- help-id: project_instance-model_overrides -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Model Overrides allow you to surgically assign a specific, concrete LLM model string (e.g., `claude-3-opus-20240229` or `gemini-1.5-pro`) to a specific agent role, completely bypassing the abstract Tier mapping system.

### Model Mapping
<!-- help-id: project_instance-model_mapping -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Model Mapping matrix is a detailed translation layer that bridges the gap between abstract intelligence Tiers and concrete API model strings across different providers.

### Rules Overrides
<!-- help-id: project_instance-rules_overrides -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Rules are global architectural constraints. This interface allows you to inject project-specific rules that supplement or replace the framework defaults.

### Conventions Overrides
<!-- help-id: project_instance-conventions_overrides -->
<!-- last-updated: 2026-08-18 -->
<!-- author: Agent Meta Admin -->
Naming and versioning conventions (release versioning/changelog, issue naming) resolved from the selected conventions-preset. This view lets you override individual convention fields per domain on top of the preset. Precedence: convention override > conventions-preset > default. List overrides replace the whole preset list (deep-merge semantics).

### Advanced
<!-- help-id: project_instance-advanced -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Advanced view provides a raw text editor directly exposing the `.meta-config/project.yaml` file. Changes saved here bypass UI validation.

### Knowledge Engine
<!-- help-id: project_instance-knowledge_engine -->
<!-- last-updated: 2026-07-24 -->
<!-- author: Agent Meta Admin -->
The Knowledge Engine view configures the opt-in knowledge-base bundle for this project. A preset selector applies domain-specific defaults for research, personal, business, book or internal-docs domains (or custom), and five panels let you fine-tune sources, the OKF frontmatter schema, ingest/query/lint operations, migration safety settings, and search behavior.

### Skills
<!-- help-id: framework_defaults-skills -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Skills are modular, reusable capability blocks (like 'Web Search', 'Database Query') that can be dynamically attached to agents.

### Delegation
<!-- help-id: framework_defaults-delegation -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Delegation syntax defines how the abstract intent of "Agent A talking to Agent B" is physically translated into provider-specific syntax (e.g. resolving `{{PAL_DELEGATE}}`).

### MCP Registry
<!-- help-id: framework_defaults-mcp_registry -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Model Context Protocol (MCP) registry configures external data connections like Slack, Jira, or internal databases.

### Rules Presets
<!-- help-id: framework_defaults-rules_presets -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Rules Presets bundle collections of architectural and coding standards. These global presets are injected into the agent context.

### Conventions Presets
<!-- help-id: framework_defaults-conventions_presets -->
<!-- last-updated: 2026-08-18 -->
<!-- author: Agent Meta Admin -->
Conventions Presets define naming and versioning conventions per domain (release versioning/changelog, issue naming). Each preset feeds the `RELEASE_VERSIONING_BLOCK`, `RELEASE_CHANGELOG_BLOCK` and `GIT_ISSUE_NAMING_BLOCK` placeholders in the release/git agent templates. Projects select one via `conventions-preset` and refine it with a `conventions:` override block. The `issues.language` field (default: `english`) additionally feeds `ISSUE_LANGUAGE`, used by the `feedback` agent for the language of GitHub issues it creates for the project — override via `conventions.issues.language`. `meta-feedback` is unaffected and always creates issues in English.

### Issue Conventions Presets
<!-- help-id: framework_defaults-issue_conventions_presets -->
<!-- last-updated: 2026-11-29 -->
<!-- author: Agent Meta Admin -->
Read-only view of `config/issue-conventions-presets.yaml`, the framework source of the issue-label taxonomy. `presets.<name>` carries platform-neutral content (axes, values and the commit-type mapping); `platform.<adapter>` carries projection defaults only (separator per cardinality, colour format) and wins over `presets.*` for those keys. Projects select a preset via `issue-conventions.preset` and override content through the Project instance → Issue Labels pane. Nothing here is editable from the Admin UI.

### Issue Adapters
<!-- help-id: framework_defaults-issue_adapters -->
<!-- last-updated: 2026-11-29 -->
<!-- author: Agent Meta Admin -->
Read-only view of `config/issue-adapters.yaml`, the tracker adapter registry. Each adapter describes its API as data (kind, base URL, capabilities, method/path/body templates, pagination). The table shows the adapter id, kind, declared capabilities, the pinned base URL and the **name** of the environment variable that carries the token (`auth.env`). Header templates (`auth.header`) and token values are never sent to the browser — only the env variable name is displayed. A fourth tracker is a config change, not a code change.

### Provider Tier Mappings
<!-- help-id: framework_defaults-tier_mappings -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
This defines the *global* baseline for the abstraction layer. If a project does not explicitly override a tier, this table dictates the fallback model.

### Tier Presets
<!-- help-id: framework_defaults-tier_presets -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
Tier Presets are convenient, pre-configured bundles of Provider Tier Mappings. Allows you to rapidly shift the entire cognitive power profile of the framework.

### DoD Presets
<!-- help-id: framework_defaults-dod_presets -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
This defines the global templates for "Definition of Done" criteria. Presets provide standardized quality gates.

### AI Providers
<!-- help-id: framework_defaults-ai_providers -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
This schema maps out the diverse directory structures, file extensions, and syntax requirements of different AI IDE plugins.

### Agent Templates
<!-- help-id: workflows-agent_templates -->
<!-- last-updated: 2026-12-14 -->
<!-- author: Agent Meta Admin -->
Agent Templates are the raw, foundational Markdown files (`1-generic`) from which all concrete agents are born.

#### Field: Template id (flat and domain-qualified)
<!-- help-id: field-template_domain -->
<!-- last-updated: 2026-12-14 -->
<!-- author: Agent Meta Admin -->
Every row in this view is addressed by a **template id** (issue #820, spec IC-7). A role living directly in `agents/1-generic/` keeps its bare id — `developer`. A role living in a declared domain folder is addressed as `<domain>/<role>` — `knowledge/knowledge-ingestor`. The domain is the first path segment of the id, not a separate form control: it is the prefix the list row sends to the server.

Valid domains are the ones declared in `config/domains.yaml` (spec IC-9); an id whose domain is not declared there is refused. Ids must match `^(?:[a-z][a-z0-9-]*/)?[a-z][a-z0-9-]*$` — lowercase, one optional domain segment, no empty segment, no dotfile, no backslash, no `.md` suffix; deeper nesting (`se/backend/role`) is not part of the contract. Reserved files (`_README.md`, `_notes.md` and every other `_`-prefixed file) are never templates and are never listed.

`GET /api/agents/templates` keeps `templates` a plain list of these id strings and adds the sibling mapping `domains` (`id -> domain | null`) — additive, so the API form of `templates` does not change:

```json
{
  "available": true,
  "templates": ["developer", "knowledge/knowledge-ingestor", "se/deployer"],
  "domains": {"developer": null, "knowledge/knowledge-ingestor": "knowledge", "se/deployer": "se"}
}
```

The order is deterministic (lexicographic id). Clients that know only flat names keep working: a flat role keeps its id, and the browser interpolates the id straight into `/api/agent-template/<id>`.

The editor reads through `GET /api/agent-template/<id>` and writes through `PUT /api/agent-template/<id>` with `{"content": "..."}`. A domain id resolves to exactly `agents/1-generic/<domain>/<role>.md`; the atomic write, its `.bak` sibling and the response payload (`status`, `role`, `bytes`) are unchanged, and `role` echoes the id that was sent. The write target can never leave `agents/1-generic`.

| Refusal | HTTP | Effect |
|---|---|---|
| id violates the grammar (traversal `../etc/passwd`, empty segment `a//b`, uppercase `Knowledge/role`, absolute path, backslash, dotfile, `.md` suffix, depth 2) | **403** | `{"error": "forbidden", …}` through the unchanged `SecurityError` mapping; no file is touched, neither inside nor outside `agents/1-generic` |
| domain not declared in `config/domains.yaml` (e.g. `ghost/unknown-role`) | **400** | `{"error": "bad_request", …}` carrying the `discovery.unknown-domain-folder` text — a refusal, never a 500 |
| role missing inside a declared domain | **404** | `{"error": "not_found", …}`; nothing is created and the domain folder is not populated automatically |

These statuses are the contract values (IC-7, pinned by `tests/test_admin_templates_nested.py`, which accepts 400 or 403 for a `SecurityError` and requires exactly 400 / 404 for the two discovery cases). The role hierarchy stays unchanged — a domain is an id prefix, it does not replace the hierarchy's `group` field.

**Output names stay flat (D8).** The domain exists only in the source tree and in the template id. Generated artifacts keep their flat names: `standalone/agents/<role>.md`, and in the Hermes skill pack `roles/agent-meta-<role>/SKILL.md` plus the `manifest.yaml` key `roles.<role>`. No domain folder is mirrored into the export layout; per IC-6/AC-9 only the provenance names the nested source path `agents/1-generic/<domain>/<role>.md` (`metadata.agent-meta.source`).

### Reflection Pairs
<!-- help-id: workflows-reflection_pairs -->
<!-- last-updated: 2027-01-01 -->
<!-- author: Agent Meta Admin -->
Reflection Pairs configure dynamic, adversarial critique loops. Defines the pairing rules between a protagonist and an antagonist agent.

Write target: `config/role-defaults.yaml` (framework config). Editable in `super_admin` mode;
read-only (HTTP 403) in `project_admin` mode.

- `PUT /api/reflection-pairs`, `PUT|DELETE /api/reflection-pairs/<id>` and `POST /api/reflection-pairs` accept `base_hash`, `dry_run=1` and `allow_lossy=1` with the same meaning and the same 400/409 cases as under [Pipelines](#pipelines).
- Removing or renaming a pair that is still used (a stage's `loop_ref`, or `reflection-pairs.overrides.<id>` in `project.yaml`) answers HTTP 409 `in_use` and names the users. Reordering keeps every id, so references stay valid (`scripts/admin-server.py` `ReflectionService`, `pair_users`).
- Project side: `reflection-pairs.overrides.<id>` in `project.yaml` merges keys into a pair; `enabled: false` hides it. `GET /api/pipelines` returns the result as `effective_pairs`; `GET /api/reflection-pairs` does not.

### Config Audit
<!-- help-id: workflows-config_audit -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Config Audit is a vital diagnostic scanner that cross-references your current `.meta-config/project.yaml` against strict schemas.

### Roles Graph
<!-- help-id: workflows-roles_graph -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Roles & Graph configuration defines the strict, static dependency tree of agent communication.

### Pipelines
<!-- help-id: workflows-pipelines -->
<!-- last-updated: 2027-01-01 -->
<!-- author: Agent Meta Admin -->
Pipelines define rigid, linear sequences of agent execution designed for standardized, repetitive processes.

Write targets:

- Project (`.meta-config/project.yaml`, `quality-pipelines`: `overrides`, `custom-pipelines`): the default target of the Pipelines page in both modes, written through `PUT /api/config/project/section` with `section: "quality-pipelines"`.
- Framework (`config/role-defaults.yaml`, `quality_pipelines`): `super_admin` only. The page writes it after "Write target" is switched to "framework config (all projects)", the API through `PUT`/`DELETE /api/pipelines*`. In `project_admin` mode these routes answer HTTP 403, so `role-defaults.yaml` is never modified.
- `PUT /api/config/project` (full document) runs the same checks for `quality-pipelines`; it takes `base_hash`, but no `dry_run` or `allow_lossy` query parameter.

Reading (`GET /api/pipelines`, Stand 2027-01-01, source `scripts/admin-server.py` `PipelineService.read_state`):

- `pipelines`: framework pipelines as stored in `role-defaults.yaml`.
- `project`: the `quality-pipelines` section of `project.yaml`.
- `effective`: pipelines with the project's overrides applied (`scripts/lib/pipelines.py` `apply_overrides`).
- `origins`: per pipeline `framework`, `override` (framework pipeline changed or disabled by the project) or `custom`.
- `effective_pairs`: reflection pairs with `reflection-pairs.overrides` applied; a pair disabled in the project is absent.
- `base_hash`: SHA-256 of the two files, `{"framework": "...", "project": "..."}`.
- `GET /api/pipelines?help` (any query string containing `help`) returns the API help instead.

Writing (`PUT`/`DELETE` pipeline routes, reflection-pair routes and the section route for `quality-pipelines`):

| Query parameter | Effect |
|-----------------|--------|
| `base_hash` | One hash from the last `GET /api/pipelines`: `base_hash.framework` for pipeline and reflection-pair routes, `base_hash.project` for the section route. A changed file answers HTTP 409 `stale`. Optional; the UI always sends it. |
| `dry_run=1` | Returns the preview below and writes nothing. |
| `allow_lossy=1` | Accepts a save that drops YAML comments. |

Any other value than `0`, `1`, `true` or `false` is HTTP 400.

Dry-run response: `{"diff": "...", "lost_comments": false, "errors": [], "notices": [], "base_hash": "..."}`. Framework dry runs always return an empty `notices` list.

A dry run answers HTTP 200 even with validation findings; they are listed in `errors`. `stale` and `in_use` still answer 409.

Errors (nothing is written in any of them):

| Status | Body | Cause |
|--------|------|-------|
| 400 | `error: bad_request`, `errors: [...]` | Validation findings, each `<code>: <framework\|override\|custom>: <path>: <text>`. Codes such as `pipeline.invalid-type`, `pipeline.unknown-mode`, `pipeline.missing-field`, `pipeline.incomplete-stage`, `pipeline.stale-override`, `pipeline.invalid`, `pipeline.invalid-name`, `pipeline.invalid-signal`, `pipeline.id-mismatch`, `pipeline.duplicate-id`, `pipeline.invalid-selection` (`select` in a disallowed mode or an unknown selection; `rework_from` outside `loop`, pointing to the stage itself or to a missing stage). |
| 400 | `error: bad_request` | `dry_run=1` on a route that does not support it (#1853): every write route except the pipeline, reflection-pair and `quality-pipelines` section routes. The message is `dry_run is not supported on this route; nothing was written`. Exception: `/api/config/role-defaults` in `project_admin` returns 403 instead. |
| 403 | `error: forbidden` | `project_admin` writes framework pipelines or reflection pairs. |
| 409 | `error: stale` | `base_hash` differs from the file on disk. Reload and retry. |
| 409 | `error: in_use`, `used_by: [...]` | Removes a pipeline or reflection pair that is still used (`run_pipeline`, `loop_ref`, overrides). Applies with and without `base_hash`. |
| 409 | `error: lossy` | The save would drop YAML comments. Resend with `allow_lossy=1`. |

Notes:

- `PUT /api/pipelines` replaces the whole block. An entry that is missing from the body counts as a deletion and goes through the same `in_use` check.
- Reset of a project override: remove the entry from `quality-pipelines.overrides` and save the section. The Admin UI's "Reset" does the same.
- Stage fields `select`/`rework_from` (stage 6a): the stage editor offers **Selection** as a choice of all effective selections plus `none` for modes `sequential`, `loop`, `plan-driven` and `conditional`; `rework_from` (**Rework from**) lists earlier stage IDs plus `none` for `loop` only. Choosing `none` writes `null` into a project override (`{stages: {<id>: {select: null}}}` or `{rework_from: null}`). The editor mirrors the merge rules of `_merge_stage`: a changed stage role drops the inherited `select`, a changed loop generator drops `rework_from`, and a mode switch removes fields that become invalid; the JS/Python parity test covers the nine cases from the plan. Missing or unknown selections in an effective pipeline abort the sync without grace period (`pipeline.invalid-selection`). The framework pipeline `feature-lifecycle` keeps no review stage; the stage marks ``Auswahl: `<name>` `` and ``Nachbesserung: Rolle aus `<stage>` `` render only for providers that receive `_selections.md`.
- Findings that already exist in the stored file block a save only when their pipeline is changed. Sync reports findings as WARNING during the transition period; `pipeline.invalid` findings use a different message format there.

Concurrent saves and `base_hash` on all write routes (`scripts/admin-server.py`, `_BASE_HASH_PATHS`):

- Every server write of `project.yaml` runs under one lock from read to write, including backup restore, provider reactivation, setup and the fleet `put-config`. A `sync.py` run started by the server is a separate process and is not covered: it can still write missing defaults into `project.yaml` while you save.
- `base_hash` (SHA-256 of the target file) is optional. A stale value answers HTTP 409 `stale` and writes nothing.
- Checked against `project.yaml`: `PUT /api/config/project`, `PUT /api/config/project/section`, `PUT /api/submodule-protection`, `POST /api/model-source`, `/api/model-source/batch`, `/api/model-sources`, `/api/model-inherit`, `/api/config-audit/apply`, `DELETE /api/environments/<name>`.
- Checked against `role-defaults.yaml`: `PUT /api/config/role-defaults`, the pipeline and reflection-pair write routes.
- Every other write route answers HTTP 400 `base_hash is not supported on this route; nothing was written`.
- `PUT /api/config/role-defaults` still rewrites the whole document and drops YAML comments without asking.

Pipeline definitions, required fields per mode and the list form are described in `docs/guides/quality-pipelines.md`.

### Consistency Check
<!-- help-id: workflows-consistency_check -->
<!-- last-updated: 2026-07-19 -->
<!-- author: Agent Meta Admin -->
The Consistency Check is a powerful architectural validation tool. It executes the core `consistency-check.py` script to rigorously scan the entire framework for discrepancies. It verifies that all CLI arguments are documented, that UI routes match their help blocks, that the README.md is up-to-date, and that the XML structures are strictly maintained. Always run this check before committing changes to ensure the framework's integrity.

---

## 4. Role Cleanup API

The Sync view exposes an explicit stale-role cleanup as a strict **preview → confirm →
apply** flow (`SPEC-STALE-ROLE-CLEANUP-2026-09-13`, IC-07/IC-10). It removes agent files
whose role was deleted from `project.yaml → roles`, deactivated external-skill wrappers
and stale index entries. Both endpoints are POST-only and are registered in the server's
exact-route table; neither mutates `project.yaml → roles`.

### `POST /api/roles/cleanup/preview`

Runs `sync.py --cleanup-preview` — a planning-only, side-effect-free traversal (no index
write, no unlink, no backup, no submodule clone). No request body is required. The server
flattens the per-provider payload into one list, so every entry carries its `provider`.

**200** response:

```json
{
  "success": true,
  "stale": [
    {"provider": "<active-provider>", "path": ".claude/agents/stale-role.md", "reason": "role removed from config", "tracked": true, "adopted": false}
  ],
  "foreign": [
    {"provider": "<active-provider>", "path": ".claude/agents/handwritten.md", "legacy_unmarked": true}
  ],
  "fingerprint": "sha256:<64 hex chars>"
}
```

`stale[]` entries are exactly the files an apply would delete; `reason` is
`"role removed from config"` or `"skill deactivated"`. `foreign[]` entries survive by
design and are never removed (`legacy_unmarked` flags marker-less legacy files). The
`fingerprint` is the TOCTOU guard that must be echoed back on apply.

On a subprocess failure or unparseable/non-object stdout the route returns **500**
`{"success": false, "error": "sync_preview_failed"}`.

### `POST /api/roles/cleanup/apply`

Request body: `{"confirm": true, "fingerprint": "<sha256:… from the preview>"}`.

The ordering is binding:

1. `confirm` must be literally `true`, otherwise **400** `{"error": "confirmation_required"}`
   and no sync run is started.
2. The server recomputes the preview and compares its `fingerprint` with the submitted
   one; on mismatch **409** `{"error": "preview_stale", "stale": [...]}` with the freshly
   recomputed stale list (the UI re-renders from it) and still no sync run.
3. Only then a real `sync.py` run is started. A non-zero return code yields **500**
   `{"error": "sync_failed", "output": "..."}`.
4. On success **200** `{"success": true, "returncode": 0, "output": "...", "deleted": [...]}`,
   where `deleted` is the stale paths of the same recomputed preview that passed the
   fingerprint check.

**Backup before apply (OQ-8).** The run performs the backup-first agent-file cleanup: a
`<name>.sync-backup-<YYYYmmdd-HHMMSS>` sibling is written before every unlink and there is
no opt-out. A cleanup started from the Admin UI therefore always leaves a restorable
backup, and `project.yaml → roles` is never edited.

### UI control

The Sync page adds a **Preview cleanup** button to the sync button row. A successful
preview renders the stale and foreign lists and enables **Remove N stale file(s)** only
when `N > 0`. Confirming posts `{confirm: true, fingerprint}`; a 409 re-renders from the
returned `stale` list without wedging the controls, while 400/500 never mark any file as
removed.
