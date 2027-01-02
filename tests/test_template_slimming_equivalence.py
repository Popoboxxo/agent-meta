"""B2 equivalence gate for the template-slimming migration.

Spec: ``docs/specs/2026-09-19-dynamic-routing-template-slimming.md`` §3.7 and
AC **B2** (B2a byte-identical / B2b normalized). The frozen pre-slimming
generated output lives in ``tests/fixtures/slimming-golden/`` (58 active roles,
Claude provider) and must never be regenerated or edited.

This module is the single B2 gate. It is written once (Task 12) and consumed by
the later migration tasks (13 knowledge, 14/15 generic + platform). Every
migration task extends the module-level registries below — that is the
agreed, documented shared-gate convention:

* ``_MIGRATED`` — template paths that had their inline ``## Anti-Recursion
  Guard`` prose replaced by ``{{ANTI_RECURSION_BLOCK}}``.
* ``_OUTPUT_GUARD_MIGRATED`` — template paths that had an inline canonical
  ``<output-guard>`` region replaced by ``{{OUTPUT_GUARD_BLOCK}}``.
* ``_PARSE_INPUT_MIGRATED`` — template paths that had an inline ``## 1. Parse
  input`` block replaced by ``{{PARSE_INPUT_BLOCK}}``.
* ``_KIND_REGISTRY`` — block kind → the registry above; the registries are
  independent (a template may migrate several kinds, or only one) and
  ``_MIGRATED_PATHS`` is their union.
* ``_NORMALIZATIONS`` — the declarative classification table (block kind →
  inline variants → expected post-migration text). A migration that produces a
  difference not attributable to exactly one declared entry fails the gate; a
  declared entry that is used nowhere fails too (no dead table entries).

What the gate checks
--------------------
1. **Golden comparison.** Each active role is re-rendered through the *real*
   per-role sync path (``_compose_role_content`` → ``_apply_content_pipeline``
   → ``_finalize_agent_content``). Roles whose template is not migrated must
   still be byte-identical to the golden. Migrated roles must match the golden
   after applying the declared normalizations. Before comparing, the golden's
   release-volatile project meta version/date tokens are ported to the current
   render's values (``_port_golden_meta_tokens``) so version bumps do not force
   a fixture rebaseline; per-role template versions stay frozen.
2. **Normalization marking.** Every detected region of a declared kind is
   attributed to exactly one declared variant; the attribution
   (``role → block kind → variant id``) is printed on mismatch.
3. **Inverse.** No declared normalization is dead.
4. **Pflichtsätze.** Input-Parsing / Output-Guard / Handoff-Format /
   Anti-Recursion markers present in the golden must survive into the render.
5. **Structural check for migrated-but-inactive templates** (the ``se-*`` set is
   inactive in this repo and has no golden): no inline variant region remains,
   the rendered template carries the canonical block text and the mandatory
   markers.

Golden rebaseline log (the frozen set is edited only with a documented reason):

* Task 1.12 (IC-18 no. 4, AC-47 part): ``orchestrator.md`` -- the golden case renders
  the repository's own ``.meta-config/project.yaml`` (a ``roles:`` SUBSET, 58 roles),
  so ``routing.rules[].input_contracts`` now keeps only contracts with an active
  producer (e.g. ``doctor-findings-v1``, ``db-schema-v1``, ``slo-report-v1`` and
  ``rag-pipeline-v1`` entries disappear where no active role produces them). Only
  ``input_contracts`` lines of the embedded routing JSON changed (12 hunks); the
  default (all roles) render is unchanged (AC-01 hashes untouched).
* Phase 1 (PR F, provider-channel fixes): eleven goldens rebaselined (checkout
  history: ``da1ee3ff`` provider-literal relocation, ``b3b3f406`` re-pinned
  ``based-on`` versions, plus per-role template version bumps).
  * Seven unmigrated roles drifted outside the normalization set:
    ``agent-meta-scout``, ``claude-expert``, ``continue-expert``,
    ``copilot-expert``, ``gemini-expert``, ``mammouth-expert``,
    ``opencode-expert``.
  * Four migrated roles drifted outside their declared normalization regions:
    ``agent-meta-manager``, ``developer``, ``knowledge-migrator``,
    ``release``. Their inline normalization regions are preserved verbatim, so
    the B2b attribution keeps running for them.
  * This rebaseline also repairs the migrated-role detection on Windows:
    ``render_env`` now stores ``source_path.relative_to(_REPO_ROOT).as_posix()``
    so ``source_paths`` matches the forward-slash ``_MIGRATED_PATHS`` registry.
    Previously every migrated role was classified unmigrated on Windows and the
    20 normalization-covered roles (A2A-line / ``</output-guard>`` position /
    Anti-Recursion block) were reported as spurious byte diffs; those goldens
    are unchanged. AC-01 hashes untouched.
* Task 28 (2e.2, IC-28/AC-59): new role ``meta-optimizer`` registered. **No
  golden rebaseline required**: the role is not in this repository's
  ``.meta-config/project.yaml`` ``roles:`` whitelist, so the real-sync render
  (``AGENT_META_TEST_REPO=… sync.py --validate``) contains no ``meta-optimizer``
  roster/name_index/routing row and ``orchestrator.md``/``agent-meta-manager.md``
  stay byte-identical (0 golden files changed). ``_GOLDEN_ROLE_COUNT`` stays 58.
* Task 30 (2e.4, IC-27/AC-59/AC-90/AC-91): the ``agent-meta-manager`` template
  gains the new section ``## 10c. Optimizer-Vorschläge anwenden (Advisory Mode)``
  (the three steps Analyse/Vorschau/Anwendung of IC-27 Rev. 3.1) and a minor
  version bump ``1.24.1 -> 1.25.0`` (new optional section). One golden file
  changed: ``agent-meta-manager.md``. The diff is limited to the frontmatter pin
  (``version:`` and ``generated-from: …@1.25.0``) plus the new section (36
  rendered lines); the frozen meta tokens (``1.2.0-beta.2`` / ``2026-09-13``)
  and the ``model:`` pin stay at their frozen values, and the declared
  normalization region of the role (the ``{{OUTPUT_GUARD_BLOCK}}`` replacement)
  is untouched, so the B2b attribution still runs for it. ``_GOLDEN_ROLE_COUNT``
  stays 58. AC-01 hashes rebaselined separately (see the rebaseline log in
  ``tests/test_ac01_render_identity.py``).
* Task 30 fix round (2e.4, review findings): the ``agent-meta-manager`` golden
  is rebaselined again for three *text* corrections inside §10c -- the
  "no manual edit" rule is scoped to the optimizer proposal path (a blanket
  "``project.yaml`` is never changed via ``Edit``" contradicted §8b/§13 and the
  admin-UI shortcut), the release/approval wording is corrected ("is not an
  approval"), and step 2 now states what ``preview.json`` carries. The section
  stays 36 rendered lines and the version pin stays ``1.25.0`` (the section was
  not yet released, so no further bump); the diff against the previous golden
  is exactly those three text lines. The frozen meta tokens and the ``model:``
  pin are untouched, so the B2b attribution is unaffected.
* Task 30 polish round (2e.4, review findings): one further *text* correction
  inside §10c -- the "no manual edit" rule now names §13 as well
  ("§3/§5/§8" -> "§3/§5/§8/§13 (confirmation, schema check, re-sync, SE
  cascade)"), because §13 (SE cascade) is a documented ``project.yaml`` change
  path next to §3/§5/§8. The golden is rebaselined again; the diff against the
  previous golden is exactly that one line. The section stays 36 rendered lines
  and the version pin stays ``1.25.0`` (the section was not yet released); the
  frozen meta tokens and the ``model:`` pin are untouched, so the B2b
  attribution is unaffected. ``_GOLDEN_ROLE_COUNT`` stays 58. AC-01 hashes
  rebaselined separately (see the rebaseline log in
  ``tests/test_ac01_render_identity.py``).
* Task 32 (CI fix, AC-49): orchestrator §3a (``Optimizer proposals``) is now
  gated on both ``ROLE_AGENT_META_MANAGER_ACTIVE`` and
  ``ROLE_META_OPTIMIZER_ACTIVE``. This repository's ``roles:`` whitelist does
  not include ``meta-optimizer``, so the section disappears from the default
  render (no dangling mention of an inactive role); template ``8.8.0 -> 8.8.1``.
  Rebaselined: ``orchestrator.md`` (frontmatter pins + the removed §3a block,
  leaving one blank-line gap). The frozen meta tokens and the ``model:`` pin
  stay at their frozen values; no other golden changed. AC-01 hashes
  rebaselined separately (see the rebaseline log in
  ``tests/test_ac01_render_identity.py``).
* Task 16 (SPEC-tmp-sink-injection, AC-19): the tmp-sink injection replaced the
  system-temp literals in the deployed agent text, so ten goldens were
  rebaselined. The diff was reviewed line by line first (red run recorded in
  ``docs/plans/2026-10-24-tmp-sink-injection-status.md``, Evidence Task 16) and
  contains only these categories:
  * ``docker logs`` / ``tail`` / ``tee`` / ``npm run …`` log destinations move
    from ``/tmp/...`` to ``.tmp/...`` (``{{TMP_SINK_PATH}}``) — ``tester``,
    ``e2e-tester``, ``devops-engineer``, ``docker``, ``code-reviewer``,
    ``developer`` and the matching inline code samples in ``validator``;
  * the resolved ``--basetemp`` now has the ``--basetemp="…"`` shape from
    ``TEST_COMMANDS`` (``tester``, ``test-executor``, ``e2e-tester``,
    ``documenter``); the golden freezes it as ``{{PYTEST_BASETEMP}}`` and
    ``_port_golden_pytest_basetemp`` substitutes the resolved value, because a
    concrete ``<tempdir>/<user>`` path would bind the committed fixture to one
    machine/CI user;
  * the scratch-path prose in ``test-executor`` names the configured sink
    (``.tmp/runs/``) instead of a generic "scratch/output path";
  * frontmatter pins (``version:`` / ``based-on:`` / ``generated-from: …@x``)
    for the ten templates whose version was bumped by Tasks 4/6 (and
    ``app-lifecycle-governor``, whose only change is the ``1.4.0 -> 1.4.1`` pin).
  The ``_NORMALIZATIONS`` entries ``OG-TAIL-DOCKER``, ``OG-TAIL-DEV`` and
  ``OG-PASS-CODE-REVIEWER`` were moved to the ``.tmp`` form in the same step so
  their B2b attribution keeps matching the rebaselined region. The frozen meta
  tokens (``1.2.0-beta.2`` / ``2026-09-13``) and the ``model:`` pins stay at
  their frozen values. AC-01 hashes rebaselined separately (see the rebaseline
  log in ``tests/test_ac01_render_identity.py``).
* Merge of ``origin/main`` (tmp-sink injection) into the evidence-gates branch
  (2026-10-25): the branch template already carried ``{{TMP_SINK_PATH}}``, but
  the frozen ``tester`` golden still held the pre-tmp-sink system-temp literals,
  so the merge conflicted in the frontmatter and the ``--basetemp`` line.
  The fixture was **re-derived from the real sync render**
  (``AGENT_META_TEST_REPO=… sync.py --validate`` plus the two documented inverse
  ports: the ``{{PYTEST_BASETEMP}}`` token and the stripped
  ``{{AUTO_COMMIT_BLOCK}}`` tail), not text-merged. It therefore carries the
  branch wording (``realistic *shapes*``, production-data constraints), main's
  ``.tmp`` literals and the ``version: 2.8.0`` /
  ``generated-from: 1-generic/tester.md@2.8.0`` pins; the ``model:`` pin stays at
  its frozen ``claude-haiku-4-5-20251001`` (ported by ``_GOLDEN_MODEL_MAP``).
  In the same step the ``accessibility-specialist`` golden is rebaselined for the
  missing blank line before ``**Gate:**`` (template ``0.6.0 -> 0.6.1``: one blank
  line plus the two frontmatter pins). No other golden changed.
* Test environments (SPEC-TEST-ENVIRONMENTS-2026-10-31): seven goldens changed,
  all for the same reason - a role-template version bump, not a migrated block.
  ``agent-meta-manager.md`` was **re-derived from the real sync render**
  (``AGENT_META_TEST_REPO=… sync.py --validate`` plus the documented inverse
  ports: the frozen meta tokens, the ``{{PYTEST_BASETEMP}}`` token and the
  stripped ``{{AUTO_COMMIT_BLOCK}}`` tail); its diff against the previous golden
  is the two frontmatter pins, the new §3 table row and the new
  ``## 18. Test environments`` recipe (43 lines), reviewed line by line. The six
  base-role goldens (``developer`` via ``agent-meta-developer``, ``tester``,
  ``docker``, ``devops-engineer``, ``e2e-tester``, ``test-executor``) were
  re-pinned **frontmatter only** - the red run's drift was exactly the
  ``version:``/``based-on:``/``generated-from:`` lines, so the rendered bodies
  stayed byte-identical (the unset gate block renders nothing). The ``model:``
  pins stay at their frozen values (ported by ``_GOLDEN_MODEL_MAP``), the
  declared normalization regions and ``_GOLDEN_ROLE_COUNT`` (58) are unchanged,
  and ``compact-golden`` was not touched. Diff manifest §20.
* Issue #1093 (``git`` agent keeps the platform name, drops empty remote-URL
  parentheses; ``git.md`` 2.1.0 -> 2.1.1): the red run's drift for ``git`` was
  exactly the two frontmatter pins (``version:`` / ``generated-from: …@2.1.1``);
  the rendered body is byte-identical because this repository's own render has a
  remote URL set. The golden was re-pinned **frontmatter only**. The frozen meta
  tokens, the ``model:`` pin, the declared normalization regions and
  ``_GOLDEN_ROLE_COUNT`` (58) are unchanged; ``compact-golden`` was not touched.
  AC-01 hashes rebaselined separately (see the rebaseline log in
  ``tests/test_ac01_render_identity.py``).
* Bug batch PR B (#1071/#1083/#1082): five goldens were re-pinned
  **frontmatter only** -- ``orchestrator`` (8.8.1 -> 8.9.0), ``senior-developer``
  (1.10.0 -> 1.11.0), ``meta-feedback`` (2.6.1 -> 2.7.0), ``tester``
  (2.9.0 -> 2.10.0) and ``data-engineer`` (0.6.1 -> 0.7.0). ``tester`` and
  ``data-engineer`` additionally carry the #1083 role-neutral descriptions.
  The real-sync render (``AGENT_META_TEST_REPO=… sync.py --validate``) confirmed
  that every body difference is either the stripped ``AUTO_COMMIT_BLOCK`` tail
  or sits inside a declared B2b normalization region, so the frozen meta tokens,
  the ``model:`` pins, the declaration regions and ``_GOLDEN_ROLE_COUNT`` (58)
  are unchanged. Diff manifest §22. AC-01 hashes rebaselined separately (see the
  rebaseline log in ``tests/test_ac01_render_identity.py``).
* Issue #1158 (G4 DoD/spec-gate): four goldens patched per hunk -- ``git``
  (2.1.2 -> 2.1.3, REQ commit format gated off), ``tester`` (2.10.0 -> 2.10.1,
  REQ naming gated off), ``planner`` (1.6.0 -> 1.6.1, APPROVED precondition) and
  ``orchestrator`` (8.10.0 -> 8.10.1, classify-gate sentence, planner gate,
  feature-lifecycle approve stage + neutral commit task). ``_GOLDEN_ROLE_COUNT``
  and the normalization table are unchanged; ``compact-golden`` patched for the
  same orchestrator/use-orchestrator deltas.
* Merge of main (#1157/#1162 orchestrator 8.11.0) into #1158: ``orchestrator``
  golden = main's golden plus G4's hunks, version 8.11.1; other goldens unchanged.
* Issue #1161 step 2 (G7): the ``orchestrator`` golden's ``route_intent`` JSON
  block is re-serialized compactly (``separators=(",", ":")``, one line instead
  of L214-1887); ``json.loads`` of old and new block is equal, every other byte
  is unchanged. Other goldens and ``compact-golden`` unchanged.
* Issue #1159 (G5, K-08/K-09): seventeen goldens patched per line. The project
  ``EXTRA_DONTS`` rule now points to ``agent-meta.config.example.yaml`` instead
  of the non-existent "CLAUDE.md Variablen-Tabelle" (exactly that one line in
  each of the 17 roles that render ``EXTRA_DONTS``); ``developer`` (via
  ``agent-meta-developer`` 2.0.3 -> 2.0.4) additionally changes its constraint
  line the same way, its escape example (the raw escape token was consumed by
  the render, K-09) and the two frontmatter pins. The red run's drift was
  exactly these lines; ``_GOLDEN_ROLE_COUNT``, the normalization table and
  ``compact-golden`` are unchanged.
* Issue #1190 (mode-topology gate, Task 21): ``orchestrator`` golden rebaselined
  for exactly the two release pins (8.11.1 -> 8.12.0) and the intended singleton
  topology wording (this repo declares ``topology: subagent``, so the explicit
  branch renders). An unset key renders the legacy line byte-for-byte
  (AC-16/AC-27), pinned separately in
  ``tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.*``.
  ``_GOLDEN_ROLE_COUNT``, the normalization table and every other golden are
  unchanged.
* Git trailer contract (``git`` 2.1.5 -> 2.2.0): the ``Commit trailers`` rule is
  extended with the precedence brief > project config (``commit.trailers``) >
  harness attribution; the ``COMMIT_TRAILERS_SET`` block renders nothing by
  default. The ``git`` golden was patched per hunk (the two frontmatter pins, the
  extended rule paragraph). The other 57 goldens,
  ``_GOLDEN_ROLE_COUNT`` (58) and ``compact-golden`` are unchanged. Diff manifest
  section 27.
* Issue #1186 T10 (2026-11-17, artifact-locations matrix): eight goldens rebaselined
  after the 10 non-SE templates switched their artifact paths to ``{{ARTIFACT_*}}``
  vars. Per-file: ``concept-reviewer`` (1.9.2 -> 1.9.3, ``docs/reviews/``),
  ``documenter`` (1.11.1 -> 1.11.2, ``docs/analysis/conclusion-*``), ``effort-estimator``
  (1.4.0 -> 1.4.1, ``ARTIFACTS: docs/analysis/*``), ``explorer`` (1.5.0 -> 1.5.1,
  version-only: ``{{ARTIFACT_SPIKES_DIR}}`` renders to the same ``docs/spikes/``),
  ``ideation`` (1.15.0 -> 1.15.1, ``docs/concepts/concept-<date>-*``),
  ``knowledge-migrator`` (1.5.2 -> 1.5.3, two ``<!-- artifact-read-ok -->`` markers),
  ``planner`` (1.6.1 -> 1.6.2, ``docs/plans/plan-<date>-*`` in three places) and
  ``requirements`` (1.9.1 -> 1.9.2, planner-artifact path). Version pins and
  rendered ``{{ARTIFACT_*}}`` paths / content markers only; the remaining 50 goldens,
  ``_GOLDEN_ROLE_COUNT`` (58), the normalization table and ``compact-golden`` are
  unchanged. AC-T4 digest ``d72cf5b2…`` -> ``d8c20af6…``; diff manifest entry in
  ``tests/fixtures/slimming-golden/README.md``.
* Issue #1186 T12 (2026-11-17, audit-role artifact matrix): ``app-lifecycle-governor.md`` golden
  rebaselined after ``{{TMP_SINK_PATH}}`` -> ``{{ARTIFACT_AUDITS_DIR}}`` for its long-report path.
  Exactly three lines moved: the frontmatter and ``generated-from`` version pins (1.4.1 -> 1.4.2)
  and the rendered artifact path (``.tmp/app-lifecycle-governor-<topic>.md`` ->
  ``docs/audits/lifecycle-<YYYY-MM-DD>-<topic>.md``, with the raw-evidence-on-``.tmp/`` clause).
  The other three audit roles (``security-auditor``, ``ai-security-guardian``, ``prompt-governor``)
  have no golden, so no other golden changed. ``_GOLDEN_ROLE_COUNT`` (58), the normalization table
  and ``compact-golden`` are unchanged. AC-T4 digest ``d8c20af6…`` -> ``22ac56a9…``; diff manifest
  entry in ``tests/fixtures/slimming-golden/README.md``.
* Issue #1307 (2026-11-19, git sentinel scope for gh-only calls): ``git.md`` golden rebaselined in
  exactly two lines — the sentinel paragraph gained the ``gh``-only exception sentence and the
  ``<tools>`` Bash line now reads "``git`` calls always prefixed … ``gh``-only calls without it".
  No version/generated-from pin, no project meta token and no normalization-table entry changed;
  the other 57 goldens, ``_GOLDEN_ROLE_COUNT`` (58) and ``compact-golden`` are unchanged.
  AC-T4 digest ``10f5c4c7…`` -> ``b18ac19c…``; diff manifest entry in
  ``tests/fixtures/slimming-golden/README.md``.
* #1335 (2026-11-23, payload attribution): default provider now renders variant C;
  equivalence test for the frozen variant-B golden now renders with B capabilities;
  corpus pins updated for git 2.2.2 + tester 2.10.2 + #1329 evidence line. The
  default Claude provider now declares both ``hook-agent-id`` and
  ``hook-role-field``, so the real render of ``git`` is
  variant C (zero sentinels) — the intended #1335 behavior. The frozen slimming
  golden for ``git`` is variant B (AC-06, 5 sentinels), so only the ``git`` render
  context in ``render_env`` now uses the established B capability set
  (``hook-agent-id`` only, mirroring ``_render_git(_pc("hook-agent-id"))`` in
  ``tests/test_git_sentinel_gh_scope.py``); no other role's render context changed
  and no assertion/threshold changed. The slimming corpus was re-pinned for the
  legitimate drift only: the #1329 ``Measured evidence only`` line plus the
  version pins of all seven #1329 roles (``code-reviewer`` 1.9.3 -> 1.9.4,
  ``developer`` 2.0.4 -> 2.0.5 / ``based-on`` 4.9.0 -> 4.9.1, ``devops-engineer``
  1.8.0 -> 1.8.1, ``e2e-tester`` 1.7.0 -> 1.7.1, ``git`` 2.2.0 -> 2.2.2,
  ``test-executor`` 1.3.0 -> 1.3.1, ``tester`` 2.10.1 -> 2.10.2). The five
  sentinel lines in ``slimming-golden/git.md`` remain byte-identical.
* #1167/T21 central golden rebaseline (2026-11-23,
  ``fix/decision-points-bundle-20261123``): #1167/T21: D-mandate gating extended to 24 roles;
  re-pin records intended rendered output. The branch also fixed the ``- {{#if …}}`` bullet
  form to ``{{#if …}}- `` in nine templates, so the gated REQ-mandate bullet no longer leaves a
  stray ``- `` in the rendered ``<constraints>`` DON'Ts list. Seven active goldens were
  re-pinned from the real per-role sync render (the same pipeline this ``render_env`` fixture
  mirrors), exactly one line each: ``data-engineer``, ``devops-engineer``, ``junior-developer``,
  ``principal-developer``, ``refactoring-specialist``, ``senior-developer`` and
  ``ui-ux-designer``. Every frozen meta token, ``{{PYTEST_BASETEMP}}`` token, ``model:`` pin,
  frontmatter version pin and declared normalization region is untouched; the other 51
  goldens, ``_GOLDEN_ROLE_COUNT`` (58), the normalization table and ``compact-golden`` are
  unchanged. No assertion or whitelist was weakened. AC-T4 digest
  ``5db70169..`` -> ``1c26fbc9..`` (diff manifest entry in the golden README).

* #T21: version bump after REQ-gating content change (2026-11-23, 18 template PATCH bumps /
  based-on re-pins): 15 slimming goldens re-pinned in their ``version:`` / ``generated-from:``
  pins only (data-engineer, devops-engineer, documenter, e2e-tester, git, junior-developer,
  orchestrator, principal-developer, refactoring-specialist, senior-developer, tester,
  ui-ux-designer and the three topology-orchestrator goldens); compact-golden orchestrator and
  the git-payload-attribution fixtures likewise. Every value was read from the authoritative
  source template, not guessed. All frozen meta tokens, ``{{PYTEST_BASETEMP}}`` tokens, ``model:``
  pins, ``_GOLDEN_ROLE_COUNT`` (58), the normalization table and every body line stay untouched.
  No assertion or whitelist weakened. AC-T4 digests recomputed with ``_fixture_tree_sha256``.

* #1344 (subagent dispatch + orchestrator 8.12.5, PATCH bump): exactly five orchestrator
  goldens re-pinned in their ``version:`` / ``generated-from:`` pins only (slimming-golden,
  compact-golden and the three topology-orchestrator goldens). Values read from the
  authoritative source template, not guessed. All frozen meta tokens, ``{{PYTEST_BASETEMP}}``
  tokens, ``model:`` pins, ``_GOLDEN_ROLE_COUNT`` (58), the normalization table and every body
  line stay untouched; the other 53 goldens are unchanged. No assertion or whitelist weakened.
  AC-T4 digests recomputed with ``_fixture_tree_sha256``; re-pin records intended output.

* #1341 (post-upgrade cleanup in ``/upgrade-meta``, MINOR bump ``1.27.0 -> 1.28.0``):
  the ``agent-meta-manager`` template gains step 5 of the upgrade order of
  operations — the post-upgrade cleanup contract (backup inventory, lost
  ``variables.*`` values, ``--prune-sync-backups`` after a ``--dry-run``,
  ``--check`` drift gate, artifact triage with commit/ignore/delete, and a
  closed-loop result block; tests must not assert against generated files). One
  golden changed: ``agent-meta-manager.md`` — the diff is exactly the
  frontmatter pin (``version:`` and ``generated-from: …@1.28.0``) plus the seven
  new rendered body lines. All frozen meta tokens, the ``model:`` pin, the
  declared normalization region, ``_GOLDEN_ROLE_COUNT`` (58) and the 57 other
  goldens stay untouched; no ``compact-golden`` file exists for this role.
  No assertion or whitelist weakened. AC-01 hashes rebaselined separately (see
  the rebaseline log in ``tests/test_ac01_render_identity.py``).

* PR #1399 (provider-literal neutralisation, PATCH bump ``1.28.0 -> 1.28.1``): two
  body lines of the #1341 post-upgrade cleanup step lose their provider literals
  (``CLAUDE.md`` / ``AGENTS.md`` -> "the provider context files at the project
  root"; ``.opencode/agent-meta-state.json`` -> "the provider's
  ``agent-meta-state.json``"). One golden changed: ``agent-meta-manager.md`` —
  the diff is exactly the frontmatter pin (``version:`` and ``generated-from:
  …@1.28.1``) plus those two body lines. All frozen meta tokens, the ``model:``
  pin, the declared normalization region, ``_GOLDEN_ROLE_COUNT`` (58) and the 57
  other goldens stay untouched. No assertion or whitelist weakened. AC-01 hashes
  (9 provider keys) and the fixture-tree digests rebaselined with the same reason.

* Issue #1431 T5 (``{{AGENT_META_REL_PATH}}`` prefix for ``docs/RELEASE_GATES.md``,
  PATCH bump ``1.13.1 -> 1.13.2``): the release template's gate-doc reference
  becomes ``{{AGENT_META_REL_PATH}}docs/RELEASE_GATES.md`` so a project install
  points into the submodule tree while a standalone export resolves the prefix
  to empty. One golden changed: ``release.md`` -- the diff is exactly the
  frontmatter pin (``version:`` and ``generated-from: …@1.13.2``) plus that one
  body line (now ``.agent-meta/docs/RELEASE_GATES.md`` in this repo's render).
  All frozen meta tokens, the ``model:`` pin, the declared normalization region,
  ``_GOLDEN_ROLE_COUNT`` (58) and the 57 other goldens stay untouched. No
  assertion or whitelist weakened. AC-01 hashes (9 provider keys) and the
  fixture-tree digests rebaselined with the same reason.

* Issue #1337 (approval delegation for spec/plan status): frontmatter pins only
  -- ``orchestrator`` 8.13.1 -> 8.14.0, ``concept-specifier`` 1.4.2 -> 1.5.0,
  ``concept-reviewer`` 1.9.4 -> 1.10.0, ``validator`` 4.8.1 -> 4.9.0 (new
  ``{{#if SPEC_PLAN_APPROVAL_DELEGATED}}`` convention text; the default
  ``user-only`` render strips every block, so the bodies are byte-identical).
  All frozen meta tokens, the ``model:`` pins, the declared normalization
  regions and ``_GOLDEN_ROLE_COUNT`` (58) stay untouched; the other 54 goldens
  are unchanged and no assertion or whitelist was weakened. AC-01 hashes
  (9 provider keys), the compact/topology orchestrator pins, the
  ``_GOLDEN_CORPUS_SHA256`` gate and the fixture-tree digests were rebaselined
  with the same reason.

* Issue #1510 PR 1 (matrix-sourced spec/plan paths + bound master-rule
  references): five goldens changed -- ``concept-specifier`` (1.5.0 -> 1.5.1),
  ``concept-reviewer`` (1.10.0 -> 1.10.1), ``planner`` (1.6.2 -> 1.6.3),
  ``ideation`` (1.15.1 -> 1.15.2) and ``requirements`` (1.10.0 -> 1.10.1).
  Per file: the two frontmatter pins plus the intended body change --
  ``concept-reviewer`` names ``docs/specs/`` and loses the unconditional
  master-rule parenthetical, ``concept-specifier`` names ``docs/specs/`` in the
  handoff, ``ideation`` collapses its classification note to one parenthesized
  sentence, ``planner`` is pins-only, ``requirements`` gains the gated
  spec/plan path line. Frozen meta tokens, ``{{PYTEST_BASETEMP}}`` tokens,
  ``model:`` pins, the normalization table, ``_GOLDEN_ROLE_COUNT`` (58) and
  every other golden are unchanged; no assertion or whitelist was weakened.
  ``_GOLDEN_CORPUS_SHA256`` and the AC-T4 digest were rebaselined with the same
  reason (diff manifest entry in ``tests/fixtures/slimming-golden/README.md``).

* Issue #1510 PR 2 (one plan location + legacy plan notice): two goldens
  changed -- ``planner`` (1.6.3 -> 1.7.0) and ``requirements`` (1.10.1 ->
  1.10.2). Per file: the two frontmatter pins plus the intended body change --
  planner §5 becomes "Persist (one location)" (two bullets -> three, one marked
  Bestand line), its Write bullet and ``**Persisted to:**`` line lose the wiki
  target; requirements drops the wiki alternative from its planner-boundary
  line. Frozen meta tokens, ``{{PYTEST_BASETEMP}}`` tokens, ``model:`` pins,
  the normalization table, ``_GOLDEN_ROLE_COUNT`` (58) and every other golden
  are unchanged; no assertion or whitelist was weakened. ``_GOLDEN_CORPUS_SHA256``
  and the AC-T4 digest were rebaselined with the same reason (diff manifest
  entry in ``tests/fixtures/slimming-golden/README.md``).

* Issue #1256 (runtime-gate enforce kernel): the ``agent-meta-manager``
  template gains the new section ``## 10f. Runtime-Gate (Gate-Plugin)`` (where
  the runtime gate is configured, that ``enforce`` is code-gated and not a
  config switch) and a PATCH bump ``2.0.2 -> 2.0.3``. One golden changed:
  ``agent-meta-manager.md`` -- the diff is exactly the frontmatter pins
  (``version:`` and ``generated-from: …@2.0.3``) plus the 16 rendered lines of
  §10f. Frozen meta tokens, the ``model:`` pin, the declared normalization
  region, ``_GOLDEN_ROLE_COUNT`` (58) and every other golden are unchanged; no
  assertion or whitelist was weakened. ``_GOLDEN_CORPUS_SHA256`` and the AC-T4
  digest were rebaselined with the same reason (diff manifest entry in
  ``tests/fixtures/slimming-golden/README.md``).

* Issue #1256 follow-up (provider-agnostic §10f): the ``templates.provider-literal``
  check (IC-32) flagged the provider-specific plugin path in the §10f artifact
  row. The row now reads ``<plugin_dir>/agent-meta-runtime-gate<plugin_ext>`` and
  names ``plugin_dir``/``plugin_ext`` as provider-config keys; the
  ``.agent-meta-managed`` index mention and the generator reference stay. Version
  stays ``2.0.3``. One golden changed: ``agent-meta-manager.md`` -- the diff is
  exactly that one table line (no frontmatter pin change). Frozen meta tokens,
  the ``model:`` pin, the declared normalization region, ``_GOLDEN_ROLE_COUNT``
  (58) and every other golden are unchanged; no assertion or whitelist was
  weakened. ``_GOLDEN_CORPUS_SHA256`` and the AC-T4 digest were rebaselined with
  the same reason (diff manifest entry in ``tests/fixtures/slimming-golden/README.md``).

* Issue #1256 (P6 green, 2026-12-16; MODE=enforce/STRICT=true flip): the
  ``agent-meta-manager`` template §10f updates the declarative ``plugin-mode``
  row and the "Harte Tatsache" paragraph and bumps the PATCH version
  ``2.0.3 -> 2.0.4``. One golden changed: ``agent-meta-manager.md`` -- the diff
  is exactly the two frontmatter pins plus the two §10f lines. Frozen meta
  tokens, the ``model:`` pin, the declared normalization region,
  ``_GOLDEN_ROLE_COUNT`` (58) and every other golden are unchanged; no
  assertion or whitelist was weakened. ``_GOLDEN_CORPUS_SHA256`` and the AC-T4
  digest were rebaselined with the same reason (diff manifest entry in
  ``tests/fixtures/slimming-golden/README.md``).

* Issue #1278 follow-up (report-contract wired into the audit roles): three goldens
  rebaselined after each audit role gained one `report-contract` reference line --
  `app-lifecycle-governor` (1.4.3 -> 1.5.0), `dependency-auditor` (1.7.2 -> 1.8.0) and
  `log-analyzer` (1.6.2 -> 1.7.0). Each diff is the two frontmatter pins plus exactly
  that one body line (`app-lifecycle-governor` before the closing summary, the other
  two after it). The three remaining audit-contract roles have no golden.
  `_GOLDEN_ROLE_COUNT` (58), the normalization table and `compact-golden` are
  unchanged. No assertion or whitelist was weakened. `_GOLDEN_CORPUS_SHA256` and the
  AC-T4 digest were rebaselined with the same reason (diff manifest entry in
  `tests/fixtures/slimming-golden/README.md`).

* Issue #1279 (checkpoint/progress read side + BARRIER trigger): the
  ``orchestrator`` template documents the concrete ``--checkpoint`` BARRIER
  trigger, the writer-responsibility table and the ``--progress-report`` read
  command (8.14.0 -> 8.15.0). One golden changed: ``orchestrator.md`` -- the two
  frontmatter pins plus exactly the checkpointing block. ``compact-golden`` and
  the four topology-orchestrator goldens were re-pinned for the same template
  change. ``_GOLDEN_ROLE_COUNT`` (58) and the normalization table are unchanged.
  No assertion or whitelist was weakened. `_GOLDEN_CORPUS_SHA256` and the AC-T4
  digest were rebaselined with the same reason (diff manifest entry in
  `tests/fixtures/slimming-golden/README.md`).
* Issue #1549 (dispatch verification): the ``worker-liveness`` rule gains three
  obligations and the orchestrator template (8.17.0 -> 8.18.0) carries them as
  one dispatch-mechanics paragraph. One golden changed: ``orchestrator.md`` --
  the two frontmatter pins plus exactly that paragraph. ``compact-golden`` and
  the three equality-compared topology-orchestrator goldens were re-pinned for
  the same template change; the masked-baseline topology fixtures keep their
  frozen pins and strip the paragraph as a post-baseline deviation.
  ``_GOLDEN_ROLE_COUNT`` (58) and the normalization table are unchanged. No
  assertion or whitelist was weakened. ``_GOLDEN_CORPUS_SHA256`` and the AC-T4
  digest were rebaselined with the same reason (diff manifest entry in
  ``tests/fixtures/slimming-golden/README.md``).

* Issue #1546 (context-roster reduction: agent descriptions trimmed): 50 of the
  58 goldens were re-pinned in their frontmatter ``description:`` block only
  (exact block from the gate's own render; all other lines untouched). Verified
  with the gate comparison itself: after the re-pin every role matches, and the
  diff before the re-pin was description-only for all 50 (8 goldens carry an
  unchanged description and stayed untouched). Frozen meta tokens,
  ``{{PYTEST_BASETEMP}}`` tokens, ``model:`` pins, normalization regions and
  ``_GOLDEN_ROLE_COUNT`` (58) are unchanged; no assertion or whitelist was
  weakened. ``_GOLDEN_CORPUS_SHA256`` and the AC-T4 digest follow (diff manifest
  entry in ``tests/fixtures/slimming-golden/README.md``).

* Issue #960 (model range, S3-T1): the orchestrator template documents the §4
  tier bracket as one unconditional paragraph (``Model range (Taskgröße →
  Tier-Klammer)``) and bumps the version (8.18.0 -> 8.19.0, Minor). One golden
  changed: ``orchestrator.md`` -- the two frontmatter pins plus exactly that
  paragraph. ``compact-golden`` and the three equality-compared
  topology-orchestrator goldens were re-pinned for the same template change; the
  masked-baseline topology fixtures keep their frozen pins and strip the
  paragraph as a post-baseline deviation (``_UNCONDITIONAL_AFTER_BASELINE_960``).
  ``_GOLDEN_ROLE_COUNT`` (58) and the normalization table are unchanged. No
  assertion or whitelist was weakened. ``_GOLDEN_CORPUS_SHA256`` and the AC-T4
  digest were rebaselined with the same reason (diff manifest entry in
  ``tests/fixtures/slimming-golden/README.md``).

* Issue #778 F-2 (routing pointer consolidation, S3-T5 follow-up): 29 goldens
  rebaselined through the real per-role sync render plus the documented inverse
  ports (frozen meta tokens, ``{{PYTEST_BASETEMP}}``, the ``model:`` pin via
  ``_GOLDEN_MODEL_MAP``, the stripped ``{{AUTO_COMMIT_BLOCK}}`` tail) while
  preserving every existing B2b normalization-region variant. The diffs are the
  intended rendered template changes: the ``**Delegation (reference only):**``
  line becomes the central ``**Handoff:**`` pointer, delegation-arrow boundary
  text becomes arrow-free, and the frontmatter ``version:`` /
  ``generated-from:`` pins advance. Affected roles:
  ``accessibility-specialist``, ``app-lifecycle-governor``,
  ``bug-feature-analyzer``, ``code-reviewer``, ``concept-architect``,
  ``concept-reviewer``, ``concept-specifier``, ``data-engineer``,
  ``dependency-auditor``, ``design-system-architect``, ``documenter``,
  ``e2e-tester``, ``feedback``, ``frontend-component-engineer``, ``ideation``,
  ``incident-responder``, ``meta-feedback``, ``planner``,
  ``principal-developer``, ``product-manager``, ``refactoring-specialist``,
  ``release``, ``requirements``, ``senior-developer``, ``technical-writer``,
  ``test-executor``, ``tester``, ``ui-ux-designer`` and ``validator``. Four of
  them (``accessibility-specialist``, ``code-reviewer``, ``concept-reviewer``,
  ``dependency-auditor``) also carry the worktree's P3 rules-index hunks;
  ``intern-developer`` and ``orchestrator`` were not touched (F-6). Frozen meta
  tokens, ``{{PYTEST_BASETEMP}}`` tokens, ``model:`` pins, the normalization
  table, ``_GOLDEN_ROLE_COUNT`` (58) and the other 29 goldens are unchanged.
  ``_GOLDEN_CORPUS_SHA256`` and the AC-T4 digest were rebaselined with the same
  reason (diff manifest entry in ``tests/fixtures/slimming-golden/README.md``).

* Issue #1211 (issue-conventions default flip): four goldens were rebaselined
  through the real per-role sync render plus the documented inverse ports
  (frozen meta tokens, ``{{PYTEST_BASETEMP}}`` token, ``model:`` pins, stripped
  ``{{AUTO_COMMIT_BLOCK}}`` tail), preserving the existing B2b normalization
  region variants byte-for-byte: ``feedback.md``, ``meta-feedback.md``,
  ``bug-feature-analyzer.md`` and ``git.md``. The diff is the intended
  taxonomy/neutral-block render replacing the deleted legacy tables (plus the
  ``git.md`` issue-naming lines now sourced from the taxonomy). The other 54
  goldens, ``_GOLDEN_ROLE_COUNT`` (58), the normalization table and the frozen
  meta tokens are unchanged; ``_GOLDEN_CORPUS_SHA256`` and the AC-T4 digest
  follow (diff manifest entry in ``tests/fixtures/slimming-golden/README.md``).

* SPEC-delegation-first-orchestrator: the orchestrator template gains the
  gated Direct-Read Policy (§1a) and the ``Research Brief`` §6 format
  (8.19.0 -> 8.20.0), and the explorer template gains the gated Briefing
  intake section (1.5.1 -> 1.6.0). Both render with the project default
  ``orchestrator.delegation-first: true``. Two goldens changed:
  ``orchestrator.md`` (version pins, §1a, Research Brief block) and
  ``explorer.md`` (version pins, Briefing intake section). The
  ``render_env`` fixture now mirrors the production per-provider
  ``PIPELINE_DETAILS_DIR`` injection so the live placeholder resolves like
  the real sync render. ``compact-golden`` and the three equality-compared
  topology-orchestrator goldens were re-pinned for the same template changes;
  the masked-baseline topology fixtures keep their frozen pins and strip the
  delegation-first deviations (``_strip_delegation_first_deviations``).
  ``_GOLDEN_ROLE_COUNT`` (58) and the normalization table are unchanged. No
  assertion or whitelist was weakened. ``_GOLDEN_CORPUS_SHA256`` and the
  AC-T4 digest were rebaselined with the same reason (diff manifest entry in
  ``tests/fixtures/slimming-golden/README.md``).

* #1004 Phase 1 (planner plan contract, ``planner.md 1.7.1 -> 1.8.0``): §3 is
  rewritten from "Plan-Template" to "Plan-Vertrag" — ten mandatory task fields
  in binding order (``**Files:**`` before ``**Interfaces:**``), the three
  mandatory sections ``## Parallelisierungs-Matrix``, ``## Phasen- und
  PR-Grenzen`` and ``## Live-Verifikation``, the extended ``## Task-Übersicht``
  and the precedence rules in the constraints block. One golden changed:
  ``planner.md`` — the two frontmatter pins (``version:``,
  ``generated-from: …@1.8.0``) plus the rendered §3 rewrite (58 insertions, 14
  deletions; the template body moved to a four-backtick fence so the nested
  ``mermaid`` block stays intact). The frozen meta token, the ``model:`` pin
  (``claude-sonnet-5``) and both declared B2b normalization regions
  (``OUTPUT_GUARD`` ``OG-PASS-PLANNER``, ``PARSE_INPUT``
  ``PI-BLANK-SOURCES``) are untouched, so the B2b attribution still runs for
  the role. The other 57 goldens, ``_GOLDEN_ROLE_COUNT`` (58) and the
  normalization table are unchanged. ``_GOLDEN_CORPUS_SHA256`` and the AC-T4
  digest were rebaselined with the same reason (diff manifest entry in
  ``tests/fixtures/slimming-golden/README.md``).
* #1004 part F (planner read-only Bash allowlist, ``planner.md 1.8.0 ->
  1.9.0``; orchestrator wave resume, ``orchestrator.md 8.20.0 -> 8.21.0``):
  two goldens changed. ``planner.md`` gains ``- Bash`` in the tool list, the
  rendered ``## Bash allowlist (exact argv forms)`` section (15 exact argv
  forms, the rules block, the read-only-by-contract sentence and the
  Convention-boundary classification), the ``**Bash**`` bullet in the
  ``<tools>`` block and the allowlist precedence bullet in the constraints.
  ``orchestrator.md`` gains ``### 7a. Resume nach einer Welle`` (gated on
  ``SPEC_PLAN_WORKFLOW_ENABLED``, so a matrix render without the spec/plan
  workflow only moves by the pins) and the ``PLAN_RESUME`` field of the output
  contract. The frozen meta token, the ``model:`` pins and the two declared B2b
  normalization regions are untouched, so the B2b attribution still runs for the
  planner. The other 56 goldens, ``_GOLDEN_ROLE_COUNT`` (58) and the
  normalization table are unchanged; ``_FIXTURE_TREES`` (ac01-baseline,
  slimming-golden, compact-golden) and the context-budget pins were re-pinned
  in the same step.
* #1004 part F CI repair (no template semantics): the rendered
  ``### 7a. Resume`` paragraph pointed at the lazy-load reference without the
  ``{{AGENT_META_REL_PATH}}`` prefix, which the #932 invariant
  (``test_932_orchestrator_reference_resolves_through_rel_path``) forbids for an
  embedded install. ``orchestrator.md`` moves by exactly that one rendered line;
  no other golden, ``_GOLDEN_ROLE_COUNT`` (58) or normalization entry changed.
  ``_FIXTURE_TREES`` and ``_GOLDEN_CORPUS_SHA256`` were re-pinned accordingly
  (diff manifest entry in ``tests/fixtures/slimming-golden/README.md``).
* #1690 (manager topic index, ``agent-meta-manager.md 2.1.0 -> 2.2.0``): the
  ``agent-meta-manager`` golden gains ``## 19. Where is what`` plus its two
  version pins; no other golden, ``_GOLDEN_ROLE_COUNT`` (58) or normalization
  entry changed. ``_FIXTURE_TREES`` and ``_GOLDEN_CORPUS_SHA256`` were
  re-pinned accordingly (diff manifest entry in
  ``tests/fixtures/slimming-golden/README.md``).
* Model library (``agent-meta-manager.md 2.2.0 -> 2.3.0``): the
  ``agent-meta-manager`` golden gains ``## 8d. Model library`` plus the pointers
  to it and its two version pins; no other golden or normalization entry changed
  (diff manifest entry in ``tests/fixtures/slimming-golden/README.md``).
* Release defaults (``release.md 1.14.0 -> 1.15.0``, ``git.md 2.3.0 -> 2.3.1``,
  ``agent-meta-manager.md 2.3.0 -> 2.3.1``): advisory checklist, CHANGELOG format
  and single-tag push; no other golden or normalization entry changed (diff
  manifest entry in ``tests/fixtures/slimming-golden/README.md``).

* #1690 AC3 (``agent-meta-manager.md 2.3.2 -> 2.4.0``): progressive disclosure
  below the template soft cap (300 lines / 20 KB); the prompt body is replaced
  by compact decision rules + the topic index and points at
  ``docs/guides/agent-meta-manager-playbook.md``. Only the
  ``agent-meta-manager`` golden changed (diff manifest entry in
  ``tests/fixtures/slimming-golden/README.md``); the frozen meta tokens and
  the declared normalization regions are untouched.
* Local model routing (D9/D10/D11, 2026-12-27, ``feat/local-model-routing``;
  ``orchestrator.md 8.21.0 -> 8.22.0``, ``ideation.md 1.15.3 -> 1.16.0``,
  ``concept-specifier.md 1.5.2 -> 1.6.0``, ``concept-architect.md 1.4.3 ->
  1.5.0``): ``orchestrator.md`` gains the D10 default-ON §4b runtime
  local-delegation instructions, the unconditional D9 write-verification
  paragraph and pointer, the §7 step-6 proof sentence, the D11 default-on
  spawn-limit block and tracker counters, the D9/D10/D11 recovery rows, the §11
  local mention and its two version pins; the three role-level goldens move by
  their version pins only (threshold placeholders render byte-identical
  defaults). The frozen meta tokens, ``model:`` pins and normalization regions
  are untouched. The other 54 goldens, ``_GOLDEN_ROLE_COUNT`` (58) and the
  normalization table are unchanged. ``_GOLDEN_CORPUS_SHA256`` and the AC-T4
  digest follow (diff manifest entry in
  ``tests/fixtures/slimming-golden/README.md``).

* #1674 (refused-commit fallback, 2026-12-30, ``developer.md 4.9.1 -> 4.10.0``
  and ``orchestrator.md 8.23.0 -> 8.24.0``): ``developer.md`` gains the
  refused-commit fallback bullet in ``<constraints>`` (the ``agent-meta-developer``
  platform override replaces ``<constraints>``, so its golden moves only in the
  ``based-on`` pin); ``orchestrator.md`` extends the §7 step-4 partial line with
  the worker commit-refusal delegation to ``git`` and adds the refused-commit
  note to the Direct-Dispatch partial. Only the ``developer``/``orchestrator``
  goldens changed; the frozen meta tokens, the ``model:`` pin, the other 56
  goldens, ``_GOLDEN_ROLE_COUNT`` (58) and the normalization table are
  unchanged. ``compact-golden``, the topology orchestrator goldens and
  ``_GOLDEN_CORPUS_SHA256``/AC-T4 digests follow (diff manifest entry in
  ``tests/fixtures/slimming-golden/README.md``).

* #1767 (native ask-user default, 2026-12-30, ``developer.md 4.10.0 -> 4.11.0``,
  ``agent-meta-developer 2.0.5 -> 2.0.6``, ``frontend-component-engineer
  0.6.2 -> 0.7.0``, ``ideation 1.16.0 -> 1.17.0``, ``bug-feature-analyzer
  1.6.1 -> 1.7.0``, ``agent-meta-manager 2.4.0 -> 2.5.0`` and ``orchestrator
  8.24.0 -> 8.25.0``): the shared rule ``ask-user-default`` + directive snippet
  reach the listed roles' constraints/workflow and the orchestrator §11 guide
  generalizes the native-tool-first default to every user question. Only those
  six goldens changed; the frozen meta tokens, the ``model:`` pin, the other
  52 goldens, ``_GOLDEN_ROLE_COUNT`` (58) and the normalization table are
  unchanged. ``compact-golden``/``agents-managed.md``, the topology
  orchestrator goldens, AC-01 hashes and the AC-T4 digest follow (diff
  manifest entry in ``tests/fixtures/slimming-golden/README.md``).

* #1773 (no micro-subagent spawns, 2026-12-30, ``orchestrator.md 8.22.0 ->
  8.23.0``): the §1a Direct-Read Policy gains the no-micro-spawn, reuse-known-
  facts, batching/in-session-dedup and delegation-boundary bullets and narrows
  the heuristic carve-out for single-command lookups. Only the
  ``orchestrator`` golden changed (frontmatter pins + those §1a lines); the
  frozen meta tokens, the other 57 goldens, ``_GOLDEN_ROLE_COUNT`` (58) and
  the normalization table are unchanged. ``_GOLDEN_CORPUS_SHA256`` and the
  AC-T4 digest follow (diff manifest entry in
  ``tests/fixtures/slimming-golden/README.md``).

* #1722 (tag-push denial handback, 2026-12-31, ``release.md 1.15.0 -> 1.16.0``,
  ``git.md 2.3.1 -> 2.3.2``): the release workflow and the git operation table
  gain the message-only ``Tag-push denial fallback (ADR 0026)`` paragraph
  (``STATUS: partial`` + exact ``git push origin refs/tags/<tag>`` command for
  the user, no retry, no other role) plus their version pins. Only the
  ``release``/``git`` goldens changed; the frozen meta tokens, the ``model:``
  pin, the other 56 goldens, ``_GOLDEN_ROLE_COUNT`` (58) and the normalization
  table are unchanged. ``_GOLDEN_CORPUS_SHA256`` and the AC-T4 digest follow
  (diff manifest entry in ``tests/fixtures/slimming-golden/README.md``).

* #1794 (spec/plan pipeline guard, 2026-12-31, ``orchestrator.md 8.25.0 ->
  8.26.0``, ``concept-specifier.md 1.6.0 -> 1.7.0``, ``planner.md 1.10.0 ->
  1.11.0``, ``concept-reviewer.md 1.10.3 -> 1.11.0``): orchestrator §0 gains the
  6-step chain (spec-draft -> review report -> user approval -> plan only
  against `Status: APPROVED`), the repo-write ban with author materialization
  and write-denial recovery/blocker, the Write-tool precision and the
  `ARTIFACT_PATHS`/`REVIEW_STATUS`/`APPROVAL_STATUS` completion fields;
  concept-specifier writes the draft before review; planner plans only against
  an approved spec and materializes with write-denial fallback; concept-reviewer
  requires the report before approval and separates verdict from document
  status. Four goldens changed; the other 54 goldens, `_GOLDEN_ROLE_COUNT`
  (58) and the normalization table are unchanged. `compact-golden`, the
  topology orchestrator goldens, AC-01 hashes and the AC-T4 digest follow
  (diff manifest entry in `tests/fixtures/slimming-golden/README.md`).

* Intent-routing stage 6a (2027-01-02, ``code-reviewer.md 1.9.8 -> 1.9.9``):
  ``orchestrator.md`` gains the five stage selection marks and the gated
  ``_selections.md`` pointer line; ``code-reviewer.md`` moves the domain
  specialists before the pass and adds ``MISSING_SPECIALISTS``. Two goldens
  changed (``orchestrator.md``, ``code-reviewer.md``); the other 56 goldens,
  ``_GOLDEN_ROLE_COUNT`` (58) and the normalization table are unchanged.
  ``compact-golden/orchestrator.md`` takes the pointer line; the topology
  orchestrator goldens, `_GOLDEN_CORPUS_SHA256` and the AC-T4 digest follow
  (diff manifest entry in ``tests/fixtures/slimming-golden/README.md``).

* D11 spawn-row namespace fix (2026-12-27, ``feat/local-model-routing``
  follow-up; scenario 109 false-fail under ``ignore-preferred``): the nine
  per-class spawn rows in the D11 block render as nested bullets
  (``  - <class>: …``) under the "Effective per-class limits" parent so a doc
  row such as ``- preferred: max-parallel=…`` no longer satisfies the anchored
  top-level pool-line grep ``^- preferred: `` (the real preferred pool line is
  correctly absent under ``ignore-preferred: true``). The orchestrator golden
  moves by exactly the two-space indent on the 9 spawn class rows per block
  (18 rows; the block renders in both §6 and §10); no value, prose, meta token
  or other line changed. The compact golden and the three orchestrator
  topology goldens take the identical indent; the 10 per-provider AC-01
  orchestrator hashes were re-pinned via
  ``test_ac01_render_identity.py --write``. The dispatch-form 1344 baseline
  neutralizers and the developer-tiers §4b section fixture were regenerated in
  the same fix round; no gate, assertion or ignore-*/D10/D11 contract was
  weakened.

* #1696 (audit P1 template fixes, 2026-12-31, five provider-expert templates
  ``1.0.0 -> 1.0.1``): seven full-replacement `2-platform` templates gain the
  missing `STATUS:`/`RESULT:`/`ARTIFACTS:` output-contract block and four
  over-long descriptions are shortened; only the five expert goldens changed
  (frontmatter pins + appended `## Output contract` section + platform-unique
  `ARTIFACTS:` line for the line-duplication ratchet). The frozen meta
  tokens, the `model:` pins, the other 53 goldens, `_GOLDEN_ROLE_COUNT` (58)
  and the normalization table are unchanged. `_GOLDEN_CORPUS_SHA256` and the
  AC-T4 digest follow (diff manifest entry in
  `tests/fixtures/slimming-golden/README.md`).

* #1696 (audit low-priority template fixes, 2026-12-31, fifteen templates
  patch-bumped): nine templates gain the canonical English extension-hook
  line (`intern-developer` 1.2.0 -> 1.2.1; `se-architect`/`se-critic` 2.2.3 ->
  2.2.4; `se-requirements` 2.3.1 -> 2.3.2; the five provider experts 1.0.1 ->
  1.0.2; L0-078, L0-117, L0-123, L0-138, L0-167, L0-173, L0-179, L0-185,
  L0-195); six templates drop only the stale nonexistent `schemas/*.json` path
  prefix while keeping the required-fields sentence (`api-specialist` 1.8.2,
  `code-reviewer` 1.9.8, `devops-engineer` 1.8.3, `export-manager` 1.6.1,
  `performance-optimizer` 1.8.1, `ui-ux-designer` 1.6.4; L0-419..L0-423,
  L0-425); the three inactive `se-*` templates also gain `prompt_mode: modern`
  (L0-021, L0-023, L0-028; no golden). Twelve goldens changed (frontmatter
  pins plus the exact rendered body change). The frozen meta tokens, the
  `model:` pins, the other 46 goldens, `_GOLDEN_ROLE_COUNT` (58) and the
  normalization table are unchanged. `_GOLDEN_CORPUS_SHA256` and the AC-T4
  digest follow (diff manifest entry in `tests/fixtures/slimming-golden/README.md`).

* #1696 (audit prompt_mode fixes, 2026-12-31, nineteen templates patch-bumped):
  the 19 remaining templates gain `prompt_mode: modern` (`knowledge-curator`
  1.4.2 -> 1.4.3, `knowledge-gardener` 1.4.1 -> 1.4.2, `knowledge-indexer`
  1.4.1 -> 1.4.2, `knowledge-ingestor` 1.6.2 -> 1.6.3, `knowledge-linter`
  1.3.1 -> 1.3.2, `knowledge-migrator` 1.5.3 -> 1.5.4, `knowledge-querier`
  1.5.2 -> 1.5.3, `mammouth-expert` 2.0.0 -> 2.0.1,
  `se-component-requirements` 1.2.3 -> 1.2.4, `se-developer` 1.9.0 -> 1.9.1,
  `se-integration-and-test-manager` 2.2.6 -> 2.2.7, `se-interface-mgr` 1.11.4
  -> 1.11.5, `se-junior-developer` 1.8.5 -> 1.8.6, `se-senior-developer`
  1.8.5 -> 1.8.6, `se-termination` 1.12.4 -> 1.12.5, `se-test-engineer` 1.7.1
  -> 1.7.2, `se-testreviewer` 1.6.1 -> 1.6.2, `se-validator` 1.7.6 -> 1.7.7,
  `se-verifier` 1.8.3 -> 1.8.4; L0-010..L0-017, L0-022, L0-024..L0-027,
  L0-029..L0-034). Seven goldens changed (frontmatter pins plus the
  `prompt_mode: modern` line); `mammouth-expert` renders its 2-platform
  override and the `se-*` templates are inactive here (no golden). The frozen
  meta tokens, the `model:` pins, the other 51 goldens, `_GOLDEN_ROLE_COUNT`
  (58) and the normalization table are unchanged. `_GOLDEN_CORPUS_SHA256` and
  the AC-T4 digest follow (diff manifest entry in
  `tests/fixtures/slimming-golden/README.md`).
* #1696 (audit template version stabilization, 2026-12-31, ten legacy
  pre-1.0 templates to 1.0.0): `accessibility-specialist` 0.6.3 -> 1.0.0,
  `copyeditor` 0.5.3 -> 1.0.0, `data-engineer` 0.7.4 -> 1.0.0,
  `design-system-architect` 0.6.2 -> 1.0.0, `frontend-component-engineer`
  0.7.0 -> 1.0.0, `product-manager` 0.4.3 -> 1.0.0, `proofreader` 0.5.3 ->
  1.0.0, `refactoring-specialist` 0.5.3 -> 1.0.0, `sre-engineer` 0.7.2 ->
  1.0.0, `technical-writer` 0.4.2 -> 1.0.0 (L0-005..L0-009, L0-018..L0-020,
  L0-035..L0-036). Seven goldens moved (frontmatter `version:` and
  `generated-from:` pins only); `copyeditor`, `proofreader` and `sre-engineer`
  are inactive here (no golden). The frozen meta tokens, the `model:` pins,
  the other 51 goldens, `_GOLDEN_ROLE_COUNT` (58) and the normalization table
  are unchanged. `_GOLDEN_CORPUS_SHA256` and the AC-T4 digest follow (diff
  manifest entry in `tests/fixtures/slimming-golden/README.md`).

* Intent-routing stage 3 (IC-5/AC-18, 2027-01-01): the plugin fragments add
  ``Playwright`` to ``e2e-tester`` and ``Graphify`` to ``explorer``. Only the
  ``orchestrator`` golden moves, by exactly those two §3 routing lines; the
  other 57 goldens, ``_GOLDEN_ROLE_COUNT`` (58), the normalization table and
  every template stay unchanged. `_GOLDEN_CORPUS_SHA256` and the AC-T4 digest
  follow (diff manifest in `tests/fixtures/slimming-golden/README.md`).

* Intent-routing stage 6b Task 6 (2027-01-02, ``orchestrator.md 8.27.0 ->
  8.28.0``, ``junior-developer.md 1.8.3 -> 1.9.0``, ``senior-developer.md
  1.11.3 -> 1.12.0``, ``bug-feature-analyzer.md 1.7.0 -> 1.8.0``,
  ``agent-meta-developer.md 2.0.6 -> 2.0.7`` / ``based-on`` 4.12.0):
  ``orchestrator.md`` renders the manifest matrix and rating line instead of the
  tier table and task-size developer column, drops the effort-estimator
  tie-breaker and XL sentence, adds the §5 rating check, and also carries the
  Task 5 pipeline render changes (``select: implement`` marks, root-cause
  file note, plan-driven gate line); ``junior-developer`` and
  ``senior-developer`` read ``{{STRONGER_CRITERIA}}``; ``bug-feature-analyzer``
  reports ``ROOT_CAUSE``; ``developer`` moves by its platform override pins.
  Five goldens changed; the other 53 goldens, ``_GOLDEN_ROLE_COUNT`` (58) and
  the normalization table are unchanged. ``compact-golden/orchestrator.md``,
  the twelve topology orchestrator goldens,
  ``developer-tiers/orchestrator-section4-tiers-on.md``, the AC-01 hashes,
  ``_GOLDEN_CORPUS_SHA256`` and the AC-T4 digest follow.

The gate is network-free, writes nothing into the repository (the render target
is a pytest ``tmp_path``) and renders the corpus once per module (~5s).
"""
from __future__ import annotations

