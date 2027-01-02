"""AC-01 harness: render output of every provider-matrix project is byte-identical.

For each provider registered in config/ai-providers.yaml a scratch project
(same single-provider config as tests/test_provider_matrix_sync.py) is synced,
and every generated file is hashed (SHA-256). The result is compared against
the committed manifest ``tests/fixtures/ac01-baseline/hashes.json``, which was
produced on the pre-feature ``main`` state.

Differences are only tolerated for paths matching ``AC01_EXCEPTIONS`` (the
AC-01 exception list (i)-(v) of SPEC-CONTEXT-PROFILES-2026-10-11, kept as data).

Host-local files are not part of the key set at all: ``settings.local.json`` is
written into a gitignored path in every real project and may legitimately embed
absolute host paths -- the machine-specific pytest basetemp in
``permissions.additionalDirectories`` (#1079). Its content is therefore not part
of the shipped render contract; pinning it would bake a username/temp path into
this manifest and drift on every other machine. The exclusion applies on both
sides (rendered key set and manifest), so a future rebaseline cannot re-pin it.

Regenerate the manifest (only for a justified rebaseline; ``--write`` is only
allowed on a clean, unmodified ``main`` state, rebaseline only with a documented
reason, Spec AC-01):
    python tests/test_ac01_render_identity.py --write

Rebaseline log (manifest is plain JSON, so reasons are kept here):
- Provider-isolation exceptions + private-path boundary (no issue,
  ``fix/provider-isolation-default-on``): new always-on rule ``agent-memory-boundary``,
  delivered through the file channel in the ``default`` preset (``embed: false``: the Codex
  32 KiB ``project_doc_max_bytes`` hard cap has no room for the body), and a shortened lazy
  rules pointer (``templates/context/partials/rules-lazy.md`` v1.1.0). Changed: every
  provider's entry/context file (lazy pointer), the native rule files and managed indexes of
  Continue/Copilot, the Claude rules managed index, and all
  ``generated-file-hashes.json``. No agent transcript, orchestrator artifact or golden
  topology file changed.
- Task 0e.2 (IC-28, AC-01 exception list ii/iii): new role ``meta-doctor`` (all provider
  artifacts, roster/enum/name_index rows in orchestrator, AGENTS.md, copilot-instructions,
  managed-file lists and generated-file-hashes) plus the ``agent-meta-manager`` 1.24.0
  ``doctor-findings-v1`` consumer section and ``handoff.input_contracts`` row in the
  orchestrator routing data. No other render changes.
- Review of package 0e (fix commit): meta-doctor allowlist reduced to the exact IC-23/AC-88 forms, wording
  without "read-only", manager ``input_contracts`` reduced to ``doctor-findings-v1`` (no ``task-spec-v1``).
  Affects only the meta-doctor artifacts, the orchestrator routing data and managed-file hashes.
- Task 1.35 (Q9, IC-15 Nr. 14): ``template-auditor`` loses its ``routing_patterns`` (name_only role
  without keyword rule). Rebaselined only the per-provider orchestrator artifact (its keyword
  routing data / intent rows) and the matching managed-file hashes; no other artifact changed.
- Task 1.05 (IC-18 no. 18, user decision): meta-doctor (new in 0e, unreleased): the NEXT
  conditional ``ROLE_META_FEEDBACK_ACTIVE`` is true in the default (meta-feedback is in the
  ActiveSet) now that ``active_set_variables`` reaches ``build_variables``. Only the
  meta-doctor artifacts of all providers and the dependent generated-file-hashes change; the
  exception regex now also covers two-suffix names (``meta-doctor.agent.md``).
- Task 1.07 (IC-31 EN/DE twin PR, AC-72 exception): the German "Pflicht-Abschluss-Summary" twin of the
  closing summary in 19 templates is unified on the English ``{{CLOSING_SUMMARY_BLOCK}}`` text (patch
  version bump each; ``agent-meta-mammouth-expert`` 1.2.3 re-pinned to ``mammouth-expert@1.6.2``). Of the
  19 roles only ``mammouth-expert`` is active in the provider matrix, so only its per-provider artifact
  (8 providers + ``.agent`` file) and the matching managed-file hashes (9 x ``generated-file-hashes.json``)
  changed - 18 of 1102 hashes. The other 18 roles (knowledge-*, se-*) are not rendered in the matrix.
- Task 1.10 (IC-18 no. 2, user decision ADR-10/Q18: the pipeline drop applies in the DEFAULT too): in the
  default project the ``validator`` and ``developer_tiers`` gates are off, so ``concept-driven-dev`` and
  ``feature-lifecycle`` (``validator``) and ``refactor`` (``senior-developer``) are no longer rendered. Changed
  only: the per-provider orchestrator artifact (9; match table, section 2a detail blocks, ``routing.pipelines``),
  the 3 ``pipeline-details/*.md`` files plus the ``.agent-meta-managed`` index per provider, and the matching
  ``generated-file-hashes.json`` (27 + 9 + 9 + 9 = 54 of 1102 entries; 1075 remain, 27 files vanished). No other
  hash changed.
- Task 1.13 (IC-18 no. 5, AC-48: the default has ``developer_tiers`` off): orchestrator section 3/4 and the
  task-size table name ``developer`` instead of the junior/senior/principal chain, developer's
  ``RECOMMENDED_TIER`` line and the planner step mapping drop ``senior-developer``; minor version bumps
  (orchestrator 8.5.0, developer 4.8.0, planner 1.6.0). Changed: orchestrator, developer, planner per provider
  and generated-file-hashes (4 x 9 = 36 of 1075 entries).
- Task 1.14 (IC-18 no. 6): ``ANTI_RECURSION_BLOCK`` names only reference roles of
  ``role-defaults.yaml: anti_recursion.reference_roles`` that are in the ActiveSet; the default drops
  ``/validator`` (gate off). Changed: orchestrator, developer per provider and generated-file-hashes
  (3 x 9 = 27 of 1075 entries). No template version bump (template source unchanged).
- Task 1.16 (IC-18 no. 8): orchestrator persona/section 11 follow ``ROLE_META_FEEDBACK_ACTIVE`` and the
  AI review roles, SE-mode prose needs ``SE_ENABLED`` (off in the default), ``se-critic`` and
  ``effort-estimator`` only when active, and the static prose names only rendered pipelines (the default
  drops ``concept-driven-dev``/``feature-lifecycle`` mentions, closing the PR C interim). Changed:
  orchestrator per provider + generated-file-hashes (2 x 9 = 18 of 1075 entries).
- Task 1.19 (IC-18 no. 11 / IC-30 triage, AC-71): dispatch/NEXT lines in worker templates are gated on
  their target role (``ROLE_*_ACTIVE``); patch bumps of the triaged templates. In the default only the
  inactive targets disappear (documenter KE route, bug-feature-analyzer ``se-critic``/``se-interface-mgr``
  rows, concept-reviewer ``se-critic`` and developer ``validator`` arrows); the rest is the version bump.
  Changed: 29 agent artifacts per provider (accessibility-specialist ... test-executor, see CHANGELOG) +
  generated-file-hashes (30 x 9 = 270 of 1075 entries).
- Task 1.21 (IC-15 no. 1, F-05): the shared AGENTS.md block is derived from the ACTIVE sharers only.
  Single-provider projects no longer join the path fields of all six catalog sharers with "bzw."
  (agents dir, pending-tasks file, skills dir) and the header banner no longer names inactive sharers.
  Changed: AGENTS.md of the six AGENTS.md providers (6 of 1075 entries). No other hash changed.
- Task 1.22 (IC-15 no. 2, AC-14 path part): Copilot's ``skills_dir`` moves from the never-read
  ``.github/copilot/skills`` to ``.github/skills``. In the default preset no rule is lazy, so only the
  rendered ``SKILLS_DIR`` path changes: Copilot ``agent-meta-manager``, ``mcp-guardrails``,
  ``use-lazy-rules`` and its ``generated-file-hashes.json`` (4 of 1075 entries).
- Task 1.23 (IC-15 no. 9, AC-19): Codex and Mammouth no longer write their unread rules directories
  (project-root ``rules/``, ``.mammouth/rules/``; rules stay embedded in AGENTS.md); Claude gets
  ``CLAUDE.local.md`` (read by Claude Code) instead of ``CLAUDE.personal.md``. Removed: 2 x 22 rules-dir
  files (19 rules + 3 managed indexes) and ``Claude/CLAUDE.personal.md``; added ``Claude/CLAUDE.local.md``;
  changed: Claude ``.gitignore`` (``CLAUDE.local.md`` entry) and the Codex/Mammouth
  ``generated-file-hashes.json`` (49 entries; 1075 -> 1031). AGENTS.md is unchanged.
- Task 1.33 (IC-15 no. 12, F-16): the AGENTS.md header banner lists the active providers by context file
  (``> **AI ROUTING:** Codex -> AGENTS.md``) instead of the hard-wired ``Opencode->AGENTS.md | Gemini->
  AGENTS.md``; lazy-skill tables list only skills the sync writes for the provider - the default preset has
  none, so ``use-lazy-rules`` is no longer rendered. Changed: 6 x AGENTS.md (banner, embedded table gone),
  removed 4 x ``use-lazy-rules.md`` (Claude, Continue, Gemini, Copilot rules dirs), changed their 4
  ``.agent-meta-managed`` indexes and 4 ``generated-file-hashes.json`` (18 entries; 1031 -> 1027).
- Task 1.25 (IC-15 no. 4, F-04/F-09): Codex gets a ``.codex/config.toml`` with a managed
  ``[agents] max_depth`` table (new artifact) and its ``spawn_agent`` delegation syntax uses the real
  ``agent_type``/``message`` parameters instead of ``agent``/``task`` (config/delegation-syntax.yaml).
  Changed: ``Codex/.codex/config.toml`` (added), ``Codex/.codex/agents/orchestrator.toml``, the 4
  ``Codex/.codex/pipeline-details/*.md`` and ``Codex/.meta-config/generated-file-hashes.json``
  (7 of 1028 entries). No other provider's render changed.
- Task 1.26 (IC-15 no. 5, F-10): the KimiCode ``agent-transform`` maps ``TodoWrite``->``TodoList`` and
  renames ``hint``->``whenToUse`` on every Kimi agent, and the orchestrator gains the Kimi ``subagents:``
  allow-list (``ActiveSet.routable``) plus the ``native_agent_tools`` fan-out tool ``AgentSwarm``.
  Changed: all 62 ``KimiCode/.kimi-code/agents/*.md`` and the KimiCode
  ``.meta-config/generated-file-hashes.json`` (63 of 1028 hashes). No other provider's render changed.
- Task 1.27 (IC-15 no. 6, F-11): the Mammouth ``agent-transform`` switches to ``frontmatter-mechanism:
  opencode-native`` (Mammouth is an OpenCode fork), so every Mammouth agent emits a lowercase
  ``permission`` map (incl. ``task``/``todowrite``) and a set ``mode`` instead of the inert Claude-cased
  ``tools:`` object, plus a ``subagent_depth`` from the ``required_depth`` capability (``inject-subagent-depth``).
  Changed: all 62 ``Mammouth/.mammouth/agents/*.md`` and the Mammouth
  ``.meta-config/generated-file-hashes.json`` (63 of 1028 hashes). No other provider's render changed.
- Task 1.28 (IC-15 Nr. 8, F-08/F-07): Gemini no longer writes its unread ``.gemini/rules`` directory
  (rules stay embedded in AGENTS.md) and ``.gemini/settings.json`` gains ``context.fileName=AGENTS.md``
  so Gemini CLI actually reads the shared core. Removed: the 21 ``Gemini/.gemini/rules`` files
  (18 rules + 3 managed indexes); changed: ``Gemini/.gemini/settings.json`` and the Gemini
  ``.meta-config/generated-file-hashes.json`` (23 of 1028 entries; 1028 -> 1007). AGENTS.md and no
  other provider's render changed.
- Task 1.29 (IC-15 Nr. 3, AC-14 / F-13): Copilot rule files gain the mandatory ``.instructions.md``
  suffix plus ``applyTo``/``description`` frontmatter, and every Copilot agent frontmatter ``name:``
  drops the leaked extension (``orchestrator.agent`` -> ``orchestrator``). Changed/reassigned: 18
  ``Copilot/.github/instructions/*.md`` removed + 18 ``*.instructions.md`` added, all 63
  ``Copilot/.github/agents/*.agent.md`` names, the ``.github/instructions/.agent-meta-managed`` index
  and the Copilot ``.meta-config/generated-file-hashes.json`` (101 of 1007 entries; Copilot-only,
  0 non-Copilot drift; ``meta-doctor.agent.md`` is covered by the existing AC-01 exception). No other
  provider's render changed.
- Task 1.31 (IC-15 Nr. 10, AC-10 / F-14): Continue rule files gain
  ``alwaysApply: false`` + ``description`` frontmatter (driven by the
  ``rules-always-apply`` capability; before, the frontmatter was only emitted
  when the rules-preset opted in, so the default preset shipped 18,591 B of
  rules always active - 28 % of the local template window, study §3.8) and
  ``.continue/rules/project-context.md`` no longer ships unresolved
  ``{{PLATFORM}}``/``{{BUILD_COMMAND}}``/``{{RUNTIME}}``/``{{TEST_COMMAND}}``
  lines. Changed: 19 ``Continue/.continue/rules/*.md`` plus
  ``project-context.md`` and the Continue ``.meta-config/generated-file-hashes.json``
  (20 of 1007 entries; Continue-only, 0 non-Continue drift).
- Task 1.32 (IC-15 Nr. 11, AC-20 / F-15): the Agent Directory / ``AGENT_DELEGATION_TABLE``
  is now one valid Markdown table - the ``agents-table`` partial no longer emits blank
  lines between rows (full mode) and the orchestrator no longer repeats a second header
  above the partial-provided ``| Agent | Core Capabilities |`` header (orchestrator
  8.5.0 -> 8.5.1). Changed: the orchestrator artifact of all 9 providers, the 6
  ``AGENTS.md`` files (Agent Directory rows lose the blank-line separation) and the 9
  ``generated-file-hashes.json`` (24 of 1007 entries). No other artifact changed.
- Task 1.38 (IC-15 Nr. 17, AC-51): the reflection overrides now come from the CONSUMER
  config instead of agent-meta's own tracked ``.meta-config/project.yaml``, so the three
  active ``{{MAX_ITERATIONS}}`` roles (``control-framework-assessor``,
  ``fraud-risk-assessor``, ``risk-based-audit-planner``) render the framework value ``3``
  instead of agent-meta's leaked override ``5``. Changed: those 3 artifacts per provider
  (9 providers) plus the 9 ``generated-file-hashes.json`` (36 of 1007 entries; 0 unrelated drift).
- Task 1.40 (IC-15 Nr. 21, AC-10 / F-32): a provider declaring
  ``read_only_enforcement: sandbox`` (Codex) plus the ``read-only-extra-fields`` override
  map now emits ``sandbox_mode: read-only`` for roles whose template tool list carries
  neither ``Write`` nor ``Edit`` (previously the pauschale ``workspace-write``). Changed: the
  21 read-only ``Codex/.codex/agents/*.toml`` roles plus the Codex
  ``.meta-config/generated-file-hashes.json`` (22 of 1007 entries; Codex-only, 0 non-Codex
  drift; ``meta-doctor.toml`` is covered by the existing AC-01 exception).
- Task 1.42 (IC-15 Nr. 23, AC-73): provider literals are removed from the generic
  templates. ``agent-meta-manager``/``agent-meta-scout``/``prompt-governor`` use the
  ``{{CONTEXT_FILE}}`` placeholder, ``agent-meta-manager``/``release`` wrap their
  provider-specific snippets in ``> **Example (provider-specific):**`` blocks, and
  ``mammouth-expert`` is split into a provider-neutral ``1-generic`` base plus a
  standalone ``2-platform/agent-meta-mammouth-expert.md`` (based on
  ``provider-expert``, both 2.0.0). Changed: 5 agent artifacts per provider (9
  providers = 45), 9 ``generated-file-hashes.json`` and 1
  ``Copilot/.github/copilot-instructions.md`` — 55 of 1007 hashes; 0 added/removed.
  ``knowledge-migrator`` is not rendered in the matrix. No other artifact changed.
- Task 11 (2b.2, IC-05, AC-23): the orchestrator template §2a, §9 and the ``<context>``
  agent table are wrapped in ``{{#if CONTEXT_PROFILE_COMPACT}}…{{else}}…{{/if}}`` (minor
  bump 8.5.1 -> 8.6.0). The ``{{else}}`` branch is the unchanged text, so without the
  ``context-profile`` opt-in every render only differs by the version bump in the
  orchestrator artifact. Changed: the 9 per-provider orchestrator artifacts
  (``orchestrator.md``/``.toml``/``.agent.md``) plus the 9
  ``generated-file-hashes.json`` (18 of 1003 hashes; 0 added/removed). No other
  artifact changed.
- C2/C3/IC-05 roster gating (SPEC-CONTEXT-PROFILES-2026-10-11): the compact agent roster in
  both emitters (orchestrator ``<context>`` names line and the shared-file ``agents-list-compact``)
  is gated on the per-provider ``roster_in_harness`` capability (IC-09). The orchestrator template
  is bumped 8.6.0 -> 8.7.0; the ``{{else}}`` (full) branch is unchanged, so without the
  ``context-profile`` opt-in every render only differs by that version bump. Changed: the 9
  per-provider orchestrator artifacts (``orchestrator.md``/``.toml``/``.agent.md``) plus the 9
  ``generated-file-hashes.json`` (18 hashes; 0 added/removed). No other artifact changed.
- Task 28 (2e.2, IC-28/AC-23/AC-59): new role ``meta-optimizer`` registration: per-provider role
  artifacts, roster/name_index/enum rows in the orchestrator, AGENTS.md/context-file rows,
  managed-file lists and ``generated-file-hashes.json``. The exception regex is extended to
  ``.*/meta-optimizer\\.(md|toml|agent\\.md)$`` so the Copilot two-suffix form
  (``meta-optimizer.agent.md``) is covered. No other render changed.
- Task 29 (2e.3, IC-27/AC-59): ``agent-meta-manager`` gains ``handoff.input_contracts +=
  config-patch-proposal-v1`` -> one additional ``input_contracts`` routing row in the orchestrator
  routing data. Changed: the 9 per-provider orchestrator artifacts plus the 9
  ``generated-file-hashes.json`` (18 of 1012 hashes; 0 added/removed). No other render changed.
- Task 30 (2e.4, IC-27/AC-59/AC-90/AC-91): the ``agent-meta-manager`` template gains the new
  section ``## 10c. Optimizer-Vorschläge anwenden (Advisory Mode)`` (the three steps
  Analyse/Vorschau/Anwendung of IC-27 Rev. 3.1) and a minor version bump ``1.24.1 -> 1.25.0``
  (new optional section, convention: minor). The section is prose plus three bash invocations,
  so it only changes the rendered ``agent-meta-manager`` artifact of each provider and the
  managed-file hash of that file. Changed: the 9 per-provider ``agent-meta-manager`` artifacts
  (``Claude/.claude/agents/agent-meta-manager.md``, ``Codex/.codex/agents/agent-meta-manager.toml``,
  ``Continue/.continue/agents/agent-meta-manager.md``,
  ``Copilot/.github/agents/agent-meta-manager.agent.md``,
  ``Gemini/.gemini/agents/agent-meta-manager.md``,
  ``KimiCode/.kimi-code/agents/agent-meta-manager.md``,
  ``Mammouth/.mammouth/agents/agent-meta-manager.md``,
  ``Opencode/.opencode/agents/agent-meta-manager.md``,
  ``ZCode/.zcode/agents/agent-meta-manager.md``) plus the 9
  ``generated-file-hashes.json`` (18 of 1012 hashes; 0 added/removed). No other render changed;
  ``AC01_EXCEPTIONS`` is NOT extended — the exception list stays limited to the new role
  artifacts ``meta-doctor``/``meta-optimizer`` (Spec AC-01 iv/v).
- Task 30 fix round (2e.4, review findings): three *text* corrections inside the new
  ``## 10c.`` section of the ``agent-meta-manager`` template (the scoped "no manual edit"
  rule, the release/approval wording, the ``preview.json`` payload sentence). The rendered
  section keeps its line count (36 lines) and the template version pin stays ``1.25.0``
  (the section was not yet released), so the *set* of affected paths is unchanged: again
  exactly the 9 per-provider ``agent-meta-manager`` artifacts plus the 9
  ``generated-file-hashes.json`` (18 of 1012 hashes; 0 added/removed).
- Task 30 polish round (2e.4, review findings): one further *text* correction inside the
  same §10c section -- the "no manual edit" rule now names §13 as well
  ("§3/§5/§8" -> "§3/§5/§8/§13 (confirmation, schema check, re-sync, SE cascade)"), because
  §13 (SE cascade) is a documented ``project.yaml`` change path next to §3/§5/§8. The
  rendered section keeps its line count (36 lines) and the template version pin stays
  ``1.25.0`` (the section was not yet released), so the *set* of affected paths is
  unchanged: again exactly the 9 per-provider ``agent-meta-manager`` artifacts plus the 9
  ``generated-file-hashes.json`` (18 of 1012 hashes; 0 added/removed).
- Task 31 (2e.5, IC-27 Rev. 3.1 step 4 / AC-90 / AC-23): the orchestrator template gains the
  common-body section ``## 3a. Optimizer proposals — mandatory preview gate`` (show
  ``preview.json`` to the user via ``main_chat``, obtain the explicit confirmation, only then
  instruct ``agent-meta-manager`` with ``--preview``; verbatim relayed-ID rule; no Bash for
  orchestrator/``meta-optimizer``) and a minor version bump ``8.7.0 -> 8.8.0``. The section
  is outside every ``CONTEXT_PROFILE_COMPACT`` conditional, so both profiles carry it; the
  default (``full``) render therefore differs only by that section plus the version pin.
  Changed: the 9 per-provider orchestrator artifacts (``orchestrator.md``/``.toml``/
  ``.agent.md``) plus the 9 ``generated-file-hashes.json`` (18 of 1012 hashes; 0
  added/removed). No other render changed; ``AC01_EXCEPTIONS`` is NOT extended. Incidental
  rebaseline: ``tests/fixtures/compact-golden/orchestrator.md`` (owner of the compact
  render, unchanged by this task's scope) is updated because the compact golden also
  carries the template version and the common-body section.
- Task 32 (CI fix, AC-49): §3a is wrapped in ``ROLE_AGENT_META_MANAGER_ACTIVE`` +
  ``ROLE_META_OPTIMIZER_ACTIVE`` (template ``8.8.0 -> 8.8.1``). The AC-01 matrix keeps
  every role active, so the section stays and the render differs only by the version pin.
  Changed: the 9 per-provider orchestrator artifacts plus the 9 ``generated-file-hashes.json``
  (18 of 1012 hashes; 0 added/removed). No other render changed; ``AC01_EXCEPTIONS`` is NOT
  extended. The default (repo) render drops the section because the repo whitelist has no
  ``meta-optimizer``; that fixture is the slimming/compact golden, rebaselined with the same
  reason in ``tests/test_template_slimming_equivalence.py``.
- Release 2.0.0-beta.2 (VERSION bump 2.0.0-beta.1 -> 2.0.0-beta.2): only version strings in the
  rendered entry files, agent headers and the dependent sidecars changed (91 of 1012 hashes;
  project.yaml, ``generated-file-hashes.json`` and ``context-hashes.json`` follow the version
  they embed). No substantive render change; ``AC01_EXCEPTIONS`` is NOT extended.
- Release 2.0.0-beta.3 (VERSION bump 2.0.0-beta.2 -> 2.0.0-beta.3): only version strings in the
  rendered entry files, agent headers and the dependent sidecars changed (82 of 1013 hashes;
  0 added/removed; project.yaml, ``generated-file-hashes.json`` and ``context-hashes.json``
  follow the version they embed). No substantive render change; ``AC01_EXCEPTIONS`` is NOT
  extended. The two embedded fixture-tree digests in ``tests/test_opencode_v2_surface.py``
  were re-pinned to the rebaselined trees (``ac01-baseline``, ``compact-golden``);
  ``slimming-golden`` stayed unchanged.
- Release 2.0.0-beta.4 (VERSION bump 2.0.0-beta.3 -> 2.0.0-beta.4): only version strings in the
  rendered entry files, agent headers and the dependent sidecars changed (82 of 1085 hashes;
  0 added/removed; project.yaml, ``generated-file-hashes.json`` and ``context-hashes.json``
  follow the version they embed). No substantive render change; ``AC01_EXCEPTIONS`` is NOT
  extended. The two embedded fixture-tree digests in ``tests/test_opencode_v2_surface.py``
  were re-pinned to the rebaselined trees (``ac01-baseline``, ``compact-golden``);
  ``slimming-golden`` stayed unchanged.
- Release 2.0.0-beta.5 (VERSION bump 2.0.0-beta.4 -> 2.0.0-beta.5): only version strings in the
  rendered entry files, agent headers and the dependent sidecars changed (82 of 1085 hashes;
  0 added/removed; project.yaml, ``generated-file-hashes.json`` and ``context-hashes.json``
  follow the version they embed). No substantive render change; ``AC01_EXCEPTIONS`` is NOT
  extended. The two embedded fixture-tree digests in ``tests/test_opencode_v2_surface.py``
  were re-pinned to the rebaselined trees (``ac01-baseline``, ``compact-golden``);
  ``slimming-golden`` stayed unchanged. `--write` was a version-only no-op apart from those.
- Release 2.0.0-beta.6 (VERSION bump 2.0.0-beta.5 -> 2.0.0-beta.6): only version strings in the
  rendered entry files, agent headers and the dependent sidecars changed (82 of 1085 hashes;
  0 added/removed; the seven role templates that embed ``AGENT_META_VERSION``, the nine copied
  ``project.yaml`` files whose ``agent-meta-version`` pin the sync does not rewrite but only
  cross-checks against the checkout ``VERSION`` (warning on divergence, #1390), the entry files and
  ``context-hashes.json``; ``generated-file-hashes.json`` follows the version it embeds).
  No substantive render change; ``AC01_EXCEPTIONS`` is NOT extended. The manifest was patched
  **per entry** (82 single-line replacements, 1003 lines untouched) — not via ``--write`` —
  after recomputing every digest with the harness's own ``_hash_file``. The two embedded
  fixture-tree digests in ``tests/test_opencode_v2_surface.py`` were re-pinned to the
  rebaselined trees (``ac01-baseline``, ``compact-golden``); ``slimming-golden`` stayed
  unchanged.
- Release 2.0.0-beta.7 (VERSION bump 2.0.0-beta.6 -> 2.0.0-beta.7): only version strings in the
  rendered entry files, agent headers and the dependent sidecars changed (82 of 1099 hashes;
  0 added/removed; the seven role templates that embed ``AGENT_META_VERSION``, the nine copied
  ``project.yaml`` files whose ``agent-meta-version`` pin the sync cross-checks against the checkout
  ``VERSION`` instead of rewriting it (warning on divergence, #1390), the entry files and
  ``context-hashes.json``; ``generated-file-hashes.json`` follows the version it embeds).
  No substantive render change; ``AC01_EXCEPTIONS`` is NOT extended. The manifest was patched
  **per entry** (82 single-line replacements, 1019 lines untouched) — not via ``--write`` —
  after recomputing every digest with the harness's own ``_hash_file``. The two embedded
  fixture-tree digests in ``tests/test_opencode_v2_surface.py`` were re-pinned to the
  rebaselined trees (``ac01-baseline``, ``compact-golden``); ``slimming-golden`` stayed
  unchanged.
- Release 2.0.0-beta.8 (VERSION bump 2.0.0-beta.7 -> 2.0.0-beta.8): only version strings in the
  rendered entry files, agent headers and the dependent sidecars changed (82 of 1096 hashes;
  0 added/removed; same key classes as beta.7). No substantive render change;
  ``AC01_EXCEPTIONS`` is NOT extended. Manifest regenerated with ``--write`` on the release
  branch (diff verified: identical key set, exactly the 82 version-bearing entries changed).
  The two embedded fixture-tree digests in ``tests/test_opencode_v2_surface.py`` were re-pinned
  (``ac01-baseline``, ``compact-golden``); ``slimming-golden`` unchanged.
- PR #1003 (user decision: model data never flows into AC-01): the hash is now model
  independent. ``_hash_file`` replaces every column-0 ``model:``/``model =`` frontmatter
  line with ``model: <MODEL>`` and reduces ``generated-file-hashes.json`` to its managed-path
  set (its values only hash files compared on their own). Pure ``model-tiers``/
  ``tier-presets`` changes therefore no longer need a rebaseline
  (``test_ac01_hash_ignores_model_id`` pins this). Same fix round: the reproducible
  ``AGENT_META_DATE`` (CHANGELOG release date, #752) is normalized to ``<DATE>`` as well; the
  previous manifest was written on release day, where it matched ``date.today()`` by chance,
  so the harness drifted on every later day. One-time rebaseline: the agent artifacts of the
  8 providers that emit a ``model`` line (Copilot emits none; only its ``prompt-governor``
  changed, whose body has a static ``model: <model ID if declared>`` example line) plus every
  ``generated-file-hashes.json`` (522 of 1012 hashes; 0 added/removed); no other hash changed.
- Task 11 (#1006, OQ-8 amendment A2): Opencode entry point on v1 — orchestrator ``mode: primary``,
  ``default_agent`` written by the managed merge, new ``agent-meta-state.json`` (``default-agent``
  namespace). Changed: ``Opencode/.opencode/agents/orchestrator.md``, ``Opencode/opencode.json``;
  added: ``Opencode/.opencode/agent-meta-state.json`` (2 changed, 1 added). ``AC01_EXCEPTIONS`` is
  NOT extended; Mammouth and all other providers unchanged.
- Task 16 (SPEC-tmp-sink-injection, AC-19): rebaseline after the tmp-sink injection. The rendered
  agent text of 11 roles changed: ``ai-security-guardian``, ``app-lifecycle-governor``,
  ``code-reviewer``, ``developer``, ``devops-engineer``, ``docker``, ``e2e-tester``,
  ``prompt-governor``, ``security-auditor``, ``test-executor`` and ``tester`` (all 9 providers,
  99 artifacts = 11 x 9) — every diff is one of: the auditor report path / log destination moving
  from a system-temp literal to ``.tmp`` (``{{TMP_SINK_PATH}}``), the ``--basetemp="…"`` shape of
  ``TEST_COMMANDS`` replacing ``--basetemp=/tmp/$USER/...``, the ``.tmp/runs/`` scratch prose, or
  the template version pin that Task 4/6 bumped. ``validator`` is gated off in the matrix config,
  so its template change produces no matrix artifact. Plus the three hook scripts whose runtime
  changed with the sink (``Claude/.claude/hooks/repo-containment-impl.sh`` and the two Gemini
  ``.agents/hooks/*.sh``). 102 of 1013 hashes; 0 added/removed; ``generated-file-hashes.json`` is
  unchanged because no managed path appeared or vanished. ``AC01_EXCEPTIONS`` is NOT extended.

- Literature round 2, eight new review roles (PR #1015, IC-28): `memory-architect`, `context-engineer`,
  `red-team-agent`, `secrets-manager`, `chaos-engineer`, `reproducible-builds-engineer`,
  `ux-researcher`, `privacy-compliance-officer` add eight agent artifacts per provider, eight roster
  rows, eight agent-table rows in the entry files (+864 B, Copilot +1,430 B) and eight orchestrator/
  name-index rows, plus the managed-file lists and `generated-file-hashes.json`. The manifest grows
  1012 -> 1085 hashes (the new per-provider agent artifacts and managed-file lists); 106 existing hashes
  changed. No existing role body changed.

- Literature round 2 follow-up (AC-23 / AC-49): `chaos-engineer`, `reproducible-builds-engineer` and
  `ux-researcher` lose bare role arrows (prose handoffs instead; patch bumps `1.0.0 -> 1.0.1`). Rebaseline
  also absorbs the post-merge tmp-sink drift (`f9e3f3e5`) that the branch merge left unrebaselined: the hook
  script, `context-hashes.json`, `project.yaml` and the entry/agent artifacts of every provider. 220 of 1085
  hashes changed; 0 added/removed. No role artifacts were added or removed.
- Literature round 2 follow-up, dangling dispatch: the `se-test-engineer` row in `chaos-engineer` and the
  `se-validator` row in `reproducible-builds-engineer` are gated on their target role (`1.0.1 -> 1.0.2`).
  The AC-01 matrix has every role active, so only those two artifacts per provider change (2 x 9 = 18 of
  1085 hashes; 0 added/removed).
- Rebaseline verification after the literature-round-2 fix series A-F (2026-10-26): a full re-render of the
  provider matrix measured **0 of 1085 hashes changed**; `--write` was a byte-identical no-op. The fixes were
  already covered by the two rebaselines above - D absorbed A's rendered-table change (name-only rows leave
  the entry-file/orchestrator tables) together with the post-merge tmp-sink drift, E rebaselined its own gated
  dispatch rows; C/D were part of D's rebaseline; B (routing eval catalog) and F (standalone README export)
  are not part of the matrix render. No hash was absorbed silently and no exception was added.

- Literature round 2, evidence gates (PR #1013): eight role templates (`git`, `security-auditor`,
  `database-reviewer`, `tester`, `accessibility-specialist`, `se-senior-developer`,
  `performance-optimizer`, `incident-responder`) each gained one literature-anchored rule. Rebaselined:
  the agent artifact of those roles across all providers plus the affected
  `.meta-config/generated-file-hashes.json` (roster/always-loaded +7,228 B, orchestrator +1,258 B).
  No routing, enum or name-index change — the roles were already registered.

- Merge of main (bb92039f, #1013 evidence gates) into the literature-round-2 branch (PR #1015 +
  follow-up series A-F; 2026-10-26): the two independently rebaselined baselines were combined by
  re-rendering the merged tree. Drift before `--write` was exactly the 63 per-provider hashes of the
  seven matrix-active #1013 roles (`git`, `security-auditor`, `database-reviewer`, `tester`,
  `accessibility-specialist`, `performance-optimizer`, `incident-responder`; `se-senior-developer` is
  gated off in the matrix), i.e. 7 x 9 = 63 of 1085 hashes; 0 added/removed. #1015's eight new roles
  and the A-F follow-ups were already in the branch baseline, so the merged manifest is the union of
  both sources with no silently absorbed hash and no exception added. The fixture-tree digests in
  `tests/test_opencode_v2_surface.py` were re-verified against the regenerated `ac01-baseline` and
  `slimming-golden` trees; `compact-golden` is unchanged.

- Issue #1027 (AGENTS.md footer notes, 2026-10-26): the fix preserves ``## Eigene Notizen`` in the
  AGENTS.md footer and removes it from the static drift signature, so the
  ``context-hashes.json`` values of the six AGENTS.md providers (Codex, Gemini, KimiCode,
  Mammouth, Opencode, ZCode) move; in addition the extended ``update-meta`` recovery
  documentation changes the 7 provider-specific command renders (Claude ``.claude/commands``,
  Continue ``.continue/prompts``, Copilot ``.github/prompts``, Gemini ``.gemini/commands``,
  Mammouth ``.mammouth/commands``, Opencode ``.opencode/commands``, ZCode ``.zcode/commands``).
  Changed: 13 of 1085 hashes (7 command artifacts + 6 ``context-hashes.json``); 0 added/removed
  paths. No agent or rule template touched and no golden (``slimming-golden``/``compact-golden``)
  touched; ``AC01_EXCEPTIONS`` is NOT extended (no blanket pattern, no widened regex).

- Issue #1033 (``dod-push-check`` 2.1.6 de-duplicated branch list, 2026-10-27): the hook template edit
  changes the rendered hook, so exactly one hash moved and was rebaselined:
  ``Claude/.claude/hooks/dod-push-check.sh`` (``3f53fa17…`` -> ``f9823b65…``, 1 of 1085 hashes).
  Only Claude renders the hook - no other provider artifact, ``AGENTS.md`` or ``context-hashes.json``
  changed, and no golden (``slimming-golden``/``compact-golden``) was touched.
  ``AC01_EXCEPTIONS`` is NOT extended.

- Welle 2 (#949/#951/#953/#954; ``dod-push-check`` 2.1.7, ``hook_common.sh`` 1.1.0, 2026-10-27): the
  hardened git-push flag/short-cluster walk and the shared protected-branch helper change two rendered
  hook files. Affected: ``Claude/.claude/hooks/dod-push-check.sh`` (2.1.6 -> 2.1.7),
  ``Claude/.claude/hooks/lib/hook_common.sh`` and ``Gemini/.agents/hooks/lib/hook_common.sh`` (-> 1.1.0).
  Pending sync, hashes land with the sync run. Only Claude renders ``dod-push-check`` and only
  Claude/Gemini render the hook lib - no other provider artifact, ``AGENTS.md`` or
  ``context-hashes.json`` changes, and no golden (``slimming-golden``/``compact-golden``) is touched.
  ``AC01_EXCEPTIONS`` is NOT extended.

- Hook hardening rebaseline after the sync write run (2026-10-28, ``fix/bug-session-2026-10-27``):
  completes the "Welle 2" entry above and absorbs the remaining hook edits of the series
  (``hook_common.sh`` 1.2.0, ``orchestrator-guard-impl.sh`` 1.8.0, ``repo-containment-impl.sh``
  1.3.0, ``repo-containment.sh`` 1.1.0, ``antigravity-json-adapter.sh`` comment). A full re-render
  of the provider matrix measured **10 of 1085 hashes changed; 0 added/removed**: the 5 Claude
  hook renders (``dod-push-check.sh``, ``lib/hook_common.sh``, ``orchestrator-guard-impl.sh``,
  ``repo-containment-impl.sh``, ``repo-containment.sh``) and the 5 Gemini ``.agents/hooks``
  counterparts (``antigravity-json-adapter.sh``, ``lib/hook_common.sh``, ``orchestrator-guard-impl.sh``,
  ``repo-containment-impl.sh``, ``repo-containment.sh``). Only Claude renders ``dod-push-check`` and
  only Gemini renders ``antigravity-json-adapter``, hence 5+5 rather than 6+6. No agent/rule artifact,
  ``AGENTS.md``, ``context-hashes.json`` or golden (``slimming-golden``/``compact-golden``) changed.
  The manifest was patched **per entry** (10 single-line replacements, 1077 lines untouched) — not
  via ``--write`` — and every new digest was independently recomputed from the rendered file bytes
  before being written. The repo's own ``.meta-config/generated-file-hashes.json`` was refreshed by
  the sync's post-write capture stage (same 10 entries); it was verified against the on-disk deployed
  files (375/375 entries consistent, 0 stale). ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #1037 (``AGENT_META_REPO`` builder derivation, 2026-10-28, ``fix/bug-session-2026-10-27``):
  ``build_variables()`` now derives the upstream ``owner/repo`` slug when a project has no explicit
  ``variables.AGENT_META_REPO`` entry (source: the embedded ``.gitmodules`` URL, else the agent-meta
  checkout's own git remote) instead of shipping a literal ``{{AGENT_META_REPO}}``. The matrix
  fixture therefore pins ``AGENT_META_REPO: example/agent-meta``: an unpinned value would be derived
  from the *cloning* remote and make this baseline fork-dependent (the derivation itself is covered
  end-to-end by scenario ``87-project-description``). A full re-render measured **36 of 1085 hashes
  changed; 0 added/removed** — the 9 copied ``.meta-config/project.yaml`` fixtures (new pinned line)
  plus exactly ``agent-meta-scout``/``documenter``/``meta-feedback`` × 9 providers. No rule artifact,
  ``AGENTS.md``, ``context-hashes.json`` or golden (``slimming-golden``/``compact-golden``) changed.
  The manifest was patched **per entry** (36 single-line replacements, everything else untouched) and
  re-verified against the rendered bytes; ``AC01_EXCEPTIONS`` is NOT extended.

- Issues #983/#1037 (placeholder fallbacks, ``project.description``, escaped reference examples,
  2026-10-28, ``fix/bug-session-2026-10-27``): the 36 verified single-entry changes above move the
  ``ac01-baseline`` fixture tree, so its AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows
  the rebaselined tree. The digest was recomputed from the fixture bytes
  (``9ead7c80…``) before re-pinning; ``slimming-golden`` and ``compact-golden`` are unchanged.

- Welle 6 (#943/#944; ``hook_common.sh`` 1.2.0 -> 1.3.0, ``orchestrator-guard-impl.sh`` 1.8.0 ->
  1.9.0, ``repo-containment-impl.sh`` 1.3.0 -> 1.4.0, 2026-10-29, ``fix/bug-session-2026-10-27``):
  three hook templates changed, so **6 of 1085 hashes moved; 0 added/removed** — both Claude and
  Gemini render all three hooks, hence 3+3 rather than 5+5 as in the wave-2 entry above.
  ``Claude/.claude/hooks/lib/hook_common.sh`` (``64232380…`` -> ``9c9f93de…``),
  ``Claude/.claude/hooks/orchestrator-guard-impl.sh`` (``1decf629…`` -> ``dd180856…``),
  ``Claude/.claude/hooks/repo-containment-impl.sh`` (``27931566…`` -> ``a19a9341…``) and the
  ``Gemini/.agents/hooks`` counterparts (``lib/hook_common.sh`` ``64232380…`` -> ``9c9f93de…``,
  ``orchestrator-guard-impl.sh`` ``500d68af…`` -> ``38ef9f41…``, ``repo-containment-impl.sh``
  ``973eb45c…`` -> ``b9168700…``). No agent/rule artifact, ``AGENTS.md``, ``context-hashes.json``
  or golden content changed; ``compact-golden`` and ``slimming-golden`` digests were re-verified as
  unchanged. The manifest was patched **per entry** (6 single-line replacements, 1079 lines
  untouched) — not via ``--write`` — after independently recomputing each digest from the rendered
  file bytes; the repo's own ``.meta-config/generated-file-hashes.json`` was refreshed by the sync's
  post-write capture stage (same 6 entries). Because ``hashes.json`` is the only ``ac01-baseline``
  file, its AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (recomputed from the fixture bytes: ``9ead7c80…`` -> ``b644e7cc…``). ``AC01_EXCEPTIONS`` is NOT
  extended.

- Review findings F1-F5 (wave-6 hook fixes; ``hook_common.sh`` 1.3.0 -> 1.3.1,
  ``orchestrator-guard-impl.sh`` 1.9.0 -> 1.9.1, ``repo-containment-impl.sh``
  1.4.0 -> 1.4.1, 2026-10-29, ``fix/bug-session-2026-10-27``): the ANSI-C /
  dynamic-heredoc / comment splitter fixes, the command-wrapper + ``case`` +
  function-body classification and the fail-closed fixed jail root change the
  same three hook templates, so **6 of 1085 hashes moved; 0 added/removed** --
  ``Claude/.claude/hooks`` and ``Gemini/.agents/hooks`` for ``lib/hook_common.sh``
  (``9c9f93de…`` -> ``40b5cbf6…``), ``orchestrator-guard-impl.sh`` (Claude
  ``dd180856…`` -> ``6b5db2c3…``, Gemini ``38ef9f41…`` -> ``e58cac4e…``) and
  ``repo-containment-impl.sh`` (Claude ``a19a9341…`` -> ``559a4fa1…``, Gemini
  ``b9168700…`` -> ``0ea36712…``). No agent/rule artifact, ``AGENTS.md``,
  ``context-hashes.json`` or golden content changed. The manifest was patched
  **per entry** (6 single-line replacements, 1079 lines untouched) after
  independently recomputing each digest from the rendered file bytes; the
  ``ac01-baseline`` AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows
  the rebaselined tree (``b644e7cc…`` -> ``5da1fbad…``). ``AC01_EXCEPTIONS`` is
  NOT extended.

- Final state of the wave-6 series (#943/#944; ``hook_common.sh`` 1.3.1 -> 1.4.0,
  ``orchestrator-guard-impl.sh`` 1.9.1 -> 1.9.2, ``repo-containment-impl.sh``
  1.4.1 -> 1.5.0, 2026-10-29, ``fix/bug-session-2026-10-27``): the deployed
  ``.claude/hooks``/``.agents/hooks`` copies still carried the F1-F5 revisions, so
  the sync run that brings them to the final revisions moves **6 of 1085 hashes;
  0 added/removed** -- ``Claude/.claude/hooks`` and ``Gemini/.agents/hooks`` for
  ``lib/hook_common.sh`` (``40b5cbf6…`` -> ``2433634e…``, one identical render for
  both providers: the lib carries no ``{{AGENT_META_PROVIDER}}``),
  ``orchestrator-guard-impl.sh`` (Claude ``6b5db2c3…`` -> ``9bf5e0e2…``, Gemini
  ``e58cac4e…`` -> ``9143c0d3…``) and ``repo-containment-impl.sh`` (Claude
  ``559a4fa1…`` -> ``04006165…``, Gemini ``0ea36712…`` -> ``fd02819b…``). Only
  these three hooks are rendered by both providers, hence 3+3 and not the 5+5 of
  the wave-2 entry. No agent/rule artifact, ``AGENTS.md``, ``context-hashes.json``
  or golden content changed. The manifest was patched **per entry** (6 single-line
  replacements, 1081 of the 1087 lines untouched) -- not via ``--write`` -- after independently
  recomputing each digest from the rendered file bytes with the harness's own
  ``_hash_file``. The repo's own ``.meta-config/generated-file-hashes.json`` was
  refreshed by the sync's post-write capture stage (same 6 entries). Because
  ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (recomputed from the fixture bytes: ``5da1fbad…`` -> ``6bb30524…``);
  ``slimming-golden`` and ``compact-golden`` were re-verified as unchanged
  (``5642151d…``/``9d854180…``). ``AC01_EXCEPTIONS`` is NOT extended.

- Wave 3 rest (PR A, #943 follow-up; ``hook_common.sh`` 1.4.0 -> 1.5.0,
  ``orchestrator-guard-impl.sh`` 1.9.2 -> 1.9.3, branch-guard rule known-gap entry,
  2026-10-29, ``fix/fork-bomb-window-gap``): the fork-bomb scan limit fixes and the new
  »Bekannte Lücken« item change two hook templates and one rule, so **13 of 1085 hashes
  moved; 0 added/removed** (measured ``k = 0``: no ``context-hashes.json`` drifted) --
  4 hook renders (``Claude/.claude/hooks/lib/hook_common.sh`` ``2433634e…`` -> ``979780e4…``,
  ``Claude/.claude/hooks/orchestrator-guard-impl.sh`` ``9bf5e0e2…`` -> ``07202f29…`` and the
  ``Gemini/.agents/hooks`` counterparts ``2433634e…`` -> ``979780e4…`` and
  ``9143c0d3…`` -> ``036345e8…``; the lib render is identical for both providers) and
  9 branch-guard rule renders (``Claude/.claude/rules/branch-guard.md`` ``97f6467d…`` ->
  ``ec2e891a…``, ``Continue/.continue/rules/branch-guard.md`` ``2a3816a8…`` -> ``2fe5c3d9…``,
  ``Copilot/.github/instructions/branch-guard.instructions.md`` ``7a3aaa71…`` -> ``b72f7c89…``,
  ``Codex/AGENTS.md`` ``08826d6a…`` -> ``8294cd61…``, ``Gemini/AGENTS.md`` ``4a63dba0…`` ->
  ``a07ce5b7…``, ``KimiCode/AGENTS.md`` ``28653e6a…`` -> ``d977795d…``,
  ``Mammouth/AGENTS.md`` ``33db8d26…`` -> ``96d09d71…``, ``Opencode/AGENTS.md``
  ``4eca7678…`` -> ``32b006aa…``, ``ZCode/AGENTS.md`` ``57f0b16b…`` -> ``419ad217…``). No
  agent artifact, ``context-hashes.json`` or golden content changed. The manifest was patched
  **per entry** (13 single-line replacements, 1074 of the 1087 lines untouched) -- not via
  ``--write`` -- after independently recomputing each digest from the rendered file bytes with
  the harness's own ``_hash_file``. Because ``hashes.json`` is the only ``ac01-baseline`` file,
  its AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (recomputed from the fixture bytes: ``6bb30524…`` -> ``9b3b0789…``); ``slimming-golden`` and
  ``compact-golden`` were re-verified as unchanged (``5642151d…``/``9d854180…``).
  ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #1055 (hook tool allow-list; ``hook_common.sh`` 1.5.0 -> 1.6.0, 2026-10-30,
  ``fix/hook-known-tool-name``): the ``hook_known_tool_name`` case list in the shared hook lib
  gains the current built-ins (``Agent``, ``SendMessage`` and peers), and exactly the two renders
  of that lib move - ``Claude/.claude/hooks/lib/hook_common.sh`` (``979780e4…`` -> ``d9331ffe…``)
  and ``Gemini/.agents/hooks/lib/hook_common.sh`` (``979780e4…`` -> ``d9331ffe…``; one identical
  render for both providers, the lib carries no ``{{AGENT_META_PROVIDER}}``). **2 of 1085 hashes
  moved; 0 added/removed.** No rule file changed, so no rule render drifted, and no agent artifact,
  ``AGENTS.md``, ``context-hashes.json`` or golden content changed. The manifest was patched
  **per entry** (2 single-line replacements, 1085 of the 1087 lines untouched) - not via
  ``--write`` - after independently recomputing each digest from the rendered file bytes with the
  harness's own ``_hash_file``. Because ``hashes.json`` is the only ``ac01-baseline`` file, its
  AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree (recomputed
  from the fixture bytes: ``9b3b0789…`` -> ``2557a205…``); ``slimming-golden`` and
  ``compact-golden`` were re-verified as unchanged (``5642151d…``/``9d854180…``).
  ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #1050 (fork-bomb brace nesting, 2026-10-31, ``fix/fork-bomb-brace-nesting``):
  ``hook_common.sh`` 1.6.0 -> 1.7.0 ends the bomb body at the depth-matching ``}``
  instead of the first one, and ``rules/1-generic/branch-guard.md`` drops its
  »Bekannte Lücken« item 5 (the ``}``-gap entry the fix closes). Exactly
  **11 of 1085 hashes moved; 0 added/removed**: the two ``hook_common.sh``
  renders (``Claude/.claude/hooks/lib/hook_common.sh`` ``d9331ffe…`` ->
  ``bcdf8b16…``, ``Gemini/.agents/hooks/lib/hook_common.sh`` ``d9331ffe…`` ->
  ``bcdf8b16…``; one identical render for both providers, the lib carries no
  ``{{AGENT_META_PROVIDER}}``), the three branch-guard rule renders
  (``Claude/.claude/rules/branch-guard.md`` ``ec2e891a…`` -> ``97f6467d…``,
  ``Continue/.continue/rules/branch-guard.md`` ``2fe5c3d9…`` -> ``2a3816a8…``,
  ``Copilot/.github/instructions/branch-guard.instructions.md`` ``b72f7c89…`` ->
  ``7a3aaa71…``; the removed gap entry restores the pre-gap rule text) and the
  six ``AGENTS.md`` files that embed the rule (``Codex/AGENTS.md`` ``65bcde7a…``
  -> ``f12c1325…``, ``Gemini/AGENTS.md`` ``77ce5928…`` -> ``8e646aa8…``,
  ``KimiCode/AGENTS.md`` ``23d2fce9…`` -> ``cf8d7493…``, ``Mammouth/AGENTS.md``
  ``19b910c6…`` -> ``ac1d8c70…``, ``Opencode/AGENTS.md`` ``d661b343…`` ->
  ``2dba68d2…``, ``ZCode/AGENTS.md`` ``1f473667…`` -> ``ce271150…``). No agent
  artifact, command render, ``context-hashes.json`` or golden
  (``slimming-golden``/``compact-golden``) content changed. The manifest was
  patched **per entry** (11 single-line replacements, 1076 of the 1087 lines
  untouched) -- not via ``--write`` -- after independently recomputing each
  digest from the rendered file bytes with the harness's own ``_hash_file``.
  Because ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest
  in ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (recomputed from the fixture bytes: ``6a063942…`` -> ``e3c25b31…``);
  ``slimming-golden`` and ``compact-golden`` were re-verified as unchanged
  (``6b0c5724…``/``44148ea7…``). ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #1051 (submodule push destinations, ``dod-push-check.sh`` 2.1.7 -> 2.2.0,
  2026-10-31, ``feat/submodule-push-targets``): the hook no longer blocks every
  repository that declares submodules just because ``--recurse-submodules`` is passed;
  it resolves each submodule's own push destination (``remote.<name>.push``, then
  ``push.default``/``branch.<n>.merge``, mirroring git's recursive push which forwards
  only the remote name) and still fails closed on a protected or undeterminable
  destination — the blanket ``--recurse-submodules`` block from #953 is replaced.
  ``rules/1-generic/branch-guard.md`` gains the matching section »Submodule-Pushes
  (--recurse-submodules=on-demand|only)«. Exactly **10 of 1085 hashes moved; 0
  added/removed**: the only ``dod-push-check.sh`` render
  (``Claude/.claude/hooks/dod-push-check.sh`` ``5c0cf724…`` -> ``e7458463…``), the
  three branch-guard rule renders (``Claude/.claude/rules/branch-guard.md``
  ``97f6467d…`` -> ``c42b4025…``, ``Continue/.continue/rules/branch-guard.md``
  ``2a3816a8…`` -> ``7d6e9e10…``, ``Copilot/.github/instructions/branch-guard.instructions.md``
  ``7a3aaa71…`` -> ``2f62fe16…``) and the six ``AGENTS.md`` files that embed the rule
  (``Codex/AGENTS.md`` ``f12c1325…`` -> ``2c0836ce…``, ``Gemini/AGENTS.md``
  ``8e646aa8…`` -> ``4b3c4701…``, ``KimiCode/AGENTS.md`` ``cf8d7493…`` -> ``85ca568a…``,
  ``Mammouth/AGENTS.md`` ``ac1d8c70…`` -> ``93561dfb…``, ``Opencode/AGENTS.md``
  ``2dba68d2…`` -> ``a8aff59f…``, ``ZCode/AGENTS.md`` ``ce271150…`` -> ``9f3b48ae…``).
  No agent artifact, command render, ``context-hashes.json`` or golden
  (``slimming-golden``/``compact-golden``) content changed. The manifest was
  patched **per entry** (10 single-line replacements, 1077 of the 1087 lines
  untouched) -- not via ``--write`` -- after independently recomputing each
  digest from the rendered file bytes with the harness's own ``_hash_file``.
  Because ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest
  in ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (recomputed from the fixture bytes: ``e3c25b31…`` -> ``f366a90a…``);
  ``slimming-golden`` and ``compact-golden`` were re-verified as unchanged
  (``6b0c5724…``/``44148ea7…``). ``AC01_EXCEPTIONS`` is NOT extended.

- AC-07 fix on the same branch (2026-10-31, ``feat/submodule-push-targets``):
  the #1051 section »Submodule-Pushes« overflowed all 12 AC-07 context ceilings
  (e.g. ``Claude/rules`` 18,463 B vs. 18,003 B), so it was compressed from
  1,195 B to 383 B. The ceilings were **not** touched. This rebaseline
  **supersedes** the one in ``a7eb545d``: the rule text changed again, so the
  same 9 renders move a second time — **9 of 1085 hashes moved; 0 added/removed**
  — the three branch-guard rule renders (``Claude/.claude/rules/branch-guard.md``
  ``c42b4025…`` -> ``504c5ceb…``, ``Continue/.continue/rules/branch-guard.md``
  ``7d6e9e10…`` -> ``ba868b11…``, ``Copilot/.github/instructions/branch-guard.instructions.md``
  ``2f62fe16…`` -> ``f533e9cb…``) and the six ``AGENTS.md`` files that embed the rule
  (``Codex/AGENTS.md`` ``2c0836ce…`` -> ``3a7de4f2…``, ``Gemini/AGENTS.md``
  ``4b3c4701…`` -> ``8e87388a…``, ``KimiCode/AGENTS.md`` ``85ca568a…`` -> ``20bd56f8…``,
  ``Mammouth/AGENTS.md`` ``93561dfb…`` -> ``f0e74eed…``, ``Opencode/AGENTS.md``
  ``a8aff59f…`` -> ``add79f31…``, ``ZCode/AGENTS.md`` ``9f3b48ae…`` -> ``cbcc4578…``).
  No agent artifact, command render, ``context-hashes.json`` or golden
  (``slimming-golden``/``compact-golden``) content changed. The manifest was
  patched **per entry** (9 single-line replacements, 1078 of the 1087 lines
  untouched) -- not via ``--write`` -- after independently recomputing each
  digest from the rendered file bytes with the harness's own ``_hash_file``.
  Because ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest
  in ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (recomputed from the fixture bytes: ``f366a90a…`` -> ``d4771400…``);
  ``slimming-golden`` and ``compact-golden`` were re-verified as unchanged
  (``6b0c5724…``/``44148ea7…``). ``AC01_EXCEPTIONS`` is NOT extended.

- Structured release checklist (issue #1089, ``feat/release-checklist``, 2026-11-01):
  the feature adds the provider command renders ``release-check`` and
  ``set-release-checklist`` (two new commands × the seven command-writing
  providers = 14 new files), bumps the release templates
  (``release.md`` 1.13.0, ``hacs-release.md`` 1.1.1, ``sharkord-release.md``
  1.3.3; the checklist block itself is inert in the default matrix config) and
  ``agent-meta-manager`` to 1.26.0 (recipe 14d plus the §3 row). **31 of 1085
  hashes moved; 14 added (1085 -> 1099 render entries)**: 9 release agent
  renders, 9 manager renders, the 7 command ``.agent-meta-managed`` indexes and
  the 6 ``generated-file-hashes.json`` that gain the new command keys (Claude,
  Copilot, Gemini, Mammouth, Opencode, ZCode; Continue renders the commands but
  carries no ``.meta-config/generated-file-hashes.json`` in the baseline, and
  Codex/KimiCode have no command surface). No rule artifact, ``AGENTS.md`` or
  ``context-hashes.json`` changed. The 31 changed entries were patched per entry
  and the 14 added entries inserted at their sorted position -- not via
  ``--write`` -- after independently recomputing each digest from the rendered
  bytes with the harness's own ``_hash_file``. Because ``hashes.json`` is the
  only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (recomputed from the fixture bytes: ``d4771400…`` -> ``c49564db…``).
  ``slimming-golden`` was re-derived for the two touched goldens
  (``agent-meta-manager.md`` 1.26.0 + recipe 14d, ``release.md`` 1.13.0; both
  through the real sync path, documented in the slimming diff manifest §19) and
  its AC-T4 digest moved (``6b0c5724…`` -> ``5cbe9ea4…``); ``compact-golden``
  stayed unchanged (``44148ea7…``). ``AC01_EXCEPTIONS`` is NOT extended.

- Review follow-up on issue #1089 (``feat/release-checklist``, 2026-11-01): the
  ``/set-release-checklist`` command now states the YAML bool rule correctly -
  an unquoted ``off`` is parsed as a boolean by YAML 1.1 and the loader
  normalizes it back to ``"off"``; only an unquoted ``on``/``true`` is rejected
  with "quote the value". The command is a rendered source, so exactly **7 of
  1099 hashes moved; 0 added/removed** - the ``set-release-checklist`` render of
  the seven command-writing providers (``Claude/.claude/commands``,
  ``Continue/.continue/prompts``, ``Copilot/.github/prompts``,
  ``Gemini/.gemini/commands``, ``Mammouth/.mammouth/commands``,
  ``Opencode/.opencode/commands``, ``ZCode/.zcode/commands``). No other artifact,
  ``AGENTS.md``, ``context-hashes.json`` or golden content changed. The manifest
  was patched **per entry** (7 single-line replacements, 1094 of the 1101 lines
  untouched) - not via ``--write`` - after independently recomputing each digest
  from the rendered file bytes with the harness's own ``_hash_file``. Because
  ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (recomputed from the fixture bytes: ``c49564db…`` -> ``f74d3088…``);
  ``slimming-golden`` and ``compact-golden`` were re-verified as unchanged
  (``5cbe9ea4…``/``44148ea7…``). ``AC01_EXCEPTIONS`` is NOT extended.

- Test environments (SPEC-TEST-ENVIRONMENTS-2026-10-31): six role templates were
  minor-bumped (``tester`` 2.9.0, ``e2e-tester`` 1.7.0, ``developer`` 4.9.0,
  ``docker`` 1.10.0, ``devops-engineer`` 1.8.0, ``test-executor`` 1.3.0) and
  ``agent-meta-manager`` to 1.27.0 (the test-environment recipe plus its §3
  row). The conditional gate block is byte-neutral when ``test-environments`` is
  unset - proven by ``test_unset_render_matches_baseline`` (the dedicated
  baseline ``tests/fixtures/test-env-baseline/hashes.json`` stays unchanged) and
  by the slimming gate, whose six role diffs are exactly the frontmatter pins.
  Changed: **63 of 1099 hashes; 0 added/removed** - the seven roles (six base
  templates + manager) x 9 providers. No rule artifact, ``AGENTS.md``,
  ``context-hashes.json`` or other artifact changed. The manifest was patched
  **per entry** (63 single-line replacements, 1038 of the 1101 lines untouched)
  - not via ``--write`` - after independently recomputing each digest from the
  rendered file bytes with the harness's own ``_hash_file``. Because
  ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (recomputed from the fixture bytes: ``f74d3088…`` -> ``ea59522c…``).
  ``slimming-golden`` was re-derived for ``agent-meta-manager.md`` (recipe +
  §3 row + version, manifest §20) and re-pinned for the six role version pins
  (frontmatter only); its digest moved (``5cbe9ea4…`` -> ``a9990f4c…``).
  ``compact-golden`` stayed unchanged (``44148ea7…``). ``AC01_EXCEPTIONS`` is
  NOT extended.

- Issues #1078/#1041 (hook fixes; ``hook_common.sh`` 1.7.0 -> 1.8.0, ``dod-push-check.sh``
  2.2.0 -> 2.3.0, 2026-11-02, ``fix/hooks-guards``): ``hook_known_tool_name`` gains the 17
  current built-ins (``ToolSearch``, ``TaskCreate``, ``TaskUpdate``, ``TaskList``, ``TaskGet``,
  ``Monitor``, ``ScheduleWakeup``, ``CronCreate``, ``CronDelete``, ``CronList``, ``EnterPlanMode``,
  ``PushNotification``, ``RemoteTrigger``, ``SendUserFile``, ``Artifact``, ``ArtifactComments``,
  ``ArtifactData``; ``EnterWorktree``/``ExitWorktree`` stay blocked on purpose) and
  ``dod-push-check.sh`` honours ``push.recurseSubmodules`` from the config/``-c``/``GIT_CONFIG_*``
  value. Exactly **3 of 1099 hashes moved; 0 added/removed**: the two ``hook_common.sh`` renders
  (``Claude/.claude/hooks/lib/hook_common.sh`` ``bcdf8b16…`` -> ``3564b211…``,
  ``Gemini/.agents/hooks/lib/hook_common.sh`` ``bcdf8b16…`` -> ``3564b211…``; one identical
  render for both providers, the lib carries no ``{{AGENT_META_PROVIDER}}``) and the only
  ``dod-push-check.sh`` render (``Claude/.claude/hooks/dod-push-check.sh`` ``e7458463…`` ->
  ``cdfd0131…``). No rule, agent or command artifact, ``AGENTS.md``, ``context-hashes.json``
  or golden content changed. The manifest was patched **per entry** (3 single-line replacements,
  1098 of the 1101 lines untouched) -- not via ``--write`` -- after independently recomputing
  each digest from the rendered file bytes with the harness's own ``_hash_file``. Because
  ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree (recomputed from the
  fixture bytes: ``ea59522c…`` -> ``647b75a4…``); ``slimming-golden`` and ``compact-golden``
  were re-verified as unchanged (``a9990f4c…``/``44148ea7…``). ``AC01_EXCEPTIONS`` is NOT
  extended.
- Issue #1041 (PR A review follow-up; ``dod-push-check.sh`` 2.3.0 -> 2.4.0, 2026-11-02,
  ``fix/hooks-guards``): the tag-only exemption is gated on the repository declaring
  submodules (same predicate as the destination check) and the ``push.recurseSubmodules``
  override value is parsed for ``-c``/``GIT_CONFIG_VALUE_n`` (``--config-env`` stays
  value-blind). Exactly **1 of 1101 hashes moved; 0 added/removed**: the only
  ``dod-push-check.sh`` render (``Claude/.claude/hooks/dod-push-check.sh`` ``cdfd0131…``
  -> ``89759e26…``). No rule, agent or command artifact, ``AGENTS.md``,
  ``context-hashes.json`` or golden content changed. The manifest was patched **per entry**
  (1 single-line replacement, 1100 of the 1101 lines untouched) -- not via ``--write`` --
  after independently recomputing the digest from the rendered file bytes with the
  harness's own ``_hash_file``. Because ``hashes.json`` is the only ``ac01-baseline``
  file, its AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows the rebaselined
  tree (recomputed from the fixture bytes: ``647b75a4…`` -> ``90f1f74a…``);
  ``slimming-golden`` and ``compact-golden`` were re-verified as unchanged
   (``a9990f4c…``/``44148ea7…``). ``AC01_EXCEPTIONS`` is NOT extended.
- Issue #1151 (system audit 2026-11-06, group G1 hook fixes, ``fix/hooks-containment-allowlist``):
  ``hook_common.sh`` 1.8.1 -> 1.9.0 (allow-list parity, substitution bodies), ``dod-push-check.sh``
  2.4.0 -> 2.5.0, ``orchestrator-guard-impl.sh`` 1.10.0 -> 1.11.0 (new ``AGENT_META_HOOK_AGENT_ID``
  sync-time placeholder: ``true`` for Claude, ``false`` for Gemini), ``repo-containment-impl.sh``
  1.5.0 -> 1.6.0, both graphify guards 1.1.0 -> 1.2.0, and the strict-mode sentence in
  ``rules/1-generic/use-orchestrator.md`` (the matrix project is strict, so "read-only git in the
  main chat ok" became the strict wording). Exactly **18 of 1096 hashes moved; 0 added/removed**:
  9 hook renders (Claude: dod-push-check, both graphify guards, lib/hook_common, orchestrator-guard-impl,
  repo-containment-impl; Gemini: lib/hook_common, orchestrator-guard-impl, repo-containment-impl), the
  3 ``use-orchestrator`` rule renders (Claude, Continue, Copilot) and 6 ``AGENTS.md`` (Codex, Gemini,
  KimiCode, Mammouth, Opencode, ZCode) that embed the rule. The manifest was patched **per entry** (18
  single-line replacements) from the harness's own ``render_matrix_hashes`` -- not via ``--write``.
  AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows (``3acc668e…`` -> ``706e1515…``);
  ``slimming-golden`` re-verified unchanged; ``compact-golden`` re-derived from the real compact render
  (the same strict-mode sentence in ``agents-managed.md``, one line). ``AC01_EXCEPTIONS`` is NOT extended.
- Issue #1151 review follow-up (same branch): ``repo-containment-impl.sh`` (cd inside ``$(...)``/
  subshells scoped, ``$CLAUDE_PROJECT_DIR``/``$PWD`` resolved, old-style ``tar cf``) and one
  sentence in ``rules/1-generic/use-orchestrator.md`` (worker subagents without ``git`` sentinel
  cannot run ``git init``/config writes/``git stash``). Exactly **11 of 1096 hashes moved; 0
  added/removed**: 2 hook renders (Claude, Gemini ``repo-containment-impl.sh``), 3 ``use-orchestrator``
  rule renders (Claude, Continue, Copilot) and 6 ``AGENTS.md`` (Codex, Gemini, KimiCode, Mammouth,
  Opencode, ZCode). Patched per entry from ``render_matrix_hashes`` (not ``--write``). AC-T4 digest
  ``706e1515…`` -> ``00178459…``; ``compact-golden`` +1 line (``eaeaddfe…`` -> ``e7eecf36…``);
  ``slimming-golden`` unchanged. ``AC01_EXCEPTIONS`` is NOT extended.
- Issues #1072/#1073 (gitignore managed block, 2026-11-02, ``fix/gitignore-managed-block``):
  #1072 stops the shadowing warning for provider directories that a rule *inside* the managed
  block already matches (rules outside the block still warn), and #1073 writes
  ``.meta-config/platform-defaults.resolved.yaml`` into the managed block unconditionally in
  both managed branches (fresh block and merge). Both change only the rendered managed block
  of every provider, so exactly **9 of 1099 hashes moved; 0 added/removed** -- one
  ``<Provider>/.gitignore`` per provider (Claude, Codex, Continue, Copilot, Gemini, KimiCode,
  Mammouth, Opencode, ZCode). No rule, agent or command artifact, ``AGENTS.md``,
  ``context-hashes.json`` or golden content changed. The manifest was patched **per entry**
  (9 single-line replacements, 1092 of the 1101 lines untouched) -- not via ``--write`` --
  after independently recomputing each digest from the rendered file bytes with the harness's
  own ``_hash_file``. Because ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4
  digest in ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree (recomputed
  from the fixture bytes: ``90f1f74a…`` -> ``afe5c7cc…``); ``slimming-golden`` and
  ``compact-golden`` were re-verified as unchanged (``a9990f4c…``/``44148ea7…``).
  ``AC01_EXCEPTIONS`` is NOT extended.
- Issue #1093 (empty remote-URL parens in the git template; ``git.md`` 2.1.1,
  ``fix/git-template-empty-remote-url``, 2026-11-02): the line now keeps the platform name
  unconditional and moves only the ``({{GIT_REMOTE_URL}})`` suffix behind the
  ``GIT_REMOTE_URL_SET`` conditional, so a project without a remote renders
  ``**Git platform:** <platform>`` instead of ``**Git platform:** <platform> ()``. The
  template is a rendered source, so exactly **9 of 1099 hashes moved; 0 added/removed** --
  the ``git`` agent render of every provider (``Claude/.claude/agents/git.md``
  ``bbd5bf7c…`` -> ``f101f48e…``, ``Codex/.codex/agents/git.toml`` ``a08e8baf…`` ->
  ``285b15db…``, ``Continue/.continue/agents/git.md`` ``2e0f98b5…`` -> ``05a10b66…``,
  ``Copilot/.github/agents/git.agent.md`` ``630385ff…`` -> ``9cd41292…``,
  ``Gemini/.gemini/agents/git.md`` ``9392e6c0…`` -> ``61d1a2e4…``,
  ``KimiCode/.kimi-code/agents/git.md`` ``c05ae33a…`` -> ``dd69344f…``,
  ``Mammouth/.mammouth/agents/git.md`` ``b00e2706…`` -> ``36dbcfe7…``,
  ``Opencode/.opencode/agents/git.md`` ``95f07030…`` -> ``872577e8…``,
  ``ZCode/.zcode/agents/git.md`` ``3e741e14…`` -> ``d55d9509…``). No rule, command or
  other agent artifact, ``AGENTS.md``, ``context-hashes.json`` or golden content changed.
  The manifest was patched **per entry** (9 single-line replacements, 1092 of the 1101
  lines untouched) -- not via ``--write`` -- after independently recomputing each digest
  from the rendered file bytes with the harness's own ``_hash_file``. Because
  ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree (recomputed from the
  fixture bytes: ``afe5c7cc…`` -> ``5232fe62…``); ``compact-golden`` was
  re-verified as unchanged (``44148ea7…``), while ``slimming-golden`` was re-pinned
  frontmatter-only for the ``git.md`` version pin (2.1.0 -> 2.1.1, its digest
  ``a9990f4c…`` -> ``3bd5c31c…``). ``AC01_EXCEPTIONS`` is NOT extended.
- Issue #1093 residual (whitespace-only / non-string remote URL; ``git.md`` 2.1.2,
  ``fix/git-remote-url-set-hardening``, 2026-11-02): ``GIT_REMOTE_URL_SET`` now requires a
  non-blank string, so ``remote-url: '   '`` and a non-string YAML value (list/dict) count
  as absent and no longer render ``(   )`` or a Python repr. The template is unchanged, but
  the patch version bump is a rendered source change: exactly **9 of 1099 hashes moved; 0
  added/removed** -- the ``git`` agent render of every provider (``Claude/.claude/agents/git.md``
  ``f101f48e…`` -> ``3088c609…``, ``Codex/.codex/agents/git.toml`` ``285b15db…`` ->
  ``57ac1397…``, ``Continue/.continue/agents/git.md`` ``05a10b66…`` -> ``815fee5e…``,
  ``Copilot/.github/agents/git.agent.md`` ``9cd41292…`` -> ``9e7ea1a8…``,
  ``Gemini/.gemini/agents/git.md`` ``61d1a2e4…`` -> ``a26c4d04…``,
  ``KimiCode/.kimi-code/agents/git.md`` ``dd69344f…`` -> ``faaeb937…``,
  ``Mammouth/.mammouth/agents/git.md`` ``36dbcfe7…`` -> ``d2faeca5…``,
  ``Opencode/.opencode/agents/git.md`` ``872577e8…`` -> ``7461efb3…``,
  ``ZCode/.zcode/agents/git.md`` ``d55d9509…`` -> ``3786a820…``). No rule, command or
  other agent artifact, ``AGENTS.md``, ``context-hashes.json`` or golden content changed.
  The manifest was patched **per entry** (9 single-line replacements) -- not via
  ``--write`` -- after independently recomputing each digest from the rendered file bytes
  with the harness's own ``_hash_file``. Because ``hashes.json`` is the only
  ``ac01-baseline`` file, its AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows
  the rebaselined tree (``5232fe62…`` -> ``74290aad…``); ``compact-golden`` was
  re-verified as unchanged (``44148ea7…``), while ``slimming-golden`` was re-pinned
  frontmatter-only for the ``git.md`` version pin (2.1.1 -> 2.1.2, its digest
  ``3bd5c31c…`` -> ``8857b666…``). ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #1079 (host-local pytest basetemp; **no rebaseline**, 2026-11-03,
  ``fix/test-basetemp-allowlist``): the new ``settings-allow-dirs-key`` writer adds the
  resolved, machine-specific ``<temp>/<user>/pytest-agent-meta`` to
  ``permissions.additionalDirectories`` of the gitignored
  ``Claude/.claude/settings.local.json``, so exactly that one key drifted (1 of 1099).
  The file is host-local by design (gitignored, never part of the shipped contract), so it
  is excluded from the render-identity key set instead of being re-pinned: a rebaseline
  would bake this machine's username/temp path into ``hashes.json`` and drift on every
  other machine. ``hashes.json`` is NOT modified -- the three pre-existing
  ``settings.local.json`` entries stay in the file but are ignored on both sides (a future
  justified ``--write`` drops them). No other key embeds an absolute host path
  (``sync.log`` was already skipped by ``_SKIP_RE``). ``AC01_EXCEPTIONS`` is NOT extended.

- Bug batch PR B (#1071/#1083/#1082, 2026-11-03, ``fix/consistency-false-positives``):
  #1071 gates the dispatch tables on ``ROLE_<R>_ACTIVE`` (no dangling-dispatch false
  positives), #1083 downgrades a frontmatter role mention to the
  ``active-set.dangling-mention-frontmatter`` WARNING and neutralizes the ``tester`` /
  ``data-engineer`` descriptions, #1082 makes the placeholder check skip code spans and
  fences. Five templates were minor-bumped (``orchestrator`` 8.9.0,
  ``senior-developer`` 1.11.0, ``meta-feedback`` 2.7.0, ``tester`` 2.10.0,
  ``data-engineer`` 0.7.0) and ``hacs-tester`` re-pinned to ``tester@2.10.0``.
  Exactly **36 of 1099 hashes moved; 0 added/removed** -- the four matrix roles
  ``data-engineer``/``meta-feedback``/``orchestrator``/``tester`` × 9 providers.
  ``senior-developer``/``hacs-tester`` are not in the default matrix. No rule,
  ``AGENTS.md``, ``context-hashes.json`` or other artifact changed. The manifest was
  patched **per entry** (36 single-line replacements, 1065 of the 1101 lines untouched)
  -- not via ``--write`` -- after independently recomputing every digest from the
  rendered file bytes with the harness's own ``_hash_file``. Because ``hashes.json`` is
  the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree (recomputed from
  the fixture bytes: ``74290aad…`` -> ``2adf04f6…``). ``slimming-golden`` was re-pinned
  for the five touched role goldens (``data-engineer``, ``meta-feedback``,
  ``orchestrator``, ``senior-developer``, ``tester``; frontmatter incl. the two #1083
  descriptions, manifest §22) and its AC-T4 digest moved (``8857b666…`` ->
  ``607b6c8a…``); ``compact-golden`` stayed unchanged (``44148ea7…``).
  ``AC01_EXCEPTIONS`` is NOT extended.

- Review follow-up PR #1122 (Bug-Batch PR B, 2026-11-04,
  ``fix/consistency-false-positives``): the AC-38 doctor fixtures for
  ``dangling-role-mention-frontmatter``, the senior-escalation persona aligned to
  ``STATUS: escalate`` + reason + metric, the frontmatter skip in the dispatch
  check (D7), the gated base ``developer`` row (#1071) and the neutralized
  ``code-reviewer`` hint / ``ux-researcher`` description change three templates:
  ``orchestrator`` 8.9.1, ``senior-developer`` 1.11.1, ``code-reviewer`` 1.9.3
  and ``ux-researcher`` 1.0.2 (``hacs-code-reviewer`` re-pinned to
  ``code-reviewer@1.9.3``). Exactly **28 of 1099 hashes moved; 0 added/removed**
  -- ``code-reviewer``/``orchestrator``/``ux-researcher`` × 9 providers plus
  ``Copilot/.github/copilot-instructions.md`` (it embeds the ``code-reviewer``
  hint). No rule, ``AGENTS.md``, ``context-hashes.json`` or other artifact
  changed. The manifest was patched **per entry** (28 single-line replacements,
  1071 of the 1099 lines untouched) -- not via ``--write`` -- after independently
  recomputing every digest from the rendered file bytes with the harness's own
  ``_hash_file``. Because ``hashes.json`` is the only ``ac01-baseline`` file, its
  AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows the rebaselined
  tree (recomputed from the fixture bytes: ``2adf04f6…`` -> ``1a6df729…``).
  ``slimming-golden`` was re-pinned for ``orchestrator``, ``code-reviewer`` and
  ``senior-developer`` (frontmatter pins plus the neutralized ``code-reviewer``
  hint; manifest §23) and its AC-T4 digest moved (``607b6c8a…`` -> ``dcd2f5be…``);
  ``compact-golden`` stayed unchanged (``44148ea7…``). ``AC01_EXCEPTIONS`` is NOT
  extended.

- Orchestrator topology v1 (SPEC-orchestrator-topology-2026-11-03, issue #1077,
  Task 18, 2026-11-04, ``feat/orchestrator-topology-v1``): the A2A rule now
  states the singleton gate conditionally and both singleton-bearing agent
  templates carry the conditional line (``orchestrator`` 8.9.1 -> **8.10.0**,
  ``_reference-agent`` 1.2.1 -> 1.3.0). Because the new branch is gated on
  ``ORCH_TOPOLOGY_EXPLICIT`` and the else branch is word-identical, the **unset**
  render is byte-identical: the two ``tests/fixtures/topology-golden`` fixtures
  are **unchanged** (AC-6) and no rule render moved. Exactly **9 of 1099 hashes
  moved; 0 added/removed** -- the ``orchestrator`` agent render of every provider
  (``Claude/.claude/agents/orchestrator.md`` ``dd79e5cf…`` -> ``9b7bc261…``,
  ``Codex/.codex/agents/orchestrator.toml`` ``9e713667…`` -> ``3a99d13a…``,
  ``Continue/.continue/agents/orchestrator.md`` ``1b8a2c4f…`` -> ``7d8d91f6…``,
  ``Copilot/.github/agents/orchestrator.agent.md`` ``5cd5fac2…`` -> ``140c93fb…``,
  ``Gemini/.gemini/agents/orchestrator.md`` ``f4a0a756…`` -> ``14e86f57…``,
  ``KimiCode/.kimi-code/agents/orchestrator.md`` ``7a38413b…`` -> ``4e0a081c…``,
  ``Mammouth/.mammouth/agents/orchestrator.md`` ``03a03ae0…`` -> ``379628c6…``,
  ``Opencode/.opencode/agents/orchestrator.md`` ``df357d75…`` -> ``4d101617…``,
  ``ZCode/.zcode/agents/orchestrator.md`` ``1db5e066…`` -> ``e69d405a…``) --
  i.e. the frontmatter version/``generated-from`` pins only; the body is
  unchanged and the ``_reference-agent`` template is not part of the matrix.
  The manifest was patched **per entry** (9 single-line replacements, 1090 of the
  1099 lines untouched) -- not via ``--write`` -- after independently recomputing
  every digest from the rendered file bytes with the harness's own ``_hash_file``.
  Because ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree (recomputed
  from the fixture bytes: ``1a6df729…`` -> ``a88fca0d…``). ``slimming-golden``
  and ``compact-golden`` were re-pinned frontmatter-only for the same
  ``orchestrator`` version pins (manifest §24) and their AC-T4 digests moved
  (``dcd2f5be…`` -> ``8d1ade1a…`` / ``416cd520…`` -> ``badf2362…``).
  ``AC01_EXCEPTIONS`` is NOT extended.

- Orchestrator topology P3 (SPEC-orchestrator-topology-2026-11-03, issue #1077,
  2026-11-05, ``feat/orchestrator-topology-p3``): multi-instance lands and two
  rendered sources move. The guard template ``orchestrator-guard-impl.sh`` is
  bumped ``1.9.0 -> 1.10.0`` (audit-only instance id in the sentinel grammar and
  the orchestrator audit line) and renders for Claude and Gemini only; the
  ``config/project-config.schema.json`` description text for
  ``orchestrator.max-instances``/``singleton`` is embedded in every copied
  ``.meta-config/project.yaml`` (9 providers). Exactly **11 of 1099 hashes
  moved; 0 added/removed**: the two guard renders
  (``Claude/.claude/hooks/orchestrator-guard-impl.sh``, Gemini's counterpart)
  plus the nine ``.meta-config/project.yaml`` files. No agent, rule, command or
  ``AGENTS.md`` artifact and no ``context-hashes.json`` changed. The manifest was
  patched **per entry** (11 single-line replacements, 1088 of the 1099 lines
  untouched) -- not via ``--write`` -- after independently recomputing every
  digest from the rendered file bytes with the harness's own ``_hash_file``.
  Because ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree (recomputed
  from the fixture bytes: ``a88fca0d…`` -> ``bbcc14a7…``); ``slimming-golden``
  and ``compact-golden`` were re-verified as unchanged
  (``8d1ade1a…``/``badf2362…``) and the ``topology-golden`` fixtures are
  unchanged. ``AC01_EXCEPTIONS`` is NOT extended.
* Issue #1158 (G4 DoD/spec-gate: REQ/test mandates gated, feature-lifecycle
  approve stage, planner APPROVED precondition, one classify-gate statement,
  live ``max_depth`` doc): **45 of 1096 hashes moved; 0 added/removed** --
  ``git``/``orchestrator``/``planner``/``tester`` x 9 providers (36), the
  ``a2a-delegation-gates`` rule for Claude/Continue/Copilot (3) and the six
  ``AGENTS.md`` that embed ``use-orchestrator`` (Codex, Gemini, KimiCode,
  Mammouth, Opencode, ZCode). Regenerated via ``--write`` and verified per entry
  against the previous manifest (no other key moved). ``slimming-golden``
  (git/orchestrator/planner/tester) and ``compact-golden`` (orchestrator,
  agents-managed) were patched per hunk with exactly these deltas; both
  ``topology-golden`` fixtures follow the K-10 ``max_depth`` row. AC-T4 digests
  in ``tests/test_opencode_v2_surface.py`` follow. ``AC01_EXCEPTIONS`` is NOT
  extended.

- Orchestrator worker control (issue #1157, 2026-11-06,
  ``fix/orchestrator-tools-handback``): ``orchestrator`` 8.10.0 -> **8.11.0**
  (Sync-Call/Hard-interrupt text names ``SendMessage``/``TaskStop``, BARRIER step 6
  "worker run without report = failed", dispatch-context hand-back line, the
  unverified ``run_in_background: false`` hint) and ``a2a-delegation-gates``
  (gate 3 sentence + platform depth-limit row); Claude's primary role gains the
  data-declared ``primary-role-tools`` ``SendMessage``/``TaskStop``. Exactly
  **18 of 1096 hashes moved; 0 added/removed**: the ``orchestrator`` agent render
  of all nine providers, the three standalone rule renders
  (``Claude/.claude/rules/a2a-delegation-gates.md``,
  ``Continue/.continue/rules/a2a-delegation-gates.md``,
  ``Copilot/.github/instructions/a2a-delegation-gates.instructions.md``) and the
  six ``AGENTS.md`` that embed the rule (Codex, Gemini, KimiCode, Mammouth,
  Opencode, ZCode). The manifest was patched **per entry** (18 single-line
  replacements) -- not via ``--write`` -- from two independent matrix renders
  with identical drift. AC-T4 digests in ``tests/test_opencode_v2_surface.py``
  follow: ac01 ``3acc668e…`` -> ``c241ad07…``, slimming ``8d1ade1a…`` ->
  ``2054b433…``, compact ``fa992b69…`` -> ``1f37318f…`` (both orchestrator goldens carry
  exactly the template diff; ``compact-golden/agents-managed.md`` carries the
  one-line gate-3 sentence, log in ``tests/test_gate_card_compact.py``). Both ``topology-golden`` fixtures were regenerated
  with the README generator and differ by exactly the two ``a2a-delegation-gates``
  rule lines (gate-3 sentence, depth row) -- no topology wording moved.
  ``AC01_EXCEPTIONS`` is NOT extended.

- Merge of ``main`` (#1151 G1 hooks, #1156 G2 sync) into ``fix/orchestrator-tools-handback``
  (#1157, 2026-11-07): the manifest conflicted only on the six ``AGENTS.md`` keys, which both
  sides moved (G1: ``use-orchestrator`` sentences; #1157: ``a2a-delegation-gates`` gate 3).
  The 12 G1-only keys (9 hook renders, 3 ``use-orchestrator`` rule renders) and the 12
  #1157-only keys (9 ``orchestrator`` renders, 3 ``a2a-delegation-gates`` rule renders) merged
  cleanly. A fresh matrix render drifted on exactly those **6 of 1096** ``AGENTS.md`` keys
  (Codex, Gemini, KimiCode, Mammouth, Opencode, ZCode; each render verified to carry both
  sentences); they were patched **per entry** from the harness's own ``_hash_file`` over the
  rendered tree -- not via ``--write``. Net vs. the merge base: 30 keys. AC-T4 digests in
  ``tests/test_opencode_v2_surface.py`` recomputed from the merged trees: ac01 ->
  ``e89ed97c…``, compact -> ``e9dc8776…`` (``agents-managed.md`` carries both sentences),
  slimming = #1157 (``c08f66b0…``). ``AC01_EXCEPTIONS`` is NOT extended.

- Merge of ``main`` (#1151 G1, #1156 G2, #1157/#1162 G3, ``orchestrator`` 8.11.0) into
  ``fix/dod-gating-spec-gate`` (#1158 G4, ``orchestrator`` -> 8.11.1, 2026-11-07): 27 G4-only keys
  and 12 main-only keys (9 hook renders, 3 ``use-orchestrator`` rule renders) merged by key;
  18 keys were moved by both sides (9 ``orchestrator`` renders, 3 ``a2a-delegation-gates`` rule
  renders, 6 ``AGENTS.md``). A fresh matrix render drifted on exactly those **18 of 1096** keys
  (renders verified to carry main's gate-3 sentence + depth row, G4's soft-gate ``max_depth`` row,
  ``TaskStop``, 8.11.1); patched **per entry** from ``render_matrix_hashes`` -- not via ``--write``.
  Net: 45 keys vs ``main``, 30 vs the G4 head. ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #1161 (G7 token diet, 2026-11-07, ``chore/token-diet``): ``rules/1-generic/branch-guard.md``
  keeps both anchored headings but trims ``## Guard-Terminologie`` to the two definitions and
  ``## Bekannte Grenzen`` to a pointer; the full text moved verbatim to
  ``docs/concepts/branch-guard-known-limits.md``. Exactly **9 of 1096 hashes moved; 0
  added/removed**: the three rule renders (``Claude/.claude/rules/branch-guard.md``
  ``504c5ceb…`` -> ``f231e99f…``, ``Continue/.continue/rules/branch-guard.md`` ``ba868b11…`` ->
  ``1489c60a…``, ``Copilot/.github/instructions/branch-guard.instructions.md`` ``f533e9cb…`` ->
  ``797d2250…``) and the six ``AGENTS.md`` embedding the rule (``Codex`` ``af21d605…`` ->
  ``01f721e1…``, ``Gemini`` ``a07ca418…`` -> ``dbe42e7d…``, ``KimiCode`` ``bbdf7721…`` ->
  ``15bf6db1…``, ``Mammouth`` ``faff25fb…`` -> ``0b7db94b…``, ``Opencode`` ``441342f4…`` ->
  ``1d388688…``, ``ZCode`` ``7427ae46…`` -> ``811090f6…``). Patched **per entry** from
  ``render_matrix_hashes`` -- not via ``--write``. AC-T4: ac01 ``9df232ba…`` -> ``7c993f7f…``;
  ``slimming-golden``/``compact-golden`` unchanged. ``AC01_EXCEPTIONS`` is NOT extended.
- Issue #1161 step 2 (G7, compact ``route_intent`` JSON): ``render_routing_tool_definition``
  serializes the ``json`` format with ``separators=(",", ":")`` instead of ``indent=2`` (same
  data, the block becomes one line; -18,839 B per matrix orchestrator). Exactly **4 of 1096
  hashes moved; 0 added/removed** -- the orchestrator renders of the four ``json`` providers
  (``Claude/.claude/agents/orchestrator.md`` ``9d6de73b…`` -> ``9ce45f0b…``,
  ``Codex/.codex/agents/orchestrator.toml`` ``67070c9a…`` -> ``96136789…``,
  ``Gemini/.gemini/agents/orchestrator.md`` ``9774d27d…`` -> ``695cbaa3…``,
  ``Opencode/.opencode/agents/orchestrator.md`` ``6962a82b…`` -> ``7cbfaedd…``). YAML-format
  providers unchanged; the MATRIX entry of ``generated-file-hashes.json`` is unchanged (the repo's own ``.meta-config/generated-file-hashes.json`` changes by 3 entries). Patched
  **per entry** from ``render_matrix_hashes`` -- not via ``--write``. ``slimming-golden``
  ``orchestrator.md``: only the JSON block re-serialized (L214-1887 -> one line, data equal);
  ``compact-golden`` unchanged (line block, no JSON). AC-T4: ac01 ``7c993f7f…`` -> ``a75074b1…``,
  slimming ``6598edb7…`` -> ``59224e04…``. ``AC01_EXCEPTIONS`` is NOT extended.
- Issue #1190 T9 (orchestrator topology, AC-17): the singleton guard block is topology-aware; in the
  Opencode matrix project the orchestrator is derived `primary`, so exactly **1 of 1096 hashes moved;
  0 added/removed**: ``Opencode/.opencode/agents/agent-meta-manager.md`` ``c660ad41…`` -> ``82729745…``
  (only the first bullet: "der **ist** der Session-Einstieg" instead of "der vom `main_chat` gespawnte").
- Issues #1180/#1000 (2026-11-12): **24 of 1096 hashes moved; 0 added/removed**. #1180 inlined the core limits
  and dropped the ``docs/concepts`` pointers in ``a2a-delegation-gates``/``branch-guard``/``repo-containment``
  (3 Claude + 3 Continue + 3 Copilot rule files + ``AGENTS.md`` of the six AGENTS.md providers); #1000 added one
  ``spec-plan-workflow`` bullet that is inlined into the orchestrator artifact (9 providers). Re-written via
  ``--write``; the ``topology-golden``/``active-set-prose`` a2a fixtures lost the same pointer text.
- #1180 REQUIREMENTS_DOC_REF gate (2026-11-13): **14 of 1096 hashes moved; 0 added/removed**. The gate changes
  ``CLAUDE.md`` (Claude) / ``AGENTS.md`` (Codex, Gemini, KimiCode, Mammouth, Opencode, ZCode) of the scratch
  projects and, as a consequence, their ``.meta-config/context-hashes.json`` (7 + 7). Re-written via ``--write``.
- git agent sentinel doc (2026-11-13): template-git 2.1.3 -> 2.1.4; only the section-0 identity text changed
  (agent_id vs. role, mutation gate always blocks, sentinel bypasses no protection). Only git artifacts
  of all providers and the matching AGENTS-free managed-file hashes move; re-written via ``--write``;
  ``AC01_EXCEPTIONS`` is NOT extended.
- Batch3 PR2 (``orchestrator-guard-impl.sh`` 1.11.0 -> 1.12.0, 2026-11-16): exactly 2 of 1096 hashes moved
  (``Claude/.claude/hooks/orchestrator-guard-impl.sh``, ``Gemini/.agents/hooks/orchestrator-guard-impl.sh``);
  re-written via ``--write`` with a diff gate (only those two lines changed). AC-T4 digest
  ``166ae303…`` -> ``ea9ea6cb…``; slimming/compact-golden unchanged. ``AC01_EXCEPTIONS`` is NOT extended.
- Release 2.0.0-beta.9 (VERSION bump 2.0.0-beta.8 -> 2.0.0-beta.9): only version strings in the rendered
  entry files, agent headers and the dependent sidecars changed (82 of 1096 hashes; 0 added/removed;
  the seven role templates that embed ``AGENT_META_VERSION``, the nine copied ``project.yaml`` files whose
  ``agent-meta-version`` pin the sync cross-checks against the checkout ``VERSION`` instead of rewriting it
  (warning on divergence, #1390), the entry files, ``context-hashes.json``, ``config.yaml`` and
  ``copilot-instructions.md``; ``generated-file-hashes.json`` follows the version it embeds). No
  substantive render change; ``AC01_EXCEPTIONS`` is NOT extended. Manifest regenerated with ``--write``
  on the release branch (diff verified: identical 1096-key set, exactly the 82 version-bearing entries
  changed). Because ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree (recomputed from the fixture bytes:
  ``ea9ea6cb…`` -> ``db73f601…``); ``compact-golden`` (the ``agent-meta vX`` stamp) was re-pinned to
  ``4ac22975…``; ``slimming-golden`` was re-verified as unchanged. The meta-optimizer fixture pins and the
  compact-golden version stamp were bumped beta.8 -> beta.9 in the same release fix.
- Issue #1186 T10 (2026-11-17, artifact vars): the 10 non-SE agent templates now route their
  artifact paths through ``{{ARTIFACT_*}}`` vars, so their rendered artifacts and the matrix project's new
  artifact-directory placeholders move. Re-generated via ``--write``: **81 of the 1096 original hashes
  moved + 108 keys added** (the 10 templated roles and their ``.toml`` sidecars across all providers, plus
  one ``docs/*/.gitkeep`` per artifact directory per provider; 1204 keys total); 0 removed. No other render
  changed; ``AC01_EXCEPTIONS`` is NOT extended. Because ``hashes.json`` is the only ``ac01-baseline`` file,
  its AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree (``db73f601…`` ->
  ``090cfabe…``); ``slimming-golden`` was re-pinned separately (8 role goldens) to ``d8c20af6…``;
  ``compact-golden`` stayed unchanged (``4ac22975…``).
- Issue #1186 T12 (2026-11-17, audit-role artifact matrix): the four audit-role templates route their
  long-report artifact path from ``{{TMP_SINK_PATH}}`` to ``{{ARTIFACT_AUDITS_DIR}}`` and take patch bumps
  (``ai-security-guardian`` 1.4.1 -> 1.4.2, ``app-lifecycle-governor`` 1.4.1 -> 1.4.2,
  ``prompt-governor`` 1.5.2 -> 1.5.3, ``security-auditor`` 2.8.0 -> 2.8.1). Re-generated via ``--write``:
  exactly **36 of 1204 hashes moved; 0 added/removed** (the 4 roles x 9 providers; the manifest's
  ``generated-file-hashes.json`` keys are path-set-only and unchanged). No other render changed;
  ``AC01_EXCEPTIONS`` is NOT extended. AC-T4: ac01 ``090cfabe…`` -> ``7d92667b…``;
  ``slimming-golden`` re-pinned separately (app-lifecycle-governor golden); ``compact-golden`` unchanged.
- Issue #1300 (2026-11-18, speech-mode embed): the schema description of ``speech-mode`` in
  ``config/project-config.schema.json`` changed, which is embedded in the rendered ``.meta-config/project.yaml``.
  Patched **per entry**: exactly **9 of 1182 hashes moved (the 9 ``.meta-config/project.yaml``, one per provider); 0
  added/removed**. No other render changed; ``AC01_EXCEPTIONS`` is NOT extended. Hashes recomputed with the
  harness's own ``_hash_file``. AC-T4: ac01 ``e3f2cd50…`` -> ``9cee45b8…``; ``slimming-golden`` and
  ``compact-golden`` unchanged.
- Issue #1247 (2026-11-19, commit trailer rule line): ``rules/1-generic/commit-conventions.md``
  gains one trailer line. Patched **per entry**: exactly **9 of 1182 hashes moved; 0 added/removed**
  -- the three ``commit-conventions`` rule renders (Claude/Continue/Copilot) and the six ``AGENTS.md``
  that embed the rules text (Codex/Gemini/KimiCode/Mammouth/Opencode/ZCode). No other render changed;
  ``AC01_EXCEPTIONS`` is NOT extended. Hashes recomputed with the harness's own ``_hash_file`` via
  ``render_matrix_hashes``. AC-T4: ac01 ``9cee45b8…`` re-pinned to the rebaselined tree;
  ``compact-golden`` re-pinned separately (the embedded trailer line); ``slimming-golden`` unchanged.
- Issue #1307 (2026-11-19, git sentinel scope for gh-only calls): the provider variables
  ``GIT_SENTINEL_SCOPE_BLOCK`` / ``GIT_SENTINEL_BASH_RULE`` let the Claude render of ``git.md``
  (capability ``hook-agent-id``) omit the sentinel line for `gh`-only Bash calls. Patched
  **per entry**: exactly **1 of 1182 hashes moved** (``Claude/.claude/agents/git.md``); 0
  added/removed, every other provider byte-identical (AC-2). Hash recomputed with the harness's
  own ``_hash_file`` from a full ``render_matrix_hashes`` run — not via ``--write``.
  ``AC01_EXCEPTIONS`` is NOT extended. AC-T4: ac01 ``9cee45b8…`` -> ``3e389da2…``;
  ``slimming-golden`` re-pinned separately (git golden + README diff manifest); ``compact-golden``
  unchanged.
- PR #1309 (2026-11-19, ``feat/scenario-profile-release-gate``): the new built-in ``scenario-suite``
  release gate hook is rendered by both hook-writing providers. Re-generated via ``--write``: exactly
  **8 drift entries; 0 removed** (1182 -> 1184 manifest keys) -- 4 per provider (Claude
  ``.claude/hooks/release-gates``, Gemini ``.agents/hooks/release-gates``): ``.agent-meta-managed``
  and ``.sha256-checksums`` (changed), ``scenario-suite.sh`` (added) and
  ``.meta-config/generated-file-hashes.json`` (changed). No other render changed;
  ``AC01_EXCEPTIONS`` is NOT extended. AC-T4: ac01 ``9cee45b8…`` -> ``8cce5989…``;
  ``slimming-golden`` and ``compact-golden`` unchanged. The ``scenario-suite.sh`` header comment was
  then reworded to drop its inline ``project.yaml`` reference (the value is sync-time baked, no runtime
  config read); re-ran ``--write`` again with still exactly **8 drift entries; 0 removed**. Final AC-T4:
  ac01 ``8cce5989…`` -> ``f5802ab2…``; ``slimming-golden`` and ``compact-golden`` unchanged. This entry
  now reflects the merged state (Issue #1307 + PR #1309); see the merged AC-T4 chain in
  ``tests/test_opencode_v2_surface.py``.

- Bundle 2 (admin-ui start mode, 2026-11-21): rebaseline after merging main ``fe768556`` into
  ``feat/wave7-phase-i-bundle``. The only render change is the edited ``commands/1-generic/admin.md``:
  exactly the 7 admin command renders drifted (Claude, Continue, Copilot, Gemini, Mammouth, Opencode,
  ZCode; ``admin.prompt.md``/``admin.toml`` provider suffixes) -- 7 of 1195 hashes; 0 added/removed.
  No agent/rule artifact, ``AGENTS.md``, ``context-hashes.json`` or golden content changed;
  ``AC01_EXCEPTIONS`` is NOT extended. AC-T4: ac01 ``d2b5268c…`` -> ``c0253e8b…``;
  ``slimming-golden`` and ``compact-golden`` unchanged. The repo's own
  ``.meta-config/generated-file-hashes.json`` was rebaselined minimally (6 admin keys only); its
  remaining 153 stale keys are a pre-existing main follow-up, documented/excluded in
  ``.github/workflows/validate.yml``.

- PR #1336 / issue #1181 (2026-11-22, commit-authority grant): rebaselined the 11 rendered
  hook/allowlist hashes after #1181 hardened ``hooks/1-generic/orchestrator-guard-impl.sh``
  (T16 grant sentinel, version kept 1.13.0; 2 hook renders: Claude + Gemini) and bumped the
  allowlist artifact to ``version: 2`` with ``authority_overrides`` (T4/T9; 9 provider renders).
  11 of 1195 hashes moved; 0 added/removed. No other artifact, ``AGENTS.md`` or golden changed;
  ``AC01_EXCEPTIONS`` is NOT extended. AC-T4: ac01 ``c0253e8b…`` -> ``ab13100f…``;
  ``slimming-golden`` and ``compact-golden`` unchanged. Same event is recorded in the AC-T4
  comment of ``tests/test_opencode_v2_surface.py``.

- #1329 (central golden rebaseline): #1329 added one provider-neutral "Measured evidence only"
  line inside ``<constraints>`` in seven execution roles (``code-reviewer``, ``developer``,
  ``devops-engineer``, ``e2e-tester``, ``git``, ``test-executor``, ``tester``). The line is rendered
  body content, so it legitimately changed the rendered output: **105 of 1195 hashes moved;
  0 added/removed** -- 63 role artifacts (7 roles x 9 providers) plus 42 Mammouth artifacts that
  this branch's provider-capability change also moved (pre-existing in the bundle, absorbed by
  the same re-render). The manifest was regenerated with this harness's own ``--write`` helper;
  ``AC01_EXCEPTIONS`` is NOT extended. Because ``hashes.json`` is the only ``ac01-baseline``
  file, its AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (recomputed from the fixture bytes with ``_fixture_tree_sha256``:
  ``1dc46604…`` -> ``b98ae9c0…``); ``slimming-golden`` and ``compact-golden`` are unchanged.
  The re-pin records the intended output, not a test fix.

- #1335 (central golden rebaseline): #1335 changed rendered output — git.md 2.2.1 ->
  2.2.2 with three `GIT_PAYLOAD_ATTRIBUTION` conditional blocks (variant C drops the
  sentinel; Claude renders variant C), and orchestrator-guard v1.14.1 -> 1.15.0
  (`EFFECTIVE_ROLE`, audit `attribution=`). **11 of 1195 hashes moved; 0 added/removed**
  — 9 git agent renders (one per provider) plus 2 `orchestrator-guard-impl.sh` renders
  (Claude + Gemini). The manifest was regenerated with this harness's own `--write`
  helper; `AC01_EXCEPTIONS` is NOT extended. Because `hashes.json` is the only
  `ac01-baseline` file, its AC-T4 digest in `tests/test_opencode_v2_surface.py`
  follows the rebaselined tree (recomputed from the fixture bytes with
  `_fixture_tree_sha256`: `b98ae9c0..` -> `f319c05f..`); `slimming-golden`,
  `compact-golden` and `topology-golden` are unchanged. The re-pin records the
  intended output, not a test fix.

- #1167/T21 (central golden rebaseline, 2026-11-23, ``fix/decision-points-bundle-20261123``):
  D-mandate gating extended to 24 roles; re-pin records intended rendered output. The branch
  also fixed the ``- {{#if …}}`` bullet form to ``{{#if …}}- `` in nine templates, so in the
  ``rapid-prototyping`` (off) matrix render the stray ``- `` prefix disappears. Exactly
  **45 of 1195 hashes moved; 0 added/removed** — five matrix-active roles (``data-engineer``,
  ``database-engineer``, ``devops-engineer``, ``refactoring-specialist``, ``ui-ux-designer``)
  x nine providers. No rule, ``AGENTS.md``, ``context-hashes.json`` or golden content drifted;
  the manifest was regenerated with this harness's own ``--write`` helper and the diff verified
  per key. ``AC01_EXCEPTIONS`` is NOT extended. Because ``hashes.json`` is the only
  ``ac01-baseline`` file, its AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows the
  rebaselined tree (recomputed from the fixture bytes with ``_fixture_tree_sha256``:
  ``f319c05f..`` -> ``3e80abe6..``). ``slimming-golden`` was re-pinned separately for the seven
  bullet-form goldens (its digest ``5db70169..`` -> ``1c26fbc9..``); ``compact-golden`` stayed
  unchanged. The re-pin records intended output, not a test fix.

- #T21: version bump after REQ-gating content change (2026-11-23, the 18 template PATCH
  bumps / based-on re-pins). Manifest regenerated with this harness's own ``--write`` helper:
  **90 of 1195 hashes moved; 0 added/removed** — ten matrix-active roles x nine providers.
  ``AC01_EXCEPTIONS`` is NOT extended. ``generated-file-hashes.json``/``context-hashes.json``
  are re-derived by the syncer from the render and not part of this manifest. AC-T4 digest
  followed via ``_fixture_tree_sha256`` (``3e80abe6..`` -> ``bdf5afa5..``). Re-pin records
  intended output, not a test fix.

- #1344 (subagent dispatch + orchestrator 8.12.5, PATCH bump): #1344 added legacy delegation
  keys so every non-Opencode provider renders byte-identically to the pre-change state; the
  only cross-provider delta is the orchestrator version line (8.12.4 -> 8.12.5) plus the
  intended Opencode PAL dispatch notes. Manifest regenerated with this harness's own
  ``--write`` helper: **13 of 1195 hashes moved; 0 added/removed** — the nine matrix-active
  orchestrator artifacts and the four Opencode ``pipeline-details/*.md`` files.
  ``AC01_EXCEPTIONS`` is NOT extended. AC-T4 digest recomputed via ``_fixture_tree_sha256``.
  Re-pin records intended output, not a test fix.
- #1245 (boundary wording in hook templates, 2026-11-29, ``chore/auto-batch-1``): the #1245
  boundary-wording change touched the hook templates rendered by Claude and Gemini, so exactly
  **14 of 1232 hashes moved; 0 added/removed** — the seven ``Claude/.claude/hooks`` renders
  (``auto-github-release.sh``, ``lib/hook_common.sh``, ``lifecycle-check.sh``,
  ``orchestrator-guard-impl.sh``, ``repo-containment-impl.sh``, ``sync-on-config-change.sh``,
  ``viz-log.sh``) and the seven ``Gemini/.agents/hooks`` counterparts (same seven names). No
  agent, rule, ``AGENTS.md``, ``context-hashes.json`` or golden content changed. The manifest was
  regenerated with this harness's own ``--write`` helper and the diff verified per key: exactly
  those 14 hook keys moved, nothing else. ``AC01_EXCEPTIONS`` is NOT extended. Because
  ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree (``c07671b1..`` ->
  ``90aa968b..``, recomputed from the fixture bytes with ``_fixture_tree_sha256``). Re-pin
  records intended output, not a test fix.
- #1393 (Authorization-header redaction in ``lib/hook_common.sh`` 1.13.0 -> 1.14.0, 2026-11-29,
  ``hooks/cluster-hooks-quickwins``): ``hook_redact_secrets`` now masks ``Authorization`` headers
  header-aware and per line (Bearer keeps its scheme, Basic/Digest/Negotiate/NTLM consume scheme
  and credential, already masked values stay byte-identical) and the generic key=value rule gained
  a negative lookahead. Only the shared hook lib changed, so exactly **2 of 1232 hashes moved; 0
  added/removed** — ``Claude/.claude/hooks/lib/hook_common.sh`` and
  ``Gemini/.agents/hooks/lib/hook_common.sh``. No agent, rule, ``AGENTS.md``,
  ``context-hashes.json`` or golden content changed. The manifest was regenerated with this
  harness's own ``--write`` helper and the diff verified per key: exactly those two keys moved.
  ``AC01_EXCEPTIONS`` is NOT extended. Because ``hashes.json`` is the only ``ac01-baseline`` file,
  its AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (``90aa968b..`` -> ``673f9e4b..``, recomputed from the fixture bytes with
  ``_fixture_tree_sha256``). Re-pin records intended output, not a test fix.
- PR #1399 (provider-literal neutralisation in ``agent-meta-manager``, PATCH ``1.28.0 ->
  1.28.1``, 2026-11-30): two body lines of the #1341 post-upgrade cleanup step lose their
  provider literals (``CLAUDE.md`` / ``AGENTS.md`` -> "the provider context files at the
  project root", ``.opencode/agent-meta-state.json`` -> "the provider's
  ``agent-meta-state.json``") so ``templates.provider-literal`` stays green. Exactly **9 of 1232
  hashes moved; 0 added/removed** — the per-provider ``agent-meta-manager`` artifact of all nine
  providers (``.md`` / ``.toml`` / ``.agent.md``). No rule, ``AGENTS.md``,
  ``context-hashes.json`` or other agent artifact changed, and ``AC01_EXCEPTIONS`` is NOT
  extended. The AC-T4 digests in ``tests/test_opencode_v2_surface.py`` follow the rebaselined
  ``ac01-baseline`` and ``slimming-golden`` trees. Re-pin records intended output, not a test
  fix.
- Release 2.0.0-beta.10 (VERSION bump 2.0.0 -> 2.0.0-beta.10, 2026-12-03, as beta.9): only version
  strings in the rendered entry files, agent headers and the dependent sidecars changed (**82 of 1232
  hashes; 0 added/removed**; the seven role templates that embed ``AGENT_META_VERSION``, the nine copied
  ``project.yaml`` files, the entry files, ``context-hashes.json``, ``config.yaml`` and
  ``copilot-instructions.md``). No substantive render change; ``AC01_EXCEPTIONS`` is NOT extended.
  Re-pinned once via ``scripts/rebaseline.py`` (one log entry; gate/verify/idempotent ok) after an
  isolated-copy dry-run whose line diff showed only version-stamp lines. AC-T4: ac01
  ``1790b5f3..`` -> ``ba9eeff9..``; ``compact-golden`` (``agent-meta vX`` stamp) ``07325d06..`` ->
  ``dca46248..``; ``slimming-golden`` and ``_GOLDEN_CORPUS_SHA256`` unchanged. The meta-optimizer
  fixture pins (``claude-*.yaml`` beta.9 -> beta.10, ``credentials`` project 2.0.0 -> beta.10) and
  the compact-golden stamp (2.0.0 -> beta.10) follow VERSION.
- #1461 (``agent-meta-manager`` 1.28.4 -> **2.0.0**, 2026-12-05, major: new mandatory sections):
  §10b's exit-code bullet now states that the exit code comes from findings only (skips never
  change it, they are named with reason + severity, and ``--strict-skips`` is the opt-in that
  raises runtime skips to WARNING); two unconditional sections were added — ``## 10c. Framework
  hygiene and clean handover`` (gate order, evidence rule, seven-row triage) and ``## 10d.
  Upstream repair path``; the optimizer section moved ``§10c`` -> ``## 10e.`` with its body
  byte-identical. Exactly **9 of 1232 hashes moved; 0 added/removed** — the per-provider
  ``agent-meta-manager`` artifact of all nine providers (``.md`` / ``.toml`` / ``.agent.md``).
  No rule, ``AGENTS.md``, ``context-hashes.json`` or other agent artifact changed, and
  ``AC01_EXCEPTIONS`` is NOT extended. Re-pinned once via ``scripts/rebaseline.py`` (one log
  entry; gate/idempotency ok, **verify skipped — pins checked manually**). AC-T4: ``ac01-baseline``
  ``1b2ccbd8..`` -> ``ff7ae09b..``,
  ``slimming-golden`` ``1f5ba69a..`` -> ``077c299a..``, ``compact-golden`` unchanged;
  ``_GOLDEN_CORPUS_SHA256`` ``721a6662..`` -> ``7be99d73..`` (the manager golden is part of the
  corpus). ``_IST_FULL``/``_IST_COMPACT`` untouched: the growth stayed inside the 4 KB tolerance.
- #1461 cycle 2 (DoD fix on PR #1469, 2026-12-05, ``agent-meta-manager`` 2.0.0 -> **2.0.1**,
  patch: the 2.0.0 contract text corrected): the
  clean-handover contract was corrected to the reviewed form — §10b now names the four skip
  reasons (``predicate`` / ``fixed-in`` / ``detector-unavailable`` / ``registry-invalid``) and the
  ``severity_source == "runtime"`` vs. ``severity_registry == "INFO"`` distinction; §10c carries
  the gate order ``--validate`` -> ``--check`` -> ``--doctor --json [--strict]`` -> triage plus the
  evidence rule; §10d carries the seven-row triage, the ``--strict-skips`` deprecation note and the
  four-value ``fix_owner`` table (the old ``## 10d. Upstream repair path`` was merged into it).
  Exactly **9 of 1232 hashes moved; 0 added/removed** — the per-provider ``agent-meta-manager``
  artifact of all nine providers. No rule, ``AGENTS.md``, ``context-hashes.json`` or other agent
  artifact changed, and ``AC01_EXCEPTIONS`` is NOT extended. Re-pinned via
  ``scripts/rebaseline.py``; **verify skipped; pins checked manually** (the helper ran with
  ``--skip-verify`` and its write mode refused the already-dirty artifacts, so every pin artifact
  was re-derived with the harness helpers ``render_matrix_hashes`` / ``_fixture_tree_sha256`` /
  ``_golden_corpus_digest``; this log carries ``verify: skipped`` rather than ``ok``). AC-T4:
  ``ac01-baseline`` ``ff7ae09b..`` -> ``96b7f64f..``, ``slimming-golden`` ``077c299a..`` ->
  ``611d7259..``, ``compact-golden`` unchanged; ``_GOLDEN_CORPUS_SHA256`` ``7be99d73..`` ->
  ``f8cf1663..``. ``_IST_FULL``/``_IST_COMPACT`` re-pinned from a fresh measurement
  (``measure_context_repin.py`` full + compact): the two new mandatory blocks exceed the 4 KB
  tolerance on ``always-loaded``/``harness-roster`` (+4,911 B roster per provider).

- Issue #1482 (secret-scan modes, 2026-12-07): `auto_commit.secret_scan_mode` renders a
  mode-specific scan sentence into every write-capable agent template, and the per-provider
  `.meta-config/auto-commit-allowlist.json` gains the `secret_scan_mode` key (the derived
  `secret_scan` boolean follows the mode). The provider matrix has no `auto_commit` block, so
  exactly **9 of 1239 hashes moved; 0 added/removed** -- the nine allowlist sidecars. No agent
  artifact, rule, `AGENTS.md` or `context-hashes.json` changed. Manifest regenerated with
  `python3 tests/test_ac01_render_identity.py --write` and the delta inspected (expected
  paths only); `AC01_EXCEPTIONS` is NOT extended. AC-T4 digest re-pinned via
  `scripts/rebaseline.py`.

- Release 2.0.0-beta.13 (VERSION bump 2.0.0-beta.12 -> 2.0.0-beta.13, 2026-12-08, PR #1500): only
  version strings moved -- exactly **82 of 1239 hashes; 0 added/removed** (the seven role templates
  that embed ``AGENT_META_VERSION`` x 9 providers, the nine copied ``project.yaml`` files, the entry
  files ``AGENTS.md``/``CLAUDE.md``/``copilot-instructions.md``/``.continue/config.yaml`` and the
  Claude ``context-hashes.json``). No substantive render change; ``AC01_EXCEPTIONS`` is NOT extended.
  The manifest was regenerated with this harness's own ``--write`` helper on a clean tree and the
  delta verified as 82 same-key single-line replacements. AC-T4: ``ac01-baseline`` ``f913f4a8..`` ->
  ``a6c1896a..``; ``compact-golden`` (``agent-meta vX`` stamp) ``459ca372..`` -> ``d535d0d8..``;
  ``slimming-golden`` unchanged (``49315cb0..``). Re-pin records intended output, not a test fix.

- Issue #1176 (orchestrator waiting-handback contract, 2026-12-08,
  ``feat/1176-orchestrator-waiting-handback``; spec
  ``docs/specs/2026-12-08-orchestrator-handback-waiting-spec.md``): the
  orchestrator §7 barrier rules, the wait strategy and the output contract now
  define the ``HANDOFF_STATE: waiting | final`` hand-back. The new text renders
  only for providers with the ``subagent-background: always`` capability
  (Opencode in the matrix), so exactly **1 of 1239 hashes moved; 0
  added/removed** -- ``Opencode/.opencode/agents/orchestrator.md``
  (``ee8ad166…`` -> ``4589c84d…``). No rule, ``AGENTS.md``,
  ``context-hashes.json`` or other agent artifact changed; ``AC01_EXCEPTIONS``
  is NOT extended. The manifest was patched **per entry** (1 single-line
  replacement, 1239 of the 1241 lines untouched) -- not via ``--write`` --
  after recomputing the digest from the rendered file bytes with the harness's
  own ``_hash_file``. Because ``hashes.json`` is the only ``ac01-baseline``
  file, its AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows the
  rebaselined tree (recomputed from the fixture bytes: ``a6c1896a…`` ->
  ``f4b820b0…``); ``slimming-golden`` and ``compact-golden`` were re-verified
  as unchanged. The two Opencode ``topology-golden`` orchestrator fixtures were
  regenerated with the documented ``render_orchestrator`` generators (see the
  rebaseline notes in the two topology test modules). The ``_IST_FULL`` /
  ``_IST_COMPACT`` Opencode/orchestrator pins were re-pinned from the
  ``measure_context_repin.py`` measurement (+1,945 B each, new HANDOFF_STATE
  contract).

- Issue #1176 PR2 (waiting-handback rebaseline + version bump, 2026-12-08,
  ``chore/1176-rebaseline-version-changelog``; spec
  ``docs/specs/2026-12-08-orchestrator-handback-waiting-spec.md`` §13): the
  orchestrator version is bumped ``8.12.8`` -> ``8.13.0`` (Minor: additive,
  capability-gated contract extension; no removed field, no renamed variable),
  so only the release pins move. Exactly **9 of 1239 hashes changed; 0
  added/removed** -- the orchestrator artifact of every provider
  (``Claude/.claude/agents/orchestrator.md`` ``f40aa2ad…`` -> ``c71ca7d0…``,
  ``Codex/.codex/agents/orchestrator.toml``, ``Continue``, ``Copilot``
  ``.agent.md``, ``Gemini``, ``KimiCode``, ``Mammouth``,
  ``Opencode/.opencode/agents/orchestrator.md`` ``4589c84d…`` -> ``da27fa9a…``,
  ``ZCode``). No rule, ``AGENTS.md``, ``context-hashes.json`` or other agent
  artifact changed; ``AC01_EXCEPTIONS`` is NOT extended. The manifest was
  patched **per entry** (9 single-line replacements, 1232 of the 1241 lines
  untouched) -- not via ``--write`` -- after re-rendering the matrix with the
  harness's own ``render_matrix_hashes``. Because ``hashes.json`` is the only
  ``ac01-baseline`` file, its AC-T4 digest in ``tests/test_opencode_v2_surface.py``
  follows the rebaselined tree (``f4b820b0…`` -> ``5b597bdd…``);
  ``slimming-golden`` (``49315cb0…`` -> ``4dd17d18…``) and ``compact-golden``
  (``d535d0d8…`` -> ``6980128f…``) were re-pinned too: both moved by exactly
  the two release pins, regenerated through ``test_orchestrator_compact_sections``'s
  own renderer. The three ``topology-golden`` orchestrator fixtures
  (``derived-primary.opencode``, ``declared-primary``, ``declared-subagent``)
  were regenerated via ``render_orchestrator`` (version pin only). The
  ``_V1_ORCHESTRATOR_SHA256`` template-state pin in
  ``tests/test_opencode_v2_frontmatter_shape.py`` was re-measured
  (``f3cba321…`` -> ``80c8b9b2…``). Context budgets are unchanged:
  ``8.12.8`` and ``8.13.0`` have the same length, and
  ``measure_context_repin.py`` reports no over-tolerance entry in both
  profiles.

- Issue #1379 (issue-body drift check, 2026-12-08,
  ``improvement/1379-issue-body-drift-2026-12-08``; spec
  ``docs/specs/2026-12-08-issue-body-drift-1379-spec.md``): the
  ``issue-lifecycle`` rule gained the checkbox-sync-on-merge convention and the
  repo-relative citation obligation. The rule is always-loaded, so exactly
  **9 of 1239 hashes moved; 0 added/removed** -- the three separate rule files
  (``Claude/.claude/rules/issue-lifecycle.md``,
  ``Continue/.continue/rules/issue-lifecycle.md``,
  ``Copilot/.github/instructions/issue-lifecycle.instructions.md``) and the six
  ``AGENTS.md`` entry files that embed it (``Codex``, ``Gemini``, ``KimiCode``,
  ``Mammouth``, ``Opencode``, ``ZCode``). No agent artifact,
  ``context-hashes.json`` or other rule changed; ``AC01_EXCEPTIONS`` is NOT
  extended. Rebaselined via ``scripts/rebaseline.py`` (``--steps
  ac01,digests``, ``--expect-key "*/AGENTS.md"``); the write run's ``--json``
  report lists exactly those nine keys, and the six ``AGENTS.md`` keys are the
  rule-to-entry-file mapping (the rule source derives only the
  ``issue-lifecycle`` stem). AC-T4: ``ac01-baseline`` ``5b597bdd…`` ->
  ``75894bda…``; ``slimming-golden`` and ``compact-golden`` unchanged.
  ``_IST_FULL``/``_IST_COMPACT`` re-pinned from ``measure_context_repin.py``
  (full + compact): the rule text adds ~0.9 KB per always-loaded context.

- Issue #1278 (report-contract lazy rule, 2026-12-09,
  ``improvement/1278-report-contract-2026-12-08``): the new always-on rule adds
  ``report-contract`` artifacts for the three providers with a native rules dir
  (``Claude/.claude/rules/report-contract.md``,
  ``Continue/.continue/rules/report-contract.md``,
  ``Copilot/.github/instructions/report-contract.instructions.md``) plus their
  managed indexes, the shared ``AGENTS.md`` of the six AGENTS.md providers (one
  lazy-pointer list entry) and the dependent ``generated-file-hashes.json``
  entries. Manifest regenerated with the harness's own ``--write`` helper; no
  other hash moved.

- Issue #1337 (approval delegation for spec/plan status, 2026-12-09,
  ``improvement/approval-delegation-2026-12-09``): the default ``user-only``
  matrix strips every new ``{{#if SPEC_PLAN_APPROVAL_DELEGATED}}`` block, so only
  the four template version bumps move hashes -- ``orchestrator`` 8.14.0,
  ``concept-specifier`` 1.5.0, ``concept-reviewer`` 1.10.0 and ``validator``
  4.9.0 (validator is not part of this matrix). 27 hashes changed (3 roles x 9
  provider keys); manifest regenerated with ``scripts/rebaseline.py`` and the
  ``slimming-golden``/``compact-golden``/``topology-golden`` orchestrator pins
  plus the fixture-tree digests rebaselined with the same reason. No other hash
  moved.

- Issue #1528 (hook kernel steps 2+3; ``hook_common.sh`` 1.15.0, both graphify
  guards 1.2.1): ``hook_common.sh`` gains the kernel adapter surface
  (``hook_norm_event`` / ``hook_decision_exit``) and the graphify guards replace
  ``# provider: Claude`` with ``# requires: claude-code-json``. **4 of 1242
  hashes moved; 0 added/removed** -- the two ``lib/hook_common.sh`` renders
  (``Claude/.claude/hooks`` and ``Gemini/.agents/hooks``; one identical render,
  the lib carries no placeholder) and the two Claude-only graphify guards. No
  agent/rule artifact, ``AGENTS.md``, ``context-hashes.json`` or golden content
  changed. The manifest was regenerated with the harness's own ``--write``
  helper; ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #1278 follow-up (report-contract wired into the audit roles): each role
  whose ``handoff.output_contract`` is an audit report (``ai-security-guardian``,
  ``app-lifecycle-governor``, ``dependency-auditor``, ``log-analyzer``,
  ``risk-based-audit-planner``, ``template-auditor``) gains one
  ``report-contract`` reference line, and the rule text gains the documented
  ``DRAFT`` alias. **63 of 1242 hashes moved; 0 added/removed** -- the six
  per-provider agent artifacts (6 x 9), the three native rule renders
  (``Claude/.claude/rules/report-contract.md``,
  ``Continue/.continue/rules/report-contract.md``,
  ``Copilot/.github/instructions/report-contract.instructions.md``) and the six
  ``AGENTS.md`` entry files that embed the rule. Manifest patched per entry with
  the harness's own ``_hash_file``; ``_FIXTURE_TREES['ac01-baseline']`` re-pinned
  via ``step_digests`` (``d3ee8b9b..`` -> ``36973b9d..``). ``AC01_EXCEPTIONS`` is
  NOT extended.

- Issue #1279 (checkpoint/progress read side + BARRIER trigger): the
  ``orchestrator`` template documents the concrete ``--checkpoint`` BARRIER
  trigger, the writer-responsibility table and the ``--progress-report`` read
  command (8.14.0 -> 8.15.0). **9 of 1242 hashes moved; 0 added/removed** -- the
  nine per-provider orchestrator agent artifacts only (Claude, Codex, Continue,
  Copilot, Gemini, KimiCode, Mammouth, Opencode, ZCode). No other render,
  ``AGENTS.md`` or ``generated-file-hashes.json`` key changed. Manifest patched
  per entry from ``render_matrix_hashes``; ``_FIXTURE_TREES['ac01-baseline']``
  re-pinned via ``step_digests``. ``AC01_EXCEPTIONS`` is NOT extended.

- Ask-user tool (#1113) version bump (``2.0.0-beta.14`` -> ``2.0.0-beta.15``):
  the VERSION bump changes only the embedded ``AGENT_META_VERSION`` strings.
  **91 of 1242 hashes moved; 0 added/removed** -- the per-provider agent
  artifacts whose templates embed the version, the entry files
  (``AGENTS.md`` for Gemini/Opencode/Codex/ZCode/KimiCode/Mammouth,
  ``CLAUDE.md``, ``copilot-instructions.md``, ``.continue/config.yaml``) and
  the rendered ``.meta-config/project.yaml``/``context-hashes.json`` pins.
  Reverting VERSION to ``2.0.0-beta.14`` made the harness pass again, proving the
  remainder is byte-identical. Manifest regenerated with the harness's own
  ``--write`` helper; ``_FIXTURE_TREES['ac01-baseline']`` re-pinned via
  ``step_digests`` (``ac2eac69..`` -> ``7326a1ea..``). ``AC01_EXCEPTIONS`` is
  NOT extended.

- Project-owned rules (#1349) version bump (``2.0.0-beta.15`` ->
  ``2.0.0-beta.16``): same class as the ask-user bump -- the VERSION bump
  changes only the embedded ``AGENT_META_VERSION`` strings. **82 of 1242 hashes
  moved; 0 added/removed** -- agent artifacts embedding the version, entry
  files and the rendered ``.meta-config/project.yaml``/``context-hashes.json``
  pins. Manifest regenerated with the harness's own ``--write`` helper;
  ``_FIXTURE_TREES['ac01-baseline']`` re-pinned via ``step_digests``
  (``7326a1ea..`` -> ``3ea717a8..``, ``compact-golden``
  ``d85ae3ec..`` -> ``6a6e732d..``). ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #1530 (subagent lifecycle hook, ``hooks/1-generic/subagent-lifecycle.sh``
  v1.0.0): the new hook script is shipped to every hook-capable provider
  (Claude ``.claude/hooks/``, Gemini ``.agents/hooks/``) even while it is
  unregistered, so its two copies, both ``.agent-meta-managed`` indexes and both
  per-provider ``.meta-config/generated-file-hashes.json`` moved. **6 hashes
  changed; 0 removed.** Registration artifacts are unchanged (all three
  capability flags default ``false``). ``_FIXTURE_TREES['ac01-baseline']``
  re-pinned via ``step_digests`` (``e738bd70..`` -> ``555d9271..``).
  ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #1533 (Claude mechanics: ``PreCompact``/``ConfigChange`` hooks,
  exec-form writer, permission flag): the two new hook scripts
  (``pre-compact-checkpoint.sh``, ``config-change-guard.sh``) and the updated
  ``subagent-lifecycle.sh`` are shipped to every hook-capable provider
  (Claude ``.claude/hooks/``, Gemini ``.agents/hooks/``) even while
  unregistered, so the hook copies, both ``.agent-meta-managed`` indexes and
  both per-provider ``.meta-config/generated-file-hashes.json`` moved.
  Registration artifacts are unchanged (all four capability flags default
  ``false``; the exec-form writer and the permission merge only act under
  opt-in). ``_FIXTURE_TREES['ac01-baseline']`` re-pinned via ``step_digests``
  (``555d9271..`` -> ``da7be496..``). ``AC01_EXCEPTIONS`` is NOT extended.

- Review findings on the #1530/#1531/#1533 batch: the shared
  ``hook_project_root`` moved into ``lib/hook_common.sh`` (1.16.0, dirname
  fixed-point break), the PreCompact checkpoint writer became the deployable
  ``lib/hook_precompact_checkpoint.py`` and writes below ``pre-compact/``.
  The three hook scripts (version/changelog) and both providers' hook lib
  re-rendered: **14 hashes changed; 2 added** (the two
  ``lib/hook_precompact_checkpoint.py`` renders; no removals). Registration
  artifacts are unchanged (all flags stay ``false`` by default).
  ``_FIXTURE_TREES['ac01-baseline']`` re-pinned via ``step_digests``
  (``da7be496..`` -> ``ed061c14..``). ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #1535 (Antigravity mechanics, adapter v1.4.0): only
  ``hooks/1-generic/antigravity-json-adapter.sh`` changed (Stop block verdict ->
  ``decision: continue`` with ``continuationActive`` -> ``stop_hook_active``;
  SessionStart context -> ``injectSteps``). It is protocol-scoped to
  ``antigravity-hooks-json``, so exactly one deployed copy moved:
  ``Gemini/.agents/hooks/antigravity-json-adapter.sh``. **1 hash changed; 0
  added/removed.** Registration artifacts are unchanged (all seven new
  capability flags default ``false``; ``SessionStart`` joins the flat handler
  shape, the new events register nothing without opt-in).
  ``_FIXTURE_TREES['ac01-baseline']`` re-pinned via ``step_digests``
  (``ed061c14..`` -> ``601abced..``). ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #1579 (antigravity-json-adapter v1.4.1): only
  ``hooks/1-generic/antigravity-json-adapter.sh`` changed (inline Python moved
  from double-quoted ``-c`` strings to single-quoted heredocs, payload/reason
  via fd 3; comment-only backtick expansion eliminated). It is protocol-scoped
  to ``antigravity-hooks-json``, so exactly one deployed copy moved:
  ``Gemini/.agents/hooks/antigravity-json-adapter.sh``. **1 hash changed; 0
  added/removed** (``350b176d..`` -> ``7594079d..``). Registration artifacts
  are unchanged. ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #1546 (context-roster reduction: agent descriptions trimmed): every
  changed template carries a frontmatter ``description`` change only (95
  templates, verified line-by-line against ``git diff``). Descriptions are
  final, so the manifest was regenerated with the harness's own ``--write``
  helper and the delta verified per key against the previous manifest:
  **567 of 1250 hashes moved; 0 added/removed** -- exactly 63 agent artifacts
  x 9 providers, every changed key an ``*/agents/*`` file. No rule, command,
  hook, ``AGENTS.md``, ``generated-file-hashes.json`` or ``context-hashes.json``
  key changed. ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #783 (configurable merge policy + guard hooks): the hook changes
  (``hook_guard_policy.py``, ``hook_guard_scan.py``, ``orchestrator-guard-impl.sh``)
  are rendered by both hook-capable providers, so exactly **6 of 1265 hashes
  moved; 0 added/removed** -- the three ``Claude/.claude/hooks`` renders and the
  three ``Gemini/.agents/hooks`` counterparts. No agent, rule, ``AGENTS.md``,
  ``context-hashes.json`` or golden content changed (the orchestrator merge-policy
  block is gated and the default render is byte-identical). The manifest was
  regenerated with ``scripts/rebaseline.py`` (``--steps ac01,digests``); the diff
  gate verified exactly those six hook keys. ``AC01_EXCEPTIONS`` is NOT extended.
  Because ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree (recomputed
  from the fixture bytes with ``_fixture_tree_sha256``: ``271957be..`` ->
  ``9fb8e805..``). Re-pin records intended output, not a test fix.

- Issue #1591 (sink symlink containment): only
  ``hooks/1-generic/lib/hook_containment_path.py`` changed. It is rendered by
  both hook-capable providers, so exactly **2 of 1265 hashes moved; 0
  added/removed** -- ``Claude/.claude/hooks/lib/hook_containment_path.py`` and
  ``Gemini/.agents/hooks/lib/hook_containment_path.py``. No template, rule,
  agent, ``AGENTS.md``, ``context-hashes.json`` or golden content changed. The
  manifest was regenerated with ``scripts/rebaseline.py`` (``--steps
  ac01,digests``); the diff gate verified exactly those two hook keys. Because
  ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (``_FIXTURE_TREES['ac01-baseline']`` re-pinned via ``step_digests``:
  ``9fb8e805..`` -> ``fe31ba09..``). ``AC01_EXCEPTIONS`` is NOT extended.
  Re-pin records intended output, not a test fix.

- Issue #1592 (security cluster): ``hooks/1-generic/repo-containment-impl.sh``
  and ``hooks/1-generic/lib/hook_containment_shell.py`` changed. Both are
  rendered by both hook-capable providers, so exactly **4 of 1265 hashes moved;
  0 added/removed** -- the two ``Claude/.claude/hooks`` renders and their two
  ``Gemini/.agents/hooks`` counterparts. No template, rule, agent,
  ``AGENTS.md``, ``context-hashes.json`` or golden content changed. The manifest
  was regenerated with ``scripts/rebaseline.py`` (``--steps ac01,digests``);
  the diff gate verified exactly those four hook keys. Because ``hashes.json``
  is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (``_FIXTURE_TREES['ac01-baseline']`` re-pinned via ``step_digests``:
  ``fe31ba09..`` -> ``1d2fbcd9..``). ``AC01_EXCEPTIONS`` is NOT extended.
  Re-pin records intended output, not a test fix.

- Issue #1592 (correctness cluster): ``hooks/1-generic/lib/hook_gate_artifact_freshness.py``
  changed. It is rendered by both hook-capable providers, so exactly **2 of 1265
  hashes moved; 0 added/removed** -- ``Claude/.claude/hooks/lib/hook_gate_artifact_freshness.py``
  and ``Gemini/.agents/hooks/lib/hook_gate_artifact_freshness.py``. No template,
  rule, agent, ``AGENTS.md``, ``context-hashes.json`` or golden content changed.
  The manifest was regenerated with ``scripts/rebaseline.py`` (``--steps
  ac01,digests``); the diff gate verified exactly those two hook keys. Because
  ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (``_FIXTURE_TREES['ac01-baseline']`` re-pinned via ``step_digests``:
  ``1d2fbcd9..`` -> ``577c5879..``). ``AC01_EXCEPTIONS`` is NOT extended.
  Re-pin records intended output, not a test fix.

- Issue #1211 (issue-conventions default flip): the default flip renders the
  taxonomy into the four issue-creating roles and generates ``docs/issue-labels.md``
  per project; the legacy role blocks are deleted. Exactly **54 of 1274 hashes
  moved; 9 added** -- per provider (9): the four role renders
  (``feedback``, ``meta-feedback``, ``bug-feature-analyzer``, ``git``), the
  dependent ``.meta-config/generated-file-hashes.json`` and the newly generated
  ``docs/issue-labels.md``. No rule, hook, ``AGENTS.md`` or
  ``context-hashes.json`` changed. The manifest was regenerated with
  ``scripts/rebaseline.py`` (``--steps ac01,digests``); the diff gate verified
  exactly those 54 keys. Because ``hashes.json`` is the only ``ac01-baseline``
  file, its AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows the
  rebaselined tree (``_FIXTURE_TREES['ac01-baseline']`` re-pinned via
  ``step_digests``: ``577c5879..`` -> ``0ffb46b9..``); ``slimming-golden`` was
  rebaselined separately (four role goldens + README manifest;
  ``a4fc0da9..`` -> ``4336485a..``); ``compact-golden`` unchanged.
  ``AC01_EXCEPTIONS`` is NOT extended.
  Re-pin records intended output, not a test fix.

- Issue #1211 (issue-labels doc header): ``docs/issue-labels.md`` now carries a
  deterministic header built from the configured project name, so the 9
  generated ``<Provider>/docs/issue-labels.md`` renders changed. Exactly **9 of
  1274 hashes moved; 0 added/removed** -- one per provider (9). No template,
  rule, agent, hook, ``AGENTS.md``, ``context-hashes.json`` or golden content
  changed. The manifest was regenerated with ``scripts/rebaseline.py``
  (``--steps ac01,digests --expect-key '*docs/issue-labels.md'``); the diff
  gate verified exactly those 9 keys. Because ``hashes.json`` is the only
  ``ac01-baseline`` file, its AC-T4 digest in ``tests/test_opencode_v2_surface.py``
  follows the rebaselined tree (``_FIXTURE_TREES['ac01-baseline']`` re-pinned via
  ``step_digests``: ``0ffb46b9..`` -> ``f9b928f3..``); ``slimming-golden`` and
  ``compact-golden`` unchanged. ``AC01_EXCEPTIONS`` is NOT extended.
  Re-pin records intended output, not a test fix.

- Issue #1256 (P6 green 2026-12-16, runtime-gate MODE=enforce/STRICT=true):
  ``agent-meta-manager`` 2.0.3 -> 2.0.4 (§10f) changed exactly **9 of 1274
  hashes; 0 added/removed** -- the per-provider ``agent-meta-manager`` renders.
  No other render changed. The manifest was regenerated with
  ``scripts/rebaseline.py`` (``--steps ac01,standalone,sync,digests``); the
  diff gate verified exactly those keys. ``slimming-golden`` re-pinned for the
  manager golden + README manifest and ``ac01-baseline`` for the 9 hashes;
  ``_FIXTURE_TREES`` follows (``ac01-baseline`` ``f9b928f3..`` ->
  ``525786e1..``; ``slimming-golden`` ``4336485a..`` -> ``be33f7c9..``;
  ``compact-golden`` unchanged). ``AC01_EXCEPTIONS`` is NOT extended.
  Re-pin records intended output, not a test fix.

- Issue #1593 batch 2 (error handling): ``hooks/1-generic/lib/hook_guard_artifact.py``
  and ``hooks/1-generic/lib/hook_guard_policy.py`` changed. Both are rendered by
  both hook-capable providers, so exactly **4 of 1274 hashes moved; 0
  added/removed** -- ``Claude/.claude/hooks/lib/hook_guard_artifact.py``,
  ``Claude/.claude/hooks/lib/hook_guard_policy.py``,
  ``Gemini/.agents/hooks/lib/hook_guard_artifact.py``,
  ``Gemini/.agents/hooks/lib/hook_guard_policy.py``. No template, rule, agent,
  ``AGENTS.md``, ``context-hashes.json`` or golden content changed. The manifest
  was regenerated with ``scripts/rebaseline.py`` (``--steps ac01,digests
  --expect-key '*hooks/lib/hook_guard_artifact.py' --expect-key
  '*hooks/lib/hook_guard_policy.py'``); the diff gate verified exactly those
  four hook keys. Because ``hashes.json`` is the only ``ac01-baseline`` file,
  its AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows the
  rebaselined tree (``_FIXTURE_TREES['ac01-baseline']`` re-pinned via
  ``step_digests``: ``525786e1..`` -> ``17e73b7b..``); ``slimming-golden`` and
  ``compact-golden`` unchanged. ``AC01_EXCEPTIONS`` is NOT extended.
  Re-pin records intended output, not a test fix.

- Issue #1594 (style/doc cluster): ``hooks/1-generic/lib/hook_containment_config.py``
  changed. It is rendered by both hook-capable providers, so exactly **2 of 1274
  hashes moved; 0 added/removed** -- ``Claude/.claude/hooks/lib/hook_containment_config.py``
  and ``Gemini/.agents/hooks/lib/hook_containment_config.py``. No template, rule,
  agent, ``AGENTS.md``, ``context-hashes.json`` or golden content changed. The
  manifest was regenerated with ``scripts/rebaseline.py`` (``--steps ac01,digests
  --expect-key '*hooks/lib/hook_containment_config.py'``); the diff gate verified
  exactly those two hook keys (gate/idempotency ok, verify ok). The matching two
  entries in ``.meta-config/generated-file-hashes.json`` follow the sync. Because
  ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (``_FIXTURE_TREES['ac01-baseline']`` re-pinned via ``step_digests``:
  ``17e73b7b..`` -> ``e83a72e4..``); ``slimming-golden`` and ``compact-golden``
  unchanged. ``AC01_EXCEPTIONS`` is NOT extended. Re-pin records intended
  output, not a test fix.

- Issue #885 S5 (template-auditor role update, ``template-auditor`` 1.1.0 ->
  1.2.0): the role template gains the measured guard state (§4), the size-check
  references (§3.9), the audit-evidence path/block (§2) and the canonical report
  sentence (§6). **9 of 1274 hashes moved; 0 added/removed** -- the nine
  per-provider ``template-auditor`` agent renders only. No rule, entry file,
  ``AGENTS.md``, ``context-hashes.json`` or golden content changed.
  ``standalone/agents/template-auditor.md`` follows via the ``standalone`` step.
  Rebaselined via ``scripts/rebaseline.py`` (``--steps standalone,ac01,digests
  --expect-key '*template-auditor*'``); diff gate and verify green. AC-T4:
  ``_FIXTURE_TREES['ac01-baseline']`` re-pinned via ``step_digests``
  (``e83a72e4..`` -> ``ecabd11b..``); ``slimming-golden`` (role is not part of
  the 58 active goldens) and ``compact-golden`` unchanged. ``_IST_FULL``
  Opencode/always-loaded re-pinned (666,908 -> 671,998) because the rendered
  roster grows by ~1.2 KB; compact and every other budget stayed within
  tolerance. ``AC01_EXCEPTIONS`` is NOT extended. Re-pin records intended
  output, not a test fix.

- Issue #957 (PR templates, S5-T3): ``agent-meta-manager`` 2.0.4 -> 2.1.0 gains
  the section ``## 7b. Propose a PR template upstream`` (scope table, required
  steps, user confirmation, variable guidance). The nine per-provider
  ``agent-meta-manager`` artifacts changed. The original #957 baseline update
  had pinned those nine entries to a pre-final render digest; this corrective
  re-pin sets exactly those nine entries to the digests computed with the
  harness's own ``_hash_file`` (9 of 1274 hashes; 0 added/removed). The
  dependent ``generated-file-hashes.json`` entries are unaffected in the key
  set. ``AC01_EXCEPTIONS`` is NOT extended.
  ``_FIXTURE_TREES['ac01-baseline']`` in ``tests/test_opencode_v2_surface.py``
  re-pinned (``09d3e594..`` -> ``17986017..``); ``slimming-golden`` and
  ``compact-golden`` unchanged.

- Issue #1609 (model catalog hotload opt-in): ``config/project-config.schema.json``
  gains ``model-catalog-hotload`` (``type: boolean``, ``default: false``). A
  plain sync leaves it virtual (listed in ``_SYNC_SKIPPED_DEFAULT_KEYS``), but
  the ``--init`` matrix render materializes schema defaults, so **9 of 1274
  hashes moved; 0 added/removed** -- the nine ``.meta-config/project.yaml``
  renders only. No agent, rule, command, hook, ``AGENTS.md``,
  ``context-hashes.json`` or ``generated-file-hashes.json`` key changed.
  ``AC01_EXCEPTIONS`` is NOT extended. ``_FIXTURE_TREES['ac01-baseline']``
  re-pinned (``17986017..`` -> ``85a13248..``); ``slimming-golden`` and
  ``compact-golden`` unchanged.

- PR #1622 (branch ``feat/1593-1594-rest-triage`` hook hardening): the hook
  scripts and their hook libraries changed in commits on this branch
  (``hooks/1-generic`` and release-gate render inputs), so **41 of 1274 hashes
  moved; 0 added/removed** -- the Claude ``.claude/hooks`` renders (20: hook
  scripts, ``lib/hook_common.sh``, ``lib/hook_*.py``, ``release-gates/*`` and
  ``release-gates/.sha256-checksums``) and the Gemini ``.agents/hooks``
  counterparts (21, including ``antigravity-json-adapter.sh``). No agent,
  rule, command, ``AGENTS.md``, ``context-hashes.json`` or
  ``generated-file-hashes.json`` key changed. The manifest was patched
  **per entry** (41 single-line replacements, everything else untouched) from
  the harness's own ``render_matrix_hashes`` output -- not via ``--write`` --
  and every key was verified identical to the rendered bytes before writing.
  Because ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest
  in ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (``_FIXTURE_TREES['ac01-baseline']`` re-pinned: ``b09e95cd..`` ->
  ``29c171f2..``); ``slimming-golden`` and ``compact-golden`` unchanged.
  ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #1593 (IC-1415 containment contract amendment, 2026-12-18): the
  containment runtime modules changed (``hook_containment_config.py`` and
  ``hook_containment_path.py`` in both ``Claude/.claude/hooks/lib`` and
  ``Gemini/.agents/hooks/lib``), the ``repo-containment`` rule render moved
  across providers (Claude, Continue, Copilot) and the shared rule also moved
  the always-on entry files (``Codex/Gemini/KimiCode/Mammouth/Opencode/ZCode
  AGENTS.md``). Exactly **13 of 1274 hashes moved; 0 added/removed**. The
  manifest was patched per entry from the harness's own
  ``render_matrix_hashes`` output; no agent, command or golden content
  changed. ``_FIXTURE_TREES['ac01-baseline']`` re-pinned via
  ``step_digests`` (``29c171f2..`` -> ``b4a75299..``); ``slimming-golden`` and
  ``compact-golden`` unchanged. ``AC01_EXCEPTIONS`` is NOT extended.

- PR #1624 (branch ``fix/1593-1594-decisions``, containment hardening, 2026-12-19):
  ``hooks/1-generic/lib/hook_containment_config.py`` and
  ``hooks/1-generic/lib/hook_containment_path.py`` changed without a rebaseline,
  so exactly **4 of 1274 hashes moved; 0 added/removed** -- the two
  ``Claude/.claude/hooks/lib`` renders and their two ``Gemini/.agents/hooks``
  counterparts: ``hook_containment_config.py`` (``08590ef9..`` ->
  ``5ff3e236..``) and ``hook_containment_path.py`` (``96c274a6..`` ->
  ``e0944c11..``). Both libs render identically for Claude and Gemini (they
  carry no ``{{AGENT_META_PROVIDER}}``), hence one digest pair, not two. No
  template, rule, agent, command, ``AGENTS.md``, ``context-hashes.json`` or
  ``generated-file-hashes.json`` key changed. The manifest was rebaselined with
  ``scripts/rebaseline.py`` (``--steps ac01,digests`` with ``--expect-key
  '*hooks/lib/hook_containment_config.py'`` / ``...hook_containment_path.py``);
  the step writes only the changed keys, the diff gate verified exactly those
  four keys, and every new digest was additionally recomputed per entry from the
  deployed render bytes with the harness's own ``_hash_file`` (4/4 identical).
  Because ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (``_FIXTURE_TREES['ac01-baseline']``: ``b4a75299..`` -> ``78d95175..``);
  ``slimming-golden`` and ``compact-golden`` unchanged. ``AC01_EXCEPTIONS`` is
  NOT extended. Re-pin records intended output, not a test fix.

- Branch ``fix/1593-1594-hooks-batch-2`` (hook findings batch 2, 2026-12-19):
  four canonical hooks changed -- ``hooks/1-generic/lib/hook_common.sh``
  (1.17.0: audit log hardened before the first append, rotation serialized on
  ``<logfile>.lock`` with a unique temp name), ``hooks/1-generic/pre-compact-checkpoint.sh``
  (1.0.2: writer status from ``${PIPESTATUS[1]}``), ``hooks/1-generic/lifecycle-check.sh``
  (1.3.2: dead ``on-commit`` whitelist arm removed) and
  ``hooks/1-generic/gemini-cli-json-adapter.sh`` (1.0.1, same ``PIPESTATUS``
  fix; protocol-scoped to ``gemini-cli-settings-json``, so it renders no
  tracked copy here). Both hook-capable providers render the three shared
  hooks, so exactly **6 of 1274 hashes moved; 0 added/removed** --
  ``Claude/.claude/hooks/lib/hook_common.sh`` (``9ad0cf51..`` ->
  ``aff1b2b3..``), ``Claude/.claude/hooks/lifecycle-check.sh``
  (``69bcb7e8..`` -> ``eff9cb83..``), ``Claude/.claude/hooks/pre-compact-checkpoint.sh``
  (``73ef53d9..`` -> ``8325bb83..``) and their three
  ``Gemini/.agents/hooks`` counterparts (``hook_common.sh``
  ``aff1b2b3..``, ``lifecycle-check.sh`` ``eff9cb83..``,
  ``pre-compact-checkpoint.sh`` ``6e55eede..`` -> ``e4e6b273..``). No
  template, rule, agent, command, ``AGENTS.md``, ``context-hashes.json`` or
  ``generated-file-hashes.json`` key changed. The manifest was rebaselined with
  ``scripts/rebaseline.py`` (``--steps ac01,digests`` plus ``--expect-key
  '*hooks/lib/hook_common.sh'`` / ``'*hooks/lifecycle-check.sh'`` /
  ``'*hooks/pre-compact-checkpoint.sh'``, because the branch's source changes
  were still uncommitted when the gate derived its stems); the step wrote only
  the changed keys, the diff gate verified exactly those six keys
  (gate/idempotency ok, verify ok). Because ``hashes.json`` is the only
  ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (``_FIXTURE_TREES['ac01-baseline']``: ``517e1abc..`` -> ``b47cf665..``);
  ``slimming-golden`` and ``compact-golden`` unchanged. ``AC01_EXCEPTIONS`` is
  NOT extended. Re-pin records intended output, not a test fix.

- Branch ``docs/hooks-mirror-unknown-read`` (hooks-mirror docs + unknown-tool
  decision, 2026-12-19): ``hooks/1-generic/lib/hook_common.sh`` changed
  **comment-only** (1.17.1: the unknown-tool -> ``read`` classification of
  ``hook_norm_event`` is documented and pinned as a deliberate fail-open; no
  behavior change), so exactly **2 of 1274 hashes moved; 0 added/removed** --
  ``Claude/.claude/hooks/lib/hook_common.sh`` and
  ``Gemini/.agents/hooks/lib/hook_common.sh`` (both ``aff1b2b3..`` ->
  ``da83bdcf..``; the lib renders identically for both providers). No template,
  rule, agent, command, ``AGENTS.md`` or ``context-hashes.json`` key changed;
  ``.meta-config/generated-file-hashes.json`` moves the same two hook keys.
  Rebaselined with ``scripts/rebaseline.py`` (``--steps ac01,digests`` plus
  ``--expect-key '*hooks/lib/hook_common.sh'``, because the source change was
  still uncommitted when the gate derived its stems); gate/idempotency/verify
  ok. Because ``hashes.json`` is the only ``ac01-baseline`` file, its AC-T4
  digest in ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (``_FIXTURE_TREES['ac01-baseline']``: ``b47cf665..`` -> ``ac4c4730..``);
  ``slimming-golden`` and ``compact-golden`` unchanged. ``AC01_EXCEPTIONS`` is
  NOT extended. Re-pin records intended output, not a test fix.

- Branch ``fix/1593-1594-hooks-batch-3`` (hook findings batch 3, 2026-12-19):
  the fragment reader was factored out of the three emit modules -- new
  ``hooks/1-generic/lib/hook_emit_fragment.py`` (one ``lru_cache``d read
  instead of three private ``_emitted_source`` copies in
  ``hook_shell_scan.py``, ``hook_shell_resolver.py`` and
  ``hook_push_arg_parser.py``; the emitted bytes are unchanged, their byte
  pins in ``tests/test_hook_mod_common.py`` still hold) -- and two hooks
  changed: ``hooks/1-generic/release-gates/action-pin-validation.sh`` (1.2.0:
  percent-encoded ref in the api path, quoted and whole-ref extraction, a
  ``gh`` failure classified as "not found" vs. "could not verify") and
  ``hooks/1-generic/sync-on-config-change.sh`` (1.7.0: config filter anchored
  on the resolved root, PID-identity check before the fallback timeout
  signal). Both hook-capable providers render them, so exactly **16 of 1274
  hashes moved and 2 were added; 0 removed**:
  ``hooks/lib/.agent-meta-managed`` (``82acb360..`` -> ``5b4ce3b9..``), the
  three ``hooks/lib/hook_*.py`` modules (``hook_push_arg_parser.py``
  ``4163013d..`` -> ``48cfe789..``, ``hook_shell_resolver.py``
  ``a650692f..`` -> ``25d4dead..``, ``hook_shell_scan.py`` ``7613da9e..`` ->
  ``7422d6b2..``), the new ``hooks/lib/hook_emit_fragment.py``
  (``b06fde70..``), ``hooks/release-gates/action-pin-validation.sh``
  (``dd2b21d7..`` -> ``c306e40d..``), ``hooks/release-gates/.sha256-checksums``
  (``7239d030..`` -> ``c370c939..``), ``hooks/sync-on-config-change.sh``
  (``87d821db..`` -> ``bf10537f..``) and ``.meta-config/generated-file-hashes.json``
  (Claude ``1973db14..`` -> ``63f4d1aa..``, Gemini ``a50c4a59..`` ->
  ``bd293d47..``). Apart from ``generated-file-hashes.json`` (which carries
  the provider key) every Claude and Gemini digest is identical, because none
  of these files renders a provider placeholder.
  ``hooks/1-generic/lib/kernel/git_gate.py`` is not deployed (the kernel stays
  out of the render), so its ``command_start`` parity fix moves no hash. No
  agent, rule, command, ``AGENTS.md``, ``context-hashes.json``, topology or
  standalone key changed. Rebaselined with ``scripts/rebaseline.py``
  (``--steps ac01,digests --skip-verify`` plus ``--expect``/``--expect-key``
  for the 18 keys, because the branch's source changes were still uncommitted
  when the gate derived its stems); the step wrote only the changed keys and
  the diff gate verified exactly those 18 (gate ok, idempotency ok). The pin
  detectors were run separately as the targeted hook tests (kernel, hook lib,
  sync-on-config-change, action-pin). Because ``hashes.json`` is the only
  ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (``_FIXTURE_TREES['ac01-baseline']``: ``c5de1c95..`` -> ``8ba03318..``);
  ``slimming-golden`` and ``compact-golden`` unchanged. ``AC01_EXCEPTIONS`` is
  NOT extended. Re-pin records intended output, not a test fix.
- Issues #1593/#1594 (admin-ui token memory, follow-up to commit ``30b2f9d8``): that commit
  regenerated the provider copies of the ``admin`` command but left the AC-01 manifest stale, so
  ``test_ac01_render_identical_to_manifest`` reported 7 changed keys. Rebaselined with
  ``scripts/rebaseline.py --steps ac01,digests --expect-key "*/admin.*"``: exactly **7 of 1276
  hashes moved; 0 added/removed** -- ``Claude/.claude/commands/admin.md``, Mammouth, Opencode and
  ZCode (``a2c8e3f2..`` -> ``9157b618..``), ``Copilot/.github/prompts/admin.prompt.md``
  (``a2c8e3f2..`` -> ``9157b618..``), ``Continue/.continue/prompts/admin.md``
  (``09a4853b..`` -> ``0731bbf9..``) and ``Gemini/.gemini/commands/admin.toml``
  (``efc9cb71..`` -> ``84cd7ec7..``). No agent, rule, hook, ``AGENTS.md``,
  ``generated-file-hashes.json``, ``context-hashes.json``, topology or standalone key changed;
  ``AC01_EXCEPTIONS`` is NOT extended. The step wrote only the changed keys and the diff gate
  accepted exactly those 7 (gate ok, idempotency ok). Because ``hashes.json`` is the only
  ``ac01-baseline`` file, its AC-T4 digest in ``tests/test_opencode_v2_surface.py`` follows the
  rebaselined tree (``_FIXTURE_TREES['ac01-baseline']``: ``8ba03318..`` -> ``f007e543..``);
  ``slimming-golden`` and ``compact-golden`` unchanged. Re-pin records intended output, not a
  test fix.
- Issue #1594 (config-change-guard containment, security rest 2): only
  ``hooks/1-generic/config-change-guard.sh`` changed (v1.0.1 -> v1.0.2: the
  changed-path containment is decided on realpath-normalized paths in the
  inspector and the settings file is opened with ``O_NOFOLLOW``). It is
  rendered by both hook-capable providers, so exactly **2 of 1276 hashes
  moved; 0 added/removed** --
  ``Claude/.claude/hooks/config-change-guard.sh`` and
  ``Gemini/.agents/hooks/config-change-guard.sh``
  (``485453c8..`` -> ``4b8250ee..``; one identical render for both providers,
  the hook body carries no ``{{AGENT_META_PROVIDER}}``). No agent, rule,
  command, ``AGENTS.md``, ``context-hashes.json`` or golden content changed.
  The manifest was patched **per entry** (2 single-line replacements) -- not via
  ``--write`` -- after independently recomputing each digest from the rendered
  file bytes with the harness's own ``_hash_file``. Because ``hashes.json`` is
  the only ``ac01-baseline`` file, its AC-T4 digest in
  ``tests/test_opencode_v2_surface.py`` follows the rebaselined tree
  (``_FIXTURE_TREES['ac01-baseline']``: ``2bfb9325..`` -> ``f703a821..``);
  ``slimming-golden`` and ``compact-golden`` unchanged. ``AC01_EXCEPTIONS`` is
  NOT extended. Re-pin records intended output, not a test fix.
- Issue #1523 P0a (new optional role ``plugin-lifecycle-manager``): the role is
  rendered into every project, so the matrix gains one agent artifact per
  provider (``Claude/.claude/agents/plugin-lifecycle-manager.md``, the Codex
  ``.toml`` sibling, ``Continue/.continue/agents/…``, the Copilot
  ``.agent.md``, ``Gemini/.gemini/agents/…``, ``KimiCode/.kimi-code/agents/…``,
  ``Mammouth/.mammouth/agents/…``, ``Opencode/.opencode/agents/…`` and
  ``ZCode/.zcode/agents/…``) and the roster/role-table rows move in the
  orchestrator artifact of Continue/Copilot/Gemini/KimiCode, in
  ``Copilot/.github/copilot-instructions.md``, in ``Gemini/AGENTS.md``, in every
  ``.agent-meta-managed`` index that names the roster, and in every
  ``generated-file-hashes.json``. Rebaselined with
  ``scripts/rebaseline.py --steps ac01,standalone,sync,topology,digests``
  (``--reason`` names this PR). **9 added, 0 removed**, the rest changed;
  ``AC01_EXCEPTIONS`` is NOT extended (a new role is not an exception, it is
  the new expected render). ``slimming-golden``/``compact-golden`` carry the
  same roster rows and follow via their own steps where they are keyed.
- W0b (Hermes provider target, #800, ADR 0016): the tenth registry provider joins
  the matrix, so its artifacts get baseline keys for the first time --
  **97 added of 1375 hashes; 0 changed/removed**. Every pre-existing
  provider/artifact hash is byte-identical, which is the AC-01 claim (a default
  sync of an existing provider is unchanged; the opt-in Hermes writer adds a new
  provider's keys only). The manifest was written from this harness's own
  ``render_matrix_hashes`` with a pure-addition gate: a ``changed:``/``removed:``
  entry aborts the write, so nothing could be absorbed silently.
  ``AC01_EXCEPTIONS`` is NOT extended. AC-T4 digest of the ``ac01-baseline``
  tree in ``tests/test_opencode_v2_surface.py`` recomputed from the fixture bytes
  (``f703a821..`` -> ``97dc8d80..``); ``slimming-golden``/``compact-golden``
  unchanged.
- #1670 re-merge of main ``b57b298d`` (#1671 W0b) into #1523 P0a: after the
  conflict resolution the two branches intersect in the **Hermes** rows only --
  the new role is rendered into the tenth provider as well. Measured with
  ``scripts/rebaseline.py --steps ac01,standalone,topology,digests``
  (``--expect-key "Hermes/*"``, because the shift comes from
  ``config/role-defaults.yaml`` and derives no source stem): **1 added, 0
  removed, 3 changed** of 1385 keys --
  ``Hermes/.hermes/agents/plugin-lifecycle-manager.md`` (new),
  ``Hermes/.hermes/agents/.agent-meta-managed`` and
  ``Hermes/.hermes/agents/orchestrator.md`` (roster row / role table) plus
  ``Hermes/.meta-config/generated-file-hashes.json``. Every non-Hermes key is
  byte-identical, which is the AC-01 claim for the merge. ``AC01_EXCEPTIONS`` is
  NOT extended. AC-T4 digest of the ``ac01-baseline`` tree re-derived from the
  fixture bytes (``97dc8d80..`` -> ``8f22242f..``); ``slimming-golden`` and
  ``compact-golden`` unchanged.

- Issue #1004 part F CI repair (orchestrator §7a reference pointer): the wave
  added a bare ``_wf-orchestrator-reference.md`` pointer, which the #932
  invariant rejects; the template line now carries
  ``{{AGENT_META_REL_PATH}}``. **0 of 1276 hashes moved** -- this matrix
  renders with ``SPEC_PLAN_WORKFLOW_ENABLED`` off, so the gated §7a subsection
  (and with it the pointer) never reaches the surface, and the version pin is
  unchanged. ``hashes.json`` and ``_FIXTURE_TREES['ac01-baseline']`` therefore
  stay at ``8f92f44d..``; only ``slimming-golden``/``compact-golden`` moved
  (one rendered line each) and were re-pinned from the measured fixture bytes.

- ``fix/project-yaml-and-open-issues`` (#1690 manager topic index, manager
  2.1.0 -> 2.2.0; tmp-sink ``path`` dropped from
  ``templates/configs/project.yaml.example``): **20 of 1385 hashes moved; 0
  added/removed** -- ``agent-meta-manager`` and ``.meta-config/project.yaml``
  for each of the ten providers. Manifest regenerated with this harness's own
  ``--write`` helper; ``AC01_EXCEPTIONS`` is NOT extended. AC-T4 digest
  re-derived from the fixture bytes (``48563430..`` -> ``3d3aea9c..``);
  ``slimming-golden`` and ``compact-golden`` unchanged.
- Issues #1683 (minimal-config standard variables) and #1713 (workers route
  dispatch through the orchestrator): **80 hashes changed; 0 added/removed**
  -- the five roles that render TEST_COMMAND(S) (``tester``, ``documenter``,
  ``e2e-tester``, ``test-executor``, ``release``) per provider, plus the
  context entry files / ``context-hashes.json`` (and Continue
  ``project-context.md``) whose metadata no longer carries a literal
  ``{{TEST_COMMAND}}`` (#1683), and the ``planner`` agent render of all ten
  providers plus the ``use-orchestrator`` rule renders (Claude/Continue rules,
  Copilot instructions and the six AGENTS.md embedders) (#1713). The six
  AGENTS.md renders overlap both changes. ``AC01_EXCEPTIONS`` is NOT extended.
  AC-T4 digest re-derived from the fixture bytes (``94952d90..`` -> ``80a43efc..``).

- Issue #1695 (sanctioned managed-block regeneration allow entries in the
  Claude settings template): **1 of 1385 hashes moved; 0 added/removed** --
  ``Claude/.claude/settings.json``. No other provider artifact,
  ``context-hashes.json`` or golden changed; ``AC01_EXCEPTIONS`` is NOT
  extended.

- Issue #1735 (``/update-meta`` renders ``{{AGENT_META_REL_PATH}}scripts/sync.py``; exact
  full-sync allows in the Claude settings template): **8 of 1384 hashes changed; 0
  added/removed** -- the 7 ``update-meta`` command renders and
  ``Claude/.claude/settings.json``. Manifest regenerated with ``--write``;
  ``AC01_EXCEPTIONS`` is NOT extended. AC-T4 ``ac01-baseline`` digest
  ``48cf39d6..`` -> ``d4a1e850..``.

- ADR-0022 / Issue #1735 (root ``scripts/sync.py`` allows only in the self-host
  checkout; none in the settings template, including the root #1695 entries):
  **8 of 1384 hashes changed; 0 added/removed** -- the same key set as the #1735
  rebaseline above. ``AC01_EXCEPTIONS`` is NOT extended. AC-T4 ``ac01-baseline``
  digest ``d4a1e850..`` -> ``35ff6b93..``. ``test_t9_rebaseline_scope`` is red
  until the manifest is committed.

- ``--validate`` no longer writes ``sync.log``; ``agent-meta-manager`` 2.3.1 ->
  2.3.2 points to the command output instead: **10 of 1384 hashes changed; 0
  added/removed** -- the manager render of the ten providers. Manifest
  regenerated with ``--write``; ``AC01_EXCEPTIONS`` is NOT extended.

- Issue #1742: the managed ``.gitignore`` block ignores ``*.user-backup-*``
  (backups of user originals): **10 of 1384 hashes changed; 0 added/removed**
  -- the ``.gitignore`` of the ten providers. Manifest regenerated with
  ``--write``; ``AC01_EXCEPTIONS`` is NOT extended.
  Second change: ``commands-section`` 1.0.4 says the overwritten project command
  is backed up: **14 of 1384 hashes** -- the context file of seven providers and
  their ``context-hashes.json``.

- Issue #1680 (hook-target enforcement status; ``fix/1680-hook-target-enforcement``):
  ``--init``/``--fill-defaults`` now materialize the deterministic
  ``provider-options.Gemini.surface-profile: gemini-cli`` default for provider
  entries declaring surface profiles. The AC-01 matrix projects are created via
  ``sync.py --init``, so Gemini renders the ``gemini-cli`` surface instead of the
  legacy hook layout: **45 keys removed, 44 added, 76 changed (1385 -> 1384)**,
  all Gemini -- the legacy ``Gemini/.agents/hooks*`` set (incl. ``hooks.json``)
  is gone, ``Gemini/.gemini/hooks/*`` (44 files) and the hook sections of
  ``Gemini/.gemini/settings.json`` take its place, and the 73 Gemini agent
  renders, ``Gemini/.meta-config/project.yaml`` (materialized
  ``provider-options``) and ``Gemini/.meta-config/generated-file-hashes.json``
  change accordingly. Every non-Gemini provider key is byte-identical. Manifest
  regenerated with this harness's own ``--write`` helper (required because keys
  are removed); ``AC01_EXCEPTIONS`` is NOT extended. AC-T4 digest of the
  ``ac01-baseline`` tree in ``tests/test_opencode_v2_surface.py`` recomputed
  from the fixture bytes (``3d3aea9c..`` -> ``329b9fa6..``); ``slimming-golden``
  and ``compact-golden`` unchanged.

- Merge of origin/main (#1695/#1680) into fix/next-critical-bugs-1713-1707-1700-1681-1685-1683-1675
  (#1683/#1713): the combined manifest carries both intents -- the branch drift
  (80 changed keys of the old 1385-key matrix; 0 added/removed) plus main's
  Gemini surface-profile rework (45 removed, 44 added, 76 changed; 1385 ->
  1384) and the 1 Claude settings.json hash from #1695. Manifest regenerated
  with this harness's own ``--write`` helper; ``AC01_EXCEPTIONS`` is NOT
  extended. AC-T4 digest of the ``ac01-baseline`` tree re-derived from the
  final fixture bytes (``80a43efc..`` / ``17beb53c..`` -> ``482b1437..``);
  ``slimming-golden``/``compact-golden`` follow the branch values
  (planner/agents-managed goldens moved by #1713).
- #1713 post-merge hard-cap repair: the ``use-orchestrator`` and
  ``no-worktree-isolation`` rule texts were condensed to keep the shared
  Codex/Gemini AGENTS.md below the 32,768 B hard cap (the new Direct-Dispatch
  block plus the #1713 routing text pushed the bootstrap render over it).
  **12 of 1384 hashes changed; 0 added/removed**: the ``use-orchestrator`` and
  ``no-worktree-isolation`` rule renders (Claude/Continue rules, Copilot
  instructions) and the six AGENTS.md embedders. Manifest regenerated from a
  clean HEAD + rule diff with this harness's own ``--write`` helper (the
  concurrent admin/worker edits in the working tree are deliberately not
  absorbed); ``AC01_EXCEPTIONS`` is NOT extended. AC-T4 digests re-derived
  from the fixture bytes (``ac01-baseline`` ``482b1437..`` -> ``92d36c4c..``,
  ``compact-golden`` -> ``56a16201..``; ``slimming-golden`` unchanged).

- PR #1719 working tree, final-tree re-pin (replaces the ``clean HEAD + rule diff``
  interim of the entry above): **73 of 1384 hashes changed; 0 added/removed**. Two
  known working-tree fixes, nothing else:
  (a) ``scripts/lib/config.py`` now applies the #1683 fallbacks of TEST_COMMAND,
  TEST_COMMANDS and PROJECT_DESCRIPTION only to configs declaring the
  schema-required ``project:`` block (partial/legacy configs must keep them
  undefined so the unresolved-placeholder diagnostic still fires). The AC-01
  matrix project is a deliberately partial config with no ``project:`` block, so
  these variables stay unresolved there and the renders carry the literal
  ``{{TEST_COMMAND}}``/``{{TEST_COMMANDS}}``/``{{PROJECT_DESCRIPTION}}`` tokens
  again -- the reverse direction of the #1683 entry above. This is a
  partial-config-only effect: every schema-valid project.yaml declares
  ``project:`` and keeps the self-documenting fallback markers. Affected: the
  five roles that render those variables (``tester``, ``documenter``,
  ``e2e-tester``, ``test-executor``, ``release``) of all ten providers, the
  ``CLAUDE.md``/``AGENTS.md``/``copilot-instructions.md``/Continue
  ``project-context.md`` entry renders and the dependent
  ``.meta-config/context-hashes.json``.
  (b) the Direct-Dispatch prohibition in the ``use-orchestrator`` rule no longer
  names roles literally (the inactive ``senior-developer`` was flagged by
  ``test_active_set_dangling``); it now points at "Worker-Rollen (Dev-Tiers,
  Reviewer, Test-Rollen)". Affected: the Claude/Continue/Copilot rule renders and
  its six ``AGENTS.md`` embedders (which overlap (a)).
  Manifest regenerated with this harness's own ``--write`` helper;
  ``AC01_EXCEPTIONS`` is NOT extended. AC-T4 digest of the ``ac01-baseline`` tree
  in ``tests/test_opencode_v2_surface.py`` re-derived from the fixture bytes
  (``92d36c4c..`` -> ``ab51bcd1..``); ``slimming-golden`` unchanged,
  ``compact-golden`` follows the rule line (see ``tests/test_gate_card_compact.py``).

- Local model routing (D9/D10/D11, 2026-12-27, ``feat/local-model-routing``,
  orchestrator 8.22.0, ideation 1.16.0, concept-specifier 1.6.0,
  concept-architect 1.5.0): rebaseline after the P2 template changes -- **40 of
  1384 hashes moved; 0 added/removed** (the orchestrator/ideation/
  concept-specifier/concept-architect entries of every provider). The
  orchestrator diff is the D10 default-ON §4b runtime local-delegation
  instructions, the unconditional D9 write-verification paragraph/pointer and
  §7 step-6 proof sentence, the D11 default-on spawn-limit block and tracker
  counters, the D9/D10/D11 recovery/audit/stop text and the §11 local mention
  plus the version pins; the other three templates move by their version pins
  only (threshold placeholders render byte-identical defaults). Manifest
  regenerated with this harness's own ``--write`` helper; ``AC01_EXCEPTIONS``
  is NOT extended. ``slimming-golden``/``compact-golden``/``topology-golden``
  orchestrator goldens and the three bumped-version slimming goldens were
  re-pinned for the same reason (AC 64/77/88); the AC-T4 digest of the
  fixture trees follows in ``tests/test_opencode_v2_surface.py``.

- Issue #1674 (refused-commit fallback, developer 4.10.0 + orchestrator 8.24.0):
  ac01-baseline re-pinned via ``--write`` -- **30 of 1397 hashes moved; 0
  added/removed**: the developer render of all ten providers (version pin
  plus constraints bullet where not overridden), the orchestrator render of
  all ten providers (version pin, §7 partial refusal sentence, Direct-Dispatch
  refusal note, auto_commit refusal-fallback line), the three ``use-orchestrator``
  rule renders and the six ``AGENTS.md`` that embed it. AC-T4 digest of the
  ``ac01-baseline`` tree follows in ``tests/test_opencode_v2_surface.py``;
  ``slimming-golden``/``compact-golden``/``topology-golden`` follow the same
  template delta. Log: this file.

- Issue #1773 (no micro-subagent spawns, orchestrator 8.23.0): ac01-baseline
  re-pinned via ``--write`` -- **20 of 1397 hashes moved; 0 added/removed**
  (the orchestrator render of all ten providers: frontmatter pins plus the §1a
  no-micro-spawn/reuse/batching/boundary bullets). AC-T4 digest of the
  ``ac01-baseline`` tree follows in ``tests/test_opencode_v2_surface.py``;
  ``slimming-golden``/``compact-golden`` follow the same orchestrator template
  delta. Log: this file.

- Issue #1692 (``dod-push-check.sh`` 2.8.0: read-only allowlist without
  ``python3`` + concrete fix message): ac01-baseline re-pinned via ``--write`` --
  **2 of 1397 hashes moved; 0 added/removed** (``Claude/.claude/hooks/dod-push-check.sh``
  and ``Gemini/.gemini/hooks/dod-push-check.sh``). AC-T4 ``ac01-baseline`` digest
  re-derived from the fixture bytes (``0d50fd8c..`` -> ``548696ea..``);
  ``slimming-golden``/``compact-golden`` unchanged. Log: this file.

- Issue #1755 (context soft-cap override): the ``templates/configs/CLAUDE.project-template.md``
  length-recommendation header now documents the 200-line soft cap and the
  ``context_file.max_lines``/``soft_cap_override`` opt-in, so the rendered
  Claude entry file moves. ac01-baseline re-pinned via ``--write`` --
  **2 of 1397 hashes moved; 0 added/removed** (``Claude/CLAUDE.md`` and its
  derived ``Claude/.meta-config/context-hashes.json``; only Claude renders
  ``CLAUDE.md``). AC-T4 ``ac01-baseline`` digest re-derived from the fixture
  bytes (``50c9712e..`` -> ``1b8ad0d2..``); ``slimming-golden``/``compact-golden``
  unchanged. Log: this file.
  CI follow-up: the same note was shortened to 3 lines so the always-on session
  sum stays under the budget ratchet; ac01-baseline re-pinned again via
  ``--write`` -- **2 of 1397 hashes moved; 0 added/removed** (same keys). AC-T4
  ``ac01-baseline`` digest ``1b8ad0d2..`` -> ``7dd04e1e..``; slimming/compact
  unchanged.

- Issue #1727 (OpenCode default `surface-version` v2, ADR 0024): the Opencode
  matrix project renders on v2 unless pinned to v1, so its agent frontmatter
  (`permissions[]` + provenance strip), `opencode.json` (`mcp.servers`,
  `permissions`, `experimental.subagent_depth`), `agent-meta-state.json`, the
  plugin/CLI artifacts and `generated-file-hashes.json` move. ac01-baseline
  re-pinned via ``--write``; ``slimming-golden``/``compact-golden`` unchanged.
  AC-T4 ``ac01-baseline`` digest ``7dd04e1e..`` -> ``8616076d..``. Explicit
  ``surface-version: v1`` stays byte-identical and is covered by the v1
  scenario/tests.

- Issue #1794 (spec/plan pipeline guard, orchestrator 8.26.0,
  concept-specifier 1.7.0, planner 1.11.0, concept-reviewer 1.11.0):
  ac01-baseline re-pinned via the rebaseline helper -- **40 of 1415 hashes
  moved; 0 added/removed** (the four role artifacts per provider:
  orchestrator with the 6-step chain, write ban, recovery and completion
  fields; concept-specifier draft-before-review; planner APPROVED-only plus
  materialization fallback; concept-reviewer report-before-approval and
  verdict/status separation). The three skill-channel `spec-plan-workflow`
  renders per provider also moved. AC-T4 digest follows in
  `tests/test_opencode_v2_surface.py`; goldens and context budgets re-pinned.

- Stage 3 Task 3 (SPEC-intent-routing-manifest IC-8, on
  `feat/intent-routing-manifest`): ``routing-details.md`` now shows
  ``not_for``, ``orchestrator_only`` and ``sources`` for every role (previously
  only when they added information). Exactly **10 of 1415 hashes moved;
  0 added/removed**: the ten per-provider ``routing-details.md`` files
  (``2c07f4e4..`` -> ``689851b3..``; identical content across providers).
  ``generated-file-hashes.json`` did not move (the managed path set is
  unchanged), no agent/entry artifact changed, ``AC01_EXCEPTIONS`` is NOT
  extended. The manifest was patched **per entry** (10 single-line
  replacements, everything else untouched) after recomputing every digest with
  the harness's own ``_hash_file`` through ``render_matrix_hashes``.

- Stage 6a Task 6/7 (SPEC-intent-routing-manifest IC-10/IC-12/IC-13, on
  `feat/intent-routing-manifest`): new ``pipeline-details/_selections.md``
  (variable ``SELECTIONS_PATH``), ``select``/``rework_from`` in the pipeline
  details (``bugfix.md``), the orchestrator selection sentence and the
  ``code-reviewer``/``database-reviewer`` selection rules (the
  ``feature-lifecycle`` description correction produces no matrix artifact --
  that pipeline is gated off in the default). Exactly **60 of 1415 hashes
  moved; 10 added; 0 removed** (1415 -> 1425): per provider (x 10) the
  ``orchestrator``, ``code-reviewer`` and ``database-reviewer`` agent
  artifacts, ``pipeline-details/.agent-meta-managed``, ``pipeline-details/bugfix.md``
  and ``.meta-config/generated-file-hashes.json`` (the managed path set gained
  ``_selections.md``); added per provider: ``pipeline-details/_selections.md``.
  No entry/AGENTS.md artifact changed. Manifest patched **per entry** (60
  single-line replacements, 10 insertions, rest untouched) from the harness's
  own ``render_matrix_hashes`` -- not via ``--write``. ``AC01_EXCEPTIONS`` is
  NOT extended. AC-T4 digests in ``tests/test_opencode_v2_surface.py``:
  ``ac01-baseline`` ``f1e8ff41..`` -> ``1fe7041e..``, ``slimming-golden``
  ``f50ff6e6..`` -> ``2993ebbb..``, ``compact-golden`` ``b80389aa..`` ->
  ``a2516b3f..``.

- Stage 6b Task 6 (SPEC-intent-routing-manifest IC-10/IC-12/IC-13/IC-17, on
  `feat/intent-routing-manifest`): new ``pipeline-details/_rating.md`` per
  provider, the §4 manifest matrix/rating line and the Task 5 pipeline render
  in ``orchestrator``, plus the ``bug-feature-analyzer``/``developer`` template
  updates. Exactly **70 of 1425 hashes moved; 10 added; 0 removed**
  (1425 -> 1435): per provider (x 10) the ``orchestrator``,
  ``bug-feature-analyzer`` and ``developer`` agent artifacts,
  ``pipeline-details/.agent-meta-managed``, ``_selections.md``, ``bugfix.md``
  and ``.meta-config/generated-file-hashes.json``; added per provider:
  ``pipeline-details/_rating.md``. Manifest patched **per entry** from the
  harness's own ``render_matrix_hashes`` -- not via ``--write``.
  ``AC01_EXCEPTIONS`` is NOT extended. AC-T4 digests in
  ``tests/test_opencode_v2_surface.py``: ``ac01-baseline`` re-pinned,
  ``slimming-golden`` and ``compact-golden`` re-pinned with the same reason.

- Stage 6a review fixes (RVW-01/RVW-02, on `feat/intent-routing-manifest`): the
  ``code-reviewer`` template 1.9.9 prefixes the selection check with
  ``{{AGENT_META_REL_PATH}}`` and ``pipeline-details/_selections.md`` now
  renders the resolved ``ARTIFACT_REVIEWS_DIR`` (``docs/reviews/``) instead of
  the literal placeholder. Exactly **20 of 1425 hashes moved; 0 added; 0
  removed** (1425 -> 1425): per provider (x 10) the ``code-reviewer`` agent
  artifact and ``pipeline-details/_selections.md``. No other artifact changed.
  Manifest patched **per entry** (20 single-line replacements, rest untouched)
  from the harness's own ``render_matrix_hashes`` -- not via ``--write``.
  ``AC01_EXCEPTIONS`` is NOT extended. AC-T4 digests in
  ``tests/test_opencode_v2_surface.py``: ``ac01-baseline`` ``1fe7041e..`` ->
  ``53ea11e0..``, ``slimming-golden`` ``2993ebbb..`` -> ``8418c89c..``,
  ``compact-golden`` unchanged ``a2516b3f..``.

Run: python -m pytest tests/test_ac01_render_identity.py -q
"""

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Dict, List, Sequence

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SYNC = _REPO_ROOT / "scripts" / "sync.py"
sys.path.insert(0, str(_REPO_ROOT / "scripts"))
from lib.config import _resolve_agent_meta_date, read_version  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.variables import (  # noqa: E402
    _topology_flags,
    strip_inactive_conditional_blocks,
    substitute,
)
_MANIFEST = Path(__file__).resolve().parent / "fixtures" / "ac01-baseline" / "hashes.json"
_PROVIDERS = sorted(
    yaml.safe_load((_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))["providers"]
)

