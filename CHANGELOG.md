# Changelog

## [Unreleased]

### Added

- **Intent routing stage 6c: project complexity scales (`SPEC-intent-routing-manifest` IC-17; AC-28, AC-33, AC-37 (fall 26), AC-70–AC-72):** projects extend the complexity scale and change single matrix cells in `.meta-config/project.yaml`. `routing-extensions.complexity.levels` takes own classes (`x-` prefix, an uppercase letter and up to seven letters or digits, at most four) with `after`, `base`, `short` and `takes`/`criteria`, and refines framework classes with `criteria` only; `routing-overrides.complexity.default` sets the project default; `routing-overrides.selections.implement.cells` overrides single cells (`size`, `level`, `role`, `replaces`; `role` is a known role other than `orchestrator`). New module `scripts/lib/routing_scale.py` (`merge_scale`, `known_rule_levels`, `ScaleResult`); the resolver merges the project entries, and effective entries show up as sources (`complexity.<class>`, `complexity.default`, `implement.<size>/<class>` in the sync overview line `routing-overrides: in effect: ...`). A project class inherits the framework column of its `base` (OE-24); without a project entry every generated file stays byte-identical. An error in project data (`routing.invalid-scale`) lets the framework scale apply as a whole. A reference to a framework class that was removed or renamed is grace drift (`routing.scale-drift`: the sync continues with the fixed IC-17 fallback, saving newly introduced drift answers HTTP 400/`ValueError`, existing drift elsewhere stays saveable), while an unknown `x-` name is an error; `base` must equal `after` or be the framework class directly above `after` (a class in between is drift, below `after` is an error, OE-23); `takes` from the class with `floor-for` never counts; a project rule naming a dropped framework class loses that name and rests when no class is left, while an unknown `x-` name stays an error (OE-25). New warnings `routing.cell-outdated` (`replaces` names an outdated framework role; the project cell stays effective until `replaces` is set to the new framework value) and `routing.floor-role-changed` (a cell at or above the floor class names another role). Unquoted `yes`/`no` keys in `project.yaml` are read as names via `plain_keys` (OE-22). `complexity` is allowed only in the `routing-extensions` envelope (skill and plugin fragments report `routing.field-not-allowed`; an envelope carrying only `complexity` is valid); `config/project-config.schema.json` covers the three blocks. **Rule for the framework itself:** whoever removes, renames or moves a criterion or class names the old and the new name in the CHANGELOG. Docs: `docs/guides/framework-reference.md` (new section "Projektangaben zur Skala (Etappe 6c)" with the IC-17 example and fallback table); plan ledger in `docs/plans/2027-01-01-intent-routing-stage-6c-plan.md`.
- **Intent routing stage 6b: implementation role from size and complexity (`SPEC-intent-routing-manifest` IC-10, IC-12, IC-13, IC-17; AC-28, AC-33–AC-35, AC-38, AC-56, AC-63–AC-69, AC-73):** `config/routing/manifest.yaml` gains the `complexity` scale and `selections.implement` (`pick: one`). The scale carries `default` (`C2`), `order` (`C1`–`C4`), the `floor-for: [sensitive, contract]` floor class and 14 yes/no criteria with example and counter-example per criterion (plus `path-floor`); class names are data, not code. `selections.implement` has the rules `frontend` (`tsx/jsx/vue/svelte/css/scss`, S/M, C1/C2 → `frontend-component-engineer`) and `refactoring` (`when: Umbau ohne Verhaltensänderung`, L/XL, C2 → `refactoring-specialist`), a full size × class matrix (`S`: junior/junior/senior/senior; `M`: developer/developer/senior/senior; `L`: developer/senior/senior/senior; `XL`: developer/senior/principal/principal) and a `fallback` chain; `principal-developer` keeps its escalation gate. New module `scripts/lib/routing_complexity.py` (`complexity_findings`, `build_scale`, `render_rating`, `is_raised`, `plain_keys` for YAML `yes`/`no` keys); `scripts/lib/routing_selection.py` gains `pick: one` evaluation (`effective_level`, `cell_role`, `cell_chain`), formal `check_rating`, `matrix_clamp_warnings`, `render_matrix` and `developer_variables`. `_rating.md` (grid from high to low, size/uncertainty/plan/rating rules, limit 8,500 bytes, `routing.budget` on excess) is written next to `_selections.md` for providers with detail files and referenced by `RATING_PATH`; providers without detail files get the short texts instead. Pipeline stages `bugfix/fix`, `refactor/implement`, `concept-driven-dev/implement` and `feature-lifecycle/implement` (plan-driven, `allowed_agents` removed in the framework) use `select: implement`; `bugfix/root-cause` asks for the affected files. New `plan_agents` (project `allowed_agents` else all active roles except `orchestrator`) governs plan-stage roles; a plan may raise, never lower the matrix; `rework_from` points at the role that changed the file. Templates orchestrator 8.28.0, junior-developer 1.9.0, senior-developer 1.12.0, developer 4.12.0 and bug-feature-analyzer 1.8.0 take their texts from the manifest (`DEVELOPER_MATRIX`, `COMPLEXITY_DEFAULT`, `COMPLEXITY_FLOOR`, `COMPLEXITY_SHORT`, `STRONGER_CRITERIA`, `RATING_PATH`; `SELECTIONS_ENABLED` gates detail-file availability); `bug-feature-analyzer` reports `ROOT_CAUSE`; `rules/1-generic/spec-plan-workflow.md` points to §4. Catalog: 60 `rating` cases (`g-*`, 8 held-out) and 10 `s-impl-*` selection cases, formally checked by `run_role_routing_eval.py --check` only (no model run before stage 9). New sync warning `routing.matrix-clamped` when `model_range` lowers a matrix role below its tier. **Changed behaviour:** `bugfix` and `refactor` no longer always use `developer`: small tasks get cheaper, while tasks at C3, C4 and from L onward get more expensive; direct tasks follow the same matrix. **Escape routes per project:** `quality-pipelines.overrides.<pipeline>.stages.<id>.select: null` or turning developer tiers off (everything then goes to `developer`); overall Git revert. Measured (`--profile full`): orchestrator shrinks by 227 bytes for every provider against HEAD (-177 against the stage start), `_rating.md` is 6,737 bytes (limit 8,500), no context-budget pin raised. Docs: `docs/guides/quality-pipelines.md`, `docs/guides/framework-reference.md` (including regenerated role catalog), `docs/guides/setup/instantiate-project.md` (regenerated table), `docs/agent-mindmap.md`, `docs/concepts/2026-12-15-complexity-tier-routing-concept.md`, `docs/specs/2026-12-15-complexity-tier-routing-spec.md`, `tests/routing-llm-eval/README.md`; plan ledger and measurements in `docs/plans/2027-01-01-intent-routing-stage-6b-plan.md`.
- **Intent routing stage 6a: review specialists (`SPEC-intent-routing-manifest` IC-10, IC-12, IC-13, IC-16; AC-28, AC-32–AC-37, AC-39, AC-40, AC-46, AC-53–AC-55, AC-57–AC-62, AC-65):** reviews now select specialist reviewers by changed files. `config/routing/manifest.yaml` gains `selections.review` with the rules `ui`, `database`, `backend` and `security` plus shared `path-groups` (`sensitive`, `delivery`, `contract`); the old `config/routing/reviewers.yaml` is deleted and its role mapping lives in the manifest. New pure module `scripts/lib/routing_selection.py` validates selections and path groups (`selection_findings`), evaluates them by file list (`select_specialists`, returning active roles with security roles first, inactive roles, undecided `when` rules, rule reasons and complexity), renders `_selections.md` (`render_selections`, usage rules, path groups and one table per selection) and names users (`selection_users`, `path_group_users`). Pipeline stages gain the optional fields `select: <selection>` (only `sequential`, `loop`, `plan-driven`, `conditional`) and `rework_from: <stage-id>` (only `loop`, rework to the role that changed the file, else the generator); new `pipeline.invalid-selection` findings (unknown selection, disallowed mode, missing/self `rework_from`) abort the sync without grace period (save HTTP 400). `_merge_stage` drops an inherited `select` when the stage role differs (loop: the critic) and an inherited `rework_from` when the resolved generator differs; `select: null` removes it explicitly, list-form overrides inherit neither. Framework pipelines use it: `bugfix/review` (`select: review`, `rework_from: fix`), `refactor/review` (`select: review`, `rework_from: implement`), `concept-driven-dev/review-req` (`rework_from: implement`) and `concept-driven-dev/review-quality` (`select: review`, `rework_from: implement`); `feature-lifecycle` gets no review stage and its description no longer promises one. `sync_pipeline_detail_files` writes `_selections.md` into the pipeline-details directory for every provider with detail files (variable `SELECTIONS_PATH`), adds stage marks ``Auswahl: `<name>` `` and ``Nachbesserung: Rolle aus `<stage>` `` only for those providers, and warns `routing.budget` when the file exceeds 6,000 bytes. New `scripts/select_specialists.py --base <ref>` checks the `review` selection against `git diff --name-only -z <commit>` plus untracked files (exit 0/2); `code-reviewer` and `database-reviewer` reference `_selections.md`, `code-reviewer` reports `MISSING_SPECIALISTS` and uses the script when shell-capable. Fragments: skill and plugin fragments may add rules to existing selections (skill only its own role, plugin only framework roles and `pick: all`; no `path-groups`), project `routing-extensions` may add rules, create selections (`pick: all`) and append path-group patterns (1–10 per fragment and group, at most 25 per group; no new groups); contributed rules get the merged ID `<source>:<id>`. `routing-overrides.selections.<name>.disable-rules` disables framework rules by ID and fragment rules by `<source>:<id>`; unknown IDs are `routing.invalid-entry`. Admin UI/API: `GET /api/routing/model` exposes `selections`, `path_groups`, `selection_users` and `active_roles`; new read-only `POST /api/routing/select` (validates `{selection, files?, size?, complexity?}`, rejects `task` and unknown keys with HTTP 400) drives the new Selections panel (per-selection table Rule/Source/Condition/Roles/Users, textarea "Files, one per line", button "Check selection", `role="status"`); the pipeline stage editor offers `Selection` (modes allowing it) and `Rework from` (loop only), writing `null` for "none"; removing a project-only selection still used by a pipeline stage answers HTTP 409 `in_use` with `used_by`. New warnings: `routing.security-role-inactive` (active pipeline uses a selection naming an inactive security role; this repo warns on every sync because all five review specialists are inactive), `routing.security-rule-disabled` (security rule disabled or a framework stage loses a security selection), `routing.selection-size` (more than eight active roles in a `pick: all` selection), `routing.budget` (`_selections.md` over 6,000 bytes). **Changed behaviour:** reviews run matching specialists before the stage role when those specialists are active; each costs an agent run (for `Form.tsx` 3 runs in round 1, 5–7 with rework/round 2; with `security-auditor` 4 in round 1 and 7–9). **Escape routes per project:** `quality-pipelines.overrides.<pipeline>.stages.<id>.select: null` (or `rework_from: null`), `routing-overrides.selections.<name>.disable-rules: [...]`, or a full switch-off via Git revert. Docs: `docs/guides/quality-pipelines.md`, `docs/guides/framework-reference.md` section 7, `docs/api/admin-ui-reference.md`, `docs/api/cli-reference.md`; plan ledger and measurements in `docs/plans/2027-01-01-intent-routing-stage-6a-plan.md`. Context budget (IC-10, `--profile full`, orchestrator): max growth +157 bytes (KimiCode) against the start measurement, ≤ 250 at the narrowest provider; no new `tests/test_context_budgets.py` pin.
- **Intent routing stage 5: one routing catalog and free rule-level scenarios (`SPEC-intent-routing-manifest` IC-15):** the two routing catalogs are merged into one under `tests/routing-llm-eval/roles/` (`catalog.generated.yaml` + `catalog.manual.yaml`); the deleted `scripts/gen_routing_llm_eval_catalog.py` and the root `catalog.generated.yaml`/`catalog.manual.yaml` are gone, while root `catalog.behavior.yaml` keeps the behavioral cases only. `scripts/gen_role_routing_eval_catalog.py` now also generates `kp-<pipeline>-NN` cases for every unambiguous pipeline signal (28 generated), `mp-*` carries the 21 moved pipeline cases, and `catalog.manual.yaml` adds the 24 core and 12 `heldout` scenarios. New module `scripts/lib/routing_scenarios.py` (`load_scenarios`, `scenario_problems`, `owned_triggers`, `trigger_situation`, `check_scenarios`) validates cases and computes the trigger situation without a model. `scripts/run_role_routing_eval.py --check [--project PATH]` checks known targets, `accept`/`not`, trigger situations and the `irreführend` baseline fully offline (no provider, no network, no price file); exit codes 0/1/2, a missing project file prints `keine Szenarien` and exits 0, inactive project targets are skipped and counted. Projects write their own cases (ids prefixed `x-`, tasks must not start with `-`) to `.meta-config/routing-scenarios.yaml`. New `tests/routing-llm-eval/roles/trigger-baseline.yaml` records the measured framework counts (2027-01-02: eindeutig 486, mehrdeutig 122, irreführend 32, kein Treffer 119; only `irreführend` is locked, `heldout`/`ASK` have their own lines); old `roles/baseline/` measurements stay valid history but are not comparable with the merged catalog, and `gen_promptfoo_config.py --check` plus `gen_role_routing_eval_catalog.py --check` remain the freshness gates. Docs: `tests/routing-llm-eval/README.md`, `docs/api/cli-reference.md` (`run_role_routing_eval.py`), `docs/guides/framework-reference.md` (project scenarios); the old concept `docs/concepts/planned/orchestrator-routing-test-suite.md` is marked superseded by IC-15.
- **Intent routing stage 3: routing fragments (`SPEC-intent-routing-manifest` IC-3, IC-4, IC-5, IC-7):** project roles, approved skills and active plugins now carry routing lines. `config/skills-registry.yaml` → `skills.<id>.routing` and `config/plugin-catalog.yaml` → `<plugin-id>.routing` hold a versioned fragment (`schema: 1`, `roles`), a project adds triggers through the new project section `routing-extensions` (project-writable, also accepted by `POST /api/routing/preview`), and `project-roles.<r>.routing` is validated like a framework entry. New module `scripts/lib/routing_fragments.py` (`collect_sources`, `RoutingSource`, `CollectedSources`, `protected_hits`); it owns `_FIELDS` and the entry check, `validate_routing_entry` stays as a re-export in `scripts/lib/routing_manifest.py`. Merge order: owner, plugins by id, extension, override; contributions only append `triggers` (case-insensitive dedupe; plugin at most 4 per role, extension 12), contributions do not apply to `name_only` roles, and `RoutingModel.skill_targets` adds active skill roles as targets. A skill fragment may only name its own role, needs `approved: true` (otherwise WARNING `routing.skill-not-approved`), `triggers`, at least one example and at most `priority: 50`; a plugin fragment may only name framework roles. A trigger that diverts requests from a security-critical role (the framework triggers of `tier-override-policy.security-critical-roles`) is `routing.protected-trigger`: an error (sync abort) in a skill or plugin fragment, a WARNING in `routing-extensions`, `project-roles` and `routing-overrides`; a trigger the framework already lists for the same role is stock and stays allowed. New immediate error `routing.owner-conflict` for two owners of one role. `routing-details.md` now names the `sources` per role. A project catalog overlay (`.meta-config/plugin-catalog.yaml` or inline `plugin-catalog:`) may set `routing` only for the project's own plugins; for a framework plugin id the save and the sync abort with `PLUGIN_OVERRIDE_FORBIDDEN` and point to `routing-overrides` (`validate_catalog_overrides(overrides, *, source, framework_ids)` in `scripts/lib/plugin_lifecycle.py`); `load_plugin_catalog` no longer merges the inline `plugins:` wrapper key into the catalog. New consistency check `check_routing_fragments` (all shipped fragments, inactive ones included) and sync-end check `check_routing_targets` (WARNING `routing.target-missing` for an active skill role without a wrapper file), both in `scripts/lib/consistency/routing_fragments_check.py`. The Routing view in the admin UI shows the origin of each role field from `model.sources` (`Framework`, `Override`, `Framework + plugin <id>`, `skill <id>`, `Project`, `Default`). Guide: `docs/guides/framework-reference.md`, section 7 "Routing-Fragment schreiben"; reference: `docs/api/admin-ui-reference.md` (Routing).
- **Intent routing stage 2: routing manifest (`config/routing/manifest.yaml`, ADR 0027, `SPEC-intent-routing-manifest`):** the routing data of the framework roles now lives in one file. `triggers`, `examples`, `not_for`, `priority` and `intents` sit in `config/routing/manifest.yaml` → `roles.<r>`; the intent vocabulary (`intents`, 16 entries, `schema: 1`) moves there from the deleted `config/routing/intents.yaml`. `addressability`, `name_only_reason`, `orchestrator_only`, `size_class`, `direct_dispatch*` and `parallel` stay in `config/role-defaults.yaml` → `roles.<r>.routing` (rights, activation and model choice read them there). The new leaf module `scripts/lib/routing_source.py` (`MANIFEST_FILE`, `MANIFEST_FIELDS`, `load_routing_manifest`, `load_routed_roles`, `manifest_location_findings`) merges the manifest fields into `roles.<r>.routing`; every reader takes `load_routed_roles` or the `RoutingModel`, and only the legacy form of project roles still reads `routing_patterns`. A field in the wrong file is `routing.field-not-allowed`, a keyword role without a manifest entry `routing.missing-entry`, an unknown manifest entry `routing.unknown-role`. The move changes no generated file: `tests/fixtures/ac01-baseline` stays byte-identical, only the copies of the changed conventions rule (`rules/2-platform/agent-meta-conventions.md`) change on sync.
- **`not_for` in `routing-overrides.roles.<r>` and in the manifest:** a list of at most three cases `{"when": <text>, "delegate_to": <role|pipeline:<name>>}` (`delegate_to` optional). An unknown, own, `orchestrator` or unknown-pipeline target aborts with `routing.unknown-delegate`; a chain that hands the same case back to its start aborts with `routing.not-for-cycle`; an inactive delegate target is dropped with the INFO line `routing.not-for-target-inactive`. The routing line carries `not:<when>><target>` as an optional fifth field, and `routing-details.md` shows `not_for`, `orchestrator_only` and `sources` only when set (otherwise the file stays byte-identical).
- **`routing.budget` warning:** when the mean role line of a compact routing block exceeds 140 bytes, sync reports `routing.budget` and names the five longest roles; nothing is trimmed, and `format: json` is not checked.
- **Pipeline deletion guard for delegated pipelines (AC-61):** removing or disabling a project pipeline that any `not_for.delegate_to: pipeline:<name>` still points at (project overrides or framework manifest) answers HTTP 409 with the entry (`routing-overrides.roles.<r>.not_for`).
- **Model source allowlist (`SPEC-model-source-allowlist`, #1776):** new positive source allowlist `orchestrator.allowed-sources` and `orchestrator.provider-overrides.<P>.allowed-sources` with the four source tokens `tiers|free|preferred|local` (named modes: local-only `[local]`, free-only `[free]`, local+free `[local, free]`, tiers-only `[tiers]`; provider list replaces the global list wholly; absent/`null` = unrestricted) plus `apply-to-orchestrator` (default `false`, provider per-key inherited) which optionally applies the allowlist to the orchestrator's own resolution. Excluded sources compile to the existing `ignore-*` flags (no new resolution path, no local fallback added); hard validation adds `allowed-sources.invalid`, `.empty`, `.unknown-source`, `.flag-type`, `.ignore-conflict`, `.local-workers-conflict` and `.override-all-conflict` (HTTP 400 in the admin pre-write guard); consistency adds `model-source-allowlist.inherit-shadow`, `.unclassified-override` and `.literal-override` WARN checks plus an extended `model-routing.summary`; `local-workers` and `model-override-all` conflict checks and the admin UI General/Provider editors cover both keys. Backward compatible without the new keys (no prompt/template or golden re-pin).
- **`/status` command and read-only status CLI modes (#1720, SPEC-status-command):** new generic slash command `/status` (prompt-only, read-only) plus the artifact-only CLI modes `--agent-status` and the separate local merge mode `--status-probe-merge` (`--probe-response PATH|-`, `--probe-state {unavailable,empty}`). Aggregates checkpoint, progress, plan-ledger, handoff and viz artifacts into one snapshot in `table`/`list`/`compact`/`json` with `summary`/`normal`/`full` detail, fail-soft `SourceGap` entries, liveness classification with shared `resolve_liveness_thresholds`, and an optional capability-gated live probe (`worker_status_probe_tools`, query-only `status-query-v1`/`status-response-v1`, 60 s budget, no retry) documented in `docs/howto/agent-status.md`, `docs/api/cli-reference.md` and the new schemas `schemas/status-query.schema.json`/`schemas/status-response.schema.json`. Additive only: the 26 existing commands render byte-identical and Q2=A documents proactive renderer usage without changing `snippets/orchestrator/status-table.md` or orchestrator templates.
- **Native ask-user default for every user question (#1767):** all questions to the human now use the active provider's native ask-user tool first (`ask-user-default` rule + shared `snippets/agents/ask-user-default.md` directive, injected from `config/provider-tools.yaml` and `ask_user_tool` capability, never a provider literal in generic templates); plain text / relay block is only a one-shot fallback when the tool is absent, denied, auto-dismissed, empty or not offered (subagent/headless). Canonical #1113 limits (one question per gate, header ≤ 12, question ≤ 500, 2–5 options, label ≤ 80, description ≤ 200), no retry/polling/invented answer, and policy (`orchestrator.unknown-fallback.ask-user`) vs. capability separation stay intact. Rules (`brainstorming-gate`, `spec-plan-workflow`, `lifecycle-tasks`, `plan-ledger`) and roles (`developer` 4.11.0, `frontend-component-engineer` 0.7.0, `ideation` 1.17.0, `bug-feature-analyzer` 1.7.0, `agent-meta-manager` 2.5.0, `orchestrator` 8.25.0) reference the default; 2-platform developer `based-on` pins follow `4.11.0`; the rule ships via the file channel in the default/minimal/silent presets (shared AGENTS.md hard cap) and `channel: skill` in `lazy`; docs, scenario `112-ask-user-tool`, goldens, AC-01 hashes and context-budget pins are re-pinned.
- **Quality pipelines editable per project (intent routing stage 1c, IC-16):** `quality-pipelines` is a project-writable section. The Pipelines page edits the project's `overrides` and `custom-pipelines` in `.meta-config/project.yaml`; this is also the default target in `super_admin` mode, where the framework config can be selected instead. `role-defaults.yaml` stays `super_admin`-only. `GET /api/pipelines` adds `effective`, `origins`, `project`, `effective_pairs` and `base_hash`; the write routes accept `base_hash`, `dry_run=1` and `allow_lossy=1` as query parameters and answer HTTP 400 and 409 (`stale`, `in_use`, `lossy`) without writing. Documented in `docs/guides/quality-pipelines.md` and `docs/api/admin-ui-reference.md` (Pipelines). Removing or renaming a pipeline or reflection pair that is still referenced (`run_pipeline`, `loop_ref`, project overrides) answers HTTP 409 `in_use`.
- **`/doc-index` check-and-repair workflow (#1797):** new generic slash command and `doc-index-check.py --fix [--write]` repair mode (missing INDEX rows, stale directory/aggregate counts, stale Stand line; `--fix` is a dry-run unless `--write` is given). New WARNING checks `doc-index.archive-candidate` (terminal plans still directly under `docs/plans/`; archive moves are suggestion-only, no auto-archive) and `doc-index.stale-stand`, plus stale indexed heading count detection.

### Changed

- **Intent routing stage 4: trigger collision lint (`SPEC-intent-routing-manifest` IC-9, IC-11, AC-22–AC-26, AC-32/33):** every overlapping trigger pair of different owners (keyword roles and signals of active pipelines) is compared with the rules `exact`, `token` and `substring`, strongest rule only. Severities: framework (`consistency-check.py`) exact/token ERROR, substring WARNING, known baseline pairs only as one INFO sum line; project `--validate` exact ERROR, token WARNING, substring INFO; sync exact WARNING, token INFO, substring none (a collision never aborts a sync); admin save rejects every new `admin`-surface ERROR with HTTP 400, token/substring are hints. Known framework pairs live in the measured `config/routing/collision-baseline.yaml` (629 pairs: exact 4, token 78, substring 547; open 1/78/547) and only shrink; regenerate with `python3 scripts/lib/consistency/routing_collisions.py --write`. New check ids `routing.collision` and `routing.collision-baseline` replace the old keyword overlap check (`check_keyword_overlap`, `KNOWN_KEYWORD_OVERLAPS`, `routing.keyword-overlap`); the `known-issues.yaml` entry `routing-keyword-overlap-active` now points at the new detector. **Migration:** `routing-overrides.resolved-collisions` is new and has **no grace period** (unknown fields/invalid values: `routing.invalid-entry`); a project resolves an own collision with `{pair, resolved_by: accepted|not_for|priority, reason}` (`reason` required for `accepted`, 1–250 characters) or removes the trigger. A project with its own exact collision now fails `--validate` with the new ERROR `routing.collision` (exit 1) and needs a resolution entry or a trigger waiver. The admin UI shows collisions at both owners with **Accept overlap** / **Withdraw** and a required reason; `GET /api/routing/model` and both previews carry a `collisions` list (`pair`, `rule`, `left`, `right`, `severity`, `resolvable_by`). Docs: `docs/guides/framework-reference.md` section 7 "Kollisionen lesen und lösen", `docs/api/admin-ui-reference.md` (Routing), `docs/api/cli-reference.md` (`--validate`).
- **`routing_patterns` in `project-roles` is deprecated (intent routing stage 3):** the old form (`keywords`, `examples`) is still read and merged into `project-roles.<r>.routing`, but reports WARNING `config.deprecated-key` (`deprecated, use project-roles.<r>.routing`). Both forms at once are an error (`routing.invalid-entry`). Invalid content in `project-roles.<r>.routing` now aborts the sync before the first write, reports ERROR in `--validate` and answers HTTP 400 on save (`routing.invalid-entry`, `routing.field-not-allowed`, `routing.unsupported-schema`).
- **Routing write guard covers three sections (intent routing stage 3):** `_guard_routing_overrides_write` runs when `routing-overrides`, `routing-extensions` or `project-roles` changes (partial-section route and full-document save). It rejects new or changed resolver errors and every exact keyword overlap the new effective model introduces over the framework baseline — measured against the effective triggers of the new model (framework, owners, plugins, extension, overrides), not only the override block.
- **Plugin overlay writes validate routing fragments (intent routing stage 3):** saving the project `plugins` activation or the project plugin catalog (`project-plugin-catalog`) resolves the resulting plugin routing fragments with the same resolver as the sync. New resolver errors (for example `routing.protected-trigger` or `routing.invalid-entry`) answer HTTP 400 and leave the stored file unchanged; findings already present before the write stay saveable.
- **`size_class` precedence (intent routing stage 2):** `routing-overrides.roles.<r>.size_class` now wins over the top-level `routing.roles.<r>.size_class`; when an override exists it is read first, otherwise the old location is used as before. The old key is reported as deprecated, see Deprecated.
- **Pipeline validation transition period (intent routing stage 1c):** an invalid pipeline config (unknown mode, wrong type, missing field for the mode, both `loop` and `loop_ref`, an override for a pipeline the framework does not have) is a WARNING during sync for now and will become an error. Saving the same config already fails with HTTP 400 and lists the findings in `errors`; nothing is written.
- **Pipeline names, signals and stage ids are checked on save (#1866, #1867, #1863, #1864):** a pipeline name must match `^[a-z0-9][a-z0-9_-]*$` (`pipeline.invalid-name`), `signal_keywords` follow the routing text rules (`pipeline.invalid-signal`), an override stage `id` must equal its key (`pipeline.id-mismatch`, not for a disabled or fully replaced override) and stage ids must be unique (`pipeline.duplicate-id`). All save paths answer HTTP 400 and write nothing. During sync, a badly named pipeline is a WARNING and is skipped, id findings are WARNINGs, and a forbidden signal character aborts the sync as before. A YAML key that is not a string (`123:`, `null:`, `true:`) counts as a bad name. Control characters in these messages are escaped. A project whose pipeline-details index holds a name like `a/b` recovers on the next sync. "Add pipeline" in the admin UI uses an in-page dialog and reports an invalid name at the field. The double loop source warning keeps its `<code>: <source>: <path>:` prefix next to a type error.
- **Pipeline stage overrides by id:** the stage id of an entry in `quality-pipelines.overrides.<pipeline>.stages` comes from its key when the entry has no `id`; a list-form `stages` replaces all stages. Entries that are not mappings are ignored and reported instead of being applied. In an override, `null` removes an inherited stage field, and setting `loop` or `loop_ref` drops the inherited other one.
- **`agent_decision` is no longer offered as a pipeline mode:** the Pipelines editor lists `sequential`, `parallel_group`, `fanout`, `loop`, `conditional`, `plan-driven` and `run_pipeline`. A stored `agent_decision` mode is an unknown mode (WARNING at sync; saving that pipeline answers HTTP 400).
- **`routing-overrides` now reach the orchestrator:** role overrides are resolved once per sync and applied to the routing block, `routing-details.md` and the direct-dispatch table; a set `priority` renders as the flag `prio:<N>`, and the sync log lists the effective overrides as `role.field`. `routing-overrides.format: off` now renders **no** routing block (it used to render the JSON block), also when written unquoted (YAML reads `off` as `false`). An invalid `format`, an unknown role or an unknown key aborts the sync before the first write; an invalid value in an allowed role field is ignored with a warning for now and will become an error.
- **Spec/Plan pipeline guard contracts (#1794):** the orchestrator is explicitly a router, never a repo-file writer (`Write` only for checkpoint/status control files): §0 now spells out the 6-step chain `classify → spec-draft (concept-specifier; XL concept-architect) → concept-reviewer report → user approval → plan (planner, only against Status: APPROVED) → execute`, delegates materialization to the author role, re-dispatches a write-denied write to `developer`/`junior-developer` with exact path/content and blocks on a second denial (`HANDOFF_STATE: final`, `PLAN_STATUS: blocked`), and adds `ARTIFACT_PATHS`/`REVIEW_STATUS`/`APPROVAL_STATUS` to the completion contract with D9 write proof (`orchestrator` 8.26.0). `concept-specifier` (1.7.0) writes the draft before review with `Status: Entwurf` and sets `Status: APPROVED` only after explicit user approval; `planner` (1.11.0) plans only against the approved document and materializes the plan with write-denial fallback; `concept-reviewer` (1.11.0) requires a written `REPORT_FILE` before the approval stage and separates verdict from document status; the `spec-plan-workflow` master rule and `_wf-orchestrator-reference.md` carry the review stage for M/L/XL, materialization roles, write-proof and blocker recovery. Mechanical runtime enforcement remains a follow-up; goldens, AC-01 hashes and budget pins are re-pinned.
- **Tag-Push-Handback nach Harness-/Guard-Ablehnung (#1722, ADR 0026):** `release` orchestriert, die `git`-Rolle taggt und pusht einzeln `refs/tags/<tag>`; lehnt Harness oder Guard den Tag-Push ab, gibt es keinen Retry und keine andere Rolle, sondern `STATUS: partial` mit Tag und der exakten Befehlszeile `git push origin refs/tags/<tag>` für den Nutzer (`release` 1.16.0, `git` 2.3.2). Der `orchestrator-guard` (1.18.1) ergänzt in der `strict`-Main-Chat-Bash- und der Main-Chat-Git-Mutations-Blockmeldung einen reinen Hinweis auf diesen Handback (Exit 2, Sentinel- und Subagenten-Pfad unverändert); `docs/RELEASE_GATES.md` dokumentiert den Fallback samt `#1217`-Boundary, ADR 0026 stellt den einmaligen Main-Chat-Pfad unter Bedingungen zurück. Release-Overrides folgen `release.md@1.16.0`; Goldens, AC-01-Hashes, Hook-Hashes und Context-Pins werden neu gepinnt.
- **Refused-commit fallback documented (#1674, ADR 0025):** when a guard, harness or classifier refuses a worker's sentinel-prefixed `git add`/`git commit`, the worker does not retry and never asks the user to commit manually — it returns `STATUS: partial` with the reason and staged file list, and the orchestrator/main chat delegates the commit immediately to the `git` role with those files and a ready-to-use commit message. Documented in the `auto_commit` direct prose (`auto`/`custom`), the `developer` constraints (`4.10.0`), the `orchestrator` partial handling (`8.24.0`), the `use-orchestrator` Git Delegation rule and the direct-dispatch partial; the sentinel stays a self-declared convention (no security boundary) and a payload allowlist for `hook-role-field` providers is a documented follow-up. Golden/hash baselines and context pins are re-pinned for the template delta; 2-platform developer `based-on` pins follow `4.10.0`.
- **OpenCode default `surface-version` is now v2 (#1727, ADR 0024):** projects without an explicit `provider-options.Opencode.surface-version` resolve to v2 in the registry, resolver fallback, artifact validator and Admin UI (`mcp.servers`, `permissions[]`, v2 plugin tier). An explicit `surface-version: v1` stays fully supported and produces v1 output byte-for-byte. Existing projects without the key switch on their next sync; set `provider-options.Opencode.surface-version: v1` to stay on v1. Automatic detection of existing `opencode.json` and a one-time sync warning are explicitly deferred (documented in `docs/providers/opencode.md` and the ADR); ADR 0005 is superseded. AC-01 baseline and fixture digests are re-pinned for the v2 default render.
- **Orchestrator 8.23.0 — no micro-subagent spawns for trivial read-only work (#1773):** the delegation-first Direct-Read Policy forbids wrapping single read-only commands (`git log`/`git status`/`git diff`, `ls`, `grep`, one file read) as subagent role tasks when a direct read-only path exists, requires reusing known handoff/progress facts (commit list, finding mapping, worktree status) instead of re-querying them without a change signal, bundles related read-only queries into one `explorer`/`git` call with in-session dedup of identical already-answered payloads, and states the role/write + genuine-parallelism delegation boundary. Golden/hash baselines (`ac01-baseline`, `slimming-golden`, `compact-golden`, topology goldens, fixture-tree digests, context-budget pins) are re-pinned for the template delta.

- **Intent routing stage 1a: `routing-overrides` validation and draft preview:** every override value is checked by one resolver (`scripts/lib/routing_manifest.py`) before a save or sync. Limits: `triggers` 1–12 entries of 2–60 characters; `examples` at most 3 per language, 1–160 characters each; `priority` whole number 1–100; `name_only_reason` 1–250 characters; `format` one of `auto`, `compact`, `json`, `off`; `detail-file` boolean; `schema` must be `1`. Forbidden in texts: `|`, `` ` ``, `<`, `>`, `{`, `}`, `;` (except in `name_only_reason`), control and format characters.
- **Immediate errors (sync aborts, save HTTP 400, nothing written):** unknown role (`routing.unknown-role`), unknown or framework-only field such as `parallel` or `direct_dispatch_operation` (`routing.field-not-allowed`), unsupported `schema` (`routing.unsupported-schema`), invalid `format` (also under `provider-overrides.<P>.routing-overrides`), forbidden characters in `quality-pipelines.*.signal_keywords` (`routing.invalid-entry`), unreadable framework role or intent file (`routing.missing-entry`), and keyword overlaps introduced by `routing.triggers`.
- **Grace period (WARNING, value ignored for now):** invalid role field values (`routing.invalid-entry`), unknown intents (`routing.unknown-intent`), deprecated keys (`routing.deprecated-key`) and no-effect entries (`routing.no-effect`) are ignored during sync with a WARNING and say "will become an error". Saving such a value gives HTTP 400.
- **Routing routes:** `GET /api/routing/model` (effective model with per-field `source`), `POST /api/routing/preview` (preview of an unsaved draft, writes nothing), `GET /api/routing/preview?provider=<name>` (preview of the saved config), `GET /api/sync/state` (`in_sync` `true`, `false` or `null`; HTTP 409 while another sync or check holds the lock). The Routing view shows "Sync required" after a save when `in_sync` is `false`. Defined in `scripts/admin-server.py` (`RoutingService`, `SyncExecutor.check`).
- **Intent routing stage 1b: the orchestrator explains the routing lines:** §3 now states one match order: pipeline signal; role hit (roles whose `not_for` matches drop out); higher priority; tie → `effort-estimator` between developer tiers if active, otherwise exactly one question. `prio:<N>` is explained (default 50, higher wins), closing the stage 1a gap where the flag was rendered but not explained. Each role shows one inline example (the first one); all examples stay in `routing-details.md`, and `select_routing_examples` is removed. `not_for` is named in §3, but no routing line carries it before stage 2. Measured saving per generated orchestrator file: at least 1146 bytes (OpenCode 1172), full and compact profile; orchestrator template 8.27.0.
- **Intent routes corrected in the current format (plan `2027-01-01-intent-routes-correction-plan`; no new field, no new stage):** four quality pipelines lose signals that covered role requests. `quick-fix` loses `Bug fixen`, `Bug beheben`, `Triage` (now `schneller Fix`, `Hotfix`, `quick fix`); `docs-update` loses `Dokumentation`, `README`, `Docs`, `Doku` (now `Doku-Update`, `Dokumentation aktualisieren`, `README aktualisieren`, `update docs`); `concept-development` loses `Konzept`, `Trade-offs` (now `Konzept erarbeiten`, `Konzept erstellen`, `Design-Doc`, `Architektur-Recherche`); `refactor` loses `aufräumen` (now `Refactoring`, `Code aufräumen`, `Cleanup`, `Code verbessern`). 25 roles change: triggers in 22 (`api-specialist`, `bug-feature-analyzer`, `claude-expert`, `concept-architect`, `concept-reviewer`, `continue-expert`, `e2e-tester`, `export-manager`, `feedback`, `git`, `incident-responder`, `junior-developer`, `knowledge-curator`, `knowledge-migrator`, `meta-feedback`, `product-manager`, `release`, `se-critic`, `se-interface-mgr`, `senior-developer`, `technical-writer`, `test-executor`), examples in 12 (`developer`, `documenter`, `knowledge-gardener` and nine of the trigger roles). `senior-developer` drops the trigger `Architektur` (E-1 B: `Architekturentscheidung`, `Architektur-Entscheidung`). `routing-language.yaml` drops `Aufräumen`: `keyword_allow` has 16 entries, `PHASE0_ALLOW_MAX = 16`. Examples are de/en mappings; `tester` was already de/en and is unchanged. Decisions E-1 to E-6 of the plan are recorded there (E-1 B, E-2 to E-6 A).
- **User-visible consequence:** requests that contain only `README` or `Dokumentation` now go straight to `documenter`, without the pipeline confirmation. `Konzept` no longer starts `concept-development` and now reaches only the roles that list it. Bare `aufräumen` no longer starts `refactor`, and no role lists it on its own either: only longer triggers such as `Wiki aufräumen` or the signal `Code aufräumen` still match (E-6 A).
- **Intent routes: measured growth and overlaps (after the correction):** +460 bytes per generated orchestrator by the budget test's measure, for every provider; +546 bytes in the raw German render for Claude; English not measured. No context-budget pin exceeded or raised; smallest remaining space 797 bytes (Opencode compact). Overlaps over 88 keyword roles and 8 pipelines against commit 2555cdd8: exact 15 -> 4 (0 new), token 86 -> 70 (13 new), substring 363 -> 495 (150 new); substring overlaps never go above WARNING (IC-9). Literal hits for the twelve approved requests: 5 hit only the approved target, 3 also hit other roles, 4 hit no trigger and rely on examples or the LLM (`tests/test_intent_routes_requests.py` pins these hits); whether the LLM routes better is not measured.

### Deprecated

- **`project-roles.<r>.routing_patterns`:** still read, WARNING `config.deprecated-key`; use `project-roles.<r>.routing` (schema optional there, `schema: 1` allowed). Both forms at once are an error.
- **Routing override keys (grace period):** `routing-overrides.pipelines` → use `quality-pipelines.overrides.<name>.signal_keywords` (the WARNING prints the exact list to copy); `routing-overrides.table-in-orchestrator` → remove, no replacement; `admin-ui.auto-sync-on-save` → remove, no replacement, and a save is not blocked by it (`config.deprecated-key`).
- **`routing-overrides.roles.<role>.size_class` for project and skill roles:** no effect any more (WARNING `routing.no-effect`); a project or skill role cannot be overridden yet. Framework roles keep using `routing-overrides.roles.<role>.size_class`.
- **`routing.roles.<role>.size_class` (top-level key):** deprecated (WARNING `config.deprecated-key`, does not block saves). Use `routing-overrides.roles.<role>.size_class`; when both are set the override wins (`_role_size_class` in `scripts/lib/model_resolution.py`, `deprecated_config_keys` in `scripts/lib/routing_text.py`).

### Removed

- **Auto-sync on save and table-in-orchestrator settings in the Routing view:** the view no longer offers them. Their keys are only reported (see Deprecated); the **Remove** button deletes `admin-ui.auto-sync-on-save`.
- **`excluded` as an override addressability:** valid only for framework roles; in `routing-overrides` it is an invalid value (grace period, WARNING).

### Fixed

- Admin UI: an invalid round count is rejected at the field instead of becoming 1 (#1880).
- Admin UI: pipeline and stage fields are grouped and named for screen readers (#1881).
- Admin UI: stage and pipeline actions keep the keyboard focus (#1879).
- The routing preview accepts the same pipeline values as saving.
- Reflection pairs are validated on save (id, type, at least one round).
- Saving keeps order and type changes, removes the comment of a deleted entry (reported as lossy) and answers 404/403 before `dry_run` (#1857).
- Saving pipelines no longer fails with HTTP 500 next to a non-text key (#1876).
- Saving a pipeline is no longer blocked by findings of a pipeline with a longer name (#1875).
- Misspelled pipeline keys produce a `pipeline.unknown-key` notice.
- Multi-line pipeline stage texts are rendered on one line.
- Pipeline warnings escape control characters from the config (#1877).
- A stage with `condition: null` no longer disables every quality pipeline (#1851).
- Admin UI: a reset made while pipelines are being saved is no longer lost (#1862).
- **Routing table no longer slides under the preview (#1878, stage 3 on this branch):** `.grid-routing` in `docs/ui/admin-ui.html` keeps its two columns (`minmax(0, 3fr) minmax(280px, 2fr)`) and gives each child `min-width: 0; overflow-x: auto`, so the role table scrolls inside its own column instead of running under the preview panel; the layout collapses to one column at 900 px and below. Verified in the browser at 375, 1280, 1440 and 1920 px with zero overlapping interactive pairs.
- **Parallel admin saves no longer lose changes (#1860):** every server write of `project.yaml` holds one lock from read to write (model source(s), model inherit, submodule protection, environment delete, config-audit apply, fleet `put-config`, backup restore, provider reactivation, setup). A `sync.py` run started by the server is not covered.
- **`base_hash` is no longer ignored (#1856):** the `project.yaml` write routes that compare the hash and `PUT /api/config/role-defaults` answer HTTP 409 `stale` for an outdated hash; restore, provider reactivation and setup also write `project.yaml` but answer HTTP 400 to `base_hash`. Requests without `base_hash` behave as before. See `docs/api/admin-ui-reference.md` (Pipelines).
- **Write routes reject `dry_run` instead of writing (#1853):** `dry_run=1` on a write route that has no preview (for example `PUT /api/config/project` or `PUT /api/config/role-defaults`) answers HTTP 400 and writes nothing. The pipeline, reflection-pair and `quality-pipelines` section routes support `dry_run`.
- **Saving reordered or renamed reflection pairs no longer damages `role-defaults.yaml` (#1852):** the section could end up with duplicated entries or as unparseable YAML; a pipeline name such as `a: b` broke the file the same way. The new text is now parsed and compared before it is written and the section is dumped fresh on a mismatch (a save that would then lose comments answers HTTP 409 `lossy`).
- **Template audit template soft-cap fix (#1696):** slimmed the two remaining templates above the documented template soft cap (300 lines / 20 KiB) back to <=300 lines — `se-component-requirements` 1.2.4 -> 1.2.5 (302 -> 300 lines: removed a duplicate filename bullet, merged two Workflow Rules bullets) and `se-integration-and-test-manager` 2.2.7 -> 2.2.8 (305 -> 290 lines: removed the optional duplicate section `### 6. Task-Tracking für Test-Koordination`). `orchestrator.md` (668 lines / 66022 B) stays a documented cap exception: mandatory provider-conditional contract content and pinned tests cannot be cut without content loss. Role catalog, goldens, generated-file hashes and fixture digests are re-pinned; the `test_template_size_real_repo_count` ratchet drops from 4 to 2 findings.
- **Template audit template version stabilization (#1696):** stabilized the ten remaining legacy pre-1.0 template versions from 0.x to 1.0.0 (`accessibility-specialist` 0.6.3 -> 1.0.0, `copyeditor` 0.5.3 -> 1.0.0, `data-engineer` 0.7.4 -> 1.0.0, `design-system-architect` 0.6.2 -> 1.0.0, `frontend-component-engineer` 0.7.0 -> 1.0.0, `product-manager` 0.4.3 -> 1.0.0, `proofreader` 0.5.3 -> 1.0.0, `refactoring-specialist` 0.5.3 -> 1.0.0, `sre-engineer` 0.7.2 -> 1.0.0, `technical-writer` 0.4.2 -> 1.0.0; L0-005..L0-009, L0-018..L0-020, L0-035..L0-036). They are the Jul/Aug-2026 pre-1.0 legacy cohort with no experimental/draft/beta marker in template, docs or role-defaults and no 2-platform `based-on` pin pointing at them. Role catalog, goldens, AC-01 hashes, generated-file hashes and fixture digests are re-pinned.
- **Template audit prompt_mode fixes (#1696):** added `prompt_mode: modern` to the 19 remaining templates (`knowledge-curator` 1.4.3, `knowledge-gardener` 1.4.2, `knowledge-indexer` 1.4.2, `knowledge-ingestor` 1.6.3, `knowledge-linter` 1.3.2, `knowledge-migrator` 1.5.4, `knowledge-querier` 1.5.3, `mammouth-expert` 2.0.1, `se-component-requirements` 1.2.4, `se-developer` 1.9.1, `se-integration-and-test-manager` 2.2.7, `se-interface-mgr` 1.11.5, `se-junior-developer` 1.8.6, `se-senior-developer` 1.8.6, `se-termination` 1.12.5, `se-test-engineer` 1.7.2, `se-testreviewer` 1.6.2, `se-validator` 1.7.7, `se-verifier` 1.8.4; L0-010..L0-017, L0-022, L0-024..L0-027, L0-029..L0-034); no 2-platform `based-on` pin points at these templates. Goldens, test-environment baseline, generated-file hashes and fixture digests are re-pinned.
- **Template audit low-priority fixes (#1696):** added the missing extension-hook line to nine templates (`intern-developer` 1.2.1, `se-architect` 2.2.4, `se-critic` 2.2.4, `se-requirements` 2.3.2, provider experts `claude-expert`/`continue-expert`/`copilot-expert`/`gemini-expert`/`opencode-expert` 1.0.2; L0-078, L0-117, L0-123, L0-138, L0-167, L0-173, L0-179, L0-185, L0-195), removed stale nonexistent `schemas/*.json` path prefixes from six templates while keeping the required-fields text (`api-specialist` 1.8.2, `code-reviewer` 1.9.8, `devops-engineer` 1.8.3, `export-manager` 1.6.1, `performance-optimizer` 1.8.1, `ui-ux-designer` 1.6.4; L0-419..L0-423, L0-425), and added `prompt_mode: modern` to `se-architect`/`se-critic`/`se-requirements` (L0-021, L0-023, L0-028); the dependent `hacs-code-reviewer` (3.0.4) and `hacs-devops-engineer` (1.2.1) `based-on` pins follow. Goldens, role catalog, test-environment baseline, generated-file hashes and fixture digests are re-pinned.
- **Template audit P1 fixes (#1696):** shortened four over-long `2-platform` frontmatter descriptions to <=160 chars (`hacs-code-reviewer` 3.0.3, `hacs-developer` 2.1.2, `sharkord-developer` 3.0.7, `sharkord-release` 1.4.2; L0-001..L0-004) and added the missing `STATUS:`/`RESULT:`/`ARTIFACTS:` output-contract block to seven full-replacement `2-platform` templates (5 provider experts 1.0.1, `sharkord-docker` 1.2.7, `sharkord-release` 1.4.2; L0-037..L0-043). Generated artifacts, goldens and hashes are re-pinned; the same rebaseline also repairs a pre-existing stale `.gemini/agents/orchestrator.md` generated-file hash entry at base 236d4ef2 (stored `8d0a6b05ce3ecf37` vs canonical render `8aa71fc7ac64d188`, verified in a clean clone).
- **Soft-cap override/waiver and cap alignment (#1755):** `context_file.soft_cap_override` (mandatory `reason`, optional positive `bytes`/`chars`/`lines`) lets a project acknowledge or override provider soft caps declaratively without editing framework files; a valid override suppresses `context.over-soft-cap` and is surfaced as INFO `context.soft-cap-override` in `--validate`, an invalid one is ignored and reported as WARNING. An explicit `context_file.max_lines` (default now 200, aligned with the CLAUDE.md template recommendation and Claude's documented soft cap) is authoritative for both the size guard and the line soft cap; `oversize_acknowledged: true` also acknowledges the line soft cap. Gemini's UNVERIFIED per-rule-file `context_soft_cap_chars` (12000) no longer gates the shared `AGENTS.md`; `context.over-soft-cap` stays WARNING-only.
- **Compact Gemini bootstrap follows `context-profile: compact` (#1760):** the generated Gemini/Antigravity bootstrap block switches to the short discovery instruction (read all `.md` files in the provider agents directory, register each filename stem via `define_subagent`) whenever the provider's effective context profile is `compact` or the shared-file downgrade keeps it compact — also when an explicit `context_file.mode: full` keeps the entry file dense. The full profile render stays byte-identical; the 58-role block shrinks from 6,821 to 448 chars (132 to 9 lines).
- **Sync hygiene cluster (#1692):** `sync.log` warnings now carry their finding suggestion (actionable), duplicate per-stage `quality-pipelines` missing-role warnings collapse into the single `active-set.pipeline-dropped` line per pipeline, the minimal-config baseline (9 warnings) is documented and tested, the `secret_scan_mode: commit` warning names the exact sync/scan command for framework and consumer checkouts, `dod-push-check` allows read-only `ls`/`git status` without `python3` while still failing closed for everything else, and `report.completeness` explains the legacy WARNING ratchet.
- **`test-repo.branch` accepted by the project-config schema (#1791):** the closed `test-repo` object now declares the optional `branch` string (backward-compatible contract, empty = default branch), so existing project configs no longer trigger the `Additional properties are not allowed ('branch' was unexpected)` validation warning.

## [2.0.0-beta.21] - 2026-12-28

### Added

- Model catalog source configuration and resolver with admin/fleet config endpoints and UI controls; discovery wired to configured model source (PR #1779).
- Deprecated-model filtering and toggle for models.dev suggestions in admin and fleet model catalogs (PR #1779).

### Changed

- Orchestrator runtime hardening: Claude single-shot background handback, downgraded unverified barrier/topology capability claims, stricter worker-liveness deadlines/shell probes, and hook-based subagent checkpoint writes (#1728, #1743, #1772, PR #1782, PR #1783).
- Rendered Claude agent tool surface drops `TodoWrite`; task tracking remains prompt-neutral (#1708, PR #1782).

### Fixed

- Sync/secret-scan safety: resolve scan command per checkout, harden DoD push-tag and for/select classification, and honor active MCP permitted injections in drift scan (PR #1780).
- Secret-scan consistency: allow Bearer refs and scoped TS/JS pragmas (including pragma paths/hints), skip symlinked pre-commit hooks, and keep shared hook in linked worktrees (PR #1781).
- Config/schema consistency: declare missing top-level config keys, correct provider-tier-overrides mapping docs, gate changelog consistency check to framework repo, and normalize admin provider-isolation empty value (PR #1781).
- Gemini hook wiring made gemini-cli consistent and covered by regression tests (PR #1782).

## [2.0.0-beta.20] - 2026-12-27

### Added
- **Local model routing (`SPEC-local-model-routing`, D1–D11).** A local model pool is now a first-class routing source: the `local` token, the provider-scoped `local-models` collector (a project list replaces the empty registry seed), `ignore-local`, the security opt-in `allow-local-for-security` (security-critical roles stay fail-closed without it) and static `local-workers` for worker roles (provider scope only; applies after `model-overrides` and before `role-defaults`; never for the orchestrator). Dynamic local delegation is default-deny (`orchestrator.local-delegation`: `mode` `off|allowlist|all-workers`, `allowed-roles`, `max-task-size`, `on-zero-write` `block|escalate`) with schema and load-time validation (`local-delegation.invalid`, `local-delegation.unknown-role`, `local-delegation.on-zero-write-invalid`, `local-workers.*`, `model-routing.security-*`), consistency checks (`local-delegation.zero-write-escalate`, `model-routing.local-degraded`, etc.) and A2A pool/override guards. Delegation granularity is configurable in `orchestrator.delegation`: `task-sizes` (defaults S=2, M=8, L=20, XL=null), `max-files-per-dispatch` (default null) and `local-max-files` (default `1`, one file per local dispatch; explicit `2` remains valid); threshold templates and rules use the matching placeholders. The orchestrator prompt gains unconditional generic write-verification prose, one-deliverable mini-task envelopes, local chunking, the zero-write reaction and the §4a/§4b local rules; the reference partial gains the matching recovery rows. Admin UI and the server pre-write guard edit/validate the new keys (general and provider `local-delegation` incl. `on-zero-write`, `local-max-files` placeholder `1`) with HTTP 400 parity.
- **D10 runtime local-delegation instructions (`local-delegation.runtime-instructions`, default `true`).** The orchestrator recognizes explicit DE/EN user instructions to delegate named roles/tasks or all workers locally as a session-/assignment-scoped policy override without persisting anything (no config write, no new store, no envelope/schema field); ambiguous mentions trigger one clarifying question, security opt-ins/`ignore-local`/static sync output stay authoritative, D4 capability remains `UNVERIFIED` (honest degraded/advisory with options, no forced local dispatch and no silent external dispatch), and every instruction-triggered local delegation is audited with `reason=user-instruction`. The switch can be turned off per scope: `false` renders the "runtime-instructions disabled" notice and makes the extended zero-write predicate not fire without an active local worker path. Malformed values fail closed in the resolver and are load-rejected as `local-delegation.runtime-instructions-invalid`; the admin UI exposes a `""/true/false` select with unset/inherit semantics (real JSON booleans only).
- **D11 per-class spawn limits (`orchestrator.delegation.spawn-limits`, global scope only).** Nine classes (`local`, `free`, `preferred`, `nano`, `fast`, `balanced`, `powerful`, `max`, `ultra`) each accept `max-parallel` and `max-total` as integer ≥1 or explicit `null`. Missing class/key uses the built-in matrix (`local` 1/1, `free` 4/unlimited, `preferred` 3/4, `nano` 4/unlimited, `fast` 4/unlimited, `balanced` 3/4, `powerful` 1/2, `max` 1/1, `ultra` 1/1); explicit `null` means unlimited (`max-total`) or no class cap (`max-parallel`, effective = global ceiling), never a silent reset to the default. Effective `max-parallel = min(global max-parallel-agents, class cap)`; `classify_spawn_class` assigns one deterministic class per spawn (explicit local path first, then pool `free`→`preferred`→`local`, then tier, unclassified `balanced` never exempt). Counters (`SPAWN_COUNTS`, `SPAWN_INFLIGHT`) live only in the orchestrator tracker/checkpoint for worker dispatches (the `main_chat → orchestrator` spawn is never counted or limited), reset on a new user assignment, and exceed stops and tells instead of looping (soft Convention boundary, no runtime interception/hook/store). Admin UI adds the global Spawn-limits editor (three-state omitted/integer/explicit `null`, distinct `unlimited` vs `no class cap (use global ceiling)` labels, default-matrix placeholders); validation adds `delegation.spawn-limits.invalid`/`.max-parallel-invalid`/`.max-total-invalid`, consistency adds `delegation.spawn-limits.clamped` and extends `delegation.summary`.
- **Hard `max-parallel-agents` validator (Audit N-26, D11).** A present top-level `max-parallel-agents` outside `1..5` (or non-integer/boolean) is now a load-time ERROR `max-parallel-agents.invalid`, mirrored as HTTP 400 by the admin pre-write guard; absent, valid `1..5` and explicit `null` (normalized to unset → default 2) stay unchanged. Only-invalid hardening: no valid existing config changes.

### Changed
- **Three documented default-on prompt exceptions (AC 64/77/88, behaviour change for projects without the new keys).** (1) The D9 generic write-verification prose in `agents/1-generic/orchestrator.md` is unconditional (AC 64); (2) the D10 §4b runtime local-delegation instructions block is on by default and carries the binding mini-task envelope/zero-write rules itself using the existing `{{LOCAL_MAX_FILES}}`/`{{ORCH_LOCAL_ON_ZERO_WRITE}}` values (AC 77); (3) the D11 unconditional `{{ORCH_SPAWN_LIMITS_BLOCK}}` and `SPAWN_COUNTS`/`SPAWN_INFLIGHT` tracker contract render for every project and the default spawn-limit matrix now clamps existing `ultra`/`max`/`preferred`/`balanced`/etc. dispatches (AC 88; `local` is new/BC-neutral). All other generated artifacts stay byte-identical without new keys. Golden/hash baselines, `standalone/` renders, topology/slimming goldens and context pins are re-pinned with the documented reason; `orchestrator` 8.22.0, `ideation` 1.16.0, `concept-specifier` 1.6.0 and `concept-architect` 1.5.0.
- **Faster `--validate` source scan:** `check_fstring_backslash_hazard` split the whole file into
  lines for every f-string expression (`ast.get_source_segment` does that per call). The line
  offsets are now computed once per file; the check measured ~2.9x faster on the framework
  checkout (18.4 s -> 6.3 s) with identical findings.

## [2.0.0-beta.19] - 2026-12-26

### Added
- **Model library per project (SPEC-model-library-update-models):** consumers own their models, prices and curation in `.meta-config/`. `model-library.source: local | global` picks the layers, `model-library.entries` adds own models that always win. `sync.py --update-models --adopt-upstream` imports the framework library once and keeps user values. New health check `doctor.health.model-library`, known issue `model-library-submodule-dirty`, library selector on the Admin UI Models page, howto `docs/howto/model-library.md`.
- **Fleet OIDC is provider-neutral (SPEC-fleet-oidc-generic):** Zitadel, Keycloak, Authentik, Entra ID, Okta and Dex are configured through `auth.oidc` alone. `role_claim` accepts a nested path and `audience` a list. Browser login runs through oauth2-proxy (`deploy/fleet/docker-compose.oidc.yml`); `GET /logout` ends the proxy session and, where the IdP offers an end-session endpoint, the IdP session. Howto section 12 holds the provider matrix and the break-glass runbook. Live acceptance with Zitadel and Keycloak is still pending.
- **Fleet image published on `v*` tags:** `ghcr.io/<owner>/agent-meta-fleet:<version>` (linux/amd64, SBOM, provenance, Trivy gate); PyYAML is hash-pinned in the image.

### Changed
- **Release checklist defaults to `advisory` (behaviour change):** without a `release-checklist.mode` the release agent reports every item and asks for approval on findings; set `mode: "off"` for the old behaviour. The core list gains `repo-ready`, `github-release` and `release-verified`; these ids are now reserved, so a project item using one must be renamed.
- **CHANGELOG format aligned (behaviour change, ADR 0021):** six Keep a Changelog categories, one heading format `## [x.y.z] - YYYY-MM-DD`, `REQ-xxx:` prefix only with active REQ traceability. Layers: framework preset, platform `conventions-preset`, project `conventions:` (mappings merge, lists replace). Existing entries are not rewritten.
- **Release agent 1.15.0, `git` 2.3.1:** annotated tags pushed one by one instead of `git push --tags`; the release title is exactly the tag; tag rulesets and Immutable Releases are mentioned as an optional hint. The SemVer rule is rendered only for SemVer presets, the CODEBASE_OVERVIEW check only when that DoD flag is active.
- **`hacs-release` 1.4.0 / `sharkord-release` 1.4.0:** HACS uses only `vX.Y.Zb<N>` for betas; the Sharkord checklist renders `custom_checklist` rows and the CHANGELOG format.
- **Existing projects are frozen on `model-library.source: local` (behaviour change):** the first sync after the upgrade copies registry, prices and curation from the framework to `.meta-config/`; later framework model updates no longer arrive on their own. Set `model-library.source: global` to keep following the framework. Tier defaults still come from the framework; a tier model missing from the library only warns.
- **A project-local model registry no longer replaces the framework registry in the Admin UI:** it is the only library in `local` and is merged on top in `global`. "Refresh via sync.py" runs `sync.py --update-models` instead of downloading from GitHub.
- **`--update-models` needs a project:** run it from the project root or pass `--config`. It rejects `--dry-run`/`--check` (it always wrote) and prints the tier models missing from the result.
- **`agent-meta-manager` 2.3.0:** new §8d explains, manages, diagnoses and corrects the model library; it may reset modified model files in the submodule after confirmation and a value backup.
- **tmp-sink alias no longer in defaults (#1692):** the default `repo_containment` block and `project.yaml.example` no longer carry the deprecated `tmp-sink.path` (scratch path comes from `artifact-locations.classes.scratch.path`); an explicit `tmp-sink.path` is still accepted with the deprecation warning. `*.sync-backup-*` files are covered by a regression test (agent loaders only match `*.md`).
- **`agent-meta-manager` 2.2.0 (#1690):** compact topic index (hooks, fleet, admin-UI, DoD, pipelines, knowledge, providers), YAML-parse rule for config reads, flag answers from `sync.py --help`; new test checks template flags against argparse; `upgrade-guide.md` bannered as outdated.
- **Fleet OIDC: RSA keys under 2048 bits are rejected (behaviour change):** a token signed with a shorter key fails with `invalid_token`.
- **Fleet OIDC: discovery must advertise the configured issuer (behaviour change):** a discovery document without `issuer`, or with a different one, aborts the server start with `config_invalid`.
- **Fleet OIDC: `jwks_ttl_seconds` is honoured (behaviour change):** keys are reloaded after the TTL (minimum 5 s); a failed refresh keeps the last loaded keys in use.
- **Fleet API: cross-origin browser POSTs are refused (behaviour change):** `POST /api/*` with a foreign `Sec-Fetch-Site` or `Origin` returns `403 cross_origin`; clients without these headers (CLI, curl) are unchanged.
- **Fleet audit: fewer `auth_oidc ok` lines (behaviour change):** a GET is audited at most once per subject and role level every 15 minutes; every POST is still audited.

### Removed
- **Orphaned `.agents` hook manifests deleted:** `.agents/hooks/lib/mcp-deny.json` and `.agents/hooks/release-gates/.sha256-checksums` are no longer shipped. Gemini/Antigravity hook behaviour is untested.

### Fixed
- **Sync no longer destroys user files (#1742, PR #1754, behaviour change):**
  - A user's own agent or command with a generated name is backed up as `<file>.user-backup-<ts>` before it is overwritten. These backups are gitignored and never pruned. Commands used the prunable `.sync-backup-<ts>` before.
  - An agent file belongs to agent-meta only if it carries the provenance marker; being listed in `.agent-meta-managed` is no longer enough. Stale agents without a marker are kept with a warning.
  - If the backup fails, sync asks in a terminal and otherwise keeps the file. The new flag `--force-user-files` answers yes; it is only for explicit user approval, and agents must ask first.
  - Providers that are not active, including ones never configured, lose only marked agent files, with a backup. Their context file (`AGENTS.md`, `.github/copilot-instructions.md`) is deleted only after a yes or with the flag, and only backup-first unless a second question is confirmed. Symlinks are left alone.
  - Inactive external skills lose only the files sync wrote, each with a backup, so the skill folder stays. Files changed by hand and additional files are kept.
  - An unreadable, non-UTF-8 or directory agent or command target no longer aborts the sync; a directory is kept. A command listed in the managed index that cannot be read as UTF-8 text is treated like a user file: backup first, kept if that fails. Other generated files still abort and stay untouched. Command files removed because their source is gone get a `.sync-backup-<ts>` first.
  - Skill repos with local changes, ignored files, stashes or unpushed commits are kept, as is a `.git/modules/<repo>` without a checkout; clean these up by hand.
  - Not covered yet: hooks, release gates, snippets, active external skills, lazy-rule skills, Continue role prompts and `--deactivate-providers`.
  - Not yet verified: the interactive confirmation prompt and Windows. Follow-up #1753 (renamed user copy of a generated agent for an inactive provider) is open.
- **`pre-commit` hook is managed only at the Git root (#1741):** a project nested inside another repository, or one whose `core.hooksPath` points outside its repository, no longer installs, refreshes or deletes that hook; sync and `--validate` warn in `commit` mode and the rendered agent prose names the manual scan. The artifact-locations scenario test now runs under `tmp_path`, so the suite no longer deletes the checkout's hook. Hooks installed earlier by such a project are orphaned and are not removed: delete `<hooks>/pre-commit` in the parent repository (or `<core.hooksPath>/pre-commit`) by hand if it carries the line `# agent-meta:secret-scan`.
- **`--validate` keeps the last sync's `sync.log`:** `--validate` and `--validate-config-only` print their log without writing the file; `--check` already did not write it.
- **External skill pins in shallow clones:** a pinned commit missing from a `--depth 1` clone is now fetched when sync creates the clone; existing checkouts are never touched by the fetch. A `pinned_commit` that is not a hex SHA is ignored with a warning and never passed to git.
- **OpenCode v2 sync keeps `mcp.timeout` (#1731):** the documented server default is no longer dropped when MCP servers are managed, and the validator accepts it (and checks its object shape). A v1 server that happens to be named `timeout` is still dropped.
- **OpenCode v2 isolation now covers files in the project root:** `**/X` does not match a root-level `X` (reproduced with OpenCode 2.6.6), so root `CLAUDE.md` and `.claude/settings.local.json` stayed editable. File entries are now emitted as `X` and `**/X`, globally and in agent frontmatter; the next sync appends the root forms. The v1 `permission` map is unchanged and was not probed.
- **`/update-meta` under Claude auto mode (#1735):** exact, wildcard-free allows for the plain full sync `python|python3 .agent-meta/scripts/sync.py` (also with `--config .meta-config/project.yaml` or `--only-variables`); the command now renders the submodule path. The root path `scripts/sync.py` is allowed only in the agent-meta self-host checkout (ADR-0022), never in consumer projects; this also applies to the root `--regenerate-managed-blocks` allow (#1695). Deny rules are unchanged. Not yet live-tested.
- **Auto GitHub release never publishes a pre-release tag as stable:** `v1.3.0b0`, `v1.3.0rc1` and `v1.3.0-rc1` are flagged as pre-release regardless of `pre_release_suffixes`.
- **`--update-models` and Admin UI saves no longer modify the `.agent-meta` submodule;** the catalog hot-write opt-in is now read from the project instead of the framework.
- **Host-local providers stay out of the framework registry:** the master run no longer feeds `opencode models` of the local machine into it; the ten `opencode/*` entries added that way are removed.
- **No Claude model IDs for providers without model tiers (#1703):** an explicitly empty `model-tiers: {}` (Continue, Copilot, Hermes) no longer falls back to a framework preset's global `tiers`; Continue and Hermes agent files carry no `model:` field by default. `model-overrides`, `provider-tier-overrides` and project-local presets keep working; an explicit per-role tier without a mapping now warns (`model-tier.unmapped`).
- **Schema DoD defaults match preset `full`:** `ai-security-review`, `prompt-governance` and `lifecycle-ownership` default to `true`, so `--fill-defaults` with an explicit `dod-preset: full` no longer writes `false` over the preset.
- **Next-critical-bugs batch (#1713, #1707, #1700, #1681, #1685, #1683, #1675, PR #1719):** orchestrator-owned dispatch guard with precise direct-dispatch exceptions, capability overlay and native OpenCode v1/v2 MCP deny writer, schema-validated admin config writes with guarded project_admin endpoints, default restore that ignores manifest-unbacked providers, and neutral init placeholders for minimal/partial configs.
- **Admin UI project_admin (#1686):** config audit resolves templates under `.agent-meta/` and shows repo-relative paths (U7); the Git page falls back to the wizard's `variables.GIT_*` and saves the canonical `git.*` keys (U5); the wizard no longer writes `dod-preset` for "(default)" (U17); the raw-YAML page describes the real deep-merge semantics and explains a `section not allowed` rejection (U3; `variables` stays read-only, no whitelist change).
- **Admin API/UI (#1687):** `/api/routing/preview` without `provider` returns 400 (A2); `/api/status-artifacts` exists (U6); wizard requires a project name and shows name/prefix in the review (U10); a 401 shows the error text in the token dialog (U11); backup label and dry-run use in-page dialogs, the dry-run dialog is closable with a progress note (U12, U14); invalid environment variable names are rejected on save (U13); live events show connected/reconnecting/closed (U15); the System-Audit page has one H1 (U16); the live dashboard's internet requirement (Cytoscape from unpkg) is documented (U8).
- **speech-mode (#1688):** a non-string/unknown `speech-mode` (e.g. YAML `off` -> `false`) is a hard config error and a stale generated speech rule is removed.
- **Fleet server/UI (#1691):** `HEAD` answers 405 instead of 501, `/favicon.ico` answers 204, and UI polling stops after a 401 until a new token is saved.

## [2.0.0-beta.18] - 2026-12-22

### Added
- **Hermes as an opt-in tenth provider target, with a managed thin plugin (#1671, #800).** The
  provider matrix gains `Hermes` (`config/ai-providers.yaml`: `agents_dir: .hermes/agents`,
  `plugin_dir: .hermes/plugins`), and `config/provider-capabilities.yaml` adds five strictly
  boolean flags (`hermes-plugin-export`, `-skills`, `-routes`, `-rules`, `-hooks`), all default
  `false`, so a sync without the opt-in writes no Hermes file and stays byte-identical. With the
  master flag on, the sync writes the managed project plugin
  `<project_root>/.hermes/plugins/agent-meta/` (`.agent-meta-managed` index, prune, rollback,
  dry-run, reviewable in the git diff); the profile copy into `$HERMES_HOME/plugins/agent-meta` is
  a separate, explicit command (`scripts/hermes_plugin_install.py`) — `sync.py`,
  `sync_pipeline.py` and `hermes_plugin.py` never import it and never write to `~/.hermes`
  (O2 boundary, AC-13). The plugin writer is isolated from foreign plugin directories
  (`tests/test_hermes_w0b_writer_isolation.py`), the tenth provider is pinned in the topology and
  matrix suites, and `docs/howto/hermes-plugin.md` plus `docs/howto/hermes-skill-pack.md` document
  the two responsibilities. The legacy skill pack (`scripts/hermes_export.py`) is unchanged. See
  ADR 0016–0020.
- **Plugin-lifecycle schema and project-overlay allowlist (#1523 P0a).** New stdlib module
  `scripts/lib/plugin_lifecycle.py` defines the framework `lifecycle:` schema (mode/trust/scope/
  adapter enums, install/init/update/verify/health blocks, `stack` components, allowed-key and type
  checks) and the project-overlay contract: the unified `plugins:` block accepts only `enabled`,
  `params`, `version`, `secrets-ref` and `description`; `.meta-config/plugin-catalog.yaml` and the
  inline `plugin-catalog` block may never set `lifecycle`/`install`/`init`/`update`/`uninstall`
  (`PLUGIN_OVERRIDE_FORBIDDEN`, never a silent merge), and `plugins-profile` is validated against
  the known profile ids (`PLUGIN_PROFILE_UNKNOWN`; absent keeps today's behaviour — no implicit
  activation, no silent default). `load_plugin_catalog()` validates every layer before merging;
  the Admin UI rejects the same writes with HTTP 400 instead of persisting them for the next sync.
  `config/project-config.schema.json` mirrors the allowlist, forbids the installer keys in project
  overrides and adds the `plugins-profile` enum. New optional role `plugin-lifecycle-manager`
  (`model: fast`, `workflow_tier: optional`, `name_only`) pins the tier decision; the provisioning
  backend (`scripts/plugin_manager.py`), profile resolver and `plugins.resolved.yaml` stay P0b/P0d.
- **Planner parallel plan contract (`SPEC-planner-parallel-plan-contract`, #1004 A–F).** The
  implementation plan becomes a mechanically checked contract. `planner` 1.9.0 and
  `rules/1-generic/writing-plans.md` carry the ten mandatory task fields (`Agent`, `Files`,
  `Interfaces`, `Depends on`, `Parallel with`, `Conflicts with`, `Phase`, `PR`,
  `Review-Findings`, `Verification`; `**Files:**` before `**Interfaces:**`) plus the three
  mandatory sections `## Parallelisierungs-Matrix` (Mermaid is mandatory),
  `## Phasen- und PR-Grenzen` and `## Live-Verifikation`. `scripts/lib/consistency/spec_plan.py`
  reads the fields (block boundaries end the `Files:` block at the next field header),
  `scripts/lib/orchestration.py` gains `parallel_groups_from_tasks`/`validate_parallel_matrix`
  (disjointness on the declared `Files:` sets, conflict-free groups, transitive closure,
  `max-parallel-agents` ceiling, default/ceiling from `scripts/lib/config.py`) behind the new
  ERROR check `spec_plan_parallel_matrix`; `spec_plan_task_contract` and the new
  `spec_plan_review_findings` WARNING cover the AC-6/AC-7/AC-10 halves, `scripts/lib/plan_ledger.py`
  keeps the `Review-Findings:` block byte-identical through the checkbox rewrite (post-condition
  on the finished document) and a `deferred` finding blocks the phase close. `orchestrator` 8.21.0
  gains the wave-resume contract (§7a): a turn ending in `waiting` names the open reports *and* the
  open task (`PLAN_RESUME`), the next turn enters only through the read-only
  `python3 scripts/sync.py --rehydrate` → `next_task_ref` path, never reorders, never skips, fails
  closed on an unclear ref, and `final` with an open ledger stays the `final-with-open-ledger` ERROR;
  the semantics live in `rules/1-generic/plan-ledger.md` ("Resume-Vorrang") with the decision table
  in `_wf-orchestrator-reference.md`. Part F gives `planner` `Bash` with an exact 15-form read-only
  argv allowlist (no shell composition, no redirection, no mutating `git`, `<N>` 1..50, `<rel-path>`
  without `..`), classified honestly as a **Convention boundary** with a documented degradation
  sentence. Because `Bash` + `Write` used to derive `direct` commit authority, the new role-default
  flag `read_only_bash: true` (planner) keeps the derivation at `notify`, blocks a grant escalation
  and reports a grant on such a role as a violation (`scripts/lib/auto_commit.py`, precedent
  `report_write_only`); `.meta-config/auto-commit-allowlist.json` stays byte-identical, scenario
  106 keeps its #1181 assertions and only moves its negative example to the bash-free
  `orchestrator`. Rebaseline: planner/orchestrator slimming, compact and topology goldens, both
  `standalone/` renders, `tests/fixtures/ac01-baseline/hashes.json` (18 matrix renders),
  `_FIXTURE_TREES`, `_GOLDEN_CORPUS_SHA256`, `generated-file-hashes.json` and the Opencode context
  pins (`full` and `compact`, with the inherited part measured separately). No new execution engine,
  no new ledger/recovery format, no new finding-ID scheme, no provider branch.
- **Configurable secret-scan allowlist (`SPEC-secret-scan-allowlist`).** The commit scanner
  (`python3 scripts/sync.py --scan-staged`, `auto_commit.secret_scan_mode: commit`) gets a
  narrow, declared and counted exception channel under `security.secret-scan-allow`:
  project-relative `paths` globs (`**` only as a whole segment), path-bound `patterns` regex
  entries (`re.fullmatch` on the hit value, mandatory `paths` + `reason`) and two inline
  pragmas (`# secret-scan: allow` trailing on the finding line, `# secret-scan: allow-file`
  in line 1/2). A pragma only acts inside a declared `paths` scope (it can never widen it) and
  the file pragma is read from the staged blob, so an uncommitted pragma suppresses nothing.
  Suppressed hits never block and are reported as one INFO counter line
  (`path=`/`pattern=`/`pragma=`, never values). `scripts/lib/secrets.py` gains
  `SecretMatch`/`find_secret_matches` (offsets, all hits) while `scan_for_secrets` keeps
  byte-identical output and `_SAFE_PATTERNS`/`_SECRET_PATTERNS` stay unchanged. New stdlib
  module `scripts/lib/secret_scan_allow.py` (fail-closed loader: base `project.yaml` only, no
  overlay; self-protection for the scanner sources and the config). `--validate` errors on
  non-mapping blocks, unknown keys, over-broad globs (`**`, `*`, `**/**`, `**` inside a
  segment), non-compiling, empty-matching or wildcard-only regexes (a regex without any
  literal character is rejected — that is a literal-character heuristic, not a semantic
  catch-all proof), missing `paths`/`reason` and protected-path matches (prefix
  `security.secret-scan-allow.`), and warns on an ineffective block or `secret_scan_mode: off`.
  Glob matching is memoized dynamic programming, so a pattern with many `**` cannot stall the
  hook. No schema entry (D1), no hook change, no default exemption; scope is the commit path
  only, not the sync write check. Docs updated in `docs/api/cli-reference.md`,
  `docs/guides/framework-reference.md` and both full example configs.
- **Delegation-first orchestrator (`SPEC-delegation-first-orchestrator`).** Orchestrator template
  8.20.0 gains a gated `### 1a. Delegation-first — Direct-Read Policy` section and a
  `Research Brief` dispatch format mapped to `task-spec-v1` (no new schema); explorer template
  1.6.0 gains a gated `## 1. Briefing intake` while `explorer-output-v1` stays unchanged. New
  project option `orchestrator.delegation-first` (boolean, default `true`) in
  `.meta-config/project.yaml`, schema-mirrored as `delegation-first` under `orchestrator` in
  `config/project-config.schema.json` and wired to `DELEGATION_FIRST_ENABLED`
  (`scripts/lib/config.py`, `scripts/lib/variables.py`, `scripts/lib/standalone.py`, default
  `true`); `false` renders the unchanged legacy prompt branch, while tools (`Read`/`Write`
  etc.) stay in both branches. `roles.explorer.handoff.target_roles` includes `orchestrator`;
  reference/docs examples and README updated; behavior-eval case, scenarios
  `116-delegation-first-default` and `117-delegation-first-off` added; render goldens
  rebaselined and context budget ceilings re-pinned.
- **Opt-in PR-Templates (`pr-templates`, #957, `SPEC-PR-TEMPLATES-2026-10-11`).** New
  `pr-templates` block in `.meta-config/project.yaml` (schema-mirrored in both example
  configs, default off): a three-layer resolver (`project > platform > generic`) over
  `pr-templates/1-generic/{default,bugfix,release.<distribution>}.md`,
  `pr-templates/2-platform/<platform>-<variant>.md` and the project-owned override
  `.meta-config/pr-templates/<name>.md`; sync stage 12a3 writes the rendered PR
  templates under `.github/` with the PR ownership marker, in modes `off` / `scaffold` /
  `manage` (+ `force`), with stale cleanup and fail-soft OS errors. Generated PR
  templates are tracked in their own versioned sidecar
  `.meta-config/pr-template-index.json` (Q1/F-2; `generated-file-hashes.json` stays
  reserved for the issue family). New flags `--create-pr-template NAME` (never
  overwrites), `--pr-template-status` and `--pr-template-diff NAME` (both read-only),
  documented in `docs/api/cli-reference.md`. Consistency module
  `scripts/lib/consistency/pr_templates.py` reports seven `pr-templates.*` findings
  (`missing-required-section`, `unknown-placeholder`, `unknown-host`, `foreign-file`,
  `diverged`, `frontmatter`, `index-missing`) only while `pr-templates.enabled` is true.
  Rule `rules/1-generic/pr-template.md` is gated fail-closed on
  `pr-templates.enabled` and referenced by the `git` and `release` agents; the
  `agent-meta-manager` gained a PR-template proposal workflow and `meta-feedback` knows
  the labels `new-pr-template` / `new-platform-pr-template`. Includes the user guide
  `docs/guides/features/pr-templates.md` and scenario `115-pr-templates`.
  - **Registration duty from 2.1.0:** starting with `2.1.0` an unresolved placeholder
    aborts the sync (`_UNRESOLVED_PLACEHOLDER_GRACE_UNTIL`, `scripts/lib/variables.py`).
    `PR_TEMPLATE_NAME`, `DOD_CHECKLIST_BLOCK` and `PR_VARS.<key>` are built-in;
    project-defined variables used in a PR template must be registered under
    `pr-templates.variables` (or the ordinary `variables:` block).
- **Fähigkeit: Template-Konformität ist rotfähig und nachweisbar (#885).** Die Rubrik
  (`templates.rubric`) läuft gegen eine gemessene, nur schrumpfende Baseline statt
  `xfail(strict=False)`; `tests/test_consistency_runner_parity.py` verhindert, dass Check-Module
  wieder still aus den Runnern fallen; die Größen-Checks `templates.size-lines` /
  `templates.size-bytes` warnen oberhalb der Soft-Caps (300 Zeilen / 20 KB); und
  `templates.audit-evidence-*` prüft den Inventar-Digest des `template-audit`-Nachweises
  in `docs/audits/` (Kind `template`). `template-auditor.md` (1.2.0) beschreibt den gemessenen
  Guard-Stand; die Abdeckungsmatrix steht in `docs/guides/features/consistency-check.md`.
- **Configurable merge policy for agent merges to `main` (#783).** New `git` keys
  `merge-policy` (`manual` | `agent-allowed`, default `manual`) and
  `merge-enforcement` (`off` | `warn` | `deny`, default `off`) plus
  `git.provider-overrides.<provider>.*` (precedence provider override > project >
  default), mirrored in `config/project-config.schema.json` and validated by the
  stdlib resolver `scripts/lib/merge_policy.py` (`SPEC-merge-policy-783`, ADR
  `docs/adr/0011-merge-policy.md`). Default invariant: `manual`/`off` is the default,
  the rendered templates stay byte-identical and no golden baseline is rebaselined.
  Enforcement is opt-in via `merge-enforcement` in {`warn`, `deny`} and covers the
  orchestrator guard scope `git merge`, `gh pr merge` and REST merge
  (`gh api … -X PUT …/pulls/<N>/merge`, OQ-3) before the strict-mode/sentinel exits,
  with an actor matrix (human / `agent:git` / `agent:other`). The new declared
  provider capability `merge-gate-hook` (`config/ai-providers.yaml`) gates the prompt
  claim (no provider names in code; undeclared = prompt-level convention only).
  Consistency checks `merge-policy.*` (invalid, incompatible, unreadable,
  unknown-key, no-hook-support, capability-mismatch, render-drift), Admin-UI fields
  in the `git` section (`git-merge-policy`, `git-merge-enforcement`,
  `git-merge-policy-provider-override` with HTTP 400 validation and help-ids in
  `docs/api/admin-ui-reference.md`) are included.
  - Correction note: `docs/plans/2026-10-06-bugfix-wave-plan.md:307` listed #783 as a
    follow-up fix to #528 (output-contract ratchet). That was a misassignment — #783
    is this configurable merge policy (`SPEC-merge-policy-783`); the historical plan
    file stays unchanged.
- **Opt-in `model_range`: tier clamp per task size (#960).** A new optional
  top-level `model_range` block in `.meta-config/project.yaml` (mirrored as
  shape in `config/project-config.schema.json`) maps a task size (`S`/`M`/`L`/`XL`)
  to a tier bracket `{min, max}` and clamps the resolved role tier into it at
  sync time in `_resolve_model_raw` (`scripts/lib/tier_mapping.py`:
  `tier_rank`, `clamp_tier_to_range`, `normalize_bracket_to_preset`,
  `MODEL_RANGE_DEFAULT`). Project policy only, no role default: without the key
  the model resolution is unchanged (AC-1, Rev. 3) — the only unconditional
  deltas are the orchestrator §4 paragraph and the template version 8.19.0.
  Brackets are normalized inward against the active preset; an empty bracket
  skips the clamp. Explicit overrides (`model-override-all`,
  `model-inherit-main-chat`, `model-overrides`, `tier-overrides`, `ignore-tiers`)
  win, and a per-task `payload.tier_override` still wins inside the bracket
  (audited). `_validate_model_range` in `scripts/lib/config.py` hard-rejects
  invalid blocks with five ERROR codes (`model-range.invalid`,
  `model-range.size-unknown`, `model-range.tier-unknown`,
  `model-range.min-above-max`, `model-range.non-monotone`); the consistency
  scanner adds three WARNING/INFO findings (`model-range.preset-gap`,
  `model-range.inert`, `model-range.summary`). ADR:
  `docs/adr/0010-model-range-tier-clamp.md` (Refs #960 — issue stays open).
- **Domain subfolders for role templates — capability without migration (#820).**
  `scripts/lib/discovery.py` is the one role-discovery source (`iter_role_templates`,
  `find_duplicate_stems`, `find_depth_violations`, `load_domains`,
  `resolve_extends_path`); `frontmatter`, `standalone`, `hermes_export`, the four
  consistency scanners and the admin server consume it instead of globbing
  `agents/1-generic/*.md` on their own. A role template is either flat
  (`agents/1-generic/<role>.md`) or sits in exactly one domain folder
  (`agents/1-generic/<domain>/<role>.md`, `MAX_DEPTH = 1`); the new framework file
  `config/domains.yaml` declares the legal folder names (start set `se`,
  `knowledge`) and is validated like a framework file, not like project config. Role
  identity stays the file stem, so a stem that appears twice is
  `discovery.duplicate-role-stem` (ERROR) and an undeclared folder — or any folder
  below a domain — is `discovery.unknown-domain-folder` (ERROR) instead of being
  skipped silently; `discovery.domains-unreadable` fails closed on an unusable
  allowlist and `discovery.domain-inventory` reports the per-domain role count as
  INFO. `based-on:` accepts a domain subpath (`1-generic/<domain>/<role>.md@<version>`)
  in both readers — the composition resolver and the permission inheritance — so a
  pin stays one string. The admin server addresses a domain role as `<domain>/<role>`:
  the listing keeps plain id strings plus one `domain` field per entry, an undeclared
  domain is HTTP 400, a missing role inside a declared domain HTTP 404, and the
  traversal refusal is an allowlist grammar instead of a slash blocklist (Refs #1572).
  The four scanners that used to skip nested templates (`provider_literals`,
  `issue_labels`, `project_context_injection`, `consistency-check.collect_agent_files`)
  inspect them now (Refs #1573). No physical migration: no `git mv`, no rename or
  delete under `agents/1-generic/`, and no change to the 18 `based-on` pins — see
  `docs/adr/0009-domain-subfolders.md`, which also names the blast radius of the later
  move (18 pins, ~150 path literals, 26 registered worktrees).
- **Provider isolation: role-declared analysis exceptions and a private-path
  boundary (no issue).** `provider-isolation-exceptions` in `project.yaml`
  (role -> foreign dirs) turns a matching isolation-dir from the full read+write
  deny into READ-ONLY isolation, so an expert role (`claude-expert`,
  `gemini-expert`, ...) can analyse a foreign provider configuration without
  changing it: Claude gets `Edit(<glob>)`/`Write(<glob>)` instead of the bare
  deny glob, Opencode v1 an `allow` in `read` before the deny globs (recorded in
  the new `isolation-read-allow` namespace) plus an `edit` deny, Opencode v2 only
  an `edit` deny triple (new `isolation-v2` namespace, sharing the list-merge
  helper with the runtime gate), Gemini a TOML rule with the write tools only,
  Continue a read-only section. The role map declares the owning expert
  intent only: enforcement is provider-wide on every mechanism because the
  permission surfaces are provider-wide (an Opencode v2 triple scopes an
  action, not a role) -- per-role enforcement is a documented follow-up for
  providers that offer agent-scoped permissions. The new
  `isolation-private-paths` registry key
  (agent memory, local settings, managed state) keeps the FULL read+write deny
  below an exempt parent dir; the Claude, Opencode and Gemini entries declare
  it, and the provider-entry schema accepts it. New always-on rule
  `agent-memory-boundary` (delivered through the file channel in the `default`
  preset, `embed: false`, because the Codex 32 KiB `project_doc_max_bytes` hard
  cap leaves no room for its body; the fixed lazy pointer was shortened at the
  same time). Docs: `docs/guides/project.yaml.example`,
  `docs/guides/features/agent-memory.md`, `docs/providers/multi-provider.md`.
  Scenario `114-provider-isolation-exceptions`, tests in
  `tests/test_provider_isolation_exceptions.py`.
- **Declarative CI workflow naming convention and generated approval-gate
  table (#1562).** `conventions.ci.workflow_naming` (free-form `conventions`
  block, framework default in the new top-level `ci-workflow-naming` section of
  `config/conventions-presets.yaml`) declares a small prefix vocabulary
  (`Check`, `Release`, `Publish`, `Ops`, `Docs`) and a separator. The guard
  `scripts/ci_workflow_conventions.py --check` fails on a workflow whose
  `name:` violates the pattern unless it is allowlisted WITH a reason (a stale
  or reason-less allowlist entry is an error, so no workflow is silently
  unguarded), and on a stale `docs/CI_GATES.md`; `--write` regenerates the table
  (per workflow: triggers, declared `environment:`, approval-timeout source).
  The non-rendered `ci` conventions domain no longer hits the one-role
  invariant of the rendered domains (`resolve_conventions`). agent-meta
  dogfoods it: its four workflows are renamed (`Check - ...`, `Release - Gate`)
  and `validate.yml` runs the guard. Guide:
  `docs/guides/ci-workflow-conventions.md`.
- **Antigravity documented mechanics behind capability flags (#1535, split from
  #1419 audit finding 12).** Seven new `config/provider-capabilities.yaml` flags
  (all explicit `false` on every provider, so the default sync output stays
  byte-identical; only a real bool `true` opts in): the lifecycle events
  `hook-stop`, `hook-pre-invocation`, `hook-post-invocation` (plus the existing
  `hook-session-start`) register `Stop`, `PreInvocation`, `PostInvocation` and
  `SessionStart` from a hook's `# event_capability:` / `# extra_events:` header.
  `SessionStart` now uses the documented flat handler list;
  `antigravity-json-adapter.sh` v1.4.0 translates a Stop block verdict to
  `{"decision": "continue", "reason": …}` (mapping `continuationActive` to
  `stop_hook_active`) and SessionStart context to `injectSteps`. The
  `antigravity-agent-main-agent`, `antigravity-agent-subagent` and
  `antigravity-agent-command-execution-policy` flags emit
  `mainAgent`/`subagent`/`commandExecutionPolicy` from
  `provider-options.Gemini.subagent-fields.<role>` on the `antigravity` profile;
  `antigravity-plugin-export` writes the managed, manifest-only
  `.agents/plugins/<project-slug>/plugin.json`. Docs:
  `docs/providers/gemini-cli.md`, `docs/providers/multi-provider.md`
  (https://antigravity.google/docs/hooks,
  https://antigravity.google/docs/plugins,
  https://antigravity.google/docs/build-plugins,
  https://antigravity.google/docs/subagents, retrieved 2026-11-30).
- **OpenCode documented mechanics behind capability flags (#1534, split from #1419
  audit finding 12).** Fifteen new `config/provider-capabilities.yaml` flags (all
  explicit `false` on every provider, so the default sync output stays
  byte-identical; only a real bool `true` opts in):
  `opencode-permission-external-directory` (the v2 agent `permissions[]` gains the
  `external_directory` deny), the five observe-only plugin hooks
  `opencode-plugin-hook-execute-after`, `opencode-plugin-hook-shell-create-before`,
  `opencode-plugin-hook-session-compaction`, `opencode-plugin-hook-session-context`,
  `opencode-plugin-hook-session-prompt`, the skill discovery controls
  `opencode-skill-autoinvoke-metadata` and `opencode-skill-disable-model-invocation`,
  the agent options `opencode-agent-hidden`, `opencode-agent-color`,
  `opencode-agent-steps`, the command fields `opencode-command-subagent` and
  `opencode-command-model-variant`, the managed `opencode.json` key
  `opencode-config-instructions` and the per-server MCP key
  `opencode-mcp-protocol`. Values come from `provider-options.<P>`
  (`agent-frontmatter`, `command-frontmatter`, `instructions`, `skill-autoinvoke`,
  `skill-disable-model-invocation`); a configured value without its flag warns
  instead of disappearing. The pre-existing agent `steps`, agent `model#variant`
  and MCP `timeout` emission is unchanged. Docs: `docs/providers/opencode.md`,
  `docs/providers/multi-provider.md` (https://opencode.ai/docs/permissions,
  https://opencode.ai/docs/build/plugins/server/, https://opencode.ai/docs/skills,
  https://opencode.ai/docs/agents, https://opencode.ai/docs/commands,
  https://opencode.ai/docs/config, https://opencode.ai/docs/mcp-servers,
  retrieved 2026-11-30).
- **Opt-in Antigravity plugin component bundling (#1535).** The Antigravity
  plugin export can now bundle workspace artifacts on top of the manifest, each
  behind its own capability flag (default `false` everywhere, so the default
  output stays byte-identical; inert without `antigravity-plugin-export`):
  `antigravity-plugin-skills` copies the workspace `skills_dir` tree into
  `skills/<name>/` (multi-file skills, binary files byte-exact, exec bit kept,
  symlinks skipped; the harness namespaces them as `<plugin>:<skill>`) and
  `antigravity-plugin-mcp` writes `mcp_config.json` carrying only the
  `mcpServers` object of the committed MCP config (no other settings; an empty
  or invalid source writes nothing; server keys are namespaced as
  `<plugin-name>_<server-key>`). Rules, hooks and agents stay unbundled on
  purpose: the harness loads every rule it finds and runs plugin hooks in
  addition to workspace hooks (double injection/execution), and agent
  name-conflict precedence is undocumented. The plugin writer now reconciles
  the managed file set (`.agent-meta-managed`) instead of writing a single
  manifest: unwanted managed files are removed, empty parent chains pruned and
  project-owned files are never overwritten. Docs:
  `docs/providers/gemini-cli.md` (https://antigravity.google/docs/plugins,
  https://antigravity.google/docs/build-plugins, retrieved 2026-12-13). Tests:
  `tests/test_antigravity_plugin_export.py`,
  `tests/test_antigravity_capability_flags.py`.

### Changed
- **Hermes W0a decision records and Antigravity runbook finalized (#1668, #1667, #1432).**
  `docs/adr/0016-hermes-provider-target.md` … `0020-hermes-plugin-install-contract.md` record the
  provider target, thin-plugin, fleet-speaker, model-range-routing and plugin-install decisions;
  `docs/analysis/runbooks/hermes-o19-runtime-probe.md` gains the O19 runtime probe, and
  `docs/analysis/runbooks/antigravity-runtime-probe.md` is finalized for Hermes hosts. Documentation
  only — no template, script or render change.
- **Fleet tokens travel only in an HTTP header or a `0600` file.** The fleet admin token is read
  from `--admin-token-file` or `<state-dir>/admin.token` (created on first `serve`), and the
  instance client reads `fleet.token-file` only; `AGENT_META_FLEET_ADMIN_TOKEN` and
  `AGENT_META_FLEET_TOKEN` are no longer read anywhere (no env fallback, no URL/query token).
  `fleet_protocol.resolve_secret(env_var, path)` becomes `read_secret_file(path)`, the client
  settings require `token-file` (otherwise `token_missing`, fail closed), and
  `docker-compose.fleet.yml` drops its mandatory `AGENT_META_FLEET_ADMIN_TOKEN` interpolation in
  favour of `/data/admin.token` on the state volume. The admin-server hook still pops
  `AGENT_META_FLEET_TOKEN`, but only as a scrub (no child process inherits it) plus a deprecation
  warning — the value is never used as a token. Tests: `tests/test_fleet_protocol.py`,
  `tests/test_fleet_server.py`, `tests/test_fleet_client.py`, `tests/test_fleet_container.py`.
- **Fleet token outages are visible instead of silently inert.** A missing, empty or non-`0600`
  instance token file keeps Fleet fail closed (`token_missing`) but now surfaces: exactly one
  stderr warning plus one `token_missing` row in `.meta-viz/fleet-audit.log` per outage (re-armed
  when the file appears), and the admin start banner says `Fleet: inert — no readable token at
  <path>` instead of claiming `Fleet: enabled`. An explicit `--admin-token-file` is authoritative:
  a missing or empty file ends `serve` with exit `1` (`admin_token_file_unusable`) instead of
  falling back to, or generating, `<state-dir>/admin.token`.
- **Repo-local secret-scan allowlist for the synthetic `sk-live-…` fixtures.** This repository's
  own `.meta-config/project.yaml` now declares `security.secret-scan-allow` for the three test
  modules carrying synthetic `sk-live-…` values (#1594 masking/redaction tests), so a commit that
  only touches those fixtures is no longer blocked by `--scan-staged`. Deliberately narrow: two
  path-bound value regexes and no `paths` entry, no `tests/**` and no `docs/**` glob — the same
  value outside the declared files and every real secret still block. Regression tests:
  `tests/test_secret_scan_allow_repo_fixtures.py`.
- **Admin token is memory-only server-side (#1593, decision 2).** `scripts/admin-server.py`
  no longer generates a network token: `--mode network` requires an explicit token
  (`--admin-token`, `ADMIN_UI_TOKEN`, `admin-ui.token` or `admin-ui.token-file`) and fails
  closed otherwise. The start banner prints no `Token:` line and no `?token=` deep links,
  the token is transported to the detached child via `ADMIN_UI_TOKEN` only, and the child
  log tail echoed after a failed start is redacted. `docs/ui/fleet-ui.html` keeps the fleet
  admin and write token in JS memory only (no `sessionStorage`/`localStorage`, no restore on
  reload); the fleet server's documented `0600` `<state-dir>/admin.token` credential is
  unchanged and prints only its path. **Breaking:** scripts or bookmarks that relied on the
  printed `?token=` URL must supply the token at start and enter it in the UI login overlay.
- **`AM_ALLOW_PROTECTED_WRITE=1` needs an explicit config opt-in and is audited (#1637).**
  The protected-path override of the repo-containment hook is no longer an environment-only
  switch: it fires only when `repo_containment.allow-protected-write` is `true` **and**
  `AM_ALLOW_PROTECTED_WRITE=1` is set in the hook environment. New schema key
  `repo_containment.allow-protected-write` (boolean, default `false`) in
  `config/project-config.schema.json`; a non-boolean value is rejected by
  `_validate_repo_containment` (hard exit) and resolves to `false` in the deployed reader
  (`hook_containment_config.py`), so a typo can never open the gate. Every actual bypass is
  appended to the established guard audit log `.claude/hooks/.guard-audit.log` through
  `hook_audit_log_append` (timestamped `AM_CONTAINMENT_BYPASS` record with override, final
  verdict, target and matched protected root; 0600 before the first byte, rotation and
  redaction included; best effort — a failing audit sink never blocks or crashes the hook).
  The record is one **JSON object per line** and now also carries `tool` plus the payload
  `agent_id`/`session_id` identity (`unknown` fallback) and, for Bash, `command`; control
  characters are JSON-escaped, so a newline in a write target cannot forge a second record, and
  credential-shaped values are masked before serialisation so the line-oriented audit redaction
  cannot truncate the JSON.
  The audit log sits inside the writable jail, is append-only by convention only and is not
  tamper-evident (an actor with repo write access can remove or truncate it).
  The path module forwards the resolved opt-in as an optional ninth argv
  (`hook_containment_path.py`; the 5/6/8-argument forms stay valid and never enable the
  override), the non-deployed kernel mirrors the two-condition gate
  (`kernel/containment.py::override_active`, parity pinned in `tests/test_protected_paths.py`),
  and the protected-path block message no longer advertises the override. Root containment
  and the tmp-sink rule stay unchanged. Documented in
  `docs/concepts/repo-containment-prison-mode.md` §6.5.
- **`scenario-suite` release gate default now matches its header (`enabled_by_default: false`) for agent-meta itself.**
  The repo's own `.meta-config/project.yaml` no longer forces
  `release-gates.scenario-suite.enabled: true`, so the sync-baked code default in
  `.agents/hooks/release-gates/scenario-suite.sh` is `false` instead of `true` — the header
  and the deployed script no longer disagree. The full catalog stays mandatory for releases:
  CI runs it on every `v*` tag (`.github/workflows/release-gate.yml`). A deliberate local
  release run opts in again via `release-gates.scenario-suite.enabled: true` or a one-off
  `PRE_RELEASE_GATE_ENABLED=true`. New pins in `tests/test_scenario_suite_gate.py` cover all
  three paths (absent → disabled, project config → enabled, baked deployed default false).
- **OpenCode v2 runtime-gate plugin flipped to `MODE=enforce`/`STRICT=true` (#1256).**
  After the P6 live verification passed (2026-12-16, opencode v2.5.1, node v22.22.1,
  all points P1-P7 green, every deny prevented the action), the generator now bakes
  `MODE=enforce` and `STRICT=true` (`scripts/lib/runtime_gate.py::_baked_plugin_mode`,
  `_render_plugin_template` default; template comments updated). The P6 read contract is
  closed: the runtime consumes the in-place **mutation** of the permission event (a pure
  return object is ignored); `applyDecision` mutates and returns. The static
  `permissions[]` deny remains the fallback in both plugin modes (P6b: a static deny is
  final, hook not called, no double block). `runtime-gate.plugin-mode` stays declarative;
  its schema/`GATE_*` bundle default flips to `enforce` (explicit `observe` remains valid
  but does not downgrade the artifact). `config/provider-capabilities.yaml` keeps
  Opencode's provider-wide `runtime_gate: permission` so the static v1 surface stays on
  the PARTIAL permission tier (v2 resolves `plugin` from the surface keys). Docs
  (`docs/providers/opencode.md`, `docs/concepts/runtime-gate-tiers.md`,
  `docs/process-capability-gaps.md`, `docs/specs/2026-12-07-opencode-gate-deny-spec.md`),
  `agent-meta-manager` §10f (2.0.3 -> 2.0.4), scenario 69 and the AC-01/golden
  baselines follow.
- **`issue-conventions.enabled` defaults to `true`; legacy role label blocks removed (#1211).**
  A project without an `issue-conventions` section now renders the resolved taxonomy into
  `feedback`, `meta-feedback`, `bug-feature-analyzer` and `git` and generates
  `docs/issue-labels.md` (the adapter inherits from `variables.GIT_PLATFORM`,
  `git.platform` or the schema default `GitHub`). `LEGACY_ROLE_BLOCKS` and the per-role
  overlay in `agent_sync.py` are deleted (AC-2/AC-3). The opt-out stays: explicitly setting
  `issue-conventions.enabled: false` renders neutral empty issue variables
  (`ISSUE_TAXONOMY_ENABLED="false"`), writes no generated doc or tracker templates and
  silences the `issue-labels.*` consistency checks. Migration: projects that want the
  previous "no taxonomy" output set `issue-conventions.enabled: false` in
  `.meta-config/project.yaml`; projects without the section get the rendered taxonomy.
  `docs/issue-labels.md` carries the generated-page marker and is exempt from the
  doc-index root-page requirement. AC-01 and slimming goldens are rebaselined
  accordingly.
- **Antigravity adapter: embedded Python no longer expanded by the shell
  (#1579).** `hooks/1-generic/antigravity-json-adapter.sh` v1.4.1 replaces
  every double-quoted `python -c "…"` block with a single-quoted heredoc
  (`"$PY" - … <<'PY'`, payload/reason via fd 3), so backticks in Python
  comments (`` `continuationActive` ``, `` `stop_hook_active` ``) no longer run
  as shell command substitutions and no longer emit `command not found` noise
  on stderr; payload translation, verdict mapping and exit codes unchanged.
- **Provider isolation is ON by default (no issue).** `.meta-config/project.yaml`
  no longer opts out (`provider-isolation: disabled` removed), so the
  self-hosting repo now generates the cross-provider deny artifacts for Claude,
  Opencode and Gemini; `disabled` stays the explicit opt-out. The Claude deny
  merge now leads the list so the MCP-deny writer and the isolation writer no
  longer reorder each other (`sync.py --check` stays clean).
- **chore(agents): trim the always-on agent descriptions to the 100 B cap (#1546).**
  Shortening the frontmatter `description` scalars of the roster shrank the rendered
  description index of the 72-role roster from 10,021 to 6,622 B (-33.9 %); no role
  was removed and role bodies are unchanged. The always-on session sum of a freshly
  rendered lazy project drops from 24,647 to 21,248 B (entry-file 2,573 + rules
  10,473 + descriptions 6,622 + skill-index 1,580), and the self-hosting rendered
  `.claude/agents/` index drops from 7,895 to 5,260 B over 58 roles (largest
  offenders now at the 100 B cap). `SESSION_MEASURED_BYTES` in
  `tests/test_agent_budget_ratchet.py` is lowered deliberately from 24,647 to
  21,248 B (256 B headroom unchanged).
- **Subagent controls: opt-in, capability-gated worker frontmatter (#1531).**
  Five new `config/provider-capabilities.yaml` flags (all explicit `false` on every
  provider, so the default render stays byte-identical): `subagent-disallowed-tools-agent`
  merges `Agent` into a worker's `disallowedTools` (technical anti-recursion; the
  dispatcher role from `role-defaults.yaml` `subagent_controls.dispatcher_roles` is
  exempt), `subagent-max-turns`, `subagent-effort`, `subagent-skills` and
  `subagent-omit-claude-md` emit `maxTurns`, `effort`, `skills` and `omitClaudeMd` from
  `project.yaml` overrides (`max-turns-overrides`, `effort-overrides`,
  `subagent-skills-overrides`, `omit-claude-md-overrides`) or role-defaults
  (`max_turns`, `effort`, `subagent_skills`, `omit_claude_md`) with the usual precedence
  project > role-defaults > unset. Wired through the data-driven transform key
  `inject-subagent-controls` on the Claude entry; no provider-name branch. Values are
  type-validated in `--validate` and by the project schema. Docs:
  `docs/providers/multi-provider.md`, `docs/guides/project.yaml.example`
  (https://code.claude.com/docs/en/sub-agents, retrieved 2026-11-30).
- **`scripts/lib/roles.py` split into focused modules (#1556).** The role module is
  now a facade: `role_config.py` (cached `role-defaults.yaml` loader with the legacy
  `roles.config.yaml`/`roles.config.json` fallbacks, role map, security-critical
  lookup), `model_resolution.py` (tier/alias/source-token -> model ID, provider
  `model-format`, routing scope, collectors, orchestrator pin, `resolve_model`),
  `tier_mapping.py` (tier sequence, SE-focus upgrade, cached `tier-presets.yaml`
  loader) and `role_attributes.py` (`permissionMode`, memory scope, temperature, max
  tokens, steps). `roles.py` keeps the canonical activation resolver and re-exports
  every moved name, so all existing `from .roles import ...` call sites are
  unchanged; the provider-agnostic allowlist follows the two legacy
  default-parameter sites to `model_resolution.py`.
- **Consistency scan: prune skipped directories during the walk (#1362).**
  `artifact_locations._iter_files` now walks with `os.walk` and prunes
  `_SKIP_DIRS` (`.tmp`, `.git`, `node_modules`, ...) instead of traversing them
  and filtering afterwards. Output is identical (same files, same sorted
  order). Measured on this repo: full project walk 38.4 s -> 0.35 s (median,
  n=5) and `sync.py --validate` 69.2 s -> 32.2 s (median, n=3). The AST parse
  cache from the same issue was measured as a net regression and is not
  merged.
- **Report contract wired into the audit roles (#1278).** Every role whose
  `handoff.output_contract` is an audit report (`audit-findings-v1`,
  `audit-plan-v1`, `ai-security-audit-v1`, `dependency-audit-v1`,
  `lifecycle-audit-v1`, `log-analysis-v1`) now references the `report-contract`
  lazy rule in its template: status header (`> Status: WIP|ABGESCHLOSSEN`),
  mandatory `## Nicht geprüft` section and `_(pending)_` markers until final.
  `DRAFT` is accepted as an alias of `WIP` (explicit deviation from IC-1278-1,
  noted in the spec). `tests/test_report_contract_docs.py` derives the role set from
  `config/role-defaults.yaml` (never hardcoded) and fails when a new audit
  contract role is not wired. `homeassistant-log-analyzer` re-pins
  `based-on: 1-generic/log-analyzer.md@1.7.0`. Rebaselined pins: AC-01
  manifest (63 hashes), AC-T4 fixture-tree digest, the three affected
  `slimming-golden` files and `_GOLDEN_CORPUS_SHA256` (`fad63748..` ->
  `9a36d457..`); `compact-golden`, the topology goldens and the context
  budgets are unchanged.
- **HACS entity-ID migration: dirty-registry robustness, error path, release gates (#1106).**
  The `hacs-integration-development` rule now treats a dirty registry as the normal case: the
  anchor is derived from the actual registry (≥ 2 supporting entities, majority-trimmed) instead
  of a fixed constant, a single outlier degrades to `custom_entity_id` (warning, non-blocking)
  instead of emptying the anchor, and `device_slug_ambiguous` is reserved for genuine ambiguity.
  `MIGRATION_ERROR` is documented as "entry not loaded" (`state.recoverable = False`, restart
  only) with a repair-issue path and a `.storage` recovery procedure. Pre-release test matrix
  (`hacs-tester`), release gates for breaking migrations incl. the MINOR case (`hacs-release`),
  CI duties (`hacs-devops-engineer`), a reviewer fail predicate F6 (`hacs-code-reviewer`) and a
  developer anchor (`hacs-developer`) complement it; scenario assert 49 asserts the new tokens.
- **OpenCode v2 runtime gate enforce kernel (#1256).** The v2 gate plugin now normalizes
  tool/permission events and classifies them (`allow`/`deny`/`ask`/`abstain`); the allowlist holds
  delegated roles only (the entry-point role is excluded). A malformed event is denied
  (fail-closed) while a statically denied event is left untouched (no double block). `MODE` stays
  `observe` and `STRICT` stays `false` until the P6 matrix is green; `runtime-gate.plugin-mode`
  remains declarative only.
- **ReqogniLoom: plugin path preferred, catalog as fallback (PR C).** The catalog entry gains
  `plugin-preferred: true`; when a provider's user-level plugin file (capability
  `external_plugins_file`, e.g. `~/.claude/settings.json` → `enabledPlugins`) verifiably lists the
  server's plugin id (`external-plugin-id-prefix`), the catalog server is no longer emitted for that
  provider and the sync logs exactly one INFO `mcp.plugin-preferred` (server, provider, file). The new
  `scripts/lib/mcp_plugin_preference.py` decides from capability data only — no provider or server
  name in code. Precedence, strongest first: `plugins.<server>.enabled: false` > `provider-skip`
  (now one INFO `mcp.provider-skip`) > plugin preference — one decision and one log line per
  (server, provider), never an additional `mcp.duplicate-plugin` WARN. Undetectable activation (file
  missing, project/local activation) keeps the old behaviour: entry emitted, WARN kept. The
  `reqogniloom` `agent-hint` is rewritten as a domain guide (twelve domains mapped to the six role
  sets, no per-tool table, no duplicate-binding prose); the setup guide documents the plugin path and
  its limit explicitly — on that path the whole server surface is bound session-wide, so the per-role
  domain narrowing does not apply (R4). `--validate` reports `mcp.plugin-preferred` as INFO, which
  never affects the exit code. Version `2.0.0-beta.13`; rebaseline of the rendered version lines in
  the generated context files and `standalone/**`.
- **ReqogniLoom activation contract: one URL var, one secret, one credential header (PR A).**
  `config/plugin-catalog.yaml` now sends exactly `X-API-Key: {{REQOGNILOOM_API_KEY}}` to
  `{{MCP_REQOGNILOOM_URL}}/mcp/sse/`; the `Authorization: Bearer` header and the three decorative
  `X-{Project,User,Workspace}-ID` headers are gone, and the catalog declares
  `secrets: [MCP_REQOGNILOOM_URL, REQOGNILOOM_API_KEY]` plus
  `secrets-deprecated: [MCP_REQOGNILOOM_API_KEY]`. The provider-config emitter canonicalises a
  deprecated placeholder to `${REQOGNILOOM_API_KEY}` (never the value), `check_mcp_health` warns with
  `mcp.secret-deprecated` naming the canonical target, and `--validate` reports
  `mcp.connection-header` for a second credential or any identity header. Setup guide, secrets template,
  the spec/plan index and a doc-consistency test (IC-10 items 1–4, 6) follow the same contract.
  Rebaseline: the version bump moves the rendered version line in the generated context files and the
  `standalone/agents/**` headers.
- **ReqogniLoom tool domains replace the 54-tool allow-list (PR B).** The catalog's tool keys are
  renamed catalog-wide to `tools.allowed_tools`/`tools.blocked_tools`; `config/plugin-catalog.yaml`
  drops `reqogniloom.tools.allowed` (54 entries) and keeps 19 `blocked_tools` (adds
  `workspace.llm_system_prompt`). Six roles (`requirements`, `validator`, `planner`,
  `concept-specifier`, `concept-architect`, `knowledge-querier`) opt in via `mcp-tool-domains` and
  `mcp-allow-write` in `config/role-defaults.yaml`; the generator expands the prefixes through the new
  `scripts/lib/mcp_manifest.py` against the vendored snapshot
  `config/mcp-manifests/reqogniloom.tool-manifest.json` (tag `v1.9.0-beta.10`, 318 tools / 50
  prefixes, `source_commit 48153ad5…`), fail-closed and deterministic. `mcp-role-overrides` >
  `mcp-role-tool-overrides` > role defaults > `blocked_tools` precedence is implemented and
  tested. The deny rules, the always-on guardrail list and the generated MCP skill body all read the
  new block key. `--validate` gains `mcp.manifest-missing`, `mcp.manifest-integrity`,
  `mcp.domain-unknown`, `mcp.tool-unknown`, `mcp.role-domains-missing` and `mcp.legacy-tool-keys`;
  `config/project-config.schema.json` documents `mcp-role-tool-overrides`. Setup guide and
  `docs/howto/new-mcp-server.md` document domains instead of individual tools. Rebaseline: the six
  role frontmatters gain 10–40 `mcp__reqogniloom__*` entries, so the AC-01 baseline, the generated-file
  hashes, the guarded context hashes and the standalone renders move.
- **Hook kernel migration steps 2+3: normalize and adapterize Claude (#1528, part of #1257).**
  `hooks/1-generic/lib/hook_common.sh` (1.15.0) gains the only bridge to the provider-neutral kernel:
  `hook_norm_event` turns a Claude-contract payload into the `NormEvent` JSON (`tool_kind`, `path`,
  `command`, `cwd`, `project_dir` from adapter-owned `AM_PROJECT_DIR`, `agent_id`, `declared_agent`,
  `identity_source`, `event`) and `hook_decision_exit` is the ONE mapper from a kernel `Decision`
  (`allow`/`deny`/`ask`) to Claude's exit protocol (`ask` is the existing `permissionDecision` JSON
  variant, not a second block protocol). `hooks/1-generic/lib/kernel/cli.py` adds the JSON wire format
  (`python3 -m kernel`: `NormEvent` in, `Decision` out). Hook headers name a contract, never a
  provider: `# provider: Claude` becomes `# requires: claude-code-json` (graphify guards 1.2.1), and
  `scripts/lib/hooks.py` deploys a hook only where every `requires` item (hook protocol or
  `capability:<name>`) is satisfied. Rebaseline: the `hook_common.sh` and graphify-guard renders in
  the AC-01 baseline.

### Security
- **Security rest, findings 5–8: fail-closed on missing targets, no secrets-permission
  window, no silent empty config (#1593).**
  - `hooks/1-generic/lib/kernel/__init__.py` — a `write` event without a target path is
    now denied (`kernel.write-no-path`, `kernel.write-unresolved` for a gate that returns
    no verdict with a path present) instead of falling through to `allow`. The
    containment gate keeps returning `None` for "no target to judge"; the dispatcher owns
    the fail-closed default and now matches the deployed hook, where
    `hook_containment_path.path_verdict` returns `BLOCK` for an empty target.
  - `scripts/admin-server.py` — a `PROJECT_FILES` config (`.meta-config/*.yaml`, may hold
    `admin-ui.token` and tool credentials) is written through a temp file that is created
    `0600` (`os.open` mode + `fchmod`, `O_NOFOLLOW`) *before* the first byte. The
    `os.replace` therefore already moves an owner-only file into place: the umask-derived
    window between create and the later `chmod 0o600` (issue #589) is gone. The chmod stays
    as a belt-and-braces sync.
  - Findings 5 and 6 of the audit were already fixed before this change and are now pinned
    by tests: an unparseable `secrets.local.yaml` raises `SyncError` (no silent empty that
    would append empty keys and shadow filled-in values), and the
    `load_provider_capabilities` call in `scripts/lib/skills.py` catches only expected
    registry-read errors (`OSError`/`UnicodeError`/`SyncError`) and surfaces them as a
    warning while unexpected exceptions propagate.
  - Tests: `tests/test_security_1593_rest_2.py` (4 of 12 cases were red before the change).
- **Lib hardening batch B: Mermaid injection sink, quoted-key redaction, symlink-safe
  chmod (#1593, #1594).** Review findings F-1…F-8 from the security audit:
  - `scripts/lib/viz.py` — role names are no longer interpolated into Mermaid source.
    Node ids are reduced to `[A-Za-z0-9_-]` (`_mermaid_id`, collision-suffixed by
    `_mermaid_ids`), labels are emitted only as quoted `id["label"]` nodes with `%`,
    quotes, backslashes and CR/LF removed (`_mermaid_label`), and `class`/`classDef`
    lines use ids only. A role name carrying `%%{init: ...}%%`, a `click` statement or
    a newline can no longer reach the parser; HTML escaping alone did not sanitize
    Mermaid grammar. The mindmap renderer (`agent-mindmap.md`) uses the same reducers,
    and its Markdown detail lines are collapsed to one line.
  - `scripts/lib/redaction.py` — the quoted-key pattern no longer fails open: the value
    is one quoted literal that honours backslash escapes (an embedded `\"` used to end
    the match early and leak the tail), an unterminated/truncated value is masked to the
    end of the line, and camelCase/compound keys (`sessionToken`, `clientSecret`,
    `private_key`, `credential`) are covered. The generic `key=value` rule now masks a
    whole quoted value (spaces and escapes included) instead of its first token.
  - `scripts/lib/permissions.py` — the owner-only chmod is applied via
    `os.open(O_RDONLY|O_NOFOLLOW|O_NONBLOCK)` + `os.fchmod`, never `os.chmod(path)`:
    a symlink swapped in after the advisory `lstat` is refused instead of followed, the
    mode change cannot be retargeted by a path replacement, and a FIFO swapped in cannot
    block the open. A missing **target** is now a reported finding (`missing`) while a
    missing **sibling** stays expected (`missing-sibling`).
  - `scripts/lib/yaml_cache.py` — the secret-store exclusion compares the file name
    before any `resolve()`, so ordinary documents do not pay a resolve chain on the hot
    read path (symlinks and secret basenames are still resolved and checked).
  - `scripts/lib/setup.py` — the fd-based `--setup` writer now heals `.meta-config` to
    `0700` as well (`_harden_meta_config_siblings` calls `ensure_private_dir`), matching
    the path-based branch; documented in `docs/guides/setup/config-layout.md`.

### Added
- **Claude hook mechanics: PreCompact, ConfigChange, exec-form args and the
  write-outside-dir permission (#1533, split from #1419 audit finding 12).**
  Four new opt-in `config/provider-capabilities.yaml` flags, each explicit
  `false` on every provider so the default output stays byte-identical:
  `hook-pre-compact` registers the new `pre-compact-checkpoint.sh`
  (`PreCompact`; writes `.meta-viz/checkpoints/pre-compact/<session>.json`
  with session identity, the provider pending-tasks file and the progress file
  before compaction, and blocks with exit 2 only when the checkpoint cannot be
  written AND `AM_PRECOMPACT_BLOCK_ON_FAILURE=1`), `hook-config-change`
  registers the new `config-change-guard.sh` (`ConfigChange`, matcher
  `project_settings`; exit 2 blocks the settings reload when a project
  settings edit removes every managed guard registration while
  `.agent-meta-managed` still lists repo-containment/orchestrator-guard; every
  unknown shape fails open), `hook-exec-args-form` emits handlers as
  `command` + `args` (exec form: `env
  AM_PROJECT_DIR=${CLAUDE_PROJECT_DIR} bash
  ${CLAUDE_PROJECT_DIR}/.claude/hooks/<file>.sh`) so a path placeholder needs
  no quoting, and
  `permissions-block-writes-outside-working-directories` additively merges
  `permissions.blockWritesOutsideWorkingDirectories: true` into the provider
  settings (Claude Code v2.1.314+; Write/Edit/NotebookEdit only, a second
  layer beside repo-containment, no shell limit; an existing user value is
  never overwritten). `parse_hook_handler` recognises both handler forms
  (managed-entry identity, no duplicates on re-sync). Docs:
  https://code.claude.com/docs/en/hooks and
  https://code.claude.com/docs/en/permissions (retrieved 2026-11-30).
- **Subagent lifecycle hooks behind provider capability flags (#1530, split from
  #1419 audit finding 12).** New hook `subagent-lifecycle.sh` (v1.0.0) serves
  three events, each opt-in per provider capability in
  `config/provider-capabilities.yaml` (all default `false`):
  `hook-session-start` (`SessionStart` injects the provider's pending-tasks file
  as `additionalContext`, only with open `- [ ]` items, capped),
  `hook-subagent-start` (`SubagentStart` injects the role extension
  `<extension_dir>/<agent_type>-ext.md` or the unique
  `<prefix>-<agent_type>-ext.md`; creation cannot be blocked, context only) and
  `hook-subagent-stop` (`SubagentStop` emits `decision: "block"` + `reason`
  when the hand-back report has no `STATUS:` line, so the subagent keeps
  running; `stop_hook_active` blocks at most once, and explicit
  failed/blocked/escalate always hand back). Hook metadata gains
  `# event_capability:` to gate the BASE event behind a flag (the other two
  use the existing `# extra_events:`), and hook scripts can now render
  `{{PENDING_TASKS_FILE}}` / `{{EXTENSION_DIR}}` from `ai-providers.yaml`.
  Defensive payload parsing: missing fields, unknown events, unsafe or
  ambiguous `agent_type` values allow (exit 0). An un-opted provider keeps the
  pre-#1530 registration byte-identical; `tests/test_subagent_lifecycle_hooks.py`
  covers data invariant, gating, registration and payload behaviour.
- **Opt-in hook events behind provider capability flags (#1529, split from #1419
  audit finding 12).** Hook metadata gains `# extra_events: Event=capability[:matcher], ...`:
  a hook opts into further event registrations only when the provider capability
  (`hook-post-tool-use-failure`, `hook-file-changed`; both default `false` in
  `config/provider-capabilities.yaml`) is enabled, with the matcher applied per
  event. `sync-on-config-change.sh` (v1.6.0) opts into `PostToolUseFailure` on
  `Write|Edit` and `FileChanged` on `project.yaml|project.yaml.local`: the failure
  gate reads the documented `error`/`is_interrupt` fields (the dead
  `tool_result.exit_code` gate stays as the documented legacy branch), and a
  `FileChanged` payload (`file_path`, `event` change|add|unlink, no decision
  control) syncs on change|add of the watched config paths, so editor and foreign
  writes are caught too. The hook-target consistency check derives its canonical
  event set from `# extra_events:` as well, and an un-opted provider keeps the
  pre-#1529 registration byte-identical. Scenario `40-hooks-opt-in-toggle` and
  `tests/test_hook_event_capabilities.py` cover parser, gating and registration.
- **Path-scoped rules via `paths:` frontmatter (#1532).** New opt-in provider
  capability `rule-paths-frontmatter` (`config/provider-capabilities.yaml`,
  default `false`): when enabled, a rule with a declared glob list is written
  with block-style `paths:` frontmatter, so Claude Code loads it only after a
  matching file is read/written/edited instead of at launch
  (https://code.claude.com/docs/en/memory, retrieved 2026-11-30). Glob lists are
  data in the new top-level `rule-paths:` section of
  `config/rules-presets.yaml`, overridable per project via
  `rules: {<stem>: {paths: [...]}}`; a rule without a list stays always-loaded,
  a source-declared `paths:` is never duplicated, and `channel: skill` rules are
  untouched. `sync.py --validate` reports malformed declarations as
  `rule-paths.invalid`. Default output stays byte-identical (`--check` = 0
  actions); covered by `tests/test_rule_paths_frontmatter.py`.
- **Project-owned rules as managed artifacts (#1349).** `project.yaml: rules:`
  accepts project-rule declarations (`text:` inline or `source:`/`path:` from a file,
  plus `description`/`channel`/`embed`/`alwaysApply`) next to the existing options
  overrides. Declarations are validated (name, collision, path escape, symlink,
  32 KiB size limit) and materialized under `.claude/3-project/rules/` with a managed
  index and SHA-256 consistency check, then distributed into every provider channel
  (managed block, native rules dir, skill channel). The directory is kept in
  `gitignore.keep` in-memory while a rule is declared, and a foreign target file in a
  provider rules dir is never overwritten (ERROR + skip for that provider, exit 1 at
  the end). Schema, docs section and scenario 113 cover the feature.
  Version `2.0.0-beta.16`.
- **Provider-portable ask-user contract (#1113).** New capability `ask_user_tool` per
  provider (`config/provider-capabilities.yaml`) with a native tool mapping in
  `config/provider-tools.yaml` (`name`, `max_options`, `multi_select`, `free_text`) and a
  fail-safe resolver `has_ask_user_tool`. The orchestrator template declares the frontmatter
  token `AskUserQuestion` and gains two independently gated guide paragraphs after §11: a
  native step (`ASK_USER_TOOL_ENABLED`, `ASK_USER_TOOL_NAME`, `ASK_USER_MAX_OPTIONS`) and a
  relay/prose guide (`ASK_USER_RELAY_ENABLED`, always on in provider renders, off in
  standalone). A silent, mode-independent capability strip removes the token for `false`
  providers in every tools mode; Opencode maps `AskUserQuestion` to the `question`
  permission and Gemini CLI resolves it to `ask_user` via the tool-name map. Initial matrix:
  `true` only for Claude, Opencode and Gemini (each with documented degradation), `false`
  for all others; KimiCode stays `false` despite its catalog entry. New stdlib-only module
  `scripts/lib/ask_user.py` (normalize, validate, relay/prose render and parse,
  native-result classification). The policy `orchestrator.unknown-fallback.ask-user` is
  unchanged and independent of the capability (`docs/guides/project.yaml.example`,
  `docs/providers/multi-provider.md`). Scenario `112-ask-user-tool`; the standalone render
  stays byte-identical. Version `2.0.0-beta.15`.
- **Orchestrator model routing (OMR).** The orchestrator can now route its own
  model at runtime: new `orchestrator.*` keys (`model`, `model-routing:
  orchestrator-decides`, `ignore-tiers`, `ignore-free`, `ignore-preferred`,
  `allow-free-for-security`) plus the per-provider `provider-overrides.<P>`
  collectors `free-models`, `preferred-models` and `model-literal-overrides`.
  The `free`/`preferred` source tokens resolve to those collectors (a documented
  behaviour change: an unknown token used to be emitted verbatim), the pool is
  rendered into the orchestrator prompt with the existing compact/full budgets,
  and every unset key keeps today's output byte-identical. Consistency warnings
  (one per cause, never duplicated), A2A `payload.model_override` (pool-bound,
  audited) and the matching Admin-UI fields are included; provider differences
  are capability keys only. Example block in
  `templates/configs/agent-meta.config.example.yaml`, spec in
  `docs/specs/2026-12-07-orchestrator-model-routing-spec.md`. Version
  `2.0.0-beta.14`.
- **OIDC bearer-JWT authentication for the fleet server (#1518).** New
  `scripts/lib/fleet_auth.py` (stdlib-only RS256 verification via `pow`, no
  third-party crypto/JWT library) validates Zitadel JWTs for the `/api/*`
  surface: only RS256 (`alg` none/HS* rejected before key lookup), mandatory
  `exp`/`iat`/`iss`/`aud` with leeway, exactly one JWKS refresh per verify for an
  unknown `kid` (rate-limited by a monotonic cooldown so a kid flood cannot force
  one fetch per token), and stable error codes (`invalid_token`, `jwt_expired`,
  `jwt_issuer_mismatch`, `jwt_audience_mismatch`, `insufficient_role`). The
  viewer < operator < admin ladder maps Zitadel's role-keyed project-roles claim
  through an allowlist `role_map`; attempts are audited as `auth_oidc` without
  token or claims dump. `serve --config` reads the new `auth` block
  (`auth.oidc.*`, `auth.break_glass_token`; schema in
  `config/project-config.schema.json`), OIDC stays disabled by default and the
  static admin token keeps working (break-glass). Issuer and JWKS URI must be
  `https://`; TLS verification is never disabled (private CA via
  `SSL_CERT_FILE`). `sync.py --validate` warns when OIDC is enabled without
  issuer/audience. Documented in `docs/howto/fleet-server.md` §12 and
  `docs/api/cli-reference.md`.
- **Gemini CLI hook target (PR C) (#1430).** Under the surface profile `gemini-cli` the
  sync now deploys hook scripts to `.gemini/hooks/` and registers them in the
  event-keyed `hooks` block of `.gemini/settings.json`
  (`hook_protocol: gemini-cli-settings-json`) instead of inheriting the Antigravity
  `.agents/hooks.json` artifact; the profile stays opt-in via `provider-options`. Changed
  contracts: a read-modify-write merge that preserves `mcpServers`, `context`, user hooks
  and an empty `hooks: {}`; the profile event map `PreToolUse→BeforeTool`,
  `PostToolUse→AfterTool`, `Stop→AfterAgent` (the CLI has no `Stop` event); the
  `gemini-cli-json-adapter.sh` that normalizes the native tool/event vocabulary to the
  Claude contract; a `${GEMINI_PROJECT_DIR}` command anchor (the CLI working directory,
  not a detected repo root); and predecessor cleanup on surface switches (only
  index-listed stems, foreign registrations stay). The `antigravity` profile and the
  default without a profile selection keep their `.agents/hooks.json` registration. No
  live CLI probe: #860 stays blocked, trust-prompt behavior remains a documented
  limitation. Spec: `SPEC-gemini-cli-hook-target-impl-2026-12-08`
  (`docs/specs/2026-12-08-gemini-cli-hook-target-implementation-spec.md`); evidence pins:
  `docs/analysis/evidence/2026-12-08-gemini-cli-hook-source-pin.md`,
  `docs/analysis/evidence/2026-12-10-gemini-cli-hook-u3-payload-exit.md`.
- **Progress reporting for tasks and plan execution (#1357).** New `--progress-report [PLAN]`
  (read-only) and `--progress-update` modes render a plan's task progress (checkbox
  projection merged with explicit events) as a Markdown table, an opt-in bar or text lines.
  The metadata-only snapshot store lives in `<progress.dir>/runs/<scope>.json` with one
  writer per scope file under an `O_EXCL` lock, and display is configured via the new
  `progress.display` block (`enabled`, `style`, `show-percent`, `update-interval-seconds`,
  `table.columns`). Scope is mandatory (`--session-id` or `--plan`/`--plan-id`, no default
  bucket), and the store is display/projection, not a recovery source (`CheckpointStore`
  stays the recovery path). Documented in the lazy `plan-ledger` rule and
  `docs/api/cli-reference.md`.
- **Checkpoint read side for progress reporting (#1279).** `--progress-report`
  additionally renders the `CheckpointStore` session state read-only
  (`scripts/lib/progress_view.py`: one row per session, newest `updated_at`
  first, completed/total per task identity, newest task with next step) and
  falls back to the human-readable `<progress.dir>/current.md` (bounded,
  verbatim, never parsed) when no session yields a checkpoint; an explicit
  `--session-id` scopes the view and never falls back. Nothing is written,
  resumed or dispatched. The `plan-ledger` rule, the CLI reference and the
  progress-ledger design doc document the second read side. The orchestrator
  `checkpointing` snippet now names the BARRIER trigger and the two writers
  (`execute_plan(...)` in the harness vs. the standing `sync.py --checkpoint`
  CLI) instead of implying the prompt writes the checkpoint itself.
- **Approval delegation for spec/plan status (#1337).** New
  `spec-plan-workflow.approval.mode` config (`user-only` default, `delegated`
  opt-in, fail-closed on anything else). In `delegated` mode an agent may set
  `Status: APPROVED` only on an explicit user instruction and must write exactly
  one `> approved-by: user-instruction <YYYY-MM-DD>` line directly below the
  status; the ledger writer
  (`sync.py --update-plan-ledger --status ... --approved-by user-instruction`)
  enforces the same rule and keeps the provenance line in sync, and the
  spec/plan consistency check audits it (WARNING only). `APPROVED` recognition
  is one shared predicate (`scripts/lib/approval.py`) for writer and validator,
  so a bold `**APPROVED**` or a smuggled second status line can no longer create
  a marker the guard does not see. Default render is byte-identical
  (`SPEC_PLAN_APPROVAL_DELEGATED` is stripped when not delegated).
- **Worker-liveness guidance for long-running dispatches (#681).** New lazy rule
  `rules/1-generic/worker-liveness.md`: trigger (`status: running` >= 90 min and no
  report/tool-round notification >= 60 min), three read-only probes (commit/file activity,
  expected long-running processes, one `SendMessage` check-in with 60 s timeout and one
  retry), the keep-waiting branch, and recovery (`TaskStop`, fresh dispatch, unverified
  prior work, plan-state note). Waiting/hand-back stays with the orchestrator's #1176
  guidance; the rule only adds detection and recovery. Registered in the `lazy` preset
  (`channel: skill`) and gated on `spec-plan-workflow.enabled` like `plan-ledger`, so the
  default render stays unchanged. The external `subagent-driven-development` skill is not
  part of this repo: updating it remains follow-up work.
- **Doc-index freshness as a framework convention + reusable guard (#1314).** New lazy rule
  `rules/1-generic/doc-index-freshness.md` with the per-directory policy
  (`indexed` / `aggregate:<reason>` / `exempt:<reason>`), and
  `scripts/lib/consistency/doc_index.py` implementing it: top-level `docs/<dir>` policy, root
  pages `docs/*.md`, Markdown-link normalisation (no substring match), per-directory
  `index.md` winning locally, aggregate heading/table forms, and `legacy[]`/`unmanaged[]`
  skips through the existing artifact-locations matcher. New consumer CLI
  `scripts/doc-index-check.py [--root PATH] [--index PATH] [--json]` (exit 0 no errors,
  1 error, 2 CLI error) reuses the existing `spec-plan-workflow.index` /
  `knowledge-engine.okf.auto-index` surface for its self-skip; `--index` always wins.
  `scripts/consistency-check.py` wires it in report-only (ERRORs printed as WARNINGs marked
  `[report-only]`) until the dogfood backfill slice flips it to ERROR. The rule is gated on
  `spec-plan-workflow.enabled` (the workflow that owns `index.mode`/`fallback-index`), so
  projects without that workflow are unchanged.
- **Orchestrator waiting-handback contract (#1176).** A subagent report is now classified
  instead of blindly counted as completion: with `subagent-background: always` (Opencode
  today) every orchestrator report starts with exactly one state line
  `HANDOFF_STATE: waiting | final`, a waiting report names `PENDING_REPORTS: <n>` (n >= 1)
  plus a status table and is the regular turn end, and only a final report carries
  `PLAN_STATUS` and the direct-answer contract. New pure helpers `parse_handback_state` /
  `classify_handback` (`scripts/lib/handback.py`, re-exported from
  `scripts.lib.orchestration`) return a `HandbackVerdict` and flag `final-with-pending`,
  `final-with-open-ledger`, `orphan-pending` and `ambiguous-state`; `PLAN_STATUS: blocked`
  stays a terminal escalation, not a violation. BARRIER step 3 counts only terminal
  reports (a waiting report sets that worker's row to `in_progress`, keeps the completed
  counter and creates no barrier entry) and step 4 escalates a final report with a
  violation to `main_chat` instead of merging it into a success narrative. Reports without
  the marker stay `legacy` (= final), so every non-orchestrator worker keeps its semantics
  and the foreground `#506` sync-call contract is unchanged (IC-6). The contract is
  capability-gated: only the background-provider render carries it (Opencode-only scope
  today). Orchestrator `8.12.8` -> `8.13.0`; `tests/test_orchestrator_handback_contract.py`
  pins both renders and the IC-2 truth table. Rebaseline: the version pin moves every
  rendered orchestrator artifact, and the Opencode render changes substantively, so the
  AC-01 manifest, the topology/compact/slimming goldens, the frontmatter SHA and the ac01
  fixture-tree digest are re-pinned; the context budgets were re-measured and no entry
  exceeds its tolerance (the version string keeps its length).
- **`/handoff` — serialize the working state into one resumable prompt (#1405).** A new
  prompt-only generic command (`commands/1-generic/handoff.md`) reads the real state with
  `git` and `gh` and emits one copy-pasteable Markdown block with six fixed sections
  (`## Repo state`, `## Work state`, `## Plan state`, `## Framework obligations`,
  `## Next steps`, `## Gaps`). It references `AGENTS.md`, `rules/` and the skills instead
  of restating them, names `commit.trailers` verbatim, and takes plan/spec/scratch paths
  from the `{{ARTIFACT_*}}` variables — no path literals. Its only write effect is
  `{{ARTIFACT_SCRATCH_DIR}}/handoff-<YYYY-MM-DD>.md`; `git commit`, `git push`,
  `git branch` and writes to `.meta-viz/` are forbidden, and it dispatches no agent
  (`allowed-tools` without `Agent`, no `requires_roles`). Missing data is listed under
  `## Gaps` instead of being estimated. New `tests/test_handoff_command.py` pins the
  contract; guide, slash-command reference, README count and `docs/howto/handoff.md` are
  updated. Rebaseline: one command renders into 7 providers (Codex and KimiCode declare
  `has_commands: false`) — 7 new renders, 7 managed-index keys in three name shapes and
  7 `generated-file-hashes.json` keys move, so `tests/fixtures/ac01-baseline/hashes.json`
  and the AC-T4 digest are re-pinned.
- **Optional `cwd` for stdio MCP servers (#814).** A catalog `connection.cwd` is now emitted for the formats whose stdio schema carries the new `cwd-capable` trait (`opencode-json`/`-v2`, `claude-settings`, `kimi-json`, `zcode-json`); every other format drops the key instead of risking a strict-schema rejection of the whole server entry. `--validate` gains three WARNINGs that make the silent-drop holes visible: a dropped `connection.cwd` naming server and format(s), an unsupported `connection` key, and an entry whose host config is written by an external tool (`config-generated-by`, e.g. `projectatlas init`).

### Fixed
- **Provider names in deactivate/activate requests are validated strictly (audit finding
  S27).** `scripts/lib/providers.py` gains `UnknownProviderName` and
  `validate_provider_names` (re-exported by `lib.deactivation`): every requested name must
  be an exact, case-sensitive key of the registry the caller supplies — the deactivate and
  activate paths pass `load_providers_config`, i.e. the `providers` section of
  `config/ai-providers.yaml`, whose key set `tests/test_provider_three_file_invariant.py`
  keeps equal to `config/provider-capabilities.yaml`. `all` (any case) or an empty list
  selects every registered provider, and non-strings, empty names, surrounding whitespace
  and anything containing `/`, `\` or `..` are rejected lexically; a bare string instead of
  a list raises `TypeError` rather than being walked character by character. Validation runs
  before the first backup, removal, restore or `project.yaml` write. Previously
  `deactivate_providers(["Gemini", "nope"])` removed Gemini and dropped `nope` (partial
  run), a request with only unknown names rewrote `provider-deactivation` to
  `enabled: false`, and `activate_providers` filtered unknown names out silently.
  The admin routes (`POST /api/provider-deactivation/{deactivate,activate}`) now answer
  HTTP 400 with the registered-provider list instead of a 200 with an empty result, and a
  `providers` field that is not a JSON array (`{"providers": "Claude"}`, `{"providers": 5}`)
  is rejected the same way — it used to be coerced to `[]`, which means "all providers", so
  a malformed body deactivated every provider with HTTP 200. An absent field or `[]` keeps
  that documented "all" contract. The CLI exits 2 with a one-line message
  (`docs/api/cli-reference.md` updated).
  `_NullDeactivationLog` also implements `note`, without which both admin routes raised
  `AttributeError` (HTTP 500) on every request that reached the backup/restore path.
  Tests: `tests/test_provider_name_validation_s27.py`.
- **OpenCode v2 runtime gate defaults unclassified actions to allow.** `classify()` in
  `templates/plugins/runtime-gate.opencode-v2-plugin.js.tmpl` now returns `allow` for any
  well-formed event not classified as `edit`/`shell` (deny) or `subagent` (allow); the
  former `ask` fallback is removed and the gate default never emits `ask` (injected
  deciders may still). Read-only actions (`read`, `glob`, `grep`, `list`, `webfetch`,
  `websearch`, `question`, `todowrite`, `todoread`, `skill`, `lsp`) are explicitly listed
  and allowed. Tool-only events normalize case-insensitively: write/shell aliases
  (incl. `apply_patch` → `edit`) still deny, read-only and unknown tools fall back to
  their lowercased tool name and allow; explicit actions canonicalize case-insensitively
  through the same alias table (unknown actions stay lowercased and allow), with an
  own-property lookup so prototype keys (`constructor`, `__proto__`) resolve to themselves.
  `MODE=enforce` and `STRICT=true` stay baked because `edit`/`shell` deny, malformed
  fail-closed (missing `agent` or missing `action` without `tool`), static-deny abstain
  and allowlist provenance remain CRITICAL-GATE protections. Docs
  (`docs/providers/opencode.md`), plugin artifact/hash baseline and tests follow.
- **Antigravity MCP entry contract now matches the agy 1.5.30 documentation
  (#1578).** Generated `.agents/mcp_config.json` remote entries emit the
  documented `url` key without a `type` field; the undocumented
  `type: sse` + legacy `serverUrl` spelling is gone. The shape is data-driven
  via `discovery.mcp-config.mcp-entry` in `config/ai-providers.yaml`
  (`remote-url-key: url`, `omit-remote-type: true`, `omit-type: false`),
  modelled in `schemas/provider-entry.schema.json` and read by
  `mcp_provider_config._build_connection_entry` with no provider-name branch;
  all other formats keep their historic shape. Stdio entries are unchanged.
  Whether agy actually loads a workspace `.agents/mcp_config.json` remains
  unobserved/unverified (G-7, #860).
- **Security hardening cluster (#1592).** Write/delete sinks in
  `scripts/lib/context.py`, `deactivation.py` and `sync_pipeline.py` stay inside the
  project root and fail closed on absolute paths, `..` components and symlink
  escapes; generated `env.sh`/`env.ps1` quote values, descriptions and variable names
  against shell/PowerShell injection; the admin server bounds POST/PUT request bodies
  (413/400) and preserves fail-closed token handling; `viz-report.py` static asset
  resolution and the admin-UI markdown renderer reject traversal and escape
  event-derived HTML; the repo-containment shell detector, kernel `git_gate`,
  secret-scan pre-commit hook and `consistency-check --changed` fail closed on
  unresolved/chained commands or git errors. Rebaseline: 4 hook renders (Claude +
  Gemini) and the AC-T4 `ac01-baseline` fixture digest.
- **Minimal config no longer ships unresolved metadata placeholders (#1517).** A minimal
  hand-written `project.yaml` (one provider, two roles, no optional variables) rendered
  `{{PLATFORM}}`, `{{BUILD_COMMAND}}`, `{{DEV_STACK_RELOAD}}`, `{{ENTRY_POINT_PATTERN}}` and
  `{{KEY_PATTERNS}}` literally into the always-generated root context file (`AGENTS.md`/
  `CLAUDE.md` via `templates/context/partials/project-metadata.md`) and the Continue/Copilot
  project-context files; the existing `active-set.unresolved-placeholder` warning missed
  three of the five because they sit inside code fences/spans. The five now resolve to
  neutral empty-string fallbacks in `_VARIABLE_FALLBACKS` (same policy as #733). An explicit
  `variables:` entry still wins, and the platform cascade still overrides
  `PLATFORM`/`BUILD_COMMAND`/`ENTRY_POINT_PATTERN` for hacs/homeassistant/sharkord.
  Rebaseline: 17 AC-01 hashes (7 entry files, Continue/Copilot context, 8
  `context-hashes.json`) and the AC-T4 `ac01-baseline` fixture digest.
- **`secret_scan` was a declared-but-unwired gate — now three explicit modes (#1482).**
  `auto_commit.secret_scan` rendered "a finding blocks the commit" into ~40 generated
  agent files while nothing ever invoked the scanner (no pre-commit hook, no CI step,
  `custom_script` unset): a false-green. New key `auto_commit.secret_scan_mode`
  (`commit` | `manual` | `off`, default `manual`). `commit` makes a sync install a
  managed Git `pre-commit` hook (`<git-path hooks>/pre-commit`, marker
  `# agent-meta:secret-scan`) that runs `python3 scripts/sync.py --scan-staged` and
  aborts the commit on a finding; a foreign hook is never overwritten. `manual` runs
  nothing automatically and names the command in the rendered prose; `off` renders an
  explicit "no scan runs". The legacy boolean is kept as an alias (`true` → `commit`,
  `false` → `off`; an explicit `secret_scan_mode` wins and `--validate` warns about the
  legacy key). `--validate` now errors on an invalid mode or an unreachable scanner and
  warns when `commit` is configured but no managed hook is installed. Rebaseline: the
  changed prose moves the `generated-file-hashes.json` keys of the rendered agent files.
- **Continue command renders are no longer blind to `generated-file-hashes.json` (#1486).**
  A fresh Continue project recorded 97 baseline keys, none under `.continue/prompts`, although
  25 command renders (and their `.agent-meta-commands-managed` index) were on disk — a hand edit of
  a render produced no drift warning and no `.sync-backup-*`, and rebaseline/dedup tooling never saw
  them. The blind writer was the command writer, not the role-prompt renderer: role prompts in the
  same directory are tracked via `.agent-meta-managed` (72 keys with `generate-prompts: true`) and
  stayed green. `measure_coverage.managed_dir_specs()` now returns the index filename the surface's
  writer declares, and `generated_file_drift` unions it with the base `.agent-meta-managed` (so a
  shared directory keeps both writers' entries; the declared index alone would have dropped the 72
  role-prompt keys). Continue now records 122 keys (+25, Copilot parity: 122/25). No other provider
  moved: Claude 158, Gemini 138, Opencode 103, Copilot 122, Mammouth 103 — identical key sets and
  identical digests before/after. `measure_coverage.is_bookkeeping()` recognises any
  `.agent-meta-*-managed` index, so the declared index itself never enters the measured population.
  Regression tests: `tests/test_continue_command_hash_registration.py` (a new render gains a key, a
  hand edit yields finding + backup, every non-declaring provider keeps its base-index-only
  enumeration). Rebaseline: only the Continue `generated-file-hashes.json` key-name list moved, so
  `tests/fixtures/ac01-baseline/hashes.json` and its AC-T4 digest are re-pinned (one manifest line).
- **Config optimizer proposals are appliable again on a pinned (older) project (#1390 follow-up).**
  `--optimize-config` stamped `proposal.json.agent_meta_version` from the project's
  `agent-meta-version` pin while `--apply-config-patch` compares it against
  `read_version(agent_meta_root)`. Since #1390 the sync no longer rewrites the pin (it only warns on
  divergence), so the documented "deliberately pinned, older version" state produced proposals that
  could never be applied — every `--apply-config-patch` run exited 1 with
  `meta-optimizer.version-mismatch`. The proposal now carries the **running** framework version, which
  is the value the applier checks; the `agent-meta-version` divergence warning from the sync itself is
  unchanged.
  `tests/test_meta_optimizer_runner.py` now asserts that binding instead of mere non-emptiness, closing
  the coverage hole that let the runner and applier disagree undetected.
- **`test_ac1464_6_v1_render_is_byte_frozen` no longer reports a template edit as a map leak.**
  The frozen digest is a *template-state* pin, so any legitimate `orchestrator.md` body edit moves it
  (the 8.12.8 §7 capability gating did). The failure message claimed "the #1464 map leaked into v1" for
  that case, which is wrong and sends the next reader down the wrong path. AC-6 is now guarded twice:
  the digest (re-measured to 8.12.8, with the reason recorded inline) plus the new
  `test_ac1464_6_v1_render_is_independent_of_the_v2_strip_map`, which computes the v1
  `frontmatter_strip_fields` with and without `surface-provenance-strip-fields` and is the actual leak
  guard. A red digest reports which of the two causes applies.
- **OpenCode's `fanout_mechanism`/`barrier_collect` no longer contradict `subagent-background: always` (#1426).**
  The spike (OpenCode v2.4.2, S-O2) showed that every `subagent()` call is dispatched in the
  background: the call returns a sessionID immediately and each report arrives later as its own
  `<background-result kind="subagent">` message. Parallel dispatch, but **no synchronous barrier** —
  the previous `native-batch` / `barrier_collect: true` modelled a blocking turn and contradicted
  the `subagent-background: always` capability ten lines above it.
  New mechanism key `background-report` (`FANOUT_MECHANISMS`) plus `_BARRIER_EXPECTATION`, an
  exhaustive mapping over every `FANOUT_MECHANISMS` key, and an import-time invariant that fails
  loud (`RuntimeError`) on an unmapped or stale mechanism; `expects_barrier_collect()` reads that
  mapping as the single source of truth in
  `scripts/lib/delegation_syntax.py`; the post-sync drift check
  (`consistency/fanout_contracts.py`) and the tests consume that helper instead of a hardcoded
  async-mechanism tuple. OpenCode now declares `fanout_mechanism: background-report` /
  `barrier_collect: false`, and `orchestrator.md` §7 renders a capability-conditional (not
  provider-name) barrier sentence via the existing `SUBAGENT_BACKGROUND_ALWAYS` flag; the
  `{{else}}` branch reproduces the previous sentence byte-for-byte, so the standalone render is
  unchanged.
- **`agent-meta-manager` 2.0.2: docs no longer claim a silent `agent-meta-version` write-back (#1390).**
  After #1390 the verify-only bookkeeping in `scripts/lib/sync_pipeline.py` warns on a pin/`VERSION`
  divergence instead of rewriting `project.yaml`, but `agents/1-generic/agent-meta-manager.md` still
  described the old write-back in its status/upgrade steps. The template now states the checkout
  `VERSION` is authoritative, `agent-meta-version` is an optional pin, and a divergence yields a
  `[WARN]` with both values that is never auto-corrected. The same dead reference is removed from the
  `scripts/lib/permissions.py` module docstring (the module only hardens admin/config file modes).
  Standalone `standalone/agents/agent-meta-manager.md` follows in the Wave-3 rebaseline.

### Changed
- **`--fail-on-p0` is documented as a writing sync (#1474).** The flag is a modifier on a
  plain sync: it only decides the exit code, and the run rewrites the provider outputs, the
  `.meta-config` sidecars, the artifact-scaffold `.gitkeep` markers and `sync.log` exactly
  like a plain sync. `--help` and `docs/api/cli-reference.md` now name that write set
  instead of framing the flag as a measuring pre-step, and `cli-reference.md` states the
  `--validate` consequence: `artifact-locations.legacy-write` reads its inventory from the
  gitignored `.meta-config/artifact-locations.resolved.json`, so running `--fail-on-p0`
  first changes that check's assertion outcome on identical repo content. The write set is
  pinned by `tests/test_sync_write_set.py` (exhaustive literal allowlist + provider roots;
  a new writer fails the test), the wording by `tests/test_cli_docs_writing_flags.py`.
  No behaviour change.
- **`rebaseline.py --check-only` measures both hash sinks (#1475).** The check-only sync
  step runs `sync.py --dry-run --hash-report <tmp-sink file>`; the flag (which implies
  `--dry-run` and writes only inside the tmp sink, same containment rule as `--doctor
  --out`) reports the payload the two hash sidecars *would* have contained. For the
  measured cases below, check-only therefore reports the same `changed_keys` a write run
  reports for the same edit (previously `changed_keys: []` next to three keys). Each case
  is pinned by a real-subprocess test in `tests/test_rebaseline_measure_overlay.py`:

  - **every context file, not only the last** — the sidecar hash store is a
    read-modify-write loop per provider, and the dry-run overlay now carries the *would-be
    file state* (writes **and** removals), so a second provider's `_record_static_hash`
    sees the first provider's pending entry. A two-provider project (`CLAUDE.md` +
    `AGENTS.md`) reports both keys (B1).
  - **files the run would create** — `write_managed_index` records its would-be content
    under `dry_run`, and the drift baseline unions those pending writes with the on-disk
    managed index, so a newly added `rules/*/zz-new.md` reaches the would-be baseline
    (B2). That record also happens when the managed directory does not exist yet
    (fresh `git archive`/CI checkout), so a tree-less run still names the agent
    files it would create (B2/B3).
  - **files the run would delete** — `cleanup_stale_managed_files` and the speech-mode
    remover record a pending removal, so a deleted rule source leaves the would-be
    baseline and the removed key is reported (B4).
  - **a checkout without the gitignored generated trees is not a deletion** — a stored
    key whose target is absent *and* gitignored counts as UNKNOWN (the #752 situation:
    fresh `git archive` clone, CI runner, submodule checkout), so such a checkout reports
    zero changed keys (B3). Two cases stay CHANGED because the measurement does know:
    a key the run recorded a removal for (B4), and a key that vanished from the payload
    while its provider is no longer active (C7 — a tree-less checkout used to swallow
    exactly those keys).
  - **a leftover report file is never read as this run's result** — the report path is
    unlinked before the run, a report still missing afterwards is `gate="failed"` (B6).
  - **the report path stays in the tmp sink even when the project tree is incomplete** —
    `agent_sync._cleanup_stale_agents` records the managed agent index in `dry_run` even
    when the provider's agent directory is absent, so a fresh `git archive`/CI/submodule
    checkout reports zero changed keys instead of `cannot measure` (exit 4) (B2/B3).

  `capture_generated_file_hashes` returns the computed mapping. **Residual limitation:**
  the overlay models what the *sync pipeline's* writers would write and remove; a
  generated path produced by a writer that bypasses both `write_checked` and
  `record_pending*` **and** logs no `WRITE`/`COPY`/`CREATE`/`UPDATE`/`INIT`/`GENERATE`/
  `CLEANUP`/`DELETE` action would still be invisible. Every writer that logs an action is
  covered even when it bypasses `write_checked`.
  `--check-only` keeps writing nothing into the project outside the tmp sink.

- **The check-only measurement is now complete-or-loud (#1475).** Per-writer recording has
  a structural dead end: every dry-run branch returns before a write funnel, so each new
  writer had to remember to record — an unbounded tail. The `--hash-report` side channel
  therefore also carries *coverage facts* of the measuring run: the managed output trees
  and registered single files the baseline hashes, every would-write/would-remove log line
  inside that population, and the overlay's captured paths. The sync step compares them
  and fails loudly — `StepResult(..., "cannot measure: <paths>", "failed")`, exit 4 —
  instead of reporting a short delta:

  - a logged would-write/would-remove path the overlay did not capture;
  - a captured write the would-be baseline did not store;
  - a report whose coverage facts are missing or unresolvable (no completeness claim).

  **What the invariant covers:** both directions, per measured path, including writers
  that log an action but write outside `write_checked` — which is exactly the class
  (`hooks/lib/*`, `docs/issue-labels.md`, issue templates, `rules/speech-mode.md`) that
  used to slip through. **What it cannot cover:** a writer that writes a generated file
  *without* logging a write/remove action *and* bypasses the overlay; such a write leaves
  no trace on either side. `context-hashes.json` is derived from content the context
  writer computes, not from the files it writes, so its chokepoint is pinned by the `B1`
  tests rather than by this comparison. Code: `scripts/lib/measure_coverage.py`
  (producer facts) and `rebaseline_sync_measure._coverage_gaps` (verdict).

  The population is *complete by construction*: `registered_single_files` now registers
  each active provider's `routing-details.md` **and** its context adapter (in
  `per-provider` topology) — `resolve_routing_detail_path` returns a string, so the
  previous `.as_posix()` raised `AttributeError` on every provider of every run, the
  handler swallowed it and its `continue` also skipped the adapter. Both files were
  therefore outside the population, a logged `WRITE` for them was dropped, and a sabotage
  that removed only the `record_pending` of the routing detail file still reported
  `gate=ok`. Two tests pin the property structurally instead of enumerating literals:
  every active provider's detail file/adapter is a registered single, and every key
  `capture_generated_file_hashes` stores is inside the population. Related contract
  fixes: `coverage: {}` and an empty-but-`complete` population are `<coverage facts
  unavailable>` (a negative `complete is False` check had let `build_report`'s
  `setdefault` approve an empty population), and a would-be-created managed directory
  enumerates only files a pending managed index names — an unindexed sibling such as
  `hooks/lib/mcp-deny.json` is not baseline content and no longer makes a converged
  checkout over-report on its first check-only run.

  Seven measurement gaps the second review named are closed on top of that: the shared skills
  managed index is read overlay-aware (C1), a created skill *directory* unions its pending
  writes into the baseline (C2), `hooks/lib/` records both its index and its stale-file
  unlink (C3), `docs/issue-labels.md` and the tracker templates record their computed
  content (C4), a created `rules/speech-mode.md` enters the would-be index (C5), a skill
  deactivation records a removal per file including `additional_files` (C6), and an
  absent-and-gitignored key of a **deactivated** provider counts as CHANGED, not UNKNOWN
  (C7 — a tree-less checkout used to swallow exactly those keys; the test pins one key, and
  the same rule applies to that provider's whole baseline entry set).

  One alignment is a behaviour change in the *real* path, not only in the measurement:
  `sync_hook_lib` now rewrites the `hooks/lib/.agent-meta-managed` index when it previously
  managed entries but ships none any more (mirroring `sync_hooks()`), instead of leaving a
  stale index listing deleted files. `--check` is unaffected (it compares the same files
  either way); the stale-index leak was pre-existing.

  `--help` and `docs/api/cli-reference.md` document `--hash-report` together with that
  containment rule, and `tests/test_rebaseline_check_only.py`'s `#1475` section drives a
  real sync subprocess side by side (the old test mocked every `StepResult`, which is why
  the bug survived).
- **OpenCode v2: agent-meta bookkeeping keys leave the provider frontmatter (#1464).**
  `version`, `prompt_mode` and `generated-from` are no longer emitted as frontmatter keys on the
  OpenCode v2 surface; their values — plus `hint` and `based-on`, which the v2 builder used to drop
  silently — now live in exactly **one** `<!-- agent-meta-provenance: … -->` comment as the first
  body line. The render carries only documented V2 keys (`name`, `description`, `mode`, `model`,
  `system`, `permissions`, `steps`, `hidden`, `color`, `disabled`, `request`).
  The strip is **surface-scoped**: `Opencode.agent-transform.surface-provenance-strip-fields` maps
  `v2` to the five keys and resolves into `frontmatter_strip_fields` at load time. A project no
  longer needs to declare `provider-options.Opencode.frontmatter-strip-fields` itself.
  A YAML block scalar (`hint: |`) is collapsed onto one comment line, and a body comparison must
  mask the pins inside that comment (they are no longer frontmatter).

  **Migration — who is affected:**
  - **Consumer v1 projects: unaffected.** The v1 surface is byte-frozen as before, *including* its
    pre-existing double provenance comment when a project strips through
    `frontmatter-strip-fields`. That path is deliberately untouched.
  - **Tooling that read `version:` / `generated-from:` from an OpenCode **frontmatter**:** the
    values are still there, but only inside the provenance comment. `agent_sync`'s provenance
    readers and the active-set mention scan already accept the comment form. Parse the comment if
    you need the pinned template version.
  - **Claude is unchanged** (Claude Code ignores unknown fields without error — no defect to fix).
  - **`config/ai-providers.yaml` allowlists are unchanged** (23 `validate-allowed-keys`, 16
    `allowed-fields`); the post-change render is a subset of both, so `--validate` stays at zero
    `foreign-frontmatter-key` findings.
  See `docs/adr/0008-opencode-v2-frontmatter-provenance.md` and
  `docs/specs/2026-12-05-opencode-v2-frontmatter-spec.md`.

### Fixed
- **`{{PENDING_TASKS_FILE}}` is classified consumer-only (#1476).** The variable is
  assigned by three producers but rendered by no template since #1427; it is now listed in
  `scripts/lib/consistency/placeholders.py::_CONSUMER_ONLY_VARS` and `--validate` enforces
  both directions: a template (or rendered provider artifact) that starts consuming it is
  an ERROR — it would re-insert a provider path into a shared artifact — and an entry that
  loses all its producers is an ERROR too. The wiki concept page and the #1427 spec no
  longer claim a template renders it.
- **Dispatch verification and follow-up policy for subagent work (#1549).** The
  `worker-liveness` rule gains three obligations: verify each dispatch right after
  sending it (the child session must really exist and run; a tool-call block emitted
  as plain text is not a dispatch and must be resent as a real tool call), never send
  a follow-up to a completed child (new work always starts a fresh session), and
  bound passive waits with a heartbeat and a timeout. The orchestrator template
  carries the same three rules in one line of its dispatch-mechanics section and
  points at the rule instead of duplicating it (`template-orchestrator` 8.17.0 ->
  8.18.0).

## [2.0.0-beta.10] - 2026-12-03

### Added
- **Admin UI setup mode (REQ-ADM-01..03):** `admin-server.py` starts without `.meta-config/project.yaml` instead of aborting. `GET /api/mode` reports `setup_required: true` in that state and the UI renders only a setup wizard (Identity, Provider, Git, optional DoD preset, Review). New endpoints: `GET /api/setup/options`, `POST /api/setup/config` (create-only, 400 with detail list, 409 `already_configured`, mode 0600) and `POST /api/setup/init-sync` (runs `sync.py --init`, 409 `setup_required` without config). `SyncExecutor` run, dry-run and cleanup-preview return `project.yaml missing` without starting a subprocess. Read-only project sections reject writes with 400 and the UI shows the failed save as an error. Non-loopback binds in setup mode need a token from `--admin-token`, `ADMIN_UI_TOKEN` or `--mode network`.
- **Declarative issue-label taxonomy (`issue-conventions`, #1188):** new optional `project.yaml` section describing three axes (`type`/`area`/`priority`) with values, colours, descriptions, cardinality, label case and per-axis limits, plus a commit-type→issue-type `mapping`. Framework content lives in `config/issue-conventions-presets.yaml` (content presets + per-adapter projection defaults) and is never branched on by name. Default `issue-conventions.enabled: false` rendered byte-identically to the pre-taxonomy output (AC-9); superseded by the #1211 default flip in Unreleased.
- **Seven-level resolver with reported `source` (#1188, `scripts/lib/issue_conventions.py`):** `resolve_issue_conventions()` merges, per dotted key path and strongest first, `platform-overrides.<adapter>` → the project section → an explicit project preset → `platform.<adapter>` (framework) → `presets.<name>` → `adapters.<id>.defaults` → schema default, and records the winning level as `source` for every axis and value; overruled levels are kept for `--explain`. The axis gate drops a disabled axis from values, labels and source entries, and every projected label is validated against `max-length`/`allowed-pattern` before any HTTP call.
- **YAML adapter registry (`config/issue-adapters.yaml`, `scripts/lib/issue_adapters.py`, #1188, IC-3):** the tracker API is data (`kind`, `auth.env`/`auth.header`, `base-url`, `api.{list,create,update,delete}`, `ids`, `pagination`, `defaults`, capability flags, `aliases`), so GitHub, GitLab and Gitea ship as data only — a fourth, synthetic tracker needs no Python change. `git.platform` plus the `aliases` table select the adapter (`adapter: inherit`); a project may override paths, ids, pagination and defaults via `issue-conventions.platform-overrides.<adapter>`, never scheme, host or token source. Repository identity follows `issue-conventions.repository.*` → `git.remote-url` → `GITHUB_REPOSITORY`/`CI_PROJECT_PATH` (D9/K-12), offline and without a shell call.
- **`sync.py --labels [--apply|--check|--explain]` (#1188):** dry-run prints the diff (`create`/`update`/`no-op` plus `info` rows) and exits 0; `--apply` writes the labels, prints the apply table and persists the prune manifest; `--check` is a read-only CI drift gate (exit 1 on actionable drift, never emits `delete`); `--explain` prints `<key> ← <source>` per axis/value without a tracker request. Resolve-phase errors exit 2 before any request; `--apply` and `--check` are mutually exclusive. Neither mode invokes `git` or commits (D13).
- **Generated taxonomy documentation (`docs/issue-labels.md`, #1188):** rendered by every sync from the resolved taxonomy — ownership marker first, one table per axis (inactive axes marked `deaktiviert` rather than dropped), mapping table, application rule, triage labels under "Nicht Teil der Taxonomie", `--explain` sources as a footnote. Registered in the drift baseline `generated-file-hashes.json` (D11); a file without the marker is treated as handwritten and never overwritten unless `force` is set.
- **Persisted prune manifest (`.meta-config/issue-labels-state.json`, #1188, IC-8):** per adapter and repository, the labels whose `create`/`update` succeeded, as `sha256:` digests over `name|color|description`. Schema-free read (a missing file is an empty state), additive merge so a `no-op` label does not vanish, atomic write with sorted keys and one label per line. Prune candidates are `(manifest ∖ desired) ∖ labels(inactive axes)`; without a manifest only `prune-needs-manifest` is reported, and a non-managed label inside our namespace becomes the `prune-candidate-unowned` info — never a delete. Rename suspicion is reported as `rename-candidate <old>`, never as a write (D10).
- **Consistency check `issue-labels.*` (`scripts/lib/consistency/issue_labels.py`, #1188):** six check IDs in two contexts. Offline rules 4–6 (`template-literal`, `role-placeholder-missing`, `cardinality`) run in `--validate` via `scripts/consistency-check.py`; online rules 1–3 (`tracker-missing`, `tracker-unknown`, `tracker-metadata-drift`) only run when `sync.py --labels` passes the already-fetched `list` payload as a duck-typed tracker — no extra request, and the offline path never opens a transport. Fail-soft: a disabled or absent section, an unreadable template or any unexpected error yields no findings.
- **Admin UI: issue-labels pane and read-only framework views (#1188):** `issue-conventions` joins the writable project sections (`PUT /api/config/project/section`); new page `/project/issue-labels` (axis list with `enabled` toggle, value and mapping tables, adapter dropdown, Save, Show diff, `--explain` view with `source`), read-only pages `/config/issue-conventions-presets` and `/config/issue-adapters` (the adapter view masks `auth.header` completely), and `POST /api/labels/preview` (read-only; the `?online=1` branch reuses the same pinned transport and never returns a token).
- **Optional issue templates (`issue-conventions.templates`, #1188, D12):** `mode: off|scaffold|manage` plus `force`. `off` (default) writes nothing; `scaffold` creates missing files only and never touches an existing one; `manage` also updates marker-carrying files, skipping unmarked ones unless `force` is set. Families are capability-gated (`issue-forms` → `.github/ISSUE_TEMPLATE/*.yml`, `issue-templates` → `.gitlab/issue_templates/*.md` or `.gitea/ISSUE_TEMPLATE/*.md`), file names come from the active `type` axis, and only the selected adapter is materialised.
- **Opt-in commit-authority grant (`auto_commit.authority_overrides`, #1181):** new optional `project.yaml` key escalates a write-capable role (`delegate`/`notify`) to `direct` for the guard-hook sentinel and the rendered permission. Object form only, with mandatory `acknowledge_full_shell: true`; default `{}` leaves every render unchanged. A granted role's generated block carries the grant line naming it as a full `Bash` grant, not a `git`-only grant. New sync logs: `auto-commit-grant: … (source: auto_commit.authority_overrides; hook-enforced: yes)` (INFO), `auto-commit-allowlist: eligible_roles shrank …` (WARN, with the disjoint reasons `grant withdrawn` / `role removed` / `gate-dropped` / `no Bash`), and `config-audit [INFO] auto_commit: … grant ignored — role is not active` for grants on inactive roles (no exit-code effect). New import-free predicate `scripts/lib/hook_state.py::guard_hook_enabled` gives the guard and the hook sync one strict-bool source for guard enablement.
- **Hermes skill export metadata and install docs (#1409):** `scripts/hermes_export.py` adds `metadata.hermes.category: agent-meta-roles` and `metadata.hermes.tags` next to `metadata.agent-meta`. The module docstring, `--help` and the docs now describe installation into `~/.hermes/skills/agent-meta`, `skills.external_dirs`, and `hermes skills trust` for project skills.
- **Gemini surface profiles `gemini-cli` / `antigravity` (#1411, ADR 0007, partial):** new `provider-options.Gemini.surface-profile` selects the Gemini CLI surface (`.gemini/*`, `run_shell_command`) or the Antigravity surface (`.agents/*`, `run_command`, `agent-discovery: true`). An unknown value fails the sync; without the key the default profile renders as before. The default is not flipped before #860 (follow-up #1432). [LIVE-OFFEN] Antigravity names are UNVERIFIED until #860.
- **Intent-Routing-Tabelle / compact routing model (PR 4.1 / P26, E-23):** the routing block in the orchestrator now renders as a compact, deterministic line format by default for every provider without a callable `route_intent` tool (`routing-overrides.format: auto`). New `config/routing/intents.yaml` taxonomy (informative), a lazy `routing-details.md` companion with all deferred fields and a single provider-agnostic pointer line, reduced `name_index` (agent + reason only; dropped when `roster_in_harness: true`), and direct-dispatch rows generated from `routing.direct_dispatch` role metadata (the static `config/direct-dispatch-section.md` copy is removed). The global compact profile is NOT activated.

### Changed
- **Issue-creating role blocks render from the taxonomy (#1188):** `feedback`, `meta-feedback`, `bug-feature-analyzer` and `git` no longer carry three divergent hardcoded label tables. Their label guidance comes from the six always-set issue variables (`{{ISSUE_TAXONOMY_TABLE}}`, `{{ISSUE_LABEL_MAP}}`, `{{ISSUE_TITLE_FORMAT}}`, `{{ISSUE_CLOSING_KEYWORDS}}`, `{{ISSUE_TRIAGE_LABELS}}`, `{{ISSUE_TAXONOMY_ENABLED}}`). In disabled mode a per-role overlay (`LEGACY_ROLE_BLOCKS`) restored the frozen pre-taxonomy text so the render stayed byte-identical; the overlay and the legacy constants were removed by #1211 (see Unreleased).
- **`ISSUE_LANGUAGE` resolved by the taxonomy resolver (#1188):** with the taxonomy enabled the chain is `issue-conventions.defaults.language` > `conventions.issues.language` > `"english"`; with it disabled only the pre-taxonomy chain applies, so a section that does not activate the taxonomy cannot change today's value (issue #579 semantics preserved).
- **Default `issue-conventions.enabled: false` (#1188):** without the section the sync output, the generated role files and `docs/issue-labels.md` stay unchanged (no file written) and the new CLI path only runs on an explicit `--labels`. Superseded by the #1211 default flip in Unreleased (opt-out now requires an explicit `enabled: false`).
- **Test-cycle performance (PERF-001):** `scripts/lib` parses YAML through `io.yaml_safe_load` (CSafeLoader with SafeLoader fallback) under a process-local LRU parse cache; `impact_report` runs each distinct detector once; a test-only environment opt-out skips fsync in test runs (default unchanged). Rendered output is byte-identical; see `tests/README.md`.
- **Allowlist version 2 on every sync (#1181, K-10):** `ALLOWLIST_VERSION` 1→2 adds the `authority_overrides` field (readers tolerate v1; a missing field means no grant). `version: 2` is written to `.meta-config/auto-commit-allowlist.json` on **every** sync, including projects with no grant; no render change for those projects.
- **Artifact-locations migration notes:** the `artifact-locations` matrix lists former write locations via additive, read-only `legacy[]` entries; set `artifact-locations.enabled: false` to restore the exact legacy behaviour immediately; run `sync.py --migrate-artifact-aliases --write` to move the scratch-path alias into the matrix. ADR filenames use the `ADR-{nnn}_{slug}.md` canon (former `NNNN-…`/`ADR-NNN-…` names stay readable through `legacy[]`).
- **Project context injection (#1187):** optional `project.yaml` section controlling whether the embedded project-context paragraph reaches generated roles; documented in the changelog of the release that shipped it.
- **Containment extra write roots (#1415, ADR 0006):** the repo-containment hook also permits writes in the harness scratchpad (`scratchpad_dir`) and in user-/managed-level `permissions.additionalDirectories`, but only strictly below the system temp directory (`/tmp`, `/var/tmp`, `$TMPDIR`; never the root itself, `/` or `$HOME`). Repo-local settings files are not a source, and `repo_containment.extra-roots-sources` rejects repo-local paths. Opt-out: `repo_containment.allow-harness-scratchpad: false`. Convention boundary only; Bash indirection is unchanged.
- **Hook command quoting and agent-memory keep (#1420, 13a/13b):** rendered Claude `settings.json` hook commands are quoted (`AM_PROJECT_DIR="${CLAUDE_PROJECT_DIR}" bash "${CLAUDE_PROJECT_DIR}"/.claude/hooks/<x>.sh`); the parser still recognises the unquoted legacy form, so a re-sync does not duplicate entries. The legacy `.claude/` ignore entry is dropped so the agent-memory keep takes effect: `.claude/agent-memory/` is kept automatically when an agent uses `memory: project` and is therefore **visible to git**. 13c/13d are out of scope (#1419).
- **Runtime-gate status per provider (#1412):** `--validate` prints one line per provider (`<Provider>: <runtime_gate> (<state>)`). Claude `subagent-shell` is `VERIFIED-DOCS` (not `VERIFIED-RUNTIME`, so no render change), OpenCode is documented as PARTIAL, and Gemini gets `runtime-gate-by-surface` (`antigravity: hook (UNVERIFIED)`, `gemini-cli: advisory`). Known gap: consumers still read the hook level under `gemini-cli` (follow-up). [LIVE-OFFEN] AC-1412-5 blocked by #860.
- **OpenCode SDK package name clarified, no surface flip (#1413, ADR 0005):** the OpenCode default `surface-version` stays `v1`. The two npm packages (`@opencode-ai/plugin`, V1; `@opencode/plugin`, V2) are documented, and no unverified package name is written into specs or code. [LIVE-OFFEN] AC-1413-5 blocked by #860.
- **Gemini Bash tool name per profile (#1171):** `bash_tool_name`, `terminal_tool` and the `Bash` entry of the tool-name map agree per profile: `gemini-cli` uses `run_shell_command`, `antigravity` uses `run_command`. The default profile is unchanged (`code_execution`; its vocabulary test stays XFAIL until #860). [LIVE-OFFEN] AC-1171-2 blocked by #860.
- **Gemini dispatch tool only for the `antigravity` profile (#1395, Option A):** the primary orchestrator gets `invoke_subagent` in its tool list only under `antigravity`. `gemini-cli` gets no dispatch tool, because the Gemini CLI forbids agent-to-agent calls and the main session dispatches; `--validate` prints an informational hint there. [LIVE-OFFEN] AC-1395-7 blocked by #860.
- **Rendered output rebaselined (harness-compat wave, Wave 3):** Gemini agent files, the orchestrator (`8.12.6`) and the release role (`1.13.1`) change in the AC-01 baseline, generated-file hashes, standalone `release.md` and goldens, applied in a single rebaseline. Consumer projects that pin golden hashes must rebaseline.
- **Known limitations of the harness-compat wave:** `tests/test_opencode_positions.py` is not part of the suite run (#1424); OpenCode enforcement is observed only (#1423); Gemini `skills_dir` change deferred (#1427); Claude/OpenCode frontmatter allowlist follow-up (#1429); sync-backup retention for `*.sync-backup-*` files (#1433); check-only snapshot follow-up (#1434).
- **BREAKING (render):** routing block compact by default — set `routing-overrides.format: json` in `project.yaml` to keep the old tool-definition render (rollback). Run `sync.py` after upgrading; `--check` reports the one-time generated-file drift. Consumer projects with pinned orchestrator golden hashes must rebaseline.
- **Scenario profiles (`SCENARIO_PROFILE=dev|release`) and full-catalog release gate:** the scenario harness now has a fast dev profile (repo-wide source consistency scan once per invocation instead of once per scenario, `--validate-config-only` per scenario, dry-run optional) while `release` — the default — keeps every historical pass. Measured on main `b9c19cb8`: the config-independent source scan costs 18.8 s per call, i.e. ~31 min of identical work per 99-scenario run; PR CI now uses `dev`, pushes to main and the new `release-gate.yml` (tag pushes) use the full profile. New built-in `scenario-suite` release gate (`hooks/1-generic/release-gates/`, preset default off except `spec-certified`; explicitly enabled for agent-meta itself) blocks a release on any scenario FAIL in every release-checklist mode. New `sync.py --validate-config-only` flag and scenario `105-validate-config-only` document and cover both profiles.
- **Rebaseline helper (`scripts/rebaseline.py`, #1237):** one-command, ordered rebaseline of the AC-01 manifest, standalone render, `sync.py`, a2a topology fixtures, AC-T4 digests and ceiling measurement. `--check-only`/`--dry-run` reports drift without writing; write mode requires `--reason`, enforces a diff gate (unexpected file/key → exit 3 with byte-exact rollback), verifies targeted pin tests, and appends one JSON line per changing run to `.meta-config/rebaseline-log.jsonl`. Exit codes 0–6; fixed step order `ac01, standalone, sync, topology, digests, ceilings`; scratch/snapshot stay in the repo tmp sink (`.tmp/`), never system temp. Stdlib-only and provider-agnostic; documented in `docs/howto/rebaseline.md`. No template/rule/config render change.
- **Artifact-locations matrix (`artifact-locations`, #1186):** new optional `project.yaml` section that gives each of the 23 artifact classes (14 non-SE + 9 SE) one configurable output path, mode (`files` | `inline` | `off`), naming and git treatment. `sync.py --status-artifacts --json` reports the resolved matrix per class (path, mode, source, plus additive naming and kinds) with `unmanaged[]` as a top-level list; without the section behaviour is unchanged. **Migration notes:** (1) `legacy[]` lists former write locations (for example `docs/se/**`, `docs/conclusions/` and the old ADR filename forms); entries are additive and read-only — no file is moved, archived or deleted. (2) Set `artifact-locations.enabled: false` to restore the exact legacy behaviour immediately. (3) The scratch area now has a single source, `artifact-locations.classes.scratch.path`; the former `repo_containment.tmp-sink.path` is only a migration alias — run `sync.py --migrate-artifact-aliases --write` to move the value into the matrix without losing comments. (4) ADR filenames use the D3 token canon `ADR-{nnn}_{slug}.md` (three-digit number); the former `NNNN-…` and `ADR-NNN-…` names stay readable through `legacy[]`.
- **Project context injection (`project-context-injection`, #1187):** new optional `project.yaml` section controlling whether the embedded project-context paragraph reaches each generated role. Keys: `mode` (`all` | `core+orchestrator` | `core+whitelist` | `core`, default `all`), `whitelist`, `orchestrator` (`inherit` | `include` | `exclude`), `orchestrator-roles` (missing = derive from `orchestrator` plus the active providers' primary roles; `[]` = no orchestrator role), `pointer-language` (`en` | `de` | `project`) and `pointer-text` (single-line override with exactly one `{context_file}`). Excluded roles keep a one-line context-file pointer instead of the paragraph. Without the section behaviour is unchanged (byte-identical render). Migration: run `sync.py` after the upgrade.
- **Commit-message trailer check (`sync.py --check-commit-msg FILE`, #1247):** new standalone, read-only CLI gate that checks the commit-trailer values in a commit-message file (`-` reads standard input) against the configured `commit.trailers` contract. A pure function `check_commit_message(message, cfg)` in `scripts/lib/commit_trailers.py` returns `(errors, warnings)` and inspects only the footer (verbatim token spelling, comment lines and trailing whitespace removed, CRLF normalised): a configured token that is missing or duplicated (or a leading UTF-8 BOM) is an error, while a token present with a different value is a **warning** (brief override — reported, exit 0 with a hint). Exit codes: 0 when the message is ok, only warnings occur, no trailer contract is configured (default no-op) or the `commit.trailers` block is invalid (hint to run `sync.py --validate`); 1 on a missing/duplicated trailer or BOM; 2 (fail-closed) when the file cannot be read or is not valid UTF-8. Findings are emitted as `commit-msg [ERROR]`/`[WARN]` log warnings. **Boundary:** a Convention boundary only — the mode writes no files, installs no Git hook and never reaches the sync tail; wiring it as a `commit-msg` hook, a `git`-role self-check or a CI step is manual and opt-in, and `--no-verify`, amend after the hook and `-F` bypass remain possible. The `commit-conventions` rule now states the trailer contract explicitly: configured trailers appear verbatim (exactly once per line) in the footer, with precedence explicit brief > project config > harness attribution. Non-breaking: without the flag or without a configured trailer contract behaviour is unchanged (no render change). Migration: run `sync.py` after the upgrade to render the updated rule into the generated agents.
- **Release-label correction (#1436):** the compact-routing content in this section was
  mislabelled as stable `2.0.0` from 2026-11-20 to 2026-12-03. The label is
  retracted: no `v2.0.0` tag or release exists. The changelog keeps the same
  content under the beta.10 heading.

### Security
- **Tracker credentials only through `auth.env` (#1188, IC-6/H-7):** the token is read from the named environment variable (falling back to a `.env` entry in the project root) and never from `project.yaml`, `config/issue-adapters.yaml`, the adapter dump (`resolved_adapter_dump` returns the env *name*), the diff/apply output, `docs/issue-labels.md`, the state manifest or the Admin UI preview. A missing token is an error before any request, never a silent anonymous call, and the message names the variable, never a value.
- **Hardened tracker transport (#1188, H-1/H-2/H-5):** `base-url` must be HTTPS (plain HTTP only for loopback hosts), a project override may change the path but never scheme or host, the host pin is re-checked before every exchange including env-expanded placeholders, and redirects are disabled by construction — a `3xx` is an error, never a hop, so the auth header cannot reach a foreign host. Every label path segment is URL-encoded (`type%2Fbug`), while CLI output stays unencoded.
- **Single retry (#1188, D14/K-17):** only `429` is retried, exactly once, honouring `Retry-After` (seconds or HTTP-date, default 1 s, capped at 30 s). Timeouts, DNS and TLS failures are errors and are never retried; `401`/`403` abort an apply run immediately without issuing further calls.
- **Full-shell expansion with mandatory acknowledgement (#1181, D18):** a grant renders a full `Bash` permission, not a git-only restriction; `acknowledge_full_shell: true` is required or the grant is rejected. Rendering and sentinel injection require both a provider with a verified `hook_protocol` and an active `orchestrator-guard`; on hookless providers the grant falls back to the derived authority and logs a WARN. The guard hardens sentinel-carrying commands to `git add` and a non-amending `git commit`. Commands without a sentinel are not attributable to a role — tracked as #1210 (formerly F-5) and explicitly **not** documented as a security boundary. Rollout: the guard hardening from #1151 ships before this grant; there is no automatic hook rollout.

### Fixed
- **Stale `based-on` pins (#1417 follow-up):** `hacs-release` 1.1.2 and `sharkord-release` 1.3.5 re-pinned to `1-generic/release.md@1.13.1`; the `frontmatter.based-on-stale` check (exact string match) went red after the release template patch bump.
- **Mammouth/Codex hook config and Antigravity adapter header (#1417, #1416 9f):** S-M1 found no file-based Mammouth hook surface (only in-process plugin hooks in `mammouth-ai/code`), so `has_hooks` is `false` and the unverified `hooks_dir: .mammouth/hooks` is removed (since the #630 `hook_protocol` gate nothing is deployed there; earlier syncs did commit it, e.g. 3d37f50f, and the #630 cleanup removed it). Codex keeps its path reservation but now carries `hooks_unmirrored_reason`; new optional provider key `hooks_unmirrored_reason` (schema) and consistency test `tests/test_provider_hooks_consistency.py`. `antigravity-json-adapter.sh` 1.3.1 documents the current Antigravity decision list in its header (comment-only, behaviour unchanged). **Upgrade note:** projects last synced before #630 should remove `.mammouth/hooks` and any hook registrations in `mammouth.json` manually.
- **Wave-5 hook/commands code-quality blockers (Phase 1 of `docs/plans/systemaudit-umsetzungsplan-2026-11-25.md`, MB-1–MB-5):** the three hook/commands defects that blocked the merge of `feat/provider-agnostic-sync-hooks-wave-5` are resolved without a render, exit-code or message change on any provider. (1) `dod-push-check.sh` 2.7.0 keeps only orchestration: the Branch-Guard verdict mapping, test-gate state machine, result-cache key and test-result classification are side-effect-free functions in `hooks/1-generic/lib/hook_dod_push_policy.py`, and every user-visible message lives in `hook_dod_push_report.py` (one reporter scene per path, message on stderr as before); exit codes stay 0=allow/2=block and a missing module still fails closed. (2) `lifecycle-check.sh` 1.2.0 no longer runs a regex over the raw command string: `hooks/1-generic/lib/hook_lifecycle_event.py` classifies each statement with the shared tokenizer (statement split, real command word, push-argument walk), so quoted prose, text-consumer arguments, comments and option values (`git push -o --tags`) no longer raise lifecycle events while wrapper/`git -C` forms still do; event names, precedence and the `git describe` bump heuristic are unchanged. (3) `sync-on-config-change.sh` 1.3.0 now runs the project's real `scripts/sync.py --config <project>/.meta-config/project.yaml` (subprocess, hard `SOC_SYNC_TIMEOUT` bound, default 60 s, recursion marker `SOC_SYNC_ON_CONFIG_CHANGE=1`, fail-open exit 0) instead of queueing a lifecycle task for `agent-meta-manager`; `sync.py` is located cwd-independently via `SOC_AGENT_META_ROOT`, `<project>/.agent-meta` or `<project>/external/agent-meta`. (4) The hook template in `scripts/lib/hooks.py` no longer ships an empty TODO stub: new hooks start with a documented, runnable policy-check skeleton (payload read via shared helpers, exit-0 allow, fail-open note, reference to the runtime section of `docs/guides/features/hooks.md`). (5) `scripts/lib/commands.py` dispatches `commands_format` through the `COMMAND_FORMAT_TRANSFORMS` table (`markdown`/`continue`/`toml`) instead of a provider/format `if` branch; an unknown key raises `SyncError` listing the valid keys instead of silently falling through — provider-agnostic per REQ-PROV-01, no new provider names. Docs: `docs/guides/features/hooks.md` and `rules/2-platform/agent-meta-sync-interface.md` describe the direct-sync behaviour; the dead `lifecycle-triggers.on-config-change` example is removed. Migration: run `sync.py` to deploy the updated hooks and rule.
- **Repo-containment policy sentence matches #1415 (ADR 0006):** `REPO_CONTAINMENT_BLOCK` (`scripts/lib/variables.py`) no longer calls `.tmp/` the only sanctioned exception area (nor writes "strictly" root-only without a sink); it names the project root plus the extra roots described in the next rule line and the scratch sink. Rendered size does not grow (−19 B with sink, ±0 without). Rendered artifacts follow in the Wave-3 rebaseline.
- **Mammouth hook leftovers removed (#1417 follow-up):** the `release` template's provider-specific pre-release-gate example now points at a provider that actually deploys hooks (Gemini `.agents/hooks/pre-release-check.sh` instead of `.mammouth/hooks/...`; PATCH bump `1.13.0` → `1.13.1`), and Mammouth's `capabilities:` list drops the unconsumed `hooks` entry (`has_hooks` stays `false`). Rendered artifacts follow in the Wave-3 rebaseline.
- **OpenCode background-dispatch wording, orchestrator `8.12.6` (#1414, #1390):** the generic orchestrator template's Background-Dispatch wording is now gated on the `subagent-background` capability (OpenCode awaits reports; hand-back contract unchanged). The render change requires a PATCH bump `8.12.5` → `8.12.6` so `frontmatter.version-bump` stays green (decision 2026-12-02, see #1390). Rendered artifacts (AC-01 baseline, generated-file hashes, standalone, goldens) follow in the Wave-3 rebaseline.
- **OpenCode orchestrator dispatch vocabulary (#1344):** the generated OpenCode orchestrator now dispatches through the source-verified built-in `subagent(agent="<named role>")` primitive instead of the non-existent `task(subagent_type=...)` / `route_intent` calls. Named roles that cannot be resolved fail closed to `main_chat` (no silent `general` downgrade). The generic template's changed text is PAL-gated so every other provider renders byte-identically to the pre-change state apart from the orchestrator version line (PATCH bump `8.12.4` → `8.12.5`). AC-01, standalone, slimming/topology/compact goldens and the golden-corpus digest were re-pinned to the intended output; no test assertion or tolerance was weakened.
- Unknown tool name consistency check for hook allow-list (#1323)
- **Gemini frontmatter foreign keys (#1418, ADR 0004):** `version`, `hint`, `prompt_mode`, `generated-from` and `based-on` are stripped from the Gemini agent frontmatter via `frontmatter_strip_fields`, because the Gemini CLI loader rejects unknown keys; their provenance stays in the `agent-meta-provenance` comment. `--validate` gets an allowed-keys check (`agent-transform.validate-allowed-keys`) that reports `foreign-frontmatter-key`. Claude/OpenCode allowlist follow-up #1429. [LIVE-OFFEN] AC-1418-6 blocked by #860.
- **PostToolUse payload read from `tool_response` (#1410):** `lifecycle-check.sh` and `sync-on-config-change.sh` read the documented Claude Code `tool_response` object and treat `interrupted: true` or a string response as a failed run (exit 0, no task, no sync). `tool_result` remains only as a legacy branch.
- **Gemini MCP entries and CLI vocabulary (#1416, 9a/9b/9e):** Gemini `.gemini/settings.json` MCP entries omit the `type` field (`mcp-entry.omit-type`); the `gemini-cli` profile carries its own tool-name map and allow-list, and unmapped names are not passed through. The Antigravity permission scope is documented as global/UI-only. 9c (Gemini `skills_dir`) is deferred to #1427. [LIVE-OFFEN] AC-1416-6 blocked by #860.
- **Test infrastructure and rebaseline helper (#1353, #1375, #1376; wave follow-ups K2–K9):** `rebaseline --check-only` is write-free (drift exits 1 instead of 4) and the detector basetemp sits outside the suite basetemp; `--expect-key` no longer returns rc=3 wrongly (`_changed_keys`); the provider-tools config cache is keyed by the resolved root; `eval_gate` is loaded by file path (stdlib `secrets` shadowing); persistence atomicity tests force fsync; hook-gate line-number pins are replaced by patterns; a consistency test compares the three fixture-tree digests with the rebaseline helper.
- **Docs:** the stale Mammouth hook claim is removed from the codebase overview (wave follow-up K4).
- **`speech-mode` on providers without rules support (#1300):** the schema description of `speech-mode` now states the real channel (rules file for `has_rules: true`, embedded into the context file otherwise). Resolves #1300.
- **Sentinel scope for `gh`-only calls (#1307):** on providers with capability `hook-agent-id` (Claude Code), the `git` agent no longer requires the `#agent-meta:agent=git` sentinel line for Bash calls that run only `gh` — the extra comment line prevented user allow rules such as `Bash(gh issue *)` from matching. Calls that run `git` keep the sentinel as their first line, and providers without `hook-agent-id` (strict-mode path) keep the unconditional sentinel with byte-identical output. No hook/guard change; sentinel format and convention boundary are unchanged.

## [2.0.0-beta.9] - 2026-11-16

### Added
- **Configurable commit trailers (`git` 2.2.0, #1282, E-19):** new optional `commit: {trailers: [...]}` key in `project.yaml` (schema-validated, `COMMIT_TRAILERS` env; each entry one `Token: value` trailer line). Precedence in `git.md`: explicit brief > project config > harness attribution; each trailer line appears exactly once. The same config line feeds the `auto_commit` block of all committing/delegating roles (single source, no template duplication). `--validate` checks the block (malformed trailer = error, missing e-mail in a `Co-Authored-By` = warning); the Admin UI gets a `commit` editor section (server-side validation, HTTP 400). Migration: without the key behaviour is unchanged. Consumers: run `sync.py` after the upgrade and optionally set `commit: {trailers: [...]}`.

### Changed
- **Schema/docs:** `orchestrator.topology` value `hybrid` is documented as reserved (no effect, resolves to `subagent`); the schema now accepts the optional `orchestrator.handoff.t-size-limit` (integer, default 300, minimum 1) that the runtime already read.
- **Consistency check `orchestrator-topology.subagent-unsupported`:** new WARNING when an explicitly declared topology lands unchanged on a provider cell without support (Continue + `subagent`): the provider cannot dispatch subagents natively, the orchestrator runs as prose only. Not raised for a derived topology. No render change.
- **`explorer` 1.5.0 (report write):** the role gets `Write`, restricted by prompt constraint to NEW report files under `.tmp/` and `docs/spikes/` (path from the caller's brief, default `.tmp/audit/<topic>-<YYYY-MM-DD>.md`; never existing files, code, config or rules; no `Edit`/`Bash`). New opt-in role-defaults flag `report_write_only: true` (Write without Edit/Bash): commit authority stays `none` (no `AUTO_COMMIT_BLOCK`) and the read-only tool-privilege audit exempts the role. Resolves the spike-mode contradiction ("no write rights" vs. spike doc output). Scenario 79 now uses `effort-estimator` as its read-only `edit: deny` reference role. Migration: run `sync.py`; the explorer artifacts change on all providers.

### Fixed
- **HIGHLIGHT — `sync --check` drift depends on `TMPDIR` (#1246):** `bug(sync): sync --check drift depends on TMPDIR (pytest basetemp rendered into agent files)` — a caller-set `TMPDIR`/`TEMP`/`TMP` leaked into the pytest basetemp path that is rendered into agent files, so `--check` reported spurious drift after a sync. Fix: `system_temp_root` no longer derives the basetemp root from those environment variables; it takes the first existing dir of `/tmp`, `/var/tmp`, `/usr/tmp`. New optional key `repo_containment.tmp-sink.system-temp-exception.temp-root` (absolute, lexically validated, no default) pins the root explicitly; this repo sets `/var/tmp`. macOS/Windows keep `tempfile.gettempdir()`. Migration: projects that relied on a custom temp root for the basetemp path and set no `temp-root` see a changed `{{PYTEST_BASETEMP}}` render at the next sync; set `temp-root` to keep the old path.
- **ReqogniLoom duplicate (Related #1261):** sync emits one WARN (`mcp.duplicate-plugin`) when a catalog server with `external-plugin-id-prefix` is active and also enabled as external plugin (provider capability `external_plugins_file`, user-level file only). Advisory; no render change.
- **admin-server stop PID reuse (Related #1289, follow-up to #1271):** pidfiles now store `"<pid> <starttime>"` (/proc start time; old PID-only files stay readable, start-time check skipped). `stop` (Viz/MCP and Admin UI) verifies start time and cmdline before SIGTERM and again right before SIGKILL; a mismatch means no kill. Without /proc the check is skipped as before.
- **`orchestrator-guard-impl.sh` 1.11.0→1.12.0 (#1287, #1258):** `git branch` with read-only list-mode flags (`--list`/`-l`, `--contains`, `--no-contains`, `--merged`, `--no-merged`, `--points-at`, `-a`/`--all`, `-r`/`--remotes`, `--show-current`) is no longer blocked as branch creation when it carries a positional; modifying flags and `git branch <name>` stay mutations.
- **Unknown `hook_protocol` (#1287, #1252):** a set-but-unsupported `hook_protocol` now warns and writes no hook registration instead of falling back to the Claude `settings.json` writer; a missing protocol keeps the legacy path (#630 cleanup).
- **`--validate` config-audit errors (#1287, #1142):** config-audit errors (`context-profile.invalid`, `unpaired-closing-tag`, `auto_commit`, `commit`) are reported as findings with check `config-audit.<kind>`, so the summary reads `[FAIL] N error(s)` instead of `[WARN]`. Output change: the former `config-audit [ERROR] <kind>:` line prefix is gone; CI greps on it must switch to `config-audit.<kind>`. Exit code is unchanged (1).
- **Sync backup retention (#1287, #1270):** `*.sync-backup-*` files are pruned when they are beyond the newest `max_per_source` OR older than `max_age_days` (30), also for the project root. Behavior change: a lone backup older than 30 days is now deleted; `--cleanup-preview` matches. `.bak` files are not pruned.
- **`compose_agent` without PyYAML (#1287, #1241):** raises `SyncError` instead of silently returning the uncomposed override.
- **Plugin catalog (#1287, #1266):** the non-functional `a2a-handoff` entry (its `--mode a2a` flag never existed) is removed; `plugins.a2a-handoff.enabled` now has no effect. New `tests/test_plugin_catalog_lint.py` guards stdio flags, tool lists and secrets.
- **Docs (Related #1249):** `docs/providers/opencode.md` notes that tier `plugin` with `topology: subagent` has no deny and the gate is advisory; the tier fold stays with #1257.
- **viz-logger stdio MCP (#1284, #1259):** `scripts/viz-logger.py --mcp` now speaks newline-delimited JSON-RPC (MCP stdio) instead of `Content-Length` framing, which caused `CONNECT_TIMEOUT` on session start. The unused `scripts/viz-logger-mcp.mjs` was removed (same framing bug; HTTP/SSE remains via `viz-logger.py --http`).
- **Plugin activation (#1284, #1260):** an explicit `plugins.<id>.enabled: false` now beats the platform bundle's enabled-by-default, so `viz-logger` is no longer always active; this repo sets it to `false`. Run `sync.py` to regenerate `.mcp.json`.
- **`admin-server.py stop` (#1284, #1271):** the Viz/MCP pidfile PID is verified via `/proc/<pid>/cmdline` before signalling; a foreign process (PID reuse) is spared and the pidfile removed (`stale pidfile`). SIGKILL grace raised from 1 s to 5 s. Without `/proc` behaviour is unchanged.
- **`viz-report.py` HTML (hardening, #1284):** event-derived text (timeline message, agent name, status) is HTML-escaped.
- **`dod-push-check` 2.5.3 (quoted text false positive):** quoted text of a non-executing text consumer (`gh issue create --body "... && git push origin main ..."`, `echo`, `printf`) is no longer blocked as "git push statement with a quote spanning a command separator": a naive-split fragment that sits inside such a command's quoted text is skipped. Wrappers (`bash -c`, `eval`, `xargs`, `env`, `sudo`, `ssh`) and plain `git` statements stay fail closed; a `gh alias --shell` push remains a known limit.
- **`dod-push-check` 2.5.2 (worktree branch detection):** the Branch-Guard now takes the branch from the push's effective directory (`git -C <path>`, last `-C` wins, relative `-C` resolves against the previous dir; or a leading `cd <path> &&`/`;`) via `git -C <dir> symbolic-ref`, instead of the hook process cwd. A feature-branch worktree can be pushed while the main checkout sits on `main` (and a `main` worktree is blocked while the main checkout is on a feature branch). Computed/glob/`~` paths, nonexistent or non-repo dirs, detached HEAD, `pushd`/`popd`, a non-leading or repeated `cd`, `--git-dir`/`--work-tree`/`GIT_DIR` stay fail closed as before; the foreign-repo config gap is unchanged (a resolved dir's own config is now read).
- **`dod-push-check` 2.5.1 (heredoc false positive):** a heredoc on a line that also chains commands before the operator (`mkdir -p d && cat > f <<'EOF'`) is stripped when its owner is a text consumer, so prose bodies (backticks, "alias", `main`) are no longer classified as shell and blocked. Bodies stay visible when `|`, `;`, `&` or a backtick follows the operator (`<<EOF | bash`) or the owner is a shell (fail closed). Convention boundary: `eval`/variable indirection remains undetected.
- **tmp-sink pin vs. system temp (#1189):** the framework-owned pin (`TMPDIR=<sink>`) is no longer mistaken for the system temp root, so `TMPDIR=<root>/.tmp python3 scripts/sync.py --validate` no longer fails with `tmp-sink.system-temp-exception`; the exception check and `PYTEST_BASETEMP` use the un-pinned root. Boundary: pytest without `--basetemp` inherits the pin (`tests/conftest.py` warns only).
- **Pin policy abort (#1189):** a broken or unresolvable tmp-sink config now aborts instead of silently spawning an unpinned child (`tmp-sink.pin-unavailable`): exit 2 for `sync.py`, `consistency-check.py` and the eval, exit 1 for `admin-server.py start`; inheriting the environment is limited to "no config", "sink disabled" and "framework lib not importable".
- **`admin-server.py start`/`restart` (#1189):** a busy port now exits 1 before any spawn (`cannot bind <host>:<port>`); a dead child exits 1 with the log tail and no stale PID file; Viz/MCP children are verified by liveness (`poll()`) instead of a fixed sleep; zombie children are no longer reported as running; `/api/health` additionally returns `pid` (no `root`). Option A (token-free `/api/health`) was deliberately rejected. The post-start verification is a heuristic: a failure after the confirm window shows up in `status` and the log, not as a `failed to start` line.

## [2.0.0-beta.8] - 2026-11-08

### Changed
- **Token diet (#1161):** branch-guard rule trimmed (limits moved to docs/concepts/branch-guard-known-limits.md); route_intent JSON rendered compact for json-format providers, about -18.8 KB per orchestrator (-3.8k tokens Claude, -4.3k Codex/Gemini/Opencode).
- **`sync.py --check` fails on `[ERROR]` (#1155)**: `--check` (also `--dry-run --check`) now exits 1 when the run recorded any `[ERROR]` finding, e.g. `active-set.dangling-dispatch`; plain sync stays exit 0. Migration: CI jobs running `sync.py --dry-run --check` turn red on these findings — fix the reported finding (or drop `--check` if you only want the report).

### Fixed
- **Guard hardening (#1151, security)**: `NotebookEdit`, `MultiEdit` and `PowerShell` are now intercepted by the containment and strict-mode guards (previously only `Write|Edit|Bash`); the tool allowlist matches the Claude tool table; command substitution (`$(...)`, backticks) inside double quotes is scanned; more git mutation verbs are blocked without the sentinel (`stash`, `mv`, `apply`, `notes`, `replace`, `update-index`, `config`, `fast-import`, `init`, `submodule update`, `gc`); on providers with the new `hook-agent-id` capability a sentinel without `agent_id` is ignored; containment now checks `~`/`$HOME` and `curl`/`wget`/`tar`/`unzip`/`git clone` targets and tracks `cd`/`pushd`; a subagent spawning `orchestrator` or using `isolation: worktree` is blocked; graphify guards normalise exit codes to 0/2; new smoke tests cover the opt-in hooks. Behaviour change: workers without the git sentinel cannot run `git init/config/stash`.
- **Orchestrator worker control (#1157)**: the Claude orchestrator gets `SendMessage` and `TaskStop` via `primary-role-tools`; a missing worker report counts as failed (BARRIER step 6, section 10); platform hints are marked unverified; template 8.11.1.
- **DoD gating (#1158)**: REQ-ID and test-naming mandates in the git, tester and `se-*` templates and the feature-lifecycle commit stage follow the DoD preset; new feature-lifecycle approve stage (`requires_approval`, off under `rapid-prototyping`); planner requires `Status: APPROVED` when the spec/plan gate is on; single classify-gate statement; `max_depth` documented live; K-07 deferred.
- **hacs entity-id migration (#1102)**: the `hacs-integration-development` recipe now awaits `async_migrate_entries`, bumps the version exactly once via `async_update_entry(entry, version=..)` (`entry.version = N` banned), and fails closed on an entity-id collision (warning plus HA repair issue, no bump). Also documented: the `AsyncMock` test rule, the `hass.states`-during-setup limit, and that `False` leaves the entry in `MIGRATION_ERROR` (retry only after a HA restart). `hacs-developer` 1.3.3 and `hacs-code-reviewer` 2.0.3 carry the matching rule and F4 clause (incl. `MagicMock`-mocked migration); scenario assert 49 (`49-hacs-entity-naming.sh`) is hardened to check it. Deviation from the issue: the callback also returns `original_name`. The `async_get_device_by_identifier` deprecation is noted as "per #1102, not verified against HA source".
- **hacs entity naming, partial #1106 (slice A partial + C)**: the recipe decides "user-renamed" per entity (warning, skip) and migrates the rest. The `_ANCHOR` prefix check is now only a warning guard (one warning if fewer than 2 entities carry it) and no longer blocks the bump; the version is bumped once whenever there is no collision and no `ValueError`. Known limit documented: a user rename that keeps the prefix is renamed back. Error path warns and raises an HA repair issue; a later successful run deletes the stale issue; the snippet carries its imports. Deferred: #1106 A (anchor derived from the registry, candidate tokens, majority trim, expected-old-id detection), A row 6 (each config entry independent), C row 1 (one aggregated warning per entry), B/D/E/F. PR uses `Refs #1106`.
- **sync robustness (#1154, #1155 partially addressed — see issue)**: `sync.py` imports on Python < 3.11 without `tomli` (fallback: `tomli`, then the builtin TOML subset parser). `--check` now exits 1 when the run recorded an `[ERROR]` (plain sync stays report-only, exit 0 — policy D6). Fixed: `log.error` TypeError on a failing provider-dir removal; unparseable frontmatter is left unchanged instead of losing its fields; non-mapping config blocks (`viz: true`, `hooks: {x: true}`) warn and are treated as empty (strictly validated blocks such as `repo_containment: 'yes'` still exit 1), a non-bool `enabled` (`"true"`/`"false"`) warns and disables, unknown `hooks:` names warn; schema-validation failures warn instead of passing silently or crashing; `KeyboardInterrupt` is no longer swallowed while loading reflection pairs; `write_atomic` keeps the existing file mode (new files follow the umask), and `project.yaml` rewrites by provider deactivation / `--audit-config --apply` are forced to 0600 (may hold the admin token); `project.yaml`/skill writes are atomic; subprocess text output is decoded as UTF-8; the Python 3.9 compat guard also scans `scripts/*.py`.
- **Gemini surface docs (#1160)**: `provider-capabilities.yaml` and `docs/providers/gemini-cli.md` state that the `agent-discovery: false` default targets the Gemini CLI surface (`.gemini/*`, not auto-loaded by Antigravity), that `.agents/*` is opt-in (flip deferred to a runtime probe, #854/#860), and record the open tool-name inconsistencies G4-2/G4-3; the provider doc now names the generated hook paths (`.agents/hooks/`, `.agents/hooks.json`) and no longer claims `.gemini/rules` is written. Docs only, no default or render change.
- **audit docs drift (#1159)**: `agent-meta-developer` 2.0.4 no longer shows an escape example the render consumed (it read as a bare placeholder) and points to the `Platzhalter-Escape` rule section; the placeholder rule in `agent-meta-developer` and the project `EXTRA_DONTS` now name `agent-meta.config.example.yaml` instead of the non-existent "CLAUDE.md Variablen-Tabelle". Also fixed: stale `howto/` paths (REQUIREMENTS, setup guide), the `silent`-for-rapid-prototyping recommendation (no-op on Claude Code), the `feature-lifecycle` order in the orchestrator reference, and `rules.sync_embedded_rule_files()` now requires `provider` (keyword-only, no `"Opencode"` default).
- **tmp-sink default rejected (#1136)**: `tmp_sink_location_error()` no longer reports a sink inside the project root as "resolves into the system temp directory" (default `.tmp` with `TMPDIR=<root>/.tmp`); sinks outside the root are still rejected.

## [2.0.0-beta.7] - 2026-11-05

### Added
- **Orchestrator topology (`orchestrator.topology`, #1077)**: new optional position axis
  (`primary | subagent | hybrid`), overridable per provider via
  `orchestrator.provider-overrides.<P>.topology`, with **no default** — an unset key derives
  `primary` only when `providers.<P>.primary-role` names a role in the active set, otherwise
  `subagent`; `hybrid` is never derived. A hard stdlib validator (no `jsonschema`) rejects an
  unknown enum value, `orchestrator.enabled: false` and a same-scope `mode: main-chat`
  contradiction. The single resolver (`scripts/lib/topology.py`) falls back to
  `topology_degrade.<axis>` and finally to `subagent` whenever `topology_support` is false or
  `topology_verified_state` is `UNVERIFIED`, and reports that downgrade loudly.
- **Topology consistency checks and sync summary (#1077)**: the new
  `orchestrator-topology.*` checks (`degraded`, `hybrid-unverified`, `main-chat-supersedes`,
  `gate-inactive`, `default-agent-conflict`) surface cross-scope contradictions, and each sync
  prints one derived `topology: <effective> (derived from …)` INFO line per provider.
- **Conditional A2A rule and concept doc (#1077)**: `a2a-delegation-gates` states the orchestrator
  position only behind `ORCH_TOPOLOGY_EXPLICIT` (word-identical else branch), and
  `docs/concepts/active/orchestrator-topology.md` documents the three topologies, the degradation
  matrix and the `hybrid` deviation.
- **Topology evidence state (#1077)**: five read-only provider probes are documented (0 evidence,
  3 inconclusive, 2 not run), so **no matrix cell was upgraded**: the 40-cell matrix stays at
  **25 data-derived / 15 `UNVERIFIED ⇒ no`**, `hybrid` is granted nowhere and deferred in v1, and
  P3 (multi-instance, `max-instances`/`singleton`) is not part of this change.
- **Multi-instance orchestrators (`orchestrator.max-instances`, `orchestrator.singleton`,
  #1077 P3)**: new `max-instances` key (integer 1..8, default 1) as the canonical
  multiplicity, plus the presence-only `singleton` alias (`enum: [true]`, no schema default) for
  exactly one instance; `singleton: false`, `singleton` × N>1 and `primary` × N>1 are hard
  config errors, while `singleton` × N=1 is the redundant INFO
  `orchestrator-topology.singleton-redundant` and a cross-scope `primary` at global N>1 the
  WARNING `orchestrator-topology.instances-clamped` (effective N=1). Logical identity is
  `orchestrator#<scope-id>`: the main chat derives `orchestrator_id` deterministically from the
  scope key (plan/task ref, branch, PR) and normalizes it to `[a-z0-9][a-z0-9._-]{0,39}`; the
  dispatch target stays the plain role name and the identity travels only in the A2A envelope
  (`orchestrator_id`, `scope_id`, `spawned_by`, `spawned_at`, `metadata.scope_id`). State is
  namespaced per instance: checkpoint `<base>__<id>.json`, human-only progress
  `progress-<id>.md` (`current.md` stays the single machine-read root progress), and the shared
  `.meta-viz/events.jsonl` carries the four audit fields (no file shards). The guard audit
  reduces the record to `orchestrator_id=<id|unset>` (**audit-only** — never read by an
  allow/deny decision). **N=1 is byte-identical**: without the keys no role name, file name,
  session id or render changes.
- **Structured release checklist (`release-checklist`, #1089)**: new opt-in block with
  `mode: off|advisory|strict` (default `off`) and project items that are either `check: agent` or
  `check: script`, each with `phase` (`precondition`/`step`), `required` and `applies-when`. A
  missing block or `mode: off` leaves every generated `release.md` byte-identical; an unquoted
  YAML `off` is normalized to `"off"`, while `on`/`true` fails with "quote the value".
- **Checklist schema, normalizer and validator (`config/project-config.schema.json`,
  `scripts/lib/release_checklist.py`, #1089)**: the schema is the structural authority (enums,
  `check: script` requires `script`, `additionalProperties: false`); the Python validator enforces
  unique and non-reserved ids, unknown keys, `phase`, and the `script`/`agent` rules, and is also
  exposed as a non-exiting error collector for the admin server. The reserved default ids live in
  `RESERVED_DEFAULT_ITEMS`, with `na_allowed_with_reason` true only for `dod-met` and
  `readme-current`.
- **Resolver, renderer and placeholders (`RELEASE_CHECKLIST_MODE`, `RELEASE_CHECKLIST_ENABLED`,
  `RELEASE_CHECKLIST_BLOCK`, #1089)**: the rendered prose block documents the phase classes, the
  script rules (exit 0 = pass, side-effect free), the approval protocol
  (`APPROVAL_REQUEST`/`APPROVED`, stop before the first mutation), the `CHECKLIST*` result
  contract with `not_run`, and the `MODE: check-only` dry run. `strict` is documented as a
  Prompt-/Konventions-Boundary, not a hook or a security guarantee — the pre-release gates stay
  hard in every mode. The three variables are registered in `config.py`, the placeholder set,
  the `standalone.py` fallbacks, the conditional-block whitelist and the sync-concept doc.
- **Release template support (`release.md` 1.13.0, `hacs-release.md`, `sharkord-release.md`,
  #1089)**: the base template renders the block after the existing custom-checklist rows, and
  both platform overrides adopt the new base version — the Sharkord standalone override gets an
  explicit copy because it does not extend the base.
- **Commands `/release-check` and `/set-release-checklist` (#1089)**: `/release-check` dispatches
  the `release` agent with `MODE: check-only` and forbids every side effect (bump, build, edit,
  commit, tag, push, `gh release`); `/set-release-checklist` changes the mode through
  `project.yaml` and re-runs the sync/validation.
- **`agent-meta-manager` recipe 14d (#1089)**: version 1.26.0 gains the "Structured release
  checklist" recipe (read the block, ask for the mode, add items, quote the value, sync,
  validate) and a §3 confirmation row in which enabling `strict` is a behavior change — with no
  wording that the gates become softer.
- **Admin server and UI for the release checklist (#1089)**: `"release-checklist"` joins
  `PROJECT_WRITABLE_SECTIONS`, a new section guard reuses the non-exiting validator and rejects
  invalid payloads (bad mode, `true`, unknown keys, duplicate ids) with HTTP 400 without writing,
  and the Admin UI gains a "Release Checklist" section (mode select, item table/modal, script
  field only for `check: script`, same YAML fragment as the CLI/manager path). The UI never runs
  a script.
- **Release-checklist scenarios 88-90 (#1089)**: `off` (byte-identical render), `advisory`
  (mode prose, approval request, `n/a (nicht ausgeführt)`, all item ids) and `strict` (a failing
  required precondition yields `STATUS: failed`, Prompt-/Konventions-Boundary).

### Changed
- **Orchestrator emission follows the resolved topology (#1077)**: **behavior change:** for
  projects that set `orchestrator.topology` or a provider override, `subagent` withholds the
  managed Opencode `default_agent` entry point (the role is emitted as a subagent only), and the
  builder default is gated on the **effective** topology instead of the emitted role alone; a
  user-set `default_agent` is preserved with a WARN, never overwritten. Projects that leave the
  key unset are unaffected: the derivation keeps the historic behaviour and `sync --check` stays
  **byte-identical**. The provider matrix is unchanged in this release (25 data-derived /
  15 `UNVERIFIED ⇒ no`); no cell was upgraded by the probes.
- **Multi-instance keys are accepted instead of rejected (#1077 P3)**: **behavior change:** a
  project that already carried `orchestrator.max-instances` or `orchestrator.singleton` under the
  v1 contract saw a hard validator error; those declarations now validate and take effect. With
  `max-instances: 1` (the default, key absent) **N=1 stays byte-identical** in every render — no
  role name, file name or session id changes. The orchestrator guard audit line gains
  `orchestrator_id=<id|unset>` for every N — a log-format addition only: the id is **audit-only**,
  it is never read by an allow/deny decision and nothing enforces N or scopes at runtime.
- **Submodule push targets are checked instead of blocking `--recurse-submodules` (#1051)**:
  `dod-push-check.sh` resolves, for `--recurse-submodules=on-demand|only`, each
  submodule's own push destination (`remote.<name>.push`, then `push.default` /
  `branch.<n>.merge`) and runs the existing protected-branch test on it; the
  blanket block on any repository with a `.gitmodules` (#953) is gone. A protected
  or undeterminable destination still fails closed, and the message names the
  submodule path, its destination, and — when undeterminable — the way out (push
  the superproject without the flag, then push each submodule explicitly).
  Repositories without `.gitmodules` and the `check`/`no` values are unchanged.
- **CI robustness (#945, residual)**: residual of the wave-4 P1 test-hygiene work —
  `tests/timeouts.py` adds the shared `SLOW_TIMEOUT` (900 s,
  `AGENT_META_SLOW_TIMEOUT`) for the long-running `meta_optimizer` helper CLIs whose
  runtime exceeds `SYNC_TIMEOUT`; the nine hook test modules now run their subprocess
  calls against `tmp_path` projects via `cwd=`, including a decoy project for the
  `repo_containment` guard (ADR-3); all 66 hook-subprocess sites pass `timeout=`; and
  the new static guard `tests/test_hook_test_isolation.py` enforces `cwd=`/`timeout=`
  through an AST scan.
- **Test environments (`test-environments`, #1089)**: new optional project block that
  declares local/remote test targets with `kind` (`local|remote|both`), optional `url`,
  `token-env`, `access` (`read|deploy`) and `remote-access` (`deny|ask|allow`, default
  `ask`). The block is distinct from `environments:` (env-var definitions): `token-env`
  only names an `environments:` entry with `secret: true`, never a value.
- **Validator, resolver and renderer (`scripts/lib/test_environments.py`, #1089)**: hard
  config-load validation (names, enums, quoted values, unknown keys, URL userinfo, token
  reference) plus a non-exiting collector for the admin server; the resolver applies the
  documented defaults and the restricted platform fallback URL (`dev_instance_url` before
  `ha_url`, project layer only). The rendered block and the `TEST_ENVIRONMENTS_SET` gate
  are registered in `config.py`, the placeholder set, the `standalone.py` fallbacks and
  the sync-concept table; unconfigured projects stay byte-identical.
- **Six base templates and seven overrides (#1089)**: `tester`, `e2e-tester`, `developer`,
  `docker`, `devops-engineer` and `test-executor` render the block after `</constraints>`
  behind the gate; all platform overrides adopt the new base version and the standalone
  `sharkord-docker` carries the block manually. Remote approval is documented as a prompt
  convention (`APPROVAL_REQUEST`/`APPROVED`), not a `permissions` mechanism (follow-up F6).
- **Admin server, Admin UI and manager recipe (#1089)**: `"test-environments"` joins
  `PROJECT_WRITABLE_SECTIONS`, a new section guard rejects invalid payloads (including a
  broken `token-env` reference) with HTTP 400 without writing; the UI section and
  `agent-meta-manager` 1.27.0 write the same fragment and never accept a secret value.
  Scenarios 91-93 cover local, remote-ask and unconfigured projects.
- **Documentation (#1089)**: new guide `docs/guides/features/test-environments.md`, a
  commented example block in `howto/configs/project.yaml.example`, and the AC-ENV-19
  sentence in `docs/RELEASE_GATES.md` (a dry-check against a test environment only runs
  `access: read` actions).

### Fixed
- **Generated-file drift is judged after the writers, backup retention is count-only
  (#1081)**: a scan finding now carries `pre_text` — the content read before the sync
  writers run — and `resolve_drift_findings` compares the post-write disk state against
  it. A real manual edit is therefore backed up from `pre_text` even though the writers
  already overwrote the file, while a merely stale hash baseline is refreshed silently
  (no backup, no warning). **behavior change:** `prune_sync_backups` keeps the 3 newest
  backups per source regardless of age; `max_age_days` stays in the signature for API
  stability but is ignored, because the old age-AND-count policy let hundreds of backups
  accumulate.
- **Agent-meta's own runtime output and backup-only directories are no longer
  external-tool drift (#1084)**: `.guard-audit.log` (written by
  `orchestrator-guard-impl.sh`) is excused as a known runtime artifact, a directory
  holding only sync backups plus the managed index still counts as managed, and MCP
  config basenames come from the provider's `mcp-config` data rather than a hardcoded
  map. The new optional provider key `infra_known_names` lists toolchain files such as
  Opencode's `package.json` and `node_modules`. **behavior change:** findings of
  providers without `has_rules` no longer disappear — they are merged, tagged with their
  source provider as `[provider]`, into the first `has_rules` provider's report (or, if
  there is none, stay in `sync.log` with a note).
- **The pytest basetemp is allowed through the gitignored local settings (#1079,
  option C/D20)**: the new provider key `settings-allow-dirs-key` names the list that
  receives the external basetemp **additively** in `settings.local.json` (Claude:
  `permissions.additionalDirectories`); the committed `settings.json` is never touched,
  a provider without the key is a no-op, and ADR-03 still forbids an in-repo basetemp.
  The effect on the Claude Code permission dialog is unverified.
  Because that basetemp carries the host temp path and username, the gitignored local
  settings overlay is now excluded from the AC-01 render-identity key set on both
  sides instead of being re-pinned — the manifest stays untouched, so no
  machine-specific digest is baked into `hashes.json`.
- **Antigravity hooks cwd semantics are documented and pinned (#1032)**: the
  `_antigravity_adapter_command` docstring now records the static evidence — AGY runs
  `command` through `sh -c` with the working directory set to the directory containing
  `hooks.json`, and no documented environment variable exposes the project root, so the
  relative command stays. No code change: two tests pin the contract (relative to the
  `hooks.json` directory, and for a root-level `hooks.json`) and fail loudly if it ever
  changes; runtime verification of the cwd remains open (#860).
- **A schema-invalid `auto_commit` block is surfaced by `--validate` and fails safe in
  `sync` (#1091, deliberate asymmetry)**: `auto_commit_violations` in
  `scripts/lib/auto_commit.py` checks the block with stdlib only (unknown `mode` or
  trigger values, duplicate triggers, triggers without `mode: auto`, a missing or
  non-string `custom_script`, unknown keys, a non-boolean `secret_scan`, a
  non-integer `file_count_threshold`; an integral float such as `5.0` is accepted, as
  the JSON schema does). **behavior change:** `sync.py --validate` reports each
  violation as an `[ERROR]` and exits 1 so CI catches the drift; a plain `sync.py`
  stays rc 0 and resolves the block to the fail-safe allowlist (`mode: off`,
  `eligible_roles: []`) with a WARN — existing projects keep syncing, but commit
  authority is fully disabled with no time-based grace. The fail-safe now also reaches
  the render path: the generated agent prose explicitly says commit authority is off
  (instead of the previous enabled wording), including on hookless providers
  (`has_hooks: false`) where no guard hook enforces the allowlist. A valid or absent
  block is unchanged.
- **Admin server reads framework `config/` through a symlinked `.agent-meta` (#1095)**:
  `ConfigManager.resolve_path` in `scripts/admin-server.py` now accepts a fallback
  target outside the project root only when it lies in the framework link's `config/`
  subtree — a framework `config` that is itself a symlink pointing elsewhere stays
  blocked, as does every other path and the `..`-traversal. Writes stay forbidden:
  `write()` re-checks containment and rejects a save through the framework symlink with
  "framework symlink is read-only via Admin UI", so the subtree is readable but never
  mutable. Covered by `tests/test_admin_server.py`.
- **`git` agent renders no empty remote-URL parentheses (#1093)**:
  `agents/1-generic/git.md` (2.1.1) keeps the platform name unconditional and puts only
  the `({{GIT_REMOTE_URL}})` suffix behind `GIT_REMOTE_URL_SET`, so a project without a
  remote URL renders `**Git platform:** <platform>` instead of
  `**Git platform:** <platform> ()`. The no-remote and remote renders are both covered
  by `tests/test_git_section_variables.py`. Follow-up (`git.md` 2.1.2): the derivation
  now requires a non-blank string, so a whitespace-only value (`remote-url: '   '`) and
  a non-string YAML value (list/dict) also count as absent and render neither `(   )`
  nor a Python repr.
- **Gitignore shadowing warning skips managed-block rules (#1072)**:
  `scripts/lib/gitignore.py` no longer reports a provider directory as shadowed when
  the matching rule lives *inside* the agent-meta managed block — the sync itself
  maintains that block, so the warning fired on every provider directory with a
  managed rule. Rules outside the managed block still produce the warning.
- **Resolved platform-defaults snapshot is always ignored (#1073)**:
  `.meta-config/platform-defaults.resolved.yaml` is written into the managed block of
  every generated `.gitignore`, in both the exact and additive paths, so
  the local platform-resolution snapshot no longer shows up as an untracked file.
  Files already tracked in existing projects (including this repo) stay tracked —
  git ignores do not untrack them; use `git rm --cached` if that is desired.
- **Fork-bomb scan ends a function body at the depth-matching `}` (#1050)**:
  `is_fork_bomb` in `hooks/1-generic/lib/hook_common.sh` now counts brace nesting
  (including `${...}`) inside the existing 512-character window instead of cutting
  the body at the first unquoted `}`, so bombs such as `f(){ : ${x}; f|f& };f` and
  `f(){ { :; }; f|f& };f` are detected instead of passing the destructive gate; a
  body that exhausts the window still fails closed. The matching known-gap entry
  (item 5) is removed from `rules/1-generic/branch-guard.md`.
- **Guard allow-list knows the current tool names (#1078, behavior change)**:
  `hook_known_tool_name` in `hooks/1-generic/lib/hook_common.sh` (1.8.0) adds the
  17 built-ins that postdate the closed list — `ToolSearch`, `TaskCreate`,
  `TaskUpdate`, `TaskList`, `TaskGet`, `Monitor`, `ScheduleWakeup`, `CronCreate`,
  `CronDelete`, `CronList`, `EnterPlanMode`, `PushNotification`, `RemoteTrigger`,
  `SendUserFile`, `Artifact`, `ArtifactComments`, `ArtifactData` — so the
  task/cron/plan-mode/notification/artifact surface no longer fails closed and
  blocks normal operation. `EnterWorktree`/`ExitWorktree` stay blocked on purpose
  (no-worktree isolation).
- **`dod-push-check` honours `push.recurseSubmodules` from the effective config
  (#1041, behavior change)**: `hooks/1-generic/dod-push-check.sh` (2.4.0) resolves
  the value from config, `-c`/`--config-env` and `GIT_CONFIG_*` like the explicit
  flag: `on-demand`/`only` blocks when the repository declares submodules, using the
  same per-submodule destination check as #1051. The value is parsed where the
  command line carries it (`-c`/`--config`, `GIT_CONFIG_VALUE_n`), so the inert
  values `check`/`no`/`false` stay inert even when `.gitmodules` exists;
  `--config-env` names the variable and not the value, so it stays value-blind and
  is conservatively treated as recursing. The tag-only shortcut is skipped only
  when the config recurses **and** the same submodule gate as the destination
  check applies, so a release tag push in a repo without `.gitmodules` stays
  allowed. An explicit `--recurse-submodules`/`--no-recurse-submodules` still wins
  over the config. The config of a foreign repository (`-C`/`GIT_DIR`) remains a
  documented gap.
- **Opencode entry point only names an emitted role (#1090, behavior change)**:
  the new `active_set.role_emitted_for_provider` predicate backs
  `_opencode_entry_point` **and** the settings-init surface, so a fresh project
  no longer gets a `default_agent` when the role is not emitted **for that
  provider** — either because it is missing from the active set or because the
  orchestration mode for this provider is `main-chat` (including a
  provider-scoped `orchestrator.provider-overrides.<provider>` override while
  the global mode stays strict; the init stage no longer reads the global
  `ORCH_MODE_MAIN_CHAT` variable). The resolver is provider-agnostic: the only
  provider input is `orchestrator.provider-overrides.<provider>`, never a name
  comparison. A managed `default_agent` left over from an earlier sync is
  rolled back in the same run when the role is no longer emitted; a
  **user-written** `default_agent` that names a role this sync does not generate
  is never deleted — the user value wins and the sync emits one
  `opencode.default-agent.dangling` WARN, restricted to `known_roles` so a
  foreign agent name is not flagged. The gate-suspension hint names the
  main-chat cause instead of asking for a role that is in fact active. Covered
  by `tests/test_opencode_main_chat_entry_point.py`,
  `tests/test_settings_depth_and_deny.py` and the v2 surface tests.
- **MCP commands resolve `python3` and the sync reports MCP health (#1080)**:
  `config/plugin-catalog.yaml` names `python3` for the repo-owned viz-logger stdio
  servers, and `_resolve_stdio_command` in `scripts/lib/mcp_provider_config.py`
  falls back to the first interpreter that resolves on the host (`python`, then
  `py`) so a host without the alias still starts the server. The fallback is
  applied **only to gitignored/local outputs** (`.mcp.json`, secrets files):
  committed provider configs such as `opencode.json` keep the catalog value
  verbatim, so they are byte-stable across hosts and `sync.py --check` does not
  drift. Every other command is passed through unchanged and an unresolvable one
  keeps its catalog name. The new `scripts/lib/mcp_health.py` emits one advisory
  WARN per active server — `mcp.secret-empty` (a required secret is set neither
  non-empty in `secrets.local.yaml` nor in the environment) and
  `mcp.command-unresolved` (a stdio command does not resolve after the
  fallback) — and never an error; a malformed catalog override (a non-dict
  `connection`) is skipped instead of aborting the sync. The ReqogniLoom agent
  hint now documents the two parallel variable names (`REQOGNILOOM_MCP_URL` and
  `MCP_REQOGNILOOM_URL`) for the case where the external plugin and the catalog
  server are both enabled.
- **Hermes export matches the registered skill name, description and tier
  (#1094)**: `scripts/hermes_export.py` writes each skill into
  `roles/agent-meta-<role>/`, so the directory equals the `name:` in that `SKILL.md`
  — Hermes registers skills by name, so the previous `roles/<role>/` path stayed
  invisible under the registered name (the `agent-meta-` prefix keeps the namespace
  collision-free). The template frontmatter `description` now wins over
  `config/role-defaults.yaml` (role-defaults `description`/`short_desc` are the
  fallbacks, the role name the last resort), because base templates such as the
  provider experts have no role-defaults entry at all. A missing role-defaults
  entry is the expected state and resolves to tier `balanced` without a warning;
  only an existing entry with an empty or unknown `model` still warns.
- **Dispatch tables follow the active set instead of naming inactive roles (#1071)**:
  the worker dispatch/NEXT lines are gated on their target role (`ROLE_<R>_ACTIVE`), so
  a project that deactivates a role no longer renders a dangling hand-off to it. The
  touched templates are bumped (`orchestrator` 8.9.1, `senior-developer`
  1.11.1, `meta-feedback` 2.7.0, `tester` 2.10.0, `data-engineer` 0.7.0,
  `code-reviewer` 1.9.3, `ux-researcher` 1.0.2);
  `hacs-tester` follows `tester@2.10.0`. **behavior change:** the consistency check
  stops reporting dangling-dispatch false positives for routes whose target is simply
  inactive, and the generated tables only list renderable targets.
- **A frontmatter role mention is a WARNING, not an error (#1083)**:
  `active-set.dangling-mention-frontmatter` is a dedicated WARNING for a role mention
  that only appears in a template's frontmatter (`description`/`hint`). A
  description-only mention was previously reported as the body-mention INFO; it is now
  a WARNING. It was never a hard error — the dispatch check never applied to
  frontmatter (decision D7: frontmatter is metadata, not a dispatch). The `tester`,
  `data-engineer`, `code-reviewer` and `ux-researcher` frontmatter texts are rewritten
  role-neutrally (no hard reference to `se-test-engineer`, `database-engineer`,
  `validator` or `se-requirements`), so they stay accurate in projects where those
  roles are inactive. **behavior change:** projects that previously saw a
  description-only mention as INFO now get a WARNING.
- **Code spans and fences are ignored by the placeholder check (#1082)**:
  the consistency check skips `{{PLACEHOLDER}}`-shaped text inside inline code spans
  and fenced code blocks, so escaped documentation examples (for example the
  `{{VAR}}` → renders-as-`{{VAR}}` convention) are no longer flagged as unknown
  placeholders. **behavior change:** a real unknown placeholder in running text is
  still reported; only code-context occurrences are exempt.
- **Plain sync no longer materializes the preset/flag defaults (#1074, behavior change)**:
  `fill_defaults` gains `materialize_presets`, which the sync auto-fill passes only
  for `--init`, so `rules-preset`, `speech-mode`, `tier-preset`, `se-focus`,
  `max-parallel-agents`, `debug-mode` and `allow-committed-secrets` stay virtual
  through the runtime fallbacks and the `platforms:` cascade instead of being written
  into third-party `project.yaml` files. Only `repo_containment`, the derived
  `project.short` and the remaining structural fields are still materialized;
  `--fill-defaults`/`--init` keep the full set. `meta_optimizer.refill_keys` excludes
  the same seven keys (and the nested `dod.*` fill, which is likewise `--init`-only),
  so deleting one is no longer reported — and undone — as a re-materialization on
  the next sync. **behavior change:** a plain sync no longer adds or restores those
  seven keys; only `--fill-defaults`/`--init` do.
- **Admin and sync config writes keep the comments in `project.yaml` (#1092)**:
  the new `lib.yaml_patch.patch_top_level` re-renders only the changed top-level
  segments, so **unchanged blocks keep their comments**, blank lines, key order,
  inline comments and CRLF line endings across `ConfigManager.write`, the
  full-document `PUT` and the partial-section route. A changed block is re-rendered
  through the YAML dumper, so an inline comment on that key is still dropped, and
  trailing document comments are kept as a tail (new keys are inserted before them).
  When the document cannot be patched safely (anchors/aliases, tabs, multi-document
  streams, a splitter/parse mismatch, or a dump failure) the patch falls back to the
  historical **lossy full dump**. The round-trip guard now protects that full-dump
  fallback only, so a commented file is no longer rejected for a changed section, and
  the `__allow_lossy__` opt-in is consumed by the handler instead of being persisted
  as a section. `ai-providers` keeps its always-guarded behaviour.
  **behavior change:** an admin save of an anchored `project.yaml` that previously
  succeeded with a lossy full dump now returns 400 unless `__allow_lossy__` is set.
- **CI job timeouts get headroom (#945)**: the `test` and `subprocess-shard` jobs in
  `orchestration-test.yml` raise their backstop from 30 to 45 minutes after both were
  cancelled at 97-99 % on a loaded 3.12 runner (duration, not a failing test; runs
  41381909910 / 41491331808 and PR #1112). The shard lists and `-n 0` are unchanged;
  `compat-311` keeps its 30-minute ceiling.
- **Deferred test-hygiene findings are closed (#945)**: the platform-defaults tests gain
  an integration round-trip (compute -> `ensure_gitignore_entries` -> read `.gitignore` ->
  `git check-ignore`) that pins the snapshot inside the managed BEGIN/END block, and the
  fork-bomb timing tests become generous 40 s hang guards (below `SCRIPT_TIMEOUT`) instead
  of wall-clock performance assertions that failed on loaded runners.

## [2.0.0-beta.6] - 2026-10-31

### Added
- **Parallel scenario shards (#1075)**: `tests/scenarios/run.sh` gains `SCENARIO_JOBS`
  (default `1` = unchanged behaviour); with `N > 1` each of the N workers gets one
  round-robin batch and the per-scenario blocks are replayed in selection order, so a
  parallel run produces the same PASS/FAIL list as a serial one (no `wait -n`/`mapfile`,
  bash 3.2-safe). `validate.yml` sets `SCENARIO_JOBS=2`; measured 246 s -> 150 s (six
  scenarios, factor 1.64) with identical failure output and exit code.
- **ADR 0001 documents PyYAML as the single runtime exception (#1076)**: new
  `docs/adr/0001-pyyaml-runtime-ausnahme.md` records that PyYAML is the only documented
  non-stdlib runtime dependency (every further runtime dependency needs its own ADR), and
  `CODE_CONVENTIONS` names it explicitly, so the generated `CLAUDE.md`/`AGENTS.md` no
  longer contradict the code. Six role renders (`data-engineer`, `developer`,
  `junior-developer`, `principal-developer`, `refactoring-specialist`,
  `senior-developer`) drift by that one line; the six `slimming-golden` fixtures, the
  diff-manifest section 18 and the AC-T4 tree digest were rebaselined.

### Changed
- **PyYAML requirement `>=6.0.3` (#1057)**: `requirements.txt` and
  `tests/requirements.txt` move the floor from `>=6.0` to the current release.
- **Conditional pytest/jsonschema pins for the Python 3.9 CI floor (#1070)**: pytest
  9.1.1 and jsonschema 4.26.0 declare `Requires-Python >=3.10`, so `tests/requirements.txt`
  keeps the previous floors on 3.9 and takes the newer releases from 3.10 on via
  `python_version` markers (mirroring the existing `tomli` marker). This superseded and
  closed four red Dependabot PRs.
- **GitHub Actions bumps (#1061)**: `actions/checkout` v4 -> v7 and
  `actions/setup-python` v5 -> v7 in `orchestration-test.yml` and `validate.yml`.
- **`project.yaml` cleanup (#1087)**: dead SE defaults (`SE_MIN_DEPTH`, `SE_MAX_DEPTH`,
  `SE_MAX_CELLS`, `SE_MAX_CRITIC_ITERATIONS`, `SE_MAX_PARALLEL_CELLS` -- already provided
  by `role-defaults.yaml`) and `se_output.per_*_dirs` (no consumers) are removed, the
  `KEY_PATTERNS` text is reworded so rendered entry files contain no literal
  `{{VARIABLE}}`, `SYSTEM_DEPENDENCIES` pins Python `>=3.9`, the graphify read/search
  guard hooks are enabled, and `.gitignore` is simplified to whole provider directories.
  The fixtures the SE locks assert on (`variables.SE_BASE_DIR`, the
  `se-component-requirements` role entry, the top-level `se-export:` block) are kept
  verbatim.

### Fixed
- **`timeout-minutes` on the scorecard `analysis` job (#1088)**: the last CI job without
  a timeout now declares one, so AC2 of #945 (timeout on every job) is 9/9.

## [2.0.0-beta.5] - 2026-10-30

### Added
- **Strict-first orchestrator mode from a single resolver (D1b, #1006)**: the effective mode now
  resolves in exactly one place, `variables._resolve_orch_mode` (`_ORCH_STRICT_DEFAULT = True`, the
  same default the schema declares). `consistency/orchestrator_strict` delegates to it instead of
  keeping a second legacy `enabled`/`strict` fallback, so the rendered `ORCH_MODE_STRICT` and the
  runtime gate cannot diverge. The new `validate=False` flag keeps the checker's historic fail-soft
  behaviour for an invalid value instead of aborting the process.
- **Runtime gate and entry point are one invariant (D1a/D1c, #1006)**: a provider `permission`
  deny (`edit`/`bash`) is never written without a valid `default_agent` in the same
  `opencode.json`. A deleted or unusable managed key suspends the gate (the rollback branch takes
  a managed deny back) and emits a loud state-error warning naming how to restore the invariant,
  instead of writing the half-active gate that locked the main chat out. A user-set
  `default_agent` is respected and not overwritten (D1c); edit/shell stay locked for it while the
  gate is active. The v2 surface obeys the same invariant even though its deny is a `permissions[]`
  triple: a triple is never written without a valid `default_agent`, an already recorded one is
  rolled back, and exactly one loud warning names the remedy (D1a(iii)).
- **Announced strict-default flip with a version-driven grace window (D2b, #1006)**: a project
  that only inherits the new strict default keeps the pre-flip behaviour — the entry point still
  lands, the deny waits — and gets one run-level warning plus the new
  `orchestrator-strict.default-flip-grace` finding (WARNING) until `2.1.0`. An explicitly
  configured `strict` is never affected, and the window is data (`_STRICT_DEFAULT_GRACE_UNTIL`
  compared against `VERSION`), not a provider branch.
- **Derived defaults for three previously literal placeholders (#1037, #983)**: `PROJECT_DESCRIPTION`
  is now seeded from the new `project.description` schema field, `AGENT_META_REPO` from the embedded
  `.gitmodules` URL or the agent-meta checkout's own git remote, and `TECH_STACK` from
  `PROJECT_LANGUAGES`. An explicit `variables:` entry always wins, and with no source at all the key
  stays undefined on purpose — there is no blank-string fallback, so the unresolved-placeholder notice
  reports it. A project that only sets `project: {name, description}` no longer ships
  `{{PROJECT_DESCRIPTION}}` into `CLAUDE.md`/`AGENTS.md`, and `{{AGENT_META_REPO}}` (27× across a
  9-provider sync) no longer leaks into the `meta-feedback`/`agent-meta-scout`/`documenter` output.
- **`handoff.advisory: true` as a data marker (#1031)**: the eight literature-anchored review roles
  (`memory-architect`, `context-engineer`, `red-team-agent`, `secrets-manager`, `chaos-engineer`,
  `reproducible-builds-engineer`, `ux-researcher`, `privacy-compliance-officer`) declare it in
  `config/role-defaults.yaml`, and `consistency/handoff_contracts` skips `output-not-consumed` only for
  a handoff carrying that flag instead of an allowlist of role names in code. Only an exact `True`
  counts — any other value leaves the check sharp — and the `target_roles` existence check still
  applies to every producer.
- **Hermetic local CI runner (#945, PR #1054)**: `scripts/ci-local.sh` mirrors the CI test job in an
  isolated `.tmp/ci-venv` with `PYTHONNOUSERSITE=1` and the same flags as
  `.github/workflows/orchestration-test.yml` — `smoke` runs `sync.py --validate`, `full` adds
  `pytest -n 2 --dist loadfile`. `tests/README.md` documents the hermetic local run.
- **CI workflow hardening (#945)**: each workflow now gates itself instead of sharing a global `paths`
  trigger filter, workflow jobs declare explicit `permissions` with `persist-credentials: false`, and
  a weekly OpenSSF Scorecard workflow plus a Dependabot config for pip and GitHub Actions were added.

### Fixed
- **No false `--check` drift when the compact bootstrap form is already on disk**: the hard-cap
  fallback recomposed the compact block and logged an `UPDATE` even when it was byte-identical to
  the file, so `sync.py --check` reported one file out of sync and exited 1 for a shared context
  file that exceeds a reader cap in its full form only. The final content is now compared again and
  reported as a skip.
- Preserve `AGENTS.md` user notes in `## Eigene Notizen` across footer rebuilds (#1027)
- **`dod-push-check` 2.1.6 (#1033)**: the protected-branch list in the push-block message is
  de-duplicated — a configured `GIT_MAIN_BRANCH` of `main`/`master` no longer appears twice.
- **Runtime-reader registry evidence re-anchored (#1033 follow-up)**: the `dod-push-check` evidence
  lines in `config/runtime-config-readers.yaml` moved with the 2.1.6 edit —
  `variables.TEST_COMMAND` `:1095` → `:1101`, `variables.TEST_TIMEOUT` `:1142` → `:1148`;
  `variables.GIT_MAIN_BRANCH` (`:224`) is unchanged.
- **Doctor detectors never pick up dotfiles (#1034)**: `is_dotfile` is now the single exclusion
  applied by both `_files_in` and `_glob_matches`, so managed-block manifests such as
  `.agent-meta-managed*` in a rules dir (e.g. `.github/instructions`) are no longer reported as
  rule files. Only the file name is checked, so provider artifact (dot-)directories stay
  traversable and an explicit `path`/`path_template` target stays unfiltered by design.
- **Created hooks are LF-deterministic (#961)**: `--create-hook` now writes through
  `write_atomic` instead of `write_text`, which translated `\n` to `os.linesep` and landed
  created hooks as CRLF on Windows, failing at runtime with `$'\r': command not found`.
  `write_atomic` opens with `newline="\n"` and creates the parent directory itself, so a
  created hook is byte-identical to the sync path; two tests in
  `tests/test_newline_normalization.py` pin the LF write and the dry-run no-op.
- **`dod-push-check` 2.1.7 (#949, #953, #954)**: the git-push flag/short-cluster walk and the
  protected-branch set are built once in `lib/hook_common.sh` (`hook_push_arg_parser_py`,
  `hook_protected_branches`) instead of twice — tag-only check vs. destination check and classifier
  vs. block message now share the identical positionals and can no longer drift apart (#949). The
  shared walk consumes `--recurse-submodules`' separately passed value, closing the bypass where the
  space form (`git push --recurse-submodules on-demand origin …`) reached the submodule check with
  `on-demand` read as the remote and was allowed while the `=` form was blocked (#953). The
  security-critical reads fail closed: an unreadable `git config` blocks on **every** path, the
  tag-only shortcut included — it used to inspect the config verdict *before* the config was read,
  so `git push --tags origin` exited 0 while the same command with a readable
  `remote.origin.push=refs/tags/v1.0.0:refs/heads/main` was blocked — and a `python3` on `PATH` that
  exits non-zero or prints garbage is rejected instead of trusted (#954).
- **`hook_common.sh` 1.1.0 (#949, #954)**: adds `hook_protected_branches` (one de-duplicated
  protected-branch list, used by both the classifier's set and the block message) and
  `hook_push_arg_parser_py` (the single git-push argument walk). `hook_json_usable` now carries its
  probe sentinel in the payload and falls back to a **distinct** value, so an interpreter that exits
  non-zero without output — or is missing — reads as unusable; the old probe compared the result
  against its own fallback default, so a broken shim looked usable and the block came from the
  payload check with a misleading message instead of the interpreter check.
- **`hook_common.sh` 1.4.0 (#943, #944)**: adds `hook_shell_scan_py` — one
  quote/heredoc/ANSI-C-aware statement splitter plus the **linear-time fork-bomb detector** shared by
  both fail-closed guards — and `hook_shell_resolver_py`, the single command-word resolver (wrapper
  grammar with positional arity, a transparent `--`, one-line and split `case … in` arms, function
  bodies, subshells/groups and leading keywords) that replaces the per-hook copy. The splitter keeps
  its quote state in sync for ANSI-C (`$'...'`) and locale (`$"..."`) quoting (F1), over-scans a
  heredoc whose delimiter it cannot resolve instead of letting it hide the rest of the command (F2),
  and cuts a trailing `#` comment from the cleaned code as well as from the statement stream (F4).
  `hook_is_meta_submodule_dir` makes the project-root walk-up skip a nested `.agent-meta` (or
  `external/agent-meta`) checkout's own `.meta-config/` in favour of the enclosing project, keeping it
  as the fallback when nothing encloses it (#943 (l)).
- **`orchestrator-guard-impl.sh` 1.9.2 (#943, #944)**: the git classification runs on the shared
  splitter/resolver instead of raw regexes, so quoted or heredoc text is no longer cut into false
  statements, `case … in …) git push --force;; esac` arms and inline function bodies
  (`f(){ git push --force; }; f`) are classified, a lone `--` is transparent after a wrapper's own
  options and positional prefix as well as directly before the command word (`timeout 5 -- git push
  --force` no longer stops at the marker, F-NEW-1), and known wrappers (sudo/env/timeout/flock/
  setsid/watch/strace/chroot/busybox/…) are unwrapped explicitly with their positional arity. A scan
  failure — interpreter crash or malformed classifier output — now fails **closed** with exit 2
  instead of the previous `|| echo "none narrow none"` allow-on-death fallback (#943 (k)). The
  residual gaps stay deliberate and documented in the header (convention boundary, #592): command
  substitution/backticks, `eval`, `bash -c`/`sh -c`, `env -S`, `xargs … sh -c`, alias or variable
  indirection (`g=git; $g push`), unknown wrappers (firejail/unshare/nsenter, …), and destructive
  commands fed through stdin other than the inspected `git update-ref --stdin` delete lines.
- **`repo-containment-impl.sh` 1.5.0 (#943, #944)**: the write-target detector takes its command word
  from the shared `hook_shell_resolver_py` — the same walk orchestrator-guard uses — so
  `timeout 5 -- touch /outside`, `flock -w 5 /x -- …`, `chroot /x -- …`, `case` arms, function
  bodies, `( … )` groups and `if`/`for`/`while` bodies resolve to a target instead of being allowed.
  Statements split on the shared quote/heredoc-aware splitter, and in-place (`perl -pi`,
  `sed -Ei`/`-ni` clusters) and destination (`cp -t DIR`, trailing flags no longer mistaken for the
  destination) spellings are recognised (#944 SR-B-19). A crashing detector now fails **closed** (it
  used to end in `|| true`, silently allowing), and the jail root prefers an anchor that does not come
  from the payload — `$CLAUDE_PROJECT_DIR` carrying `.meta-config/`, then the deployment layout's
  `<root>/.claude/hooks/` — instead of promoting an out-of-project or forged payload `cwd` to root
  (#944 SR-B-18); a nested `.agent-meta` submodule's `.meta-config/` is skipped in favour of the
  enclosing project.
- **Deployed hook set and render hashes re-baselined (#943, #944)**: the three hardened hooks were
  redeployed to `.agents/hooks/` — `hook_common` 1.4.0, `orchestrator-guard-impl` 1.9.2,
  `repo-containment-impl` 1.5.0 — with the six `generated-file-hashes.json` / AC-T4 baseline entries
  patched individually, and the AC-T4 digest recomputed from the fixture bytes and re-pinned in
  `tests/test_opencode_v2_surface.py`.
- **`dod-push-check` regression tests (#949, #951, #953, #954)**: one flag walk / one
  protected-list builder are asserted, plus the fail-closed path for an outdated deployed lib
  (#949); the hook tests are hermetic against a caller's `AGENT_META_*` environment, and
  `GIT_MAIN_BRANCH` from `.meta-config/project.yaml`, `-C <other>` as a foreign repository and a
  tag/branch name collision are covered (#951); the `--recurse-submodules` space form is pinned
  against a real submodule (#953); the `git config`, `for-each-ref` and interpreter fail-closed
  paths are pinned, including the tag-only variant that used to read the config verdict before the
  read (#954).
- **#948, #950, #952 re-checked — already fixed in 2.1.3–2.1.5**: the bug session re-reproduced the
  unquoted word-start `#` comment, the `xargs … git push` / `{}` placeholder and the
  `cd`-into-another-repository reports against the 2.1.5 classifier; all three were closed there.
  No code change — the existing regression tests keep them closed.
- **Strict-default grace holds on every read path (#1006 D2b)**: the runtime-gate readers
  (`isolation._opencode_runtime_gate_entries`, `opencode_runtime_gate_wanted`) now hand the
  framework root to the shared three-tier resolver, so they apply the same version-driven grace as
  the writer instead of reporting "gate wanted" while the deny was suppressed. A missing or
  non-UTF-8 `VERSION` counts as *inside* the window — announced, never silently hardened — so only
  a readable version that proves the window has passed flips the implicit strict default.
- **Runtime gate is rolled back before a provider is removed (#1020)**: `remove_provider_dir` — the
  legacy-cleanup and provider-deactivation path — now calls
  `isolation.rollback_opencode_runtime_gate` *before* the provider root disappears, because that
  directory carries the state file recording the managed keys. It takes back the v1
  `permission.edit/bash["**"]` deny (recorded prior restored), the v2 `permissions[]` deny triples,
  and `default_agent` (recorded prior restored); the provider-removal paths additionally take back
  the recorded provider-isolation globs. The helper is tier- and strict-independent — keyed on
  `gate_state_present` rather than the resolved tier — and ownership-guarded via
  `owns_gate_surface` (the resolved `settings_file`/`mcp-config.committed-file` data, never a
  provider-name literal), so deactivating e.g. Claude can never take back Opencode's gate. A state
  file left with nothing but the provenance marker is pruned.
- **One `repo-containment.no-hook-support` finding per project (#1036)**: the per-provider warnings
  are aggregated into a single project-wide WARNING that names every affected provider and its
  reason — a default project with seven hook-less providers emits one finding instead of seven.
  Detection, severity and the finding id are unchanged. In the same pass,
  `check_orchestrator_strict_hook_support` no longer returns early for a config without an
  `orchestrator` block: `{}` is the valid implicit-strict default, so the hard default is announced
  per provider once the D2b grace window has passed; only a malformed (non-mapping) block is skipped.
- **Undefined placeholders warn until 2.1.0 and abort afterwards (#983)**: an unresolved placeholder
  now warns and names the future `SyncError` verbatim while `_UNRESOLVED_PLACEHOLDER_GRACE_UNTIL`
  (2.1.0) lies in the future, and raises exactly that error once it has passed. Both substitution
  engines share one helper, so the notice and the error text cannot drift apart, and a missing or
  non-UTF-8 `VERSION` counts as inside the window. The decision applies only to tokens that survive
  conditional-block stripping: a token in an inactive `{{#if}}`/`{{#unless}}` branch (e.g.
  `{{PIPELINE_DETAILS_DIR}}` in the inactive `ORCH_MODE_MAIN_CHAT` branch) neither warns nor aborts,
  which is what keeps agent-meta's own sync from aborting at the flip.
- **Reference template documents placeholders instead of shipping them (#983)**: `TECH_STACK`,
  `AGENT_RULES` and `EXTERNAL_DOCS_LANGUAGE` are escaped (`{{%VAR%}}`, rendering literally) in the
  non-deployable `agents/1-generic/_reference-agent.md`, and `TECH_STACK` became a derived builder
  variable — the `_UNKNOWN_TEMPLATE_RATCHET` set in `consistency/placeholders` is now empty.
- **`instruction-soft-cap-chars` retired, not fixed (#1035)**: the entry is removed from
  `config/known-issues.yaml`, leaving a rationale comment in its place. `context_soft_cap_chars` is a
  code-review visibility heuristic from an unverified audit quote, not a provider limit — the enforced
  gate content ends inside that window — and a consumer edit is overwritten on the next sync, so the
  warning was unactionable.
- **`ac01-baseline` AC-T4 digest re-pinned (#983, #1037)**: the 36-entry rebaseline (the nine copied
  `.meta-config/project.yaml` fixtures plus `agent-meta-scout`/`documenter`/`meta-feedback` × 9
  providers, 0 added/removed) moves the fixture tree, so the AC-T4 digest in
  `tests/test_opencode_v2_surface.py` was recomputed from the fixture bytes before re-pinning.
  `AC01_EXCEPTIONS` is not extended and `slimming-golden`/`compact-golden` are unchanged.
- **`hook_common.sh` 1.5.0 / `orchestrator-guard-impl.sh` 1.9.3 (#943 follow-up)**: the fork-bomb scan
  in `hook_shell_scan_py` now reads a function name exactly at any length — the 64-character cap is
  gone — and **fails closed** when a body has no unquoted `}` in its first 512 characters: the
  candidate is blocked instead of being skipped. That is the deliberate false-alarm class: a long
  inline function body (more than 512 characters before its closing `}`) is now blocked and needs an
  explicit user approval, where it used to pass silently. The destructive block message names the
  limit and states that the block is fail-closed. Known gap, documented in
  `rules/1-generic/branch-guard.md` (`Bekannte Grenzen`, item 5): the body still ends at the first
  unquoted `}` without brace nesting, so a bomb with `${…}` or `{ …; }` before its self-call is not
  detected.
- **`hook_common.sh` 1.6.0 (#1055, PR #1067)**: `hook_known_tool_name` now knows `Agent` and
  `SendMessage`. `Agent` replaced `Task` in the harness, so the closed allow-list classified the
  delegation tool as unknown and blocked **every** delegation; `SendMessage` (the Tier-A progress
  push) was blocked for the same reason. `EnterWorktree`/`ExitWorktree` stay deliberately blocked
  (`no-worktree-isolation`), and raw provider-native names stay out for the adapter reason already
  documented. The accept/reject tests and `generated-file-hashes.json` were extended with the bump.
- **Managed hook indices are LF and owner-only (#961)**: the `.agent-meta-managed` indices written by
  `sync_hooks`, `sync_release_gates` and `sync_hook_lib` now go through `write_atomic` instead of
  `write_text`, which translated `\n` to `os.linesep` — so a Windows sync can no longer land CRLF
  indices — and the files are now created with mode `0600` instead of the umask default. The
  surrounding conditions (`not dry_run`, the empty index left after a revocation) are unchanged;
  `tests/test_newline_normalization.py` pins the write path.
- **Host-header rejection and the wildcard-bind hint name the allowlist escape hatch (#897)**: the
  `SecurityError` raised for a rejected `Host` header and the startup warning emitted when the Admin
  UI binds a wildcard address now both point at `--allowed-hosts <host>` /
  `admin-ui.allowed-hosts` and add *include loopback names if needed*. Behaviour is unchanged — the
  message only names the escape hatch.
- **`--allowed-hosts` documentation states the replace semantics (#897)**: the CLI help, the
  remote-access how-to and the `admin-ui.allowed-hosts` schema description now say that the
  configured list **replaces** the default loopback set instead of extending it, with the same
  *include loopback names if needed* note; the schema describes hosts (the server port is appended),
  not `host:port`.
- **zcode ZC-1 recorded as wontfix (#856)**: `docs/providers/zcode.md` now documents the workspace
  agent auto-load limitation as deliberate — agent-meta does not write to `~/.zcode/agents` because
  that is outside the project root and would violate repo containment, and the `AGENTS.md` bootstrap
  is the supported path. ZC-2 (commands capability under-claim) was fixed in #807.

## [2.0.0-beta.4] - 2026-10-26

### Added
- **Eight literature-anchored review roles (IC-28)**: `memory-architect`, `context-engineer`,
  `red-team-agent`, `secrets-manager`, `chaos-engineer`, `reproducible-builds-engineer`,
  `ux-researcher`, `privacy-compliance-officer`. All read-only (no `Write`/`Edit`/`Agent`), all
  name-only addressable (no keyword rule, `orchestrator_only: true`), each with its own
  output-contract id and handoff targets. Registered across schema enum, addressability pins,
  standalone export, eight scenarios and the README role table.
- **Literature-anchored evidence gates for eight roles (#1013)**: `git` gains a staged-content gate
  (secrets/credentials/cloud keys, `.gitignore` coverage, abort on a hit, an already-pushed
  credential is treated as compromised), `security-auditor` composes LOW/MEDIUM findings into
  `CHAIN-n` attack chains, `database-reviewer` gains rule DB-08 (NULL/three-valued logic),
  `tester` forbids production data, PII and secrets in test fixtures, `accessibility-specialist`
  makes the WCAG 2.2 delta auditable, `se-senior-developer` gains security rules for
  security-critical SE leaves, `performance-optimizer` requires a benchmark protocol before
  optimizing, and `incident-responder` preserves volatile evidence before stabilizing. Each touched
  template got a minor version bump; `config/review-rules/database.yaml` gained DB-08 and the
  `hacs-tester` override pin was bumped.
- **Tmp-sink injection (`SPEC-tmp-sink-injection`, spec Rev. 3)**: system temp literals in
  shipped framework text are replaced by the configured sink (`{{TMP_SINK_PATH}}` /
  `{{TMP_SINK_ABS_PATH}}`), and the pytest basetemp as well as the child-process environment are
  derived from `repo_containment.tmp-sink.system-temp-exception`. The suite command renders the
  basetemp as `{{PYTEST_BASETEMP}}` instead of a machine path. A new `temp-literal.*`
  consistency family (WARNING) reports remaining literals in the scanned framework text, and the
  `tmp-sink` config keys (`system-temp-exception`, `toolchain-caches` opt-in) are documented in
  the example config.

### Changed
- **Source boilerplate de-duplicated render-neutrally (IC-31 ratchet)**: the verbatim
  `**Worker role:** Worker, not router ...` line, the `- Worker role: never delegate ...` bullet and
  the `**User proxy:** ... Confirmations come through the caller.` line (shared by the eight
  literature roles plus `meta-doctor`/`meta-optimizer`) are replaced by the snippet blocks
  `{{WORKER_ROLE_ROUTER_BLOCK}}`, `{{WORKER_ROLE_BULLET_BLOCK}}` and `{{USER_PROXY_CALLER_BLOCK}}`
  (`snippets/agents/{worker-role-router,worker-role-bullet,user-proxy-caller}.md`; registered in
  `consistency/placeholders.py`, resolved in `standalone.py`). The wording variants cannot be
  normalised onto the canonical `WORKER_ROLE_BLOCK`/`USER_PROXY_BLOCK` without changing the render,
  so each variant stays its own snippet. Rendered output is byte-identical (AC-01 harness green, no
  rebaseline, no version bumps because the frontmatter `version` is part of the render). Ratchet:
  19 distinct / 189 occurrences -> 16 / 165 (ceilings unchanged at 16/165).

## [2.0.0-beta.3] - 2026-10-23

### Added
- **Opencode v2 surface (opt-in, #1007, `VERDICT-C3: GO`)**: five new
  `provider-options.Opencode` keys that only take effect with `surface-version: v2` —
  `experimental-subagent-depth` (writes `experimental.subagent_depth`; default is the capability
  `required_depth`), `experimental-todo` (writes `experimental.todo`), `providers` (one entry per
  provider ID, passthrough in the documented inner form `settings.baseURL` + `env`),
  `model-variants` (role → variant, appended to the model ID as `#variant`) and `cli` (content of
  `cli.json`). A v2 option in a v1 project writes nothing and warns
  `opencode-v2-option-ignored`. `experimental-subagent-depth`, `experimental-todo`, `providers`
  and the `cli.json` file/format are **DOKU**-backed by the C0 spike — documented in v2, not
  measured in this environment; `system` (body instead of a frontmatter field), `variant` and the
  `permissions[]` evaluation are VERIFIED.
- **Managed merge for `opencode.json` (v2)**: agent-meta owns only its own paths
  (`experimental.subagent_depth`, `experimental.todo`, `providers.<id>`, the gate triples in
  `permissions[]`, `mcp.servers.<name>`) and records `{value, prior, prior_absent}` per path in
  `.opencode/agent-meta-state.json` (namespaces `opencode-v2-keys`, `opencode-v2-permissions`,
  `opencode-v2-mcp`). User keys (`$schema`, `model`, `plugins`, `instructions`, foreign MCP
  servers, user `permissions[]` entries) survive a sync unchanged; a diverging user value is kept
  with a WARNING instead of being overwritten, and a v2 → v1 switch restores the prior or removes
  the key.
- **Native `permissions[]` gate with the surface-wide rollback (v2, C1)**: the closed-world
  builder emits exactly one entry per action (`edit`, `shell`, `subagent`; `allow` when the tool is
  mapped, otherwise `deny`), so a read-only role inherits no write access. The managed `*` deny
  triple is appended to the **end** of `permissions[]` (last match wins, spike Q3) and the rollback
  identifies it by its exact value instead of a list index. When the gate stops being effective
  (surface or tier switch), the triples are removed again **surface-wide**, even when the Spec-A
  writer never ran.
- **MCP v2 connection fields (C2, DOKU)**: `mcp.servers.<name>` accepts `timeout` (`startup`
  alongside `catalog`/`execution`, milliseconds), `oauth` (`client_id`, `client_secret`, `scope`)
  and `disabled`; the v2 entry carries no `enabled`. Every server name from the active catalog
  becomes a managed path, foreign servers stay untouched. All three fields are documented in v2
  but were not probed here; `oauth` deliberately supports only the three named keys and reports
  the other documented keys (`callback_port`, `redirect_uri`, `auth_server_metadata_url`,
  `oauth: false`) as a visible finding instead of guessing.
- **`cli.json` as a managed file (D2, DOKU)**: created only on v2 and only when
  `provider-options.Opencode.cli` is set; the writer passes the user's top-level keys through
  generically and manages them per key, so a v2 → v1 switch rolls the file back. `tui.json` is
  never created, changed or deleted. Documented is only the top-level key `plugins`; `theme` and
  `autoupdate` are not documented and are not claimed as supported.
- **Native v2 agent frontmatter (D1/D3)**: generated agents carry the v2 shape `permissions[]`
  (closed-world, as above), `mode`, `model` with the `#variant` suffix and the `system` body
  instead of the v1 `permission` map; the primary role receives an `edit: deny` (with the
  configured `opencode_primary_edit_allow` path allows, here `.tmp/**` and `.meta-viz/**`) while
  the gate is active. v1 artifacts stay byte-identical.
- **Scenario 79** (`tests/scenarios/asserts/79-opencode-v2-full-surface.sh`): asserts the full v2 surface
  end to end, together with the v1 ↔ v2 lab diff and the v2 → v1 switch rollback in
  `tests/test_opencode_v2_surface.py`; scenario 69 keeps guarding the v2 config keys.
- **C0 spike result**: `VERDICT-C3: GO` (the v2 plugin mechanism is real, probed on v2.1.3) and
  `VERDICT-FIELDS: AMEND`, because `agents.title.model` could not be verified — the follow-up
  Amendment B1 drops `small-model`/AC-B9 instead of inventing a replacement key.

### Changed
- **v2 settings carry `experimental.subagent_depth` instead of the top-level `subagent_depth`**
  (IC-15 no. 16 amended): the v2 parser discards the dead top-level key, so the init transform only
  removes it while the managed-key merge is the single writer of the `experimental` value
  (Amendment B2 — a fresh project takes merge row 1 instead of adopting an untracked value).
- **Gate permissions are rolled back surface-wide**: leaving the v2 surface or losing the gate
  tier removes the managed `permissions[]` triples independent of position (by exact triple, not by
  index) and clears their state, so a returned v1 document does not keep v2-only triples.
- **`opencode.jsonc` removed from the repo root**: the C0 evidence
  (`ERGEBNIS: JSONC-TRAEGT-NICHTS-BEI`) showed the file carries nothing but comments and a
  `$schema` already present in `opencode.json`, while a content-bearing JSONC would partly shadow
  the managed JSON. Only this repo removes the file; consumer projects keep theirs.
- **New warning `opencode-config-duplicate`**: a `.jsonc` twin next to a provider's resolved
  `settings_file` is reported by `consistency-check.py` (WARNING, rc 1 only with `--strict`).
- **The v2 runtime-gate plugin runs behind `VERDICT-C3: GO` — observe-only**: the generated
  `.opencode/plugins/agent-meta-runtime-gate.js` annotates proposed tool calls and never blocks
  one; enforcement stays with the `permissions[]` deny (`MODE=enforce` remains locked until P6).
- **Accepted limit (Amendment B4)**: on tier `plugin` the `default_agent` managed merge does not
  run — `settings-init` writes the value once, a deleted value is not restored, a diverging user
  value raises no warning and a vanished `primary-role` does not revoke it; the protection then
  rests on the agent-level `edit: deny` and the `permissions[]` triples.

### Fixed
- **Opencode entry point (#1006)**: the orchestrator is now generated as `mode: primary` and
  `default_agent` is written to an existing `opencode.json` (managed merge with own state key and
  rollback) on surface v1 as well, so the strict permission-tier gate no longer locks the main chat
  out of every agent. The edit/bash deny is only written when an explicit `primary-role` is
  generated (otherwise a warning); the primary orchestrator no longer emits `edit: allow` while the
  gate is active (writes limited to `.tmp/**` and `.meta-viz/**`). A user-set, different
  `default_agent` is never overwritten (warning only; under strict the gate still applies, so set
  `default_agent` to `orchestrator`). Providers without an explicit `primary-role` (Mammouth) stay
  byte-identical. For non-strict projects the generated orchestrator carries `bash: deny` (from
  `opencode_deny_critical`), so the main chat must delegate shell work.
  **Behavior change for all Opencode projects (strict or not):** the default agent is now
  `orchestrator` instead of `build`, and `@orchestrator` no longer invokes it (it is a primary agent;
  switch via Tab/default).

## [2.0.0-beta.2] - 2026-10-20

### Added
- **Opt-in context profiles (`context-profile`, UNVERIFIED)**: `context-profile: full|compact` —
  default `full` — plus a per-provider `provider-overrides.<Provider>.context-profile` resolve the
  effective profile per provider (precedence: explicit `context_file.mode` > provider override >
  global key > default; `compact` implies `context_file.mode: compact` only while the mode is
  unset) and inject `CONTEXT_PROFILE`/`CONTEXT_PROFILE_COMPACT` into the renders. The switch is
  **opt-in and unverified**: the role-routing eval that would evidence AC-25 has not run (its
  `full` baseline, AC-02, was skipped by the user — 0f.3, `SKIPPED-BY-USER`; the proof is planned
  in package 2f). A sync with `compact` therefore logs INFO `context-profile.unverified` per
  compact provider; a context file shared by several active providers renders `full` and a
  requested `compact` is downgraded with one WARN `context-profile.shared-file-downgrade` per
  file (ADR-5). No default flips to `compact`: a missing key or `full` keeps every render
  byte-identical (AC-35).
- **`compact` render densification (IC-04…IC-08, package 2b, UNVERIFIED)**: with
  `context-profile: compact` the renders carry the compact routing lines (IC-04; a keyword with
  `;` or `|` raises a `SyncError`), compacted orchestrator sections (IC-05), a compact gate card
  plus name-only agent list in the entry file (IC-06), the REFERENCE sections of the four generic
  rules (`a2a-delegation-gates`, `branch-guard`, `submodule-protection`, `security-paved-roads`,
  IC-07) moved to the skills channel as `<skills_dir>/<rule>/SKILL.md` — without that channel the
  full text stays embedded (invariant §4.3) — and CLAUDE.md notes as HTML comments (IC-08). The
  classification is recorded in `docs/guides/context-block-inventory.md`. The profile stays
  **opt-in and unverified**: the deterministic parts (AC-24) are asserted hermetically, the
  role-routing proof (AC-25) is planned in package 2f, a `compact` sync logs INFO
  `context-profile.unverified` (AC-86), and no default flips to `compact`.
- **`compact` anchors, budgets report and provider matrix (package 2c, UNVERIFIED)**: the anchor
  registry `config/context-anchors.yaml` declares the `all-profiles`/`compact-only` surfaces per
  provider × profile × artifact kind (IC-12/QG-3), and `sync.py --context-report
  --profile full|compact|both` renders the opt-in profile into a work directory below the tmp-sink
  (via `resolve_work_dir`, IC-34) — injecting `context-profile: compact` into the work-dir *copy*
  of `project.yaml` only, never the project config — and reports the `full` ↔ `compact` delta. Every
  `compact`/`both` report carries the machine-readable `targets_note`: the AC-26 size targets are
  ESTIMATES (Spec section 11), not measurements; the measured `compact` sizes are pinned as
  regression ceilings (`COMPACT_BUDGET_CEILINGS`) while `COMPACT_BUDGET_TARGETS` records the AC-26
  targets as data (test pins plus the capability config keys `Codex.context_hard_cap_bytes: 32768`
  and `Copilot.context_soft_cap_chars: 4000`). The provider matrix (QG-6) covers 9 providers ×
  2 profiles and `sync.py --check` stays green after a `compact` sync (idempotent, QG-2 anchors and
  pointers intact). The profile stays **opt-in and unverified** (IC-36): the role-routing proof
  (AC-25) is planned in package 2f, a `compact` sync logs INFO `context-profile.unverified`, and no
  default flips to `compact`. The measured sizes currently miss several AC-26 targets (documented
  deviation, to be resolved by a later spec revision per AC-26).
- **Config optimizer runner (`sync.py --optimize-config`, package 2d, IC-24/IC-25)**: read-only
  removal candidates for `.meta-config/project.yaml` plus an L0 losslessness proof. A sentinel render
  (every text value under `variables:` wrapped in `QZ<NAME>QZ…ZQ<NAME>ZQ`) measures the per-variable
  fan-out (occurrences, files, injected bytes, per provider; conditional variables are never wrapped
  and get `occurrences: null`/`conditional: true`), and the proof renders the config verbatim and
  again without the deterministic candidates and compares both trees — the L0 comparison set includes
  the render-derived sidecars `.meta-config/auto-commit-allowlist.json`,
  `.meta-config/generated-file-hashes.json` and `.meta-config/context-hashes.json` (a sidecar missing
  from the render fails the proof; their hashes are recorded before/after). Conditional variables
  (`{{#if X}}`/`{{#unless X}}` usage or the render's conditional list) are never sentinel-wrapped and
  appear in `fan_out` with `occurrences: null`/`files: null`/`conditional: true` and zeroed
  `per_provider`. Output (`proposal.json`, `proposal.diff`, `proof.json`, mode `0600`) goes exclusively
  below `<tmp-sink>/meta-optimizer/<ts>/` via `resolve_work_dir`; the sentinel render and both proof
  renders live in `<run_id>[-before|-after]/work/` and are removed before the command returns, so no
  unredacted config copy and no credential byte sequence survives under the sink. There is no
  system-temp use and nothing is written outside the sink. Credential paths (IC-35 `credentials`) are
  excluded completely (no candidate, no hint, no `FanOutEntry`, redacted diff context; AC-89) and a
  missing/invalid registry is a hard error (`meta-optimizer.credential-registry-invalid`);
  `--include-semantic` adds hint-only kinds (`duplicate-value`, `relocate-*`, `semantic-merge`, never
  applicable, filtered out without the flag); exit 0 (also with candidates), 1 on
  `meta-optimizer.proof-failed`, 2 on `tmp-sink.disabled`, `meta-optimizer.render-failed`,
  `meta-optimizer.out-write-failed`, `optimize-config.out-outside-tmp-sink` or `--fill-defaults`
  (`meta-optimizer.lossy-flag`). The applier (`--apply-config-patch`) follows in package 2d.3.
- **Remove-only config patch applier (`sync.py --apply-config-patch`, package 2d.3, IC-24/AC-80)**:
  the only write-capable optimizer mode. It reads **only** `project_yaml_sha256`, the candidate IDs,
  `agent_meta_version` and `generator_options` from the `proposal.json` and recomputes the candidates
  itself; the file hunks are reconciled against the recomputed (redacted) ones (a hunk that inserts a
  line is `meta-optimizer.not-remove-only`, a differing hunk is `rejected: hunk-mismatch`). `--accept`
  is mandatory (no implicit application), `--accept-runtime` confirms `confirm-runtime` candidates
  (`rejected: needs-runtime-confirmation` otherwise), hint IDs are `rejected: not-applicable` and
  unreproducible IDs are `rejected: not-reproducible`. `--dry-run` writes only
  `<tmp-sink>/meta-optimizer/<ts>/preview.json` (mode `0600`) and never touches the config; an
  application requires `--preview FILE` and is bound to it (ID sets, hash, version and recomputed
  hunks, else `meta-optimizer.preview-mismatch`, AC-90). All-or-nothing: rejections, a failed L0 proof
  (`meta-optimizer.proof-failed`), `meta-optimizer.version-mismatch`, `meta-optimizer.stale-proposal`
  (also re-checked immediately before `os.replace`, TOCTOU) or `meta-optimizer.cross-device` (sink on a
  different filesystem) leave the config untouched. On success the config is replaced atomically from a
  scratch file inside the run dir and the sink keeps `applied.json` (`approval_source: "relayed"`,
  `accept_ids`, `accept_runtime_ids`, `rejected`, both hashes, `preview_sha256`, `generator_options`,
  `timestamp`, `backup_redacted_keys` — key *names* only) and a `project.yaml.bak` whose credential
  values are replaced by the deterministic redaction marker (both `0600`, AC-89). Comments and key
  order survive (remove-only, `analyze_roundtrip`, AC-56); exit 0 all applied, 1 any rejection/global
  mismatch (nothing written), 2 usage/`tmp-sink.disabled`/render/write errors/`--fill-defaults` in the
  same invocation (`meta-optimizer.lossy-flag`). No system temp use
  (AC-94) and no render scratch survives (the applier's recomputation owns and removes its scratch,
  review N2).
- **`meta-optimizer` role registered (IC-28/AC-23/AC-59)**: the read-only config-optimizer role
  introduced in package 2e.1 is now registered across the framework: `meta-optimizer` is in the
  auto-generated `roles` enum of `config/project-config.schema.json`, in the pinned
  addressability distribution (94 roles: 88 keyword, 5 name-only, 1 excluded) with its
  `name_only` reason, in the AC-01 baseline hashes (9 per-provider artifacts plus the
  orchestrator/`AGENTS.md`/copilot-instructions/managed-list/hash rows), in the standalone export
  (`standalone/agents/meta-optimizer.md`) and in scenario `78-meta-optimizer-role`. The AC-01
  exception regex now also covers the Copilot two-suffix form `meta-optimizer.agent.md`. No
  default render behavior changes for existing roles.

### Changed
- **Optimizer chain documented and scenario 78 completed (package 2e.6, AC-59/AC-79/AC-91)**: scenario
  `78-meta-optimizer-role` asserts every provider render of `meta-optimizer` (exact read-only tool set
  `Read`/`Glob`/`Grep`/`TodoWrite`, no `Bash`/`Write`/`Edit`/`Agent`, Opencode `edit: deny`, no `model:` in the
  source template, resolved placeholders, no keyword rule in `routing.rules`), the literal `ARTIFACTS: none`
  contract, warnings taken verbatim, the literal hint label and the absence of any execution channel.
  `docs/api/cli-reference.md` documents both `--optimize-config` and `--apply-config-patch` (incl.
  `--accept`/`--accept-runtime`/`--preview`/`--dry-run`) with their exit codes, and the new-role practice notes
  plus the setup guide/README describe the Analyse → Vorschau → Anwendung chain.
- **Routing keywords come from a single source (IC-30)**: the orchestrator/rule routing keywords
  are read from one registry instead of being duplicated across templates and `role-defaults.yaml`,
  so a keyword rendered for dispatch can no longer drift out of sync with the source of truth.
- **Reflection overrides come from the consumer config (IC-15 Nr. 17, AC-51)**: `config.py` reads
  `reflection-pairs.overrides` from the CONSUMER `project.yaml` handed to `build_variables`, via the
  now dict-aware `reflection.load_project_overrides(config)` — instead of re-implementing the lookup
  inline. This keeps agent-meta's own tracked `MAX_ITERATIONS` from leaking into projects without a
  `reflection-pairs` block.
- **Adapter runtime captures remain UNVERIFIED (AC-15/AC-16/AC-17)**: the per-provider core/adapter
  render (native import syntax `@AGENTS.md`, pointer fallback, byte-identical idempotence) is asserted
  hermetically only — no Claude adapter runtime was captured here. The same holds for the runtime
  surfaces asserted in this phase (Task 1.25 Codex config/hard cap, IC-15 Nr. 5/6 Kimi/Mammouth
  dispatch): their evidence is UNVERIFIED without a live runtime of those harnesses.
- **Source boilerplate de-duplicated render-neutrally (IC-31, AC-72)**: the verbatim worker-role line
  (49 occurrences), the "Mandatory closing summary" line (67) and the "User proxy" line (20) in
  `agents/1-generic` / `agents/2-platform` are replaced by the new snippet blocks `{{WORKER_ROLE_BLOCK}}`,
  `{{CLOSING_SUMMARY_BLOCK}}` and `{{USER_PROXY_BLOCK}}` (`snippets/agents/worker-role.md`, `closing-summary.md`, `user-proxy.md`; registered in
  `consistency/placeholders.py`, resolved in `standalone.py`). The rendered output of all providers and the
  standalone export is byte-identical (AC-01 harness green, no rebaseline, no version bumps because the
  frontmatter `version` is part of the render). Template source: `agents/1-generic` 708376 -> 681588 bytes
  (-26788), `agents/2-platform` 81703 -> 81383 bytes (-320); line count unchanged (1:1 line swap);
  duplicated source lines (>= 40 chars in >= 5 files) 20 distinct / 319 occurrences -> 17 / 183, guarded by the
  new ratchet `tests/test_template_line_duplication.py`. `tests/test_contract_labels.py` now checks the
  snippet-resolved templates (`scripts.lib.standalone.resolve_block_snippets`, #552). The existing
  `{{ANTI_RECURSION_BLOCK}}` (German text) is not reused: it would change the render of the worker-role line.
- **EN/DE closing-summary twin unified on EN (IC-31, AC-72 exception)**: the German "Pflicht-Abschluss-Summary"
  line in 19 templates (`mammouth-expert`, `knowledge-*` x7, `se-*` x11; patch version bump each, override
  `agent-meta-mammouth-expert` re-pinned) now uses `{{CLOSING_SUMMARY_BLOCK}}` - the rendered text of these
  agents switches from German to English (deliberate render change). Rebaselined: AC-01 `hashes.json`
  (18 of 1102 hashes: the `mammouth-expert` artifacts of all providers + managed-file hashes; the other 18
  roles are not part of the provider matrix), 8 slimming goldens (`knowledge-*`, `mammouth-expert`), and the
  committed `standalone/agents/` export (19 files). Ratchet ceilings lowered to 16 lines / 164 occurrences.

### Fixed
- **Copilot reads its generated instruction files (IC-15 Nr. 3, F-17)**: Copilot's capability
  `rules_read_channels` is now `[path-scoped, skills]` (was `[skills]`) — the sync-generated
  `.github/instructions/<name>.instructions.md` files are read once they carry the required
  `applyTo`/`description` frontmatter. `rules._build_rule_frontmatter` detects an already-present key
  with a YAML-key-precise `^key:` match instead of a substring test, so a value or a longer key
  (`xapplyTo`) can no longer make a required key look present. The generated agent name is derived
  provider-agnostically from the artifact filename, not a provider literal. Runtime capture is
  UNVERIFIED (no Copilot runtime available here). Pinned by a positive `rules_read_channels` value in
  `tests/test_capability_keys_ic09.py`.
- **Continue rules get provider-native frontmatter; unresolved placeholders are never written
  (IC-15 Nr. 10, F-14)**: a generated Continue rule file carries the `alwaysApply`/`description`
  frontmatter Continue expects, and `context.omit_unresolved_placeholder_lines` drops any line whose
  project variable is unset instead of writing a literal `{{VAR}}`. Every discarded line is now
  recorded at debug level (F13) so an omitted directive stays diagnosable. A fully configured project
  renders byte-identically.
- **`--create-ext` / `--update-ext` never ship unresolved placeholders (IC-15 Nr. 19, F-14)**:
  `extensions.render_managed_block` routes its rendered block through the shared
  `context.omit_unresolved_placeholder_lines`, so a created/updated extension file contains no
  literal `{{VAR}}` for an unset project variable.
- **Gemini context surface is key-driven (IC-15 Nr. 8, F-07/F-16)**: the Gemini provider entry
  declares `context_filename_settings_key: context.fileName` so AGENTS.md is actually loaded, lists
  `retired_rules_dirs` for the never-read `.gemini/rules` (removed on re-sync through its managed
  indexes only) and gates the personal agent file on the `personal_agents_file` data key — a harness
  that does not read `AGENTS.personal.md` no longer gets it. No provider literal.
- **Read-only roles map to a read-only sandbox (IC-15, F-07)**: a role declaring the read-only
  enforcement capability now emits the provider's read-only sandbox/permission mode instead of the
  default writable surface. Capability-key driven — no provider literal.
- **`--deactivation-status` is read-only (Task 1.25 review)**: the mode reports deactivation state
  without mutating any context/settings file (no writes, no side effects).
- **`declared-surface-empty` only fires when content was expected (Task 1.24 review)**: the check is
  gated on the new `content_expected` predicate, so a surface that is empty by design (skills without
  lazy rules, MCP config without servers) no longer warns.
- **`context.rule-unreachable` is ERROR (Phase 1)**: with Copilot's `.github/instructions` files now
  read, no generated rule channel is unreachable any more, so the check emits its ERROR severity
  (report-only at sync end, `--doctor` exits 1).
- **Phase-1 consistency promotions (PR F)**: `templates.provider-literal` (a provider name literal
  left in a generic template) and `frontmatter.based-on-stale` (a platform override whose `based-on`
  version no longer matches its source) are now ERROR-level; the affected platform overrides were
  re-pinned to their current source versions so the default tree is clean.
- **Agent delegation table rendered as one valid table (IC-15 Nr. 11, AC-20, F-15)**: the
  `agents-table` partial no longer emits blank lines between rows (the full-mode layout was an
  invalid Markdown table with 66-68 blank lines) and the orchestrator no longer repeats a second
  `| Agent | Responsibility | Tier | Parallel |` header above the partial's
  `| Agent | Core Capabilities |` header (whose Tier/Parallel columns were never filled). The
  partial is dense in both context modes, so `context_file.mode` no longer changes the table.
  `orchestrator` 8.5.0 -> 8.5.1, partial 2.0.0 -> 2.1.0. AC-01 rebaselined (24 of 1007 hashes: the
  orchestrator artifact of all 9 providers, the 6 `AGENTS.md` Agent-Directory rows, and the 9
  `generated-file-hashes.json`) plus the orchestrator slimming golden and the `standalone/` export.
- **Mammouth subagent dispatch enabled (IC-15 Nr. 6, F-11)**: a Mammouth sync now emits the same
  OpenCode-native agent surface as Opencode — a lowercase `permission` map including `task`/`todowrite`
  and a set `mode` — instead of the previously inert Claude-cased `tools:` object (study 3.4:
  "Claude-Tool-Keys werden zu inerten Permission-Keys"), plus a `subagent_depth` derived from the
  capability `required_depth` via the data key `inject-subagent-depth` (no provider literal). The
  capability `subagent_dispatch` is corrected to `true` (the native `task` tool is verified at runtime).
  AC-01 rebaselined (63 of 1028 hashes: the 62 `.mammouth/agents/*.md` and the Mammouth
  generated-file-hashes). Runtime capture is UNVERIFIED (no Mammouth runtime available here).
- **Kimi orchestrator frontmatter corrected (IC-15 Nr. 5, F-10)**: a Kimi sync now emits the
  `subagents:` allow-list of the active delegatable roles (from the per-sync `ActiveSet`) on the
  orchestrator, maps `TodoWrite` -> `TodoList`, adds the `AgentSwarm` fan-out tool (capability
  `native_agent_tools`) and renames `hint` -> `whenToUse` on every agent. All data-driven through the
  KimiCode `agent-transform` block plus `subagent_allowlist_required` — no provider literal. AC-01
  rebaselined (63 of 1028 hashes: the 62 `.kimi-code/agents/*.md` and the KimiCode generated-file-hashes).
  Runtime capture is UNVERIFIED (no Kimi runtime available in this environment).
- **Codex dispatch depth, hard cap and `spawn_agent` syntax (IC-15 Nr. 4, F-04/F-09)**: a Codex sync now
  writes `.codex/config.toml` with a managed `[agents] max_depth` (gated on the capability keys
  `agent_config_format: toml` + `required_depth`, `scripts/lib/dispatch_depth.py`), so a spawned
  orchestrator child keeps its multi-agent tools. The rendered `spawn_agent` delegation uses the real
  `agent_type`/`message` parameters (`items`/`fork_context` documented) instead of `agent`/`task`. A
  generated context file at or above a reader's `context_hard_cap_bytes` (Codex 32 KiB, e.g. the
  6-provider `AGENTS.md` after the managed block and the bootstrap injection) now aborts the sync with
  `context.over-hard-cap` instead of writing it silently. AC-01 rebaselined (7 of 1028 hashes: the new
  `.codex/config.toml`, the Codex orchestrator and 4 pipeline-details files, plus the Codex
  generated-file-hashes). Runtime capture is UNVERIFIED (no Codex runtime available here) — the
  `[agents] max_depth` and the 32 KiB hard-cap abort are asserted hermetically only.
- CI: raise `scenarios` job timeout from 45 to 60 minutes (the scenario suite regularly needs 42–45+ minutes).
- **Active-set consumers (IC-18 Nr. 14-18, PR A)**: the raw `roles` allowlist is no longer the only source
  for role-dependent generators; the per-sync `ActiveSet` (gates applied) is used.
  - Continue role prompts follow the ActiveSet: gate-dropped roles and, without a `roles:` key,
    `knowledge-*`/`se-*` no longer get a prompt (only projects with opt-in
    `provider-options.Continue.generate-prompts`).
  - Auto-commit allowlist (`.meta-config/auto-commit-allowlist.json`): `eligible_roles` is the raw list
    intersected with the ActiveSet, so gate-dropped roles lose their commit authority (format and default
    without `roles:` unchanged).
  - `--cleanup-preview` treats gate-dropped roles as stale (expected files = `ActiveSet.roles`).
  - Scout skill (`awesome-claude-code`) and `WEB_PROJECT_ENABLED` additionally require the role in the
    ActiveSet (intersection; default render unchanged).
  - Convention blocks and the strict subagent-permission scan always use the ActiveSet. Without a
    `roles:` key this was "all roles with a source" before, now the ActiveSet.
  - `EFFORT_ESTIMATOR_ENABLED` follows `ActiveSet.has("effort-estimator")`.
- **Active-set consumers (IC-18 Nr. 1, 12; IC-15 Nr. 18, PR C)**: agent table/hints, active-agents data,
  routing rules/tool definitions, intent table and the per-provider agent loop receive the one per-sync
  `ActiveSet` instead of re-resolving the role set (render unchanged, `tests/test_active_set_consumers_identity.py`).
  Quality-pipeline validation runs against `ActiveSet.roles` (gate-dropped roles such as `senior-developer`
  without `junior-developer`, or `validator` without its gate, are now reported in the default as well),
  stages with an inactive `dod_flag` no longer warn, and the agent renderer consumes the single `effective`
  pipelines dict of the variable builder (se-focus filtered) instead of deriving its own.
- **Pipelines with an inactive required role are dropped (IC-18 Nr. 2/3, AC-46, ADR-10), also in the default**:
  `concept-driven-dev`, `feature-lifecycle` (both need `validator`) and `refactor` (needs `senior-developer`)
  are no longer rendered in projects where those roles are inactive - the default project (gates
  `validator`/`developer_tiers` off) included. They disappear from the match table, section 2a, the
  `pipeline-details/*.md` files (stale files are removed on re-sync), `routing.pipelines` and the intent table;
  sync prints and logs `active-set.pipeline-dropped` (WARN) naming the pipeline, the missing role and its
  activation gate. Plan-driven `allowed_agents` of rendered pipelines contain only active roles (a stage without
  `fallback_agent` is left unchanged). Default orchestrator artifact: -3.8 to -4.5 KB per provider.
  How to keep a pipeline: list its roles in `roles:` (`validator`; `junior-developer` AND `senior-developer`).
  Caution: `roles:` is an allowlist - if your project has no `roles:` key yet, adding one turns it into an
  allowlist and restricts it to the listed roles, so list ALL roles you want to keep. In the default project the
  3 WARNs per sync disappear only by activating those roles.
  The static orchestrator prose (task-size routing, "complex feature -> feature-lifecycle", plan-driven gate
  example) names a pipeline only while it is rendered (Task 1.16, see below).
  Scenarios 50, 51 and 52 got an explicit `roles:` list so `concept-driven-dev` stays.
- **`routing.rules[].input_contracts` only with an active producer (IC-18 Nr. 4, AC-47 part)**: projects with
  a `roles:` subset no longer list input contracts that no active role produces (`task-spec-v1` stays, the
  orchestrator produces it). Default render unchanged (every default input contract has an active producer).
- **`template-auditor` without keyword routing (Q9, IC-15 Nr. 14)**: removed `routing_patterns` from the
  name_only role `template-auditor` in `config/role-defaults.yaml`; it stays dispatchable by name only
  (`target_agents`/`name_index`). Scenario 76 assert #5 now checks "no keyword rule in `routing.rules`";
  the ratchet exception list in `tests/test_role_addressability_coverage.py` is empty. AC-01 rebaselined
  for the per-provider orchestrator artifacts only (routing data shrank), context budget `_IST_FULL` updated.
- **Developer tier chain gated on `DEVELOPER_TIERS_ENABLED` (IC-18 Nr. 5, AC-48, PR D), also in the default**:
  with the `developer_tiers` gate off (the default) the orchestrator no longer names `junior-developer`,
  `senior-developer` or `principal-developer`: section 4 routes every implementation task to `developer`,
  the task-size table shows `developer` in the tier column, the `orchestrator_only` route points to the
  ESCALATE-Card intake. Concept agents in the task-size table follow `ROLE_CONCEPT_*_ACTIVE`. `developer`
  (`RECOMMENDED_TIER` line) and `planner` (step mapping, delegation pattern) are gated the same way. With the
  gate on, section 4 is byte-identical to before (pinned in
  `tests/fixtures/developer-tiers/orchestrator-section4-tiers-on.md`). Minor bumps: `orchestrator` 8.5.0,
  `developer` 4.8.0, `planner` 1.6.0. AC-01 rebaselined (36 of 1075 hashes: orchestrator, developer, planner
  per provider + `generated-file-hashes.json`), orchestrator budget -762 B per provider. Standalone export:
  `ROLE_*_ACTIVE`, `DEVELOPER_TIERS_ENABLED` and `PIPELINE_*_ENABLED` are set to `true` (all roles exported),
  which also fixes the leaked double branch in `standalone/agents/meta-doctor.md`
  ("meta-feedbackuser: framework issue").
- **`ANTI_RECURSION_BLOCK` from data ∩ ActiveSet (IC-18 Nr. 6, PR D)**: the roles a worker may point to
  come from the new `role-defaults.yaml` key `anti_recursion.reference_roles`
  (`tester`, `documenter`, `requirements`, `validator`), intersected with the ActiveSet; no role literal in
  `config.py`. Default (validator gate off): "Nur tester/documenter/requirements aus Kontext verweisen."
  Without any active reference role only the first sentence remains. `load_roles_config` exposes
  `anti_recursion`. AC-01 rebaselined (27 of 1075: orchestrator, developer per provider + hashes).
- **`DIRECT_DISPATCH_SECTION` rows only for active roles (IC-18 Nr. 7, PR D)**: every row of
  `templates/direct-dispatch-section.md` sits under `{{#if ROLE_<ROLE>_ACTIVE}}`; the builder resolves the
  conditionals against the ActiveSet, so the orchestrator and the `use-orchestrator` rule only offer direct
  dispatch to active roles (e.g. no `agent-meta-manager`/`feedback` rows in a 10-role project). Default render
  unchanged (all four row roles active, AC-01 green without rebaseline).
- **Orchestrator persona, section 11 fallback and SE prose follow the ActiveSet (IC-18 Nr. 8, AC-49 part, PR D)**:
  the fallback list and section 11 name `meta-feedback` only when it is active - otherwise the fallback is ASK
  (question to the user via `main_chat`); the AI review routing names `ai-security-guardian`, `llm-evaluator` and
  `ai-governance-engineer` only when all three are active (otherwise a role-neutral sentence); `effort-estimator`
  and `se-critic` only when active; the SE-mode prose only with `SE_ENABLED` (off in the default, so the two SE
  lines disappear there). The static prose now names `concept-driven-dev`, `concept-development` and
  `feature-lifecycle` only while the pipeline is rendered (`PIPELINE_<NAME>_ENABLED`); this closes the PR C
  interim where default projects still read "M-XL: first concept-driven-dev" / "complex feature ->
  feature-lifecycle". AC-01 rebaselined (18 of 1075: orchestrator per provider + hashes), orchestrator golden
  rebaselined (SE prose, `se-critic`, AI review sentence: inactive in the self-hosting config).
- **Commands with `requires_roles` only for active roles (IC-18 Nr. 9, AC-50, PR D)**: new optional command
  frontmatter key `requires_roles: [<role>...]`; a command is generated only when all listed roles are in the
  ActiveSet, otherwise it is skipped and a previously generated copy is removed by the managed-file cleanup.
  The key is a generator directive and is stripped from the rendered command (default render byte-identical).
  Set on `doc-now` (`documenter`), `feedback`/`report-bug` (`feedback`), `analyze-logs` (`log-analyzer`) and
  `upgrade-meta` (`agent-meta-manager`). Command bodies now resolve `{{#if ROLE_*_ACTIVE}}` conditionals;
  `add-provider` delegates to `meta-feedback` only when it is active (otherwise the user files the issue).
  New consistency check `commands.requires-roles-invalid` (ERROR: not a list or unknown role).
- **Rule owner lines follow the ActiveSet (IC-18 Nr. 10, PR D)**: `security-paved-roads` (owner column and the
  review-finding sentence), `threat-model-4-questions` (`concept-reviewer` / `orchestrator` lines) and
  `a2a-delegation-gates` (default security-critical roles) name an owner role only when it is active; the
  block catalog itself stays complete ("*(keine aktive Eigentümer-Rolle)*" without an active owner). Default
  render unchanged (all owners active, AC-01 green without rebaseline).
- **IC-30 triage: worker dispatch lines follow the ActiveSet (IC-18 Nr. 11, AC-71, PR D)**: every line of the
  template routing-guard registry (#885 classes A/D/E: `T-HANDOFF`, `T-NEXT`, German handoffs; B/C/F:
  `T-ROLE-ARROW`) is now conditional on its target role - `NEXT:` items, `→ \`role\`` delegation/boundary
  arrows, German `Delegiere an`/`übernimmt` lines (knowledge-*), the documenter KE route, the
  bug-feature-analyzer consultation table, the log-analyzer delegation table and the rules
  `a2a-delegation-gates`, `use-orchestrator`, `gemini-orchestrator-first`. The guard
  (`tests/test_no_role_routes_in_templates.py`) gains the construct-scoped allow rule `D-CONDITIONAL` (target
  token inside the positive branch of its own `{{#if ROLE_<TARGET>_ACTIVE}}`, block or inline); the ratchet
  registry `ROUTE_RATCHET` is empty. Default render: only inactive targets disappear (documenter KE route,
  `se-critic`/`se-interface-mgr` rows, `se-critic`/`validator` arrows) plus patch bumps of 36 templates
  (35 in `agents/1-generic`, `homeassistant-developer`; `developer` keeps its 4.8.0 from this PR). `homeassistant-documenter` 1.2.1 re-pinned to `documenter@1.11.1`. AC-01 rebaselined (270 of 1075: 29 agents per
  provider + hashes), 24 slimming goldens rebaselined (version lines; in the self-hosting config also the
  inactive `se-*`/`security-auditor` rows and arrows). Inline conditionals at a line end use
  `{{else}}{{/if}}` because a false simple `{{#if}}` there also swallows the newline.
- **`active-set.dangling-dispatch` is ERROR (IC-19, AC-49, Task 1.20, PR D)**: the check now also scans the
  generated rules (`rules_dir`, or the default rules dir for providers with `has_rules`), commands
  (`commands_dir`) and `pipeline-details` files besides agents and the context file. Findings are still
  report-only at sync end (sync.log error list/summary, exit code unchanged). Over the fixture matrix
  (p10/p20/pall/ha) x all registered providers there are zero dangling dispatches and zero dangling mentions in
  orchestrator, pipeline-details and commands (`tests/test_active_set_dangling.py`). `mention_allow` lists
  `*add-project-role.*` (its argument-hint names an example role to add); `add-project-role` names
  `/meta-feedback` only when the role is active. Not done: the `RAW_ROLES_RATCHET` (QG-13/AC-84) keeps its
  three intersection sites (auto-commit allowlist, scout skill, `WEB_PROJECT_ENABLED`) - emptying it changes
  default behaviour (see the PR report).
  `--doctor` consequence: the seed `dangling-role-dispatch` now yields an effective ERROR, so a dangling
  dispatch makes `--doctor` exit 1. To keep user files out, rules/commands directories are scanned only for files
  listed in the sync's managed indexes (`.agent-meta-managed*`); unmanaged project commands/rules are ignored.
  The `D-CONDITIONAL` guard rule applies only to files with well-formed conditional markers (repo-wide balance
  test). `requires_roles` accepts flow and block style, only that entry is parsed (non-YAML frontmatter of
  external commands no longer aborts the sync), and the consistency check reuses the generator's parser.
- **Shared context file derived from the active providers only (IC-15 Nr. 1, F-05, PR E)**: the AGENTS.md
  managed block used to join the path fields of every catalog provider that writes AGENTS.md
  (`.gemini/agents bzw. .opencode/agents bzw. ...`), also in single-provider projects, and let an inactive
  sharer without a skills directory veto the lazy-rule channel. Now only the providers the project activates
  count: a single-provider AGENTS.md names only its own agents dir, pending-tasks file and skills dir.
  Whether rules are embedded or replaced by the "native rules" pointer now follows the read channels
  (`rules_read_channels`, spec §4.3) of every active sharer instead of `has_rules` - a written but unread
  rules directory never replaces the embedded rules (new helper `scripts/lib/rule_channels.py`). Default
  render: AGENTS.md of the six AGENTS.md providers changes (AC-01 rebaselined, 6 of 1075 hashes); a project
  with all sharers active is unchanged. The committed self-hosting AGENTS.md was regenerated accordingly.
- **Lazy rules reach every provider with a skills channel (IC-15 Nr. 2, IC-33, F-06, #857, #858, PR E)**:
  rules routed out of the always-on context (`embed: false` / `channel: skill`, rules presets `lazy` and
  `silent`) are now written as `<skills_dir>/<rule>/SKILL.md` for every provider that reads no native rules
  directory but reads skills - decided by `rules_read_channels`, no longer by `has_rules`. Before, providers
  that write an unread rules directory (Codex `rules/`, Mammouth `.mammouth/rules`, Gemini `.gemini/rules`)
  got a lazy-load pointer without any skill behind it, and Gemini under `rules-preset: lazy` lost 8 rules
  completely. Same gating for the lazy MCP/external-tool sections. Data: `rules_read_channels` gains
  `skills` for Opencode, Mammouth, ZCode, KimiCode (`[embedded, skills]`), Gemini and Copilot (`[skills]`,
  their rules dirs stay unread until IC-15 Nr. 8/3) and Continue (`[native-rules-dir, skills]`); Continue
  declares `native-skill-channel`, so `channel: skill` rules land in `.continue/skills` instead of
  `.continue/rules`; Copilot's `skills_dir` is `.github/skills` (was the never-read `.github/copilot/skills`,
  now listed in `legacy_artifacts`). Default preset: only Copilot's rendered skills path changes (AC-01
  rebaselined, 4 of 1075 hashes).
- **No more generated directories the provider never reads (IC-15 Nr. 9, F-07, AC-19, #853, PR E)**: Codex
  (project-root `rules/`) and Mammouth (`.mammouth/rules/`) get `has_rules: false` - their rules were
  already embedded in AGENTS.md, the directories were dead files (study 3.2/3.4). A directory written by an
  earlier version is removed on the next sync through its managed indexes only (`.agent-meta-managed`,
  `-mcp`, `-tools`; new data key `retired_rules_dirs`); files you put there yourself stay, the directory
  is removed only when empty. Claude: the personal file is now `CLAUDE.local.md` (loaded by Claude Code,
  gitignored) instead of the never-loaded `CLAUDE.personal.md`. An existing `CLAUDE.personal.md` is left
  untouched; while it exists no `CLAUDE.local.md` is created and the sync warns to rename it. Still unread
  and reported by `context.unread-channel`: `.gemini/rules` (IC-15 Nr. 8) and `.github/instructions`
  (IC-15 Nr. 3). AC-01 rebaselined (49 entries: rules-dir files removed, `CLAUDE.local.md`, Claude
  `.gitignore`, 2 x `generated-file-hashes.json`).
- **Context files without provider noise (IC-15 Nr. 12, F-16, PR E)**: the AGENTS.md header banner is built
  from the active providers grouped by context file (`> **AI ROUTING:** Codex -> AGENTS.md`, same helper
  `providers.build_provider_routing` as the project templates' `PROVIDER_ROUTING`) instead of the hard-wired
  `Opencode->AGENTS.md | Gemini->AGENTS.md` lines. Lazy-skill tables (`| Skill | Wann |`, rule
  `use-lazy-rules`) list only skills the sync actually writes for the provider (for a shared AGENTS.md: for
  every active sharer); a table without any existing skill is not rendered, so default-preset projects no
  longer get the rule naming 15 agent-meta-internal skills (`sync-interface`, `admin-ui`, ...). Zero
  `context.dangling-pointer` findings over 9 providers x presets `default`/`lazy`. Default render: AC-01
  rebaselined (18 entries: 6 x AGENTS.md, 4 x `use-lazy-rules.md` removed plus their managed indexes and
  `generated-file-hashes.json`); the committed self-hosting AGENTS.md was regenerated (banner).
- **`context.dangling-pointer` is ERROR (Task 1.24, AC-11, PR E)**: over 9 providers x rules presets
  (`default`, `minimal`, `silent`, `lazy`) no generated artifact names a missing skill any more, so the check
  emits its spec level (`EMITTED_SEVERITY` / `PHASE1_PROMOTED` in `consistency/context_budget.py`). Sync end
  stays report-only (sync.log error list, exit code unchanged); `--doctor` exits 1 on a dangling pointer
  (seed `dangling-pointer` is ERROR). Phase-1 follow-ups (PR F): `context.rule-unreachable` is now ERROR —
  with Copilot's `.github/instructions` files read (IC-15 Nr. 3) no generated rule channel is unreachable
  any more — and `context.declared-surface-empty` is gated on the `content_expected` predicate so a surface
  that is empty by design (e.g. skills without lazy rules) no longer warns.

### Changed
- **`ACTIVE_ROLES` / `ROLE_<ROLE>_ACTIVE` available in templates**: `build_variables` injects
  `active_set_variables`. The `meta-doctor` NEXT line now names `meta-feedback` in the default
  (`ROLE_META_FEEDBACK_ACTIVE`); AC-01 rebaselined for the meta-doctor artifacts and their
  `generated-file-hashes` only.

### Added
- **Context measurement and budgets (#964)**: new IC-09 capability keys in
  `config/provider-capabilities.yaml`, the `python3 scripts/sync.py --context-report [--json]` mode
  (`scripts/lib/context_report.py`, `measure_artifacts`; output only in the tmp-sink), the anchor
  registry `config/context-anchors.yaml` and per-provider context budget ceilings
  (`tests/test_context_budgets.py`). Measurement doc with bytes per artifact and approximated tokens:
  `docs/analysis/2026-10-11-context-tokenizer-measurement.md` (tokenizer ratios UNVERIFIED until
  `tests/manual/measure_tokens.py` runs with a real tokenizer).
- **Provider docs corrected (#964)**: `docs/providers/codex.md` (root `rules/`/`.rules` are not loaded;
  `.rules` = Starlark exec policy; AGENTS.md is concatenated, not nearest-wins),
  `docs/providers/kimi-code.md` (concatenation instead of nearest-wins) and
  `docs/providers/gemini-cli.md` (native `.strict()` subagent schema, `.gemini/rules` read by no
  harness, `context.fileName` needed for AGENTS.md). Guarded by `tests/test_context_docs_corrections.py`.
- **Canonical ESCALATE-card snippet (SR-C-07)**: `snippets/agents/escalate-card.md` is the single
  source of the escalation-card contract (`STATUS`/`RESULT`/`ESCALATE_REASON`/`ESCALATE_METRIC`/
  `RECOMMENDED_TIER`/`PARTIAL_WORK`/`NEXT_STEPS` plus the mandatory reason+metric rule, issue #346).
  It renders as `{{ESCALATE_CARD_BLOCK}}`; the developer tiers (`junior-developer`, `developer`,
  `senior-developer`, `se-junior-developer`, `se-developer`) and the `homeassistant-developer`
  platform override now inline it instead of maintaining per-template card copies — closing the
  metric gap in the homeassistant override and the schema drift between tiers.
- **New read-only `template-auditor` role (1.0.0)** — extracted from `agent-meta-manager`: audits
  agent definitions for framework conformity, compactness and correctness. Six-phase sweep
  (inventory → gates → template checks → own delegation sweep → override integrity → report), tools
  restricted to `Read`/`Glob`/`Grep`/`Bash`/`TodoWrite` (no `Write`/`Edit`/`Agent` — a finding is a
  deliverable, not a fix), `addressability: name_only` + `orchestrator_only: true` so a routine task
  cannot silently trigger a full framework audit. Report contract extends
  STATUS/RESULT/ARTIFACTS with `FINDINGS:` and `GATES:`. Ships with scenario
  `76-template-auditor-role` (6 assertions: per-provider generation, read-only tool set,
  `edit: deny` in the Opencode permission block, no `model:` in the source template, resolved
  placeholders, absence from the `route_intent` enum, output contract present).
- **New `meta-doctor` role (1.0.0, #968)** — installation diagnosis: runs
  `sync.py --doctor`, deduplicates and prioritizes known-issue findings and hands fixes to
  `agent-meta-manager` (`doctor-findings-v1`); never repairs and writes reports only to the tmp-sink.
  Tools `Read`/`Glob`/`Grep`/`Bash`/`TodoWrite`, `addressability: name_only` +
  `orchestrator_only: true`, no `routing_patterns`. `agent-meta-manager` 1.24.0 consumes
  `doctor-findings-v1` (section 10b). Registered per the new-role checklist (IC-28): schema role enum,
  standalone export, pins in `tests/test_role_addressability_coverage.py` (93 roles, name_only 4,
  new `test_name_only_roles_have_no_routing_patterns` with a ratchet exception for `template-auditor`),
  routing-eval corpus regenerated, scenario `77-meta-doctor-role`. Golden and AC-01 baseline were
  rebaselined (new role artifacts and the manager consumer section only).
- **Project-type-specific release-process templates (issue #452)**: a project can declare a `release`
  section in `project.yaml` (`distribution`, `versioning`, `changelog_format`, `version_file`,
  `version_field`). When `release.distribution` is set, the sync pipeline renders
  `templates/docs/RELEASE_PROCESS.<distribution>.md` into `docs/RELEASE_PROCESS.md`, wrapping the
  generated body in managed-block markers so project-specific additions below `managed-end` survive a
  refresh (same mechanism as the extension files). Ships the HACS proof-of-concept template
  (`templates/docs/RELEASE_PROCESS.hacs.md`) covering SemVer + `manifest.json` versioning, a
  Conventional-Commits version-bump decision table, Keep a Changelog, the HACS version-discovery caveat
  (GitHub Releases + `manifest.json`, not `hacs.json`), a pre-release checklist and the release workflow
  (incl. the ~24 h HACS sync delay). An absent `release` section or an unset `distribution` is a no-op.
  Schema in `config/project-config.schema.json`, scaffolder in `scripts/lib/release_scaffold.py`,
  coverage in `tests/test_release_scaffold.py`.
- **Web-Plattform-Preset für SEO/Accessibility/Privacy (issue #679)**: Projekte mit
  `platforms: [web]` erhalten jetzt drei zentral gepflegte Rule-Dateien ohne eigene
  Recherche — `rules/2-platform/web-seo.md` → `.claude/rules/seo.md` (Local SEO, Technical
  SEO/Core Web Vitals, Schema Markup), `rules/2-platform/web-accessibility.md` →
  `.claude/rules/accessibility.md` (WCAG 2.2 AA inkl. Mobile-Kriterien: Target Size, Reflow,
  Pointer Gestures) und `rules/2-platform/web-privacy.md` → `.claude/rules/privacy.md`
  (DSGVO, Consent-first, Google Consent Mode v2, self-hosted Fonts). V1 ist bewusst
  rules-only: kein `platform-configs/web.defaults.yaml` (generischer Best-Practice-Inhalt
  ohne Projekt-Platzhalter) und noch kein eigenes `agents/2-platform/web-*.md` (Admin-UI-
  Discoverability als Folge-Issue offen). Migration: `web` in `platforms:` eintragen und
  `python scripts/sync.py` laufen lassen — bestehende manuelle `SEO/ACCESSIBILITY/PRIVACY_REQUIREMENTS`-
  Variablen können danach entfallen. Regressions-Szenario: `tests/scenarios/configs/75-web-platform-preset`.

### Fixed
- **`--check` help text (#964)**: `--help` now says `--check` forces dry-run (matches
  `_normalize_check_dry_run`) instead of "use with --dry-run".
- **repo-containment hook and progress paths mirror the tmp-sink rules (#963)**:
  `repo-containment-impl.sh` (`# version: 1.0.0` -> `1.1.0`, drift warning via `check_stale_deployed_hooks`)
  and `progress_path_error` now apply the same path rules and canonical form as `tmp_sink_path_error`
  (UNC, reserved Windows names, protected provider directories, backslash canonicalization); an unsafe
  sink path still falls back to `.tmp` in the hook. One shared corpus
  (`tests/fixtures/tmp-sink-path-corpus.json`) is checked against all three implementations.
- **tmp-sink path guard hardened (#963)**: the protected-path list for `repo_containment.tmp-sink.path`
  now covers all provider directories (e.g. `.agents/out` is rejected). Unsafe paths (drive letters,
  UNC, root escape, reserved Windows names) in existing configurations now abort the sync hard.
  Migration: change `tmp-sink.path` to a relative path inside the repo, e.g. `.tmp` or `scratch/out`.
  Known limits: Windows 8.3 short names (`GIT~1`) and an intermediate in-root symlink pointing at `.git`
  are not detected.
- **Flaky `test_local_process_partial_line_timeout` / unclear plugin-test message**: the MCP
  initialize handshake now reports a process that exits before reading the request (BrokenPipe on
  write, or EOF on read) as FAIL "no response from MCP server (process exited ...)" instead of a raw
  `[Errno 32] Broken pipe` / "initialize responded". The partial-line test uses `cat` (stays alive)
  instead of `true`, and a new test covers the exited-process case explicitly.
- **Machine-local files no longer committable without a Claude provider (SR-A-11/31)**: projects whose
  providers have no dedicated context file (Gemini, Codex, Mammouth, ZCode, KimiCode, Opencode,
  Continue, Copilot) now also ignore `sync.log`, `*.sync-backup-*`, the generated
  `.meta-config/env.*` scripts (may hold secret defaults), viz/skill entries and `AGENTS.personal.md`
  (new `gitignore_entries` in `config/ai-providers.yaml`). New provider matrix test
  `tests/test_provider_matrix_sync.py` syncs every registered provider and asserts artifact validity,
  gitignore coverage and idempotence.
- **`--validate` no longer reports 88 false `placeholders.unknown` warnings**: the block-inlining
  variables `OUTPUT_GUARD_BLOCK`, `BACKGROUND_PROCESS_GUARD_BLOCK`, `PARSE_INPUT_BLOCK` and
  `ESCALATE_CARD_BLOCK` are known built-ins.
- **`--validate` judges the current run (SR-A-24)**: `validate_test_repo` counts the errors recorded
  by this run instead of re-reading a stale `sync.log` from the test repo (a fixed problem no longer
  fails validation, a fresh error no longer passes).
- **Provider literals removed from data paths (SR-A-06/12/13)**: `sync_prompts_for_continue` takes
  `provider=` and reads its output dir from `commands_dir`; the managed `.gitignore` block is driven
  by `has_dedicated_context_file` (union of those providers' `gitignore_entries`); the flat
  `model-overrides` warning uses the `model-overrides-flat` capability. A new AST guard
  (`test_no_provider_literal_usage_in_lib`) flags provider literals in `.get()`/subscripts/membership
  tests/call arguments/new default parameters; ten legacy default-parameter sites are allowlisted and
  may only shrink.
- **Template fixes (#932, #933, #934, #935)**: `provider-expert`/`mammouth-expert` use their literal role
  name in the extension path instead of the unresolvable `{{ROLE}}` (#933); `orchestrator` §10/§12 point
  at `{{AGENT_META_REL_PATH}}agents/1-generic/_wf-orchestrator-reference.md`, which exists in the
  submodule layout (#932); `agent-meta-manager` uses `python3` with a documented PyYAML prerequisite
  instead of the Windows-only `py` launcher (#934); `planner`, `concept-reviewer`, `concept-specifier`,
  `orchestrator` no longer cite the non-existent `§7.1`/`§7.2` sections (#935).
- **`standalone/` export regenerated**: it had drifted from `agents/1-generic` and was missing the roles
  ai-governance-engineer, ai-observability-engineer, ai-security-guardian, app-lifecycle-governor, concept-architect, concept-specifier, control-framework-assessor, fraud-risk-assessor, llm-evaluator, prompt-governor, rag-engineer, risk-based-audit-planner, se-component-requirements, test-executor.
- **`dod-push-check` 2.1.5 (#947, #948, #950, #952, #953)**: heredoc bodies handed to a text-only consumer
  (`cat`, `gh`, `tee`, `git commit`/`tag`/`notes`) are no longer classified as commands, so PR
  bodies and commit messages that mention `git push origin main` stop being blocked; bodies fed to a
  shell, interpreter, pipe or `eval` stay visible. An unquoted word-start `#` comment is cut before
  tokenizing (`origin feat/x # main` passes; `"#main"` and mid-word `#` stay literal). `xargs`
  carrying a `git push` and the `{}` placeholder fail closed; the computed-refspec block message names
  the literal-branch / `HEAD` way out. A push in a command containing `cd`/`pushd`/`popd` is judged like
  a `-C` push into another repository (refspec-less and `HEAD` pushes block), closing a bypass where the
  other repo's `main` was checked against the cwd repo's branch. `--recurse-submodules=on-demand|only` fails
  closed in a repository with `.gitmodules` (submodules push to their own remotes and branches).
- **Admin UI network mode (#897)**: a concrete `--host <ip>` now authorizes its own Origin (the Host
  check already did); a wildcard bind (`0.0.0.0`) prints the `--allowed-hosts <detected-ip>` hint at
  startup, and the `origin not allowed` error names `--allowed-hosts` / `admin-ui.allowed-hosts`. The
  backup overlay is closed in a `finally`, so a failed request cannot leave it hanging. A wildcard
  bind still does not auto-trust arbitrary Host/Origin values (DNS-rebinding protection).
- **CI robustness (#945, partial)**: every workflow job has `timeout-minutes` (was the 360-minute default),
  the test job runs `pytest -n auto` (`pytest-xdist` in `tests/requirements.txt`), and
  `tests/test_orchestrator_guard_hook.py` runs against a throw-away copy of `project.yaml` instead of the
  real checkout, so it no longer appends test lines to `.claude/hooks/.guard-audit.log`. The new provider
  matrix test falls back to `tomli` on Python < 3.11 (the CI matrix includes 3.9). The `scenarios` job
  timeout is 45 minutes because the scenario suite needs ~30 minutes (20 minutes cancelled it).
- **Registry load fails loudly without PyYAML (SR-A-16)**: `load_providers_config` raises `SyncError`
  instead of silently degrading to the Claude-only fallback registry.
- **Nested null `orchestrator.unknown-fallback` no longer crashes (SR-A-28)**.
- **`orchestrator-guard` fails closed on an unparseable payload (SR-B-09)**: a non-empty hook payload
  that is not valid JSON now exits 2 instead of being read as "no tool name" and allowed.
### Fixed
- **Claude hook commands are now anchored to `${CLAUDE_PROJECT_DIR}` instead of being cwd-relative (issue #851)**:
  `sync.py` registered hooks as `bash .claude/hooks/<file>.sh`, which Claude Code resolves against the
  process cwd — a session started (or a subagent spawned) from a subdirectory silently ran no hook at
  all. The prefix is now provider-config-driven (`hook-command-anchor` in `config/ai-providers.yaml`,
  set for Claude to `${CLAUDE_PROJECT_DIR}`) and emitted as
  `bash ${CLAUDE_PROJECT_DIR}/.claude/hooks/<file>.sh`. The inverse parser recognises both the anchored
  and the legacy relative form, so already-deployed projects are clean-replaced without duplicate
  entries; a provider without the key (e.g. Antigravity, which resolves relative to its `hooks.json`)
  stays byte-stable (no hidden provider-name branch). Regression coverage in
  `tests/test_hook_registration_invariant.py` and `tests/test_hook_enablement_consistency.py`.
- **Plan-graph `file_overlap` no longer flags sequential plans or prose/`Interfaces:` paths (issue #848)**:
  two root causes. (1) `_parse_plan_tasks` ran its `Modify:`/`Create:` regex over the whole task block,
  so prose and `**Interfaces:**` paths were captured as file ownership; extraction is now scoped to the
  `Files:` sub-block up to the next known task field header (`Interfaces:`, `Agent:`, `Depends on:`, ...;
  bold optional, so a non-bold header still terminates but an in-block `**Note:**` does not). (2) `validate_plan` applied the
  injected file-overlap check to every plan kind, so a sequential `Depends on:` chain sharing files
  raised a false `spec_plan_plan_graph` ERROR; per the design contract the overlap check now fires only
  for parallel plans (`fanout`/`parallel_group`), and the plan-graph consistency check (which models a
  plan as `sequential`) is intentionally overlap-inert while cycle/deadlock/over-commitment stay active.
  Regression coverage in `tests/test_spec_plan_consistency.py` and `tests/test_orchestration_contract.py`.
- **Admin-UI saves no longer silently strip YAML comments from `config/ai-providers.yaml` (issue #847)**:
  both write paths (`ConfigManager.write` behind `PUT /api/config/ai-providers` and
  `_handle_post_ai_providers_update`) re-serialised the heavily commented provider registry with
  `yaml.dump`, dropping **all** `#` comments (and potentially reordering mapping keys) on every save.
  PyYAML has no round-trip support and agent-meta is stdlib-only (`ruamel.yaml` is not allowed), so the
  new provider-agnostic diff guard `scripts/lib/yaml_roundtrip.py` compares the on-disk text with the
  would-be-written text and **aborts by default** (`YamlRoundTripLoss` → HTTP 400 / raised for direct
  `ConfigManager.write` callers) instead of destroying hand-authored comments. A caller that knowingly
  accepts the loss can opt in with the reserved body flag `"__allow_lossy__": true` (stripped before
  persisting, so it never becomes a registry key); a lossy write then logs a warning and proceeds.
  Regression coverage in `tests/test_ai_providers_roundtrip_847.py` (both handlers, guard unit tests).
- **`--init`/`--fill-defaults` now enforce owner-only permissions on `project.yaml` (issue #864, security)**:
  the Admin-UI save path already chmodded `.meta-config/project.yaml` to `0600` (issue #589), but the CLI
  writers left it at `0644` under a typical `022` umask — so a plaintext `admin-ui.token` or credential key
  stayed group/world-readable. `config.fill_defaults()` (the engine behind `--init`, `--fill-defaults` and
  the per-sync auto-fill), the `--setup` wizard's `_write_config()` and the agent-meta-version write-back
  now all harden the config via the new shared `scripts/lib/permissions.py`
  (`harden_admin_config_files()`), mirroring the Admin-UI path (including the `.meta-config/plugin-catalog.yaml`
  sibling when present). Hardening is best-effort/cross-platform-safe and is skipped entirely in `--dry-run`.
  Regression coverage in `tests/test_project_yaml_permissions_864.py`.
- **`sync --check`/`--validate` now validates the committed MCP document (issue #849)**:
  the artifact gate (`agent_sync.collect_artifact_findings`) scanned only each
  provider's generated agent files, so an invalid or shape-broken committed MCP
  document (`opencode.json`/`.jsonc` flat v1 `mcp` vs. nested v2 `mcp.servers`,
  or the Codex TOML document) passed `--check` while it was only ever caught by
  `consistency-check.py`. The MCP-document resolution/validation is extracted
  into a single shared helper `artifact_validate.validate_mcp_document`, called
  by both the sync-time gate and the registry-wide consistency check (single
  source of truth for the `resolve_artifact_contract` /
  `validate_json_document` / `validate_toml` dispatch). Dispatch stays
  provider-agnostic: it reads the declared `mcp-config.format` value only.
- **A2A `payload.t` length limit is now machine-enforced, not merely documented (issue #812)**:
  the documented 300-character task-line ceiling had no schema counterpart
  (`maxLength` was absent), so schema validation accepted arbitrarily long
  `payload.t` values. `schemas/a2a-handoff.schema.json` now declares
  `maxLength: 300` for `payload.t` (single envelope) and for every FANOUT batch
  entry `payload[].t`, and the universal payload schema
  `schemas/handoffs/task-spec.schema.json` carries the same ceiling on `t`.
  `DelegationSyntaxEngine.validate_envelope()` enforces the limit stdlib-only
  (works without `jsonschema`) for both payload shapes and reports a clear error
  naming `payload.t` / `payload[<index>].t`. The ceiling derives from a single
  source — `orchestrator.handoff.t-size-limit` (default 300) via the new
  `resolve_a2a_t_size_limit()` / `DEFAULT_A2A_T_SIZE_LIMIT` in
  `scripts/lib/config.py`, the same value that backs `{{A2A_T_SIZE_LIMIT}}`; a
  consistency test locks the schema `maxLength` to that default.
  `rules/1-generic/a2a-delegation-gates.md` now documents the limit as
  schema-enforced instead of a degraded doc-only check.
- **MCP connection placeholders no longer ship as raw `{{VAR}}` literals in generated
  output (issue #810)**: generated MCP rule/context artifacts (`mcp-<server>.md`,
  `<skills_dir>/mcp-<server>/SKILL.md`) rendered the plugin catalog's `connection` block
  verbatim, so an active server's URL landed as e.g. `` {{MCP_HONCHO_URL}} `` instead of an
  env reference. `_generate_rule_content()` now normalises every `{{VAR}}` to a committed
  `${VAR}` reference via the new provider-agnostic `_render_env_references()`, and
  `generate_mcp_artifacts()` warns when a connection references a variable that is not
  declared under the server's `secrets:` (the genuinely "undefined MCP variable" case).
  No secret value is ever invented. Regression coverage in `tests/test_mcp_config.py`.
- **Destructive gate now also blocks filesystem destruction and fork bombs (issue #809)**:
  the `orchestrator-guard` destructive classifier previously only inspected
  `git <subcommand>` tokens, so a direct `rm -rf /` or `rm -rf /etc` passed through with
  exit 0. The shared tokenizer now also classifies non-git shell catastrophes
  (`orchestrator-guard-impl.sh` 1.5.0):
  - recursive `rm` on a dangerous root (`/`, a top-level system directory such as `/etc`,
    `/usr`, `/var`, `~` / `$HOME`) is blocked with `exit 2` regardless of sentinel;
  - a recursive fork bomb (`` :(){ :|:& };: `` and named variants) is blocked;
  - benign in-repo deletions (`rm -rf .tmp/...`), project-relative cleanup and known
    scratch subtrees (`/tmp/...`, `/var/tmp/...`) stay allowed;
  - still a best-effort token scan (no shell interpreter) — documented limits in
    `rules/1-generic/branch-guard.md` ("Bekannte Grenzen", items 5–6).
- **Generated hooks are no longer shipped as silently-dead code (issue #808)**: `sync.py`
  now distinguishes real hooks from helper scripts and from non-runtime hooks, so the
  generated hook set and the registered hook set no longer drift:
  - Scripts without a `# hook:` header (e.g. `orchestrator-guard-impl.sh`,
    `repo-containment-impl.sh`) are reported as **helpers** instead of being logged as
    "not enabled — add `hooks:{...}`". They are never registered.
  - Protocol-scoped scripts declare `# hook_protocol:` and are only deployed to providers
    speaking that protocol. `antigravity-json-adapter.sh` (now 1.1.0) therefore no longer
    lands in `.claude/hooks/` for Claude projects — it is only deployed for
    `hook_protocol: antigravity-hooks-json` (Gemini/Antigravity).
  - Hooks with `event: Manual` (e.g. `pre-release-check.sh`) are never written into
    `settings.json` as an event bucket the harness never fires, even if a project sets
    `hooks: { pre-release-check: { enabled: true } }`. The dispatcher is invoked
    explicitly by the `release` agent.
  - The `hooks.enabled-but-not-registered` consistency check skips helpers and `Manual`
    hooks (they have no registration path by design) and keeps flagging genuinely
    enabled hooks that are missing their registration.

### Changed
- **`auto_commit` no longer tells no-Bash roles to commit directly (consumer-visible, #767)**:
  commit authority is now derived per role from its own 1-generic `tools:` contract into four
  capability classes — `direct` (Bash **and** (Edit and/or Write)) commits itself, `delegate` (Edit/Write,
  no Bash, but an `Agent`/`Task` tool) hands the commit to the `git` agent at each trigger
  boundary, `notify` (Edit/Write, no Bash, not spawn-capable) only reports the changed files plus
  a ready-to-use Conventional-Commits message to its caller, and `none` renders nothing. The
  guard-hook allowlist `eligible_roles` is now **direct-only** (previously any Edit/Write role),
  so the `orchestrator` (Write, no Bash) and the documentation/concept roles lose a "Commit
  directly" instruction they could not carry out and no longer appear in the allowlist. The
  configured `secret_scan` requirement is now forwarded into `delegate`/`notify` prose as well
  (the party performing the commit runs the scan; a finding blocks it; `secret_scan: false`
  omits it). `mode: off` still renders nothing for every role and stays byte-identical to a sync
  without an `auto_commit` key; no template or `{{#if}}` change.

### Fixed
- **Slash commands now reach Copilot, Mammouth and ZCode; Codex/KimiCode documented as no-project-surface (#807)**:
  the F18 audit found 5/9 providers received 0 generated commands. Re-verified each against its
  real command surface: Copilot (`.github/prompts/*.prompt.md`), Mammouth (`.mammouth/commands/*.md`,
  its OpenCode-fork runtime documents *"Add .md files to .mammouth/commands/"*) and ZCode
  (`.zcode/commands/*.md` workspace commands) genuinely support commands and were flipped to
  `commands: true` + `has_commands: true` with `commands_dir`/`commands_ext`/`commands_format`
  (fixes the prior UNDERCLAIMs P-6 / ZC-2). Codex (custom prompts are user-global
  `${CODEX_HOME}/prompts` and deprecated; project-scoped `.codex/prompts` is an open upstream
  request) and KimiCode (built-ins + Skills, no custom-command dir) stay `commands: false` as
  explicit, documented capability decisions — no silent hardcoded default. New pytest contract
  (`tests/test_provider_agnostic_dispatch.py`) asserts every `commands: true` provider emits >0
  commands into its *declared* dir and every `commands: false` provider emits nothing.
- **`sync.py --check` now converges after ONE sync on a fresh clone (#802)**: `--check` reported
  drift (rc 1) on a freshly-synced tree until a *second* sync was run, breaking fresh clones of
  multi-provider and Continue-`generate-prompts` projects. Three independent causes:
  - the injection-drift scanner did not recognize several artifacts agent-meta itself had just
    written — `.claude`/`.opencode/agent-meta-state.json`, `.gemini/policies/`,
    `.continue/rules/provider-isolation.md` and `.agents/hooks.json` — and flagged them as foreign
    injections. Recognition now routes through the shared `is_managed_artifact` predicate (managed
    marker / managed-index); the isolation state files and Gemini policy carry the canonical
    `agent-meta managed — do not edit manually` sentinel (the recognized marker is the full sentence,
    not a loose substring, so the same predicate that gates destructive migrate/delete is not
    widened), and `hooks.py` writes a top-level `_agent-meta` provenance key into its `hooks.json`.
    A directory is excused only when its WHOLE subtree is agent-meta-managed — a managed decoy must
    not hide an unmanaged sibling;
  - `sync_prompts_for_continue` logged an unconditional `WRITE` per prompt even when the content was
    byte-identical — now routed through `write_checked` (unchanged → `skip`);
  - active external skills logged an unconditional `WRITE`/`COPY` — now content-compared via
    `write_checked` (unchanged → `skip`). Third-party skill content is written with
    `allow_secrets=True` (warn-only), preserving the non-raising behaviour of the raw `write_text` it
    replaced.
  A second sync is no longer required; real syncs still log `WRITE`/`COPY` when content actually
  changes. Scenario 71 now asserts `--check` rc 0 *before* the second sync; new scenario 73 covers the
  Continue `generate-prompts` one-sync case.
- **Codex agent TOML serialized before body injections (#862)**: `codex-toml` providers emit the
  Markdown body as the trailing `developer_instructions = """..."""` field, but the debug-mode, viz,
  critical-rules-footer, `pathRules` and `xml-section-wrapping` blocks were appended *after*
  serialization — they landed outside the string and produced unparseable `.codex/agents/*.toml`.
  `_finalize_agent_content` now detects the serialization mechanism from the provider spec
  (`agent-transform.frontmatter-mechanism == "codex-toml"`, never the provider name) and applies
  those body-level injections before the transform; every other provider keeps the historic order.
  Scenario 64 now enables debug-mode plus all four options and asserts the debug marker lives inside
  `developer_instructions`.
- **`agent-meta-version` schema rejects SemVer pre-release/build versions (#850)**: the
  `agent-meta-version` pattern in `config/project-config.schema.json` accepted only `X.Y.Z`, so a
  repo pinned to `2.0.0-beta.1` failed its own schema and `sync.py --validate` emitted a
  `Config validation warnings` entry. The pattern now accepts SemVer pre-release (`-beta.1`,
  `-rc.1`) and build metadata (`+build.5`) while still rejecting `1.2`, `1.2.3.4` and `v1.2.3`.
  `protocol_version` in `schemas/a2a-handoff.schema.json` is a separate field and is unchanged.
- **Guard hook rejects a leading UTF-8 BOM in a commit message (#842)**: the
  `orchestrator-guard` tokenizer now emits a third word (`message` | `file` | `none`) and
  `hooks/1-generic/orchestrator-guard-impl.sh` blocks `git commit -m`/`-F` whose subject starts
  at byte 0 with `EF BB BF` (exit 2) — even with a `git` sentinel and before the strict-mode
  early exit. Rejected, not stripped: the hook only sees the Bash command string. The gate is
  scoped to `commit` and only matches a BOM at the very start of the message or message file.
  Detection also covers ANSI-C quoting (`-m $'\uFEFF…'` / `$'\xEF\xBB\xBF…'`), combined
  short-option clusters (`-am`, `-aF`) and glued short forms (`-m<msg>`, `-am<msg>`, `-aF<file>`),
  while a normal message that merely starts with a literal `$` is not a false positive.
- **KimiCode `mcp.json` inline env-var expansion flagged for manual validation (#843 F7 / AC-8)**:
  the committed `.kimi-code/mcp.json` is emitted with inline `${VAR}` references and no secrets
  file, but whether Kimi Code expands inline env vars could not be verified from the repository.
  The `kimi-json` serialization path now emits one actionable warning per affected server (naming
  the file and the server) stating that the inline expansion is UNVERIFIED and pointing at the
  Kimi-native `bearerTokenEnvVar` + `env` indirection or manual validation. The warning is
  format-keyed (never provider-name keyed), adds no `log.action` (so `--check` stays rc 0), is
  deduplicated by `SyncLog`, and leaves the emitted JSON shape byte-identical.
  `docs/providers/kimi-code.md` §MCP documents the resolution.

## [2.0.0-beta.1] - 2026-10-03

### Added
- **Four AI-agent roles, anchored in a 50-book literature analysis (27 Manning + 23 Humble/Packt)**:
  - `llm-evaluator` (1.0.0) — measures model/agent output against a golden dataset: offline eval
    suite, validated LLM-as-judge, rubrics, task-success metrics, regression gates on prompt/model
    change. Applies the zero-product aggregation rule (Lee, *LLM Evaluation and Alignment*, ch. 2.1.4)
    so a failed quality dimension cannot be averaged away, and classifies a task as closed- or
    open-domain before choosing a verifier (ch. 5.1). Rubric/checklist distinction per Nassery,
    *AI Model Evaluation*, ch. 10.2.3.
  - `rag-engineer` (1.0.0) — retrieval pipelines: chunking trade-offs, embedding-model choice,
    hybrid retrieval (BM25 + vector), reranking, query rewriting, retrieval eval sets
    (recall@k/MRR/NDCG). Single-responsibility staging per Melillo, *Learn AI Data Engineering*,
    ch. 12.1.2.
  - `ai-governance-engineer` (1.0.0) — model-risk governance: AI risk classification, model/system
    cards, bias assessment across segments, EU AI Act / NIST AI RMF mapping, and decision records.
    Reuses the existing RCM and control-mapping method rather than rebuilding it. Per Bozdag/Bennati,
    *AI Governance*, ch. 1.3 ("building governance for uncertainty, not pretending uncertainty
    doesn't exist") and ch. 4.3.1 (decision records as the transparency artefact).
  - `ai-observability-engineer` (1.0.0) — agent-behaviour SLIs: task success rate, reasoning quality
    (5–10 % human-reviewed sampling, a *leading* indicator), approval request rate, plus per-task
    token cost, latency and drift detection. SLI definitions per *The Ultimate AI Guide for Linux
    Engineers* (Humble), ch. 6.
  - New review-rules domain `config/review-rules/ai.yaml` with 8 rules (AI-01…AI-08), including the
    two literature-anchored anti-patterns for AI-generated code: happy-path code (Morgan,
    *Coding with AI*, ch. 5) and symptom-fix-instead-of-root-cause (ch. 6).
- **`risk-based-audit-planner` role (PR #822)**: new 1-generic template
  `agents/1-generic/risk-based-audit-planner.md` for risk-based audit scoping — auditable area to
  objectives, risks, key controls and tests (risk control matrix) with inherent/residual risk, scope,
  timing and resource plan.
- **`control-framework-assessor` role (PR #822)**: new 1-generic template
  `agents/1-generic/control-framework-assessor.md` assessing governance, risk and control processes
  against a named framework (COSO ICIF, COBIT, CARES/Standard 2120, ITGCs), with analytics/CAAT
  evidence over full populations instead of samples.
- **`fraud-risk-assessor` role (PR #824)**: new 1-generic template
  `agents/1-generic/fraud-risk-assessor.md` assessing occupational fraud risk and appraising the
  anti-fraud program across deterrence, prevention, detection and investigation — scenarios built on
  the Fraud Triangle/Hexagon, red-flag indicators and the reporting channel, with inherent and
  residual exposure rated. Read-only and prospective: no investigation, no accusation, no risk
  management.
- **Provider-agnostic artifact validation (`scripts/lib/artifact_validate.py`)** (#845):
  `validate_toml`, `validate_frontmatter` and `validate_json_document` check every generated
  artifact against its declared contract (`allowed-fields` / `reject-fields`, TOML parse, Opencode
  v2 JSON nesting). The same validators feed `agent_sync._finalize_agent_content` and the two
  consistency modules `consistency/artifact_contracts.py` and `consistency/model_contracts.py`,
  both registered in `consistency-check.py`; a corrupted fixture yields an ERROR and a model outside
  a configured `model-catalog` is fail-loud.
- **`config/provider-migrations.yaml` migration map** (#845): ordered write-new → verify →
  backup-old → remove-old path migrations with backup-first managed deletes (byte-exact
  `.sync-backup-<ts>` sibling, rollback by rename) while user-authored files are never removed.
  Dispatch is on the map plus the named bool flag, never on a provider name.
- **New provider contract keys** (#845): `config/ai-providers.yaml` gains `agent-discovery`,
  `surface-version`, `model-format`, `model-catalog`, `primary-role`, `model-literal`,
  `agent-transform.{tools-format,tool-name-map,allowed-fields,reject-fields,frontmatter-mechanism}`
  and `mcp-config.format` (`opencode-json`, `opencode-json-v2`, `antigravity-mcp-json`, `kimi-json`,
  `codex-toml-mcp`, `continue-yaml`); `config/provider-capabilities.yaml` gains the `skills`,
  `artifact-validation`, `artifact-validation-reason` and `mcp-remote-transport` flags (an
  `artifact-validation: false` requires a non-empty reason).
- **Opencode v2 opt-in surface** (#845): `surface-version: v2` selects `mcp-config.surface-formats`
  → `opencode-json-v2` (nested `mcp.servers`, no flat `mcp`) and `agent-transform.surface-mechanisms`
  → `opencode-native-v2`; the `primary-role` (`orchestrator`) is emitted as `mode: primary` with
  `default_agent` set, all other agents as `mode: subagent`. `v1` remains the default and its output
  is byte-frozen; the default flip is reserved for a future MAJOR.
- **Antigravity discovery gated by `agent-discovery`** (#845): the bool flag (default `false`) gates
  the `.agents/{agents,rules,skills}` discovery surface and `.agents/mcp_config.json`; the shipped
  default keeps the current `.gemini/*` paths byte-for-byte. Antigravity emits `model: inherit` and
  its MCP servers carry `serverUrl`.
- **KimiCode model namespace** (#845): every emitted Kimi model carries the `kimi-code/{model}`
  prefix and resolves through the `model-catalog`; a bare ID outside the catalog is a fail-loud
  consistency finding.
- **Mammouth reads `AGENTS.md`** (#845): `context_file`/`context_adapter_file` point at `AGENTS.md`
  and the `MAMMOUTH.md` artifact plus its routing entry are retired.
- **Codex TOML singleton-in-body fix** (#845): singleton blocks are emitted inside the agent body
  before serialisation, so the previously invalid `agent-meta-manager.toml` and
  `knowledge-curator.toml` are valid TOML; Codex MCP headers use `http_headers`.
- **Continue config validity** (#845): the generated `.continue/config.local.yaml` carries
  `name`/`version` (schema-valid), the invalid `roles: [..., "agent"]` enum value and the dead
  top-level `agents:` block are removed/corrected, and MCP request headers use
  `requestOptions.headers`.
- **Config-backed pipeline notation** (#845): `config/delegation-syntax.yaml` is the single source
  for provider notation, a missing block fails loud instead of falling back to the Opencode `task()`
  default, and Copilot is added to the provider registry.
- **Provider-audit scenarios 64–72** (#845): nine executable scenarios (Codex TOML validity,
  KimiCode model namespace, Mammouth tools map, Copilot artifact paths, Antigravity discovery paths,
  Opencode v2 surface, bootstrap marker convergence, all-provider `--check` idempotency, Continue
  config validity), each with its own assert script and a scenario-registry row.
- **Provider-agnostic sweep guard** (#845): `tests/test_provider_agnostic_dispatch.py` sweeps all of
  `scripts/lib/**/*.py` for `if provider ==` / provider-name literals and for `surface-version`
  comparisons in writer code.
- **Capability-gated intent-routing mandate (#264)**: `route_intent` is only mandated
  in the orchestrator's §3 when the harness registers it as a callable tool
  (`route_intent_tool` in `config/provider-capabilities.yaml`); otherwise the
  orchestrator derives the route from the generated routing rules and must not invent
  a tool call. All 9 providers ship explicit `route_intent_tool: false` (conservative;
  a live `route_intent` acceptance proof is required to flip one to `true`), so no
  runtime blocks on an unregistered tool.

### Changed
- **Multi-line `variables:` values now keep the indentation of their use site (consumer-visible
  only if you set multi-line values)**: a multi-line value substituted at an *indented*
  placeholder is emitted with every content line carrying the placeholder's indentation —
  previously only the first line did. The affected production placeholders are
  `EXTRA_VOLUMES` / `EXTRA_ENV_VARS` / `EXTRA_VOLUME_DEFINITIONS` in
  `agents/2-platform/sharkord-docker.md` and `GH_ASSETS` in
  `agents/2-platform/sharkord-release.md` (both files have no `extends:`, so their body is
  not YAML-dedented before substitution). For docker-compose list items and shell line
  continuations this is a correction; blank lines stay blank, so no trailing whitespace is
  emitted. Single-line values and column-0 / inline placeholders are unchanged — the default
  render stays byte-identical.
- **Review rule indexes carry `blocking` and `claim_type` per rule** (`backend`, `frontend`,
  `database`, `security`, `ui`, plus the new `ai` domain). `blocking` marks whether a finding must
  be resolved before merge; `claim_type` separates findings that are falsifiable from those needing
  expert judgement. Both follow the "comment signals" taxonomy in Braganza, *"Looks Good to Me"*,
  ch. 6 — which reports the author's team **abandoning** MoSCoW because the Must/Should boundary
  proved too blurry, in favour of explicit needs-change / levelup / nitpick signals.
- **DoD presets `full` and `spec-driven` activate `ai-security-review`, `prompt-governance` and
  `lifecycle-ownership`.** These three flags were `false` in all seven presets, which meant the
  existing AI roles could never run in a default configuration. The five lighter presets are
  unchanged.
- **Eight existing roles strengthened with literature-anchored rules** (each 1–2 sentences, no
  rewrites, each with a version bump): `validator` and `se-verifier` (verifiable-vs-plausible
  distinction and the zero-product rule for L1–Ln), `principal-developer` (context over syntax as
  the reason this tier exists), `code-reviewer` (per-finding blocking level and claim type),
  `prompt-engineer` (the three guardrail classes — security boundaries, behavioural limits, scope
  restrictions — plus the counterweight that no universal prompt formula exists), `sre-engineer`
  (hands the agent-behaviour SLI family to `ai-observability-engineer`), `data-engineer` (declares
  the RAG/embedding gap and hands it to `rag-engineer`), `orchestrator` (single-responsibility
  justification and review-loop governance), `api-specialist` (Swiss-Army-Knife rule and the MCP
  N×M boundary — MCP standardises the interface contract, not the tool semantics).
- **Registry wiring for the new roles**: `llm-evaluator`, `rag-engineer`, `ai-governance-engineer`
  and `ai-observability-engineer` are registered in `config/role-defaults.yaml` with routing
  keywords, timeouts and handoff contracts; `prompt-engineer` gained its first `handoff` block, and
  `developer`, `data-engineer`, `sre-engineer`, `feedback` and `control-framework-assessor` now
  declare the new contracts as inputs so no handoff is silent.
- **Role activation is gate-driven for `validator` and the developer tiers (consumer-visible —
  audit your `project.yaml` before upgrading)**: the per-role activation decision now resolves
  from the single `activation_groups` default table in `config/role-defaults.yaml` instead of the
  historic name-prefix heuristic. Two defaults are off unless the project opts in:
  - `validator` is gated by `roles_membership: any [validator]`. A project whose `project.yaml`
    has **no** `roles:` list (the key is optional in `config/project-config.schema.json`) used to
    get a generated `validator.md` anyway — every role outside the `se-`/`knowledge-` prefixes was
    unconditionally enabled. It is no longer generated unless `validator` is listed.
  - `principal-developer` is now a member of the `developer_tiers` group
    (`role_patterns: [junior-developer, senior-developer, principal-developer]`). The membership
    change is routing-side; it also reaches the **generation** path, so a project listing
    `principal-developer` without `junior-developer` and `senior-developer` (the `mode: all`
    predicate) loses the generated file.
  No project.yaml change is required for projects that already list their roles explicitly;
  run `sync.py --validate` after upgrading to see which roles the gates drop.
- **Breaking — Copilot artifact paths migrated default-on (consumer-visible — re-run `sync.py`
  after upgrading)**: Copilot's generated artifacts move to `.github/agents/*.agent.md`. The legacy
  `.github/copilot/agents/` and `.github/copilot/rules/` directories and `.github/copilot/COPILOT.md`
  are removed backup-first by the migration map (`config/provider-migrations.yaml`, no flag), so the
  old paths disappear for consumers who do not regenerate. This default-on removal is the reason this
  release is a MAJOR bump.
- **Sync-time validation is fail-loud (`--check`/`--validate` rc policy)** (#845): an artifact
  contract violation makes `sync.py --validate` return rc 1 (a normal sync stays rc 0 and logs
  `[WARN] artifact-contract:`), and the permanent `--check` false-positives plus the entry-file
  run1→run2 drift are fixed — after a clean scratch sync `--check` is rc 0 and
  `sha256(run1) == sha256(run2)` (a managed-block edit is rc 1, an out-of-block edit rc 0).
- **Transform and model contracts** (#845): Mammouth `tools:` is emitted as a map (never a YAML list),
  Antigravity tool names resolve through the data-driven `tool-name-map` (`Read`→`view_file`,
  `Write`→`replace_file_content`, `Grep`→`grep_search`, `Bash`→`run_command`), and `resolve_model`
  applies `model-format` exactly once with `ai-providers.yaml model-tiers` authoritative over preset
  tiers.
- **Bootstrap markers are scoped per provider** (#845): Gemini and ZCode each carry one scoped marker
  pair (fixing the marker collision), the legacy unscoped pair is migrated and rebuilt per provider,
  scoped markers of inactive providers are removed, and user notes outside the markers survive.
- **Path migration and pending-write stabilisation** (#845): generated files move write-new → verify
  → backup-old → remove-old with a production-wired final-content diff; Gemini discovery paths
  migrate only when `agent-discovery` is enabled.
- **Provider-neutral template body references** (#845): the five `.claude/`-prefixed refs in
  `agent-meta-manager`, `agent-meta-scout` and `release` are rephrased provider-neutrally and no
  longer appear in non-Claude generated bodies.
- **Regenerated 27-file artifact drift** (#845): the repo is drift-free (`sync.py --check` rc 0) with
  the new `{{AGENT_META_VERSION}}` embedded in every generated artifact.

## [1.2.0-beta.2] - 2026-09-13

### Added
- **Native Spec/Plan workflow**: requests are classified up front (Spike / Bounded /
  Architectural) and routed through an explicit approval gate before implementation. Plans are
  authored against a fixed contract, tracked in a plan-ledger, and pipelines act as the single
  routing source. Request grouping is configurable via `config/spec-plan-groups.yaml` and
  resolved by a bundle resolver; `sync.py --validate-spec-plan` validates the configuration.
  Artifacts use provider-neutral paths (`docs/specs`, `docs/plans`, `docs/spikes`), and a
  coverage matrix maps requests to the plan/spec artifacts they produce.
- **Progress and ledger system**: sessions automatically re-hydrate and resume from the persisted
  progress state, backed by stable cross-session plan/task identities. A machine-written plan
  ledger with a drift check keeps plan status honest, a two-stage task review with a rounds cap
  gates task completion, and a mandatory root-cause gate precedes every bugfix.
- **Configurable progress and checkpoint paths**: new `progress.dir` and
  `progress.checkpoint-dir` project keys (defaults `.meta-viz/progress` and
  `.meta-viz/checkpoints`) let projects relocate the runtime progress store and the
  per-session checkpoint files; relative paths resolve against the project root, and the
  framework defaults keep the historical layout.

## [1.2.0] — 2026-09-12

### Added
- **Repo-Containment PreToolUse hooks (`repo-containment.sh`, `repo-containment-impl.sh`)**: wrapper/impl pair confining Write/Edit to the project root, with the `.tmp` scratch sink as the sanctioned exception (PR #781).
- **Provider-agnostic `commands` capability for all 9 providers (#735, #743)**: added a
  `commands` flag to `config/provider-capabilities.yaml` (Claude/Gemini/Opencode/Continue `true`;
  Copilot/Mammouth/Codex/ZCode/KimiCode explicit `false`), replacing 22 `if provider ==`
  equality branches (AST-verified: 0 remaining) with capability-driven dispatch.
- **Checkpointing and per-provider chat push (#743)**: wired `CHECKPOINTING_BLOCK` into
  `agents/1-generic/orchestrator.md` and its snippet (`true` renders, `false` suppresses);
  chat push is now resolved per provider via the `hook_protocol` capability instead of a
  global hook-support check.
- **Backup-before-overwrite for drifted generated files (#734)**: new `backup_drifted_files()`
  in `scripts/lib/generated_file_drift.py` writes a `.sync-backup-<YYYYmmdd-HHMMSS>` sibling
  before overwriting a drifted file (fail-soft; no-op in dry-run). A managed `.gitignore`
  entry `*.sync-backup-*` keeps the backups untracked.
- **Admin-UI writable config sections and accessibility (#730)**: `scripts/admin-server.py`
  accepts `hooks`, `debug-mode`, `tier-overrides`, `mcp-role-overrides` and `backup` as
  writable sections; `docs/ui/admin-ui.html` gains views for them plus labels, `aria-live`,
  focus handling and visible save errors.
- **Reverse role-registry drift check (#736)**: `--audit-config` now reports
  `role_defaults_without_template` for registry roles whose template file is missing.
- **Subagent permission policy and Admin-UI Git/Auto-Commit sections (#768)**: new
  `subagent_permissions` mode (`strict`/`warn`/`off`, default `off`, provider overrides)
  wired into prompt rendering, the sync validator and the consistency check (declarative,
  no runtime dispatch gate); the Admin UI gains Subagent-Permissions, Git and Auto-Commit
  sections backed by a new top-level `git` config block whose values are the canonical
  source of the generated `GIT_*` variables.
- **Opt-in `agent-meta` README version badge (#782)**: new `readme.badges` type
  `agent-meta`, rendered from the sync-embedded `{{AGENT_META_VERSION}}` by the
  `documenter` role (single writer); unknown values render as `unknown` and link to
  `/releases`.
- **HACS entity-name localization contract and rename migration (#763)**: 2-platform HACS
  rules now require `_attr_has_entity_name`/`_attr_translation_key` (hardcoded
  `_attr_name`/`name` literals banned) and an entity-registry rename migration
  (`async_migrate_entries`) as a MAJOR/breaking-change trigger; `hacs-code-reviewer` 2.0.0,
  `hacs-release` 1.1.0, `hacs-developer` 1.3.0 plus scenario 49.
- **Conventions-migration framework, HACS developer guide, quality-gate docs and browser
  editor tests (#742, #726, #675, #677, #318)**: extensible `config/conventions-presets.yaml`
  framework with a duplicate-safe `exact-timestamp` release cutoff (#726); HACS
  integration-development rule and scaffolding-agent updates (#675, #728, #729);
  quality-gate/release-candidate pipeline documentation (#677); Playwright browser tests for
  the admin project form editors (#318).

### Changed
- **Repo-Containment ("prison mode") is active by default (behavior change)**: agent write
  access is now confined to the project root, with the auto-provisioned `.tmp` scratch sink as
  the only sanctioned exception. On the next sync, hook-capable **active** providers
  register the `repo_containment` PreToolUse hook, so existing projects get a blocking guard
  without opting in. Opt out per project with `repo_containment.enabled: false` in
  `.meta-config/project.yaml`, or per provider with
  `repo_containment.provider-overrides.<Provider>.enabled: false`. The first sync materializes
  an explicit `repo_containment` block (defaults `enabled: true` plus tmp-sink defaults) into
  `.meta-config/project.yaml` when it is missing — idempotent, and it makes both the behavior
  change and the opt-out visible instead of hiding them behind a schema default.
- **Null config blocks, version and provider enum (#741, #731, #732)**: explicit `null`
  blocks (e.g. `project: null`) are normalized so config loading no longer raises
  `AttributeError`; the `agent-meta-version` default is derived from `VERSION`; the
  `ai-providers` enum is generated from `config/provider-capabilities.yaml` (9/9). An unknown
  provider is now rejected with a clear error instead of silently falling back to Claude.
- **Config defaults and warnings hardening (#733, #737, #736)**: added `_VARIABLE_FALLBACKS`
  for the 8 leaking variables (`COMMUNICATION_LANGUAGE`, `USER_INPUT_LANGUAGE`,
  `DOCS_LANGUAGE`, `INTERNAL_DOCS_LANGUAGE`, `CODE_LANGUAGE`, `PROJECT_GOAL`,
  `PROJECT_LANGUAGES`, `CODE_CONVENTIONS`); `fill_defaults()` now populates `project.short`;
  removed the stale `feature` role reference and documented `provider-expert` as a wrapper
  base (not a selectable role).
- **CI scenario and drift gates (#740, #739)**: corrected scenario 21 to the mode-independent
  auto-commit contract and wired the scenario suite into CI; added `sync.py --check` to
  `validate.yml`; added `VERSION`/`CHANGELOG` to the `orchestration-test.yml` paths-filter.
- **LF enforcement for orchestrator-guard hooks (#712)**: added a `.gitattributes` rule for
  `hooks/1-generic/orchestrator-guard*.sh`.
- **Reproducible `AGENT_META_DATE` (#752)**: the generated date resolves via
  `SOURCE_DATE_EPOCH`, then the release date from `CHANGELOG.md`, then `now()`.

### Fixed
- **`--check` false-positive drift on absent provider roots (#752)**: `sync.py --check` no
  longer counts legitimately absent gitignored provider target roots as drift (fail-open);
  the direct-writer paths were aligned to match.
- **Silent admin config rejection and partial writes (#730)**: writes to non-writable
  sections now return an explicit 4xx instead of being silently dropped, and the previously
  discarded `PUT /api/config/project` merge result is now validated and persisted.
- **Inverted jsonschema hint (#737)**: corrected the warning that instructed users to
  "fix or install jsonschema" in the wrong direction.
- **`--audit-config` side effects removed (#738)**: `--audit-config` is now read-only
  (`_SyncContext.read_only`) and no longer creates `env.*` or `sync.log` files.

## [1.1.0] — 2026-09-10

### Added
- **Platform-preset cascade for project.yaml defaults (#709)**: new `platform` key
  in `project.yaml` defines a per-provider hierarchy of preset templates (e.g.,
  Claude defaults differ from Gemini defaults). Cascade resolves in order:
  provider-default YAML → global platform bundle → project config, allowing
  projects to opt into sensible provider-specific defaults without boilerplate.
- **Provider-neutral live progress channel (#721)**: new `.meta-viz/progress/current.md`
  file (moved from `.claude/progress/`, now provider-neutral). Tier-A providers
  (Claude, Gemini with verified hook protocols) write a cumulative session table;
  Tier-B providers (all others) append new checkpoints with automatic rotation at 200KB.
  Human-readable `Agent | Task | Status | Pipeline/Stage` format, written on every
  checkpoint save (issue #682 §6).
- **Scenario testing catalog expansion**: 48 new scenarios in `tests/scenarios/`
  covering representative provider/preset/feature combinations. All 21 core scenarios
  now include file-existence assertions.

### Fixed
- **Security: auto_commit YAML-bool trap, broken backup log stub (#700)**: fixed
  a parsing bug where `auto_commit: yes`/`no` (YAML booleans) were silently converted
  to `true`/`false`, breaking admin-server logs and DoD output format. Also fixed
  missing backup-log timestamp stub that could cause fatal JSON parse errors on rollback.
- **reconcile use-orchestrator.md with AUTO_COMMIT_BLOCK guard + admin-server FD leaks
  (#704)**: corrected the documented orchestrator responsibility set to match the
  AutoCommitBlockGuard activation; fixed file descriptor leaks in admin-server
  daemonization that prevented graceful shutdown and log rotation.
- **compute eligible_roles independent of auto-commit mode (#706)**: role eligibility
  (which write-capable agents can commit) is now computed at role-load time independent
  of auto_commit config, fixing a regression where role eligibility could flip unexpectedly
  during config validation runs.
- **Hook enablement consistency checks (#712, #714)**: added `check_hook_enablement_consistency`
  to `sync.py --validate`. Hooks marked enabled (in their own YAML header or via project.yaml
  override) but missing from disk (#712) or unregistered in provider registration artifacts
  (#714) now fail validation with clear diagnostics, preventing silently-broken hooks.
- **warn when a pre-existing rule shadows gitignore block (#713)**: added `detect_shadowed_provider_roots`
  to gitignore sync stage. When a managed provider block is disabled, any pre-existing rule
  that still matches the provider's agents_dir is now flagged with a warning, preventing
  silent untracking of generated output.
- **render actual PROJECT_STRUCTURE in full-mode CLAUDE.md (#715)**: full-mode context files
  now emit the actual `{{PROJECT_STRUCTURE}}` value when set, instead of just a generic lazy-load
  pointer. Compact mode preserves the byte-for-byte #437 pinned behavior.
- **force literal-block YAML style for multiline values (#717)**: PyYAML's default folding
  of embedded newlines to spaces in multiline strings is now overridden to preserve formatting
  in generated `.mcp.json` and other multiline configs.
- **warn (never remove) stale mcpServers key, flag secrets (#719)**: stale `mcpServers` keys
  from before the `.mcp.json` migration are now flagged for manual cleanup (never auto-removed).
  Literal secrets (Bearer tokens, API keys) in the key are escalated to `[SECURITY]` warnings.
- **plugin status experimental instead of FAIL (#701)**: local setup gaps (missing plugin deps,
  unresolved `snippet://` references) are now marked `Experimental` instead of `FAIL`, allowing
  plugin use to proceed while flagging incomplete setups in validation reports.
- **classify FileNotFoundError and unresolved secrets as UNAVAILABLE (#725)**: fixed sync
  pipeline failure classifications. `FileNotFoundError` on template/rule reads and unresolved
  secret placeholders now correctly report as `UNAVAILABLE` (data problem) not `ERROR` (internal bug),
  improving remediation diagnostics.

## [1.0.0] — 2026-09-08

### Changed
- First stable release — agent-meta exits its 0.x beta series.

### Added
- **Auto-commit tiers (#694)**: opt-in `auto_commit` config (`off`/`suggest`/
  `auto`/`custom`) lets write-capable agents commit directly instead of always
  delegating to the `git` role. `suggest` has agents propose a commit message
  in their own report (never blocking, never running git itself); `auto`
  commits when any of 5 selectable trigger conditions fires
  (`task-boundary`, `per-edit`, `context-pressure`, `file-count-threshold`,
  `custom`); `custom` hands the entire decision to a project script. Role
  eligibility is capability-derived (Edit/Write in a role's own template
  `tools:`, never a hand-maintained list). Enforced two ways: prompt
  instructions on all 9 providers, plus hook authorization
  (`orchestrator-guard-impl.sh` v1.2.0) on the 4 providers with PreToolUse
  hook support (Claude, Gemini, Mammouth, Codex) via a generated
  `.meta-config/auto-commit-allowlist.json`. `push`/`tag`/branch management
  remain exclusively the `git` role's job; the destructive-operation gate
  (issue #516) is completely unaffected. Optional secret scan
  (`sync.py --scan-staged`, `secret_scan: true` default) was declared for
  auto/custom commits but had no caller until #1482 (see Unreleased).

## [0.101.0-beta.6] — 2026-09-07

### Added
- **Scenario-testing catalog & `agent-meta-manager` schema audit** (#690): new
  `tests/scenarios/` catalog (`registry.md`, `run.sh`, 17 `project.yaml` configs)
  covering representative provider/preset/feature combinations for manual and
  CI-adjacent smoke testing. `agent-meta-manager.md` audited against the full
  `project.yaml` schema — it previously documented only ~10 of the 58 top-level
  keys and never mentioned `sync.py --validate`; both fixed with new workflow
  sections that point the agent at the schema as the authority and make
  `--validate` mandatory after any `project.yaml` change.
- **Governance quick-wins (#682)**: README structure standard (`readme.badges`/
  `readme.warnings`/`readme.sections` in `project.yaml`, new
  `templates/configs/README-template.md`, additive `documenter.md` §5 rewrite —
  same managed-block, non-overwriting principle as `.gitignore`); `.gitignore`
  now protects every active provider's own context file (`CLAUDE.md`,
  `AGENTS.md`, `MAMMOUTH.md`, ...) from the `settings` category unconditionally,
  fixing a bug where only Claude's context file was ever exempted; `sync.py
  --setup` offers (not silently defaults) typical secret-pattern `.gitignore`
  entries (`.env*`, `*.pem`, `*.key`, `credentials*.json`, `secret*.y*ml`);
  mandatory orchestrator status-table reporting after every batch member and
  BARRIER point (issue #678, new `snippets/orchestrator/status-table.md`,
  `{{STATUS_TABLE_BLOCK}}` in both `use-orchestrator.md` and `orchestrator.md`);
  `CheckpointStore.save_checkpoint()` now also overwrites
  `.claude/progress/current.md` with a human-readable, non-historized
  `Agent | Task | Status` snapshot.
- **Generated-file drift detection**: `sync.py` now warns when a generated file
  (agent/rule/hook/command/skill/pipeline-detail) was manually edited since the last
  sync -- the file is still regenerated as usual, this is warn-only. New
  `scripts/lib/generated_file_drift.py` compares each active provider's managed
  files against a content-hash baseline (`.meta-config/generated-file-hashes.json`)
  before the write stage, then recaptures the baseline after every writer has run.
  Enabled by default; set `drift-detection.enabled: false` in `project.yaml` to
  disable. Expected manual edits can be silenced via glob patterns in
  `.meta-config/drift-allowlist.yaml`.
- **Central orchestrator prompt consolidation for the phase-4b backends** (#264, #265,
  #266, #267, #506): `template-orchestrator` (v7.12.0 → v7.13.0) merges all five
  prepared handoff notes into one coherent prompt. §3 intent routing now references
  the generated `route_intent` tool definition via the new `{{INTENT_ROUTING_TOOLS}}`
  placeholder (#264 — prose routing table removed, data lives in the structured
  definition; §4 routing policy points at `routing.rules` instead of duplicating
  keywords). §6 FANOUT/PARALLEL_GROUP dispatch mechanics are capability-gated via the
  existing PAL placeholders (`{{#if PAL_FANOUT}}` block renders each provider's
  verified batched-dispatch / explicit-collect / sequential-fallback patterns — no
  invented `fanout()` tool) plus static pre-dispatch validation wording (#265); the
  "Parallel" line now defers to the static file-affinity analysis
  (`scripts/lib/file_affinity.check_file_overlap`) instead of telling the model to
  guess overlaps (#266). §7 BARRIER protocol documents results-as-tool-data, the
  status-aware `||| agent=... |||` wrapper, the "exactly N tool responses" completion
  rule, partial handling and the hard-interrupt semantics (#265). §9 adds the
  Summarization-as-a-Contract section: compact worker summaries only, raw output
  archived via `CheckpointStore.save_raw_output` under
  `.meta-viz/checkpoints/<session-id>/`, never re-requested (#267). §6 documents the
  sync-call contract for orchestrator↔worker expectations (#506). Placeholder wiring:
  `build_variables()` prerenders the per-provider routing tool definition
  (`_INTENT_ROUTING_TOOL_DEFS`), `agent_sync._build_provider_vars()` resolves it per
  synced provider (empty for providers without a `handoff_format` capability —
  fail-soft, drift surfaces via the consistency checks), placeholder registered in
  `placeholders._BUILTIN_VARS`.
- **FANOUT/BARRIER backend contract — plan, validation, capability flags** (#265):
  generation-time half of the hard-interrupt reframe (design spike
  `docs/spikes/2026-09-06-issue-265-async-fanout-spike.md`). New
  `scripts/lib/orchestration.py` (FanoutTask/FanoutPlan/BarrierEntry/BarrierResult,
  `validate_plan` with cycle/deadlock/over-commitment/file-overlap checks,
  `execute_plan` over an injected `Dispatcher` seam, #267-compatible
  `summarize_result`, §7-compatible `render_barrier_result`); capability keys
  `fanout_mechanism` + `barrier_collect` in `config/provider-capabilities.yaml`
  for all 9 providers (getter trio in `delegation_syntax.py`); dry-run engine
  repurposed as plan validator (hardcoded provider list removed — capability
  lookup); new post-sync drift check `scripts/lib/consistency/fanout_contracts.py`;
  delegation-syntax ZCode/Copilot fanout text aligned to sequential-fallback.
  Runtime dispatch/injection stays a documented harness dependency.
- **Static file-affinity analysis for pre-dispatch overlap checks** (#266): new
  `scripts/lib/file_affinity.py` — deterministic task-level analysis (stdlib-only)
  replacing the LLM-guided "check file ranges for overlap" step before FANOUT /
  PARALLEL_GROUP dispatch. `check_file_overlap()` returns the #266 result dict
  (`{"safe": [...], "conflict": [(task_a, task_b, [files]), ...]}`) from a 4-step
  pass (regex file references, Python-AST symbol index, Markdown/YAML
  doc-reference pass, import-graph via `analysis.FileAffinityAnalyzer`);
  `extract_file_references()` and `format_overlap_report()` support the callers;
  the `BOUNDARY_NOTE` constant documents the boundary — analysis here, real
  enforcement (call before actual dispatch) harness-side. The dry-run engine
  (`tests/orchestration/dry_run/engine.py`) sequentializes conflicted tasks before
  simulated FANOUT/PARALLEL_GROUP; `orchestration.validate_plan` consumes the
  result via its `file_overlap` seam.
- **Raw-output archive for Summarization-as-a-Contract** (#267): `CheckpointStore`
  gains a two-level session layout — `<session-id>.json` (structured checkpoints,
  summaries) plus a `<session-id>/` directory holding the COMPLETE raw worker
  output per task. New API: `save_raw_output()` (append-only, uuid suffix,
  filename sanitization), `load_raw_output()` (fail-soft), `list_raw_outputs()`;
  the module archives bytes only (harness boundary per docstring — BARRIER parsing
  and raw-output stripping stay harness-side). #267's summarization contract itself
  ships with the #265 backend (`orchestration.summarize_result`, `execute_plan`
  store/session wiring) and the orchestrator §9 section above.
- **Intent routing as structured tool definitions** (#264): the per-provider
  `route_intent` tool definition is generated data, not prose —
  `build_routing_tool_definitions_for_providers()` /
  `render_routing_tool_definition()` (`scripts/lib/agents.py`) serialize it
  mechanism-keyed on the provider's `handoff_format` capability key (fail-closed
  on unknown formats; empty string for providers without `handoff_format` —
  currently never visible, every provider defines one). The template side
  (`{{INTENT_ROUTING_TOOLS}}` wiring, §3 rewrite) ships with the orchestrator
  consolidation above; consuming the definition as a callable tool is
  provider/harness behavior (documented follow-up).
- **Background-Process Guard for all Bash-capable agents** (#506): every
  `1-generic` template with shell/container capability in its `tools` list
  (48 templates, each bumped minor) now carries an `<output-guard>` section —
  an agent that starts a background process MUST actively wait for its
  completion within its own turn (`docker wait`, polling with timeout,
  synchronous blocking). Its turn must NEVER end on a "waiting" placeholder:
  the final tool result is the only channel to deliver evidence and exit
  codes to a synchronous caller — there is no reactivation after the turn.
  Concrete blocking examples included: `docker wait` pattern (tester,
  docker, devops-engineer, e2e-tester) and a polling loop with timeout
  (developer, code-reviewer).
- **Post-merge branch cleanup for the generic `git` agent** (#496): after a successful
  merge, `template-git` (v1.5.0 → v1.6.0) now offers to clean up the merged source
  branch — list merged candidates (local + remote), verify merged state
  (`git merge-base --is-ancestor`), signal-based keep/delete decision (open TODOs,
  disabled code, "Phase 2"/follow-up hints → keep; default delete) with user
  confirmation, safe local delete (`git branch -d`, never `-D`), remote delete
  (`git push origin --delete`) only after explicit user confirmation, hard safety
  rules (never `origin/main`, `origin/HEAD`, unverified branches, force flags) and
  stash protection for dirty working trees. Restores behavior lost in the a0886e1d
  XML consolidation (originally delivered via Issue #52).
- **`ai-security-guardian` agent** (#667): AI-specific security risk detection for
  AI-generated code — hallucinated dependencies (slopsquatting), fabricated IAM
  actions, insecure AI defaults (debug mode, permissive CORS, default credentials),
  brittle conditional security checks, phantom API endpoints and leaked
  training-data patterns. Read-only; complements `security-auditor` (OWASP) and
  `dependency-auditor` (supply chain) rather than replacing them.
- **`prompt-governor` agent** (#668): prompt governance that treats prompts as
  source code — PromptBOM metadata (model + prompt + parameters), append-only
  audit trail, provenance tracking, prompt version drift detection and banned
  unsafe prompting patterns (skip auth, ignore security, bypass validation).
  Read-only on prompts; complements `prompt-engineer` (design) and does not
  replace it.
- **`app-lifecycle-governor` agent** (#669): app lifecycle governance — ownership
  audit with orphan detection, SLA validation, data classification checks,
  lifecycle-stage tracking (prototype → staging → production → deprecated →
  archived) and deprecation-plan verification. Read-only; findings are
  recommendations, not mandates.
- **`test-executor` agent** (#517): lightweight execution-only role for existing
  test suites — born from a ReqogniLoom near-OOM incident (3 parallel design-tier
  test agents on a 5.8 GB host). Cheapest model tier (`nano`), `Read` + `Bash` only,
  no code generation / architecture-context modification / deployment tools.
  Structured result reporting (pass/fail/skip counts, exit codes, stdout excerpts)
  and a mandatory Sync-Turn-Contract (#506): background processes are awaited
  within the turn (`docker wait` / bounded polling) — never ends the turn with a
  "waiting" placeholder. Test design stays with `tester`; delegation guidance in
  `docs/guides/features/agent-delegation-map.md`.
- **Phase-4b documentation** (#264–#267, #506, #517): consolidated harness-dependency
  and follow-up documentation `docs/plans/2026-09-06-issue-674-phase4b-harness-dependencies.md`
  (per issue: implemented in agent-meta vs. harness-side dependency vs. issue-ready
  follow-up items, plus the cross-issue dependency chain — #267 enforcement hangs
  off the #265 backend, #266 enforcement off a harness dispatch hook, #264
  consumption off provider function-calling); design spike #265
  `docs/spikes/2026-09-06-issue-265-async-fanout-spike.md` (§7 = normative harness
  dependency); Phase-4b status note in `docs/plans/2026-09-05-issue-674-roadmap.md`.

## [0.101.0-beta.5] — 2026-09-04

### Fixed
- **Guard security hardening** (#590, #591, #602): three tokenizer/RCE guard fixes (subcommand-hiding, git-mutation detection, validation gaps).
- **Config loader performance** (#553): added `@lru_cache` to five framework config read paths, reducing full test-suite duration from ~404s to ~146s (64% reduction).
- **Environment issue documentation** (#554): documented and isolated environment-specific test behavior.

### Changed
- **Guard trade-off documentation** (#592): tokenizer-based mutation detection documented as convention boundary (fail-closed against accidental misuse, not deliberate bypass).

## [0.101.0-beta.4] — 2026-09-03

### Changed
- **August-Refactoring-Roadmap** (10 waves, #563–#615 et al.): `sync.py`'s `main()`
  if/elif chain replaced by a `_dispatch()` table over `_SyncContext`/`_handle_*`
  handlers; oversized `scripts/lib` modules split along service boundaries
  (Template/Pipeline/Reflection/Models services, Auth/Audit services + route
  tables); several latent import cycles resolved; `admin-server.py`'s
  `RoleDefaultsEditor` (#611) fixed and generalized (clean list/dict-helper
  split, not just patched for the two original repro cases); persistence
  robustness batch (#573, #576, #580, #582, #583, #586, #566, #568, #571,
  #574, #578).
- **Provider-Agnostik-Kampagne** (Waves A–D, #625–#638): new
  `provider-agnostic` lint rule + credo forbidding `if provider == "Name"`
  branching in syncer code (#625, #626); provider truth-source duplication
  eliminated across `scripts/lib` (#627, #628); `provider_transform.py`'s
  6-way provider `elif` replaced by a data-driven `_apply_agent_transform()`
  dispatcher (#629); hook-protocol gating, provider self-health checks and a
  Claude self-lockout fix (#630–#633).

## [0.101.0-beta.3] — 2026-08-27

### Changed
- **Build and version sync** (#latest): rebuilt agent templates via sync.py.

## [0.101.0-beta.2] — 2026-08-26

### Fixed
- **Admin UI usability and documentation improvements** (#545): enhanced user experience
  and updated documentation for the Admin interface.
- **Admin UI critical bugfixes** (#545): resolved agent template resolution bug, fixed
  pricing overlay display for opencode-go models, corrected conventions-overrides rendering,
  and added missing confirmation dialogs.

## [0.101.0-beta.1] — 2026-08-26

### Added
- **Context-file compression** (#540, #543): automatic `context_file` density control via
  `context_file.mode: compact` — instruction-preserving compression that keeps stack,
  build and entry-point values inline while collapsing overviews to pointers. Reduces
  context footprint by ~40–50% for large code bases. Configurable per project via
  `project.yaml` `context_file.mode` or toggle via Admin-UI.

### Fixed
- **Routing evaluation gate hardening** (#537, #538, #539): three CI routing-eval test
  failures from stale Anthropic model IDs and missing intent-routable-signal edge cases.
  All eval test paths now use `models.list()` for live model discovery instead of
  hardcoded IDs; added negative test cases for router confusion scenarios.

## [0.100.0] — 2026-08-23

### Added
- **HACS platform preset** (`feat/hacs-platform`): five `2-platform` agent overrides that
  extend the generic agents via composition and inject HACS-specific rules — `hacs-developer`
  (manifest/hacs.json hygiene, Coordinator/Store architecture, Config/Options-Flow, CI,
  release discipline, debugging checklist), `hacs-code-reviewer` (10-gate checklist),
  `hacs-tester` (HA-free pytest via fake-package, logic-first then E2E),
  `hacs-devops-engineer` (`hacs/action` + `hassfest` CI from day one, release triad),
  `hacs-release` (tag↔manifest sync, `VERSION` only with migrator).

## [0.99.0] — 2026-08-22

### Added
- **Review-Agent Fleet** (#530, #531): four domain reviewers (`frontend-reviewer`,
  `backend-reviewer`, `database-reviewer`, `ui-reviewer`) plus `security-auditor` v2.0.0
  refactor onto the fleet contract — rules-index-driven two-pass reviews with evidence
  schema (rule_id + CWE/OWASP mapping + snippet + fix), ≥80% confidence gate and
  MERGE_SCORE. Ships default rules indexes (`config/review-rules/*.yaml`), the reviewer
  routing matrix (`config/routing/reviewers.yaml`) and explicit model tiers per role.
  Concept and design principles P1–P6: `docs/concepts/planned/review-agent-fleet.md`.

## [0.98.0] — 2026-08-22

### Added
- **`model-inherit-main-chat` super-override mode** (#524, #525): second super-override
  alongside `model-override-all` — all agents inherit the main-chat model instead of a
  fixed model ID (empty `model:` field). Hard per-provider exclusivity against
  `model-override-all` with fail-fast validation (exit 1). Wired through sync resolution
  (`scripts/lib/roles.py`, `scripts/lib/config.py`, `scripts/lib/agents.py`), project.yaml
  schema, Admin-UI toggle and `POST /api/model-inherit` endpoint (provider whitelist),
  template §8b.2 (`agent-meta-manager` v1.13.x) and skill documentation.
- `model-override-all` reversible provider blast (#522): pin every agent of a provider to
  one model via a single project.yaml key (promo/cap mechanism).
- Configurable naming/release convention profiles (#520, #521): per-project commit,
  branch and release naming conventions.

### Fixed
- Review findings for the inherit mode (#525): Continue provider now honors
  inherit-main-chat instead of falling back to role-defaults; admin endpoint validates
  provider keys (400/409 on unknown values); warning on silently ignored per-role
  `model-overrides` under active inherit; corrected conflict-handling note in the
  manager template; negative test coverage for the Continue fallback path.
- Bug batch (#519): preserve user content in CLAUDE.md "Own Notes" section, stale
  skill-repo submodule pin reverted by sync, design-limits documentation.

## [0.97.0] — 2026-08-16

### Fixed
- `hooks/1-generic/orchestrator-guard.sh` (v2.2.0 → v2.3.0): two related BASH_CMD-parsing
  robustness bugs. `statements()` didn't split on newlines (#508) — a multi-line read-only
  command with no `&&`/`;`/`|` between the lines stayed one statement, and `shlex.split()`
  then flattened both lines into a single token stream, so the second line's tokens could be
  misread as positional args to the first line's `git` subcommand (e.g. `git branch
  --show-current` followed by `git status --short` looked like a branch-create mutation) —
  false-positive block. The sentinel-based agent-identity check used `head -n1` on the raw
  command (#503) — a `BASH_CMD` starting with a leading blank line before the
  `#agent-meta:agent=<name>` sentinel made `head -n1` grab the empty first line instead,
  missing the sentinel and incorrectly blocking a legitimate delegated mutation. Both fixed;
  2 new parametrized cases added to `tests/test_orchestrator_guard_hook.py` (30 total).
- Provider frontmatter fields (`version`, `prompt_mode`, `generated-from`) generated by
  `sync.py` rejected outright by some providers/validation layers with a strict
  agent-definition schema — e.g. a Console Go validator in front of an Opencode-shaped agent
  schema (#505). New opt-in `strip_fields` support in `build_frontmatter()` and
  `_transform_frontmatter_for_opencode()` (`scripts/lib/agents.py`), configured per project
  via the existing `provider-options` block in `.meta-config/project.yaml` (same mechanism
  Continue's `generate-prompts`/`prompt-mode` already use — no agent-meta core change needed
  per consumer provider quirk):
  ```yaml
  provider-options:
    Opencode:
      frontmatter-strip-fields: [version, prompt_mode, generated-from]
  ```
  Stripped values are preserved in an `<!-- agent-meta-provenance: ... -->` HTML comment
  right after the frontmatter, so traceability/version-bump enforcement (Hard Invariant #2)
  survives. Default (unset) is unchanged for every provider — fully backward compatible.
  See `docs/providers/multi-provider.md#troubleshooting`. 9 new tests
  (`tests/test_agents_frontmatter.py`).
- Intent-routing keyword `Recherche` in the `concept-development` pipeline's
  `signal_keywords` (`config/role-defaults.yaml`) was semantically too broad and
  intermittently misclassified plain "how does X work?" questions about existing behavior as
  `concept-development` instead of `none` (#498, ~2/3 in a promptfoo routing eval — see
  `tests/routing-llm-eval/catalog.manual.yaml::neg-03`). Narrowed to
  `Architektur-Recherche`. `tests/routing-llm-eval/catalog.generated.yaml` regenerated
  (`python scripts/gen_routing_llm_eval_catalog.py`).

### Added
- Approval gates for quality pipeline stages (`scripts/lib/pipelines.py`): new optional
  `approval_default` (pipeline-level) and `requires_approval` (stage-level, overrides the
  pipeline default) fields in `config/role-defaults.yaml` / `.meta-config/project.yaml`
  overrides. When effectively `true` for a stage, the generated pipeline block gets an
  explicit "wait for user confirmation before this stage starts" instruction, provider-
  independent, purely instructive like the rest of the pipeline notation. Neither field
  set means `false` — no shipped base pipeline sets them, so existing generated output is
  unchanged. Lets projects require sign-off on a planner-produced plan (or any other stage)
  before it drives execution, e.g. via a `feature-lifecycle` `implement`-stage override.
  See `docs/guides/quality-pipelines.md#approval-gates-abnahme`.
- `design-system-architect` and `frontend-component-engineer` agent roles
  (`agents/1-generic/`): closes the gap between `ui-ux-designer`'s design-system schema
  and generic `developer` implementation. `design-system-architect` translates a schema
  into real token artifacts (primitive/semantic/component layers, color-harmony +
  design-time contrast gate, spacing/breakpoint methodology, component-variant contracts,
  motion tokens) — explicitly not a WCAG verdict, that stays with `accessibility-specialist`.
  `frontend-component-engineer` builds production components from screen spec + token/
  variant contract (props contract, mandatory loading/error/empty/success state matrix,
  accessibility baseline, motion/responsive implementation from tokens, test scaffold).
  Registered in `config/role-defaults.yaml` (handoff chain: `ui-ux-designer` ->
  `design-system-architect` -> `frontend-component-engineer` -> `accessibility-specialist`/
  `code-reviewer`/`tester`) and added to `feature-lifecycle`'s `implement`-stage
  `allowed_agents`. See `docs/concepts/planned/ui-expert-agents.md`.
- Pipeline stage-detail rendering now reaches generated agents (previously dead code):
  new `{{PIPELINE_DETAIL_BLOCKS}}` in `agents/1-generic/orchestrator.md` (full inline
  detail for the `ORCH_MODE_STRICT`/`ADVISORY` subagent) and, for the always-loaded
  main-chat mode, a lean `{{PIPELINE_DETAILS_DIR}}` pointer in `use-orchestrator.md` —
  one `<pipeline-name>.md` stage-detail file per active pipeline (`scripts/lib/pipelines.py`
  `sync_pipeline_detail_files()`), read on demand instead of inlined, so the always-on
  token cost stays a single routing-table line. Also fixes `check_plan_producer_coupling()`
  never running in production (`build_variables()` was calling `validate_pipelines()`
  without `roles_config`) and a crash it would have hit on malformed `stages` data.
- Lean, token-saving pipeline stage-detail visibility for `main-chat` orchestrator mode:
  new `{{PIPELINE_DETAILS_DIR}}` placeholder in `rules/1-generic/use-orchestrator.md`
  (always-loaded) points at a new `sync_pipeline_detail_files()` (`scripts/lib/pipelines.py`)
  output — one `<pipeline-name>.md` stage-detail file per active pipeline, written per
  provider (derived from `agents_dir`'s sibling, e.g. `.claude/pipeline-details/`, correct
  even for non-standard nesting like Copilot's `.github/copilot/agents`), with stale-file
  cleanup via the same managed-index pattern as `mcp.py`/`external_tools.py`. `main_chat`
  reads the relevant file only once it actually routes to that pipeline — the always-on
  routing table grows by exactly one instruction line regardless of pipeline count, instead
  of inlining every pipeline's full stage detail (`{{PIPELINE_DETAIL_BLOCKS}}`, still used
  as-is for the `strict`/`advisory` `orchestrator` subagent template). Computed centrally
  in `sync.py`'s per-provider loop so it also reaches providers without a native rules_dir
  (e.g. Opencode), whose rules content is embedded into the context file instead. Registered
  as a known first-party artifact in `external_tools_drift.py` so it isn't flagged as
  undeclared injection drift.

## [0.96.0] — 2026-08-15

### Added
- Token-efficiency lazy-rules mechanism: a fresh token measurement (tiktoken cl100k as
  proxy) showed the `rules-preset: silent` mechanism was actually *worse* than `default`
  on Claude Code (9.421 vs. 9.358 tokens always-on) because `alwaysApply: false` is a
  Cursor/Continue frontmatter convention Claude Code silently ignores — `.claude/rules/*.md`
  is always loaded in full regardless. The only real Claude Code lazy-load channel is
  `.claude/skills/<name>/SKILL.md` (only `name` + `description` land in the system prompt,
  the body loads on demand via `Read`, available to every generated agent since all 50 have
  the `Read` tool even without the `Skill` tool). New `channel: skill` rule-option
  (`config/rules-presets.yaml`) routes a rule to `<skills_dir>/<rule-stem>/SKILL.md` instead
  of `<rules_dir>/<rule-stem>.md`, restricted to Claude + Opencode (`scripts/lib/skill_channel.py`,
  new shared module also used by `scripts/lib/mcp.py` and `scripts/lib/external_tools.py` so
  MCP- and external-tool-generated rules can opt in too); other providers keep the plain
  rules_dir file unchanged. New `lazy` preset moves 15 situational rules (sync-interface,
  architecture, conventions, submodule-protection, a2a-delegation-gates, python-conventions,
  issue-lifecycle, lifecycle-tasks, session-conclusion, provider-agnostic, mcp-reqogniloom,
  mcp-honcho, mcp-playwright, mcp-viz-logger, tool-graphify) to the skill channel; a new
  always-on `rules/1-generic/mcp-guardrails.md` keeps the hard MCP tool prohibitions
  (honcho/reqogniloom/playwright) visible without the full tool-list detail, and a new
  always-on `rules/1-generic/use-lazy-rules.md` indexes all 15 skill paths. `_ALWAYS_APPLY_PROVIDERS`
  in `scripts/lib/rules.py` dropped Claude (verified no-op there) — only Continue honors
  `alwaysApply: false`, and it now also gets a `description:` in the injected frontmatter
  (previously missing, which silently prevented Continue's own lazy-loading from working).
  This repo dogfoods the new preset (`rules-preset: lazy`); measured always-on budget after
  the switch: see CI/verification notes.
- Stale-cleanup for `mcp-<server>.md` / `tool-<name>.md` rule files (`scripts/lib/mcp.py`,
  `scripts/lib/external_tools.py`): both write loops previously had no cleanup path when a
  server/tool was deactivated or removed from its registry, unlike `rules.py::sync_rules()`'s
  `previously_managed`/`now_managed` diff — the orphaned rule file just stayed on disk
  forever (e.g. `mcp-reqflow.md`, still present in `.claude/rules/` and `.gemini/rules/`
  from a server no longer referenced anywhere). Both now maintain their own
  `.agent-meta-managed-mcp` / `.agent-meta-managed-tools` sidecar index (new shared helpers
  in `scripts/lib/rule_index.py`) and delete stale files on the next sync; a content-marker
  check on the first-run bootstrap glob avoids false-positive sweeps of unrelated
  same-prefixed files (e.g. the new `mcp-guardrails.md`).
- Intent-routing table in `use-orchestrator.md` (`scripts/lib/delegation_table.py`) now
  lists only pipeline rows — per-agent routing rows were pure duplication of each active
  agent's name + description already shown in the system prompt (Claude/Opencode), and
  pipelines aren't represented there. A compact `**Tiers**` summary line (required/
  recommended agent names, computed from `role-defaults.yaml` at sync time) replaces the
  removed rows so tier coverage stays visible at a glance.
- External Dev-Tool Registry (`config/external-tools-registry.yaml`): known locally-installed CLI dev-tools (e.g. `graphify`) can now contribute a rule-doc section (`.claude/rules/tool-<name>.md`, or embedded into `AGENTS.md`'s managed block for providers without a native rules dir) and hook wiring (`hooks/0-external/*.sh`), rendered deterministically by `sync.py` from a maintainer-curated, version-controlled registry entry — instead of the tool hand-editing generated files at runtime (which happened this session: `graphify`'s self-installer directly appended a section to `CLAUDE.md` and added hook entries to `.claude/settings.json`, violating the "CLAUDE.md is auto-generated, never hand-edit" invariant). New `scripts/lib/external_tools.py` mirrors the existing MCP-registry pipeline (`scripts/lib/mcp.py`); activation is dict-based (`external-tools: { <name>: { enabled: true|false } }` in `.meta-config/project.yaml`, flat-array shorthand still supported) so a framework-default-on tool can be explicitly disabled per project, not just additively enabled — mirrors `external-skills`' activation format rather than `mcp-servers`' flat allowlist. New Admin UI panel ("External Tools") reuses the existing generic `renderOverridePanel()`/`PUT /api/config/project/section` pattern. Shipped with one real, dogfooded entry (`graphify`, rule-content only — its hooks stay opt-in/disabled by default in this repo).
- External-tool injection governance (`permitted-injections` allowlist): a provider-agnostic, default-deny whitelist for file/directory artifacts that locally-installed tools (e.g., graphify) write beyond curated rule-content and hooks. New `permitted-injections` field in `config/external-tools-registry.yaml` entries declares which skills, hooks, rules, config files or other paths a tool may inject — a declaration covers all active providers unless overridden by `provider-skip`. Injections are resolved to concrete filesystem paths per provider (`skills_dir/`, `hooks_dir/`, `rules_dir/`, literal path for config/other). New `scan_injection_drift()` in `scripts/lib/external_tools_drift.py` runs on every `sync.py` invocation, scanning each provider's infrastructure root for undeclared artifacts and rendering `.claude/rules/external-tools-drift.md` (and equivalents per provider) with findings when drift is detected — only as a warning/visibility tool (never blocking, never auto-deleting). Admin UI additions: `GET /api/external-tools/drift` endpoint reports drift findings, new permitted-injections editor in the External Tools panel accepts `kind` (skill/hook/rule/config/other), `name` or `path`, and description per entry, and a drift-found warning banner displays at the panel top when findings exist. Fixes the graphify incident where rule files generated into the skill-channel and a hand-edited backup file went completely undeclared and undetected until manual code review.

### Fixed
- Mammouth was a silently degraded "second-class" provider: fully defined in `config/ai-providers.yaml` but absent from `config/provider-capabilities.yaml`, `config/provider-bootstrap.yaml` and `config/delegation-syntax.yaml`. Because consumers fall back to an empty dict for unlisted providers, every `PAL_*` delegation placeholder was silently stripped from generated Mammouth agents and `subagent_dispatch`/`bootstrap_required` defaulted to `false` with no explanation. Added Mammouth to all three files with conservative capability values modeled on Copilot (another lean provider) and backed by evidence from `ai-providers.yaml` (`has_hooks: true`, file-based `agents_dir`); `PAL_*` placeholders now substitute correctly instead of being stripped.
- `docs/providers/multi-provider.md` was stale: described Gemini's generated context file as `.gemini/GEMINI.md` when the pipeline actually generates `AGENTS.md` (Gemini CLI's native, agent-meta-unmanaged `GEMINI.md` hierarchy is now documented separately as a distinct concept); Copilot and Mammouth — both fully defined in `ai-providers.yaml` — were undocumented; template paths referenced the old `howto/` location instead of `templates/configs/`; incorrectly claimed Gemini has no rules system (it has `.gemini/rules/`, `has_rules: true`).
- `scripts/lib/providers.py::load_providers_config()`'s minimal fallback (used only when `ai-providers.yaml` is entirely missing) hardcoded a stale, partial Claude entry lacking `capabilities`, `model-tiers`, `model-aliases`, `has_commands` and other now-required fields — downstream code expecting the full schema would have received partial data in that edge case. Fallback now mirrors most of the current schema (five fields — `orchestrator_hint`, `settings_local_file`, `settings_local_template`, `isolation-dirs`, `mcp-config` — are intentionally absent; all read sites use `.get()` defaults) (#492).
- Dead code `sync_agents()` in `scripts/lib/agents.py` removed (#462): superseded entirely by `sync_agents_for_provider()`; repo-wide grep confirmed zero remaining callers.
- `_collect_role_defaults()` in `scripts/lib/config_audit.py` replaced with the canonical `load_roles_config()` from `scripts/lib/roles.py` (#480): the private duplicate lacked `load_roles_config()`'s `_`-prefix filtering and legacy-path fallback; no behavior change in the current role set.
- Repeated local `import zipfile` statements in `scripts/lib/backup.py` consolidated to a single module-level import (#466).
- Repeated local `TemplateBuilder` imports in `scripts/lib/context.py` (7 call sites) consolidated to a single module-level import (#469): verified no circular-import risk (`context_templates/builder.py` only imports stdlib).
- `substitute()` in `scripts/lib/config.py` gained an optional `strict: bool = False` parameter (#477): when `True`, an unknown placeholder now raises `SyncError` (name + `source_label`) instead of silently warning. Default behavior is unchanged; no existing call site was switched to strict mode yet, since several rely on partially-populated variables for conditional template blocks.
- Missing docstrings added to `SyncLog` (`scripts/lib/log.py`, 11 members) and `TemplateBuilder` (`scripts/lib/context_templates/builder.py`, 7 members) (#484).
- `config/provider-tools.yaml`: `terminal_tool` section was missing a `Mammouth: bash` entry present in every other provider and already asserted as a hardcoded fallback in `scripts/lib/viz.py` — config now matches the code-level default.
- Stale-cleanup (MCP/external-tools) now runs even when active server/tool list drops to zero: `generate_mcp_artifacts()`/`generate_external_tool_artifacts()` previously early-returned before reaching cleanup-phase when the active list became empty — deactivating the *last* MCP server or external tool orphaned its rule file forever, with the same early-return firing on every subsequent sync. Also fixed `write_managed_index()` which had the identical bug, silently skipping index writes for empty `now_managed` sets and leaving stale entries in the index even after orphaned disk files were correctly deleted.
- Project-root threading in embedded-rules MCP/tool loading: `load_mcp_registry()`/`resolve_active_mcp_servers()`/`load_external_tools_registry()`/`resolve_active_external_tools()` calls in the embedded-rules block for providers without native rules dirs (e.g., Opencode) previously lacked a project_root parameter, silently dropping project-level `.meta-config/mcp-registry.yaml` / `.meta-config/external-tools-registry.yaml` overrides (e.g., a server disabled per-project).
- Injection-drift scan endpoint root resolution in submodule mode: `_compute_injection_drift()` passed raw project-root into `scan_injection_drift()` instead of resolving it via `_agent_meta_root()` — in submodule mode, framework config lives under `.agent-meta/`, and the bug silently fell back to a Claude-only stub provider config, producing false-positive undeclared-artifact findings for every legitimately registered tool.
- Unreachable Opencode removed from `skill_channel.py` PROVIDERS set: every call site that would exercise `channel: skill` for Opencode is gated behind `has_rules` (false for Opencode by design — rules embed into AGENTS.md), making it dead code. Narrowed PROVIDERS to Claude only and corrected the matching doc comment in `config/rules-presets.yaml`.
- MCP guardrails governance: `mcp-guardrails.md` (always-on rule listing hard tool prohibitions) was hand-maintained and could silently drift from `config/mcp-registry.yaml` — added `build_mcp_guardrails_list()` in `scripts/lib/mcp.py` and wired it through a new `{{MCP_GUARDRAILS_LIST}}` placeholder, substituted dynamically in both native-rules and embedded-rules contexts so it always reflects the live registry instead of a maintainer-curated bullet list.
- Config cascade in `add_skill()` now uses shared `lib.io._load_yaml_or_json()` instead of hand-rolling its own yaml/json fallback — the shared helper enforces proper `SyncError` handling for malformed config, whereas the local version raised unhandled, opaque exceptions.

### Changed
- Refactored: extracted shared `_deep_merge()` and `_normalize_enabled_config()` helpers to `scripts/lib/io.py` — the two were duplicated verbatim between mcp.py and external_tools.py, and a near-identical normalization pair duplicated across external_tools.py, skills.py, and agents.py. All five call sites now import from the shared location, eliminating silent divergence risk.
- Perf: eliminated redundant MCP/tool registry reloads within single sync passes — `resolve_active_mcp_servers()`/`resolve_active_external_tools()` each reloaded the full registry from disk even when the caller had just loaded it moments earlier (e.g., `generate_mcp_artifacts()` → `load_mcp_registry()` → `resolve_active_mcp_servers()` reloading). Added optional `registry` parameters to both resolver functions and threaded the already-loaded registry through all internal call sites, eliminating avoidable disk I/O and YAML-parse cost across mcp.py, external_tools.py, context.py, rules.py, agents.py, and external_tools_drift.py.

## [0.95.1] — 2026-08-12

### Added
- MCP toolset propagation into agent frontmatter (#467): a role opts into MCP servers via `mcp-servers:` in `config/role-defaults.yaml` (project override: `mcp-role-overrides.<role>` in `project.yaml`, new schema entry), and `sync.py` binds the server's `tools.allowed` entries as `mcp__<server>__<tool>` into the generated Claude agent frontmatter. Only servers active for the project contribute; `tools.blocked` never leaks in. `e2e-tester` now opts into `playwright` — previously the role was documented as browser-capable in `.claude/rules/mcp-playwright.md` while its generated frontmatter listed base tools only, so every browser delegation failed structurally. New `resolve_mcp_tools_for_role()` and `append_frontmatter_tools()` in `scripts/lib/agents.py`, plus consistency tests catching future rule/frontmatter drift.
- `docs/guides/mcp/playwright-setup.md`: activation, browser install, role opt-in and troubleshooting.

### Fixed
- Orchestrator-guard block reason was lost (#396): on exit 2 the harness feeds *stderr* back to the model and ignores stdout, but the hook wrote its guard message to stdout — every block surfaced as a bare `hook error: No stderr output` instead of the explanation, which read as a non-deterministic hook failure. All blocking-path messages now go to stderr (`hooks/1-generic/orchestrator-guard.sh` v2.1.0 → v2.2.0), covered by two new regression tests.
- Playwright MCP no longer requires root (#470): `config/mcp-registry.yaml` pins `--browser chromium`. The server's default `chrome` channel expects a system-wide Google Chrome at `/opt/google/chrome`, and its installer calls `sudo` — unavailable in CI runners and sandboxes. Chromium ships with Playwright (`npx playwright install chromium`).
- `_load_yaml_or_json()` crashed the whole sync on a malformed config (#461): `yaml.safe_load` and `json.load` are now wrapped and raise `SyncError` with the offending path, and a non-mapping root (top-level list/scalar) is rejected with a readable message instead of surfacing as `AttributeError: 'list' object has no attribute 'get'` in whichever caller happened to run first.
- `read_json_lenient()` silently corrupted JSONC files (#474): the inline-comment regex excluded quotes, so any line whose *string value* contained `//` (a URL, a regex, a path) was truncated, JSON parsing failed and the entire config was silently dropped. Replaced with `strip_jsonc_comments()`, a single-pass scanner that tracks string state and escapes, and preserves line structure so parse-error line numbers stay usable.
- `lifecycle_check.py` raised unhandled tracebacks inside git hooks (#475): `--project-root` as the last argument no longer IndexErrors, and a mapping- or nested-shaped `ai-providers:` no longer passes an unhashable dict into `.get()` — mapping form uses its keys, non-string entries are skipped with a warning.
- Dead statement in `scripts/lib/mcp.py::_update_json_config` (#464): the abandoned path expression is now the intended assignment and moved to where `rel` is defined, so sibling configs (`.vscode/mcp.json` vs `.cursor/mcp.json`) stay distinguishable in `sync.log` instead of both logging as `mcp.json`.
- Misleading re-export import in `scripts/lib/viz.py` (#471): `_load_yaml_or_json` is imported from `.io`, its actual definition site, instead of relying on `.config` transitively re-exporting it.
- `validate_envelope()` documented as dormant by design (#460): the docstring now states explicitly that it is a manually-invokable utility with no interception point (the orchestrator dispatches through the provider's `Agent`/`Task` call, and `orchestrator-guard.sh` sees only `Write`/`Edit`/`Bash`), so the depth and self-handoff limits in `.claude/rules/a2a-delegation-gates.md` are model-followed conventions, not enforced barriers — and must not be cited as evidence of enforcement.
- Test command uses python3 explicitly (`scripts/sync.py`): corrected `TEST_COMMAND` reference from `python` to `python3` for compatibility with environments that only have `python3` in PATH.
- Admin-server lifecycle subcommands (`scripts/admin-server.py`): `start`/`stop`/`status`/`restart` are now implemented (were documented in `/admin` skill but unwired). `start` launches detached with PID tracking in `.meta-viz/.admin-server-pid` and logging to `.meta-viz/admin-server.log`; backward compatible (no subcommand retains blocking mode).

## [0.95.0] — 2026-08-11

### Added
- Planner-pipeline integration: new `parse_plan_ref()` and `validate_plan_ref()` in `scripts/lib/pipelines.py` parse plan markdown files (frontmatter `pipeline_stages:` mapping plus fallback steps table) and validate them against a pipeline's plan-driven stage constraints — plan file existence, stage mapping, agent allow-list. New `check_plan_producer_coupling()` warns when a pipeline has plan-driven stages but no role declares `produces.plan.pipeline` (and vice versa: producers pointing at non-existent or non-plan-driven pipelines). `validate_pipelines()` gained an optional `roles_config` parameter to run these checks.
- Orchestrator plan-driven gate (`agents/1-generic/orchestrator.md` v7.7.1 → v7.8.0): if the matched pipeline has `plan-driven` stages (e.g. `feature-lifecycle` → `implement`) and no plan exists, the orchestrator must delegate to `planner` first and only start the pipeline with `payload.plan_ref` — no more silent fallback-agent runs for features with >2 files or architecture impact. Plan-driven stage generation in `_generate_pipeline_block()` now emits explicit pre-delegation validation steps (plan_ref path check, `pipeline_stages` frontmatter check, allowed-agent check, fallback + error documentation).
- Planner frontmatter convention (`agents/1-generic/planner.md` v1.0.1 → v1.0.2): plans created for plan-driven pipelines must include a `pipeline_stages:` frontmatter field mapping stage IDs to step numbers. `config/role-defaults.yaml` declares the planner as `produces.plan.pipeline: feature-lifecycle` (ref_key `plan_ref`, stage `implement`) and adds the trigger keywords "plane", "Plan erstellen", "Umsetzungsplan erstellen", "Implementierungsplan".
- Delegation-table ghost-entries fix (`scripts/lib/delegation_table.py`): the active-roles filter now applies to all workflow tiers, not only `optional` — tiers like `core` no longer produce ghost rows for inactive roles.
- rtk-for-opencode plugin installed and configured (`.opencode/rtk-config.json`, `opencode.json`): token-filtered command output for shell tool calls.

### Fixed
- Admin-server crash on missing project.yaml (`scripts/admin-server.py`): `_load_viz_config()` returned defaults immediately when `.meta-config/project.yaml` does not exist (previously raised SystemExit); new `_load_admin_ui_config()` provides the same fallback for the admin-ui section. Test constant renamed `ALLOWED_HOSTS` → `DEFAULT_ALLOWED_HOSTS`.
- Admin-server remote auth hardening: token authentication via `--token` CLI flag, `ADMIN_UI_TOKEN` env var, or `admin-ui.token`/`admin-ui.token-file` in project.yaml (priority CLI > env > config > file), verified with constant-time `hmac.compare_digest` from `Authorization: Bearer` header or `?token=` query parameter; unauthorized requests get HTTP 401 with `WWW-Authenticate: Bearer`. Remote bind-host now allowed when token auth is configured — without a token the server stays loopback-only.
- Admin-server CSRF/DNS-rebinding protection now honors `admin-ui.allowed-hosts` (default: loopback only) for both Origin and Host header checks; `admin-ui.bind-host` is configurable in `.meta-config/project.yaml` (schema entries added to `config/project-config.schema.json`).
- Sync drift fix (`scripts/lib/rules.py`): `speech-mode.md` is owned by the speech/ layer, not the rules hierarchy — excluded from stale-cleanup so it is no longer deleted and recreated on every sync (infinite drift).
- Sync drift fix (`scripts/lib/context.py`): `PLATFORM_*` flags are now set for all providers sharing the context file, not just the primary provider.
- External pin: `external/awesome-claude-code` checked out to pinned commit `3d8bde25`.
- Generated files re-synced (CLAUDE.md, AGENTS.md, agent-meta-manager.md ×3 providers).

### Changed
- Changelog and version documentation updates; `knowledge/wiki/plans/am-fix-planner-pipeline-ghost-entries.md` and `am-issue-456-remote-admin-auth.md` added as implementation plan records.

## [0.94.0] — 2026-08-09

### Added
- Standalone agent personas: all 67 eligible generic agent roles now render pre-built, fully self-contained versions in `standalone/agents/` usable without Python or `sync.py` — paste the entire file directly into any AI chat as a system prompt. Identity/project-context placeholders resolve to explicit "ask the user" instructions; multi-agent/orchestration placeholders resolve to empty, matching disabled behavior. Conditional-flag rendering bugs (ORCH_MODE_*, DOD_SE_*, A2A_PROTOCOL_ENABLED, KNOWLEDGE_ENGINE_ENABLED, DIRECT_DISPATCH_ENABLED) fixed across full role coverage; `write_standalone_files()` removes stale files for roles that later become ineligible.

### Fixed
- Bilingual persona documentation: `standalone/README.md` now interleaves English and German text paragraph-by-paragraph instead of separate top/bottom sections; added dedicated "Beschreibung (DE)" column to the role table sourced from `config/role-defaults.yaml`.

## [0.93.0] — 2026-08-08

### Added
- Two new optional generic agent roles: `proofreader` (correctness-only pass — spelling, grammar, punctuation, every finding tied to a stated rule) and `copyeditor` (style, sentence structure, repetition, throughline, content consistency — advisory, every suggestion names its reasoning). Both default to a categorized markdown findings report next to the reviewed file rather than a silent in-place rewrite.
- `standalone/` — pre-rendered, fully self-contained English copies of a pilot set of 8 generic agent personas (`developer`, `senior-developer`, `documenter`, `technical-writer`, `requirements`, `tester`, `proofreader`, `copyeditor`), usable without Python or `sync.py`: paste the whole file as a system prompt in any chat AI. Identity/project-context placeholders resolve to explicit "ask the user" instructions rather than invented values; multi-agent/orchestration placeholders (A2A, DoD gates, extensions) resolve to empty, matching how they already behave when disabled in a real project. New `scripts/lib/standalone.py` module, `sync.py --render-standalone` (combine with `--check` for a CI drift gate), and an Admin UI "Render standalone agents" button on the Sync page.

### Changed
- Admin UI, Phase 3 Task 19 (optional, lowest priority in the consistency remediation plan): introduced a `--space-1` (4px) through `--space-6` (32px) CSS custom-property scale in `:root` and migrated 246 spacing declarations (`margin`/`padding`/`gap` and their directional variants, across both the static `<style>` block and inline `el()` styles) onto it. Values already on the 4px grid map directly; off-grid audit values round to the nearest step, ties rounding up (`6px→8px`, `10px→12px`, `14px→16px`, `18px→16px`, `20px→24px`). Deliberately left untouched: multi-value shorthand declarations (e.g. `padding: 18px 20px`, where a blind substitution risked silently corrupting one of the two values) and sub-grid fine-tuning values (`1px`–`3px`, `5px` — hairline/alignment adjustments, not spacing-grid values). No visual change intended; live-verified across Dashboard, MCP Servers, Pipelines, and Roles.

### Fixed
- Admin UI, Phase 3 (Tasks 15-18) of the consistency remediation plan (`docs/superpowers/plans/2026-08-07-admin-ui-consistency.md`): the two structural design-decision tasks, implemented.
  - **KV editors (Tasks 15-16):** compared all 3 key/value-style editors against the plan's own criteria before touching anything. The plan assumed `addKVRow` (Provider Options) was missing the #319 rename-collision fix that `renderDictEditor` (MCP Env-Vars/Headers) already had — it wasn't; an earlier, unrelated PR (#426) had already fixed it, with its own passing regression test. The real, previously undiscovered gap was in a third editor the plan didn't recognize as "one of the 3": the Environment Variables page's Add/Edit modal had no rename-collision guard at all, silently overwriting an existing variable if renamed (or created) to a name already in use. Decision: `renderDictEditor` and `addKVRow` are genuinely the same kind of editor (arbitrary key → string|bool) and merge into one — `renderDictEditor` gained an `opts.allowBool` flag for `addKVRow`'s type selector, `addKVRow` and its manual `<table>` markup are gone. The Environment Variables modal stays separate (a fixed-schema record editor, not a generic dict), but gets the missing collision guard as its own targeted fix. Delete glyph unified on `×` (was `10/12` sites before, now `12/12`).
  - **Destructive-action confirmations (Tasks 17-18):** all 14 native `confirm()` dialogs (which break out of the app's dark theme) replaced with a new `confirmDestructive()` helper built on the existing `showModal()` component — except the router's unsaved-changes navigation guard, a synchronous `hashchange` interceptor that can't cleanly become async without a bigger navigation-flow change. The generic dict editor's own row-delete additionally had *zero* confirmation before this (unlike every other destructive action in the file) — now guarded too, except for empty just-added placeholder rows where there's nothing to lose. While converting the reflection-pairs delete button, found and removed 43 lines of dead code: an entire duplicate copy of `viewPipelines`' `showPipelineHelp()` function, accidentally pasted mid-statement inside `viewReflectionPairs`' delete handler, never called from there.

### Fixed
- Admin UI, Phase 2 (Tasks 9-13) of the consistency remediation plan (`docs/superpowers/plans/2026-08-07-admin-ui-consistency.md`, #444): component-level consolidation with no behavior change.
  - **Colors (Task 9):** 12 hardcoded hex colors across 7 call sites consolidated onto the existing `--accent-red`/`--accent-green`/`--accent-yellow` CSS variables instead of ad hoc near-duplicate shades (e.g. the Read-Only banner used `#d97706` for its text but a `#f59e0b`-derived rgba for its own background/border — now internally consistent too). Two `severityColor()` duplicates and a model Enable/Disable toggle referenced `var(--accent-yellow, #c9a227)`-style fallbacks for a variable that's always defined in `:root` — dead code, simplified to the plain `var()` form. The Provider Deactivation ACTIVE/DEACTIVATED badge's bespoke `#335533`/`#ff9999`-style pairs now reuse the same `--accent-red`/`--accent-green` + rgba-tint pattern already used by `.btn-danger` elsewhere; its "(no directory)"/"No backups" empty-state text (`#aa8866`) now uses `var(--text-muted)`.
  - **Tables (Task 10):** 2 of 3 flagged inline-styled matrix tables (Rules Presets, project Rules Overrides) unified onto the existing `data-table` CSS class after confirming it's a real, distinct grid style for matrix-shaped data — not a dead class like `roles-table` was in Phase 1; the third (the Provider-Options KV editor's own table) is left for Phase 3's planned consolidation of that editor.
  - **Empty states (Task 11):** 7 "No X found/configured/defined" placeholders styled as `class="muted"` (a generic, ~90-call-site text utility) or classless moved to the file's actual empty-state convention, the dashed-border `class="empty"` box already used at 16 other call sites.
  - **Card renderers (Task 12):** `viewProjectMcpOverrides`'s and `viewProjectSkillsOverrides`'s ~180-line near-duplicate panel renderers (identical header/badges/toggle/info-box/action-box, only the readonly/edit body content differed) consolidated into a shared `renderOverridePanel(opts)` taking the type-specific body as callbacks — net -42 lines.
  - **XSS-policy gaps (Task 13):** two matrix-table row renderers built a `<tr>` via `innerHTML` with a config-derived rule name interpolated directly in, violating the file's own documented "no innerHTML" policy (its whole point is that `el()`'s text nodes never decode/execute markup). Converted both to real `el()` construction, including their icon legends (HTML entities → literal Unicode characters in text-node position, same fix class as Phase 0's em-dash bug — one `title` attribute entity was already rendering literally, now fixed too).

### Fixed
- Admin UI, Phase 1 of the consistency remediation plan (`docs/superpowers/plans/2026-08-07-admin-ui-consistency.md`, #442): the Backups table referenced a `roles-table` CSS class that was never defined anywhere in the file (rendered fully unstyled) and its Delete button used a non-existent `"btn small"` class instead of the established `btn-danger btn-sm` convention. Found and fixed a real regression from the A2A cleanup (#436): the Orchestrator settings page still had form controls (and one leftover variable reference that would have thrown on Save) for `orchestrator.handoff.*` keys already removed from `config/project-config.schema.json`. Humanized ~25 raw kebab-case config-key labels shown directly to users across the General, Providers & Platforms, Orchestrator, and Viz & Admin pages (e.g. `provider-isolation` → "Provider isolation"), and unified `title` attribute casing on destructive/informational controls.

### Fixed
- Admin UI, Phase 0 of the consistency remediation plan (`docs/superpowers/plans/2026-08-07-admin-ui-consistency.md`): the "Preset Matrix" heading on Rules Presets showed the literal text `&#8212;` instead of an em dash (HTML entity in a text-node position never decodes); a skill's version badge read "Recommended Tag" instead of "Recommended"; 6 "Loading…" placeholders were split between the ellipsis character and three literal dots, now unified on the ellipsis character.

### Changed
- A2A handoff concept simplified after a best-practice audit found most of `orchestrator.handoff.*` in `project.yaml` had no consumer anywhere (code or agent prompt): removed `validate-before-delegate`, `supersession-tracking`, `strict-validation`, `compact-mode`, `max_retries`, `human_approval_required`, `protocol_routing`, `token-budget` (only `protocol` remains; `config/project-config.schema.json`'s `handoff` block is now `additionalProperties: false` to stop this recurring). Removed the matching dead envelope fields from `schemas/a2a-handoff.schema.json` (`retry_count`, `max_retries`, `escalation`, `timeout_seconds`, `negotiated_format`) and 3 unreferenced schema `definitions`. Clarified in `snippets/orchestrator/a2a-protocol.md` and `A2A_HANDOFF_BLOCK` that a structured JSON envelope is only required for routes with a schema-backed contract (`role-defaults.yaml` `handoff.input_schema`/`output_schema` pointing at a real file) — everyday FANOUT/BARRIER delegation uses the existing plain-text format, previously undocumented and contradicting a "MUST" claim in the same snippet. `validate_envelope()` stays as a manually-invokable, now-tested utility (no automatic runtime interception point exists in this architecture). See `docs/concepts/a2a-best-practice-analysis-2026-08.md`.

### Fixed
- `AGENTS.md` grew by ~2 blank lines on every single `sync.py` run, forever — the "agents-managed" context template ends with a trailing newline after its closing `<!-- agent-meta:managed-end -->` marker, but the regex that locates the existing managed block never consumed any whitespace after that marker, so each substitution inserted one more newline into the untouched footer than the run before. Fixed by stripping the trailing newline from the replacement text before substitution, restoring a stable match/replace boundary. Cleaned up the ~80 already-accumulated blank lines in this repo's own `AGENTS.md`. New regression tests confirm 3 consecutive `sync.py` runs now produce byte-identical output (#434).

### Fixed
- Admin UI: the MCP server Env-Vars/Headers dict-editor and the Provider-Options KV editor silently corrupted data when a key was renamed to collide with an existing key in the same dict (one row would vanish, another's value silently overwritten) — both editors now reject the rename with a toast and revert the input. The dict-editor also silently dropped a row when its key field was cleared entirely; that's rejected the same way now (#432).
- `DEVELOPER_SNIPPETS_PATH`, `TESTER_SNIPPETS_PATH`, `DEV_STACK_START`: optional variables left an unconditional raw `{{VAR}}` placeholder (or, once interpolated, a misleading trailing-slash path like `` `snippets/` if present``) in generated templates when unset. `build_variables()` now derives a `<VAR>_SET` boolean per var so the 13 referencing template lines across `developer.md`, `data-engineer.md`, `database-engineer.md`, `docker.md`, `junior-developer.md`, `principal-developer.md`, `refactoring-specialist.md`, `senior-developer.md`, `tester.md` and the `agent-meta`/`homeassistant`/`sharkord` platform developer overrides can wrap the whole clause in `{{#if <VAR>_SET}}...{{/if}}` and omit it cleanly (#425).

## [0.92.0] — 2026-08-07

### Added
- New `planner` agent role: turns a concept, REQ, or bug into a concrete, ordered implementation plan with per-step agent assignment and measurable acceptance criteria (`agents/1-generic/planner.md`, `config/role-defaults.yaml`).
- Pipeline engine: `dod_flag`/`payload_flag` conditional stages, `plan-driven` mode, `run_pipeline` composition with cycle/depth validation, provider activation filters — quality pipelines are now a fully declarative, composable primitive instead of hand-authored stage lists (`scripts/lib/pipelines.py`).
- `feature-lifecycle` pipeline replaces the hardcoded `feature` agent: branch → REQ (conditional) → tests (conditional) → implement (plan-driven) → verify (conditional) → validate+document (parallel) → commit, driven entirely by `config/role-defaults.yaml`.
- Pipeline `signal_keywords` now appear as rows in the generated intent-routing table alongside role `intent_keywords` (`scripts/lib/delegation_table.py`).
- Mandatory "Migration verification" workflow step on `developer`: after any migration/rename/move of existing entities or IDs, diff old→new over the stable key, 0 missing/0 duplicates, "lost" keys only acceptable if demonstrably inactive — closes a real gap that let a stable `unique_id` silently regenerate during a large migration (#327).
- `docs/analysis/402-systemaudit-kernziele.md`: full framework self-audit across 5 dimensions (role standardization, pipeline engine, provider-agnosticism, governance hooks, doc consistency) — 14 findings, all filed and resolved as issues #402–#415.

### Fixed
- **MCP server config for Claude now targets `.mcp.json`, not `settings.json`/`settings.local.json`** — Claude Code never reads a top-level `mcpServers` key from either settings file, only from `.mcp.json` at the project root. Every agent-meta-generated Claude project that activated an MCP server previously ended up with a fully inert, silently-broken integration (#388, #400). Includes a migration warning for projects with a leftover `mcpServers` key in the old location, and a self-heal for zero-byte existing config files that previously skipped injection with only a buried warning.
- Silent `except Exception: pass` blocks in `build_variables()` that swallowed pipeline/reflection/SE config errors now surface through the existing warnings list instead of failing invisibly — this is what let a stale pipeline override in `.meta-config/project.yaml` silently break `PIPELINE_MATCH_TABLE` generation with zero diagnostic signal (#402).
- `validate_pipelines()` now checks that a pipeline's `stages` field is actually a list before iterating, reporting a clean structural error instead of crashing with an unhandled `AttributeError` on a malformed override (#403).
- `PROJECT_CONTEXT`/`ARCHITECTURE`/`DEV_COMMANDS` template variables — previously only ever set by the interactive `sync.py --setup` wizard with no fallback — now default sensibly (`PROJECT_CONTEXT` falls back to `PROJECT_DESCRIPTION`, the other two to an empty string) instead of leaking a literal `{{VAR}}` into generated agent templates for any project that skipped the wizard (#423).
- Admin UI: renaming a key in the provider-options KV editor (`/project/providers`) now actually deletes the old key instead of leaving both old and new keys in the saved config as an orphaned duplicate (#319).
- Admin UI: `sync.py --audit-config`'s "template without role-default" check no longer false-positives on `provider-expert.md`, an intentional `extends:`-only base template with no role of its own (#415).
- `config_audit.py`'s `templates_without_default` check now has an explicit `WRAPPER_TEMPLATES` allowlist instead of silently flagging known base templates on every run.
- Two governance-hook limits (soft agent-identity self-declaration, git-mutation regex parser gaps) and the A2A `max_depth` rule (model-enforced only, not technically enforced) are now documented in `a2a-delegation-gates.md`/`branch-guard.md` instead of only in the hook's own source comment (#404, #405).
- `orchestrator.strict`'s no-op on non-hook-support providers (everything except Claude/Mammouth) is now called out in README's Provider Generation Matrix, not just in the `sync.py --validate` warning (#406).
- `.meta-config/project.yaml`'s `model-overrides` nesting order fixed (`{Provider: {role: ...}}`, not `{role: {Provider: ...}}`) — the wrong order meant `resolve_model()` silently never applied several Gemini model overrides, always falling back to the tier-preset default (#410).
- Removed orphaned, stale generated provider output (`.continue/`, `.mammouth/`, `.github/copilot/`) for providers no longer in this project's active `ai-providers` list; `.github/workflows/` (real CI config, not generated) was explicitly preserved (#407).
- Doc drift sweep: README, `docs/guides/quality-pipelines.md`, `snippets/orchestrator/quality-pipelines.md`, `docs/architecture/04-dev-workflow.md` no longer reference the deleted `feature` role or the pre-rename `standard-feature` pipeline name (#408). README's "Agent Roster" table was also missing 7 real, active roles entirely (`accessibility-specialist`, `data-engineer`, `planner`, `product-manager`, `refactoring-specialist`, `sre-engineer`, `technical-writer`) and had a stale header count (51 → 69) and a pre-existing Provider Expert Agents miscount (5 → 6).
- Deleted 2 of 3 flagged duplicate `docs/concepts/planned/*.md` files after verifying against the knowledge wiki's own migration notes that nothing is lost (#414); a third (`prompt-modernization.md`) was intentionally kept — despite the matching filename it is not a duplicate of its `active/` counterpart.
- Added a synthetic end-to-end test for the `extends`+`patches` composition engine (`compose_agent()`), previously untested since no real 2-platform/3-project override in this repo uses it yet (#411).

### Changed
- `developer`'s intent-routing keywords no longer include the bare word `Feature` — it collided with the `feature` role's own keywords and caused mis-routing.
- `sync.py --validate` now warns when `orchestrator.strict` is active for a provider with no PreToolUse hook support (currently: any provider except Claude and Mammouth).
- `developer`'s dead `Agent` tool grant was removed — the role was already instructed to delegate via text reference only, never via tool call.
- SE-role frontmatter naming exception (`se-<rolle>` without the `template-` prefix) documented in `rules/2-platform/agent-meta-conventions.md` instead of being an unexplained inconsistency (#412).

### Known issues
- `orchestrator-guard.sh`'s PreToolUse hook can hang non-deterministically on Windows/Git-Bash when spawning the native `python.exe` (~30–40% of invocations in reproduction testing) — surfaces to the harness as a raw "hook error" instead of the formatted guard message. Root cause identified (MSYS/Git-Bash pipe-to-native-exe unreliability), a first fix attempt made it worse and was reverted; not fixed in this release (#396).
- Optional `*_SNIPPETS_PATH`/`DEV_STACK_START` template variables can still leak an unsubstituted `{{VAR}}` when unset, since the referencing templates interpolate them unconditionally instead of behind a `{{#if}}` guard — different root cause than the #423 fix above, tracked separately (#425).

## [0.91.3] — 2026-08-01

### Fixed
- #392: fill_defaults() now respects the `silent` parameter to prevent duplicate variable warnings
- #392: Skip reporting BUILTIN_VARS (AGENTS_DIR, PLUGIN_DIR_NAME, PRIMARY_IMAGE_TAG) as missing to eliminate false positives
- #392: Add _rmtree_force() utility to handle Windows read-only .git/objects/pack files during skill cleanup
- #392: Fix reqogniloom pinned_commit reference (was branch name 'main', now actual commit hash)

### Changed
- #393: Remove Continue provider support — sync.py no longer generates Continue-specific agent files

## [0.91.2] — 2026-08-01

### Fixed
- #390: Fixed orchestrator-guard hook exemption for git subagent via self-declare sentinel `#agent-meta:agent=<name>` (PreToolUse payload missing `agent_name` field).
- #390: Fixed Windows path interpolation bug in orchestrator-guard.sh causing backslash escape sequences to corrupt config file path.
- #390: Fixed git-mutations regex to use token-aware parser instead of substring matching (eliminated false positives on `git merge-base`, `git check-ignore`).
- #390: Fixed hook to read provider-specific `orchestrator.provider-overrides.<Provider>.mode` setting via `{{AGENT_META_PROVIDER}}` placeholder.

## [0.90.2] — 2026-07-28

### Fixed
- #386: Fixed Admin UI toggle inversion for Skills/MCP panels
- #381/#383: Fixed personal template path + added MCP governance embedding for Opencode
- #382: Fixed external skill submodule deprovisioning (git rm + cleanup)
- #387: Fixed missing opencode-go/ prefix for model IDs
- #385: Added --no-recursive --depth 1 for skill submodule operations

## [0.90.1] — 2026-07-27

### Fixed
- Fix: Context drift backups are no longer erroneously generated after datetime template evaluation.
- Fix: Submodule inclusion for external skills fixed to use `git submodule add` in consumer projects instead of dynamic cloning, respecting the pinned commit natively.
- Fix: Legacy MCP configs are preserved (user modifications like `alwaysAllow` and `env` blocks are no longer overwritten during sync).

## [0.89.0] — 2026-07-27

### Added
- **Partials-Konzept für Context-Files**: Die Provider Context Files (`CLAUDE.md`, `AGENTS.md`, etc.) verwenden nun einen robusten TemplateBuilder und Partials (z.B. `{{> project-metadata }}`) zur dynamischen Generierung.
- Migration der dynamischen Projekt-Metadaten vom statischen Header in den Managed-Block zur Vermeidung von unnötigen Backup-Merge-Konflikten bei der Config-Aktualisierung.

### Removed
- Unused `_load_claude_md_managed_template` Funktion in `context.py`.

## [0.86.3] — 2026-07-26

### Fixed
- Fix: apply provider-specific frontmatter transformations to external skill wrappers to fix Opencode validation.

## [0.86.2] — 2026-07-26

### Fixed
- Fix: properly skip all browser test modules if playwright is absent.

## [0.86.1] — 2026-07-26

### Fixed
- Fix: `SyncLog` attribute error in external skills script.

## [0.86.0] — 2026-07-26

### Added
- Feat: dynamic external skills fetching with project overrides.

### Fixed
- Fix: make playwright import lazy in conftest to prevent pytest collection failures.

## [0.85.5] — 2026-07-26

### Fixed
- add shipsafe ignore files for false positive security warnings

## [0.85.4] — 2026-07-26

### Fixed
- resolve remaining ruff linter warnings using noqa

## [0.85.3] — 2026-07-26

### Fixed
- read agent-meta-version from project.yaml in admin ui

## [0.85.2] — 2026-07-26

### Fixed
- Main-chat orchestrator bugfix merged to main

## [0.85.1] - 2026-07-26

### Fixed
- Add internal-docs to UI dropdown and update README architecture

## [0.85.0] - 2026-07-25

### Added
- Added ReqogniLoom & Honcho MCP registry project-config support.

## [0.84.0] - 2026-07-25

### Added
- **Context Compaction V2 (Single-Tree XML Architecture)**: Replaced the dual-tree legacy (Markdown) vs modern (XML) structures with a single unified XML standard (`<project>`, `<roles>`, `<providers>`).
- Live override capability: Submodule targets can now directly download updated model registries (`model-registry.json`) from GitHub via Admin UI ("Refresh via sync.py or GitHub override").

### Fixed
- Fixed case-sensitive filtering bug for providers in the models.dev live catalog.
- Fixed models.dev test assertions to dynamically support removed `ai-providers` entries.

### Removed
- Removed legacy `1-generic-modern` dual-tree architecture and `scripts/validate-modern-templates.py`.

## [0.83.0] - 2026-07-24

### Added
- **Knowledge Engine Framework**: Complete multi-phase implementation enabling structured knowledge capture, organization, and retrieval across projects.
  - Phase A: Activation mechanism, `knowledge.py` bundle manager, schema/index/log generators, path variables injection.
  - Phase B: 7 knowledge-worker agent templates (`knowledge-curator`, `knowledge-gardener`, `knowledge-indexer`, `knowledge-ingestor`, `knowledge-linter`, `knowledge-migrator`, `knowledge-querier`), conditional gating in delegation routing and intent tables, role-defaults entries.
  - Phase C: AdminUI integration with domain presets (`research`, `personal`, `business`, `book`, `internal-docs`, `custom`), knowledge-engine section writes support.
- **Native Extensions Whitelist**: Schema, validation, and Admin UI editor for managing provider-native extensions (plugins, hooks, skills) with explicit approval gates.
- Knowledge wiki bundle scaffolding with OKF-compliant structure (schema.md, sources/, wiki/, index.md, log.md).

### Fixed
- Test suite corrections for conditional block substitution.
- Knowledge schema rendering for bundle path variables.

### Changed
- `config/project-config.schema.json`: added `knowledge-engine` and `orchestrator.native-extensions` schema sections.
- `scripts/sync.py` and `scripts/lib/config.py`: Knowledge Engine activation and variables injection.
- Admin UI: new `/api/knowledge/*` endpoints for Knowledge Engine domain presets and content management.
- `rules/use-orchestrator.md`: gated knowledge-* agent roles behind knowledge-engine.enabled flag.

## [0.82.0] - 2026-07-23

### Added
- **Main-Chat Orchestrator Mode**: Main chat now acts as router and worker instead of spawning a separate orchestrator subagent. Simplifies multi-agent orchestration, eliminates singleton-rule violations, and reduces protocol overhead (no BARRIER/FANOUT, no A2A envelope).
- Intent-routing table in `rules/use-orchestrator.md` with 50+ agent classifications and routing guidance for the main chat.
- Explicit `orchestrator.mode: strict` default in `config/project-config.schema.json` with schema documentation.
- Admin UI updates to reflect orchestrator configuration structure and main-chat mode routing.

### Removed
- Standalone `orchestrator` subagent (`.claude/agents/orchestrator.md`) — no longer needed under main-chat mode.

### Changed
- `rules/use-orchestrator.md` restructured to support main-chat router+worker delegation pattern (one level deep, sequential).
- `scripts/sync.py` and `scripts/lib/config.py` updated to generate provider-specific agent configurations for main-chat mode.
- All provider-specific AGENTS/CLAUDE/GEMINI context files updated to document main-chat routing instead of separate orchestrator.

## [0.81.0] - 2026-07-22

### Added
- Optional, self-hostable `reqogniloom` MCP server registered in `config/mcp-registry.yaml` (`enabled-by-default: false`): exposes ReqogniLoom's requirement/architecture/test/traceability/ADR/risk/issue/glossary/AI-derivation tools over SSE with `X-API-Key` auth; administrative/destructive namespaces (`admin.*`, `user.*`, `permissions.*`, `audit.*`, `events.*`, `workspace.close`/`.reactivate`/`.delete`) are blocked. Setup guide at `docs/guides/mcp/reqogniloom-setup.md`, secrets template entries `MCP_REQOGNILOOM_URL` / `MCP_REQOGNILOOM_API_KEY` in `templates/configs/mcp-secrets.local-template.yaml`.
- Optional `role-group` field on agent roles, with a corresponding filter control in the Admin UI (`config/role-defaults.yaml`, `docs/ui/admin-ui.html`).
- Codeberg added as a supported Git platform (`config/project-config.schema.json`, `howto/setup/first-steps.md`, `scripts/lib/setup.py`).

### Fixed
- `AGENTS.md`/`CLAUDE.md` managed block is now correctly initialized above pre-existing foreign content instead of being appended after it, fixing stale/duplicated footer regeneration.
- Relaxed the `tier-override` schema validation that was rejecting valid per-provider tier customizations.
- Fixed provider definition ordering so `sync.py --only-variables` no longer runs before providers are defined.

## [0.80.0] - 2026-07-22

### Added
- Configurable native-extensions orchestrator-gate exemption: native provider extensions (plugins, hooks, skills — e.g. Claude "Superpowers") can now bypass the orchestrator gate when explicitly enabled via `.meta-config/project.yaml` (`scripts/lib/config.py`, `rules/1-generic/use-orchestrator.md`, `config/project-config.schema.json`, `docs/guides/project.yaml.example`).

## [0.79.1] - 2026-07-22

### Fixed
- Dead/non-functional registry-refresh button in the Admin UI now works.
- Opencode was incorrectly classified as `registry-only` in the model routing logic.
- Opencode's `models.dev` mode now returns raw model IDs without the namespace prefix (previously incorrectly prefixed).

## [0.79.0] - 2026-07-22

### Added
- Activated 9 previously-defined agent roles across all providers: `principal-developer`, `refactoring-specialist`, `technical-writer`, `tester`, `validator`, `accessibility-specialist`, `data-engineer`, `docker`, `mammouth-expert` (`.meta-config/project.yaml` roles list; generated into `.claude/agents/`, `.gemini/agents/`, `.opencode/agents/`, `.mammouth/agents/`).
- Environment-variable management: define secrets/config in `project.yaml` `environments:` section; sync.py generates per-platform `env.ps1` / `env.sh` / `env.unset.ps1` / `env.unset.sh` scripts under `.meta-config/`; Admin UI can list, add and delete environment variables via new `/api/environments` endpoints (`scripts/lib/env.py`, `scripts/admin-server.py`).
- Live model catalog integration in the Admin UI: per-provider toggle between the curated model registry and the live `models.dev` catalog (`model-source-preference` in `project.yaml`, `default-model-source` in `config/ai-providers.yaml`), pricing overlay (`config/pricing-overlay.yaml`) and model suggestions endpoint; redesigned models table (`docs/ui/specs/models-dev-table-redesign.md`, `docs/ui/admin-ui.html`, `tests/browser/test_models_page.py`).
- `ultra` tier added to Mammouth model presets across all tier profiles (Cheap, Normal, Advanced, Expensive, Expensive as Hell) in `config/tier-presets.yaml`.
- `@opencode-ai/models` dependency (`package.json`) to support the models.dev integration.

### Fixed
- Duplicate Honcho MCP registration in Opencode — the plugin-based entry and the MCP-generated entry collided; new `provider-skip` mechanism in the MCP registry lets a server opt out of generation for a given provider (`scripts/lib/mcp.py`).
- Honcho MCP now supports self-hosted instances via API key, not just the hosted default.
- Stale model dropdown in the Admin UI models table not reflecting the active provider/source selection (`docs/ui/admin-ui.html`).
- Provider sections in `AGENTS.md` are now generated dynamically as part of the managed block instead of going stale between syncs; header and footer are regenerated on every `sync.py` run.

### Changed
- Opencode `subagent_depth` set to `3` in generated Opencode settings and template.

## [0.78.0] - 2026-07-20

### Added
- Platform-specific best practices to all expert agents (Mammouth Plan vs Build modes, Claude CLI context, Gemini artifact guidance).

### Fixed
- Provider routing logic updated for shared AGENTS.md.
- Gemini and Mammouth now use AGENTS.md natively instead of generating redundant context files.
- Renamed `OPENCODE.project-template.md` to `AGENTS.project-template.md`.

## [0.77.0] - 2026-07-20

### Added
- Added full support for the **Mammouth Code** provider.
- Created `mammouth-expert` agent.
- Updated `ai-providers.yaml`, schema, and routing logic for Mammouth.
- Included `{{PROVIDER_ROUTING}}` dynamic variable injection via `scripts/lib/config.py` to keep agent definitions compact and provider-agnostic.

## [0.76.0] — 2026-07-18

### Added
- Regenerate static provider context headers (CLAUDE.md, AGENTS.md, GEMINI.md) on every `sync.py` run — eliminates stale headers after version bumps
- `sync-on-config-change` hook: automatically triggers `sync.py` when `.meta-config/project.yaml` is edited
- `--check` flag for `sync.py`: dry-run validation mode for CI pipelines; includes GitHub Actions workflow template (`howto/ci/sync-check.yml`)
- Sync status endpoint (`GET /api/sync/status`) and panel in admin UI showing last sync time, changed files, and validation state

### Fixed
- Missing `get_deactivation_status` import in deactivation handlers (caused `NameError` at runtime)

### Documentation
- Provider context regeneration revamp: architecture notes and upgrade guide (`docs/provider-context-regeneration.md`)

## [0.75.0] — 2026-07-16

### Added
- `sre-engineer` agent role: proactive reliability discipline, SLI/SLO definitions, error budgets, capacity planning, toil reduction and runbooks (`agents/1-generic/sre-engineer.md`, `agents/1-generic-modern/sre-engineer.md`, `config/role-defaults.yaml`)
- `technical-writer` agent role: external developer- and user-facing docs, API references, getting-started guides, SDK docs, tutorials, CLI help and UX microcopy (`agents/1-generic/technical-writer.md`, `agents/1-generic-modern/technical-writer.md`, `config/role-defaults.yaml`)
- `data-engineer` agent role: ETL/ELT pipelines, data-layer schema migrations, data quality checks, lineage analysis and pipeline monitoring (`agents/1-generic/data-engineer.md`, `agents/1-generic-modern/data-engineer.md`, `config/role-defaults.yaml`)
- `accessibility-specialist` agent role: WCAG 2.1/2.2 compliance audit, ARIA checks, keyboard navigation, screen reader guidelines, color contrast and focus management (`agents/1-generic/accessibility-specialist.md`, `agents/1-generic-modern/accessibility-specialist.md`, `config/role-defaults.yaml`)
- `refactoring-specialist` agent role: systematic large-scale code transformation, Strangler Fig, incremental refactoring, legacy modernization and feature-flag-driven rewrites (`agents/1-generic/refactoring-specialist.md`, `agents/1-generic-modern/refactoring-specialist.md`, `config/role-defaults.yaml`)
- `product-manager` agent role: strategic product management, backlog, user stories, sprint planning, RICE/MoSCoW prioritization and KPI definition (`agents/1-generic/product-manager.md`, `agents/1-generic-modern/product-manager.md`, `config/role-defaults.yaml`)

### Changed
- `devops-engineer` 1.2.0 MINOR: add Reliability Delegation section (`agents/1-generic/devops-engineer.md`, `agents/1-generic-modern/devops-engineer.md`)
- `documenter` 1.5.0 MINOR: add Scope Boundaries section (`agents/1-generic/documenter.md`, `agents/1-generic-modern/documenter.md`)
- `explorer` 1.1.0 MINOR: add Structured Output Contract, Module Overview, Hotspots and Dependency Graph sections (`agents/1-generic/explorer.md`, `agents/1-generic-modern/explorer.md`)
- `log-analyzer` 1.2.0 MINOR: add Scope & Delegation section (`agents/1-generic/log-analyzer.md`, `agents/1-generic-modern/log-analyzer.md`)
- `requirements` 1.5.0 MINOR: add User Story Mode section (`agents/1-generic/requirements.md`, `agents/1-generic-modern/requirements.md`)
- `security-auditor` 1.3.0 MINOR: add Supply Chain Security and Finding-Format sections (`agents/1-generic/security-auditor.md`, `agents/1-generic-modern/security-auditor.md`)

## [0.74.1] — 2026-07-16

### Fixed
- Add Codeberg as valid GIT_PLATFORM option in the platform enum
- Fix provider-isolation save crash
- Expose intent-routing table to main-chat orchestrator mode

### Docs
- Correct main-chat-orchestrator-mode.md to reference INTENT_ROUTING_TABLE

## [0.74.0] — 2026-07-16

### Added
- `principal-developer` agent role: senior escalation target for complex architecture decisions, `orchestrator_only: true` (`agents/1-generic/principal-developer.md`, `agents/1-generic-modern/principal-developer.md`, `config/role-defaults.yaml`)
- `intern-developer` agent role: learning-focused agent for simple tasks scoped to ≤1 file (`agents/1-generic/intern-developer.md`, `agents/1-generic-modern/intern-developer.md`, `config/role-defaults.yaml`)
- `database-engineer` agent role: DB schema design, migrations, query optimization (`agents/1-generic/database-engineer.md`, `agents/1-generic-modern/database-engineer.md`, `config/role-defaults.yaml`)
- `incident-responder` agent role: production incident coordination, RCA, post-mortem documentation (`agents/1-generic/incident-responder.md`, `agents/1-generic-modern/incident-responder.md`, `config/role-defaults.yaml`)
- `dependency-auditor` agent role: dependency audits, CVE checks, license compliance (`agents/1-generic/dependency-auditor.md`, `agents/1-generic-modern/dependency-auditor.md`, `config/role-defaults.yaml`)
- `ultra` tier added to all tier presets, above `max` — reserved for last-resort escalation (`config/tier-presets.yaml`)

### Changed
- `dev-review-loop` reflection pair now escalates to `principal-developer` on block instead of the orchestrator (`config/role-defaults.yaml`)
- `blocked-review-v1` handoff contract updated with runtime exemptions for principal-developer escalation (`scripts/lib/consistency/handoff_contracts.py`)

## [0.73.0] — 2026-07-16

### Added
- `e2e-tester` agent role: E2E tests, visual regression and accessibility audits via Playwright — user-flows instead of isolated units (`agents/1-generic/e2e-tester.md`, `config/role-defaults.yaml`)
- Playwright MCP server for browser automation and E2E tests (`config/mcp-registry.yaml`, `.claude/rules/mcp-playwright.md`)
- Main-chat orchestrator mode concept promoted to active (`docs/concepts/active/main-chat-orchestrator-mode.md`)

### Changed
- Web-development capabilities added to `developer`, `senior-developer`, `junior-developer` and `performance-optimizer` agents, including browser verification steps (`agents/1-generic/`, `agents/1-generic-modern/`)

## [0.72.0] — 2026-07-15

### Added
- Honcho MCP server integration: persistent cross-session memory for agents (`config/mcp-registry.yaml`, `enabled-by-default: false`)
- Honcho setup guide (`howto/mcp/honcho-setup.md`) with tool reference and activation instructions
- `MCP_HONCHO_URL` secrets template entry (`howto/configs/mcp-secrets.local-template.yaml`)
- Generated MCP rule files: `.claude/rules/mcp-honcho.md`, `.claude/rules/mcp-viz-logger.md`

### Fixed
- MCP rule-file generation for providers without explicit `rules_dir` — Claude provider was silently skipping rule generation (`scripts/lib/mcp.py`)

### Changed
- `dod-push-check.sh`: Config discovery migrated from `agent-meta.config.json` to `.meta-config/project.yaml`; PyYAML dependency replaced with stdlib fallback

## [0.71.2] — 2026-07-14

### Documentation
- docs: reconcile viz-event-schema with emitted events (#345)

## [0.71.1] — 2026-07-13

### Fixed
- viz-server.py: fix missing importlib import (caused startup crash)
- viz-logger.py + admin-server.py: add --root PROJECT_ROOT override so .agent-meta/ submodule paths resolve correctly in target projects
- viz-report.py + live-dashboard.html: fix delegate_out event rendering (events were silently dropped)
- lib/viz.py: fix newline injection (malformed output)

## [0.71.0] — 2026-07-12

### Added
- feat: add tool risk classification section to orchestrator agent

### Fixed
- fix: add provider limits and execution trace isolation to A2A delegation rules

### Documentation
- docs: document instruction bleed risk in platform composition rules
- docs: add best-practice audit report (2026-07) and circuit-breaker/DoD-gate/judge concept patterns

## [0.70.0] — 2026-07-12

### Changed — Token Efficiency (Phase 6)
- **Flat Orchestrator Mode Flags** (`ORCH_MODE_*`): Replaced nested `{{#if}}/{{else}}` blocks with three flat boolean flags (`ORCH_MODE_DISABLED`, `ORCH_MODE_STRICT`, `ORCH_MODE_ADVISORY`) — eliminates nesting-risk in conditional stripping
- **AGENT_HINTS_CLAUDE** (new parameter): `include_table=False` option for providers (like Claude) that inject agent descriptions natively — removes ~1.5 KB duplication
- **hint/description-Deduplication**: Automatic deletion of redundant `hint` field when identical to `description` in agent frontmatter (v220+ in agents.py)
- **Lazy-Loaded Orchestrator Blocks**: SE-Mode, A2A-Protocol, Checkpointing, Quality-Pipelines now loaded from `snippets/orchestrator/` at build-time instead of hardcoded — enables selective disabling via empty variables
- **Backup API Endpoints** (v0.68.0+): Added `/api/backups`, `/api/backups/create`, `/api/backups/restore`, `/api/backups/<archive>` DELETE for config versioning

### Fixed
- **Singleton-Block Injection** for spawn-capable agents only: Singleton constraint now limited to worker agents that can actually spawn (avoiding spurious warnings in non-spawning agents)
- **Submodule Path Fallback**: `.agent-meta/` fallback added to `_list_agent_templates()` for projects using agent-meta as submodule

## [0.68.0] - 2026-07-12

### Added
- **Backup API Endpoints**: Added `GET /api/backups`, `POST /api/backups/create`, `POST /api/backups/restore`, and `DELETE /api/backups/<archive>` endpoints to `admin-server.py`.
- **Backup Configuration**: Added `backup` config block with `retention` settings (`max_backups`, `max_age_days`) to `project.yaml`.
## [0.67.0] - 2026-07-10

### Added
- **Pipeline Match Check auto-generated**: `{{PIPELINE_MATCH_TABLE}}` is now dynamically assembled from `quality_pipelines` signal_keywords in `role-defaults.yaml` — eliminates hardcoded pipeline tables in orchestrator
- **Intent-Routing auto-generated**: `{{INTENT_ROUTING_TABLE}}` is now dynamically assembled from `routing` hints in `role-defaults.yaml` — eliminates hardcoded intent routing in orchestrator
- **`agents/1-generic-modern/` directory**: Phase 1 token-optimization PoC with reference-agent, developer, and orchestrator templates using 6-block XML structure

### Changed
- **Token-Optimierungs-Offensive**: ~200 KB token savings through compression of all agents, rules, and commands across the framework
- **se-orchestrator fully removed**: Agent file, schema, tests, and all documentation references deleted — replaced by `orchestrator (SE-Mode)` nomenclature
- **AGENTS.md streamlined**: Rules-Summary block (89 lines of token overhead) removed from managed block
- **ARCHITECTURE.md reduced to 53 lines**: Detailed architecture moved to `ARCHITECTURE.full.md`
- **49 active roles** (down from 50 after se-orchestrator removal)
- **Documentation references normalized**: 15-file audit updating `se-orchestrator` → `orchestrator (SE-Mode)` or `[deprecated]` across CODEBASE_OVERVIEW, ARCHITECTURE, README, and cascade docs

### Fixed
- **Admin UI section-whitelist expanded**: `_write_project_section` whitelist in `admin-server.py` expanded from 7 to 23 keys — enables saving of `roles`, `orchestrator`, `viz`, `admin-ui`, and provider settings
- **Admin UI key-name corrections**: `workflow_tier` / `permission_mode` key mismatches fixed in `admin-ui.html`
- **Admin UI cleanup**: Removed CSS artifacts and stale se-orchestrator agent cards from `agent-graph.html`
- **Placeholder validation**: `sync.py --validate` reports 0 warnings after full reference normalization

### Removed
- **`se-orchestrator.md`** agent file deleted
- **`se-orchestrator.schema.json`** deleted
- **Legacy SE test scenarios** (SE-01, SE-03, SE-04) removed — replaced by updated manual tests
- **Hardcoded pipeline/intent tables** from orchestrator — now auto-generated from role-defaults.yaml

## [0.66.0-beta.4] - 2026-07-02

### Changed — Token Optimization Phase 2 (Top-10 Compactification)
- **ui-ux-designer**: 12200 → 7907 chars (-35%, 3050 → 1976 tokens) — JSON schema examples replaced with field-table + schema-reference
- **prompt-engineer**: 12658 → 6065 chars (-52%, 3164 → 1516 tokens) — Best-Practices sections consolidated into reference tables
- **code-reviewer**: 11237 → 9351 chars (-17%, 2809 → 2337 tokens) — JSON output schema replaced with field-table
- **export-manager**: 9239 → 5647 chars (-39%, 2309 → 1411 tokens) — Two JSON schemas replaced with field-tables + snippet references
- **performance-optimizer**: 9040 → 6589 chars (-27%, 2260 → 1647 tokens) — JSON output schema + workflow phases consolidated
- **devops-engineer**: 9033 → 6451 chars (-29%, 2258 → 1612 tokens) — Pipeline-YAML + K8s-Manifest + JSON schema replaced with snippet references
- **api-specialist**: 8664 → 6542 chars (-24%, 2166 → 1635 tokens) — OpenAPI-YAML + JSON schema replaced with snippet reference
- **feature**: 8456 → 5698 chars (-33%, 2114 → 1424 tokens) — 8 step-by-step blocks collapsed into single lifecycle table
- **concept-reviewer**: 6978 → 5477 chars (-22%, 1744 → 1369 tokens) — 7 review dimensions + reflection-loop consolidated into tables

### Fixed
- **Dead link cleanup**: Removed references to deleted `_wf-skill-lifecycle.md`, `_wf-claude-review.md`, `_wf-git-ops.md`, `_wf-security-audit.md` in `agent-meta-manager.md`, `git.md`, `security-auditor.md`
- **Provider-agnostic consistency**: All compactifications are pure Markdown reductions — no XML/Modern-format, no provider-specific syntax. All 4 top providers (Claude, Opencode, Gemini, Continue, Copilot) work identically.
- **Placeholder validation**: Added `A2A_MAX_DEPTH`, `FILE_AFFINITY_HINT`, `ANALYSIS_ENABLED`, `SE_MODE_BLOCK`, `A2A_PROTOCOL_BLOCK`, `CHECKPOINTING_BLOCK`, `QUALITY_PIPELINES_BLOCK` to `_BUILTIN_VARS` in `scripts/lib/consistency/placeholders.py` — eliminates 7 false-positive consistency warnings

## [0.66.0-beta.3] - 2026-07-02

### Changed — Token Optimization Phase 1 (Quick-Wins)
- **Orchestrator externalized**: 4 conditional blocks (SE-Mode, A2A-Protocol, Quality-Pipelines, Checkpointing) moved to `snippets/orchestrator/*.md`, reducing orchestrator.md from 35836 → 22878 chars (-36%, 8959 → 5719 tokens).
- **A2A handoff documentation consolidated**: Reduced duplication between orchestrator and reference-agent templates.
- **AGENTS.md managed-block compactified**: Root managed-block trimmed from 669 → 151 lines (-77%) via compact rule summaries (title + 1-sentence summary + path).
- **`_wf-*.md` workflow files deleted**: 9 unused reference files removed, knowledge preserved in agent templates and rules files. See `agents/1-generic/_README.md` for mapping.
- **Compact-Mode default enabled**: `orchestrator.handoff.compact-mode: true` (was `false`) — A2A envelopes use short field names by default.
- **Continue prompt-mode `slim`**: `provider-options.Continue.prompt-mode: slim` (was `full`) — reduces Continue generated prompts to ~80 lines.

### Internal
- New helper `_extract_rule_compact_from_content()` in `scripts/lib/context.py`.
- `_collect_embedded_rules_md()` gained `compact: bool` parameter.
- `_build_opencode_managed_block()` passes `compact=True` for Opencode provider.

---

## [0.66.0-beta.2] - 2026-07-01

### Added
- **Prompt-Modernization PoC**: Modern Mode with 6-block XML structure for agent prompts (`feat/prompt-modernization-poc`)
- **Prompt-mode awareness**: `log`, `admin-server`, `admin-ui` now respect prompt-mode configuration (legacy/hybrid/modern)
- **Admin UI prompt-modes page**: `/project/prompt-modes` page for viewing and managing prompt-mode settings per agent
- **XML-anchor support**: Composition patches can now target XML anchors in Modern-mode templates
- **prompt_mode consistency check**: `consistency-check.py` validates prompt_mode alignment across generated agents
- **Singleton-Constraint injection**: `sync.py` injects Singleton-Constraint block into Worker agent files to prevent recursive spawning
- **A2A anti-re-delegation gates**: Configurable depth-limit, self-handoff rejection, T-size-limit, re-delegation detection (`rules/a2a-delegation-gates.md`)
- **Gate #5 — Singleton-Orchestrator Spawn Rule**: Prevents Workers from spawning additional Orchestrator instances
- **prompt-engineer agent template**: New role for prompt design, review and optimization (#337)

### Fixed
- Prompt-engineer agent template corrections and refinements
- Various minor fixes in prompt-modernization integration

### Changed
- Orchestrator-singleton-guard concept integrated into prompt-modernization-poc branch

### Documentation
- Active concept: prompt-modernization (Phase 1 complete)
- Active concept: singleton-orchestrator moved to `active/`
- Active concept: SE-und-Prompt-Modernisierung moved to `active/`
- Updated CODEBASE_OVERVIEW.md and README.md for prompt-modernization and singleton-guard

---

## [0.65.2] - 2026-06-28

### Fixed
- Orchestrator Singleton Guard (verhindert Rekursion, max Depth 10)
- Tests fuer Singleton-Verhalten ergaenzt

---

## [0.65.1] - 2026-06-22

### Fixed
- Per-provider tier presets: all 5 presets (Cheap/Normal/Advanced/Expensive/Expensive as Hell) now have `providers:` sections for Claude, Gemini and Opencode with correct model IDs
- Opencode model IDs unified with `opencode-go/` prefix; `qwen3.7-plus` replaces `qwen3.6-plus`; `flash-free` removed; aliases cleaned up (`config/ai-providers.yaml`)
- Core bug in `scripts/lib/roles.py` tier resolver: now uses `providers.<name>.tiers` before global fallback — previously all Opencode agents received Claude model IDs
- Admin UI autocomplete performance: per-provider datalists replace a single global list with thousands of entries (Tier Presets + Provider Tier Overrides dialog) (`docs/admin-ui.html`)
- Outdated project-level model overrides: Opencode prefix corrected from `opencode/` to `opencode-go/` (`.meta-config/project.yaml`)

---

## [0.65.0] - 2026-06-22

### Added
- Model discovery from OpenRouter (338 models) and OpenCode Zen/Go (68 models) via keyless APIs
- Model curation system: blacklist, disable, enable states (`config/model-curation.yaml`)
- Registry persistence guard: populated registry preserved on network failure
- Tier presets redesign: direct model-id assignment (`tiers:`) replaces tier-to-tier mapping
- Backward-compatible: old `mapping:` format still resolved
- Project-local tier presets override global ones in `resolve_model`
- OpenCode unified provider: Zen + Go merged, `display-name` field in ai-providers.yaml
- Admin UI: Edit/Save/Cancel flow for pricing, per-model enable/disable/blacklist
- Admin UI: Quick-filter strip (Claude/OpenCode/GitHub/OpenAI/Google) in model dashboard
- Admin UI: Resolved View + Edit Mappings tabs in Tier Presets
- Admin UI: Per-provider datalist filtering in Provider Tier Mappings
- Admin UI: Project Tier Override panel on ai-providers page
- `display-name` field for providers, surfaced in all admin dialogs

### Fixed
- `SyncLog.error` missing method caused `AttributeError` crash in target repos
- `resolve_model` passed `pc` instead of `provider_config` (wrong type, runtime error)
- Tier-preset dropdown fell back to stale hardcoded list with removed SE variants
- Fabricated `OPENCODE_GO_MODELS` replaced with real API data from `opencode.ai/zen/go/v1/models`
- HTTP 403 from OpenCode endpoints fixed with correct `User-Agent` header

### Changed
- `tier-presets.yaml` migrated to new `tiers:` format (all 5 presets)
- OpenCode provider: `Opencode` (Zen) and `OpencodeGo` (Go) merged into single `Opencode`
- Model registry now sourced from live APIs, not hardcoded data

### Removed
- Fabricated hardcoded `OPENCODE_GO_MODELS` list
- `scripts/patch_ui.py` (obsolete one-shot script)
- `Normal (SE)` and `Advanced (SE)` pseudo-presets (SE is now a boolean flag)

---

## [0.64.1] — 2026-06-20

### Added

- **SE_MAX_CELLS and cost_limit_eur variables**: New configuration variables for SE decomposition control — limits cell count and estimated cost per decomposition run.
- **Resilience criterion in se-critic (v1.7.0)**: Fifth evaluation dimension added to SE architectural critique — assesses fault tolerance and recovery capabilities.
- **Design-by-Contract fields in se-interface-mgr (v1.6.0)**: Interface specifications now support preconditions, postconditions, and invariants per DbC methodology.

### Changed

- **se-orchestrator deprecated in role-defaults**: SE cascade implementation stage now routed through main orchestrator (SE-Mode) instead of separate se-orchestrator role.

### Fixed

- **SE-framework consistency**: Aligned config, templates, and documentation — V&V agents marked as implemented, corrected agent count to 14 in concept docs.

---

## [0.64.0] — 2026-06-20

### Added

- **Config audit routine** (`scripts/lib/config_audit.py`): Detects 4 categories of config drift — roles without template, templates without role-default, deprecated roles (auto-fixable), and orphaned pipelines/reflection-pairs.
- **`--audit-config` / `--audit-config --apply` CLI flags**: `--audit-config` reports findings; `--audit-config --apply` auto-fixes deprecated roles by commenting them out in `project.yaml` (idempotent, comment-preserving, reversible).
- **Admin-UI "Config audit" panel**: New panel with REST endpoints `GET /api/config-audit` and `POST /api/config-audit` for interactive audit and apply from the admin interface.
- **End-of-sync audit warnings**: Non-blocking warnings for all 4 audit categories printed at the end of every `sync.py` run.

### Fixed

- **Deprecated agent templates excluded from sync**: Templates with `deprecated: true` frontmatter (e.g. `se-orchestrator`) are no longer generated or listed in any output — central filter applied in `collect_sources`.
- **Config audit false-positive for multi-instance roles**: Roles using `based-on` with multiple instances are no longer incorrectly flagged as missing role-defaults in the audit output.

---

## [0.63.0] — 2026-06-20

### Added

- **3-tier SE developer cascade**: Three new agent roles (`se-junior-developer`, `se-developer`, `se-senior-developer`) implement a tier-based leaf-node strategy with interface discipline — same-level communication only via the next-higher tier; contract-first implementation against `se-interface-mgr` specs.
- **`implementation` stage in SE cascade pipeline**: New pipeline stage inserted after `termination` and before `validation`; `se-orchestrator` routes leaf nodes tier-based depending on interface count and cross-cutting concerns.

### Changed

- **SE cascade pipeline routing**: `se-orchestrator` now dispatches to `se-junior-developer` (0–1 interfaces, trivial), `se-developer` (2–4 interfaces, standard), or `se-senior-developer` (5+ interfaces, boundary-level, security/performance-critical) based on interface complexity.

### Docs

- Updated `07-se-cascade.md` with implementation stage documentation.
- Updated `se-agent-concept.md` with the 3-tier developer model.
- Updated `instantiate-project.md` with new SE developer roles.

---

## [0.62.1] — 2026-06-18

### Fixed

- **SE recursive folder structure**: SE file-based output now uses recursive folder nesting with System/Component designation postfix naming; SE output conventions updated in orchestrator, se-requirements, and se-architect agents.
- **A2A payload.t size limit**: Hard 300-character limit on A2A `payload.t` field to prevent inline prose dumps in agent-to-agent handoff envelopes.

---

## [0.62.0] — 2026-06-18

### Added

- **SE cascade rebuild**: Pipeline von 5 auf 9 Stages erweitert (l0-stakeholder, l1-requirements, l1-architecture, l2-requirements, l2-architecture, l2-interface, l3-requirements, l3-architecture, termination, validation)
- **SE-spec DoD presets**: Drei neue DoD-Presets (spec-optional, spec-driven, spec-certified) mit se-required Feld
- **Configurable SE output directory**: SE/L{n}/{SystemName}/L{n}_{SystemName}_{Requirements|Architecture}.md
- **Component/system designation**: designation-Feld in se-termination Output (ISO terminology)

### Changed

- **SE mode integration**: SE-Mode direkt im normalen Orchestrator via {{#if SE_ENABLED}} — se-orchestrator deprecated
- **Dynamic depth control**: SE_MAX_DEPTH → SE_MIN_DEPTH + SE_MAX_DEPTH (dynamisch)
- **Generic ID prefixes**: REQ-L{n}-NNN / ARCH-L{n}-NNN statt component/sub-system-spezifisch
- **Pipeline validation**: Actionable hints bei fehlenden Rollen

### Removed

- **Strict Stop Rule L3**: Entfernt für flexible Tiefensteuerung

### Fixed

- Issue #323 geschlossen: DoD/SE-Beziehung dokumentiert

---

## [0.61.1] — 2026-06-17

### Fixed

- Add `.agent-meta/` fallback path for admin UI bundle resolution ([#322](https://github.com/Popoboxxo/agent-meta/pull/322), fixes [#321](https://github.com/Popoboxxo/agent-meta/issues/321))

---

## [0.61.0] — 2026-06-16

### Added

- **Admin UI — viz dashboard integration**: new `/viz-dashboard` page embeds the Viz dashboard via iframe; Start/Stop/Restart toggle for Viz and MCP subprocesses via new CSRF-protected routes `POST /api/subserver/{viz|mcp}/{start|stop|restart}`.
- **VizManager lifecycle methods**: `start_viz`, `stop_viz`, `restart_viz`, `start_mcp`, `stop_mcp`, `restart_mcp` in `scripts/admin-server.py`.
- **project.yaml thematic sub-pages**: dedicated editor pages (General, Providers & Platforms, Roles, Orchestrator, Viz & Admin, Model overrides, Advanced/Raw) replace the previous single generic schema editor.
- **Non-destructive section save**: new route `PUT /api/config/project/section` performs read-modify-write deep-merge, preserving unrelated top-level keys.
- **Typo-safe config data sources**: new API routes `GET /api/providers` (with model_tiers and model_aliases per provider), `GET /api/platforms`, and `GET /api/roles` back dropdowns, checkboxes, and multi-selects from real data instead of free-text inputs.
- **Visual model-overrides table editor**: provider → role → provider-specific model dropdown; replaces raw JSON textarea for `model-overrides` config.
- **Views separation in Admin UI**: Dashboard panels explain the Framework Defaults vs. Project Instance Config mental model; `config/*.yaml` (global, read-only) and `.meta-config/project.yaml` (project instance) are now visually distinguished.

### Changed

- **Admin UI navigation**: redundant `/config/project-target` nav entry removed — it pointed to the same file as `/config/project` and is superseded by the new thematic sub-pages.
- **Nested forms replace JSON textareas**: `orchestrator.handoff`/`token-budget` and `provider-options` use structured form inputs rather than raw JSON editing.

### Removed

- **`config/project.yaml`**: deleted 15-line stub file — it was dead configuration never read by `sync.py`; the canonical project config lives at `.meta-config/project.yaml`.

---

## [0.60.0] — 2026-06-15

### Added

- **Integrations Framework Concept**: new concept document (`docs/concepts/integrations-framework.md`) defining the semble-reference integration model — provider-agnostic integration patterns for external skill connectors.
- **Replacement commands**: `admin.md`, `checkpoint.md`, `analysis.md`, `open-docs.md` replace the former `viz-*` command suite — purpose-built commands for admin UI lifecycle, orchestrator session management, AST dependency analysis, and documentation browser.
- **Admin UI — target-repo view**: super-admin mode now exposes the meta-repo's own `.meta-config/project.yaml` as a "Target repo" section with a dedicated sidebar nav item (`/config/project-target`).
- **Unified admin server entry-point**: `admin-server.py` becomes the single entry-point starting Viz dashboard and MCP SSE server as supervised subprocesses; `--no-viz` flag for lightweight / CI use; `/api/subserver-status` endpoint.
- **A2A handoff schema**: complete schema with `timeout_seconds` and `escalation` fields; `delegation.a2a_envelope` boolean in `project-config.schema.json` for per-project opt-in.
- **max_tokens support**: Claude provider now supports `max_tokens` injection and corrected temperature handling (`scripts/lib/agents.py`, `scripts/lib/roles.py`).
- **Commands howto**: `howto/features/commands.md` documents the full Commands System (REQ-CMD-09).
- **GitHub Actions validation pipeline**: `.github/workflows/validate.yml` — CI workflow validating generated files on every push.

### Fixed

- **PAL delegation engine gaps**: documented build-time vs runtime placeholder split; added schema-awareness (`get_schema_ref()`, `validate_envelope()` with graceful degradation); added Agent Return Format section (`STATUS/RESULT/ARTIFACTS/ERRORS`) to orchestrator (v3.29.0).
- **Shell injection in dod-push-check.sh**: replaced `eval` with `bash -c` to prevent injection.
- **Orchestrator-first rule missing for Gemini**: generic orchestrator-first rule now enforced on Gemini platform.
- **PyYAML missing — graceful fallback**: `reflection.py` and `setup.py` now print a clear actionable error and exit cleanly instead of raising `ImportError` traceback.

### Changed

- **viz-* commands removed**: `viz-mindmap.md`, `viz-report.md`, `viz-toggle.md`, `viz-watch.md` replaced by the four purpose-built commands above.
- **Orchestrator extended**: `use-orchestrator.md` rule expanded with Main-Chat-Modus section; orchestrator agent gains full `checkpoint`, `analysis`, and `open-docs` awareness.

---

## [0.59.0] — 2026-06-15

### Added

- **Admin UI**: new single-file web frontend (`docs/admin-ui.html`) with Vanilla JS and dark theme — zero dependencies, browser-native editor.
- **Admin Server** (`scripts/admin-server.py`): stdlib HTTP server for config read/write operations, sync.py integration, SSE live events — no external dependencies.
- **Complete Admin Roadmap**: all 6 phases implemented in a single release:
  - Phase 1: Static viewer for current agent-meta state
  - Phase 2: Edit and validate configuration changes inline
  - Phase 3: Role drag-and-drop with delegation graph visualization
  - Phase 4: Pipeline builder for orchestrator workflows
  - Phase 5: Super-admin editors for skills, MCP, DoD, delegation rules, export targets, role-defaults, AI providers, and agent templates
  - Phase 6: Live-sync watcher for real-time configuration updates
- **Security hardening**: loopback-only binding, CSRF/Origin validation, no innerHTML sinks, atomic writes with backup.
- **Admin CLI flags**: `sync.py --admin`, `sync.py --admin-only`, `sync.py --admin-port` for flexible deployment.
- **Test coverage**: 24 unit tests for admin-server with full integration coverage.

---

## [0.58.0] — 2026-06-14

### Added

- **Framework-wide conditional A2A (token optimization)**: the A2A Handoff Protocol is now gated behind `A2A_PROTOCOL_ENABLED` across **all** agents (orchestrator, developer, junior/senior-developer, validator, feature, ideation) — not just the orchestrator. When `orchestrator.handoff.protocol` is `none`/`false`, no generated agent mentions envelopes, `handoff_id`, or `payload` anymore. The per-agent A2A sections were also compacted (e.g. developer 216 → 182 lines, feature 305 → 267, ideation 203 → 174), so even with A2A **on** the agents are leaner. Per-provider verified across all 5 providers: with A2A off the orchestrator drops ~18% (e.g. Claude 481 → 394 lines) while native delegation syntax stays intact.
- **Conditional orchestrator sections (token optimization)**: the A2A Handoff Protocol (~90 lines), Outcome Caching, and Checkpointing sections are now generated only when actually enabled. New flags `A2A_PROTOCOL_ENABLED` (from `orchestrator.handoff.protocol`; disable via `none`/`false`) and `CHECKPOINTING_ENABLED` (disable via `orchestrator.checkpointing: false`) gate them. The delegation context format (`TASK`/`CONTEXT`/`CONSTRAINTS`/`EXPECTED_OUTPUT`) was lifted out of the A2A block so structured context survives even when A2A is off.
- **3-tier developer system**: new roles `junior-developer` (tier `fast` — trivial, tightly-scoped changes with a structured ESCALATE protocol) and `senior-developer` (tier `max`, project memory — architecture impact, cross-cutting refactorings, hard bugs, DECISION notes). The orchestrator routes by difficulty and handles escalations without a user round-trip; active only when both roles are enabled (`DEVELOPER_TIERS_ENABLED`).
- **PAL conditionals**: `{{#if PAL_*}}...{{/if}}` blocks are now evaluated per provider by the DelegationSyntaxEngine (e.g. the orchestrator Tools section appears only for providers with `tool_preamble: true`).
- **PAL diagnostics**: missing or unknown PAL placeholder definitions now produce sync warnings instead of being silently removed.
- **Gemini registration notice**: every generated `.gemini/agents/*.md` starts with a note that the agent must be registered via `define_subagent` (Gemini is API-registered, not file-discovered).
- **SE export adapter** (`scripts/lib/se_export/`, CLI `scripts/se-export.py`): Markdown output (default) and GitHub Issues (Phase 2 config), with tests.
- **Orchestrator token-budget tracking** (`orchestrator.handoff.token-budget`, default 10 % session overhead cap).
- **CI workflow** (`.github/workflows/orchestration-test.yml`): orchestration/runtime tests and template validation.

### Fixed

- **A2A protocol leaked when disabled**: `{{PAL_HANDOFF}}` emitted the full A2A envelope protocol in the orchestrator's Parallel Execution Engine even when `A2A_PROTOCOL_ENABLED` was false — now gated. The developer-tier escalation protocol also referenced `payload.ctx`/`trace_parent`/`handoff_id` unconditionally; it is now phrased protocol-neutrally with the A2A-specific parts conditional.
- **Orchestrator Tools section leaked to all providers**: the generic conditional cleanup stripped `{{#if PAL_TOOL_PREAMBLE}}` markers before the PAL engine could evaluate them — PAL substitution now runs first.
- **Provider names in generic orchestrator**: the Provider-Transport table (Claude/Gemini/... names) violated the provider-agnostic policy — replaced with abstract transport wording (orchestrator 3.21.0).
- **PAL replacement corruption risk**: replacement strings containing backslash sequences are no longer interpreted as regex group references.
- **UnicodeEncodeError on Windows consoles**: sync.py crashed when printing the sync report on cp1252 terminals — stdout/stderr are now forced to UTF-8.
- **opencode.json JSONC parsing**: trailing commas and BOM in JSONC settings files broke parsing, silently skipping MCP injection and provider isolation. Shared lenient reader now lives in `lib/io.py`.
- **Scalar template variables**: YAML scalars (`true`, `20`) in `variables:` crashed substitution with TypeError — values are now coerced to template strings (`"true"`/`"false"` for booleans).
- **Schema gaps**: 5 provider-expert roles (`claude-expert`, `gemini-expert`, `opencode-expert`, `continue-expert`, `copilot-expert`) and the `Copilot` provider were missing from `project-config.schema.json`, producing false validation warnings.
- **Consistency-check false positives**: placeholder checker now knows all `build_variables()` built-ins (orchestrator flags, generated tables) and the dynamic `PAL_*` / `PIPELINE_*_BLOCK` families; orchestrator-table check now finds roles that share a table cell.

### Changed

- **All ~41 generic agent templates condensed**: removed redundancy and dead weight (−1077 source lines); `xml-section-wrapping`, `critical-rules-footer`, and `viz.server` disabled in project.yaml — slimmer generated agents.
- **Concept documents**: verified implementation status annotated; central `CONCEPT_INVENTORY.md` removed.
- **Deduplicated sync warnings**: identical warnings (one per provider) are now reported once.
- **Claude provider switch**: project config moved from Gemini/Opencode to Claude-only output — `.claude/` regenerated (including the `doc-now` and `report-bug` commands), `.gemini/` removed.

---

## [0.57.1] — 2026-06-01

### Fixed

- **COCOPILOT.md typo**: Renamed `COCOPILOT.md` to `COPILOT.md` — fixes broken file reference for Copilot platform.
- **Gemini settings.json not initialized**: Gemini `settings.json` was never created during sync, causing missing configuration in Gemini projects.
- **Gemini orchestrator had zero tools**: Gemini orchestrator agent received an empty tool list, breaking all delegation capabilities.
- **Cross-block matching in conditional stripping**: Prevented false-positive matches when stripping inactive `{{#if}}` blocks across separate template sections.

### Changed

- **use-orchestrator rule shortened**: Reduced from 188 to 29 lines by extracting verbose content to lazy-load `_wf-use-orchestrator.md` file. (#280)
- **Orchestrator template reduced**: Shrunk from 547 to 323 lines (-41%) by extracting workflow details to `_wf-*.md` files.
- **PAL wiring completed**: Moved all provider-specific syntax from generic templates into platform adapter templates — full Provider Abstraction Layer integration. (#278)
- **Orphaned GEMINI.md removed**: Removed stale root-level `GEMINI.md` — Gemini now correctly reads `.gemini/GEMINI.md`.

---

## [0.57.0] — 2026-05-31

### Added

- **Provider Abstraction Layer (PAL)**: 3-layer architecture that eliminates cross-provider syntax leaks and enables clean orchestration across Gemini, Continue, and Copilot. Resolves Issue #277.
  - **Layer 1 — Generic Core**: Provider-agnostic agent templates in `1-generic/` remain strictly universal with zero provider-specific references.
  - **Layer 2 — Platform Adapters**: Provider-specific orchestration patches and syntax normalization in `2-platform/` for Gemini, Continue, and Copilot.
  - **Layer 3 — Bootstrap Engine**: Dynamic provider detection and config injection at sync-time, ensuring each generated agent receives only the tools and syntax valid for its target provider.
- **9 new files**: PAL core modules, provider adapter templates, and bootstrap engine components.
- **Provider-specific patches**: Gemini, Continue, and Copilot orchestration templates with native tool mapping and syntax isolation.
- **HowTo documentation**: Complete PAL setup guide and migration instructions for existing projects.

### Changed

- **5 modified files**: Agent templates updated to use PAL delegation patterns instead of direct provider references.
- **3 config files**: Provider registry, role defaults, and project config schema extended with PAL metadata.
- **2 Python modules**: `sync.py` and `scripts/lib/agents.py` updated for PAL bootstrap injection and provider-aware generation.

### Fixed

- **Cross-provider syntax leaks**: Eliminated provider-specific tool syntax (at-agent, claude -a, define_subagent) from generic templates that previously leaked into non-target provider environments.
- **Gemini/Continue/Copilot orchestration**: Each provider now receives native delegation syntax via platform adapters, fixing broken subagent dispatch in non-Claude environments.

---

## [0.56.0] — 2026-05-29

### Added

- **Checkpointing** (`scripts/lib/checkpoint.py`): Resume langer Orchestrierungen nach Session-Unterbrechung. Speichert den aktuellen Delegation-State und ermöglicht Wiederaufnahme ohne Wiederholung bereits abgeschlossener Sub-Tasks. (Issue #169)
- **Auto-Generated Delegation Table**: Die Delegationstabelle in generierten Agenten wird jetzt automatisch aus `config/role-defaults.yaml` erzeugt (managed block). Keine manuelle Pflege der Routing-Tabelle mehr nötig — neue Rollen erscheinen automatisch. (Issue #249)
- **SE-Cascade Runner** (`scripts/run-cascade.py`): Kommandozeilen-Runner für die Systems-Engineering-Cascade auf Plattformen ohne natives Subagent-Dispatch (insb. Gemini/Antigravity). Orchestriert die 6-level SE-Kaskade sequentiell mit State-Tracking. (Issue #209)

### Changed

- **Worker-Guard verschärft**: Orchestrator ist jetzt explizit als Router-Only definiert mit ABSOLUTEM VERBOT gegen Selbst-Implementierung von Worker-Aufgaben. Jeder Versuch des Orchestrators, Code selbst zu schreiben oder Tests selbst auszuführen, wird jetzt durch klare Anti-Recursion-Regeln blockiert. (Issue #260)

---

## [0.55.2] — 2026-05-28

### Changed

- **Orchestrator Platform Patches**: Replaced static `agents/2-platform/gemini-orchestrator.md` template with programmatic platform patches in `config.py` (`PLATFORM_ORCHESTRATOR_PATCHES` dict). Extended conditional block handling to support `{{#if}}...{{else}}...{{/if}}` and `{{#unless}}` syntax. Provider isolation set to disabled. (Issue #250)

---

## [0.55.1] — 2026-05-28

### Fixed

- **Orchestrator Agent Task Tool**: Added `Agent` task tool to orchestrator template, enabling proper subagent delegation in provider environments that support it.
- **Provider Tool Whitelists**: Added `Agent` to both Opencode and Claude provider tool whitelists (`config/provider-tools.yaml`), preventing sync warnings when the tool is referenced in agent templates.

---

## [0.55.0] — 2026-05-27

### Added

- **5 Provider Expert Agents**: New expert agents for each supported AI provider — `claude-expert`, `gemini-expert`, `opencode-expert`, `continue-expert`, `copilot-expert`. Each provides provider-specific configuration guidance, best practices, and troubleshooting.
- **1-generic/provider-expert.md**: Base template for provider expert agents with `based-on` composition pattern, enabling platform-specific overrides while maintaining a common expert structure.
- **Orchestrator Expert Routing**: Delegation table extended with expert-agent routing — users requesting provider-specific help are now routed to the matching expert agent.

### Fixed

- **Tool Name Permission Mapping**: Tool names normalized from lowercase to PascalCase across all generated agent frontmatter — fixes incorrect permission mapping in provider environments that expect exact tool name casing.
- **Consistency Checker based-on Detection**: Consistency checker now recognizes and validates `based-on` relationships between `1-generic/` and `2-platform/` agent templates, preventing broken composition chains.

### Changed

- **Expert Template hint Fields**: All provider expert templates now include descriptive `hint` fields in their frontmatter for better agent discovery and routing context.

---

## [0.54.2] — 2026-05-27

### Fixed

- **Stability and Validation**: Minor bugfixes and stability improvements discovered during the release process validation.

---

## [0.54.1] — 2026-05-27

### Fixed

- **Opencode JSON parsing**: Added `opencode.json` as a pure JSON alternative to `opencode.jsonc` to resolve parser warnings in strict JSON environments.

---

## [0.54.0] — 2026-05-27

### Added

- **Effort-Estimator Agent** (`agents/1-generic/effort-estimator.md`): New agent for structured task effort estimation with complexity scoring and time-range prediction. Supports the orchestrator's planning phase before task decomposition. (#246)
- **Outcome Cache** (`scripts/lib/cache.py`): SHA256-based delegation result cache with LRU eviction and configurable TTL. Reduces token costs for recurring orchestrator sub-tasks by caching previous outcomes. (#172)
- **Quality Pipeline Framework** (`scripts/lib/pipelines.py`): Configurable quality pipeline definitions with provider-specific injection. Enables project-level customization of the multi-stage quality flow (code-review → validate → release). (#164)
- **Reflection-Loop Infrastructure** (`scripts/lib/reflection.py`): Generator-Critic pair configuration (e.g., developer ↔ code-reviewer) with max-iterations and pair-enabling per project. Supports iterative quality improvement loops. (#163, #166)
- **Parallel Barrier Runtime** (`scripts/lib/runtime.py`): ThreadPoolExecutor-based barrier implementation for deterministic parallel subagent execution with per-agent and global timeout handling. (#240)
- **Provider Tool Whitelists** (`config/provider-tools.yaml`): Per-provider tool capability declarations. Prevents agents from referencing tools unavailable in their target provider environment. Documents unsupported Gemini tools. (#223, #240)
- **Path-Based Contextual Rules** (`config/rules-presets.yaml`): Rules can now be restricted to specific file paths via glob patterns, enabling context-aware rule activation (e.g., Python rules only for `.py` files). (#226)
- **Critical Rules Footer**: Every generated agent file now receives a critical-rules footer section at the bottom, ensuring essential policies (branch-guard, commit-conventions, provider-agnostic) are always visible. (#225)
- **Few-Shot Orchestration Examples**: Orchestrator template enhanced with concrete few-shot examples for FANOUT, PIPELINE, and PARALLEL_GROUP dispatch patterns. (#224)
- **XML Section Wrapping**: Generated agent files now use XML-tagged sections for key blocks, improving structural machine-parseability while maintaining human readability. (#227)
- **File-Affinity Check**: Parallel task execution now checks file-level conflicts before dispatching, preventing race conditions when multiple agents touch the same files. (#241)
- **Temperature, Steps, Deny-Permissions in Opencode Frontmatter**: Opencode agent generation now supports `temperature`, `steps` (execution step limit), and explicit `deny` permission rules in frontmatter. (#242)

### Changed

- **Orchestrator v3.12.0**: Integrated cache, pipelines, reflection-loops, barrier runtime, Gemini Auto-Handoff protocol, and anti-recursion guard into the delegation workflow. Entry-point hint updated with orchestrator-exclusive dispatch clarification.
- **SE Orchestrator v1.5.0**: Extended 6-level cascade with traceability enhancements and validation integration.
- **SE Requirements v1.5.0**: Enhanced requirements elicitation with improved traceability.
- **agent-meta-manager v1.9.0**: Clarified update-meta vs upgrade-meta commands. Added reflection-loop and quality pipeline configuration sections.

### Fixed

- **Orchestrator Auto-Handoff Clarification**: Prioritized native tool-calls over text-based `@orchestrator` triggering. Clarified `@orchestrator` as the sole direct-dispatch interceptor for all platforms. (#213, #214)
- **Gemini Auto-Handoff Protocol**: Gemini orchestrator now implements the full auto-handoff pattern with explicit planning-mode override, correcting missing functionality. (#208, #243)
- **Anti-Recursion Guard**: Worker agents now explicitly blocked from delegating back to the orchestrator, preventing infinite delegation loops. (#232, #242)
- **Opencode Frontmatter**: Removed invalid `memory` field, corrected `mode` resolution from template YAML instead of hardcoded `subagent`, and completed frontmatter for Continue and Claude/Opencode. (#239, #217, #220)
- **Gemini Agent Frontmatter**: Stripped unsupported config parameters, added proper tool mapping translation for Gemini native tools. (#222, #221)
- **Tool-Specific Placeholders**: Removed provider-tool references from 1-generic templates to maintain provider-agnostic invariance. (#210)
- **Agent Tool Exclusion**: `Agent` tool removed from generic template frontmatter to eliminate sync warnings across providers. (#236, #238)
- **Sync Schema Enums**: Updated enums to match current providers and roles, preventing validation errors. (#234, #237)
- **Bug-Feature-Analyzer**: Excluded from direct dispatch exceptions, enforcing orchestrator routing for issue triage. (#241)
- **Test-Repo Validation**: Parametrized path resolution for out-of-tree test-repository validation, supporting flexible test setups.

---

### Fixed

- **Regenerate all generated files** after orchestrator entry-point sentence fix (PR #231, commit 0225e0e). The fix adds an explicit exceptions reference to the orchestrator entry-point hint to prevent over-delegation for trivial non-development queries.

---

## [0.53.0] — 2026-05-24

### Added

- **`bug-feature-analyzer` agent**: New agent for automated GitHub issue triage and feature analysis. (#219)

### Fixed

- **Orchestrator self-execution guard**: Prevented orchestrator from executing worker tasks directly, enforcing proper delegation protocol.

---

## [0.52.1] — 2026-05-24

### Fixed

- **TOML escaping for Gemini /commands**: Fixed triple-quote escaping in `_md_to_toml()` to prevent invalid TOML when command bodies contain `"""`. (#206)
- **Orchestrator validator references**: Made `validator` agent references in orchestrator template conditional via `{{#if VALIDATOR_ENABLED}}`, preventing routing to non-existent agents in projects without `validator` in roles. (#204)
- **Inline conditional block preservation**: Fixed `strip_inactive_conditional_blocks()` to preserve inline table rows (no trailing newline) when stripping inactive `{{#if}}` blocks, preventing broken Markdown tables. (#196)
- **SE orchestrator schema**: Added `schemas/se-orchestrator.schema.json` for orchestration metadata validation. (#195)

### Changed

- **Orchestrator version**: 3.2.0 → 3.3.0 (conditional validator blocks = scope extension)

---

## [0.52.0] — 2026-05-24

### Added

- **11 new agent templates**: Complete SE right-wing (se-test-engineer, se-testreviewer, se-verifier, se-validator, se-integration-and-test-manager) and SWE agents (code-reviewer, ui-ux-designer, api-specialist, devops-engineer, performance-optimizer, export-manager). (#209)
- **Manual test framework**: Generic black-box test procedure with 15 scenarios (5 SE + 10 meta-agent), including `--dry-run` support, provider detection, auto-generated bug reports, and target-repository testing. (#209)
- **Export configuration**: New `config/export.yaml` for target-agnostic output routing (Markdown, Confluence, Jira-Xray). (#209)
- **Lifecycle hooks integration**: `se-validator` triggered on-release, `code-reviewer` on-merge. (#209)
- **Placeholder skills registry**: Future skill placeholders for mermaid-renderer, figma-reader, postman-collection-generator. (#209)

### Changed

- **Orchestrator routing table**: Extended with all 11 new agents and V&V workflows. (#209)
- **Validator/tester templates**: Refocused validator as process guardian, tester as isolated unit-test writer. (#209)
- **Role defaults**: Added 11 new roles with appropriate model tiers (balanced/powerful/fast). (#209)
- **Project config**: Activated all new SE and V&V roles. (#209)
- **Test restructure**: Moved automated tests to `tests/automated/`, manual tests to `tests/manual/`. (#209)

---

## [0.51.0] — 2026-05-24

### Fixed

- **Provider-agnostic approach for generic templates**: Corrected orchestrator model handling to ensure 1-generic templates remain provider-agnostic. The generic orchestrator no longer references provider-specific model IDs. (#208)

### Added

- **Planning-Mode section in orchestrator**: Added explicit planning-mode guidance for providers that support native planning (Gemini, Opencode), ensuring the orchestrator's planning phase takes precedence over provider-native planning. (#208)
- **Gemini Auto-Handoff protocol**: Gemini orchestrator now supports the same auto-handoff pattern as other providers, with explicit planning-mode override instructions. (#208)
- **New policy rule for generic templates**: Formalized the provider-agnostic policy as a standalone rule, preventing provider names, tool syntax, and API details from leaking into 1-generic templates. (#208)

### Changed

- Various minor corrections and clarifications across agent templates and rules. (#208)

---

## [0.49.0] — 2026-05-22

### Changed

- **Main Session Auto-Handoff Protocol**: Refactored the orchestrator-first architecture to empower the Main Session as a Smart Communication Interface. The Main Session can now read files and analyze context, but automatically delegates the execution to the Orchestrator via a tool call instead of generating a text refusal message.

---

## [0.48.0] — 2026-05-22

- Introduce Orchestrator-First Architecture with FANOUT, PARALLEL_GROUP, and BARRIER patterns for multi-agent orchestration.

---

## [0.47.2-beta] — 2026-05-21

### Added

- **Dry-Run Engine improvements**: Enhanced dry-run engine with German keyword support, word boundary matching, and better FANOUT splitting for more accurate orchestration simulation.

### Changed

- **README.md updated**: Added comprehensive documentation for orchestrator-first architecture v3.0.0 beta features.
- **Version bump**: Upgraded agent-meta to v0.47.0-beta in preparation for this release.

---

## [0.47.0-beta] — 2026-05-21

### Added

- **Orchestrator-First Architecture v3.0.0 (Beta)**: Universal router for all development tasks with task decomposition protocol (FANOUT/PARALLEL_GROUP/BARRIER). The orchestrator becomes the primary entry point, replacing direct main-chat code work.
- **Provider-Agnostic Parallel Execution Engine**: Supports 4 providers (Claude, Opencode, Gemini, Continue) with precise PARALLEL patterns per provider.
- **Unknown Intent Protocol**: Meta-Feedback Loop for unrecognized user intents with configurable fallback behavior.
- **User-Override Mechanism**: Trigger phrases ("Nicht delegieren", "Mach das hier", "Kein Orchestrator", etc.) allow users to bypass the orchestrator and work directly in main chat.
- **Orchestrator Configuration Switch**: Granular `enabled`/`strict`/`unknown-fallback` settings in `project.yaml` with three boolean flags (`meta-feedback`, `main-chat`, `ask-user`).
- **Orchestration Test Infrastructure**: Dry-run engine, fixtures, and test commands for validating orchestration behavior.
- **Trilingual Glossary** (EN/DE/Explanation): Comprehensive terminology reference for the meta-agent framework.

### Changed

- **`use-orchestrator` rule removed from `silent` preset**: Orchestrator usage is now always active, not preset-dependent.
- **Agent templates regenerated** with orchestrator-first architecture.

### Deferred (Phase 2 & 3)

- Phase 2: Selective Rule Embedding, Main Session Thinning
- Phase 3: Result Caching, Dynamic Batching, Agent Pooling
- See Issue #192 for tracking.

---

## [0.46.1] — 2026-05-21

### Fixed

- **Opencode frontmatter schema validation**: Removed `generated-from` field from Opencode agent frontmatter — caused schema validation error (`Extra inputs are not permitted`) in opencode. (#188)

---

## [0.46.2] — 2026-05-21

### Fixed

- **Opencode orchestrator permission mapping**: Added missing permission mapping for subagent task tool in opencode orchestrator agent. (#190)

---

## [0.50.0] — 2026-05-24

### Added

- **Systems Engineering (SE) Agent Cascade**: Introduced a 6-level recursive breakdown model with specialized agents: `se-requirements`, `se-architect`, `se-critic`, `se-interface-mgr`, `se-orchestrator`, and `se-termination`. Enables structured requirements-to-architecture workflows.
- **Requirements Quality Gate**: The `se-critic` agent now validates outputs from `se-requirements` before they are passed to `se-architect`, catching flawed requirements early before architecture work begins.
- **SE Config Integration**: Configuration support for the SE agent cascade, enabling project-specific tuning of the 6-level breakdown process.

---

## [0.47.2-beta] — 2026-05-21

### Added

- **Phase 2: Selective Rule Embedding** (`config/rules-presets.yaml`, `scripts/lib/context.py`, `scripts/lib/rules.py`): Rules can now be excluded from the Opencode managed block with `embed: false`. Excluded rules remain available as separate files (e.g. `.claude/rules/dod-criteria.md`). Default behavior unchanged (`embed: true`). Activated for `dod-criteria` and `sync-interface` in the `silent` preset.

### Changed

- **AGENTS.md thinning**: Main Session managed block reduced from ~580 to ~370 lines (-36%, -210 lines). 2 rules (`dod-criteria`, `sync-interface`) moved from embedded to file-only.
- **`/update-meta` command**: New command for syncing agent-meta without version upgrade.

---

## [0.46.0] — 2026-05-21

---

## [0.38.0] — 2026-05-11

### Added

- **Thread-Safe Event Logging** (`scripts/lib/viz.py`):
  - Added `threading.RLock` (`viz_lock`) for all read/write access to `events.jsonl`.
  - Atomic `clear-log` operation under the lock.
  - Tail-read heuristic for large logs (>1MB): reads last 10,000 lines instead of full file when a `since` filter is active.

- **Config-Driven Viz Server** (`scripts/viz-server.py`, `.meta-config/project.yaml`):
  - `viz.server.port` and `viz.server.timeout_sec` configurable via `project.yaml`.
  - `viz-server.py` reads settings from config; falls back to hardcoded defaults (8765 / 300s).

- **Dashboard UX Improvements** (`docs/live-dashboard.html`):
  - Toast notifications after log clear (with event count).
  - `localStorage` persistence for time-window selector and model-toggle state.
  - Graceful degradation when Cytoscape CDN fails to load.
  - Improved replay pause/resume precision via `pausedTotal` tracking.
  - Canvas resize synchronization with Cytoscape layout refit.

- **Documentation**:
  - `docs/viz-api.md` — Complete API endpoint reference.
  - `docs/viz-event-schema.md` — All 7 event types with field descriptions.
  - `docs/viz-architecture.md` — Design decisions (stable edge IDs, two-mode system, inactivity watcher, thread-safety).

### Changed

- **Code Quality** (`scripts/viz-report.py`):
  - Replaced `_state_to_json()` with `_DateTimeEncoder` for JSON serialization.
  - Extracted magic numbers to module constants (`_SESSION_FALLBACK_MINUTES`, `_MIN_EVENTS_FALLBACK`, etc.).
  - Consolidated duplicate status-icon mappings to `_STATUS_ICONS`.
  - Fixed XSS vector in `render_html()` by using `json.dumps()` instead of string interpolation for D3.js data.
  - Robust handling of events without timestamps (skip instead of crash).
  - Warning log for unknown `?window=` parameter values.
  - `import re` moved to module level (no more inline import).

---

## [0.37.0-beta.1] — 2026-05-10

### Added

- **Agent Visualization Dashboard** (`scripts/lib/viz.py`, `scripts/viz-report.py`, `docs/agent-mindmap.md`, `docs/agent-graph.html`):
  - **Static Mindmap**: Auto-generated Mermaid mindmap and interactive HTML graph of all agents, their delegations, and `workflow_tier` color-coding (🔴 required / 🔵 recommended / ⚪ optional). Generated via `sync.py --viz` or `sync.py --viz-only`.
  - **Dynamic Event Logging**: Opt-in mode where all generated agents receive a prompt block instructing them to write JSONL events (`agent_start`, `delegate`, `agent_end`, `tool_call`) to `.meta-viz/events.jsonl`. Sessions are per-run, gitignored, and auto-cleaned after `retention_days`.
  - **Four Viz Modes** (`project.yaml` → `viz.mode`): `off` (default), `static` (mindmap only), `dynamic` (event logging only), `full` (both mindmap + event logging).
  - **`viz-report.py` CLI**: Session reports in terminal (live watch), HTML (with Mermaid Gantt + sequence diagrams), or JSON. Optional Flask-based web server (`--serve`). Auto-cleanup of old sessions.
  - **Viz Commands**: `/viz-mindmap` (generate static viz), `/viz-report` (session report), `/viz-watch` (live monitoring), `/viz-toggle` (cycle or set viz mode: off→static→dynamic→full→off, then triggers sync).
  - **Howto** (`howto/agent-visualization.md`): Complete setup guide, manual event creation, JSONL format reference, session management, and architecture overview.
  - **Visualization prompt injection** applies to **all providers** (Claude, Continue, Gemini, Opencode) when `viz.mode` is `dynamic` or `full`.

---

## [0.36.0] — 2026-05-10

### Added

- **`log-analyzer` agent** (`agents/1-generic/log-analyzer.md`): Analysiert System- und Applikations-Logs mit Frequency-Clustering (Bash-basiert, vor LLM-Analyse), RFC-5424-konformer Severity-Klassifikation (CRITICAL/HIGH/MEDIUM/LOW/INFO), Auto-Discovery bekannter Log-Pfade (syslog, journald, Docker, Home Assistant, Nginx) und strukturierten Finding-Cards. Zwei Modi: `--quick` (Standard, token-sparend) und `--deep` (Codebase-Suche + Online-Recherche). Delegations-Routing zu `feedback`, `developer`, `security-auditor` und `requirements`. `workflow_tier: required`.
- **`homeassistant-log-analyzer` platform agent** (`agents/2-platform/homeassistant-log-analyzer.md`): Erweitert den generischen Log-Analyzer via `extends: + patches:` mit HA-spezifischem Log-Format, Logger-zu-Komponenten-Mapping, bekannten Fehlermustern (TemplateError, Platform not ready, MQTT disconnect, ZHA, Recorder), Startup-Rauschen-Filter und HA-spezifischen Delegations-Ressourcen (community.home-assistant.io, HACS).
- **`feedback` agent** (`agents/1-generic/feedback.md`): Standardisiert Bug-Reports, Feature-Requests und Verbesserungsvorschläge für das eingesetzte Projekt als GitHub Issues. Pflicht-Gate vor jeder direkten `git`-basierten Issue-Erstellung. Sechs Typen (`bug`, `feat`, `improvement`, `docs`, `security`, `question`) mit Body-Templates. Auto-Repo-Erkennung via `gh repo view`. Klare Abgrenzung zu `meta-feedback` (Framework vs. Projekt). `workflow_tier: required`.
- **`/analyze-logs` command** (`commands/1-generic/analyze-logs.md`): Delegiert an `log-analyzer`-Agent. Unterstützt optionalen Pfad und `--quick`/`--deep`-Flags. Wird für alle aktiven Provider generiert (Claude → `.claude/commands/`, Gemini → `.gemini/commands/` (`.toml`), Opencode → `.opencode/commands/`, Continue → `.continue/prompts/`).
- **`/feedback` command** (`commands/1-generic/feedback.md`): Delegiert an `feedback`-Agent. Unterstützt optionalen Typ-Keyword (`bug | feat | improvement | docs | security | question`) und Kurzbeschreibung als Argument. Wird für alle aktiven Provider generiert.
- **`/report-bug` command aktualisiert** (`commands/1-generic/report-bug.md`): Delegiert jetzt an `feedback`-Agent (Typ `bug` vorbelegt) statt eigenem Inline-Workflow — konsistent mit dem standardisierten Feedback-Kanal.
- **Orchestrator Workflow O + P** (`agents/1-generic/orchestrator.md`): Workflow O (Log-Analyse via `log-analyzer`) und Workflow P (Projekt-Issue via `feedback → gh issue create`) ergänzt. Beide neuen Agenten in der Agenten-Tabelle eingetragen.
- **`consistency-check.py`** (`scripts/consistency-check.py` + `scripts/lib/consistency/`): Neues Python-Script zur deterministischen Konsistenzprüfung von Agent-Templates, Commands und Cross-References ohne LLM-Aufruf. Prüft: Frontmatter-Version-Bumps (git-diff-basiert), semver-Format, extends/patches-Anchor-Auflösung, role-defaults-Vollständigkeit, Orchestrator-Tabelle, CHANGELOG-Erwähnungen, Platzhalter-Typos. Exit-Codes: 0=ok, 1=Fehler, 2=Script-Error. Flags: `--changed`, `--file`, `--strict`, `--json`, `--root`. Stdlib-only, PyYAML optional.
- **`/consistency-check` command** (`commands/1-generic/consistency-check.md`): Slash-Command ruft das Script auf, interpretiert Findings und bietet interaktive Fixes an. Wird für alle aktiven Provider generiert.
- **`agent-meta-manager` v1.5.0** (`agents/1-generic/agent-meta-manager.md`): Neuer Abschnitt 8 "Consistency-Check" mit vollständiger Referenz, Wann-ausführen-Tabelle und Link auf Howto.
- **Howto** (`howto/features/consistency-check.md`): Vollständige Referenz mit manueller Ausführung, allen CLI-Flags, Check-Katalog, JSON-Format, GitHub-Actions-Integration und Anleitung zum Hinzufügen neuer Checks.

---

## [0.35.0] — 2026-05-08

### Added

- **Provider config generation** (`scripts/lib/mcp.py` → `generate_provider_configs()`): sync.py now writes committed provider configs (with `${ENV_VAR}` references) and gitignored local configs (with actual values from `secrets.local.yaml`) for all active MCP servers. Supports all four formats: `claude-settings` (`.claude/settings.json`), `gemini-settings` (`.gemini/settings.json`), `opencode-json` (`opencode.json`), `continue-yaml` (`.continue/config.yaml`). Closes the Phase-2 gap from #86.
- **`init_secrets_template()`** (`scripts/lib/mcp.py`): `sync.py --init` now generates `.meta-config/secrets.local.yaml` from the active servers' `secrets:` lists. Users fill in actual values; the file is always gitignored.
- **`allow-committed-secrets`** in `project.yaml` / JSON Schema: new opt-out flag. `sync.py` reads the value and passes it to MCP config generation. Default: `false`.

### Changed

- **`write_checked()` now blocks on detected secrets** (`scripts/lib/io.py`): changed from warn-only to raising `SyncError` when a secret pattern is found in content destined for a committed file (`allow_secrets=False`, the new default). Local/gitignored files pass `allow_secrets=True` and continue to warn only. `sync.py` catches `SyncError` and exits with a clear message.
- **`SyncError`** added to `scripts/lib/io.py`: new exception class for fatal sync conditions.
- **`resolve_active_mcp_servers()` now respects `enabled-by-default`** (`scripts/lib/mcp.py`): servers added via platform bundles are only activated when their `enabled-by-default` flag is `true` (default). Servers explicitly listed in `mcp-servers:` in `project.yaml` are always activated regardless. Previously the flag had no effect.
- **`generate_mcp_artifacts()` signature extended** (`scripts/lib/mcp.py`): new `allow_committed_secrets` parameter threaded from `sync.py`.
- **`mcp-servers` and `allow-committed-secrets`** added to `config/project-config.schema.json`.

---

## [0.34.2] — 2026-05-07

### Added

- **MCP as first-class framework concept** (`config/mcp-registry.yaml`, `scripts/lib/mcp.py`, `scripts/lib/secrets.py`, `config/ai-providers.yaml`, `howto/mcp-setup.md`): global provider-agnostic MCP server catalog; rule file generation per active server + provider; automatic `.gitignore` entries for secrets files; secrets detection for MCP-generated content; platform bundles (`rules/2-platform/<platform>-mcp.yaml`). Closes #86.

### Security

- **Shell injection fixed** (`hooks/1-generic/dod-push-check.sh`, `lifecycle-check.sh`): Replaced `echo "$INPUT" | python3` pattern with heredoc-based stdin parsing. Eliminated `$DIR` interpolation into Python inline strings by passing the config path as `sys.argv[1]`. Closes #67, #75.
- **Secrets detection** (`scripts/lib/secrets.py`, `scripts/lib/io.py`): New `scan_for_secrets()` scans all generated files for API keys, tokens and passwords before writing. `write_checked()` helper integrates the scan into agents.py and rules.py with `[WARN]` output — does not block sync. Closes #68.

### Fixed

- **Gemini missing rules** (`config/rules-presets.yaml`): Removed all `gemini: skip` entries from `minimal` and `silent` presets. Gemini now receives `dod-criteria`, `issue-lifecycle`, `lifecycle-tasks`, `use-orchestrator` and `sync-interface` as plain rule files. Closes #71, #80.
- **Bare `except Exception:`** (`scripts/lib/agents.py`, `config.py`, `platform.py`, `skills.py`): All 6 broad exception catches replaced with specific types (`YAMLError`, `OSError`, `SubprocessError`, `JSONDecodeError`, `KeyError`). Closes #65.
- **Continue config.yaml never updating** (`scripts/lib/context.py`): Introduced a YAML-comment managed block (`# agent-meta:managed-begin/end`) that is refreshed on every sync with version and path metadata. User model configuration is left untouched. Closes #69.
- **Description truncation in non-Claude agents** (`scripts/lib/agents.py`): `extract_frontmatter_field()` now handles multi-line YAML folded strings — Continue and Opencode agents no longer get truncated descriptions. Closes #77.

### Performance

- **Incremental sync** (`scripts/lib/io.py`, `agents.py`, `rules.py`): `write_checked()` skips writing when content is already identical to the existing file. `sync.log` shows `[SKIP] unchanged` for unmodified files. Closes #70.

---

## [0.34.1] — 2026-05-07

### Security

- **`safe_path()` helper** (`scripts/lib/io.py`): New path traversal guard. Validates all generated file paths stay within the project root before writing. Prevents malicious config values (e.g. `prefix: "../../evil"`) from escaping the project directory.
- **All write operations secured** (`scripts/lib/agents.py`, `rules.py`, `hooks.py`, `commands.py`, `context.py`, `extensions.py`, `skills.py`): Every `write_text()`, `mkdir()`, and `unlink()` now uses `safe_path()`.

### Fixed

- Issue #64 — Path Traversal in sync.py (closed).

---

## [0.34.0] — 2026-05-07

### Added

- **`speech-mode: submissive`** (`speech/submissive.md`, `config/project-config.schema.json`, `README.md`, `howto/configs/*`): New communication style — completely devoted and submissive. Addresses user as master/mistress, no contradiction, no own opinion. No hardcoded mode list in syncer; works out-of-the-box via dynamic `speech/{mode}.md` resolution.
- Project config now uses `speech-mode: submissive` for agent-meta itself.

---

## [0.33.0] — 2026-05-07

### Added

- **Opencode provider** (`config/ai-providers.yaml`, `scripts/lib/agents.py`, `scripts/lib/commands.py`, `scripts/lib/context.py`): Full sync.py support for [opencode](https://opencode.ai) (sst/opencode), a terminal-based AI coding assistant with 75+ provider support.
  - Native agent frontmatter: `description`, `mode: subagent`, `model: anthropic/provider-id` (AI SDK convention)
  - Rules embedded into `AGENTS.md` managed block (opencode has no native rules/ dir); respects `opencode: skip` rule option; includes speech-mode
  - Commands: `.opencode/commands/*.md` — same `.md` + `$ARGUMENTS` format as Claude (no transformation needed)
  - Context: `AGENTS.md` with managed block (agent hints + all active rules)
  - Settings: `opencode.json` skeleton, created once, never overwritten
  - Model tiers: `anthropic/claude-*` IDs by default; configurable via `model-overrides.Opencode`
- **`AGENTS.personal.md`** (`howto/configs/AGENTS.personal-template.md`, `scripts/lib/context.py`): Personal opencode context file, analogous to `CLAUDE.personal.md`. Auto-created from template on first sync, gitignored, loaded via `instructions` field in `opencode.json`.
- **Provider-agnostic gitignore collection** (`scripts/sync.py`): `ensure_gitignore_entries` now collects `gitignore_entries` from ALL active providers, not only Claude. Previously non-Claude provider entries (e.g. `AGENTS.personal.md`) were silently dropped when Claude was absent.
- **Templates**: `howto/configs/OPENCODE.project-template.md`, `howto/configs/OPENCODE.settings-template.json`, `howto/configs/AGENTS.personal-template.md`
- **Docs**: `docs/providers/opencode.md`, updated `docs/providers/multi-provider.md`

---

## [0.32.0] — 2026-04-28

### Added

- **Provider-spezifische Modell-Tiers** (`config/ai-providers.yaml`, `config/role-defaults.yaml`, `scripts/lib/roles.py`): Fünf abstrakte Tiers (`nano`, `fast`, `balanced`, `powerful`, `max`) ersetzen Claude-spezifische Aliase in `role-defaults.yaml`. `sync.py` mappt Tiers per Provider auf konkrete Modell-IDs — Gemini bekommt jetzt korrekte Gemini-Modelle statt ungültige Claude-Aliase.
- **Provider-Tier-Mapping** (`config/ai-providers.yaml`): `model-tiers` und `model-aliases` pro Provider:
  - Claude: `nano/fast` → `claude-haiku-4-5-20251001` | `balanced` → `claude-sonnet-4-6` | `powerful/max` → `claude-opus-4-7`
  - Gemini: `nano/fast` → `gemini-2.5-flash` | `balanced/powerful/max` → `gemini-2.5-pro`
  - Continue: leer — Continue verwaltet Modelle zentral in `config.yaml`
- **Provider-spezifische `model-overrides`** (`config/project-config.schema.json`, `scripts/lib/roles.py`): Neues Format `model-overrides.Claude.git: fast` neben Legacy `model-overrides.git: fast`. Provider-Block hat Vorrang für den jeweiligen Provider; Legacy-Block gilt nur für Claude.
- **Rückwärtskompatibilität**: `haiku`/`sonnet`/`opus` als Aliase für Claude weiter gültig. Für andere Provider werden sie auf den entsprechenden Tier gemappt (`haiku` → `fast`, `sonnet` → `balanced`, `opus` → `powerful`).
- **Konkretes `run_in_background`-Beispiel** (`agents/1-generic/orchestrator.md` v2.5.0): Orchestrator zeigt jetzt Python-Code-Pattern für parallele Delegation (Vordergrund + `run_in_background=True`).

### Fixed

- **Gemini-Agenten hatten ungültige `model:`-Felder** (`scripts/lib/agents.py`): `model: haiku` oder `model: sonnet` wurden in Gemini-Frontmatter geschrieben — Gemini CLI ignoriert oder lehnt diese ab. Alle Gemini-Agenten erhalten jetzt korrekte Gemini-Modell-IDs.

---

## [0.31.0] — 2026-04-27

### Added

- **Debug Mode** (`scripts/lib/agents.py`, `config/project-config.schema.json`): New `debug-mode: true/false` flag in `project.yaml`. When active, `sync.py` injects a debug block into every generated agent — agents announce themselves (`[Agent: <name>]`), log delegations (`→ Delegiere an: ...`), and confirm completion (`✓ [Agent: <name>] fertig`). Default: `false` — zero change to any agent file.
- **Provider filter for hooks** (`hooks/1-generic/`, `scripts/lib/hooks.py`): New `# provider: <name>` metadata in hook scripts. Hooks declaring a specific provider (e.g. `Claude`) are skipped for all other providers (e.g. Gemini). `lifecycle-check.sh` and `dod-push-check.sh` now correctly declare `# provider: Claude`.

### Changed

- **`orchestrator` v2.4.0** (`agents/1-generic/orchestrator.md`): Agents table now includes all roles — `feature`, `release`, `meta-feedback`, `agent-meta-manager` added; `tester`, `validator`, `docker` annotated as optional/conditional.

### Fixed

- **Gemini/Continue received Claude-specific hooks** (`scripts/lib/hooks.py`): `lifecycle-check.sh` and `dod-push-check.sh` use the Claude Code hook API (JSON on stdin) and must not be copied to Gemini/Continue hook directories. Provider filter now enforces this.

---

## [0.30.0] — 2026-04-27

### Added

- **`session-conclusion.md` Rule** (`rules/1-generic/`): New generic rule enforcing session-end recognition in main chat and orchestrator. Defines session-end signals and requires documenter delegation.
- **`rules-preset-optimization.md` Howto** (`howto/features/`): New document explaining word-count thresholds, preset selection guide (`default`/`minimal`/`silent`), and lazy-load `_wf-` pattern for platform-heavy projects.
- **Configurable `.gitignore` behavior** (`scripts/sync.py`, `config/project-config.schema.json`): New `gitignore` section in `project.yaml` with three boolean flags — `local` (default: true), `generated` (default: false), `settings` (default: false). `generated: true` gitignores all provider agents/rules/hooks/commands dirs.
- **Post-merge branch cleanup** (`agents/1-generic/git.md` v2.2.0): New section with keep/delete signal detection (open TODOs, disabled automations, Phase-2 hints) and user-confirmation flow.
- **InfluxDB `measurement_schema` + `timezone` config** (`platform-configs/homeassistant.defaults.yaml`): New fields `influxdb_measurement_schema` (`by_entity`/`by_unit`) and `influxdb_timezone` prevent query failures from unknown schema or UTC offset.
- **Multi-tool strategy (AGENTS.md)** (`howto/features/sync-concept.md`): New section documenting `CLAUDE.md` ↔ `AGENTS.md` symlink pattern for teams using multiple AI tools.
- **Folder-level CLAUDE.md** (`howto/features/sync-concept.md`): New section with use cases and comparison table vs. `-ext.md`.

### Changed

- **`meta-feedback` agent v2.0.0** (`agents/1-generic/meta-feedback.md`): Complete rewrite with explicit decision tree and 10 typed issue templates — `bug`, `feat`, `new-agent`, `new-command`, `new-skill`, `new-platform`, `new-speech`, `improvement`, `docs`, `design`. Each type has its own title prefix, label set, and body template.
- **`orchestrator` v2.3.0** (`agents/1-generic/orchestrator.md`): Session-end now offers documenter (conclusions) and workflow K (feedback) explicitly.
- **`git` agent v2.2.0** (`agents/1-generic/git.md`): Post-merge cleanup decision block added.
- **`agent-meta-manager` v1.4.2** (`agents/1-generic/agent-meta-manager.md`): Section 6 now includes `--create-rule`, `--create-command`; section 8 adds active `wc -l` length check with threshold table; Don'ts add AGENTS.md symlink guidance.
- **`branch-guard.md` genericized** (`rules/1-generic/branch-guard.md`): `sync.py`-specific logic removed — rule now applies cleanly to non-agent-meta projects.
- **`agent-meta-sync-interface.md` extended** (`rules/2-platform/`): Branch-guard extension for `sync.py` added here (agent-meta-specific only).
- **`_wf-ha-mcp-local.md`** (`rules/2-platform/`): InfluxDB section now shows measurement schema and timezone context.
- **`sync-concept.md`** (`howto/features/`): `.gitignore` config section, folder-level CLAUDE.md, multi-tool AGENTS.md strategy, and `gitignore` field in project.yaml table.

### Fixed

- **`branch-guard.md`** (`rules/1-generic/`): Was leaking agent-meta-internal `sync.py` references into generic projects. (#57)

---

## [0.29.0] — 2026-04-25

### Added

- **Lazy-load `_wf-*.md` pattern** (`agents/1-generic/`, `rules/2-platform/`): Verbose workflow content extracted into `_wf-*.md` files that are skipped by `sync.py` and read on-demand via Read tool. Reduces always-loaded rule/agent tokens by 60–85%.
- **`rules-preset` framework** (`config/rules-presets.yaml`): Central control for `alwaysApply: false` (Claude + Continue) and `gemini: skip` per rule. Configured in `project.yaml` with preset inheritance (`default`, `minimal`, `silent`). Analogous to `dod-preset`.
- **Provider-aware `sync_rules()`** (`scripts/lib/rules.py`): Now receives `provider` parameter — injects `alwaysApply: false` frontmatter for Claude/Continue, skips rules entirely for Gemini based on preset config.
- **DoD conditional blocks in agent templates**: `{{#if DOD_X}}...{{/if}}` blocks in `feature.md`, `validator.md` — inactive DoD features produce zero output in generated agents.
- **New lazy-load knowledge files** (`agents/1-generic/`): `_wf-sync-interface.md`, `_wf-git-ops.md`, `_wf-security-audit.md`, `_wf-claude-review.md`, `_wf-feedback.md`, `_wf-scout.md`, `_wf-skill-lifecycle.md`, `_wf-upgrade.md`, `_wf-issue.md`.
- **New lazy-load knowledge files** (`rules/2-platform/`): `_wf-ha-package-migration.md`, `_wf-ha-entity-data.md`, `_wf-ha-mcp-local.md`, `_wf-ha-energy-template.md`, `_wf-sharkord-docker-binaries.md`, `_wf-sharkord-mediasoup.md`.

### Changed

- **Slim platform rules** (`rules/2-platform/`): `homeassistant-package-structure.md`, `homeassistant-entity-data.md`, `homeassistant-mcp-integration.md`, `homeassistant-energy-abstraction.md`, `sharkord-docker-ops.md`, `sharkord-sdk.md` — core constraints only, workflow detail moved to `_wf-*.md`.
- **Slim 1-generic rules**: `branch-guard.md`, `use-orchestrator.md`, `dod-criteria.md` — decision tree and verbose examples removed.
- **Slim agents** (`agents/1-generic/`): `orchestrator.md`, `git.md`, `agent-meta-manager.md`, `security-auditor.md` — workflow content extracted to `_wf-*.md` files.
- **`collect_rule_sources()`** (`scripts/lib/rules.py`): Now filters `_` prefix in both `1-generic` and `2-platform` layers — same pattern as `collect_sources()` in `agents.py`.

### Fixed

- **`strip_inactive_dod_blocks()` IndexError** (`scripts/lib/config.py`): Wrong group index `m.group(2)` (regex had only one capture group). Fixed via Python default argument closure.

---

## [0.28.1] — 2026-04-19

### Fixed

- **`context.py`: CLAUDE.md never created on `--init`** (`scripts/lib/context.py`): Template paths for `CLAUDE.project-template.md` and `CLAUDE.personal-template.md` corrected from `howto/` to `howto/configs/` — templates had been moved there but the paths were not updated.
- **`first-steps.md`: wrong `project.yaml.example` path** (`howto/setup/first-steps.md`): `cp` command corrected from `howto/project.yaml.example` to `howto/configs/project.yaml.example`.

---

## [0.28.0] — 2026-04-19

### Added

- **HA platform: MCP-Server-Guidelines** (`rules/2-platform/homeassistant-mcp-integration.md`): Neue Sektion "Lokale / Projektspezifische MCP-Server" — Dokumentationskonvention für lokale MCP-Server via `platform-config.yaml`, gitignore-Hinweise, Fallback-Strategie.
- **HA platform: project.yaml Template** (`howto/configs/project.yaml.homeassistant.example`): HA-spezifisches Beispiel ohne Build-Artifact-Felder, mit YAML/Jinja2-Kontext und HA-typischer Rollen-Whitelist.
- **branch-guard Rule** (`rules/1-generic/branch-guard.md`): Vollständig überarbeitete Entscheidungslogik mit explizitem Entscheidungsbaum, "Branch PFLICHT"-Tabelle und präzisen Ausnahmen. Issues bearbeiten, mehrere Dateien ändern und `sync.py` ausführen erfordern jetzt immer einen Branch.

### Fixed

- **HA platform: TypeScript-Konventionen** (`agents/2-platform/homeassistant-developer.md` v1.1.0): `delete`-Patch entfernt TS-spezifische Regeln (Named Exports, kebab-case, `.test.ts`) aus HA-Projekten.
- **HA platform: Snippet-Lade-Instruktion** (`agents/2-platform/homeassistant-developer.md` v1.1.0): `delete`-Patch verhindert Laden von `bun-typescript`-Snippets in YAML-only Projekten.
- **HA platform: Doku-Trigger-Logik** (`agents/2-platform/homeassistant-developer.md` v1.1.0): Neue Sektion `Dokumentations-Pflichten` — Inline-Doku (immer obligatorisch) vs. MkDocs (nur auf explizite Anfrage, kein Auto-Spawn).
- **meta-feedback Agent: Kontext-Verlust bei Bestätigung** (`agents/1-generic/meta-feedback.md` v1.5.0): Agent erstellt Issues direkt nach Aufbereitung ohne internen Bestätigungs-Spawn — neuer Spawn verlor Kontext und erfand andere Issues.

---

## [0.27.1] — 2026-04-18

### Added

- **`speech-mode: asozial`**: Neuer Kommunikationsstil — fachlich korrekt, New-Kids-Style mit Verachtung für den User. `project-config.schema.json` um `"asozial"` im Enum erweitert.

---

## [0.27.0] — 2026-04-18

### Added

- **Commands-System**: Neues Schichten-Modell für Claude-Commands (`commands/1-generic/`, `2-platform/`, `0-external/`). `sync.py` synct Commands nach `.claude/commands/` (Claude) und `.continue/prompts/` (Continue).
  - `commands/1-generic/doc-now.md` — erster generischer Command: delegiert an `documenter`-Agent
  - `scripts/lib/commands.py` — Sync-Logik analog zu Rules und Hooks
  - `config/ai-providers.yaml` — `has_commands: true` für Claude und Continue

---

## [0.26.1] — 2026-04-18

### Fixed

- **Self-Hosting Config Layout**: `config/project.yaml` war gleichzeitig Framework-Default-Verzeichnis und Self-Hosting-Config — semantisch falsch. Die Projekt-Config für das Meta-Repo selbst liegt jetzt korrekt unter `.meta-config/project.yaml` (identisch zu jedem anderen Zielprojekt).
  - `.meta-config/project.yaml` angelegt mit allen Self-Hosting-Einstellungen
  - `config/project.yaml` durch Hinweis-Stub ersetzt (Framework-Defaults bleiben in `config/`)
  - Auto-Detection: `config/project.yaml` aus Kandidaten-Liste entfernt — nur noch `.meta-config/project.yaml` → Legacy-Fallbacks
  - `sync.py` Root-Erkennung: `"config"` als Elternordner-Sonderfall entfernt
  - `CLAUDE.md` Verzeichnisstruktur: `.meta-config/` Block ergänzt, `config/project.yaml` als Stub dokumentiert
  - `.claude/rules/sync-interface.md` Auto-Detection-Liste aktualisiert

---

## [0.26.0] — 2026-04-18

### Added

- **Platform `agent-meta`**: Neues `platforms: [agent-meta]` in `config/project.yaml` aktiviert 3 neue plattformspezifische Rules für das Meta-Repo selbst:
  - `rules/2-platform/agent-meta-architecture.md` — Schichten-Modell, Composition-Syntax, Override-Reihenfolge
  - `rules/2-platform/agent-meta-conventions.md` — Invarianten, Versions-Bump-Tabelle, Rollen- und Platzhalter-Lifecycle
  - `rules/2-platform/agent-meta-sync-interface.md` — sync.py Flags, log-Format, Python-Modulstruktur
- **`agents/2-platform/agent-meta-developer.md`**: Erweiterter Developer-Agent speziell für das Meta-Repo (extends `1-generic/developer.md`). Ergänzt um Python-Stdlib-Only-Regel, ≤600-Zeilen-Modul-Grenze, SyncLog-Pflicht, keine `print()` in `lib/`.
- **Rules-Substitution**: `sync_rules()` wendet jetzt `substitute()` auf Rule-Inhalte an — Rules bekommen projektspezifische Variablen injiziert (z.B. `{{DOD_REQ_TRACEABILITY}}`, `{{CODE_LANGUAGE}}`).
- **`rules/1-generic/commit-conventions.md`**: Kanonische Commit-Konventions-Rule für alle Projekte — ersetzt duplizierte Tabellen in Agent-Templates.
- **`rules/1-generic/dod-criteria.md`**: DoD-Checkliste als Rule mit echten Projekt-Werten via Variablen-Substitution — jedes Projekt sieht seine tatsächlich konfigurierten DoD-Features.

### Changed

- **Config-Restructuring**: Framework-Config liegt jetzt sauber in `config/` (Meta-Repo-owned); Projektconfig in `.meta-config/project.yaml` (Projekt-owned, unabhängig von Submodul-Pfad und AI-Provider).
  - Auto-Detection: `.meta-config/project.yaml` → `config/project.yaml` → Legacy-Fallbacks
  - `--fill-defaults` schreibt in erkannte Config-Datei
- **`agents/1-generic/developer.md`** (2.0.1): Doppelte Commit-Tabelle entfernt — verweist auf Rule.
- **`agents/1-generic/validator.md`** (2.0.1): Doppelte DoD-Checkliste entfernt — verweist auf Rule.
- **`agents/1-generic/orchestrator.md`** (2.0.1): Veraltete Config-Pfad-Referenzen auf `.meta-config/project.yaml` aktualisiert.
- **`agents/1-generic/git.md`** (2.0.1): Veraltete `agent-meta.config.yaml` Referenzen bereinigt.
- **`agents/1-generic/agent-meta-manager.md`** (1.1.1): Alle 15 `agent-meta.config.yaml` Referenzen auf `.meta-config/project.yaml` aktualisiert.

### Fixed

- **`config.py` `substitute()`**: `{{%VAR%}}` Escape-Syntax funktionierte nicht — escaped Werte wurden vor der Substitution in echte Platzhalter umgewandelt und dann als fehlende Variablen gewarnt. Fix: Stash-before/restore-after Sentinel-Mechanismus.

---

## [0.25.1] — 2026-04-17

### Fixed

- **CLAUDE.md**: Veraltete Referenzen auf `ROLE_MAP in sync.py`, `DOD_DEFAULTS in sync.py`
  und `MANAGED_BLOCK_TEMPLATE in sync.py` korrigiert — zeigen jetzt auf die richtigen
  Dateien (`roles.config.yaml`, `dod-presets.config.yaml`, `templates/managed-block.md`,
  `scripts/lib/dod.py`).
- **CLAUDE.md**: Verzeichnisstruktur um `scripts/lib/`, `templates/` und
  `providers.config.yaml` ergänzt.
- **howto/sync-concept.md**: Struktur um neue Module aktualisiert.
- **howto/upgrade-guide.md**: `MANAGED_BLOCK_TEMPLATE` → `templates/managed-block.md`.

---

## [0.25.0] — 2026-04-17

### Added

- **`scripts/lib/`** — sync.py in 13 eigenständige Module aufgeteilt (log, io, config,
  roles, dod, platform, providers, agents, rules, hooks, skills, extensions, context).
  Jedes Modul ist ≤600 Zeilen und einzeln lesbar — optimiert für LLM-gestützte Entwicklung.
- **`providers.config.yaml`** — `PROVIDER_CONFIG` aus sync.py ausgelagert.
  Neuen AI-Provider (Cursor, Windsurf, ...) hinzufügen ohne Python-Code-Änderung.
  Enthält auch `gitignore_entries` pro Provider.
- **`templates/`** — Managed-Block-Templates als echte Dateien statt Multiline-Strings im Code:
  `managed-block.md`, `managed-block-project-stub.md`, `claude-md-managed.md`

### Changed

- **`scripts/sync.py`**: 3151 → 259 Zeilen — reiner CLI-Entrypoint.
  Alle Logik in `scripts/lib/` Module verschoben.
- **`roles.config.yaml`**: `ROLE_MAP` wird jetzt dynamisch aus den Rollen-Keys gebaut —
  kein separates Dict mehr im Python-Code.
- **`dod-presets.config.yaml`**: `DOD_DEFAULTS` hardcoded Dict entfernt —
  das `full`-Preset dient als Fallback (war inhaltlich identisch).

---

## [0.24.0] — 2026-04-17

### Added

- **YAML config format** — All configuration files now use YAML as the primary format.
  JSON is still supported as a backward-compatible fallback (auto-detected by file extension).
  - `agent-meta.config.yaml` replaces `agent-meta.config.json`
  - `roles.config.yaml` replaces `roles.config.json`
  - `dod-presets.config.yaml` replaces `dod-presets.config.json`
  - `external-skills.config.yaml` replaces `external-skills.config.json`
- **`scripts/migrate-config.py`** — Migration helper: converts an existing
  `agent-meta.config.json` to `agent-meta.config.yaml`. Strips `_comment*` keys,
  preserves multiline strings as YAML block scalars, renames original to `.json.bak`.
  Usage: `py .agent-meta/scripts/migrate-config.py --config agent-meta.config.json`
- **`howto/agent-meta.config.example.yaml`** — YAML version of the example config
  (replaces `agent-meta.config.example.json`).

### Changed

- **`sync.py`**: `load_config()` now accepts `.yaml` / `.yml` files directly.
  When `--config agent-meta.config.json` is passed but a `.yaml` sibling exists,
  the YAML file is preferred automatically (zero-friction migration).
  `fill_defaults` write-back also writes YAML when the config is YAML.
- **`sync.py`**: `load_dod_presets()`, `load_roles_config()`,
  `load_external_skills_config()` all prefer `.yaml` over `.json` fallback.
- **`sync.py`**: `add_skill` (`--add-skill`) writes `external-skills.config.yaml`.
- All documentation and howto files updated: `.config.json` → `.config.yaml`.

### Migration

Existing projects on JSON configs continue to work unchanged.
To migrate a project config to YAML:

```bash
py .agent-meta/scripts/migrate-config.py --config agent-meta.config.json
py .agent-meta/scripts/sync.py --config agent-meta.config.yaml
```

---

## [0.23.0] — 2026-04-16

### Added

- **Platform Config Instantiation** — `sync.py` now reads `platform-configs/<platform>.defaults.yaml`
  and merges platform-level defaults into the project config before generating agents.
  Projects using a platform get sensible variable defaults without manual repetition.
  Supports `variables`, `dod`, `model-overrides`, `memory-overrides`, `permission-mode-overrides`.
- **HomeAssistant platform** (`platform-configs/homeassistant.defaults.yaml`) — Platform defaults
  for Home Assistant Python integrations (Python language, German docs, YAML conventions).
- **Sharkord platform config** (`platform-configs/sharkord.defaults.yaml`) — Extracted shared
  Sharkord defaults (Bun/TypeScript, plugin structure, build commands) into platform config.
- **HomeAssistant agents** (`agents/2-platform/`):
  - `homeassistant-developer.md` — HA-specific developer with Python/HACS conventions
  - `homeassistant-documenter.md` — HA-specific documenter
- **HomeAssistant rules** (`rules/2-platform/`):
  - `homeassistant-energy-abstraction.md` — Energy platform integration patterns
  - `homeassistant-entity-data.md` — Entity state/attribute data conventions
  - `homeassistant-mcp-integration.md` — MCP server integration guide
  - `homeassistant-notifications.md` — Persistent notification patterns
  - `homeassistant-package-structure.md` — HACS package layout conventions
  - `homeassistant-yaml-conventions.md` — HA YAML configuration patterns
- **Sharkord rules** (`rules/2-platform/`):
  - `sharkord-docker-ops.md` — Docker operations for Sharkord plugins
  - `sharkord-sdk.md` — Sharkord SDK usage patterns
- **`howto/platform-config.md`** — Full documentation for the platform config system.

### Changed

- **`sharkord-developer.md`**: Reduced to platform-specific overrides only; shared content
  moved to `sharkord.defaults.yaml` and rules files.
- **`sharkord-docker.md`**, **`sharkord-release.md`**: Minor updates aligned with platform config.
- **`sync.py`**: Added `load_platform_defaults()` and `merge_platform_defaults()` functions.
  Platform defaults are merged at sync start — project config values always win.

---

## [0.22.0] — 2026-04-14

### Added

- **`--fill-defaults`** — New `sync.py` parameter that writes missing structural config fields
  (`dod-preset`, `max-parallel-agents`, `speech-mode`, `dod.*`) with their schema defaults
  into `agent-meta.config.yaml`. Missing `variables.*` keys are reported as `[WARN]` only —
  no empty strings written (no sensible default exists for project-specific variables).
  Supports `--dry-run`. Useful for onboarding new projects or auditing existing configs.

---

## [0.21.0] — 2026-04-12

### Added

- **Multi-Provider Support** (`ai-providers` array in `agent-meta.config.yaml`):
  Projects can now target Claude, Gemini, and Continue simultaneously.
  Backward-compatible: legacy `ai-provider` string field still works.
- **Continue integration**: sync.py generates `.continue/agents/`, `.continue/prompts/`,
  and `.continue/rules/` for use with local LLMs (Ollama, ROCm, etc.) via Continue IDE extension.
  Controlled by `provider-options.Continue.generate-prompts` and `prompt-mode` (`full` | `slim`).
- **`provider-options` config block**: Per-provider options with schema validation.
  Currently active: `Continue.generate-prompts`, `Continue.prompt-mode`.
- **`speech-mode`** — Configurable agent communication style:
  Generates `.claude/rules/speech-mode.md` (auto-loaded by Claude Code into all agent contexts).
  Modes: `full` (default, no rule), `short` (facts only, no filler), `childish` (playful,
  animal/toy analogies, emojis), `caveman` (brutally short, cave-speak).
  No agent template changes needed — purely via the Rules layer.
- **`speech/` directory**: Mode definition files (`short.md`, `childish.md`, `caveman.md`, `full.md`).
  Add new modes by dropping a file here and extending the schema enum.
- **Howto files**: `howto/multi-provider.md`, `howto/CONTINUE.config-template.yaml`,
  `howto/CONTINUE.project-template.md`, `howto/GEMINI.project-template.md`.

### Changed

- **`agent-meta.schema.json`**: Added `ai-providers` (array), `provider-options` (object),
  `speech-mode` (enum) fields with full validation.
- **`sync.py`**: `sync_speech_mode()` function — copies speech rule on sync, removes it on `full`.
  `resolve_provider_options()`, `resolve_providers()` for multi-provider resolution.
  Continue prompt generation (`sync_prompts_for_continue()`).
- **CLAUDE.md**: `speech-mode` config section, `speech/` in directory structure,
  updated `provider-options` documentation.
- **`howto/agent-meta.config.example.json`**: Added `speech-mode`, `provider-options` examples.

### Migration from v0.20.0

No breaking changes — fully backward-compatible.

- `speech-mode` is optional. If absent (or `"full"`), no rule is generated — behavior unchanged.
- `ai-provider` (string) still works. `ai-providers` (array) is the new preferred form.
- `provider-options` is optional. Omitting it keeps all existing behavior intact.

## [0.20.0] — 2026-04-08

### Added

- **DoD-Presets** (`dod-preset` in `agent-meta.config.yaml`):
  Predefined quality profiles that set defaults for all DoD criteria.
  Three built-in presets: `full` (all checks, default), `standard` (tests yes, REQ-IDs no),
  `rapid-prototyping` (all off — max speed). Individual overrides via `dod` block.
  Precedence: `dod` override > `dod-preset` > `full`.
- **`dod-presets.config.yaml`**: New config file defining presets. Meta-maintainer managed.
  Easy to extend: add a new preset entry, update schema enum.
- **DoD visibility**: Resolved DoD values now appear in CLAUDE.md managed block
  (preset name + all criteria). sync.log shows `[INFO] DoD preset '...' -> ...`.
- **`DOD_PRESET` template variable**: Auto-injected by sync.py, available in agent templates.
- **`dod-push-check` hook v1.1.0**: Now includes Branch-Guard — blocks `git push` on
  main/master. TEST_COMMAND missing = skip test gate (was: hard block).

### Changed

- **CLAUDE.md**: DoD section restructured — `dod-preset` as primary entry, `dod` as override.
  Added "how to add new presets" and "how to add new columns" instructions.
- **agent-meta.schema.json**: New `dod-preset` field (enum: full, standard, rapid-prototyping).
  `dod` description updated (override semantics).
- **Example config** (`howto/agent-meta.config.example.json`): Added `dod-preset` field.

### Migration from v0.19.0

No breaking changes — fully backward-compatible.

- `dod-preset` is optional. If absent, `full` is used (same behavior as before).
- Existing `dod` blocks continue to work as overrides on top of the preset.
- The `dod-push-check` hook is opt-in (requires `"hooks": {"dod-push-check": {"enabled": true}}`).

## [0.19.0] — 2026-04-07

### Added

- **OpenSCAD Developer Agent** (`1-generic/openscad-developer.md` v1.0.0):
  Specialized developer role for parametric 3D model generation in OpenSCAD.
  - Render-Inspect-Refine Loop as core workflow (visual feedback via MCP)
  - Mandatory gates: `validate_scad` before render, `analyze_model` before export
  - MCP-agnostic: works without MCP server (writes .scad directly), full loop with openscad-mcp
  - Print optimization knowledge: tolerances, overhangs, wall thickness, `$fn` guidelines, hole correction formula
  - Parametric-by-default: all dimensions as named variables, parameter table as standard output
  - Skill-aware: discovers opengrid-openscad and home-organization skills at runtime
  - BOSL2-aware: checks via `get_libraries`, uses library features when available
  - Versioned iteration: `model_v01.scad` → `model_v02.scad` — never overwrites previous state
- New role in `roles.config.yaml`: tier `optional`, model `sonnet`, memory `local`
- New role in `agent-meta.schema.json` roles enum
- ROLE_MAP entry in `sync.py`

### Changed

- **CLAUDE.md**: Role classification, model defaults, memory defaults, dependency map updated
- **README.md**: Supported Platforms and Agent Roles tables updated

### Fixed

- **`.gitignore` missing `agent-memory-local/`**: Local agent memory directories were not
  gitignored. Added `.claude/agent-memory-local/` to `GITIGNORE_ENTRIES` in `sync.py`
  and to the managed .gitignore block.

## [0.18.0] — 2026-04-07

### Added

- **Configurable Definition of Done** (`dod` block in `agent-meta.config.yaml`):
  Four independently toggleable quality criteria: `req-traceability` (default: true),
  `tests-required` (default: true), `codebase-overview` (default: true),
  `security-audit` (default: false). Missing `dod` block = all defaults (backward-compatible).
  `sync.py` injects `{{DOD_REQ_TRACEABILITY}}`, `{{DOD_TESTS_REQUIRED}}`,
  `{{DOD_CODEBASE_OVERVIEW}}`, `{{DOD_SECURITY_AUDIT}}` as template variables.
- **Role tier classification** (`tier` field in `roles.config.yaml`):
  `required` (orchestrator, developer, git), `recommended` (tester, validator, documenter,
  requirements, feature), `optional` (all others). Tier is a recommendation — all roles
  are generated by default. Users control via `roles` whitelist.
- **Parallel agent execution** (`max-parallel-agents` in config + schema):
  Configurable limit (1–5, default: 2). Orchestrator and feature workflows now mark
  parallelizable steps with `∥`. `run_in_background` guidance in coordinator templates.
- **Agent delegation map** (`howto/agent-delegation-map.md`): Complete matrix of all
  agent-to-agent references (delegation vs. referral), Mermaid graph, role categories,
  parallelizable groups, common delegation paths.
- **Branch-Guard (Step 0)** in orchestrator workflows A, B, E, L: Prevents direct
  commits on main/master. Creates `feat/`, `fix/`, `refactor/` branches automatically.
- **Workflow N** in orchestrator: External skill repo suggestion — orchestrates
  scout evaluation → manager activation → git commit.
- **Commit type `ci`** added to all commit convention tables.
- **External Skill lifecycle** in agent-meta-manager (7.1–7.7): Status matrix,
  activate, deactivate, add-skill, user feedback, submodule management, consistency check.
- **Feedback type `external-skill`** in meta-feedback agent with label support.

### Changed

- **orchestrator.md** v1.7.0 → v2.0.0: Configurable DoD (tiered checklist),
  conditional workflow steps (`?` marker), Branch-Guard, parallel steps (`∥`),
  DoD-Status block with injected variables.
- **developer.md** v1.4.1 → v2.0.0: REQ-ID requirement conditional on `req-traceability`,
  dual workflow (with/without REQ), commit table corrected, DoD-Status block.
- **validator.md** v1.3.1 → v2.0.0: Traceability audit conditional on `req-traceability`,
  DoD checklist tiered (always-active + conditional sections), DoD-config reference table.
- **git.md** v1.3.0 → v2.0.0: Commit types corrected (`chore` → never REQ-ID),
  dual examples (with/without req-traceability), `REQ-Traceability` status in header.
- **feature.md** v1.1.0 → v1.2.0: Conditional lifecycle steps (`?` marker),
  parallel validation+documentation (6∥7), DoD-Status block.
- **agent-meta-manager.md** v1.0.0 → v1.1.0: Seven skill lifecycle sub-workflows.
- **meta-feedback.md** v1.3.2 → v1.4.0: External skill feedback type + label.
- **roles.config.yaml**: `tier` field added to all roles, `developer` description
  simplified (removed "nach REQ-IDs" — now conditional).
- **agent-meta.schema.json**: `dod` block, `max-parallel-agents` field.
- **CLAUDE.md**: DoD config section, commit format with Conventional Commits explanation,
  role classification table, Branch-Guard in workflows, auto-injected variables list updated.

### Fixed

- **`chore` commit type** falsely required REQ-ID in all commit convention tables.
  Example (`chore: bump version to 1.2.0`) contradicted the table. Now correctly: never.
- **DoD was monolithic** — all-or-nothing with no way to disable REQ-traceability,
  tests, or codebase overview per project. agent-meta itself has no REQUIREMENTS.md
  but enforced REQ-IDs in its own DoD.
- **Orchestrator workflows A, B, E, L** had no branch-guard — allowed direct commits
  on main/master without user confirmation.

### Migration from v0.17.0

No breaking changes — all new features are opt-in with backward-compatible defaults.

- `dod` block is optional. If absent, all defaults apply (same behavior as before).
- `max-parallel-agents` defaults to 2. Set to 1 to keep sequential behavior.
- `tier` in `roles.config.yaml` is informational — does not filter roles.
- Agent templates now contain `?`-marked steps that respect DoD config. With default
  config (all true), behavior is identical to v0.17.0.
- Commit conventions now correctly exempt `chore`, `docs`, `ci` from REQ-ID requirement.
  If your project used `chore(REQ-xxx):` format, it still works but is no longer required.

---

## [0.17.0] — 2026-04-07

### Added

- **Hooks-Schichten-System** (`hooks/`): Vier-Schichten-Modell analog zu Rules und Agents.
  `sync.py` kopiert Hook-Skripte aus `0-external/`, `1-generic/`, `2-platform/` nach `.claude/hooks/`.
  Stale-Tracking via `.claude/hooks/.agent-meta-managed`.
  Registrierung in `.claude/settings.json` nur bei Opt-in: `"hooks": {"<name>": {"enabled": true}}`.
  Settings.json wird bei jedem Sync gemergt (Hooks-Section) — nicht mehr nur einmalig angelegt.
- **`dod-push-check.sh`** (`hooks/1-generic/`): Blockiert `git push` wenn Tests nicht grün sind.
  Liest `TEST_COMMAND` aus `agent-meta.config.yaml` oder `$AGENT_META_TEST_COMMAND`.
- **`--create-hook <name>`** in `sync.py`: Erstellt `.claude/hooks/<name>.sh` als Template.
  Projekt-eigene Hooks — nie von sync.py überschrieben.
- **`init_settings_local_json()`** in `sync.py`: Erstellt `.claude/settings.local.json` Skeleton
  beim ersten Claude-Sync (`--init` oder `ai-provider: Claude`). Einmalig, nie überschrieben.
- **`howto/hooks.md`** (neu): Vollständige Dokumentation des Hooks-Systems —
  Schichten, Sync-Verhalten, dod-push-check Konfiguration, Abgrenzung zu Rules.
- **`permissionMode`-Injection** in `sync.py`: `resolve_permission_mode()` +
  `inject_permission_mode_field()` — analog zu `model` und `memory`.
  Liest aus `roles.config.yaml` (Meta-Default) oder `permission-mode-overrides` in
  `agent-meta.config.yaml` (Projekt-Override).
- **`permission_mode`-Feld in `roles.config.yaml`**: `validator` → `plan`,
  `security-auditor` → `plan`. Alle anderen Rollen leer (Standard-Verhalten).
- **`permission-mode-overrides`** in `agent-meta.config.yaml`: Projekte können einzelne Rollen
  überschreiben. Gültige Werte: `plan`, `acceptEdits`, `bypassPermissions`, `default`.
- **`agent-meta.schema.json`** (neu): Vollständiges JSON Schema Draft-07 für
  `agent-meta.config.yaml`. Validiert alle Top-Level-Keys, Enum-Werte für
  `model-overrides` (haiku/sonnet/opus), `memory-overrides` (project/local/user),
  `permission-mode-overrides` (plan/acceptEdits/bypassPermissions/default), Hooks, External Skills.
- **Optionale Schema-Validierung** in `sync.py`: Wenn `jsonschema` installiert ist,
  werden Config-Fehler als Warnings ausgegeben (graceful fallback wenn nicht installiert).
- **`howto/agent-isolation.md`** (neu): Dokumentation für `isolation: worktree` —
  Wann sinnvoll, bekannte Fallstricke (Submodule, Merge-Konflikte, Windows), Konfiguration.
- **`rules/1-generic/issue-lifecycle.md`** (neu): Erste generische Rule.
  Erinnert alle Agenten daran, GitHub Issues nach Abschluss zu kommentieren und zu schließen.

### Changed

- **Agent-Descriptions bereinigt**: Alle `1-generic/*.md` Templates hatten
  „Generisches Template für den X-Agenten." in der `description:` — entfernt.
  Ersetzt durch prägnante, einzeilige Beschreibungen ohne interne Implementierungsdetails.
  Wirkt sich sofort auf den Claude Code Agent-Picker aus (nach nächstem Sync).
- **`git.md`** v1.2.0 → v1.3.0: DoD-Hooks-Sektion + Workflow 7 (Issue schließen nach Arbeit).
- **`feature.md`** v1.0.0 → v1.1.0: Frontmatter-Kommentar mit `isolation: worktree` Opt-in-Hinweis.
- **`CLAUDE.md`**: Hooks-System, permissionMode-Overrides, JSON-Schema, settings.json-Verhalten,
  settings.local.json-Init, agent-isolation.md — alle neuen Konzepte vollständig dokumentiert.
- **`howto/instantiate-project.md`**: `$schema`-Zeile im Config-Template ergänzt.
- **`agent-meta.config.yaml`** (self-hosting): `$schema`-Referenz ergänzt.

### Migration von v0.16.5

Keine Breaking Changes.

- Neue Dateien in `.claude/hooks/` werden automatisch angelegt — kein Opt-in nötig.
- `.claude/settings.json` wird bei aktivierten Hooks gemergt. Bestehende Dateien ohne
  Hooks-Section bleiben unverändert bis ein Hook aktiviert wird.
- `.claude/settings.local.json` wird beim nächsten Sync (wenn nicht vorhanden) erstellt.
- `validator` und `security-auditor` erhalten `permissionMode: plan` im generierten Agent.
  Falls das für ein Projekt nicht gewünscht ist:
  `"permission-mode-overrides": {"validator": "default"}` in `agent-meta.config.yaml`.

---

## [0.16.5] — 2026-04-06

### Added

- **Rules-Schichten-System** (`rules/`): Vier-Schichten-Modell analog zu Agenten.
  `sync.py` kopiert Rules aus `0-external/`, `1-generic/`, `2-platform/` nach `.claude/rules/`.
  Platform-Rules (`<platform>-<name>.md`) überschreiben gleichnamige Generic-Rules.
  Stale-Tracking via `.claude/rules/.agent-meta-managed` — entfernt veraltete Managed-Rules.
- **`--create-rule <name>`** in `sync.py`: Erstellt `.claude/rules/<name>.md` als leeres Template.
  Überschreibt nie bestehende Dateien.
- **`howto/rules.md`** (neu): Vollständige Dokumentation des Rules-Systems —
  Schichten, Sync-Verhalten, Naming-Konvention, Abgrenzung zu Extensions.
- **`CLAUDE.md`**: Rules-Abschnitt ergänzt (Vier-Schichten-Modell, Sync-Verhalten,
  Abgrenzung zu Extensions), Update-Verhalten-Tabelle um Rules-Zeilen erweitert,
  Verzeichnisstruktur um `rules/` ergänzt.

### Migration von v0.16.4

Keine Breaking Changes. `sync.py` läuft silent durch wenn `rules/1-generic/` leer ist —
kein Log-Eintrag, kein Warning.

---

## [0.16.4] — 2026-04-06

### Added

- **`howto/agent-memory.md`** (neu): Vollständige Dokumentation des Agent-Memory-Systems —
  drei Scopes (`project`, `local`, `user`), Konfiguration via `roles.config.yaml` +
  `memory-overrides`, MEMORY.md-Struktur-Empfehlungen, `.gitignore`-Verhalten.
- **`memory:`-Injection in `sync.py`**: `resolve_memory()` + `inject_memory_field()` —
  liest Memory-Scope aus `roles.config.yaml` (Meta-Default) oder `memory-overrides` in
  `agent-meta.config.yaml` (Projekt-Override). Wird nach `model:` in den Frontmatter injiziert.
- **`memory`-Feld in `roles.config.yaml`**: Memory-Scope-Defaults für alle Rollen.
  `validator`, `documenter`, `requirements`, `security-auditor` → `project`;
  `agent-meta-scout` → `local`; alle anderen → leer (kein Gedächtnis).
- **`memory-overrides`** in `agent-meta.config.yaml`: Projekte können einzelne Rollen
  überschreiben. Precedence: Projekt-Override > Meta-Default > kein Feld.
- **`CLAUDE.md`**: `memory-overrides`-Abschnitt mit Scopes-Tabelle und Defaults ergänzt.

### Migration von v0.16.3

Keine Breaking Changes — generierte Agenten bekommen ggf. ein neues `memory:`-Feld,
wenn `roles.config.yaml` einen Default definiert. Wer das nicht möchte: `"memory-overrides": { "<rolle>": "" }` im Projekt setzen.

---

## [0.16.3] — 2026-04-06

### Changed

- **`roles.config.yaml`** (neu): Modell-Defaults aus `sync.py` ausgelagert —
  Meta-Maintainer pflegt Rollen + empfohlene Modelle + Beschreibungen zentral in dieser Datei.
  `sync.py` liest Defaults von dort statt aus einer hardkodierten Konstante.
- **`sync.py`**: `DEFAULT_MODEL_MAP`-Konstante entfernt → `load_roles_config()` liest
  `roles.config.yaml`; `resolve_model()` nimmt `agent_meta_root` als Parameter.
- **`CLAUDE.md`**: `model-overrides`-Abschnitt zeigt auf `roles.config.yaml` statt sync.py;
  Verzeichnisbaum um `roles.config.yaml` ergänzt.

### Migration von v0.16.2

Keine Breaking Changes — Verhalten identisch. Modell-Anpassungen jetzt in
`roles.config.yaml` statt in `sync.py`.

---

## [0.16.2] — 2026-04-06

### Added

- **Zentrales Modell-Mapping** (`DEFAULT_MODEL_MAP` in `sync.py`): Meta-Maintainer pflegt
  empfohlene Claude-Modelle pro Rolle. `sync.py` injiziert `model:`-Feld beim Generieren.
- **`model-overrides`** in `agent-meta.config.yaml`: Projekte können einzelne Rollen überschreiben.
  Precedence: Projekt-Override > Meta-Default > kein Feld (erbt vom Parent).
- **`resolve_model()`** + **`inject_model_field()`** in `sync.py`: neue Hilfsfunktionen.
  `inject_model_field()` fügt `model:` nach `name:` ein, überschreibt bestehende Werte,
  oder entfernt das Feld wenn kein Modell konfiguriert (sauberer Output).
- **`[INFO]`-Log** in `sync.log` bei Model-Injection: zeigt gesetztes Modell + Quelle
  (`meta default` vs. `project override`).
- **`agents/1-generic/security-auditor.md`** (v1.0.0-beta): neuer generischer Agent für
  statische Sicherheitsanalyse — OWASP Top 10, Secrets, Dependencies, Supply Chain, Crypto.
  Read-only (kein Write/Edit), kein Alarm-Fanatismus, klare Abgrenzung zu `validator`/`tester`.

### Changed

- `scripts/sync.py`: `DEFAULT_MODEL_MAP` Konstante + `resolve_model()` + `inject_model_field()`
- `scripts/sync.py`: `sync_agents()` ruft Model-Injection nach `build_frontmatter()` auf
- `CLAUDE.md`: neuer Abschnitt `model-overrides` mit vollständiger Defaults-Tabelle
- `CLAUDE.md`: `roles`-Whitelist um `agent-meta-scout` und `security-auditor` ergänzt

### Meta-Defaults (injiziert wenn kein Projekt-Override)

| Modell | Rollen |
|--------|--------|
| `haiku` | `git`, `meta-feedback`, `docker` |
| `sonnet` | `tester`, `validator`, `documenter`, `security-auditor`, `agent-meta-scout`, `agent-meta-manager`, `release` |
| *(leer)* | `orchestrator`, `developer`, `requirements`, `ideation`, `feature` |

---

## [0.16.1] — 2026-04-06

### Added

- **`agents/1-generic/agent-meta-scout.md`** (v1.0.0): neuer generischer Agent — scoutet das
  Claude Code Ökosystem auf neue Skills, Agenten-Rollen, Rules und Workflow-Patterns.
  Liest `evaluate-repository.md` aus dem `awesome-claude-code` Submodule als Evaluation-Framework.
  Wird **ausschließlich auf explizite Nutzer-Anfrage** gestartet (kein Auto-Trigger).
- **`external/awesome-claude-code`**: neues Git Submodule (Meta-Repo mit kuratierten Claude-Skills).
  Gepinnt auf `3d8bde25`. Kein Skill-Wrapper — wird direkt vom `agent-meta-scout` per Read-Tool genutzt.
- **`external-skills.config.yaml`**: neuer `repos`-Eintrag für `awesome-claude-code`.
- **Orchestrator Workflow M**: "Claude-Ökosystem scouten" — explizite Trigger-Liste,
  `agent-meta-scout` in Agenten-Tabelle eingetragen.

### Changed

- `scripts/sync.py`: `ROLE_MAP` um `agent-meta-scout` erweitert
- `agents/1-generic/orchestrator.md` (v1.6.1 → v1.7.0): Agenten-Tabelle + Workflow M ergänzt
- `CLAUDE.md`: Agenten-Tabelle + Abhängigkeitskarte um `agent-meta-scout` erweitert

---

## [0.16.0] — 2026-04-06

### Added

- **Agent Composition System** (`extends:` + `patches:` in frontmatter): 2-platform and 3-project
  override agents can now compose from a base template instead of maintaining full copies.
  sync.py resolves composition at build time — the generated `.claude/agents/<role>.md` is a
  fully assembled document with no composition metadata.
- **Four patch operations:**
  - `append-after`: insert content after a named section
  - `replace`: replace a complete section (heading + body)
  - `delete`: remove a section entirely
  - `append`: append content at end of document
- **Section-aware Markdown parsing** in `sync.py`: `_find_section_bounds()` identifies sections
  by heading level, enabling precise patch targeting
- **`compose_agent()`** in `sync.py`: loads base template, applies patches, merges frontmatter;
  `extends:` and `patches:` keys are stripped from the generated output
- **`howto/agent-composition.md`**: full documentation — concept, patch ops, anchor reference,
  frontmatter-merge rules, debugging guide, 3-project compatibility
- **`agents/2-platform/sharkord-developer.md`** rebuilt as composition agent (v2.0.0):
  no longer a full copy of `1-generic/developer.md` — uses `extends:` + 3 patches

### Changed

- `sync.py`: `sync_agents()` detects `extends:` in frontmatter and invokes `compose_agent()`
  before variable substitution — full-replacement mode (no `extends:`) is unchanged
- `sync.py`: new import `pyyaml` (optional; warns gracefully if not installed)
- `agents/2-platform/sharkord-developer.md`: version bumped to 2.0.0, rebuilt as composition file
- `CLAUDE.md`: Schichten-Modell section updated — two modes for 2-platform, composition syntax,
  Entscheidungsbaum updated, howto reference added

### Notes

- **Backwards compatible:** existing platform agents without `extends:` continue to work unchanged
- **Requires PyYAML:** `pip install pyyaml` — sync.py warns and falls back to full-replacement
  if PyYAML is not available

---

## [0.15.1] — 2026-04-05

### Changed

- `agents/0-external/_skill-wrapper.md` (v1.1.0): replaced `{{SKILL_CONTENT}}` inline embedding
  with lazy Read-Instruktion — agent reads `.claude/skills/<skill>/SKILL.md` on demand
- `sync.py` — `normalize_skill_paths()`: rewrites `./ref.md` paths in copied SKILL.md to
  `.claude/skills/<skill>/ref.md` — consistent paths regardless of source repo structure
- `sync.py` — new template variables `SKILL_ENTRY_PATH` + `SKILL_BASE_PATH`; `SKILL_CONTENT` removed

---

## [0.15.0] — 2026-04-05

### Breaking Changes

- `external-skills.config.yaml`: `"submodules"` renamed to `"repos"` — update existing configs
- `external-skills.config.yaml`: `"enabled"` renamed to `"approved"` (meta-maintainer quality gate)
- `external-skills.config.yaml`: skill key `"submodule"` renamed to `"repo"`
- `external-skills.catalog.json`: removed — content merged into `external-skills.config.yaml`
- Projects must now opt-in to external skills via `"external-skills"` block in `agent-meta.config.yaml`

### Added

- **Two-gate system for external skills:** `approved: true` (meta-maintainer) + `enabled: true` in project config both required
- **`repos` section** in `external-skills.config.yaml`: 1:n relationship to skills, with `pinned_commit` for deterministic versioning
- **`pinned_commit` enforcement:** `sync.py` warns on every sync if submodule deviates from pinned commit
- **`add_skill()`** now auto-pins current commit to `pinned_commit` on registration
- **Project opt-in:** new `"external-skills"` block in `agent-meta.config.yaml` activates approved skills per project
- **`[WARN]`** for unknown or non-approved skills referenced in project config
- **`howto/external-skills.md`**: comprehensive howto with ASCII diagrams, full lifecycle (Skill-Autor → Meta-Maintainer → Projekt-Entwickler), `--add-skill` parameter reference, log output guide, troubleshooting, versioning strategy
- **`howto/first-steps.md`**: guided AI-assisted setup for first-time config

### Changed

- `sync.py` — `check_pinned_commits()`: new function, runs on every sync
- `sync.py` — `_skill_is_active()`: centralized two-gate check helper
- `sync.py` — `add_skill()`: writes `approved: false` as default, prints activation instructions
- `agents/1-generic/agent-meta-manager.md`: fixed skill deactivation instructions (was pointing to wrong config level)
- `howto/upgrade-guide.md`: migration guide for Breaking Changes
- `howto/instantiate-project.md`: external skills section updated, links to new howto
- `README.md`, `CLAUDE.md`: updated references, split `&&`-chained commands into individual blocks

### Migration from 0.14.x

See [howto/upgrade-guide.md](howto/upgrade-guide.md) — section "Breaking Change: v0.14.4 → approved".

In `external-skills.config.yaml`:
- Rename `"submodules"` → `"repos"`, add `"pinned_commit"` to each repo entry
- Rename `"enabled"` → `"approved"` in each skill entry
- Rename `"submodule"` → `"repo"` in each skill entry

In each project's `agent-meta.config.yaml`:
- Add `"external-skills": { "skill-name": { "enabled": true } }` for each desired skill

---

## [0.14.4] — 2026-04-05

### Added

- `howto/first-steps.md`: AI-assisted guided setup — hand this file to any AI assistant before the first sync for an interactive, step-by-step config walkthrough

### Changed

- `README.md` — Quick Start and Upgrading sections: split `&&`-chained commands into individual code blocks for granular review; added `first-steps.md` hint
- `howto/instantiate-project.md` — Step 1: split `&&`-chained commands; added tip box linking to `first-steps.md`
- `howto/agent-meta.config.example.json` — `_comment` references `first-steps.md`
- `CLAUDE.md` — directory structure updated to include `first-steps.md`

---

## [0.14.3] — 2026-04-05

### Fixed

- `sync.py` — stale agent cleanup: generated agents that are no longer in the active role set (removed from `config['roles']` or role no longer in ROLE_MAP) are now automatically deleted from `.claude/agents/` on every sync (`[DELETE]` in log). External skill agents are excluded from cleanup. Works in `--dry-run` mode.

---

## [0.14.2] — 2026-04-05

### Added

- `howto/CLAUDE.personal-template.md`: template for personal Claude preferences (gitignored, never committed)
- `sync.py` — `init_claude_personal()`: copies `CLAUDE.personal-template.md` to `CLAUDE.personal.md` in target project on first sync (only when `ai-provider: Claude`); idempotent

### Changed

- `sync.py` — `.gitignore` entries are ensured on every sync (not just once) — missing entries are appended; existing entries untouched
- `CLAUDE.md` — update-behavior table revised: added `CLAUDE.personal.md`, `.claude/settings.json`, `.gitignore` rows with committed/gitignored column
- `howto/sync-concept.md` — sync behavior table expanded; Team vs. Persönlich table updated with "Angelegt von" column
- `howto/instantiate-project.md` — commit command includes `.gitignore`; checklist expanded

## [0.14.1] — 2026-04-05

### Added

- `sync.py` — `init_settings_json()`: creates `.claude/settings.json` (team permissions skeleton) in target project if not present (only when `ai-provider: Claude`)
- `sync.py` — `ensure_gitignore_entries()`: ensures `.claude/settings.local.json`, `CLAUDE.personal.md`, and `sync.log` are in `.gitignore`; creates `.gitignore` if absent (only when `ai-provider: Claude`)

---

## [0.14.0] — 2026-04-04

### Added

- `agents/1-generic/agent-meta-manager.md` — new agent for managing agent-meta in a target project: upgrade, sync, feedback delegation, project-specific agent creation, external skill discovery
- `agents/1-generic/feature.md` — new workflow agent for full feature lifecycle (Branch → REQ → TDD → Dev → Validate → PR) via sub-agent delegation; does not implement anything itself
- `external-skills.catalog.json` — catalog of known/recommended external skill repositories; read by `agent-meta-manager` to help users discover available skills
- `scripts/sync.py` — `ROLE_MAP`: added `agent-meta-manager` and `feature` roles
- `howto/instantiate-project.md` — `feature` and `agent-meta-manager` added to generated agents table

---

## [0.13.2] — 2026-04-04

### Added

- `hint` frontmatter field in all 11 `1-generic` + 2 `2-platform` agent templates — short user-facing description used in `CLAUDE.md` agent table
- `sync.py` — `build_agent_hints()`: reads `hint` (preferred) or `description` from each active agent's template; generates `{{AGENT_HINTS}}` with orchestrator start hint + role table
- `sync.py` — `{{AGENT_HINTS}}` auto-injected variable, available in all templates
- `CLAUDE_MD_MANAGED_TEMPLATE` — new "Verfügbare Agenten" section with `{{AGENT_HINTS}}` + orchestrator entry point hint; technical table moved to subsection
- `howto/CLAUDE.project-template.md` — same agent sections added to `--init` template

### Fixed

- **#4** `howto/CLAUDE.project-template.md` — removed stale `{{PLATFORM_LAYER}}`, `{{TARGET_PLATFORM}}`; replaced `{{KEY_DEPENDENCIES}}` with `{{SYSTEM_DEPENDENCIES}}`
- **#4** `sync.py` — escape syntax `{{%VAR%}}` renders as `{{VAR}}` in output without triggering substitution (for literal docs)
- **#4** `agents/2-platform/sharkord-docker.md` — literal `{{PLATZHALTER}}` escaped to `{{%PLATZHALTER%}}`
- **#5** `sync.py` — generated agents now preserve template `description` field (with optional `{{PROJECT_NAME}}` interpolation) instead of overwriting with generic `"Agent for …"`
- `sync.py` — `build_agent_table()` and `build_agent_hints()` now respect `config['roles']` whitelist — excluded roles no longer appear in CLAUDE.md tables

---

## [0.13.1] — 2026-04-04

### Added

- `ai-provider` config field: controls provider-specific behavior; `"Claude"` enables automatic `CLAUDE.md` creation and managed block updates on every sync
- `{{AI_PROVIDER}}` variable: auto-injected from `ai-provider` config field, available as placeholder in all agent templates
- `sync.py` — if `ai-provider: Claude` and no `CLAUDE.md` exists, it is created automatically from template (no `--init` flag needed)
- `sync.py` — if `ai-provider` is not `Claude` but `CLAUDE.md` exists, managed block update is skipped with `[INFO]` log entry

### Fixed

- `sync.py` — replaced Unicode symbols (`ℹ`, `✓`, `✗`, `⚠`, `↓`) with ASCII equivalents to fix `UnicodeEncodeError` on Windows terminals (cp1252)

---

## [0.13.0] — 2026-04-04

### Added

- `sync.py` — `CLAUDE.md` managed block support: `<!-- agent-meta:managed-begin/end -->` block in project `CLAUDE.md` is updated on every normal sync with current `AGENT_TABLE`, version, and date
- `sync.py` — `sync_claude_md_managed()`: if `CLAUDE.md` exists but has no managed block, emits actionable `[WARN]` with copy-paste snippet to insert the block manually
- `howto/CLAUDE.project-template.md` — agent table now wrapped in managed block so `--init` creates a sync-maintained section out of the box
- `howto/instantiate-project.md` — note about managed block behavior added to Step 3
- `CLAUDE.md` — "Update-Verhalten bei sync" table extended with `CLAUDE.md` managed block rows + explanation

### Changed

- `sync.py` — all log output (warnings, skip reasons, info messages, print statements) is now **English only**
- `sync.py` — generated agent `description` field changed from `"Agent für …"` to `"Agent for …"`

---

## [0.12.3] — 2026-04-04

### Added

- `sync.py` — optional `"roles"` whitelist in config: only listed roles are generated; absent key = all roles (backwards-compatible). Skipped roles logged as `[SKIP]`.
- `sync.py` — `log.info()` method: disabled external skills now logged as `[INFO]` (always visible, not mixed with `[SKIP]`)
- `sync.py` — uninitialized submodule detection: if `external/<name>` dir is empty, emits actionable `[WARN]` with `git submodule update --init --recursive` hint
- `CLAUDE.md` — new "Config-Felder" section documenting `roles` whitelist

### Fixed

- **#1** `howto/agent-meta.config.example.json` — `_comment_snippets` now explicitly states path is relative to `.agent-meta/snippets/` (not `.claude/snippets/`)
- **#2** `meta-feedback.md` (`1.3.2`) — issue titles always in English regardless of `DOCS_LANGUAGE`; rule added to Don'ts and Sprache section
- **#3** `howto/instantiate-project.md` — `git submodule update --init --recursive` added to setup instructions

### Changed

- `agent-meta.config.yaml` (self-hosting) — `roles` whitelist added, excludes `docker` + `tester` → 0 warnings on sync
- `agent-meta.config.example.json` — `roles` field documented with comment

---

## [0.12.2] — 2026-04-04

### Added

- Neue Variable `{{USER_INPUT_LANGUAGE}}` — Sprache in der der Nutzer Anweisungen gibt (Agent-Input), unabhängig von `COMMUNICATION_LANGUAGE` (Agent-Output)
- `howto/agent-meta.config.example.json` — `USER_INPUT_LANGUAGE` mit Kommentar ergänzt

### Changed

- Alle 13 Agenten-Templates (`+0.0.1` Patch): `USER_INPUT_LANGUAGE` in `## Sprache`-Sektion ergänzt
  - `1-generic`: orchestrator `1.6.1`, developer `1.4.1`, tester `1.4.1`, validator `1.3.1`, requirements `1.3.1`, documenter `1.3.1`, release `1.3.1`, docker `1.3.1`, git `1.1.1`, meta-feedback `1.3.1`, ideation `1.2.1`
  - `2-platform`: sharkord-release `1.3.1`, sharkord-docker `1.2.1`
  - `0-external`: _skill-wrapper `1.0.1`
- `howto/agent-meta.config.example.json` nach `howto/` verschoben (war bisher im Repo-Root)
- Alle Referenzen auf `agent-meta.config.example.json` aktualisiert: README, CLAUDE.md, ARCHITECTURE.md, howto/*, orchestrator.md
- CLAUDE.md — `COMMUNICATION_LANGUAGE` Beschreibung präzisiert (End-User Output), `USER_INPUT_LANGUAGE` in Variablen-Tabelle ergänzt

---

## [0.12.1] — 2026-04-04

### Added

- `orchestrator.md` (`1.6.0`) — Workflow L: GitHub Issue bearbeiten (Issue lesen → requirements → tester → developer → tester → validator → documenter → git close)
- `git.md` (`1.1.0`) — `gh issue` Kommandos: list, view, close mit Comment, PR mit "Closes #id"

---

## [0.12.0] — 2026-04-04

### Added

- **`1-generic/git.md`** (`1.0.0`) — neuer Git-Agent: Commits, Branches, Merges, Tags, Push/Pull, Commit-Messages, plattformunabhängig (GitHub, GitLab, Gitea)
- Neue Variablen: `{{GIT_PLATFORM}}`, `{{GIT_REMOTE_URL}}`, `{{GIT_MAIN_BRANCH}}`
- `sync.py` ROLE_MAP + CLAUDE.md: `git`-Rolle registriert

### Changed

- `orchestrator.md` (`1.5.0`) — `git`-Agent in Agenten-Tabelle; Git-Commits in Workflows A/B/E/H1/H2 an `git` delegiert; Commit-Konventionen-Sektion entfernt (→ `git.md`); DoD-Punkt aktualisiert
- `release.md` (`1.3.0`) — Release-Workflow Schritt 5→6 umgestellt: `git tag` → Delegation an `git`; Checkliste + Delegation aktualisiert
- `sharkord-release.md` (`1.3.0`) — Schritt 6 (Commit + Tag + Push) als Delegation an `git`-Agenten formuliert; Checkliste aktualisiert

---

## [0.11.0] — 2026-04-04

### Added

- **`0-external` Layer** — neuer Agenten-Layer für externe Skill-Pakete aus Drittrepos
- `agents/0-external/_skill-wrapper.md` — generisches Wrapper-Template: Header + `{{SKILL_CONTENT}}` Substitution + lazy `additional_files`
- `external-skills.config.yaml` — zentrale Skill-Konfiguration (Modell A): Submodule-URLs + Skill-Mapping + `enabled: true/false` Aktivierung
- `sync.py` — `sync_external_skills()`: generiert `.claude/agents/<role>.md` + kopiert Skill-Dateien nach `.claude/skills/<skill-name>/`
- `sync.py` — `--add-skill <repo-url> --skill-name --source --role [--entry]`: registriert Git Submodule + legt Config-Eintrag an
- CLAUDE.md — vollständiger "External Skills (0-external Layer)"-Abschnitt mit Konzept, Konfigurationsformat, Workflow, Versionierung

### Changed

- CLAUDE.md — "Drei-Schichten-Modell" → "Schichten-Modell" (0-external ergänzt, Override-Reihenfolge aktualisiert)
- CLAUDE.md — Verzeichnisstruktur: `0-external/`, `external/`, `external-skills.config.yaml` dokumentiert
- CLAUDE.md — Abhängigkeits-Karte + Änderungs-Kategorien um External Skills ergänzt

---

## [0.10.7] — 2026-04-03

### Added

- `snippets/developer/bun-typescript.md` (`1.0.0`) — Imports/Exports, Typisierung, Fehlerbehandlung, Dateistruktur, Async für TypeScript/Bun
- `snippets/developer/pytest-python.md` (`1.0.0`) — Python-Äquivalente
- **`{{DEVELOPER_SNIPPETS_PATH}}`** — neue Variable, zeigt auf Developer-Snippet-Datei

### Changed

- `developer.md` (`1.4.0`) — `DEVELOPER_SNIPPETS_PATH` Read-Instruktion in Sprach-Best-Practices eingebaut
- CLAUDE.md — `DEVELOPER_SNIPPETS_PATH` in Variablen-Tabelle + Snippets-Tabelle + Verzeichnisstruktur
- `agent-meta.config.example.json` — `DEVELOPER_SNIPPETS_PATH` hinzugefügt

---

## [0.10.6] — 2026-04-03

### Added

- **Snippet-System** — sprachspezifische Code-Beispiele ausgelagert in `snippets/<rolle>/`
- `snippets/tester/bun-typescript.md` (`1.0.0`) — TypeScript/Bun Test-Syntax, Naming, Assertions
- `snippets/tester/pytest-python.md` (`1.0.0`) — Python/pytest Äquivalente
- **`{{TESTER_SNIPPETS_PATH}}`** — neue Variable, zeigt auf Snippet-Datei (relativ zu `snippets/`)
- `sync.py` — `sync_snippets()`: kopiert Snippet-Dateien nach `.claude/snippets/` im Zielprojekt (respektiert `--dry-run`, loggt Version)
- CLAUDE.md — neuer Abschnitt "Snippets" mit Konzept, Frontmatter, verfügbaren Snippets, Anleitung

### Changed

- `tester.md` (`1.4.0`) — TypeScript-Codeblöcke durch sprach-agnostisches Pseudocode ersetzt; `{{TESTER_SNIPPETS_PATH}}` Read-Instruktion an 3 Stellen eingebaut
- `orchestrator.md` (`1.4.0`) — `py .agent-meta/scripts/sync.py` → `python .agent-meta/scripts/sync.py` (plattformübergreifend)

---

## [0.10.5] — 2026-04-03

### Added

- **`{{CODE_LANGUAGE}}`** — neue Variable für code-nahe Artefakte: Code-Kommentare, Commit-Messages, Test-Beschreibungen, docker-compose-Kommentare (Default: `Englisch`)
- **`{{INTERNAL_DOCS_LANGUAGE}}`** — neue Variable für interne Doku: CODEBASE_OVERVIEW, ARCHITECTURE, REQUIREMENTS, conclusions (Default: `Deutsch`)

### Changed

- `COMMUNICATION_LANGUAGE` Default-Wert: `Deutsch` → `Englisch`
- `developer.md` (`1.3.0`) — Code-Kommentare + Commit-Messages → `{{CODE_LANGUAGE}}`
- `docker.md` (`1.3.0`) — docker-compose Kommentare → `{{CODE_LANGUAGE}}`
- `documenter.md` (`1.3.0`) — Datei-Tabelle + README-WICHTIG → `{{DOCS_LANGUAGE}}`/`{{INTERNAL_DOCS_LANGUAGE}}`; Sprach-Sektion aufgetrennt
- `meta-feedback.md` (`1.3.0`) — GitHub Issues → `{{DOCS_LANGUAGE}}`
- `tester.md` (`1.3.0`) — Test-Beschreibungen → `{{CODE_LANGUAGE}}`
- `requirements.md` (`1.3.0`) — REQUIREMENTS.md → `{{INTERNAL_DOCS_LANGUAGE}}`
- `validator.md` (`1.3.0`) — Berichte → `{{INTERNAL_DOCS_LANGUAGE}}`
- `sharkord-docker.md` (`1.2.0`) — Kommentare → `{{CODE_LANGUAGE}}`, Kommunikation → `{{COMMUNICATION_LANGUAGE}}`
- `sharkord-release.md` (`1.2.0`) — Release Notes → `{{DOCS_LANGUAGE}}`, Kommunikation → `{{COMMUNICATION_LANGUAGE}}`
- CLAUDE.md — Variablen-Tabelle um `CODE_LANGUAGE` + `INTERNAL_DOCS_LANGUAGE` erweitert

---

## [0.10.4] — 2026-04-03

### Changed

- Alle Agenten — `## Projektspezifische Erweiterung`-Block von 8 auf 1 Zeile komprimiert (kein Inhaltsverlust, ~84 Zeilen gespart)
- `tester.md` (`1.2.0`) — Don'ts-Sektion: Duplikate aus "Qualitätsprinzipien"-Abschnitt entfernt, durch Querverweis ersetzt
- `developer.md` (`1.2.0`) — "Sprach-Best-Practices": erklärender Absatz entfernt, Regel auf eine Zeile
- `orchestrator.md` (`1.3.0`) — Extension-Block komprimiert
- Alle anderen 1-generic Agenten (`1.2.0`) — Extension-Block komprimiert
- 2-platform Agenten (`1.1.0`) — Extension-Block komprimiert

---

## [0.10.3] — 2026-04-03

### Added

- **`{{COMMUNICATION_LANGUAGE}}`** — neue Variable in allen Agenten; steuert Sprache der Nutzer-Kommunikation
- **`{{DOCS_LANGUAGE}}`** — neue Variable in allen Agenten; steuert Sprache von Dokumentationsdateien
- **`{{PROJECT_GOAL}}`** — neue Variable im Projektkontext-Block aller Agenten (primäres Ziel)
- **`{{PROJECT_LANGUAGES}}`** — neue Variable im Projektkontext-Block aller Agenten
- **`{{AGENT_META_REPO}}`** — neue Variable in `meta-feedback.md`; ersetzt hardcodierten `Popoboxxo/agent-meta`
- `config.example.json` — alle neuen Variablen mit Defaults ergänzt

### Changed

- `tester.md` (`1.1.0`) — neuer Abschnitt "Qualitätsprinzipien: Keine Shortcuts": echte Assertions, realitätsnahe Testdaten (keine `"foo"`/`"test"`/`123`-Dummy-Daten), Warnung vor Tests die immer grün sind
- `developer.md` (`1.1.0`) — neuer Unterabschnitt "Sprach-Best-Practices": strikt Best Practices der verwendeten Sprache(n) befolgen
- `meta-feedback.md` (`1.1.0`) — `--repo Popoboxxo/agent-meta` durch `--repo {{AGENT_META_REPO}}` ersetzt
- `orchestrator.md` (`1.2.0`) — Sprachvariablen + Projektkontext erweitert
- Alle anderen 1-generic Agenten (`1.1.0`) — Sprachvariablen + Projektkontext erweitert
- CLAUDE.md — Variablen-Tabelle um neue Variablen ergänzt

---

## [0.10.2] — 2026-04-03

### Fixed

- `orchestrator.md` — version von `1.0.0` auf `1.1.0` hochgezogen (war bei 0.10.1 vergessen worden)

### Changed

- Release-Prozess in CLAUDE.md — Schritt 1 "Agenten-Versionen prüfen" explizit ergänzt; Regel: bei Unsicherheit Nutzer fragen

---

## [0.10.1] — 2026-04-03

### Added

- **Neuer Agent `ideation`** (`1-generic/ideation.md`) — Begleitet die frühe, unscharfe Phase bei neuen Projekten und Features: Ideen erkunden, Fragen stellen, Scope schärfen, externe Impulse geben, strukturierte Übergabe an den Requirements-Agenten
- **Workflow I** im Orchestrator — "Neue Idee / Vision erkunden" mit Ideation → Requirements-Kette
- **Workflow H** in CLAUDE.md — dokumentiert den neuen Ideation-Workflow

### Changed

- `orchestrator.md` — `ideation` in Agenten-Tabelle + Workflow I; bisheriger Workflow I (meta-feedback) → Workflow K
- CLAUDE.md — `ideation` in Agenten-Rollen-Tabellen, Namenstabelle und Abhängigkeits-Karte
- `sync.py` ROLE_MAP — `ideation` ergänzt

---

## [0.10.0] — 2026-04-03

### Added

- **Agent-Versionierung** — Jede Template-Datei trägt jetzt `version:` im Frontmatter
- `based-on:` in 2-platform Agenten — dokumentiert die Generic-Basis mit Version (z.B. `1-generic/docker.md@1.0.0`)
- `generated-from:` — wird von `sync.py` automatisch bei jedem Sync in generierte Agenten geschrieben
- `extract_frontmatter_field()` in `sync.py` — liest beliebige YAML-Felder aus Templates
- [howto/agent-versioning.md](howto/agent-versioning.md) — vollständige Dokumentation des Versioning-Konzepts

### Changed

- `build_frontmatter()` in `sync.py` — schreibt `generated-from:` ins generierte Frontmatter; `version` und `based-on` bleiben unverändert erhalten
- `sync_agents()` in `sync.py` — liest `version` aus Quell-Template und befüllt `generated-from` automatisch
- CLAUDE.md — neuer Abschnitt "Agent-Versionierung", Abhängigkeits-Tabelle um Versionshinweise erweitert
- Alle 1-generic Agenten starten mit `version: "1.0.0"`
- Alle 2-platform Agenten starten mit `version: "1.0.0"` und `based-on:`

### Fixed

- `update_extensions()` in `sync.py` — pre-existierender `updated += 1` Bug (nicht initialisierte Variable) entfernt

---

## [0.9.5] — 2026-04-03

### Breaking Changes

- **Variable renames** in `agent-meta.config.example.json`:
  - `SHARKORD_VERSION` → `PRIMARY_IMAGE_TAG`
  - `SHARKORD_URL` → part of `SYSTEM_URLS` (Markdown-Liste)
  - `SHARKORD_MIN_VERSION`, `SHARKORD_IMAGE` → removed (redundant)
  - `WEB_PORT` → `PRIMARY_PORT`
  - `MEDIASOUP_PORT` → part of `EXTRA_PORTS` (Markdown-Liste)
  - `KEY_DEPENDENCIES`, `TARGET_PLATFORM`, `PLATFORM_LAYER` → removed (redundant)
- **`sharkord-docker.md`** updated to use new variable names

### Added

- `SYSTEM_DEPENDENCIES` — Markdown-Liste aller Kern-Abhängigkeiten mit Versionen
- `SYSTEM_URLS` — Markdown-Liste aller relevanten System-URLs
- `EXTRA_PORTS` — Markdown-Liste weiterer Ports neben `PRIMARY_PORT`
- `config.example.json` in vier klare Sektionen gegliedert:
  - **Generisch** — für jedes Projekt
  - **Infrastruktur** — Docker, Ports, Container
  - **Plattform** — nur bei `platforms: ["sharkord"]`
  - **Projektspezifisch** — individuelle Werte pro Projekt
- `CLAUDE.md` — Variablen-Tabelle nach denselben vier Sektionen strukturiert

### Changed

- `sharkord-docker.md` — Platzhalter-Dokumentation aktualisiert, Port-Vorlage generalisiert

---

## [0.9.4] — 2026-04-03

### Added

- New agent role `meta-feedback` (`agents/1-generic/meta-feedback.md`):
  collects improvement suggestions for the agent-meta framework and creates
  GitHub Issues in the agent-meta repository
- Orchestrator Workflow I: "Feedback an agent-meta geben" — delegates to
  `meta-feedback`; orchestrator actively asks for feedback at session end
- `meta-feedback` added to `ROLE_MAP` in `sync.py`

### Changed

- `CLAUDE.md` — agent roles table and dependency map updated with `meta-feedback`
- `README.md` — agent roles table and supported platforms updated

---

## [0.9.3] — 2026-04-03

### Added

- Release process documented in `CLAUDE.md`: Semantic Versioning rules,
  step-by-step workflow, rule that README must reflect the new version
  before the tag commit

### Changed

- README version badge and Quick Start example now always reflect current
  version before tagging

---

## [0.9.1] — 2026-04-03

### Added

- README with VibeCoding experiment warning, architecture overview, quick start,
  extension system docs, upgrade instructions, and agent role reference

### Changed

- Orchestrator Workflow H2 now documents automatic platform layer selection:
  sync.py reads `"platforms": [...]` from config and picks the correct
  `2-platform/` agent automatically — no manual step required

---

## [0.9.0] — 2026-04-03

### Breaking Changes

- **Generic agent names** — agents in `.claude/agents/` no longer use a project
  prefix. Files are now named `developer.md`, `tester.md` etc. instead of
  `vwf-developer.md`. One project per workspace is the assumed model.
- **`project.prefix` is now used for extensions only**, not for agent filenames.

### Added

**Extension system** (`.claude/3-project/<prefix>-<role>-ext.md`)
- New `--create-ext <role|all>` — creates extension file with managed block +
  empty project section; never overwrites an existing file
- New `--update-ext` — updates the managed block in all existing extension files;
  project section is never touched
- Managed block (`<!-- agent-meta:managed-begin/end -->`) contains auto-generated
  context from config variables — updated on every `--update-ext`
- Meta-repo provides no extension templates — extensions are fully project-owned

**Extension-Hook in all agents**
- Every generated agent (1-generic + 2-platform) reads `.claude/3-project/<prefix>-<role>-ext.md`
  at startup if it exists — additively, without overriding the agent

**`howto/upgrade-guide.md`** — new: full upgrade workflow, `--update-ext` for
extensions, rollback, breaking-change handling, checklist

### Changed

- `config.example.json` — restored `prefix` field, removed `EXTRA_*_KNOWLEDGE`
  variables (replaced by extension system), added all missing variables
- `instantiate-project.md` — rewritten for sync.py workflow (submodule + script)
- `CLAUDE.md` — rewritten with 4 core principles, extension system docs,
  update-behavior table, decision tree

### Removed

- `EXTRA_ORCHESTRATOR/TESTER/DOCUMENTER/REQ_KNOWLEDGE` placeholders from
  1-generic agents (replaced by extension system)
- Copy-once logic for extension files

---

## [0.1.0] — 2026-04-01

Initial release of agent-meta.

### Added

**Three-layer agent architecture**
- `agents/1-generic/` — platform-independent agent roles: orchestrator, developer,
  tester, validator, requirements, documenter, release, docker
- `agents/2-platform/` — Sharkord-specific agents: sharkord-docker, sharkord-release,
  consolidating all knowledge from sharkord-vid-with-friends and sharkord-hero-introducer
- `agents/3-project/` — reserved for project-level overrides (rare)

**CLAUDE.md as single source of truth**
- Project context lives exclusively in the project's `CLAUDE.md`
- Agents read `CLAUDE.md` instead of carrying embedded context blocks
- Override hierarchy: generic ← platform ← project

**sync.py — project integration script**
- Generates `.claude/agents/*.md` from agent-meta sources
- Modes: `--init`, `--only-variables`, `--dry-run`
- Three-layer override logic with multi-platform support
- Auto-sets frontmatter (`name`, `description`) per project
- Writes `sync.log` with full summary and warnings for missing variables

**Supporting files**
- `agent-meta.config.example.json` — config template covering all known variables
- `howto/instantiate-project.md` — step-by-step setup guide
- `howto/CLAUDE.project-template.md` — project CLAUDE.md template
- `howto/sync-concept.md` — full sync concept and architecture decisions
- `howto/template-gap-analysis.md` — gap analysis vs. existing projects

### Supported platforms
- Sharkord Plugin SDK (`sharkord-docker.md`, `sharkord-release.md`)

### Known limitations
- `sync.py` requires Python 3.8+
- No automated tests for the sync script yet
- Project-level overrides (`3-project/`) are reserved but not yet exercised
