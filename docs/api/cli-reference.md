# CLI Reference: `sync.py`

The `sync.py` script is the central entry point of the agent-meta framework. It generates agents, manages provider configurations, and validates templates.

## Framework checkout guard

Every mode except `--scan-staged` (which exits earlier) resolves the framework
root from the script location (`scripts/sync.py` → `scripts/` → root) and then
verifies it — but **only when a framework checkout is actually expected**: in
self-hosting (`project root == framework root`) and for framework copies inside
a scratch/temp tree nothing is checked; for an embedded framework the root must
be declared as a submodule in the project's `.gitmodules` (or be the
conventional `<project>/.agent-meta` next to the superproject `.git`), as in
consumer repos before `git submodule update --init`. The guard runs **before any
write or render** — no agent file, manifest, sidecar or context artifact is
produced when it fails.

| Check | Failure reason (one line on stderr) |
|-------|-------------------------------------|
| root does not exist / is not a directory | `framework root '<relpath>' does not exist` |
| root has no `.git` entry (file *or* directory) | `framework root '<relpath>' is not a git checkout` |

The message is followed by the concrete fix command
(`git submodule update --init .agent-meta`); `<relpath>` is relative to the
working directory, never an absolute path. The check is a pure filesystem probe
(no `git` subprocess), so an expected but empty `.agent-meta/` directory fails
as "not a git checkout" — the submodule was never initialised.

Exit codes of `sync.py`:

| Code | Meaning |
|------|---------|
| 0 | success |
| 1 | generic sync failure |
| 2 | usage error / `--doctor` runtime error |
| 3 | framework checkout missing or not a git checkout (`git submodule update --init .agent-meta`) |

## Core Sync Operations