import difflib
import re
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from scripts.lib.agent_sync import (
    _apply_content_pipeline,
    _build_provider_vars,
    _compose_role_content,
    _finalize_agent_content,
    _resolve_sync_targets,
    _should_skip_role,
    compose_agent,
)
from scripts.lib.config import build_variables, load_config
from scripts.lib.frontmatter import extract_frontmatter_field
from scripts.lib.log import SyncLog
from scripts.lib.pipelines import resolve_pipeline_details_dir
from scripts.lib.providers import load_providers_config
from scripts.lib.roles import resolve_activation_gates
from scripts.lib.variables import strip_inactive_conditional_blocks, substitute

_REPO_ROOT = Path(__file__).resolve().parents[1]
_GOLDEN_DIR = _REPO_ROOT / "tests" / "fixtures" / "slimming-golden"
_PROVIDER = "Claude"

#: Pinned size of the frozen golden corpus (active roles, excluding README.md).
#: Asserted by ``test_golden_role_set_is_pinned`` so a deleted or renamed
#: fixture cannot silently shrink the gate's coverage.
_GOLDEN_ROLE_COUNT = 58

#: The golden corpus was frozen while the project ``VERSION`` was
#: ``1.2.0-beta.2`` (CHANGELOG date ``2026-09-13``). The sync pipeline embeds
#: the *project* meta version (``{{AGENT_META_VERSION}}``) and the CHANGELOG
#: date (``{{AGENT_META_DATE}}``) into generated bodies, and both tokens are
#: release-volatile: a version bump legitimately rewrites every embedded
#: occurrence. The B2 gate therefore ports these two frozen tokens in the
#: golden to the current render's values before comparing, which keeps the gate
#: version-agnostic instead of forcing a golden rebaseline per release
#: (cf. ``cd2e9bd3``, the Task-12 template-version rebaseline). Per-role
#: template versions stay frozen: the frontmatter ``version:`` and
#: ``generated-from: …@<version>`` pins are *not* project meta versions and are
#: still asserted against the golden.
_GOLDEN_META_VERSION = "1.2.0-beta.2"
_GOLDEN_META_DATE = "2026-09-13"

