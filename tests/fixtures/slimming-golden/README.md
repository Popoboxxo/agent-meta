# Slimming Golden Baseline

Committed golden fixtures of the **generated agent output** for every active
role. They exist to back the equivalence gate of spec AC **B2** (see
`docs/specs/2026-09-19-dynamic-routing-template-slimming.md`, §3.7 and AC B2):

- **B2a** — every occurrence that was pre-classified as byte-identical to the
  canonical snippet text (including matching original indentation) must still be
  byte-identical to this baseline after the slimming change.
- **B2b** — every normalized near-duplicate must be listed in the diff manifest
  and be section-level semantically equivalent (no mandatory sentence lost).

This fixture set is the *target* of that comparison, not a rendering of the
templates.

## Freeze point

These files are frozen **after Block A (commit `62876f49`), before Block B**.
They are the pre-slimming reference output and must **not** be regenerated
casually — an incidental re-render would silently move the B2 goalposts.

## How the fixtures were generated

The fixtures come from the **real sync path** (never a re-implementation). The
test-repo mechanism performs a full sync of the main repo's templates and the
pinned fixture config `tests/fixtures/golden-config/project.yaml` (not the live
`.meta-config/project.yaml`) into the target path. A new role only shows up in
the render once it is added to that fixture's `roles` list.

The config is copied into the target first, because sync writes sidecar files
next to the config it reads:

```bash
mkdir -p .tmp/slimming-golden-gen/.meta-config
cp tests/fixtures/golden-config/project.yaml .tmp/slimming-golden-gen/.meta-config/
AGENT_META_TEST_REPO="$PWD/.tmp/slimming-golden-gen" python3 scripts/sync.py \
  --config .tmp/slimming-golden-gen/.meta-config/project.yaml --validate
```

- **Provider:** `Claude` — output lands in `.claude/agents/` (see
  `config/ai-providers.yaml`, `agents_dir: .claude/agents`). The other active
  providers (Opencode, Gemini) are not part of this baseline.
- **Active roles:** **58** (`agent-meta` role whitelist in
  `tests/fixtures/golden-config/project.yaml` lists 59; `se-component-requirements` is gated out
  by the `systems-engineering.enabled: false` activation gate).
- The harvested `<target>/.claude/agents/<role>.md` files are copied verbatim to
  `<role>.md` in this directory (role = file stem).
- `--validate` exited with rc `0`.

## Reproducibility check

Re-render into a second directory and byte-compare:

```bash
mkdir -p .tmp/slimming-golden-gen2/.meta-config
cp tests/fixtures/golden-config/project.yaml .tmp/slimming-golden-gen2/.meta-config/
AGENT_META_TEST_REPO="$PWD/.tmp/slimming-golden-gen2" python3 scripts/sync.py \
  --config .tmp/slimming-golden-gen2/.meta-config/project.yaml --validate
diff -r .tmp/slimming-golden-gen/.claude/agents .tmp/slimming-golden-gen2/.claude/agents
```

A clean run of this check produced `diff -r` rc `0` (byte-identical, zero
differing files). If any file other than the `{{AGENT_META_DATE}}` line in
`agent-meta-manager.md` differs, stop — do not invent a normalization.

## `{{AGENT_META_DATE}}` coupling

`{{AGENT_META_DATE}}` is resolved by `_resolve_agent_meta_date` in
`scripts/lib/config.py` (lines 1085-1145) from the dated CHANGELOG heading. It is
the only non-deterministic placeholder in the generated output and renders solely
in `agent-meta-manager.md`:

```
**Version info:** v{{AGENT_META_VERSION}} ({{AGENT_META_DATE}})
```

For this baseline it resolved to `v1.2.0-beta.2 (2026-09-13)`. Consequence: if
the CHANGELOG's newest dated heading changes, `agent-meta-manager.md` legitimately
changes in that one line; every other fixture file must stay stable. No absolute
paths, hostnames or SHAs appear in any generated agent file.

## Release-volatile meta tokens

`{{AGENT_META_VERSION}}` (the *project* version from `VERSION`, not a per-role
template version) is embedded in the bodies of `agent-meta-manager.md`,
`agent-meta-scout.md`, `documenter.md` and `meta-feedback.md`; the date is the
`agent-meta-manager.md` line above. A project version bump legitimately rewrites
every embedded occurrence, so freezing those values would force a fixture
rebaseline on every release.

The B2 gate therefore treats both tokens as **release-volatile**: before the
golden comparison, `test_template_slimming_equivalence.py` forward-ports the
frozen `_GOLDEN_META_VERSION` / `_GOLDEN_META_DATE` values in the golden to the
current render's values (`_port_golden_meta_tokens`). This keeps the gate
version-agnostic without touching this fixture set. Per-role template versions
(frontmatter `version:`, `generated-from: …@<version>`) are **not** project meta
versions and stay frozen — they are still asserted exactly.

## Update rule

Any update to this baseline requires an entry in the diff manifest
(`docs/plans/2026-09-19-dynamic-routing-template-slimming-diff-manifest.md`,
Task 16). Updating the fixtures without a manifest entry invalidates the B2 gate.

## Diff manifest — Issue #1186 T10 rebaseline (2026-11-17)

**Reason:** the 10 non-SE agent templates switched hard-coded artifact paths to
`{{ARTIFACT_*}}` vars; rendered output legitimately moved. Eight goldens were
rebaselined per file (version + `generated-from` pins and rendered
`{{ARTIFACT_*}}` paths / `<!-- artifact-read-ok -->` markers only; no project
meta token touched): `concept-reviewer.md` (1.9.2 -> 1.9.3), `documenter.md`
(1.11.1 -> 1.11.2), `effort-estimator.md` (1.4.0 -> 1.4.1), `explorer.md`
(1.5.0 -> 1.5.1, version-only), `ideation.md` (1.15.0 -> 1.15.1),
`knowledge-migrator.md` (1.5.2 -> 1.5.3), `planner.md` (1.6.1 -> 1.6.2) and
`requirements.md` (1.9.1 -> 1.9.2). The other 50 goldens, `_GOLDEN_ROLE_COUNT`
(58) and the normalization table are unchanged. The AC-T4 digest was re-pinned
accordingly; see the log in `tests/test_template_slimming_equivalence.py`.

## Diff manifest — Issue #1186 T12 rebaseline (2026-11-17)

**Reason:** four audit-role templates switched their long-report artifact path
from `{{TMP_SINK_PATH}}` to `{{ARTIFACT_AUDITS_DIR}}` and took patch version bumps
(`ai-security-guardian` 1.4.1 -> 1.4.2, `app-lifecycle-governor` 1.4.1 -> 1.4.2,
`prompt-governor` 1.5.2 -> 1.5.3, `security-auditor` 2.8.0 -> 2.8.1). Only one of
those four has a golden: `app-lifecycle-governor.md` was rebaselined per line —
the frontmatter and `generated-from` version pins (1.4.1 -> 1.4.2) and the
rendered artifact path (`.tmp/app-lifecycle-governor-<topic>.md` ->
`docs/audits/lifecycle-<YYYY-MM-DD>-<topic>.md`, with the raw-evidence-on-`.tmp/`
clause); no project meta token touched. The other three audit roles have no
golden; the remaining 57 goldens, `_GOLDEN_ROLE_COUNT` (58) and the normalization
table are unchanged. The AC-T4 digest was re-pinned accordingly; see the log in
`tests/test_template_slimming_equivalence.py`.

## Diff manifest — Issue #1167 / #1339 rebaseline (2026-11-22)

