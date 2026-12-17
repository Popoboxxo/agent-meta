---
description: Add a project-specific agent role (override or extension) to this project
allowed-tools: ["Bash", "Read", "Edit"]
argument-hint: "[role name, e.g. security-auditor]"
---

Add a project-specific agent role to this project. $ARGUMENTS

If $ARGUMENTS is empty, ask for the role name.

Modes:
- **Extension** (recommended for an existing framework role): generates `.claude/3-project/<role>-ext.md` via `python .agent-meta/scripts/sync.py --create-ext <role>`. Sync keeps the base generic agent updated; your additions are appended.
- **Project-local role** (a new role without a framework base): declare it in two parts — both are required:
  1. Template `.meta-config/agents/<role>.md` with provider-neutral agent frontmatter (`name:` must equal `<role>`) and the role body.
  2. Dispatch metadata under `project-roles:` in `.meta-config/project.yaml`:
     ```yaml
     project-roles:
       <role>:
         short_desc: One-line summary      # required
         model: balanced                   # optional
         enabled: true                     # optional; false opts out
     ```
     The role runs through the same sync pipeline as a framework role and is rendered for every active provider. `roles:` does not filter project roles; `enabled: false` is the only opt-out. `extends: "1-generic/<role>.md"` is allowed (tools/patches inherited); `based-on:` and `extends:` on a project-local file are rejected. A project role never overrides a framework role: the same stem is a collision error.
- **Legacy**: `.claude/3-project/<role>.md` without `-ext` is **not** read by the sync (only `-ext.md` files are extensions). Move the file to `.meta-config/agents/<role>.md` and add a matching `project-roles:<role>` entry in `.meta-config/project.yaml`.

If no generic base exists, recommend the project-local role declaration{{#if ROLE_META_FEEDBACK_ACTIVE}} or `/meta-feedback`{{/if}}. Then run `python .agent-meta/scripts/sync.py` and confirm the rendered agent files and the `project-roles:` entry. Validate with `python .agent-meta/scripts/sync.py --validate`.

## Errors and legacy findings

Project roles are checked by `sync.py --validate` and reported with ten stable finding IDs (any ERROR exits 1):

| Finding ID | Severity | Condition |
|---|---|---|
| `project-role.stem-collision` | ERROR | project role stem exists in `agents/1-generic`, `agents/2-platform`, `agents/3-project` or `role-defaults` (no override) |
| `project-role.metadata-missing` | ERROR | template under `.meta-config/agents/` has no `project-roles:` entry |
| `project-role.template-missing` | ERROR | `project-roles:` entry has no template file |
| `project-role.invalid-name` | ERROR | role key does not match `^[a-z][a-z0-9-]*$` |
| `project-role.name-mismatch` | ERROR | template frontmatter `name:` differs from the declaration key |
| `project-role.path-escape` | ERROR | `template:` or resolved path escapes the project root |
| `project-role.based-on-unsupported` | ERROR | `based-on:` in a project role template |
| `project-role.project-base-unsupported` | ERROR | `extends:` targets a project-local file (only framework roles are valid bases) |
| `project-role.legacy-path` | WARNING | `.claude/3-project/<role>.md` without `-ext` exists (never read) |
| `project-role.inventory` | INFO | one inventory line per project role (`role`, `rel_source`, `enabled`) |

**Expected warning (O9):** with `jsonschema` installed, the schema warns that the project role is not in the generated `roles:` enum. This is expected and harmless — the role list is validated by the sync itself (`validate_project_roles`) and the enum is framework-owned. Do not add the role to `roles:` to silence it; the whitelist does not filter project roles.