#: The frozen goldens carry the resolved pytest basetemp as this token instead
#: of a concrete ``<tempdir>/<user>/pytest-agent-meta`` path. The fixture set is
#: committed, so a literal path would bind the gate to one machine/user (CI runs
#: under another); ``_port_golden_pytest_basetemp`` substitutes the current
#: render's ``PYTEST_BASETEMP``. The ``--basetemp="…"`` shape itself stays
#: frozen, so a template that drops the token or the quoting still fails.
#: The token uses the framework's ``{{…}}`` form (not ``<…>``): the shipped-text
#: scan treats ``{{…}}`` values as absolute tokens, so the fixture neither
#: trips the system-temp nor the relative-pin guard.
_GOLDEN_PYTEST_BASETEMP_TOKEN = "{{PYTEST_BASETEMP}}"

# ---------------------------------------------------------------------------
# Shared-gate registries (extended by Tasks 13/14/15)
# ---------------------------------------------------------------------------

#: Templates whose inline ``## Anti-Recursion Guard`` prose was replaced by
#: ``{{ANTI_RECURSION_BLOCK}}`` (Task 12: the 14 ``se-*`` templates; Task 13:
#: the 7 ``knowledge-*`` templates — the ``AR-K1`` … ``AR-K7`` variants).
#: This is the ``ANTI_RECURSION`` entry of ``_KIND_REGISTRY`` below.
_MIGRATED = frozenset(
    {
        "agents/1-generic/se-architect.md",
        "agents/1-generic/se-component-requirements.md",
        "agents/1-generic/se-critic.md",
        "agents/1-generic/se-developer.md",
        "agents/1-generic/se-integration-and-test-manager.md",
        "agents/1-generic/se-interface-mgr.md",
        "agents/1-generic/se-junior-developer.md",
        "agents/1-generic/se-requirements.md",
        "agents/1-generic/se-senior-developer.md",
        "agents/1-generic/se-termination.md",
        "agents/1-generic/se-test-engineer.md",
        "agents/1-generic/se-testreviewer.md",
        "agents/1-generic/se-validator.md",
        "agents/1-generic/se-verifier.md",
        "agents/1-generic/knowledge-curator.md",
        "agents/1-generic/knowledge-gardener.md",
        "agents/1-generic/knowledge-indexer.md",
        "agents/1-generic/knowledge-ingestor.md",
        "agents/1-generic/knowledge-linter.md",
        "agents/1-generic/knowledge-migrator.md",
        "agents/1-generic/knowledge-querier.md",
    }
)