**Reason:** T21 (commit `52d85e2d`, issue #1167) gated the REQ-ID mandate wording on
`DOD_REQ_TRACEABILITY` and moved the literal to the canonical `REQ-<AREA>-<NN>` form, with
per-role version bumps. The generated output of four active roles therefore changed; the
four goldens were re-pinned from the real per-role sync render (the same pipeline the
`render_env` fixture mirrors), with only the intended hunks applied and every frozen meta
token, `{{PYTEST_BASETEMP}}` token, `model:` pin and normalization region left untouched:

- `api-specialist.md`: `version` + `generated-from` `1.7.0 -> 1.8.0` (the REQ-wording
  hunks fall inside declared normalization regions and need no fixture change).
- `bug-feature-analyzer.md`: `version` + `generated-from` `1.5.1 -> 1.6.0`; FEATURE
  triage prose no longer spells out the ungated `(REQ-ID)` mandate.
- `requirements.md`: `version` + `generated-from` `1.9.2 -> 1.10.0`; step 5 and the
  REQ-ID schema / `NEW_REQS` lines are now gated on `DOD_REQ_TRACEABILITY`.
- `validator.md`: `version` + `generated-from` `4.7.2 -> 4.8.0`; commit-format and
  `FINDINGS` REQ-wording moved to the canonical form / neutral phrasing.

The other 54 goldens, `_GOLDEN_ROLE_COUNT` (58), the normalization table and the
`model:` pins are unchanged. No assertion or whitelist was weakened.

## Diff manifest — #1335 rebaseline (2026-11-23)

**Reason:** #1335: default provider now renders variant C; equivalence test for the frozen
variant-B golden now renders with B capabilities; corpus pins updated for git 2.2.2 +
tester 2.10.2 + #1329 evidence line. Claude now declares both `hook-agent-id` and
`hook-role-field`, so the real default render of `git` has zero sentinels (variant C,
the intended #1335 behavior). The equivalence gate's `render_env` therefore renders
only the `git` role with the established variant-B capability set
(`hook-agent-id` without `hook-role-field`, the `_render_git(_pc("hook-agent-id"))`
setup from `tests/test_git_sentinel_gh_scope.py`); all other roles keep the real
provider config, and no assertion or threshold was changed.

Seven corpus files were re-pinned for the legitimate #1329/#1335 data drift only —
the `Measured evidence only` constraint line and the frontmatter version pins:

- `code-reviewer.md`: `version`/`generated-from` 1.9.3 -> 1.9.4 + evidence line.
- `developer.md`: `version`/`generated-from` 2.0.4 -> 2.0.5,
  `based-on` 4.9.0 -> 4.9.1 (no body hunk; the platform override carries no evidence line).
- `devops-engineer.md`: 1.8.0 -> 1.8.1 + evidence line.
- `e2e-tester.md`: 1.7.0 -> 1.7.1 + evidence line.
- `git.md`: 2.2.0 -> 2.2.2 + evidence line. The five `#agent-meta:agent=git`
  sentinel lines (AC-06, `test_golden_b_still_hunts_sentinel_and_is_untouched`)
  remain byte-identical; no sentinel, gh-exception or `<tools>` line was touched.
- `test-executor.md`: 1.3.0 -> 1.3.1 + evidence line.
- `tester.md`: 2.10.1 -> 2.10.2 + evidence line.

Frozen meta tokens, `{{PYTEST_BASETEMP}}` token, `model:` pins, normalization table
and `_GOLDEN_ROLE_COUNT` (58) are unchanged; the other 51 goldens and
`compact-golden` were not touched.

## Diff manifest — Issue #1307 rebaseline (2026-11-19)

**Reason:** provider variables `GIT_SENTINEL_SCOPE_BLOCK` / `GIT_SENTINEL_BASH_RULE` let the
Claude render of `git.md` (capability `hook-agent-id`) skip the sentinel line for `gh`-only Bash
calls. Exactly one golden was rebaselined, `git.md`, in two lines: the sentinel paragraph gained
the `gh`-only exception sentence, and the `<tools>` Bash line now reads "`git` calls always
prefixed … `gh`-only calls without it". No version/generated-from pin, no project meta token and
no normalization-table entry changed; the other 57 goldens, `_GOLDEN_ROLE_COUNT` (58) and
`compact-golden` are unchanged. The AC-T4 digest was re-pinned accordingly; see the log in
`tests/test_template_slimming_equivalence.py`.

## Diff manifest — #1167/T21 central golden rebaseline (2026-11-23)

**Reason:** #1167/T21: D-mandate gating extended to 24 roles; re-pin records intended rendered
output. The branch additionally fixed the `- {{#if …}}` bullet form to `{{#if …}}- ` in nine
templates, so the gated REQ-mandate bullet no longer leaves a stray `- ` in the rendered
`<constraints>` DON'Ts list. Seven active goldens were re-pinned from the real per-role sync
render (the same pipeline the `render_env` fixture mirrors), exactly one line each:
`data-engineer.md`, `devops-engineer.md`, `junior-developer.md`, `principal-developer.md`,
`refactoring-specialist.md`, `senior-developer.md` and `ui-ux-designer.md` (drop one `- `
prefix; `ui-ux-designer` drops the trailing `- ` blank bullet). Every frozen meta token,
`{{PYTEST_BASETEMP}}` token, `model:` pin, frontmatter version pin and declared normalization
region is left untouched; the other 51 goldens, `_GOLDEN_ROLE_COUNT` (58), the normalization
table and `compact-golden` are unchanged. No assertion or whitelist was weakened. The AC-T4
digest was re-pinned accordingly; see the log in `tests/test_template_slimming_equivalence.py`.

## Diff manifest — #1344 rebaseline (2026-11-23)

**Reason:** #1344: subagent dispatch + orchestrator 8.12.5 PATCH bump; re-pin records intended
output. Five orchestrator goldens re-pinned in their frontmatter pins only —
`slimming-golden/orchestrator.md`, `compact-golden/orchestrator.md` and the three
`topology-golden/orchestrator.*.md` files: `version:` 8.12.4 -> 8.12.5 and
`generated-from: 1-generic/orchestrator.md@8.12.4` -> `@8.12.5`. Values read from the
authoritative source template. Frozen meta tokens, `{{PYTEST_BASETEMP}}` token, `model:` pins,
normalization table and `_GOLDEN_ROLE_COUNT` (58) unchanged; every body line byte-identical.
No assertion or whitelist weakened. AC-T4 digests recomputed with `_fixture_tree_sha256`.

## Diff manifest — #1390 small-wins wave rebaseline (2026-12-06)

**Reason:** #1390 removed the silent `agent-meta-version` write-back; the
`agent-meta-manager` template (2.0.1 -> 2.0.2) now says so explicitly. Exactly one golden
changed, re-derived from the real per-role sync render (`AGENT_META_TEST_REPO=… sync.py
--validate`) with the documented inverse ports (frozen meta tokens `1.2.0-beta.2` /
`2026-09-13`, the `model:` pin via `_GOLDEN_MODEL_MAP`, the stripped `{{AUTO_COMMIT_BLOCK}}`
tail). The diff is the two frontmatter pins (`version:`, `generated-from: …@2.0.2`) plus the
three #1390 text corrections: the `grep "agent-meta-version"` hint gains the "optional pin
only — VERSION is authoritative" comment, the "rewritten automatically by the re-sync" comment
becomes "optional pin — sync never rewrites it", and step 2 states that a pin/`VERSION`
divergence is only warned about. No other golden changed: `_GOLDEN_ROLE_COUNT` (58), the
normalization table, `compact-golden` and every other body byte are unchanged. No assertion or
whitelist was weakened. This wave did **not** touch `standalone/agents/orchestrator.md`,
`compact-golden/orchestrator.md` or the topology goldens (the #1426 `{{else}}` branch renders
byte-identically). AC-T4 digest recomputed with `_fixture_tree_sha256`.

## Diff manifest — #1390 small-wins wave second rebaseline (2026-12-06)

**Reason:** the review findings on the small-wins wave moved `agents/1-generic/orchestrator.md`
to 8.12.8 (BARRIER steps 1, 3 and 6 gated on `SUBAGENT_BACKGROUND_ALWAYS`), so the
orchestrator golden moved again after the first #1390 entry above. Exactly one golden
changed, re-derived from the real per-role sync render with the documented inverse ports
(frozen meta tokens `1.2.0-beta.2` / `2026-09-13`, the `{{PYTEST_BASETEMP}}` token and the
stripped `{{AUTO_COMMIT_BLOCK}}` tail). The diff is the two frontmatter pins
(`version:` 8.12.7 -> 8.12.8, `generated-from: …@8.12.8`) only — Claude renders the
`{{else}}` branch of all three gated steps byte-identically, so every body byte is
unchanged. The other 57 goldens, `_GOLDEN_ROLE_COUNT` (58), the normalization table and
`compact-golden`'s agent list are unchanged. No assertion or whitelist was weakened.
AC-T4 digest recomputed with `_fixture_tree_sha256`.

## Diff manifest — #1510 PR 1 rebaseline (2026-12-09)

**Reason:** #1510 sources `SPEC_PLAN_{SPECS,PLANS}_DIR` from the artifact-locations matrix,
renders the resolved spec/plan/spike paths into the agent prompts and binds Master-Rule
references to `SPEC_PLAN_WORKFLOW_ENABLED`. Five goldens changed: `concept-reviewer.md`
(1.10.0 -> 1.10.1), `concept-specifier.md` (1.5.0 -> 1.5.1), `ideation.md`
(1.15.1 -> 1.15.2), `planner.md` (1.6.2 -> 1.6.3) and `requirements.md`
(1.10.0 -> 1.10.1). Each diff is the two frontmatter pins (`version:`,
`generated-from: …@<version>`) plus the intended body change: concept-reviewer names
`docs/specs/` and drops the unconditional master-rule parenthetical, concept-specifier
names `docs/specs/` in the handoff, ideation collapses its classification note to one
parenthesized sentence, planner is pins-only and requirements gains the gated
spec/plan path line. Frozen meta tokens, the `{{PYTEST_BASETEMP}}` token, `model:`
pins, the normalization table and `_GOLDEN_ROLE_COUNT` (58) are unchanged. No assertion
or whitelist was weakened. The `_GOLDEN_CORPUS_SHA256` gate in
`tests/test_project_context_injection_render.py` and the AC-T4 digest were rebaselined
with the same reason.

## Diff manifest — #1510 PR 2 rebaseline (2026-12-10)

**Reason:** #1510 PR 2 consolidates plan persistence onto `{{ARTIFACT_PLANS_DIR}}` and removes
the Knowledge-Wiki plan alternative from `planner`/`requirements`. Two goldens changed:
`planner.md` (1.6.3 -> 1.7.0) and `requirements.md` (1.10.1 -> 1.10.2). Each diff is the two
frontmatter pins plus the intended body change: planner §5 becomes "Persist (one location)"
(two bullets -> three, including one marked Bestand line), the Write tool bullet and the
`**Persisted to:**` line lose the wiki target; requirements drops the wiki alternative from
its planner-boundary line. Frozen meta tokens, the `{{PYTEST_BASETEMP}}` token, `model:`
pins, the normalization table and `_GOLDEN_ROLE_COUNT` (58) are unchanged. No assertion or
whitelist was weakened. The `_GOLDEN_CORPUS_SHA256` gate in
`tests/test_project_context_injection_render.py` and the AC-T4 digest were rebaselined with
the same reason.

## Diff manifest — #1256 P6 green: MODE=enforce/STRICT=true flip (2026-12-16)

**Reason:** the P6 live verification passed on 2026-12-16 (opencode v2.5.1, P1-P7 all
green, read contract = in-place mutation); the runtime-gate plugin now bakes
`MODE=enforce` and `STRICT=true`. The `agent-meta-manager` template §10f documents the
declarative `plugin-mode` default `enforce` and the shipped enforce kernel, with a PATCH
bump `2.0.3 -> 2.0.4`. Exactly one golden changed, re-derived from the real per-role sync
render with the documented inverse ports: the diff is the two frontmatter pins
(`version:`, `generated-from: …@2.0.4`) plus the two §10f lines (the plugin-mode table row
and the "Harte Tatsache" paragraph). No other golden changed: `_GOLDEN_ROLE_COUNT` (58),
the normalization table, `compact-golden` and every other body byte are unchanged. No
assertion or whitelist was weakened. The `_GOLDEN_CORPUS_SHA256` gate in
`tests/test_project_context_injection_render.py` and the AC-T4 digest were rebaselined
with the same reason.

## Diff manifest — #1256 runtime-gate enforce kernel rebaseline (2026-12-10)

**Reason:** #1256 documents the runtime-gate configuration and its code-gated `enforce` flip in
the `agent-meta-manager` template (2.0.2 -> 2.0.3 + the new section
`## 10f. Runtime-Gate (Gate-Plugin)`). Exactly one golden changed, re-derived from the real
per-role sync render with the documented inverse ports (frozen meta tokens `1.2.0-beta.2` /
`2026-09-13`, the `model:` pin via `_GOLDEN_MODEL_MAP`, the stripped `{{AUTO_COMMIT_BLOCK}}`
tail): the diff is the two frontmatter pins (`version:`, `generated-from: …@2.0.3`) plus the
16 rendered lines of §10f (the gate-location table, the doc references and the "enforce is
code-gated, not a config switch" fact). No other golden changed: `_GOLDEN_ROLE_COUNT` (58), the
normalization table, `compact-golden` and every other body byte are unchanged. No assertion or
whitelist was weakened. The `_GOLDEN_CORPUS_SHA256` gate in
`tests/test_project_context_injection_render.py` and the AC-T4 digest were rebaselined with
the same reason.

## Diff manifest — #1256 runtime-gate enforce kernel, provider-agnostic follow-up (2026-12-10)

**Reason:** the `templates.provider-literal` check (IC-32) flagged the provider-specific plugin
path in §10f of `agent-meta-manager.md`; the artifact row now reads
``<plugin_dir>/agent-meta-runtime-gate<plugin_ext>`` and names `plugin_dir`/`plugin_ext` as
provider-config keys (`config/ai-providers.yaml`), keeping the `.agent-meta-managed` index
mention and the generator reference. Template version stays 2.0.3 (already bumped against
main). Exactly one golden changed, re-derived from the real per-role sync render with the
documented inverse ports: the diff is that one §10f table line (no frontmatter pin change). No
other golden changed: `_GOLDEN_ROLE_COUNT` (58), the normalization table, `compact-golden` and
every other body byte are unchanged. No assertion or whitelist was weakened. The
`_GOLDEN_CORPUS_SHA256` gate in `tests/test_project_context_injection_render.py` and the AC-T4
digest were rebaselined with the same reason.

## Diff manifest — #1278 report-contract role wiring rebaseline (2026-12-10)

**Reason:** #1278 wires the `report-contract` rule into every role whose
`handoff.output_contract` is an audit report. Three active goldens changed
(`app-lifecycle-governor.md` 1.4.3 -> 1.5.0, `dependency-auditor.md` 1.7.2 -> 1.8.0,
`log-analyzer.md` 1.6.2 -> 1.7.0): each diff is the two frontmatter pins
(`version:`, `generated-from: …@<new>`) plus exactly one body line
(``Report shape: Rule `report-contract` — …``). The three remaining audit-contract
roles (`ai-security-guardian`, `risk-based-audit-planner`, `template-auditor`) have no
golden. Frozen meta tokens, the `{{PYTEST_BASETEMP}}` token, `model:` pins, the
normalization table and `_GOLDEN_ROLE_COUNT` (58) are unchanged. No assertion or
whitelist was weakened. The `_GOLDEN_CORPUS_SHA256` gate in
`tests/test_project_context_injection_render.py` and the AC-T4 digest were rebaselined
with the same reason.

## Diff manifest — #1279 checkpoint/progress read side + BARRIER trigger (2026-12-10)

**Reason:** the `orchestrator` template now documents the concrete
`--checkpoint` BARRIER trigger with the exact CLI form, the writer-responsibility
table (harness `execute_plan` vs. standing CLI) and the `--progress-report` read
command; template 8.14.0 -> 8.15.0. One golden changed: `orchestrator.md` — the two
frontmatter pins (`version:`, `generated-from: …@8.15.0`) plus exactly the
checkpointing block. `compact-golden` and the four equality-compared
topology-orchestrator goldens were re-pinned for the same template change. Frozen
meta tokens, the `{{PYTEST_BASETEMP}}` token, `model:` pins, the normalization table
and `_GOLDEN_ROLE_COUNT` (58) are unchanged. No assertion or whitelist was weakened.
The `_GOLDEN_CORPUS_SHA256` gate in `tests/test_project_context_injection_render.py`
and the AC-T4 digest were rebaselined with the same reason.

## Diff manifest — OMR-10 orchestrator §4a + version rebaseline (2026-12-10)

**Reason:** the orchestrator template gains the optional, gated section
`## 4a. Model routing (orchestrator-decides)` (SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07,
IC-6; wrapped in `{{#if ORCH_MODEL_ROUTING_DECIDES}}`) and a Minor version bump
8.15.0 -> 8.16.0 (new optional section). This repository's own config sets no
model-routing keys, so the section is inactive and the render is byte-identical
except the two release pins (`version:`, `generated-from: …@8.16.0`). Rebaselined:
`slimming-golden/orchestrator.md` (regenerated through the real per-role sync path
plus the documented inverse ports) and `compact-golden/orchestrator.md` (regenerated
through `test_orchestrator_compact_sections`'s renderer and normalization). Frozen
meta tokens, the `{{PYTEST_BASETEMP}}` token, `model:` pins, the normalization table
and `_GOLDEN_ROLE_COUNT` (58) are unchanged. No assertion or whitelist was weakened.

## Diff manifest — checkpointing PAL gate restore (2026-12-11)

**Reason:** the checkpointing PAL gate (G1) restores the `41dd69ac` baseline text for every
non-Opencode provider: the progress-report/checkpoint-writer variant is now gated on the
provider capability instead of rendering unconditionally. The Claude orchestrator therefore
renders the baseline checkpointing block again, so the two Claude orchestrator goldens were
re-derived from the real render path (not hand-edited) with the documented inverse ports
(frozen meta tokens `1.2.0-beta.2` / `2026-09-13`, the `{{PYTEST_BASETEMP}}` token, the
`model:` pin via `_GOLDEN_MODEL_MAP`, the stripped `{{AUTO_COMMIT_BLOCK}}` tail).

- `slimming-golden/orchestrator.md`: 612 -> 575 lines, 45187 -> 43280 bytes (-37 lines).
- `compact-golden/orchestrator.md` (no README of its own): 505 -> 468 lines,
  38352 -> 36445 bytes (-37 lines).

Each diff is exactly the three checkpointing hunks (the BARRIER-trigger paragraph + writer
table + CLI invocation collapse to the baseline paragraph; the `--progress-report` read
sentence is removed; the progress-file paragraph returns to the conditional
`CheckpointStore.save_checkpoint()` wording). No frontmatter pin, frozen meta token,
`{{PYTEST_BASETEMP}}` token or `model:` pin changed, and `_GOLDEN_ROLE_COUNT` (58),
the normalization table and every other golden are unchanged. No assertion or whitelist was
weakened. The `_GOLDEN_CORPUS_SHA256` gate in
`tests/test_project_context_injection_render.py` and the AC-T4 digest were rebaselined with
the same reason.

## Diff manifest — post-merge re-pin (2026-12-11)

**Reason:** merging OMR-10 (orchestrator §4a model routing, 8.16.0) with the
checkpointing PAL gate restore leaves both rebaselines active: the merged
orchestrator render is the combined text, and `slimming-golden/orchestrator.md`
and `compact-golden/orchestrator.md` already match it byte-for-byte through the
documented inverse ports (re-verified via the real per-role sync render; no
golden body was edited). Only the derived AC-T4 fixture-tree digest and
`_GOLDEN_CORPUS_SHA256` advance to the merged bytes. Frozen meta tokens, the
`{{PYTEST_BASETEMP}}` token, `model:` pins, the normalization table and
`_GOLDEN_ROLE_COUNT` (58) are unchanged. No assertion or whitelist was weakened.

## Diff manifest — #1549 dispatch verification rebaseline (2026-12-12)

**Reason:** #1549 documents the dispatch-verification, follow-up and bounded-wait
obligations in `rules/1-generic/worker-liveness.md`; the orchestrator template
(8.17.0 -> 8.18.0) carries them as one dispatch-mechanics paragraph. Exactly one
golden changed, `orchestrator.md`: the two frontmatter pins (`version:`,
`generated-from: …@8.18.0`) plus that one paragraph. `compact-golden` and the
three equality-compared `topology-golden/orchestrator.*` goldens were re-pinned
for the same template change; the masked-baseline topology fixtures keep their
frozen 8.11.1 pins and strip the paragraph as a post-baseline deviation. Frozen
meta tokens, the `{{PYTEST_BASETEMP}}` token, `model:` pins, the normalization
table and `_GOLDEN_ROLE_COUNT` (58) are unchanged. No assertion or whitelist was
weakened. The `_GOLDEN_CORPUS_SHA256` gate in
`tests/test_project_context_injection_render.py` and the AC-T4 digest were
rebaselined with the same reason.

## Diff manifest — #1546 agent-description trim rebaseline (2026-12-13)

**Reason:** #1546 trims the frontmatter `description:` of the agent templates
(every change is that one field). 50 of the 58 goldens were re-pinned in their
`description:` block only; the block was taken byte-exactly from the gate's own
render and every other line was left untouched. Verified with the gate
comparison itself: before the re-pin the diff of all 50 roles was
description-only, after it every role matches. The eight goldens with an
unchanged description stayed untouched. Frozen meta tokens, the
`{{PYTEST_BASETEMP}}` token, `model:` pins, the normalization table and
`_GOLDEN_ROLE_COUNT` (58) are unchanged. No assertion or whitelist was
weakened. The `_GOLDEN_CORPUS_SHA256` gate in
`tests/test_project_context_injection_render.py` and the AC-T4 digest were
rebaselined with the same reason.

## Diff manifest — #960 model-range §4 paragraph rebaseline (2026-12-14)

**Reason:** #960 documents the `model_range` tier bracket (§4 of the orchestrator)
as one unconditional paragraph; the orchestrator template carries it and bumps
8.18.0 -> 8.19.0 (Minor, `conventions` obligation). Exactly one golden changed,
`orchestrator.md`: the two frontmatter pins (`version:`,
`generated-from: …@8.19.0`) plus that one paragraph. `compact-golden` and the
three equality-compared `topology-golden/orchestrator.*` goldens were re-pinned
for the same template change; the masked-baseline topology fixtures keep their
frozen 8.11.1 pins and strip the paragraph as a post-baseline deviation. Frozen
meta tokens, the `{{PYTEST_BASETEMP}}` token, `model:` pins, the normalization
table and `_GOLDEN_ROLE_COUNT` (58) are unchanged. No assertion or whitelist was
weakened. The `_GOLDEN_CORPUS_SHA256` gate in
`tests/test_project_context_injection_render.py` and the AC-T4 digest were
rebaselined with the same reason.

## Diff manifest — #778 F-2 routing pointer consolidation rebaseline (2026-12-15)

**Reason:** #778 F-2 consolidates routing pointers across the S3-changed
templates: the rendered `**Delegation (reference only):**` line becomes the
central handoff pointer (`**Handoff:** declared centrally in
`config/role-defaults.yaml` (`handoff`) — do not restate targets here.`),
delegation-arrow boundary prose becomes arrow-free, and the templates carry
their version / `generated-from` pins. 29 goldens were rebaselined through the
real per-role sync render with the documented inverse ports (frozen meta tokens
`1.2.0-beta.2` / `2026-09-13`, the `{{PYTEST_BASETEMP}}` token, the `model:` pin
via `_GOLDEN_MODEL_MAP`, the stripped `{{AUTO_COMMIT_BLOCK}}` tail); the
existing B2b normalization-region variants were preserved byte-for-byte so the
diff is limited to the intended rendered template changes:

`accessibility-specialist.md` (0.6.1 -> 0.6.3, version pins + P3 rules-index
section + handoff line), `app-lifecycle-governor.md` (1.5.0 -> 1.5.2, pins +
arrow-free boundary + handoff line), `bug-feature-analyzer.md` (1.6.0 -> 1.6.1,
pins + arrow-free triage rows/next steps), `code-reviewer.md` (1.9.5 -> 1.9.7,
pins + P3 rules-index section + handoff line), `concept-architect.md` (1.4.2 ->
1.4.3, pins + arrow-free boundary/don't lines), `concept-reviewer.md` (1.10.1
-> 1.10.3, pins + P3 rules-index section + arrow-free boundary/don't lines),
`concept-specifier.md` (1.5.1 -> 1.5.2, pins + arrow-free boundary/don't lines),
`data-engineer.md` (0.7.2 -> 0.7.4, pins + arrow-free boundary + handoff line),
`dependency-auditor.md` (1.8.0 -> 1.8.2, pins + P3 rules-index/evidence hunks +
handoff line), `design-system-architect.md` (0.6.1 -> 0.6.2, pins + handoff
line), `documenter.md` (1.11.3 -> 1.11.4, pins + handoff line), `e2e-tester.md`
(1.7.2 -> 1.7.3, pins + handoff line), `feedback.md` (1.8.1 -> 1.8.2, pins +
arrow-free scope/don't lines), `frontend-component-engineer.md` (0.6.1 ->
0.6.2, pins + handoff line), `ideation.md` (1.15.2 -> 1.15.3, pins + arrow-free
persona line), `incident-responder.md` (1.6.2 -> 1.6.4, pins + arrow-free
workflow bullets + handoff line), `meta-feedback.md` (2.7.0 -> 2.7.1, pins +
arrow-free don't line), `planner.md` (1.7.0 -> 1.7.1, pins + arrow-free
ideation-boundary line), `principal-developer.md` (1.6.1 -> 1.6.2, pins +
handoff line + "never delegate scope work" sentence), `product-manager.md`
(0.4.1 -> 0.4.3, pins + arrow-free boundary + handoff line),
`refactoring-specialist.md` (0.5.2 -> 0.5.3, pins + handoff line),
`release.md` (1.13.3 -> 1.13.4, pins + delegation bullet list -> handoff line),
`requirements.md` (1.10.2 -> 1.10.3, pins + arrow-free planner-boundary prose),
`senior-developer.md` (1.11.2 -> 1.11.3, pins + handoff line),
`technical-writer.md` (0.4.1 -> 0.4.2, pins + handoff line),
`test-executor.md` (1.3.1 -> 1.3.2, pins + handoff line), `tester.md` (2.10.4 ->
2.10.6, pins + arrow-free boundary + handoff line), `ui-ux-designer.md` (1.6.2
-> 1.6.3, pins + handoff line), `validator.md` (4.9.0 -> 4.9.1, pins +
arrow-free boundary). `ai-security-guardian` has no golden; its new rules are
not part of this fixture set.

The other 29 goldens, `_GOLDEN_ROLE_COUNT` (58), the normalization table, the
frozen meta tokens, the `{{PYTEST_BASETEMP}}` token and the `model:` pins are
unchanged; `intern-developer.md` and `orchestrator.md` were not touched (F-6).
No assertion or whitelist was weakened. The `_GOLDEN_CORPUS_SHA256` gate in
`tests/test_project_context_injection_render.py` and the AC-T4 digest were
rebaselined with the same reason.


## Diff manifest — #1211 issue-conventions default flip rebaseline (2026-12-15)

**Reason:** #1211 flips `issue-conventions.enabled` to `true` by default and
deletes `LEGACY_ROLE_BLOCKS` and the per-role overlay. Four goldens were
rebaselined through the real per-role sync render with the documented inverse
ports (frozen meta tokens `1.2.0-beta.2` / `2026-09-13`, the
`{{PYTEST_BASETEMP}}` token, the `model:` pin and the stripped
`{{AUTO_COMMIT_BLOCK}}` tail); the existing B2b normalization-region variants
were preserved byte-for-byte:

- `feedback.md`: the legacy type matrix is replaced by the rendered taxonomy
  table.
- `meta-feedback.md`: the legacy label bullets are replaced by the taxonomy
  table plus label map.
- `bug-feature-analyzer.md`: the legacy triage/priority table is replaced by
  the triage-labels line and the taxonomy table.
- `git.md`: the legacy issue-naming block is replaced by the taxonomy table,
  title format, label map and closing keywords.

The other 54 goldens, `_GOLDEN_ROLE_COUNT` (58), the normalization table, the
frozen meta tokens and the `model:` pins are unchanged. No assertion or
whitelist was weakened. The `_GOLDEN_CORPUS_SHA256` gate in
`tests/test_project_context_injection_render.py` and the AC-T4 digest were
rebaselined with the same reason.

## Diff manifest — delegation-first orchestrator/explorer rebaseline (2026-12-17)

**Reason:** SPEC-delegation-first-orchestrator renders the project-default
`orchestrator.delegation-first: true` branch: the orchestrator template
(8.19.0 -> 8.20.0) adds the gated `### 1a. Delegation-first — Direct-Read
Policy` section and replaces the §6 `Context format` with the `Research Brief`
format, and the explorer template (1.5.1 -> 1.6.0) adds the gated `## 1.
Briefing intake` section. Two goldens were rebaselined through the real
per-role sync render (`render_env`) with the documented inverse ports:

- `orchestrator.md`: frontmatter pins (`version:`/`generated-from: …@8.20.0`),
  the new §1a section and the §6 Research Brief block (with the resolved
  `.claude/pipeline-details` path); the frozen `model:` pin is unchanged.
- `explorer.md`: frontmatter pins (`version:`/`generated-from: …@1.6.0`) plus
  the new `## 1. Briefing intake` section; the frozen `model:` pin and the B2b
  normalization regions are unchanged.

`render_env` now mirrors the production per-provider `PIPELINE_DETAILS_DIR`
injection so the live placeholder resolves like the real sync render. The
other 56 goldens, `_GOLDEN_ROLE_COUNT` (58), the normalization table, the
frozen meta tokens and the `model:` pins are unchanged. `compact-golden` and
the three equality-compared `topology-golden/orchestrator.*` goldens were
re-pinned for the same template changes; the masked-baseline topology fixtures
keep their frozen 8.11.1 pins and strip the delegation-first deviations as a
post-baseline wave. No assertion or whitelist was weakened. The
`_GOLDEN_CORPUS_SHA256` gate in
`tests/test_project_context_injection_render.py` and the AC-T4 digest were
rebaselined with the same reason.

## Diff manifest — delegation-first follow-up (2026-12-18)

**Reason:** the §1a allowed-direct-reads pointer in the delegation-first
orchestrator section now renders through `{{AGENT_META_REL_PATH}}`
(`.agent-meta/agents/1-generic/_wf-orchestrator-reference.md`) and the role
mapping is guarded per role through `ROLE_*_ACTIVE` conditionals. With the
repo's active roles the rendered role mapping is unchanged. Only
`orchestrator.md` moved by the path prefix; the other 57 goldens,
`_GOLDEN_ROLE_COUNT` (58), the normalization table and the frozen pins are
unchanged. `_GOLDEN_CORPUS_SHA256` and the AC-T4 digest follow.

## Diff manifest — #1004 plan-contract rebaseline (2026-12-20)

**Reason:** `planner.md` `1.7.1 -> 1.8.0` replaces §3 "Plan-Template" with the
plan contract: the ten mandatory task fields in binding order (`**Files:**`
before `**Interfaces:**`), the three mandatory sections
`## Parallelisierungs-Matrix`, `## Phasen- und PR-Grenzen` and
`## Live-Verifikation`, the extended `## Task-Übersicht` and the precedence
rules in the constraints block. One golden changed: `planner.md` — the two
frontmatter pins (`version:`, `generated-from: …@1.8.0`) plus the rendered §3
rewrite (58 insertions, 14 deletions; the template body now sits in a
four-backtick fence so the nested `mermaid` block stays intact). The frozen
meta token, the `model:` pin (`claude-sonnet-5`) and both declared B2b
normalization regions (`OUTPUT_GUARD` `OG-PASS-PLANNER`, `PARSE_INPUT`
`PI-BLANK-SOURCES`) are untouched, so the B2b attribution still runs for the
role. The other 57 goldens, `_GOLDEN_ROLE_COUNT` (58) and the normalization
table are unchanged. The AC-T4 digest and `_GOLDEN_CORPUS_SHA256` were
re-pinned accordingly.

## Diff manifest — #1004 part F rebaseline (2026-12-21)

**Reason:** part F gives the `planner` a read-only `Bash` allowlist and part E
gives the `orchestrator` its wave-resume section. Two goldens changed:

- `planner.md` `1.8.0 -> 1.9.0`: `- Bash` in the tool list, the rendered
  `## Bash allowlist (exact argv forms)` section (15 exact argv forms, the rules
  block, the read-only-by-contract sentence and the Convention-boundary
  classification), the `**Bash**` bullet in the `<tools>` block and the
  allowlist precedence bullet in the constraints. The two frontmatter pins
  move with the version.
- `orchestrator.md` `8.20.0 -> 8.21.0`: the `### 7a. Resume nach einer Welle`
  section (gated on `SPEC_PLAN_WORKFLOW_ENABLED`, so matrix renders without the
  spec/plan workflow stay byte-identical besides the pins) plus the
  `PLAN_RESUME` field in the output contract.

The frozen meta token, the `model:` pins and both declared B2b normalization
regions (`OUTPUT_GUARD` `OG-PASS-PLANNER`, `PARSE_INPUT`
`PI-BLANK-SOURCES`) are untouched, so the B2b attribution still runs for the
planner. The other 56 goldens, `_GOLDEN_ROLE_COUNT` (58) and the normalization
table are unchanged. The AC-T4 digest and `_GOLDEN_CORPUS_SHA256` were
re-pinned accordingly.

## Diff manifest — #1004 part F CI repair (2026-12-21)

**Reason:** CI repair, no template semantics changed. The `### 7a. Resume`
paragraph rendered one bare `_wf-orchestrator-reference.md` pointer, which
violates the #932 invariant enforced by
`test_932_orchestrator_reference_resolves_through_rel_path` (every reference to
the lazy-load reference must carry the `{{AGENT_META_REL_PATH}}` prefix so an
embedded install resolves it). The template line now uses the placeholder, so
`orchestrator.md` moves by exactly that one rendered line
(`_wf-orchestrator-reference.md` -> `.agent-meta/agents/1-generic/_wf-orchestrator-reference.md`).
No other golden, `_GOLDEN_ROLE_COUNT` (58) or normalization table entry changed.
The fixture-tree digests and `_GOLDEN_CORPUS_SHA256` were re-pinned accordingly.

## Diff manifest — #1690 manager topic index (2026-12-22)

**Reason:** intended template change, not a test fix. `agent-meta-manager.md`
`2.1.0 -> 2.2.0` adds the `## 19. Where is what — topic index (#1690)`
section before `</workflow>`; the two frontmatter pins move with the version.
The section was patched in from the template with the render-env
substitutions (`{{AGENT_META_REL_PATH}}` -> `.agent-meta/`, `{{SKILLS_DIR}}`
-> `.claude/skills`). The other 57 goldens, `_GOLDEN_ROLE_COUNT` (58) and the
normalization table are unchanged. The AC-T4 digest and
`_GOLDEN_CORPUS_SHA256` were re-pinned accordingly.

## Diff manifest — model library (2026-12-23)

**Reason:** intended template change, not a test fix. `agent-meta-manager.md`
`2.2.0 -> 2.3.0` adds `## 8d. Model library (local/global)`, points §8b/§8c, the
§3 table and the submodule rules at it and adds one row to the §19 index; the two
frontmatter pins move with the version. Patched in from the template with the
render-env substitutions. The other 57 goldens, `_GOLDEN_ROLE_COUNT` (58) and
the normalization table are unchanged.

## Diff manifest — release defaults (2026-12-23)

**Reason:** intended template change, not a test fix. `release.md`
`1.14.0 -> 1.15.0` renders the `advisory` checklist by default, the extended core
table, the aligned CHANGELOG format (ADR 0021), the scheme rule and the
single-tag push; `git.md` `2.3.0 -> 2.3.1` changes the tag row;
`agent-meta-manager.md` `2.3.0 -> 2.3.1` updates §14a-§14d. Each file also moves
its two version pins. The other 55 goldens, `_GOLDEN_ROLE_COUNT` (58) and the
normalization table are unchanged. The git-payload-attribution fixtures carry the
same `git` change.

## Diff manifest — `--validate` output hint (2026-12-25)

**Reason:** intended template change, not a test fix. `--validate` no longer writes
`sync.log`, so `agent-meta-manager.md` `2.3.1 -> 2.3.2` points to the command
output (§5 and the release-checklist step) and moves its two version pins. The
other goldens, `_GOLDEN_ROLE_COUNT` and the normalization table are unchanged.

## Diff manifest — local model routing (D9/D10/D11 rebaseline, 2026-12-27)

**Reason:** intended template changes from the local model routing feature
(D9 unconditional write-verification prose, D10 default-ON runtime instruction
section, D11 default-on spawn-limit block/tracker) plus their template version
bumps. Four goldens changed:

- `orchestrator.md` `8.21.0 -> 8.22.0`: D10 default-ON §4b runtime
  local-delegation instructions, unconditional D9 write-verification paragraph
  and pointer, the §7 step-6 proof sentence, the D11 default-on spawn-limit
  block and tracker counters, the D9/D10/D11 recovery/audit rows, the §11 local
  mention and the two frontmatter pins.
- `ideation.md` `1.15.3 -> 1.16.0`, `concept-specifier.md` `1.5.2 -> 1.6.0`,
  `concept-architect.md` `1.4.3 -> 1.5.0`: the two version pins only; the
  threshold placeholders render byte-identically to the previous literals.

The frozen meta tokens, the `model:` pins and the declared normalization
regions are unchanged. The other 54 goldens, `_GOLDEN_ROLE_COUNT` (58) and the
normalization table are unchanged. `compact-golden/orchestrator.md` and the
three equality-compared topology orchestrator goldens were re-pinned for the
same template changes. `_GOLDEN_CORPUS_SHA256` and the AC-T4 digest were
re-pinned with the same reason.

## Diff manifest — D11 spawn-row namespace nesting follow-up (2026-12-27)

**Reason:** post-`fa83f5e3` follow-up to the local model routing wave (source
render commit `230e77e4`, `scripts/lib/config.py` `_render_spawn_limits_block`;
PR #1774, CI run 52093968710). The D11 per-class spawn-limit rows in the
rendered `orchestrator.md` are intentionally nested two-space children of the
column-0 `Effective per-class limits` parent, so a doc row such as
`- preferred: max-parallel=…` no longer satisfies the anchored top-level
pool-line grep `^- preferred: ` (scenario 109 false-fail under
`ignore-preferred: true`; the real preferred pool line is correctly absent).
Among the 58 slimming goldens only `orchestrator.md` moved, by exactly the
two-space indent on the nine spawn class rows in each of the §6 and §10 blocks
(18 rows total); no value, prose, meta token, `model:` pin or other golden line
changed. `compact-golden/orchestrator.md`, the three equality-compared
topology orchestrator goldens and the per-provider AC-01 orchestrator hashes
took the identical re-pin in `230e77e4`; the in-corpus Golden rebaseline log
entry in `tests/test_template_slimming_equivalence.py` was added by the same
commit, and the `_GOLDEN_CORPUS_SHA256` content pin advanced for the
nested-spawn render in `80de7c92` (gate-docstring provenance,
`47cc7a69..` -> `afe80d15..`). The other 57 goldens, `_GOLDEN_ROLE_COUNT` (58),
the frozen meta tokens, the `model:` pins and the normalization table are
unchanged.

The formal README manifest row and the `.meta-config/rebaseline-log.jsonl`
reason for that post-`fa83f5e3` move were omitted from `230e77e4`/`80de7c92`
and are completed here. This row is documentation-only: adding it changes the
rglob-hashed slimming-golden tree, so the SG corpus digest and the AC-T4
slimming digest re-pin with the same reason — the SG content pin by the
reviewed hand-advance convention (the SG pin class is report-only, no
`scripts/` writer), and the AC-T4 tree through the narrow local
`scripts/rebaseline.py --base HEAD --steps digests` path (jsonl precedent:
`base: HEAD`, `steps: ["digests"]`). No template, production render, golden
byte, assertion, whitelist or normalization entry changed in this provenance
completion.

## Diff manifest — #1690 AC3 progressive disclosure (2026-12-30)

**Reason:** issue #1690 AC3 — the `agent-meta-manager` prompt is below the
documented template soft cap (300 lines / 20 KB; `template-auditor.md` §3.9,
`templates.size-lines` / `templates.size-bytes`). Full recipes moved into
`docs/guides/agent-meta-manager-playbook.md`; the prompt keeps decision rules,
safety gates, the topic index (§19) and verified consulting answers for the
AC4 re-test (a) `dod-push-check` and (j) `ROUTING_DETAILS_PATH`. Only
`agent-meta-manager.md` (2.3.2 -> 2.4.0) moved in the golden corpus; the
frozen meta tokens, the `model:` pin, the other 57 goldens and the
normalization table are unchanged. `_GOLDEN_CORPUS_SHA256` and the AC-T4
digest follow.

## Diff manifest — #1773 no micro-subagent spawns (2026-12-30)

**Reason:** issue #1773 AC1–AC4 — the orchestrator `### 1a. Delegation-first —
Direct-Read Policy` gains the explicit no-micro-spawn rule for trivial
read-only work (`git log`/`git status`/`git diff`, `ls`, `grep`), the
reuse-known-facts handoff/progress rule (commit list, finding mapping, change
signal), the batching/in-session-dedup rule and the role/write-vs-single-command
boundary; the heuristic now excludes single-command lookups from the
`Glob`/`Grep` research delegation. `orchestrator.md` `8.22.0 -> 8.23.0` — only
its golden moved (frontmatter pins + the §1a block); the frozen meta tokens,
the `model:` pin, the other 57 goldens, `_GOLDEN_ROLE_COUNT` (58) and the
normalization table are unchanged. `compact-golden/orchestrator.md` and the
topology orchestrator goldens carry the same template delta.
`_GOLDEN_CORPUS_SHA256` and the AC-T4 digest follow.


## Diff manifest — #1674 refused-commit fallback (2026-12-30)

**Reason:** issue #1674 / ADR 0025 — `developer.md` `4.9.1 -> 4.10.0` gains the
refused-commit fallback bullet in `<constraints>` and `agent-meta-developer`
`based-on` moves with it; `orchestrator.md` `8.23.0 -> 8.24.0` extends the §7
step-4 partial handling with the worker commit-refusal delegation to `git` and
the Direct-Dispatch partial gains the refused-commit note. Only
`developer.md` (based-on pin + one bullet) and `orchestrator.md` (frontmatter
pins + those two lines) goldens moved; the frozen meta tokens, the `model:`
pin, the other 56 goldens, `_GOLDEN_ROLE_COUNT` (58) and the normalization
table are unchanged. `compact-golden/orchestrator.md`,
`compact-golden/agents-managed.md` and the topology orchestrator goldens carry
the same template delta. `_GOLDEN_CORPUS_SHA256` and the AC-T4 digest follow.

## Diff manifest — #1767 native ask-user default (2026-12-30)

**Reason:** issue #1767 — every user question defaults to the provider-native
ask-user tool (rule `ask-user-default`, shared snippet
`snippets/agents/ask-user-default.md`), plain text/relay only as one-shot
fallback. `developer` (platform `agent-meta-developer` pin only, 2.0.5 ->
2.0.6 / based-on 4.11.0), `frontend-component-engineer` 0.6.2 -> 0.7.0,
`ideation` 1.16.0 -> 1.17.0, `bug-feature-analyzer` 1.6.1 -> 1.7.0,
`agent-meta-manager` 2.4.0 -> 2.5.0 and `orchestrator` 8.24.0 -> 8.25.0 move
their golden files (version pins + the shared ask-user directive; the
orchestrator §11 guide is generalized to every user question). The frozen meta
tokens, the `model:` pin, `_GOLDEN_ROLE_COUNT` (58) and the normalization
table are unchanged. `compact-golden` and the topology orchestrator goldens
carry the same template delta. `_GOLDEN_CORPUS_SHA256` and the AC-T4 digest
follow.

## Diff manifest — #1722 tag-push denial handback (2026-12-31)

**Reason:** issue #1722 / ADR 0026 — `release.md` `1.15.0 -> 1.16.0` and
`git.md` `2.3.1 -> 2.3.2` gain the message-only `Tag-push denial fallback
(ADR 0026)` paragraph (`STATUS: partial` + exact
`git push origin refs/tags/<tag>` command for the user, no retry, no other
role) plus their version pins. Only the `release.md` and `git.md` goldens
changed; the frozen meta tokens, the `model:` pin, the other 56 goldens,
`_GOLDEN_ROLE_COUNT` (58) and the normalization table are unchanged.
`_GOLDEN_CORPUS_SHA256` and the AC-T4 digest follow.

## Diff manifest — #1794 spec/plan pipeline guard (2026-12-31)

**Reason:** issue #1794 — the spec/plan pipeline contracts are made explicit:
`orchestrator` 8.25.0 -> 8.26.0 (§0 6-step chain with review report, repo-write
ban + author materialization + write-denial fallback/blocker, Write-tool
precision, `ARTIFACT_PATHS`/`REVIEW_STATUS`/`APPROVAL_STATUS`), `concept-specifier`
1.6.0 -> 1.7.0 (draft before review, `Status: APPROVED` only after user approval),
`planner` 1.10.0 -> 1.11.0 (APPROVED-only precondition, materialization fallback)
and `concept-reviewer` 1.10.3 -> 1.11.0 (report before approval, verdict !=
document status). Only these four goldens changed; the frozen meta tokens, the
`model:` pin, the other 54 goldens, `_GOLDEN_ROLE_COUNT` (58) and the
normalization table are unchanged. `compact-golden`, the topology orchestrator
goldens, AC-01 hashes and the AC-T4 digest follow.

## Diff manifest — #1696 audit P1 template fixes (2026-12-31)

**Reason:** issue #1696 — audit P1 fixes on `agents/2-platform/` add the
missing `STATUS:`/`RESULT:`/`ARTIFACTS:` output-contract block to seven
full-replacement templates and shorten four over-long frontmatter descriptions.
The five provider-expert templates (`claude-expert`, `continue-expert`,
`copilot-expert`, `gemini-expert`, `opencode-expert`) bump `1.0.0 -> 1.0.1`
and move their goldens (version + `generated-from` pins, the appended
`## Output contract` section and a platform-unique `ARTIFACTS:` line that
keeps the source-template line-duplication ratchet green).
`sharkord-docker`, `sharkord-release`, `hacs-code-reviewer`,
`hacs-developer` and `sharkord-developer` have no golden. The frozen meta
tokens, the `model:` pins, the other 53 goldens, `_GOLDEN_ROLE_COUNT` (58) and
the normalization table are unchanged. `_GOLDEN_CORPUS_SHA256` and the AC-T4
digest follow.

## Diff manifest — #1696 audit low-priority fixes (2026-12-31)

**Reason:** issue #1696 — audit P2/low findings on fifteen templates and a
patch version bump on each. Nine templates gain the canonical English
extension-hook line as the first block after the frontmatter
(`intern-developer` 1.2.0 -> 1.2.1; `se-architect` 2.2.3 -> 2.2.4;
`se-critic` 2.2.3 -> 2.2.4; `se-requirements` 2.3.1 -> 2.3.2; the five
provider experts `claude-expert`, `continue-expert`, `copilot-expert`,
`gemini-expert`, `opencode-expert` each 1.0.1 -> 1.0.2; L0-078, L0-117,
L0-123, L0-138, L0-167, L0-173, L0-179, L0-185, L0-195). Six templates drop
only the stale nonexistent `schemas/*.json` path prefix while keeping the
required-fields sentence (`api-specialist` 1.8.1 -> 1.8.2; `code-reviewer`
1.9.7 -> 1.9.8; `devops-engineer` 1.8.2 -> 1.8.3; `export-manager` 1.6.0 ->
1.6.1; `performance-optimizer` 1.8.0 -> 1.8.1; `ui-ux-designer` 1.6.3 ->
1.6.4; L0-419..L0-423, L0-425). The three `se-*` templates also gain
`prompt_mode: modern` (L0-021, L0-023, L0-028); they are inactive here and
have no golden. Twelve goldens moved — frontmatter `version:` /
`generated-from:` pins plus the exact rendered body change (extension line
inserted / stale prefix removed). The frozen meta tokens, the `model:` pins,
the other 46 goldens, `_GOLDEN_ROLE_COUNT` (58) and the normalization table
are unchanged. `_GOLDEN_CORPUS_SHA256` and the AC-T4 digest follow.

## Diff manifest — #1696 audit prompt_mode fixes (2026-12-31)

**Reason:** issue #1696 — the 19 remaining templates missing `prompt_mode`
gain `prompt_mode: modern` in the frontmatter and a patch version bump
(`knowledge-curator` 1.4.2 -> 1.4.3; `knowledge-gardener` 1.4.1 -> 1.4.2;
`knowledge-indexer` 1.4.1 -> 1.4.2; `knowledge-ingestor` 1.6.2 -> 1.6.3;
`knowledge-linter` 1.3.1 -> 1.3.2; `knowledge-migrator` 1.5.3 -> 1.5.4;
`knowledge-querier` 1.5.2 -> 1.5.3; `mammouth-expert` 2.0.0 -> 2.0.1;
`se-component-requirements` 1.2.3 -> 1.2.4; `se-developer` 1.9.0 -> 1.9.1;
`se-integration-and-test-manager` 2.2.6 -> 2.2.7; `se-interface-mgr` 1.11.4
-> 1.11.5; `se-junior-developer` 1.8.5 -> 1.8.6; `se-senior-developer` 1.8.5
-> 1.8.6; `se-termination` 1.12.4 -> 1.12.5; `se-test-engineer` 1.7.1 ->
1.7.2; `se-testreviewer` 1.6.1 -> 1.6.2; `se-validator` 1.7.6 -> 1.7.7;
`se-verifier` 1.8.3 -> 1.8.4; L0-010..L0-017, L0-022, L0-024..L0-027,
L0-029..L0-034). Seven goldens moved — frontmatter `version:` /
`generated-from:` pins plus the `prompt_mode: modern` line
(`knowledge-curator`, `knowledge-gardener`, `knowledge-indexer`,
`knowledge-ingestor`, `knowledge-linter`, `knowledge-migrator`,
`knowledge-querier`); `mammouth-expert` renders its 2-platform override and
the `se-*` templates are inactive here, so they have no golden. The frozen
meta tokens, the `model:` pins, the other 51 goldens, `_GOLDEN_ROLE_COUNT`
(58) and the normalization table are unchanged. `_GOLDEN_CORPUS_SHA256` and
the AC-T4 digest follow.

## Diff manifest — Intent routing stage 1b: routing text and first example (2026-12-31)

**Reason:** intent routing stage 1b (`docs/plans/2026-12-31-intent-routing-stages-1a-1c-plan.md`,
Task 12/13) — the orchestrator explains the routing lines and states one match
order in §3. `orchestrator` 8.26.0 -> 8.27.0 (version and `generated-from` pins).
Changed text in the slimming golden `orchestrator.md`: the §3 intro (flags
`req`/`rec`/`orch-only`/`name-only`/`prio:<N>` explained, default 50, higher
wins; no `route_intent`-Routing-Regeln paragraph), the match order in §3 (pipeline
signal, role hit with `not_for`, priority, tie -> `effort-estimator` between
developer tiers, otherwise one question), the routing-policy pointer
(`match order in §3`), the `effort-estimator` tie-breaker pointer (`§3, step 4`),
and the three routing-line examples that keep only their first example
(`developer`, `junior-developer`, `senior-developer`). Everything else is
unchanged: the frozen meta tokens, the `model:` pin, the other 57 goldens,
`_GOLDEN_ROLE_COUNT` (58) and the normalization table. `compact-golden/orchestrator.md`
took the identical change, the topology orchestrator goldens (`declared-primary`,
`declared-subagent`, `derived-primary.opencode`, and the `unset-derived-subagent.*`
set, re-pinned to the current render) and `developer-tiers/orchestrator-section4-tiers-on.md`
(routing-policy block) follow. The rebaseline gate measured the change as
`ac01` (10 keys), `standalone` (1 file), `sync` (`orchestrator` hash entries) and
the AC-T4 digest of this tree (`_FIXTURE_TREES`) re-pinned with the same reason.
`_GOLDEN_CORPUS_SHA256` follows the README row.

## Diff manifest — #1696 audit template version stabilization (2026-12-31)

**Reason:** issue #1696 — the ten remaining legacy pre-1.0 templates are
stabilized from 0.x to 1.0.0 (`accessibility-specialist` 0.6.3 -> 1.0.0;
`copyeditor` 0.5.3 -> 1.0.0; `data-engineer` 0.7.4 -> 1.0.0;
`design-system-architect` 0.6.2 -> 1.0.0; `frontend-component-engineer`
0.7.0 -> 1.0.0; `product-manager` 0.4.3 -> 1.0.0; `proofreader` 0.5.3 ->
1.0.0; `refactoring-specialist` 0.5.3 -> 1.0.0; `sre-engineer` 0.7.2 ->
1.0.0; `technical-writer` 0.4.2 -> 1.0.0; L0-005..L0-009, L0-018..L0-020,
L0-035..L0-036). They are the Jul/Aug-2026 pre-1.0 legacy cohort created at
0.1.0, with no experimental/draft/beta marker in template, docs or
role-defaults, all active production roles, and no 2-platform `based-on` pin
references any of them. Seven goldens moved — the frontmatter `version:`
(`1.0.0`) and `generated-from:` (`@1.0.0`) pins only
(`accessibility-specialist`, `data-engineer`, `design-system-architect`,
`frontend-component-engineer`, `product-manager`, `refactoring-specialist`,
`technical-writer`); `copyeditor`, `proofreader` and `sre-engineer` are
inactive here and have no golden. The frozen meta tokens, the `model:` pins,
the other 51 goldens, `_GOLDEN_ROLE_COUNT` (58) and the normalization table
are unchanged. `_GOLDEN_CORPUS_SHA256` and the AC-T4 digest follow.

## Diff manifest — Intent-Routes-Korrektur PR #1888 (2027-01-01)

**Grund:** PR #1888 korrigiert Routing-Daten in `config/role-defaults.yaml`
(Keywords/Beispiele der Rollen-Routing-Zeilen und `signal_keywords` von vier
Pipelines) und zieht die Eval-/Doku-Kataloge nach. Betroffen ist nur
`orchestrator.md`: die §2-Pipeline-Tabelle (quick-fix, concept-development,
refactor, docs-update) und die §3-Routing-Zeilen — kein Template, keine
Version-Pins, keine Meta-Tokens, keine anderen Goldens,
`_GOLDEN_ROLE_COUNT` (58) oder Normalisierungstabelle geändert.
`compact-golden/orchestrator.md` trägt dieselbe Änderung;
`_GOLDEN_CORPUS_SHA256` und der AC-T4-Digest folgen.


## Diff manifest — Intent-Routing Etappe 3 (IC-5/AC-18, 2027-01-01)

**Grund:** Die Plugin-Fragmente aus Etappe 3 (IC-5/AC-18) ergänzen `Playwright`
an `e2e-tester` und `Graphify` an `explorer`. Betroffen ist nur
`orchestrator.md`: exakt diese zwei §3-Routing-Zeilen ändern sich — kein
Template, keine Version-Pins, keine Meta-Tokens, keine anderen Goldens,
`_GOLDEN_ROLE_COUNT` (58) oder Normalisierungstabelle.
`compact-golden/orchestrator.md` trägt dieselbe Änderung;
`_GOLDEN_CORPUS_SHA256` und der AC-T4-Digest folgen.

## Diff manifest — Etappe 6a (Intent-Routing, 2027-01-02)

**Grund:** Etappe 6a rendert die Spezialisten-Auswahl (`select`,
`rework_from`). Betroffen sind zwei Goldens: `orchestrator.md` erhält die fünf
Stage-Marken (`Auswahl:` und `Nachbesserung:` in den Pipeline-Blöcken) und die
Zeile „Direkte Reviews und Stages mit `Auswahl:` → Rollen nach
`.claude/pipeline-details/_selections.md`“;
`code-reviewer.md` verschiebt die Domänen-Spezialisten vor den Pass (zwei
Zeilen, `MISSING_SPECIALISTS` im Output-Vertrag) und bewegt die Version-Pins
auf 1.9.9. Die Meta-Tokens, `model:`-Pins, die anderen 56 Goldens,
`_GOLDEN_ROLE_COUNT` (58) und die Normalisierungstabelle bleiben unverändert;
`compact-golden/orchestrator.md` trägt dieselbe Pointer-Zeile. Der AC-T4-Digest
der `slimming-golden` und `_GOLDEN_CORPUS_SHA256` folgen.

## Diff manifest — Etappe 6a Review-Fixes (RVW-02, 2027-01-02)

**Grund:** `code-reviewer` 1.9.8 -> 1.9.9 nennt das Kontrollskript mit
`{{AGENT_META_REL_PATH}}scripts/select_specialists.py` (eingebettetes
Submodul-Layout). Betroffen ist nur `code-reviewer.md` in den zwei
Version-Pins (`version`/`generated-from`); der gerenderte Body bleibt
unverändert. Keine Meta-Tokens, keine anderen Goldens,
`_GOLDEN_ROLE_COUNT` (58) oder Normalisierungstabelle geändert;
`compact-golden` unverändert, AC-T4-Digest folgt.

## Diff manifest — Intent-Routing Etappe 6b Task 6 (2027-01-02)

**Grund:** intent-routing stage 6b Task 6 (IC-10/IC-12/IC-13/IC-17) renders the
developer tiers from the manifest: `orchestrator` 8.27.0 -> 8.28.0 replaces the
§4 tier table and task-size developer column with the manifest matrix and the
`rating:` line, drops the `effort-estimator` tie-breaker and the XL sentence,
and adds the §5 rating check; `junior-developer` 1.8.3 -> 1.9.0 and
`senior-developer` 1.11.3 -> 1.12.0 read `{{STRONGER_CRITERIA}}`;
`bug-feature-analyzer` 1.7.0 -> 1.8.0 reports `ROOT_CAUSE`;
`agent-meta-developer` 2.0.6 -> 2.0.7 re-pins `based-on: 1-generic/developer.md@4.12.0`.
The orchestrator golden also carries the Task 5 pipeline render (`select:
implement` marks, `bugfix/root-cause` file note, plan-driven gate line).

Moved: `orchestrator.md` (+27/-25), `junior-developer.md` (+18/-10),
`senior-developer.md` (+13/-2), `developer.md` (3 pins), `bug-feature-analyzer.md`
(+5/-2); `_GOLDEN_ROLE_COUNT` (58) and the normalization table are unchanged.
`compact-golden/orchestrator.md` takes the identical text; the twelve topology
orchestrator goldens were re-rendered via `render_orchestrator`;
`developer-tiers/orchestrator-section4-tiers-on.md` is regenerated. The frozen
meta tokens and the `model:` pins stay untouched.