| Flag | Description |
|------|-------------|
| `--config CONFIG` | Path to the `project.yaml` (Default: `.meta-config/project.yaml`) |
| `--no-local-config` | Ignores the local config overlay (`<config>.local`, e.g. `.meta-config/project.yaml.local`) for this run (CI determinism). Only YAML configs have an overlay; it is merged over the base config, restricted to schema-annotated (`x-local-overlay`) keys, and is never written back to the shared config. |
| `--init` | Generates the provider-specific configuration (e.g., `CLAUDE.md`) from templates if they do not already exist. |
| `--only-variables` | Substitutes variables (`{{VARIABLE}}`) in the existing configuration without generating new agents. |
| `--regenerate-managed-blocks` | Narrow sanctioned refresh (issue #1695): rewrites **only** the `<!-- agent-meta:managed-begin --> … <!-- agent-meta:managed-end -->` block inside existing generated context files (`CLAUDE.md`, `AGENTS.md`, and other active-provider context files) from the current config/templates/variables, reusing the full-sync render helpers. Every byte outside the markers and all unrelated files stay untouched; files without a complete managed block are skipped (never created or overwritten); no path/content CLI arguments exist — targets come solely from the active provider registry/config. Respects `--dry-run`; idempotent (a second run reports no update). |
| `--check-managed-blocks` | Read-only drift gate (issue #1695): renders the expected managed block from current sources and exits 1 with a stderr finding when an existing generated context file's managed block differs (e.g. a stale derived value from `.meta-config/project.yaml`); exits 0 when all managed blocks are up to date. Writes nothing; fix with `--regenerate-managed-blocks`. |
| `--cleanup-preview` | Planning-only, side-effect-free JSON preview of the stale agent files a sync would remove (dry-run gate). Emits exactly one JSON object on stdout and writes nothing (no index write, no unlink, no backup, no clone/submodule). Exit 0 even for a non-empty stale set, 1 only on internal failure. |
| `--status-artifacts` (`--json`) | Read-only report of the resolved `artifact-locations` matrix (Issue #1186, AC-14). Resolves all 23 classes through the single resolver and prints one row per class (path or `files`, `mode`, `source`, `exists`, plus additive `naming`, `field_sources`, `kinds`, `file_count`, `newest`) with `unmanaged[]` as a top-level list — never as a class. With `--json` exactly one JSON object (`schema_version: "1"`, `preset`, `enabled`, `classes`, `legacy`, `unmanaged`) goes to stdout; otherwise a human table is printed. Exit 0 when all classes resolve, 2 with `key: reason` on stderr (stdout stays empty in JSON mode) when a class is unresolvable. Writes nothing; the `--status` flag (plan-ledger) is a separate, unchanged argument. |
| `--migrate-artifact-aliases` (`--write`) | Preview the migration of legacy artifact-location aliases into the `artifact-locations` matrix (Issue #1186, D1). With the master switch enabled, reads `spec-plan-workflow.paths.*`, `se_output.base_dir`, `repo_containment.tmp-sink.path`, `progress.*` and `viz.event_log` and prints a ready-to-paste `artifact-locations` snippet on stdout (one provenance comment per alias: source key → target key + migration reason). Writes nothing on its own. With `--write` the plan is applied to `.meta-config/project.yaml` atomically and comment-preservingly (guarded by `yaml_roundtrip`, no key reordering); it is idempotent — a second run reports `already migrated` and writes zero bytes. Refuses with exit 1 (`artifact-locations.scratch-sink-divergence`, or a migration refusal for other aliases) when an alias and its matrix class disagree, and with exit 1 when `artifact-locations.enabled` is `false` (the legacy keys remain the sole source). No automatic migration runs during a normal sync. |
| `--context-report [--json] [--profile full\|compact\|both]` | Measures the rendered context artifacts (entry file, rules, orchestrator, harness roster, always-loaded set) per active provider: bytes, lines, estimated tokens (bytes / 4) and the capability caps (IC-09). Renders the project into a work directory below the tmp-sink subdirectory `context-report/` and writes only there (the report is also stored as `report.json`); nothing is written into the project and the system temp directory is never used. Exit 0; exit 1 only on `context.over-hard-cap`; exit 2 with `tmp-sink.disabled` when `repo_containment.tmp-sink.enabled` is `false`, and exit 2 with `context-report.render-failed` when the render fails (including missing `git`); an empty report prints a warning to stderr and exits 0. Limitation: the project is rendered with `sync.py --init` on a copy of `project.yaml` only, so project-local files outside `.meta-config` (`.claude/3-project/*-ext.md`, project-owned rules and hooks, the "Eigene Notizen" section of CLAUDE.md) are missing and the measurement can underestimate the real always-loaded footprint. `--json` emits `{provider: {artifact: {bytes, lines, tokens_est, cap, cap_kind}}}`. `--profile compact` really renders the opt-in `compact` profile into a work directory below the tmp-sink subdirectory `context-report/` (via `resolve_work_dir`, IC-34), injecting `context-profile: compact` into the work-dir *copy* of `project.yaml` only — the project config on disk is never modified; `--profile both` renders `full` and `compact` and reports the `full` ↔ `compact` delta (`profiles`, `full`, `compact`, `delta`). `compact` is opt-in and unverified (IC-36): every `compact`/`both` report carries the machine-readable `targets_note` (the AC-26 size targets are ESTIMATES, Spec section 11, not measurements) and prints the same note to stderr. Shares `measure_artifacts` (`scripts/lib/context_report.py`) with `scripts/measure_context.py --project <path>`. |
| `--doctor` | Diagnoses the installation against the known-issues registry (`config/known-issues.yaml`, the only registry source; a project-level registry is ignored). Deterministic, no LLM. Writes nothing into the project or into agent-meta; the only write target is one JSON report via `--out` inside `<tmp-sink>/doctor/`. Flags and exit codes: see the section "`--doctor` installation diagnosis" below. |
| `--health [--json] [--strict] [--provider P ...]` | Additive read-only installation health report (issue #1389), separate from the registry-driven `--doctor`. Emits exactly four findings: `doctor.health.framework-checkout` (checkout present and agent-meta submodule initialized), `doctor.health.generated-roles` (role files per active provider vs. configured roles; a missing/empty provider directory is an ERROR), `doctor.health.version-drift` (project-side `.agent-meta/VERSION` or `agent-meta-version` vs. checkout `VERSION`) and `doctor.health.sync-backups` (age/count of `*.sync-backup-*` files; WARNING only). Writes nothing. Exit 0 without ERROR (WARNING exits 1 only with `--strict`), 1 with ERROR, 2 on runtime error. `--json` emits the doctor-findings-v1 object with `summary.mode = "health"`. |
| `--optimize-config [--json] [--out DIR]` and `--include-semantic` | Read-only config optimizer (IC-24/IC-25, package 2d). Proposes removal candidates for `.meta-config/project.yaml` and proves (L0) that removing every deterministic candidate keeps every generated artifact of every active provider byte-identical: a sentinel render (every text value under `variables:` wrapped in `QZ<NAME>QZ…ZQ<NAME>ZQ`) counts the per-variable fan-out, and the L0 proof renders the config verbatim and again without the removable keys and compares both trees — including the render-derived sidecars `.meta-config/auto-commit-allowlist.json`, `.meta-config/generated-file-hashes.json` and `.meta-config/context-hashes.json` (AC-55 Rev. 3), whose hashes are recorded before/after in `proof.json` (a sidecar missing from the render fails the proof). Writes exactly three artifacts below `<tmp-sink>/meta-optimizer/<YYYYMMDD-HHMMSS>-<pid>/` — `proposal.json` (candidates with `id`, `kind`, `yaml_path`, `scope`, `marks`, `approval_level`, `warnings`, `deterministic`, `applicable`, `proof_level_required`, `yaml_bytes_saved`, `injected_bytes_saved_est`, `rationale`, `hunks`; `fan_out`; `generator_options`; `agent_meta_version`; `project_yaml_sha256`), `proposal.diff` and `proof.json` (L0 report plus the hash comparison of the three sidecars) — all mode `0600`. `fan_out` lists every text variable under `variables:` (occurrences, files, injected bytes, per provider) and, for conditional variables (`{{#if X}}`/`{{#unless X}}` usage or the render's conditional list), an entry with `occurrences: null`, `files: null`, `injected_bytes: 0`, zeroed `per_provider` and `conditional: true` (they are never sentinel-wrapped). The sentinel render and the two proof renders live in `<sink>/meta-optimizer/<run_id>[-before|-after]/work/` via `resolve_work_dir` (IC-34, never the system temp dir) and are removed before the command returns, so only the three artifacts remain below the sink (AC-89: no credential byte sequence survives). Credential paths (IC-35 `credentials`: name patterns, explicit keys, the registry's `value_scan`) are excluded completely — no candidate, no hint, no `FanOutEntry`, and credential lines inside diff context are replaced by a redaction marker (AC-89); a missing/invalid registry is a hard error (`meta-optimizer.credential-registry-invalid`, exit 2). `--include-semantic` additionally reports hint-only kinds (`duplicate-value`, `relocate-*`, `semantic-merge`) that carry `deterministic: false`, `applicable: false`, `hunks == ()` and `proof_level_required: "none"` (AC-57/91); without the flag those kinds are filtered out. Exit 0 when the proposal and the proof were written (also with candidates); exit 1 on `meta-optimizer.proof-failed` (nothing but `proof.json` written); exit 2 on usage errors, `tmp-sink.disabled`, `meta-optimizer.credential-registry-invalid`, `meta-optimizer.render-failed`, `meta-optimizer.out-write-failed`, `optimize-config.out-outside-tmp-sink` or when combined with `--fill-defaults` (`meta-optimizer.lossy-flag`). `--out DIR` selects the artifact directory inside `<tmp-sink>/meta-optimizer/` (default: a fresh timestamped subdirectory). `--json` emits the proposal object on stdout. |
| `--apply-config-patch FILE --accept ID… [--accept-runtime ID…] (--dry-run \| --preview FILE)` | Remove-only config patch applier (IC-24 "Applier", package 2d.3). Reads **only** `project_yaml_sha256`, the candidate IDs, `agent_meta_version` and `generator_options` from the `proposal.json` written by `--optimize-config`; the candidates and their hunks are recomputed with `collect_candidates`, and the file hunks are only *reconciled*: a hunk that inserts a line is not remove-only (`meta-optimizer.not-remove-only`), a hunk that differs from the recomputed (redacted) one is `rejected: hunk-mismatch`. `--accept` is **mandatory** (there is no implicit application) and lists the IDs the user approved; `--accept-runtime` additionally confirms the candidates with `approval_level: confirm-runtime` (runtime readers) — otherwise they are `rejected: needs-runtime-confirmation`. Hints (`applicable: false`, e.g. `dead-variable-content-loss`, `structural-simplify`, `relocate-*`) are `rejected: not-applicable`; an ID that the recomputation does not produce is `rejected: not-reproducible`; a credential path would be `rejected: credential-key`. A `proposal.json` from another framework version is `meta-optimizer.version-mismatch`; a config changed since the proposal was written is `meta-optimizer.stale-proposal` (also re-checked immediately before `os.replace`). `--dry-run` writes only `<tmp-sink>/meta-optimizer/<ts>/preview.json` (0600: `accept_ids`, `accept_runtime_ids`, `project_yaml_sha256`, `agent_meta_version`, `generator_options`, per ID the newly recomputed redacted hunk/`kind`/`marks`/`warnings`, `rejected` with reason, the L0 `proof` section and the binding `preview_sha256`) and never touches `project.yaml`. An application requires `--preview FILE` and is bound to it (identical ID sets, hash, version and recomputed hunks), otherwise `meta-optimizer.preview-mismatch`. All-or-nothing: any rejection, a failed L0 proof (`meta-optimizer.proof-failed`), a version/TOCTOU/preview mismatch or a sink on a different device (`meta-optimizer.cross-device`) leaves the config untouched. On success the config is replaced atomically from a transient scratch file inside the run dir; the sink then holds `applied.json` (`approval_source: "relayed"`, `accept_ids`, `accept_runtime_ids`, `rejected`, both hashes, `preview_sha256`, `agent_meta_version`, `generator_options`, `timestamp`, `backup_redacted_keys` — key *names* only) and `project.yaml.bak` with the credential values replaced by the deterministic redaction marker — both mode `0600`. Comments and key order survive (remove-only; `analyze_roundtrip`, AC-56). Exit 0 when every accepted ID was applied without a rejection (with `--dry-run`: the preview was written without a rejection); exit 1 on any rejection or a global mismatch (`meta-optimizer.version-mismatch`, `meta-optimizer.stale-proposal`, `meta-optimizer.preview-mismatch`, `meta-optimizer.not-remove-only`, `meta-optimizer.proof-failed`, `meta-optimizer.cross-device`) with nothing written; exit 2 on usage errors (missing `--accept`, neither `--dry-run` nor `--preview`, unreadable or invalid proposal/config), `tmp-sink.disabled`, `meta-optimizer.credential-registry-invalid`, `meta-optimizer.render-failed`, `meta-optimizer.out-write-failed` or `--fill-defaults` in the same invocation (`meta-optimizer.lossy-flag`). Never uses the system temp directory (AC-94); the render scratch is removed before returning (AC-89). `--json` emits the `ApplyReport` object. |
| `--dry-run` | Simulates the sync process without writing any files to disk. |
| `--check` | Exits with code 1 if context files (`CLAUDE.md`, `AGENTS.md`) are out of sync, otherwise 0. (Crucial for CI/CD). Forces `--dry-run`. |
| `--hash-report FILE` | Measurement side channel for a dry run (issue #1475), used by `rebaseline.py --check-only` step 3. Implies `--dry-run` and writes exactly one JSON object to `FILE` — `{schema_version, sidecars: {".meta-config/generated-file-hashes.json": <payload>, ".meta-config/context-hashes.json": <payload>}, coverage: {dirs, singles, actions, captured_writes, captured_removals, complete}}` — carrying the sidecars the dry run *would* have written. Each payload is the same `{version, hashes}` object the write would store, so a caller can diff it against the persisted baseline and get the same key delta a write run reports. `coverage` is the invariant's producer fact set: `dirs`/`singles` are the measured population (managed trees plus registered single files), `actions` are the `{tag, path}` pairs of every would-write/would-remove log line inside it, `captured_writes`/`captured_removals` are the overlay's paths, and `complete` is `true` only when no population element could not be resolved. A report whose `coverage` block is missing, not `complete: true`, or carries an empty population is treated as `<coverage facts unavailable>`. `FILE` must lie inside the tmp sink (same rule as `--doctor --out`); nothing is written into the project. Exit 2 with `sync.tmp-sink.disabled` or `sync.hash-report.out-outside-tmp-sink` when the path is unusable, `sync.hash-report.write-failed` on an I/O failure. The sync's own exit code is unchanged (a `--check` drift exit still exits 1 — the report is written first). |
| `--fail-on-p0` | Opt-in **exit code only**: a plain sync exits 1 if a `[P0]` finding (e.g. shadowed provider roots, invisible keep paths) or an `[ERROR]` was recorded; default stays exit 0. `--check` keeps its own exit path. CI sets it itself. **The run is an ordinary writing sync, not a pre-step:** it rewrites the provider outputs (`CLAUDE.md`, `AGENTS.md`, the active `.claude/`/`.gemini/`/`.opencode/` trees, `.gitignore`, `.mcp.json`), the `.meta-config` sidecars (`generated-file-hashes.json`, `context-hashes.json`, `auto-commit-allowlist.json`, `artifact-locations.resolved.json`, `platform-defaults.resolved.yaml`, `env.*`), the artifact-scaffold `.gitkeep` markers and `sync.log` — exactly the plain-sync write set, with only the exit code added. Consequence for `--validate`: the `artifact-locations.legacy-write` check reads its inventory from `.meta-config/artifact-locations.resolved.json`, so it fail-opens (one stderr notice, no finding) when that gitignored file is absent and evaluates it when present — running `--fail-on-p0` first therefore changes that check's assertion outcome on identical repo content. |
| `--validate` | Performs a full sync into a test repository. Results are in `sync.log`. |
| `--validate-config-only` | Same config-dependent checks as `--validate`, but skips the repository-wide consistency scan of the agent-meta sources (identical for every project config and measured at ~18.8 s per call). Intended for the scenario harness dev profile after `scripts/consistency-check.py` has run once for the checkout; a release decision must use the full `--validate`. |
| `--validate-se` | Standalone, read-only SE-cascade validation (issue #338): checks the project's `docs/se` artifacts against the #339 conventions (B1–B5). Exit 0 when clean or when no SE artifacts exist; exit 1 with a findings list otherwise. |
| `--validate-spec-plan` | Standalone, read-only spec/plan-workflow validation (F12): checks the project's configured spec/plan/spike directories (defaults `docs/specs`, `docs/plans`, `docs/spikes`, plus configured legacy dirs) for required sections, placeholders, traceability, approval markers, ledger format and the plan task graph; unchanged artifacts are skipped when `scan.changed-files-only` is true. Exit 0 when clean, when no artifacts exist, or when the workflow is disabled; exit 1 with a findings list otherwise. |
| `--check-commit-msg FILE` | Standalone, read-only commit-trailer gate (issue #1247): checks the commit-trailer values in a commit-message file against the configured `commit.trailers` contract (`-` reads standard input). Exit 0 when the message is ok, warnings only occur, or no trailer contract is configured; exit 1 when a configured trailer is missing or duplicated or the message has a UTF-8 BOM; exit 2 when the file cannot be read or is not valid UTF-8, or when the `commit.trailers` configuration block is invalid (fails closed with a `sync.py --validate` hint). Read-only and a Convention boundary only — it writes no files and installs no Git hook (wiring as a `commit-msg` hook, a `git`-role self-check or a CI step is manual and opt-in); findings are emitted as `commit-msg [ERROR]`/`[WARN]` log warnings and `--no-verify`, amend after the hook and `-F` bypass remain possible. |
| `--scan-staged` | Scans the added lines of the git-staged diff for secrets (issues #694/#831) and exits 0/1. This is the scanner behind `auto_commit.secret_scan_mode: commit` (the sync installs a managed `pre-commit` hook that calls it) and the documented manual step for `mode: manual`; `mode: off` runs nothing. `security.secret-scan-allow` may suppress a hit — a project-relative `paths` glob, a path-bound `patterns` regex (`fullmatch` on the hit value) or an inline pragma (`# secret-scan: allow` trailing on the finding line, `# secret-scan: allow-file` in line 1/2, read from the staged blob) — suppressed hits never block and are reported as one INFO counter line (`... suppressed by security.secret-scan-allow (path=…, pattern=…, pragma=…)`, counts only, never values). Inline pragmas only act inside a path a `paths` glob already covers. A missing or invalid allowlist block suppresses nothing (fail-closed); the allowlist applies to this commit path only, not to the sync write check. See the `security.secret-scan-allow` block in the config reference. |
| `--test-plugin ID` | Runs the health check for one plugin from the plugin catalog and exits. |
| `--render-standalone` | Renders fully self-contained, English-only copies of the pilot `1-generic` agent templates into `standalone/agents/` — no Python/`project.yaml` needed to use them. Combine with `--check` for a read-only CI drift gate. |
| `--fill-defaults` | Writes missing configuration fields with default values into the `project.yaml`. |
| `--setup` | Starts an interactive setup wizard for guided creation of the `project.yaml` and then runs `--init`. |
| `--audit-config` | Compares the project configuration against the templates (checks for `roles_without_template`, `deprecated_roles`). |
| `--apply` | Used in combination with `--audit-config`: Rewrites the `project.yaml` and comments out deprecated roles. |
| `--labels` | Read-only dry-run of the **issue-label taxonomy** (Issue #1188): resolves `issue-conventions`, prints one `create`/`update`/`no-op` row per desired label and exits 0. This is the taxonomy command, not the backup description of `--label`/`--backup-label` (F-3). Writes nothing and never calls `git`. |
| `--labels --apply` | Writes the diff to the tracker, then writes `.meta-config/issue-labels-state.json` and prints its path as the last table row (`wrote .meta-config/issue-labels-state.json`); exit 1 on a partial failure. It never commits and never invokes `git`. |
| `--labels --check` | Read-only CI drift gate: exit 1 when the diff has actionable drift, 0 when clean. It never emits a `delete` (`prune` is ignored) and is mutually exclusive with `--labels --apply` — combining them is a usage error (exit 2, no tracker request). |
| `--explain` (with `--labels`) | Prints the resolved value and its source per axis/value (`<key> <- <source>`) ahead of the diff. Without `--apply`/`--check` no tracker request is made. |

### Trigger collisions in `--validate` (intent routing stage 4)

Since stage 4 of `SPEC-intent-routing-manifest` (IC-9), `--validate` includes the project's trigger collision findings
of the `validate` surface (`project_collision_findings(..., surface="validate")` in
`scripts/lib/consistency/routing_collisions.py`, wired in `_handle_validate` in `scripts/lib/cli_commands.py`). Scope:
the effective model restricted to active target roles (`model.targets`) plus the signals of active pipelines
(`effective_signal_pipelines`); pairs whose both triggers are framework stock (by text: framework roles and pipeline
signals) stay silent. Comparison rules and pair text: `exact` (same text), `token` (whole word run), `substring` (word
of 4+ characters inside a word), strongest rule only; the pair is `<owner>:<trigger> ~ <owner>:<trigger>`, sorted.
Each rule is documented in `docs/guides/framework-reference.md`, section 7 "Kollisionen lesen und lösen".

| Finding | Code | Severity in `--validate` |
|---|---|---|
| own `exact` collision without entry | `routing.collision` | **ERROR** (new in stage 4; exit 1) |
| own `token` collision without entry | `routing.collision` | WARNING |
| own `substring` collision without entry | `routing.collision` | INFO |
| project entry without `resolved_by`, or `resolved_by` not backed by the routing data | `routing.collision-baseline` | ERROR |
| stale or duplicate project entry | `routing.collision-baseline` | WARNING |

**Migration warning.** An own exact collision now fails `--validate` (exit 1) and can break a project's CI. The sync
itself never aborts on a collision (`sync` surface: exact WARNING, token INFO, substring none). Two remedies:

1. Add a resolution entry to `routing-overrides.resolved-collisions` (`{pair, resolved_by: accepted|not_for|priority,
   reason}`; `reason` is required for `accepted`, 1–250 characters; the key is new and has no grace period).
2. Change or sharpen one of the two triggers, or waive the new trigger (Trigger-Verzicht).

A malformed `resolved-collisions` entry is the immediate error `routing.invalid-entry` (HTTP 400 on save, sync abort).
In the framework repository `--validate` stays at exit 0; `consistency-check.py` shows only one INFO sum line for the
known baseline pairs (`config/routing/collision-baseline.yaml`, 629 pairs measured 2027-01-01: exact 4, token 78,
substring 547; open 1/78/547; regenerate/shrink with `python3 scripts/lib/consistency/routing_collisions.py --write`).

### PR Templates (Issue #957)

The PR template family is opt-in through the `pr-templates` block in
`project.yaml` (`enabled: false` by default; `mode: off|scaffold|manage`).
Generated PR templates live next to the issue templates under `.github/` and
are tracked in the dedicated sidecar index `.meta-config/pr-template-index.json`.
All three flags below are read-only with respect to the PR sidecar index and
respect `--dry-run` / `--check` (which forces a dry run and therefore writes
neither a target file nor the index).

| Flag | Description |
|------|-------------|
| `--create-pr-template NAME` | Copy the effective PR template for `NAME` (resolved across project > platform > generic) as a project override into `.meta-config/pr-templates/NAME.md`, marked with the project-override comment. It **never overwrites**: a second call leaves the existing override byte-identical, prints a skip hint and exits 0. An unknown name fails with `SyncError` and lists the available names. With `--dry-run` or `--check` nothing is written. Exit codes: 0 on success or existing override, 1 on an unknown name / configuration error. |
| `--pr-template-status` | Read-only status table: per configured template name the effective layer, source, version and index status/divergence. Phase 2, read-only — writes neither target files nor the sidecar index. Respects `--dry-run` / `--check`; exits 0. |
| `--pr-template-diff NAME` | Read-only unified diff of the project override against the framework template (`1-generic` or `2-platform`). Phase 2, read-only — writes neither target files nor the sidecar index; exits 0 on equal and different content, `SyncError` on an unknown name. Respects `--dry-run` / `--check`. |

Example invocations:

```bash
# create .meta-config/pr-templates/default.md from the effective template
python scripts/sync.py --create-pr-template default

# read-only status and override-vs-framework diff (Phase 2)
python scripts/sync.py --pr-template-status
python scripts/sync.py --pr-template-diff default
```

### The SUMMARY `action(s)` counter and `sync.log`

A run that reaches the common tail ends with a SUMMARY line like

```
12 action(s)  |  0 unchanged  |  382 skipped  |  2 warning(s)
```

`N action(s)` counts the action lines the run recorded — one per affected file or
resource, across all tags (`WRITE`, `COPY`, `[schema]` enum refresh, …). The
counter therefore previews what a real sync would write (`--dry-run`, and
`--check`, which forces dry-run: same actions, `would …` wording, no writes), or
reports what the run did write.

Under `--validate` those actions belong to the deliberate sync **into the test
repository** (`validate_test_repo()`), not to the project: `--validate` does not
regenerate the project's provider surface. What it leaves in the project root is
`sync.log` (plus the generated `env.*` scripts of the common tail, when
configured). `sync.log` is gitignored (`.gitignore`, top-level entry and managed
block), so a validation run stages nothing. A self-hosting checkout can
additionally refresh the derived roles/providers enums of
`config/project-config.schema.json` in `_build_context` and records that as a
`schema` action — the only tracked file such a run may touch.

`sync.log` is written by `SyncLog.write()` at the end of the tail into the
project root (`LOGFILE`); stdout prints the same content except the WARNINGS
block, which stays file-only (the warnings were already echoed to stderr when
raised, #1086d). A run that exits before the common tail — a consistency error
or an unreachable test repository in `--validate`, any handler that calls
`sys.exit` — writes no `sync.log` for that run.

### `--label` vs `--labels` (F-3)

`--label` is a deprecated alias of `--backup-label` and only supplies a description for `--backup`; it never touches tracker labels. `--labels` (plural) is the issue-label taxonomy command (Issue #1188) and must not be confused with it. `--apply` is the only writing variant (`--labels --apply`); `--check` stays read-only and the two are mutually exclusive (exit 2). `--force` does not apply to `--labels` — it still only affects `--update-ext` and `--restore`. When the `issue-conventions` section is missing or `enabled: false`, every `--labels` variant prints one note line, exits 0 and makes no tracker request; nothing is written.

### `--cleanup-preview` output contract

`--cleanup-preview` runs the planning half of the agent sync for every active provider
and prints **exactly one JSON object** on stdout (indent 2, UTF-8). It is side-effect-free:
it writes no managed index, unlinks no file, creates no `.sync-backup-*` sibling and neither
clones nor de-inits a skill submodule. Diagnostics are collected, never written to stderr,
so stdout stays machine-consumable.

Exit code 0 even when the stale set is non-empty; exit code 1 only on an internal failure
(then stdout is `{"version": 1, "error": "<ExceptionType>: <message>"}`).

```json
{
  "version": 1,
  "generated_at": "2026-09-14T12:00:00Z",
  "providers": [
    {
      "provider": "<active-provider>",
      "stale": [
        {
          "path": ".claude/agents/stale-role.md",
          "reason": "role removed from config",
          "tracked": true,
          "adopted": false
        }
      ],
      "foreign": [
        {
          "path": ".claude/agents/handwritten.md",
          "legacy_unmarked": true
        }
      ],
      "backups_to_prune": [".claude/agents/bar.md.sync-backup-20260801-101010"]
    }
  ],
  "fingerprint": "sha256:<64 hex chars>"
}
```

- `stale[]` — project-relative `path`, `reason` (`"role removed from config"` or
  `"skill deactivated"`), `tracked` (listed in the managed index) and `adopted` (a
  provenance-carrying external-skill wrapper reconciled despite a readable index).
- `foreign[]` — files that survive by design; `legacy_unmarked` is `true` for files
  without a recognised agent-meta provenance marker (OQ-3: manual removal only).
- `backups_to_prune[]` — recomputed would-be prune set for the provider's agent dir
  (the backup pruner itself is a no-op during a preview).
- `fingerprint` — stable `sha256:…` hash over the canonical stale set (sorted by
  provider/path/reason/tracked/adopted). Pass it to `POST /api/roles/cleanup/apply` so
  the server can reject a stale preview.

### `--doctor` installation diagnosis

`sync.py --doctor [--json] [--strict] [--strict-skips] [--provider P ...] [--out FILE]` evaluates
the registry entries per active provider (predicates, detectors, severity cap) and reports the
findings sorted by severity, issue id, provider and file. It is not strictly read-only: its write
boundary is the resolved tmp-sink (IC-34), nothing else.

| Flag | Description |
|------|-------------|
| `--json` | Prints exactly one deterministic JSON object on stdout (`findings[]`, `summary` with `total`, `errors`, `warnings`, `infos`, `registry_version`, `agent_meta_version`, `skipped[]`, `skipped_detail[]`, `skipped_by_severity`, `severity[]`). Banners and diagnostics go to stderr. Without it a text report is printed. |
| `--strict` | CI mode: a WARNING finding also exits 1, and an invalid registry entry (`doctor.registry-invalid`, reported as WARNING otherwise) becomes an ERROR and exits 2. Intended for the agent-meta CI on matrix fixtures. |
| `--strict-skips` | Opt-in transition flag (issue #1461; becomes the default in the next minor, see below). Raises runtime skips (`doctor.detector-unavailable`) from INFO to WARNING for display and for the existing `--strict` rule. Off by default: skips never change the exit code. Only valid together with `--doctor`. |
| `--provider P ...` | Restricts the run to the named providers. Unknown or inactive names are ignored and reported as INFO `doctor.provider-filter`. |
| `--out FILE` | Also writes the JSON report to `FILE`. `FILE` must lie inside `<tmp-sink>/doctor/` of the configured sink (e.g. `.tmp/doctor/<YYYYMMDD-HHMMSS>.json`); the check compares `realpath`s, so `..` and symlink escapes are rejected. Without `--out` nothing is written. |

Exit codes:

| Exit | Meaning |
|------|---------|
| 0 | No finding with effective severity ERROR (INFO and WARNING findings do not fail the run without `--strict`). |
| 1 | At least one effective ERROR finding, or at least one WARNING finding with `--strict`. |
| 2 | Runtime error (`doctor.internal-error`), `--strict` with `doctor.registry-invalid`, `--out` outside `<tmp-sink>/doctor/` (`doctor.out-outside-tmp-sink`), or `--out` with `repo_containment.tmp-sink.enabled: false` (`doctor.tmp-sink.disabled`, takes precedence). The target is checked before the run starts, so a rejected `--out` costs no runtime. |

#### Skipped checks (visibility without exit effect)

A skipped entry is **not** a finding — no check ran, so there is nothing to fix in the project.
Skipping therefore never adds a finding and **never changes the exit code**: the exit matrix above
is computed from `findings` alone (`_doctor_exit_code`), not from `skipped`. But "0 errors" alone
must not read as *clean*: a run that skipped an **ERROR**-severity check says so.

Every skip is a `SkippedCheck` with five fields, sorted by `(issue_id, reason)` and deduplicated per
pair (first observation wins, `provider` is best-effort):

| Field | Meaning |
|---|---|
| `issue_id` | Registry entry that was skipped. |
| `reason` | `predicate` (not applicable here), `fixed-in` (already fixed), `detector-unavailable` (this environment cannot run the detector), `registry-invalid` (the entry failed validation). |
| `severity` | Severity **class of the skip**: the registry declaration (`ERROR`/`WARNING`/`INFO`) or the runtime value (`detector-unavailable` → `INFO`, `registry-invalid` → `ERROR`). Informational only. |
| `severity_source` | `registry` (the entry decided it) or `runtime` (the runner synthesised it). |
| `provider` | First provider the skip was observed for; `""` = provider-independent. |

Text output always prints the mix in the header, even at zero, followed by one line per skip with the
severity padded to 7 characters (same column as the findings):

```
Doctor: 66 finding(s) | errors 0 | warnings 2 | infos 64 | registry v1 | agent-meta <VERSION> | skipped 8 (ERROR 3, WARNING 3, INFO 2)
  skipped ERROR   context-hard-cap-truncation (predicate)
  skipped WARNING context-soft-cap-bytes (predicate)
  skipped INFO    read-only-not-enforced (predicate)
```

JSON: `summary.skipped` stays the two-field projection `[{issue_id, reason}]`; the canonical record is
additive in `summary.skipped_detail` and `summary.skipped_by_severity` has exactly the three buckets
`{"ERROR": n, "WARNING": n, "INFO": n}` whose sum equals `len(skipped_detail)`. `schema` stays
`doctor-findings-v1`, and no skip appears in `summary.total`.

```json
"skipped_detail": [
  {"issue_id": "context-hard-cap-truncation", "reason": "predicate",
   "severity": "ERROR", "severity_source": "registry", "provider": ""}
],
"skipped_by_severity": {"ERROR": 3, "WARNING": 3, "INFO": 2}
```

Health mode (`--health`) carries the same keys with `[]` and three zero buckets.

#### `--strict-skips` — the opt-in transition window

`predicate` skips are *not applicable* (a project without `context_soft_cap_bytes` has no defect)
and must never fail a run. `doctor.detector-unavailable` is different: it means the environment
prevented a check the project may well need. Today that finding is `INFO` and never fails `--strict`.

`--doctor --strict-skips` raises exactly those findings from `INFO` to `WARNING`:

- **display** shows `WARNING` in the finding line;
- **the existing `--strict` rule** then applies unchanged, so `--doctor --strict-skips --strict`
  exits 1 on a runtime skip;
- the exit matrix itself is untouched — `--doctor --strict-skips` **without** `--strict` still
  exits 0, and `predicate`/`fixed-in` skips never fail in any mode;
- `severity_registry` is left exactly as it is (`_unavailable_finding` is not modified).

Default is **off**, so the behaviour of `--doctor`, `--doctor --strict` and `--doctor --json` is
byte-identical to before the flag existed. The flag is rejected without `--doctor`.

> **Deprecation:** this stricter semantics becomes the **default in the next minor**. Until then it is
> opt-in; CI that wants it early sets `--strict-skips` alongside `--strict`.

Behavior with a disabled tmp-sink: `--doctor` without `--out` runs normally (stdout/JSON complete); `command`
detectors that would write below the sink are skipped (`detector-unavailable`), stdout-only commands
(`--check --dry-run`) still run, and the `tmp-sink-outside-repo-or-system-temp` seed is skipped.

Write boundary: like `--cleanup-preview`, `--doctor` forces dry-run and redirects stdout to stderr
before the context is built (no schema-enum update when self-hosting), then marks the run read-only
so the common tail writes neither `sync.log` nor env scripts. Bytecode caches are not written either.

Runtime: the `sync-pending` seed runs `sync.py --check --dry-run` as a subprocess (timeout 60 s per
`command` detector). Expect about 25-30 s on the agent-meta repository itself and about 7 s on a small
project; all other detectors are file reads and take well under a second. Run it deliberately, not in a
tight loop.

## Context Profiles (`context-profile`) — opt-in, unverified

`context-profile: full|compact` (default `full`) is a top-level `project.yaml` key that
bundles the context-density measures of the profile axis; a per-provider scope is available
via `provider-overrides.<Provider>.context-profile`. Resolution precedence per single
setting: explicit sub-setting (`context_file.mode`) > `provider-overrides.<Provider>.context-profile`
> `context-profile` > default. `compact` implies `context_file.mode: compact` only while the
mode is not explicitly set.

`compact` ships **opt-in and unverified**: the role-routing eval that would evidence AC-25
has not run because its `full` baseline (AC-02) was skipped by the user (0f.3,
`SKIPPED-BY-USER`). While no passing `compact` evaluation exists, a sync with
`context-profile: compact` writes the INFO `context-profile.unverified` per compact provider
to `sync.log`; the proof is planned in package 2f (separate user approval with a cost
estimate first). No default changes: a missing key or `full` leaves every render
byte-identical (AC-35). A context file shared by several active providers renders `full` as
soon as one sharer resolves to `full` (safe side, ADR-5), and a requested `compact` is
downgraded with a single WARN `context-profile.shared-file-downgrade` per file, naming the
requesting providers.

The `compact` profile also switches the generated Gemini bootstrap block to its compact
discovery instruction (same registration obligation) even when an explicit
`context_file.mode: full` keeps the entry file itself dense; a shared context file follows
the shared-file downgrade above. Without an opt-in key the full per-role enumeration stays
byte-identical.

`--context-report --profile compact|both` (IC-11) renders the profile into a work directory below
the tmp-sink and reports the `full` ↔ `compact` delta; `--profile compact` injects
`context-profile: compact` into the work-dir *copy* of `project.yaml` only — the project config on
disk is never modified. The profile is a pure switch: the documentation makes no claim beyond
"opt-in, unverified" and does not put the requested profile into the project configuration.

### AC-26 size targets are ESTIMATES

The `compact` size targets of AC-26 (Claude orchestrator ≤ 32 KB; AGENTS.md single provider ≤ 8 KB;
AGENTS.md multi provider ≤ 12 KB and < 32,768 B; Gemini AGENTS.md ≤ 9 KB; Continue always-on rules
≤ 2 KB; Copilot instruction file ≤ 4,000 chars) are **ESTIMATES** (Spec section 11), not
measurements. They are recorded as data: test pins plus the capability config keys
`Codex.context_hard_cap_bytes: 32768` and `Copilot.context_soft_cap_chars: 4000`, surfaced by the
report as the artifact's `cap`/`cap_kind`. The measured values are reported by `--context-report`
and pinned as regression ceilings (`COMPACT_BUDGET_CEILINGS` in `tests/test_context_budgets.py`).
This documentation does **not claim** the targets are met — several are currently missed (a
documented deviation, to be resolved by a later spec revision per AC-26; out of scope here).

## Session Resume & Checkpointing

| Flag | Description |
|------|-------------|
| `--rehydrate` | Read-only resume path: prints the resume context of the newest unfinished session (plan/task/checkpoint identity, next open task, drift). Writes nothing, runs no sync, and exits 0 even when there is nothing to resume. |
| `--checkpoint` | Write mode: appends one checkpoint to the session store (`.meta-viz/checkpoints/` — the framework default of `progress.checkpoint-dir` — plus its progress write-through under `.meta-viz/progress/`, the default of `progress.dir`; both are overridable via the top-level `progress` block in `.meta-config/project.yaml`). Requires `--session-id`, `--task`, `--agent` and `--status`; plan identity is explicit only via `--plan-id` or `--plan <path>`. Exit 1 on missing arguments or a store error, 0 after a successful write. |
| `--session-id ID` | Session id for `--checkpoint` (one file per session under `.meta-viz/checkpoints/`, the framework default of `progress.checkpoint-dir`). |
| `--agent NAME` | Agent name for `--checkpoint`. |
| `--plan PATH` | Plan path for `--checkpoint`; its plan id is derived from the document (or its file-stem slug), never random. Ignored when `--plan-id` is given. |
| `--plan-id ID` | Explicit plan id for `--checkpoint`. Takes precedence over `--plan`. |
| `--description TEXT` | Task description for `--checkpoint`. |
| `--summary TEXT` | Status summary for `--checkpoint`. |
| `--next-step TEXT` | Next step for `--checkpoint`. |
| `--status STATUS` | With `--checkpoint`: one of `completed`, `failed`, `timeout`, `in_progress`. With `--update-plan-ledger`: value for the first `Status:` header line of the plan. |

## Plan Ledger

| Flag | Description |
|------|-------------|
| `--update-plan-ledger PLAN` | Write mode: rewrites the leading task checkboxes and/or the first `Status:` header of `PLAN` (path inside the project root). Mark tasks done with `--task <id>...`, reset them with `--open`, set the status via `--status <s>`. Combine with `--dry-run` for a preview; exit 1 on missing arguments, a missing plan or an unmatched task id. |
| `--task ID...` | Task id(s) for `--update-plan-ledger` (normalized, e.g. `1` or `task-1`); for `--checkpoint` the first id is normalized and recorded. |
| `--open` | With `--update-plan-ledger --task`: reset the task checkboxes to `- [ ]` instead of marking them done. |
| `--status STATUS` | With `--update-plan-ledger`: value for the first `Status:` header line of the plan. See also the Session Resume & Checkpointing section. |
| `--approved-by ACTOR` | With `--update-plan-ledger`: provenance actor for an `APPROVED` status; the only accepted value is `user-instruction` (argparse `choices` → exit 2 otherwise). Requires `spec-plan-workflow.approval.mode: delegated` and a dated status `APPROVED (<YYYY-MM-DD>)`; writes exactly one `> approved-by: user-instruction <date>` line directly below the status. A refused write leaves the plan unchanged and exits 1. |

## Agent Status (`--agent-status`)

`--agent-status` is a strictly read-only, artifact-only status mode (issue #1720):
it aggregates checkpoint, progress, plan-ledger, handoff/recovery and viz
artifacts into one snapshot and prints it. It never writes files, never calls a
provider or messaging API, never opens a network connection, never starts a
subprocess and never executes a live probe. The mode is exclusive with every
other mode and every early/global/modifier flag. Allowed alongside it are the
global flags `--config`, `--no-local-config` and `--harness`; inert companion
flags (e.g. `--write`, `--task`, `--summary`, `--profile`, `--details`) are
accepted and ignored. The four scope/format flags below are valid only with
`--agent-status` or `--status-probe-merge`; using any of them without a status
mode is a usage error (exit 2). `--session` and `--all` are mutually exclusive.
No probe flags belong to this mode (`--probe-response`/`--probe-state` with
`--agent-status` are exit 2); a live probe is a separate, opt-in mode
(`--status-probe-merge`).

| Flag | Description |
|------|-------------|
| `--agent-status` | Print the read-only artifact-only agent status snapshot (checkpoint, progress, plan ledger, handoff, viz) in the configured format/detail. Exit 0 even without sources or config (missing/corrupt sources become `SourceGap` entries); config findings are written to stderr, stdout stays pure render output. With `agent_status.enabled: false` prints nothing and exits 0. |
| `--session ID` | With `--agent-status` or `--status-probe-merge`: read only this session id. An unsafe session id (path separators, `..`, absolute path, empty) is rejected with exit 1; the value is never passed to the checkpoint store. Combining it with `--all` is a usage error (exit 2). |
| `--all` | With `--agent-status` or `--status-probe-merge`: aggregate all sessions instead of the newest one (`scope: "all"`, `session_id: null`). Mutually exclusive with `--session`. |
| `--format {table,list,compact,json}` | With `--agent-status` or `--status-probe-merge`: output format, overriding `agent_status.format` (config whitelist is `table`, `list`, `compact`; `json` is CLI-only). `json` emits exactly one parseable JSON object on stdout with no banner. |
| `--detail {summary,normal,full}` | With `--agent-status` or `--status-probe-merge`: detail level, overriding `agent_status.detail`. Distinct from the progress flag `--details`: exact spellings win, ambiguous abbreviations are rejected with exit 2. |

Exit codes for `--agent-status`:

| Exit | Meaning |
|------|---------|
| 0 | Run completed, including empty/missing/corrupt sources and config findings (fail-soft). Also `agent_status.enabled: false`. |
| 1 | Runtime error: unsafe `--session` value, a config load error, or an invalid harness. |
| 2 | Usage error: mode/flag conflict, stray scope flag without a status mode, stray probe flag without `--status-probe-merge`, `--session` together with `--all`, or an invalid `--format`/`--detail` choice. |
| 3 | Framework checkout missing or not a git checkout (`git submodule update --init .agent-meta`). |

The status view library (`scripts/lib/status_view.py` and its internal
`status_view_*` modules) is read-only: it imports no write/lock/network/subprocess
APIs and has no provider-specific branches. Missing, unavailable or deviating
sources are reported as `SourceGap` entries in the output, never as a crash.

## Status Probe Merge (`--status-probe-merge`)

`--status-probe-merge` is a separate, strictly local read-only status mode
(issue #1720): it reads pre-delivered probe response texts from files or stdin
(or a probe state), collects the artifact snapshot fresh via `collect_status`
and merges both with `status_probe.merge_probe_results` before rendering with
`render_merged_status`. It never executes a probe, never calls a provider or
messaging API, never opens a network connection, never starts a subprocess and
never writes files. The mode is exclusive with `--agent-status` and with every
other mode and every early/global/modifier flag. Allowed alongside it are the
global flags `--config`, `--no-local-config` and `--harness` plus the probe
input flags below; inert companion flags (e.g. `--write`, `--task`, `--summary`,
`--profile`, `--details`) are accepted and ignored. Handler order (F5): resolve
config (with `agent_status.enabled: false` stdout stays empty and exit is 0
**without** any probe file/stdin I/O) → read/validate probe input (unreadable
file or invalid UTF-8 → exit 1 on stderr, no traceback, before
`collect_status`) → `collect_status` → config-missing gap → merge → render.
Probe errors (timeout/invalid/unavailable/empty) are rendered as `SourceGap`
entries and `sources.probe` (`ok`/`empty`/`unavailable`), never as exit
errors. Without a resolvable config no setup wizard runs (documented defaults
plus a config-missing `SourceGap`).

| Flag | Description |
|------|-------------|
| `--status-probe-merge` | Print the read-only merged status snapshot (artifact base plus probe responses or probe state) in the configured format/detail. Exit 0 even for probe errors, missing sources or missing config; config findings are written to stderr, stdout stays pure render output. With `agent_status.enabled: false` prints nothing and exits 0. |
| `--probe-response PATH\|-` | With `--status-probe-merge`: read pre-delivered probe response texts (UTF-8) from `PATH` or `-` (stdin, at most once). Repeatable and mixable (`-` may be combined with file paths). An empty response file/stdin is allowed and yields the `unavailable` probe source with a `SourceGap(probe, unavailable)`. Mutually exclusive with `--probe-state`; unreadable files or invalid UTF-8 exit 1 with a stderr message and no traceback before `collect_status`. |
| `--probe-state {unavailable,empty}` | With `--status-probe-merge`: record the probe source without response texts. `unavailable` = no probe tool declared (missing/empty capability) plus the standard `SourceGap(source="probe", kind="unavailable", message="live probe unavailable: no probe tool declared; artefact-only view")`; `empty` = no running rows to probe, no gap. Mutually exclusive with `--probe-response`; invalid choices exit 2. |

Exit codes for `--status-probe-merge`:

| Exit | Meaning |
|------|---------|
| 0 | Run completed, including missing/empty/corrupt artifact sources, config findings, and probe timeout/invalid/unavailable/empty responses (fail-soft). Also `agent_status.enabled: false` (stdout empty, no probe I/O). |
| 1 | Runtime error: unsafe `--session` value, a config load error, an invalid harness, or an unreadable/invalid-UTF-8 `--probe-response` input. |
| 2 | Usage error: mode/flag conflict, `--agent-status` combined with `--status-probe-merge`, stray scope or probe flag without its mode, `--session` together with `--all`, `--probe-response` together with `--probe-state`, `-` more than once, or an invalid `--format`/`--detail`/`--probe-state` choice. |
| 3 | Framework checkout missing or not a git checkout (`git submodule update --init .agent-meta`). |

The probe layer (`scripts/lib/status_probe.py` and its internal
`status_probe_merge`/`status_probe_render` modules) is pure local Python: it
imports `status_view` one way, uses no messaging/network/subprocess/write APIs
and has no provider-specific branches. Probe responses are untrusted data; they
are validated, sanitized best-effort for host paths/secrets and rendered as
`SourceGap` entries, never executed as actions. Validation rejects overlong text
fields (`invalid`, no truncation, F2); merged `blocked` rows without a non-empty
reason produce `SourceGap(probe, missing)` (F3); `progress` appears only in
`json` and `detail=full` (F4). Neither status mode stops, interrupts, closes,
injects input, wakes, restarts, rescues or reconciles workers/sessions — only the
query-only/read-only path (#1672). The prompt-side live-probe protocol is
`status-query-v1` / `status-response-v1` with `response_contract` and
`reply_within_seconds: 60`, one query per running target, a 60 s total budget
and no retry; merge precedence is
`probe > checkpoint > ledger > progress > handoff > viz` and `role` may be
supplied by a probe response.

## Status Provider Matrix (`/status`)

The `/status` command is rendered per provider purely from the capability flags
`commands` and `worker_status_probe_tools` in
`config/provider-capabilities.yaml` — capability-driven, no provider-name
branching (`provider == ...`) in the library, CLI or command. All ten providers:

| Provider | `commands` | `worker_control_tools` | `worker_status_probe_tools` | `/status` behavior |
|---|---|---|---|---|
| Claude | `true` | `["SendMessage", "TaskStop"]` | `["SendMessage"]` | Artifact + optional live probe (Dual-Use: `SendMessage` is also in `worker_control_tools`; contract: exactly one query, no control; `allowed-tools` gains `SendMessage`; `TaskStop` stays forbidden) |
| Opencode | `true` | `[]` | `[]` | Artifact view + hint via `--status-probe-merge --probe-state unavailable`; no probe tool |
| Gemini | `true` | `["send_message"]` | `["send_message"]` | Artifact + optional live probe (Dual-Use: `send_message`; TOML command without `allowed-tools` field; `surface_verified_state.commands: UNVERIFIED`) |
| Continue | `true` | `[]` | `[]` | Artifact view + hint via `--status-probe-merge --probe-state unavailable`; no probe tool |
| Copilot | `true` | `[]` | `[]` | Artifact view + hint via `--status-probe-merge --probe-state unavailable`; no probe tool |
| Mammouth | `true` | `[]` | `[]` | Artifact view + hint via `--status-probe-merge --probe-state unavailable`; no probe tool |
| ZCode | `true` | `[]` | `[]` | Artifact view + hint via `--status-probe-merge --probe-state unavailable`; no probe tool |
| Codex | `false` | `["send_input", "close_agent", "wait_agent"]` | `[]` | No `/status` command (`commands: false`); CLI fallback `--agent-status`; `send_input`/`close_agent`/`wait_agent` are control/non-query tools (intentionally `[]`) |
| KimiCode | `false` | `[]` | `[]` | No `/status` command; CLI fallback `--agent-status` |
| Hermes | `false` | `[]` | `[]` | No `/status` command; CLI fallback `--agent-status` |

Counts: 7 providers with `commands: true` (command rendered), 3 with
`commands: false` (no command, CLI fallback only); 2 with a non-empty
`worker_status_probe_tools` list (Claude, Gemini), 8 empty.

- **Dual-Use:** `SendMessage` (Claude) and `send_message` (Gemini) also live in
  `worker_control_tools` because no separate read-only query tool exists. The
  command contract restricts use to exactly one query per running worker and
  forbids any control; there is no exclusivity guarantee over the lists — the
  command contract and the invariant test enforce the semantic split.
- **Control/non-query tools (F9):** Forbidden in `worker_status_probe_tools`;
  verified names: `TaskStop`, `send_input`, `close_agent`, `wait_agent`;
  generic guard-name patterns: `interrupt`, `stop`, `kill` (not in the YAML).
- **Not opt-in, not overridable:** `worker_status_probe_tools` is not in
  `opt_in_capabilities` and cannot be overridden via
  `provider-options.<Provider>.capabilities`; it is loaded unchanged by
  `load_provider_capabilities`/`merge_capability_sources`. Missing/non-list/empty
  resolves fail-safe to `[]` (live probe off, artifact-only view).
- **UNVERIFIED caveat:** Declared tool names are not a runtime-verified query
  guarantee; the command surface carries
  `surface_verified_state.commands: UNVERIFIED` (notably Gemini TOML). The live
  probe is best-effort and optional.
- **CLI fallback (no command surface):** Providers with `commands: false` and
  environments without a command surface use
  `python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status` — without live
  probe. The same fallback is documented in `docs/howto/agent-status.md`.

## Progress Reporting

`--progress-report` is read-only, `--progress-update` is the only writer. Both use the
snapshot store `<progress.dir>/runs/<scope>.json` (framework default `.meta-viz/progress`,
top-level `progress` block in `.meta-config/project.yaml`) with one writer per scope file
under an `O_EXCL` lock. The store is a display/projection of the task progress, **not** a
recovery source — `--rehydrate`/`--checkpoint` stay the recovery path. Without a plan the
report reads the store; with `--plan` it projects the plan checkboxes (read-only) and
merges explicit events over the projection. `--progress-report` additionally renders the
`CheckpointStore` session state read-only (`<progress.checkpoint-dir>/<session>.json`,
newest first, completed/total per task identity) and falls back to
`<progress.dir>/current.md` when no session file exists, so progress is visible during a
running operation. An explicit `--session-id` scopes both views and never falls back to
the progress file.

| Flag | Description |
|------|-------------|
| `--progress-report [PLAN]` | Read-only report. `PLAN` (inside the project root) is projected from its task checkboxes and merged with stored events; without `PLAN` the stored events are printed (`--session-id` filters one scope file, otherwise all scopes are aggregated). Also renders the checkpoint sessions (read-only, `.meta-viz/checkpoints`-style store) or the `current.md` progress file as a fallback. Empty output and exit 0 when neither a plan, a store nor a checkpoint session exists. `--style off` or `progress.display.enabled: false` prints nothing. |
| `--progress-update` | Write mode: merges one event into the scope store. Requires `--task` and a scope. Exit 0 on a successful merge (also fail-soft), 1 on invalid input. |
| `--session-id ID` | Scope for both commands; wins over `--plan-id`/`--plan`. |
| `--plan PATH` / `--plan-id ID` | Scope source when no `--session-id` is given. `--plan-id` wins over `--plan`; the plan id is derived from the plan document. `PATH` must exist and lie inside the project root. |
| `--task ID...` | Task id(s); `--progress-update` uses the first one, normalized (`1` and `task-1` hit the same key). |
| `--status STATUS` | One of `pending`, `running`, `blocked`, `done`, `failed`; the aliases `in_progress`→`running`, `completed`→`done`, `timeout`→`failed` are accepted and persisted normalized. |
| `--percent N` | Explicit percentage, `0`–`100`. |
| `--step N` / `--total N` | Step and total units (checkbox-weighted); `step > total` is rejected. |
| `--unit U` | Unit label for the progress cell. |
| `--title T` / `--phase P` / `--agent A` | Event metadata (title, phase, agent name). |
| `--system-scope TEXT` / `--impact TEXT` | Scope and impact of the change (rendered as `scope (impact: …)`). |
| `--details TEXT` / `--eta TEXT` | Free-text details and ETA. |
| `--artifact PATH` | Artifact path of the event; repeatable. |
| `--style STYLE` | Report style: `auto` (default, table only), `bar` (table plus bar), `table`, `text`, `off`. An unknown style falls back to `auto`. |

Display defaults come from the `progress.display` block (`enabled`, `style`,
`show-percent`, `update-interval-seconds`, `table.columns`); the library never polls.

Exit codes:

| Exit | Meaning |
|------|---------|
| 0 | Run completed, including fail-soft warnings (lock timeout, corrupt store, schema gate, target outside the progress directory). |
| 1 | Invalid input, scope or plan: missing `--task`, no scope (`--session-id`/`--plan`/`--plan-id`), unknown status, percent outside `0`–`100`, `step > total`, `--plan` missing or outside the project root. |
| 2 | Usage error: progress flags combined with another mode (e.g. `--checkpoint`) or `--progress-report` together with `--progress-update`. |

## Extensions, Rules, Hooks

| Flag | Description |
|------|-------------|
| `--create-ext ROLE` | Creates an extension file for the specified `ROLE` (or `all`). |
| `--update-ext` | Updates the "managed block" in all existing extension files. |
| `--create-rule NAME` | Creates a template for a provider rule (`.claude/rules/<NAME>.md`). |
| `--create-hook NAME` | Creates a template for a provider hook (`.claude/hooks/<NAME>.sh`). |
| `--create-command NAME` | Creates a template for a provider command (`.claude/commands/<NAME>.md`). |

## Visualization

| Flag | Description |
|------|-------------|
| `--viz` | Generates a static agent visualization (Mindmap + interactive HTML). |
| `--viz-mode {off,static,dynamic,full}` | Sets the level of detail for the visualization. |
| `--viz-only` | Only generates the visualization, skipping the agent sync. |
| `--viz-cleanup` | Cleans up old visualization sessions and logs. |

## Provider Management

| Flag | Description |
|------|-------------|
| `--deactivate-providers [PROVIDER ...]` | Zips and removes the specified provider directories from the project. |
| `--activate-providers [PROVIDER ...]` | Restores the specified providers from backup zips. |
| `--deactivation-status` | Displays the current deactivation status of all providers. |

Provider names are validated strictly (audit finding S27): every argument must be an
exact, case-sensitive key of the provider registry the CLI loads, the `providers` section
of `config/ai-providers.yaml` (its key set is kept equal to
`config/provider-capabilities.yaml` by the three-file invariant test). `all` (any case) or
no argument selects every registered provider; an unknown name, a wrong-case name
(`opencode` for `Opencode`), an empty string or anything containing `/`, `\` or `..` is
rejected with exit code 2 before any backup, removal, restore or `project.yaml` write — no
partial run, no silent fallback. The matching admin routes
(`POST /api/provider-deactivation/{deactivate,activate}`) answer HTTP 400 with the same
message, and reject a `providers` field that is not a JSON array the same way instead of
treating it as "all".

## Backup & Restore

| Flag | Description |
|------|-------------|
| `--backup [PROVIDER ...]` | Creates a timestamped backup of the current configuration and agents. |
| `--backup-label TEXT` | Optional label for the created backup (current spelling). `--label` is a deprecated alias kept for backward compatibility (emits a deprecation hint on stderr). |
| `--restore ARCHIVE` | Restores an environment from a backup archive. |
| `--restore-providers [...]` | Specifies which providers should be considered during the restore. |
| `--force` | Forces overwrite during restore. |
| `--force-user-files` | Only for explicit user approval; agents must ask the user first. Overwrites user-authored agent and command files even when no backup can be written, and deletes context files of inactive providers without asking (only after a successful backup). Without the flag, sync asks per file in a terminal and keeps the file otherwise. |
| `--list-backups` | Lists all available backup archives with metadata. |
| `--delete-backup ARCHIVE` | Deletes a specific backup archive. |
| `--prune-backups` | Deletes old backups according to the defined retention policy. |
| `--prune-sync-backups` | Prunes `*.sync-backup-*` files in managed dirs per the `sync.backup-retention` policy (`keep` 3, `max-age-days` 30, `max-total` 30 by default; the newest per source and non-gitignored files are never removed). With `--dry-run` it only lists `candidates` plus a per-file `selection` reason (`age`/`count`/`total`) as JSON; the effective policy is echoed as `policy`. |

## Cache & Discovery

| Flag | Description |
|------|-------------|
| `--clear-cache` | Clears the outcome cache. |
| `--update-models` | Updates the model library from public provider catalogs. Framework checkout: `config/generated/model-registry.json`; consumer project: only `.meta-config/generated/model-registry.json`. Lists tier models missing from the result (`--json` for one JSON object). Exit 1 without a project config or when the target lies inside the framework. Not combinable with `--dry-run`/`--check`. See [Model Library](../howto/model-library.md). |
| `--adopt-upstream` | With `--update-models` and `model-library.source: local`: imports the framework's models, prices and curation once, without network. Own entries and changed values are kept. |
| `--harness NAME` | Activates a harness from `config/harnesses/<NAME>.yaml` and enforces its write isolation: sync refuses to run when the project root lies outside the harness's declared checkout-root. Overrides the `AGENT_META_HARNESS` environment variable. See [Cross-Harness Dev-Isolation](../guides/cross-harness-dev-isolation.md). |

## Admin UI & External Skills

| Flag | Description |
|------|-------------|
| `--admin` | Starts the Admin UI Server after the sync (Default port: 7420). |
| `--admin-only` | Only starts the Admin UI Server without running the sync. |
| `--admin-port PORT` | Overrides the port for the Admin UI Server. |
| `--add-skill REPO_URL` | Registers a new external skill (Git Submodule Add + Config entry). |
| `--skill-name NAME` | Sets the name for the newly added skill. |
| `--source PATH` | The source path within the skill repository. |
| `--role ROLE` | The agent role name to which the skill is assigned. |
| `--entry FILE` | The entry file for the skill. |

## Routing Scenario Check (`scripts/run_role_routing_eval.py`)

`scripts/run_role_routing_eval.py --check` is the free rule-level routing check of
`SPEC-intent-routing-manifest` IC-15. It compares the routing scenarios with the
trigger rules (`exact`/`token`) and the effective routing model. It performs **no
provider call, no network access, no model-class resolution, no cost estimate and no
price file read** and is safe in CI, CLI and tests. It is not `sync.py --check`.

| Flag | Description |
|------|-------------|
| `--check` | Run the rule-level check and exit. Without `--project` it loads the one routing catalog `tests/routing-llm-eval/roles/catalog.generated.yaml` + `roles/catalog.manual.yaml`, the framework routing model, all pipelines with signals, the framework collision baseline and `tests/routing-llm-eval/roles/trigger-baseline.yaml`. Prints one line per situation (`eindeutig`, `mehrdeutig`, `irreführend`, `kein Treffer`), then `heldout`, `ASK`, `aufgelöst`, `übersprungen` (count plus skipped case ids) and errors; ends with “Die Prüfung belegt eindeutige Daten, nicht das Verhalten eines LLM.” |
| `--project PATH` | With `--check`: check `PATH/.meta-config/routing-scenarios.yaml` against the project's effective routing model (`PATH/.meta-config/project.yaml`), effective pipelines and project collision entries. Cases whose target is inactive in the project (or a pipeline without signals) are skipped and counted. There is no trigger baseline in a project, so every non-heldout, non-`ASK` `irreführend` case is an error. A missing scenario file prints `keine Szenarien: <path> fehlt` and exits 0. Project ids must start with `x-`; `--project` without `--check` has no effect. |

Exit codes for `--check`:

| Exit | Meaning |
|------|---------|
| 0 | Check passed (including a missing project scenario file: `keine Szenarien`). |
| 1 | Check findings: unknown target, model violation, or `irreführend` above the baseline (in the framework run) / any non-heldout, non-`ASK` `irreführend` in a project run. |
| 2 | Unreadable or invalid scenario/catalog file (`schema` != 1, invalid YAML, duplicate id, missing `x-` prefix, task starting with `-`, malformed `expected`) or unloadable project/model configuration. |

**Trigger baseline.** `tests/routing-llm-eval/roles/trigger-baseline.yaml` stores the
measured framework counts: `schema: 1`, `measured: <date>` and `counts` for the four
situations (`eindeutig`, `mehrdeutig`, `irreführend`, `kein Treffer`); measured
2027-01-02: 486 / 122 / 32 / 119. Only `irreführend` is locked (it must not grow); the
other counts are informational. Re-measure with
`python3 scripts/run_role_routing_eval.py --check` after any trigger or pipeline change.
`heldout` and `ASK` cases count in their own lines, not in the baseline. Older
`roles/baseline/` measurements remain history but are not comparable with the merged
catalog (different corpus hash). See `tests/routing-llm-eval/README.md` and
`docs/guides/framework-reference.md` (section 7, project scenarios).

## Review Selection Check (`scripts/select_specialists.py`)

`scripts/select_specialists.py` is the read-only control script of
`SPEC-intent-routing-manifest` IC-12/IC-13 (user decision 11: it checks the
specialist selection against changed files only, never against request text).
`code-reviewer` calls it when its provider exposes the `subagent-shell`
capability; in projects it lives in the agent-meta submodule
(`{{AGENT_META_REL_PATH}}scripts/select_specialists.py`).

```bash
python3 scripts/select_specialists.py --base HEAD
```

| Argument | Meaning |
|---|---|
| `--base REF` | Required. Resolves `REF` to a commit with `git rev-parse --verify --quiet --end-of-options <ref>^{commit}`. The changed files are `git diff --name-only -z <commit>` plus untracked files from `git ls-files --others --exclude-standard -z` (deduplicated, in that order). |

- Accepts **only** `--base` (`argparse` with `allow_abbrev=False`); any other
  argument or a missing/invalid ref exits 2 with a message on stderr.
- Resolves the effective routing model for the current project directory
  (`.meta-config/project.yaml` is loaded when present) and evaluates only the
  `review` selection with `select_specialists`.
- Output: one line per selected role as `<role> [<rule-id>]: <matching files>`
  (framework rules keep their ID, fragment rules appear as `<source>:<id>`),
  then one `(inactive)` line per matched inactive role, then
  `open rules: <id>, ...` when rules with a `when` condition matched. Exit 0
  on success, 2 on input errors.
- Writes nothing; it never takes a task or request text.