#: Templates whose inline canonical ``<output-guard>`` region was replaced by
#: ``{{OUTPUT_GUARD_BLOCK}}`` (Task 12: 10 of the 14 ``se-*`` templates;
#: Task 13: ``knowledge-migrator`` — the only knowledge role with the block).
_OUTPUT_GUARD_MIGRATED = frozenset(
    {
        "agents/1-generic/se-architect.md",
        "agents/1-generic/se-component-requirements.md",
        "agents/1-generic/se-critic.md",
        "agents/1-generic/se-developer.md",
        "agents/1-generic/se-junior-developer.md",
        "agents/1-generic/se-requirements.md",
        "agents/1-generic/se-senior-developer.md",
        "agents/1-generic/se-test-engineer.md",
        "agents/1-generic/se-validator.md",
        "agents/1-generic/se-verifier.md",
        "agents/1-generic/knowledge-migrator.md",
        # Task 14 — generic templates (37). ``developer``/``devops-engineer``/
        # ``docker``/``e2e-tester``/``tester`` additionally retain a role-specific
        # polling example (OG-TAIL-*); the rest were byte-identical (OG-CANON).
        "agents/1-generic/accessibility-specialist.md",
        "agents/1-generic/agent-meta-manager.md",
        "agents/1-generic/ai-security-guardian.md",
        "agents/1-generic/api-specialist.md",
        "agents/1-generic/app-lifecycle-governor.md",
        "agents/1-generic/bug-feature-analyzer.md",
        "agents/1-generic/data-engineer.md",
        "agents/1-generic/database-engineer.md",
        "agents/1-generic/dependency-auditor.md",
        "agents/1-generic/design-system-architect.md",
        "agents/1-generic/developer.md",
        "agents/1-generic/devops-engineer.md",
        "agents/1-generic/docker.md",
        "agents/1-generic/e2e-tester.md",
        "agents/1-generic/export-manager.md",
        "agents/1-generic/feedback.md",
        "agents/1-generic/frontend-component-engineer.md",
        "agents/1-generic/git.md",
        "agents/1-generic/incident-responder.md",
        "agents/1-generic/junior-developer.md",
        "agents/1-generic/log-analyzer.md",
        "agents/1-generic/mammouth-expert.md",
        "agents/1-generic/meta-feedback.md",
        "agents/1-generic/openscad-developer.md",
        "agents/1-generic/performance-optimizer.md",
        "agents/1-generic/principal-developer.md",
        "agents/1-generic/prompt-engineer.md",
        "agents/1-generic/prompt-governor.md",
        "agents/1-generic/provider-expert.md",
        "agents/1-generic/refactoring-specialist.md",
        "agents/1-generic/release.md",
        "agents/1-generic/security-auditor.md",
        "agents/1-generic/senior-developer.md",
        "agents/1-generic/sre-engineer.md",
        "agents/1-generic/tester.md",
        "agents/1-generic/ui-ux-designer.md",
        "agents/1-generic/validator.md",
    }
)