# AC-01 exception list (i)-(v) as data: regexes over "<provider>/<relpath>".
# (i)/(ii) new meta-doctor / meta-optimizer role artifacts and their roster rows,
# (iv)/(v) produce no render diff in a regular sync, so there is no pattern (Spec AC-01 iv/v);
# (ii)/(iii) (meta-doctor roster rows in existing files, golden rebaseline) are done
# via rebaseline in package 0e, not via a path pattern.
# Empty entries would hide drift, so every pattern must stay role/entry specific.
AC01_EXCEPTIONS = frozenset({
    r".*/meta-doctor\.(md|toml|agent\.md)$",
    r".*/meta-optimizer\.(md|toml|agent\.md)$",
    r".*/standalone/agents/meta-doctor\.md$",
})

# Host-local files: written into a gitignored path in every real project, so
# their content is not part of the shipped render contract. Providers may put
# machine-specific absolute paths into them (the pytest basetemp allow-list,
# #1079), which a byte-identity baseline must never pin. Excluded on BOTH sides
# (rendered key set and manifest) so a rebaseline cannot re-introduce them.
_HOST_LOCAL_RE = re.compile(r"(^|/)settings\.local\.json$")


def is_host_local(path: str) -> bool:
    """True for gitignored, machine-specific files that never enter the key set."""
    return bool(_HOST_LOCAL_RE.search(path))