#: Templates whose inline ``## 1. Parse input`` block was replaced by
#: ``{{PARSE_INPUT_BLOCK}}`` (Task 14 generic + Task 15 platform overrides). Templates whose
#: parse-input deviates mid-sentence from the canonical text are *not* listed:
#: they keep the region inline verbatim (``PI-PASS-*`` passthrough variants).
_PARSE_INPUT_MIGRATED = frozenset(
    {
        "agents/1-generic/_reference-agent.md",
        "agents/1-generic/accessibility-specialist.md",
        "agents/1-generic/api-specialist.md",
        "agents/1-generic/code-reviewer.md",
        "agents/1-generic/concept-architect.md",
        "agents/1-generic/concept-reviewer.md",
        "agents/1-generic/concept-specifier.md",
        "agents/1-generic/data-engineer.md",
        "agents/1-generic/database-engineer.md",
        "agents/1-generic/design-system-architect.md",
        "agents/1-generic/developer.md",
        "agents/1-generic/devops-engineer.md",
        "agents/1-generic/docker.md",
        "agents/1-generic/documenter.md",
        "agents/1-generic/e2e-tester.md",
        "agents/1-generic/explorer.md",
        "agents/1-generic/export-manager.md",
        "agents/1-generic/feedback.md",
        "agents/1-generic/frontend-component-engineer.md",
        "agents/1-generic/git.md",
        "agents/1-generic/junior-developer.md",
        "agents/1-generic/meta-feedback.md",
        "agents/1-generic/openscad-developer.md",
        "agents/1-generic/performance-optimizer.md",
        "agents/1-generic/planner.md",
        "agents/1-generic/product-manager.md",
        "agents/1-generic/refactoring-specialist.md",
        "agents/1-generic/requirements.md",
        "agents/1-generic/security-auditor.md",
        "agents/1-generic/senior-developer.md",
        "agents/1-generic/sre-engineer.md",
        "agents/1-generic/technical-writer.md",
        "agents/1-generic/test-executor.md",
        "agents/1-generic/tester.md",
        "agents/1-generic/ui-ux-designer.md",
        "agents/2-platform/agent-meta-developer.md",
        "agents/2-platform/homeassistant-developer.md",
        "agents/2-platform/homeassistant-documenter.md",
        "agents/2-platform/sharkord-developer.md",
    }
)

#: Block kind → registry of templates whose occurrence of that kind was migrated.
#: A template can appear in more than one registry (several kinds canonicalized);
#: the registries are intentionally independent (no subset relation).
_KIND_REGISTRY: dict[str, frozenset[str]] = {
    "ANTI_RECURSION": _MIGRATED,
    "OUTPUT_GUARD": _OUTPUT_GUARD_MIGRATED,
    "PARSE_INPUT": _PARSE_INPUT_MIGRATED,
}

#: Union of every migrated template across all block kinds — the set of templates
#: whose golden is compared after applying the declared normalizations.
_MIGRATED_PATHS: frozenset[str] = (
    _MIGRATED
    | _OUTPUT_GUARD_MIGRATED
    | _PARSE_INPUT_MIGRATED
)

# ---------------------------------------------------------------------------
# Declarative classification table: block kinds
# ---------------------------------------------------------------------------

_KIND_CANONICAL_VAR = {
    "ANTI_RECURSION": "ANTI_RECURSION_BLOCK",
    "OUTPUT_GUARD": "OUTPUT_GUARD_BLOCK",
    "BACKGROUND_PROCESS_GUARD": "BACKGROUND_PROCESS_GUARD_BLOCK",
    "PARSE_INPUT": "PARSE_INPUT_BLOCK",
}

#: A region ends at the next line that starts a new top-level construct: a
#: markdown heading, an XML element or a template conditional. Tolerant to any
#: leading indentation (the region text itself is dedented for matching).
_SECTION_STOP_RE = re.compile(r"^(?:[ \t]*#{1,6}\s|[ \t]*<[a-z]|[ \t]*\{\{#)", re.M)
_AR_HEADING_RE = re.compile(r"^[ \t]*##\s+Anti-Recursion Guard\s*$", re.M)
_BGP_HEADING_RE = re.compile(
    r"^[ \t]*##\s+Background-Process Guard \(issue #506\)\s*$", re.M
)
_PARSE_INPUT_HEADING_RE = re.compile(r"^[ \t]*##\s+1\.\s+Parse input\s*$", re.M)
_OUTPUT_GUARD_TAG_RE = re.compile(r"^[ \t]*<output-guard>.*?</output-guard>", re.M | re.S)


@dataclass(frozen=True)
class Region:
    start: int
    end: int
    text: str


def _dedent(text: str) -> str:
    """Normalize a region for comparison: strip common indentation + fillers."""
    return textwrap.dedent(text).strip("\n")


def _normalize_whitespace(text: str) -> str:
    """Collapse all whitespace runs to a single space (fragment comparison)."""
    return re.sub(r"\s+", " ", text).strip()


def _heading_regions(text: str, heading_re: re.Pattern[str]) -> list[Region]:
    regions: list[Region] = []
    for match in heading_re.finditer(text):
        rest = text[match.end():]
        stop = _SECTION_STOP_RE.search(rest)
        end = match.end() + stop.start() if stop else len(text)
        raw = text[match.start():end].rstrip("\n")
        regions.append(Region(match.start(), match.start() + len(raw), raw))
    return regions


def _output_guard_regions(text: str) -> list[Region]:
    return [
        Region(m.start(), m.end(), m.group(0))
        for m in _OUTPUT_GUARD_TAG_RE.finditer(text)
    ]


def _background_process_guard_regions(text: str) -> list[Region]:
    """Standalone ``## Background-Process Guard`` regions.

    The same heading commonly appears *inside* an ``<output-guard>`` tag; those
    occurrences belong to the OUTPUT_GUARD kind and are excluded here so the two
    kinds never normalize the same bytes twice. The exclusion is keyed on the
    heading *start* (not on full containment): the generic section locator runs
    past a closing ``</output-guard>`` because that tag is not a section stopper,
    so a heading inside the tag is not fully contained in the tag span.
    """
    tag_spans = [(r.start, r.end) for r in _output_guard_regions(text)]
    standalone: list[Region] = []
    for region in _heading_regions(text, _BGP_HEADING_RE):
        if any(start <= region.start < end for start, end in tag_spans):
            continue
        standalone.append(region)
    return standalone


def _parse_input_regions(text: str) -> list[Region]:
    """Regions of the parse-input block.

    The block is a heading plus its single following sentence paragraph (blank
    lines between heading and sentence are part of the region). Unlike the
    generic ``_heading_regions`` this stops at the first blank line, so a role's
    numbered workflow that follows the block stays *outside* the region — the
    Task-14 migration canonicalizes the heading+sentence only and never touches
    the role-specific continuation.
    """
    regions: list[Region] = []
    for match in _PARSE_INPUT_HEADING_RE.finditer(text):
        start = match.start()
        line_end = text.find("\n", match.end())
        if line_end == -1:
            line_end = len(text)
        cursor = line_end + 1
        while cursor < len(text) and text[cursor] == "\n":
            cursor += 1
        rest = text[cursor:]
        blank = re.search(r"\n[ \t]*\n", rest)
        end = cursor + blank.start() if blank else len(text)
        top = _SECTION_STOP_RE.search(rest)
        if top is not None and cursor + top.start() < end:
            end = cursor + top.start()
        raw = text[start:end].rstrip("\n")
        regions.append(Region(start, start + len(raw), raw))
    return regions


_LOCATORS = {
    "ANTI_RECURSION": lambda t: _heading_regions(t, _AR_HEADING_RE),
    "OUTPUT_GUARD": _output_guard_regions,
    "BACKGROUND_PROCESS_GUARD": _background_process_guard_regions,
    "PARSE_INPUT": _parse_input_regions,
}

# ---------------------------------------------------------------------------
# Declarative classification table: inline variants
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Variant:
    """One declared inline variant of a block kind.

    ``inline`` is the normalized pre-migration region text. ``retained`` holds
    role-specific clauses that the migration keeps *after* the canonical block
    (semantic-loss rule); ``expected`` is derived from the canonical variable at
    comparison time. ``paths`` names the templates that carry the variant — used
    by the inverse ("no dead entry") check and for documentation.

    ``passthrough=True`` marks a region that is deliberately **left inline**
    (e.g. a silent-truncation-only guard that is not the canonical block); its
    ``expected`` text is the region itself, so normalization is an identity.
    Such a template is registered only for the kinds it actually migrated.
    """

    id: str
    kind: str
    inline: str
    classification: str  # "B2a" (byte-identical) | "B2b" (normalized)
    retained: tuple[str, ...] = ()
    passthrough: bool = False
    paths: tuple[str, ...] = field(default=())


_NORMALIZATIONS: tuple[Variant, ...] = (
    Variant(
        id="AR-1",
        kind="ANTI_RECURSION",
        classification="B2b",
        inline=(
            "## Anti-Recursion Guard\n"
            "Worker-Agent. Niemals Scope-Aufgaben an `orchestrator` oder andere "
            "Worker zurückdelegieren."
        ),
        paths=(
            "agents/1-generic/se-architect.md",
            "agents/1-generic/se-component-requirements.md",
            "agents/1-generic/se-critic.md",
            "agents/1-generic/se-requirements.md",
        ),
    ),
    Variant(
        id="AR-2",
        kind="ANTI_RECURSION",
        classification="B2b",
        inline=(
            "## Anti-Recursion Guard\n"
            "Worker-Agent. Niemals Scope-Aufgaben an `orchestrator` oder andere "
            "Worker zurückdelegieren. `status: escalate` ist kein Delegation, "
            "sondern reguläres Ergebnis.\n"
            "\n"
            "Erlaubte Eskalationen: Interface-Change → `se-interface-mgr`/"
            "`se-architect` | Boundary → `se-architect` | Unklare/contradictory "
            "specs | Critic loop exhausted → `blocked`"
        ),
        retained=(
            "`status: escalate` ist kein Delegation, sondern reguläres Ergebnis.",
            "Erlaubte Eskalationen: Interface-Change → `se-interface-mgr`/"
            "`se-architect` | Boundary → `se-architect` | Unklare/contradictory "
            "specs | Critic loop exhausted → `blocked`",
        ),
        paths=("agents/1-generic/se-senior-developer.md",),
    ),
    Variant(
        id="AR-3",
        kind="ANTI_RECURSION",
        classification="B2b",
        inline=(
            "## Anti-Recursion Guard\n"
            "\n"
            "You are a worker agent. You implement, analyze, and verify yourself. "
            "NEVER delegate scope tasks back to the orchestrator or to other "
            "workers without an explicit escalation.\n"
            "\n"
            "| Forbidden | Reason |\n"
            "|-----------|--------|\n"
            "| `@orchestrator` in output | You are a worker, not a router |\n"
            "| Task() calls to orchestrator | Only the main chat / orchestrator "
            "delegates |\n"
            "| Forwarding own scope tasks | You are the endpoint within your tier |\n"
            "\n"
            "**Exception:** The escalation card (`status: escalate`) is NOT a "
            "delegation — it is the regular result the orchestrator routes onward.\n"
            "\n"
            "Permitted escalations:\n"
            "- Interface change required → `se-interface-mgr` / `se-architect`\n"
            "- Scope exceeds your tier → `se-senior-developer` with "
            "`recommended_tier`\n"
            "- Unclear requirement / contradictory interface specs → with rationale"
        ),
        retained=(
            "**Exception:** The escalation card (`status: escalate`) is NOT a "
            "delegation — it is the regular result the orchestrator routes onward.",
        ),
        paths=("agents/1-generic/se-developer.md",),
    ),
    Variant(
        id="AR-4",
        kind="ANTI_RECURSION",
        classification="B2b",
        inline=(
            "## Anti-Recursion Guard\n"
            "\n"
            "You are a worker agent. You do NOT delegate back to the orchestrator "
            "or to other agents without an explicit escalation.\n"
            "\n"
            "| Forbidden | Reason |\n"
            "|-----------|--------|\n"
            "| `@orchestrator` in output | You are a worker, not a router |\n"
            "| Task() calls to orchestrator | Only the main chat / orchestrator "
            "delegates |\n"
            "| Forwarding own scope tasks | You are the endpoint within your tier |\n"
            "\n"
            "**Exception:** The escalation card (`status: escalate`) is NOT a "
            "delegation — it is the regular result the orchestrator routes onward.\n"
            "\n"
            "Permitted escalations (OUTPUT `status: escalate`):\n"
            "- Interface change required → escalate to `se-interface-mgr` / "
            "`se-architect`\n"
            "- Scope exceeds your tier → escalate with `recommended_tier`\n"
            "- Unclear requirement / contradictory interface specs → escalate with "
            "rationale"
        ),
        retained=(
            "**Exception:** The escalation card (`status: escalate`) is NOT a "
            "delegation — it is the regular result the orchestrator routes onward.",
        ),
        paths=("agents/1-generic/se-junior-developer.md",),
    ),
    Variant(
        id="AR-5",
        kind="ANTI_RECURSION",
        classification="B2b",
        inline=(
            "## Anti-Recursion Guard\n"
            "\n"
            "**Du bist Worker-Agent.** Implementiere/analysiere/prüfe selbst. "
            "Delegiere NIEMALS Aufgaben aus deinem Scope an `orchestrator` oder "
            "andere Worker zurück.\n"
            "\n"
            "Verboten: `@orchestrator` im Output, Task()-Calls an orchestrator, "
            '"Delegiere an orchestrator: ...", eigene Scope-Aufgaben weiterreichen.\n'
            "\n"
            "**Ausnahme:** Andere Worker-Rolle nötig → im Text verweisen, nicht "
            "per Tool-Call delegieren. Der orchestrator koordiniert die Reihenfolge."
        ),
        retained=(
            "**Ausnahme:** Andere Worker-Rolle nötig → im Text verweisen, nicht "
            "per Tool-Call delegieren. Der orchestrator koordiniert die Reihenfolge.",
        ),
        paths=(
            "agents/1-generic/se-integration-and-test-manager.md",
            "agents/1-generic/se-interface-mgr.md",
            "agents/1-generic/se-termination.md",
            "agents/1-generic/se-test-engineer.md",
            "agents/1-generic/se-testreviewer.md",
        ),
    ),
    Variant(
        id="AR-6",
        kind="ANTI_RECURSION",
        classification="B2b",
        inline=(
            "## Anti-Recursion Guard\n"
            "\n"
            "**Worker-Agent.** Implementierst/analysierst/prüfst selbst. NIEMALS "
            "Scope-Aufgaben an `orchestrator` oder andere Worker zurückdelegieren "
            '(kein `@orchestrator`, keine Task-Calls, kein "Delegiere an…"). '
            "**Ausnahme:** Andere Worker-Rolle nötig → im Text verweisen, nicht via "
            "Tool-Call delegieren."
        ),
        retained=(
            "**Ausnahme:** Andere Worker-Rolle nötig → im Text verweisen, nicht via "
            "Tool-Call delegieren.",
        ),
        paths=(
            "agents/1-generic/se-validator.md",
            "agents/1-generic/se-verifier.md",
        ),
    ),
    Variant(
        id="AR-K1",
        kind="ANTI_RECURSION",
        classification="B2b",
        inline=(
            "## Anti-Recursion Guard\n"
            "\n"
            "**Du bist ein Worker-Agent.** Delegiere NIEMALS Aufgaben in deinem "
            "Scope an den `orchestrator` oder andere Worker-Agenten zurück.\n"
            "\n"
            "Verboten: `@orchestrator` im Output, Task()-Calls an orchestrator, "
            "eigene Scope-Aufgaben weiterreichen.\n"
            "\n"
            "**Ausnahme:** Andere Worker-Rolle nötig (`knowledge-ingestor`, "
            "`knowledge-linter`, `knowledge-gardener`) → im Text verweisen bzw. per "
            'Tool-Call delegieren, wie in "Deine Rolle" beschrieben.'
        ),
        paths=("agents/1-generic/knowledge-curator.md",),
    ),
    Variant(
        id="AR-K2",
        kind="ANTI_RECURSION",
        classification="B2b",
        inline=(
            "## Anti-Recursion Guard\n"
            "\n"
            "**Du bist ein Worker-Agent.** Delegiere NIEMALS Aufgaben in deinem "
            "Scope an den `orchestrator` zurück.\n"
            "\n"
            "**Ausnahme:** Inhaltliche Findings an `knowledge-ingestor` "
            "weiterreichen, statt sie selbst zu beheben."
        ),
        paths=("agents/1-generic/knowledge-gardener.md",),
    ),
    Variant(
        id="AR-K3",
        kind="ANTI_RECURSION",
        classification="B2b",
        inline=(
            "## Anti-Recursion Guard\n"
            "\n"
            "**Du bist ein Worker-Agent.** Delegiere NIEMALS Aufgaben in deinem "
            "Scope an den `orchestrator` zurück."
        ),
        paths=("agents/1-generic/knowledge-indexer.md",),
    ),
    Variant(
        id="AR-K4",
        kind="ANTI_RECURSION",
        classification="B2b",
        inline=(
            "## Anti-Recursion Guard\n"
            "\n"
            "**Du bist ein Worker-Agent.** Delegiere NIEMALS Aufgaben in deinem "
            "Scope an den `orchestrator` zurück.\n"
            "\n"
            "**Ausnahme:** `knowledge-indexer` nach jedem Ingest delegieren — das "
            "ist Teil deines Workflows, keine Rückdelegation."
        ),
        paths=("agents/1-generic/knowledge-ingestor.md",),
    ),
    Variant(
        id="AR-K5",
        kind="ANTI_RECURSION",
        classification="B2b",
        inline=(
            "## Anti-Recursion Guard\n"
            "\n"
            "**Du bist ein Worker-Agent.** Delegiere NIEMALS Aufgaben in deinem "
            "Scope an den `orchestrator` zurück.\n"
            "\n"
            "**Ausnahme:** Findings an `knowledge-gardener`/`knowledge-ingestor`/"
            "`knowledge-indexer` weiterreichen — das ist dein Kernauftrag."
        ),
        paths=("agents/1-generic/knowledge-linter.md",),
    ),
    Variant(
        id="AR-K6",
        kind="ANTI_RECURSION",
        classification="B2b",
        inline=(
            "## Anti-Recursion Guard\n"
            "\n"
            "**Du bist ein Worker-Agent.** Delegiere NIEMALS Aufgaben in deinem "
            "Scope an den `orchestrator` zurück.\n"
            "\n"
            "**Ausnahme:** `knowledge-linter`/`knowledge-indexer` in Phase 3 "
            "delegieren — das ist Teil deines Workflows."
        ),
        paths=("agents/1-generic/knowledge-migrator.md",),
    ),
    Variant(
        id="AR-K7",
        kind="ANTI_RECURSION",
        classification="B2b",
        inline=(
            "## Anti-Recursion Guard\n"
            "\n"
            "**Du bist ein Worker-Agent.** Delegiere NIEMALS Aufgaben in deinem "
            "Scope an den `orchestrator` zurück.\n"
            "\n"
            "**Ausnahme:** `knowledge-indexer` bei File-Back delegieren."
        ),
        paths=("agents/1-generic/knowledge-querier.md",),
    ),
    # --- byte-identical (B2a) occurrences of the new block snippets ---------
    # Their inline text equals the canonical block, so canonicalizing them is an
    # identity transform and the golden comparison stays byte-identical.
    Variant(
        id="OG-CANON",
        kind="OUTPUT_GUARD",
        classification="B2a",
        inline="__CANONICAL__",
    ),
    Variant(
        id="PI-CANON",
        kind="PARSE_INPUT",
        classification="B2a",
        inline="__CANONICAL__",
    ),
    Variant(
        id="PI-BLANK",
        kind="PARSE_INPUT",
        classification="B2b",
        inline=(
            '## 1. Parse input' "\n"
            '' "\n"
            'A2A envelope present → parse `payload.{t,ctx,con,refs,pri,dep}`. Otherwise: plain directive from `main_chat`.'
        ),
        paths=(
            "agents/1-generic/code-reviewer.md",
            "agents/1-generic/concept-architect.md",
            "agents/1-generic/concept-reviewer.md",
            "agents/1-generic/concept-specifier.md",
            "agents/1-generic/documenter.md",
            "agents/1-generic/e2e-tester.md",
            "agents/1-generic/export-manager.md",
            "agents/1-generic/feedback.md",
            "agents/1-generic/meta-feedback.md",
            "agents/1-generic/requirements.md",
            "agents/1-generic/security-auditor.md",
            "agents/1-generic/test-executor.md",
            "agents/1-generic/tester.md",
            "agents/2-platform/homeassistant-documenter.md",
        ),
    ),
    # Retained inline (passthrough): the canonical sentence continues inline with
    # ' / orchestrator.' — splitting it would orphan a fragment, so these four
    # templates keep their parse-input verbatim (semantic-loss rule).
    Variant(
        id="PI-PASS-ORCH",
        kind="PARSE_INPUT",
        classification="B2b",
        inline=(
            '## 1. Parse input' "\n"
            'A2A envelope present → parse `payload.{t,ctx,con,refs,pri,dep}`. Otherwise: plain directive from `main_chat` / orchestrator.'
        ),
        passthrough=True,
        paths=(
            "agents/1-generic/ai-security-guardian.md",
            "agents/1-generic/app-lifecycle-governor.md",
            "agents/1-generic/prompt-governor.md",
        ),
    ),
    Variant(
        id="PI-PASS-DEP",
        kind="PARSE_INPUT",
        classification="B2b",
        inline=(
            '## 1. Parse input' "\n"
            'A2A envelope present → parse `payload.{t,ctx,con,refs,pri,dep}`. Otherwise: plain directive from `main_chat` / orchestrator. This role takes direct delegation — no upstream input contract required.'
        ),
        passthrough=True,
        paths=(
            "agents/1-generic/dependency-auditor.md",
        ),
    ),
    Variant(
        id="PI-TAIL-BATCH",
        kind="PARSE_INPUT",
        classification="B2b",
        inline=(
            '## 1. Parse input' "\n"
            'A2A envelope present → parse `payload.{t,ctx,con,refs,pri,dep}`. Otherwise: plain directive from `main_chat`. `batch: true` → process array sequentially via `batch_task_id`.'
        ),
        retained=(
            '`batch: true` → process array sequentially via `batch_task_id`.',
        ),
        paths=(
            "agents/1-generic/junior-developer.md",
        ),
    ),
    Variant(
        id="PI-TAIL-ESC",
        kind="PARSE_INPUT",
        classification="B2b",
        inline=(
            '## 1. Parse input' "\n"
            'A2A envelope present → parse `payload.{t,ctx,con,refs,pri,dep}`. Otherwise: plain directive from `main_chat`. On escalations, `payload.ctx` holds the `findings` of the previous tier — read those FIRST.'
        ),
        retained=(
            'On escalations, `payload.ctx` holds the `findings` of the previous tier — read those FIRST.',
        ),
        paths=(
            "agents/1-generic/senior-developer.md",
        ),
    ),
    Variant(
        id="PI-TAIL-CONTRACTS-DB",
        kind="PARSE_INPUT",
        classification="B2b",
        inline=(
            '## 1. Parse input' "\n"
            'A2A envelope present → parse `payload.{t,ctx,con,refs,pri,dep}`. Otherwise: plain directive from `main_chat`. Input contracts: `req-output-v1` (requirements), `api-spec-v1` (api-specialist).'
        ),
        retained=(
            'Input contracts: `req-output-v1` (requirements), `api-spec-v1` (api-specialist).',
        ),
        paths=(
            "agents/1-generic/database-engineer.md",
        ),
    ),
    Variant(
        id="PI-TAIL-CONTRACTS-REF",
        kind="PARSE_INPUT",
        classification="B2b",
        inline=(
            '## 1. Parse input' "\n"
            'A2A envelope present → parse `payload.{t,ctx,con,refs,pri,dep}`. Otherwise: plain directive from `main_chat`. Input contracts: `task-spec-v1`, `explorer-output-v1` (blast-radius map).'
        ),
        retained=(
            'Input contracts: `task-spec-v1`, `explorer-output-v1` (blast-radius map).',
        ),
        paths=(
            "agents/1-generic/refactoring-specialist.md",
        ),
    ),
    Variant(
        id="PI-BLANK-SOURCES",
        kind="PARSE_INPUT",
        classification="B2b",
        inline=(
            '## 1. Parse input' "\n"
            '' "\n"
            'A2A envelope present → parse `payload.{t,ctx,con,refs,pri,dep}`. Otherwise: plain directive from `main_chat`. Accepted sources: a concept (`concept-<topic>.md` or Knowledge-Wiki `Concept` page), a REQ-ID (`docs/REQUIREMENTS.md`), or a bug description.'
        ),
        retained=(
            'Accepted sources: a concept (`concept-<topic>.md` or Knowledge-Wiki `Concept` page), a REQ-ID (`docs/REQUIREMENTS.md`), or a bug description.',
        ),
        paths=(
            "agents/1-generic/planner.md",
        ),
    ),
    Variant(
        id="OG-TAIL-DOCKER",
        kind="OUTPUT_GUARD",
        classification="B2b",
        inline=(
            '<output-guard>' "\n"
            '## Background-Process Guard (issue #506)' "\n"
            '' "\n"
            "Wenn du einen Hintergrundprozess startest, MUSST du innerhalb deines eigenen Turns aktiv auf dessen Completion warten (docker wait, Polling mit Timeout, synchrones Blockieren). Dein Turn darf NIEMALS mit einem 'waiting'-Platzhalter enden. Es gibt KEINE Reaktivierung nach Turn-Ende — dein letzter Output ist das Endergebnis." "\n"
            '' "\n"
            'Beispiel — Container synchron abwarten (`docker wait`):' "\n"
            '' "\n"
            '```bash' "\n"
            'NAME=verify-$RANDOM' "\n"
            'docker run --name "$NAME" -d alpine sh -c "sleep 5; exit 7"   # replace with your real test container' "\n"
            'RC=$(docker wait "$NAME")                     # BLOCKS until container exits — no completion notification will ever arrive' "\n"
            'docker logs "$NAME" > .tmp/"$NAME".log 2>&1   # capture diagnostics BEFORE removal' "\n"
            'docker rm "$NAME"' "\n"
            'echo "container exit code: $RC" && tail -20 .tmp/"$NAME".log' "\n"
            '```' "\n"
            '</output-guard>'
        ),
        retained=(
            'Beispiel — Container synchron abwarten (`docker wait`):' "\n"
            '' "\n"
            '```bash' "\n"
            'NAME=verify-$RANDOM' "\n"
            'docker run --name "$NAME" -d alpine sh -c "sleep 5; exit 7"   # replace with your real test container' "\n"
            'RC=$(docker wait "$NAME")                     # BLOCKS until container exits — no completion notification will ever arrive' "\n"
            'docker logs "$NAME" > .tmp/"$NAME".log 2>&1   # capture diagnostics BEFORE removal' "\n"
            'docker rm "$NAME"' "\n"
            'echo "container exit code: $RC" && tail -20 .tmp/"$NAME".log' "\n"
            '```',
        ),
        paths=(
            "agents/1-generic/devops-engineer.md",
            "agents/1-generic/docker.md",
            "agents/1-generic/e2e-tester.md",
            "agents/1-generic/tester.md",
        ),
    ),
    Variant(
        id="OG-TAIL-DEV",
        kind="OUTPUT_GUARD",
        classification="B2b",
        inline=(
            '<output-guard>' "\n"
            '## Background-Process Guard (issue #506)' "\n"
            '' "\n"
            "Wenn du einen Hintergrundprozess startest, MUSST du innerhalb deines eigenen Turns aktiv auf dessen Completion warten (docker wait, Polling mit Timeout, synchrones Blockieren). Dein Turn darf NIEMALS mit einem 'waiting'-Platzhalter enden. Es gibt KEINE Reaktivierung nach Turn-Ende — dein letzter Output ist das Endergebnis." "\n"
            '' "\n"
            'Beispiel — Hintergrundprozess im selben Turn blockierend abwarten (Polling mit Timeout):' "\n"
            '' "\n"
            '```bash' "\n"
            'npm run e2e > .tmp/e2e.log 2>&1 &' "\n"
            'PID=$!' "\n"
            'TIMEOUT=600' "\n"
            'for i in $(seq 1 "$TIMEOUT"); do' "\n"
            '  kill -0 "$PID" 2>/dev/null || break         # process finished' "\n"
            '  sleep 1' "\n"
            'done' "\n"
            'kill -0 "$PID" 2>/dev/null && { kill "$PID"; echo "TIMEOUT after ${TIMEOUT}s" >&2; exit 124; }' "\n"
            'wait "$PID"; RC=$?' "\n"
            'tail -50 .tmp/e2e.log; exit "$RC"             # evidence + exit code = final result, not a "waiting" placeholder' "\n"
            '```' "\n"
            '</output-guard>'
        ),
        retained=(
            'Beispiel — Hintergrundprozess im selben Turn blockierend abwarten (Polling mit Timeout):' "\n"
            '' "\n"
            '```bash' "\n"
            'npm run e2e > .tmp/e2e.log 2>&1 &' "\n"
            'PID=$!' "\n"
            'TIMEOUT=600' "\n"
            'for i in $(seq 1 "$TIMEOUT"); do' "\n"
            '  kill -0 "$PID" 2>/dev/null || break         # process finished' "\n"
            '  sleep 1' "\n"
            'done' "\n"
            'kill -0 "$PID" 2>/dev/null && { kill "$PID"; echo "TIMEOUT after ${TIMEOUT}s" >&2; exit 124; }' "\n"
            'wait "$PID"; RC=$?' "\n"
            'tail -50 .tmp/e2e.log; exit "$RC"             # evidence + exit code = final result, not a "waiting" placeholder' "\n"
            '```',
        ),
        paths=(
            "agents/1-generic/developer.md",
        ),
    ),
    Variant(
        id="OG-PASS-PLANNER",
        kind="OUTPUT_GUARD",
        classification="B2b",
        inline=(
            '<output-guard>' "\n"
            '## Silent truncation guard (issue #514)' "\n"
            '' "\n"
            'The synchronous tool-result channel truncates large responses **silently**' "\n"
            '(loss from the beginning, no error signal). Therefore:' "\n"
            '' "\n"
            '- Hard-cap any single response at ~400 lines.' "\n"
            '- For larger plans: return a compact executive summary + numbered task' "\n"
            '  outline + **only the first task in full**, then offer `chunk k/n`' "\n"
            '  continuation on request.' "\n"
            '- If the caller needs the full plan in one piece, recommend delegating the' "\n"
            '  write-out to a write-capable role (e.g., `senior-developer`) via the' "\n"
            '  orchestrator instead of streaming it through this channel.' "\n"
            '</output-guard>'
        ),
        passthrough=True,
        paths=(
            "agents/1-generic/planner.md",
        ),
    ),
    Variant(
        id="OG-PASS-EXPLORER",
        kind="OUTPUT_GUARD",
        classification="B2b",
        inline=(
            '<output-guard>' "\n"
            '## Silent truncation guard (issue #514)' "\n"
            '' "\n"
            'The synchronous tool-result channel truncates large responses **silently**' "\n"
            '(loss from the beginning, no error signal). Therefore:' "\n"
            '' "\n"
            '- Hard-cap any single response at ~400 lines.' "\n"
            '- Larger digests: return a structured summary (paths + one-liners) and' "\n"
            '  offer `chunk k/n` continuation on request instead of dumping everything.' "\n"
            '</output-guard>'
        ),
        passthrough=True,
        paths=(
            "agents/1-generic/explorer.md",
        ),
    ),
    Variant(
        id="OG-PASS-CODE-REVIEWER",
        kind="OUTPUT_GUARD",
        classification="B2b",
        inline=(
            '<output-guard>' "\n"
            '## Silent truncation guard (issue #514)' "\n"
            '' "\n"
            'The synchronous tool-result channel truncates large responses **silently**' "\n"
            '(loss from the beginning, no error signal). Therefore:' "\n"
            '' "\n"
            '- Hard-cap any single response at ~400 lines.' "\n"
            '- Larger reviews: return verdict + severity counts + top findings first,' "\n"
            '  then offer `chunk k/n` continuation on request.' "\n"
            '- For full-length reports, recommend a write-capable role persisting them' "\n"
            '  to a file via the orchestrator instead.' "\n"
            '' "\n"
            '## Background-Process Guard (issue #506)' "\n"
            '' "\n"
            "Wenn du einen Hintergrundprozess startest, MUSST du innerhalb deines eigenen Turns aktiv auf dessen Completion warten (docker wait, Polling mit Timeout, synchrones Blockieren). Dein Turn darf NIEMALS mit einem 'waiting'-Platzhalter enden. Es gibt KEINE Reaktivierung nach Turn-Ende — dein letzter Output ist das Endergebnis." "\n"
            '' "\n"
            'Beispiel — prüfenden Prozess im selben Turn blockierend abwarten (Polling mit Timeout):' "\n"
            '' "\n"
            '```bash' "\n"
            'npm run lint > .tmp/lint.log 2>&1 &' "\n"
            'PID=$!' "\n"
            'for i in $(seq 1 300); do' "\n"
            '  kill -0 "$PID" 2>/dev/null || break         # lint finished' "\n"
            '  sleep 1' "\n"
            'done' "\n"
            'kill -0 "$PID" 2>/dev/null && { kill "$PID"; echo "lint TIMEOUT after 300s" >&2; exit 124; }' "\n"
            'wait "$PID"; RC=$?' "\n"
            'tail -50 .tmp/lint.log; exit "$RC"            # evidence + exit code = final result, not a "waiting" placeholder' "\n"
            '```' "\n"
            '</output-guard>'
        ),
        passthrough=True,
        paths=(
            "agents/1-generic/code-reviewer.md",
        ),
    ),
)