# Volatile, non-render artifacts: never part of the manifest.
# The Stage 14c artifact-locations snapshot carries a wall-clock timestamp (#1186).
# The seeded model library is a verbatim data copy (tests/test_model_library.py),
# not a render: pinning it would move 40 keys on every model registry refresh.
_SKIP_RE = re.compile(
    r"(^|/)(\.git)(/|$)|(^|/)sync\.log$|\.sync-backup-"
    r"|(^|/)artifact-locations\.resolved\.json$"
    r"|(^|/)\.meta-viz/viz-source\.json$"
    r"|/\.meta-config/(generated/model-(registry|library-base)\.json"
    r"|pricing-overlay\.yaml|model-curation\.yaml)$")


def _run_sync(project: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_SYNC), "--config", str(project / ".meta-config" / "project.yaml"), *extra],
        cwd=project, capture_output=True, text=True, timeout=300,
    )


def _make_project(root: Path, provider: str) -> Path:
    project = root / provider
    (project / ".meta-config").mkdir(parents=True)
    # #1390: sync no longer rewrites this key, so the fixture must already
    # declare the deployed version — exactly what the old write-back produced
    # before the hashes below were pinned. A literal would now survive the
    # sync and become a (correct) hash drift.
    (project / ".meta-config" / "project.yaml").write_text(
        f'agent-meta-version: "{read_version(_REPO_ROOT)}"\n'
        f"ai-providers:\n- {provider}\n"
        "dod-preset: rapid-prototyping\n"
        # AGENT_META_REPO is pinned to a neutral slug: since issue #1037 the
        # builder derives it from the checkout, and a derived value would make
        # this manifest depend on the cloning remote (fork CI would drift).
        "variables:\n  PROJECT_NAME: matrix\n  PROJECT_PREFIX: mx\n"
        "  AGENT_META_REPO: example/agent-meta\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    result = _run_sync(project, "--init")
    assert result.returncode == 0, f"{provider}: sync failed\n{result.stdout[-1500:]}\n{result.stderr[-1500:]}"
    return project


# Model independence: the resolved model ID is config data (model-tiers,
# tier-presets), not render logic, so it never enters the hash. Covers the YAML
# (`model: x`) and TOML (`model = "x"`) frontmatter forms of every provider.
_MODEL_LINE_RE = re.compile(rb"^model[ \t]*[:=].*$", re.M)
# generated-file-hashes.json only holds hashes of files that are compared on
# their own; keep its managed-path set, drop the derived (model-dependent) values.
_DERIVED_HASHES_NAME = "generated-file-hashes.json"


def _hash_file(path: Path, root: Path, dates: Sequence[str]) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    data = _MODEL_LINE_RE.sub(b"model: <MODEL>", data)
    if path.name == _DERIVED_HASHES_NAME:
        doc = json.loads(data)
        doc["hashes"] = sorted(doc.get("hashes", {}))
        data = json.dumps(doc, sort_keys=True).encode()
    # Normalize run-specific values: scratch root path (native, posix, JSON-escaped)
    # and the date stamp(s) captured once per run (before/after the sync).
    root_variants = {str(root), root.as_posix(), str(root).replace("\\", "\\\\")}
    for needle in sorted(root_variants, key=len, reverse=True):
        data = data.replace(needle.encode(), b"<ROOT>")
    for d in dates:
        data = data.replace(d.encode(), b"<DATE>")
    return hashlib.sha256(data).hexdigest()


def render_matrix_hashes(fixture_root: Path) -> Dict[str, str]:
    """Sync every provider into ``fixture_root/<provider>`` and hash all files.

    Returns ``{"<provider>/<relpath>": sha256}``.
    """
    fixture_root = Path(fixture_root)
    hashes: Dict[str, str] = {}
    date_before = date.today().isoformat()
    projects: List[tuple] = []
    for provider in _PROVIDERS:
        project = _make_project(fixture_root, provider)
        for f in sorted(project.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(fixture_root).as_posix()
            if _SKIP_RE.search(rel) or is_host_local(rel):
                continue
            projects.append((rel, f))
    # Date captured once before and once after all syncs; both are normalized.
    # Plus the reproducible AGENT_META_DATE (CHANGELOG release date, #752): it only
    # coincided with "today" on release day, so the manifest drifted the day after.
    dates = {date_before, date.today().isoformat(), _resolve_agent_meta_date(_REPO_ROOT)}
    for rel, f in projects:
        hashes[rel] = _hash_file(f, fixture_root, sorted(dates))
    return hashes


def diff_against_manifest(current: Dict[str, str], baseline: Dict[str, str]) -> List[str]:
    """Return drift entries not covered by ``AC01_EXCEPTIONS``."""
    patterns = [re.compile(p) for p in AC01_EXCEPTIONS]
    drift = []
    for path in sorted(set(current) | set(baseline)):
        if is_host_local(path):
            continue
        if current.get(path) == baseline.get(path):
            continue
        if any(p.match(path) for p in patterns):
            continue
        kind = "added" if path not in baseline else "removed" if path not in current else "changed"
        drift.append(f"{kind}: {path}")
    return drift


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    root = tmp_path_factory.mktemp("ac01")
    return root, render_matrix_hashes(root)


def test_ac01_render_identical_to_manifest(rendered):
    _root, current = rendered
    baseline = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    drift = diff_against_manifest(current, baseline)
    assert not drift, "AC-01 drift vs. main baseline:\n" + "\n".join(drift[:30])


def test_ac01_detects_drift(rendered):
    root, current = rendered
    baseline = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    victim = next(p for p in sorted(current) if p.endswith(".md") and not any(
        re.match(e, p) for e in AC01_EXCEPTIONS))
    target = root / victim
    original = target.read_bytes()
    try:
        target.write_bytes(original + b"\n<!-- drift -->\n")
        mutated = dict(current)
        mutated[victim] = _hash_file(target, root, [date.today().isoformat()])
        assert diff_against_manifest(mutated, baseline) == [f"changed: {victim}"]
    finally:
        target.write_bytes(original)


def test_empty_model_tiers_render_no_registry_model_id(rendered):
    """#1703: a provider with ``model-tiers: {}`` ships no model ID in any file."""
    root, current = rendered
    config = _REPO_ROOT / "config"
    registry = yaml.safe_load((config / "ai-providers.yaml").read_text(encoding="utf-8"))["providers"]
    presets = yaml.safe_load((config / "tier-presets.yaml").read_text(encoding="utf-8"))
    tier_maps = [entry.get("model-tiers") or {} for entry in registry.values()]
    tier_maps += [preset["tiers"] for preset in presets.values()]
    model_ids = {model for tiers in tier_maps for model in tiers.values() if model}
    empty = [name for name, entry in registry.items() if entry.get("model-tiers") == {}]
    assert model_ids and empty
    leaked = [
        f"{rel}: {model}"
        for rel in current if rel.split("/", 1)[0] in empty
        for text in [(root / rel).read_text(encoding="utf-8", errors="replace")]
        for model in sorted(model_ids) if model in text
    ]
    assert not leaked, "\n".join(leaked[:30])


def test_ac01_render_key_set_excludes_host_local_settings(rendered):
    """Host-local settings must never become a render-identity key (#1079)."""
    _root, current = rendered
    assert not [path for path in current if is_host_local(path)]
    assert "Claude/.claude/settings.local.json" not in current


def test_ac01_host_local_settings_are_ignored_on_both_sides():
    assert is_host_local("Claude/.claude/settings.local.json")
    assert is_host_local("Gemini/.gemini/settings.local.json")
    assert is_host_local("Opencode/.opencode/settings.local.json")
    # Narrow on purpose: only the gitignored local settings overlay is excluded.
    assert not is_host_local("Claude/.claude/settings.json")
    assert not is_host_local("Claude/.claude/settings.local.json.bak")

    baseline = {
        "Claude/.claude/settings.local.json": "host-a",
        "Claude/.claude/settings.json": "committed",
    }
    current = {"Claude/.claude/settings.local.json": "host-b"}
    # The host-local digest change is inert; the missing committed key still drifts.
    assert diff_against_manifest(current, baseline) == [
        "removed: Claude/.claude/settings.json"
    ]


def test_ac01_hash_ignores_model_id(tmp_path):
    def h(name: str, text: str) -> str:
        f = tmp_path / name
        f.write_text(text, encoding="utf-8")
        return _hash_file(f, tmp_path, [])

    assert h("a.md", "---\nmodel: a/x-1\n---\nbody\n") == h("a.md", "---\nmodel: b/y-2\n---\nbody\n")
    assert h("a.toml", 'model = "x-1"\n') == h("a.toml", 'model = "y-2"\n')
    assert h("a.md", "---\nmodel: x\n---\nbody\n") != h("a.md", "---\nmodel: x\n---\nother\n")
    gfh = _DERIVED_HASHES_NAME
    assert h(gfh, '{"version": 1, "hashes": {"a.md": "11"}}') == h(gfh, '{"version": 1, "hashes": {"a.md": "22"}}')
    assert h(gfh, '{"version": 1, "hashes": {"a.md": "11"}}') != h(gfh, '{"version": 1, "hashes": {"b.md": "11"}}')


def test_ac01_exception_list_allows_meta_doctor_artifacts():
    baseline = {"codex/.codex/agents/developer.toml": "a"}
    current = dict(baseline, **{"codex/.codex/agents/meta-doctor.toml": "b"})
    assert diff_against_manifest(current, baseline) == []


def test_ac01_exception_list_allows_meta_optimizer_artifacts():
    baseline = {"codex/.codex/agents/developer.toml": "a"}
    current = dict(baseline, **{
        "Claude/.claude/agents/meta-optimizer.md": "b",
        "Codex/.codex/agents/meta-optimizer.toml": "c",
        # Copilot uses the two-suffix form; the old `[a-z]+$` pattern misses
        # it because of the dot in `.agent.md`.
        "Copilot/.github/agents/meta-optimizer.agent.md": "d",
    })
    assert diff_against_manifest(current, baseline) == []


# --- Orchestrator topology goldens (Task 16, AC-6/AC-18) --------------------
#
# The topology key is unset in both fixtures, so the A2A rule must render
# today's bytes in BOTH role states. The two states differ only in the
# ``ROLE_ORCHESTRATOR_ACTIVE`` flag, which the ActiveSet derives from the
# project's ``roles:`` allowlist:
#
#   role inactive + key unset -> ``Worker → HARD REJECT``
#   role active   + key unset -> ``Worker → `orchestrator` → HARD REJECT``
#
# The fixtures are produced through the real sync path (see
# ``render_topology_rule``), never hand-written, and use the same normalisation
# discipline as ``_hash_file``: CRLF folded to LF, volatile scratch roots
# replaced, model lines pinned. The rule render carries neither a model line
# nor a root today, so the normalisation is a no-op that keeps the contract
# explicit.
_TOPOLOGY_GOLDEN_DIR = Path(__file__).resolve().parent / "fixtures" / "topology-golden"
_TOPOLOGY_GOLDEN_INACTIVE = "a2a-delegation-gates.role-inactive.md"
_TOPOLOGY_GOLDEN_ACTIVE = "a2a-delegation-gates.role-active.md"
_TOPOLOGY_RULE_REL = Path(".claude") / "rules" / "a2a-delegation-gates.md"
_TOPOLOGY_RULE_SOURCE = _REPO_ROOT / "rules" / "1-generic" / "a2a-delegation-gates.md"

#: The (role state, golden file, expected gate fragment) triples of AC-18.
_TOPOLOGY_GOLDEN_CASES = (
    (False, _TOPOLOGY_GOLDEN_INACTIVE, "Worker → HARD REJECT"),
    (True, _TOPOLOGY_GOLDEN_ACTIVE, "Worker → `orchestrator` → HARD REJECT"),
)


def _topology_project_config(role_active: bool) -> str:
    """Return the minimal single-provider config for one AC-18 role state.

    The orchestrator role flag comes from the ActiveSet's ``roles:`` allowlist,
    so "role inactive" is expressed by a whitelist that omits ``orchestrator``
    (omitting the key entirely renders every gate-enabled role, i.e. the
    active state). The inactive whitelist keeps the security-critical default
    roles so the only byte difference between the two goldens is the A2A role
    gate itself.

    ``AGENT_META_REPO`` is pinned to a neutral slug for the same reason as in
    ``_make_project`` (issue #1037): a derived value would make the fixture
    depend on the cloning remote.
    """
    roles_block = "" if role_active else (
        "roles:\n- developer\n- documenter\n- security-auditor\n- code-reviewer\n"
    )
    return (
        'agent-meta-version: "2.0.0-beta.1"\n'
        "ai-providers:\n- Claude\n"
        "dod-preset: rapid-prototyping\n"
        + roles_block
        + "variables:\n  PROJECT_NAME: matrix\n  PROJECT_PREFIX: mx\n"
        "  AGENT_META_REPO: example/agent-meta\n"
    )


def _normalize_topology_golden(text: str, root: Path) -> str:
    """Normalise a golden render like ``_hash_file`` does (no volatile bytes)."""
    text = text.replace("\r\n", "\n")
    for needle in sorted({str(root), root.as_posix()}, key=len, reverse=True):
        text = text.replace(needle, "<ROOT>")
    return _MODEL_LINE_RE.sub(b"model: <MODEL>", text.encode()).decode()


def render_topology_rule(role_active: bool, root: Path) -> str:
    """Render the real ``a2a-delegation-gates`` rule for one role state.

    Runs a full ``sync.py --init`` against a scratch project and returns the
    rendered Claude rule file (normalised). This is the generator for the
    frozen fixtures and the comparison path of the golden tests -- a golden is
    never hand-edited (``python -c`` import of this module, see
    ``tests/fixtures/topology-golden/README.md``).
    """
    project = Path(root) / ("role-active" if role_active else "role-inactive")
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        _topology_project_config(role_active), encoding="utf-8"
    )
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    result = _run_sync(project, "--init")
    assert result.returncode == 0, (
        f"topology golden sync failed (role_active={role_active})\n"
        f"{result.stdout[-1500:]}\n{result.stderr[-1500:]}"
    )
    rendered = (project / _TOPOLOGY_RULE_REL).read_text(encoding="utf-8")
    return _normalize_topology_golden(rendered, project)


@pytest.mark.parametrize(
    ("role_active", "golden_name", "expected_fragment"), _TOPOLOGY_GOLDEN_CASES
)
def test_topology_golden_key_unset_is_byte_identical(
    role_active, golden_name, expected_fragment, tmp_path
):
    """AC-6/AC-18: with the key unset the A2A rule keeps today's bytes.

    One fixture per role state: role inactive renders ``Worker → HARD
    REJECT``, role active renders ``Worker → `orchestrator` → HARD REJECT``.
    A drift here is a real AC-6 regression, not a rebaseline candidate.
    """
    rendered = render_topology_rule(role_active, tmp_path)
    golden = (_TOPOLOGY_GOLDEN_DIR / golden_name).read_text(encoding="utf-8")
    assert rendered == golden
    assert expected_fragment in rendered
    assert "<ROOT>" not in rendered


def test_topology_goldens_differ_only_in_the_role_gate():
    """The two fixtures are distinct and prove the gate is not vacuous.

    ``test_topology_golden_key_unset_is_byte_identical`` would be green for two
    identical files even if the role flag were ignored; this pair assertion
    pins that exactly the `` → `orchestrator` `` fragment separates them.
    """
    inactive = (_TOPOLOGY_GOLDEN_DIR / _TOPOLOGY_GOLDEN_INACTIVE).read_text(
        encoding="utf-8"
    )
    active = (_TOPOLOGY_GOLDEN_DIR / _TOPOLOGY_GOLDEN_ACTIVE).read_text(
        encoding="utf-8"
    )
    assert inactive != active
    assert active.replace(" → `orchestrator`", "", 1) == inactive
    assert "→ `orchestrator` →" not in inactive


#: Prospective Task 18 branch (design §10, v1 wording without the P3 instance
#: placeholder). It is the *shape* the conditional must have: both markers
#: inline, the ``{{else}}`` branch word-identical to the current source line.
_TOPOLOGY_NEW_GATE_BRANCH = (
    "2. **Orchestrator-Topologie ({{ORCH_TOPOLOGY}}):**\n"
    "   G1 Ein Worker dispatcht NIE einen `orchestrator` — HARD REJECT, bei jedem N.\n"
    "   G2 NUR `main_chat` spawnt **genau einen** Orchestrator pro Session, mit\n"
    "      eindeutiger `orchestrator_id` und disjunktem Scope. Doppelte ID oder\n"
    "      Scope-Überlappung = HARD ERROR beim Spawn (beide Eigentümer nennen).\n"
    "   G3 Ein Orchestrator dispatcht NIE einen Orchestrator — HARD REJECT.\n"
    "   Der Main Chat ist der einzige Aggregator; Instanzen koordinieren sich nicht."
)

#: The four flag combinations of AC-18/IC-4: unset plus one explicit position.
_TOPOLOGY_FLAG_CASES = (
    ("unset", "", False, "derived"),
    ("primary", "primary", True, "project"),
    ("subagent", "subagent", True, "project"),
    ("hybrid", "hybrid", True, "project"),
)


def _topology_gate_line() -> str:
    """The current Gate-2 else-branch source (single source, no copied wording).

    Task 18 wraps the historic line in an inline conditional, so the historic
    wording now lives after ``{{else}}`` on the same logical line. The helper
    extracts exactly that branch and keeps working for an unwrapped source.
    """
    marker = "{{else}}2. **Orchestrator-Singleton:**"
    prefix = "2. **Orchestrator-Singleton:**"
    for line in _TOPOLOGY_RULE_SOURCE.read_text(encoding="utf-8").splitlines():
        if marker in line:
            return line[line.index(prefix):].rsplit("{{/if}}", 1)[0]
        if line.startswith(prefix):
            return line
    raise AssertionError("Gate-2 line not found in the A2A rule source")


def _render_prospective_gate(topology: str, explicit: bool, source: str) -> str:
    """Render the prospective conditional with the real conditional engine.

    Uses the real ``substitute`` + ``strip_inactive_conditional_blocks`` pair
    on the real source wording, so the four flag combinations are exercised
    against the engine rather than against a hand-rolled boolean.
    """
    flags = _topology_flags(topology, explicit=explicit, source=source)
    variables = {**flags, "ROLE_ORCHESTRATOR_ACTIVE": "true"}
    template = (
        "{{#if ORCH_TOPOLOGY_EXPLICIT}}"
        + _TOPOLOGY_NEW_GATE_BRANCH
        + "{{else}}"
        + _topology_gate_line()
        + "{{/if}}"
    )
    substituted = substitute(template, variables, "topology-probe", SyncLog())
    return strip_inactive_conditional_blocks(substituted, variables)


@pytest.mark.parametrize(
    ("case_id", "topology", "explicit", "source"), _TOPOLOGY_FLAG_CASES
)
def test_topology_flag_combinations_pick_exactly_one_gate_branch(
    case_id, topology, explicit, source
):
    """AC-18/IC-4: the four flag combinations select one branch, never both.

    Unset renders the historic else branch (byte-identical to the golden
    active fixture); every explicit combination renders the new topology
    branch. The absent-variable branch semantics themselves are already
    asserted in ``tests/test_orchestrator_topology_conditionals.py``
    (``test_absent_variable_renders_the_else_branch_only``,
    ``test_explicit_true_renders_the_new_branch_only``,
    ``test_explicit_false_renders_the_else_branch_only``) and are not
    duplicated here.
    """
    rendered = _render_prospective_gate(topology, explicit, source)
    if case_id == "unset":
        assert rendered == strip_inactive_conditional_blocks(
            _topology_gate_line(), {"ROLE_ORCHESTRATOR_ACTIVE": "true"}
        )
        assert "Orchestrator-Singleton" in rendered
        assert "Orchestrator-Topologie" not in rendered
        return
    assert rendered.startswith(f"2. **Orchestrator-Topologie ({topology}):**")
    assert "Orchestrator-Singleton" not in rendered
    assert "G1 " in rendered
    assert rendered.count("Orchestrator-Topologie") == 1


def test_topology_flags_are_never_simultaneously_true():
    """AC-18 invariant: the four boolean flags can never all read ``"true"``.

    ``ORCH_TOPOLOGY_EXPLICIT`` is independent of the position triple, but a
    position flag is only true when a valid topology is set, and then exactly
    one of the three is true. An invalid value fails closed to all-false. The
    absent-variable / else-branch render is covered by the existing
    ``tests/test_orchestrator_topology_conditionals.py`` tests named in
    ``test_topology_flag_combinations_pick_exactly_one_gate_branch``.
    """
    four = (
        "ORCH_TOPOLOGY_EXPLICIT",
        "ORCH_TOPOLOGY_PRIMARY",
        "ORCH_TOPOLOGY_SUBAGENT",
        "ORCH_TOPOLOGY_HYBRID",
    )
    position = four[1:]
    for topology in ("", "primary", "subagent", "hybrid", "not-a-topology"):
        for explicit in (False, True):
            flags = _topology_flags(topology, explicit=explicit, source="project")
            assert not all(flags[name] == "true" for name in four)
            assert sum(flags[name] == "true" for name in position) <= 1


if __name__ == "__main__":
    if "--write" not in sys.argv:
        sys.exit("usage: python tests/test_ac01_render_identity.py --write")
    with tempfile.TemporaryDirectory() as td:
        manifest = render_matrix_hashes(Path(td))
    _MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    _MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {len(manifest)} hashes to {_MANIFEST}")