_NORMALIZATION_INDEX: dict[tuple[str, str], Variant] = {
    (v.kind, v.inline): v for v in _NORMALIZATIONS
}

# ---------------------------------------------------------------------------
# Render environment
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RenderEnv:
    variables: dict
    rendered: dict[str, str]  # role -> generated content
    source_paths: dict[str, str]  # role -> repo-relative template path


def _variant_b_provider_config(pc: dict) -> dict:
    """Per-role ``pc`` copy that renders ``git`` as established variant B.

    #1335 added ``hook-role-field`` to Claude's capabilities, so the default
    render is variant C (zero sentinels). The slimming golden for ``git`` is
    deliberately frozen as variant B (AC-06, 5 sentinels), so this role alone is
    rendered with the B capability set -- the same setup as
    ``_render_git(_pc("hook-agent-id"))`` in ``tests/test_git_sentinel_gh_scope.py``.
    Every other provider key is copied unchanged from the real configuration.

    #783 added ``merge-gate-hook`` to Claude's capabilities as well; variant B
    is the historical ``hook-agent-id``-only capability set, so that capability
    is dropped here too (additive filter only, no golden expectation moves).
    """
    variant_b = dict(pc)
    variant_b["capabilities"] = [
        cap for cap in (pc.get("capabilities") or [])
        if cap not in ("hook-role-field", "merge-gate-hook")
    ]
    return variant_b


@pytest.fixture(scope="module")
def render_env(tmp_path_factory: pytest.TempPathFactory) -> RenderEnv:
    """Render every active role through the real per-role sync path.

    Mirrors ``sync_agents_for_provider`` for the Claude provider but without
    writing into the repository: the target root is a pytest temp directory.
    """
    tmp_root = tmp_path_factory.mktemp("slimming-equivalence")
    config = load_config(_REPO_ROOT / "tests" / "fixtures" / "golden-config" / "project.yaml")
    variables, _warnings = build_variables(config, _REPO_ROOT, tmp_root)
    provider_config = load_providers_config(_REPO_ROOT)
    log = SyncLog()
    pc, role_map, overrides, target_dir = _resolve_sync_targets(
        _PROVIDER, provider_config, _REPO_ROOT, tmp_root, config, True, log
    )
    assert pc is not None, "Claude provider config missing"
    # Production injects the provider-scoped pipeline-details dir per provider
    # before any agent render (sync_pipeline stage 6). Mirror it here so a live
    # ``{{PIPELINE_DETAILS_DIR}}`` resolves like the real sync render.
    variables.setdefault(
        "PIPELINE_DETAILS_DIR", resolve_pipeline_details_dir(pc, _PROVIDER)
    )
    gates = resolve_activation_gates(_REPO_ROOT, config)
    allowed_roles = set(config["roles"]) if "roles" in config else None
    project_name = config.get("project", {}).get("name", "unknown")

    rendered: dict[str, str] = {}
    source_paths: dict[str, str] = {}
    for role, source_path in overrides.items():
        # #1335: compare the frozen variant-B git golden against a variant-B
        # render, not the provider's default variant-C render. No other role's
        # render context is touched.
        role_pc = _variant_b_provider_config(pc) if role == "git" else pc
        skip, filename = _should_skip_role(
            role, source_path, _PROVIDER, role_pc, role_map, allowed_roles, config,
            variables, tmp_root, target_dir, log, gates=gates,
        )
        if skip:
            continue
        target_path = target_dir / filename
        content, can_spawn, rel_source, source_version, description = _compose_role_content(
            source_path, _PROVIDER, project_name, _REPO_ROOT, tmp_root,
            target_path, log, pc=role_pc,
        )
        merged = _build_provider_vars(
            role_pc, _PROVIDER, variables, _REPO_ROOT, config=config,
            active_set=frozenset(),
        )
        # #1211: the per-role legacy issue overlay is gone; the issue variables
        # come straight from the (default enabled) resolver like production.
        content = _apply_content_pipeline(
            content, config, _PROVIDER, merged, rel_source, None, _REPO_ROOT, log
        )
        content = _finalize_agent_content(
            content, role, filename, source_path, _PROVIDER, provider_config,
            source_version, description, can_spawn, config, _REPO_ROOT, tmp_root,
            target_path, variables, False, log,
        )
        rendered[role] = content
        # ``.as_posix()`` keeps the registry comparison platform-independent:
        # ``_MIGRATED_PATHS`` is written with forward slashes, while a bare
        # ``str(WindowsPath)`` yields backslashes and would classify every
        # migrated role as unmigrated on Windows.
        source_paths[role] = source_path.relative_to(_REPO_ROOT).as_posix()
    return RenderEnv(variables=variables, rendered=rendered, source_paths=source_paths)


def _golden_roles() -> list[str]:
    return sorted(
        p.stem for p in _GOLDEN_DIR.glob("*.md") if p.name != "README.md"
    )


def _canonical(variables: dict, kind: str) -> str:
    return variables[_KIND_CANONICAL_VAR[kind]]


def _expected_text(variant: Variant, variables: dict) -> str:
    if variant.passthrough:
        return variant.inline
    if variant.inline == "__CANONICAL__":
        return _canonical(variables, variant.kind)
    expected = _canonical(variables, variant.kind)
    if variant.retained:
        expected = expected + "\n\n" + "\n".join(variant.retained)
    return expected


def _lookup_variant(kind: str, region_text: str, variables: dict) -> Variant | None:
    normalized = _dedent(region_text)
    key = (kind, normalized)
    if key in _NORMALIZATION_INDEX:
        return _NORMALIZATION_INDEX[key]
    canonical = _canonical(variables, kind)
    if normalized == canonical:
        return _NORMALIZATION_INDEX[(kind, "__CANONICAL__")]
    return None


@dataclass(frozen=True)
class Attribution:
    kind: str
    variant_id: str
    classification: str


def _normalize(
    text: str, variables: dict
) -> tuple[str, list[Attribution]]:
    """Apply all declared normalizations to *text*.

    Returns the normalized text plus the attribution list (B2a/B2b marking).
    Raises ``AssertionError`` if a region of a declared kind matches no declared
    variant (a normalization that is detected but not declared).
    """
    attributions: list[Attribution] = []
    for kind in _LOCATORS:
        regions = _LOCATORS[kind](text)
        for region in sorted(regions, key=lambda r: r.start, reverse=True):
            variant = _lookup_variant(kind, region.text, variables)
            assert variant is not None, (
                f"{kind}: undeclared inline variant detected:\n{region.text[:400]}"
            )
            expected = _expected_text(variant, variables)
            if expected != region.text:
                text = text[: region.start] + expected + text[region.end:]
            attributions.append(
                Attribution(kind=kind, variant_id=variant.id,
                            classification=variant.classification)
            )
    return text, attributions


# ---------------------------------------------------------------------------
# 1 + 2 + 3 — golden comparison, normalization marking, inverse
# ---------------------------------------------------------------------------


def _port_golden_meta_tokens(text: str, variables: dict) -> str:
    """Port the golden's release-volatile meta tokens to the current render.

    The frozen golden embeds the project meta version/date resolved at freeze
    time (``_GOLDEN_META_VERSION`` / ``_GOLDEN_META_DATE``); the current render
    embeds the values from *variables*. Replacing only the frozen values on the
    golden side makes the byte comparison version-agnostic without touching the
    fixture and without masking any other version-like token (template versions
    and ``generated-from`` pins remain exact).
    """
    replacements = (
        (_GOLDEN_META_VERSION, "AGENT_META_VERSION"),
        (_GOLDEN_META_DATE, "AGENT_META_DATE"),
    )
    for frozen, variable in replacements:
        current = str(variables.get(variable, ""))
        if not frozen or not current:
            continue
        # The negative lookahead avoids replacing inside a longer version token.
        text = re.sub(
            re.escape(frozen) + r"(?![\w.\-])",
            lambda _match, value=current: value,
            text,
        )
    return text


def _port_golden_pytest_basetemp(text: str, variables: dict) -> str:
    """Port the golden's ``{{PYTEST_BASETEMP}}`` token to the resolved value.

    The token stands in for the one sanctioned system-temp path (AC-13/AC-19);
    only that value is ported, the surrounding ``--basetemp="…"`` argv shape is
    compared byte-exactly.
    """
    current = str(variables.get("PYTEST_BASETEMP", ""))
    if not current:
        return text
    return text.replace(_GOLDEN_PYTEST_BASETEMP_TOKEN, current)


_MODEL_LINE = re.compile(r"^model: (.*)$", re.MULTILINE)

# Fixed old->new Claude generation map for the frozen goldens' ``model:``
# values. Deliberately NOT "copy the current line": a role silently moving to
# another tier (e.g. powerful -> fast) must still fail this gate. Extend only
# when a model-generation bump lands; unmapped values are compared literally.
# 2026-12-23 model-default refresh: Claude balanced/powerful/max moved to the
# 5.6 IDs; frozen goldens keep their values and are ported here.
_GOLDEN_MODEL_MAP = {
    "claude-haiku-4-5-20251001": "claude-haiku-5-5",
    "claude-sonnet-5": "claude-sonnet-5-6",
    "claude-opus-4-8": "claude-opus-5-6",
}


def _port_golden_model_line(golden: str) -> str:
    """Map the golden's first ``model:`` value through ``_GOLDEN_MODEL_MAP``.

    Only the first ``model:`` line is touched; adding or dropping the field
    still fails the gate, and an unmapped value stays literal.
    """
    return _MODEL_LINE.sub(
        lambda m: "model: " + _GOLDEN_MODEL_MAP.get(m.group(1), m.group(1)),
        golden,
        count=1,
    )


def test_golden_model_port_keeps_tier_drift_visible():
    """A role moving tier (powerful -> fast) must not be masked by the port."""
    golden = "---\nname: x\nmodel: claude-opus-4-8\n---\nbody\n"
    ported = _port_golden_model_line(golden)
    assert ported == golden.replace("claude-opus-4-8", "claude-opus-5-6")
    assert ported != golden.replace("claude-opus-4-8", "claude-haiku-5-5")
    unmapped = "---\nmodel: claude-unknown-1\n---\n"
    assert _port_golden_model_line(unmapped) == unmapped


def _strip_auto_commit_tail(current: str, role: str, variables: dict) -> str:
    """Remove the role's ``{{AUTO_COMMIT_BLOCK}}`` tail from a current render.

    The frozen golden corpus was captured while ``auto_commit.mode`` was ``off``
    (issue #694 post-dates the freeze), so the golden carries no trace of the
    block. Enabling ``auto_commit`` appends a role-specific commit-authority
    section (gated by ``{{#if AUTO_COMMIT_ENABLED}}``) as the trailing region of
    every placeholder-bearing template. That addition is intentional, not
    template-slimming drift, so it is removed from the current render before the
    golden comparison.

    The removed text is the exact ``{{AUTO_COMMIT_BLOCK}}`` value this gate's
    render path substitutes (``variables["AUTO_COMMIT_BLOCK"]`` -- the global,
    ``direct``-authority rendering; the per-role authority narrowing of the
    production sync is applied by ``_apply_role_auto_commit_overrides``, which
    this gate's pipeline mirror does not call, and whose per-tier prose is
    covered by ``test_auto_commit_block_render``). Removing that one span cannot
    mask genuine template-slimming drift: a duplicated block, an unexpected
    separator, or a block injected where this gate does not expect it all fail
    loudly instead of being silently absorbed.
    """
    block = variables.get("AUTO_COMMIT_BLOCK", "")
    if not block or block not in current:
        # ``mode: off`` empties the block, and templates without the placeholder
        # render nothing -- in both cases there is nothing to strip.
        return current
    assert current.count(block) == 1, (
        f"{role}: auto_commit block rendered {current.count(block)} times "
        "(expected exactly one)"
    )
    # Enabling the conditional inserts the block as its own paragraph after the
    # blank-line separator the golden freeze already carries. The block is
    # followed by a blank line when body text follows (platform overrides append
    # a ``## Singleton-Regel`` section) and by a single newline at EOF. Removing
    # the block plus that one trailing separator restores the frozen golden
    # byte-for-byte while leaving every other line (and the preceding blank-line
    # separator, which is part of the golden) untouched.
    span_mid = block + "\n\n"
    span_eof = block + "\n"
    if span_mid in current:
        return current.replace(span_mid, "", 1)
    assert span_eof in current, (
        f"{role}: auto_commit block is present but not newline-terminated"
    )
    return current.replace(span_eof, "", 1)


def test_golden_equivalence_and_normalization_marking(render_env: RenderEnv):
    """Golden roles: unmigrated byte-identical, migrated attributed to B2b."""
    failures: list[str] = []
    b2b_marks: list[str] = []
    for role in _golden_roles():
        assert role in render_env.rendered, f"golden role not rendered: {role}"
        golden = _port_golden_meta_tokens(
            (_GOLDEN_DIR / f"{role}.md").read_text(encoding="utf-8"),
            render_env.variables,
        )
        golden = _port_golden_pytest_basetemp(golden, render_env.variables)
        current = _strip_auto_commit_tail(
            render_env.rendered[role], role, render_env.variables
        )
        golden = _port_golden_model_line(golden)
        template = render_env.source_paths[role]
        if template not in _MIGRATED_PATHS:
            if golden != current:
                failures.append(
                    f"{role} ({template}): unexpected diff on an unmigrated role\n"
                    + "\n".join(
                        list(
                            difflib.unified_diff(
                                golden.splitlines(), current.splitlines(),
                                f"golden/{role}", f"now/{role}", lineterm="",
                            )
                        )[:40]
                    )
                )
            continue
        try:
            normalized, attributions = _normalize(golden, render_env.variables)
        except AssertionError as exc:
            failures.append(f"{role} ({template}): {exc}")
            continue
        for a in attributions:
            b2b_marks.append(f"{role} → {a.kind} → {a.variant_id} ({a.classification})")
        if normalized != current:
            failures.append(
                f"{role} ({template}): diff not attributable to declared "
                f"normalizations\nattributions: {b2b_marks}\n"
                + "\n".join(
                    list(
                        difflib.unified_diff(
                            normalized.splitlines(), current.splitlines(),
                            f"normalized/{role}", f"now/{role}", lineterm="",
                        )
                    )[:40]
                )
            )
    assert not failures, "\n\n".join(failures)


def test_no_declared_normalization_is_dead(render_env: RenderEnv):
    """Inverse: every declared normalization is used by some template."""
    dead: list[str] = []
    for variant in _NORMALIZATIONS:
        registry = _KIND_REGISTRY.get(variant.kind, frozenset())
        alive = any(path in registry for path in variant.paths)
        if not alive and variant.inline == "__CANONICAL__":
            # The canonical variant is the terminal fallback for its kind: it is
            # used whenever at least one template migrated that kind (the concrete
            # attribution is asserted by the golden-equivalence test).
            alive = bool(registry)
        if not alive:
            # Match against the *rendered* template. A declared inline variant
            # now carries the resolved sink form (``.tmp``), while the raw
            # template still has ``{{TMP_SINK_PATH}}`` — the same text the
            # golden comparison sees. Static prose variants render unchanged,
            # so this is not a looser check than reading the raw file.
            for template in sorted((_REPO_ROOT / "agents").rglob("*.md")):
                text = _render_template(template, render_env.variables)
                if any(
                    _dedent(r.text) == variant.inline
                    for r in _LOCATORS[variant.kind](text)
                ):
                    alive = True
                    break
        if not alive and variant.inline == "__CANONICAL__":
            canonical = _canonical(render_env.variables, variant.kind)
            alive = any(
                _dedent(r.text) == canonical
                for template in sorted((_REPO_ROOT / "agents").rglob("*.md"))
                for r in _LOCATORS[variant.kind](
                    template.read_text(encoding="utf-8")
                )
            )
        if not alive:
            dead.append(variant.id)
    assert not dead, (
        "declared normalizations without any matching template (dead table "
        f"entries): {dead}"
    )


# ---------------------------------------------------------------------------
# 4 — Pflichtsatz assertions
# ---------------------------------------------------------------------------

_PFLICHTSATZ_MARKERS = {
    "Input-Parsing": ("Parse input",),
    "Output-Guard": ("<output-guard>", "</output-guard>"),
    "Handoff-Format": ("Handoff",),
    "Anti-Recursion": ("Anti-Recursion",),
}


def test_pflichtsaetze_survive(render_env: RenderEnv):
    """Mandatory content areas present in the golden must survive the render."""
    missing: list[str] = []
    for role in _golden_roles():
        golden = (_GOLDEN_DIR / f"{role}.md").read_text(encoding="utf-8")
        current = render_env.rendered[role]
        for area, markers in _PFLICHTSATZ_MARKERS.items():
            for marker in markers:
                if marker in golden and marker not in current:
                    missing.append(f"{role}: {area} marker {marker!r} lost")
    assert not missing, "\n".join(missing)


# ---------------------------------------------------------------------------
# 5 — structural check for migrated-but-inactive templates
# ---------------------------------------------------------------------------


def _render_template(path: Path, variables: dict) -> str:
    """Render one agent template the way the sync pipeline does.

    A template with ``extends:`` is first composed with its base: the
    ``patches:`` frontmatter is YAML-parsed and its ``content: |`` literal is
    spliced into the base body, so a ``{{..._BLOCK}}`` placeholder that sits
    at 6 spaces *inside the YAML* ends up at column 0 of the body. Rendering
    the raw file text instead would substitute into the frontmatter and
    measure a state the pipeline never produces.

    No dedent normalization: callers assert on the exact rendered bytes.
    """
    log = SyncLog()
    text = path.read_text(encoding="utf-8")
    extends = extract_frontmatter_field(text, "extends")
    if extends:
        text = compose_agent(_REPO_ROOT / "agents" / extends, text, log)
    rendered = substitute(text, variables, str(path), log)
    return strip_inactive_conditional_blocks(rendered, variables)


def test_migrated_templates_have_no_inline_variant_regions(render_env: RenderEnv):
    """(a) No inline region remains for a block kind a template was migrated for.

    Registry-driven: a template that deliberately keeps another kind inline
    (``planner``/``explorer``/``code-reviewer`` retain their silent-truncation
    guard) is only checked for the kinds it actually migrated.
    """
    leftovers: list[str] = []
    for kind, registry in _KIND_REGISTRY.items():
        locator = _LOCATORS[kind]
        for rel in sorted(registry):
            path = _REPO_ROOT / rel
            text = path.read_text(encoding="utf-8")
            for region in locator(text):
                leftovers.append(
                    f"{rel}: {kind} inline region still present:\n{region.text[:200]}"
                )
    assert not leftovers, "\n\n".join(leftovers)


def test_migrated_templates_render_canonical_blocks(render_env: RenderEnv):
    """(b)+(c) Canonical block text replaces every migrated placeholder."""
    problems: list[str] = []
    for kind, registry in _KIND_REGISTRY.items():
        canonical_text = _canonical(render_env.variables, kind)
        placeholder = "{{" + _KIND_CANONICAL_VAR[kind] + "}}"
        for rel in sorted(registry):
            path = _REPO_ROOT / rel
            rendered = _render_template(path, render_env.variables)
            if canonical_text not in rendered:
                problems.append(f"{rel}: canonical {placeholder} missing")
            if placeholder in rendered:
                problems.append(f"{rel}: {placeholder} placeholder left unsubstituted")
    assert not problems, "\n".join(problems)


def test_migration_registries_are_consistent():
    """Registry guardrails for the shared-gate convention."""
    assert set(_KIND_REGISTRY) <= set(_KIND_CANONICAL_VAR), _KIND_REGISTRY
    assert _MIGRATED_PATHS == (
        _MIGRATED | _OUTPUT_GUARD_MIGRATED | _PARSE_INPUT_MIGRATED
    ), "_MIGRATED_PATHS must be the union of the kind registries"
    for kind, registry in _KIND_REGISTRY.items():
        assert registry, f"empty registry for {kind}"
        for rel in registry:
            assert (_REPO_ROOT / rel).is_file(), f"{kind}: missing template {rel}"
    seeds = [v.id for v in _NORMALIZATIONS]
    assert len(seeds) == len(set(seeds)), "duplicate variant ids in the table"
    keys = [(v.kind, v.inline) for v in _NORMALIZATIONS]
    assert len(keys) == len(set(keys)), "duplicate (kind, inline) table entries"
    for variant in _NORMALIZATIONS:
        assert variant.kind in _KIND_CANONICAL_VAR, variant
        assert variant.classification in {"B2a", "B2b"}, variant


def test_golden_role_set_is_pinned():
    """The frozen golden corpus must contain exactly the expected role files.

    Guards against a deleted/renamed fixture silently shrinking the gate: a
    missing role would drop out of ``_golden_roles()`` without any failure.
    """
    roles = _golden_roles()
    assert len(roles) == _GOLDEN_ROLE_COUNT, (
        f"golden fixture set changed: expected {_GOLDEN_ROLE_COUNT} roles "
        f"(excluding README.md), found {len(roles)}: {roles}"
    )


def test_retained_normalizations_are_verbatim_fragments():
    """Every declared ``retained`` clause must really come from ``inline``.

    Closes the "declare less retention than was dropped" hole for the
    verbatim-retention cases (``PI-TAIL-*`` / ``OG-TAIL-*``): the clause is
    compared whitespace-normalized against the pre-migration region text, so an
    invented or mis-derived remainder fails instead of silently passing.
    """
    problems: list[str] = []
    for variant in _NORMALIZATIONS:
        for idx, retained in enumerate(variant.retained):
            if _normalize_whitespace(retained) not in _normalize_whitespace(variant.inline):
                problems.append(
                    f"{variant.id}: retained[{idx}] is not a fragment of inline\n"
                    f"  retained: {retained[:200]!r}\n"
                    f"  inline:   {variant.inline[:200]!r}"
                )
    assert not problems, "\n\n".join(problems)
